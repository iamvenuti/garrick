#!/usr/bin/env python3
"""Check a Garrick workspace against every rule a machine can check.

    python3 System/tools/check.py [--root PATH] [--ear] [--json] [--quick]
    python3 System/tools/check.py --staged --walls-only      (the pre-commit hook)
    python3 System/tools/check.py --paths FILE [FILE ...]    (only these files' findings; what an update runs)
    python3 System/tools/check.py --install-hooks
    python3 System/tools/check.py --version                  (which Garrick, for a bug report, and whether a
                                                              newer one is out, as GitHub last said; never asks)

Plain text by default: findings grouped by check, one line each, then a
count. `--ear` gives at most three short sentences for reading aloud.
`--json` is for other programs. Exit code 1 when there is any error, 2 when
no workspace is found.

`--quick` runs every check but the comparison of wording with the meetings
(does a project file, person page or Knowledge page repeat one?), which is
most of the time a full check takes on a large workspace. `--walls-only` runs
the walls check alone. `--staged` checks only the files
staged in the git repository of the current folder, as they are staged, and
prints one line per wall broken: it is what each zone's pre-commit hook runs.
It keeps what it read of the other files in that repository's git folder, so
the next commit reads only what changed since (see NoteCache). That repository
alone keeps git's repository-local variables; every other repository is read
with them taken out, so the temporary index git builds for a commit of named
files reaches nowhere else (see `_git_env` and `foreign_git_env`).
`--install-hooks` writes that hook into every zone's repository, and into
every git repository inside a project.

Standard library only, Python 3.9 or later.
"""

from __future__ import annotations

import argparse
import datetime
import functools
import gc
import hashlib
import html
import json
import marshal
import os
import posixpath
import re
import stat
import subprocess
import sys
import time
import unicodedata
from array import array
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Tuple
from urllib.parse import parse_qs, unquote
from urllib.parse import urlsplit as _urlsplit


def urlsplit(url: str):
    """urllib's urlsplit, that never raises on a note's text. An address whose
    host part holds `[` or `]` (`obsidian://[open?file=…`) is not a valid IPv6
    host, and urllib raises ValueError on it, which stopped the whole check.
    Such an address is read with its brackets percent-encoded, so its query
    still names what it names (parse_qs decodes them back)."""
    try:
        return _urlsplit(url)
    except ValueError:
        return _urlsplit(url.replace("[", "%5B").replace("]", "%5D"))


sys.dont_write_bytecode = True  # keep System/tools free of __pycache__
sys.path.insert(0, str(Path(__file__).resolve().parent))

# A name below that this file does not use is read by check_more.py, as core.name.
from garrick_lib import (  # noqa: E402
    SKIP_DIRS,
    is_checkout,
    live_files,
    nested_repo,
    CHECKPOINT_DAYS,
    CHECKPOINT_HEADING,
    CHECKPOINT_LABELS,
    CHECKOUT_TREE,
    CHECKPOINT_KINDS,
    CHECKPOINT_ONE,
    CHECKPOINT_SAID,
    CHECKPOINT_UNCONFIRMED,
    CONTEXT_TABLES,
    INBOX,
    parse_mail_bytes,
    UNZONED,
    may_flow,
    walled,
    zone_from_frontmatter,
    zone_of,
    LOCAL_HEADER,
    PREFERENCES_FILE,
    SKILL_FOLDERS,
    VERSION_STAMP,
    MEDIA_EXTS,
    WALL_HOOK_MARK,
    as_sources,
    has_wall_hook,
    has_merge_hooks,
    missing_merge_hooks,
    foreign_merge_hooks,
    merge_hook_advice,
    MergeHookNotGarricks,
    inbound_only,
    is_origin,
    memory_entries,
    memory_folders,
    memory_index_report,
    MEMORY_INDEX_MAX,
    MEMORY_LINE_MAX,
    memory_origin,
    origin_problems,
    parse_learned,
    install_wall_hook,
    is_domain,
    is_display_name,
    is_instruction_file,
    is_instruction_name,
    is_sayable,
    is_webmail,
    knowledge_schema,
    fingerprint,
    foreign_git_env,
    garrick_ignores,
    ignore_block,
    ignore_parts,
    load_context,
    run_wall_cases,
    zone_roles,
    local_file,
    parse_frontmatter,
    read_settings,
    parse_frontmatter_text,
    read_checkpoint,
    read_version,
    resume_hash,
    said_time,
    say_changes,
    say_newer_release,
    say_version,
    spoken_clash,
    spoken_of,
    stale_bands,
    strip_recipients,
    strip_tag,
    record_refusals,
    refusal_counts,
    refusal_kind,
    ALLOW_RULES,
    allow_add,
    allow_commit,
    allow_committed,
    allow_finding_id,
    allow_may_write,
    allow_remove,
    allow_stray,
    allow_set,
    work_folder,
    workspace_root,
)
from garrick_lib import (  # noqa: E402
    TODO_ALSO_RE,
    connector_patterns,
    connector_skips,
    read_guard_dir,
    read_guard_mode,
    settings_readable,
    tool_matches,
    service_name,
)
from garrick_lib import _frontmatter_body  # noqa: E402  (#388)
from garrick_lib import (  # noqa: E402  (#330)
    FRONTMATTER_PLAIN, PERSON_KEYS, PERSON_SHAPE, WALLS_KEYS, WIKI_GIT_REASON, frontmatter_form_problem,
)


ERROR = "error"
WARNING = "warning"

# Order in which checks appear in the report, with their headings.
CHECKS = [
    ("claude-md", "Instruction files"),
    ("instructions", "Instruction drift"),
    ("settings", "Check settings"),
    ("placeholders", "Unfinished install"),
    ("context", "Context"),
    ("memory", "Learned entries"),
    ("zones", "Zones"),
    ("hooks", "Commit hooks"),
    ("cmux", "cmux"),
    ("skills", "Skills"),
    ("names", "Names"),
    ("projects", "Projects"),
    ("threads", "Threads"),
    ("changed", "Changed facts"),
    ("resume", "Resume points"),
    ("deliverables", "Deliverables"),
    ("anonymous", "Anonymous projects"),
    ("todo", "To-do lists"),
    ("questions", "Questions"),
    ("decisions", "Decisions"),
    ("links", "Links"),
    ("meetings", "Meeting pages"),
    ("people", "Person pages"),
    ("walls", "Walls"),
    ("sources", "Project sources"),
    ("inbox", "Inboxes"),
    ("knowledge", "Knowledge wiki"),
    ("raw", "Raw records"),
    ("generated", "Generated files"),
    ("recall", "Recall indexes and sessions"),
    ("preferences", "Kept choices"),
    ("review", "Review record"),
    ("updates", "Updates to merge"),
    ("connectors", "Connector tools"),
    ("guard-hooks", "Guard hooks"),
    ("machines", "Machines"),
    ("home", "Home setting"),
]

# How a group of findings is said aloud when there is more than one.
EAR_GROUP = {
    "updates": "{n} files Garrick ships need attention",
    "claude-md": "{n} CLAUDE files could switch off the instructions",
    "instructions": "the instruction files have drifted in {n} places",
    "settings": "the check settings have {n} problems",
    "placeholders": "{n} files still hold installer placeholders",
    "context": "the context file has {n} problems",
    "memory": "{n} learned entries do not say where they came from, or came only from outside",
    "zones": "the zone folders have {n} gaps",
    "hooks": "git skips the hooks of {n} repositories",
    "cmux": "cmux does not resume the tabs of agent sessions",
    "skills": "{n} things need fixing in the skills",
    "names": "{n} names are hard to say or sound alike",
    "projects": "{n} things need fixing in project hub notes",
    "threads": "{n} things need fixing in thread notes",
    "changed": "{n} changed facts do not read",
    "resume": "{n} resume points are out of date or name files that are not there",
    "deliverables": "{n} deliverables lack their date",
    "anonymous": "{n} files in anonymous projects name a party",
    "todo": "the to-do lists have {n} problems",
    "questions": "{n} things need fixing in question files",
    "decisions": "{n} things need fixing on decision pages",
    "links": "{n} links cross a boundary or lead somewhere fragile",
    "meetings": "{n} things need fixing on meeting pages",
    "people": "{n} things need fixing on person pages",
    "walls": "the walls were crossed in {n} places",
    "sources": "{n} project sources came from mail that is not filed in Meetings",
    "inbox": "{n} files in the inboxes need attention",
    "knowledge": "{n} Knowledge pages carry parties or meeting material",
    "raw": "{n} raw records were changed",
    "generated": "{n} generated files could end up in the workspace history",
    "recall": "{n} search index or session files could end up in the workspace history",
    "preferences": "{n} of the choices you keep are not in the workspace history",
    "review": "the review record has {n} entries outside its fixed form",
    "connectors": "{n} services your assistant uses are not checked against the walls yet",
    "guard-hooks": "{n} guard hooks your assistants run are not this release's",
    "machines": "{n} things need fixing for the machines the workspace lives on",
    "home": "the check settings still hold a Home setting the Garrick App no longer reads",
}

TEXT_SUFFIXES = {".md", ".markdown", ".txt", ".csv", ".tsv", ".html", ".htm", ".json", ".yaml", ".yml", ".vtt"}
PLACEHOLDER_RE = re.compile(r"\{\{[A-Z][A-Z0-9_]*\}\}")
COMMIT_RE = re.compile(r"[0-9a-fA-F]{7,40}")
CODE_RE = re.compile(r"```.*?```|`[^`\n]*`", re.S)
WIKILINK_RE = re.compile(r"!?\[\[([^\[\]\n]+?)\]\]")
URI_RE = re.compile(r"obsidian://[^\s)\]>\"'`]+")
# A Markdown link's destination, in angle brackets (where it may hold spaces)
# or bare, where it may hold balanced parentheses, as Obsidian writes a file
# called `Brief (1).pdf`, then an optional title. Each pattern below stays
# linear on any input: no two of its branches can match the same character,
# and a run that cannot close is bounded.
MDLINK_RE = re.compile(r"\]\(\s*(?:<([^<>\n]*)>|((?:[^()\s<>]|\([^()\s<>]*\))+))(?:\s+(?:\"[^\"]*\"|'[^']*'|\([^()]*\)))?\s*\)")
# A reference-style link's definition, `[1]: <path>` or `[1]: path`, and an
# HTML anchor's href.
REFDEF_RE = re.compile(r"(?m)^ {0,3}\[[^\]\n]+\]:[ \t]*(?:<([^<>\n]*)>|(\S+))")
# An HTML tag, name and attributes, up to its `>`, or a `<` outside a quoted
# value, or the end of the text. A quoted value runs to its closing quote, or to
# the end of the text when none closes it. Nothing follows the repeat, so it
# never backtracks: each branch starts on a different character.
TAG_RE = re.compile(r"<([A-Za-z][^\s<>/\"']*)((?:[^<>\"']|\"[^\"]*\"?|'[^']*'?)*)")
# Every attribute of a tag, in any case and any quoting. Whatever it holds is
# read as a path: `src`, `href`, `srcset`, `data`, `poster`, `formaction` and
# the rest all name files, and a list of names would always be one short.
ATTR_RE = re.compile(r"(?<![\w:.-])([A-Za-z_:][-\w:.]*)\s*=\s*(?:\"([^\"]*)\"?|'([^']*)'?|([^\s\"'>]+))")
# Where a code span or a fenced block opens, as CommonMark reads them: a span
# closes on a run of backticks as long as the one that opened it, and a
# fence is three or more backticks or tildes, closed by a run of the same
# character at least as long.
BACKTICKS_RE = re.compile(r"`+")
MAX_CODE_PATH = 1000  # a code span longer than this is not a path: its body is not read
FENCE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
MAX_SCAN_BYTES = 2_000_000
MAX_STAGED_BYTES = 50_000_000     # a staged text file is read whole up to this; above it, it is refused


@dataclass
class Finding:
    severity: str
    check: str
    path: str
    message: str
    ear: str = ""
    fid: str = ""       # the allow-once id, kept from the finding as found when its words are rewritten for an assistant
    token: str = ""     # what the allow-once id is taken over besides path and kind; the message when empty
    lines: List[int] = field(default_factory=list)  # walls: where in the file, never the words; outside the message and the id
    source: str = ""    # walls: the whole path of what is used; for copied words the project, zone or page that holds them
    runs: int = 0       # walls: how many runs of words are shared with that source
    files: List[str] = field(default_factory=list)  # walls: the files of that source that hold them
    zone_file: bool = False  # walls: the file, or what it uses, is a zone's own (zone_home), or the path starts with a harness folder
    held: frozenset = frozenset()  # walls: those runs, by their numbers; never printed (finding_row)
    allowed: bool = False  # walls: the user let this one through, in a file of a zone's own (see drop_allowed)


@dataclass
class Workspace:
    root: Path
    context: dict
    zones: List[Path] = field(default_factory=list)
    projects: List[Tuple[Path, dict]] = field(default_factory=list)  # (folder, hub frontmatter)
    meetings: Dict[Path, dict] = field(default_factory=dict)  # meeting page or Meetings question -> frontmatter
    meeting_questions: set = field(default_factory=set)  # the Meetings questions among them (#224), and the answers
    meeting_answers: set = field(default_factory=set)  # the raw answers among those (#224): raw/answers/, read as the question's parties
    meeting_decisions: set = field(default_factory=set)  # the decision pages among those (#224): wiki/decisions/, read as the question's parties
    wiki_files: List[Path] = field(default_factory=list)  # every .md under Wikis/
    quote_index: Optional["QuoteIndex"] = None  # built on first use by the walls check
    meeting_links: Optional["PathIndex"] = None  # the meeting pages, indexed for links on first use
    index_files: Optional[set] = None  # staged mode: the files the commit holds (git's index), by real path; None reads the disk
    page_names: Optional["PageNames"] = None  # every page of the Meetings wiki, of every kind and grade, by name, on first use
    project_links: Optional["PathIndex"] = None  # every project's files, indexed for links on first use
    ref_files: Optional[Dict[str, List[Path]]] = None  # every file a note may point at, by its path, on first use
    ref_wikis: List[Path] = field(default_factory=list)  # each wiki's top folder, set with ref_files
    project_files: Optional[Dict[Path, Path]] = None  # each of those files -> its project
    thread_owners: Optional[Dict[str, set]] = None  # a thread's name, lower case -> the projects that have one
    wiki_links: Optional["PathIndex"] = None  # every wiki page, indexed for links on first use
    project_norm: Optional[tuple] = None  # (count, normalised project path -> (project, hub fields)), on first use
    vault_files: Dict[Path, Dict[str, List[str]]] = field(default_factory=dict)  # each vault's files by name, on first use
    git_view: Dict[Path, str] = field(default_factory=dict)  # staged mode: what git holds, where the disk differs
    settings: dict = field(default_factory=dict)  # System/garrick-checks.json, as far as it reads
    settings_problems: List[str] = field(default_factory=list)  # what in it could not be read
    quick: bool = False  # --quick: leave out the comparison of wording
    zone_notes: Optional[List[Tuple[Path, str]]] = None  # every live note in the zones, read on first use
    ignored: Optional[set] = None  # what the workspace's repositories ignore, listed on first use
    shared_links: Optional["PathIndex"] = None  # the shared files, indexed for links on first use
    structure: Optional["TemplateStructure"] = None  # the templates' structure, read on first use by the walls check
    checkouts: Optional[List[Path]] = None  # the Garrick checkouts inside a project, found on first use
    apart: Optional[set] = None  # what the checks leave out of a project's own files, listed on first use
    raw_records: Optional[Dict[str, List[Path]]] = None  # Meetings raw records by stem, any depth, on first use
    cache: Optional["NoteCache"] = None  # staged mode: what the last commits read, kept between them
    entity_index: Optional[List[dict]] = None  # Meetings entity pages by name, as staged too, on first use (#330)
    misread: set = field(default_factory=set)  # meeting pages whose frontmatter reads two ways: no parties for the walls
    meeting_raw: Dict[Path, dict] = field(default_factory=dict)  # those pages' frontmatter as written, for their own checks
    own: Optional[Dict[Path, Path]] = None  # every file of a zone that is in no project -> its zone (own_files), on first use
    read_runs: Dict[Path, tuple] = field(default_factory=dict)  # a file of a zone -> (its text, its runs), while the full check runs
    shipped: Optional[set] = None  # the lines Garrick writes into every zone, on first use
    homes: Optional[tuple] = None  # (count of projects, path -> zone_home of it)
    open_sizes: Optional[Dict[int, List[Path]]] = None  # the files of the open zones by size (held_by_an_open_zone)
    harness: Optional[Dict[str, List[Path]]] = None  # each project's and zone's harness files by their path from that folder on


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def rel(ws: Workspace, path: Path) -> str:
    try:
        return path.relative_to(ws.root).as_posix()
    except ValueError:
        return str(path)


# SKIP_DIRS (folders no one writes in) and nested_repo() come from garrick_lib,
# which the status page's Todo card reads a zone through as well.


def walk_files(top: Path, skip: Optional[set] = None, nested: bool = False) -> Iterable[Path]:
    """Every file under `top`, skipping SKIP_DIRS, nested repositories unless
    `nested` is set, and the files and folders in `skip` (see ignored)."""
    for dirpath, dirnames, filenames in os.walk(top):
        here = Path(dirpath)
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and (nested or not nested_repo(here / d))
                             and not (skip and here / d in skip))
        for name in sorted(filenames):
            if not (skip and here / name in skip):
                yield here / name


def text_of(data: bytes, strict: bool = False) -> Optional[str]:
    """A file's bytes as text, or None when they are not text. UTF-8 is the
    rule; a file that opens with a UTF-16 or UTF-32 byte order mark (Excel's
    Unicode text, a Windows .csv or .txt) is decoded as that. Other bytes with
    a NUL in the first 8 KB are binary. With `strict`, UTF-8 that does not
    decode is not text either."""
    if data[:4] in (b"\xff\xfe\x00\x00", b"\x00\x00\xfe\xff"):
        enc = "utf-32"
    elif data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        enc = "utf-16"
    else:
        enc = None
    if enc:
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            return None
    if b"\0" in data[:8192]:
        return None
    if strict:
        try:
            return data.decode("utf-8")
        except UnicodeDecodeError:
            return None
    return data.decode("utf-8", errors="replace")


def read_text(path: Path) -> Optional[str]:
    """The file's text, or None when it is binary, huge or unreadable."""
    try:
        if path.stat().st_size > MAX_SCAN_BYTES:
            return None
        data = path.read_bytes()
    except OSError:
        return None
    return text_of(data)


class NoteCache:
    """What the commit check read from each file the last time, kept between
    commits in the git folder of the repository being committed.

    The hook compares the wording of what is staged with every meeting, raw
    record and project file, and reading them all, not comparing them, is most
    of its time on a large workspace. So it keeps, for each file, its
    frontmatter and its runs of words, under the file's size, modification
    time and inode, and reads again only the files whose stamp has changed:
    after the first commit, the check's time follows what changed since the
    last one, not the size of the workspace. Nothing is kept for a file
    changed in the last RACY_SECONDS, which a second change could leave with
    the same stamp, nor across a change to these tools or to Python. A cache
    that does not read is no cache: everything is read again, and the
    findings are the same either way."""

    FORMAT = 1
    RACY_SECONDS = 2
    NAME = "garrick-walls.cache"

    def __init__(self, path: Optional[Path]):
        self.path = path
        self.entries: Dict[str, tuple] = {}  # kind and path -> (stamp, value), as loaded
        self.kept: Dict[str, tuple] = {}  # what this run used or made: all that is saved
        self.changed = False
        self.whole = False  # this run asked after every file the wording check reads
        if path is None:
            return
        self.made_by = self.version()
        try:
            data = marshal.loads(path.read_bytes())
            if isinstance(data, dict) and data.get("version") == self.made_by and isinstance(data.get("entries"), dict):
                self.entries = data["entries"]
        except Exception:  # missing, unreadable or from another version: start again
            pass

    @staticmethod
    def version() -> tuple:
        tools = Path(__file__).resolve().parent
        code = hashlib.sha256()
        for name in ("check.py", "garrick_lib.py"):
            try:
                code.update((tools / name).read_bytes())
            except OSError:
                pass
        return (NoteCache.FORMAT, tuple(sys.version_info[:2]), code.hexdigest())

    @classmethod
    def for_repo(cls, repo: Path) -> "NoteCache":
        found = _git(["rev-parse", "--absolute-git-dir"], repo)
        return cls(Path(found.strip()) / cls.NAME if found else None)

    def get(self, kind: str, path: Path, make: Callable[[], object], fresh: Optional[Callable[[object], bool]] = None):
        """What `make` gives for the file at `path`, from the cache while the
        file's stamp is unchanged and `fresh`, if given, accepts it."""
        key = kind + "\0" + str(path)
        try:
            st = path.stat()
        except OSError:
            return make()
        stamp = (st.st_size, st.st_mtime_ns, st.st_ino)
        hit = self.entries.get(key)
        if hit is not None and hit[0] == stamp and (fresh is None or fresh(hit[1])):
            self.kept[key] = hit
            return hit[1]
        value = make()
        if time.time() - st.st_mtime > self.RACY_SECONDS:
            self.kept[key] = (stamp, value)
            self.changed = True
        return value

    def save(self) -> None:
        """Write what this run kept. When it asked after every file (`whole`),
        what it did not ask for is gone, and only its own is kept."""
        if self.path is None or not (self.changed or (self.whole and len(self.kept) < len(self.entries))):
            return
        entries = self.kept if self.whole else dict(self.entries, **self.kept)
        tmp = self.path.with_name(self.path.name + ".%d.tmp" % os.getpid())
        try:
            tmp.write_bytes(marshal.dumps({"version": self.made_by, "entries": entries}))
            os.replace(str(tmp), str(self.path))
        except (OSError, ValueError):
            try:
                tmp.unlink()
            except OSError:
                pass


def note_frontmatter(ws: "Workspace", path: Path) -> dict:
    """The frontmatter of the note at `path`; in staged mode, from the cache
    while the note is unchanged."""
    if ws.cache is None:
        return parse_frontmatter(path)
    fm = ws.cache.get("fm", path, lambda: parse_frontmatter(path))
    return {k: list(v) if isinstance(v, list) else v for k, v in fm.items()}  # a copy: callers may change it


def note_form(ws: "Workspace", path: Path, keys: Optional[Tuple[str, ...]] = None) -> str:
    """garrick_lib's frontmatter_form_problem() for the file at `path`; in
    staged mode, from the cache while the file is unchanged."""
    def make() -> str:
        try:
            return frontmatter_form_problem(path.read_text(encoding="utf-8", errors="replace"), keys)
        except OSError:
            return ""
    if ws.cache is None:
        return make()
    return ws.cache.get("form" if keys is None else "form:" + ",".join(keys), path, make)


def meeting_view(ws: "Workspace", page: Path, fm: dict, text: Optional[str] = None) -> dict:
    """A meeting page's frontmatter as the walls read it: without its zone and
    parties, so unzoned, when the frontmatter can be read two ways
    (frontmatter_form_problem), since a YAML reader may find another zone
    there. Fail closed: nothing on it is used until then."""
    problem = frontmatter_form_problem(text) if text is not None else note_form(ws, page)
    if not problem:
        return fm
    ws.misread.add(page)
    ws.meeting_raw.setdefault(page, fm)           # what the page's own checks name
    return {k: v for k, v in fm.items() if k not in ("parties", "zone")}


def visible_dirs(folder: Path) -> List[Path]:
    """Sub-folders that are real content: not hidden, not templates."""
    if not folder.is_dir():
        return []
    return sorted(p for p in folder.iterdir() if p.is_dir() and not p.name.startswith((".", "_")))


def project_dirs(zone: Path) -> List[Path]:
    """A zone's projects: every visible folder but its Inbox and an archive."""
    return [p for p in visible_dirs(zone) if p.name != INBOX and p.name.lower() != "archive"]


def as_list(value) -> List[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(v) for v in value if str(v).strip()]
    return [str(value)] if str(value).strip() else []


# Where a wiki keeps the pages that faded, each in the same layout as the wiki
# itself (`dormant/wiki/...`, `dormant/raw/...`): dormant, listed only in
# `wiki/index-dormant.md`, and archived, in no index. Neither is working
# memory, so no check reports on them but two: the walls read them as they read
# a working page, and their raw records stay protected (check_raw). A link into
# one still lands.
FADED = ("dormant", "archive")
# Where a wiki keeps its raw records: beside its working pages, and beside the
# pages that faded. A record moves between them with its page, as a git
# rename, and stays protected wherever it lands (check_raw).
RAW_HOMES = ("raw",) + tuple(grade + "/raw" for grade in FADED)


def grade_places(ws: Workspace, path: Path) -> List[Path]:
    """Where a wiki's page or record stands in the grades it is not in: one
    that fades or wakes moves between `<wiki>/<path>`, `<wiki>/dormant/<path>`
    and `<wiki>/archive/<path>`. Fade rewrites the wikilinks to it, but not a
    link in code (#256), a Markdown link or an HTML anchor, which go on naming
    the place it left; a link index finds it there too (#297)."""
    parts = Path(rel(ws, path)).parts
    if len(parts) < 4 or parts[0] != "Wikis":
        return []
    here = parts[2] if parts[2] in FADED else ""
    sub = parts[3:] if here else parts[2:]
    return [ws.root.joinpath(*parts[:2], *((grade,) if grade else ()), *sub)
            for grade in ("",) + FADED if grade != here]


GENERATED = ("System", "generated")


def is_generated(ws: Workspace, path: Path) -> bool:
    """Output a tool wrote for you, such as the status page: never committed,
    never read as material the workspace shares. Skipping it can only make a
    check stricter, so a file put there by mistake loses nothing but its
    place in git."""
    return Path(rel(ws, path)).parts[:2] == GENERATED


TEMPLATES = ("System", "templates")
# The user's own templates, beside the ones Garrick ships: a source of common wording as those are (#470).
TEMPLATES_LOCAL = ("System", "templates.local")


def is_template_path(ws: Workspace, path: Path) -> bool:
    """A template, whose placeholder marks are there for a script to fill: anything
    under System/templates/, or in a folder under Zones/ whose name starts
    with an underscore (`_project`). The originals a Garrick checkout ships
    are never asked about: the checks leave a checkout out whole."""
    parts = Path(rel(ws, path)).parts
    if parts[:2] in (TEMPLATES, TEMPLATES_LOCAL):
        return True
    return bool(parts) and parts[0] == "Zones" and any(p.startswith("_") for p in parts[1:-1])


def say(n: int) -> str:
    words = ["No", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten", "Eleven", "Twelve"]
    if n < len(words):
        return words[n]
    if n < 100:
        return str(n)
    return "Over %d" % (n // 100 * 100)


# ---------------------------------------------------------------------------
# Links
# ---------------------------------------------------------------------------

def _link_forms(raw: str) -> List[str]:
    """The relative paths a link or an attribute value may name: without a
    heading, then without a query too, and a `file://` address as the path it
    holds. Nothing for a web or other address, or for no path."""
    target = raw.strip().split("#", 1)[0]
    if re.match(r"(?i)^file:", target):
        target = re.sub(r"(?i)^file:(?://[^/]*)?", "", target)
    elif not target or re.match(r"^[a-z][a-z0-9+.-]*:", target):
        return []  # web or obsidian URI, handled above or not ours
    forms = [target, target.split("?", 1)[0]]
    forms += [lexical(f) for f in forms if ".." in f]
    return [f for i, f in enumerate(forms) if f and f not in forms[:i]]


def lexical(path: str) -> str:
    """`path` with its `.` and `..` names settled by the words alone, a
    leading `..` that has nothing to cancel kept: `Deliverables/../../Harbour/x`
    is `../Harbour/x`. Only the first 2048 characters are read."""
    if not path or path.startswith("/") or ".." not in path[:2048]:
        return ""
    return posixpath.normpath(path[:2048]) if path[:2048].strip("/") else ""


def extract_links(text: str) -> List[Tuple[str, str]]:
    """(as written, target) for every wikilink, obsidian:// URI, relative
    Markdown link (inline, in angle brackets or by reference) and HTML
    anchor, and the file an HTML tag names by `src`, `srcset`, `data`, `href`,
    `xlink:href`, `poster` or `background`, in `text`. Targets are vault-relative or file-relative paths
    without the alias or heading."""
    links = []
    for m in WIKILINK_RE.finditer(text):
        target = m.group(1).split("|", 1)[0].rstrip("\\").split("#", 1)[0].strip()
        if target:
            links.append((m.group(0), target))
    for m in URI_RE.finditer(text):
        uri = m.group(0)
        query = parse_qs(urlsplit(uri).query)
        vault = (query.get("vault") or [""])[0]
        for key in ("file", "path"):
            for value in query.get(key, []):
                target = unquote(value).split("#", 1)[0]
                links.append((uri, "obsidian:%s:%s" % (vault, target) if key == "file" else target))
    for regex in (MDLINK_RE, REFDEF_RE):
        for m in regex.finditer(text):
            found = next((g for g in m.groups() if g is not None), "")
            for target in _link_forms(unquote(found.strip())):
                links.append((m.group(0).strip(), target))
    for tag in TAG_RE.finditer(text):
        name = tag.group(1).lower()
        for attr in ATTR_RE.finditer(tag.group(2)):
            key = attr.group(1).lower()
            found = next((g for g in attr.groups()[1:] if g is not None), "")
            value = html.unescape(found).strip().strip("\"'` ")
            if key not in LINK_ATTRS and len(re.sub(r"[^A-Za-z]", "", value)) < 3 and "/" not in value and "\\" not in value:
                continue                   # `data-edge-to="x"`, `[0]`: an attribute that is no address and holds no name
            values = [value]
            if key == "srcset":
                # A list: each URL, then an optional descriptor. A name may hold
                # a comma or a space, so each piece is read whole as well.
                pieces = [p.strip() for p in value.split(",") if p.strip()]
                values += pieces + [piece.split()[0] for piece in pieces]
            url = re.search(r"(?i)\burl\s*=\s*(.*)", value)
            if url:
                values.append(url.group(1).strip().strip("\"'` "))
            for n, one in enumerate(values):
                # As written: the attribute's value, or for a piece of a list the
                # piece, cut short, so the text kept grows with the list and not with
                # its square.
                shown = (found if n == 0 else one)[:200]
                for target in _link_forms(unquote(one)):
                    links.append(('<%s %s="%s">' % (name, key, shown), target))
    return links


def code_texts(text: str, limit: Optional[int] = MAX_CODE_PATH) -> List[Tuple[str, str]]:
    """(as written, what it holds) for every code span in `text`, whatever the
    length of its backtick run, and every line of every fenced block, opened
    with backticks or tildes, as CommonMark reads them."""
    out: List[Tuple[str, str]] = []
    para: List[str] = []

    def spans() -> None:
        # Each run of backticks opens a span that the next run of the same
        # length closes; a run with none after it is plain text. One pass
        # over the runs, each length's next run found by a pointer: linear
        # whatever the paragraph holds.
        block = "\n".join(para)
        para.clear()
        # Every run closes at its full length: a backslash escapes nothing
        # inside a code span, so `C:\` is whole. Only a run taken as an
        # opener loses a backtick to a backslash before it.
        runs = [(m.start(), m.end()) for m in BACKTICKS_RE.finditer(block)]
        by_length: Dict[int, List[int]] = {}
        for i, (start, end) in enumerate(runs):
            by_length.setdefault(end - start, []).append(i)
        pointer = {n: 0 for n in by_length}
        i = 0
        while i < len(runs):
            start, end = runs[i]
            if start and block[start - 1] == "\\":
                start += 1  # an escaped backtick is text; the rest of the run may still open
            n = end - start
            same = by_length.get(n, [])
            while n and pointer[n] < len(same) and same[pointer[n]] <= i:
                pointer[n] += 1
            if not n or pointer[n] == len(same):
                i += 1
                continue  # nothing closes it: plain text
            j = same[pointer[n]]
            body = block[end:runs[j][0]]
            if limit is None or len(body) <= limit:
                body = body.replace("\n", " ")
                if body.startswith(" ") and body.endswith(" ") and body.strip():
                    body = body[1:-1]
                out.append((" ".join(block[start:runs[j][1]].split()), body))
            i = j + 1

    fence = ""
    for line in text.split("\n"):
        if fence:
            if re.match(r"^ {0,3}%s{%d,}\s*$" % (re.escape(fence[0]), len(fence)), line):
                fence = ""
            elif line.strip():
                out.append(("`%s`" % line.strip(), line))
            continue
        m = FENCE_RE.match(line)
        if m and not (m.group(1)[0] == "`" and "`" in m.group(2)):
            spans()
            fence = m.group(1)
        elif not line.strip():
            spans()
        else:
            para.append(line)
    spans()
    return out


def _strip_md(parts: Tuple[str, ...]) -> Tuple[str, ...]:
    if parts and parts[-1].lower().endswith(".md"):
        parts = parts[:-1] + (parts[-1][:-3],)
    return parts


class PathIndex:
    """Files a link may point at, indexed once: by the last part of each path,
    for links matched the way Obsidian matches them, and by resolved path, for
    exact ones. A link then costs the few files that share its last part, not
    a pass over every file: thousands of notes stay seconds, not minutes.

    `places`, when given, names more paths a file is found at besides its
    own, such as where a wiki page stood before it faded (grade_places): a
    link to one of them lands on the file as a link to its own path does."""

    def __init__(self, ws: Workspace, candidates: Iterable[Path],
                 places: Optional[Callable[[Path], List[Path]]] = None):
        self.items = list(candidates)
        self.places = places
        self.by_last: Dict[str, List[Tuple[Tuple[str, ...], Path]]] = {}
        for c in self.items:
            for at in [c] + (places(c) if places else []):
                have = tuple(x.lower() for x in _strip_md(Path(rel(ws, at)).parts))
                if have:
                    self.by_last.setdefault(have[-1], []).append((have, c))
        self._exact: Optional[Dict[Path, List[Tuple[int, Path]]]] = None
        self.reach: Dict[Path, int] = {}  # a file matched by its tail only by a tail this long (project_index)

    def exact(self) -> Dict[Path, List[Tuple[int, Path]]]:
        """Resolved path -> (position, file); built on the first exact link."""
        if self._exact is None:
            self._exact = {}
            folders: Dict[Path, Path] = {}  # a place's folder, resolved once for every file in it
            for i, c in enumerate(self.items):
                try:
                    self._exact.setdefault(c.resolve(), []).append((i, c))
                    for at in self.places(c) if self.places else []:
                        if at.parent not in folders:
                            folders[at.parent] = at.parent.resolve()
                        self._exact.setdefault(folders[at.parent] / at.name, []).append((i, c))
                except (OSError, RuntimeError):
                    continue
        return self._exact


def resolve(ws: Workspace, source: Path, target: str, candidates) -> List[Path]:
    """Which of `candidates` (files, or a PathIndex of them) could `target`,
    written in `source`, point at?

    Absolute and ./ ../ paths resolve exactly. Everything else matches the way
    Obsidian does: a page whose path ends with the link's path.
    """
    index = candidates if isinstance(candidates, PathIndex) else PathIndex(ws, candidates)
    vault = None
    if target.startswith("obsidian:"):
        _, vault, target = target.split(":", 2)
    if target.startswith("~"):
        target = os.path.expanduser(target)
    if target.startswith("/") or target.startswith("./") or target.startswith("../"):
        base = Path(target) if target.startswith("/") else source.parent / target
        hits = _exact_hits(index, base)
        return hits or _anchored_hits(ws, index, target)
    parts = _strip_md(tuple(p for p in target.replace("\\", "/").split("/") if p and p != "."))
    if not parts:
        return []
    tries = [((vault,) + parts)] if vault else []
    tries.append(parts)
    for want in tries:
        want = tuple(x.lower() for x in want)
        hits = list(dict.fromkeys(c for have, c in index.by_last.get(want[-1], [])
                                  if len(have) >= len(want) and have[-len(want):] == want
                                  and len(want) >= index.reach.get(c, 0)))
        if hits:
            return hits
    return _anchored_hits(ws, index, target)


def _exact_hits(index: "PathIndex", base: Path) -> List[Path]:
    """The files of `index` at `base`, with or without `.md`."""
    try:
        exact = base.resolve()
    except (OSError, RuntimeError):
        return []
    forms = [exact, Path(str(exact) + ".md")]
    try:
        forms.append(exact.with_suffix(".md"))
    except ValueError:
        pass
    found: Dict[int, Path] = {}
    for form in forms:
        for i, c in index.exact().get(form, []):
            found[i] = c
    return [found[i] for i in sorted(found)]


def _anchored_hits(ws: Workspace, index: "PathIndex", target: str) -> List[Path]:
    """A path written from outside the workspace, such as one from the home
    folder or another machine's: read from wherever it names the workspace's
    own folder, or from `Zones/` or `Wikis/` on, as a path from the top."""
    parts = [p for p in target.replace("\\", "/").split("/") if p and p != "."]
    starts = [i + 1 for i, p in enumerate(parts) if p == ws.root.name]
    starts += [i for i, p in enumerate(parts) if p in ("Zones", "Wikis") and i > 0]
    found: List[Path] = []
    for start in starts:
        if start < len(parts):
            found += [h for h in _exact_hits(index, ws.root.joinpath(*parts[start:])) if h not in found]
    return found


# ---------------------------------------------------------------------------
# Settings
#
# System/garrick-checks.json switches on the checks that only some workspaces
# want, and holds what a check cannot know by itself. It is optional: without
# it every check runs as Garrick ships it. Every key is optional too.
# ---------------------------------------------------------------------------

SETTINGS = ("System", "garrick-checks.json")
SETTING_KINDS = {
    "word-budgets": dict,    # {"root": words, "other": words} for the AGENTS.md files
    "parent-links": list,    # zones whose notes each carry `parent:`, a link to their thread or hub
    "note-links": list,      # zones whose hub and thread notes name other notes as links, never as code
    "todo-labels": list,     # zones whose every open action opens with its thread's link
    "retired-skills": dict,  # retired skill -> the skill that does its job now
    "raw-accepted": dict,    # raw record -> the last commit in which a change to it was accepted
    "as-shipped": list,      # path prefixes of files Garrick ships that are never changed here
    "todo-expire-days": (int, dict),     # days an untriaged Todo line waits, or {zone: days}: the todo skill's
    "todo-inbox-order": (str, dict),     # "first-seen" or "thread", or {zone: either}: the todo skill's
    "todo-chase-days": (int, dict),      # days ahead a swept Waiting on line's ⏳ is set, 0 for none, or {zone: days}
    "todo-thread-cap": (int, dict),      # open lines a thread should hold at most, 0 for none, or {zone: n}: Distil's
    "memory": (str, list),   # the folder, or folders, where the assistant keeps a memory of its own
    "nurture-weights": dict,             # finding kind -> its weight in the context debt: nurture.py's
    "nurture-threshold": (int, float),   # the context debt over which the morning digest says so
}


def load_settings(root: Path) -> Tuple[dict, List[str]]:
    """(settings, problems). Settings of the wrong kind are left out, and a
    file that does not read gives none: the check then runs as shipped."""
    path = root.joinpath(*SETTINGS)
    if not path.is_file():
        return {}, []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return {}, ["does not read as JSON (%s); every check runs as shipped until it does" % exc]
    if not isinstance(data, dict):
        return {}, ["should hold one JSON object; every check runs as shipped until it does"]
    out, problems = {}, []
    for key, value in data.items():
        kind = SETTING_KINDS.get(key)
        if kind is None:
            problems.append("`%s` is not a setting; the ones there are: %s" % (key, ", ".join(SETTING_KINDS)))
        elif not isinstance(value, kind) or (list in (kind if isinstance(kind, tuple) else (kind,))
                                              and isinstance(value, list) and not all(isinstance(v, str) for v in value)):
            problems.append("`%s` should be %s" % (key, "a list of names" if kind is list else "an object" if kind is dict
                                                   else "a folder, or a list of folders" if list in kind
                                                   else "a number" if float in kind
                                                   else "a %s, or an object with one per zone" % ("number" if int in kind else "word")))
        else:
            out[key] = value
    return out, problems


def check_settings(ws: Workspace) -> List[Finding]:
    """The settings file reads, and what it names exists."""
    r = "/".join(SETTINGS)
    out = [Finding(ERROR, "settings", r, p, "The check settings cannot be read") for p in ws.settings_problems]
    zones = {z.name for z in ws.zones}
    for key in ("parent-links", "note-links", "todo-labels"):
        for name in ws.settings.get(key, []):
            if name not in zones:
                out.append(Finding(WARNING, "settings", r, "`%s` names zone %s, which has no folder under Zones/" % (key, name),
                                   "The check settings name a zone that does not exist"))
    budgets = ws.settings.get("word-budgets", {})
    for key, value in budgets.items():
        if key not in ("root", "other") or not isinstance(value, int) or value <= 0:
            out.append(Finding(WARNING, "settings", r,
                               "`word-budgets` takes `root` and `other`, each a number of words; `%s` is left out" % key,
                               "A word budget in the check settings cannot be read"))
    for folder in memory_folders(ws.root, ws.settings.get("memory") or []):
        if not folder.is_dir():
            out.append(Finding(WARNING, "settings", r,
                               "`memory` names %s, which is not a folder; no memory entry is checked there" % folder,
                               "The check settings name a memory folder that is not there"))
    for key in ("retired-skills", "raw-accepted"):
        for name, value in ws.settings.get(key, {}).items():
            if not isinstance(value, str) or not value.strip():
                out.append(Finding(WARNING, "settings", r, "`%s` gives %s no value" % (key, name),
                                   "A line in the check settings has no value"))
            elif key == "raw-accepted" and not COMMIT_RE.fullmatch(value.strip()):
                out.append(Finding(WARNING, "settings", r, "`raw-accepted` gives %s `%s`, which is not a commit; it is left out" % (name, value.strip()),
                                   "An accepted raw change does not name a commit"))
    return out


# ---------------------------------------------------------------------------
# Discovery
# ---------------------------------------------------------------------------

def discover(root: Path, cache: Optional[NoteCache] = None, light: bool = False) -> Workspace:
    """The workspace as the checks read it. `light` stops after the zones, the
    projects and the settings: the wiki pages and the meetings are not indexed,
    for a run over named paths that needs neither (run_path_checks, #412)."""
    ws = Workspace(root=root, context=load_context(root), cache=cache)
    ws.settings, ws.settings_problems = load_settings(root)
    ws.zones = visible_dirs(root / "Zones")
    for zone in ws.zones:
        for project in project_dirs(zone):
            ws.projects.append((project, note_frontmatter(ws, project / (project.name + ".md"))))
    # A project about the workspace itself may live in System/, in no zone.
    for folder in visible_dirs(root / "System"):
        fm = note_frontmatter(ws, folder / (folder.name + ".md"))
        if fm.get("type") == "project":
            ws.projects.append((folder, fm))
    if light:
        return ws
    wikis = root / "Wikis"
    if wikis.is_dir():
        for path in walk_files(wikis):
            if path.suffix.lower() == ".md":
                ws.wiki_files.append(path)
    # The meeting pages that faded too: a project must not use one across a
    # wall any more than a working one. Only the walls read them (is_faded).
    for sources in meeting_sources(root):
        if sources.is_dir():
            for page in sorted(sources.rglob("*.md")):
                ws.meetings[page] = meeting_view(ws, page, note_frontmatter(ws, page))
    # A Meetings question (#224) carries a conversation's material under its
    # zone and parties, as a page does, so the walls read it with the pages:
    # a project may not link or quote one across a wall, nor an unfinished one.
    for question in wiki_questions(root / "Wikis" / "Meetings"):
        ws.meetings[question] = meeting_view(ws, question, note_frontmatter(ws, question))
        ws.meeting_questions.add(question)
    # A raw answer (#224) is the question's parties' material too: whoever
    # may not see the question may not see what was said in answer to it.
    # A page that faded keeps its zone and parties, so a raw answer or a decision at any grade is read too.
    homes = [root / "Wikis" / "Meetings"] + [root / "Wikis" / "Meetings" / g for g in FADED]
    for home in homes:
        for answer in wiki_answers(home):
            ws.meetings[answer] = meeting_view(ws, answer, note_frontmatter(ws, answer))
            ws.meeting_questions.add(answer)
            ws.meeting_answers.add(answer)
    # A decision page (#224, point 5) carries its question's zone and parties
    # and is read as the question is: the walls hold it to those, not to a
    # `party:` of its own.
    for home in homes:
        for decision in wiki_decisions(home):
            ws.meetings[decision] = meeting_view(ws, decision, note_frontmatter(ws, decision))
            ws.meeting_questions.add(decision)
            ws.meeting_decisions.add(decision)
    return ws


def meeting_index(ws: Workspace) -> "PathIndex":
    """The meeting pages, indexed for links: each at its own place and at the
    places it stands at in the other grades (grade_places), so that a link
    written before it faded, or before it woke, still lands on it (#297)."""
    return PathIndex(ws, ws.meetings, lambda page: grade_places(ws, page))


def meeting_sources(root: Path) -> List[Path]:
    """The folders that hold meeting pages: the working one, then the faded."""
    meetings = root / "Wikis" / "Meetings"
    return [meetings / "wiki" / "sources"] + [meetings / grade / "wiki" / "sources" for grade in FADED]


# Where a wiki keeps the questions only the user can answer (#224): one file
# each, `questions/<YYMMDD> - <slug>.md`, beside raw/ and wiki/ and in neither,
# since a question is neither the record nor a page, and changes as it is answered.
WIKI_QUESTIONS = "questions"


def wiki_questions(wiki: Path) -> List[Path]:
    """The question files of one wiki, at any depth, found as meeting pages
    are (discover()): every `.md` under `questions/`, whatever its name, so
    a question moved into a subfolder or renamed is still read by the walls."""
    folder = wiki / WIKI_QUESTIONS
    if not folder.is_dir():
        return []
    return sorted(f for f in folder.rglob("*.md") if f.is_file())


# A question answered is a raw record first (#224): the user's words, filed
# word for word in raw/answers/ beside the other raw records, never edited.
WIKI_ANSWERS = ("raw", "answers")


def wiki_answers(wiki: Path) -> List[Path]:
    """The raw answers of one wiki, at any depth under raw/answers/, found as
    the questions are: every `.md` there, whatever its name."""
    folder = wiki.joinpath(*WIKI_ANSWERS)
    if not folder.is_dir():
        return []
    return sorted(f for f in folder.rglob("*.md") if f.is_file())


# A decision (#224, point 5): the user's answer settled, as a page of the
# Meetings wiki, `wiki/decisions/<YYMMDD> - <slug>.md`. Its `zone:` and
# `parties:` are its question's, copied and never widened.
WIKI_DECISIONS = ("wiki", "decisions")


def wiki_decisions(wiki: Path) -> List[Path]:
    """The decision pages of one wiki, at any depth under wiki/decisions/."""
    folder = wiki.joinpath(*WIKI_DECISIONS)
    if not folder.is_dir():
        return []
    return sorted(f for f in folder.rglob("*.md") if f.is_file())


def meeting_noun(ws: Workspace, page: Path, kind: str = "meeting") -> str:
    """How a finding names a file the walls read in the Meetings wiki: an
    answer for a raw answer and a question for a question file (#224),
    `kind` for a meeting page."""
    if page in ws.meeting_answers:
        return "reply"
    if ws.page_names is not None and page in ws.page_names.kinds:
        return ws.page_names.kinds[page]
    if page in ws.meeting_decisions:
        return "decision"
    return "question" if page in ws.meeting_questions else kind


# ---------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------


# Instruction files route and point; they do not restate. Past a budget, an
# AGENTS.md is carrying something that belongs in the file it points to.
ROOT_INSTRUCTIONS = ("AGENTS.md", "System/rules.md", "System/context.md")
# The workspace's own text for the root ones, beside Garrick's (see local_file).
ROOT_LOCALS = ("AGENTS.local.md", "System/rules.local.md")
WORD_BUDGET_ROOT = 800
WORD_BUDGET_OTHER = 1000
# System/rules.md is loaded into every session, on every request. Procedure
# that only one kind of request needs belongs in the skill that runs it.
RULES_CHAR_BUDGET = 8000
# So is System/context.md (#653): the people and the heard names are in System/names.md, read when a name needs them.
CONTEXT_CHAR_BUDGET = 8000
COPY_MIN_CHARS = 80
# The heading under which the update's split leaves what it could not place.
SPLIT_REVIEW_RE = re.compile(r"^## From your earlier .+, to review\s*$")


def local_beside(ws: Workspace, path: Path) -> Optional[Path]:
    """The local file beside one of Garrick's instruction files, or None for
    any other file."""
    r = rel(ws, path)
    return ws.root / local_file(r) if is_instruction_file(r) else None


def instruction_files(ws: Workspace) -> List[Path]:
    """Every instruction file there is: Garrick's, the context, and the local
    file beside each of Garrick's."""
    files = [ws.root / p for p in ROOT_INSTRUCTIONS]
    files += [z / "AGENTS.md" for z in ws.zones]
    files += [ws.root / "Wikis" / "AGENTS.md"]
    wikis = ws.root / "Wikis"
    if wikis.is_dir():
        files += sorted(w / "AGENTS.md" for w in wikis.iterdir() if w.is_dir() and not w.name.startswith("."))
    files += [local for local in (local_beside(ws, f) for f in list(files)) if local is not None]
    return [f for f in files if f.is_file()]


def text_blocks(text: str) -> List[str]:
    """A Markdown text as its blocks: each bullet or numbered list, table and
    paragraph, split at blank lines and where one kind gives way to another."""
    blocks, current, kind = [], [], None
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            if current:
                blocks.append("\n".join(current))
            current, kind = [], None
            continue
        this = "table" if stripped.startswith("|") else "list" if re.match(r"(?:[-*+]|\d+[.)])\s", stripped) \
            else "heading" if stripped.startswith("#") else "text"
        if kind == "list" and this == "text" and line[:1].isspace():
            this = "list"                    # an item carried on to the next line
        if current and this != kind:
            blocks.append("\n".join(current))
            current = []
        current.append(line)
        kind = this
    if current:
        blocks.append("\n".join(current))
    return blocks


def check_instructions(ws: Workspace) -> List[Finding]:
    """An AGENTS.md that grows, a sentence copied between instruction files, or a
    hand-kept list of skills that no longer matches the folder: each one drifts."""
    out = []
    # Every repository opens with an AGENTS.md: the root, and each wiki. The
    # zones are checked with the rest of a zone.
    wikis = ws.root / "Wikis"
    needed = [ws.root] + ([wikis] if (wikis / ".git").exists() else [])
    needed += [w for w in visible_dirs(wikis) if w.name in ("Meetings", "Knowledge") or (w / ".git").exists()]
    for folder in needed:
        if not (folder / "AGENTS.md").is_file():
            where = rel(ws, folder) if folder != ws.root else "the workspace root"
            out.append(Finding(ERROR, "instructions", rel(ws, folder / "AGENTS.md"),
                               "missing; an assistant started in %s gets no instructions" % where,
                               "An instruction file is missing"))
    files = instruction_files(ws)
    texts = {f: f.read_text(encoding="utf-8", errors="replace") for f in files}
    budgets = ws.settings.get("word-budgets", {})
    for f, text in texts.items():
        if f.name not in ("AGENTS.md", "AGENTS.local.md"):
            continue
        budget = WORD_BUDGET_ROOT if f.parent == ws.root else WORD_BUDGET_OTHER
        wanted = budgets.get("root" if f.parent == ws.root else "other")
        if isinstance(wanted, int) and wanted > 0:
            budget = wanted
        words = len(text.split())
        if words > budget:
            out.append(Finding(WARNING, "instructions", rel(ws, f),
                               "%d words, over its %d: move what it restates back to the file it points to" % (words, budget),
                               "An instruction file has grown past its budget"))
    rules_file = ws.root / "System" / "rules.md"
    if rules_file in texts and len(texts[rules_file]) > RULES_CHAR_BUDGET:
        out.append(Finding(WARNING, "instructions", rel(ws, rules_file),
                           "%d characters, above the %d it is allowed: it is loaded into every session, so move a "
                           "procedure only one kind of request needs into the skill that runs it" % (
                               len(texts[rules_file]), RULES_CHAR_BUDGET),
                           "The rules file has grown past its budget"))
    # The same sentence in two files, one of them at the root: one is a copy.
    # Zone and wiki files may share boilerplate, since each stands alone in its own repository,
    # and so may the local files over the line the split opens each one with.
    root_files = {ws.root / p for p in ROOT_INSTRUCTIONS + ROOT_LOCALS + ("Wikis/AGENTS.md", "Wikis/AGENTS.local.md")}

    def copy_norm(line: str) -> str:
        return re.sub(r"\s+", " ", re.sub(r"^\s*(?:[-*>]|\d+\.)\s*", "", line)).strip().lower()

    header = copy_norm(LOCAL_HEADER)
    seen: Dict[str, set] = {}
    for f, text in texts.items():
        for line in text.splitlines():
            norm = copy_norm(line)
            if len(norm) >= COPY_MIN_CHARS and not norm.startswith(("|", "```")) and norm != header:
                seen.setdefault(norm, set()).add(f)
    for norm, where in sorted(seen.items()):
        if len(where) > 1 and where & root_files:
            names = " and ".join(sorted(rel(ws, w) for w in where))
            out.append(Finding(WARNING, "instructions", names,
                               "the same text in both: \"%s…\"; keep it in one and point from the other" % norm[:60],
                               "Two instruction files say the same thing"))
    # A list of skills names every one of them. A list is several names in
    # one block (one bullet list, one table, one paragraph); names spread over
    # separate sentences each point at one procedure, and are pointers.
    # Garrick's file and the local file beside it are read together.
    skills = {p.parent.name for p in (ws.root / "System" / "skills").glob("*/SKILL.md")}
    for f, text in texts.items():
        if f.name.endswith(".local.md"):
            continue  # read with the file it sits beside
        pair = [g for g in (f, local_beside(ws, f)) if g is not None and g in texts]
        listing = []
        named = set()
        for g in pair:
            for block in text_blocks(texts[g]):
                in_block = {s for s in skills if "`%s`" % s in block}
                if len(in_block) >= 3 and g not in listing:
                    listing.append(g)
        if listing:                             # a list, and every name the pair gives, wherever it stands
            named = {s for s in skills if any("`%s`" % s in texts[g] for g in pair)}
        if named and named != skills:
            out.append(Finding(WARNING, "instructions", " and ".join(rel(ws, g) for g in listing),
                               "lists skills but not %s; list the folder instead of naming them" % ", ".join(sorted(skills - named)),
                               "An instruction file lists skills that no longer match the folder"))
    # A zone's instructions that name its projects' hub notes name every one
    # of them, and only notes that exist: its AGENTS.md and AGENTS.local.md together.
    for zone in ws.zones:
        pair = [g for g in (zone / "AGENTS.md", zone / "AGENTS.local.md") if texts.get(g)]
        if not pair:
            continue
        projects = [p.name for p in project_dirs(zone) if (p / (p.name + ".md")).is_file()]
        listed = [name for g in pair for name in re.findall(r"`([^`/]+)/[^`]*\.md`", texts[g])]
        if not any(name in projects for name in listed):
            continue  # this zone keeps no list of its projects
        lister = next(g for g in reversed(pair) if any(n in projects for n in re.findall(r"`([^`/]+)/[^`]*\.md`", texts[g])))
        for name in projects:
            if name not in listed:
                out.append(Finding(WARNING, "instructions", rel(ws, lister),
                                   "lists project hub notes but not %s/%s.md; list the folder instead of naming them" % (name, name),
                                   "The %s instructions list projects that no longer match the folder" % zone.name))
        for f in pair:
            for m in re.finditer(r"`([^`/]+/[^`]*\.md)`", texts[f]):
                path = m.group(1)
                if path.split("/")[0] in {"..", "System", "Zones", "Wikis"} | {z.name for z in ws.zones}:
                    continue  # a path from another folder, not one of this zone's notes
                if not (zone / path).exists():
                    out.append(Finding(WARNING, "instructions", rel(ws, f), "lists %s, which does not exist" % path,
                                       "The %s instructions name a note that is not there" % zone.name))
    out += split_findings(ws, texts)
    return out


def split_findings(ws: Workspace, texts: Dict[Path, str]) -> List[Finding]:
    """Garrick's instruction files stay as shipped, and the workspace's own
    text lives in the local file beside each. One that differs from what
    Garrick shipped, a local file Garrick's file does not point to, and
    passages a split left to settle."""
    out = []
    files = read_version(ws.root).get("files")
    for f, text in texts.items():
        local = local_beside(ws, f)
        if local is None:
            continue
        r = rel(ws, f)
        want = files.get(r) if isinstance(files, dict) else None
        if isinstance(want, str):
            try:
                changed = fingerprint(f) != want
            except OSError:
                changed = False
            if changed:
                out.append(Finding(WARNING, "instructions", r,
                                   "differs from what Garrick shipped; Garrick's instruction files stay as shipped, so "
                                   "put your own text in %s. The update's split moves it there and puts Garrick's "
                                   "back (say \"update Garrick\")" % rel(ws, local),
                                   "One of Garrick's instruction files was changed here"))
        if local in texts and local.name not in text:
            out.append(Finding(WARNING, "instructions", rel(ws, local),
                               "%s does not point to it, so an assistant may never read it; update Garrick, "
                               "whose %s does" % (r, f.name),
                               "A local instruction file is not pointed to"))
    for f, text in texts.items():
        if not f.name.endswith(".local.md"):
            continue
        lines = text.splitlines()
        at = next((i for i, line in enumerate(lines) if SPLIT_REVIEW_RE.match(line)), None)
        if at is None:
            continue
        end = next((i for i in range(at + 1, len(lines)) if re.match(r"^#{1,2} ", lines[i])), len(lines))
        n = sum(1 for line in lines[at + 1:end] if re.match(r"^### \d+\. ", line))
        out.append(Finding(WARNING, "instructions", rel(ws, f),
                           "still holds %s from the split to settle, under \"%s\"; take them one at a time with "
                           "your assistant (say \"finish the update\")" % (
                               "%d passage%s" % (n, "" if n == 1 else "s") if n else "passages", lines[at][3:].strip()),
                           "The split left passages to settle"))
    return out


def check_placeholders(ws: Workspace, only: Optional[List[Path]] = None) -> List[Finding]:
    """Installer placeholders left unfilled, in a file's name or its text.
    Files git ignores are not the install's: a package's own templates may
    hold the same marks. Nor is a Garrick checkout kept in a project, whose
    templates hold them by design (set_apart). With `only`, those files and
    no others, left out by the same rules.

    Each name is said in a code span, so a note that keeps the message is not
    read as unfinished (#875). In a finished install, one whose version stamp
    lists the files Garrick wrote, a Markdown note the person wrote is a
    warning: it may quote a placeholder. Anything Garrick writes keeps the
    error: a file the stamp lists, one the installer leaves unlisted, an
    instruction file, anything under System/, and a placeholder in a file's
    name. With no stamp, or one that does not read, every file keeps it."""
    import garrick_lib as _gl
    out = []
    apart = set_apart(ws)
    written = read_version(ws.root).get("files")
    finished = isinstance(written, dict) and bool(written)
    garricks = set(written) | set(_gl.UNLISTED) if finished else set()
    if only is None:
        files = walk_files(ws.root, apart)
    else:
        files = [f for f in only if f.is_file() and f not in apart and not (apart & set(f.parents))]
    for path in files:
        if is_template_path(ws, path) or is_generated(ws, path):
            continue
        if rel(ws, path) == "/".join(VERSION_STAMP):
            continue    # it lists the templates' files, whose names hold placeholders by design
        where = rel(ws, path)
        in_name = PLACEHOLDER_RE.findall(where)
        found = list(in_name)
        in_front = []
        if path.suffix.lower() in TEXT_SUFFIXES or path.suffix == "":
            text = read_text(path)
            if text and path.suffix.lower() in (".md", ".markdown"):
                head = re.match(r"---[ \t]*\r?\n(.*?)(?:^---[ \t]*\r?$|\Z)", text, re.S | re.M)
                in_front = PLACEHOLDER_RE.findall(head.group(1)) if head else []    # nobody quotes a message there (M4)
                text = CODE_RE.sub("", text)     # a note may quote a placeholder as code
            if text:
                found += PLACEHOLDER_RE.findall(text)
        if found:
            names = ", ".join("`%s`" % n for n in sorted(set(found)))
            persons = (finished and not in_name and not in_front and path.suffix.lower() in (".md", ".markdown")
                       and where not in garricks and not is_instruction_file(where) and not where.startswith("System/"))
            if persons:
                several = len(set(found)) > 1
                out.append(Finding(WARNING, "placeholders", where,
                                   ("holds installer placeholders (%s) in a note of yours; if they are quoted, put them in backticks"
                                    if several else
                                    "holds an installer placeholder (%s) in a note of yours; if it is quoted, put it in backticks")
                                   % names, "A note holds an installer placeholder"))
            else:
                out.append(Finding(ERROR, "placeholders", where,
                                   "unfilled %s; the install did not finish" % names,
                                   "A file still holds installer placeholders"))
    return out


# What a section the checks cannot read leaves undone, said after its fix.
CONTEXT_EFFECT = {
    "people": "; until then the wall check sees no one's name",
    "parties": "; until then no wall can be checked",
    "aliases": "; until then no heard name resolves",
    "zones": "; until then no zone folder is checked against it",
}


def context_budget_finding(text: str, path: str, moved: bool) -> Finding:
    """System/context.md is loaded into every session (#653): above its budget, name the section that grew."""
    sizes = {}
    heading = "the opening"
    for line in text.splitlines(keepends=True):
        if line.startswith("## "):
            heading = line[3:].strip()
        sizes[heading] = sizes.get(heading, 0) + len(line)
    biggest, size = max(sizes.items(), key=lambda kv: kv[1])
    move = ""
    if biggest in ("People", "Aliases") and not moved:
        move = "; the update moves People and Aliases to System/names.md on your yes"
    elif biggest == "Parties":
        move = "; shorten its What it is column"
    return Finding(WARNING, "context", path,
                   "%d characters, above the %d it is allowed: it is loaded into every session. The section that grew "
                   "most is %s, with %d characters%s" % (len(text), CONTEXT_CHAR_BUDGET, biggest, size, move),
                   "The context file has grown past its budget")


def check_context(ws: Workspace) -> List[Finding]:
    out = []
    ctx_path = "System/context.md"
    if not (ws.root / ctx_path).is_file():
        return [Finding(ERROR, "context", ctx_path, "missing; walls and aliases cannot be read", "The context file is missing")]
    parties = ws.context["parties"]
    unread = set()
    for name, (shown, _) in CONTEXT_TABLES.items():
        seen = ws.context.get("tables", {}).get(name)
        if not seen:
            continue
        title = name.capitalize()
        wanted = ", ".join(shown)
        if seen["text"] and not seen["table"]:
            unread.add(name)
            out.append(Finding(ERROR, "context", ctx_path,
                               "%s is written as prose or a list; the checks cannot read anything in it. "
                               "Make it a table: %s%s" % (title, wanted, CONTEXT_EFFECT.get(name, "")),
                               "The %s section of the context file is not a table" % title))
        elif seen["missing"]:
            out.append(Finding(WARNING, "context", ctx_path,
                               "the %s table has no %s column; it needs %s" % (
                                   title, " or ".join(c.capitalize() for c in seen["missing"]), wanted),
                               "The %s table is missing a column" % title))
    text = read_text(ws.root / ctx_path) or ""
    if re.search(r"(?m)^## Walls\s*$", text):
        out.append(Finding(WARNING, "context", ctx_path,
                           "a Walls table is still there, and nothing reads it; the Walled column of the Zones table holds the policy. "
                           "Take the section out",
                           "A Walls table is left in the context file"))
    if not parties and "parties" not in unread:
        out.append(Finding(WARNING, "context", ctx_path, "the Parties table is empty; no wall can be checked",
                           "The Parties table is empty"))
    if not ws.context["pending"]:
        for zone, flag in sorted(ws.context["zone_flags"].items()):
            if flag not in ("yes", "no"):
                out.append(Finding(WARNING, "context", ctx_path,
                                   "zone %s has no `yes` or `no` in Walled; it is read as walled" % zone,
                                   "The %s zone has no Walled flag" % zone))
    zone_names = {z.name for z in ws.zones}
    for tag, entry in sorted(parties.items()):
        z = entry.get("zone", "").strip()
        if z and zone_names and z not in zone_names:
            out.append(Finding(WARNING, "context", ctx_path,
                               "party `%s` belongs to zone %s, which has no folder under Zones/" % (tag, z),
                               "Party %s belongs to a zone that does not exist" % entry.get("party", tag)))
    owners: Dict[str, List[str]] = {}
    for tag, entry in sorted(parties.items()):
        for domain in entry.get("domains", []):
            owners.setdefault(domain, []).append(tag)
            name = entry.get("party") or tag
            if is_webmail(domain):
                out.append(Finding(WARNING, "context", ctx_path,
                                   "%s is listed for %s, but personal webmail never names a party; take it out" % (domain, name),
                                   "A webmail domain is listed for %s" % name))
            elif not is_domain(domain):
                out.append(Finding(WARNING, "context", ctx_path, "%r in %s's Domains is not a mail domain" % (domain, name),
                                   "A domain listed for %s is not a mail domain" % name))
    for domain, tags in sorted(owners.items()):
        if len(tags) > 1:
            out.append(Finding(WARNING, "context", ctx_path,
                               "%s is listed for %s; mail from it will always be asked about" % (domain, " and ".join(tags)),
                               "One domain is listed for two parties"))
    for person in ws.context["people"]:
        if person["party"] and person["party"] not in parties:
            out.append(Finding(WARNING, "context", ctx_path,
                               "%s belongs to `%s`, which is not a tag in Parties" % (person["name"], person["party"]),
                               "%s belongs to an unknown party" % person["name"]))
    if "none" in parties:
        out.append(Finding(ERROR, "context", ctx_path,
                           "the Parties table has a row for `none`, which is reserved: it says a page is nobody's, "
                           "so it is never a party's tag; take the row out",
                           "The Parties table defines the reserved tag none"))
    listed = set(ws.context["zones"])
    for zone in ws.zones:
        if listed and zone.name not in listed:
            out.append(Finding(WARNING, "context", ctx_path, "zone %s is not in the Zones table" % zone.name,
                               "The %s zone is missing from the context file" % zone.name))
    names_text = read_text(ws.root / "System" / "names.md") or "" if ws.context.get("names_file") else ""
    if len(text) > CONTEXT_CHAR_BUDGET:
        out.append(context_budget_finding(text, ctx_path, bool(names_text)))
    if not re.search(r"(?m)^## Aliases\s*$", text + "\n" + names_text):
        out.append(Finding(WARNING, "context", ctx_path,
                           "no `## Aliases` table (| Heard | Means |); names that arrive mangled by dictation have nothing to match",
                           "The context file has no aliases table"))
    return out


ORIGIN_FIX = "add `source:` (user, file:<path> or inbound:<raw path>) and `created:` (YYYY-MM-DD) to its frontmatter"
INBOUND_FIX = ("its only source is inbound, and nothing that came in from outside stands as a belief until a person "
               "confirms it: ask, then add `user` to its source, or delete it")


def wiki_repos(ws: Workspace) -> List[Path]:
    """The wikis that are a git repository of their own: `Wikis/` and each
    wiki under it with a `.git` folder (#340)."""
    wikis = ws.root / "Wikis"
    return [w for w in [wikis] + visible_dirs(wikis) if (w / ".git").is_dir()]


# What marks the history of Garrick's copy of a piece of work's files, kept
# in the project's Files/ folder (#189, the status extra's work_files.py).
GARRICK_HISTORY = "garrick-history"


def project_repos(ws: Workspace) -> List[Tuple[Path, Path, dict]]:
    """(repository, its project, the project's hub frontmatter) for every git
    repository inside a project: a product's code, a site, a book. Each is
    found at its top; nothing below one is looked in."""
    out = []
    for project, pfm in ws.projects:
        for folder, dirs, _ in os.walk(project):
            here = Path(folder)
            keep = []
            for d in sorted(dirs):
                if d in SKIP_DIRS or d.startswith("."):
                    continue
                if (here / d / ".git" / GARRICK_HISTORY).is_file():
                    continue            # Garrick's own copy of a work's files (#189): never pushed, no hook to guard it
                if (here / d / ".git").exists():
                    out.append((here / d, project, pfm))
                else:
                    keep.append(d)
            dirs[:] = keep
    return out


OUTSIDE_FINDER_ID = "local.garrick.status.finder"


MODEL_VERSION_RE = re.compile(r"\d")
VENDORED = "VENDORED.md"


def skill_repos(ws: Workspace) -> List[Path]:
    """The folders an assistant's session can start in and look up from for
    skills: the root, each zone, and the wikis' repository or repositories."""
    wikis = ws.root / "Wikis"
    out = [ws.root] + list(ws.zones)
    out += [w for w in [wikis] + visible_dirs(wikis) if (w / ".git").exists()]
    return out


def _same(a: Path, b: Path) -> bool:
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False


def check_skills(ws: Workspace) -> List[Finding]:
    """Both assistants find every skill in System/skills from wherever a
    session starts, through the repository's skill link or the user's own;
    a retired skill stays retired; a skill names a model by tier, not version;
    a skill copied from elsewhere names the commit it came from."""
    out = []
    folder = ws.root / "System" / "skills"
    skills = sorted(p.parent.name for p in folder.glob("*/SKILL.md"))
    home = Path.home()
    for repo in skill_repos(ws):
        where = rel(ws, repo) if repo != ws.root else "the workspace root"
        for f in SKILL_FOLDERS:
            missing = [s for s in skills
                       if not (_same(repo / f / "skills" / s, folder / s) or _same(home / f / "skills" / s, folder / s))]
            if missing:
                out.append(Finding(WARNING, "skills", rel(ws, repo / f / "skills"),
                                   "a session started in %s finds no %s; link `%s/skills` to System/skills"
                                   % (where, ", ".join(missing), f),
                                   "An assistant cannot find some skills"))
        # A repository with skills of its own shows the same ones to both assistants.
        seen = [{p.name for p in (repo / f / "skills").iterdir() if (p / "SKILL.md").is_file()}
                if (repo / f / "skills").is_dir() else None for f in SKILL_FOLDERS]
        if all(s is not None for s in seen) and len({frozenset(s) for s in seen}) > 1:
            only = sorted(set.union(*seen) - set.intersection(*seen))
            out.append(Finding(WARNING, "skills", rel(ws, repo),
                               "%s show different skills (only in one: %s); point one at the other"
                               % (" and ".join("`%s/skills`" % f for f in SKILL_FOLDERS), ", ".join(only)),
                               "The two assistants see different skills"))
    retired = {k: v for k, v in ws.settings.get("retired-skills", {}).items() if isinstance(v, str)}
    if retired:
        live = [ws.root / p for p in ROOT_INSTRUCTIONS + ROOT_LOCALS] + [z / n for z in ws.zones
                                                                           for n in ("AGENTS.md", "AGENTS.local.md")]
        for sub in ("skills", "templates", "tools"):
            live += [p for p in walk_files(ws.root / "System" / sub) if p.suffix in (".md", ".py", ".sh")]
        texts = [(p, read_text(p) or "") for p in live if p.is_file()]
        for name, by in sorted(retired.items()):
            if (folder / name).exists():
                out.append(Finding(ERROR, "skills", rel(ws, folder / name),
                                   "is back; it was retired for `%s`" % by, "A retired skill is back"))
            for f in SKILL_FOLDERS:
                link = home / f / "skills" / name
                if os.path.lexists(link):
                    out.append(Finding(WARNING, "skills", str(link),
                                       "still links the retired skill %s; remove the link" % name,
                                       "A retired skill is still linked"))
            pattern = re.compile(r"(?<![\w-])%s(?![\w-])" % re.escape(name))
            for p, text in texts:
                hit = next((i for i, line in enumerate(text.splitlines(), 1)
                            if pattern.search(line) and "retired" not in line.lower()), None)
                if hit:
                    out.append(Finding(WARNING, "skills", "%s:%d" % (rel(ws, p), hit),
                                       "still sends work to `%s`, which was retired; point it at `%s`" % (name, by),
                                       "An instruction still names a retired skill"))
    for s in skills:
        model = parse_frontmatter(folder / s / "SKILL.md").get("model")
        if isinstance(model, str) and MODEL_VERSION_RE.search(model):
            out.append(Finding(WARNING, "skills", "System/skills/%s/SKILL.md" % s,
                               "`model` is %s, a version; name a tier, such as sonnet or opus, so the skill "
                               "follows each new release" % model,
                               "The %s skill is pinned to one model version" % s))
        vendored = folder / s / VENDORED
        if vendored.is_file() and not re.search(r"Commit:\s*`?[0-9a-f]{7,40}\b", read_text(vendored) or ""):
            out.append(Finding(WARNING, "skills", rel(ws, vendored),
                               "names no source commit (`Commit: <hash>`); without it nobody can tell what to update from",
                               "A copied skill does not say where it came from"))
    return out


MIXED_PAPERS = "is one job, but the thread"


# A Resume here block as the thread template leaves it: its date and table
# cells still hold the template's <angle-bracket> prompts.
# The labels of its table's rows, as the thread template ships them.
RESUME_LABELS = ("Live artifact", "Rebuild with", "Next action", "Keep in mind", "Waiting on", "Deadline")
RESUME_HEAD_RE = re.compile(r"(?mi)^###[ \t]+Resume here[ \t]*$")


# ---------------------------------------------------------------------------
# Links
# ---------------------------------------------------------------------------


# live_files(), the walk that says which files of a zone are notes, comes from
# garrick_lib: the status page's Todo card reads a zone through it too.


def zone_notes(ws: Workspace, zone: Optional[Path] = None) -> List[Tuple[Path, str]]:
    """(note, text) for every live Markdown note in the zones, read once, or
    in one zone. What waits in a zone's Inbox/ is not a note yet."""
    if ws.zone_notes is None:
        ws.zone_notes = []
        for z in ws.zones:
            for path in live_files(z):
                if path.suffix.lower() == ".md" and path.relative_to(z).parts[0] != INBOX:
                    ws.zone_notes.append((path, read_text(path) or ""))
    if zone is None:
        return ws.zone_notes
    return [(p, t) for p, t in ws.zone_notes if zone in p.parents]


def under_folder(ws: Workspace, path: Path, parts) -> bool:
    """Is `path` at or below the wiki folder `parts`, as git names it, with
    every part compared in any case and Unicode form (#340)?"""
    home = _fold_parts(lexical_folder(ws, parts).parts)
    here = _fold_parts(path.parts)
    return len(here) >= len(home) and here[:len(home)] == home


def _fold_parts(parts) -> Tuple[str, ...]:
    return tuple(unicodedata.normalize("NFC", str(x)).casefold() for x in parts)


def lexical_folder(ws: Workspace, parts) -> Path:
    """A wiki folder by its path as git names it: the folder above resolved,
    the folder itself not, so a symbolic link in its place is still found
    there."""
    folder = ws.root.joinpath(*parts)
    return folder.parent.resolve() / folder.name


# ---------------------------------------------------------------------------
# Walls
#
# Detectors, all deterministic, on every text file inside a project:
#   links   a link, an embed or a path to a file, or to a Meetings page, of another walled zone;
#   copies  a staged file that is a whole copy of a file of another walled zone;
#   quotes  eight words shared with a file or Meetings page of another walled zone.
# No name is read. A finding names the file and the zone, never the text it matched:
# the report must not itself carry what the wall kept out.
# ---------------------------------------------------------------------------


# The blocks of combining marks: what NFKD splits off a letter as its accent.
COMBINING_RE = re.compile("[\u0300-\u036f\u1ab0-\u1aff\u1dc0-\u1dff\u20d0-\u20ff\ufe20-\ufe2f]")


def words(text: str) -> List[str]:
    """Lower-case words: accents dropped, `&` read as "and", punctuation gone."""
    text = text.replace("&", " and ")
    if not text.isascii():  # plain ASCII has no accents to drop
        text = COMBINING_RE.sub("", unicodedata.normalize("NFKD", text))
    return re.findall(r"[a-z0-9]+", text.lower())


def body_of(text: str) -> str:
    """Text without its frontmatter."""
    if text.startswith("---"):
        m = re.match(r"---[^\n]*\n.*?\n(?:---|\.\.\.)\r?(?:\n|$)", text, re.S)
        if m:
            return text[m.end():]
    return text


# Each word as a number that is the same in every run of the check, unlike
# Python's own hash of a string, so the commit check can keep a file's runs of
# words from one commit to the next (see NoteCache). Sixty bits: Python hashes
# a number that size as itself.
WORD_IDS: Dict[str, int] = {}


def checkouts(ws: Workspace) -> List[Path]:
    """Every Garrick checkout inside a project, each found at its top, with
    nothing below one looked in. A project is where one is kept, and a project
    is where it counts: the walls are checked on a project's files, and a
    commit made inside the checkout is checked as that project's."""
    if ws.checkouts is None:
        found: List[Path] = []
        for project, _ in ws.projects:
            if is_checkout(project):
                found.append(project)
                continue
            for folder, dirs, _ in os.walk(project):
                here = Path(folder)
                keep = []
                for d in sorted(dirs):
                    if d in SKIP_DIRS:
                        continue
                    if is_checkout(here / d):
                        found.append(here / d)
                    else:
                        keep.append(d)
                dirs[:] = keep
        ws.checkouts = found
    return ws.checkouts


# The fields of a meeting page that name its raw record.
RAW_FIELDS = ("raw", "transcript")


def raw_homes(ws: Workspace) -> List[Path]:
    """The Meetings wiki's raw folders: raw/, and the one beside each grade
    of faded pages, where a record goes with its page."""
    meetings = ws.root / "Wikis" / "Meetings"
    return [meetings / home for home in RAW_HOMES]


def raw_records(ws: Workspace) -> Dict[str, List[Path]]:
    """Every file under the Meetings raw/, and under the raw folders of its
    faded pages, at any depth, by stem; raw/inbox/ is not filed yet. In staged
    mode, a record deleted from disk but still in git counts too."""
    if ws.raw_records is not None:
        return ws.raw_records
    homes = raw_homes(ws)
    inbox = homes[0] / "inbox"
    found = set()
    for raw in homes:
        if raw.is_dir():
            for folder, dirs, files in os.walk(raw):
                here = Path(folder)
                dirs[:] = sorted(d for d in dirs if not d.startswith(".") and here / d != inbox)
                found |= {here / f for f in files if not f.startswith(".")}
        found |= {p for p in ws.git_view if raw in p.parents and inbox not in p.parents and p != inbox}
    index: Dict[str, List[Path]] = {}
    for p in sorted(found):
        index.setdefault(p.stem, []).append(p)
    ws.raw_records = index
    return index


def meeting_raws(ws: Workspace, page: Path, fm: dict) -> List[Path]:
    """The raw records behind a meeting page. A `raw` (or `transcript`) link
    with a path names one record exactly, at any depth under raw/, or under
    the raw folder of a grade of faded pages (`dormant/raw/`), with or without
    its extension. A bare name, and the page's own slug, find the records of
    that name directly in a raw folder, and only when there are none there,
    in its subfolders: a record in a subfolder is never claimed by a page
    whose link names another. A Meetings question claims none: the record
    that raised it is its `origin:`, which belongs to the page filed from it,
    under that page's parties."""
    if page in ws.meeting_questions:
        return []
    homes = raw_homes(ws)
    index = raw_records(ws)
    found, stems = set(), set()
    linked = False

    def under(p: Path) -> str:
        """`p`'s path inside the raw folder that holds it."""
        return next(p.relative_to(h).as_posix() for h in homes if h in p.parents)

    for key in RAW_FIELDS:
        for value in as_list(fm.get(key)):
            target = value.strip().strip("[]").split("|", 1)[0].split("#", 1)[0].strip()
            if not target:
                continue
            linked = True
            inside = target
            for prefix in ("Wikis/Meetings/", "Meetings/"):
                if inside.startswith(prefix):
                    inside = inside[len(prefix):]
                    break
            home = next((h for h in RAW_HOMES if inside.startswith(h + "/")), None)
            pathed = home is not None or target.startswith(("Meetings/raw/", "Wikis/Meetings/raw/"))
            tail = inside[len(home) + 1:] if home else target
            if "/" in tail or pathed:
                exact = {p for p in index.get(Path(tail).stem, []) if under(p) in
                         (tail, Path(tail).with_suffix("").as_posix()) or Path(under(p)).with_suffix("").as_posix() == tail}
                found |= exact
                if not exact and "/" not in tail:
                    stems.add(Path(tail).stem)
            else:
                stems.add(Path(tail).stem)
    if not linked:
        stems.add(page.stem)
    for stem in stems:
        candidates = index.get(stem, [])
        top = [p for p in candidates if p.parent in homes]
        found |= set(top or candidates)
    return sorted(found)


def finished(fm: dict) -> bool:
    """A meeting page with the field the walls read."""
    return bool(fm.get("zone"))


# What separates one candidate path from the next in a code line: white space,
# quotes, brackets, pipes, redirects, separators and `=`. A path with a space
# in it is read as a run of words (below), or as a quoted string.


def project_index(ws: Workspace) -> "PathIndex":
    """Every file of every project, indexed for links once a run, with the
    project each belongs to. What git ignores counts: a link into a walled
    project lands there whether or not git keeps the file. But a path to an
    ignored file matches it by its tail only when the tail reaches the
    project's folder: a copy, a worktree or a build kept in a project holds
    files such as `System/rules.md`, and a path in another note that only ends
    the same way does not point into it. A Garrick checkout kept in a project
    does not count: it is Garrick's shipped files, not the project's notes
    (set_apart). In staged mode, a file deleted from disk but still in git
    counts too."""
    if ws.project_links is None:
        owner: Dict[Path, Path] = {}
        skip = set(checkouts(ws))
        hidden = ignored(ws)
        reach: Dict[Path, int] = {}
        for project, _ in ws.projects:
            for path in walk_files(project, skip, nested=True):
                owner.setdefault(path, project)
                if hidden and (path in hidden or any(up in hidden for up in path.parents)):
                    reach[path] = len(path.relative_to(project.parent).parts)   # the project's folder and on (#399)
            for path in sorted(p for p in ws.git_view if project in p.parents and not p.exists()):
                owner.setdefault(path, project)
        ws.project_files = owner
        ws.project_links = PathIndex(ws, owner)
        ws.project_links.reach = reach
    return ws.project_links


# What may follow a folder's name without being part of a longer name, and what
# ends a path written in a note: white space, a quote, a closing bracket, a
# comma and the like. Anything else after a folder and its slash is part of a
# longer path.
# The folders every project has by Garrick's layout. Written without the
# project's name, one means the note's own project, whether or not that
# project has made it yet.
# The folders an assistant's harness keeps in any project (`.claude/settings.json`, `.agents/skills`). Written
# relative, first, they too mean the note's own project, whoever else holds one (#423).


# The top folders of an operating system: a path written from one leads out of the workspace, unless it passes
# through the workspace's own folder or its Zones/ or Wikis/.
# The folders a home folder holds by the operating system's own layout. `~/Harbour` could be a folder of the
# workspace written from the home folder, so it is still read by its names; `~/Library` cannot.


# Paths every project holds by Garrick's own layout: written by themselves they
# name no project, whoever else holds one.


# What a path under a harness folder may name without naming a subject: the files and folders the harness itself defines.


def vaults_of(ws: Workspace, path: Path) -> List[Path]:
    """Every Obsidian vault a note can be read in: each folder at or above
    it, up to the workspace's top, that holds a `.obsidian` folder. Garrick
    makes none; the user opens the workspace, `Wikis/` or a zone as a vault,
    and may open more than one. With none opened yet, the workspace's top,
    the widest a vault can be."""
    found = []
    for folder in path.parents:
        if (folder / ".obsidian").is_dir():
            found.append(folder)
        if folder == ws.root or ws.root not in folder.parents:
            break
    return found or [ws.root]


def _nfc(name: str) -> str:
    return unicodedata.normalize("NFC", name).lower()


def vault_files(ws: Workspace, vault: Path) -> Dict[str, List[str]]:
    """The files Obsidian indexes in a vault, by lower-cased file name, each
    as its path in the vault: everything outside hidden folders, nested
    repositories, Garrick checkouts, `node_modules` and `dist` included, as
    Obsidian does. In staged mode, a file deleted from disk but still in git
    counts too."""
    if vault not in ws.vault_files:
        by_name: Dict[str, List[str]] = {}

        def add(path: Path) -> None:
            try:
                by_name.setdefault(path.name.lower(), []).append(path.relative_to(vault).as_posix())
                if not path.name.isascii():         # the disk may spell an accent in two characters and a note in one
                    by_name.setdefault("/" + _nfc(path.name), []).append(path.relative_to(vault).as_posix())
            except ValueError:
                pass

        for dirpath, dirnames, filenames in os.walk(vault):
            dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
            for name in sorted(filenames):
                if not name.startswith("."):
                    add(Path(dirpath) / name)
        for path in ws.git_view:
            if not path.exists():
                add(path)
        ws.vault_files[vault] = by_name
    return ws.vault_files[vault]


def obsidian_dest(ws: Workspace, vault: Path, source: Path, linkpath: str) -> List[Path]:
    """The file a link opens in `vault`, as Obsidian's own resolution
    (getLinkpathDest) finds it: `./` and `../` from the note's folder; else
    the files of the link's name, lower-cased, with `.md` added when the name
    has no dot; one alone wins; else one whose path in the vault is the link
    exactly; else those whose path ends with the link, as plain text, those
    under the note's folder first, as a plain prefix, then each group by
    length, shortest first. All the files tied for first are returned: which
    of them Obsidian takes is not known, so each counts."""
    linkpath = linkpath.replace("\\", "/")
    if linkpath.startswith(("./", "../")):
        base = Path(os.path.normpath(str(source.parent / linkpath)))
        return [f for f in (base, Path(str(base) + ".md")) if f.is_file() or f in ws.git_view][:1]
    name = linkpath.rsplit("/", 1)[-1].lower()
    if "." in name:
        # As written first, then as a note: `[[Sizing v1.2]]` is `Sizing v1.2.md`.
        return _dest(ws, vault, source, name, linkpath.lower()) or \
            _dest(ws, vault, source, name + ".md", linkpath.lower() + ".md")
    return _dest(ws, vault, source, name + ".md", linkpath.lower() + ".md")


def _dest(ws: Workspace, vault: Path, source: Path, name: str, want: str) -> List[Path]:
    """obsidian_dest's lookup, for one form of the link's name."""
    found, same = vault_files(ws, vault).get(name, []), str.lower
    if not found and not name.isascii():
        found, same, want = vault_files(ws, vault).get("/" + _nfc(name), []), _nfc, _nfc(want)
    if len(found) == 1:
        return [vault / found[0]]
    exact = [f for f in found if same(f) == want.lstrip("/")]
    if exact:
        return [vault / exact[0]]
    found = [f for f in found if same(f).endswith(want)]
    if not found:
        return []
    try:
        folder = source.parent.relative_to(vault).as_posix()
    except ValueError:
        folder = ""
    folder = "" if folder == "." else folder.lower()
    best = min((not f.lower().startswith(folder), len(f)) for f in found)
    return [vault / f for f in found if (not f.lower().startswith(folder), len(f)) == best]


def path_dests(ws: Workspace, target: str) -> List[Path]:
    """The files a path from the top of the disk, or from the home folder,
    names in the workspace: the path itself when it is inside the workspace,
    else read from where it reaches the workspace's folder, `Zones/` or
    `Wikis/` (_anchored_hits). A few lookups, no index: an export full of
    site-relative links must not hold a commit."""
    path = Path(os.path.normpath(os.path.expanduser(target)))
    forms = [path, Path(str(path) + ".md")]
    root = ws.root.resolve()
    found = []
    for form in forms:
        try:
            inside = form == ws.root or ws.root in form.parents or root in form.resolve().parents
        except (OSError, RuntimeError):
            inside = False
        if inside and (form.is_file() or form in ws.git_view):
            found.append(form)
    if found:
        return found[:1]
    parts = [p for p in path.as_posix().split("/") if p]
    starts = [i + 1 for i, p in enumerate(parts) if p == ws.root.name]
    starts += [i for i, p in enumerate(parts) if p in ("Zones", "Wikis") and i > 0]
    for start in starts:
        base = ws.root.joinpath(*parts[start:]) if start < len(parts) else None
        for form in ([base, Path(str(base) + ".md")] if base else []):
            if form.is_file() or form in ws.git_view:
                found.append(form)
    return found


def hidden_dests(ws: Workspace, source: Path, project: Path, target: str) -> List[Path]:
    """The files in a hidden folder (`.Quay/x`) a link names by its path. Obsidian opens none, but whoever follows
    the path does, so the walls read it: from the note's folder, the project's, its zone's and the workspace's."""
    if target.startswith("obsidian:"):
        target = target.split(":", 2)[2]
    written = target.split("#")[0].split("|")[0].replace("\\", "/")
    parts = [x for x in written.split("/") if x not in ("", ".")]
    if not parts or ".." in parts or not any(x.startswith(".") for x in parts):
        return []
    out = []
    for base in (source.parent, project, project.parent, ws.root, ws.root / "Zones"):
        for name in (written.lstrip("/"), written.lstrip("/") + ".md"):
            cand = base / name
            try:
                if cand.is_file() and ws.root / "Zones" in cand.parents and cand not in out:
                    out.append(cand)
            except OSError:
                continue
    return out


def link_dests(ws: Workspace, source: Path, target: str) -> List[Path]:
    """Every file a link may open: Obsidian's pick in each vault the note is
    in (obsidian_dest), and, for a path from the top or from outside the
    workspace, the file it names (resolve)."""
    out: List[Path] = []
    if target.startswith("obsidian:"):
        _, _, target = target.split(":", 2)
    if target.startswith(("/", "~")):
        out += path_dests(ws, target)
        target = target.lstrip("/")
    for vault in vaults_of(ws, source):
        out += [d for d in obsidian_dest(ws, vault, source, target) if d not in out]
    return out


# ---------------------------------------------------------------------------
# What a note points at
# ---------------------------------------------------------------------------
#
# A token is a reference only when the vault resolves it, and nothing is read as
# anything else (docs/principles.md, One memory, walled use). Four rules: a link
# that resolves (link_references); a token that is the exact path of a file
# (reference_tokens, exact_files); eight words in a row shared with a file of
# another walled zone (runs).
# A glob, a folder, a bare word and a path with an entity or an escape in it
# resolve to nothing, so they are text.

LINK_ATTRS = {"href", "src", "srcset", "data", "xlink:href", "poster", "background", "action", "cite", "longdesc"}


AUTOLINK_RE = re.compile(r"<([A-Za-z][A-Za-z0-9+.-]*:[^<>\s]*)>")


# Quotes are found as shared runs of SHINGLE consecutive words, after lower-
# casing and dropping punctuation. Eight words is long enough that ordinary
# prose rarely repeats a run by chance, and short enough to catch a lifted
# sentence or a quoted commitment. A run also needs MIN_CONTENT_WORDS words that
# are not STOPWORDS, so stock phrases made of little words ("let me know if you
# have any questions") never count, while numbers, names and terms do.
SHINGLE = 8


MIN_CONTENT_WORDS = 4


STOPWORDS = frozenset("""
a about after all also am an and any are as at be because been before being but by can could did do does
doing don done for from get got had has have having he her here him his how i if in into is it its just
know let like me more most my no not now of off on one only or our out over re s she so some such t than
that the their them then there these they this those through to too up us very want was we well were what
when where which while who why will with would yes yet you your ll ve d m okay ok right yeah think going
go see say said really thing things thanks thank good
""".split())


VTT_TIMING_RE = re.compile(r"(?m)^\s*(?:WEBVTT.*|\d+|[\d:.]+\s*-->.*)\s*$")


VTT_TAG_RE = re.compile(r"<[^>\n]*>")


# What a browser never shows: comments, styles and scripts; then the tags,
# with their names and attributes.
HTML_HIDDEN_RE = re.compile(r"<!--.*?-->|<(script|style)\b[^>]*>.*?</\1\s*>", re.S | re.I)


HTML_TAG_RE = re.compile(r"</?[A-Za-z!?][^>]*>")


def html_text(text: str) -> str:
    """An HTML page as a reader sees it: no comments, styles or scripts, no
    tags or attributes, and entities read as the characters they stand for.
    Two pages built from one slide template share their code, not wording."""
    return html.unescape(HTML_TAG_RE.sub(" ", HTML_HIDDEN_RE.sub(" ", text)))


def transcript_text(path: Path, text: str) -> str:
    """A file as the words that were said or written: a transcript without
    its timings and voice tags, so a sentence split across two cues still
    reads as one run of words; a saved mail as its subject and text, decoded
    from however the message was encoded; an HTML page as its visible text."""
    if path.suffix.lower() in (".html", ".htm"):
        text = html_text(text)
    elif path.suffix.lower() == ".vtt":
        text = VTT_TAG_RE.sub(" ", VTT_TIMING_RE.sub(" ", text))
    elif path.suffix.lower() == ".eml":
        try:
            mail = parse_mail_bytes(text.encode("utf-8", errors="replace"), ".eml")
            text = mail["subject"] + "\n" + mail["body"]
        except Exception:  # an unreadable message still counts as its raw text
            pass
    return text


# Dates are not content either. Two notes written on the same day share "24
# September 2026" and the words around it by chance, so month and day names,
# years and the days of a month do not count toward MIN_CONTENT_WORDS.
CALENDAR = frozenset("""
january february march april june july august september october november december
jan feb mar apr jun jul aug sep sept oct nov dec
monday tuesday wednesday thursday friday saturday sunday
""".split())


def is_content(token: str) -> bool:
    if token in STOPWORDS or token in CALENDAR:
        return False
    return not (token.isdigit() and (len(token) <= 2 or (len(token) == 4 and token[:2] in ("19", "20"))))


def word_id(token: str) -> int:
    found = WORD_IDS.get(token)
    if found is None:
        found = WORD_IDS[token] = int.from_bytes(hashlib.blake2b(token.encode(), digest_size=8).digest(), "big") >> 4
    return found


def shingles(tokens: List[str]) -> Iterable[int]:
    """A hash for each run of SHINGLE words that carries enough content words."""
    content = [is_content(t) for t in tokens]
    known = WORD_IDS.get
    ids = [known(t) or word_id(t) for t in tokens]
    for i in range(len(tokens) - SHINGLE + 1):
        if sum(content[i:i + SHINGLE]) >= MIN_CONTENT_WORDS:
            yield hash(tuple(ids[i:i + SHINGLE]))


# A system path is not wording (#721). Every Mac with a browser installed holds its install path word for word, so two
# files that name it share eight words and no thought. The edge is this and no wider. A run of words is left out only
# when all of its SHINGLE words come from one token that is a whole path, as SYSTEM_PATH_RE reads it. A token is a
# whole path when it starts at a `/` or `~/` that opens the token (the start of the text, or after a space, a quote, a bracket, `=`, `:`, `,` or
# `;`, never after a letter), each of its parts is a system folder of the fixed list below, in its exact case, or one
# application bundle `Name.app` of one to three plain words (a word is letters and digits only, one token of words(),
# so a hyphen or an underscore ends the name and the token is wording), and if the path goes on inside the bundle, it is
# `Contents`, or `Contents/MacOS/Name` with the bundle's own name again, and it ends at the end of the text, a space or
# a closing mark. Any other part, a user's name, a word, a folder of Windows, a backslash, a relative path, an address,
# makes the whole token wording as it was. A run that holds one word outside such tokens is counted as it was, however
# it is spelled; so is a run that crosses from one path to the next (0.88.0, 0.89.1): a sentence that holds `app` and
# system folder words can be written as several paths in a row, a list of folders or the same bundle twice. Only a run
# that lies inside one path goes. A name is at most three words, so a run of eight inside one path holds at least two
# words that are not free: `app`, `contents`, `macos` or a system folder. A quote of eight words of a note cannot sit
# in it. Only these runs are left out of the index and of the file read, on both sides. The reference rules read paths
# as before (#424, #436).
SYSTEM_FOLDERS = ("Applications", "Library", "System", "Users", "Volumes", "Utilities", "Frameworks", "Resources",
                  "usr", "local", "bin", "sbin", "lib", "opt", "etc", "var", "tmp", "private", "share", "Homebrew",
                  "homebrew", "Cellar")
_APP_WORD = r"[A-Za-z0-9]+"
SYSTEM_PATH_RE = re.compile(
    r"(?<![^\s\"'`(\[<=:,;{])~?(?=/)"
    r"(?:/(?:%s))*"
    r"(?:/(?P<app>%s(?: %s){0,2})\.app(?:/Contents(?:/MacOS/(?P=app))?)?)?"
    r"/?(?=[\s\"'`)\]>,;:.!?}]|$)" % ("|".join(SYSTEM_FOLDERS), _APP_WORD, _APP_WORD))


def path_words(text: str) -> Tuple[List[str], List[Optional[int]]]:
    """words(text), and for each word where it comes from: None for a word outside a whole system path (see
    SYSTEM_PATH_RE), else the number of the path token it comes from."""
    if "/" not in text:
        found = words(text)
        return found, [None] * len(found)
    tokens: List[str] = []
    marks: List[Optional[int]] = []
    last = 0
    number = 0
    for m in SYSTEM_PATH_RE.finditer(text):
        if m.end() == m.start():
            continue
        for part, mark in ((text[last:m.start()], None), (m.group(0), number)):
            found = words(part)
            tokens += found
            marks += [mark] * len(found)
        number += 1
        last = m.end()
    found = words(text[last:])
    return tokens + found, marks + [None] * len(found)


def _inside_one_path(marks: List[Optional[int]]) -> bool:
    """True when every mark comes from the same path token."""
    return marks[0] is not None and all(mark == marks[0] for mark in marks)


def wording_shingles(text: str) -> Iterable[int]:
    """shingles(words(text)), without the runs that lie wholly inside one system path (see path_words)."""
    tokens, marks = path_words(text)
    if all(mark is None for mark in marks):
        yield from shingles(tokens)
        return
    content = [is_content(t) for t in tokens]
    ids = [word_id(t) for t in tokens]
    for i in range(len(tokens) - SHINGLE + 1):
        if sum(content[i:i + SHINGLE]) >= MIN_CONTENT_WORDS and not _inside_one_path(marks[i:i + SHINGLE]):
            yield hash(tuple(ids[i:i + SHINGLE]))


HEADING_RE = re.compile(r"(?m)^ {0,3}#{1,6}[ \t].*$")


# The header row of a published ledger's table, as System/templates/published.md
# ships it and drift.py reads it. Its words are the ledger's structure, as a
# heading's are, and the separator row under it holds no words, so without a
# break a run would cross from the header into the first row's date cell and
# two walled ledgers dated alike would read as quoting each other (#221). Only
# this exact header is a break: the header of any other table is not.
LEDGER_HEADER_RE = re.compile(r"(?mi)^[ \t]*\|[ \t]*date[ \t]*\|[ \t]*file[ \t]*\|[ \t]*destination[ \t]*\|"
                              r"[ \t]*recipients[ \t]*\|[ \t]*authoritative[ \t]*\|[ \t]*$")


# Where no run of words crosses: a Markdown heading, or a ledger's header row.
STRUCTURE_RE = re.compile(r"(?mi)%s|%s" % (HEADING_RE.pattern[4:], LEDGER_HEADER_RE.pattern[5:]))


# What a template holds that is structure and not wording: it does not count toward a run (#498). The thread
# template is in every thread note by design, so two notes in two walled zones that open with its labels, and
# with an entry's date and the few words a first entry usually says, shared eight words made of that structure
# and a stock phrase, and each could pass only by rewording a line that was correct as written. Three things carry
# no weight when the eight are counted, and the run goes on across them, so the material words on both sides of
# one still add up, and a log of short dated entries copied across two walled zones is refused as before:
#   - a line identical to a line of a template under System/templates/ (read with whitespace made plain);
#   - a bold label at the start of a line whose text is a bold label that a template holds, matched by its
#     literal text, with a real date where the template writes a date (`<D Month YYYY>`, a DATE placeholder in double braces); a label that
#     holds any other placeholder is never matched, and no label is matched by the shape of a placeholder;
#   - the bold date that opens a dated entry, `**10 November 2026.**` or `**2026-11-10:**`, by a strict date
#     pattern: a placeholder such as `**<D Month YYYY>.**` or `**<date>.**` is not a date, and a bold opener
#     that is not a date is read as the words it holds.
# Headings stay breaks, as they were: a run never crosses one, and a template heading's words are common wording.
_MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
REAL_DATE = r"(?:(?:0?[1-9]|[12][0-9]|3[01]) (?:%s) [12][0-9]{3}|[12][0-9]{3}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12][0-9]|3[01]))" % _MONTHS
# The bold date that opens a line: the punctuation may sit inside the bold or just after it.
ENTRY_DATE_RE = re.compile(r"(?m)^ {0,3}\*\*%s[.:]?\*\*[.:]?" % REAL_DATE)
BOLD_OPENER_RE = re.compile(r"^ {0,3}\*\*([^*\n]+)\*\*")
LABEL_PLACEHOLDER_RE = re.compile(r"<[^<>\n]*>|\{\{[^{}\n]*\}\}")
DATE_PLACEHOLDER_RE = re.compile(r"(?i)^(?:<[^<>\n]*(?:D Month YYYY|YYYY-MM-DD|date)[^<>\n]*>|\{\{DATE\}\})$")


class TemplateStructure:
    """The lines and bold labels of the templates under System/templates/ that do not count toward a run."""

    def __init__(self, lines: Iterable[str] = (), labels: Iterable[str] = ()):
        self.lines = frozenset(lines)
        self.labels = tuple(sorted(set(labels)))
        self.label_re = re.compile("|".join("(?:%s)" % l for l in self.labels)) if self.labels else None
        self.fingerprint = hashlib.sha256("\0".join(sorted(self.lines) + list(self.labels)).encode("utf-8")).hexdigest()

    @classmethod
    def empty(cls) -> "TemplateStructure":
        return cls()

    @classmethod
    def read(cls, folder: Path) -> "TemplateStructure":
        """The structure of every text file under `folder`; empty when it cannot be read (the words then count as before)."""
        lines, labels = set(), set()
        try:
            files = list(walk_files(folder)) if folder.is_dir() else []
        except OSError:
            return cls()
        for path in files:
            if path.suffix.lower() not in (".md", ".markdown", ".txt"):
                continue
            try:
                text = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            for raw in text.splitlines():
                norm = " ".join(raw.split())
                if not norm:
                    continue
                lines.add(norm)
                m = BOLD_OPENER_RE.match(norm)
                if m:
                    label = cls.label_pattern(m.group(1))
                    if label:
                        labels.add(label)
        return cls(lines, labels)

    @staticmethod
    def literal(text: str) -> str:
        """`text` as a pattern that matches it as written, any run of spaces as any run of spaces."""
        return r"\s+".join(re.escape(w) for w in re.split(r" +", text))

    @staticmethod
    def label_pattern(inner: str) -> Optional[str]:
        """The pattern for a template's bold label, from its literal text: a date placeholder reads as a real date
        and any other placeholder makes the label unmatched. None when it cannot be matched."""
        parts, last = [], 0
        for m in LABEL_PLACEHOLDER_RE.finditer(inner):
            if not DATE_PLACEHOLDER_RE.match(m.group(0)):
                return None
            parts.append(TemplateStructure.literal(inner[last:m.start()]))
            parts.append(REAL_DATE)
            last = m.end()
        parts.append(TemplateStructure.literal(inner[last:]))
        return r"^ {0,3}\*\*[ \t]*%s[ \t]*\*\*" % "".join(parts).strip()

    def strip(self, text: str) -> str:
        """`text` without the words that carry no weight: each line identical to a template line is left empty, and
        the bold label or the bold date that opens a line is cut off it, the rest of the line staying."""
        out = []
        for line in text.split("\n"):
            if self.lines and " ".join(line.split()) in self.lines:
                out.append("")
                continue
            m = ENTRY_DATE_RE.match(line) or (self.label_re.match(line) if self.label_re else None)
            out.append(line[m.end():] if m else line)
        return "\n".join(out)


def template_structure(ws: "Workspace") -> TemplateStructure:
    """The structure of the workspace's installed templates, read once."""
    if ws.structure is None:
        ws.structure = TemplateStructure.read(ws.root.joinpath(*TEMPLATES))
    return ws.structure


def material(text: str, structure: Optional[TemplateStructure]) -> str:
    """`text` as the run counts it: the template's structure and an entry's date cut out (see TemplateStructure).
    With no structure, as a shared file or a template is read, the text as it stands."""
    return text if structure is None else structure.strip(text)


# What `scaffold.py checkpoint` writes around a person's items, exactly as
# render_checkpoint() writes it: the opening marker, with its stamp, base and
# key, the line under it, which carries the generated time and CHECKPOINT_SAID,
# and the closing marker. No shared file holds that sentence, so two
# checkpoints in walled projects read as quoting each other on it alone (#225).
# These lines are not read at all, and an item is read as its own words, after
# its kind and before its id. Only the exact shapes the tool writes, none with
# room for a word of anyone's, and only inside a block that opens with the one
# marker and closes with the other: a line shaped like them anywhere else, or
# with anything more in it, is wording like any other.
CHECKPOINT_STAMP = r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:[+-]\d{2}:\d{2}(?::\d{2})?)?"


CHECKPOINT_WRITTEN_OPEN_RE = re.compile(
    r"(?m)^<!-- garrick-checkpoint at=%s base=(?:[0-9a-f]{12}|-) key=[0-9a-f]{12} -->[ \t]*$" % CHECKPOINT_STAMP)


CHECKPOINT_WRITTEN_CLOSE_RE = re.compile(r"(?m)^<!-- /garrick-checkpoint -->[ \t]*$")


# The months as said_time() says them, so this line can never disagree with it.
_SAID_MONTHS = "|".join(said_time("2026-%02d-01T00:00:00" % month).split()[3] for month in range(1, 13))


CHECKPOINT_WRITTEN_SAID_RE = re.compile(
    r"^%s\d{2}:\d{2} on \d{1,2} (?:%s) \d{4}\.\*\* %s[ \t]*$"
    % (re.escape(CHECKPOINT_UNCONFIRMED), _SAID_MONTHS, re.escape(CHECKPOINT_SAID)))


# An item, with the id checkpoint_id() gives its kind: the stem alone for the
# kinds a block holds one of, the stem and a number for the rest.
CHECKPOINT_ITEM_RE = re.compile(
    r"(?m)^- (?:%s)[ \t]*$" % "|".join(
        r"\*\*%s\*\*(?P<item_%s>[^\n]*?)<!-- %s -->" % (re.escape(label), kind,
                                                       re.escape(stem) if kind in CHECKPOINT_ONE
                                                       else re.escape(stem) + r"[1-9][0-9]*")
        for kind, label, stem in CHECKPOINT_KINDS))


def checkpoint_spans(text: str) -> List[Tuple[int, int]]:
    """Where each checkpoint block written by the tool sits in `text`: from
    the first byte of its opening marker to the byte after its closing one.
    An opening marker with no closing one after it, or another opening marker
    before it, is no block."""
    spans: List[Tuple[int, int]] = []
    for head in CHECKPOINT_WRITTEN_OPEN_RE.finditer(text):
        if spans and head.start() < spans[-1][1]:
            continue
        close = CHECKPOINT_WRITTEN_CLOSE_RE.search(text, head.end())
        if close is None:
            break
        if CHECKPOINT_WRITTEN_OPEN_RE.search(text, head.end(), close.start()):
            continue                  # the next opening marker is the block's, if any
        spans.append((head.start(), close.end()))
    return spans


# A row of the table in a Resume here block, by the label the thread template
# gives it. The labels are the template's structure, as a heading is, and the
# cells under them are often short and common ("Nothing to rebuild", a Next
# action that opens with the owner's name), so a run that took in one row's
# cell and the next row's label read two walled thread notes as quoting each
# other on wording no shared file holds (#262). Each such row is a break: its
# label is not read, and its cell is read with whatever follows it up to the
# next row's label, so a run is still found inside one cell or running on below it. Only these exact labels, and only between a
# `### Resume here` heading and the rule that closes its block: any other
# table, or a row below the rule, runs into the next line as it stands.
RESUME_ROW_RE = re.compile(r"(?m)^[ \t]*\|[ \t]*(?:%s)[ \t]*\|(?P<cell>[^\n]*)$"
                           % "|".join(re.escape(label) for label in RESUME_LABELS))


# The rule under a Resume here block's table, where the block ends (see resume_block).
RESUME_RULE_RE = re.compile(r"(?m)^[ \t]*---[ \t]*$")


WEB_RE = re.compile(r"\b[a-z][a-z0-9+.-]*://\S+", re.I)


MDLINK_LABEL_RE = re.compile(r"\[([^\[\]\n]*)\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)")


def without_link_targets(text: str, shared: Optional[Callable[[str], bool]] = None) -> str:
    """`text` as a reader sees it: a wikilink reduced to its alias, a Markdown
    link to its text, an address to nothing. Where a link points is not
    wording; the link check reads it, and two notes that point at the same
    page share no words by doing so. With `shared`, which says whether a
    link's target is a shared file, a link to one loses its text too: it is
    the title of a page every side reads, so two notes that list the same
    Knowledge pages share no words by doing so either."""
    def wikilink(m) -> str:
        target, bar, alias = m.group(1).partition("|")
        if not bar or (shared and shared(target.rstrip("\\").split("#", 1)[0].strip())):
            return " "
        return " %s " % alias

    text = WIKILINK_RE.sub(wikilink, text)
    if shared:
        text = MDLINK_LABEL_RE.sub(lambda m: " " if shared(m.group(2)) else m.group(0), text)
    return WEB_RE.sub(" ", MDLINK_RE.sub("] ", text))


def runs(text: str, shared: Optional[Callable[[str], bool]] = None, structure: Optional[TemplateStructure] = None) -> set:
    """Every shingle of `text`, links reduced to the words a reader sees (see
    without_link_targets), and no run crossing a Markdown heading: the
    headings of a note are its template's structure ("State of play", "Resume
    here"), and the words either side of one were not written as one sentence.
    A published ledger's header row is a break in the same way (see
    LEDGER_HEADER_RE); what its rows hold is read like any other text. So is
    each row of a Resume here table (see RESUME_ROW_RE), read as its cell
    alone. So is a checkpoint block the tool wrote (see
    CHECKPOINT_WRITTEN_OPEN_RE): its markers and the line under the opening
    one are never read, each of its items is read without its kind and its
    id, and any other line in it is read as it stands. What a template holds as
    structure and an entry's date carry no weight, and the run goes on across
    them (see TemplateStructure)."""
    text = without_link_targets(text, shared)
    out: set = set()
    last = 0
    for start, end in checkpoint_spans(text):
        out.update(_runs_between_breaks(text[last:start], structure=structure))
        out.update(_checkpoint_runs(text[start:end], structure))
        last = end
    out.update(_runs_between_breaks(text[last:], structure=structure))
    return out


def _runs_between_breaks(text: str, resume_rows: bool = True, structure: Optional[TemplateStructure] = None) -> set:
    """The shingles of `text`, none crossing a heading or a ledger's header,
    nor, with `resume_rows`, a row of the table under a Resume here heading."""
    out: set = set()
    last = 0
    under_resume = False
    for m in STRUCTURE_RE.finditer(text):
        before = text[last:m.start()]
        out.update(_resume_runs(before, structure) if under_resume else wording_shingles(material(before, structure)))
        out.update(wording_shingles(m.group(0)))
        last = m.end()
        under_resume = resume_rows and RESUME_HEAD_RE.match(m.group(0)) is not None
    rest = text[last:]
    out.update(_resume_runs(rest, structure) if under_resume else wording_shingles(material(rest, structure)))
    return out


def _resume_runs(text: str, structure: Optional[TemplateStructure] = None) -> set:
    """The shingles of what stands under a `### Resume here` heading, up to
    the next break: no run crosses into a row of its table above the rule
    that closes the block, and no label is read. A cell runs on into what
    follows it, up to the next row's label, so a line that goes on below a
    cell, or the text under the table, is read with the cell it continues."""
    rule = RESUME_RULE_RE.search(text)
    stop = rule.start() if rule else len(text)
    out: set = set()
    last = 0
    for m in RESUME_ROW_RE.finditer(text, 0, stop):
        out.update(wording_shingles(material(text[last:m.start()], structure)))
        # A row that is the template's own, cell and all, carries no weight: its words are skipped, not joined to
        # the entry below the table (the label is cut off the cell, so the line test needs the whole line).
        last = m.end() if structure is not None and " ".join(m.group(0).split()) in structure.lines else m.start("cell")
    out.update(wording_shingles(material(text[last:], structure)))
    return out


def _checkpoint_runs(block: str, structure: Optional[TemplateStructure] = None) -> set:
    """The shingles of one checkpoint block, from its opening marker to its
    closing one. The two markers and the line straight under the opening one
    are not read; an item is read as its own words; anything else is read."""
    lines = block.split("\n")
    body = lines[1:-1]
    if body and CHECKPOINT_WRITTEN_SAID_RE.match(body[0]):
        body = body[1:]
    text = "\n".join(body)
    out: set = set()
    last = 0
    for m in CHECKPOINT_ITEM_RE.finditer(text):
        out.update(_runs_between_breaks(text[last:m.start()], resume_rows=False, structure=structure))
        out.update(wording_shingles(next(g for g in m.groups() if g is not None)))
        last = m.end()
    out.update(_runs_between_breaks(text[last:], resume_rows=False, structure=structure))
    return out


@dataclass
class QuoteIndex:
    """Where each run of words was said or written, and which runs are common.

    `owners` maps a shingle to what holds it: meeting pages, finished or not,
    whose page or raw record has it, the text files of every project, and
    every zone's own files (`own`).
    `tags` gives each project file the party tags it is written for, and
    `project` its project, or for a zone's own file its zone. `common` holds the shingles that also appear in one
    of the shared files (SHARED_FILES, SHARED_FOLDERS), which every side reads,
    so repeating one is never evidence of a leak; `common_beyond_knowledge`
    the ones found in a shared file outside the Knowledge wiki. `widespread`
    holds the shingles so many files or zones hold that they are stock wording
    (#549); a QuoteIndex made without it counts nothing as widespread."""
    owners: Dict[int, set]
    common: set
    common_beyond_knowledge: set = field(default_factory=set)
    tags: Dict[Path, frozenset] = field(default_factory=dict)
    project: Dict[Path, Path] = field(default_factory=dict)
    widespread: set = field(default_factory=set)   # see widespread_runs; empty when the index could not count
    own: set = field(default_factory=set)          # the owners that are a zone's own files: evidence, and never a clearance


# The files every side reads, whose wording is common rather than a leak: the
# instruction files, the rules and the context, the skills, templates and
# tools, and the Knowledge wiki, which holds published material. A list, not
# "System/ and whatever is in it": an interview record, a page a tool rebuilds
# into System/generated/ or a note dropped into System/ can carry what one
# party said, and would then exempt whatever it repeats from the wall check.
# The local file beside an instruction file is read with it, by every side.
# The changelog and the docs are there for the same reason: they are Garrick's
# published release notes and documentation, so a note that describes a
# Garrick feature tends to borrow their wording, on whichever side of a wall
# it sits.
SHARED_FILES = ("AGENTS.md", "Wikis/AGENTS.md", "Wikis/Meetings/AGENTS.md", "System/rules.md", "System/context.md",
                "System/names.md",
                "AGENTS.local.md", "Wikis/AGENTS.local.md", "Wikis/Meetings/AGENTS.local.md", "System/rules.local.md",
                "System/garrick-changelog.md")


SHARED_FOLDERS = ("System/skills", "System/templates", "System/templates.local", "System/tools", "System/garrick-docs",
                  "Wikis/Knowledge")


# A Garrick checkout kept inside the workspace is where those files come from.
# The repository in the project about it, or a release unpacked to read, holds
# the shipped original of every file above, under `template/`, with the
# changelog at its top; the installer copies them into the positions
# SHARED_FILES and SHARED_FOLDERS name. So a checkout's copies are shared
# where they sit: shipped wording is wording every side reads whether or not
# this workspace has installed it yet. Otherwise a checkout cannot commit a
# new template, or a line added to the rules, whose words the workspace's own
# notes already use, which is the whole purpose of shipping it.
#
# Only what it ships. A checkout's documentation, examples and tests are
# ordinary files of the project that keeps it, and the commit hook reads them
# as such: that is what keeps real material out of a repository on its way to
# being public. That holds for its docs/ too, though the installer ships them
# as System/garrick-docs: a page being written is where real material would
# leave for the public repository, so it counts as shared only once installed.
# How a checkout is recognised (is_checkout, CHECKOUT_TREE) comes from garrick_lib.
CHECKOUT_APART = {"System/garrick-changelog.md": "CHANGELOG.md"}  # shipped from the top, not the tree


def shared_files(ws: Workspace) -> List[Path]:
    """Every shared file that exists: SHARED_FILES, and all under
    SHARED_FOLDERS, in the workspace and in each Garrick checkout it keeps,
    where the checkout holds them before an install moves them."""
    out = [ws.root / name for name in SHARED_FILES]
    for name in SHARED_FOLDERS:
        folder = ws.root / name
        if folder.is_dir():
            out += list(walk_files(folder))
    for checkout in checkouts(ws):
        tree = checkout / CHECKOUT_TREE
        out += [tree / name for name in SHARED_FILES]
        out += [checkout / shipped for shipped in CHECKOUT_APART.values()]
        for name in SHARED_FOLDERS:
            folder = tree / name
            if folder.is_dir():
                out += list(walk_files(folder))
    return [p for p in out if p.is_file()]


def shared_link(ws: Workspace, source: Path) -> Callable[[str], bool]:
    """For a file at `source`: does a link it holds lead to a shared file?"""
    if ws.shared_links is None:
        ws.shared_links = PathIndex(ws, shared_files(ws))
    index = ws.shared_links

    def test(target: str) -> bool:
        if target.startswith("obsidian://"):
            return any(resolve(ws, source, t, index) for _, t in extract_links(target))
        target = unquote(target).split("#", 1)[0]
        if not target or re.match(r"^[a-z][a-z0-9+.-]*:", target):
            return False  # an address, not a file here
        return bool(resolve(ws, source, target, index))
    return test


_PRINTS: Dict[int, Tuple[set, str]] = {}      # by the id of a set that is kept here, so the id stays its own


def fingerprint_of(lines: set) -> str:
    """The digest of a set of lines, worked out once a run."""
    if id(lines) not in _PRINTS:
        _PRINTS.clear()
        _PRINTS[id(lines)] = (lines, hashlib.sha256("\0".join(sorted(lines)).encode("utf-8")).hexdigest())
    return _PRINTS[id(lines)][1]


def wording(ws: Workspace, path: Path, text: str, body: bool, structured: bool = True) -> set:
    """The runs of words of `text`, the text of the file at `path`: as a
    transcript, a mail or a page reads (transcript_text), and with `body`
    without its frontmatter. With `structured`, what a template holds as
    structure and an entry's date carry no weight (see TemplateStructure);
    a shared file or a template is read without that, whole, so what it holds
    is common wording as it was."""
    zone = zone_home(ws, path)
    text = transcript_text(path, text if zone is None else own_words(ws, zone, path, text))
    return runs(body_of(text) if body else text, shared_link(ws, path), template_structure(ws) if structured else None)


def file_runs(ws: Workspace, path: Path, body: bool, structured: bool = True) -> Iterable[int]:
    """wording() of the file at `path` as it is on disk. In staged mode it
    comes from the cache while the file is unchanged, and while every link it
    holds still leads to a shared file, or not, as it did: a page added to the
    Knowledge wiki can change which of its words a reader sees."""
    zone = zone_home(ws, path)
    if ws.cache is None:
        text = (read_text(path) if zone is None else own_text(path)) or ""
        found = wording(ws, path, text, body, structured)
        if structured and body and body_of(text) == text and ws.root / "Zones" in path.parents:
            ws.read_runs[path] = (text, array("q", found))       # wording_findings asks the same of it, as the file that uses
        return found
    link = shared_link(ws, path)

    def make() -> tuple:
        asked: Dict[str, bool] = {}

        def ask(target: str) -> bool:
            asked[target] = link(target)
            return asked[target]

        text = (read_text(path) if zone is None else own_text(path)) or ""
        text = transcript_text(path, text if zone is None else own_words(ws, zone, path, text))
        found = runs(body_of(text) if body else text, ask, structure)
        return array("q", sorted(found)).tobytes(), sorted(asked.items()), made_with

    structure = template_structure(ws) if structured else None
    made_with = structure.fingerprint if structure else ""
    if zone is not None:        # what Garrick wrote there is left out, by the lines of this moment
        made_with += fingerprint_of(shipped_lines(ws))
    held, _, _ = ws.cache.get(("own:" if zone is not None else "") + ("body" if body else "text") + ("" if structured else ":whole"), path, make,
                              lambda v: v[2] == made_with
                              and all(link(target) == answer for target, answer in v[1]))
    found = array("q")
    found.frombytes(held)
    return found


COMMON_ZONES = 3   # a run held by files of this many zones is stock wording, however few files hold it


def widespread_runs(ws: Workspace, owners: Dict[int, set]) -> set:
    """The shingles that are stock wording: held by files of COMMON_ZONES zones or more, such as the fixed line an
    intake note carries in every zone (#549). A sentence lifted from one meeting into one note is held in two zones
    at most: it stays. The number of files that hold a run never counts: copies of a lifted sentence inside one or
    two zones, however many, would otherwise vouch for the leak they are.

    This is the one place that decides it, and it fails closed. `owners` holds, for every run it lists, every file
    that holds the run, in the whole workspace: the index builds it from every project's files and every meeting
    page, and with `wanted` it keeps only the runs asked after but still lists all their holders. Only the files of
    projects name a zone (a meeting page names none toward the count, and neither does a zone's own file, in no
    project: see own_files), so the count can fall short of the true one and never exceed it. Nothing here can turn a run into stock wording on partial knowledge: an index that is
    missing, unreadable or empty gives an empty set, and wording_findings then reports as before. A run is judged
    shingle by shingle, and wording_findings reports it while any one of its shingles is not widespread, so a shared
    run counts as stock only when every shingle of it is."""
    try:
        zones: Dict[Path, Optional[str]] = {}
        out = set()
        for h, held in owners.items():
            if len(held) < COMMON_ZONES:
                continue
            seen = set()
            for o in held:
                if o in ws.meetings or o in (ws.own or ()):
                    continue
                if o not in zones:
                    zones[o] = zone_of(ws.root, o)
                if zones[o] not in (None, UNZONED):
                    seen.add(zones[o])
            if len(seen) >= COMMON_ZONES:
                out.add(h)
        return out
    except Exception:  # noqa: BLE001 -- fail closed: nothing counts as widespread
        return set()


def quote_index(ws: Workspace, wanted: Optional[set] = None) -> QuoteIndex:
    """The QuoteIndex of the whole workspace. With `wanted`, the runs of words
    the files being committed hold, the index of those runs alone: the commit
    check asks after no other, so a file that holds none of them is passed
    over once its runs are known, and the cache knows them (see NoteCache)."""
    if ws.quote_index is not None:
        return ws.quote_index
    if wanted is not None and not wanted:
        ws.quote_index = QuoteIndex({}, set())  # nothing to ask after
        return ws.quote_index
    owners: Dict[int, set] = {}

    def add(found: List[Iterable[int]], owner: Path) -> bool:
        """Say that `owner` holds the runs `found`; whether it holds one."""
        held = False
        for hs in found:
            for h in (hs if wanted is None else wanted.intersection(hs)):
                holders = owners.get(h)
                if holders is None:
                    owners[h] = {owner}
                else:
                    holders.add(owner)
                held = True
        return held

    # In staged mode a file can hold one text on disk and another in git (see
    # git_view): both count as where its wording was said or written.
    view = ws.git_view

    def texts(path: Path, body: bool) -> List[Iterable[int]]:
        out = [file_runs(ws, path, body)] if path.exists() else []
        if path in view:
            out.append(wording(ws, path, view[path], body))
        return out

    # Every meeting page and its raw record, finished or not: nothing on an
    # unfinished page may be used anywhere until it has its zone.
    for page, fm in ws.meetings.items():
        add(texts(page, True), page)
        for r in meeting_raws(ws, page, fm):
            add(texts(r, False), page)
    # Every project's own text files, under the zone each is in: a client's brief or data file, and the notes made
    # from them, are that zone's material as much as its meetings are. Template folders are not.
    tags: Dict[Path, frozenset] = {}
    projects: Dict[Path, Path] = {}
    for project, pfm in ws.projects:
        files = list(walk_files(project, unchecked(ws)))
        files += sorted(p for p in view if project in p.parents and not p.exists())  # deleted, but still in git
        for path in files:
            if path.suffix.lower() not in TEXT_SUFFIXES or is_template_path(ws, path):
                continue
            if not add(texts(path, True), path):
                continue  # holds no run: nobody asks what it is written for
            tags[path] = frozenset({zone_of(ws.root, path)} - {None})
            projects[path] = project
    mine_too: set = set()
    for path, zone in own_files(ws).items():
        if not path.is_symlink() and add(texts(path, True), path):
            tags[path], projects[path] = frozenset({zone_of(ws.root, path)} - {None}), zone
            mine_too.add(path)
    common: set = set()
    beyond: set = set()
    # Wording also found in a shared file is common wording, not a leak. No
    # other file counts, however widely it is read: see SHARED_FILES. A shared
    # file whose working copy differs from git counts only for the wording both
    # versions hold, so an edit left unstaged cannot make a quotation common.
    knowledge = ws.root / "Wikis" / "Knowledge"
    mine = ws.root.joinpath(*TEMPLATES_LOCAL)
    local = lambda p: mine in p.parents  # noqa: E731
    for path in shared_files(ws):
        if path.suffix.lower() in TEXT_SUFFIXES or path.suffix.lower() == ".eml":
            found = {h for h in file_runs(ws, path, False, False) if h in owners}
            if path in view:
                found &= wording(ws, path, view[path], False, False)
            if local(path):     # your own templates: wording a meeting holds is not common (#470)
                found = {h for h in found if not any(o in ws.meetings for o in owners[h])}
            common |= found
            if knowledge not in path.parents:
                beyond |= found
    # Wording also found in a template Garrick ships (System/templates/: the zone, project and thread templates) is
    # common wording: a hub made from one template shares its text, and the template is nobody's confidence (#465).
    templates = ws.root.joinpath(*TEMPLATES)
    if templates.is_dir():
        for path in walk_files(templates):
            if path.suffix.lower() in TEXT_SUFFIXES:
                common |= {h for h in file_runs(ws, path, False, False) if h in owners}
    ws.quote_index = QuoteIndex(owners, common, beyond, tags, projects, widespread_runs(ws, owners), mine_too)
    if ws.cache is not None:
        ws.cache.whole = True
    return ws.quote_index


class PageNames:
    """Every page and record of the Meetings wiki that is not a meeting page, by what to call it (`kinds`), and the
    zone each page and record is in (`zone`), read when a reference resolves to it."""

    def __init__(self, ws: Workspace):
        self.ws = ws
        self.kinds: Dict[Path, str] = {}
        self._zones: Dict[Path, str] = {}
        self._raw_zones: Optional[Dict[Path, set]] = None
        # Every other page of the wiki, in any grade: `.md` in any case, and `.markdown`.
        wiki = ws.root / "Wikis" / "Meetings"
        for here, dirs, files in os.walk(wiki):
            at = Path(here)
            dirs[:] = sorted(d for d in dirs if not d.startswith(".") and not (at / d).is_symlink() and d.lower() != "raw")
            for name in sorted(files):
                page = at / name
                if name.startswith(".") or Path(name).suffix.lower() not in (".md", ".markdown") or page in ws.meetings \
                        or page.is_symlink():
                    continue
                inside = [x.lower() for x in page.relative_to(wiki).parts[:-1]]
                self.kinds[page] = "person page" if "people" in inside else "entity page" if "entities" in inside else "wiki page"
        for paths in raw_records(ws).values():
            for record in paths:
                if record not in ws.meetings:
                    self.kinds[record] = "raw record"

    def zone(self, page: Path) -> Optional[str]:
        """The zone a page or record is in: its `zone:`; for a person or entity page with none, the one zone its
        `party:` points at (the Parties table's Zone cell; #481), as a page not yet given a zone; for a raw record,
        the zone of the pages that claim it. `UNZONED` when no one zone is found. A page that names neither a zone
        nor a party holds nobody's material while the migration to zone walls waits (the context is `pending`), as
        it did before, and so does the wiki's own index and log: None."""
        if page not in self._zones:
            ws = self.ws
            kind = self.kinds.get(page)
            if kind is None:
                found = zone_from_frontmatter(ws.root, ws.meetings[page])
            elif kind == "raw record":
                if self._raw_zones is None:
                    self._raw_zones = {}
                    for p, fm in ws.meetings.items():
                        if p not in ws.meeting_questions:
                            for r in meeting_raws(ws, p, fm):
                                self._raw_zones.setdefault(r, set()).add(zone_from_frontmatter(ws.root, fm))
                zones = self._raw_zones.get(page, set())
                found = next(iter(zones)) if len(zones) == 1 else UNZONED
            else:
                fm = parse_frontmatter(page)
                found = zone_from_frontmatter(ws.root, fm)
                if found == UNZONED:
                    found = party_zone(ws, fm)
                    if found == UNZONED and not (fm.get("party") or fm.get("parties")) and not fm.get("zone") \
                            and (kind == "wiki page" or ws.context["pending"]):
                        found = None            # nobody's: its index, its log; and, until the migration, any page not yet placed
            self._zones[page] = found
        return self._zones[page]


def party_zone(ws: Workspace, fm: dict) -> str:
    """The one zone the parties a page names are in, by the Parties table's Zone cells: `UNZONED` when it names none,
    or parties of two zones, or one the table does not know."""
    zones = set()
    for tag in {strip_tag(t) for key in ("party", "parties") for t in as_list(fm.get(key))} - {"none", ""}:
        row = ws.context["parties"].get(tag)
        zones.add((row or {}).get("zone") if (row or {}).get("zone") in ws.context["zone_walled"] else None)
    return zones.pop() if len(zones) == 1 and None not in zones else UNZONED


def page_names(ws: Workspace) -> PageNames:
    """The index of the Meetings wiki's pages by name, built once a run."""
    if ws.page_names is None:
        ws.page_names = PageNames(ws)
    return ws.page_names


def hit_zone(ws: Workspace, hit: Path) -> Optional[str]:
    """The zone of a file a reference lands on: by its path under Zones/, by what the Meetings wiki says of a page
    or record there, None for anything else (System, Knowledge, a file outside the workspace)."""
    if ws.root / "Zones" in hit.parents:
        return zone_of(ws.root, hit)
    if hit in ws.meetings or hit in page_names(ws).kinds:
        return page_names(ws).zone(hit)
    return None


def zone_name(zone: str) -> str:
    return "a zone the workspace does not know" if zone == UNZONED else "the %s zone" % zone


def symlink_finding(ws: Workspace, path: Path) -> Optional[Finding]:
    """A symbolic link in a zone whose target is in another walled zone, or in a Meetings page of one, file or folder:
    reading it reads the other zone, whatever the link is called. None for anything else."""
    dest = zone_of(ws.root, path) if path.is_symlink() else None
    if dest is None:
        return None
    there = zone_of(ws.root, Path(os.path.realpath(path)))
    if there is None or may_flow(ws.context, there, dest):
        return None
    return Finding(ERROR, "walls", rel(ws, path),
                   "is a symbolic link into %s; %s is walled and this file is in %s"
                   % (zone_name(there), "that zone" if there != UNZONED else "a page with no zone", zone_name(dest)),
                   "A note in %s is a symbolic link into %s" % (zone_name(dest), zone_name(there)))


def an(noun: str) -> str:
    """`noun` with its article: a meeting, an entity page."""
    return ("an " if noun[:1] in "aeiou" else "a ") + noun


def zone_findings_for_file(ws: Workspace, path: Path, text: str) -> List[Finding]:
    """Every walls finding for one file of a zone, whose text is `text`: a link, an embed or a path that lands on a
    file of another walled zone, or on a Meetings page of one, or on a page that names no zone. A path in it that the
    system cannot read (one too long to be a name) is a finding of its own, never a crash and never a pass. The file is
    one of a project, or of the zone's own (zone_home); any other has none."""
    dest = zone_of(ws.root, path)
    home = zone_home(ws, path) if dest is not None else None
    if dest is None or (home is None and project_of(ws, path) is None):
        return []
    r = rel(ws, path)
    read = text if home is None else without_shipped(ws, home, text)
    try:
        if ws.meeting_links is None:
            ws.meeting_links = meeting_index(ws)
        refs = [("links", w, hits) for w, hits in link_references(ws, path, read, ws.meeting_links)]
        tokens = reference_tokens(read)
        refs += [("writes the path", t, hits) for t in tokens for hits in [exact_files(ws, path, t)] if hits]
        harness = harness_references(ws, path, read, tokens)
        by_harness = {h for _, _, hits in harness for h in hits} - {h for _, _, hits in refs for h in hits}
        refs += harness
    except OSError as e:
        return [Finding(ERROR, "walls", r,
                        "holds a path the system cannot read (%s), so the file cannot be checked; shorten it or take it out"
                        % (e.strerror or type(e).__name__), "A note in %s holds a path too long to be read" % zone_name(dest))]
    out: List[Finding] = []
    seen: Dict[Path, set] = {}                 # one finding for a file, however it was written -> each way it was
    for verb, written, hits in refs:
        for hit in hits:
            there = hit_zone(ws, hit)
            if there is None or may_flow(ws.context, there, dest):
                continue
            if hit in seen:
                seen[hit].add(written)
                continue
            seen[hit] = {written}
            noun = meeting_noun(ws, hit) if hit in ws.meetings or hit in page_names(ws).kinds \
                else "note" if hit.suffix.lower() == ".md" else "file"
            shown = written if verb == "links" else "`%s`" % written
            if there == UNZONED:
                f = Finding(ERROR, "walls", r,
                            "%s %s, %s that names no zone, so nothing says whose it is; give it a `zone:`" % (verb, shown, an(noun)),
                            "A note in %s uses %s with no zone" % (zone_name(dest), an(noun)))
            else:
                f = Finding(ERROR, "walls", r,
                            "%s %s, %s of %s; that zone is walled and this file is in %s"
                            % (verb, shown, an(noun), zone_name(there), zone_name(dest)),
                            "A note in %s uses %s of %s" % (zone_name(dest), an(noun), zone_name(there)))
            f.source = rel(ws, hit)
            f.files, f.runs = [f.source], 1
            f.zone_file = home is not None or hit in by_harness or zone_home(ws, hit) is not None
            out.append(f)
    ways = list(seen.values())                 # in the order of `out`
    if out:
        def written_in(part: str) -> set:
            return {w for w, _ in extract_links(part)} | {"<%s>" % t for t in AUTOLINK_RE.findall(part)} | set(reference_tokens(part))
        for f, ways_ in zip(out, ways):
            f.lines = lines_with(read, written_in, ways_)
            f.held = frozenset((1,))           # one crossing, however often it is written
    if home is not None:                       # its allowance is for the crossing, not for the text: see drop_allowed
        for f in out:
            f.token = f.source
    return out + (wording_findings(ws, path, text, dest) if not ws.quick else [])


PART_RE = re.compile(r"\s*(?:[-*+]|\d+[.)])\s")     # a list item
LINES_SAID = 60       # places of one crossing that are looked for; the rest are still counted in `runs`


def lines_with(text: str, probe: Callable[[str], set], wanted: set) -> List[int]:
    """The lines of `text` where what `probe` finds in a part of it holds one of `wanted`: the line each such stretch
    starts on, and each paragraph and list item it goes on into. Asked only for a file that has a finding. `text` is read in windows that overlap, then each window that
    holds one is narrowed; what only the whole text shows (a stretch longer than a window, or one whose reading hangs on
    what stands far above it) is looked for from the top."""
    rows, left, out = text.split("\n"), set(wanted), []
    size, step = 40, 20

    def narrow(lo: int, hi: int) -> None:
        """The stretch that ends first in rows[lo:hi], as its first line; what it holds is taken from `left`."""
        top = lo
        while left and hi > top:
            a, b = top, hi
            while b - a > 1:
                mid = (a + b) // 2
                a, b = (a, mid) if left & probe("\n".join(rows[top:mid])) else (mid, b)
            got = left & probe("\n".join(rows[top:b]))
            if not got:
                return
            first = b - 1
            while first > top and got - probe("\n".join(rows[first:b])):
                first -= 1
            out.extend(i + 1 for i in range(first, b) if i == first or PART_RE.match(rows[i]) or (rows[i].strip() and not rows[i - 1].strip()))
            left.difference_update(got)
            if len(out) >= LINES_SAID:
                left.clear()
            top = first

    for lo in range(0, max(1, len(rows) - step), step):
        if left and left & probe("\n".join(rows[lo:lo + size])):
            narrow(lo, min(lo + size, len(rows)))
    if left and left & probe(text):
        narrow(0, len(rows))
    return sorted(set(out))


def wording_findings(ws: Workspace, path: Path, text: str, dest: str) -> List[Finding]:
    """Wording a file of a project shares with a page of the Meetings wiki of another walled zone, or of none, or
    with a file of another walled zone's project: a run of SHINGLE words held across the wall, a copy by wording.
    Wording also held on the near side (a page or file of the file's own zone, or of an open zone), in a question, in
    this project's own notes, or in one of the shared files every zone reads, is not evidence. A zone's own file, `path`
    or an owner, stands for its zone as a project's file does for its project; as an owner it is evidence across a wall
    and never clears a run, in whichever zone it is. The exception is one file held byte for byte by an open zone."""
    r = rel(ws, path)
    index = quote_index(ws)
    home = zone_home(ws, path)
    project = home or project_of(ws, path)[0]
    out: List[Finding] = []
    sent = _in_sources(project, path) if home is None else _put_away_in_sources(home, path)
    lifted: Dict[Path, set] = {}
    copied: Dict[Path, Dict[Path, set]] = {}
    held_open: Dict[Path, bool] = {}
    crossed_by_file: Dict[Path, bool] = {}

    def crossed(o: Path) -> bool:
        got = crossed_by_file.get(o)
        if got is None:
            got = crossed_by_file[o] = any(not may_flow(ws.context, z, dest) for z in index.tags.get(o, ()))
        return got

    def read(part: str) -> set:
        return wording(ws, path, part, False)

    known = ws.read_runs.get(path)
    for h in known[1] if known and known[0] == text else read(text):
        owners = index.owners.get(h)
        if not owners or (len(owners) == 1 and path in owners) or h in index.common or h in index.widespread:
            continue        # nobody else's words, or everybody's
        pages, files = [], []
        clear = False
        for o in owners:
            if o == path:
                continue
            mfm = ws.meetings.get(o)
            if mfm is not None:
                if not may_flow(ws.context, zone_from_frontmatter(ws.root, mfm), dest):
                    pages.append(o)
                elif o in ws.meeting_questions:
                    continue  # a question restates a record, and is not one: it can show a leak, never vouch for one
                else:
                    clear = True
                    break
            elif o in index.own:
                if sent or not crossed(o):
                    continue  # a zone's own file vouches for nothing
                if o not in held_open:
                    held_open[o] = held_by_an_open_zone(ws, o)
                if not held_open[o]:
                    files.append(o)
            elif sent or (index.project.get(o) == project and not _in_sources(project, o) and not crossed(o)):
                continue  # this project's own note: a leak copied twice must not vouch for itself
            elif crossed(o):
                files.append(o)
            else:
                clear = True
                break
        if clear:
            continue
        for o in pages:
            lifted.setdefault(o, set()).add(h)
        if not pages:
            for o in files:
                copied.setdefault(index.project[o], {}).setdefault(o, set()).add(h)

    def told(f: Finding, source: Path, shared: set, files: Iterable[Path]) -> None:
        f.source, f.runs, f.lines = rel(ws, source), len(shared), lines_with(text, read, shared)
        f.files = sorted(rel(ws, x) for x in files)
        f.zone_file = home is not None or source in ws.zones
        f.token = f.source if home is not None else ""
        f.held = frozenset(shared)
        out.append(f)

    for page in sorted(lifted):
        there = zone_from_frontmatter(ws.root, ws.meetings[page])
        noun = meeting_noun(ws, page)
        if there == UNZONED:
            told(Finding(ERROR, "walls", r, "repeats wording from %s %s, %s that names no zone, so nothing says whose it is; "
                         "give it a `zone:`" % (noun, page.stem, an(noun)), "A note in %s quotes %s with no zone" % (zone_name(dest), an(noun))),
                 page, lifted[page], [page])
        else:
            told(Finding(ERROR, "walls", r, "repeats wording from %s %s, %s of %s; that zone is walled and this file is in %s"
                         % (noun, page.stem, an(noun), zone_name(there), zone_name(dest)),
                         "A note in %s quotes %s of %s" % (zone_name(dest), an(noun), zone_name(there))), page, lifted[page], [page])
    for other in sorted(copied):
        sources = sorted(copied[other])
        there = zone_of(ws.root, sources[0])
        more = " and %d more of its files" % (len(sources) - 1) if len(sources) > 1 else ""
        whose = "a file" if sources[0] in index.own else "in project %s" % other.name
        told(Finding(ERROR, "walls", r,
                     "repeats wording from %s%s, %s of %s; that zone is walled and this file is in %s"
                     % (rel(ws, sources[0]), more, whose, zone_name(there), zone_name(dest)),
                     "A note in %s quotes a file of %s" % (zone_name(dest), zone_name(there))),
             other, set().union(*copied[other].values()), copied[other])
    return out


def held_by_an_open_zone(ws: Workspace, path: Path) -> bool:
    """Does a file of an open zone hold `path`, a zone's own file, byte for byte? Then it is open material too, as it is
    for a whole copy (copy_findings)."""
    if ws.open_sizes is None:           # the files of the open zones by their size, listed once a run
        ws.open_sizes = {}
        for zone in ws.zones:
            for other in walk_files(zone, unchecked(ws)) if not walled(ws.context, zone.name) else ():
                try:
                    at = os.lstat(other)
                except OSError:
                    continue
                if stat.S_ISREG(at.st_mode) and at.st_size >= COPY_MIN:
                    ws.open_sizes.setdefault(at.st_size, []).append(other)
    try:
        same = ws.open_sizes.get(path.stat().st_size, [])
        data = path.read_bytes() if same else b""
    except OSError:
        return False
    for other in same:
        try:
            if other.read_bytes() == data:
                return True
        except OSError:
            continue
    return False


def _put_away_in_sources(zone: Path, path: Path) -> bool:
    """Is `path` in the `Sources/` of a project put away under the zone's `archive/`? It was received."""
    parts = path.relative_to(zone).parts
    return len(parts) > 3 and parts[0].lower() == "archive" and _in_sources(zone / parts[0] / parts[1], path)


def _in_sources(project: Path, path: Path) -> bool:
    try:
        parts = path.relative_to(project).parts
    except ValueError:
        return False
    return len(parts) >= 2 and parts[0] == "Sources" and not parts[-1].startswith(".")


COPY_MIN = 32   # below this many bytes, identical content proves nothing


ZONE_PLACEHOLDER = (b"{" * 2) + b"ZONE" + (b"}" * 2)   # written in parts, so no placeholder stands in an installed file


def shipped_hashes(ws: Workspace, zone: Optional[str]) -> set:
    """The content hashes of the files Garrick ships, as installed: everything under System/templates/ of the workspace
    (the zone, project and thread templates), and under the folder GARRICK_TEMPLATES_DIR names, which the update sets
    to the release it is installing. Each is hashed as it is and with the zone placeholder filled in as each zone's name, the way
    the installer writes it. Such a file is the same in every zone, so it is never a copy from another one."""
    folders = [ws.root.joinpath(*TEMPLATES)]
    if os.environ.get("GARRICK_TEMPLATES_DIR"):
        folders.append(Path(os.environ["GARRICK_TEMPLATES_DIR"]))
    found = set()
    for folder in folders:
        for here, _, files in os.walk(folder):
            for name in files:
                try:
                    data = (Path(here) / name).read_bytes()
                except OSError:
                    continue
                found.add(hashlib.sha256(data).hexdigest())
                for name_ in {z.name for z in ws.zones} | ({zone} if zone else set()):
                    found.add(hashlib.sha256(data.replace(ZONE_PLACEHOLDER, name_.encode("utf-8"))).hexdigest())
    return found


def copy_findings(ws: Workspace, staged: List[Tuple[Path, bytes]]) -> List[Finding]:
    """A staged file whose bytes are those of a file of another walled zone, or of a Meetings page of one, is a copy
    made whole: the zone wall refuses it whatever it is called. Only the staged files are hashed, and a file of
    another zone only when its size is one of theirs. A Knowledge page is a destination with no zone.

    Not a copy: a file under COPY_MIN bytes (an empty `.gitkeep`), a file Garrick ships (shipped_hashes: the zone
    template's files are identical in every zone), and content that a file of an open zone also holds, since open
    material goes anywhere. Content held only by walled zones stays a copy, however many hold it."""
    want: Dict[int, List[Tuple[Path, str, Optional[str]]]] = {}
    for path, data in staged:
        dest = zone_of(ws.root, path)
        if len(data) >= COPY_MIN and (dest is not None or ws.root / "Wikis" / "Knowledge" in path.parents):
            want.setdefault(len(data), []).append((path, hashlib.sha256(data).hexdigest(), dest))
    if not want:
        return []
    hits: Dict[Path, Tuple[str, str, Optional[str]]] = {}        # staged file -> (hash, zone it copies, its own zone)
    held: Dict[str, set] = {}                                    # hash -> the zones whose files have it
    tops = [z for z in ws.zones] + [ws.root / "Wikis" / "Meetings"]
    for top in tops:
        for here, dirs, files in os.walk(top):
            dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and d != ".git" and not os.path.islink(os.path.join(here, d)))
            for name in files:
                at = Path(here) / name
                try:
                    size = at.stat().st_size
                except OSError:
                    continue
                if size not in want or at.is_symlink():
                    continue
                there = hit_zone(ws, at)         # a raw record is in the zone of the pages that claim it
                if there is None:
                    continue
                try:
                    digest = hashlib.sha256(at.read_bytes()).hexdigest()
                except OSError:
                    continue
                for path, sha, dest in want[size]:
                    if path == at or digest != sha:
                        continue
                    held.setdefault(sha, set()).add(there)
                    if not may_flow(ws.context, there, dest) and path not in hits:
                        hits[path] = (sha, there, dest)
    out: List[Finding] = []
    shipped: Dict[Optional[str], set] = {}
    for path, (sha, there, dest) in sorted(hits.items()):
        if dest not in shipped:
            shipped[dest] = shipped_hashes(ws, dest)
        if sha in shipped[dest] or any(not walled(ws.context, z) for z in held[sha]):
            continue        # Garrick's own text, or held by an open zone, whose material goes anywhere
        out.append(Finding(ERROR, "walls", rel(ws, path),
                           "is a copy, whole, of a file of %s; %s is walled and this file is in %s"
                           % (zone_name(there), "that zone" if there != UNZONED else "a page with no zone",
                              zone_name(dest) if dest is not None else "Knowledge"),
                           "A file in %s is a whole copy of a file of %s"
                           % (zone_name(dest) if dest is not None else "Knowledge", zone_name(there))))
    return out


def unchecked(ws: Workspace) -> set:
    """What the walls leave out of a zone's own files: what git ignores (see ignored), and every Garrick checkout
    kept in a project, whose docs and shipped rules are not the project's notes."""
    if ws.apart is None:
        ws.apart = ignored(ws) | set(checkouts(ws))
    return ws.apart


def zone_home(ws: Workspace, path: Path) -> Optional[Path]:
    """The zone's folder, when `path` is a file of the zone's own: in the zone, in no project, not waiting in `Inbox/`
    and not part of a Garrick checkout put away. None for every other file. The one test of it, for the full check, the
    commit, `--paths` and `allow`; own_files() lists the same files. Worked out once a run for each path."""
    if ws.homes is None or ws.homes[0] != len(ws.projects):
        ws.homes = (len(ws.projects), {})
    known = ws.homes[1]
    if path not in known:
        known[path] = _zone_home(ws, path)
    return known[path]


def _zone_home(ws: Workspace, path: Path) -> Optional[Path]:
    try:
        parts = path.relative_to(ws.root).parts
    except ValueError:
        return None
    if len(parts) < 3 or parts[0] != "Zones" or (len(parts) > 3 and parts[2] == INBOX):
        return None
    if ws.own is not None and path in ws.own:
        return ws.own[path]
    if project_of(ws, path) is not None:
        return None
    zone = ws.root / "Zones" / parts[1]
    if any(is_checkout(up) for up in path.parents if zone in up.parents):
        return None
    return zone


def own_files(ws: Workspace) -> Dict[Path, Path]:
    """Every file of a zone's own (zone_home) that git does not ignore -> its zone: the top of the zone, `archive/`, and
    the folders whose name starts with a dot or an underscore. Of a link, the link itself and not what it leads to. In
    staged mode, a file deleted from disk but still in git counts too. Walked once a run."""
    if ws.own is None:
        found: Dict[Path, Path] = {}
        skip = unchecked(ws)
        projects = {p for p, _ in ws.projects}
        for zone in ws.zones:
            for folder, dirs, files in os.walk(zone):
                here = Path(folder)
                keep = []
                for d in sorted(dirs):
                    at = here / d
                    if d in SKIP_DIRS or at in skip or (here == zone and (d == INBOX or at in projects)):
                        continue
                    if at.is_symlink():
                        found[at] = zone
                    elif not nested_repo(at) and not is_checkout(at):
                        keep.append(d)
                dirs[:] = keep
                for name in sorted(files):
                    if here / name not in skip:
                        found[here / name] = zone
            for path in sorted(p for p in ws.git_view if zone in p.parents and not p.exists()):
                if zone_home(ws, path) is not None:
                    found[path] = zone
        ws.own = found
    return ws.own


def shipped_lines(ws: Workspace) -> set:
    """The lines Garrick itself writes into every zone, each with its spaces made plain: those of the zone template, as
    installed, with each zone's name filled in, and of each zone's ignore file. They are the same in every zone, so they
    are nobody's material, and the `[[Thread]]` in them shows a form and points at nothing."""
    if ws.shipped is None:
        names = [z.name for z in ws.zones]
        texts = [LOCAL_HEADER, ignore_block("")] + list(garrick_ignores(names).values())
        for path in walk_files(ws.root.joinpath(*TEMPLATES, "zone")):
            text = read_text(path) or ""
            texts += [text] + [text.replace(ZONE_PLACEHOLDER.decode(), n) for n in names]
        ws.shipped = {" ".join(line.split()) for text in texts for line in text.splitlines()} - {""}
    return ws.shipped


# The lines that the zone template and the ignore file held in an earlier release and do not hold now: a list somebody
# keeps still opens with the ones of its day. Each is the first 16 hex characters of the SHA-256 of the line, its spaces
# made plain, with the placeholder where the zone's name stands.
SHIPPED_BEFORE = frozenset("""570e25a7063bf587 61a34b56d4bf6a36 c2a67a498d5fc231 260fd8e3d8cf0882 a8f95d3b0c9cbc11 412fff8017e18d03
4623c3ba83693141 a7610eeb73dd607f 48e520d457b3cf67""".split())


def without_shipped(ws: Workspace, zone: Path, text: str, comments: bool = False) -> str:
    """The text of a zone's own file with each line Garrick wrote there left empty, so every other line keeps its number.
    A heading stays: it is where a run of words stops. With `comments`, a line that starts with # is a comment."""
    lines, holder = shipped_lines(ws), ZONE_PLACEHOLDER.decode()

    def ours(line: str) -> bool:
        flat = " ".join(line.split())
        if not flat or (HEADING_RE.match(line) and not comments):
            return False
        return flat in lines or (len(flat) > 40 and any(
            hashlib.sha256(one.encode("utf-8")).hexdigest()[:16] in SHIPPED_BEFORE for one in (flat, flat.replace(zone.name, holder))))
    return "\n".join("" if ours(line) else line for line in text.split("\n"))


def own_text(path: Path) -> Optional[str]:
    """The text of a zone's own file on disk, by the commit check's rule for size and for a name with no text suffix
    (staged_files, staged_other_texts): None when the walls do not read it. Of a link, where it leads, as git holds it."""
    try:
        if path.is_symlink():
            return os.readlink(path)
        at = path.stat()
        if not stat.S_ISREG(at.st_mode) or at.st_size > MAX_STAGED_BYTES:
            return None                        # a pipe or a device holds no text, and may never end
        if path.suffix.lower() in TEXT_SUFFIXES:
            return text_of(path.read_bytes())
        with open(path, "rb") as fh:
            head = fh.read(8192)
            if b"\0" in head and head[:2] not in (b"\xff\xfe", b"\xfe\xff", b"\x00\x00"):
                return None                    # an image, an Office file: not read whole to find that out
            return text_of(head + fh.read(), strict=True)
    except OSError:
        return None


def own_words(ws: Workspace, zone: Path, path: Path, text: str) -> str:
    """What of a zone's own file counts as somebody's words: all but what Garrick wrote there, the patterns of an ignore
    file, of which its comments are words, and the settings and code that Obsidian keeps in `.obsidian/`, which are the
    same in every vault. Links and paths in all of it are read."""
    if ".obsidian" in path.relative_to(zone).parts[:-1] and path.suffix.lower() in (".json", ".css", ".js"):
        return ""
    text = without_shipped(ws, zone, text, path.name == ".gitignore")
    if path.name == ".gitignore":
        text = "\n".join(line if line.lstrip().startswith("#") else "" for line in text.split("\n"))
    return text


def check_walls(ws: Workspace) -> List[Finding]:
    """No file of a zone links to, embeds, or writes the path of a file of another walled zone, or a Meetings page of
    one. Files git ignores are left out: they never reach the history the commit hook guards. So is a Garrick
    checkout kept in a project (unchecked), and a zone's Inbox, which no history holds. The files of a project, then the
    zone's own (own_files)."""
    out = []
    skip = unchecked(ws)
    for project, _ in ws.projects:
        for path in walk_files(project, skip):
            if path.suffix.lower() not in TEXT_SUFFIXES:
                continue
            text = read_text(path)
            if text:
                out.extend(zone_findings_for_file(ws, path, text))
            elif path.is_symlink() and (found := symlink_finding(ws, path)) is not None:
                out.append(found)
        for here, dirs, _ in os.walk(project):
            out.extend(f for f in (symlink_finding(ws, Path(here) / d) for d in sorted(dirs) if d not in SKIP_DIRS) if f is not None)
    for path in own_files(ws):
        found = symlink_finding(ws, path)
        if found is not None:
            found.zone_file = True
        text = own_text(path) if found is None else None
        out.extend([found] if found is not None else zone_findings_for_file(ws, path, text) if text else [])
    out.extend(form_findings(ws, [(p, None) for p in form_candidates(ws)]))
    out.extend(nested_repositories(ws))
    return out


def check_walls_staged(ws: Workspace, repo: Path) -> List[Finding]:
    """The walls check on what is about to be committed, and nothing else.
    Anything waiting in a zone's Inbox, or in the Meetings inbox, at any depth,
    is refused too: it has not been filed, so no zone has seen it."""
    out = []
    linked: set = set()         # the staged links that are a finding by where they lead
    global _WIKI_REPO
    _WIKI_REPO = False
    raw = _staged_raw(repo)
    problem = repository_problem(ws, raw[0]) if raw is not None else ""
    if raw is not None:
        _set_wiki_repo(ws, raw[0], not problem)
    staged = staged_names(repo)
    zones = {z.resolve() for z in ws.zones}
    minbox = ws.root.joinpath(*MEETINGS_INBOX).resolve()
    if staged is not None:
        top_path, names = staged
        if not problem and _WIKI_REPO:
            for link in staged_gitlinks(repo):
                out.append(Finding(ERROR, "walls", wiki_case(link),
                                   "is a submodule, a repository of its own whose pages no hook of this one reads; "
                                   "a wiki holds its pages itself", "A wiki holds a submodule"))
        if problem:
            # Never no findings: a hook that checked another place's files
            # would pass what it never read (#340).
            return [Finding(ERROR, "walls", str(top_path),
                            "this repository %s, so its staged files were not checked; commit from the wiki's own "
                            "folder, or install the hook from the workspace it belongs to" % problem,
                            "A commit was made in a repository the walls cannot place")]
        apply_git_view(ws, top_path)
        listed = _git(["ls-files", "-z"], top_path)
        ws.index_files = {os.path.realpath(top_path / n).casefold() for n in listed.split("\0") if n} if listed is not None else set()
        try:
            minbox_rel = minbox.relative_to(top_path).parts
        except ValueError:
            minbox_rel = None  # the Meetings inbox is in another repository
        for name in names:
            if (top_path in zones or top_path == ws.root.resolve()) and in_inbox(name, (INBOX,)):
                out.append(Finding(ERROR, "inbox", rel(ws, top_path / name),
                                   "is waiting in the inbox to be filed, and never goes into any history; "
                                   "unstage it and file it where it belongs",
                                   "A file from the %s inbox was about to be committed" % top_path.name))
                continue
            if minbox_rel and in_inbox(name, minbox_rel):
                out.append(Finding(ERROR, "inbox", rel(ws, top_path / name),
                                   "is waiting in the Meetings inbox to be ingested, and never goes into the history; "
                                   "unstage it and ingest it with the meetings skill",
                                   "A transcript from the Meetings inbox was about to be committed"))
                continue
            if (top_path / name).is_symlink():
                found = symlink_finding(ws, top_path / name)
                if found is not None:
                    out.append(found)
                    linked.add(canonical_path(ws, top_path / name))
    staged_texts = [(p, t) for p, t in ((canonical_path(ws, p), t) for p, t in (staged_files(repo) or [])) if p not in linked]
    # The Zones table decides which zone is walled, so a change to it puts every file across a wall or not (#340).
    table = ws.root / "System" / "context.md"
    changed = staged is not None and any(
        (staged[0] / n).resolve() == table.resolve() or (staged[0] / n) == table for n in staged[1])
    if changed and table in ws.git_view:                 # on disk it differs from the index
        out.append(Finding(ERROR, "walls", rel(ws, table),
                           "names different zones and walls on disk from the ones staged; stage that change or "
                           "undo it, so the walls are checked against the table the commit holds",
                           "The Zones table was changed but the change is not staged"))
    # The form of every staged page the walls read.
    out.extend(form_findings(ws, [(path, text) for path, text in staged_texts]))
    # Any staged file that reads as text is read for the walls, whatever its suffix.
    extra = [(p, t) for p, t in ((canonical_path(ws, p), t) for p, t in staged_other_texts(repo)) if p not in linked]
    if not ws.quick:       # the wording check asks only after the runs of words these files hold
        quote_index(ws, set().union(*(wording(ws, path, text, False) for path, text in staged_texts + extra
                                      if zone_of(ws.root, path) is not None
                                      and (project_of(ws, path) is not None or zone_home(ws, path) is not None))))
    for path, text in staged_texts + extra:
        out.extend(zone_findings_for_file(ws, path, text))
    raw = _staged_raw(repo)
    if raw is not None:
        out = brings_something(ws, raw[0], out)
    blobs: List[Tuple[Path, bytes]] = []
    for name in (raw[1] if raw else []):
        staged_path = canonical_path(ws, raw[0] / wiki_case(name))
        data = _git_bytes(["show", ":" + name], raw[0])
        if data is None:
            continue
        in_zone = zone_of(ws.root, staged_path) is not None
        if in_zone and staged_path.suffix.lower() in TEXT_SUFFIXES and (len(data) > MAX_STAGED_BYTES or text_of(data) is None):
            # a file of the text suffixes that the walls cannot read is refused, not skipped (#398)
            why = ("is over %d bytes" % MAX_STAGED_BYTES if len(data) > MAX_STAGED_BYTES
                   else "holds NUL bytes and no UTF-16 byte order mark")
            out.append(Finding(ERROR, "walls", rel(ws, staged_path),
                               "%s, so the walls cannot read it; save it as UTF-8 text under the size limit, or keep "
                               "it out of the zone" % why, "A file in %s cannot be read by the walls" % zone_name(zone_of(ws.root, staged_path))))
        if len(data) <= MAX_STAGED_BYTES:
            blobs.append((staged_path, data))
    out.extend(copy_findings(ws, blobs))
    return out


def brings_something(ws: Workspace, top: Path, findings: List[Finding]) -> List[Finding]:
    """`findings` without what the last commit of the zone at `top` already holds, for the zone's own files: a link, a path
    or copied words in a file that only moved, or in a line that did, bring nothing new over a wall.

    Two cases. A file whose whole content the last commit holds, under any name of the zone: a project put away under
    `archive/`. And a file under `archive/` whose crossing is one that the last commit held where the text came from: the
    same file, the file of the project put away by the same commit (its hub gets the day written in), or the zone's
    `Todo.md`, whose finished lines move there. Each with every run of words, not by their number. A whole copy and a link
    to another zone on disk are never cleared here."""
    asked = [f for f in findings if f.source and f.check == "walls" and f.severity == ERROR and zone_home(ws, ws.root / f.path) is not None
             and zone_home(ws, ws.root / f.path).resolve() == top]
    if not asked:
        return findings
    listing = _git(["ls-tree", "-r", "-z", "HEAD"], top) or ""          # nothing committed yet: nothing held
    entries = [(meta.split()[2], name) for meta, _, name in (e.partition("\t") for e in listing.split("\0")) if name]
    held = {blob for blob, _ in entries}
    now = index_blobs(top)
    names = {name.casefold(): name for _, name in entries}
    left = set((_git(["diff", "--cached", "--name-only", "--no-renames", "--diff-filter=DM", "-z"], top) or "").split("\0")) - {""}
    before: Dict[str, Dict[tuple, set]] = {}

    def crossings_of(name: str) -> Dict[tuple, set]:
        """{(kind, source): runs} of the file `name` as the last commit holds it."""
        if name not in before:
            data = _git_bytes(["show", "HEAD:" + name], top)
            text = text_of(data) if data is not None and len(data) <= MAX_STAGED_BYTES else None
            path = canonical_path(ws, top / name)
            found = zone_findings_for_file(ws, path, text) if text else []
            before[name] = {(finding_rule(f), f.source): f.held for f in found}
        return before[name]

    settled = set()
    for f in asked:
        name = (ws.root / f.path).resolve().relative_to(top).as_posix() if (ws.root / f.path).exists() else \
            Path(f.path).relative_to(*Path(f.path).parts[:2]).as_posix()
        if now.get(name.casefold()) in held:
            settled.add(id(f))
            continue
        parts = name.split("/")
        if len(parts) < 2 or parts[0].lower() != "archive":
            continue
        was: set = set()
        for one in (names.get(name.casefold()), "/".join(parts[1:]), "Todo.md"):
            if one and one in left:
                was |= crossings_of(one).get((finding_rule(f), f.source), set())
        if f.held and f.held <= was:
            settled.add(id(f))
    return [f for f in findings if id(f) not in settled]


# What an honest writer puts at the edge of a path: quotes, brackets, bold marks, a comma or a full stop.
EDGE = "\"'`<>()[]{}*,;:!?|\u201c\u201d\u2018\u2019\u00ab\u00bb"
MAX_TOKEN = 1024      # a path is not longer than this
MAX_SPACED = 8        # words a path with spaces in it may span


def _key(path: str) -> str:
    return unicodedata.normalize("NFC", path).casefold()


def reference_index(ws: Workspace) -> Dict[str, List[Path]]:
    """Every file a note may point at, by its path: the files of the projects, each zone's own, the pages of the wikis,
    and for a wiki page the places it stands at in the other grades (grade_places). Built once a run."""
    if ws.ref_files is None:
        found: Dict[str, List[Path]] = {}

        def add(at: Path, page: Path) -> None:
            here = found.setdefault(_key(str(at)), [])
            if page not in here:
                here.append(page)

        for f in project_index(ws).items:
            add(f, f)
        for f in ws.wiki_files:
            add(f, f)
        for f in own_files(ws):
            add(f, f)
        for zone in ws.zones:             # what a zone put away: a project's files keep the hub's label (#438)
            for folder in sorted(d for d in visible_dirs(zone) if d.name.lower() == "archive"):
                for f in walk_files(folder, nested=True):
                    add(f, f)
        for page in list(ws.meetings) + list(page_names(ws).kinds):
            add(page, page)
            for at in grade_places(ws, page):
                add(at, page)
        ws.ref_files = found
        wikis = ws.root / "Wikis"
        ws.ref_wikis = sorted(d for d in wikis.iterdir() if d.is_dir() and not d.name.startswith(".")) if wikis.is_dir() else []
    return ws.ref_files


def exact_files(ws: Workspace, note: Path, token: str) -> List[Path]:
    """Rule 2: the files of the workspace that `token` is the exact path of, with `.md` or without. Read from the
    note's own folder first, then from the top of the vault, then from the top of each wiki; an absolute path is
    read as it is. One lookup in the index, with no reading of the token."""
    if token.endswith("/") or "//" in token.lstrip("/") or "/./" in token or "\\" in token:
        return []                              # a folder, or a spelling that is not the path itself
    found = reference_index(ws)
    if token.startswith("~"):
        token = os.path.expanduser(token)
    if token.startswith("/"):
        top = str(ws.root.resolve())
        if token == top or token.startswith(top + "/"):
            token = str(ws.root) + token[len(top):]
        bases: List[Optional[Path]] = [None]
    elif token.startswith(("./", "../")):
        bases = [note.parent]
    else:
        zone = ws.root / "Zones" / note.relative_to(ws.root).parts[1] if note.is_relative_to(ws.root / "Zones") and len(note.relative_to(ws.root).parts) > 1 else ws.root
        bases = [note.parent, zone, *vaults_of(ws, note), ws.root, *ws.ref_wikis]
    for base in bases:
        at = os.path.normpath(token if base is None else os.path.join(base, token))
        hits: List[Path] = []
        for form in (at, at + ".md"):
            hits += [h for h in found.get(_key(form), []) if h not in hits]
        if hits:
            return hits
    return []


def reference_tokens(text: str) -> List[str]:
    """Every stretch of `text` that could be the path of a file (rule 2): a word, a word cut at the marks that wrap
    one, a code span or a line of a fenced block whole, a frontmatter value whole, and from each word that holds a
    slash on, a run of up to MAX_SPACED words, for a name with spaces. Only a token with a slash is kept: a name
    with none is in the note's own folder."""
    seen: Dict[str, None] = {}

    def add(token: str) -> None:
        token = token.lstrip(EDGE).rstrip(EDGE + ".")
        if "/" in token and len(token) <= MAX_TOKEN:
            seen.setdefault(token)

    for word in re.split(r"\s+", text):
        add(word)
    for word in re.split(r"[\s\"'`<>()\[\]{}|,;=\u201c\u201d\u2018\u2019\u00ab\u00bb]+", text):
        add(word)
    spans = [body for _, body in code_texts(text)]
    if FRONT_OPEN_RE.match(text):
        block = text.split("\n---", 1)[0]
        spans += [re.sub(r"^\s*(?:-\s+|[^:\n]*:\s+)", "", line).strip().strip("\"'") for line in block.split("\n")[1:]]
    for span in spans:
        add(span)
        words = span.split()
        for i, word in enumerate(words):
            if "/" in word:
                for j in range(i + 2, min(len(words), i + MAX_SPACED) + 1):
                    add(" ".join(words[i:j]))
    return list(seen)


FRONT_OPEN_RE = re.compile(r"\A﻿?---[ \t]*\r?\n")


def link_references(ws: Workspace, note: Path, text: str, meetings: "PathIndex") -> List[Tuple[str, List[Path]]]:
    """Rule 1: (as written, files) for each link that resolves: a wikilink, a Markdown link, an embed, an HTML
    attribute, an autolink or an `obsidian://open?file=` URI, as Obsidian resolves it. A link to a page of the
    Meetings wiki also lands where the page stood in another grade."""
    links = extract_links(text)
    links += [("<%s>" % t, f) for t in AUTOLINK_RE.findall(text) for f in _link_forms(unquote(t))]
    project = project_of(ws, note)
    home = zone_home(ws, note)
    dest = home.name if home is not None else ""
    out = []
    for written, target in dict.fromkeys(links):
        hits = list(link_dests(ws, note, target))
        if home is not None and home != note.parent and any(crosses(ws, h, dest) for h in hits):
            # A name that the zone's own list resolves inside the zone, such as the thread a finished line opens with, means
            # the same file in `archive/`, whose own folder Obsidian's nearest-folder rule does not favour.
            near = [] if target.startswith(("./", "../")) else link_dests(ws, home / note.name, target)
            hits = near if near and not any(crosses(ws, h, dest) for h in near) else hits
        if project is not None or home is not None:
            hits += [h for h in hidden_dests(ws, note, home or project[0], target) if h not in hits]
        hits += [h for h in resolve(ws, note, target, meetings) if h not in hits]
        if hits:
            out.append((written, hits))
    return out


def crosses(ws: Workspace, hit: Path, dest: str) -> bool:
    there = hit_zone(ws, hit)
    return there is not None and not may_flow(ws.context, there, zone_of(ws.root, ws.root / "Zones" / dest / "x"))


# What a harness defines itself, at the top of its folder, its folder of skills included: every project that uses it has
# them, so the path names no one's.
HARNESS_FOLDERS = (".claude", ".agents", ".codex", ".gemini", ".cursor")
HARNESS_OWN = {"settings.json", "settings.local.json", "config.toml", "launch.json", "mcp.json", "skills"}


# A text with none of these holds no such path: a folder's name, or a sign that may spell one another way.
HARNESS_SIGN = re.compile("|".join(name[1:] for name in HARNESS_FOLDERS) + r"|[%&\\]", re.IGNORECASE)


def harness_references(ws: Workspace, note: Path, text: str, tokens: List[str]) -> List[Tuple[str, str, List[Path]]]:
    """(verb, as written, files) for each relative path in `text` that starts with a harness folder
    (`.claude/skills/<name>/SKILL.md`, with `.md` or without), in a link or written out, and that only another zone holds.
    Such a path means the note's own folder, its project, its zone, the workspace or the home folder, Garrick's own
    skills included; then, a project or zone whose material may come here. Where one of these holds the path, as a file,
    a folder or a link, there is nothing to say, and a link to an installed skill is nobody's file. In any letter case, since a
    Mac's disk reads them as one. The rules above this one have read the text already: this adds to what they found."""
    if not HARNESS_SIGN.search(text):
        return []
    asked = [("links", w, t) for w, t in extract_links(text)] + [("writes the path", t, t) for t in tokens]
    out = []
    for verb, written, target in dict.fromkeys(asked):
        target = target.split(":", 2)[2] if target.startswith("obsidian:") and target.count(":") > 1 else target
        target = target.split("#")[0].split("|")[0].replace("\\", "/")
        parts = target[2:].split("/") if target.startswith("./") else target.split("/")
        if _key(parts[0]) not in HARNESS_FOLDERS or len(parts) < 2 or ".." in parts or not parts[-1] or _key("/".join(parts[1:])) in HARNESS_OWN:
            continue
        if ws.harness is None:
            ws.harness = {}
            shipped = (ws.root / "System" / "skills").resolve()
            for f in reference_index(ws).values():
                for one in f:
                    inside = one.relative_to(ws.root).parts if ws.root in one.parents else ()
                    at = next((i for i, x in enumerate(inside) if _key(x) in HARNESS_FOLDERS), None)
                    if at is not None and inside[0] == "Zones" and not (one.is_symlink() and (
                            one.resolve() == shipped or shipped in one.resolve().parents)):
                        ws.harness.setdefault(_key("/".join(inside[at:])), []).append(one)
        path = "/".join(parts)
        held = list(dict.fromkeys(f for form in (path, path + ".md") for f in ws.harness.get(_key(form), [])))
        dest = zone_of(ws.root, note)
        if not held or not all(crosses(ws, f, dest) for f in held):
            continue
        project = project_of(ws, note)
        bases = [note.parent, project[0] if project else note.parent, ws.root / "Zones" / dest, ws.root, Path.home()]
        places = [b / (path + end) for b in bases for end in ("", ".md")]
        if _key(parts[1]) == "skills":
            places += [ws.root.joinpath("System", "skills", *parts[2:-1], parts[-1] + end) for end in ("", ".md")]
        if not any(os.path.lexists(p) for p in places):
            out.append((verb, written, held))
    return out


def norm_path(path: Path) -> str:
    """A path as one spelling: Unicode form NFC and case folded, so a folder made in NFD by Finder, a name git
    stages in NFC and a folder renamed in case only (`core.ignorecase`) are the same project (#398)."""
    return unicodedata.normalize("NFC", str(path)).casefold()


def project_of(ws: Workspace, path: Path) -> Optional[Tuple[Path, dict]]:
    """The project a path is in, found by its normalised spelling, whichever way the path was written."""
    index = ws.project_norm
    if index is None or index[0] != len(ws.projects):
        index = ws.project_norm = (len(ws.projects), {norm_path(p): (p, fm) for p, fm in ws.projects})
    for parent in path.parents:
        hit = index[1].get(norm_path(parent))
        if hit is not None:
            return hit
    return None


def canonical_path(ws: Workspace, path: Path) -> Path:
    """`path` with the spelling of its project's folder as the disk has it, so that relative_to() and every
    comparison on the project's files agree with a path git staged in another case or Unicode form."""
    index = ws.project_norm
    project_of(ws, path)
    index = ws.project_norm
    for parent in path.parents:
        hit = index[1].get(norm_path(parent))
        if hit is not None:
            return hit[0].joinpath(*path.parts[len(parent.parts):])
    for parent in path.parents:             # a zone's own file: the zone's folder as the disk spells it
        zone = next((z for z in ws.zones if norm_path(z) == norm_path(parent)), None)
        if zone is not None:
            return zone.joinpath(*path.parts[len(parent.parts):])
    return path


def nested_repositories(ws: Workspace) -> List[Finding]:
    """A `.git` anywhere under Wikis/ that is not a wiki's own: a submodule or a
    clone whose pages the hook of the wiki does not read (#340)."""
    wikis = ws.root / "Wikis"
    if not wikis.is_dir():
        return []
    own = {wikis / ".git"} | {wikis / d.name / ".git" for d in visible_dirs(wikis)}
    out = []
    for here, dirs, files in os.walk(str(wikis)):
        for name in sorted(set(dirs) | set(files)):
            if name == ".git" and Path(here, name) not in own:
                out.append(Finding(WARNING, "walls", rel(ws, Path(here)),
                                   "holds a .git that is not a wiki's own, a submodule or a clone, so its pages are "
                                   "in no history the wall check reads", "A repository sits inside a wiki"))
        dirs[:] = sorted(d for d in dirs if d != ".git")
    return out


def form_scope(ws: Workspace, path: Path) -> Optional[Tuple[str, ...]]:
    """Which keys of a page's frontmatter the walls read, for
    frontmatter_form_problem(): () for every key on an entity page, a meeting
    page at any grade, a Meetings question, a project hub and a thread note;
    WALLS_KEYS on any other page of the two wikis, where only a party or a
    zone counts (a Knowledge page must carry none); None where the walls
    read no frontmatter: a raw record, and any other file."""
    if path.suffix.lower() != ".md":
        return None
    here = path.parent.resolve() / path.name
    meetings = lexical_folder(ws, ("Wikis", "Meetings"))
    for wiki in (meetings, lexical_folder(ws, ("Wikis", "Knowledge"))):
        if not under_folder(ws, here, ("Wikis", wiki.name)):
            continue
        inner = _fold_parts(here.parts)[len(wiki.parts):]
        if wiki == meetings and inner[:2] == WIKI_ANSWERS:
            return ()                       # a raw answer is read by the walls as its question is (#224)
        faded = wiki == meetings and inner[:1] and inner[0] in FADED
        if wiki == meetings and (inner[:2] == WIKI_DECISIONS or (faded and inner[1:3] == WIKI_DECISIONS)):
            return ()                       # so is a decision page, which carries its question's zone and parties
        if faded and inner[1:3] == WIKI_ANSWERS:
            return ()                       # and a raw answer that faded with it
        if "raw" in inner[:-1]:
            return None
        if wiki == meetings and (inner[0] == WIKI_QUESTIONS or inner[:2] in (("wiki", "entities"), ("wiki", "sources"))
                                 or (inner[0] in FADED and inner[1:3] in (("wiki", "sources"), ("wiki", "entities")))):
            return ()
        return WALLS_KEYS
    return None


def form_candidates(ws: Workspace) -> List[Path]:
    """Every page whose frontmatter the full walls check reads for its form:
    the wiki pages, the meeting pages and questions."""
    pages = set(ws.wiki_files) | {p for p in ws.meetings if p.exists()}
    return sorted(p for p in pages if p.is_file())


def form_findings(ws: Workspace, pages: List[Tuple[Path, Optional[str]]]) -> List[Finding]:
    """A page the walls read (form_scope) whose frontmatter can be read two
    ways (garrick_lib's frontmatter_form_problem): a key quoted, tagged,
    written with `?`, anchored, aliased, merged or in a flow, or given twice;
    a value opening a block, a tag, an anchor, an alias, or a list or quote
    not closed on its line; an indented line YAML reads as more of a value;
    or a frontmatter no plain `---` line closes. YAML honours each, so the
    page could say one party to the walls and another to every other
    reader. Or one whose party or zone the walls do not know
    (walls_value_problem). Refused, by the full check and the commit hook
    (#330). Each is (path, its text, or None to read it from disk)."""
    out = []
    for path, text in pages:
        scope = form_scope(ws, path)
        if scope is None:
            continue
        keys = scope or None
        problem = frontmatter_form_problem(text, keys) if text is not None else note_form(ws, path, keys)
        if problem:
            out.append(Finding(ERROR, "walls", rel(ws, path),
                               "%s: %s; write each key once, at the left margin, as `key: value`"
                               % (FRONTMATTER_PLAIN, problem), "A page's frontmatter can be read two ways"))
            continue
    return out


# The folder names the walls match a wiki's paths by. On a case-insensitive disk
# git keeps the case typed for a folder it does not yet track, so
# `Meetings/Wiki/People/pat.md` is the page `wiki/people/pat.md` to every reader
# but a comparison by exact case. In a wiki repository each folder of a staged
# path that is one of these names in any case is read as the name itself (#340).
WIKI_FOLDER_NAMES = {n.casefold(): n for n in (
    "Wikis", "Meetings", "Knowledge", "wiki", "raw", "inbox", "dormant", "archive", "people", "entities",
    "sources", "questions", "concepts", "lint")}
_WIKI_REPO = False


def wiki_case(name: str) -> str:
    """`name`, a path inside a wiki repository, with each folder that is one of
    WIKI_FOLDER_NAMES in any case or Unicode form spelt as the name; the file
    itself is left as it is. Only where the repository being checked is a
    wiki."""
    if not _WIKI_REPO:
        return name
    parts = name.split("/")
    return "/".join([WIKI_FOLDER_NAMES.get(unicodedata.normalize("NFC", x).casefold(), x) for x in parts[:-1]]
                    + parts[-1:])


def _staged_raw(repo: Path) -> Optional[Tuple[Path, List[str]]]:
    top = _git(["rev-parse", "--show-toplevel"], repo)
    if top is None:
        return None
    top_path = Path(top.strip()).resolve()
    names = _git(["diff", "--cached", "--name-only", "-z", "--diff-filter=ACMRT"], top_path)
    if names is None:
        return None
    return top_path, [n for n in names.split("\0") if n]


def staged_names(repo: Path) -> Optional[Tuple[Path, List[str]]]:
    """(top of the repository holding `repo`, every path added, copied, modified
    or renamed in its index, as the walls read it: wiki_case). None when it is
    not a repository."""
    raw = _staged_raw(repo)
    return None if raw is None else (raw[0], [wiki_case(n) for n in raw[1]])


def staged_gitlinks(repo: Path) -> List[str]:
    """Every path the index of the repository holding `repo` holds as a
    gitlink (mode 160000), a submodule: its pages are another repository's,
    which no hook of this one reads (#340)."""
    top = _git(["rev-parse", "--show-toplevel"], repo)
    if top is None:
        return []
    listing = _git(["ls-files", "--stage", "-z"], Path(top.strip()).resolve()) or ""
    return [e.split("\t", 1)[1] for e in listing.split("\0") if e.startswith("160000 ") and "\t" in e]


def staged_files(repo: Path) -> Optional[List[Tuple[Path, str]]]:
    """(path, staged text) for every text file added, copied, modified or renamed
    in the index of the repository holding `repo`. None when it is not one."""
    staged = _staged_raw(repo)
    if staged is None:
        return None
    top_path, names = staged
    _BLOBS.clear()      # the index is read afresh by whoever asks first
    out = []
    for name in names:
        path = top_path / wiki_case(name)
        if path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        data = _git_bytes(["show", ":" + name], top_path)
        if data is None:
            continue
        text = text_of(data) if len(data) <= MAX_STAGED_BYTES else None
        if text is None:
            continue
        out.append((path, text))
    return out


_BLOBS: Dict[Tuple[str, Tuple[str, ...]], Optional[bytes]] = {}   # what `git show :path` printed, once a run


def _git_bytes(args: List[str], cwd: Path) -> Optional[bytes]:
    # A staged file is read by several checks of one run: git is asked for it once. run_checks starts each run empty.
    keep = len(args) == 2 and args[0] == "show" and args[1].startswith(":")
    if keep and (str(cwd), tuple(args)) in _BLOBS:
        return _BLOBS[(str(cwd), tuple(args))]
    try:
        res = subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, timeout=60,
                             env=_git_env(cwd))
    except (OSError, subprocess.SubprocessError):
        return None
    got = res.stdout if res.returncode == 0 else None
    if keep:
        _BLOBS[(str(cwd), tuple(args))] = got
    return got


def git_view(ws: Workspace, committing: Path) -> Dict[Path, str]:
    """For every text file in the workspace's repositories whose working copy
    differs from git, or is gone from disk: the text git holds.

    The commit check reads the files it is not committing, the meetings and the
    other projects a quotation could come from, from disk. An edit left
    unstaged would then decide what the check sees, though the commit leaves
    that file as git holds it. So git's version counts too: for the repository
    being committed, its index, which is what the commit will hold; for every
    other, its last commit."""
    out: Dict[Path, str] = {}
    tops = workspace_repos(ws)
    if committing is not None and committing not in tops:
        # A repository inside a project, such as a Garrick checkout: its own
        # shipped files are shared wording, so an edit it leaves unstaged must
        # not decide what the check reads there either.
        tops = tops + [committing]
    for top in tops:
        if top == committing:
            names, spec = _git(["diff", "--name-only", "--no-renames", "-z"], top), ":%s"
        elif _git(["rev-parse", "--verify", "-q", "HEAD"], top) is not None:
            names, spec = _git(["diff", "HEAD", "--name-only", "--no-renames", "-z"], top), "HEAD:%s"
        else:
            continue  # nothing committed yet: the disk is all there is
        for name in (names or "").split("\0"):
            listed = Path(name).suffix.lower() in TEXT_SUFFIXES | {".eml"}
            if not name or not (listed or zone_home(ws, top / name) is not None):
                continue
            data = _git_bytes(["show", spec % name], top)
            text = text_of(data, strict=not listed) if data is not None and len(data) <= MAX_STAGED_BYTES else None
            if text is None:
                continue  # deleted in git too, or not text
            out[top / name] = text
    return out


def apply_git_view(ws: Workspace, committing: Path) -> None:
    """Read git's version of every file whose working copy differs (git_view)
    alongside the disk's. A meeting page or a Meetings question counts with
    the parties of both versions, one deleted from disk still counts, and one
    whose zone differs between the two names both, so that it is no zone's
    until they agree."""
    ws.git_view = git_view(ws, committing)
    folders = meeting_sources(ws.root)
    asked = ws.root / "Wikis" / "Meetings" / WIKI_QUESTIONS
    answered = [ws.root.joinpath("Wikis", "Meetings", *g, *WIKI_ANSWERS) for g in [()] + [(x,) for x in FADED]]
    decided = [ws.root.joinpath("Wikis", "Meetings", *g, *WIKI_DECISIONS) for g in [()] + [(x,) for x in FADED]]
    for path, text in sorted(ws.git_view.items()):
        is_answer = any(a in path.parents for a in answered)
        is_decision = any(d in path.parents for d in decided)
        question = asked in path.parents or is_answer or is_decision
        if (question or any(f in path.parents for f in folders)) and path.suffix.lower() == ".md":
            then = meeting_view(ws, path, parse_frontmatter_text(text), text)
            if path not in ws.meetings:
                if not path.exists():
                    ws.meetings[path] = then
                    if question:
                        ws.meeting_questions.add(path)
                    if is_answer:
                        ws.meeting_answers.add(path)
                    if is_decision:
                        ws.meeting_decisions.add(path)
                continue
            now = ws.meetings[path]
            if path in ws.misread:
                now.pop("parties", None)
                now.pop("zone", None)
                continue
            parties = as_list(now.get("parties"))
            now["parties"] = parties + [p for p in as_list(then.get("parties")) if p not in parties]
            if then.get("zone") and now.get("zone") and then.get("zone") != now.get("zone"):
                now["zone"] = [now["zone"], then["zone"]]       # two zones across the two versions: no zone may use it


def in_inbox(name: str, inbox: Tuple[str, ...]) -> bool:
    """Is `name`, a path inside a repository, anywhere below `inbox`, other
    than the inbox's own placeholder?"""
    parts = Path(name).parts
    n = len(inbox)
    return len(parts) > n and parts[:n] == inbox and parts[n:] != (".gitkeep",)


def repository_problem(ws: Workspace, top: Path) -> str:
    """Why the repository at `top` cannot be checked as part of the workspace,
    or "". The root, a zone and a repository inside a zone are as they were.
    One in or at the wikis is accepted only when its top resolves to exactly
    `Wikis/` or `Wikis/<wiki>` and its git directory is `<top>/.git`: a linked
    worktree put under Wikis/, or a GIT_WORK_TREE or `core.worktree` that moves
    the tree under another top, would leave the staged paths matching none of
    the places the walls read, and pass unread (#340)."""
    try:
        rtop = top.resolve()
        root = ws.root.resolve()
        wikis = (ws.root / "Wikis").resolve()
        zones = [z.resolve() for z in ws.zones]
        wiki_tops = {wikis} | {(ws.root / "Wikis" / d.name).resolve() for d in visible_dirs(ws.root / "Wikis")}
    except (OSError, RuntimeError):
        return "cannot be placed"
    if rtop == root or any(rtop == z or z in rtop.parents for z in zones):
        return ""
    if rtop not in wiki_tops:
        if rtop == wikis or wikis in rtop.parents:
            return ("is a repository inside the wikis that is not one of them, a linked worktree for one; its files "
                    "match none of the places the walls read")
        return "is not part of the workspace at %s" % ws.root
    if (top / ".git").is_symlink() or (top / ".git").is_file():
        return "has a .git that is %s" % WIKI_GIT_REASON.split("; ", 1)[0].replace("its .git is ", "", 1) \
            + "; " + WIKI_GIT_REASON.split("; ", 1)[1]
    gitdir = _git(["rev-parse", "--git-dir"], top)
    if gitdir is None or (top / gitdir.strip()).resolve() != (top / ".git").resolve():
        return ("has a git directory that is not its own .git, as with a linked worktree, GIT_WORK_TREE or "
                "core.worktree, so the paths it stages do not match the wiki the walls read")
    return ""


def _set_wiki_repo(ws: Workspace, top: Path, ok: bool) -> None:
    """Whether the repository being checked is a wiki, for wiki_case()."""
    global _WIKI_REPO
    try:
        rtop, wikis = top.resolve(), (ws.root / "Wikis").resolve()
        _WIKI_REPO = ok and (rtop == wikis or wikis in rtop.parents or rtop in {
            (ws.root / "Wikis" / d.name).resolve() for d in visible_dirs(ws.root / "Wikis")})
    except (OSError, RuntimeError):
        _WIKI_REPO = False


def staged_other_texts(repo: Path) -> List[Tuple[Path, str]]:
    """(path, text) of each staged file the text suffixes leave out that still decodes as UTF-8 text (a script, a
    log, a mail, a notebook, a file with no extension): what a person can read in it, the walls read. Office files
    and PDFs do not decode, and stay unread, as docs/principles.md says."""
    staged = _staged_raw(repo)
    if staged is None:
        return []
    top_path, names = staged
    out = []
    for name in names:
        path = top_path / wiki_case(name)
        if path.suffix.lower() in TEXT_SUFFIXES:
            continue
        data = _git_bytes(["show", ":" + name], top_path)
        text = text_of(data, strict=True) if data and len(data) <= MAX_STAGED_BYTES else None
        if text is None:
            continue
        out.append((path, text))
    return out


MEETINGS_INBOX = ("Wikis", "Meetings", "raw", "inbox")


def _repo_top(ws: Workspace, folder: Path) -> Optional[Path]:
    """The top of the git repository holding `folder`, when it is the workspace's
    own (the root, or a repository inside it); None otherwise."""
    top = _git(["rev-parse", "--show-toplevel"], folder)
    if top is None:
        return None
    top_path = Path(top.strip()).resolve()
    root = ws.root.resolve()
    return top_path if top_path == root or root in top_path.parents else None


def workspace_repos(ws: Workspace) -> List[Path]:
    """The tops of the workspace's own repositories: its zones', its wikis' and
    its root's, resolved."""
    tops = set()
    for folder in list(ws.zones) + [ws.root / "Wikis" / "Meetings", ws.root / "Wikis" / "Knowledge", ws.root]:
        top = _repo_top(ws, folder) if folder.is_dir() else None
        if top is not None:
            tops.add(top)
    return sorted(tops)


def ignored(ws: Workspace) -> set:
    """Every file and folder the workspace's own repositories ignore, listed
    once: what git would never commit, such as an installed package's README
    or a build's output, which the commit hook therefore never sees. A
    repository's list counts only for its own files: the root ignores the
    zones and the wikis whole, because each is a repository of its own, and
    that never hides them. The inboxes are ignored by design, and the inbox
    checks read them directly, never through this."""
    if ws.ignored is None:
        ws.ignored = set()
        wikis = ws.root / "Wikis"
        areas = list(ws.zones) + [wikis] + visible_dirs(wikis)
        for repo in [ws.root, wikis] + visible_dirs(wikis) + list(ws.zones):
            if not (repo / ".git").exists():
                continue
            # Named outright, so a `.git` that is not a repository fails here
            # rather than lending the folder the ignores of one above it.
            listing = _git(["--git-dir=" + str(repo / ".git"), "--work-tree=" + str(repo), "ls-files", "-z", "--others",
                            "--ignored", "--exclude-standard", "--directory"], repo) or ""
            for name in listing.split("\0"):
                path = repo / name.rstrip("/")
                if name and not any(a == path or path in a.parents for a in areas):
                    ws.ignored.add(path)
    return ws.ignored


def set_apart(ws: Workspace) -> set:
    """What the checks that read a project's own files leave out: what git
    ignores (see ignored), and every Garrick checkout kept in a project. A
    checkout cloned with its `.git` is a repository of its own and is never
    walked; one unpacked from a release ZIP has no `.git`, and is left out
    the same way, so its docs, examples and shipped rules are not read as the
    project's notes. Its shipped tree still counts as shared wording (see
    shared_files), and a commit of its files is still checked as the
    project's, by the commit hook, whichever repository makes it."""
    if ws.apart is None:
        ws.apart = ignored(ws) | set(checkouts(ws))
    return ws.apart


# The repository whose commit is being checked, in staged mode: the one whose
# git processes keep git's repository-local variables. None otherwise, when no
# commit is in hand and those variables, if the environment holds any, speak
# for no repository here.
_COMMITTING: Optional[Path] = None

# The top of the repository each folder belongs to, once looked up (see _own_top).
_OWN_TOP: Dict[Path, Optional[Path]] = {}


def _committing(repo: Optional[Path]) -> None:
    """Remember whose commit this run is checking, as the top of its repository.
    `None` forgets it: every git process then runs without git's
    repository-local variables."""
    global _COMMITTING
    _OWN_TOP.clear()        # a repository may have been made since the last run
    _COMMITTING = Path(repo).resolve() if repo is not None else None
    if _COMMITTING is None:
        return
    # Asked inside the committing repository, so with its own environment.
    top = _git(["rev-parse", "--show-toplevel"], _COMMITTING)
    if top and top.strip():
        _COMMITTING = Path(top.strip()).resolve()


def _own_top(folder: Path) -> Optional[Path]:
    """The nearest folder at `folder` or above it holding a `.git`: the top of
    the repository that folder belongs to, as far as the filesystem can say,
    and None when there is none above it. Kept per folder, and a walk, so it
    costs no git process.

    Which repository a folder belongs to is the question, and containment is no
    answer to it: the workspace's root repository holds every zone and both
    wikis, and each of those is a repository of its own."""
    resolved = Path(folder).resolve()
    if resolved not in _OWN_TOP:
        _OWN_TOP[resolved] = next((c for c in [resolved, *resolved.parents] if (c / ".git").exists()), None)
    return _OWN_TOP[resolved]


def _git_env(repo: Path) -> Optional[Dict[str, str]]:
    """The environment for a git process to be run against `repo`: this
    process's own for the repository being committed, whose temporary index the
    hook has to read, and one stripped of git's repository-local variables for
    every other repository (`foreign_git_env`). None leaves the child to
    inherit this process's environment.

    A folder goes with the commit when the repository it belongs to is the one
    being committed, which is its own top and not merely a folder above it. A
    project or a thread inside the committing zone is the zone's and keeps the
    variables; a zone inside the root repository, or a repository inside a
    project, is its own and does not."""
    if _COMMITTING is not None:
        resolved = Path(repo).resolve()
        if resolved == _COMMITTING or _own_top(resolved) == _COMMITTING:
            return None
    return foreign_git_env()


def _git(args: List[str], cwd: Path) -> Optional[str]:
    try:
        res = subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True, timeout=60,
                             env=_git_env(cwd))
    except (OSError, subprocess.SubprocessError):
        return None
    return res.stdout if res.returncode == 0 else None


# --------------------------------------------------------------------------- guard hooks (#685)

# The SHA-256 of the two guard hooks as this release ships them, the same digests as RELEASE_HOOKS in the status page's
# settings_guard.py. An installed workspace has no extras/hooks/ of its own (the hooks run from a Garrick download kept
# outside it), so the check compares with these. `tests/test_guard_hooks_check.py` fails when a release changes a hook file
# and leaves its digest here behind.
GUARD_RELEASE = {
    "zone_guard.py": "c78a9f7a3a602dc7aaefc46d448397323897629ce2b6a9374c0cffc1563ef799",
    "read_guard.py": "98ff9f9af8d1821b7ded5edb17f52f47076d1d401ffd7670453fe1151050b4e0",
}
GUARD_FIX_REPLACE = "Replace the Garrick download you keep with this release's"
GUARD_FIX_POINT = "Point the hook at the Garrick download you keep, as the hooks page says"


# ---------------------------------------------------------------------------
# The checks in check_more.py
#
# What only a full check runs is in check_more.py, beside this file. It is
# opened when one of its checks runs, and never for the wall check alone:
# --walls-only, --staged, --changed, --paths and `allow` run from this file
# and garrick_lib.py. Nothing that check_walls() reaches may move there.
# ---------------------------------------------------------------------------

class _Core:
    """This file, as check_more.py sees it: each attribute is the name in this module's globals when it is read, so it does not
    matter under which name this file was loaded, and a name that a test replaces here is replaced there. No check there binds a
    name of this file, so `core.name = ...` and `del core.name` are faults, and raise. `vars(core)` is this module's own globals
    and can be written: this finds a mistake, and is no boundary."""

    def __init__(self):
        object.__setattr__(self, "__dict__", globals())

    def __setattr__(self, name, value):
        raise AttributeError("check_more.py may not set check.py's %s" % name)

    def __delattr__(self, name):
        raise AttributeError("check_more.py may not delete check.py's %s" % name)


_MORE = None        # check_more.py, loaded once for this copy of check.py; never in sys.modules, where a second copy would find it


def _more():
    """check_more.py, loaded on first use. Raises what stopped it when the file is missing or does not load."""
    global _MORE
    if _MORE is None:
        import importlib.util
        path = Path(__file__).resolve().with_name("check_more.py")
        if not path.is_file():
            raise FileNotFoundError("%s is missing" % path)
        spec = importlib.util.spec_from_file_location("garrick_check_more", str(path))
        module = importlib.util.module_from_spec(spec)
        module.core = _Core()
        spec.loader.exec_module(module)
        _MORE = module
    return _MORE


def _run_more(name: str, ws: Workspace) -> List[Finding]:
    """One check of check_more.py. When the file cannot be loaded, the first of its checks says so, as one error for them all."""
    if getattr(ws, "more_stopped", None) is True:
        return []
    try:
        part = _more()
    except (Exception, SystemExit) as e:
        ws.more_stopped = True
        gone = isinstance(e, FileNotFoundError)
        return [Finding(ERROR, "updates", "System/tools/check_more.py",
                        "%s, so the check stopped before most of its checks, and no finding of theirs does not mean that all is "
                        "well; the walls were checked. It is Garrick's, so take it back from an update"
                        % ("is missing" if gone else "does not load (%s: %s)" % (type(e).__name__, e)),
                        "Most checks did not run, because a file Garrick ships %s" % ("is missing" if gone else "does not load"))]
    return getattr(part, name)(ws)


def check_claude_md(ws: Workspace) -> List[Finding]:
    return _run_more("check_claude_md", ws)


def check_memory(ws: Workspace) -> List[Finding]:
    return _run_more("check_memory", ws)


def check_zones(ws: Workspace) -> List[Finding]:
    return _run_more("check_zones", ws)


def check_hooks(ws: Workspace) -> List[Finding]:
    return _run_more("check_hooks", ws)


def check_cmux(ws: Workspace) -> List[Finding]:
    return _run_more("check_cmux", ws)


def check_outside_parts(ws: Workspace) -> List[Finding]:
    return _run_more("check_outside_parts", ws)


def check_names(ws: Workspace) -> List[Finding]:
    return _run_more("check_names", ws)


def check_projects(ws: Workspace) -> List[Finding]:
    return _run_more("check_projects", ws)


def check_mixed_papers(ws: Workspace) -> List[Finding]:
    return _run_more("check_mixed_papers", ws)


def check_threads(ws: Workspace) -> List[Finding]:
    return _run_more("check_threads", ws)


def check_history(ws: Workspace) -> List[Finding]:
    return _run_more("check_history", ws)


def check_changed_facts(ws: Workspace) -> List[Finding]:
    return _run_more("check_changed_facts", ws)


def check_concise_pages(ws: Workspace) -> List[Finding]:
    return _run_more("check_concise_pages", ws)


def check_resume(ws: Workspace) -> List[Finding]:
    return _run_more("check_resume", ws)


def check_deliverables(ws: Workspace) -> List[Finding]:
    return _run_more("check_deliverables", ws)


def check_anonymous(ws: Workspace) -> List[Finding]:
    return _run_more("check_anonymous", ws)


def check_todo(ws: Workspace) -> List[Finding]:
    return _run_more("check_todo", ws)


def check_questions(ws: Workspace) -> List[Finding]:
    return _run_more("check_questions", ws)


def check_decisions(ws: Workspace) -> List[Finding]:
    return _run_more("check_decisions", ws)


def check_links(ws: Workspace) -> List[Finding]:
    return _run_more("check_links", ws)


def check_obsidian_links(ws: Workspace) -> List[Finding]:
    return _run_more("check_obsidian_links", ws)


def check_meetings(ws: Workspace) -> List[Finding]:
    return _run_more("check_meetings", ws)


def check_people(ws: Workspace) -> List[Finding]:
    return _run_more("check_people", ws)


def check_inbox(ws: Workspace) -> List[Finding]:
    return _run_more("check_inbox", ws)


def check_knowledge(ws: Workspace) -> List[Finding]:
    return _run_more("check_knowledge", ws)


def check_raw(ws: Workspace) -> List[Finding]:
    return _run_more("check_raw", ws)


def check_generated(ws: Workspace) -> List[Finding]:
    return _run_more("check_generated", ws)


def check_recall(ws: Workspace) -> List[Finding]:
    return _run_more("check_recall", ws)


def check_preferences(ws: Workspace) -> List[Finding]:
    return _run_more("check_preferences", ws)


def check_review(ws: Workspace) -> List[Finding]:
    return _run_more("check_review", ws)


def check_updates(ws: Workspace) -> List[Finding]:
    return _run_more("check_updates", ws)


def check_connector_tools(ws: Workspace) -> List[Finding]:
    return _run_more("check_connector_tools", ws)


def check_guard_hooks(ws: Workspace) -> List[Finding]:
    return _run_more("check_guard_hooks", ws)


def check_machines(ws: Workspace) -> List[Finding]:
    return _run_more("check_machines", ws)


def check_home_setting(ws: Workspace) -> List[Finding]:
    return _run_more("check_home_setting", ws)


def check_extras(ws: Workspace) -> List[Finding]:
    return _run_more("check_extras", ws)


def check_app_behind(ws: Workspace) -> List[Finding]:
    return _run_more("check_app_behind", ws)


# Names that other tools and the tests read from this file.

def check_meeting_zones(*args, **kwargs):
    return _more().check_meeting_zones(*args, **kwargs)


def decision_sections(*args, **kwargs):
    return _more().decision_sections(*args, **kwargs)


def guard_shown(*args, **kwargs):
    return _more().guard_shown(*args, **kwargs)


def held_note(*args, **kwargs):
    return _more().held_note(*args, **kwargs)


def hook_path(*args, **kwargs):
    return _more().hook_path(*args, **kwargs)


def hook_word(*args, **kwargs):
    return _more().hook_word(*args, **kwargs)


def launchd_labels(*args, **kwargs):
    return _more().launchd_labels(*args, **kwargs)


def links_hub(*args, **kwargs):
    return _more().links_hub(*args, **kwargs)


def local_base_count(*args, **kwargs):
    return _more().local_base_count(*args, **kwargs)


def near_wording(*args, **kwargs):
    return _more().near_wording(*args, **kwargs)


def next_review_findings(*args, **kwargs):
    return _more().next_review_findings(*args, **kwargs)


def other_zone_paths(*args, **kwargs):
    return _more().other_zone_paths(*args, **kwargs)


def path_bases(*args, **kwargs):
    return _more().path_bases(*args, **kwargs)


def person_shape_problem(*args, **kwargs):
    return _more().person_shape_problem(*args, **kwargs)


def resume_block(*args, **kwargs):
    return _more().resume_block(*args, **kwargs)


def server_quiet(*args, **kwargs):
    return _more().server_quiet(*args, **kwargs)


def template_hints(*args, **kwargs):
    return _more().template_hints(*args, **kwargs)


def todo_action(*args, **kwargs):
    return _more().todo_action(*args, **kwargs)


def todo_next_findings(*args, **kwargs):
    return _more().todo_next_findings(*args, **kwargs)


def todo_owners(*args, **kwargs):
    return _more().todo_owners(*args, **kwargs)


def todo_shown(*args, **kwargs):
    return _more().todo_shown(*args, **kwargs)


# The checks a run over named paths makes whole, because each reads a handful of
# fixed files and walks no notes (run_path_checks).
PATH_CHECKS = [check_instructions, check_settings, check_context, check_skills]


ALL_CHECKS = [
    check_claude_md, check_instructions, check_settings, check_placeholders, check_context, check_memory, check_zones,
    check_hooks, check_cmux, check_outside_parts,
    check_skills, check_names, check_projects, check_mixed_papers, check_threads, check_history, check_changed_facts, check_concise_pages, check_resume, check_deliverables, check_anonymous,
    check_todo, check_questions, check_decisions, check_links, check_obsidian_links, check_meetings, check_people, check_walls, check_inbox, check_knowledge,
    check_raw, check_generated, check_recall, check_preferences, check_review, check_updates, check_connector_tools,
    check_guard_hooks,
    check_machines,
    check_home_setting,
]


APP_FOLDERS: Optional[List[Path]] = None       # where Garrick.app is looked for; None is the two Applications folders. Tests set it


# The extras checks (#872, #933) go before the home setting, which stays last.
CHECKS.insert([c for c, _ in CHECKS].index("home"), ("extras", "Extras"))
ALL_CHECKS.insert(ALL_CHECKS.index(check_home_setting), check_extras)
ALL_CHECKS.insert(ALL_CHECKS.index(check_home_setting), check_app_behind)
EAR_GROUP["extras"] = "{n} extras are not working as their manifests say"


def without_collection(work: Callable) -> Callable:
    """`work` with Python's search for reference cycles put off until it ends. The index of wording is millions of sets
    that hold no cycle, and the search would read them all again and again."""
    @functools.wraps(work)
    def run(*args, **named):
        on = gc.isenabled()
        gc.disable()
        try:
            return work(*args, **named)
        finally:
            if on:
                gc.enable()
    return run


@without_collection
def run_checks(root: Path, walls_only: bool = False, staged: Optional[Path] = None, quick: bool = False,
               use_ledger: bool = True) -> List[Finding]:
    """Every check, or with `walls_only` the walls check alone. With `staged`, a
    folder inside a git repository, the walls check alone on what it has staged.
    With `quick`, every check but the comparison of wording: whether a project
    file, a person page or a Knowledge page repeats a meeting. That comparison
    reads every meeting and project file, and is most of the time a full check
    takes on a large workspace; the commit hook still runs it on what is staged.
    Findings the user allowed once (System/walls-allowed.json) are dropped, unless `use_ledger` is off."""
    _committing(Path(staged) if staged is not None else None)
    _BLOBS.clear()
    cache = NoteCache.for_repo(Path(staged)) if staged is not None else None
    ws = discover(Path(root).resolve(), cache)
    ws.quick = quick and staged is None
    findings: List[Finding] = []
    if staged is not None:
        findings = check_walls_staged(ws, Path(staged))
        cache.save()
        if use_ledger:
            findings = drop_allowed(ws, findings, allow_repo_top(Path(staged)),
                                    lambda paths: check_walls_staged(ws, Path(staged)))
    else:
        for check in ([check_walls] if walls_only else ALL_CHECKS):
            try:
                findings.extend(check(ws))
            except Exception as e:      # one check that trips over a file must not stop the others
                name = check.__name__.replace("check_", "", 1)
                findings.append(Finding(ERROR, name, "", "the check stopped: %s: %s" % (type(e).__name__, e),
                                        "A check stopped before it finished"))
        if use_ledger:
            findings = drop_allowed(ws, findings, None, lambda paths: run_path_checks(ws.root, paths))   # the touched files only
    order = {c: i for i, (c, _) in enumerate(CHECKS)}
    findings.sort(key=lambda f: (order.get(f.check, 99), f.severity != ERROR, f.path, f.message))
    return findings


def run_path_checks(root: Path, paths: List[str], use_ledger: bool = False) -> List[Finding]:
    """The findings a whole run reports for the named files (root-relative), and
    no others, without reading the rest of the workspace (#412): what an update
    asks of the files it wrote.

    It makes four kinds of check. The placeholders check, on those files alone.
    The instructions, settings, context and skills checks, whole, since each
    reads a few fixed files and walks no notes. The walls check, per file
    (walls_for_file and form_findings, the readings of the full run), for a
    file in a project, for a zone's own file (zone_home) and for one in a wiki;
    only then are the wiki pages and the meetings indexed.

    It does not run what only a whole run can see: a finding that rests on the
    notes round a file (links, meetings, people, knowledge, raw records, inboxes,
    the history), nor check_claude_md and check_updates, which look for files
    that an update does not write. A caller that needs those runs the whole check.
    With `use_ledger`, what the user let through is left out, as in a whole run;
    `allow`, which asks what there is to let through, does not use it."""
    _BLOBS.clear()
    root = Path(root).resolve()
    ws = discover(root, None, light=True)
    wanted = {Path(p).as_posix() for p in paths}
    files = [root / p for p in sorted(wanted)]
    findings: List[Finding] = []
    for check in PATH_CHECKS:
        try:
            findings.extend(check(ws))
        except Exception as e:
            name = check.__name__.replace("check_", "", 1)
            findings.append(Finding(ERROR, name, "", "the check stopped: %s: %s" % (type(e).__name__, e),
                                    "A check stopped before it finished"))
    try:
        findings.extend(check_placeholders(ws, files))
    except Exception as e:
        findings.append(Finding(ERROR, "placeholders", "", "the check stopped: %s: %s" % (type(e).__name__, e),
                                "A check stopped before it finished"))
    wikis = root / "Wikis"
    areas = [wikis] + list(ws.zones)
    reads = [f for f in files if f.is_file() and not f.is_symlink() and any(a in f.parents for a in areas)
             or zone_home(ws, f) is not None and os.path.lexists(f)]
    if reads:
        try:
            ws = discover(root, None)            # the walls read the meetings and the wiki pages
            for f in reads:
                own = zone_home(ws, f) is not None
                if own and any(x in unchecked(ws) for x in (f, *f.parents)):
                    continue            # git ignores it, so no commit holds it
                if own and (found := symlink_finding(ws, f)) is not None:
                    findings.append(found)
                    continue
                if f.suffix.lower() not in TEXT_SUFFIXES and not own:
                    continue
                text = own_text(f) if own else read_text(f)
                if text:
                    findings.extend(zone_findings_for_file(ws, f, text))
            findings.extend(form_findings(ws, [(f, None) for f in reads if f.suffix.lower() == ".md"]))
        except Exception as e:
            findings.append(Finding(ERROR, "walls", "", "the check stopped: %s: %s" % (type(e).__name__, e),
                                    "A check stopped before it finished"))
    findings = [f for f in findings if f.path in wanted or not f.path]
    if use_ledger:
        findings = drop_allowed(ws, findings)
    order = {c: i for i, (c, _) in enumerate(CHECKS)}
    findings.sort(key=lambda f: (order.get(f.check, 99), f.severity != ERROR, f.path, f.message))
    return findings


# ---------------------------------------------------------------------------
# Reports
# ---------------------------------------------------------------------------

def _counts(findings: List[Finding]) -> Tuple[int, int]:
    errors = sum(1 for f in findings if f.severity == ERROR)
    return errors, sum(1 for f in findings if not f.allowed) - errors


def _plural(n: int, word: str) -> str:
    return "%d %s%s" % (n, word, "" if n == 1 else "s")


def report_text(findings: List[Finding], root: Path) -> str:
    lines = ["Garrick check: %s" % root, ""]
    try:
        waiting = load_context(root)["pending"] and (Path(root) / "System" / "context.md").is_file()
    except Exception:
        waiting = False
    if waiting:        # in this report only: the findings, and so the JSON, are the same either way
        lines += ["The zone walls migration waits: the Zones table has no Walled column, so each zone's flag is "
                  "worked out from the old party flags. Run the update and read what it shows.", ""]
    titles = dict(CHECKS)
    current = None
    for f in findings:
        if f.check != current:
            if current is not None:
                lines.append("")
            lines.append(titles.get(f.check, f.check))
            current = f.check
        lines.append("  %-7s %s: %s%s" % ("allowed" if f.allowed else f.severity, f.path, f.message, " (%s)" % say_lines(f.lines).lower() if f.lines else ""))
    if findings:
        lines.append("")
    errors, warnings = _counts(findings)
    if not errors and not warnings:
        lines.append("No problems found.")
    else:
        lines.append("%s, %s." % (_plural(errors, "error"), _plural(warnings, "warning")))
    return "\n".join(lines)


def report_ear(findings: List[Finding]) -> str:
    """At most three short sentences, answer first."""
    findings = [f for f in findings if not f.allowed]
    errors, warnings = _counts(findings)
    if not findings:
        return "All clear."
    if errors:
        head = "%s problem%s" % (say(errors), "" if errors == 1 else "s")
        if warnings:
            head += " and %s warning%s" % (say(warnings).lower(), "" if warnings == 1 else "s")
    else:
        head = "No problems, %s warning%s" % (say(warnings).lower(), "" if warnings == 1 else "s")
    sentences = [head + "."]

    groups: List[Tuple[str, List[Finding]]] = []
    for sev in (ERROR, WARNING):
        for check, _ in CHECKS:
            members = [f for f in findings if f.check == check and f.severity == sev]
            if members:
                groups.append((check, members))

    def spoken(group: Tuple[str, List[Finding]]) -> str:
        check, members = group
        if len(members) == 1 and members[0].ear:
            text = members[0].ear
        else:
            text = EAR_GROUP[check].format(n=say(len(members)).lower())
        return text[0].upper() + text[1:] + "."

    if len(groups) <= 2:
        sentences += [spoken(g) for g in groups]
    else:
        rest = sum(len(m) for _, m in groups[1:])
        sentences.append(spoken(groups[0]))
        sentences.append("%s more in the full report." % say(rest))
    return " ".join(sentences[:3])


# What a refusal ends with: the fix for its own kind of finding, never a fix that does not apply. The first
# phrase that a finding's message holds picks it; every one ends in "commit again", which the status page's
# commit actions read to tell a wall's refusal from any other line (extras/status/page_action.py).
TAKE_OUT = "Take it out and commit again; only if you mean it, git commit --no-verify."
STAGED_FIXES = (
    # a party changed on disk and not staged: the two must agree
    (("on disk from the one staged", "on disk from the ones staged"),
     "Stage that change or undo it, then commit again."),
    # a page that names no zone, nothing says whose it is: give it one, or leave it out
    (("names no zone", "that no page cites"),
     "Give it a `zone:`, or take the mention out, and commit again."),
    # a page not finished, or a mail not yet answered: finish it first
    (("an unfinished", "not filed until the user has answered"),
     "Finish or file it first, or take the mention out, and commit again."),
    # a finding that cannot be read, or that is not a crossing: the message holds the fix
    (("cannot be read", "cannot be checked", "cannot be placed", "cannot read it", "not checked", "symbolic link", "submodule",
      "is reserved", "was not read", "write each key once"),
     "Make that change, then commit again."),
)


def staged_fix(message: str) -> str:
    """The end of one refusal line: the fix that belongs to this finding."""
    low = message.lower()
    if "is walled and" not in low:
        for phrases, fix in STAGED_FIXES:
            if any(p.lower() in low for p in phrases):
                return fix
        if "so the walls" in low or "the walls cannot" in low or "until it does" in low:
            return "Make that change, then commit again."
    return TAKE_OUT


# ---------------------------------------------------------------------------
# Allow once: a finding the user let through, for as long as its file is as it was
# ---------------------------------------------------------------------------

# The ledger is System/walls-allowed.json (garrick_lib.py). The hook reads it once and drops a finding whose path,
# id and git blob id all match an entry. Two callers write one: allow_command(), from a terminal, and the status page's walls-allow,
# after it showed both texts (#550); the page's walls-unallow takes an entry away. Neither of the page's verbs runs in a terminal.

def finding_rule(f: Finding) -> str:
    """The kind of a finding, as the hook's report and the ledger name it."""
    return refusal_kind(f.message)


def finding_token(f: Finding) -> str:
    """What a finding's id is taken over besides its path and kind: the text of the finding. The one place to
    change if a finding comes to carry the matched text on its own."""
    return f.token or f.message


def finding_id(f: Finding) -> str:
    return f.fid or allow_finding_id(f.path, finding_rule(f), finding_token(f))


def allowable(f: Finding) -> bool:
    """Whether the user may let a finding through: a wall refusal about a file of the workspace, of a kind the
    ledger holds. A finding about something that could not be read, a file waiting in an inbox, or a repository
    the walls cannot place is never allowed."""
    return (f.severity == ERROR and f.check == "walls" and bool(f.path) and not Path(f.path).is_absolute()
            and finding_rule(f) in ALLOW_RULES and staged_fix(f.message) in ALLOWED_FIXES)


# What a refusal ends with when the user may let it through: material to take out (a link, an embed, a path, a copy),
# or a page that names no zone. A refusal whose fix is a change of the hub, a staging, a finished page or
# a file that could not be read is not a judgment about the material, and is never allowed.
ALLOWED_FIXES = {TAKE_OUT, staged_fix("names no zone")}


def index_blobs(top: Path) -> Dict[str, str]:
    """Git's blob id of every file in the index of the repository at `top`, by path in any case: what the commit
    holds, with nothing hashed here."""
    listing = _git(["ls-files", "-s", "-z"], top) or ""
    blobs: Dict[str, str] = {}
    for entry in listing.split("\0"):
        meta, _, name = entry.partition("\t")
        parts = meta.split()
        if name and len(parts) == 3 and parts[2] == "0":
            blobs[name.casefold()] = parts[1]
    return blobs


def disk_blob(path: Path) -> Optional[str]:
    """Git's blob id of a file as it is on disk, from the repository it is in."""
    if path.is_symlink():          # git holds where a link leads, not what is there
        data = os.fsencode(os.readlink(path))
        return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()
    got = _git(["hash-object", "--", path.name], path.parent)
    return got.strip() if got and got.strip() else None


RUNS_KEPT = 2000      # an allowance for more runs than this keeps their number alone


def allow_bound(f: Finding, blob: str) -> str:
    """What an allowance of `f` is bound to, as the ledger's `blob` holds it. For a file of a project, and for any whole
    copy, the file's blob id: it ends at the next change. For a zone's own file the crossing: the file, the kind and the
    source are in the id (Finding.token), and this is the number of runs of words, the files of the source that hold
    them, each as 8 characters of its path's SHA-256, and the runs, each as 8 characters of a digest. In the file itself
    the first two may fall and neither may grow. A `Todo.md` changes every day, and an allowance that ended each time
    would stop each commit of the list. The runs say which line it was, once it is in `archive/`."""
    if not (f.source and f.token == f.source):
        return blob
    runs_ = sorted(map(run_mark, f.held)) if len(f.held) <= RUNS_KEPT else []
    return "runs:%d:%s:%s" % (f.runs, ",".join(sorted(map(path_mark, f.files))), ",".join(runs_))


def path_mark(path: str) -> str:
    return hashlib.sha256(path.encode("utf-8")).hexdigest()[:8]


def run_mark(run: int) -> str:
    return path_mark("run %d" % run)


def own_allowed(ws: Workspace, f: Finding, entries: List[dict], blob_of: Callable[[str], Optional[str]],
                last: Optional[Callable[[str], set]] = None) -> bool:
    """Is `f`, a finding in a zone's own file, covered by the committed ledger? By an entry for its crossing
    (allow_bound), or by one for the whole file as it is: a whole copy that was let through covers what the copy holds.

    `last`, at a commit, gives the blobs that the last commit holds at a path; None in the full check.

    Under `archive/` two entries for another place of the zone count. One for the place the file was put away from,
    `archive/` taken out, once nothing is there: the file as it was, and at a commit only when the last commit holds it
    there, or here already. And, in the full check, one for that place or for the
    zone's list, when each run of words is one that was let through: a finished line. At a commit that is
    brings_something(), which knows what the last commit held."""
    parts = Path(f.path).parts
    zone, rule = "/".join(parts[:2]) + "/", finding_rule(f)
    came_from = zone + "/".join(parts[3:]) if len(parts) > 3 and parts[2].lower() == "archive" else ""
    for e in entries:
        here = e["path"] == f.path
        if not here and not (came_from and e["path"] in (came_from, zone + "Todo.md")):
            continue
        bound = re.fullmatch(r"runs:(\d{1,9}):([0-9a-f,]+):([0-9a-f,]*)", e["blob"])
        if bound:
            if f.source and e["id"] == allow_finding_id(e["path"], rule, f.source) and f.runs <= int(bound.group(1)) \
                    and set(map(path_mark, f.files)) <= set(bound.group(2).split(",")) \
                    and (here or last is None and f.held and set(map(run_mark, f.held)) <= set(bound.group(3).split(","))):
                return True
        elif (e["rule"] == "copy" or e["id"] == allow_finding_id(e["path"], rule, f.message)) and e["blob"] == blob_of(f.path) \
                and (here or e["path"] == came_from and blob_of(came_from) is None and not os.path.lexists(ws.root / came_from)
                     and (last is None or e["blob"] in last(came_from) | last(f.path))):
            return True
    return False


def followed_entries(root: Path, findings: List[Finding]) -> List[List[str]]:
    """[[path, id]] of each committed allowance whose file went to a zone's `archive/` and that covers a finding there (own_allowed)."""
    ws, entries = discover(root, None), allow_committed(root)
    return [[e["path"], e["id"]] for e in entries for f in findings
            if f.check == "walls" and f.path != e["path"] and zone_home(ws, ws.root / f.path) is not None
            and own_allowed(ws, f, [e], lambda p: disk_blob(ws.root / p))]


def drop_allowed(ws: Workspace, findings: List[Finding], top: Optional[Path] = None,
                 rerun: Optional[Callable[[List[str]], List[Finding]]] = None) -> List[Finding]:
    """The findings left once the allowed ones are taken out. With `top`, the repository being committed, a blob
    id comes from its index; without, from the file on disk, and only for the files that have a finding the
    ledger could cover. The ledger is the committed one, read once; a missing or unreadable one drops nothing.

    A file of a project is cleared only when every finding it has is covered. In a zone's own file each finding is
    covered on its own (own_allowed), and without `top` it is not taken out but kept as a warning that says it was
    allowed, since it stays until the words go. `rerun` is not used: no finding leaves a second one out."""
    ledger = allow_set(ws.root)
    if not ledger:
        return findings
    index: Optional[Dict[str, str]] = None
    disk: Dict[str, Optional[str]] = {}

    committed: Optional[Dict[str, set]] = None

    def name_of(path: str) -> Optional[str]:
        try:
            return (ws.root / path).relative_to(top).as_posix()
        except ValueError:
            return None

    def last(path: str) -> set:
        """The blobs the last commit holds at `path`, in any letter case or form of an accent. None of them when git gives no
        answer: a first commit, say."""
        nonlocal committed
        if committed is None:
            committed = {}
            for entry in (_git(["ls-tree", "-r", "-z", "HEAD"], top) or "").split("\0"):
                meta, _, name = entry.partition("\t")
                if name:
                    committed.setdefault(_key(name), set()).add(meta.split()[2])
        return committed.get(_key(name_of(path) or ""), set())

    def blob_of(path: str) -> Optional[str]:
        nonlocal index
        if top is not None:
            if index is None:
                index = index_blobs(top)
                index.update({_key(name): blob for name, blob in index.items() if _key(name) not in index})
            name = name_of(path)
            return None if name is None else index.get(name.casefold(), index.get(_key(name)))
        if path not in disk:
            disk[path] = disk_blob(ws.root / path)
        return disk[path]

    own = [f for f in findings if allowable(f) and zone_home(ws, ws.root / f.path) is not None]
    if own:
        entries = allow_committed(ws.root)
        let = {id(f) for f in own if own_allowed(ws, f, entries, blob_of, last if top is not None else None)}
        for f in own:
            if id(f) in let and top is None:
                f.fid, f.allowed, f.severity = finding_id(f), True, WARNING
                f.message += "; you allowed it"
        findings = [f for f in findings if id(f) not in let or f.allowed]
    covered = {(p, i) for p, i, _ in ledger}
    apart = {id(f) for f in own}
    touched = {f.path for f in findings if id(f) not in apart and allowable(f) and (f.path, finding_id(f)) in covered}
    if not touched:
        return findings
    full = findings
    kept = [f for f in findings if f.path not in touched]
    for path in sorted(touched):
        kept += [f for f in findings if f.path == path and f.check != "walls"]    # only wall findings are ever dropped
        here = [f for f in full if f.path == path and f.check == "walls"]
        mine = [f for f in here if allowable(f)]
        blob = blob_of(path)
        if blob is not None and mine and all((path, finding_id(f), blob) in ledger for f in mine):
            kept += [f for f in here if not allowable(f)]
        else:
            kept += here or [f for f in findings if f.path == path and f.check == "walls"]
    return kept


def allow_repo_top(folder: Path) -> Optional[Path]:
    top = _git(["rev-parse", "--show-toplevel"], folder)
    return Path(top.strip()).resolve() if top else None


def refused_by_file(findings: List[Finding]) -> Dict[str, List[Finding]]:
    out: Dict[str, List[Finding]] = {}
    for f in findings:
        if f.severity == ERROR:
            out.setdefault(f.path, []).append(f)
    return out


def kind_counts(found: List[Finding]) -> str:
    counts: Dict[str, int] = {}
    for f in found:
        counts[finding_rule(f)] = counts.get(finding_rule(f), 0) + 1
    return ", ".join("%d %s" % (n, k) for k, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))


def shell_word(text: str) -> str:
    return text if re.fullmatch(r"[A-Za-z0-9_./@%+=:,-]+", text) else "'" + text.replace("'", "'\\''") + "'"


def allow_prefix() -> str:
    """The command that allows, written to run from the folder the hook runs in (a zone's), not only from the
    workspace root: this file's path from there. The path argument stays the workspace's."""
    tool = Path(__file__).resolve()
    try:
        shown = os.path.relpath(str(tool), str(Path.cwd()))
    except ValueError:
        shown = str(tool)
    return "python3 %s allow" % shell_word(shown)


def prints_for_assistant(json_out: bool = False, staged: bool = False, ear: bool = False) -> bool:
    """Whether the check prints for an assistant, not a person at a terminal: `--json`, or the stream it prints to
    (stderr for the hook's report, else stdout) not a terminal. The one test for what an assistant is not shown."""
    stream = sys.stderr if staged and not ear else sys.stdout
    try:
        return bool(json_out) or not stream.isatty()
    except (AttributeError, ValueError):
        return True


def say_lines(lines: Iterable[int], most: int = 6) -> str:
    """\"Line 12\", \"Lines 12 and 40\", \"Lines 3, 9, 12 and 4 more\"; \"\" for none. Where a finding is, never what it says."""
    all_ = sorted(set(lines))
    shown = [str(n) for n in (all_ if len(all_) <= most else all_[:most - 1])]
    if len(all_) > most:
        shown.append("%d more" % (len(all_) - len(shown)))
    return "" if not all_ else "Line %s" % shown[0] if len(all_) == 1 else "Lines %s and %s" % (", ".join(shown[:-1]), shown[-1])


def in_lines(f: Finding) -> str:
    return " %s." % say_lines(f.lines) if f.lines else ""


def hook_fix(message: str) -> str:
    """staged_fix(), for the hook's own lines. The way past the whole check (`git commit --no-verify`) is the
    user's, so it is named only where a person is reading (git runs the hook with no stdin, so stdin says nothing):
    for an assistant the allow command stands in its place."""
    fix = staged_fix(message)
    return fix if not prints_for_assistant(False, True) else fix.replace("; only if you mean it, git commit --no-verify", "")


def report_short(findings: List[Finding]) -> str:
    """The hook's report: a file with one refusal keeps its own line; a file with several gets one line with the
    kind of each and a count. The command that lets one through, once, comes first. The full list is --verbose, from the zone folder."""
    lines = []
    first = None
    for path, found in refused_by_file(findings).items():
        if len(found) == 1:
            f = found[0]
            lines.append("Commit refused: %s %s.%s %s" % (f.path, f.message, in_lines(f), hook_fix(f.message)))
        else:
            where = in_lines(Finding(ERROR, "walls", path, "", lines=[n for f in found for n in f.lines]))
            lines.append("Commit refused: %s holds %d refusals (%s).%s Take them out and commit again; "
                         "--verbose lists each." % (path, len(found), kind_counts(found), where))
        if first is None:
            first = next((f for f in found if allowable(f)), None)
    if first is not None:        # first, not last: what reads a refusal back (the page, scaffold.py) takes the last line
        prefix = allow_prefix()
        holds = "while the file stays as it is" if allow_bound(first, "") == "" else "while it does not grow"
        lines.insert(0, "To let a refusal through, once, %s: %s <path> [<id>]; "
                     "with no id it lists each id, for example %s %s %s"
                     % (holds, prefix, prefix, shell_word(first.path), finding_id(first)))
    return "\n".join(lines)


def report_verbose(findings: List[Finding]) -> str:
    """Every refusal on a line of its own, as the hook used to print them, with the id that lets it through."""
    lines = []
    for f in (f for f in findings if f.severity == ERROR):
        line = "Commit refused: %s %s.%s %s" % (f.path, f.message, in_lines(f), hook_fix(f.message))
        lines.append(line + ("  [id %s, %s]" % (finding_id(f), finding_rule(f)) if allowable(f) else ""))
    return "\n".join(lines)


def allow_files(root: Path, path: str):
    """(findings, blob, top) for a file of the workspace: what the wall check says about it now, the blob id of the
    file as that check read it, and the repository it is in. Read from the index when the file is staged, else
    from the file on disk (the walls check of the named file, as an update asks it). None when the file is not
    in a repository of the workspace."""
    file = root / path
    top = _git(["rev-parse", "--show-toplevel"], file.parent if file.parent.is_dir() else root)
    if top is None:
        return None
    top_path = Path(top.strip()).resolve()
    try:
        name = file.resolve().relative_to(top_path).as_posix()
    except ValueError:
        return None
    staged = _git(["diff", "--cached", "--name-only", "-z", "--", name], top_path) or ""
    global _DEDUP_OFF
    _DEDUP_OFF = True            # every finding the file has, the second about a party already named included
    try:
        if staged.strip("\0"):
            found = run_checks(root, staged=top_path, use_ledger=False)
            blob = index_blobs(top_path).get(name.casefold())
        else:
            found = run_path_checks(root, [path])
            blob = disk_blob(file)
    finally:
        _DEDUP_OFF = False
    return [f for f in found if f.path == path and allowable(f)], blob, top_path


STRAY_SAID = " The ledger on disk differed from the committed one; its uncommitted entries were dropped, not committed."


def allow_page(root: Path, path: str, fid: Optional[str], by: str, remove: bool = False) -> Tuple[int, str]:
    """Write or take away one allowance. (0, what was done) or (1, why not). `by` is "terminal" or "page"; the
    caller has settled that it is one (allow_may_write). Without an id, lists the file's findings and
    writes nothing."""
    root = Path(root).resolve()
    path = Path(path).as_posix()
    if path.startswith("/") or ".." in path.split("/") or not path:
        return 1, "name the file by its path from the workspace root, such as Zones/Work/Acme/Notes.md"
    if remove:
        if not fid:
            return 1, "name the finding to take away: allow --remove <path> <id>"
        stray = allow_stray(root)
        if not allow_remove(root, path, fid):
            return 1, "no allowance for %s with the id %s%s" % (path, fid, STRAY_SAID if stray else "")
        said = allow_commit(root, "Walls: take away an allowance")
        return 0, "Allowance taken away.%s%s" % (STRAY_SAID if stray else "", " The ledger was not committed: %s" % said if said else "")
    got = allow_files(root, path)
    if got is None:
        return 1, "%s is not in a repository of this workspace" % path
    found, blob, _ = got
    if not found:
        return 1, "no refusal that can be allowed for %s now" % path
    if not fid:
        return 0, "\n".join("%s  %s  %s%s" % (finding_id(f), finding_rule(f), f.message, " (%s)" % say_lines(f.lines).lower() if f.lines else "")
                             for f in found)
    hit = next((f for f in found if finding_id(f) == fid), None)
    if hit is None:
        return 1, "%s has no refusal with the id %s now" % (path, fid)
    if blob is None:
        return 1, "git has no blob id for %s, so nothing was allowed; stage the file first" % path
    stray = allow_stray(root)
    bound = allow_bound(hit, blob)
    entry = allow_add(root, path, fid, bound, finding_rule(hit), by)
    said = allow_commit(root, "Walls: allow one %s refusal once" % entry["rule"])
    return 0, "Allowed once: %s, a %s refusal. It holds %s.%s%s" % (
        path, entry["rule"], "until the file changes" if bound == blob else "while no more of it is added: the rest of the file may change", STRAY_SAID if stray else "", " The ledger was not committed: %s" % said if said else "")


def allow_command(argv: List[str]) -> int:
    """`check.py allow [--root R] [--remove] <path> [<id>]`: from a terminal only."""
    parser = argparse.ArgumentParser(prog="check.py allow", description="Let one wall refusal through, once, while its "
                                     "file stays as it is. Without an id, lists the file's refusals.")
    parser.add_argument("--root", help="workspace root (default: the workspace this script sits in)")
    parser.add_argument("--remove", action="store_true", help="take the allowance away instead")
    parser.add_argument("path", help="the file, from the workspace root")
    parser.add_argument("id", nargs="?", help="the refusal's id, as this command without one lists it")
    args = parser.parse_args(argv)
    if not allow_may_write("terminal"):
        print("check: an allowance is written from a terminal you type in; "
              "nothing was written", file=sys.stderr)
        return 2
    try:
        root = Path(args.root).expanduser().resolve() if args.root else workspace_root(Path(__file__).resolve().parent)
    except FileNotFoundError as exc:
        print("check: %s" % exc, file=sys.stderr)
        return 2
    path = args.path
    if os.path.isabs(path):
        try:
            path = Path(path).resolve().relative_to(root).as_posix()
        except ValueError:
            pass
    code, said = allow_page(root, path, args.id, "terminal", remove=args.remove)
    print(said, file=sys.stderr if code else sys.stdout)
    return code


def report_staged(findings: List[Finding], verbose: bool = False) -> str:
    """For the pre-commit hook: the short report, nothing when clear; with `verbose`, one line per wall broken."""
    return report_verbose(findings) if verbose else report_short(findings)


MERGE_SAID = " and its merge hooks (pre-merge-commit, post-merge, post-rewrite)"


def changed_files(top: Path, specs: List[str]) -> Optional[List[str]]:
    """The files, relative to the top of the repository `top`, that the commits `specs` changed: `A..B` is what
    changed from A to B, a lone commit is what that commit changed. Added, copied, modified, renamed or retyped; a
    file that is gone is not read. None when git cannot say. Read only: git is told to take no lock."""
    names = set()
    for spec in specs:
        if spec.startswith("-"):
            return None
        args = (["diff", "--name-only", "--diff-filter=ACMRT", "-z", spec, "--"] if ".." in spec else
                ["diff-tree", "--no-commit-id", "--name-only", "-r", "-z", "--root", "-m", "--diff-filter=ACMRT", spec, "--"])
        got = _git(args, top)
        if got is None:
            return None
        names.update(n for n in got.split("\0") if n)
    return sorted(names)


def changed_command(root: Path, specs: List[str], after: str = "merge") -> int:
    """`--changed`: after a merge, a fast-forward or a rebase has brought commits in, the walls check on the files
    they changed, read only, as the post-merge and post-rewrite hooks run it. The commits are in, so this refuses
    nothing: it says what the check finds, that the commits are in, and how to undo them, without doing it. Always 0."""
    cwd = Path.cwd()
    top = _git(["rev-parse", "--show-toplevel"], cwd)
    names = changed_files(Path(top.strip()), specs) if top else None
    if names is None:
        return 0
    base = Path(top.strip()).resolve()
    wanted = []
    for name in names:
        try:
            wanted.append((base / name).relative_to(root.resolve()).as_posix())
        except ValueError:
            continue
    if not wanted:
        return 0
    findings = [f for f in run_path_checks(root, wanted, use_ledger=True) if f.check == "walls" and f.severity == ERROR and f.path in set(wanted)]
    if findings:
        by_file = refused_by_file(findings)
        lines = ["Wall check: %d file%s that the commits just brought in would have been refused. The commits are "
                 "already in, so nothing was refused and nothing was undone:" % (len(by_file), "" if len(by_file) == 1 else "s")]
        lines += ["  %s %s" % (path, found[0].message + (" (%s)" % say_lines(found[0].lines).lower() if found[0].lines else "") if len(found) == 1 else "holds %d refusals (%s)" % (len(found), kind_counts(found)))
                  for path, found in by_file.items()]
        if after == "amend":     # an amend sets no ORIG_HEAD: the old commit is where the reflog says
            lines.append("To undo the amend, keeping its changes staged, you can run (it is not run for you): "
                         "git reset --soft HEAD@{1}")
        else:
            lines.append("To undo what was just brought in, you can run (it is not run for you, and it discards "
                         "uncommitted changes): git reset --hard ORIG_HEAD")
        print("\n".join(lines), file=sys.stderr)
    return 0


def install_hooks(root: Path) -> int:
    """The wall check in every zone's repository, in each wiki that is a
    repository, and in every repository inside a project, which checks its staged files against the walls of the
    project's party, as a zone's does."""
    ws = discover(root)
    code = 0
    for zone in ws.zones:
        try:
            hook = install_wall_hook(zone)
            print("%s: wall check installed at %s%s" % (zone.name, rel(ws, hook), MERGE_SAID))
        except MergeHookNotGarricks as exc:      # pre-commit and the other hooks are written; this one is left, and said
            print("%s: wall check installed at .git/hooks/pre-commit; %s" % (zone.name, exc))
        except (FileExistsError, FileNotFoundError) as exc:
            print("%s: %s" % (zone.name, exc), file=sys.stderr)
            code = 1
    for wiki in wiki_repos(ws):
        try:
            hook = install_wall_hook(wiki, wiki=True, root=ws.root)
            print("%s: wall check installed at %s%s" % (rel(ws, wiki), rel(ws, hook), MERGE_SAID))
        except MergeHookNotGarricks as exc:
            print("%s: wall check installed at .git/hooks/pre-commit; %s" % (rel(ws, wiki), exc))
        except (FileExistsError, FileNotFoundError) as exc:
            print("%s: %s" % (rel(ws, wiki), exc), file=sys.stderr)
            code = 1
    for repo, project, pfm in project_repos(ws):
        parties = ", ".join(strip_tag(t) for t in as_list(pfm.get("party"))) or "no party"
        try:
            hook = install_wall_hook(repo, nested=True)
            print("%s: wall check installed at %s%s, on %s's side" % (rel(ws, repo), rel(ws, hook), MERGE_SAID, parties))
        except MergeHookNotGarricks as exc:
            print("%s: wall check installed at .git/hooks/pre-commit, on %s's side; %s" % (rel(ws, repo), parties, exc))
        except (FileExistsError, FileNotFoundError) as exc:
            print("%s: %s" % (rel(ws, repo), exc), file=sys.stderr)
            code = 1
    return code


def finding_row(f: Finding) -> dict:
    row = asdict(f)
    del row["held"]
    return row


def report_json(findings: List[Finding], root: Path) -> str:
    errors, warnings = _counts(findings)
    allowed = [finding_row(f) for f in findings if f.allowed]     # let through by the user in a zone's own file, and there still: nothing to act on
    return json.dumps(dict({"root": str(root), "errors": errors, "warnings": warnings, "findings": [finding_row(f) for f in findings if not f.allowed]},
                           **({"allowed": allowed} if allowed else {})), indent=2)


def walls_cases(root: Path) -> int:
    """`--walls-cases`: the decide() rows of System/tools/walls-cases.md, run
    against this workspace's Zones table. 0 when each row run
    gives its expected answer, 1 when one does not, 2 when there is no table."""
    path = root / "System" / "tools" / "walls-cases.md"
    text = read_text(path)
    if text is None:                    # run from a Garrick clone, on a workspace that has not been updated yet
        path = Path(__file__).resolve().with_name("walls-cases.md")
        text = read_text(path)
    if text is None:
        print("check: %s is missing, so there are no cases to run" % path.relative_to(root).as_posix(), file=sys.stderr)
        return 2
    context = load_context(root)
    ran, skipped, failed = run_wall_cases(context, text)
    print("%d wall cases run against this workspace's Zones table, %d failed, %d skipped."
          % (ran, len(failed), len(skipped)))
    for line in failed:
        print("  failed  " + line)
    for line in skipped:
        print("  skipped " + line + ": the table holds no zone for that role")
    roles = zone_roles(context)
    if "near" not in roles or "far" not in roles:
        print("  no wall row ran: the Zones table holds fewer than two walled zones, so nothing was "
              "checked about walls")
        return 1
    return 1 if failed or not ran else 0


def refusals_report(root: Path) -> str:
    """The last 30 days of wall refusals as plain text (#541): refusals, not finding lines (one per time and
    repository, as garrick_lib's refusal_counts() counts them), the kinds within them, the days they fell, and the
    refusals a commit followed within ten minutes (overridden), so the figures share one unit. A repository nested in
    a zone is said apart; a kind this release no longer produces is marked as from an older release. Counts only: the
    record holds no path, name or text. "" when there is no record or it holds no refusal."""
    got = refusal_counts(root)
    if not got or not (got["kinds"] or got.get("nested")):
        return ""
    older = set(got.get("older") or ())

    def kinds(d: Dict[str, int]) -> str:
        return ", ".join("%s %d%s" % (k, n, " (older release)" if k in older else "") for k, n in sorted(d.items()))

    def counted(n: int) -> str:
        return "%d refusal%s" % (n, "" if n == 1 else "s")
    text = ""
    if got["kinds"]:
        n = got.get("refusals", 0)
        days = ", ".join(datetime.date.fromisoformat(d).strftime("%d %b") for d in got["days"])
        text = "Wall refusals, 30 days: %s, of kinds %s. Days: %s. Overridden: %d of %d." % (
            counted(n), kinds(got["kinds"]), days, got["overridden"], n)
    if got.get("nested"):
        text += "%s %s in repositories nested in a zone, of kinds %s." % (
            " " if text else "Wall refusals, 30 days:", counted(got["nested"]), kinds(got.get("nested_kinds") or {}))
    return text


ROAMING_COMMIT_SAID = ("Commit refused: this machine holds a copy of the workspace that only receives (its role is roaming), "
                       "and the server commits. Put what you want kept in a drop folder (Inbox/), and the server files it.")


def machine_role() -> str:
    """This machine's role (machine.py), solo when machine.py is not beside this file or cannot be read."""
    try:
        import machine
        return machine.role()
    except Exception:
        return "solo"


def main(argv: Optional[List[str]] = None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    if argv[:1] == ["allow"]:
        return allow_command(argv[1:])
    parser = argparse.ArgumentParser(description="Check a Garrick workspace against its rules.")
    parser.add_argument("--root", help="workspace root (default: the workspace this script sits in, else the current folder's)")
    fmt = parser.add_mutually_exclusive_group()
    fmt.add_argument("--ear", action="store_true", help="at most three short sentences, for reading aloud")
    fmt.add_argument("--json", action="store_true", help="machine-readable output")
    parser.add_argument("--walls-only", action="store_true", help="run the walls check alone")
    parser.add_argument("--quick", action="store_true",
                        help="leave out the comparison of wording with the meetings, the slow part on a large workspace")
    parser.add_argument("--paths", nargs="+", metavar="PATH",
                        help="report only the findings for these files (relative to the root), reading no more of "
                             "the workspace than they need; what an update asks of the files it wrote")
    parser.add_argument("--changed", nargs="+", metavar="REV",
                        help="the walls check, read only, on the files these commits changed in the current folder's "
                             "repository (`A..B` is what changed from A to B), and a report; it refuses nothing, "
                             "for the post-merge and post-rewrite hooks")
    parser.add_argument("--after", choices=("merge", "rebase", "amend"), default="merge",
                        help="with --changed: what brought the commits in, which decides how the report says to undo it")
    parser.add_argument("--staged", action="store_true",
                        help="check only the files staged in the current folder's git repository (implies --walls-only)")
    parser.add_argument("--install-hooks", action="store_true",
                        help="install the pre-commit wall check in every zone's repository, and in each repository inside a project")
    parser.add_argument("--walls-cases", action="store_true",
                        help="run the table of wall cases (System/tools/walls-cases.md) against this workspace's own "
                             "Parties table, with its tags in place of the fixture's")
    parser.add_argument("--version", action="store_true",
                        help="say which Garrick the workspace was installed from, for a bug report")
    parser.add_argument("--refusals", action="store_true",
                        help="print the last 30 days of wall refusals from System/generated/walls/refusals.jsonl, "
                             "counted by kind, with the days and the overrides; nothing when there is none")
    parser.add_argument("--verbose", action="store_true",
                        help="with --staged: one line for every refusal, each with the id that lets it through "
                             "(`check.py allow <path> <id>`), not the short report")
    args = parser.parse_args(argv)

    try:
        if args.root:
            root = Path(args.root).expanduser().resolve()
            if not (root / "System" / "rules.md").is_file():
                root = workspace_root(root)
        else:
            try:
                root = workspace_root(Path(__file__).resolve().parent)
            except FileNotFoundError:
                root = workspace_root()
    except FileNotFoundError as exc:
        print("check: %s" % exc, file=sys.stderr)
        return 2

    if args.install_hooks:
        return install_hooks(root)
    if args.changed:
        try:
            return changed_command(root, args.changed, args.after)
        except Exception:       # a report after the fact never fails a merge
            return 0
    if args.walls_cases:
        return walls_cases(root)
    if args.refusals:
        text = refusals_report(root)
        if text:
            print(text)
        return 0
    if args.version:
        stamp = read_version(root)
        print(" ".join(s for s in (say_version(stamp), say_changes(root, stamp)) if s))
        newer = say_newer_release(root)        # what GitHub last said, kept on disk; the check never asks
        if newer:
            print(newer)
        for line in stale_bands(root):         # the band's own copy, read as the settings name it
            print(line)
        return 0
    if args.staged and machine_role() == "roaming":
        print(ROAMING_COMMIT_SAID, file=sys.stderr)       # the hook runs this: a roaming copy never commits (#612)
        return 1
    if args.paths:
        findings = run_path_checks(root, args.paths, use_ledger=True)
    else:
        findings = run_checks(root, walls_only=args.walls_only, staged=Path.cwd() if args.staged else None, quick=args.quick)
    if args.staged and any(f.severity == ERROR for f in findings):
        record_refusals(root, Path.cwd(), [f.message for f in findings if f.severity == ERROR])
    if args.staged and not (args.json or args.ear):
        text = report_staged(findings, args.verbose)
        if text:
            print(text, file=sys.stderr)
    elif args.json:
        print(report_json(findings, root))
    elif args.ear:
        print(report_ear(findings))
    else:
        print(report_text(findings, root))
    return 1 if any(f.severity == ERROR for f in findings) else 0


if __name__ == "__main__":
    sys.exit(main())
