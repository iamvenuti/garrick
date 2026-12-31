#!/usr/bin/env python3
"""ask_scope.py: what an answer from the Ask box may read, for ask.py. Part
of Ask (#261, slice C).

Two things, both settled before the session sees a record.

**The scope.** mentions() reads the request for the names in it: a party or
its tag, a person, an alias (the Parties, People and Aliases of
System/context.md, as garrick_lib.load_context() reads them), a project or
a thread (ask.py's list of names). Each stands for a zone, and a project
or a thread for a place as well. A name that fits two entries whose zones
or places differ, and that the other names in the request do not settle,
is unclear: the box asks which, and nothing is read. The answer settles it
by another name, by the zone it names, or by an option exactly as the
question offered it; an answer that names two options is asked again
(#294). A request of its own ending in one of those, in brackets, "Where
does Pricing stand? (Pricing in Work)", settles the same way: it is the
form the box puts back after a wall reset. scope() then takes the
session's `find`, the route and the place it proposed, checked against the
list as ask.py checks an action, and works out the zone it reads.

**A scope is a zone.** An answer reads the zone it is asked in, every open
zone, Knowledge and System. Asked across every zone it reads one walled zone,
the one its best record is in, with the open ones. A party is an index: it
says what a name is called and never decides what may be read.

**The records.** search() reads files inside the scope and nowhere else:

    meetings   Wikis/Meetings/wiki/, each page with its `zone:`; a page with
               none, or with a zone the Zones table lacks, is never read
    knowledge  Wikis/Knowledge/wiki/: published material, of no zone; a page
               that carries a zone or a party is not published, and is skipped
    thread     the project's folder, or the thread's with its hub: notes, and
               the documents in a Sources/ folder, Word, PowerPoint and Excel
               through extract.py. Each file is of its zone, its path
    docs       System/garrick-docs/: Garrick's own pages, of no zone

**It fails closed.** A record whose zone cannot be stated is never read.

It returns passages, each with its zone, and never writes a prompt:
Asker.admit() in ask.py is the only way a passage reaches one. choose()
picks the passages a process may be given: none from a walled zone other than
the one it holds already or picked with it, and says whether a wall held any
back. Nothing is stored: a scope is read from the folders each time. Nothing
here writes a file.

Standard library only, Python 3.9 or later.
"""

from __future__ import annotations

import collections
import hashlib
import importlib.util
import datetime
import re
import subprocess
import sys
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set, Tuple

HERE = Path(__file__).resolve().parent
ROUTES = ("meetings", "knowledge", "thread", "docs", "actions")
ORDERS = ("recent",)        # a find's `order`: the newest first, for a question about the last or since (#315)
# A question about time, in the user's own words: the last, the latest, the
# most recent or newest, what happened since a date, lately, recently, these
# days, yesterday or today, this, past or last week, month or quarter, so far,
# anything new, any news, what's new, any updates, this morning, days ago. Read when the session's find leaves `order` out, so
# such a question is ranked by date all the same (#315, #475).
RECENT = re.compile(
    r"\b(?:last|latest|newest|since|lately|recent(?:ly)?|most\s+recent(?:ly)?|these\s+days|yesterday|today"
    r"|(?:this|past)\s+(?:week|month|quarter)|so\s+far|anything\s+new|any\s+news"
    r"|what(?:['\u2019]s|s|\s+is)\s+new|any\s+updates?|this\s+morning|days?\s+ago)\b", re.I)
MAX_WORDS = 8               # words a find may look for
MAX_RECORDS = 8             # records one answer is given
PASSAGE = 1500              # characters of one record an answer is given
MAX_FILE = 2 * 1024 * 1024  # bytes: a larger file is not read
NOTES = (".md", ".txt")
SHORTEST = 3                # a name shorter than this is never looked for
MOST_NAMED = 5              # candidates a clarification names


class Refused(Exception):
    """A find that does not hold: ask.py says why, and nothing is read."""


class Unclear(Exception):
    """A name or a place the box must ask about. The message is the question."""


_TOOLS: Dict[Tuple[Path, str], object] = {}


def _tool(ws: Path, name: str, fits):
    """System/tools/<name>, found as prefs.py finds garrick_lib: the
    workspace's own copy first, then the one beside this folder (an extra
    sits in System/, a step from System/tools/), then a Garrick clone's
    template/, which is what the tests run against. None when none fits."""
    key = (Path(ws), name)
    if key not in _TOOLS:
        found = None
        for src in (Path(ws) / "System" / "tools" / name, HERE.parent / "tools" / name,
                    HERE.parent.parent / "template" / "System" / "tools" / name):
            if not src.is_file():
                continue
            # A module is put in sys.modules before it runs: a dataclass with
            # `from __future__ import annotations` looks its own module up by
            # name (Python 3.11), and fails without it. The name is the file's
            # own, so two copies of one file never meet.
            name_ = "garrick_ask_%s_%s" % (src.stem, hashlib.sha1(str(src.resolve()).encode("utf-8")).hexdigest()[:8])
            try:
                spec = importlib.util.spec_from_file_location(name_, str(src))
                mod = importlib.util.module_from_spec(spec)
                sys.modules[name_] = mod
                spec.loader.exec_module(mod)
            except Exception:
                sys.modules.pop(name_, None)
                continue
            if fits(mod):
                found = mod
                break
            sys.modules.pop(name_, None)
        _TOOLS[key] = found
    return _TOOLS[key]


def lib(ws: Path):
    """garrick_lib.py: the context, the walls, the frontmatter and the live files, read as the checks read them."""
    return _tool(ws, "garrick_lib.py", lambda m: all(callable(getattr(m, f, None)) for f in
                                                     ("load_context", "zone_of", "walled", "may_flow", "parse_frontmatter_text", "live_files")))


def extractor(ws: Path):
    """extract.py: the text of a Word, PowerPoint or Excel file, read and never written anywhere."""
    return _tool(ws, "extract.py", lambda m: callable(getattr(m, "text_of", None)) and isinstance(getattr(m, "KINDS", None), dict))


def walled_zones(ctx: dict, zones: Iterable[Optional[str]], lib_) -> set:
    """The walled zones among `zones`; a zone the Zones table lacks counts as walled."""
    return {z for z in zones if z and lib_.walled(ctx, z)}


def crosses(ctx: dict, these: Iterable[Optional[str]], those: Iterable[Optional[str]], lib_) -> bool:
    """Would a process holding `those` meet `these` with more than one walled zone between them?"""
    return len(walled_zones(ctx, set(these) | set(those), lib_)) > 1


# ---------------------------------------------------------------- the names in a request


# One thing a name can stand for. `parties` is a frozenset of tags; a place
# (a project or a thread) has its zone and project, and a thread its name.
Entry = collections.namedtuple("Entry", "kind label parties zone project thread")


def _norm(text: str) -> str:
    return " ".join(str(text).replace("’", "'").split()).lower()


def note_tags(note: Path, lib_) -> frozenset:
    """The `party:` tags a hub or thread note names: an index, never a wall."""
    return frozenset(_tags(lib_.parse_frontmatter(note).get("party"), lib_))


def place_parties(ws: Path, zone: str, project: str, thread: Optional[str], lib_) -> frozenset:
    """The party tags a place is indexed by: its hub's, and a thread's own as well; for a whole project, every
    thread's too. They only say what a name is called: nothing here decides what may be read."""
    folder = Path(ws) / "Zones" / zone / project
    out = set(note_tags(folder / (project + ".md"), lib_))
    threads = [thread] if thread is not None else (sorted(p.name for p in (folder / "Threads").iterdir() if p.is_dir())
                                                   if (folder / "Threads").is_dir() else [])
    for t in threads:
        note = folder / "Threads" / t / (t + ".md")
        if note.is_file():
            out |= note_tags(note, lib_)
    return frozenset(out)


def entries(ws: Path, names: Dict[str, Dict[str, dict]], ctx: dict, lib_) -> List[Tuple[str, bool, Entry]]:
    """(form, capital, entry) for every name the request may hold: `capital`
    when the form counts only written with a capital, as a first name alone."""
    out: List[Tuple[str, bool, Entry]] = []
    for tag, row in ctx.get("parties", {}).items():
        e = Entry("party", row.get("party") or tag, frozenset([tag]), row.get("zone") or None, None, None)
        out += [(row.get("party") or "", False, e), (tag, False, e)]
    for person in ctx.get("people", []):
        party = person.get("party") or ""
        zone = ctx.get("parties", {}).get(party, {}).get("zone") or None
        e = Entry("person", person["name"], frozenset([party]) if party else frozenset(), zone, None, None)
        out.append((person["name"], False, e))
        words = person["name"].split()
        if len(words) > 1:
            out.append((words[0], True, e))
    for zone, projects in names.items():
        for project, r in projects.items():
            parties = place_parties(ws, zone, project, None, lib_)
            folder = Path(ws) / "Zones" / zone / project
            e = Entry("project", project, parties, zone, project, None)
            out += [(project, False, e), (_spoken(lib_, folder), False, e)]
            for thread in r["threads"]:
                t = Entry("thread", "%s, %s" % (project, thread), place_parties(ws, zone, project, thread, lib_),
                          zone, project, thread)
                out += [(thread, False, t), (_spoken(lib_, folder / "Threads" / thread), False, t)]
    by_form: Dict[str, List[Entry]] = {}
    for form, _, e in out:
        by_form.setdefault(_norm(form), []).append(e)
    for heard, means in ctx.get("aliases", {}).items():
        for e in by_form.get(_norm(means), []):
            out.append((heard, False, e))
    return [(f, cap, e) for f, cap, e in out if len(_norm(f)) >= SHORTEST]


def _spoken(lib_, folder: Path) -> str:
    """A name's `spoken:` form, what is heard for it, or nothing."""
    try:
        return lib_.spoken_of(folder) or ""
    except Exception:
        return ""


def _order(e: Entry) -> tuple:
    return (e.kind, e.label, sorted(e.parties), e.zone or "", e.project or "", e.thread or "")


def _unclear(cands: Iterable[Entry]) -> bool:
    cands = list(cands)
    places = {(e.zone, e.project, e.thread) for e in cands if e.kind in ("project", "thread")}
    return len({e.zone for e in cands}) > 1 or len(places) > 1


class Mentions:
    """The names a request holds: what each stands for, or the question to
    ask. `heard` keeps each name as the request wrote it: (start, end, the
    words, every entry it was settled to), for the command session's
    `<names>` block (ask.heard_names())."""

    def __init__(self, found: List[Entry], question: Optional[str] = None,
                 heard: Optional[List[Tuple[int, int, str, List[Entry]]]] = None, option: Optional[str] = None):
        self.entries, self.question, self.heard = found, question, heard or []
        self.option = option        # the option, as which() offered it, the answer settled the name asked about to

    @property
    def parties(self) -> Set[str]:
        return set().union(*(e.parties for e in self.entries)) if self.entries else set()

    @property
    def zones(self) -> Set[str]:
        """The zones the names live in (#317): a place's, a party's as the
        Parties table gives it, a person's party's. A name of no zone adds none."""
        return {e.zone for e in self.entries if e.zone}

    @property
    def places(self) -> List[Tuple[str, str, Optional[str]]]:
        seen = []
        for e in self.entries:
            if e.kind in ("project", "thread") and (e.zone, e.project, e.thread) not in seen:
                seen.append((e.zone, e.project, e.thread))
        return seen


def _pattern(form: str) -> str:
    """A name as a whole word or words, however the spaces between them fall."""
    return r"(?<!\w)%s(?!\w)" % r"\s+".join(re.escape(w) for w in _norm(form).split())


def _longest(spans: Iterable[Tuple[int, int]]) -> List[Tuple[int, int]]:
    """The spans no longer one overlaps, the longest first, in order."""
    kept: List[Tuple[int, int]] = []
    for span in sorted(set(spans), key=lambda s: (s[0] - s[1], s[0])):
        if not any(span[0] < k[1] and k[0] < span[1] for k in kept):
            kept.append(span)
    return sorted(kept)


# An answer that rules something out, or reaches past the options, settles
# nothing by a zone or an option: it is asked again (#294).
RULED_OUT = re.compile(r"\b(?:not|no|but|except|other|others|another|else|or|rather|instead|never|without|neither|nor|"
                       r"exclud\w*)\b|n't\b", re.I)


def _zone_said(answer: str, names: Dict[str, Dict[str, dict]]) -> Optional[Tuple[str, int, int]]:
    """The zone an answer names in one of the clear forms, and where: the
    zone alone ("Work"), "in Work", "from Work", "the one in Work", "the
    Work one", in any case, with a full stop or none. Anything else, "the one
    I work on" or "not the one in Work", names no zone."""
    body = answer.rstrip()
    body = body.rstrip(".!") if body else body
    lead = len(body) - len(body.lstrip())
    for zone in names:
        z = r"\s+".join(re.escape(w) for w in zone.split())
        for form in (r"(%s)", r"(?:the\s+one\s+)?(?:in|from)\s+(%s)", r"the\s+(%s)\s+one"):
            m = re.fullmatch(form % z, body.strip(), re.I)
            if m:
                return zone, lead + m.start(1), lead + m.end(1)
    return None


def _bracketed(request: str) -> Optional[Tuple[str, int]]:
    """A request that ends in brackets, "Where does Pricing stand? (Pricing
    in Work)", as a request and its answer: the brackets' words where an
    answer would stand, at the same place, and where they begin. None when
    it does not end so, or the brackets hold brackets or nothing."""
    body = str(request).rstrip()
    if not body.endswith(")"):
        return None
    at = body.rfind("(")
    inner = body[at + 1:-1]
    if at < 1 or not body[:at].strip() or not inner.strip() or ")" in inner:
        return None
    return body[:at] + "\n" + inner + " ", at + 1


def mentions(ws: Path, request: str, names: Dict[str, Dict[str, dict]], ctx: dict, lib_,
             answer: Optional[int] = None) -> Mentions:
    """The names in a request: _settle()'s, or, for a request of its own
    that _settle() asks about and that ends in brackets, the brackets read
    as the answer to that question, when that settles every name (#294).
    The box puts a question back in that form after a wall reset; read so,
    every rule an answer is held to holds for the brackets too, and they
    settle nothing that the question would not have settled."""
    got = _settle(ws, request, names, ctx, lib_, answer)
    if got.question and answer is None:
        split = _bracketed(request)
        if split is not None:
            again = _settle(ws, split[0], names, ctx, lib_, split[1])
            if not again.question:
                return Mentions(again.entries, heard=again.heard)
    return got


def _settle(ws: Path, request: str, names: Dict[str, Dict[str, dict]], ctx: dict, lib_,
            answer: Optional[int] = None) -> Mentions:
    """The names in a request, each settled to one party or place, or the one
    question that settles the first that is not. A longer name holds the
    shorter ones inside it ("Acme Review" holds "Acme"); a name that fits
    two entries is narrowed by the other names in the request ("Pricing" in
    two projects, with "Acme" beside it), and asked about when it is not.

    `answer` is where, in a request the box asked about, the answer to its
    question begins (#294). The answer may also settle a name by one of the
    options exactly as which() offered it, and the name the question asked
    about by a zone, said in one of the clear forms _zone_said() takes. An
    answer that rules anything out ("not the one in Work", "the other
    one", "Work or Personal") settles nothing, by a name in it either, and
    the question is asked again. Every way
    the request narrows a name must agree: an answer that names both
    options, or none, is asked again."""
    text = str(request).replace("’", "'")
    spans: Dict[Tuple[int, int], Set[Entry]] = {}
    for form, capital, e in entries(ws, names, ctx, lib_):
        for m in re.finditer(_pattern(form), text, re.I):
            if capital and not text[m.start()].isupper():
                continue
            spans.setdefault((m.start(), m.end()), set()).add(e)
    kept = _longest(spans)
    said = text[answer:] if answer is not None else ""
    plain = answer is not None and not RULED_OUT.search(said)
    zone = _zone_said(said, names) if plain else None
    if zone is not None:
        at = (answer + zone[1], answer + zone[2])
        for k in kept:                          # a zone's word that is also a name: only when that name is all of the zone
            if at[0] < k[1] and k[0] < at[1] and not _all_of(spans[k], zone[0], ctx):
                zone = None
                break

    def settle(within, asked=None, answered=False):
        settled: Dict[Tuple[int, int], Entry] = {}
        means: Dict[Tuple[int, int], List[Entry]] = {}     # every entry a settled name stands for, all of one zone and place
        for _ in range(2):                      # a name settled in the first pass can settle another
            zones = {e.zone for e in settled.values() if e.zone}
            places = {(e.zone, e.project) for e in settled.values() if e.project}
            for span in within:
                if span in settled:
                    continue
                cands = sorted(spans[span], key=_order)
                if not _unclear(cands):
                    settled[span], means[span] = cands[0], cands
                    continue
                by_zone = [e for e in cands if e.zone == zone[0]] if span == asked else []
                by_label = offered(cands, ctx, text, answer) if answered else []
                narrowed = None
                for way in ([e for e in cands if e.project and (e.zone, e.project) in places]
                            or [e for e in cands if e.zone in zones], by_zone, by_label):
                    if way:                     # each way that narrows at all, and all of them together
                        narrowed = [e for e in (cands if narrowed is None else narrowed) if e in way]
                if narrowed and not _unclear(narrowed):
                    settled[span], means[span] = narrowed[0], narrowed
        return settled, means

    asked = None
    if answer is not None:                      # the name the question asked about: the first the request before it left open
        before = [k for k in kept if k[1] < answer]
        first, _ = settle(before)
        asked = next((k for k in before if k not in first), None)
        if asked is not None and not plain:     # an answer that rules something out settles nothing: asked again
            return Mentions([], which(sorted(spans[asked], key=_order), ctx))
    settled, means = settle(kept, asked if zone is not None else None, plain)
    for span in kept:
        if span not in settled:
            return Mentions([], which(sorted(spans[span], key=_order), ctx))
    option = None
    if asked is not None:                       # what the answer settled it to, as the question offered it
        option = next((label for label, e in _options(sorted(spans[asked], key=_order), ctx) if e == settled[asked]), None)
    return Mentions([settled[s] for s in kept], heard=[(s[0], s[1], text[s[0]:s[1]], means[s]) for s in kept],
                    option=option)


def _all_of(cands: Iterable[Entry], zone: str, ctx: dict) -> bool:
    """Whether every entry a name stands for is of this zone."""
    return all(e.zone == zone for e in cands)


def offered(cands: List[Entry], ctx: dict, text: str, answer: int) -> List[Entry]:
    """The candidates of the option, as which() says it, that the answer is
    word for word, a full stop aside: "Dana Whitlock of Acme Corp in Work".
    An answer that holds anything more names none."""
    body = _norm(text[answer:].strip().rstrip(".!"))
    return [e for label, e in _options(cands, ctx) if _norm(label) == body]


def _options(cands: List[Entry], ctx: dict) -> List[Tuple[str, Entry]]:
    """Each candidate as a question names it, with its zone where two would
    otherwise be said alike."""
    def said(e: Entry) -> str:
        if e.kind == "person":
            of = ", ".join(sorted(ctx.get("parties", {}).get(p, {}).get("party") or p for p in e.parties))
            return "%s of %s" % (e.label, of) if of else e.label
        return e.label
    out = []
    for e in cands:
        label = said(e)
        if sum(said(o) == label for o in cands) > 1 and e.zone:
            label += " in %s" % e.zone
        out.append((label, e))
    return out


def which(cands: List[Entry], ctx: dict) -> str:
    """One question for the ear, naming the candidates as they are said."""
    labels: List[str] = []
    for label, _ in _options(cands, ctx):
        if label not in labels:
            labels.append(label)
    labels = labels[:MOST_NAMED]
    return "Which do you mean: %s?" % (", ".join(labels[:-1]) + " or " + labels[-1] if len(labels) > 1 else labels[0])


# ---------------------------------------------------------------- the scope


class Scope:
    """Where an answer reads: `zone`, or, with `every`, a question across every
    zone, which reads within the one walled zone its best record is in. `parties`
    are the index tags a request names: they only narrow an actions list. `order` is "recent" for a question about the
    last or since (#315), else None; `groups` are the words in groups, two
    spellings of one name in one group (groups())."""

    def __init__(self, route: str, zone: Optional[str], project: Optional[str], thread: Optional[str],
                 words: List[str], parties: Set[str], every: bool = False, order: Optional[str] = None,
                 groups: Optional[List[List[str]]] = None, until: Optional[str] = None, waiting: bool = False):
        self.route, self.zone, self.project, self.thread = route, zone, project, thread
        self.words, self.parties, self.every = words, parties, every
        self.order = order
        self.groups = groups if groups is not None else [[w] for w in words]
        self.until, self.waiting = until, waiting           # an actions find's period and kind (#316)


def wants_recent(text: str) -> bool:
    """Whether a request asks about time: the last, the latest, since, lately, recently, today and the rest of RECENT (#315, #475)."""
    return bool(RECENT.search(str(text or "")))


def groups(ws: Path, words: List[str], names: Dict[str, Dict[str, dict]], ctx: dict, lib_) -> List[List[str]]:
    """The words of a find in groups, each group one thing (#315): words that
    settle to the same party, place or person are one group, whichever
    spelling each is ("acme", "acme corp", "acmecorp"), and any other word a
    group of its own. A page is ranked by the groups it holds, not by how
    many spellings of one name it uses."""
    known: Dict[str, Set[Entry]] = {}
    forms: Dict[Entry, List[str]] = {}
    party_forms: Dict[str, List[str]] = {}
    places: Dict[str, Set[Tuple[str, str]]] = {}
    for form, capital, e in entries(ws, names, ctx, lib_):
        n = _norm(form)
        for k in (n, n.replace(" ", "")):
            known.setdefault(k, set()).add(e)
        if not capital:                 # a first name alone is never a form to search for
            forms.setdefault(e, []).extend(f for f in (n, n.replace(" ", "")) if f)
            if e.kind == "party":
                party_forms.setdefault(next(iter(e.parties)), []).extend(f for f in (n, n.replace(" ", "")) if f)
        if e.kind in ("project", "thread"):
            for tag in e.parties:
                places.setdefault(tag, set()).add((e.zone, e.project))
    out: List[List[str]] = []
    keys: List[object] = []
    for w in words:
        found = known.get(w, set()) | known.get(w.replace(" ", ""), set())
        key = frozenset(found) if found else ("word", w)
        if key in keys:
            out[keys.index(key)].append(w)
        else:
            keys.append(key)
            out.append([w])
    # A name is searched in every form Garrick lists for it, with and without
    # spaces, not only the spellings the find holds (#397).
    for key, group in zip(keys, out):
        if isinstance(key, frozenset):
            for e in sorted(key, key=lambda x: (x.kind, x.label)):
                more = list(forms.get(e, []))
                # A place is also named by its party, when no other project
                # carries that party: "Acme Review" is "Acme" to a Meetings
                # page, which names the party, never Garrick's folder (#397).
                # A party many projects share, as an employer's, adds nothing.
                if e.kind in ("project", "thread"):
                    for tag in sorted(e.parties - {"none"}):
                        if places.get(tag) == {(e.zone, e.project)}:
                            more += party_forms.get(tag, [])
                for f in more:
                    if f not in group:
                        group.append(f)
    return out


ZONED = ("meetings", "thread")       # the routes answered inside one zone (#317)


def zone_answer(text: str, names: Dict[str, Dict[str, dict]]) -> Optional[str]:
    """The zone a reply to "Which zone?" names, in one of the clear forms
    _zone_said() takes ("Work", "in Work", "the Work one"), or None: an
    answer that rules anything out names none."""
    if RULED_OUT.search(str(text or "")):
        return None
    said = _zone_said(str(text or ""), names)
    return said[0] if said else None


def zone_named(text: str, zone: str) -> bool:
    """Whether a request names a zone as a zone (#317): its name written as
    the zone writes it, capitals and all ("Work"), or said as one, "in work",
    "from work", "the work zone". "The work on the pallet" names none."""
    words = r"\s+".join(re.escape(w) for w in zone.split())
    text = str(text or "")
    if re.search(r"(?<!\w)%s(?!\w)" % words, text) and zone[:1].isupper():
        return True
    return bool(re.search(r"\b(?:in|from)\s+(?:the\s+)?%s(?!\w)|(?<!\w)%s\s+zone\b" % (words, words), text, re.I))


def which_zone(zones: Iterable[str], named: bool) -> str:
    """The question back for a zone (#317), one line for the ear: "Which do
    you mean: Work or Personal?" for a question whose names live in two
    zones, "Which zone: Work or Personal?" for one with nothing to go on."""
    zones = list(zones)
    listed = ", ".join(zones[:-1]) + " or " + zones[-1] if len(zones) > 1 else (zones[0] if zones else "")
    return ("Which do you mean: %s?" if named else "Which zone: %s?") % listed


def no_zone(zone, names: Dict[str, Dict[str, dict]]) -> str:
    """Why a zone the session named is refused: a project's name, when it is
    exactly one project's, said as such so the user can act on it (#308);
    else that there is no such zone. Never guessed into a place."""
    holds = [z for z, ps in names.items() if isinstance(zone, str) and zone in ps]
    if len(holds) == 1:
        return "%s is a project, not a zone" % zone
    return "no zone %r" % (zone,)


def scope(ws: Path, find, said: Mentions, names: Dict[str, Dict[str, dict]], ctx: dict, lib_) -> Scope:
    """The session's find, checked against the list as an action is, with the
    names the request holds. Raises Refused, or Unclear with the question."""
    if not isinstance(find, dict):
        raise Refused("a find that is not an object")
    route = find.get("route")
    if route not in ROUTES:
        raise Refused("not somewhere an answer reads: %r" % (route,))
    zone, project, thread = find.get("zone"), find.get("project"), find.get("thread")
    if zone is not None and (not isinstance(zone, str) or zone not in names):
        raise Refused(no_zone(zone, names))
    if project is not None:
        if not isinstance(project, str):
            raise Refused("no project %r" % (project,))
        if zone is None:
            holds = [z for z, ps in names.items() if project in ps]
            if len(holds) > 1:
                raise Unclear("Which do you mean: %s?" % " or ".join("%s in %s" % (project, z) for z in holds))
            zone = holds[0] if holds else None
        if zone is None or project not in names[zone]:
            raise Refused("no project %r" % (project,))
    if thread is not None and (project is None or not isinstance(thread, str) or thread not in names[zone][project]["threads"]):
        raise Refused("no thread %r in %s" % (thread, project or zone))
    if project is None and route in ("thread", "meetings", "actions") and len(said.places) == 1 \
            and (zone is None or said.places[0][0] == zone):
        zone, project, thread = said.places[0]          # the place the request named, in its zone, when the find left it out
    if route == "thread" and project is None:
        raise Unclear("Which project or thread do you mean?")
    if route in ZONED and zone is None:
        # Every question about meetings or a thread is answered inside one
        # zone (#317): ask.py settles it from the question or the window first.
        raise Refused("a question about meetings or a thread is answered inside one zone, and it names none")
    order = find.get("order")
    if order is not None and order not in ORDERS:
        raise Refused("not an order: %r" % (order,))
    if route == "actions":
        until = find.get("until")
        if until is not None and not (isinstance(until, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", until)):
            raise Refused("not a date: %r" % (until,))
        waiting = find.get("waiting")
        if waiting is not None and not isinstance(waiting, bool):
            raise Refused("not a yes or no: %r" % (waiting,))
        # Garrick lists these itself and no session is told them (#316): the
        # parties a request names narrow the list, and a wall does not, since
        # nothing crosses one into a session.
        return Scope(route, zone, project, thread, [], set() if project is not None else set(said.parties),
                     every=zone is None and project is None and not said.parties, until=until, waiting=bool(waiting))
    raw = find.get("words") if isinstance(find.get("words"), list) else []
    words = []
    for w in raw:
        w = _norm(w) if isinstance(w, str) else ""
        if len(w) >= SHORTEST and w not in words:
            words.append(w)
    words = words[:MAX_WORDS]
    kept = dict(order=order, groups=groups(ws, words, names, ctx, lib_))
    if route in ("knowledge", "docs"):
        return Scope(route, None, None, None, words, set(), **kept)
    if project is not None or zone is not None:
        return Scope(route, zone, project, thread, words, set(), **kept)
    return Scope(route, None, None, None, words, set(), every=True, **kept)


# ---------------------------------------------------------------- the records


def _inside(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
    except (ValueError, OSError):
        return False
    return True


def _files(lib_, root: Path, only: Optional[Iterable[Path]] = None) -> Iterable[Path]:
    """The live files under `root` (garrick_lib.live_files()), or those of
    `only`, never a link and never anything that resolves outside `root`."""
    if not root.is_dir():
        return
    for folder in (only if only is not None else [root]):
        if folder.is_file():
            listed: Iterable[Path] = [folder]
        elif folder.is_dir():
            listed = lib_.live_files(folder)
        else:
            continue
        for path in listed:
            if path.is_symlink() or not path.is_file() or not _inside(path, root):
                continue
            try:
                if path.stat().st_size > MAX_FILE:
                    continue
            except OSError:
                continue
            yield path


def _body(text: str) -> str:
    """A note without its frontmatter."""
    m = re.match(r"﻿?---\n.*?\n(?:---|\.\.\.)[ \t]*\n", text, re.S)
    return text[m.end():] if m else text


def _date(fm: dict, path: Path) -> str:
    """When what a record holds happened (#261, slice D): a meeting's
    `date`, a published work's `published` (a month or a year where that is
    all it gives), else the date its name starts with."""
    value = fm.get("date")
    if isinstance(value, str) and re.match(r"\d{4}-\d{2}-\d{2}", value):
        return value[:10]
    value = fm.get("published")
    m = re.match(r"\d{4}(?:-\d{2}){0,2}(?!\d)", value) if isinstance(value, str) else None
    if m:
        return m.group(0)
    m = re.match(r"(\d{2})(\d{2})(\d{2})(?:\D|$)", path.name)
    return "20%s-%s-%s" % m.groups() if m else ""


def _imported(fm: dict, path: Path) -> str:
    """When a record was filed: the page's `created`, or nothing. A file's
    own date is the last edit, a clone or a sync, never a filing date, so it
    is not guessed from. Never what "last time" or "how long ago" is told
    from."""
    value = fm.get("created")
    return value[:10] if isinstance(value, str) and re.match(r"\d{4}-\d{2}-\d{2}", value) else ""


def is_note_page(rel: str) -> bool:
    """Whether a path in the workspace is a project's hub note or a thread's note: pages edited in place, so a date
    of filing says little about them."""
    parts = str(rel).replace("\\", "/").split("/")
    if len(parts) == 4 and parts[0] == "Zones":
        return parts[3] == parts[2] + ".md"
    return len(parts) == 6 and parts[0] == "Zones" and parts[3] == "Threads" and parts[5] == parts[4] + ".md"


def updated_of(ws: Path, rel: str) -> str:
    """When a hub or thread note last changed, YYYY-MM-DD: the date of the last commit of its own repository that
    touched it, else the file's own modification date, else nothing. Git is run with the repository named, never
    through a shell, and is given a few seconds."""
    path = Path(ws) / rel
    if not is_note_page(rel) or path.is_symlink() or not path.is_file():
        return ""
    zone = Path(ws) / "Zones" / str(rel).replace("\\", "/").split("/")[1]
    try:
        got = subprocess.run(["git", "-C", str(zone), "log", "-1", "--format=%cs", "--", path.relative_to(zone).as_posix()],
                             capture_output=True, text=True, timeout=5, stdin=subprocess.DEVNULL)
        said = got.stdout.strip() if got.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError, ValueError):
        said = ""
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", said):
        return said
    try:
        return datetime.date.fromtimestamp(path.stat().st_mtime).isoformat()
    except OSError:
        return ""


_SECTION = re.compile(r"^#{1,6}\s+State of play\b.*$", re.I | re.M)
_RESUME_HEAD = re.compile(r"^#{1,6}\s+Resume here\b.*$", re.I | re.M)


def _block(body: str, head: "re.Pattern") -> str:
    """The heading `head` finds and the lines under it, up to the next heading or rule."""
    m = head.search(body)
    if m is None:
        return ""
    out = [m.group(0).strip()]
    for line in body[m.end():].split("\n")[1:]:
        if line.startswith("#") or line.strip() == "---":
            break
        out.append(line)
    return "\n".join(out).strip()


def resume_passage(body: str, most: int = PASSAGE) -> str:
    """A thread's own note: its Resume here block, then the opening of its
    State of play, up to `most` characters of their own (#397). Nothing when
    the note has neither."""
    resume = _block(body, _RESUME_HEAD)
    m = _SECTION.search(body)
    play = ""
    if m is not None:
        rest = body[m.end():]
        end = re.search(r"(?m)^#{1,2}\s", rest)
        play = (rest[:end.start()] if end else rest).strip()
        if resume:
            play = play.replace(resume, "").strip()
    return "\n\n".join(p for p in (resume, play) if p)[:most]


def passage(body: str, words: List[str], most: int = PASSAGE, own: bool = False) -> str:
    """The paragraphs of a body that hold a word looked for, or its opening
    when none do or none was asked for, cut to `most` characters. A thread's
    own note (`own`) leads with its Resume here block and the opening of its
    State of play, up to `most` characters of their own (#397)."""
    lead = resume_passage(body, most) if own else ""
    paras = [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()]
    if lead:
        paras = [p for p in paras if p not in lead]
    hits = []
    if words:
        level = lambda p: len(p) - len(p.lstrip("#")) if re.match(r"#{1,6}\s", p) else 0
        until = 0                       # a word in a heading brings the section it heads, not the heading alone
        for i, p in enumerate(paras):
            if i < until:
                continue
            if any(w in p.lower() for w in words):
                hits.append(p)
                lv = level(p)
                if lv:
                    until = i + 1
                    while until < len(paras) and not (level(paras[until]) and level(paras[until]) <= lv):
                        hits.append(paras[until])
                        until += 1
    out, size = [], 0
    for p in hits or paras:
        if out and size + len(p) > most:
            break
        out.append(p[:most])
        size += len(p)
    return "\n\n".join(([lead] if lead else []) + out)


def _text(ws: Path, path: Path, sources: bool) -> Optional[str]:
    """A note's text, or a Sources/ document's through extract.py; None for anything else."""
    suffix = path.suffix.lower()
    if suffix in NOTES:
        try:
            return path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return None
    ex = extractor(ws) if sources else None
    if ex is not None and suffix in ex.KINDS:
        try:
            return ex.text_of(str(path), ex.KINDS[suffix])
        except Exception:               # extract.Unreadable, or anything a damaged file raises
            return None
    return None


def _thread_of(ws: Path, path: Path, zone: Optional[str]) -> Optional[str]:
    """The thread a file of a zone's project sits in, `Zones/<Zone>/<Project>/Threads/<Thread>/...`: its name, or
    None for any other file."""
    try:
        parts = path.relative_to(ws).parts
    except ValueError:
        return None
    return parts[4] if zone and len(parts) > 5 and parts[0] == "Zones" and parts[1] == zone and parts[3] == "Threads" else None


def search(ws: Path, sc: Scope, ctx: dict, lib_) -> List[dict]:
    """Every record inside the scope that the words find, best first, as
    {"path", "date", "imported", "title", "zones", "text"} (and "thread", the thread of its project a record
    under `Threads/` came from, so an answer about a heading names the piece of work it rests on): the whole of it
    a prompt or a citation may hold. `date` is when it happened, `imported`
    when it was filed.

    Best first is by the groups of words a record holds (groups()), each
    counted once however it is spelled, then how often, then the date. With
    `order` "recent" (#315) it is the newest first: by `date`, then
    `imported`, and the words only break ties, so a question about the last
    meeting with a party reads the newest pages that name it, not the ones
    that name it most. A thread's own note comes first either way.
    Nothing outside the scope is opened."""
    ws = Path(ws)
    found: List[Tuple[tuple, dict]] = []
    looked = [f for g in sc.groups for f in g]            # every form of every name looked for (#397)

    def consider(path: Path, zone: Optional[str], text: str, home: int, first: bool = False, public: bool = False) -> None:
        fm = lib_.parse_frontmatter_text(text) if path.suffix.lower() == ".md" else {}
        body = _body(text) if fm else text
        low = body.lower()
        hits = [max(low.count(w) for w in group) for group in sc.groups]
        if sc.words and not any(hits) and not first:
            return
        date, imported = _date(fm, path), _imported(fm, path)
        words = (sum(1 for h in hits if h), sum(hits))
        lead = 1 if first else 0
        # `home` is the route's own place: it breaks a tie and nothing more.
        rank = (lead, date, imported) + words + (home,) if sc.order == "recent" else (lead,) + words + (date, home)
        title = fm.get("title") if isinstance(fm.get("title"), str) and fm.get("title").strip() else path.stem
        record = {"path": path.relative_to(ws).as_posix(), "date": date, "imported": imported,
                  "title": title.strip(), "zones": [zone] if zone else [], "text": passage(body, looked, own=first)}
        if public:
            record["public"] = True             # published: the one record that is read with no zone
        elsewhere = _thread_of(ws, path, zone)
        if elsewhere:
            record["thread"] = elsewhere
        found.append((rank, record))

    def reads(zone: Optional[str]) -> bool:
        """May a record of this zone be read in this scope: the zone's own, an open zone's, or, across every zone, any."""
        return bool(zone) and (sc.every or zone == sc.zone or not lib_.walled(ctx, zone))

    def knowledge(home: int) -> None:
        root = ws / "Wikis/Knowledge/wiki"
        for path in _files(lib_, root):
            text = _text(ws, path, False)
            if text is None:
                continue
            fm = lib_.parse_frontmatter_text(text) if path.suffix.lower() == ".md" else {}
            if _labelled(fm, text):
                continue                        # a page of someone's, not published: never read as published
            consider(path, None, text, home, public=True)

    def meetings(home: int) -> None:
        root = ws / "Wikis" / "Meetings" / "wiki"
        for path in _files(lib_, root):
            text = _text(ws, path, False)
            if text is None:
                continue
            zone = lib_.zone_of(ws, path)
            if zone == getattr(lib_, "UNZONED", None) or not reads(zone):
                continue                        # no zone, or another walled zone's: never used
            consider(path, zone, text, home)

    def place(home: int) -> None:
        root = ws / "Zones" / sc.zone / sc.project
        hub = root / (sc.project + ".md")
        if sc.thread is not None:
            folder = root / "Threads" / sc.thread
            note = folder / (sc.thread + ".md")
            only = [folder, hub, root / "Sources"]
        else:
            note, only = hub, None
        for path in _files(lib_, root, only):
            parts = path.relative_to(root).parts
            if lib_.zone_of(ws, path) != sc.zone:
                continue                                     # its zone is its path: anything else is never read
            text = _text(ws, path, "Sources" in parts)
            if text is not None:
                consider(path, sc.zone, text, home, first=sc.route == "thread" and path == note)

    # Every find with words reads its own place, the Meetings pages its scope
    # admits, and Knowledge; the route only decides which ranks first (#397).
    if sc.route == "docs":
        root = ws / "System/garrick-docs"
        for path in _files(lib_, root):
            text = _text(ws, path, False)
            if text is None:
                continue
            if path.suffix.lower() == ".md" and _labelled(lib_.parse_frontmatter_text(text), text):
                continue                        # a zone or party key in any case: labelled, not published (#439)
            consider(path, None, text, 1, public=True)
    elif sc.route == "knowledge":
        knowledge(1)
        if sc.words and (sc.zone or sc.every):
            meetings(0)
    elif sc.route == "meetings":
        meetings(1)
        if sc.words:
            if sc.project is not None:
                place(0)
            knowledge(0)
    else:
        place(1)
        if sc.words:
            meetings(0)
            knowledge(0)
    found.sort(key=lambda r: (r[0], r[1]["path"]), reverse=True)
    return [r for _, r in found]


def _tags(value, lib_) -> List[str]:
    values = value if isinstance(value, list) else [value] if value else []
    return sorted({t for t in (lib_.strip_tag(str(v)) for v in values) if t})


_LABEL_KEY = re.compile(r"(?im)^[ \t]*[\"']?(?:zone|party|parties)[\"']?[ \t]*:")


def _labelled(fm: dict, text: str = "") -> bool:
    """Whether a page carries a zone or a party key, in any case or nesting: it is someone's, not published."""
    if any(str(k).strip().lower() in ("zone", "party", "parties") for k in fm):
        return True
    m = re.match(r"\ufeff?---\r?\n(.*?)\r?\n---", text, re.S)
    return bool(m and _LABEL_KEY.search(m.group(1)))


def admits(ctx: dict, held: Set[str], adding: Set[str], lib_) -> bool:
    """May records of the zones `adding` be given to a process that holds the zones `held`? Not when that would
    put two walled zones in one process. A record of no zone is published (Knowledge) or Garrick's own docs."""
    return not crosses(ctx, held, adding, lib_)


def choose(records: List[dict], held: Set[str], ctx: dict, lib_, most: int = MAX_RECORDS) -> Tuple[List[dict], bool, int]:
    """The records a process that holds the zones `held` may be given, best first, at most `most`; whether a wall
    held any back: a record of a walled zone other than the one held already, or picked before it; and how many
    it could have been given with no `most` (#315), the `matched` the answer session is told beside how many it
    was given. A record a wall held back is never counted, so the count says nothing of what is on the far side.
    A question across every zone reads one walled zone, the one its best record is in."""
    group, chosen, back, matched = set(held), [], False, 0
    for r in records:
        zones = {z for z in r["zones"] if z}
        if not r.get("public") and not zones:
            continue                            # no zone, no permit: only a published page is read with none
        if not admits(ctx, group, zones, lib_):
            back = True
            continue
        matched += 1
        if len(chosen) < most:
            chosen.append(r)
            group |= zones
    return chosen, back, matched


# ---------------------------------------------------------------- the actions (#316)


MOST_ACTIONS = 10           # items the Ask window lists of an actions reply (#329)
MOST_SAID = 5               # items a reply read aloud says, as the rules for the ear keep it
MOST_LATE = 3               # overdue lines listed before a period's own items (#329)
NOBODY = {"", "nobody", "no one", "noone", "none", "nothing", "-", "—", "n/a", "no"}
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December")
_RESUME = re.compile(r"^#{1,6}\s+Resume here\b", re.I)
_ROW = re.compile(r"^\|\s*([^|]*?)\s*\|\s*(.*?)\s*\|\s*$")
_ISO = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")
_SPOKEN = re.compile(r"\b(\d{1,2})\s+([A-Za-z]{3,9})\.?\s+(\d{4})\b")
_LINK = re.compile(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]")
_TODO: Dict[Path, object] = {}


def todo_lib(ws: Path):
    """The todo skill's todo.py, whose reading of a Todo.md is the only one:
    the digest's and next_up.py's. The workspace's own copy first, then the
    one an installed extra sits beside, then a Garrick clone's template/."""
    ws = Path(ws)
    if ws not in _TODO:
        found = None
        for src in (ws / "System" / "skills" / "todo" / "todo.py", HERE.parent / "skills" / "todo" / "todo.py",
                    HERE.parent.parent / "template" / "System" / "skills" / "todo" / "todo.py"):
            if not src.is_file():
                continue
            try:
                spec = importlib.util.spec_from_file_location("garrick_ask_todo", str(src))
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
            except Exception:
                continue
            if all(callable(getattr(mod, f, None)) for f in ("read", "classify", "plain", "link_of")):
                found = mod
                break
        _TODO[ws] = found
    return _TODO[ws]


def _day(text: str):
    """The first date in a cell, ISO or spoken ("14 November 2026"), or None."""
    import datetime as _dt
    m = _ISO.search(text or "")
    try:
        if m:
            return _dt.date.fromisoformat(m.group(1))
    except ValueError:
        pass
    for day, month, year in _SPOKEN.findall(text or ""):
        n = next((i + 1 for i, name in enumerate(MONTHS) if name[:3].lower() == month[:3].lower()), None)
        try:
            if n:
                return _dt.date(int(year), n, int(day))
        except ValueError:
            continue
    return None


def resume_rows(note: Path) -> Dict[str, str]:
    """A note's Resume here table, by row name, each as written and "" where
    it is still the template's `<placeholder>`. Nothing else of the note."""
    try:
        lines = note.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return {}
    out: Dict[str, str] = {}
    start = next((i for i, l in enumerate(lines) if _RESUME.match(l)), None)
    if start is None:
        return out
    for line in lines[start + 1:]:
        if line.startswith("#") or line.strip() == "---":
            break
        m = _ROW.match(line)
        if m and m.group(1) and not set(m.group(1)) <= set("-: "):
            value = m.group(2).replace("\\|", "|").strip()
            out[m.group(1)] = "" if re.fullmatch(r"<[^>]*>", value) else value
    return out


def said_day(day, today) -> str:
    """A date for the ear: today, tomorrow, 14 November, 14 November 2027."""
    n = (day - today).days
    if n == 0:
        return "today"
    if n == 1:
        return "tomorrow"
    if n == -1:
        return "yesterday"
    return "%d %s%s" % (day.day, MONTHS[day.month - 1], "" if day.year == today.year else " %d" % day.year)


def _place_of(line: str, folder: Path, owners) -> Optional[Tuple[str, Optional[str]]]:
    """The project and thread of its zone that a Todo line belongs to, or None when its link leads to none, or to two (work.py's
    `Owners`, the one answer, #1082). A line of a project in System/ is of no project here."""
    note = owners.of_line(line)
    return owners.places[note] if note is not None and folder in note.parents else None


def _named(text: str, forms: List[Tuple[str, bool, Entry]]) -> Set[str]:
    """Every party a line's own words name: a party, its tag, a person, an alias."""
    out: Set[str] = set()
    for form, capital, e in forms:
        if e.kind not in ("party", "person"):
            continue
        for m in re.finditer(_pattern(form), text, re.I):
            if capital and not text[m.start()].isupper():
                continue
            out |= set(e.parties)
            break
    return out


ACTION_KINDS = ("todos", "next_actions", "both")
_NEXT_ASKED = re.compile(r"(?i)\bnext[- ](?:actions?|steps?|moves?)\b")
_TODO_ASKED = re.compile(r"(?i)\bto-?dos?\b|\b(?:owe|owed|overdue|due)\b")


def kinds_asked(request: str) -> str:
    """What a question about actions asks for (#1082): to-dos, unless it names next actions; both when it names both."""
    if not _NEXT_ASKED.search(request or ""):
        return "todos"
    return "both" if _TODO_ASKED.search(request) else "next_actions"


def next_steps(ws: Path, zone: str):
    """A reader of one zone's next steps (#1082): (a note, its Next action row) gives next_step.py's step, and `line_note(line)` the
    note a line of the zone's list belongs to. (None, None) with tools older than the mark: the row is then the step, as before."""
    todo = todo_lib(ws)
    folder = Path(ws) / "Zones" / zone
    try:
        steps, owners = todo.steps_tool(), todo.thread_index(folder)
        lines = todo.read(folder) if (folder / "Todo.md").is_file() else []
        by_note: Dict[Path, List[str]] = {}
        for i, line in enumerate(lines):
            if steps.is_open(line) and steps.tagged(line) and not steps.waiting(lines, i):
                by_note.setdefault(owners.of_line(line), []).append(line)
    except (AttributeError, SystemExit, OSError, ValueError):
        return None, None
    look = owners.of_line
    return (lambda note, row: steps.step(row, by_note.get(owners.of_file(Path(note).relative_to(folder).as_posix()), []))), look


def actions(ws: Path, sc: Scope, names: Dict[str, Dict[str, dict]], ctx: dict, lib_, today, kinds: str = "todos") -> List[dict]:
    """What the user owes, or waits on, inside an actions scope (#316), in
    the digest's order: the open Todo lines, read through todo.py's own
    reading, and each live thread's Next action, Waiting on and Deadline
    rows. Garrick says these itself and no session is told them, so the list
    may hold both sides of a wall, each item labelled with its zone.

    Owed, in this order: lines overdue, the most late first; lines due in
    the period (today to `until`, every later line when there is no
    period), by date; chases that have come due, or come due in the period;
    Next actions whose Deadline falls in the period, by date. With no period,
    then the lines with no date, and the Next actions with no deadline.
    Waited on (`waiting`): chases that have come due, the waiting lines by
    chase date, then each thread's Waiting on row.

    `kinds` (#1082) says which: "todos", the lines of the list alone; "next_actions", one step for each live thread, the marked line or
    else its plain row, and none where no step is chosen; "both". A marked line that the list holds here already is not said again as a
    step: its item says `next` instead. What is waited on is the lines and the rows together, unless one kind of them is asked for.

    Each item: {"zone", "project", "thread", "text", "date", "kind", "note",
    "parties"}, `note` the thread's note, the project's hub or the zone's
    Todo.md, from the workspace. Meeting pages are never read."""
    import datetime as _dt
    ws = Path(ws)
    todo = todo_lib(ws)
    until = _dt.date.fromisoformat(sc.until) if sc.until else None
    forms = entries(ws, names, ctx, lib_)
    zones = [sc.zone] if sc.zone else list(names)
    first: List[Tuple[tuple, dict]] = []

    def inside(zone: str, project: Optional[str], thread: Optional[str], parties: Set[str]) -> bool:
        if sc.zone and zone != sc.zone:
            return False
        if sc.project is not None:
            return project == sc.project and (sc.thread is None or thread == sc.thread)
        return not sc.parties or bool(parties & sc.parties)

    def note_of(zone: str, project: Optional[str], thread: Optional[str]) -> str:
        if project is None:
            return "Zones/%s/Todo.md" % zone
        if thread is None:
            return "Zones/%s/%s/%s.md" % (zone, project, project)
        return "Zones/%s/%s/Threads/%s/%s.md" % (zone, project, thread, thread)

    def item(rank, zone, project, thread, text, date, kind, parties):
        first.append((rank, {"zone": zone, "project": project, "thread": thread, "text": text,
                             "date": date.isoformat() if date else "", "kind": kind,
                             "note": note_of(zone, project, thread), "parties": sorted(parties)}))

    in_period = (lambda d: until is None or d <= until)
    for zone in zones if kinds != "next_actions" else ():
        folder = ws / "Zones" / zone
        if todo is None or not (folder / "Todo.md").is_file():
            continue
        try:
            found = todo.classify(todo.read(folder), today)
            owners = todo.thread_index(folder)
        except (OSError, ValueError):
            continue

        def place(line):
            link = todo.link_of(line)
            where = _place_of(line, folder, owners)
            project, thread = where if where else (None, None)
            parties = set(_named(line, forms))
            if project is not None:
                parties |= set(place_parties(ws, zone, project, thread, lib_))
            words = todo.plain(line)
            if link and ": " in words:
                words = words.split(": ", 1)[1]
            return project, thread, parties, words

        def add(rank, line, date, kind):
            project, thread, parties, words = place(line)
            if inside(zone, project, thread, parties):
                item(rank, zone, project, thread, words, date, kind, parties)
                first[-1][1]["line"] = line          # the line as it stands, for a reader that gives words to tick it by (#1035)

        def iso(when):
            try:
                return _dt.date.fromisoformat(when) if when else None
            except ValueError:          # a day no calendar has, as 2026-04-31: no date
                return None

        def on(line, rx):
            m = getattr(todo, rx).search(line)
            return iso(m.group(1)) if m else None
        if sc.waiting:
            for line in found["chase"]:
                d = on(line, "CHASE_ON")
                add((0, d.isoformat() if d else ""), line, d, "chase")
            for when, line in found.get("waiting", []):
                d = iso(when)
                add((1, d.isoformat() if d else "9999"), line, d, "waiting")
            continue
        for late, line in found["overdue"]:
            add((0, -late), line, on(line, "DUE"), "overdue")
        for line in found["due"]:
            add((1, today.isoformat()), line, today, "due")
        for when, line in found.get("later", []):
            d = iso(when)
            if d is not None and in_period(d):
                add((1, when), line, d, "due")
        for line in found["chase"]:
            d = on(line, "CHASE_ON")
            add((2, d.isoformat() if d else ""), line, d, "chase")
        for when, line in found.get("waiting", []):
            d = iso(when)
            if d is not None and until is not None and d <= until:
                add((2, when), line, d, "chase")
        if until is None:
            for line in found.get("open", []):
                add((4, ""), line, None, "open")

    # Each live thread's own rows: a project with no thread is its own one.
    listed = {(i["zone"], (i.get("line") or "").rstrip()): i for _, i in first}
    for zone in zones if kinds != "todos" or not sc.waiting else ():
        step_of, _ = (None, None) if sc.waiting else next_steps(ws, zone)
        for project, r in names.get(zone, {}).items():
            if r["status"] != "active":
                continue
            threads = [t for t, st in r["threads"].items() if st == "active"] or ([None] if not r["threads"] else [])
            for thread in threads:
                parties = set(place_parties(ws, zone, project, thread, lib_))
                if not inside(zone, project, thread, parties):
                    continue
                rows = resume_rows(ws / note_of(zone, project, thread))
                if sc.waiting:
                    who = _LINK.sub(r"\1", rows.get("Waiting on", "")).strip().rstrip(".")
                    if who.casefold() not in NOBODY and not re.match(r"(?i)^(nobody|no one|none)\b", who):
                        item((3, ""), zone, project, thread, who, None, "waits", parties)
                    continue
                step, chosen = _LINK.sub(r"\1", rows.get("Next action", "")).strip(), {}
                deadline = _day(rows.get("Deadline", ""))
                if step_of is not None:
                    chosen = step_of(ws / note_of(zone, project, thread), rows.get("Next action", ""))
                    step = "" if chosen["kind"] == "none" else _LINK.sub(r"\1", chosen["said"]).strip()
                if not step:
                    continue
                line = chosen.get("line") or ""
                if line:
                    same = listed.get((zone, line))
                    if same is not None:
                        same.update(next=True, start=chosen["start"])
                        continue
                if kinds == "todos":
                    continue
                if line:
                    due = todo.DUE.search(line)
                    deadline = (_day(due.group(1)) if due else None) or deadline
                if deadline is not None and in_period(deadline):
                    item((3, deadline.isoformat()), zone, project, thread, step, deadline, "next", parties)
                elif deadline is None and until is None:
                    item((5, ""), zone, project, thread, step, None, "next", parties)
                else:
                    continue
                if line:
                    first[-1][1].update(line=line, next=True, start=chosen["start"])
    first.sort(key=lambda t: (t[0], t[1]["zone"], t[1]["note"], t[1]["text"]))
    return [i for _, i in first]


def is_late(it: dict, today=None) -> bool:
    """Is an item of an actions list overdue: an overdue Todo line, or a live
    thread's Next action whose Deadline has passed (#329)."""
    import datetime as _dt
    if it["kind"] == "overdue":
        return True
    day = today or _dt.date.today()
    return it["kind"] == "next" and bool(it.get("date")) and it["date"] < day.isoformat()


def listing(found: List[dict], period: bool, most: int = MOST_ACTIONS, today=None) -> Tuple[List[dict], List[dict]]:
    """An actions list as the window shows it (#329): (listed, rest), both
    from the one reading, `most` listed in every case. With a period
    (`until`: tomorrow, this week), at most MOST_LATE overdue items
    (is_late: a Next action past its Deadline counts with the overdue Todo
    lines), the longest overdue first, then the period's own items, in the
    reading's order, up to `most` in all: the period asked about comes
    before the overdue items past MOST_LATE. The rest is what is left, the
    period's items first, then the overdue ones. With no period, the first
    `most`. A reply read aloud says the first MOST_SAID of the listed, in
    the same order, and counts the rest of both."""
    if not period:
        return found[:most], found[most:]
    late = sorted((i for i in found if is_late(i, today)), key=lambda i: i.get("date") or "")   # stable: ties keep order
    due = [i for i in found if not is_late(i, today)]
    first = late[:min(MOST_LATE, most)]
    room = most - len(first)
    return first + due[:room], due[room:] + late[len(first):]


def more_said(rest: List[dict], today=None) -> str:
    """The count of what a list leaves out: "And 3 more overdue." when every
    item left is overdue (is_late), else "And 3 more."; "" for none."""
    if not rest:
        return ""
    late = all(is_late(i, today) for i in rest)
    return "And %d more%s." % (len(rest), " overdue" if late else "")


def action_said(it: dict, names: Dict[str, Dict[str, dict]], today) -> str:
    """One item of an actions list, for the ear: when, what, and where, with
    its zone: "3 days late: Send the revised terms (Pricing, in Work)."; a Next
    action past its Deadline says how late, "5 days late, Next: ..." (#339)."""
    import datetime as _dt
    d = _dt.date.fromisoformat(it["date"]) if it["date"] else None
    kind = it["kind"]
    if kind == "overdue" and d is not None:
        n = (today - d).days
        when = "%d day%s late" % (n, "" if n == 1 else "s")
    elif kind == "due" and d is not None:
        when = "Due " + said_day(d, today) if (d - today).days in (0, 1) else "Due on " + said_day(d, today)
    elif kind == "chase":
        when = "Chase" + ("" if d is None else " " + said_day(d, today) if (d - today).days in (-1, 0, 1)
                          else " since " + said_day(d, today) if d < today else " on " + said_day(d, today))
    elif kind == "waiting":
        when = "Waiting" + ("" if d is None else ", chase on " + said_day(d, today))
    elif kind == "waits":
        when = "Waiting on"
    elif kind == "next" and d is not None and d < today:
        n = (today - d).days
        when = "%d day%s late, Next" % (n, "" if n == 1 else "s")
    elif kind == "next":
        when = "Next" + ("" if d is None else ", deadline " + ("" if (d - today).days in (-1, 0, 1) else "on ")
                         + said_day(d, today))
    else:
        when = "Open"
    where = it["thread"] or it["project"]
    place = "%s, in %s" % (where, it["zone"]) if where else "in %s" % it["zone"]
    text = it["text"].rstrip(" .")
    return "%s: %s (%s)." % (when, text, place)


def user_name(ws: Path) -> str:
    """The user's own name, as System/context.md's *Me* section opens: "Jo
    Example. Independent advisor." gives "Jo Example". Two to four words
    with capitals, before the first full stop or comma; "" otherwise. The
    answer session is told it, so a record that names the user is "you"."""
    try:
        text = (Path(ws) / "System" / "context.md").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    m = re.search(r"(?m)^##\s+Me\s*$\n+\s*(\S[^\n]*)", text)
    if not m:
        return ""
    name = re.match(r"([A-Z][\w'’-]+(?:\s+[A-Z][\w'’-]+){1,3})\s*[.,]", m.group(1).replace("**", ""))
    return name.group(1) if name else ""

