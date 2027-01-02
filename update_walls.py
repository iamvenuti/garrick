"""The update's walls step (#485): what a workspace whose Zones table has no Walled column is shown, the yes, the tables it writes then, and the
three clean-up lists after it.

update.py, beside it, loads it with update_part() and hands itself over as `core`: `core.name` is that file's `name` at the time of the call.
It is in the download only, never in a workspace.
"""

import datetime
import itertools
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse


# --------------------------------------------------------------------------- the walls step (#485)

# From 0.63.0 a zone is walled or open and nothing below a zone is. A workspace that took 0.60.0 to 0.62.0 holds a
# flag on each party and a party and a default on each zone. This is the one step that turns them into a flag on
# each zone. It runs before the update installs anything: it runs the workspace's own check (the 0.62 rule) and this
# Garrick's check (the zone rule, read only against the workspace), prints every flow whose verdict changes, and
# asks. A no, or nobody to answer, stops the update with the workspace as it was. This module keeps no copy of the
# 0.62 rule: the old verdicts are the workspace's own check.py, run as it is.

WALL_TIMEOUT = 1800                 # seconds one check may take on a large workspace
SHOWN = 12                          # findings printed for each kind
WALL_KINDS = (("inside", "Inside one zone: the file and what it points at or names are in one zone"),
              ("name", "Name only: a name, with no link, embed, path or copy"),
              ("other", "Other: neither of the two above"))


def _cells(line):
    """The cells of a table line, outer bars off, an escaped bar kept."""
    inner = line.strip()
    inner = inner[1:] if inner.startswith("|") else inner
    inner = inner[:-1] if inner.endswith("|") and not inner.endswith("\\|") else inner
    return [c.strip() for c in re.split(r"(?<!\\)\|", inner)]


def _row(cells):
    return "|" + "|".join(" %s " % c if c else " " for c in cells) + "|" if cells else ""


def _is_rule(line):
    return bool(line.strip()) and set(line.replace("|", "").strip()) <= set("-: ")


def _table_at(lines, title):
    """(first, last + 1) of the first table under `## <title>`, or None."""
    start = next((i for i, l in enumerate(lines) if l.startswith("## ") and l[3:].strip().lower() == title), None)
    if start is None:
        return None
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    first = next((i for i in range(start + 1, end) if lines[i].lstrip().startswith("|")), None)
    if first is None:
        return None
    last = first
    while last < end and lines[last].lstrip().startswith("|"):
        last += 1
    return first, last


def _plain(cell):
    return cell.replace("*", "").strip().strip("`").strip()


def _table_rows(lines, title):
    """(header names lower case, [cells of each row]) of a table, or (None, [])."""
    span = _table_at(lines, title)
    if span is None:
        return None, []
    first, last = span
    header = [c.lower() for c in _cells(lines[first])]
    rows = [_cells(l) for l in lines[first + 1:last] if not _is_rule(l)]
    return header, rows


def _column(header, *names):
    return next((i for i, h in enumerate(header or []) if any(h.startswith(n) for n in names)), None)


def zone_flags(text):
    """What the 0.62 tables propose for each zone: {zone: (walled, why)}, in the order of the Zones table; None
    when the Zones table already has its Walled column, or there is no Zones table to read. A zone is walled when
    its party is walled, its default for new parties is walled, or a walled party's row sits in it, and open otherwise; a zone whose cells say
    neither is walled (#485)."""
    lines = text.splitlines()
    zh, zrows = _table_rows(lines, "zones")
    if not zrows or zh is None or _column(zh, "walled") is not None:
        return None
    ph, prows = _table_rows(lines, "parties")
    tag_at, walled_at = _column(ph, "tag"), _column(ph, "walled")
    flag, held = {}, {}
    pzone_at = _column(ph, "zone")
    for row in prows:
        if tag_at is not None and len(row) > tag_at:
            tag = _plain(row[tag_at]).lstrip("#").lower()
            flag[tag] = (_plain(row[walled_at]).lower() != "no") if walled_at is not None and len(row) > walled_at else True
            if flag[tag] and pzone_at is not None and len(row) > pzone_at:
                held.setdefault(_plain(row[pzone_at]).casefold(), tag)      # the first walled party whose row sits in a zone
    zone_at, party_at, default_at = _column(zh, "zone"), _column(zh, "party"), _column(zh, "new parties")
    out = {}
    for row in zrows:
        name = _plain(row[zone_at]) if zone_at is not None and len(row) > zone_at else ""
        if not name:
            continue
        party = _plain(row[party_at]).lstrip("#").lower() if party_at is not None and len(row) > party_at else ""
        default = _plain(row[default_at]).lower() if default_at is not None and len(row) > default_at else ""
        if party and flag.get(party, True):
            out[name] = (True, "its party `%s` is walled" % party)
        elif name.casefold() in held:
            out[name] = (True, "it holds a walled party, `%s`" % held[name.casefold()])
        elif default == "open" and (not party or party in flag):
            out[name] = (False, "its party and its default for new parties are open" if party else "its default for new parties is open")
        elif default == "open":
            out[name] = (True, "its party `%s` has no row in the Parties table" % party)
        else:
            out[name] = (True, "its default for new parties is walled" if default == "walled" else "nothing says it is open")
    return out


def has_walls_table(text):
    return any(l.startswith("## ") and l[3:].strip().lower() == "walls" for l in text.splitlines())


def walls_pending(root):
    """The flags the update proposes, {zone: (walled, why)}, while System/context.md has no Walled column on its
    Zones table; None when nothing waits. A 0.59 workspace (a Walls table, no flags) is told to take 0.62 first."""
    try:
        text = (root / "System" / "context.md").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    flags = zone_flags(text)
    if flags is None:
        return None
    lines = text.splitlines()
    ph, _ = _table_rows(lines, "parties")
    if has_walls_table(text) and _column(ph, "walled") is None:
        raise core.UpdateError("This workspace still holds the Walls table of Garrick 0.59, and this Garrick no longer "
                          "reads it. Update to Garrick 0.62.0 first: run the update from that release "
                          "(https://github.com/iamvenuti/garrick/releases/tag/v0.62.0), answer the walls question "
                          "it asks, then run this update again. Nothing was changed.")
    return flags


def rewrite_tables(text, flags):
    """`text` with the Zones table as `| Zone | Holds | Walled |` (other columns kept, Party and New parties gone)
    and the Walled column off the Parties table. A table already in that shape is left as it is."""
    lines = text.splitlines()
    zones = _table_at(lines, "zones")
    if zones is not None:
        first, last = zones
        header = _cells(lines[first])
        low = [h.lower() for h in header]
        keep = [i for i, h in enumerate(low) if not h.startswith(("party", "new parties"))]
        zone_at = _column(low, "zone")
        walled_at = _column(low, "walled")
        holds_at = _column(low, "holds")
        new = [[header[i] for i in keep]]
        if walled_at is None:
            new[0].insert((keep.index(holds_at) + 1) if holds_at in keep else len(keep), "Walled")
        rows = [_cells(l) for l in lines[first + 2:last]]
        for cells in rows:
            cells += [""] * (len(header) - len(cells))
            out = [cells[i] for i in keep]
            if walled_at is None:
                name = _plain(cells[zone_at]) if zone_at is not None else ""
                walled = flags.get(name, flags.get(next((z for z in flags if z.casefold() == name.casefold()), ""), (True, "")))[0]
                out.insert((keep.index(holds_at) + 1) if holds_at in keep else len(keep), "yes" if walled else "no")
            new.append(out)
        block = [_row(new[0]), "|" + "---|" * len(new[0])] + [_row(c) for c in new[1:]]
        lines[first:last] = block
    parties = _table_at(lines, "parties")
    if parties is not None:
        first, last = parties
        header = _cells(lines[first])
        at = _column([h.lower() for h in header], "walled")
        if at is not None:
            block = [_row([c for i, c in enumerate(header) if i != at]), "|" + "---|" * (len(header) - 1)]
            for line in lines[first + 2:last]:
                cells = _cells(line)
                cells += [""] * (len(header) - len(cells))
                block.append(_row([c for i, c in enumerate(cells) if i != at]))
            lines[first:last] = block
    return "\n".join(lines) + ("\n" if text.endswith("\n") else "")


def _intro(lines, title):
    """(first, last + 1) of the lines between `## <title>` and its table, or None."""
    start = next((i for i, l in enumerate(lines) if l.startswith("## ") and l[3:].strip().lower() == title), None)
    if start is None:
        return None
    end = next((i for i in range(start + 1, len(lines)) if lines[i].lstrip().startswith("|") or lines[i].startswith("## ")), len(lines))
    return start + 1, end


def _paragraphs(lines):
    out, cur = [], []
    for l in lines:
        if l.strip():
            cur.append(l)
        elif cur:
            out.append(" ".join(x.strip() for x in cur))
            cur = []
    if cur:
        out.append(" ".join(x.strip() for x in cur))
    return out


def refresh_prose(text):
    """(text, notes): the 0.62 paragraphs about party flags replaced with the new template's, when they are Garrick's
    own words exactly; a paragraph that says the old thing in other words stays, and a note names its section."""
    try:
        new = (core.TEMPLATE / "System" / "context.md").read_text(encoding="utf-8").splitlines()
    except OSError:
        return text, []
    lines, notes = text.splitlines(), []
    for title in ("zones", "parties"):
        span, fresh = _intro(lines, title), _intro(new, title)
        if span is None or fresh is None:
            continue
        old = core.OLD_PROSE[title]
        old = (old,) if isinstance(old, str) else old
        paras = _paragraphs(lines[span[0]:span[1]])
        new_paras = _paragraphs(new[fresh[0]:fresh[1]])
        kept, changed = [], False
        for para in paras:
            if para in old:
                changed = True
                continue
            if re.search(r"may name one party|New parties|walled party's material|Walled says", para):
                notes.append("The %s section of System/context.md still describes the party flags in your own words; edit it by hand." % title.capitalize())
            kept.append(para)
        if changed:
            merged = new_paras + [p for p in kept if p not in new_paras]
            block = [""]
            for para in merged:
                block += [para, ""]
            lines[span[0]:span[1]] = block
    return "\n".join(lines) + ("\n" if text.endswith("\n") else ""), notes


def duplicate_people(text):
    """(the text without them, the rows taken out): a People row that repeats a name already listed above it. The
    first row of a person stays; the Party cell was a wall's and is context now."""
    lines = text.splitlines()
    span = _table_at(lines, "people")
    if span is None:
        return text, []
    first, last = span
    name_at = _column([h.lower() for h in _cells(lines[first])], "name")
    if name_at is None:
        return text, []
    seen, gone, keep = set(), [], []
    for i in range(first, last):
        cells = _cells(lines[i])
        if i >= first + 2 and len(cells) > name_at:
            key = _plain(cells[name_at]).casefold()
            if key in seen:
                gone.append(lines[i])
                continue
            seen.add(key)
        keep.append(lines[i])
    lines[first:last] = keep
    return "\n".join(lines) + ("\n" if text.endswith("\n") else ""), gone


# ---- the two checks and their diff

def run_wall_check(check, root, final=False, timeout=None):
    """The walls findings of one check.py over `root`, each as its --json gives it. Raises UpdateError when it
    does not run: a diff made of half its parts would say nothing was released."""
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    if final:       # the zone flags the tables would hold count as written: what the zone rule refuses after the yes
        env["GARRICK_ZONE_FLAGS_FINAL"] = "1"
    else:
        env.pop("GARRICK_ZONE_FLAGS_FINAL", None)
    try:
        r = subprocess.run([sys.executable, "-B", str(check), "--root", str(root), "--walls-only", "--json"],
                           capture_output=True, text=True, timeout=timeout or WALL_TIMEOUT, env=env, cwd=str(root))
        data = json.loads(r.stdout)
        found = data["findings"]
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError) as exc:
        raise core.UpdateError("The walls check %s could not be run (%s), so the update cannot say what it would change. "
                          "Nothing was changed." % (check, exc.__class__.__name__))
    return [f for f in found if isinstance(f, dict) and f.get("check") == "walls" and f.get("severity") == "error"]


_SUBJECT = (re.compile(r"\[\[([^\]|#]+)"), re.compile(r"\]\(([^)#\s]+)"), re.compile(r"the path (\S+)"),
            re.compile(r"<([^<>\s]+)>"))


def _subject(finding):
    """What a finding is about, apart from how the check words it: its first link, path or tag."""
    message = finding.get("message") or ""
    for pattern in _SUBJECT:
        hit = pattern.search(message)
        if hit:
            return hit.group(1).strip("`").lower()
    return finding.get("fid") or finding.get("token") or message


_WORDING = re.compile(r"repeats wording from (.+?), (?:an? |in project )")
# What the check calls a file of the Meetings wiki in a wording finding (meeting_noun, PageNames.kinds). Longest first.
_NOUNS = ("meeting page", "entity page", "person page", "wiki page", "raw record", "meeting", "reply", "question",
          "decision")
_MORE = re.compile(r"\s+and \d+ more of its files$")


def _kind(finding):
    """What sort of refusal a finding is, from the shape of its message: the library's own kinds (link, name,
    wording, path, copy, ...). One reading for both checks, so a message that is reworded stays the same kind."""
    message = finding.get("message") or ""
    try:
        return core.install.lib().refusal_kind(message)
    except (AttributeError, core.install.InstallError):
        return "wording" if "repeats wording" in message else "link"


def _source(finding, raw=False):
    """The file a finding says its material comes from or points at, or "" when it names none (a name, a missing
    zone). A wording finding names the page it repeats, by its stem, or the file, by its path; a link or path
    finding names its target. Lower-cased, so the two releases' spellings agree."""
    message = finding.get("message") or ""
    kind = _kind(finding)
    if kind == "wording":
        hit = _WORDING.search(message)
        if not hit:
            return ""
        head = _MORE.sub("", hit.group(1).strip())
        if head.startswith(("Zones/", "Wikis/")):
            return head.strip("`") if raw else head.strip("`").lower()
        if not message[hit.end(1):].startswith(", an unfinished "):     # that form names the stem alone
            for noun in _NOUNS:                      # the noun the check puts before a page's stem, never part of it
                if head.startswith(noun + " "):
                    head = head[len(noun) + 1:]
                    break
            else:
                if len(head.split()) != 1:           # not a noun it knows and not one word: unsure, so no source
                    return ""
        return head.strip("`") if raw else head.strip("`").lower()
    if kind in ("link", "path"):
        for pattern in _SUBJECT[:3]:
            hit = pattern.search(message)
            if hit:
                return hit.group(1).strip("`") if raw else hit.group(1).strip("`").lower()
    return ""


def _ident(finding):
    """One finding's identity: its file, its kind and its source file, or its subject when it names no source."""
    path = finding.get("path") or ""
    return (path, _kind(finding), _source(finding) or _subject(finding))


def _keys(finding):
    """The keys a finding is matched on. With a source file: the file, the kind and the source, whatever the words
    of the message or its id. Without one: the file and its id, or the file and what it is about."""
    path = finding.get("path") or ""
    source = _source(finding)
    if source:
        return {(path, _kind(finding), source)}
    return {(path, finding.get("fid") or ""), (path, _subject(finding))} - {(path, "")}


def _once(findings):
    """The findings with each identity kept once: the same finding under two party tags is one."""
    seen, out = set(), []
    for f in findings:
        ident = _ident(f)
        if ident not in seen:
            seen.add(ident)
            out.append(f)
    return out


def diff_findings(old, new):
    """(released, newly refused): the findings only the old check has, and those only the new one has, each kept
    once. A finding is the same in both when its file, its kind and its source file agree; one that names no source
    file, when its file and id agree, or its file and what it is about."""
    seen_new = set().union(*[_keys(f) for f in new]) if new else set()
    seen_old = set().union(*[_keys(f) for f in old]) if old else set()
    released = [f for f in old if not (_keys(f) & seen_new)]
    refused = [f for f in new if not (_keys(f) & seen_old)]
    return _once(released), _once(refused)


def _meeting_stems(root):
    """{stem: [paths]} of every page of the Meetings wiki."""
    base = root / "Wikis" / "Meetings"
    stems = {}
    if base.is_dir():
        for path in base.rglob("*.md"):
            stems.setdefault(path.stem.casefold(), []).append(path)
    return stems


def _party_zones(text):
    """{tag: zone name} from the Parties table."""
    header, rows = _table_rows(text.splitlines(), "parties")
    tag_at, zone_at = _column(header, "tag"), _column(header, "zone")
    out = {}
    if tag_at is None or zone_at is None:
        return out
    for row in rows:
        if len(row) > max(tag_at, zone_at):
            out[_plain(row[tag_at]).lstrip("#").lower()] = _plain(row[zone_at])
    return out


_OBSIDIAN = re.compile(r"obsidian://open\?[^\s)\]]+")   # a `<tag>` may stand in it


def _zone_stems(root):
    """{stem: [paths]} of every note under Zones/."""
    stems = {}
    base = root / "Zones"
    if base.is_dir():
        for path in base.rglob("*.md"):
            stems.setdefault(path.stem.casefold(), []).append(path)
    return stems


def _candidates(root, target, stems, zstems, meeting_only=False):
    """The set of files a link, path, Obsidian address or wiki name stands for, read only. A name is looked for among the Meetings pages and the notes under Zones/, a
    `Project/Note` name by the end of its path."""
    target = target.strip().strip("`").rstrip(",;").strip()
    if target.lower().startswith("obsidian://"):
        query = parse_qs(urlparse(target).query)
        name, vault = (query.get("file") or [""])[0], (query.get("vault") or [""])[0]
        if not name or ".." in Path(name).parts:
            return set()
        bases = [root, root / "Wikis"] + ([root / "Wikis" / vault] if vault and ".." not in vault else [])
        found = {(b / n).resolve() for b in bases for n in (name, name + ".md") if (b / n).is_file()}
        return found
    target = unquote(target)
    if not target or ".." in Path(target).parts:
        return set()
    if target.startswith(("Zones/", "Wikis/")):
        found = {(root / n).resolve() for n in (target, target + ".md") if (root / n).is_file()}
        return found
    stem = Path(target).name.casefold()
    stem = stem[:-3] if stem.endswith(".md") else stem
    found = {p.resolve() for p in stems.get(stem, [])}
    direct = root / "Wikis" / "Meetings" / (target + ".md")
    if direct.is_file():
        found.add(direct.resolve())
    if not meeting_only:
        tail = "/" + (target if target.casefold().endswith(".md") else target + ".md").casefold()
        found |= {p.resolve() for p in zstems.get(stem, [])
                  if "/" not in target or ("/" + p.relative_to(root).as_posix().casefold()).endswith(tail)}
    return found


_LABEL = re.compile(r"<([^<>\s]+)>")


def _party_names(text):
    """{tag: the Party cell, plain text} from the Parties table: what the 0.62 check read when it put a tag in the
    place of a walled party's name in the messages it prints."""
    header, rows = _table_rows(text.splitlines(), "parties")
    tag_at, name_at = _column(header, "tag"), _column(header, "party")
    out = {}
    if tag_at is None or name_at is None:
        return out
    for row in rows:
        if len(row) > max(tag_at, name_at):
            out[_plain(row[tag_at]).lstrip("#").lower()] = _plain(row[name_at])
    return out


def _unmasked(target, names):
    """The spellings a target may have had before 0.62 put `<tag>` in the place of a party's name: for each label the
    name as written, in lower case, and as a hyphenated slug, every combination. [] when a label names no party, or
    there are more than four labels. The target itself when it holds none."""
    labels = _LABEL.findall(target)
    if not labels:
        return [target]
    if len(labels) > 4 or any(t.lower() not in names or not names[t.lower()] for t in labels):
        return []
    forms = []
    for t in labels:
        name = names[t.lower()]
        forms.append(sorted({name, name.lower(), name.replace(" ", "-"), name.lower().replace(" ", "-")}))
    out = set()
    for combo in itertools.product(*forms):
        text, it = target, iter(combo)
        out.add(_LABEL.sub(lambda m: next(it), text))
    return sorted(out)


def _resolve(root, target, stems, zstems, meeting_only=False, names=None):
    """The one file a link, path, Obsidian address or wiki name stands for, read only; None when it stands for no
    file, or for more than one across every spelling it may have had before a party's name was masked as a tag, or
    for a file outside the workspace."""
    found = set()
    for form in _unmasked(target, names or {}):
        found |= _candidates(root, form, stems, zstems, meeting_only)
    top = Path(root).resolve()
    same = {}
    for p in found:                  # one file by its inode: a case-blind volume answers to every spelling
        try:
            if top in p.parents:
                st = p.stat()
                same.setdefault((st.st_dev, st.st_ino), p)
        except OSError:
            continue
    return next(iter(same.values())) if len(same) == 1 else None


def _target_zone(root, lib, finding, stems, parties, zones, zstems=None, names=None):
    """The zone of what a finding points at or names: the one zone of the files its links, paths and Obsidian
    addresses resolve to, and of the page or file a wording finding repeats. Every target must resolve to exactly
    one file, else None: an unresolved or ambiguous target is never placed. With no target at all, the zone of the
    party it names, when it names one."""
    message = finding.get("message") or ""
    zstems = _zone_stems(root) if zstems is None else zstems
    targets = []
    for pattern in _SUBJECT[:3]:
        targets += [(t, False) for t in pattern.findall(message)]
    targets += [(t, False) for t in _OBSIDIAN.findall(message) if t not in {x for x, _ in targets}]
    if _kind(finding) == "wording":
        source = _source(finding, raw=True)
        if source:
            targets.append((source, not source.startswith(("Zones/", "Wikis/"))))
    if targets:
        zones_found = set()
        for target, meeting in targets:
            hit = _resolve(root, target, stems, zstems, meeting_only=meeting, names=names)
            if hit is None:
                return None
            zones_found.add(lib.zone_of(root, hit))
        return zones_found.pop() if len(zones_found) == 1 else None
    tags = set(re.findall(r"<([^<>\s]+)>", message)) | set(re.findall(r"; (\S+) is walled", message))
    known = {parties[t.lower()] for t in tags if t.lower() in parties}
    if len(known) == 1:
        zone = known.pop()
        return next((z for z in zones if z.casefold() == zone.casefold()), zone)
    return None


def near_wording(root, tools, findings):
    """{(path, source)} of the released wording findings whose run of words the zone rule's own search also finds
    in a file of the finding's own zone, so what the file repeats stays inside one zone however the old message
    worded it. Asked of the release's check, which reads the workspace and writes nothing. None when it cannot be
    run: a finding it cannot place is printed as other, never as inside one zone, and the study says why."""
    pairs = sorted({(f.get("path") or "", _source(f)) for f in findings if _kind(f) == "wording" and _source(f)})
    if not pairs:
        return set()
    program = ("import sys, json; from pathlib import Path; sys.path.insert(0, sys.argv[1]); import check; "
               "pairs = json.load(sys.stdin); got = check.near_wording(Path(sys.argv[2]), pairs); "
               "print(json.dumps([p for p, g in zip(pairs, got) if g]))")
    try:
        with tempfile.TemporaryDirectory() as neutral:      # not the workspace: nothing there may shadow a module
            r = subprocess.run([sys.executable, "-B", "-c", program, str(tools), str(root)], input=json.dumps(pairs),
                               capture_output=True, text=True, timeout=WALL_TIMEOUT, cwd=neutral,
                               env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
        if r.returncode != 0:
            return None
        return {tuple(x) for x in json.loads(r.stdout)}
    except (OSError, subprocess.SubprocessError, ValueError, TypeError):
        return None


def classify(root, lib, finding, stems, parties, zones, near=frozenset(), zstems=None, names=None):
    """"inside", "name" or "other" for a finding the zone rule releases."""
    src = lib.zone_of(root, finding.get("path") or "")
    target = _target_zone(root, lib, finding, stems, parties, zones, zstems, names)
    if src is not None and target == src:
        return "inside"
    if src is not None and _kind(finding) == "wording" and (finding.get("path") or "", _source(finding)) in near:
        return "inside"
    if re.match(r"\s*names\b", finding.get("message") or "") or "one of its people" in (finding.get("message") or ""):
        return "name"
    return "other"


def mixed_pages(root, lib, flags):
    """The Meetings entity and people pages whose sources sit in two walled zones, as [(path, [zones])]."""
    base = root / "Wikis" / "Meetings"
    stems = _meeting_stems(root)
    out = []
    walled = {z.casefold() for z, (w, _) in flags.items() if w}
    for kind in ("entities", "people"):
        for page in sorted((base / "wiki" / kind).glob("*.md")) if (base / "wiki" / kind).is_dir() else []:
            zones = page_source_zones(root, lib, page, stems)
            hit = sorted({z for z in zones if z is not None and (z == lib.UNZONED or z.casefold() in walled)})
            if len(hit) > 1:
                out.append((page.relative_to(root).as_posix(), hit))
    return out


def page_source_zones(root, lib, page, stems):
    try:
        text = page.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return set()
    zones = set()
    for target in re.findall(r"\[\[([^\]|#]+)", text) + re.findall(r"\]\(([^)#\s]+)", text):
        stem = Path(target.strip()).name.casefold()
        stem = stem[:-3] if stem.endswith(".md") else stem
        paths = stems.get(stem, [])
        if len(paths) == 1 and paths[0] != page and "sources" in paths[0].parts:
            zones.add(lib.zone_of(root, paths[0]))
    return zones


def walls_study(root, flags, old_check=None, new_check=None):
    """Everything the yes would change, read only: the proposed flags, the two checks' findings and their diff,
    the mixed Meetings pages, and the text that says so."""
    lib = core.install.lib()
    old_check = old_check or root / "System" / "tools" / "check.py"
    new_check = new_check or core.TEMPLATE / "System" / "tools" / "check.py"
    old = run_wall_check(old_check, root)
    new = run_wall_check(new_check, root, final=True)
    released, refused = diff_findings(old, new)
    text = (root / "System" / "context.md").read_text(encoding="utf-8", errors="replace")
    stems, parties, zones = _meeting_stems(root), _party_zones(text), list(flags)
    zstems, names = _zone_stems(root), _party_names(text)
    kinds = {k: [] for k, _ in WALL_KINDS}
    near = near_wording(root, Path(new_check).parent, released)
    for f in released:
        kinds[classify(root, lib, f, stems, parties, zones, near or frozenset(), zstems, names)].append(f)
    mixed = mixed_pages(root, lib, flags)
    study = {"flags": {z: w for z, (w, _) in flags.items()}, "released": {k: len(v) for k, v in kinds.items()},
             "newly_refused": len(refused), "mixed_pages": [p for p, _ in mixed], "old": len(old), "new": len(new),
             "wording_unplaced": near is None}
    return study, say_study(flags, kinds, refused, mixed, near is None)


def say_finding(f):
    return "  %s: %s" % (f.get("path"), (f.get("message") or "").strip())


def say_study(flags, kinds, refused, mixed, wording_unplaced=False):
    out = ["Garrick 0.63 walls each zone, not each party. Each zone is either walled or open: what is in a walled zone "
           "stays in that zone; what is in an open zone may go anywhere.", "",
           "The flag each zone would get, from its party and its default for new parties:"]
    out += ["  %-14s %-7s because %s" % (z, "walled" if w else "open", why) for z, (w, why) in flags.items()]
    if refused:
        out += ["", "NEWLY REFUSED: %d thing%s the zone rule refuses and the rule in force passes. Read these first; "
                    "the release is meant to refuse nothing new." % (len(refused), "" if len(refused) == 1 else "s")]
        out += [say_finding(f) for f in refused[:50]]
        if len(refused) > 50:
            out.append("  ... and %d more." % (len(refused) - 50))
    total = sum(len(v) for v in kinds.values())
    out += ["", "%d refusal%s of the rule in force %s released by the zone rule:" % (
        total, "" if total == 1 else "s", "is" if total == 1 else "are")]
    if wording_unplaced:
        out += ["", "The check that says whether copied wording is also held inside the file's own zone could not be run, "
                    "so wording refusals sit under Other; they may belong under Inside one zone."]
    for key, title in WALL_KINDS:
        found = kinds[key]
        out.append("")
        out.append("%s (%d)" % (title, len(found)))
        out += [say_finding(f) for f in found[:SHOWN]]
        if len(found) > SHOWN:
            out.append("  ... and %d more." % (len(found) - SHOWN))
    out += ["", "Meetings entity and people pages whose sources sit in two walled zones (%d):" % len(mixed)]
    out += ["  %s: %s" % (p, ", ".join(z)) for p, z in mixed] or ["  none"]
    return "\n".join(out)


# --------------------------------------------------------------------------- the files of a zone that are in no project

# The wall check reads the files of a zone that are in no project (check.own_files), and a list may hold
# lines that it refuses. An update says so first, before it writes or commits anything. The list
# is made by this Garrick's check, run from the download, less what the workspace's own check says already.

ZONE_READER = re.compile(r"(?m)^def own_files\(")     # the function that gives the set; a check without it does not read them
APP_TIMEOUT = 600                   # seconds the two checks may take together where the app waits: its own limit is 900
ZONE_SHOWN = 12                     # places named where the whole list is a command away
ZONE_PROGRAM = (
    "import sys, json; from pathlib import Path; sys.path.insert(0, sys.argv[1]); import check; root = Path(sys.argv[2]); "
    "found = [f for f in check.run_checks(root, walls_only=True) if f.check == 'walls' and f.severity == check.ERROR]; "
    "print(json.dumps([dict(path=f.path, message=f.message, lines=f.lines, source=f.source, files=f.files, runs=f.runs, "
    "zone_file=f.zone_file, rule=check.finding_rule(f), id=check.finding_id(f), may=check.allowable(f), "
    "bound=check.allow_bound(f, check.disk_blob(root / f.path) or '')) for f in found]))")
WHOLE_LIST = "python3 System/tools/release.py update"


def reads_zone_files(check):
    """Does this check.py read the files of a zone that are in no project? Asked of the program, not of its version: a
    workspace's copy may be newer or older than its stamp says."""
    return bool(ZONE_READER.search(core.read_text(check) or ""))


def zone_file_findings(root, as_json):
    """What this Garrick's check refuses and the workspace's check does not, notes of projects included, each as
    ZONE_PROGRAM gives it. Empty when the workspace's check reads those files already. Raises UpdateError when either
    check did not finish: an empty list would say that there is nothing."""
    old, new = root / "System" / "tools" / "check.py", core.TEMPLATE / "System" / "tools"
    if not old.is_file() or reads_zone_files(old) or not reads_zone_files(new / "check.py"):
        return []
    until = time.monotonic() + (APP_TIMEOUT if as_json else 2 * WALL_TIMEOUT)
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    env.pop("GARRICK_ZONE_FLAGS_FINAL", None)
    if walls_pending(root) is not None:
        env["GARRICK_ZONE_FLAGS_FINAL"] = "1"
    try:
        r = subprocess.run([sys.executable, "-B", "-c", ZONE_PROGRAM, str(new), str(root)], capture_output=True, text=True,
                           timeout=min(WALL_TIMEOUT, until - time.monotonic()), cwd=str(root), env=env)
        found = json.loads(r.stdout)
        stopped = any(not f["path"] for f in found)
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError) as exc:
        raise core.UpdateError(NOT_FINISHED % exc.__class__.__name__)
    if stopped:             # a finding with no file says that a check stopped, and what it did not read is not in the list
        raise core.UpdateError(NOT_FINISHED % "a part of it stopped")
    if not found:
        return []
    known = run_wall_check(old, root, timeout=max(1, until - time.monotonic()))
    if any(not f.get("path") and "stopped" in (f.get("message") or "") for f in known):
        raise core.UpdateError(NOT_FINISHED % "the workspace's own stopped")
    said, crossed = {(f.get("path"), f.get("message")) for f in known}, {crossing(f.get("path"), f.get("message")) for f in known}
    return [f for f in found if (f["path"], f["message"]) not in said and crossing(f["path"], f["message"]) not in crossed]


NOT_FINISHED = ("The wall check of the new Garrick did not finish over the workspace (%s), so the update cannot say what it "
                "would refuse. Nothing was installed and nothing was written.")
_WORDS_OF = re.compile(r"repeats wording from (.+?)(?: and \d+ more of its files)?, (?:in project (.+?) of |an? )")
_POINTS_AT = re.compile(r"(?:links|writes the path) (.+), an? .+? (?:of|that) ")


def crossing(path, message):
    """What a finding says crosses, apart from how the check words it: the file, the kind, and the project, page, link or
    path that is used. The whole message where that cannot be told."""
    message = message or ""
    kind = core.install.lib().refusal_kind(message)
    words = _WORDS_OF.match(message)
    points = _POINTS_AT.match(message)
    return (path, kind, (words.group(2) or words.group(1)) if words else points.group(1).strip("`") if points else message)


ZONE_WORDS = {"wording": "repeats words of %s", "link": "links to %s", "path": "writes the path of %s"}


def say_zone_file(f):
    """A place of the list: the file, its lines and whose material it is. Never the words."""
    lines = [str(n) for n in f["lines"]]
    where = "" if not lines else ", line %s" % lines[0] if len(lines) == 1 else ", lines %s and %s" % (", ".join(lines[:-1]), lines[-1])
    source = f["files"][0] if f["files"] else f["source"]
    what = ZONE_WORDS.get(f["rule"], "") % source if source and f["rule"] in ZONE_WORDS else f["message"]
    more = len(f["files"]) - 1
    return "  %s%s: %s%s%s" % (f["path"], where, what, " and %d more of its files" % more if more > 0 else "",
                               "" if f["may"] else " (only a correction settles this one)")


def zone_files_step(root, apply_changes, as_json=False, only=False):
    """What the wall check of this Garrick refuses in or about the files of a zone that are in no project, less what the
    workspace's check says already, before the update installs, writes or commits anything. Returns (go, text, data, found):
    with nothing to say, (True, "", None, []). The yes is asked at a terminal and nowhere else, as `check.py allow` is: no
    flag stands for it, `--yes` included."""
    found = zone_file_findings(root, as_json)
    if not found:
        return True, "", None, []
    n = len(found)
    shown = [say_zone_file(f) for f in found]
    data = {"waits": n, "found": [{k: f[k] for k in ("path", "lines", "rule", "source")} for f in found],
            "lines": [x.strip() for x in shown[:ZONE_SHOWN]], "list": WHOLE_LIST}
    head = ("The wall check of the new Garrick reads the files at the top of a zone, in its archive, and in its folders whose name "
            "starts with a dot or an underscore. In them, in what uses them, or in the notes of a project, it refuses %d place%s:" % (n, "" if n == 1 else "s"))
    if as_json and n > ZONE_SHOWN:
        shown = shown[:ZONE_SHOWN] + ["  ... and %d more. The whole list: %s" % (n - ZONE_SHOWN, WHOLE_LIST)]
    said = "\n".join([head] + shown)
    how = ("Nothing was installed and nothing was written. Your assistant can correct the lines with you; then update again. "
           "To keep them as they are, only you can say yes: run %s --apply in a terminal, and answer yes." % WHOLE_LIST)
    if not apply_changes:
        return False, said + "\n\n" + how, data, found
    if only:
        return False, said + "\n\n" + how + " While they stand, --only installs nothing either.", data, found
    if as_json or not (sys.stdin.isatty() and sys.stdout.isatty()):
        return False, said + "\n\n" + how, data, found
    if core.open_in(root):          # the yes could not be recorded there
        return False, said + "\n\nNothing was installed and nothing was written: %s is open in your workspace and must be finished first. Then update again." % core.open_in(root), data, found
    print(said)
    answer = input("\nInstall this Garrick and let these places through as they are? The check goes on naming those in a zone's own "
                   "files as allowed, and refuses anything added to them. [y/N] ").strip().lower()
    if answer not in ("y", "yes"):
        return False, how, data, found
    data["allowed"] = sum(1 for f in found if f["may"])
    return True, "", data, found


def allow_zone_files(root, found):
    """The yes: each place of the list that may be allowed, in the workspace's ledger, in one commit. Before the update writes its first file,
    so the commits it makes in the zones pass. Raises UpdateError when they could not be committed: an allowance counts only then, and the ledger is as it was."""
    lib = core.install.lib()
    new = [{"path": f["path"], "id": f["id"], "blob": f["bound"], "rule": f["rule"], "date": datetime.date.today().isoformat(),
            "by": "terminal"} for f in found if f["may"] and f["bound"]]
    if not new:
        return
    renewed = {(e["path"], e["id"]) for e in new}
    name, ledger = "/".join(lib.ALLOW_LEDGER), root.joinpath(*lib.ALLOW_LEDGER)
    before = core.read(ledger) if ledger.is_file() else None
    lib.allow_write(root, [e for e in lib.allow_committed(root) if (e["path"], e["id"]) not in renewed] + new)
    why = lib.allow_commit(root, "Walls: %d place%s allowed before the update" % (len(new), "" if len(new) == 1 else "s"))
    if why:
        core.git(root, "reset", "-q", "--", name, check=False)
        ledger.unlink() if before is None else ledger.write_bytes(before)
        raise core.UpdateError("The places you let through could not be recorded (%s). Nothing was installed." % why.strip().splitlines()[-1])


# ---- the clean-up lists

def stale_allowances(root):
    """The ledger entries that no longer hold a finding, as [entry]: the file is gone or has changed since, or the
    zone rule's check, run with the ledger left out, has no finding of that id for it. Empty when that check cannot
    be run: an entry that cannot be shown stale stays."""
    path = root / "System" / "walls-allowed.json"
    try:
        entries = [e for e in json.loads(path.read_text(encoding="utf-8")).get("allowed", []) if isinstance(e, dict)]
    except (OSError, ValueError, AttributeError):
        return []
    if not entries:
        return []
    program = ("import sys, json; from pathlib import Path; sys.path.insert(0, sys.argv[1]); import check; "
               "root = Path(sys.argv[2]); found = check.run_checks(root, walls_only=True, use_ledger=False); "
               "print(json.dumps([[f.path, check.finding_id(f)] for f in found if f.check == 'walls'] + "
               "check.followed_entries(root, found)))")
    try:
        r = subprocess.run([sys.executable, "-B", "-c", program, str(core.TEMPLATE / "System" / "tools"), str(root)],
                           capture_output=True, text=True, timeout=WALL_TIMEOUT, cwd=str(root),
                           env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
        live = {tuple(x) for x in json.loads(r.stdout)}
    except (OSError, subprocess.SubprocessError, ValueError, TypeError):
        return []
    stale = []
    for e in entries:
        if (str(e.get("path")), str(e.get("id"))) not in live:          # a file that is gone has no finding
            stale.append(e)
    return stale


def page_blocks(body):
    """The blocks of a page body: each heading, each paragraph and each top-level list item with what continues it."""
    blocks, current = [], []

    def close():
        if current:
            blocks.append("\n".join(current))
            current.clear()
    for line in body.strip("\n").splitlines():
        if not line.strip():
            close()
        elif line.lstrip().startswith("#") and not line.startswith((" ", "\t")):
            close()
            blocks.append(line)
        elif re.match(r"^ {0,2}([-*]|\d+\.)\s", line):
            close()
            current.append(line)
        else:
            current.append(line)
    close()
    return blocks


def split_page(root, lib, page, stems):
    """The page cut per zone, {zone: text}, or None when a block of it cannot be placed in one walled zone: a
    block that cites no source or sources of two zones is not guessed at. Each block is a run of lines up to a
    blank line; the front matter goes with each zone's page, with `zone:` set and only that zone's sources."""
    text = page.read_text(encoding="utf-8", errors="replace")
    m = re.match(r"^---\n(.*?)\n---\n?(.*)$", text, re.S)
    front, body = (m.group(1), m.group(2)) if m else ("", text)
    order, placed = [], {}
    for block in page_blocks(body):
        zones = set()
        for target in re.findall(r"\[\[([^\]|#]+)", block) + re.findall(r"\]\(([^)#\s]+)", block):
            stem = Path(target.strip()).name.casefold()
            stem = stem[:-3] if stem.endswith(".md") else stem
            hit = stems.get(stem, [])
            if len(hit) == 1 and "sources" in hit[0].parts:
                zones.add(lib.zone_of(root, hit[0]))
        if block.lstrip().startswith("#") and not zones:
            order.append((None, block))
            continue
        if len(zones) != 1 or None in zones:
            return None
        zone = zones.pop()
        placed.setdefault(zone, []).append(block)
        order.append((zone, block))
    if len(placed) < 2:
        return None
    out = {}
    for zone in placed:
        mine = [b for z, b in order if z in (None, zone)]
        while mine and mine[-1].lstrip().startswith("#"):
            mine.pop()
        mine = [b for i, b in enumerate(mine) if not (b.lstrip().startswith("#") and i + 1 < len(mine) and mine[i + 1].lstrip().startswith("#"))]
        lines = [l for l in front.splitlines() if not l.startswith("zone:")]
        lines.append("zone: %s" % zone)
        kept, skip = [], False
        for line in lines:
            if line.startswith("sources:"):
                skip = True
                kept.append(line)
                continue
            if skip and line.startswith((" ", "-")):
                target = re.search(r"\[\[([^\]|#]+)", line)
                stem = Path(target.group(1)).name.casefold() if target else ""
                hit = stems.get(stem, [])
                if len(hit) == 1 and lib.zone_of(root, hit[0]) == zone:
                    kept.append(line)
                continue
            skip = False
            kept.append(line)
        text = ""
        for i, b in enumerate(mine):
            if i:
                text += "\n" if re.match(r"^ {0,2}([-*]|\d+\.)\s", b) and re.match(r"^ {0,2}([-*]|\d+\.)\s", mine[i - 1]) else "\n\n"
            text += b
        out[zone] = "---\n" + "\n".join(kept) + "\n---\n\n" + text + "\n"
    return out


def apply_page_split(root, lib, page, parts):
    """Write one page per zone beside `page`, take `page` out, commit in the Meetings repository. "" or why not."""
    repo = root / "Wikis"
    written = []
    try:
        for zone, text in parts.items():
            slug = re.sub(r"[^a-z0-9]+", "-", zone.lower()).strip("-")
            target = page.with_name("%s-%s.md" % (page.stem, slug))
            if target.exists():
                return "%s is already there" % target.name
            target.write_text(text, encoding="utf-8")
            written.append(target)
        rels = [p.relative_to(repo).as_posix() for p in written] + [page.relative_to(repo).as_posix()]
        core.git(repo, "rm", "-q", "--", page.relative_to(repo).as_posix())
        core.git(repo, "add", "--", *rels[:-1])
        core.git(repo, "commit", "-q", "-m", "Garrick: %s split per zone" % page.stem, "--", *rels)
    except (OSError, core.UpdateError) as exc:
        for p in written:
            try:
                p.unlink()
            except OSError:
                pass
        core.git(repo, "reset", "-q", "HEAD", "--", page.relative_to(repo).as_posix(), check=False)
        core.git(repo, "checkout", "--", page.relative_to(repo).as_posix(), check=False)
        return str(exc)
    return ""


def cleanups(root, clean, tty, as_json=False):
    """The three lists, each on its own yes: `clean` names the lists answered yes with `--clean`, a terminal asks.
    Returns (lines to print, data)."""
    lib = core.install.lib()
    out, data = [], {}
    # The People table is in System/names.md once the workspace has moved it (#653), in context.md before; both are read.
    found = {}
    for name in ("context.md", "names.md"):
        path = root / "System" / name
        if path.is_file():
            shown, gone = duplicate_people(path.read_text(encoding="utf-8", errors="replace"))
            if gone:
                found["System/" + name] = (path, shown, gone)
    gone = [g for _, _, rows in found.values() for g in rows]
    data["people"] = len(gone)
    if gone:
        out += ["", "People rows that repeat a person under a second party (%d):" % len(gone)] + ["  " + g for g in gone]
        if core.ask("Take these rows out of the People table?", "people" in clean, tty and not as_json):
            why = core.commit_files(root, {rel: (shown.encode("utf-8"), path.stat().st_mode & 0o777)
                                      for rel, (path, shown, _) in found.items()},
                               "Garrick: one People row for each person")
            out.append("Took them out." if not why else "Nothing was written: %s: %s." % (", ".join(sorted(found)), why))
        else:
            out.append("Left as they are. To take them out: python3 System/tools/release.py update --apply --clean people")
    stale = stale_allowances(root)
    data["ledger"] = len(stale)
    if stale:
        out += ["", "Allowances whose finding no longer exists (%d):" % len(stale)] + ["  %s (%s)" % (e.get("path"), e.get("rule")) for e in stale]
        if core.ask("Take these allowances out of the ledger?", "ledger" in clean, tty and not as_json):
            ledger = root / "System" / "walls-allowed.json"
            current = json.loads(ledger.read_text(encoding="utf-8"))
            drop = {(e.get("path"), e.get("id"), e.get("blob")) for e in stale}
            current["allowed"] = [e for e in current.get("allowed", []) if (e.get("path"), e.get("id"), e.get("blob")) not in drop]
            why = core.commit_files(root, {"System/walls-allowed.json": ((json.dumps(current, indent=2, ensure_ascii=False) + "\n").encode("utf-8"),
                                                                    ledger.stat().st_mode & 0o777)},
                               "Garrick: take out the allowances that hold no finding")
            out.append("Took them out." if not why else "Nothing was written: System/walls-allowed.json: %s." % why)
        else:
            out.append("Left as they are. To take them out: python3 System/tools/release.py update --apply --clean ledger")
    flags = zone_flags_after(root)
    stems = _meeting_stems(root)
    pages = [(root / p, z) for p, z in mixed_pages(root, lib, flags)] if flags else []
    data["pages"] = len(pages)
    if pages:
        out += ["", "Mixed Meetings pages, to split per zone, page by page (%d):" % len(pages)]
        for page, zones in pages:
            rel = page.relative_to(root).as_posix()
            parts = split_page(root, lib, page, stems)
            if parts is None:
                out.append("  %s (%s): a block of it cites no source or sources of two zones, so it is split by hand "
                           "or through the meetings skill" % (rel, ", ".join(zones)))
                continue
            out.append("  %s -> %s" % (rel, ", ".join("%s-%s.md" % (page.stem, re.sub(r"[^a-z0-9]+", "-", z.lower()).strip("-")) for z in parts)))
            if core.ask("Split %s per zone?" % page.name, "pages" in clean, tty and not as_json):
                why = apply_page_split(root, lib, page, parts)
                out.append("    Split." if not why else "    Not split: %s." % why)
            else:
                out.append("    Left as it is. To split it: python3 System/tools/release.py update --apply --clean pages")
    return out, data


def zone_flags_after(root):
    """{zone: (walled, why)} of a context with its Walled column, read from the table."""
    try:
        text = (root / "System" / "context.md").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return {}
    header, rows = _table_rows(text.splitlines(), "zones")
    zone_at, walled_at = _column(header, "zone"), _column(header, "walled")
    if zone_at is None or walled_at is None:
        return {}
    return {_plain(r[zone_at]): (_plain(r[walled_at]).lower() != "no", "the Zones table") for r in rows if len(r) > max(zone_at, walled_at)}


def walls_step(root, answer, apply_changes, as_json=False, only=False):
    """The walls step, before the update installs anything. Returns (go, text, data): `go` is True when the update
    may go on (nothing waits, or the yes was given and the tables were written), `text` what to print first, `data`
    for --json. A no, and nobody to answer, stop it with the workspace as it was."""
    flags = walls_pending(root)
    if flags is None:
        return True, "", None
    study, said = walls_study(root, flags)
    data = {"pending": True, **study}
    if not apply_changes:
        return False, said + "\n\nNothing is written. Run python3 System/tools/release.py update --apply, and answer at the " \
                            "terminal or add --yes. Until you say yes the update installs nothing.", data
    if only:
        return False, "The walls step waits, so nothing is installed, not even the files named with --only. Run the " \
                      "update again without --only to read it.", data
    tty = sys.stdin.isatty() and sys.stdout.isatty() and not as_json
    if not answer and tty:
        print(said)
        said = ""
        answer = input("Write the zone flags, install this Garrick and take out what nothing reads? [y/N] ").strip().lower() in ("y", "yes")
    if not answer:
        return False, (said + "\n\n" if said else "") + "Nothing was installed and nothing was written. The 0.62 rule " \
            "keeps deciding every flow, as it did. Once you have read the changes above, run " \
            "python3 System/tools/release.py update --apply --yes (or answer yes at the terminal).", data
    context = root / "System" / "context.md"
    text, prose_notes = refresh_prose(rewrite_tables(context.read_text(encoding="utf-8"), flags))
    why = core.commit_files(root, {"System/context.md": (text.encode("utf-8"), context.stat().st_mode & 0o777)},
                       "Garrick: a Walled flag on each zone, in System/context.md")
    if why:
        return False, (said + "\n\n" if said else "") + "Nothing was installed and nothing was written: System/context.md: %s." % why, data
    data["written"] = True
    return True, (said + "\n\n" if said else "") + "Wrote the Walled column of the Zones table, and took the Party and New parties " \
                                                    "columns and the Parties table's Walled column out." + "".join("\n" + n for n in prose_notes), data
