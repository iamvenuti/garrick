#!/usr/bin/env python3
"""Stop a wrong value everywhere: "that's wrong, it's Y".

    python3 System/tools/correct.py --old OLD --new NEW               every live copy of OLD, listed; changes nothing
    python3 System/tools/correct.py --old OLD --new NEW --json        the same, for a program
    python3 System/tools/correct.py --old OLD --new NEW --apply [--why "..."] [--leave PATH ...] [--today YYYY-MM-DD]
    python3 System/tools/correct.py --changed --old OLD --new NEW [--date YYYY-MM-DD] [--home PATH] [--apply]     "OLD changed to NEW"

A value one session wrote, a later one reads as fact: an address, an account,
a name, a share path. When it turns out wrong, correcting the one file in
front of you leaves the other copies to be read again tomorrow. This finds
them all, in the places a session reads as fact:

- the assistant's memory entries, in the folders `memory` names in
  System/garrick-checks.json (none when it is not set), their index included;
- System/context.md and System/names.md;
- every hub and thread note, in the zones and in System/;
- each zone's Todo.md;
- the pages of both wikis, under `wiki/`, and the faded ones under `dormant/wiki/`
  and `archive/wiki/`, since a page can come back into use.

It lists every hit by file and line, and changes nothing. With `--apply`,
the user's one yes, it puts NEW in place of OLD in each of them, then commits
once per repository the files it changed, staged by name and nothing else.
A file in no repository, such as a memory kept outside the workspace, is
changed and reported as not committed. The walls check runs on each
repository's change as staged before it is committed, hook or no hook
(`Wikis/` has none by default), and a refusal is reported and puts that
repository's files back as they were (#330).
Live files show only the current value: no "was OLD" is written anywhere.
Git holds the old one.

Raw records are never edited. A raw record under a wiki's `raw/` (or a faded
one, under `dormant/raw/` or `archive/raw/`) that holds
OLD is listed, and the wiki pages that rest on it (those that link to it or
name its path) are marked in their frontmatter, with one line at the end,
saying that their record holds a value corrected since, and the right one,
without repeating the wrong one. A page whose own text held OLD, and was
fixed here, gets `corrected:` with the date and the right value: it fades
and wakes by the ordinary rules, and what pins it still holds. A page whose
own text did not hold OLD, so that the correction could not fix it, gets
`superseded:`, the key the waking guard reads, so that it does not come back
into use as though nothing happened. A page another page replaces is marked
`superseded:` by hand.

Then it rebuilds what is built from those files: the Meetings wiki's index,
where a page of it changed, committed with the pages. No status page is built
(0.98.0): the Garrick app reads the corrected files itself.

OLD is matched as written, case and all, and never inside a longer word:
`acme` is not found in `acmecorp`. Where NEW contains OLD (`Acme` to `Acme
Corp`), an OLD that is already part of NEW is left alone, so a second run
changes nothing. `--leave PATH` keeps one file out, for a hit that is right
where it is (a heard form in Aliases is meant to be misspelt).

Two callers share it: the `threads` skill, when the user says "that's wrong,
it's Y" in a session, and `nurture.py correct`, the nurture pass's correction
kind. Nurture imports it rather than run it:

    import correct
    hits = correct.find_hits(root, old, new)                       # [Hit], every live copy
    done = correct.apply(root, old, new, hits, why="", today=None)  # Applied: what changed and each commit
    correct.listing(hits)                                           # the JSON `--json` prints

`find_hits(root, old, new="", memory=None)` takes the memory folders as a
list to search instead of the setting's. `apply(root, old, new, hits=None,
why="", today=None, commit=True, rebuild=True)` re-reads each file before it
writes it, since another session may have changed it, finds the hits again
when `hits` is None, and never edits a raw record. Each Hit has `path`,
`kind` (memory, context, hub, thread, todo, wiki or raw), `repo`, `lines` as
(line number, text), and for a raw record the `pages` that rest on it.
Applied has `changed`, `corrected`, `superseded`, `commits` as (repository, commit),
`uncommitted` and `refused` as (path, reason), and `rebuilt`. A refusal is a
ValueError with one line to say.

**A value that changed** (`--changed`, #760) was right until a day, and is another since. A correction would mark the records that
quoted it as wrong, and lose it. So:

- The owner names the fact's **home** with `--home`: a hub, a thread note, or `System/context.md` or `names.md`, that holds OLD now.
  Without one, or with one that does not hold it, the notes that could be the home are listed and nothing is changed. It is never
  guessed, also when there is only one.
- The home gets NEW, and one line under its `## Changed facts` heading, made when it is not there: `- NEW since 2026-03-01; OLD
  until then`. One earlier value at most: the next change of the same fact replaces the line. git holds the older ones.
- Every other live file is fixed as a correction fixes it, with no line. What is a record is left: a dated entry (a paragraph, a
  heading, a list item or a table row that opens with a date, or a ticked action with its day) from before the day, and every
  history file. A dated entry of the day itself, or one with a date that does not read, is listed for the owner. So is every other line
  that holds a date in any form and any place, stands under a heading that holds one, or is a quotation: it may tell of a day gone by.
- A wiki page (its `date:`, else `published:`, `updated:` or `created:`) from before the day is a record: not changed, not marked. One from after it is
  fixed, and marked where the raw record it rests on is from after the day too, as a correction marks it. A page of the day itself,
  or with no date that reads, is listed for the owner. A raw record is never edited.
- The day is `--date`, else today. A day that has not come is refused: until then OLD is right.

It previews first, and writes on `--apply`, with one commit and one walls check for each repository, as a correction does. A second
run of the same change alters nothing. `check.py` warns about a line under `## Changed facts` that lost its date or gives one value twice.

Exit codes: 0, also when nothing holds OLD; 1 for a refusal, or a commit a
wall check refused; 2 when no workspace is found. Standard library only,
Python 3.9 or later.
"""

from __future__ import annotations

import argparse
import datetime
import json
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Tuple

sys.dont_write_bytecode = True  # keep System/tools free of __pycache__
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from garrick_lib import (  # noqa: E402
    own_repo_env,
    INBOX,
    memory_folders,
    parse_frontmatter_text,
    staged_walls_refusal,
    workspace_root,
)

KINDS = ("memory", "context", "hub", "thread", "history", "todo", "wiki", "raw")
RAW_TEXT = {".md", ".markdown", ".txt", ".eml", ".vtt", ".html", ".htm", ".json", ".csv", ".tsv", ".yaml", ".yml", ".xml"}
MAX_BYTES = 5_000_000
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December")
INGEST = ("System", "skills", "meetings", "ingest.py")


@dataclass
class Hit:
    path: Path
    kind: str
    repo: Optional[Path]
    lines: List[Tuple[int, str]]
    pages: List[Path] = field(default_factory=list)  # a raw record's: the wiki pages that rest on it


@dataclass
class Applied:
    changed: List[str] = field(default_factory=list)
    corrected: List[str] = field(default_factory=list)
    superseded: List[str] = field(default_factory=list)
    commits: List[Tuple[str, str]] = field(default_factory=list)
    uncommitted: List[Tuple[str, str]] = field(default_factory=list)
    refused: List[Tuple[str, str]] = field(default_factory=list)
    rebuilt: List[str] = field(default_factory=list)


# --------------------------------------------------------------------------- matching


def pattern(old: str) -> "re.Pattern[str]":
    """OLD as written, never inside a longer word."""
    head = r"(?<!\w)" if re.match(r"\w", old[:1]) else ""
    tail = r"(?!\w)" if re.match(r"\w", old[-1:]) else ""
    return re.compile(head + re.escape(old) + tail)


def spans(text: str, old: str, new: str) -> List[Tuple[int, int]]:
    """Where OLD stands in `text`, leaving out an OLD that is part of a NEW
    already there."""
    inside = [(m.start(), m.end()) for m in re.finditer(re.escape(new), text)] if new and old in new else []
    inside += _earlier(text, old)
    return [(m.start(), m.end()) for m in pattern(old).finditer(text)
            if not any(a <= m.start() and m.end() <= b for a, b in inside)]


def _earlier(text: str, old: str) -> List[Tuple[int, int]]:
    """Where a line of `## Changed facts` keeps an earlier value that only has OLD as a part of it: that value was right in its day,
    and is another value, so it is not OLD (#760)."""
    out: List[Tuple[int, int]] = []
    if FACTS.lower() not in text.lower():
        return out
    facts, at = fact_lines(text), 0
    for i, line in enumerate(text.split("\n")):
        fact = facts.get(i)
        if fact and old != fact[2] and old in fact[2]:
            start = at + len("- %s since %s; " % fact[:2])
            out.append((start, start + len(fact[2])))
        at += len(line) + 1
    return out


def replaced(text: str, old: str, new: str) -> str:
    out, at = [], 0
    for a, b in spans(text, old, new):
        out.append(text[at:a])
        out.append(new)
        at = b
    out.append(text[at:])
    return "".join(out)


def _read(path: Path) -> Optional[str]:
    try:
        if path.stat().st_size > MAX_BYTES:
            return None
        data = path.read_bytes()
    except OSError:
        return None
    if b"\0" in data[:8192]:
        return None
    return data.decode("utf-8", errors="replace")


def _lines(text: str, old: str, new: str) -> List[Tuple[int, str]]:
    numbers = sorted({text.count("\n", 0, a) + 1 for a, _ in spans(text, old, new)})
    lines = text.split("\n")
    return [(n, lines[n - 1].strip()) for n in numbers]


# --------------------------------------------------------------------------- where to look


def _visible(folder: Path) -> List[Path]:
    if not folder.is_dir():
        return []
    return sorted(p for p in folder.iterdir() if p.is_dir() and not p.name.startswith((".", "_")))


def _history(folder: Path) -> Iterable[Tuple[str, Path]]:
    """The history files beside a hub or thread note (history.py): live files, reached like their note."""
    found = folder / "history"
    if found.is_dir() and not found.is_symlink() and folder.resolve() in found.resolve().parents:
        for path in sorted(found.glob("*.md")):
            if path.is_file() and not path.is_symlink() and folder.resolve() in path.resolve().parents:
                yield "history", path


def _notes(project: Path) -> Iterable[Tuple[str, Path]]:
    hub = project / (project.name + ".md")
    if hub.is_file():
        yield "hub", hub
        yield from _history(project)
    for thread in _visible(project / "Threads"):
        note = thread / (thread.name + ".md")
        if note.is_file():
            yield "thread", note
            yield from _history(thread)


def places(root: Path, memory: Optional[List[Path]] = None) -> List[Tuple[str, Path]]:
    """(kind, file) for every live file a correction reaches, and every raw record."""
    out: List[Tuple[str, Path]] = []
    folders = memory if memory is not None else memory_folders(root)
    for folder in folders:
        if Path(folder).is_dir():
            for path in sorted(Path(folder).rglob("*.md")):
                if path.is_file() and not any(p.startswith(".") for p in path.relative_to(folder).parts):
                    out.append(("memory", path))
    for name in ("context.md", "names.md"):
        context = root / "System" / name
        if context.is_file():
            out.append(("context", context))
    for zone in _visible(root / "Zones"):
        for project in _visible(zone):
            if project.name.lower() != INBOX.lower():
                out.extend(_notes(project))
        todo = zone / "Todo.md"
        if todo.is_file():
            out.append(("todo", todo))
    for folder in _visible(root / "System"):
        hub = folder / (folder.name + ".md")
        if hub.is_file() and parse_frontmatter_text(_read(hub) or "").get("type") == "project":
            out.extend(_notes(folder))
    for wiki in _visible(root / "Wikis"):
        for grade in grades(wiki):
            pages = grade / "wiki"
            if pages.is_dir():
                out.extend(("wiki", p) for p in sorted(pages.rglob("*.md"))
                           if p.is_file() and not any(x.startswith(".") for x in p.relative_to(pages).parts))
            raw = grade / "raw"
            if raw.is_dir():
                for p in sorted(raw.rglob("*")):
                    parts = p.relative_to(raw).parts
                    if (p.is_file() and p.suffix.lower() in RAW_TEXT and parts[0] != "inbox"
                            and not any(x.startswith(".") for x in parts)):
                        out.append(("raw", p))
    seen, unique = set(), []
    for kind, path in out:
        key = path.resolve()
        if key not in seen:
            seen.add(key)
            unique.append((kind, path))
    return unique


def grades(wiki: Path) -> List[Path]:
    """Where a wiki keeps its pages and records: itself, for the working ones,
    then `dormant/` and `archive/`, each with its own `wiki/` and `raw/`."""
    return [wiki] + [wiki / g for g in ("dormant", "archive") if (wiki / g).is_dir()]


def resting_on(root: Path, raw: Path) -> List[Path]:
    """The wiki pages that rest on a raw record: the pages of its wiki, working
    or faded, that link to it or name its path, with or without the extension.
    A faded page keeps the links it was written with, so the record's path is
    read from below its grade folder."""
    wiki = next((p for p in raw.parents if p.parent == root / "Wikis"), None)
    if wiki is None:
        return []
    grade = next((g for g in grades(wiki)[1:] if g in raw.parents), wiki)
    name = raw.relative_to(grade).with_suffix("").as_posix()
    mark = re.compile(r"(?<![\w-])%s(?:%s)?(?![\w-])" % (re.escape(name), re.escape(raw.suffix)))
    return [p for g in grades(wiki) if (g / "wiki").is_dir()
            for p in sorted((g / "wiki").rglob("*.md")) if mark.search(_read(p) or "")]


def repo_of(path: Path) -> Optional[Path]:
    r = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=str(path.parent), capture_output=True, text=True)
    return Path(r.stdout.strip()).resolve() if r.returncode == 0 and r.stdout.strip() else None


def find_hits(root, old: str, new: str = "", memory: Optional[List[Path]] = None) -> List[Hit]:
    """Every live copy of OLD, and every raw record that holds it. Changes nothing."""
    root = Path(root).resolve()
    if not old or not old.strip():
        raise ValueError("Say which value is wrong: --old cannot be empty.")
    hits, repos = [], {}
    for kind, path in places(root, memory):
        text = _read(path)
        lines = _lines(text, old, new) if text is not None else []
        if not lines:
            continue
        folder = path.parent
        if folder not in repos:
            repos[folder] = repo_of(path)
        hits.append(Hit(path, kind, repos[folder], lines, resting_on(root, path) if kind == "raw" else []))
    return hits


# --------------------------------------------------------------------------- applying


def _day(today: str) -> str:
    d = datetime.date.fromisoformat(today)
    return "%d %s %d" % (d.day, MONTHS[d.month - 1], d.year)


def _quoted(value: str) -> str:
    return '"%s"' % value.replace("\\", "\\\\").replace('"', '\\"')


def superseded(text: str, new: str, why: str, today: str) -> str:
    """The page with `superseded:` in its frontmatter, unless it has one, and a
    line at its end saying its record holds a value corrected since. The wrong
    value is not repeated: the raw record keeps it, and git."""
    reason = "Corrected %s: the raw record still has the old value; the right one is %s.%s" % (
        today, new, " " + why.strip() if why.strip() else "")
    line = "**Superseded, %s.** The raw record behind this page holds a value corrected since: the right one is %s.%s" % (
        _day(today), new, " " + why.strip() if why.strip() else "")
    lines = text.split("\n")
    if lines and lines[0].strip() == "---":
        end = next((i for i in range(1, len(lines)) if lines[i].rstrip("\r") in ("---", "...")), None)
        if end is not None and not any(re.match(r"superseded\s*:", l) for l in lines[1:end]):
            lines.insert(end, "superseded: %s" % _quoted(reason))
    else:
        lines = ["---", "superseded: %s" % _quoted(reason), "---", ""] + lines
    text = "\n".join(lines)
    if line not in text and not re.search(r"\*\*Superseded, [^*]*\*\*.*the right one is %s\." % re.escape(new), text):
        text = text.rstrip("\n") + "\n\n" + line + "\n"          # a re-run on a later day finds the line by its words
    return text


def corrected(text: str, new: str, why: str, today: str) -> str:
    """The page with `corrected:` in its frontmatter, unless it has one, and a
    line at its end saying its own text was fixed and its record still holds
    the value corrected. The wrong value is not repeated."""
    reason = "%s: the right value is %s.%s" % (today, new, " " + why.strip() if why.strip() else "")
    tail = "This page was fixed in its own text. Its record still holds the old value. The right one is %s.%s" % (
        new, " " + why.strip() if why.strip() else "")
    line = "**Corrected, %s.** %s" % (_day(today), tail)
    lines = text.split("\n")
    if lines and lines[0].strip() == "---":
        end = next((i for i in range(1, len(lines)) if lines[i].rstrip("\r") in ("---", "...")), None)
        if end is not None and not any(re.match(r"corrected\s*:", l) for l in lines[1:end]):
            lines.insert(end, "corrected: %s" % _quoted(reason))
    else:
        lines = ["---", "corrected: %s" % _quoted(reason), "---", ""] + lines
    text = "\n".join(lines)
    if tail not in text:                    # the closing line carries the day, so a re-run on a later day finds it by its words
        text = text.rstrip("\n") + "\n\n" + line + "\n"
    return text


def _corrected_for(text: str, new: str) -> bool:
    """The page already carries `corrected:` and the closing line for this NEW."""
    return _has_key(text, "corrected") and "Its record still holds the old value. The right one is %s." % new in text


def _has_key(text: str, key: str) -> bool:
    lines = text.split("\n")
    if not lines or lines[0].strip() != "---":
        return False
    end = next((i for i in range(1, len(lines)) if lines[i].rstrip("\r") in ("---", "...")), len(lines))
    return any(re.match(key + r"\s*:", l) for l in lines[1:end])


def _rel(root: Path, path: Path) -> str:
    try:
        return path.resolve().relative_to(root).as_posix()
    except ValueError:
        return str(path)


def _git(args: List[str], cwd: Path) -> subprocess.CompletedProcess:
    # The walls check above runs on what is staged whatever hooks the repository has (wikis have none by
    # design), so only the environment is cleaned: the commit is in the repository of `cwd`, with its own config.
    return subprocess.run(["git"] + args, cwd=str(cwd), capture_output=True, text=True, env=own_repo_env())


def walls_refusal(root: Path, repo: Path, paths: Optional[List[str]] = None) -> str:
    """The walls check on what a repository has staged, as its commit hook
    would run it: "" when it passes, else the refusing check and the paths
    it refused (garrick_lib's staged_walls_refusal). `paths`, from the top
    of `repo`, are what this correction changed. A check that does not
    finish is a refusal."""
    return staged_walls_refusal(root, repo, paths)


def _commit(repo: Path, files: List[Path], message: str, verify: Callable[[Path, List[str]], str]) -> Tuple[bool, str]:
    """One commit in `repo` of `files` and nothing else: (done, commit or reason).
    `verify` is asked first, with the change staged, why it must not be
    committed (#330): a repository may have no hook, `Wikis/` above all.
    Then these paths are committed as the check read them, staged, and
    nothing else: a file changed again on disk since is refused, and what
    another session has staged stays staged."""
    names = [f.resolve().relative_to(repo).as_posix() for f in files]
    added = _git(["add", "--"] + names, repo)
    if added.returncode != 0:
        return False, " ".join((added.stderr or added.stdout).split()) or "git add failed"
    if not _git(["diff", "--cached", "--quiet", "--"] + names, repo).returncode:
        return False, "nothing to commit"
    said = verify(repo, names)
    if not said and _git(["diff", "--quiet", "--"] + names, repo).returncode:
        said = "a file changed again after the walls check read it, so nothing was committed"
    if said:
        _git(["reset", "-q", "--"] + names, repo)
        return False, said
    # These paths as staged, which is what the check read, and nothing another session has staged.
    done = _git(["commit", "-q", "-m", message, "--"] + names, repo)
    if done.returncode != 0:
        _git(["reset", "-q", "--"] + names, repo)    # left changed, and not staged for somebody else's commit
        return False, " ".join((done.stderr or done.stdout).split()) or "git commit failed"
    return True, _git(["rev-parse", "--short", "HEAD"], repo).stdout.strip()


def apply(root, old: str, new: str, hits: Optional[List[Hit]] = None, why: str = "", today: Optional[str] = None,
          commit: bool = True, rebuild: bool = True, verify: Optional[Callable[[Path, List[str]], str]] = None) -> Applied:
    """Put NEW in place of OLD in every live file `hits` names, mark the pages
    that rest on a raw record holding OLD as corrected (their own text fixed) or superseded, rebuild what is built
    from them, and commit once per repository. Raw records are never touched.
    Each repository's change is committed only when the walls check, run on
    it staged, says nothing against it (walls_refusal, or the caller's own
    `verify(repo, paths)` in its place; none may go without one); when it does, that
    repository's files are put back as they were, and the refusal is in
    `refused`."""
    verify = verify or (lambda repo, paths: walls_refusal(root, repo, paths))
    root = Path(root).resolve()
    if not old or not old.strip():
        raise ValueError("Say which value is wrong: --old cannot be empty.")
    if not new or not new.strip():
        raise ValueError("Say what it should be: --new cannot be empty.")
    if old == new:
        raise ValueError("The old value and the new one are the same; nothing to correct.")
    today = today or datetime.date.today().isoformat()
    try:
        _day(today)
    except ValueError:
        raise ValueError('"%s" is not a date (YYYY-MM-DD).' % today)
    hits = find_hits(root, old, new) if hits is None else hits
    done = Applied()
    touched: Dict[Path, Optional[Path]] = {}
    before: Dict[Path, str] = {}                         # what a refused repository's files are put back to
    pages: List[Path] = []
    for hit in hits:
        if hit.kind == "raw":
            pages += [p for p in hit.pages if p not in pages]
            continue
        text = _read(hit.path)                           # re-read now: another session may have changed it
        if text is None:
            continue
        fixed = replaced(text, old, new)
        if fixed != text:
            before.setdefault(hit.path, text)
            hit.path.write_text(fixed, encoding="utf-8")
            touched[hit.path] = hit.repo
            done.changed.append(_rel(root, hit.path))
    for page in pages:
        text = _read(page)
        if text is None:
            continue
        fixed = replaced(text, old, new)
        # Its own text held OLD: fixed just now (this call, or the live-file pass above), or by an earlier run of this
        # same correction, whose closing line is on the page. A corrected: from another correction is no such proof.
        own = fixed != text or page in touched or _corrected_for(text, new)
        marked = corrected(fixed, new, why, today) if own else superseded(fixed, new, why, today)
        if marked != text:
            before.setdefault(page, text)
            page.write_text(marked, encoding="utf-8")
            touched.setdefault(page, repo_of(page))
            (done.corrected if own else done.superseded).append(_rel(root, page))
            if _rel(root, page) not in done.changed:
                done.changed.append(_rel(root, page))
    message = 'Correct "%s" to "%s"' % (old, new) + ("\n\n" + why.strip() if why.strip() else "")
    return _finish(root, touched, before, done, message, commit, rebuild, verify)


def _finish(root: Path, touched: Dict[Path, Optional[Path]], before: Dict[Path, str], done: Applied, message: str, commit: bool, rebuild: bool,
            verify: Callable[[Path, List[str]], str]) -> Applied:
    """What follows the writing of the files in `touched` (file, its repository): the Meetings index rebuilt where a page of it
    changed, then one commit for each repository, each after its own walls check; a refusal puts that repository's files back to
    what `before` holds."""
    made: set = set()                                    # what this correction made, which was not there before
    if not touched:
        return done
    meetings = root / "Wikis" / "Meetings" / "wiki"
    ingest = root.joinpath(*INGEST)
    if rebuild and ingest.is_file() and any(meetings in p.parents for p in touched):
        index = meetings / "index.md"
        was = _read(index)
        r = subprocess.run([sys.executable, str(ingest), "--root", str(root), "index"], capture_output=True, text=True)
        if r.returncode == 0:
            done.rebuilt.append(_rel(root, index))
            if _read(index) != was:
                touched.setdefault(index, repo_of(index))
                if was is not None:
                    before.setdefault(index, was)
                else:
                    made.add(index)                      # nothing to put back: a refusal takes it away
        else:
            done.uncommitted.append((_rel(root, index), "the index was not rebuilt: %s" % " ".join(r.stderr.split())))
    if commit:
        groups: Dict[Path, List[Path]] = {}
        for path, repo in touched.items():
            if repo is None:
                done.uncommitted.append((_rel(root, path), "in no repository, so changed and not committed"))
            else:
                groups.setdefault(repo, []).append(path)
        for repo, files in sorted(groups.items()):
            ok, said = _commit(repo, sorted(files), message, verify)
            if ok:
                done.commits.append((_rel(root, repo) if repo != root else ".", said))
            else:
                done.refused.append((_rel(root, repo) if repo != root else ".", said))
                if said != "nothing to commit":
                    for f in files:                      # put back: a refused correction leaves nothing changed
                        if f in made:
                            f.unlink()
                            done.rebuilt = [c for c in done.rebuilt if c != _rel(root, f)]
                        elif f in before:
                            f.write_text(before[f], encoding="utf-8")
                            rel_f = _rel(root, f)
                            done.changed = [c for c in done.changed if c != rel_f]
                            done.corrected = [c for c in done.corrected if c != rel_f]
                            done.superseded = [c for c in done.superseded if c != rel_f]
    return done


# --------------------------------------------------------------------------- a value that changed (#760)

HOMES = ("hub", "thread", "context")                     # the notes that may be a fact's home
FACTS = "Changed facts"
FACTS_RE = re.compile(r"^ {0,3}#{1,6}[ \t]+%s[ \t]*:?[ \t]*#*[ \t]*$" % FACTS, re.I)    # as a hand may write it, so it is never doubled
FACT_RE = re.compile(r"^- (.+?) since (\d{4}-\d{2}-\d{2}); (.+) until then$")
_LEVEL_RE = re.compile(r"^ {0,3}(#{1,6})[ \t]+(.*)$")
_RULE_RE = re.compile(r"^ {0,3}(?:-{3,}|\*{3,}|_{3,})[ \t]*$")
_FENCE_RE = re.compile(r"^ {0,3}(```|~~~)")
_ITEM_RE = re.compile(r"^([ \t]*)(?:[-*+]|\d{1,3}[.)])[ \t]+(?:\[(.)\][ \t]+)?(.*)$")
_DONE_RE = re.compile(r"✅[ \t]*(\S*)")
_STATE_RE = re.compile(r"^State of play[ \t]*$", re.I)
_NUMBER = {name.lower()[:n]: i + 1 for i, name in enumerate(MONTHS) for n in (3, len(name))}
_NUMBER["sept"] = 9
_WEEKDAY = r"(?:(?:mon|tues?|wed(?:nes)?|thu(?:rs)?|fri|sat(?:ur)?|sun)(?:day)?,?[ \t]+)?"
_WORD = r"([^\W\d_]{3,})\.?"
# What a line may open with and count as dated, and how each is read. A form with no reader is a date nobody can place.
_DATES = [(re.compile(form, re.I), read) for form, read in (
    (r"(\d{4})-(\d{1,2})-(\d{1,2})(?!\d)", lambda g: (g[0], g[1], g[2], g[2])),
    (r"(\d{4})-(\d{2})(?![\d-])", lambda g: (g[0], g[1], None, None)),
    (_WEEKDAY + r"(\d{1,2})(?:st|nd|rd|th)?(?:[ \t]*[-–][ \t]*(\d{1,2})(?:st|nd|rd|th)?)?[ \t]+" + _WORD + r",?[ \t]+(\d{4})(?!\d)",
     lambda g: (g[3], g[2], g[0], g[1] or g[0])),
    (_WEEKDAY + _WORD + r"[ \t]+(\d{1,2})(?:st|nd|rd|th)?,?[ \t]+(\d{4})(?!\d)", lambda g: (g[2], g[0], g[1], g[1])),
    (r"(%s)[ \t]+(\d{4})(?!\d)" % "|".join(sorted(_NUMBER, key=len, reverse=True)), lambda g: (g[1], g[0], None, None)),
    (r"\d{1,4}[./]\d{1,2}[./]\d{1,4}(?!\d)", None),
)]
UNREAD = "unread"                                        # a date that is there and cannot be read
MAYBE = "maybe"                                          # under a smaller heading that follows a dated entry: its entry, or not
_MONTHS = r"(?:%s)" % "|".join(sorted(_NUMBER, key=len, reverse=True))
_TIME_RE = re.compile(r"(?<!\d)(?:%s)" % "|".join((
    r"\d{4}-\d{1,2}(?:-\d{1,2})?(?!\d)",                                                      # 2026-11-02, 2026-11
    r"\d{1,4}[./]\d{1,2}[./]\d{1,4}(?!\d)", r"\d{1,2}/\d{1,2}(?!\d)",                         # 2/11/2026, 2.11.26, 2/11
    r"(?:19|20)?\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])(?!\d)",                         # 20261102, 261102
    r"\d{1,2}(?:st|nd|rd|th)?[ \t-]{1,3}(?:of[ \t]{1,3})?%s\b" % _MONTHS,                     # 2 November, 2nd of Nov
)) + r"|\b%s\.?[ \t-]{1,3}\d{1,4}(?!\d)|\bweek[ \t]{1,3}(?:of\b|\d)|\b[QH][1-4]\b" % _MONTHS, re.I)     # November 2, week of, Q4
_YEAR_RE = re.compile(r"(?<![\w.,-])(?:19|20)\d{2}(?!\w)")
LIVE, RECORD, ASK = "live", "record", "ask"


def opening(text: str):
    """The day or days a text opens with, as (first, last); UNREAD for a date nobody can place; None when it opens with none."""
    text = text.lstrip(" \t*_[(")
    for form, reader in _DATES:
        m = form.match(text)
        if not m:
            continue
        if reader is None:
            return UNREAD
        year, month, first, last = reader(m.groups())
        try:
            month = int(month) if month.isdigit() else _NUMBER[month.lower()]
            if first is None:
                after = datetime.date(int(year) + month // 12, month % 12 + 1, 1)
                return datetime.date(int(year), month, 1), after - datetime.timedelta(days=1)
            days = datetime.date(int(year), month, int(first)), datetime.date(int(year), month, int(last))
        except (KeyError, ValueError, OverflowError):
            return UNREAD
        return days if days[0] <= days[1] else UNREAD
    return None


def verdict(when, day: datetime.date) -> str:
    """LIVE for what is from after `day`, RECORD for what is from before it, ASK for that day itself and for a date that cannot be read."""
    if when in (None, UNREAD, MAYBE):
        return ASK
    return RECORD if when[1] < day else LIVE if when[0] > day else ASK


def holds_date(line: str, old: str = "", year: bool = True) -> bool:
    """Whether a date stands anywhere in a line, in any form a hand writes it, with or without its year; with `year` a year alone too.
    What stands in OLD itself is no date of the line."""
    if old:
        line = pattern(old).sub(" \u00b7 ", line)
    return bool(_TIME_RE.search(line) or (year and _YEAR_RE.search(line)))


def told_then(text: str, old: str, title: bool = True) -> Dict[int, str]:
    """{line index: why} for each line that may tell of a day, though it does not open with it: a quotation, a line with a date in it, and
    what stands under a heading with one. The change never rewrites such a line; the owner decides. Without
    `title` the first-level heading is left out: a wiki page's own date already says what day the whole page is from."""
    out: Dict[int, str] = {}
    lines, fence, dated = text.split("\n"), "", []        # dated: the levels of the headings above that hold a date
    for i in range(len(lines)):
        line = lines[i]
        mark = _FENCE_RE.match(line)
        if fence:
            fence = "" if mark and mark.group(1) == fence else fence
        elif mark:
            fence = mark.group(1)
        else:
            head = _LEVEL_RE.match(line)
            if head:
                level = len(head.group(1))
                dated = [n for n in dated if n < level]
                if (title or level > 1) and holds_date(line, old, year=level > 1):
                    dated.append(level)
        if line.lstrip().startswith(">"):
            out[i] = "a quotation"
        elif holds_date(line, old):
            out[i] = "a line that holds a date"
        elif dated:
            out[i] = "under a heading that holds a date"
    return out


def _body(lines: List[str]) -> int:
    if lines and lines[0].strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].rstrip() in ("---", "..."):
                return i + 1
    return 0


def dated_lines(text: str) -> List[object]:
    """For each line, what `opening` gives for the dated entry it stands in, or None. An entry opens with its date: a heading, down to
    the next of its level; a paragraph in bold, down to the next one, a heading or a rule, as history.py reads them (under State of
    play a smaller heading stays inside, and elsewhere what is under it is MAYBE of the entry); a plain paragraph; a list item with what is indented under it; a table row by its first cell.
    A ticked action is an entry of the day it was done."""
    lines = [l.rstrip("\r") for l in text.split("\n")]
    out: List[object] = [None] * len(lines)
    heading = item = entry = plain = None                # heading: (level, days); item: (indent, days)
    above = under = 0                                    # the level of the last heading, and of the one the entry stands under
    state = below = False
    fence, fresh = "", True
    for i in range(_body(lines), len(lines)):
        line = lines[i]
        row = None
        mark = _FENCE_RE.match(line)
        if fence:
            if mark and mark.group(1) == fence:
                fence = ""
        elif mark:
            fence = mark.group(1)
        elif not line.strip():
            plain, fresh = None, True
        elif _LEVEL_RE.match(line):
            level, words = len(_LEVEL_RE.match(line).group(1)), _LEVEL_RE.match(line).group(2)
            if heading and level <= heading[0]:
                heading = None
            if level <= 2 or not (state and below) and level <= under:
                entry = None
            elif entry and not (state and below):
                entry = MAYBE
            above = level
            if level <= 2:
                state, below = bool(level == 2 and _STATE_RE.match(words)), False
            when = opening(words)
            if when:
                heading, entry = (level, when), None
            item, plain, fresh = None, None, True
        elif _RULE_RE.match(line):
            entry, item, plain, below, fresh = None, None, None, True, True
        else:
            listed = _ITEM_RE.match(line)
            indent = len(line) - len(line.lstrip(" \t"))
            if item and indent <= item[0]:
                item = None
            if listed:
                when = opening(listed.group(3))
                if when is None and (listed.group(2) or "") in ("x", "X"):
                    done = _DONE_RE.search(line)
                    when = (opening(done.group(1)) if done else None) or UNREAD
                if when:
                    item = (indent, when)
            elif line.lstrip().startswith("|"):
                row = opening(line.lstrip()[1:])
            elif fresh and indent < 4:
                when = opening(line)
                if when and line.lstrip().startswith(("**", "__")):
                    entry, under = when, above
                else:
                    plain = when
            fresh = False
        out[i] = row or (item and item[1]) or plain or entry or (heading and heading[1]) or None
    return out


def fact_lines(text: str) -> Dict[int, Optional[Tuple[str, str, str]]]:
    """{line index: (value, day, earlier value)} for each list line under `## Changed facts`, None for one that is not in that form."""
    out: Dict[int, Optional[Tuple[str, str, str]]] = {}
    inside, fence = 0, ""                                # inside: the level of the heading it stands under
    lines = text.split("\n")
    for i in range(_body(lines), len(lines)):
        line = lines[i].rstrip()
        mark = _FENCE_RE.match(line)
        if fence:
            fence = "" if mark and mark.group(1) == fence else fence
        elif mark:
            fence = mark.group(1)
        elif _LEVEL_RE.match(line):
            level = len(_LEVEL_RE.match(line).group(1))
            inside = level if FACTS_RE.match(line) else inside if inside and level > inside else 0
        elif inside and _ITEM_RE.match(line):
            m = FACT_RE.match(line) if line.endswith(" until then") else None      # asked first, so that the match is one pass
            try:
                out[i] = m.groups() if m and datetime.date.fromisoformat(m.group(2)) else None
            except ValueError:
                out[i] = None
    return out


def broken_facts(text: str) -> Dict[int, str]:
    """{line number: "date" or "same"} for the lines under `## Changed facts` that give two values and no date that reads between them, or
    one value twice (check.py). Each line is read once from end to end, however long it is."""
    if FACTS.lower() not in text.lower():
        return {}
    lines, out = text.split("\n"), {}
    for i, fact in sorted(fact_lines(text).items()):
        if fact:
            if fact[0] == fact[2]:
                out[i + 1] = "same"
        elif ";" in lines[i]:
            since = re.search(r"\bsince\b", lines[i])
            if lines[i].rstrip(". \t\r").endswith("until then") or (since and ";" in lines[i][since.end():]):
                out[i + 1] = "date"
    return out


def page_days(text: str):
    """The day a wiki page is from: its `date:`, else the day its source was published, else its `updated:`, else its `created:`."""
    fm = parse_frontmatter_text(text)
    for key in ("date", "published", "updated", "created"):
        if fm.get(key):
            value = str(fm[key]).strip()
            if re.match(r"\d{4}$", value):
                return datetime.date(int(value), 1, 1), datetime.date(int(value), 12, 31)
            return opening(value) or UNREAD
    return None


def raw_days(raw: Path, page: str):
    """The day a raw record is from: the date its file name carries, YYMMDD first or YYYY-MM-DD, else its page's."""
    for form, century in ((r"(\d{4})-(\d{2})-(\d{2})(?!\d)", 0), (r"(\d{2})(\d{2})(\d{2})(?!\d)", 2000)):
        m = re.search(r"(?<!\d)" + form, raw.name) if not century else re.match(form, raw.name)
        if m:
            try:
                d = datetime.date(century + int(m.group(1)), int(m.group(2)), int(m.group(3)))
                return d, d
            except ValueError:
                return UNREAD
    return page_days(page)


@dataclass
class Change:
    """What `--changed` would do. `edits` is every file it writes, whole; the lists are (kind, path, line number, text, why)."""
    old: str
    new: str
    day: datetime.date
    home: Optional[Path] = None
    why_no_home: str = ""
    line: str = ""
    candidates: List[Hit] = field(default_factory=list)
    changes: List[Tuple[str, Path, int, str, str]] = field(default_factory=list)
    records: List[Tuple[str, Path, int, str, str]] = field(default_factory=list)
    asks: List[Tuple[str, Path, int, str, str]] = field(default_factory=list)
    edits: Dict[Path, Tuple[str, str]] = field(default_factory=dict)          # file: (as read, as it will be)
    corrected: List[Path] = field(default_factory=list)
    superseded: List[Path] = field(default_factory=list)
    repos: Dict[Path, Optional[Path]] = field(default_factory=dict)


def _with_fact(text: str, line: str, at: Optional[int]) -> str:
    """The home with the fact's line: in place of line `at`, else last under `## Changed facts`, which is made at the end if missing."""
    eol = "\r\n" if "\r\n" in text else "\n"
    lines = text.split(eol)
    if at is not None:
        lines[at] = line
        return eol.join(lines)
    facts = fact_lines(eol.join(lines))
    if facts:
        lines.insert(max(facts) + 1, line)
        return eol.join(lines)
    fenced = ""
    for i in range(_body(lines), len(lines)):
        mark = _FENCE_RE.match(lines[i])
        if mark:
            fenced = "" if fenced == mark.group(1) else fenced or mark.group(1)
        elif not fenced and FACTS_RE.match(lines[i]):
            lines[i + 1:i + 1] = ["", line] + ([""] if i + 1 < len(lines) and lines[i + 1].strip() else [])
            return eol.join(lines)
    return text.rstrip("\r\n") + eol + eol + "## " + FACTS + eol + eol + line + eol


def plan_change(root, old: str, new: str, date: Optional[str] = None, home: Optional[str] = None, why: str = "",
                today: Optional[str] = None, leave: Iterable[str] = (), memory: Optional[List[Path]] = None) -> Change:
    """What "OLD changed to NEW" would do, with nothing written. A ValueError says why it cannot be done at all."""
    root = Path(root).resolve()
    old, new = (old or "").strip(), (new or "").strip()
    if not old or not new:
        raise ValueError("Say both values: --old, what it was, and --new, what it is now.")
    if old == new:
        raise ValueError("The old value and the new one are the same; nothing changed.")
    if len(old.splitlines()) > 1 or len(new.splitlines()) > 1:
        raise ValueError("A value that changed is kept in one line, so neither value may hold a line break.")
    try:
        now = datetime.date.fromisoformat(today) if today else datetime.date.today()
        day = datetime.date.fromisoformat(date) if date else None
    except ValueError:
        raise ValueError('"%s" is not a date (YYYY-MM-DD).' % (date or today))
    if now > datetime.date.today():
        raise ValueError("%s has not come yet, so it cannot be today." % now)
    if day and day > now:
        raise ValueError('%s has not come yet. Until then "%s" is right, so nothing is changed. Run this again on that day.' % (day, old))
    left = {(root / Path(p).expanduser()).resolve() for p in leave}
    hits = [h for h in find_hits(root, old, new, memory) if h.path.resolve() not in left]
    at_home = (root / Path(home).expanduser()).resolve() if home else None
    texts = {h.path: _read(h.path) or "" for h in hits}
    facts = {h.path: fact_lines(texts[h.path]) for h in hits if h.kind in HOMES}
    if day is None:                                      # the same change again, on a later day: the day it already has
        for h in hits:
            for fact in facts.get(h.path, {}).values():
                if h.path.resolve() == at_home and fact and (fact[0], fact[2]) == (new, old):
                    day = datetime.date.fromisoformat(fact[1])
    plan = Change(old, new, day or now)
    index = root / "Wikis" / "Meetings" / "wiki" / "index.md" if root.joinpath(*INGEST).is_file() else None
    fixes: Dict[Path, set] = {}                          # file: the lines whose OLD is replaced
    for h in hits:
        text = texts[h.path]
        if h.kind == "raw":
            plan.records += [(h.kind, h.path, n, t, "a raw record, never edited") for n, t in h.lines]
            continue
        plan.repos[h.path] = h.repo
        entries, then = dated_lines(text), told_then(text, old, title=h.kind != "wiki")
        whole = page_days(text) if h.kind == "wiki" else None
        for n, t in h.lines:
            when, said = entries[n - 1], LIVE
            reason = ""
            if "\ufffd" in text:
                said, reason = ASK, "the file holds bytes that are not text"
            elif h.kind == "history":
                said, reason = RECORD, "a history file"
            elif h.path == index:
                said, reason = RECORD, "rebuilt from the pages"
            elif n - 1 in facts.get(h.path, {}):
                fact = facts[h.path][n - 1]
                if fact and fact[0] == old:
                    if h.path.resolve() == at_home:
                        continue                         # this fact's own line, which the change replaces
                    said, reason = ASK, "a line of changed facts gives this value, so this note may be the home"
                elif fact:
                    said, reason = RECORD, "the line of a changed fact"
                else:
                    said, reason = ASK, "a line under %s that cannot be read" % FACTS
            else:
                if h.kind == "wiki" and (whole or not when):
                    said = verdict(whole, plan.day)
                    reason = {RECORD: "a page from before that day", LIVE: "", ASK: "a page with no date that can be read" if whole in (None, UNREAD)
                              else "a page from that day itself"}[said]
                if when and said == LIVE:
                    said = verdict(when, plan.day)
                    reason = {RECORD: "an entry from before that day", LIVE: "", ASK: "an entry with a date that cannot be read" if when == UNREAD
                              else "it may belong to the dated entry above it" if when == MAYBE else "an entry from that day itself"}[said]
                if said == LIVE and n - 1 in then:
                    said, reason = ASK, then[n - 1]
            if said == LIVE:
                fixes.setdefault(h.path, set()).add(n)
                plan.changes.append((h.kind, h.path, n, t, ""))
            else:
                (plan.records if said == RECORD else plan.asks).append((h.kind, h.path, n, t, reason))
    for h in hits:
        if h.kind in HOMES and (h.path in fixes or any(f and (f[0] == old or (f[0], f[2]) == (new, old)) for f in facts[h.path].values())):
            plan.candidates.append(h)
    found = next((h for h in plan.candidates if h.path.resolve() == at_home), None)
    if found is None:
        plan.why_no_home = ("no home was named" if at_home is None else
                            '%s is not a hub, a thread note, or a file of System that holds "%s" as it stands now' % (_rel(root, at_home), old)
                            + (". What it holds there is for you to decide first" if any(p.resolve() == at_home for _, p, _, _, _ in plan.asks) else ""))
        return plan
    plan.home = found.path
    plan.line = "- %s since %s; %s until then" % (new, plan.day, old)
    read_back = FACT_RE.match(plan.line)
    if not read_back or read_back.groups() != (new, plan.day.isoformat(), old):
        raise ValueError("One of the values reads like the dated line itself, so that line could not be read back. Nothing was changed.")
    own = {i: f for i, f in facts[found.path].items() if f and (f[0] == old or (f[0], f[2]) == (new, old))}
    if len(own) > 1:
        raise ValueError("%s has more than one line of changed facts for this value. Keep the right one, then run this again." % _rel(root, found.path))
    for fact in own.values():
        if fact[0] == old and datetime.date.fromisoformat(fact[1]) > plan.day:
            raise ValueError('%s says "%s" only since %s, which is after %s. Say the right day with --date.' % (_rel(root, found.path), old, fact[1], plan.day))

    def fixed(path: Path, text: str) -> str:
        out, at = [], 0
        for a, b in spans(text, old, new):
            if text.count("\n", 0, a) + 1 in fixes.get(path, ()):
                out += [text[at:a], new]
                at = b
        return "".join(out) + text[at:]

    for path in fixes:
        plan.edits[path] = (texts[path], fixed(path, texts[path]))
    before, after = plan.edits.get(found.path, (texts[found.path],) * 2)
    after = _with_fact(after, plan.line, next(iter(own), None))
    if after != before:
        plan.edits[found.path] = (before, after)
    asked = {path for _, path, _, _, _ in plan.asks}
    for h in hits:                                       # the pages that rest on a raw record from after that day
        for page in h.pages if h.kind == "raw" else ():
            text = _read(page)
            if text is None or "\ufffd" in text or page in asked or page.resolve() in left:
                continue
            if verdict(raw_days(h.path, text), plan.day) != LIVE or verdict(page_days(text), plan.day) != LIVE:
                continue
            was, now_is = plan.edits.get(page, (text, text))
            mine = was != now_is or _corrected_for(text, new)
            marked = (corrected if mine else superseded)(now_is, new, why, now.isoformat())
            if marked != now_is:
                plan.edits[page] = (was, marked)
                plan.repos.setdefault(page, repo_of(page))
                (plan.corrected if mine else plan.superseded).append(page)
    return plan


def apply_change(root, plan: Change, why: str = "", commit: bool = True, rebuild: bool = True,
                 verify: Optional[Callable[[Path, List[str]], str]] = None) -> Applied:
    """Write what `plan_change` found, and commit once for each repository, as `apply` does. Without a home nothing is written."""
    root = Path(root).resolve()
    if plan.home is None:
        raise ValueError("Nothing was changed: %s. Name the note that is the home of this fact with --home." % plan.why_no_home)
    verify = verify or (lambda repo, paths: walls_refusal(root, repo, paths))
    done = Applied()
    touched: Dict[Path, Optional[Path]] = {}
    before: Dict[Path, str] = {}
    for path, (was, _) in plan.edits.items():
        if _read(path) != was:
            raise ValueError("%s was changed by another session a moment ago, so nothing was written. Run this again." % _rel(root, path))
    for path, (was, text) in plan.edits.items():
        before[path] = was
        path.write_bytes(text.encode("utf-8"))
        touched[path] = plan.repos.get(path)
        done.changed.append(_rel(root, path))
    done.corrected = [_rel(root, p) for p in plan.corrected]
    done.superseded = [_rel(root, p) for p in plan.superseded]
    message = 'Change "%s" to "%s", since %s' % (plan.old, plan.new, plan.day) + ("\n\n" + why.strip() if why.strip() else "")
    return _finish(root, touched, before, done, message, commit, rebuild, verify)


NOT_READ = ("Not looked at: working notes, and what is in Sources, Deliverables and the inboxes. A document there may still hold the old "
            "value.")


def change_json(root: Path, plan: Change) -> dict:
    rows = lambda found: [{"kind": k, "path": _rel(root, p), "line": n, "text": t, "why": w} for k, p, n, t, w in found]
    return {"old": plan.old, "new": plan.new, "date": plan.day.isoformat(), "home": _rel(root, plan.home) if plan.home else None,
            "whyNoHome": plan.why_no_home, "line": plan.line, "candidates": listing(plan.candidates, root), "changes": rows(plan.changes),
            "records": rows(plan.records), "asks": rows(plan.asks), "files": [_rel(root, p) for p in plan.edits], "notLookedAt": NOT_READ}


def change_report(root: Path, plan: Change) -> str:
    out: List[str] = []

    def rows(title: str, found: List[Tuple[str, Path, int, str, str]]) -> None:
        if found:
            out.extend(["", title])
            out.extend("%s\t%s:%d: %s%s" % (k, _rel(root, p), n, t[:160], " (%s)" % w if w else "") for k, p, n, t, w in found)

    if plan.home is None:
        out.append("Nothing was changed: %s." % plan.why_no_home)
        if plan.candidates:
            out.append('These notes hold "%s" now, and one of them is the home of this fact:' % plan.old)
            for h in plan.candidates:
                out.append("%s\t%s" % (h.kind, _rel(root, h.path)))
                out += ["\t%d: %s" % (n, t[:160]) for n, t in h.lines]
            out.append("Garrick does not choose the home, also when there is only one. Run this again with --home and the path of the right one.")
        else:
            out.append('No hub, thread note or file of System holds "%s" as it stands now, so this fact has no home yet.' % plan.old)
        return "\n".join(out)
    out.append('"%s" changed to "%s" on %s.' % (plan.old, plan.new, plan.day))
    out.append("Home: %s, with the line under %s:" % (_rel(root, plan.home), FACTS))
    out.append("\t" + plan.line)
    rows('Would change to "%s":' % plan.new, plan.changes)
    rows("Records, left as they are:", plan.records)
    rows("For you to decide, not changed:", plan.asks)
    marks = plan.corrected + plan.superseded
    if marks:
        out += ["", "Marked, because a record from after that day still holds the old value: %s." % ", ".join(_rel(root, p) for p in marks)]
    out += ["", NOT_READ, ""]
    if plan.edits:
        out.append("%d file%s would change. On a yes, run again with --apply: one commit per repository." % (
            len(plan.edits), "" if len(plan.edits) == 1 else "s"))
    else:
        out.append("This change is already made; nothing to write.")
    return "\n".join(out)


# --------------------------------------------------------------------------- saying it


def listing(hits: List[Hit], root=None) -> List[dict]:
    """The hits as `--json` prints them."""
    base = Path(root).resolve() if root else None
    say = (lambda p: _rel(base, p)) if base else str
    return [{"path": say(h.path), "kind": h.kind, "repo": say(h.repo) if h.repo else None,
             "lines": [{"line": n, "text": t} for n, t in h.lines],
             "pages": [say(p) for p in h.pages], "edited": h.kind != "raw"} for h in hits]


def report(root: Path, old: str, hits: List[Hit]) -> str:
    if not hits:
        return 'Nothing live holds "%s".' % old
    out = []
    for h in hits:
        out.append("%s\t%s" % (h.kind, _rel(root, h.path)))
        out += ["\t%d: %s" % (n, t[:160]) for n, t in h.lines]
    live = [h for h in hits if h.kind != "raw"]
    raw = [h for h in hits if h.kind == "raw"]
    out.append("")
    out.append('%d live file%s hold "%s".' % (len(live), "" if len(live) == 1 else "s", old))
    if raw:
        pages = sorted({_rel(root, p) for h in raw for p in h.pages})
        out.append("%d raw record%s hold it, and stay as they are; %s" % (
            len(raw), "" if len(raw) == 1 else "s",
            "the page%s resting on them are marked, corrected where the page's own text is fixed, superseded where it is not: %s." % ("" if len(pages) == 1 else "s", ", ".join(pages))
            if pages else "no page rests on them."))
    out.append("On a yes, run again with --apply: one commit per repository.")
    return "\n".join(out)


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Find every live copy of a wrong value, and on a yes correct them all.")
    ap.add_argument("--root", help="the workspace (default: the one this script sits in)")
    ap.add_argument("--old", required=True, help="the wrong value, as written")
    ap.add_argument("--new", required=True, help="what it should be")
    ap.add_argument("--apply", action="store_true", help="correct every hit, and commit once per repository")
    ap.add_argument("--why", default="", help="why, in a few words, for the commit and a superseded line")
    ap.add_argument("--leave", action="append", default=[], metavar="PATH", help="a file to leave as it is")
    ap.add_argument("--today", help="YYYY-MM-DD to stamp instead of today")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--changed", action="store_true", help="OLD was right until a day and NEW is since: the records from before it stay")
    ap.add_argument("--date", metavar="YYYY-MM-DD", help="with --changed: the day NEW began (default: today)")
    ap.add_argument("--home", metavar="PATH", help="with --changed: the note that is the home of the fact, and keeps the earlier value")
    a = ap.parse_args(argv)
    if not a.changed and (a.date or a.home):
        ap.error("--date and --home go with --changed")
    try:
        root = Path(a.root).expanduser().resolve() if a.root else workspace_root(HERE)
    except FileNotFoundError:
        print("correct: not inside a Garrick workspace", file=sys.stderr)
        return 2
    try:
        if a.changed:
            plan = plan_change(root, a.old, a.new, a.date, a.home, a.why, a.today, a.leave)
            said = change_json(root, plan)
            if not a.apply:
                print(json.dumps(said, indent=1) if a.json else change_report(root, plan))
                return 0
            if plan.home is None:
                print(json.dumps(said, indent=1) if a.json else change_report(root, plan), file=sys.stdout if a.json else sys.stderr)
                return 1
            done = apply_change(root, plan, a.why)
            return _said(a, done, said if a.json else None, root, plan)
        hits = find_hits(root, a.old, a.new)
        left = {(root / Path(p).expanduser()).resolve() for p in a.leave}
        hits = [h for h in hits if h.path.resolve() not in left]
        if not a.apply:
            print(json.dumps({"old": a.old, "new": a.new, "hits": listing(hits, root)}, indent=1) if a.json
                  else report(root, a.old, hits))
            return 0
        done = apply(root, a.old, a.new, hits, a.why, a.today)
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 1
    return _said(a, done)


def _said(a, done: Applied, plan_said: Optional[dict] = None, root: Optional[Path] = None, plan: Optional[Change] = None) -> int:
    """What a run with --apply prints, and its exit code: a correction's, or with `plan` a change's."""
    if a.json:
        print(json.dumps({**(plan_said or {}), "old": a.old, "new": a.new, "changed": done.changed, "corrected": done.corrected, "superseded": done.superseded,
                          "commits": done.commits, "uncommitted": done.uncommitted, "refused": done.refused,
                          "rebuilt": done.rebuilt}, indent=1))
    else:
        if not done.changed and done.refused:
            print("Nothing changed: the walls check refused the %s, and it was put back." % ("change" if plan else "correction"))
        elif not done.changed and plan:
            print("This change is already made; nothing changed.")
        elif not done.changed:
            print('Nothing live holds "%s"; nothing changed.' % a.old)
        else:
            print("%s %d file%s." % ("Changed" if plan else "Corrected", len(done.changed), "" if len(done.changed) == 1 else "s"))
        for repo, commit in done.commits:
            print("Committed in %s: %s" % (repo, commit))
        for path, why in done.uncommitted:
            print("Not committed: %s (%s)" % (path, why))
        for repo, why in done.refused:
            print("Refused in %s: %s" % (repo, why))
        for page in done.corrected:
            print("Marked corrected: %s" % page)
        for page in done.superseded:
            print("Marked superseded: %s" % page)
        for kind, path, n, text, reason in plan.asks if plan else ():
            print("For you to decide, not changed: %s:%d: %s (%s)" % (_rel(root, path), n, text[:160], reason))
    return 1 if done.refused else 0


if __name__ == "__main__":
    sys.exit(main())
