#!/usr/bin/env python3
"""One reader of the piece of work, shared by every part of Garrick.

A workspace holds zones, a zone holds projects, and a project holds threads. Which of
those is a piece of work, which is a heading over separate pieces, and where each one
keeps its resume point and its papers, is decided here and nowhere else. `next_up`,
`briefing`, the status page, the Ask box, `intake` and the nightly jobs read the
workspace through `pieces()`, so a change to the unit of work is taught once.

Standard library only, and no assistant: the tool reads folders and notes and writes
nothing.

The rules
- A project is a folder in a zone with a hub note, `<Project>/<Project>.md`, or thread
  notes, `<Project>/Threads/<Thread>/<Thread>.md`. Folders that start with `.` or `_`,
  `archive`, `Inbox`, `Sources` and `Deliverables` are not projects. A thread folder
  without its note is not a thread.
- A hub whose frontmatter says `layout: thread-first` is a heading: one record, kind
  `heading`, and it has no resume point of its own.
- Any other hub is a piece of work when the project has no thread notes (the project is
  its own single thread: `own`), or when it holds a `### Resume here` block beside its
  threads (`beside`). `hub_keeps_resume()` is the one answer to the second.
- Each thread note is a piece of work.

The record, `Work`, one per piece or heading. Its field names are stable: the status
page's view model builds on them.
- `identity`: "Zone/Project" for a hub, "Zone/Project/Thread" for a thread.
- `zone`, `project`: folder names. `thread`: the thread's name, or None for a hub.
- `kind`: "piece" or "heading".
- `status`: the note's own `status:`, lower-cased, "" when it has none.
- `hub_status`: the hub's `status:`, the same way, "" with no hub. A parked project
  parks its threads: the reader reports the hub's status, and the caller decides what
  its own words for parked and done are.
- `note`: the resume note, a Path. `folder`: the papers folder, a Path: the project's
  for a hub, the thread's for a thread (for a `beside` hub, the project's folder, which
  also holds `Threads/`).
- `hub`: the hub note, or None. `typed`: the hub says `type: project`.
- `own`: the hub is the project's single thread. `beside`: the hub keeps its own resume
  point beside its threads. `keeps_resume`: the hub holds a `### Resume here` block (always
  true for `beside`, never for a heading); a thread's is False.

Which note a Todo line belongs to (#1082). A line of a zone's `Todo.md` opens with a link, `[[Pricing]]: `, and
`Owners` is the one answer to whose line it is: `belongs(root, zone, link)` gives the one note, or None. A line belongs to
a thread's note, to a project's hub, or to a note of a project kept in System/; to no other note, and never to a note of
another zone. The link is read as a path from its end, so `Pricing`, `Acme/Threads/Pricing/Pricing`, the thread's folder,
and the same from the zone or the workspace all lead to one note, whatever the capitals, the way an accent is stored, a
`.md`, an `#anchor` or an `|alias`. `Acme/Pricing` names a thread by its project. A name that fits two notes belongs to neither, and a path that leads nowhere
is not tried again by its name.

Walls. A zone folder that is a link is no zone. `pieces(root)` returns each record with its zone; `pieces(root, zone="Work")`
returns that zone's alone. Nothing inside a zone is followed out of it: a link to a
folder that resolves outside the zone is left out. Nothing here adds two zones into
one figure.
"""
import importlib.util
import re
import sys
import unicodedata
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Dict, List, Optional, Tuple

RESUME_HEADING = "### Resume here"
# Folders of a zone that are not projects.
NOT_PROJECTS = frozenset({"archive", "Inbox", "Sources", "Deliverables"})

_LIB = None


def _lib():
    """garrick_lib, beside this file: the one parser of a note's frontmatter."""
    global _LIB
    if _LIB is None:
        _LIB = sys.modules.get("garrick_lib")
        if _LIB is None or not callable(getattr(_LIB, "parse_frontmatter", None)):
            src = Path(__file__).with_name("garrick_lib.py")
            spec = importlib.util.spec_from_file_location("garrick_lib", str(src))
            _LIB = importlib.util.module_from_spec(spec)
            sys.modules["garrick_lib"] = _LIB
            spec.loader.exec_module(_LIB)
    return _LIB


def hub_keeps_resume(text: str, fm: Optional[dict] = None) -> bool:
    """Does a project's hub hold a resume point of its own, the main line of a project that is one
    piece of work? It does while it has a `### Resume here` block; an `### Outcome` in that place
    ends it, and a heading (`layout: thread-first`) never has one. It stands beside the project's
    threads, so every reader of resume points reads it whether the project has threads or not."""
    if str((fm or {}).get("layout") or "").strip().lower() == "thread-first":
        return False
    return any(l.strip().lower() == RESUME_HEADING.lower() for l in text.splitlines())


@dataclass(frozen=True)
class Work:
    identity: str
    zone: str
    project: str
    thread: Optional[str]
    kind: str
    status: str
    hub_status: str
    note: Path
    folder: Path
    hub: Optional[Path]
    typed: bool
    own: bool
    beside: bool
    keeps_resume: bool

    def as_dict(self) -> dict:
        return asdict(self)


def _text(value) -> str:
    return str(value or "").strip().lower()


def _dirs(folder: Path, inside: Path) -> List[Path]:
    """The visible folders of `folder`, by name, none of which resolves outside `inside`."""
    try:
        found = sorted(p for p in folder.iterdir() if p.is_dir() and not p.name.startswith((".", "_")))
    except OSError:
        return []
    return [p for p in found if _within(p, inside)]


def _within(path: Path, inside: Path) -> bool:
    try:
        real = path.resolve()
    except (OSError, RuntimeError):
        return False
    return real == inside or inside in real.parents


def _note(path: Path, inside: Path) -> bool:
    return path.is_file() and _within(path, inside)


def zones(root: Path) -> List[Path]:
    """The zone folders of a workspace, by name. A folder that is a link to another folder, inside Zones/ or outside
    it, is no zone: it would list that folder's work twice, or work that is no zone's."""
    base = Path(root) / "Zones"
    try:
        found = sorted(p for p in base.iterdir() if p.is_dir() and not p.name.startswith((".", "_")))
        home = base.resolve()
    except OSError:
        return []
    return [p for p in found if p.resolve() == home / p.name]


def project_pieces(root: Path, zone: Path, project: Path) -> List[Work]:
    """The records of one project of one zone."""
    lib = _lib()
    inside = zone.resolve()
    hub = project / (project.name + ".md")
    hub = hub if _note(hub, inside) else None
    pfm = lib.parse_frontmatter(hub) if hub else {}
    hub_status = _text(pfm.get("status")) if hub else ""
    typed = _text(pfm.get("type")) == "project"
    heading = _text(pfm.get("layout")) == "thread-first"
    threads = [(t, t / (t.name + ".md")) for t in _dirs(project / "Threads", inside)] if _within(project / "Threads", inside) else []
    threads = [(t, n) for t, n in threads if _note(n, inside)]
    base = dict(zone=zone.name, project=project.name, hub=hub, typed=typed, hub_status=hub_status)
    out: List[Work] = []
    keeps = bool(hub) and hub_keeps_resume(hub.read_text(encoding="utf-8", errors="replace"), pfm)
    if hub is not None:
        if heading:
            out.append(Work(identity="%s/%s" % (zone.name, project.name), thread=None, kind="heading", status=hub_status,
                            note=hub, folder=project, own=False, beside=False, keeps_resume=False, **base))
        elif not threads:
            out.append(Work(identity="%s/%s" % (zone.name, project.name), thread=None, kind="piece", status=hub_status,
                            note=hub, folder=project, own=True, beside=False, keeps_resume=keeps, **base))
        elif keeps:
            out.append(Work(identity="%s/%s" % (zone.name, project.name), thread=None, kind="piece", status=hub_status,
                            note=hub, folder=project, own=False, beside=True, keeps_resume=True, **base))
    for folder, note in threads:
        out.append(Work(identity="%s/%s/%s" % (zone.name, project.name, folder.name), thread=folder.name, kind="piece",
                        status=_text(lib.parse_frontmatter(note).get("status")), note=note, folder=folder, own=False,
                        beside=False, keeps_resume=False, **base))
    return out


def pieces(root: Path, zone: Optional[str] = None) -> List[Work]:
    """Every piece of work and heading of a workspace, or of one zone, by zone, project and thread. A project
    whose hub and thread notes are all missing has no record."""
    out: List[Work] = []
    for z in zones(Path(root)):
        if zone is not None and z.name != zone:
            continue
        inside = z.resolve()
        for project in _dirs(z, inside):
            if project.name in NOT_PROJECTS:
                continue
            out += project_pieces(Path(root), z, project)
    return out


def by_project(records: List[Work]) -> Dict[tuple, List[Work]]:
    """The records grouped by (zone, project), in the order given."""
    out: Dict[tuple, List[Work]] = {}
    for r in records:
        out.setdefault((r.zone, r.project), []).append(r)
    return out


def work_root(path: Path) -> Path:
    """The workspace a note or folder inside a zone belongs to: the folder above `Zones`."""
    for p in [Path(path)] + list(Path(path).parents):
        if p.parent.name == "Zones":
            return p.parent.parent
    return Path(path)


def own_needs_type(records: List[Work]) -> List[Work]:
    """A display filter, kept from the status page: a hub is a row of the page, as its project's single thread,
    only when it says `type: project`. Every other reader counts a hub with no `type:` as a piece of work."""
    return [r for r in records if not (r.own and not r.typed)]


# --------------------------------------------------------------------------- which note a Todo line belongs to

# The link a task line opens with, open or ticked. The colon after it is the list's form; a line without one is about the note all the same.
OPENING = re.compile(r"^- \[[ xX]\] \[\[([^\]\n]+)\]\]")
ONE, TWO, NONE = "one", "two", "none"            # what a link leads to: one note, a name that two notes share, no note of the zone's work


def fold(name: str) -> str:
    """A name as two spellings of it compare: one Unicode form, no case."""
    return unicodedata.normalize("NFC", unicodedata.normalize("NFC", str(name)).casefold())


def link_parts(link: str) -> Tuple[str, ...]:
    """What a link leads to, as path parts to compare: no brackets, alias, anchor, `.md` or leading `./`."""
    text = re.sub(r"^\[\[|\]\]:?$", "", str(link or "").strip()).replace("\\|", "|")
    text = fold(text.split("|", 1)[0].split("#", 1)[0].strip())
    if text.endswith(".md"):
        text = text[:-3]
    return tuple(p.strip() for p in text.split("/") if p.strip() not in ("", "."))


class Owners:
    """The notes a zone's Todo lines can belong to, read once: `find(link)`, `of_line(line)`, `of_file(rel)`, and `link_for(note)`,
    the link to write. Reads names, never a note's text, but for the hubs in System/, whose `type:` says they are projects."""

    def __init__(self, root: Path, zone: Path):
        self.root, self.zone = Path(root), Path(zone)
        self.notes: Dict[Tuple[str, ...], Path] = {}               # the note's path from the workspace, folded and without `.md` -> the note
        self.places: Dict[Path, Tuple[str, Optional[str]]] = {}    # the note -> its project and thread
        inside = self.zone.resolve()
        for project in _dirs(self.zone, inside):
            if project.name not in NOT_PROJECTS:
                self._take(project, inside, ("zones", fold(self.zone.name)))
        system = self.root / "System"
        for project in _dirs(system, system.resolve()):
            hub = project / (project.name + ".md")
            if hub.is_file() and _text(_lib().parse_frontmatter(hub).get("type")) == "project":
                self._take(project, system.resolve(), ("system",))

    def _take(self, project: Path, inside: Path, top: Tuple[str, ...]) -> None:
        at = top + (fold(project.name),)
        hub = project / (project.name + ".md")
        if _note(hub, inside):
            self._add(at + (fold(project.name),), hub, project.name, None)
        for thread in _dirs(project / "Threads", inside) if _within(project / "Threads", inside) else []:
            note = thread / (thread.name + ".md")
            if _note(note, inside):
                self._add(at + ("threads", fold(thread.name), fold(thread.name)), note, project.name, thread.name)

    def _add(self, parts: Tuple[str, ...], note: Path, project: str, thread: Optional[str]) -> None:
        while parts in self.notes:                                 # two folders that differ in capitals alone: two notes, so the name fits both
            parts = ("",) + parts
        self.notes[parts] = note
        self.places[note] = (project, thread)

    def look(self, link: str) -> Tuple[str, Optional[Path]]:
        """(ONE, the note), (TWO, None) or (NONE, None)."""
        want = link_parts(link)
        if not want or ".." in want:
            return NONE, None
        for top in (("zones", fold(self.zone.name)), ()):          # the whole path, from the zone or from the workspace, is no other note's
            note = self.notes.get(top + want)
            if note is not None and ("",) + top + want not in self.notes:
                return ONE, note
        hits = [n for parts, n in self.notes.items() if parts[-len(want):] == want]
        if not hits and len(want) >= 2 and want[-2] == "threads":  # the thread's folder
            hits = [n for parts, n in self.notes.items() if parts[:-1][-len(want):] == want]
        if not hits and len(want) == 2:                            # `Acme/Pricing`, the project and the thread as people say them
            hits = [n for n, (project, thread) in self.places.items() if thread and (fold(project), fold(thread)) == want]
        return (ONE, hits[0]) if len(hits) == 1 else (TWO if hits else NONE, None)

    def find(self, link: str) -> Optional[Path]:
        return self.look(link)[1]

    def look_line(self, line: str) -> Tuple[str, Optional[Path]]:
        """What the link a task line opens with leads to; ("", None) for a line that opens with none."""
        m = OPENING.match(line)
        return self.look(m.group(1)) if m else ("", None)

    def of_line(self, line: str) -> Optional[Path]:
        return self.look_line(line)[1]

    def fits(self, link: str) -> List[Path]:
        """The notes a name fits, when it fits more than one."""
        want = link_parts(link)
        return sorted(n for parts, n in self.notes.items() if want and parts[-len(want):] == want) if self.look(link)[0] == TWO else []

    def of_file(self, rel: str) -> Optional[Path]:
        """The note that a file of the zone lies under, its path given from the zone: the thread's for a file in a thread's folder, the hub
        for any other file of a project."""
        parts = Path(rel).parts
        for project, thread in ([(parts[0], parts[2])] if len(parts) >= 4 and parts[1] == "Threads" else []) + \
                ([(parts[0], None)] if len(parts) >= 2 else []):
            for note, place in self.places.items():
                if place == (project, thread) and self.zone in note.parents:
                    return note
            if thread:
                return None
        return None

    def name(self, note: Path) -> str:
        """The note as a person names it: the project, or "Project, Thread"."""
        project, thread = self.places[note]
        return "%s, %s" % (project, thread) if thread else project

    def link_for(self, note: Path) -> str:
        """What goes between the brackets of a line for `note`: its name, or its whole path where the name fits another note as well."""
        if self.find(note.stem) == note:
            return note.stem
        base = self.zone if self.zone in note.parents else self.root
        return "%s|%s" % (note.relative_to(base).with_suffix("").as_posix(), note.stem)


    def in_full(self, text: str, coming: List[Path]) -> Tuple[str, int]:
        """The zone's list, with each line's short link that a note about to be made, or renamed, would fit as well written in full: the line
        stays the thread's it was. `coming` holds those notes, by the path they will have. (The text, how many lines changed.)"""
        new = [("zones", fold(self.zone.name)) + tuple(fold(p) for p in n.relative_to(self.zone).with_suffix("").parts) for n in coming]
        count = 0
        lines = text.split("\n")
        for i, line in enumerate(lines):
            m = OPENING.match(line)
            want = link_parts(m.group(1)) if m else ()
            note = self.find(m.group(1)) if want else None
            if note is None or not any(want in (parts[-len(want):], parts[:-1][-len(want):]) for parts in new):
                continue
            base = self.zone if self.zone in note.parents else self.root
            alias = m.group(1).split("|", 1)[1].strip() if "|" in m.group(1) else note.stem
            link = "%s|%s" % (note.relative_to(base).with_suffix("").as_posix(), alias)
            if link_parts(link) != want:
                lines[i] = line[:m.start(1)] + link + line[m.end(1):]
                count += 1
        return "\n".join(lines), count


def owners(root: Path, zone: Path) -> Owners:
    return Owners(root, zone)


def belongs(root: Path, zone: Path, link: str) -> Optional[Path]:
    """The one note a Todo line of `zone` belongs to, by its link, or None: none, or a name that fits two."""
    return Owners(root, zone).find(link)
