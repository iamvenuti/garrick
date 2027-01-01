#!/usr/bin/env python3
"""Bring a Garrick workspace up to this Garrick, without losing what you changed.

    python3 install.py --update ~/Garrick                    say what would change; changes nothing
    python3 install.py --update ~/Garrick --apply            do it
    python3 install.py --update ~/Garrick --apply --only System/tools/check.py,System/rules.md
    python3 install.py --update ~/Garrick --json             the same report, for a program
    python3 install.py --update ~/Garrick --details          the full report the last update left
    python3 install.py --update ~/Garrick --names            move People and Aliases to System/names.md, after your yes
    python3 install.py --update ~/Garrick --split            move your text out of Garrick's instruction files

Run it from the newer Garrick: a fresh download, or a clone after `git pull`.
It compares every file Garrick would write today with the one in the
workspace, and with the fingerprint the workspace recorded when Garrick wrote
it (`System/garrick-version.json`), and sorts each into one of these:

- **replace**: a file still as some Garrick wrote it, with a newer version.
- **add**: a file new in this Garrick.
- **merge**: a file you changed that Garrick has changed too. Garrick's version
  goes beside it as `<name>.new`, and yours stays as it is. Where the two sets
  of changes do not touch, a second commit, "Merged Garrick's update into ...",
  then writes the merged file and removes the `.new` (#956); `git revert` of it
  gives both back. A `.new` that stays is committed, so it survives a clean or
  a clone until you merge it: one with lines both sides changed, and one for a
  file that is never merged on its own (clean_merge() and never_merged() say
  which). Once it is
  written the file counts as offered, and is offered again only when a later
  Garrick changes it again.
- **split**: one of Garrick's instruction files, `System/rules.md` or an
  `AGENTS.md`, that you changed. Those stay as Garrick ships them, and your
  own rules and routing go in the local file beside each, `rules.local.md` or
  `AGENTS.local.md`, which Garrick never ships or changes. The file is left as
  it is, with no `.new`; `--split` moves your text into the local file (see
  split.py) and puts Garrick's back.
- **yours**: a file Garrick only starts, such as a zone's `Todo.md` or a wiki's
  log, that you have since filled in. Never touched, not even with a `.new`.
- **restore**: a file Garrick ships that you deleted. Put back only when named
  with `--only`.
- **retired**: a file Garrick wrote that it no longer ships. Never deleted.
- **remove**: a file under `System/status/app/` that Garrick no longer ships and
  that is exactly as a Garrick release shipped it (`release-hashes.json`), such
  as 0.96.0's `AppPage.swift`. Removed and committed, and said in one line
  (0.98.0, U1). One you changed is *retired*, and stays.

A `.gitignore` Garrick writes keeps Garrick's lines between two markers and
yours outside them. The update replaces only what is between the markers, and
adds them to a file that has none, keeping every line of yours; it never
offers a `.new` for one.

Two settings files are the workspace's own in the same way, and neither is
compared or replaced as a whole: `.claude/settings.json`, where the installer
writes the allow rules for Garrick's own commands, and
`System/garrick-settings.json`, which records which of those rules are
Garrick's. The update adds the rules it now writes and takes out those it no
longer writes, and leaves every other entry alone, the ones you added and the
ones of Garrick's you deleted among them. It adds a rule only where the
record is whole and every rule in it is still allowed: with one missing, or a
record that was changed, it adds none and says how to (#1041). A workspace
that declined the question at install has nothing recorded, so neither file is
touched.

The extras a workspace has installed are updated with the rest: the status
page in `System/status`, the scheduled jobs in `System/jobs`, and desk in
`System/cmux` with its skill in `System/skills/desk`. Their files are sorted as
the core's are, and the report names the extras it found. Once the files are
written, the update does what an extra needs next, and the report says so
first: it rebuilds Garrick.app with the flags it was built with (one that is
open is asked to quit, once every step is done, and the new one is opened), removes the Obsidian plugin from
each vault where it is as Garrick wrote it (the Garrick App is the page's only
host; a plugin with changes of yours stays, and the report names it), and
points a `desk` command linked
to another copy at the workspace's. A remote access service that runs for
this workspace starts again on its new files. What it cannot do, it prints: a merge to
make first, or the zone guard and the Garrick band, which run from a Garrick
kept outside the workspace.

An update that ran says one line, "Garrick is now X.", and then only what is left for the user to do, or "All good." (#955). The full
report, every file and step of it, is kept in `System/generated/garrick-update.txt` and printed by `--details`.

Nothing is written without `--apply`, and nothing is ever deleted, but the Obsidian plugin folder just described and the
older copies of Garrick that earlier updates set aside beside the one kept
outside the workspace, and of those only a copy that is, file for file, the
release it names. Any other copy stays, and the report says why. Each
repository the update touches gets one commit of its own, holding only the
files the update wrote, `.new` files included, so `git revert` undoes it.
`System/context.md` and `System/names.md` are never read or written, but for two
steps: the move of People and Aliases to `names.md` (held for your yes; `--names`,
see names_move.py), and, when the Zones table has no Walled column, the update runs before it installs anything.
It prints the flag each zone would get, runs the workspace's own check (the
rule in force) and this Garrick's (the zone rule) over the workspace, and prints
every flow whose verdict changes, grouped by kind. It installs and writes only
with a yes (`--yes`, or typed at a terminal; a run without one never answers and
leaves the workspace as it was). On the yes it writes the Walled column, takes
out the Party and New parties columns and the Parties table's Walled column,
installs, and then proposes three clean-up lists, each on its own yes
(`--clean people`, `--clean ledger`, `--clean pages`). A local file beside an instruction file, such
as `System/rules.local.md`, is never read or written. The
version stamp changes last, once everything picked has applied and the
workspace's check finds no error in a file the update wrote. Running it twice
changes nothing the second time.

Garrick's scheduled jobs run under names that start with `gr-` since 0.49.0,
and one nightly job does what `nurture` and the evening status build did
(#275, #276). Your plists in `~/Library/LaunchAgents` are yours, so the update
never changes them: for each one that runs a job of Garrick's for this
workspace under its old name, the report names it and gives the commands that
unload it, rename it and load it again, for you to run. Until you do, it
keeps working as it is.

Python 3.9+, standard library only. Writes nothing outside the workspace but
the app it rebuilds and the desk link it points, both named in the report
first, and never through a symbolic link. `System/tools/release.py update`
downloads a release and runs this from it in one step.
"""

import argparse
import ast
import datetime
import fnmatch
import hashlib
import http.client
import importlib.util
import itertools
import json
import os
import plistlib
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import warnings
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse
from xml.parsers.expat import ExpatError

sys.dont_write_bytecode = True

import install  # noqa: E402  (the installer beside this file, from the same Garrick)

REPO = install.REPO
TEMPLATE = install.TEMPLATE
RELEASE_HASHES = REPO / "release-hashes.json"

# Files Garrick writes once as a start, which become your record the moment you
# use them. While untouched they are replaced like any other; once changed they
# are yours, and an update never offers a .new for them.
SEEDS = ("Zones/*/Todo.md", "Wikis/*/wiki/index.md", "Wikis/*/wiki/log.md")
NEW_SUFFIX = ".new"

KINDS = ("replace", "add", "merge", "split", "yours", "restore", "retired", "remove")

# The extras that live in the workspace: the installer's table, which it reads
# to put the status page in place. An extra counts as
# installed when one of its folders is in the workspace; its files are then
# updated as the core's are, and any it lacks are added.
EXTRAS = install.EXTRAS


class UpdateError(Exception):
    """A refusal or failure, worded for the person updating."""


class Said(str):
    """A line of the full report that asks something of the user: the line itself, `need`, what the short report says in its place (#955:
    plain words, one line, no path), `act`, the button the app may draw beside it, `word`, what to say to an assistant where there is no such
    button, and `top`, the kept folder the step replaces."""
    need = act = word = top = ""


def said_with(text, need="", act="", word="", top=""):
    out = Said(text)
    out.need, out.act, out.word, out.top = need, act, word, str(top)
    return out


def digest(data):
    return hashlib.sha256(data).hexdigest()


# --------------------------------------------------------------------------- the parts of the update (0.119.0)
#
# Two parts of this program are files beside it, in the download and never in a workspace. Each is handed this file as `core`, and reads what
# stayed here by name at the time of the call, so that a second copy of this file in one process has parts of its own.

UPDATE_PARTS = {}                       # {file: its last function, by which a file cut short is known}
_parts = {}


class _Core:
    """This file, as its parts see it: reading or setting an attribute reads or sets the name here."""

    def __getattr__(self, name):
        try:
            return globals()[name]
        except KeyError:
            raise AttributeError(name) from None

    def __setattr__(self, name, value):
        globals()[name] = value


def update_part(path):
    """The part in the file at `path`, loaded once."""
    name = path.stem
    if name not in _parts:
        spec = importlib.util.spec_from_file_location("garrick_" + name, str(path))
        module = importlib.util.module_from_spec(spec)
        module.core = _Core()
        spec.loader.exec_module(module)
        _parts[name] = module
    return _parts[name]


def whole_download():
    """Load every part before anything is written. A download that lost one, or holds a broken one, stops here."""
    for name, last in UPDATE_PARTS.items():
        try:
            getattr(update_part(Path(__file__).with_name(name)), last)
        except Exception:
            raise UpdateError("This Garrick is not whole: %s, which the update needs, is missing or cannot be read. Nothing was changed. "
                              "Download Garrick again, and update from the new folder." % name) from None


# --------------------------------------------------------------------------- what Garrick writes


def _tree(src, rel, out, fill=None, skip=()):
    """Mirror of the installer's Writer.copy_tree, into `out` instead of onto disk."""
    for item in sorted(src.iterdir()):
        if item.name in skip or item.name in install.IGNORED_FILES or item.name.startswith("._") \
                or item.name == "__pycache__":
            continue
        name = install.fill_text(item.name, fill) if fill else item.name
        path = "%s/%s" % (rel, name) if rel else name
        if item.is_dir():
            _tree(item, path, out, fill)
            continue
        data = item.read_bytes()
        if fill:
            try:
                data = install.fill_text(item.read_text(encoding="utf-8"), fill).encode("utf-8")
            except UnicodeDecodeError:
                pass
        out[path] = (data, item.stat().st_mode & 0o777)


def shipped(zones):
    """Every file this Garrick's installer writes into a workspace with these
    zones, as {path from the top: (bytes, mode)}. Not System/context.md, which
    holds the user's answers, and not the version stamp."""
    out = {}
    _tree(TEMPLATE, "", out, skip=("System", "Wikis", "Zones"))
    _tree(TEMPLATE / "System", "System", out, skip=("context.md",))
    if (REPO / "CHANGELOG.md").is_file():
        out["System/garrick-changelog.md"] = ((REPO / "CHANGELOG.md").read_bytes(), 0o644)
    for rel in install.docs_files():
        source = REPO / "docs" / rel
        out["/".join(install.lib().DOCS_COPY + (rel,))] = (source.read_bytes(), source.stat().st_mode & 0o777)
    _tree(TEMPLATE / "Wikis", "Wikis", out)
    zone_template = TEMPLATE.joinpath(*install.lib().ZONE_TEMPLATE)
    for zone in zones:
        _tree(zone_template, "Zones/" + zone, out, fill={"ZONE": zone})
    for path, text in install.ignore_files(zones).items():
        out[path] = (text.encode("utf-8"), 0o644)
    for path in list(out):
        if path in install.lib().UNLISTED:
            del out[path]
    return out


def installed_extras(root):
    """The names of the extras the workspace has: one of each one's folders is there."""
    return [name for name, _, places in EXTRAS
            if any((root / dest).is_dir() for _, dest, _ in places)]


def extras_shipped(names):
    """Every file this Garrick's extras of these names put in a workspace, as
    shipped() gives the core's."""
    out = {}
    for name, _, places in EXTRAS:
        if name not in names:
            continue
        for src, dest, skip in places:
            if (REPO / src).is_dir():
                _tree(REPO / src, dest, out, skip=skip)
        for src, dest in install.BESIDE.get(name, ()):
            source = REPO / src
            if source.is_file():
                out[dest] = (source.read_bytes(), source.stat().st_mode & 0o777)
    return out


def extra_place(path):
    """Where a file of this repository goes in a workspace with its extra
    installed, or None for a file no extra puts there."""
    for _, _, places in EXTRAS:
        for src, dest, skip in places:
            if path.startswith(src + "/"):
                rest = path[len(src) + 1:]
                if rest.split("/", 1)[0] not in skip:
                    return dest + "/" + rest
    return None


# The tools every release that wrote allow rules has allowed (v0.25.0 on). A record without one of
# them was changed by hand.
ALWAYS_ALLOWED = ("System/tools/check.py", "System/tools/probe.py", "System/tools/scaffold.py",
                  "System/tools/wiki_lint.py", "System/tools/drift.py", "System/skills/intake/intake.py",
                  "System/skills/meetings/ingest.py", "System/skills/todo/todo.py")


# The rules an update did not add and has said so about, in System/garrick-settings.json: a later update
# says nothing about them again, and speaks again when a release brings rules that are not among them.
TOLD = "allow-rules-told"


def no_yes(held, allow):
    """Why this workspace does not show its owner's yes, or "" when it does: the record, as the
    last install or update wrote it, is whole, and every rule in it is still in the assistant's
    settings. Anything else is doubt, and in doubt no rule is added (#1041)."""
    record = held.get(install.lib().ALLOWED_COMMANDS)
    if not isinstance(record, list) or not all(isinstance(r, str) for r in record):
        return "the record of Garrick's rules was changed"
    if any("Bash(python3 %s:*)" % tool not in record for tool in ALWAYS_ALLOWED):
        return "the record of Garrick's rules was changed"
    git_words = {}
    for rule in record:
        m = re.match(r"^Bash\(git -C (.+) (\w+):\*\)$", rule)
        if m:
            git_words.setdefault(m.group(1), set()).add(m.group(2))
    if any(words != set(install.ALLOWED_GIT) for words in git_words.values()):
        return "the record of Garrick's rules was changed"
    if any(r not in allow for r in record):
        return "a rule Garrick wrote before is not there, which may be you taking it back"
    return ""


def allowlist(root, zones):
    """What this Garrick would change where the workspace already has the allow
    rules the installer writes: the two files to write, the rules to add and the
    rules to take out. A rule Garrick wrote and no longer writes goes; a rule
    Garrick now writes that it never recorded is added; everything else in the
    file stays, the rules the user added among them, and so does one of
    Garrick's own that the user has since deleted, which is how taking the
    allowance back holds. None where there is nothing to maintain: a workspace
    that declined the question, one whose assistant settings are gone, and one
    whose settings do not read.

    The two files are never compared or replaced as a whole (they are in
    garrick_lib.UNLISTED, so neither is fingerprinted and neither is ever
    offered as a `.new`): only the entries Garrick wrote are its own.
    """
    lib = install.lib()
    recorded = lib.allowed_commands(root)
    settings_file = root.joinpath(*lib.CLAUDE_SETTINGS)
    record_file = root.joinpath(*lib.SETTINGS)
    if not settings_file.is_file() or not record_file.is_file():
        return None
    try:
        ours = install.read_json_file(record_file, "/".join(lib.SETTINGS))
        if lib.ALLOWED_COMMANDS not in ours:
            return None                             # declined at install, or older than the question
        settings = install.read_json_file(settings_file, install.CLAUDE_SETTINGS)
    except install.InstallError as exc:
        return {"files": {}, "add": [], "remove": [], "record": False, "problem": str(exc)}
    perms = settings.get("permissions")
    allow = perms.get("allow") if isinstance(perms, dict) else None
    if not isinstance(allow, list):
        return None
    writes = install.claude_allow_rules(zones)
    gone = [rule for rule in recorded if rule not in writes and rule in allow]
    added = [rule for rule in writes if rule not in recorded and rule not in allow]
    held, keep, tell = "", writes, False
    before = ours.get(TOLD)
    told = [r for r in before if isinstance(r, str)] if isinstance(before, list) else []
    if added:
        held = no_yes(ours, allow)
        if held:                                    # nothing added, and the record stays what Garrick wrote
            tell = any(rule not in told for rule in added)     # said once for each release's new rules
            told += [rule for rule in added if rule not in told]
            added, keep = [], [rule for rule in recorded if rule not in gone]
    settings["permissions"]["allow"] = [rule for rule in allow if rule not in gone] + added
    if not (held and not isinstance(ours[lib.ALLOWED_COMMANDS], list)):
        ours[lib.ALLOWED_COMMANDS] = keep           # the order a zone was named in is not a change
    if held and told:
        ours[TOLD] = told
    elif not held:
        ours.pop(TOLD, None)
    files = {install.CLAUDE_SETTINGS: ((json.dumps(settings, indent=2) + "\n").encode("utf-8"), 0o644),
             "/".join(lib.SETTINGS): ((json.dumps(ours, indent=2) + "\n").encode("utf-8"), 0o644)}
    out = {"files": files, "add": added, "remove": gone,
           "record": sorted(recorded) != sorted(keep) or ours.get(TOLD) != before, "problem": ""}
    if tell:
        out["held"] = held
    return out


def zones_of(root, stamp):
    """The zones to update: those the stamp lists files for that still have a
    folder, and every visible folder in Zones/ that is a repository of its own."""
    zones_dir = root / "Zones"
    names = {p.split("/")[1] for p in (stamp.get("files") or {}) if p.startswith("Zones/") and p.count("/") >= 2}
    names = {n for n in names if (zones_dir / n).is_dir()}     # a zone you removed is not put back
    if zones_dir.is_dir():
        names |= {d.name for d in zones_dir.iterdir()
                  if d.is_dir() and not d.name.startswith((".", "_")) and (d / ".git").exists()}
    return sorted(names)


def known_hashes(zones=()):
    """{path: [SHA-256, ...]} of every file each earlier release shipped, so a
    file still as any Garrick wrote it is known even when the stamp is older
    than the file, as after copying a fix in by hand, or has no list at all.
    A zone's files are rendered from each release's zone template with the
    zone's name, as the installer of the time did."""
    try:
        data = json.loads(RELEASE_HASHES.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    known = {k: list(v) for k, v in (data.get("paths") or {}).items() if isinstance(v, list)}
    for name, texts in (data.get("zone") or {}).items():
        for zone in zones:
            known.setdefault("Zones/%s/%s" % (zone, install.fill_text(name, {"ZONE": zone})), []).extend(
                digest(install.fill_text(t, {"ZONE": zone}).encode("utf-8")) for t in texts)
    return known


# The Mac app's sources (0.98.0, U1, decision 3). make-app.sh builds the app from what sources.txt names, so a source this
# Garrick no longer ships is never built again. An update removes one that is still exactly as a Garrick release shipped it,
# by its path and its SHA-256 in release-hashes.json, and says so; one with any change of yours stays as retired.
RETIRED_APP = "System/status/app/"


def retired_app_files(root, new, known):
    """Paths under System/status/app/ that are on disk, that some Garrick release shipped under that path, and that this
    Garrick does not ship: found on disk, since an update that retired them before took them out of the stamp's list."""
    folder = root / RETIRED_APP
    if folder.is_symlink() or not folder.is_dir():
        return set()
    found = set()
    for path in folder.rglob("*"):
        rel = path.relative_to(root).as_posix()
        if rel not in new and rel in known and (path.is_file() or path.is_symlink()):
            found.add(rel)
    return found


def retired_app_unchanged(root, path, data, known):
    """Whether a retired path is an app source an update removes: under System/status/app/, a plain file with no link on the
    way to it, and its bytes exactly as some release shipped that path."""
    if not path.startswith(RETIRED_APP) or data is None:
        return False
    target = root / path
    if target.is_symlink() or not target.is_file() or install.lib().link_on_the_way(root, target) is not None:
        return False
    return digest(data) in known.get(path, ())


def clear_retired_app(root, p, picked=None):
    """(removed, skipped): the plan's `remove` paths taken out of the workspace and committed in their repository, with
    git rm; an untracked one is deleted. One with changes not committed, or no longer as the plan read it, is left and
    named. Only a full update, or one that names the path, removes it."""
    removed, skipped, by_repo = [], [], {}
    known = known_hashes()
    for path in p["actions"].get("remove", []):
        if picked is not None and path not in picked:
            continue
        if not retired_app_unchanged(root, path, read(root / path), known):
            skipped.append((path, "it changed since the report, so it is left as it is"))
            continue
        repo = repo_of(root, path)
        state = status(repo, path_in_repo(root, path))
        if state == "??":
            try:
                (root / path).unlink()
                removed.append(path)
            except OSError as exc:
                skipped.append((path, "it could not be removed: %s" % exc))
        elif state:
            skipped.append((path, "it has changes not committed; commit or discard them, then run again"))
        else:
            by_repo.setdefault(repo, []).append(path)
    for repo, paths in sorted(by_repo.items()):
        rels = [path_in_repo(root, path) for path in paths]
        try:
            git(repo, "rm", "-q", "--", *rels)
            git(repo, "commit", "-q", "-m", "Garrick: remove %d retired app file%s" % (len(rels), "" if len(rels) == 1 else "s"),
                "--", *rels)
        except UpdateError as exc:
            git(repo, "reset", "-q", "HEAD", "--", *rels, check=False)
            git(repo, "checkout", "-q", "HEAD", "--", *rels, check=False)
            skipped += [(path, "its removal was not committed, so it was put back: %s" % exc) for path in paths]
            continue
        removed += paths
    return sorted(removed), skipped


# --------------------------------------------------------------------------- the plan


def is_seed(path):
    return any(fnmatch.fnmatchcase(path, pattern) for pattern in SEEDS)


def read(path):
    try:
        return path.read_bytes()
    except OSError:
        return None


def plan(root, zones=None):
    """What an update would do, without doing any of it."""
    lib = install.lib()
    stamp = lib.read_version(root)
    listed = isinstance(stamp.get("files"), dict)
    recorded = stamp["files"] if listed else {}
    zones = zones if zones is not None else zones_of(root, stamp)
    known = known_hashes(zones)
    new = shipped(zones)
    extras = installed_extras(root)
    new.update(extras_shipped(extras))
    actions = {kind: [] for kind in KINDS}
    current, kept = [], []
    history = {}        # repository: every path it ever committed, read once, for a stamp with no list
    ignores = lib.garrick_ignores(zones)
    for path in sorted(set(new) | set(recorded) | retired_app_files(root, new, known)):
        if path in lib.UNLISTED:
            continue
        on_disk = read(root / path)
        if path not in new:
            if on_disk is not None:
                actions["remove" if retired_app_unchanged(root, path, on_disk, known) else "retired"].append(path)
            continue
        if path in ignores and on_disk is not None:
            # Garrick's block replaced, and every line outside it kept: never a .new.
            data = lib.with_ignore_block(on_disk.decode("utf-8", "replace"), ignores[path]).encode("utf-8")
            new[path] = (data, new[path][1])
            (current if data == on_disk else actions["replace"]).append(path)
            continue
        target = digest(new[path][0])
        if on_disk is None:
            removed = path in recorded or (not listed and ever_committed(root, path, history))
            actions["restore" if removed else "add"].append(path)
            continue
        have = digest(on_disk)
        if have == target:
            if half_written(root, path, new):       # an update stopped before its commit: this one commits it
                actions["add" if path not in recorded else "replace"].append(path)
            else:
                current.append(path)
            continue
        instruction = lib.is_instruction_file(path)
        if recorded.get(path) == target:
            # changed by you, and Garrick has nothing newer; but Garrick's instruction files stay as shipped
            (actions["split"] if instruction else kept).append(path)
            continue
        as_written = have == recorded.get(path) or have in known.get(path, ())
        if as_written:
            actions["replace"].append(path)
        elif instruction:
            actions["split"].append(path)
        elif is_seed(path):
            actions["yours"].append(path)
        else:
            actions["merge"].append(path)
    hooks = [z for z in zones if stale_hook(root / "Zones" / z)]
    return {"wiki_hook": wiki_hook_state(root), "workspace": str(root), "from": {k: stamp.get(k, "") for k in ("commit", "date")},
            "to": {k: v for k, v in install.source_version().items() if k in ("commit", "date", "from")},
            "actions": actions, "current": current, "kept": kept, "hooks": hooks, "files": new,
            "recorded": recorded, "listed": listed, "extras": extras,
            "allowlist": allowlist(root, zones), "names": names_study(root, actions),
            "renames": old_jobs(root) if "jobs" in extras and on_mac() else [],
            "compaction_new": compaction_new(root),
            "logins": login_names(root, {str(root / p) for kind in ("add", "replace") for p in actions[kind]
                                         if p.startswith("System/jobs/launchers/")}) if on_mac() else {}}


def names_study(root, actions=None):
    """The held step that moves People and Aliases to System/names.md (#653), read only: its state and a sentence.
    The tools that read the file come first: they count as new when this run writes them."""
    import names_move       # beside this file, from the same Garrick
    lib_path = "System/tools/garrick_lib.py"
    follow = bool(actions) and any(lib_path in actions[k] for k in ("replace", "add"))
    return names_move.study(root, tools_follow=follow)


def ever_committed(root, path, history):
    """Whether the repository holding `path` ever had it: a file missing now
    that was once committed was deleted, since an update never deletes. For a
    workspace whose stamp lists no files, installed before 0.4.0. `history`
    caches each repository's answer, so a repository costs two git commands
    however many files are missing."""
    repo = repo_of(root, path)
    if repo not in history:
        deleted = git(repo, "log", "--no-renames", "--diff-filter=D", "--name-only", "--format=", "-z",
                      check=False).stdout
        tracked = git(repo, "ls-files", "-z", check=False).stdout
        history[repo] = {x.strip("\n") for x in (deleted + "\0" + tracked).split("\0")} - {""}
    return path_in_repo(root, path) in history[repo]


def wiki_hook_state(root):
    """What the update does about the wikis' wall check (#340): "add" where
    Wikis has its own .git folder and no pre-commit hook, "refresh" where the
    hook is Garrick's and differs from what this Garrick writes, "foreign"
    where it is somebody else's (left alone, and said), else ""."""
    lib = install.lib()
    wikis = Path(root) / "Wikis"
    if not hasattr(lib, "wiki_hook_text") or not (wikis / ".git").is_dir() or (wikis / ".git").is_symlink():
        return ""
    hook = wikis / ".git" / "hooks" / "pre-commit"
    if not hook.exists():
        return "add"
    try:
        text = hook.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    if lib.WALL_HOOK_MARK not in text:
        return "foreign"
    if text != lib.wiki_hook_text(root):
        return "refresh"
    for name, want in lib.wall_hook_texts(wiki=True, root=root).items():     # the merge hooks beside it (#497)
        try:
            have = (wikis / ".git" / "hooks" / name).read_text(encoding="utf-8", errors="replace")
        except OSError:
            if lib.hook_slot(wikis / ".git" / "hooks" / name) == "free":
                return "refresh"
            continue
        if lib.hook_slot(wikis / ".git" / "hooks" / name) == "ours" and (have != want or not os.access(wikis / ".git" / "hooks" / name, os.X_OK)):
            return "refresh"
    return ""


def stale_hook(zone):
    """A zone whose pre-commit hook is Garrick's wall check, but an older one, or one that has not the merge hooks
    (pre-merge-commit, post-merge, post-rewrite) this Garrick writes beside it (#497). Only where Garrick's own
    pre-commit is already there; a merge hook that is not Garrick's is left as it is and does not make it stale."""
    lib = install.lib()
    hooks = zone / ".git" / "hooks"
    try:
        text = (hooks / "pre-commit").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    if lib.WALL_HOOK_MARK not in text:
        return False
    if text != lib.WALL_HOOK:
        return True
    for name, want in lib.wall_hook_texts().items():
        try:
            have = (hooks / name).read_text(encoding="utf-8", errors="replace")
        except OSError:
            if lib.hook_slot(hooks / name) == "free":
                return True             # not there
            continue                    # a link or a folder in its place: left alone
        if lib.hook_slot(hooks / name) == "ours" and (have != want or not os.access(hooks / name, os.X_OK)):
            return True                 # an older one, or one git would not run
    return False


# --------------------------------------------------------------------------- saying it


LABELS = {
    "replace": ("Replace", "file Garrick wrote that you have not changed, with a newer version",
                "files Garrick wrote that you have not changed, with a newer version"),
    "add": ("Add", "file new in this Garrick", "files new in this Garrick"),
    "merge": ("Merge", "file you changed that Garrick has changed too. Garrick's version goes beside it as .new",
              "files you changed that Garrick has changed too. Garrick's version goes beside each as .new"),
    "split": ("Split", "instruction file of Garrick's that you changed. Left as it is; your text belongs in the "
                       "local file beside it",
              "instruction files of Garrick's that you changed. Left as they are; your text belongs in the "
              "local file beside each"),
    "yours": ("Yours", "file Garrick started and you have filled in since. Left as it is",
              "files Garrick started and you have filled in since. Left as they are"),
    "restore": ("Removed by you", "file Garrick still ships. Put back only if you name it with --only",
                "files Garrick still ships. Put back only if you name them with --only"),
    "retired": ("Retired", "file Garrick no longer ships. Yours to keep or delete",
                "files Garrick no longer ships. Yours to keep or delete"),
    "remove": ("Remove", "app file Garrick no longer ships, exactly as a release shipped it. Removed with --apply",
               "app files Garrick no longer ships, each exactly as a release shipped it. Removed with --apply"),
}


def say_commit(v):
    commit = v.get("commit") or "unknown"
    return "%s of %s" % (commit, v["date"]) if v.get("date") else commit


ALLOW_HOW = "python3 install.py --allowlist <your workspace>, from the newer Garrick."


def day_rules(rules):
    """Whether these rules are among those that save a thread's place, offer unwrapped work or name
    related notes (install.DAY_COMMANDS)."""
    ends = tuple("%s%s:*)" % (tool, " " + word if word else "") for tool, word in install.DAY_COMMANDS)
    return any(r.endswith(ends) for r in rules)


DAY_WORDS = "save where a thread stands, offer work nobody wrapped and name related notes"


def say_allowlist(allow, applied=None):
    """What the allow rules the installer wrote need, or what was done to them."""
    if not allow:
        return []
    if allow.get("problem"):
        return ["%s is left as it is: %s" % (install.CLAUDE_SETTINGS, allow["problem"])]
    if allow.get("held"):
        rest = say_allowlist({k: v for k, v in allow.items() if k != "held"}, applied)
        return rest + ["No allow rule was added to %s: %s. To allow Garrick's commands, run: %s" % (
            install.CLAUDE_SETTINGS, allow["held"], ALLOW_HOW)]
    counts = [n for n in ("%d added" % len(allow["add"]) if allow["add"] else "",
                          "%d taken out" % len(allow["remove"]) if allow["remove"] else "") if n]
    when = "" if applied else ", with --apply"
    if counts:
        more = ([] if applied or not day_rules(allow["add"]) else
                ["With the new rules your assistant no longer asks before it runs the commands that %s." % DAY_WORDS])
        return ["Allow rules Garrick wrote in %s: %s%s. Any you added are left alone." % (
            install.CLAUDE_SETTINGS, " and ".join(counts), when)] + more
    if allow.get("record"):
        return ["Which allow rules are Garrick's own: the record in %s is brought up to date%s, and %s is "
                "unchanged." % ("/".join(install.lib().SETTINGS), when, install.CLAUDE_SETTINGS)]
    return []


# #932: the hook after a compaction is offered where Garrick's other hooks are in the user's settings, and never added by an update.
COMPACT_OFFER = ("A new hook asks for a checkpoint after Claude Code compacts a long conversation. It is not added by itself: "
                 "say \u201cset up notifications\u201d to your assistant.")
NOTIFICATIONS = "System/tools/notifications.py"


def compaction_new(root):
    """Whether this update is the one that brings the hook: the workspace's notifications.py is there and does not know it yet."""
    text = read_text(Path(root) / NOTIFICATIONS)
    return bool(text) and "AFTER_COMPACTION" not in text


def compaction_offer(p):
    """COMPACT_OFFER where this update brings the hook and this workspace's other hooks are in Claude Code's settings, else empty, so it is
    said by one update and never again. It only reads."""
    if not p.get("compaction_new") or NOTIFICATIONS not in p["actions"].get("replace", ()):
        return ""
    try:
        spec = importlib.util.spec_from_file_location("garrick_update_notifications", REPO / "template" / NOTIFICATIONS)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return COMPACT_OFFER if module.offer_compaction(Path(p["workspace"])) else ""
    except Exception:
        return ""                                    # an offer that cannot be made is not an update that fails


def report(p, applied=None):
    lines = ["Garrick update for %s: from %s to %s." % (p["workspace"], say_commit(p["from"]), say_commit(p["to"]))]
    if applied is None:
        lines.append("Nothing has been changed. To make these changes, run the same command with --apply.")
    for kind in KINDS:
        paths = p["actions"][kind]
        if paths:
            label, one, many = LABELS[kind]
            lines += ["", "%s, %d %s:" % (label, len(paths), one if len(paths) == 1 else many)]
            if kind == "split":
                lib = install.lib()
                lines += ["  %s: yours goes to %s" % (path, lib.local_file(path)) for path in paths]
                lines.append("  Run the update again with --split to see how your text would move there, "
                             "and what you would settle.")
                continue
            lines += ["  " + path + ("  (nothing overlaps, so the update merges it and leaves no .new)" if path in p.get("merges", ()) else
                                     "  (waits: %s)" % p["held"][path] if path in p.get("held", ()) else "")
                      for path in paths]
    if p["hooks"]:
        lines += ["", "Wall check: %d zone%s get%s the newer pre-commit check and the merge hooks: %s." % (
            len(p["hooks"]), "" if len(p["hooks"]) == 1 else "s", "s" if len(p["hooks"]) == 1 else "",
            ", ".join(p["hooks"]))]
    wiki = p.get("wiki_hook")
    if wiki in ("add", "refresh"):
        lines += ["", "Wall check: the wikis get %s pre-commit check and the merge hooks." % ("their" if wiki == "add" else "the newer")]
    elif wiki == "foreign":
        lines += ["", "Wall check: Wikis has a pre-commit hook that is not Garrick's, so it is left as it is and the wikis "
                  "do not check the walls before a commit. Add this line to it: "
                  "python3 System/tools/check.py --staged --walls-only"]
    if not any(p["actions"][k] for k in ("replace", "add", "merge", "split", "restore", "remove")) and not p["hooks"] \
            and wiki not in ("add", "refresh"):
        lines += ["", "Up to date: all %d files Garrick ships are as this Garrick writes them, "
                  "or yours by design." % len(p["files"])]
    else:
        lines += ["", "Already up to date: %d files." % len(p["current"])]
    if p["kept"]:
        lines.append("Changed by you, with nothing newer from Garrick: %d file%s, left as %s." % (
            len(p["kept"]), "" if len(p["kept"]) == 1 else "s", "it is" if len(p["kept"]) == 1 else "they are"))
    if p.get("extras"):
        names = {name: (what, places) for name, what, places in EXTRAS}
        lines.append("Extras updated with the rest: %s." % "; ".join(
            "%s (%s)" % (names[n][0], ", ".join(dest for _, dest, _ in names[n][1])) for n in p["extras"]))
    lines += say_allowlist(p.get("allowlist"))
    names = p.get("names") or {}
    if names.get("said") and names.get("state") in ("waiting", "unreadable", "both", "tools"):
        more = ""
        if names["state"] == "waiting":
            more = (" To move them, apply this update, say yes, then run the update again with --names, and with --apply."
                    if names.get("after_update") else
                    " To move them, say yes, then run the update again with --names, and with --apply.")
        lines += ["", names["said"] + more]
    steps = p.get("then") or []
    if steps:
        lines += ["", "Then%s:" % (", with --apply" if applied is None else "")]
        lines += ["  - " + what + "." for what in steps]
    lines += say_renames(p.get("renames"))
    lines += say_logins(p.get("logins"))
    offer = compaction_offer(p)
    if offer:
        lines += ["", offer]
    return "\n".join(lines)


# --------------------------------------------------------------------------- doing it


def git(repo, *args, check=True):
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    if check and r.returncode != 0:
        raise UpdateError("git %s failed in %s: %s" % (" ".join(args), repo, (r.stderr or r.stdout).strip()))
    return r


def repo_of(root, path):
    """The repository that holds `path`: the nearest folder above it with a .git."""
    folder = (root / path).parent
    while True:
        if (folder / ".git").exists():
            return folder
        if folder == root or root not in folder.parents:
            return root
        folder = folder.parent


def status(repo, rel):
    """git's two-letter status of one path: "" when committed as it is, "??" when untracked."""
    return git(repo, "status", "--porcelain", "--", rel, check=False).stdout[:2].strip()


def uncommitted(repo, rel):
    return bool(status(repo, rel))


def write_bytes(path, data, mode):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".garrick-tmp")
    if tmp.exists() or tmp.is_symlink():
        tmp.unlink()                       # left by an update that stopped halfway
    try:
        with open(tmp, "xb") as f:
            f.write(data)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except OSError:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise


def first_missing(root, path):
    """The topmost folder that writing `path` would create, or None when its
    folder is there already, so that putting it back can remove what it made."""
    folder, top = path.parent, None
    while folder != root and root in folder.parents and not folder.exists():
        top, folder = folder, folder.parent
    return top


# System/rules.md keeps what every session needs and points to the skills for
# the procedures. These are the skills that carry what it moved out (#366), so
# an update writes them in the same step as the rules, and holds the rules back
# when it cannot: a rule must never stand in neither place.
RULES = "System/rules.md"
RULE_SKILLS = tuple("System/skills/%s/SKILL.md" % name for name in ("threads", "intake", "nurture", "desk")) + tuple(
    "System/skills/threads/reference/%s.md" % name
    for name in ("open", "wrap", "checkpoint", "close-day", "action", "lifecycle", "correct", "catch-up", "wall-check"))


# The threads skill calls System/tools/wrap.py (#645): a workspace holds the skill back until the tool is in place, so that the
# wrap is never described by words that call a command the workspace does not have.
WRAP_TOOL = "System/tools/wrap.py"
WRAP_SKILL = "System/skills/threads/"
WRAP_HELD = "its tool (%s) is not in this workspace yet, so the skill that calls it waits; update again once the tool is there" % WRAP_TOOL


def uncommitted_files(root, p):
    """The files `apply` would skip for changes not committed, as the dry run
    lists them: [{"path": from the top of the workspace, "repo": the repository
    that holds it, from the top, "." for the workspace's own}]. Only paths the
    plan writes (a replace, an add, a merge's .new), so a note Garrick does not
    ship is never in it. The same test `apply` makes, made before it."""
    out = []
    for kind in ("replace", "add", "merge"):
        for path in p["actions"][kind]:
            dest = path + NEW_SUFFIX if kind == "merge" else path
            if install.lib().link_on_the_way(root, root / dest) is not None:
                continue
            repo = repo_of(root, dest)
            state = status(repo, path_in_repo(root, dest))
            if kind == "merge":
                held = state not in ("", "??") and (root / dest).exists()
            else:
                held = bool(state) and not half_written(root, path, p["files"])
            if held:
                out.append({"path": dest, "repo": os.path.relpath(repo, root)})
    return out


NO_CHECK_COPY = "a copy of a repository (a git worktree) whose main repository does not run this workspace's wall check, so a commit there is not checked"
NO_GIT_FOLDER = " is not a git repository with its own .git folder"


def linked_worktree(folder):
    """Whether `folder` is a git worktree in order: its .git is a file that names a folder of its main repository's worktrees/, which
    names this .git back, and whose main repository is there. It shares that repository's hooks, so none is installed in it. A .git file that leads nowhere, a submodule's, and a separate git folder are none of these."""
    dot = Path(folder) / ".git"
    try:
        if dot.is_symlink() or not dot.is_file():
            return False
        named = re.fullmatch(r"gitdir: (.+)", dot.read_text(encoding="utf-8").strip())
        if not named:
            return False
        own = Path(os.path.join(str(folder), named.group(1)))
        back = Path(os.path.join(str(own), (own / "gitdir").read_text(encoding="utf-8").strip()))
        main = Path(os.path.join(str(own), (own / "commondir").read_text(encoding="utf-8").strip()))
        return same_place(back, dot) and own.resolve().parent == main.resolve() / "worktrees" and (main / "HEAD").is_file() \
            and (main / "objects").is_dir()
    except (OSError, ValueError):
        return False


def wall_check_runs(root, folder):
    """Whether a commit in the worktree `folder` runs this workspace's wall check. git is asked which hooks folder it uses, the user's settings
    read; the pre-commit there has to be Garrick's and to run, and has to find the workspace from where the worktree is."""
    lib = install.lib()
    try:
        r = subprocess.run(["git", "rev-parse", "--git-path", "hooks"], cwd=str(folder), env=lib.own_repo_env(), capture_output=True, text=True, timeout=30)
        hook = Path(os.path.join(str(folder), r.stdout.strip())) / "pre-commit"
        text = hook.read_text(encoding="utf-8", errors="replace")
        if r.returncode or not r.stdout.strip() or lib.WALL_HOOK_MARK not in text or not os.access(hook, os.X_OK):
            return False
        if 'while [ "$dir" != "/" ]' in text:           # the hook of a repository inside a project: it looks upward
            near = next((up for up in Path(folder).resolve().parents if (up / "System" / "tools" / "check.py").is_file()), None)
            return near is not None and same_place(near, root)
        return same_place(Path(folder).resolve().parent.parent, root)        # a zone's own: the workspace is two folders up
    except (OSError, ValueError, subprocess.SubprocessError):
        return False


def worktree_of(line):
    """The worktree in order that a line of `check.py --install-hooks` says has no .git folder of its own, or None."""
    if not line.endswith(NO_GIT_FOLDER):
        return None
    named = line[:-len(NO_GIT_FOLDER)]
    return next((named[m.end():] for m in re.finditer(r": (?=/)", named) if linked_worktree(named[m.end():])), None)


def install_missing_hooks(root):
    """The wall check in every zone, in Wikis/ and in each repository inside a project, as `check.py --install-hooks` puts
    it (#550): the workspace's own check.py runs, as the update runs its other tools, so the logic is not copied here. A hook
    of the user's own in the place of one is left as it is, and said, one line for each repository. A failure's lines are joined into
    one. Returns (path, reason) for what was not installed."""
    tool = root / "System" / "tools" / "check.py"
    if not tool.is_file():
        return []
    try:
        r = subprocess.run([sys.executable, "-B", str(tool), "--root", str(root), "--install-hooks"],
                           capture_output=True, text=True, timeout=600)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return [("System/tools/check.py", "the wall check was not installed everywhere: %s" % exc)]
    out = []
    marker = ": wall check installed at .git/hooks/pre-commit"
    for line in r.stdout.splitlines():
        if marker not in line:
            continue                      # installed: nothing to say
        repo, rest = line.split(marker, 1)
        advice = rest.split("; ", 1)[1].strip() if "; " in rest else "a hook of yours stands in the place of a merge hook"
        out.append(("%s/.git/hooks" % repo.strip(), "a hook of yours is there, so it is left as it is; " + advice))
    lines = [l.strip() for l in r.stderr.splitlines() if l.strip()]
    failures, bare = [], []
    for line in lines:
        copy = worktree_of(line)
        if copy is None:
            failures.append(line)
        elif not wall_check_runs(root, copy):           # one whose main repository runs the check needs none of its own, and no line (#955)
            bare.append(os.path.relpath(copy, os.path.realpath(root)) if inside(copy, root) else copy)
    if bare:
        out.append(("a repository's hooks", NO_CHECK_COPY + ": %s. Move the main repository into a project here and update again. Where it is in one "
                    "already, the check has to go into its own commit hook" % ", ".join(sorted(bare))))
    if failures:
        out.append(("a repository's hooks", "the wall check was not installed there: " + " ".join(failures)))
    elif r.returncode and not lines:
        out.append(("a repository's hooks", "the wall check was not installed everywhere"))
    return out


# The status page and the todo sweep read the pieces of work through System/tools/work.py (#644): a workspace holds them back
# until the tool is in place, so that an update that stops half way never leaves a page without its reader.
WORK_TOOL = "System/tools/work.py"
WORK_EXTRAS = ("System/status/", "System/jobs/todo_sweep.py")
# The status page builds its cards through System/tools/view.py, the view model, in the same way. The extras that import it.
VIEW_TOOL = "System/tools/view.py"
VIEW_EXTRAS = ("System/status/",)
VIEW_HELD = "its view model (%s) is not in this workspace yet, so it waits; update again once the tool is there" % VIEW_TOOL
WORK_HELD = "its reader (%s) is not in this workspace yet, so it waits; update again once the tool is there" % WORK_TOOL

# Two programs load parts of themselves from files beside them (0.119.0): (the part, the program that loads it). The program waits while a
# part is neither in the workspace nor in the same update. A part counts only when this Garrick ships it.
PARTS = (
    ("System/status/page_updates.py", "System/status/page_action.py"),
    ("System/status/page_walls.py", "System/status/page_action.py"),
    ("System/status/page_files.py", "System/status/page_action.py"),
    ("System/tools/check_more.py", "System/tools/check.py"),
)
CHECK = "System/tools/check.py"
PART_HELD = "its part"                  # how the reason begins, by which skip_group() knows it


def with_parts(files):
    """The programs that have a part in `files`, what a Garrick ships."""
    return {main for part, main in PARTS if part in files}


def half_written(root, path, files):
    """Whether `path`, a program with parts or one of its parts, is as this Garrick ships it and not committed so: an update was stopped
    between its writes and its commit. The next one commits it, so that no commit holds a program without its parts."""
    mains = with_parts(files)
    if path not in mains and not any(path == part and main in mains for part, main in PARTS):
        return False
    return (install.lib().link_on_the_way(root, root / path) is None and read(root / path) == files[path][0]
            and uncommitted(repo_of(root, path), path_in_repo(root, path)))


def defined(data):
    """The functions and classes at the top of a Python file, None when it does not read as one."""
    try:
        return {node.name for node in ast.parse(data).body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
    except (SyntaxError, ValueError, RecursionError, TypeError):
        return None


def part_there(root, p, part):
    """Whether the part on disk has every function this Garrick's has: one you changed may do, an older one or another file may not."""
    have, want = defined(read(root / part)), defined(p["files"][part][0])
    return have is not None and (want or set()) <= have


def parts_held(root, p, todo):
    """{program: why it waits} for each program of `todo`, {path: kind}, with a part that is neither in the workspace nor written by this
    update. Its `.new` waits too: merged, it would be the program without its part."""
    out = {}
    for main in sorted(with_parts(p["files"]) & set(todo)):
        missing = [part for part, of in PARTS if of == main and part in p["files"] and todo.get(part, "merge") == "merge"
                   and not part_there(root, p, part)]
        if not missing:
            continue
        one = len(missing) == 1
        why = PART_HELD + ("" if one else "s") + " (%s) %s not in this workspace yet, so it waits; update again once %s there" % (
            ", ".join(missing), "is" if one else "are", "it is" if one else "they are")
        gone = [part for part in missing if part in p["actions"]["restore"]]
        behind = [part for part in missing if part not in gone and (root / part).exists()]
        if gone:
            why += ". You removed %s: to have %s again, name %s with --only" % (", ".join(gone), *(("it",) * 2 if len(gone) == 1 else ("them",) * 2))
        if behind:
            why += ". Another version of %s is there" % ", ".join(behind)
        if main == CHECK and todo[main] != "merge":
            why += ". The commit hooks stay as they are until then"
        out[main] = why
    return out


def would_wait(root, p, only=None):
    """parts_held() for a run that only says what it would do: what apply() would write, by its tests for a link and for changes not committed."""
    todo = {}
    for kind in ("replace", "add", "restore", "merge"):
        for path in p["actions"][kind]:
            if path not in only if only else kind == "restore":
                continue
            dest = path + NEW_SUFFIX if kind == "merge" else path
            if install.lib().link_on_the_way(root, root / dest) is not None:
                continue
            if kind != "merge" and uncommitted(repo_of(root, path), path_in_repo(root, path)) and not half_written(root, path, p["files"]):
                continue
            todo[path] = kind
    return parts_held(root, p, todo)


# --------------------------------------------------------------------------- a merge with nothing to decide (#956)
#
# A file both sides changed gets Garrick's version beside it as `.new`, in the update's own commit, as ever. Then, where the two sets of changes
# do not touch, a second commit of its own writes the merged file and removes the `.new`. Two commits, because the next update looks for the
# version of Garrick's the file last took in: with the merged file in a commit named "Garrick: update to ...", the user's own lines would
# read as Garrick's there, and the next Garrick, which lacks them, would take them out. The second commit's name never starts with "Garrick:".

GARRICK_WROTE = r"^Garrick: (workspace created|update to |.+ created$)"
MERGED_SUBJECT = "Merged Garrick's update into "
CONFLICT_MARK = re.compile(rb"(?m)^(?:<{7}|>{7}|\|{7})(?: |\r?$)")


def git_bytes(repo, *args):
    """What git prints, as bytes, or None when it fails."""
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True)
    return r.stdout if r.returncode == 0 else None


# Never merged by the update: what the wall check and the guards run or read, and remote access, which says what leaves this computer. The guards
# load recall.py and intake.py, garrick_lib.py loads work.py and view.py, and those load most of the rest, so the rule is every Python file, and
# not a list that a new file could be missing from. tests/test_update.py follows the guards' and check.py's own imports and holds it to them.
NEVER_MERGED = ("System/remote/", "System/jobs/headless-settings.json", "System/status/headless-settings.json")


def never_merged(path):
    """Whether a file's merge is always the user's to see: every program the wall check and the guards run, themselves or through what those
    load, every hook, remote access, and the instruction files. A merge that reads well and is wrong would open a wall there with nothing to
    show it."""
    return path.endswith(".py") or path.startswith(NEVER_MERGED) or "/hooks/" in "/" + path or install.lib().is_instruction_file(path)


# The user's git settings may make `log` follow a file through a rename, which takes in another file's commits, or print a signature with each.
PLAIN_LOG = ("-c", "log.follow=false", "-c", "log.showSignature=false", "log")


def commits_of(repo, *args):
    """[(commit, its subject, what follows it)] for each commit `git log <args>` names, the newest first. The subject alone says who wrote it: a line
    further down a message is anybody's text."""
    out = []
    for entry in git(repo, *PLAIN_LOG, "--format=%x00%H%x09%s", *args, check=False).stdout.split("\0")[1:]:
        head, _, rest = entry.partition("\n")
        commit, _, subject = head.partition("\t")
        out.append((commit, subject, rest.strip()))
    return out


def last_removal(repo, rel):
    """(commit, subject, status, the updates since) of the last commit on the `.new` beside `rel` that no update made: "D" where it removed it,
    "A" or "M" where it brought it back. None for the commit where there is none."""
    since = []
    for commit, subject, rest in commits_of(repo, "--name-status", "--", ":(literal)" + rel + NEW_SUFFIX):
        if not subject.startswith("Garrick: update to "):
            return commit, subject, rest[:1], since
        since.append(commit)
    return None, "", "", since


def taken_back(repo, rel, commit):
    """Whether what `commit` did to the file was undone since: a later commit put the file back to what it was before it, or says that it
    reverts it, or no line that it alone brought is in the file now. Then the file never kept that version of Garrick's, and it is no base.
    Lines the file had already, blank ones above all, prove nothing: when the commit brought no line of its own, any later change is a doubt,
    and a doubt counts as taken back, so the file waits."""
    blob = lambda at: git(repo, "rev-parse", "--verify", "-q", "%s:./%s" % (at, rel), check=False).stdout.strip()
    before = blob(commit + "^")
    since = commits_of(repo, "--format=%x00%H%x09%s%n%b", commit + "..HEAD", "--", ":(literal)" + rel)
    for later, _, message in since:
        if blob(later) == before or commit in message:
            return True
    was, became, now = (git_bytes(repo, "show", "%s:./%s" % (at, rel)) or b"" for at in (commit + "^", commit, "HEAD"))
    if was == became:
        return False
    was, became, now = ({line for line in data.splitlines() if line.strip()} for data in (was, became, now))
    if became - was:
        return not (became - was) & now
    if was - became:                # it only took lines out: one that is back says that it was undone
        return bool((was - became) & now)
    return bool(since)


def merge_base(repo, rel, recorded, known):
    """(Garrick's version the file last took in, the commit that says so) or (None, why): the later of the last commit in which Garrick wrote the file and the last
    merge that removed a `.new` beside it, as the update skill finds it. It must be the version the stamp says Garrick last gave the file,
    or, while an earlier `.new` still waits, one a release shipped. Anything else is no base: a guess there would lose lines."""
    here = ":(literal)" + rel
    wrote = next((commit for commit, subject, _ in commits_of(repo, "--", here) if re.match(GARRICK_WROTE, subject)), "")
    removed, subject, how, waiting = last_removal(repo, rel)        # `waiting`: each update that wrote a `.new` nobody has merged since
    if removed and how != "D":        # the user brought a `.new` back: a merge was reverted
        return None, "an earlier merge of it was taken back, so this one is yours to decide"
    if wrote and removed:
        later = [b for a, b in ((wrote, removed), (removed, wrote))
                 if git(repo, "merge-base", "--is-ancestor", a, b, check=False).returncode == 0]
        if len(later) != 1:
            return None, "Garrick cannot tell which version of its own your file last took in"
        wrote, removed = (wrote, "") if later[0] == wrote else ("", removed)
    if removed:
        # Only a commit with a merge's own name says that the `.new` was taken in. One removed in any other commit was turned down.
        if not subject.startswith(MERGED_SUBJECT):
            return None, "an earlier version of Garrick's was turned down for it, so this one is yours to decide"
        data = git_bytes(repo, "show", "%s^:./%s%s" % (removed, rel, NEW_SUFFIX))
    else:
        data = git_bytes(repo, "show", "%s:./%s" % (wrote, rel)) if wrote else None
    if data is None:
        return None, "the version of Garrick's it came from is not in the history"
    have = digest(data)
    if have != recorded and not (have in known and (recorded is None or recorded in {
            digest(git_bytes(repo, "show", "%s:./%s%s" % (commit, rel, NEW_SUFFIX)) or b"") for commit in waiting})):
        return None, "the version of Garrick's it came from is not in the history"
    if taken_back(repo, rel, removed or wrote):
        return None, "an earlier update of it was taken back, so this one is yours to decide"
    return data, removed or wrote


MERGED_LINE = "Merged your changes with Garrick's in "


def merged_before(repo, rel, new):
    """The commit in which an update merged this very version of Garrick's into the file, "" for none. An update that ended before it recorded
    itself offers the same version once more (U5 of the 0.105.0 review)."""
    commit, subject, how, _ = last_removal(repo, rel)
    if not commit or how != "D" or not subject.startswith(MERGED_SUBJECT) or git_bytes(repo, "show", "%s^:./%s%s" % (commit, rel, NEW_SUFFIX)) != new \
            or taken_back(repo, rel, commit):
        return ""
    return commit


def merged_mode(repo, rel, commit, mine, new):
    """The mode of a merged file: whether it runs is a change like any other. Where the user left that as Garrick had it, Garrick's new one counts."""
    merge = git(repo, *PLAIN_LOG, "-1", "--format=%s", commit, check=False).stdout.startswith(MERGED_SUBJECT)
    at, name = (commit + "^", rel + NEW_SUFFIX) if merge else (commit, rel)         # after a merge the file has the user's mode; Garrick's was the `.new`'s
    listed = git(repo, "ls-tree", at, "--", name, check=False).stdout
    if not listed or listed.startswith("100755") != bool(mine & 0o100):
        return mine
    return mine | (mine & 0o444) >> 2 if new & 0o100 else mine & ~0o111


def three_way(mine, base, new):
    """The merge of two sets of changes to `base` that do not touch, by git; None when they do, or when git could not say."""
    with tempfile.TemporaryDirectory(prefix="garrick-merge-") as tmp:
        names = []
        for name, data in (("mine", mine), ("base", base), ("new", new)):
            names.append(os.path.join(tmp, name))
            with open(names[-1], "wb") as f:
                f.write(data)
        r = subprocess.run(["git", "merge-file", "-p", "--diff3"] + names, cwd=tmp, capture_output=True)
        return r.stdout if r.returncode == 0 else None


def once_each(pairs):
    out = dict(pairs)
    if len(out) != len(pairs):
        raise ValueError("a key is there twice")
    return out


def still_reads(path, data):
    """Whether a merged program or data file still parses: Python, a shell script, JSON (with no key twice, which is how two sides that both
    added one read) and a property list. Another kind of file has no form to break."""
    first = data.split(b"\n", 1)[0] if data.startswith(b"#!") else b""
    try:
        if path.endswith(".py") or b"python" in first:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                compile(data, path, "exec", dont_inherit=True)
        elif path.endswith((".sh", ".bash", ".command")) or re.search(rb"\b(?:ba|z)?sh\b", first):
            return subprocess.run(["/bin/bash", "-n"], input=data, capture_output=True, timeout=60).returncode == 0
        elif path.endswith(".json"):
            json.loads(data.decode("utf-8"), object_pairs_hook=once_each)
        elif path.endswith(".plist"):
            plistlib.loads(data)
    except (SyntaxError, ValueError, RecursionError, MemoryError, OSError, subprocess.SubprocessError, plistlib.InvalidFileException, ExpatError):
        return False
    return True


def clean_merge(root, p, path, known=None):
    """{"mine", "merged", "was", "mode", "what"} for a changed file whose merge leaves nothing to decide, or a sentence's end that says why it waits.
    Reads files and git only. `mine` is the file as committed: with changes not committed, nothing is merged, but for the merged text itself,
    which a run stopped before its second commit left there."""
    lib = install.lib()
    if never_merged(path):
        return "it is a program the wall check or a guard can run, a hook, or part of remote access, so its merge is always yours to see"
    if lib.link_on_the_way(root, root / path) is not None:
        return "a symbolic link stands on the way to it"
    repo = repo_of(root, path)
    rel = path_in_repo(root, path)
    disk, mine = read(root / path), git_bytes(repo, "show", "HEAD:./" + rel)
    if disk is None or mine is None or disk == mine and status(repo, rel):
        return "it has changes not committed"
    known = known_hashes(zones_of(root, install.lib().read_version(root))) if known is None else known
    base, found = merge_base(repo, rel, p["recorded"].get(path), known.get(path, ()))
    if base is None:
        return found
    new = p["files"][path][0]
    for data in (mine, base, new):
        try:
            data.decode("utf-8")
        except UnicodeDecodeError:
            return "it is not a text file"
        if b"\0" in data:
            return "it is not a text file"
        if CONFLICT_MARK.search(data):
            return "it holds conflict marks"
    merged = three_way(mine, base, new)
    if disk not in (mine, merged):
        return "it has changes not committed"
    if merged is None:
        return "you and Garrick changed the same lines"
    if not still_reads(path, merged):
        return "the merged file would no longer read as what it is"
    return {"mine": mine, "merged": merged, "was": (root / path).stat().st_mode & 0o777,
            "mode": merged_mode(repo, rel, found, (root / path).stat().st_mode & 0o777, p["files"][path][1]), "what": what_changed(base, new)}


def what_changed(base, new):
    """What Garrick changed, in a few words: how many lines it added and took out."""
    import difflib
    added = gone = 0
    for tag, a, b, c, d in difflib.SequenceMatcher(None, base.splitlines(), new.splitlines(), autojunk=False).get_opcodes():
        if tag != "equal":
            gone, added = gone + b - a, added + d - c
    said = [n for n in ("%d line%s added" % (added, "" if added == 1 else "s") if added else "", "%d taken out" % gone if gone else "") if n]
    return " and ".join(said) or "nothing new"


def merge_the_clean(root, p, paths):
    """The second commit of an update, one for each repository: every file of `paths`, whose `.new` the first commit holds, that merges with
    nothing to decide. The workspace's check reads each merged file before the commit, and the wall check runs on it as on any other. A file
    that fails, or a commit that is refused, is put back with its `.new`. Returns ({path: what Garrick changed}, {path: why it waits},
    [each commit, as the report names one])."""
    merged, waits, commits, by_repo = {}, {}, [], {}
    known = known_hashes(zones_of(root, install.lib().read_version(root))) if paths else {}
    for path in paths:
        got = clean_merge(root, p, path, known)
        if isinstance(got, str):
            waits[path] = got
        else:
            by_repo.setdefault(repo_of(root, path), {})[path] = got
    for repo, items in sorted(by_repo.items()):
        before = {}
        try:
            for path, got in items.items():
                beside = root / (path + NEW_SUFFIX)
                before[path] = (got["mine"], got["was"], None)
                before[path + NEW_SUFFIX] = (beside.read_bytes(), beside.stat().st_mode & 0o777, None)
            for path, got in items.items():
                if read(root / path) not in (got["mine"], got["merged"]):       # written since it was read: whoever wrote it goes first
                    del before[path], before[path + NEW_SUFFIX]
                    waits[path] = "it has changes not committed"
                    continue
                write_bytes(root / path, got["merged"], got["mode"])
                (root / (path + NEW_SUFFIX)).unlink()
            going = [path for path in items if path in before]
            errors = check_errors(root, going)
            bad = [path for path in going if any(e.startswith(path + ": ") for e in errors)]
            for path in (bad or going) if errors else []:            # an error that names none of them stops them all
                put_back(root, {k: before.pop(k) for k in (path, path + NEW_SUFFIX)})
                waits[path] = "the workspace's check finds an error in the merged file"
            going = [path for path in going if path in before]
            if not going:
                continue
            rels = [":(literal)" + path_in_repo(root, x) for path in going for x in (path, path + NEW_SUFFIX)]
            git(repo, "add", "-A", "--", *rels)
            git(repo, "commit", "-q", "-m", MERGED_SUBJECT + (path_in_repo(root, going[0]) if len(going) == 1 else "%d files" % len(going)), "--", *rels)
        except (UpdateError, OSError) as exc:
            git(repo, "reset", "-q", "--", *[":(literal)" + path_in_repo(root, x) for x in before], check=False)
            stuck = put_back(root, before)
            for path in items:
                if path in before:
                    waits[path] = "its merge was refused, so it was put back: %s" % exc if not {path, path + NEW_SUFFIX} & set(stuck) else \
                        "its merge was refused and it could not be put back (%s): restore it with git checkout" % exc
            continue
        commits.append(git(repo, "rev-parse", "--short", "HEAD").stdout.strip() + " in " + (os.path.relpath(repo, root) if repo != root else "the workspace"))
        merged.update({path: items[path]["what"] for path in going})
    return merged, waits, commits


def apply(root, p, only=None, today=None):
    """Make the changes `p` lists: every replace, add and merge, or only the
    paths in `only`, which may also name a file to restore. Returns what was
    done, by kind, with what was skipped and why."""
    lib = install.lib()
    picked = set(only) if only else None
    if picked is not None:
        listed = {path for kind in KINDS for path in p["actions"][kind]}
        unknown = sorted(picked - listed)
        if unknown:
            raise UpdateError("Not in the update: %s. Name files as the report lists them." % ", ".join(unknown))
        held = sorted(picked & set(p["actions"]["split"]))
        if held:
            raise UpdateError("%s: Garrick's instruction file, changed by you. Move your text out with --split; "
                              "it puts Garrick's back as shipped." % ", ".join(held))
    if picked is not None and RULES in picked:
        # The rules go with the skills that now carry their procedures.
        picked |= {path for path in RULE_SKILLS
                   for kind in ("replace", "add", "restore") if path in p["actions"][kind]}
    todo = []          # (kind, path, where it is written, bytes, mode)
    skipped = []       # (path, reason)
    before_now = {}    # path: the commit of an earlier run that merged this very version, and its repository
    done = {kind: [] for kind in ("replace", "add", "restore", "merge")}
    for kind in ("replace", "add", "restore", "merge"):
        for path in p["actions"][kind]:
            if picked is not None and path not in picked:
                continue
            if kind == "restore" and picked is None:
                continue
            data, mode = p["files"][path]
            dest = path + NEW_SUFFIX if kind == "merge" else path
            if lib.link_on_the_way(root, root / dest) is not None:
                skipped.append((path, "a symbolic link stands on the way to it"))
                continue
            state = status(repo_of(root, dest), path_in_repo(root, dest))
            if kind == "merge":
                there = merged_before(repo_of(root, path), path_in_repo(root, path), data)
                if there and not state and read(root / dest) is None:
                    before_now[path] = (there, repo_of(root, path))
                    continue
                if not state and read(root / dest) == data:
                    done["merge"].append(path)      # its .new is there and committed, from a run that stopped
                    continue
                if state not in ("", "??") and not (root / dest).exists() and \
                        git_bytes(repo_of(root, dest), "show", "HEAD:./" + path_in_repo(root, dest)) == data:
                    write_bytes(root / dest, data, mode)        # a run stopped while it merged: its .new is back as committed
                    git(repo_of(root, dest), "reset", "-q", "--", path_in_repo(root, dest), check=False)
                    done["merge"].append(path)
                    continue
                if state not in ("", "??") and (root / dest).exists():
                    skipped.append((path, "its .new has changes not committed; commit or discard them, "
                                          "then run again"))
                    continue
            elif state and not half_written(root, path, p["files"]):
                skipped.append((path, "it has changes not committed; commit or discard them, then run again"))
                continue
            if kind in ("add", "restore") and (root / path).exists() and not half_written(root, path, p["files"]):
                skipped.append((path, "a file is there now"))
                continue
            todo.append((kind, path, dest, data, mode))

    if not (root / WRAP_TOOL).is_file() and WRAP_TOOL not in {path for kind, path, _, _, _ in todo if kind != "merge"}:
        for kind, path, _, _, _ in [item for item in todo if item[1].startswith(WRAP_SKILL) and item[0] != "merge"]:
            skipped.append((path, WRAP_HELD))
        todo = [item for item in todo if item[0] == "merge" or not item[1].startswith(WRAP_SKILL)]

    behind = []
    if any(path == RULES and kind == "replace" for kind, path, _, _, _ in todo):
        written_now = {path for kind, path, _, _, _ in todo if kind != "merge"}
        behind = [path for path in RULE_SKILLS if path in p["files"] and path not in written_now
                  and (path in p["actions"]["merge"] or path in p["actions"]["split"]
                       or path in {s for s, _ in skipped}
                       or path in p["actions"]["replace"] or path in p["actions"]["add"]
                       or path in p["actions"]["restore"])]
        if behind:
            todo = [item for item in todo if item[1] != RULES]
            skipped.append((RULES, "the skills that carry the procedures it points to are not updated yet (%s); "
                                   "merge or commit them, then run again" % ", ".join(behind)))

    if not (root / WORK_TOOL).is_file() and WORK_TOOL not in {path for kind, path, _, _, _ in todo if kind != "merge"}:
        waits = [item for item in todo if item[0] != "merge" and item[1].startswith(WORK_EXTRAS)]
        skipped += [(item[1], WORK_HELD) for item in waits]
        todo = [item for item in todo if item not in waits]
    if not (root / VIEW_TOOL).is_file() and VIEW_TOOL not in {path for kind, path, _, _, _ in todo if kind != "merge"}:
        waits = [item for item in todo if item[0] != "merge" and item[1].startswith(VIEW_EXTRAS)]
        skipped += [(item[1], VIEW_HELD) for item in waits]
        todo = [item for item in todo if item not in waits]
    held = parts_held(root, p, {path: kind for kind, path, _, _, _ in todo})
    hooks_wait = any(path == CHECK and path in held and kind != "merge" for kind, path, _, _, _ in todo)
    skipped += sorted(held.items())
    todo = [item for item in todo if item[1] not in held]

    by_repo = {}
    for kind, path, dest, data, mode in todo:
        by_repo.setdefault(repo_of(root, dest), []).append((kind, path, dest, data, mode))
    commits = []
    to = p["to"].get("commit") or "unknown"
    mains = with_parts(p["files"])              # written last and put back first, so that a stop never leaves one without its parts
    for repo, items in sorted(by_repo.items()):
        before = {}        # where it is written: (bytes, mode, folder made), bytes None where there was no file
        rels = [path_in_repo(root, dest) for _, _, dest, _, _ in items]
        try:
            for _, _, dest, _, _ in sorted(items, key=lambda item: item[1] not in mains):
                target = root / dest
                if target.exists() or target.is_symlink():
                    before[dest] = (target.read_bytes(), target.stat().st_mode & 0o777, None)
                else:
                    before[dest] = (None, None, first_missing(root, target))
            for _, _, dest, data, mode in sorted(items, key=lambda item: item[1] in mains):
                write_bytes(root / dest, data, mode)
            git(repo, "add", "--", *rels)
            git(repo, "commit", "-q", "-m", "Garrick: update to %s, %d file%s" % (
                to, len(rels), "" if len(rels) == 1 else "s"), "--", *rels)
        except (UpdateError, OSError) as exc:
            git(repo, "reset", "-q", "--", *rels, check=False)
            stuck = put_back(root, before)
            why = "the commit was refused" if isinstance(exc, UpdateError) else "a file could not be read or written"
            skipped += [(path, "%s, so it was put back: %s" % (why, exc) if dest not in stuck else
                         "%s, and it could not be put back (%s): restore it with git checkout" % (why, stuck[dest]))
                        for _, path, dest, _, _ in items]
            continue
        commits.append(git(repo, "rev-parse", "--short", "HEAD").stdout.strip() + " in " + (
            os.path.relpath(repo, root) if repo != root else "the workspace"))
        for kind, path, _, _, _ in items:
            done[kind].append(path)

    # The allow rules the installer wrote: Garrick's own entries brought up to
    # date, in the user's own settings file, which it never replaces as a whole.
    allow = p.get("allowlist") or {}
    allowed = {"add": [], "remove": [], "record": False}
    if picked is None and allow.get("held"):
        allowed["held"] = allow["held"]
    if picked is None and allow.get("problem"):
        allowed["problem"] = allow["problem"]
    if picked is None and (allow.get("add") or allow.get("remove") or allow.get("record")):
        why = commit_files(root, allow["files"], "Garrick: allow rules, %d added, %d taken out" % (
            len(allow["add"]), len(allow["remove"])))
        if why:
            skipped.append((install.CLAUDE_SETTINGS, why))
        else:
            allowed.update(add=allow["add"], remove=allow["remove"], record=allow["record"])
            commits.append(git(root, "rev-parse", "--short", "HEAD").stdout.strip() + " in the workspace")

    hooks, added = [], []
    for zone in p["hooks"] if not hooks_wait else ():
        try:
            lib.install_wall_hook(root / "Zones" / zone)
        except lib.MergeHookNotGarricks as exc:      # the others are written; this one is left as it is, and named
            skipped.append(("Zones/%s/.git/hooks/%s" % (zone, ", ".join(exc.names)),
                            "not Garrick's, so it is left as it is; " + lib.merge_hook_advice(exc.names)))
        except (FileExistsError, FileNotFoundError) as exc:
            skipped.append(("Zones/%s/.git/hooks" % zone, "the wall check was not refreshed: %s" % exc))
            continue
        hooks.append(zone)
    if p.get("wiki_hook") in ("add", "refresh") and not hooks_wait:
        try:
            lib.install_wall_hook(root / "Wikis", wiki=True, root=root)
            hooks.append("Wikis")
            if p.get("wiki_hook") == "add":
                added.append("Wikis")
        except lib.MergeHookNotGarricks as exc:      # pre-commit and the others were written
            hooks.append("Wikis")
            if p.get("wiki_hook") == "add":
                added.append("Wikis")
            skipped.append(("Wikis/.git/hooks/%s" % ", ".join(exc.names),
                            "not Garrick's, so it is left as it is; " + lib.merge_hook_advice(exc.names)))
        except (FileExistsError, FileNotFoundError) as exc:
            skipped.append(("Wikis/.git/hooks/pre-commit", "the wikis' wall check was not installed: %s" % exc))

    if picked is None and not hooks_wait:
        said = {path.split("/.git/hooks")[0] for path, _ in skipped if "/.git/hooks" in path}    # a repository the update said already
        skipped += [(path, why) for path, why in install_missing_hooks(root)
                    if not (path.endswith("/.git/hooks") and (path[:-len("/.git/hooks")] in said or "Zones/" + path[:-len("/.git/hooks")] in said))]

    tidied = clear_retired_state(root) if picked is None else []
    if picked is None:
        gone, left = clear_retired_fonts(root)
        tidied += gone
        skipped += left
    merged, waits, merge_commits = merge_the_clean(root, p, done["merge"])       # after the hooks, so that this Garrick's own check runs on it
    done["merge"] = [path for path in done["merge"] if path not in merged]
    for path, (commit, repo) in sorted(before_now.items()):
        merged[path] = "done by the update before this one"
        named = commit[:8] + " in " + (os.path.relpath(repo, root) if repo != root else "the workspace")
        merge_commits += [named] if named not in merge_commits else []
    done["merged"] = sorted(merged)
    commits += [c for c in merge_commits if not any(c.startswith(there[:8]) for there, _ in before_now.values())]
    if behind and set(behind) <= set(merged):       # the rules waited only for skills that are merged now
        why = commit_files(root, {RULES: p["files"][RULES]}, "Garrick: update to %s, 1 file" % to)
        skipped = [s for s in skipped if s[0] != RULES] + ([(RULES, why)] if why else [])
        if not why:
            done["replace"].append(RULES)
            commits.append(git(root, "rev-parse", "--short", "HEAD").stdout.strip() + " in the workspace")

    page_gone = clear_retired_page(root) if picked is None else []
    app_gone, app_left = clear_retired_app(root, p, picked)
    skipped += app_left
    written = [path for kind in ("replace", "add", "restore") for path in done[kind]]
    problems = check_errors(root, written)
    stamped, unstamped = False, ""
    if not problems:
        try:
            stamped = stamp(root, p, done, today)
        except (UpdateError, OSError) as exc:
            unstamped = str(exc)
    then = run_steps(next_steps(root, p, done))
    if on_mac():
        p["logins"] = login_names(root)         # against the files as they are now
    if merged:          # an app from before 0.105.0 has no list of merges and draws this line; it asks nothing, so the short report has none
        then.append(MERGED_LINE + "%s: %s. To take one back, say \u201cwhat did the update merge?\u201d to your assistant."
                    % ("1 file" if len(merged) == 1 else "%d files" % len(merged), ", ".join(sorted(merged))))
    return {"done": done, "skipped": skipped, "commits": commits, "hooks": hooks,
            "hooks_added": added, "tidied": tidied, "page_gone": page_gone, "app_gone": app_gone,
            "problems": problems, "stamped": stamped, "unstamped": unstamped, "then": then,
            "allowlist": allowed, "merged": merged, "waits": waits, "merge_commits": merge_commits}


UNDECLARED = "One more step is left for you. The details say which."


def to_do(what):
    """The line of a step that is the user's. One that declares no short line still asks something, and the short report says so."""
    return said_with("To do: %s." % what, getattr(what, "need", UNDECLARED), getattr(what, "act", ""), getattr(what, "word", ""))


def run_steps(steps):
    """What each step said, once it ran. A step that found nothing to do says nothing."""
    return [line for line in (do() if do else to_do(what) for what, do in steps) if line]


# State Garrick once kept in System/generated/, which belongs to the tools and is
# never committed. An update takes these out: nothing reads them any more (#367).
RETIRED_STATE = ("System/generated/interrupted.json",)


def clear_retired_state(root):
    """Remove the retired state files a workspace still has. Returns the ones
    removed. A file that is not a plain file, or a link, is left alone."""
    gone = []
    for rel in RETIRED_STATE:
        path = root / rel
        if path.is_symlink() or not path.is_file():
            continue
        try:
            path.unlink()
        except OSError:
            continue
        gone.append(rel)
    return gone


# The status page a build left, its `--settle` marker and its build number (0.98.0, P7j, decision 10). No build writes a page any
# more: the app draws every card itself. An update takes the three out once, and says so in one line. The flags file beside them,
# status.flags.json, stays: it keeps a person's --no-graph and --no-cmux, which Explore's writer still reads.
RETIRED_PAGE = ("System/generated/status.html", "System/generated/status.html.settle", "System/generated/status.html.generation")


def clear_retired_page(root):
    """The files of the retired status page an update removed. A link, or anything that is not a plain file, is left alone."""
    gone = []
    for rel in RETIRED_PAGE:
        path = root / rel
        if path.is_symlink() or not path.is_file():
            continue
        try:
            path.unlink()
        except OSError:
            continue
        gone.append(rel)
    return gone


# The folder the status page's fonts once shipped in. The page now carries its font inside itself and nothing reads this
# folder, so an update removes it, but only when it holds nothing but files Garrick shipped, by name and by content.
RETIRED_FONTS = "System/status/fonts"


def clear_retired_fonts(root):
    """(removed, left): the files of the retired fonts folder an update took out, and a (folder, why) line when it left
    the folder alone. It is removed only when every entry is a plain file that an earlier release shipped, by its path and
    by its SHA-256 in release-hashes.json; a link, a folder inside it, or any file Garrick did not ship leaves it all as
    it is, and the report says so."""
    folder = root / RETIRED_FONTS
    if folder.is_symlink() or not folder.is_dir():
        return [], []
    known = known_hashes()
    found, odd = [], []
    for path in sorted(folder.rglob("*")):
        rel = path.relative_to(root).as_posix()
        if path.is_symlink() or not path.is_file():
            if path.is_dir() and not path.is_symlink():
                continue                    # a folder is judged by what is in it
            odd.append(rel)
            continue
        data = read(path)
        if data is None or digest(data) not in known.get(rel, []):
            odd.append(rel)
        else:
            found.append(rel)
    if odd:
        names = ", ".join(odd[:3]) + (" and %d more" % (len(odd) - 3) if len(odd) > 3 else "")
        return [], [(RETIRED_FONTS, "it holds files Garrick did not ship (%s), so the folder was left as it is; delete it yourself "
                                    "if you do not need it" % names)]
    for rel in found:
        try:
            (root / rel).unlink()
        except OSError:
            return [], [(RETIRED_FONTS, "a file could not be removed, so the folder was left as it is")]
    for path in sorted(folder.rglob("*"), reverse=True):
        try:
            path.rmdir()
        except OSError:
            pass
    try:
        folder.rmdir()
    except OSError:
        pass
    return found, []


def commit_files(root, files, message):
    """Write `files`, {path from the top: (bytes, mode)}, and commit them in the
    workspace's own repository. "" when it went, or why it did not, with
    whatever was written put back."""
    rels = sorted(files)
    for rel in rels:
        if install.lib().link_on_the_way(root, root / rel) is not None:
            return "a symbolic link stands on the way to it"
        if uncommitted(root, rel):
            return "it has changes not committed; commit or discard them, then run again"
    before = {}
    for rel in rels:
        target = root / rel
        before[rel] = ((target.read_bytes(), target.stat().st_mode & 0o777, None) if target.is_file()
                       else (None, None, first_missing(root, target)))
    try:
        for rel in rels:
            write_bytes(root / rel, *files[rel])
        git(root, "add", "--", *rels)
        git(root, "commit", "-q", "-m", message, "--", *rels)
    except (UpdateError, OSError) as exc:
        git(root, "reset", "-q", "--", *rels, check=False)
        stuck = put_back(root, before)
        if stuck:
            return "the commit was refused and it could not be put back (%s): restore it with git checkout" % exc
        return "the commit was refused, so it was put back: %s" % exc
    return ""


def put_back(root, before):
    """Return each file in `before` to what it held, {path: (bytes or None,
    mode, the folder writing it made)}, and remove any temporary file a stopped
    write left, and any folder made for a file that was not there. Returns the
    files that could not be put back, with why."""
    stuck = {}
    for path, (data, mode, made) in before.items():
        target = root / path
        tmp = target.with_name(target.name + ".garrick-tmp")
        try:
            if tmp.exists() or tmp.is_symlink():
                tmp.unlink()
            if data is None:
                if target.exists() or target.is_symlink():
                    target.unlink()
                folder = target.parent
                while made is not None and (folder == made or made in folder.parents):
                    if folder.is_dir() and not any(folder.iterdir()):
                        folder.rmdir()
                    folder = folder.parent
            elif read(target) != data:
                write_bytes(target, data, mode)
        except OSError as exc:
            stuck[path] = exc
    return stuck


def path_in_repo(root, path):
    return os.path.relpath(root / path, repo_of(root, path))


def check_errors(root, paths):
    """Errors the workspace's own check now finds in the files just written.
    Only those files are checked (`check.py --paths`), not the whole workspace,
    which on a large one is most of an update's time (#412). A workspace whose
    check.py predates `--paths`, or one that cannot be run, falls back to the
    whole check, as before: the answer is never left out."""
    if not paths:
        return []
    tool = root / "System" / "tools" / "check.py"
    try:
        scoped = "--paths" in tool.read_text(encoding="utf-8")
    except OSError:
        scoped = False
    cmd = [sys.executable, str(tool), "--root", str(root), "--json"]
    if scoped:
        cmd += ["--paths"] + sorted(paths)
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
        findings = json.loads(r.stdout).get("findings", [])
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        return ["the check could not run: %s" % exc]
    touched = set(paths)
    return ["%s: %s" % (f.get("path"), f.get("message")) for f in findings
            if f.get("severity") == "error" and f.get("path") in touched]


def this_computer():
    """This computer's random id (machine.computer_id), made on its first update; "" where an update may write nothing outside the
    workspace, or none can be made. Never an older stamp's: an update that cannot say which computer ran it says nothing."""
    install.lib()                       # puts System/tools on the path, where machine.py is
    import machine
    return machine.computer_id(create=os.environ.get(install.NO_OUTSIDE) != "1") or ""


def stamp(root, p, done, today=None):
    """Record the newer Garrick in System/garrick-version.json and commit it.
    The list of files keeps, for each, the fingerprint of what Garrick last
    gave it: the new one where the update wrote it, wrote its .new or found it
    current, the old one where it left a file behind or as yours. A merged file
    is then changed by you with nothing newer from Garrick, and is not offered
    again until Garrick changes it again. A stamp that had no list gets one
    holding every file Garrick ships that is there, those it left with no
    fingerprint, so that one you delete later counts as removed by you. Nothing
    is written when nothing would change, and if the commit is refused the
    stamp is put back as it was. `from` says how the newer Garrick came, except
    in a workspace adopted rather than installed, which keeps "adopted"; each
    entry in `updates` says how its Garrick came, as `via`."""
    lib = install.lib()
    old = lib.read_version(root)
    files = dict(p["recorded"])
    written = {path for paths in done.values() for path in paths}
    for path, (data, _) in p["files"].items():
        if path in written or path in p["current"]:
            files[path] = digest(data)
        elif path in p["actions"]["restore"] and path not in files:
            files[path] = digest(data)      # listed, so it stays removed by you rather than new
        elif not p["listed"] and path not in files and os.path.lexists(root / path):
            files[path] = None              # there, as yours or left behind; what Garrick gave it is unknown
    for path in p["actions"]["retired"] + p["actions"].get("remove", []):
        files.pop(path, None)
    offered = [path for kind in ("replace", "add") for path in p["actions"][kind]]
    left = sorted(path for path in offered if path not in written)
    new = {k: v for k, v in install.source_version().items()}
    via = new.get("from", "")
    if old.get("from") == "adopted":
        new["from"] = "adopted"     # laid out by hand, not installed: an update does not change how it began
    app = install.app_hash(root)        # what this Garrick put in System/status/app (#933), by app_hash.py
    if (new.get("commit") == old.get("commit") and files == p["recorded"]
            and left == sorted(old.get("left") or []) and app == (old.get("app_hash") or "")):
        return False
    history = list(old.get("updates") or [])
    entry = {"from": old.get("commit", ""), "to": new.get("commit", ""),
             "on": today or datetime.date.today().isoformat(), "via": via}
    if (new.get("commit") != old.get("commit") or written) and history[-1:] != [entry]:
        history.append(entry)       # an update between two copies with no commit to tell them apart counts too
    new["files"] = dict(sorted(files.items()))
    new["updates"] = history
    if app:
        new["app_hash"] = app
    ran = this_computer()
    if ran:
        new["updated_by"] = ran         # which computer ran it: the app on another one brings its own band up to date (#1056)
    if isinstance(old.get("offers"), dict):
        new["offers"] = old["offers"]       # what an update offered once, and the answer: never asked again
    if left:
        new["left"] = left
    rel = "/".join(lib.VERSION_STAMP)
    target = root / rel
    before = {rel: (target.read_bytes(), target.stat().st_mode & 0o777, None) if target.is_file()
              else (None, None, first_missing(root, target))}
    try:
        write_bytes(target, (json.dumps(new, indent=2) + "\n").encode("utf-8"), 0o644)
        git(root, "add", "--", rel)
        git(root, "commit", "-q", "-m", "Garrick: version stamp %s" % new.get("commit", "unknown"), "--", rel)
    except (UpdateError, OSError) as exc:
        git(root, "reset", "-q", "--", rel, check=False)
        stuck = put_back(root, before)
        raise UpdateError("the version stamp could not be committed, so it %s: %s" % (
            "was put back as it was" if not stuck else "could not be put back; restore it with git checkout", exc))
    return True


def say_applied(p, result):
    done = result["done"]
    lines = []
    if done["replace"] or done["add"] or done["restore"]:
        n = len(done["replace"]) + len(done["add"]) + len(done["restore"])
        lines.append("Updated %d file%s." % (n, "" if n == 1 else "s"))
    if done["merge"]:
        lines.append("Wrote %d .new file%s beside the file%s you changed: %s. Merge each, then remove the .new "
                     "with git rm in the same commit." % (
                         len(done["merge"]), "" if len(done["merge"]) == 1 else "s",
                         "" if len(done["merge"]) == 1 else "s",
                         ", ".join(path + NEW_SUFFIX for path in done["merge"])))
        lines += ["%s waits for you: %s." % (path, result["waits"][path]) for path in done["merge"] if path in result.get("waits", {})]
    for path, what in sorted((result.get("merged") or {}).items()):
        lines.append("Merged your changes in %s with Garrick's: %s." % (path, what))
    if result.get("merge_commits"):
        lines.append("To take %s back, run git revert on %s: your file and Garrick's .new are then as they were." % (
            "that merge" if len(result["merged"]) == 1 else "those merges", " and ".join(result["merge_commits"])))
    if result["commits"]:
        lines.append("Committed as %s." % ", ".join(result["commits"]))
    added = result.get("hooks_added", [])
    if added:
        lines.append("Added the wall check in: %s." % ", ".join(added))
    refreshed = [h for h in result["hooks"] if h not in added]
    if refreshed:
        lines.append("Refreshed the wall check in: %s." % ", ".join(refreshed))
    if p["actions"]["split"]:
        lines.append("Instruction file%s of Garrick's that you changed, left as %s (Split): %s." % (
            "" if len(p["actions"]["split"]) == 1 else "s", "it is" if len(p["actions"]["split"]) == 1 else "they are",
            ", ".join(p["actions"]["split"])))
    lines += say_allowlist(result.get("allowlist"), applied=True)
    for rel in result.get("tidied", []):
        lines.append("Removed %s: %s." % (rel, "the page now carries its font itself, and nothing reads that folder"
                                                if rel.startswith(RETIRED_FONTS + "/") else
                                                "Back now reads the thread notes, and nothing keeps that file"))
    if result.get("page_gone"):
        lines.append("Removed the status page (%s): no build writes it any more, and the Garrick app draws every card itself."
                     % ", ".join(result["page_gone"]))
    if result.get("app_gone"):
        lines.append("Removed the retired app source%s Garrick shipped, unchanged, which the app is no longer built from: %s."
                     % ("" if len(result["app_gone"]) == 1 else "s", ", ".join(result["app_gone"])))
    kept = [path for path in p["actions"]["retired"] if path.startswith(RETIRED_APP)]
    if kept:
        lines.append("Kept %s: Retired, yours to keep or delete. Garrick no longer ships %s, and you changed %s."
                     % (", ".join(kept), "it" if len(kept) == 1 else "them", "it" if len(kept) == 1 else "them"))
    for path, why in result["skipped"]:
        lines.append("Skipped %s: %s." % (path, why))
    if result.get("unstamped"):
        lines.append("System/garrick-version.json is unchanged: %s. Run the update again to record it." % (
            result["unstamped"]))
    if result["problems"]:
        lines.append("The check finds errors in files the update wrote, so the version stamp is unchanged:")
        lines += ["  " + x for x in result["problems"]]
        lines.append("To undo, run git revert on the commits above, the newest first.")
    elif result["stamped"]:
        lines.append("System/garrick-version.json now records %s." % say_commit(p["to"]))
    lines += [x for x in result.get("then") or [] if not x.startswith(MERGED_LINE)]       # the list above has them, each with what was merged
    lines += say_renames(p.get("renames"))
    lines += say_logins(p.get("logins"))
    offer = NOTIFICATIONS in result["done"].get("replace", ()) and compaction_offer(p)
    if offer:
        lines.append(offer)
    if not lines:
        lines.append("Nothing to do: the workspace is up to date.")
    return "\n".join(lines)


# --------------------------------------------------------------------------- the short report (#955)
#
# What the user reads first: "Garrick is now X.", then only what they have to do, one line each, with no path; "All good." when nothing is.
# say_applied() stays the full report, and every line of it is kept: under Details in the app, with --details, and in LAST_REPORT.

LAST_REPORT = "System/generated/garrick-update.txt"
# What the short report says of the files and folders the full one calls Skipped, by the group skip_group() puts each in: (one, many).
SKIPS = {
    "refused": ("1 file was not updated: the change was refused. Ask your assistant to look at it.",
                "%d files were not updated: the change was refused. Ask your assistant to look at them."),
    "uncommitted": ("1 file was not updated: it has changes that are not committed. Commit them, then update again.",
                    "%d files were not updated: they have changes that are not committed. Commit them, then update again."),
    "link": ("1 file was not updated: a link stands in its way. Ask your assistant to look at it.",
             "%d files were not updated: a link stands in their way. Ask your assistant to look at them."),
    "waits": ("1 file waits for another one. Update again once the rest is done.",
              "%d files wait for another one. Update again once the rest is done."),
    "own-hook": ("1 repository has a commit hook of your own, so the wall check is not whole there. Ask your assistant to add it.",
                 "%d repositories have a commit hook of your own, so the wall check is not whole there. Ask your assistant to add it."),
    "no-hook": ("The wall check could not be installed everywhere. Ask your assistant to look at it.",) * 2,
    "copy": ("A copy of a repository has no wall check. Ask your assistant to look at it.",) * 2,
    "other": ("1 part was not updated. Ask your assistant to look at it.",
              "%d parts were not updated. Ask your assistant to look at them."),
}


def skip_group(path, why):
    """The group of one Skipped line, None for one that asks nothing. A reason nobody placed is "other": it is said, never left out."""
    if path.endswith("/.git/hooks") or "/.git/hooks/" in path or path in ("a repository's hooks", "System/tools/check.py"):
        if why.startswith(("a hook of yours is there", "not Garrick's, so")) or "already has a pre-commit hook" in why:
            return "own-hook"
        if why.startswith(NO_CHECK_COPY):
            return "copy"
        if path != "System/tools/check.py" or why.startswith("the wall check was not installed"):
            return "no-hook"
    if "was refused" in why or "put back" in why or "could not be read or written" in why:
        return "refused"
    if "not committed" in why:
        return "uncommitted"
    if why.startswith("a symbolic link stands"):
        return "link"
    if why in (WRAP_HELD, WORK_HELD, VIEW_HELD) or why.startswith(PART_HELD) or path == RULES and why.startswith("the skills that carry"):
        return "waits"
    if path == RETIRED_FONTS and why.startswith("it holds files Garrick did not ship"):
        return None                          # an old folder with a file of the user's: theirs to keep, and nothing waits for it
    return "other"


def asked(lines):
    """The short lines of these full ones: [{"say", "act", "word"}], each once, in order."""
    out = []
    for line in lines:
        need = getattr(line, "need", "")
        if need and need not in [n["say"] for n in out]:
            out.append({"say": need, "act": getattr(line, "act", ""), "word": getattr(line, "word", "")})
    return out


def short_report(p, result, only=None):
    """{"line", "needs": [{"say", "act", "word"}], "good", "finished"}: what the update says first. `finished` is False for one that stopped or was
    refused, which is never "All good."."""
    needs = []

    def need(text):
        needs.append({"say": text, "act": "", "word": ""})
    groups = {}
    for path, why in result["skipped"]:
        group = skip_group(path, why)
        if group:
            groups[group] = groups.get(group, 0) + 1
    if result["problems"]:
        need("The check found errors in the new files. Ask your assistant to mend them, or to take the update back.")
    if result.get("unstamped"):
        need("Garrick could not record the update. Update again.")
    for group, (one, many) in SKIPS.items():
        n = groups.get(group, 0)
        if n:
            need(one if n == 1 else many % n if "%d" in many else many)
    n = len(result["done"]["merge"])
    if n:
        need("%s your choice: say \u201cmerge the update\u201d to your assistant." % ("1 file needs" if n == 1 else "%d files need" % n))
    n = len(p["actions"]["split"]) if only is None else 0
    if n:
        need("%s of Garrick's instruction files %s text of yours: say \u201csplit my rules\u201d to your assistant." % (n, "has" if n == 1 else "have"))
    if (result.get("allowlist") or {}).get("problem"):
        need("Your assistant's settings file cannot be read, so Garrick left it as it is. Ask your assistant to mend it.")
    elif (result.get("allowlist") or {}).get("held"):
        need("Your assistant may still ask before it runs some of Garrick's commands: no rule for them was added. "
             "Ask your assistant how to allow them.")
    needs += asked(result.get("then") or [])
    n = len(p.get("renames") or [])
    if n:
        need("%s under an old name, and still %s. Ask your assistant to give %s the new name." % (
            ("1 scheduled job runs", "works", "it") if n == 1 else ("%d scheduled jobs run" % n, "work", "them")))
    if NOTIFICATIONS in result["done"].get("replace", ()) and compaction_offer(p):
        need(COMPACT_OFFER)
    n = len((p.get("logins") or {}).get("offers") or [])
    # Asked once, by the update that brings the launchers: a user who says no, or takes the change back, is not asked again.
    if n and any(path.startswith("System/jobs/launchers/") for path in result["done"].get("add", ())):
        need("%s as python3 in Login Items. Ask your assistant to give %s Garrick's name." % (
            ("1 scheduled job still shows", "it") if n == 1 else ("%d scheduled jobs still show" % n, "them")))
    finished = not (result["problems"] or result.get("unstamped") or groups.get("refused"))
    number = release_of(REPO)
    line = ("The update did not finish." if not finished else "The files you named are updated." if only is not None else
            "Garrick is now %s." % number if number else "Garrick is updated.")
    if finished and day_rules((result.get("allowlist") or {}).get("add") or ()):
        line += " Your assistant may now %s without asking you." % DAY_WORDS
    return {"line": line, "needs": needs, "good": finished and not needs, "finished": finished}


def say_short(short):
    return "\n".join([short["line"]] + (["All good."] if short["good"] else [" ".join(["-", n["say"], n["word"]]).rstrip() for n in short["needs"]]))


def keep_report(root, text):
    """Keep the full report of this update in LAST_REPORT, a tool's page no commit holds. Whether it was kept."""
    path = root / LAST_REPORT
    if lib_link(root, path):
        return False
    try:
        write_bytes(path, (text + "\n").encode("utf-8"), 0o644)
    except OSError:
        return False
    return True


def kept_report(root):
    return read_text(root / LAST_REPORT) or "No update has left a report here yet."


# --------------------------------------------------------------------------- what an extra needs next


APP_ID = "local.garrick.status"                 # make-app.sh's bundle identifier
APP_SOURCES = ("System/status/app/", "System/status/status.py", "System/status/mark.py")   # the app's code, and its icon's mark (0.98.0)
PLUGIN = (".obsidian", "plugins", "garrick-status")
PLUGIN_FILES = ("main.js", "manifest.json")    # what Garrick shipped in the plugin folder, as System/status/obsidian/ held them
PLUGIN_SOURCE = "System/status/obsidian/"
PLUGIN_ID = "garrick-status"
PLUGIN_KEPT = ("data.json",)                   # what Obsidian itself writes there, which goes with the plugin
DESK = "System/cmux/desk.py"
STATUS_FOLDER = "System/status/"


# What the short report says of a step that asks something (#955). One line each, plain words, no path and no command.
NEED_APP = "The Garrick app was not rebuilt. Ask your assistant to rebuild it."
NEED_APP_AGAIN = "The Garrick app was not rebuilt. Update again."
NEED_APP_MERGE = "The Garrick app is rebuilt after that choice. Ask your assistant to rebuild it then."
NEED_QUIT = "Quit Garrick and open it again."
NEED_OPEN = "Open Garrick again."
NEED_SETTINGS = "Garrick's settings file cannot be read. Ask your assistant to mend it."
NEED_SAVE = "One of your settings could not be saved. Ask your assistant to look at it."
NEED_FINDER = "The Finder menu is off. To turn it on, open System Settings, Login Items & Extensions, and switch Garrick on."
NEED_REMOTE = "Remote access did not restart. If you use it, open Settings › Remote access, choose Turn off, then Turn on."
NEED_REMOTE_MERGE = "Remote access still runs the older software. After that choice, open Settings › Remote access, choose Turn off, then Turn on."
NEED_REMOTE_OFF = "Remote access is not running. Settings › Remote access shows where it stands."
NEED_PLUGIN = "The old Obsidian plugin could not be removed. Ask your assistant to remove it."
NEED_DESK = "The desk command still runs an older Garrick. Ask your assistant to link it again."
NEED_QUIT_COMMANDS = "Garrick no longer runs your commands before cmux quits. Ask your assistant to move them."
NEED_HOOKS, HOOKS_WORD = "The guard hooks are from an older Garrick.", "Say \u201crefresh the hooks\u201d to your assistant."
NEED_HOOKS_OWN = "The guard hooks are from an older Garrick, in a folder Garrick does not change. Ask your assistant to look at them."
NEED_BAND = "The Garrick band is from an older Garrick. Ask your assistant to update it."
NEED_BAND_OFF = "The Garrick band could not be turned on. Ask your assistant to look at it."
NEED_SIDEBAR = "The cmux sidebar could not be turned on. Ask your assistant to look at it."
NEED_KEPT = "The copy of Garrick that the band and the sidebar run from was not updated. Update again."
NEED_CHOICES = "Your theme, layout and other choices from the old status page were not carried over. Set them again in Garrick."


def on_mac():
    return sys.platform == "darwin"


# --------------------------------------------------------------------------- jobs renamed (#275, #276)

JOBS_SOURCE = REPO / "extras" / "jobs"
# The script each of Garrick's jobs ran under its old name: a plist that runs
# job.py under that name and this script is Garrick's, whatever its label.
OLD_SCRIPTS = {"backup": "backup.py", "nurture": "nurture_sweep.py", "reading-sweep": "reading_sweep.py",
               "todo-sweep": "todo_sweep.py", "whats-open": "whats_open.py", "status": "status.py"}
NEW_SCRIPTS = {"gr-nightly": "nightly.py"}      # the job whose script changed with its name
NEW_FROM = {"nurture"}                           # its old name: its old script in a gr- plist shows the rename


def launch_agents():
    return Path.home() / "Library" / "LaunchAgents"


def job_names():
    """(RENAMED, RETIRED) from this Garrick's agent.py: each old name of a job
    of Garrick's, and the name it runs under now."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("garrick_update_agent", str(JOBS_SOURCE / "agent.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.RENAMED, mod.RETIRED


def shipped_about(job):
    """The GARRICK_ABOUT line this Garrick's plist for `job` gives, or ""."""
    try:
        with (JOBS_SOURCE / "launchd" / ("garrick.%s.plist" % job)).open("rb") as f:
            return str(plistlib.load(f).get("EnvironmentVariables", {}).get("GARRICK_ABOUT", ""))
    except (OSError, ValueError, AttributeError):
        return ""


def old_jobs(root):
    """Each plist in ~/Library/LaunchAgents that runs one of Garrick's jobs for
    this workspace under the name it had before 0.49.0, or part way through
    its rename, with the commands that finish it: [{plist, label, job, new,
    retired, state, commands}]. A plist counts only when it runs this
    workspace's System/jobs/job.py under an old or new name of Garrick's with
    Garrick's own script for it. Reads the folder and nothing else; never
    writes there, and runs none of the commands."""
    folder = launch_agents()
    if not folder.is_dir():
        return []
    renamed, retired = job_names()
    back = {new: old for old, new in renamed.items()}
    jobs_dir = root / "System" / "jobs"
    found = []
    for plist in sorted(folder.glob("*.plist")):
        try:
            with plist.open("rb") as f:
                data = plistlib.load(f)
        except Exception:
            continue
        args = data.get("ProgramArguments") if isinstance(data, dict) else None
        if not isinstance(args, list):
            continue
        args = [str(a) for a in args]
        at = next((i for i, a in enumerate(args) if a.endswith("job.py")), None)
        if at is None or at + 1 >= len(args) or not same_place(Path(args[at]).parent, jobs_dir):
            continue
        name = args[at + 1]
        cmd = args[args.index("--", at) + 1:] if "--" in args[at:] else []
        old = name if name in renamed or name in retired else back.get(name)
        if old is None:
            continue
        new = renamed.get(old) or retired[old]
        scripts = {OLD_SCRIPTS[old], NEW_SCRIPTS.get(new, OLD_SCRIPTS[old])} if old in renamed else {OLD_SCRIPTS[old]}
        if not any(Path(a).name in scripts for a in cmd):
            continue
        if name == new and not came_from(plist, data, cmd, old):
            continue                               # a gr- plist with no old name behind it: as shipped, nothing to do
        block = rename_commands(plist, data, args, at, old, new, old in retired)
        if block["commands"] or block["state"] == "manual":
            found.append(block)
    return found


def jobs_folder(env):
    """The jobs folder a launchd job writes to: GARRICK_JOBS_DIR in its own
    plist's environment, or agent.py's default. Never this process's
    environment, which is the Terminal's the update runs in, not the job's."""
    set_to = env.get("GARRICK_JOBS_DIR") if isinstance(env, dict) else None
    if isinstance(set_to, str) and set_to.strip():
        return Path(set_to).expanduser()
    return Path.home() / "Library" / "Logs" / "garrick-jobs"


def came_from(plist, data, cmd, old):
    """Whether a plist that already runs a job under its gr- name was once
    the job under its old name, part way through its rename: an old label or
    marker in it, the old script or the old log in it, the old plist set
    aside as .retired beside it, or the old name's heartbeat in the jobs
    folder. A gr- plist copied as shipped has none of these, and is left
    alone. An old plist still beside it is not counted: its own block, set
    aside as a duplicate, marks this one."""
    env = data.get("EnvironmentVariables") if isinstance(data.get("EnvironmentVariables"), dict) else {}
    logs = [data.get(k) for k in ("StandardOutPath", "StandardErrorPath")]
    return (str(data.get("Label")) == "garrick." + old or env.get("GARRICK_RENAMED_FROM") == old
            or any(Path(a).name == OLD_SCRIPTS[old] for a in cmd) and old in NEW_FROM
            or any(isinstance(v, str) and Path(v).name == "%s.launchd.log" % old for v in logs)
            or plist.with_name("garrick.%s.plist.retired" % old).exists()
            or (jobs_folder(env) / ("%s.heartbeat.json" % old)).is_file())


def rename_commands(plist, data, args, at, old, new, retired):
    """The commands that take one plist to its new name, kept as the user
    edited it otherwise, each safe to run again: unload it, move the file
    first, then set on the moved file its label, its whole ProgramArguments,
    its log paths and its environment (the job's line of description, and
    GARRICK_RENAMED_FROM, the old name, so the jobs card reads the runs from
    before as this job's), then load it. For the nightly job, its script and
    `--timeout 3600` too. Only what is still to do: a plist part way through
    gets the rest, and one already done gets none. A retired job is unloaded
    and set aside as `.plist.retired`, which launchd does not load."""
    label = str(data.get("Label") or plist.stem)
    out = {"plist": str(plist), "label": label, "job": old, "new": new, "retired": retired, "state": "old",
           "commands": []}
    cmds = out["commands"]

    def q(path):                                # a path under the home folder as ~/..., as the docs write it
        try:
            return "~/" + shlex.quote(str(Path(path).relative_to(Path.home())))
        except ValueError:
            return shlex.quote(str(path))

    target = plist.with_name("garrick.%s.plist" % new)
    if retired or (target.exists() and not same_place(target, plist)):
        out["state"] = "retire" if retired else "duplicate"
        mark = None
        if not retired:                            # the copy already there learns the old name, its other keys kept
            try:
                with target.open("rb") as f:
                    there = plistlib.load(f).get("EnvironmentVariables")
                there = dict(there) if isinstance(there, dict) else {}
                if there.get("GARRICK_RENAMED_FROM") != old:
                    mark = "plutil -replace EnvironmentVariables -json %s %s" % (
                        shlex.quote(json.dumps(dict(there, GARRICK_RENAMED_FROM=old), ensure_ascii=False)), q(target))
            except (OSError, ValueError, AttributeError, plistlib.InvalidFileException):
                pass
            except TypeError:
                out["state"] = "manual"
                return out
        cmds.append("launchctl bootout gui/$(id -u)/%s" % shlex.quote(label))
        cmds.append("mv -n %s %s" % (q(plist), q(str(plist) + ".retired")))
        if mark:
            cmds.append(mark)
        return out

    want = list(args)
    want[at + 1] = new
    if new == "gr-nightly":
        for i, a in enumerate(want):
            if i > at and Path(a).name == OLD_SCRIPTS[old]:
                want[i] = str(Path(a).with_name(NEW_SCRIPTS[new]))
        stop = want.index("--", at) if "--" in want[at:] else len(want)
        flags = want[at + 2:stop]
        while "--timeout" in flags:                # four steps need the hour, whatever was set for nurture alone
            i = flags.index("--timeout")
            del flags[i:i + 2]
        want[at + 2:stop] = ["--timeout", "3600"] + flags
    env = data.get("EnvironmentVariables")
    env = dict(env) if isinstance(env, dict) else {}
    want_env = dict(env)
    about = shipped_about(new)
    if about:
        want_env["GARRICK_ABOUT"] = about
    want_env["GARRICK_RENAMED_FROM"] = old
    edits = []
    if label != "garrick." + new:
        edits.append("plutil -replace Label -string %s %s" % (shlex.quote("garrick." + new), q(target)))
    if want != args:
        edits.append("plutil -replace ProgramArguments -json %s %s" % (shlex.quote(json.dumps(want)), q(target)))
    for key in ("StandardOutPath", "StandardErrorPath"):
        value = data.get(key)
        if isinstance(value, str) and Path(value).name == "%s.launchd.log" % old:
            edits.append("plutil -replace %s -string %s %s" % (
                key, q(value[:-len("%s.launchd.log" % old)] + "%s.launchd.log" % new), q(target)))
    if want_env != env:
        try:
            edits.append("plutil -replace EnvironmentVariables -json %s %s" % (
                shlex.quote(json.dumps(want_env, ensure_ascii=False)), q(target)))
        except TypeError:                          # a <date> or <data> value, which JSON cannot carry
            out["state"] = "manual"
            return out
    moved = same_place(target, plist)
    if moved and not edits:
        return out                                 # done
    out["state"] = "part" if moved or args[at + 1] == new or label == "garrick." + new else "old"
    for name in dict.fromkeys([label] + (["garrick." + old, "garrick." + new] if out["state"] == "part" else [])):
        cmds.append("launchctl bootout gui/$(id -u)/%s" % shlex.quote(name))
    if not moved:
        cmds.append("mv -n %s %s" % (q(plist), q(target)))
    cmds += edits
    cmds.append("launchctl bootstrap gui/$(id -u) %s" % q(target))
    return out


def say_renames(renames):
    """The report's lines for the plists still running Garrick's jobs under
    their old names, or part way through a rename: one message, then each
    plist and its commands."""
    if not renames:
        return []
    folder = str(Path(renames[0]["plist"]).parent)
    n = len(renames)
    lines = ["", "Garrick's scheduled jobs have new names, which start with gr-, so they read apart from yours "
             "(#275). %d plist%s in %s still need%s the change. Each keeps working as it is until you make it: this "
             "update changes nothing in that folder and runs none of these commands. To make it, run a plist's lines "
             "in Terminal, in order. Each line is safe to run again; launchctl may say a job is not loaded, and mv "
             "that a file is already moved, which is fine. Leave out the last line of a job you keep unloaded." % (
                 n, "" if n == 1 else "s", folder, "s" if n == 1 else "")]
    for r in renames:
        name = Path(r["plist"]).name
        if r["state"] == "retire":
            lines.append("  %s runs %s, which the nightly job gr-nightly now does. Once garrick.gr-nightly is loaded, "
                         "unload this one and set it aside as %s.retired, which launchd does not load. You may delete "
                         "that file afterwards:" % (name, r["job"], name))
        elif r["state"] == "duplicate":
            lines.append("  %s runs %s, and garrick.%s.plist is already there. Unload the old one and set it aside as "
                         "%s.retired, which launchd does not load; you may delete that file afterwards. The last line, "
                         "when there is one, marks garrick.%s.plist with the old name, so the runs from before count "
                         "as its own:" % (name, r["job"], r["new"], name, r["new"]))
        elif r["state"] == "manual":
            lines.append("  %s runs %s, which is now %s, but has a value plutil -json cannot write, a date or data; "
                         "rename it by hand, as docs/extras/scheduled-jobs.md says." % (name, r["job"], r["new"]))
        elif r["state"] == "part":
            lines.append("  %s is part way through its rename from %s to %s. The lines still to run:" % (
                name, r["job"], r["new"]))
        else:
            lines.append("  %s runs %s, which is now %s:" % (name, r["job"], r["new"]))
        lines += ["    " + c for c in r["commands"]]
    if any(r["new"] == "gr-nightly" for r in renames):
        lines.append("  The nightly job now also records effort for the Effort view and rebuilds the status page "
                     "(#276). A job of your own that did either can go: put the checks it ran in "
                     "System/jobs/nightly.local, make that file executable, and unload your job. "
                     "The update does not touch your own jobs.")
    return lines


# --------------------------------------------------------------------------- names in Login Items (#995)

LOGIN_PYTHON = "/usr/bin/python3"       # what Garrick's plists started before each got a launcher; no other program is replaced
LOGIN_WARNING = ("Before you change anything: macOS may ask again for access to a folder, or refuse it, for a job that starts through "
                 "the launcher. If a job stops working, run its lines under \u201cTo go back\u201d, which put python3 back.")
# One string is replaced, the first of ProgramArguments, and every other byte of the plist stays. F and T are the string there and
# the one to put in its place.
LOGIN_EDIT = r"perl -0pi -e 's{(<key>ProgramArguments</key>\s*<array>\s*<string>)\Q$ENV{F}\E(</string>)}{$1$ENV{T}$2}'"


def shipped_jobs():
    """{job: its ProgramArguments as this Garrick ships them} of every plist in extras/jobs/launchd."""
    found = {}
    for path in sorted((JOBS_SOURCE / "launchd").glob("garrick.*.plist")):
        try:
            with path.open("rb") as f:
                found[path.name[len("garrick."):-len(".plist")]] = [str(a) for a in plistlib.load(f)["ProgramArguments"]]
        except Exception:
            continue
    return found


def xml_text(value):
    return value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def can_swap(raw, old, new):
    """Whether LOGIN_EDIT turns `raw`, a plist's bytes, into the same plist with `new` as its first argument: read back, to be sure."""
    pattern = rb"(<key>ProgramArguments</key>\s*<array>\s*<string>)" + re.escape(xml_text(old).encode("utf-8")) + rb"(</string>)"
    edited, n = re.subn(pattern, lambda m: m.group(1) + xml_text(new).encode("utf-8") + m.group(2), raw, count=1)
    try:
        before, after = plistlib.loads(raw), plistlib.loads(edited)
        before["ProgramArguments"][0] = new
        return n == 1 and before == after
    except Exception:
        return False


def login_job(root, args):
    """(job, launcher path) when `args` run one of Garrick's own jobs for this workspace, else None. A job of the user's own, and
    one of Garrick's names with another script, is not one."""
    jobs = shipped_jobs()
    at = next((i for i, a in enumerate(args) if a.endswith("job.py")), None)
    if at is not None and at + 1 < len(args) and same_place(Path(args[at]).parent, root / "System" / "jobs"):
        job = args[at + 1]
        want = jobs.get(job)
        if not want or "--" not in want or "--" not in args[at:]:
            return None
        script = Path(want[want.index("--") + 2]).name
        if script not in [Path(a).name for a in args[args.index("--", at) + 1:]]:
            return None
        return job, root / "System" / "jobs" / "launchers" / Path(want[0]).name
    return None


def login_names(root, coming=()):
    """find_logins(), or nothing at all when it fails: an offer that cannot be made is not an update that fails."""
    try:
        return find_logins(root, coming)
    except Exception:
        return {"offers": [], "stay": []}


def find_logins(root, coming=()):
    """What the update says of the names in Login Items: {"offers": [...], "stay": [sentence]}, for each plist in
    ~/Library/LaunchAgents that runs one of Garrick's jobs for this workspace. `coming` are the launchers this update is about to
    write. Reads, and asks launchctl only whether a job is loaded; writes nothing and runs none of the commands."""
    folder = launch_agents()
    out = {"offers": [], "stay": []}
    if not folder.is_dir():
        return out
    renaming = {r["plist"] for r in old_jobs(root)}
    services = {s["plist"]: s for s in telegram_services(root)}
    program = launchctl_program()
    for plist in sorted(folder.glob("*.plist")):
        try:
            raw = plist.read_bytes()
            data = plistlib.loads(raw)
            args = [str(a) for a in data["ProgramArguments"]]
        except Exception:
            continue
        service = services.get(plist)
        if service:
            at = args.index(str(service["receiver"]))
            job = "gr-telegram"
            launcher = service["receiver"].parent.parent / "jobs" / "launchers" / Path(shipped_jobs()[job][0]).name
        else:
            found = login_job(root, args)
            if not found:
                continue
            job, launcher = found
            at = next(i for i, a in enumerate(args) if a.endswith("job.py"))
        first = args[0]
        name = plist.name
        if first == str(launcher) or (Path(first).name == launcher.name and Path(first).is_file()):
            continue
        label = str(data.get("Label") or plist.stem)
        if str(plist) in renaming:
            out["stay"].append("%s has a new job name to take first; after that, the next update offers its Login Items name." % name)
        elif first != LOGIN_PYTHON or at != 1:
            out["stay"].append("%s runs %s with %s, not %s: it stays as it is." % (name, job, " ".join(args[:at]) or "nothing", LOGIN_PYTHON))
        elif not (os.access(str(launcher), os.X_OK) or str(launcher) in coming):
            out["stay"].append("%s: %s is not there, so it stays as it is. Bring that folder up to date, then update again." % (
                name, launcher))
        elif not can_swap(raw, first, str(launcher)):
            out["stay"].append("%s is laid out in a way the lines below would not change safely: put %s in place of %s, the first "
                               "string of ProgramArguments, by hand." % (name, launcher, LOGIN_PYTHON))
        else:
            loaded = None
            if program:
                r = launchctl_run(program, "print", "gui/%d/%s" % (os.getuid(), label))
                loaded = {0: True, 113: False}.get(r.returncode) if r else None
            out["offers"].append(login_offer(plist, label, launcher, loaded))
    out["stay"] += loaded_without_plist(program, folder)
    return out


def login_offer(plist, label, launcher, loaded):
    quoted = shlex.quote(str(plist))

    def lines(old, new):
        edit = "F=%s T=%s %s %s" % (shlex.quote(xml_text(old)), shlex.quote(xml_text(new)), LOGIN_EDIT, quoted)
        if loaded is False:
            return [edit]
        return ["launchctl bootout gui/$(id -u)/%s" % shlex.quote(label), edit,
                "launchctl bootstrap gui/$(id -u) %s" % quoted,
                "launchctl print gui/$(id -u)/%s" % shlex.quote(label)]          # shows whether the job is loaded
    return {"plist": str(plist), "label": label, "name": launcher.name, "loaded": loaded,
            "commands": lines(LOGIN_PYTHON, str(launcher)), "back": lines(str(launcher), LOGIN_PYTHON)}


def loaded_without_plist(program, folder):
    """The shipped labels that are loaded and have no plist left to change."""
    said = []
    for job in shipped_jobs() if program else ():
        label = "garrick." + job
        r = launchctl_run(program, "print", "gui/%d/%s" % (os.getuid(), label))
        path = re.search(r"(?m)^\s*path = (.+)$", r.stdout) if r and r.returncode == 0 else None
        if path and Path(path.group(1)).parent == folder and not Path(path.group(1)).exists():
            said.append("%s is loaded, but its plist is gone: it keeps its old name until you copy the plist again." % label)
    return said


def say_logins(logins):
    offers, stay = (logins or {}).get("offers") or [], (logins or {}).get("stay") or []
    if not offers and not stay:
        return []
    lines = [""]
    if offers:
        n = len(offers)
        lines += ["%d scheduled job%s still show%s as python3 in Login Items. Garrick's plists now start a launcher named "
                  "after the job. This update changes no plist and runs none of these commands. %s" % (
                      n, "" if n == 1 else "s", "s" if n == 1 else "", LOGIN_WARNING),
                  "To change one, once the update is applied, run its lines in Terminal, in order, while the job is not running: the first "
                  "stops it at once. The last shows the job when it is loaded; if it cannot find it, run the line before it again. Your own "
                  "jobs, and the schedule and options of these, stay as they are."]
        for o in offers:
            lines.append("  %s, as %s:%s" % (Path(o["plist"]).name, o["name"],
                                            " (it is not loaded, so these lines do not load it)" if o["loaded"] is False else
                                            " (leave out the last two lines if you keep it unloaded)" if o["loaded"] is None else ""))
            lines += ["    " + c for c in o["commands"]]
            lines.append("  To go back:")
            lines += ["    " + c for c in o["back"]]
    if stay and not offers:
        lines.append("Names in Login Items: the update offers no change for what is below.")
    lines += ["  " + s for s in stay]
    return lines


def app_folders():
    return [Path.home() / "Applications", Path("/Applications")]


def kept_flags(args):
    """An app's stored flags, less the ones status.py no longer takes: --obsidian
    VAULT and --no-obsidian went in 0.51.0 (#318), and make-app.sh drops them too."""
    out, i = [], 0
    while i < len(args):
        if args[i] == "--obsidian":
            i += 2
            continue
        if args[i] != "--no-obsidian" and not args[i].startswith("--obsidian="):
            out.append(args[i])
        i += 1
    return out


def garrick_apps(root):
    """Each Garrick.app built for this workspace, with the flags make-app.sh
    stored in it, as a rebuild keeps them (kept_flags()): [(app, [flags])].
    macOS only."""
    if not on_mac():
        return []
    out = []
    for folder in app_folders():
        app = folder / "Garrick.app"
        try:
            with (app / "Contents" / "Info.plist").open("rb") as f:
                info = plistlib.load(f)
            same = bool(info.get("GarrickWorkspace")) and Path(str(info["GarrickWorkspace"])).resolve() == root.resolve()
        except (OSError, ValueError, plistlib.InvalidFileException):
            continue
        if info.get("CFBundleIdentifier") == APP_ID and same:
            args = info.get("GarrickStatusArgs")
            out.append((app, kept_flags([str(a) for a in args]) if isinstance(args, list) else []))
    return out


def make_app_env():
    """The environment make-app.sh runs in. Apple's /usr/bin/python3 is a shim that exports SDKROOT, set to the
    unversioned default (.../SDKs/MacOSX.sdk), to every child; make-app.sh reads a SDKROOT as the user's own
    choice and skips its older-SDK fallback (#847). That default is dropped here. A versioned SDKROOT, or one
    outside a folder named SDKs, is the user's, and stays. GARRICK_KEEP_RUNNING: the build leaves an app that runs alone, since
    restart_app() asks it to quit after the build, once, and only when nothing is open in it (#906)."""
    env = dict(os.environ, GARRICK_KEEP_RUNNING="1")
    root = env.get("SDKROOT", "")
    if root and os.path.basename(root.rstrip("/")) == "MacOSX.sdk" and os.path.basename(os.path.dirname(root.rstrip("/"))) == "SDKs":
        del env["SDKROOT"]
    return env


def make_app(cmd):
    """Run make-app.sh; (exit code, its message)."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=900, env=make_app_env())
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 1, str(exc)
    if r.returncode:
        lines = (r.stdout + r.stderr).strip().splitlines()
        # make-app.sh names a fault of the Mac's tools in plain words (#759); the compiler's last line follows it.
        plain = [n.strip()[len("make-app: "):] for n in r.stderr.splitlines()
                 if n.strip().startswith("make-app: This Mac's developer tools")]
        if plain:
            # The plain sentence only: the compiler's last line is a fragment of source (#847).
            return r.returncode, plain[0]
        return r.returncode, lines[-1] if lines else ""
    # The app's place is the last line on stdout. What make-app.sh has to say (an Accessibility reset, a
    # Finder extension that did not build) is on stderr behind `make-app: `, and follows the place as sentences
    # of its own. Any other stderr line is build output, which stays out of the message.
    out = r.stdout.strip().splitlines()
    notes = [n.strip()[len("make-app: "):] for n in r.stderr.splitlines() if n.strip().startswith("make-app: ")]
    notes = [n.rstrip(".:") for n in notes]
    return 0, ". ".join([out[-1] if out else ""] + notes)


def plugin_copies(root):
    """The Obsidian plugin's folder in each vault inside the workspace: its
    top, or a folder one or two down, such as a zone or a wiki."""
    level, vaults = [root], [root]
    for _ in range(2):
        nxt = []
        for folder in level:
            try:
                nxt += [d for d in sorted(folder.iterdir())
                        if d.is_dir() and not d.is_symlink() and not d.name.startswith(".")]
            except OSError:
                pass
        vaults += nxt
        level = nxt
    return [v.joinpath(*PLUGIN) for v in vaults if v.joinpath(*PLUGIN).is_dir()]


def desk_links():
    """Every `desk` on the PATH, and in ~/.local/bin, that is a link to a desk.py: [(link, target)]."""
    seen, out = set(), []
    for folder in os.environ.get("PATH", "").split(os.pathsep) + [str(Path.home() / ".local" / "bin")]:
        link = Path(folder or ".") / "desk"
        if not link.is_symlink() or str(link) in seen:
            continue
        seen.add(str(link))
        target = Path(os.path.join(str(link.parent), os.readlink(str(link))))
        if target.name == "desk.py":
            out.append((link, Path(os.path.abspath(str(target)))))
    return out


def hook_path(word):
    """The full path a hook command word names, or None. One reader of a hook path, written alike in settings_guard.py, update.py
    and here (the hooks stay self-contained: #670): the shell's `$HOME`, `${HOME}` and `~` expand, any other variable the same
    way, and a word that is still not a full path is dropped."""
    path = os.path.expanduser(os.path.expandvars(word))
    return path if os.path.isabs(path) else None


def hook_word(word):
    """The part of a hook command word that may name a hook file, or None (#685's review): a word with no `=` before its
    first `/` and no whitespace, or one with whitespace that names an existing file whole (a quoted path with a space). Any
    other word, such as the one script after `sh -c` that sets a variable, gives its last whitespace-separated token under the
    same test, else nothing, so no setting's value is ever read or shown as a path. Written alike in check.py,
    settings_guard.py and update.py."""
    pieces = word.split()
    for w in (word, pieces[-1] if pieces else ""):
        if not w or "=" in w.split("/", 1)[0]:
            continue
        if any(c.isspace() for c in w):
            full = hook_path(w)
            if not (full and os.path.isfile(full)):
                continue
        return w
    return None


def shown_path(word):
    """A hook path as the settings write it, with the home folder as `~` and a variable as its name, never its value (#670):
    `$HOME/x` and `${HOME}/x` show as `~/x`; a path under the home folder shows with `~`; any other word shows as written."""
    word = "".join(c for c in word if c.isprintable())       # as settings_guard.named_hooks shows it
    for var in ("$HOME", "${HOME}"):
        if word == var or word.startswith(var + "/"):
            return ("~" + word[len(var):])[:200]
    home = str(Path.home())
    if "$" not in word and home not in ("", "/") and (word == home or word.startswith(home + "/")):
        return ("~" + word[len(home):])[:200]
    return word[:200]


def outside_found(root):
    """The extras that run from a Garrick kept outside the workspace, the zone guard, the read guard and the Garrick band, where
    the assistants' settings point at a copy that differs from this Garrick's: [(what, path, shown)]. `path` is the expanded
    path, for reading files only; `shown` is the one to print: as the settings write it, a variable by its name."""
    found = []
    guard = REPO / "extras" / "hooks" / "zone_guard.py"
    band = REPO / "extras" / "mods" / "garrick-band"
    texts = []
    for settings in (Path.home() / ".claude" / "settings.json", Path.home() / ".codex" / "hooks.json"):
        try:
            texts.append(settings.read_text(encoding="utf-8"))
        except OSError:
            pass
    paths = set()
    for text in texts:
        paths |= set(re.findall(r"[^\s\"'=]*zone_guard\.py", text))
    for path in sorted(paths):
        full = hook_path(path)
        there = Path(full) if full else None
        if there and there.is_file() and guard.is_file() and read(there) != read(guard) and not same_place(there, guard):
            found.append(("the zone guard", str(there), shown_path(path)))
    reader = REPO / "extras" / "hooks" / "read_guard.py"
    paths = set()
    for text in texts:
        paths |= set(re.findall(r"[^\s\"'=]*read_guard\.py", text))
    for path in sorted(paths):
        full = hook_path(path)
        there = Path(full) if full else None
        if there and there.is_file() and reader.is_file() and read(there) != read(reader) and not same_place(there, reader):
            found.append(("the read guard", str(there), shown_path(path)))
    dirs = set()
    for text in texts:
        try:
            env = (json.loads(text).get("env") or {})
        except (ValueError, AttributeError, RecursionError):
            continue
        value = env.get("CLAUDE_CODE_PLUGIN_DIRS") if isinstance(env, dict) else None
        if isinstance(value, str):
            dirs |= {d for d in re.split(r"[:,]", value) if d.rstrip("/").endswith("garrick-band")}
    for d in sorted(dirs):
        there = Path(os.path.expanduser(d))
        if not (there.is_dir() and band.is_dir() and not same_place(there, band)):
            continue
        # The band says it is stale from the commit in its download's VERSION, so a download of an older
        # release is refreshed even when every band file matches (#515): the update and the band decide alike.
        if any(read(there / f.relative_to(band)) != read(f) for f in band.rglob("*") if f.is_file()) \
                or band_refresh(there, root) is not None or band_behind(there):
            found.append(("the Garrick band", str(there), str(there)))
    return found


# The hook files Garrick ships in extras/hooks/, by name. The refresh of a kept download (#672) copies these and nothing else.
HOOK_FILES = ("zone_guard.py", "read_guard.py", "parked_hint.py", "waiting_hook.py", "README.md")
NO_PROMPT = False       # --json: nobody is asked in the middle of the report
REFRESH_HOOKS = False   # --apply --refresh-hooks: the user's yes to the kept hooks refresh, given in the session (#680)


def hook_words(root):
    """Each Garrick hook path the assistants' settings name in a hook `command`, as the settings write it: [(word, full path or
    None)], once each. The settings are read as JSON and only the words of each hook `command` count, split as a shell splits
    them, as settings_guard.hook_scripts does: a permission rule or a server entry that names a hook file is no hook."""
    out, seen = [], set()
    name = re.compile(r".*(?:zone_guard|read_guard|parked_hint|waiting_hook)\.py", re.S)

    def walk(node):
        if isinstance(node, dict):
            command = node.get("command")
            if isinstance(command, str):
                try:
                    words = shlex.split(command)
                except ValueError:
                    words = command.split()
                for word in words:
                    word = hook_word(word) if name.fullmatch(word) else None
                    if word and name.fullmatch(word) and word not in seen:
                        seen.add(word)
                        out.append((word, hook_path(word)))
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)
    for settings in (Path.home() / ".claude" / "settings.json", Path.home() / ".codex" / "hooks.json"):
        try:
            walk(json.loads(settings.read_text(encoding="utf-8")))
        except (OSError, ValueError, RecursionError):
            continue
    return out


def hook_refresh(folder, root):
    """The names of Garrick's own hook files in `folder`, a Garrick download's `extras/hooks/` that the settings name, that
    differ from this Garrick's or are missing there: the files a refresh would copy (#672). None when no refresh is offered: the
    folder is not an `extras/hooks/` outside the workspace and the running Garrick, it is in a git clone or is, or is under, a
    link, it lies outside the home folder, a file in it is a link or has another hard link, or nothing differs. Reads files only. A folder inside the
    workspace is never written."""
    folder = Path(os.path.abspath(str(folder)))
    ours = REPO / "extras" / "hooks"
    if folder.name != "hooks" or folder.parent.name != "extras" or same_place(folder, ours) or not ours.is_dir():
        return None
    if inside(folder, root) or inside(root, folder):
        return None
    home = Path(os.path.abspath(str(Path.home())))
    if home not in folder.parents:
        return None                      # a download outside the home folder is named, never written
    here = folder
    while True:
        if here.is_symlink() or (here / ".git").exists():
            return None                  # a link, or a clone: git updates it, not this step
        if here == home:
            break
        here = here.parent
    names = []
    for name in HOOK_FILES:
        source = ours / name
        if not source.is_file():
            continue
        dest = folder / name
        if dest.is_symlink() or (dest.exists() and not dest.is_file()):
            return None
        try:
            if dest.exists() and dest.stat().st_nlink > 1:
                return None              # a hard link: another name for a file that may be outside this folder
        except OSError:
            return None
        if read(dest) != read(source):
            names.append(name)
    return names or None


def hooks_current(folder):
    """Whether every hook file Garrick ships is in `folder` as this Garrick has it."""
    ours = REPO / "extras" / "hooks"
    shipped_here = [name for name in HOOK_FILES if (ours / name).is_file()]
    return bool(shipped_here) and all(read(Path(folder) / name) == read(ours / name) for name in shipped_here)


def put_file(dest, data):
    """Write `data` as `dest` through a temporary file in the same folder and `os.replace`: a link at `dest` is replaced, never
    followed. The file keeps the mode `dest` had, else 0644."""
    dest = Path(dest)
    try:
        mode = dest.stat().st_mode & 0o777
    except OSError:
        mode = 0o644
    fd, tmp = tempfile.mkstemp(prefix=".garrick-", dir=str(dest.parent))
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.chmod(tmp, mode)
        os.replace(tmp, str(dest))
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def refresh_hooks(root, folder, shown=None, tty=None, accepted=None):
    """On a yes, copy this Garrick's own hook files over the ones in `folder` that differ (`hook_refresh` says which, checked
    again here), and say what was copied. The yes is `--refresh-hooks` (`accepted`, by default REFRESH_HOOKS: #680), or, without
    it, one typed at a terminal. With nobody to ask, or a no, nothing is copied and the line names the flag. A file that cannot be
    written is put back as it was, and so is every file already copied. Writes no other file and never a settings file."""
    names = hook_refresh(folder, root)
    shown = shown or shown_path(str(folder))        # as the settings write it: a variable by its name, never its value
    left = said_with("The kept hooks at %s were left as they are: they are no longer a folder this update may write." % shown, NEED_HOOKS_OWN)
    if not names:
        # a step before this one may have put this Garrick's own hooks there, with the whole kept copy (#955): then nothing is left to say
        return "" if hooks_current(folder) else left
    if accepted is None:
        accepted = REFRESH_HOOKS
    if accepted:
        yes = True
    else:
        if tty is None:
            try:
                tty = bool(sys.stdin.isatty() and sys.stdout.isatty()) and not NO_PROMPT
            except (AttributeError, ValueError):
                tty = False
        question = "Copy %s from this Garrick over the kept hooks at %s?" % (", ".join(names), shown)
        try:
            yes = ask(question, False, tty)
        except EOFError:
            yes = False
    if not yes:
        return said_with("Nothing was copied to the kept hooks at %s%s. To copy %s from this Garrick over them, run the update again "
                         "with --apply --refresh-hooks. Your settings are not changed." % (
                             shown, "" if tty else ": nobody could be asked", ", ".join(names)), NEED_HOOKS, "hooks-refresh", HOOKS_WORD)
    names = hook_refresh(folder, root)           # again, after the yes: a link or a clone that appeared meanwhile ends it
    if not names:
        return left
    folder = Path(os.path.abspath(str(folder)))
    ours = REPO / "extras" / "hooks"
    before, wrote = {}, []
    try:
        for name in names:
            before[name] = read(folder / name)
            put_file(folder / name, (ours / name).read_bytes())
            wrote.append(name)
    except OSError as exc:
        for name in before:
            try:
                if before[name] is None:
                    (folder / name).unlink()
                else:
                    put_file(folder / name, before[name])
            except OSError:
                pass
        return said_with("The kept hooks at %s were not refreshed: %s. Each file was put back as it was. Copy extras/hooks/ from this "
                         "Garrick over them by hand." % (shown, exc.strerror or type(exc).__name__), NEED_HOOKS_OWN)
    return "Kept hooks: %s now holds this Garrick's %s. Your settings are not changed." % (shown, ", ".join(wrote))


BAND_PATH = ("extras", "mods", "garrick-band")
BAND_BY_HAND = ("Get a newer Garrick: for a download, unpack the release from "
                "https://github.com/iamvenuti/garrick/releases/latest/download/garrick.zip and point CLAUDE_CODE_PLUGIN_DIRS "
                "in ~/.claude/settings.json at its extras/mods/garrick-band; for a clone, run: git -C %s pull")


def version_commit(top):
    """The commit a Garrick download's VERSION names, or "" for a clone, whose VERSION still holds git's placeholder."""
    for line in (read_text(top / "VERSION") or "").splitlines():
        key, sep, value = line.partition(":")
        if sep and key.strip() == "commit" and re.fullmatch(r"[0-9a-f]{4,40}", value.strip()):
            return value.strip()
    return ""


def read_text(path):
    try:
        return Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def release_of(top, waiting=False):
    """The release a Garrick folder is: the newest in its CHANGELOG.md, such as "0.63.1"; "" when it has
    none, or, with `waiting`, when lines wait under Unreleased, which no release download holds."""
    lib = install.lib()
    text = read_text(Path(top) / "CHANGELOG.md") or ""
    if waiting and any(part.lower().startswith("[unreleased]") and re.search(r"(?m)^- ", part)
                       for part in re.split(r"(?m)^## ", text)):
        return ""
    for line in text.splitlines():
        m = re.match(r"^## \[([^\]]+)\]", line)
        if m and m.group(1).lower() != "unreleased" and lib.release_key(m.group(1)):
            return m.group(1).lstrip("v")
    return ""


def band_refresh(there, root):
    """(top, old release, new release) when the band at `there` is in an unmodified-looking release download
    older than this Garrick's own release, which an update may replace; None for a clone, a link, a copy that
    is not a whole Garrick folder, or a Garrick that is not itself a release. Reads files only: whether the
    copy still holds the files it came with is checked when the step runs, against the release it names."""
    if not Path(there).is_absolute():
        return None                      # a relative entry names whatever folder the update runs in
    top = Path(there).parent.parent.parent
    if not top.name or same_place(top, REPO) or inside(top, root) or inside(root, top):
        return None                      # the running Garrick, or one that holds the workspace or is held by it
    if not (top / "install.py").is_file() or not (top / "update.py").is_file() or top.is_symlink():
        return None
    if not same_place(top.joinpath(*BAND_PATH), there) or (top / ".git").exists() or not version_commit(top):
        return None
    old = release_of(top, waiting=True)
    new = release_of(REPO, waiting=True) if version_commit(REPO) else ""
    key = install.lib().release_key
    if not old or not new or not (key(old) < key(new)):
        return None
    return top, old, new


def hashes_after(mine, newer, old):
    """Whether `mine`, a copy's release-hashes.json, is the one Garrick commits just after the tag of release `old`: it ends
    with that release, and everything it records is in `newer`, the newer release's own. That commit is the only difference
    between the tag and the main a person may have downloaded, and it is no change of theirs (#898). Anything else is False."""
    try:
        a, b = json.loads(mine), json.loads(newer)
        if set(a) - {"trees"} != {"releases", "paths", "zone"} or a["releases"][-1:] != ["v" + old] or not set(a["releases"]) <= set(b["releases"]):
            return False
        if any(b.get("trees", {}).get(tag) != tree for tag, tree in a.get("trees", {}).items()):
            return False
        return all(set(have) <= set(b[kind].get(path, ())) for kind in ("paths", "zone") for path, have in a[kind].items())
    except (TypeError, ValueError, KeyError, AttributeError):
        return False


def band_behind(there):
    """Whether the Garrick the band at `there` came in names an older commit than this Garrick, as garrick_lib.stale_bands() reads
    the two: what Settings and the check warn about once this update is in, whatever the band's own files hold (#898)."""
    lib = install.lib()

    def named(top):
        fields = {}
        for line in (read_text(Path(top) / "VERSION") or "").splitlines():
            key, sep, value = line.partition(":")
            if sep and not line.startswith("#"):
                fields[key.strip()] = value.strip()
        return lib._commit_date(fields)

    own = named(Path(there).parent.parent.parent)
    mine = named(REPO) or lib._commit_date(install.source_version())         # a clone's VERSION names none: git is asked
    if own is None or mine is None or own[0].startswith(mine[0]) or mine[0].startswith(own[0]):
        return False
    return not (own[1] and mine[1] and own[1] > mine[1])


def refresh_band(root, top, old, new):
    """Replace the Garrick download at `top` with release `new`: download the release `old` the copy says it
    is and check the copy against it, so a copy with changes of its own is left; download `new`; move the
    old copy beside itself with its commit in the name, never deleting it; put the new one in its place. The
    only call that reaches the network is release.py's, and it is made here, when the step runs."""
    top = Path(top)
    lib = install.lib()                  # puts System/tools on the path, where release.py is
    import release
    try:
        repo = lib.release_repository(root)
        commit = version_commit(top)
        aside = top.with_name("%s-%s" % (top.name, commit))
        if aside.exists() or aside.is_symlink():
            return said_with("The Garrick band at %s was not refreshed: %s already exists. %s" % (top, aside, BAND_BY_HAND % top), NEED_BAND)
        tmp = Path(tempfile.mkdtemp(prefix="garrick-band-")).resolve()
        try:
            got = {}
            for tag in ("v" + old, "v" + new):
                data = release.fetch(release.ARCHIVE % (repo, tag), root, release.DOWNLOAD_TIMEOUT, limit=release.MAX_ARCHIVE)
                got[tag] = release.unpack(data, tmp / tag)
            for f in sorted(x for x in got["v" + old].rglob("*") if x.is_file()):
                if f.name == "VERSION" and f.parent == got["v" + old]:
                    continue             # git's abbreviation of the commit is as long as its repository needs
                if f.name == RELEASE_HASHES.name and f.parent == got["v" + old] and \
                        hashes_after(read(top / f.name), read(got["v" + new] / f.name), old):
                    continue             # a copy of main from just after the tag: Garrick's own record, rewritten once the tag is there
                if read(top / f.relative_to(got["v" + old])) != f.read_bytes():
                    return said_with("The Garrick band at %s was left as it is: its files differ from Garrick %s, which it says it is. %s"
                                     % (top, old, BAND_BY_HAND % top), NEED_BAND)
            os.rename(str(top), str(aside))
            try:
                shutil.move(str(got["v" + new]), str(top))
            except OSError:
                if top.exists():
                    shutil.rmtree(str(top), ignore_errors=True)
                try:
                    os.rename(str(aside), str(top))
                except OSError:
                    return said_with("The Garrick band was not refreshed, and its old copy could not be put back: it is now at %s, "
                                     "not at %s. Move it back by hand." % (aside, top), NEED_BAND_OFF)
                raise
        finally:
            shutil.rmtree(str(tmp), ignore_errors=True)
    except (OSError, ValueError, http.client.HTTPException, release.ReleaseError, install.InstallError) as exc:
        return said_with("The Garrick band at %s was not refreshed: %s. %s" % (top, exc, BAND_BY_HAND % top), NEED_BAND)
    return "Garrick band: %s is now Garrick %s; the old copy, Garrick %s, is at %s." % (top, new, old, aside)


# --------------------------------------------------------------------------- the parts outside the workspace (#860, #862)

# The files of the kept copy that the parts run from, and the VERSION the band reads its commit from: when one differs
# from this Garrick's, the update replaces the kept copy.
KEPT_PARTS = (("VERSION",), install.BAND_IN_RELEASE, install.SIDEBAR_IN_RELEASE)


def kept_files(top):
    out = []
    for rel in KEPT_PARTS:
        there = Path(top).joinpath(*rel)
        if there.is_dir():
            out += [f.relative_to(top) for f in sorted(there.rglob("*")) if f.is_file()]
        else:
            out.append(Path(*rel))
    return out


def kept_refreshable(root):
    """Whether the update may refresh the kept copy: a Garrick, no link, not this Garrick, neither in the workspace nor
    holding it. One it may not is said by the band's own step instead (L11)."""
    kept = install.kept_release()
    return install.is_garrick(kept) and not kept.is_symlink() and not same_place(kept, REPO) and not inside(kept, root) \
        and not inside(root, kept)


def kept_stale(root):
    """The kept copy (install.kept_release()), when it is a Garrick that is not this one and its parts differ
    from this Garrick's; None otherwise. A copy in the workspace, or one that holds it, is never touched."""
    kept = install.kept_release()
    if not kept_refreshable(root):
        return None
    mine, theirs = set(kept_files(REPO)), set(kept_files(kept))
    if mine != theirs or any(read(kept / rel) != read(REPO / rel) for rel in mine):
        return kept
    return None


def kept_aside(kept):
    name = "%s-%s" % (kept.name, version_commit(kept) or release_of(kept) or datetime.datetime.now().strftime("%Y%m%d-%H%M%S"))
    aside = kept.with_name(name)
    n = 1
    while aside.exists() or aside.is_symlink():
        n += 1
        aside = kept.with_name("%s-%d" % (name, n))
    return aside


def older_asides(kept, keep):
    """The copies an earlier refresh moved aside beside the kept copy, but `keep` (L4): a folder named as kept_aside names one
    (the kept copy's name, then a commit, a release or a time, then perhaps a count), that is a Garrick and no link. Anything
    else beside it is not Garrick's to remove."""
    name = re.compile(r"^%s-(?:[0-9a-f]{4,40}|\d+(?:\.\d+)+|\d{8}-\d{6})(?:-\d+)?$" % re.escape(kept.name))
    try:
        found = sorted(kept.parent.iterdir())
    except OSError:
        return []
    return [p for p in found if name.match(p.name) and not p.is_symlink() and p.is_dir() and install.is_garrick(p)
            and not same_place(p, keep) and not same_place(p, REPO) and not inside(REPO, p)]


class AsideKept(Exception):
    """Why a copy moved aside is not removed, as the end of "Kept <folder>: "."""


def blob(data):
    """The name git gives this content, so that a copy on disk is compared with a release by what git already knows."""
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


VERSION_VALUES = re.compile(rb"(?m)^(commit|date):[ ]*(.*)$")
VERSION_AS_WRITTEN = {"commit": "$Format:%h$", "date": "$Format:%cs$"}


def version_parts(data):
    """(VERSION without its two values, {"commit": ..., "date": ...}): git fills the values in when it makes a download."""
    values = {m.group(1).decode(): m.group(2).decode("utf-8", "replace") for m in VERSION_VALUES.finditer(data)}
    return VERSION_VALUES.sub(rb"\1:", data), values


def tree_digest(blobs):
    """One fingerprint of a whole Garrick: every path with its content's name, nothing left out."""
    return digest("".join("%s\0%s\n" % (path, blobs[path]) for path in sorted(blobs)).encode("utf-8", "surrogateescape"))


def release_trees():
    """{tag: {"commit", "date", "files"}} of release-hashes.json: each release whole, as tree_digest() reads it. {} when it does not read."""
    try:
        trees = json.loads(RELEASE_HASHES.read_text(encoding="utf-8")).get("trees")
    except (OSError, ValueError, AttributeError):
        return {}
    return {tag: t for tag, t in trees.items() if isinstance(t, dict)} if isinstance(trees, dict) else {}


def file_mark(st):
    """What changes when a file is written, replaced or swapped."""
    return st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns


def system_file(name, folder, data, beside):
    """Whether macOS or Python wrote this file by itself: Finder's .DS_Store, or the bytecode of a module that is there. It is told
    by its content as well as its name, so a file of the person's that only has such a name is not taken for one."""
    if name == ".DS_Store":
        return data[:8] == b"\0\0\0\1Bud1"
    m = re.match(r"^(.+)\.[A-Za-z]+-\d+(?:\.opt-\w+)?\.pyc$", name)
    return bool(m) and folder == "__pycache__" and m.group(1) + ".py" in beside and len(data) >= 16 and data[2:4] == b"\r\n"


def copy_seen(top, contents=True):
    """Everything in the copy at `top`: ({path: blob}, {path: file_mark}, [folders, deepest first]). Files the system wrote are in the
    marks and not in the blobs. Without `contents` nothing is read: the marks and folders alone. Raises AsideKept for a link, for what
    is neither a file nor a folder, and for what cannot be read."""
    blobs, marks, folders = {}, {}, []

    def walk(folder, rel, beside):
        names = sorted(os.listdir(str(folder)))
        for name in names:
            path, here = folder / name, rel + "/" + name if rel else name
            st = os.lstat(str(path))
            if stat.S_ISLNK(st.st_mode):
                raise AsideKept("it holds a link, %s, which no release does" % here)
            if stat.S_ISDIR(st.st_mode):
                walk(path, here, names)
                folders.append(here)
            elif not stat.S_ISREG(st.st_mode):
                raise AsideKept("it holds %s, which is not a plain file" % here)
            else:
                marks[here] = file_mark(st)
                if contents:
                    data = path.read_bytes()
                    if not system_file(name, folder.name, data, beside):
                        blobs[here] = blob(data)
    try:
        walk(Path(top), "", ())
    except OSError as exc:
        raise AsideKept("%s could not be read (%s), so Garrick cannot tell whether you changed it" % (
            os.path.relpath(exc.filename, str(top)) if exc.filename else "a file in it", exc.strerror or exc))
    return blobs, marks, folders


ASIDE_TIME = re.compile(r"^\d{8}-\d{6}(?:-\d+)?$")
CANNOT_TELL = "so Garrick cannot tell whether you changed it"


def aside_unchanged(kept, aside, trees):
    """The marks and folders of the copy at `aside` when it is, whole, the release it names: every file of that release as it was
    shipped, and nothing else but what the system wrote. Anything else raises AsideKept with why (#907)."""
    if ASIDE_TIME.match(aside.name[len(kept.name) + 1:]):
        raise AsideKept("its name gives a time and no release, " + CANNOT_TELL)
    blobs, marks, folders = copy_seen(aside)
    raw = read(aside / "VERSION")
    if raw is None or "VERSION" not in blobs:
        raise AsideKept("it has no VERSION file, " + CANNOT_TELL)
    rest, values = version_parts(raw)
    if values == VERSION_AS_WRITTEN:                  # a copy of a clone: its release is the one its notes open with
        tag = "v" + release_of(aside)
        if tag not in trees:
            raise AsideKept("it does not say which release it is, " + CANNOT_TELL)
    else:
        commit = version_commit(aside)
        named = [t for t, r in trees.items() if len(commit) >= 7 and str(r.get("commit", "")).startswith(commit)]
        if len(named) != 1:
            raise AsideKept("it is not from a release Garrick knows%s, %s" % (" (commit %s)" % commit if commit else "", CANNOT_TELL))
        tag = named[0]
        if values != {"commit": commit, "date": trees[tag].get("date")}:
            raise AsideKept("its VERSION file differs from Garrick %s, so it may hold changes of yours" % tag.lstrip("v"))
    blobs["VERSION"] = blob(rest)
    shipped_in = {"/".join(path.split("/")[:n]) for path in blobs for n in range(1, path.count("/") + 1)}
    own = [f for f in folders if f not in shipped_in and f.rsplit("/", 1)[-1] != "__pycache__"]
    if own or tree_digest(blobs) != trees[tag].get("files"):
        raise AsideKept("its files differ from Garrick %s, so it may hold changes of yours" % tag.lstrip("v"))
    return marks, folders


def remove_aside(aside, marks, folders):
    """Remove the copy at `aside`, which aside_unchanged() has just read, and nothing it has not read: the copy is looked at once more
    before the first file goes, each file again right before it goes, and a folder goes only once it is empty. So what a person
    saves there in the meantime stays. The files that make it a Garrick go last: an update that stopped halfway still names the rest."""
    _, now, still = copy_seen(aside, contents=False)
    if now != marks or still != folders:
        raise AsideKept("it changed while Garrick compared it")
    last = ("install.py", "update.py")
    for rel in sorted(marks, key=lambda r: (r in last, r.startswith("/".join(install.BAND_IN_RELEASE) + "/"), r)):
        path = aside / rel
        if file_mark(os.lstat(str(path))) != marks[rel]:
            raise AsideKept("%s changed while the copy was being removed, so the rest of it stays" % rel)
        path.unlink()
    for rel in folders + [""]:
        os.rmdir(str(aside / rel))


def clear_asides(kept, keep):
    """Remove the copies earlier updates moved aside, but `keep`, that are still exactly the release they name; keep every other one, and
    say which and why (#907). A list of sentences."""
    gone, said, trees = 0, [], release_trees()
    for older in older_asides(kept, keep):
        try:
            remove_aside(older, *aside_unchanged(kept, older, trees))
            gone += 1
        except AsideKept as why:
            said.append("Kept the older copy at %s: %s." % (older, why))
        except OSError as exc:
            said.append("The older copy at %s could not be removed whole (%s); what is left of it is still there." % (
                older, exc.strerror or exc))
    if gone:
        said.insert(0, "%d older cop%s put aside by earlier updates %s removed, still as Garrick shipped %s." % (
            (gone,) + (("y", "was", "it") if gone == 1 else ("ies", "were", "them"))))
    return said


def refresh_kept(kept, if_unchanged=False):
    """Move the kept copy aside and put a copy of this Garrick in its place, so every path that names it stays right. A copy
    that cannot be made puts the old one back. The copy just moved aside is kept; older ones an earlier refresh left go only when
    clear_asides() has shown that they hold nothing of the person's (L4, #907). With `if_unchanged`, which the app's own step asks for
    (#1056), a copy that is not, whole, the release it names is left where it is, and so is one this cannot tell of: it is looked at
    here, just before it would be moved."""
    if if_unchanged:
        try:
            aside_unchanged(kept, kept, release_trees())
        except AsideKept as why:
            return said_with("The Garrick kept at %s was left as it is: %s." % (kept, why), NEED_KEPT)
    aside = kept_aside(kept)
    try:
        os.rename(str(kept), str(aside))
        try:
            install.copy_garrick(REPO, kept)
        except (OSError, subprocess.SubprocessError):         # a git that timed out is no OSError (L3)
            shutil.rmtree(str(kept), ignore_errors=True)
            os.rename(str(aside), str(kept))
            raise
    except (OSError, subprocess.SubprocessError) as exc:
        return said_with("The Garrick kept at %s was not refreshed: %s." % (kept, getattr(exc, "strerror", None) or exc), NEED_KEPT)
    return " ".join(["The Garrick kept at %s is now this one; the old copy is at %s." % (kept, aside)] + clear_asides(kept, aside))


def band_step(root, first):
    """Turn the band on, or keep it on: the kept copy, then the settings line. Once it is on the first time, the
    marker records it, so the update says it only once."""
    try:
        said = install.band_on(REPO)
    except (OSError, subprocess.SubprocessError, ValueError) as exc:      # a lone surrogate in a settings file (N3)
        return said_with("The Garrick band is not on: %s." % install.outside_failed(exc), NEED_BAND_OFF)
    on = install.band_line_state()[0] == "on"
    if first and on:
        said.append(marker_said(root, "band"))
    return said_with(" ".join(said) or "The Garrick band was already on.", "" if on else NEED_BAND_OFF)


def sidebar_step(root, first):
    """Turn the cmux sidebar on, or keep it on. Once it is on the first time, the marker records it."""
    try:
        said = install.sidebar_on(REPO)
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        return said_with("The cmux sidebar is not on: %s." % install.outside_failed(exc), NEED_SIDEBAR)
    link = Path.home().joinpath(*install.SIDEBAR_LINK)
    if first and link.is_symlink() and same_place(link, install.kept_release().joinpath(*install.SIDEBAR_IN_RELEASE)):
        said.append(marker_said(root, "cmux-sidebar"))    # only Garrick's own link: one of the person's is theirs (L11)
    unsure = any(line.startswith(("cmux did not select", "Which sidebar cmux has selected could not be read")) for line in said)
    return said_with(" ".join(said) or "The cmux sidebar was already on.",
                     NEED_SIDEBAR if unsure or sidebar_needs(install.kept_release()) else "")


def marker_said(root, part):
    """Record `part` as on, once, and say what that changed: the steps run after the update's own commits, so the settings file is left
    changed and not committed (L5). A file that is a link, or does not read, is not written, and that is said."""
    if install.set_markers(root, [part]):
        return ('System/garrick-settings.json now says "%s": true, so the update says this once; that change is not committed, '
                "so commit it with your next one." % part)
    return ('"%s": true was not recorded in System/garrick-settings.json, which is a link or does not read, so the next update says this '
            "again." % part)


def sidebar_needs(kept):
    """What of the sidebar is not in place: the link, or a key of cmux.json. [] when nothing is missing, or when what is
    there is the user's own (a file in the link's place, a cmux.json that does not read), which the step leaves."""
    out = []
    link = Path.home().joinpath(*install.SIDEBAR_LINK)
    if not (link.exists() or link.is_symlink()) or not install.is_garrick(kept):
        out.append("the link")
    path = Path.home().joinpath(*install.CMUX_JSON)
    try:
        data = install.read_jsonc(path.read_text(encoding="utf-8")) if path.exists() else {}
    except (OSError, ValueError):
        data = None
    if isinstance(data, dict) and isinstance(data.get("sidebar", {}), dict) and install.sidebar_missing(data):
        out.append("its settings in ~/.config/cmux/cmux.json")
    return out


FINDER_ID = "local.garrick.status.finder"


def finder_election():
    """The Finder menu's election as pluginkit answers it, read as make-app.sh reads it: "+" on, "-" switched off in System
    Settings, "" none made, None when pluginkit does not answer."""
    try:
        done = subprocess.run(["pluginkit", "-m", "-i", FINDER_ID], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0:
        return None
    for line in done.stdout.splitlines():
        if line.strip().startswith(("+", "-")):
            return line.strip()[0]
    return ""


def finder_steps(root, folder):
    """The Finder menu after a rebuild into an Applications folder (#860): make-app.sh switches it on unless "finder" is false
    or the person switched it off in System Settings (a "-" election), which the build keeps (N2). With no marker, the step
    says so once, with how to turn it off, and records it, only once the menu is on after the rebuild. A menu that was on and
    is not after the rebuild is said, not taken for the person's own off."""
    if os.environ.get(install.NO_OUTSIDE) == "1" or not any(
            same_place(folder, there) for there in (Path.home() / "Applications", Path("/Applications"))):
        return []
    markers = install.part_markers(root)
    if markers is None:
        return [(said_with("System/garrick-settings.json does not read, so the rebuild leaves the Finder menu as it is", NEED_SETTINGS), None)]
    if markers.get("finder") is False:
        return []
    before = finder_election()
    if "finder" in markers:
        return [("Check that the Finder menu, on before this rebuild, is still on after it", finder_kept)] if before == "+" else []
    if before == "-":
        return [(said_with("The Finder menu stays off, as you switched it off in System Settings. To turn it on, switch Garrick on under "
                           "Login Items & Extensions"), None)]
    if before == "+":                    # on already, as a 0.96.0 install leaves it, with no marker (L11): not said to come on
        return [("The Finder menu is on and stays on with this rebuild. To turn it off, %s" % install.TURN_OFF["finder"],
                 lambda: finder_said(root) if finder_election() == "+" else finder_kept())]
    return [("The Finder menu comes on with this rebuild, once, as every install now has it. To turn it off, %s"
             % install.TURN_OFF["finder"], lambda: finder_said(root))]


def finder_said(root):
    after = finder_election()
    if after != "+":
        return said_with("The Finder menu is not on after the rebuild (%s), so nothing was recorded and the next update says this again. "
                         "To turn it on, switch Garrick on under Login Items & Extensions." % (
                             "pluginkit did not answer" if after is None else "it is switched off" if after == "-" else "no choice is made"),
                         NEED_FINDER)
    return "The Finder menu is on: right-click a folder of a project in Finder and choose Garrick. To turn it off, %s. %s" % (
        install.TURN_OFF["finder"], marker_said(root, "finder"))


def finder_kept():
    """A menu that was on before the rebuild: make-app.sh switches it off and on again, and a failed second switch leaves it
    off. That off is the build's, not the person's, so it is said here (N2)."""
    if finder_election() == "+":
        return "The Finder menu is still on."
    return said_with("The Finder menu was on before this rebuild and is not now: the rebuild could not switch it back on. Switch Garrick "
                     "on under Login Items & Extensions; the next rebuild would take this off for your own choice and leave it off.",
                     NEED_FINDER)


def kept_band(root, path):
    """Whether the band at `path` is in the copy an install keeps, which outside_steps() replaces from this Garrick."""
    return install.part_markers(root) is not None and \
        same_place(install.kept_release().joinpath(*install.BAND_IN_RELEASE), path) and install.claude_installed() and \
        (install.part_markers(root) or {}).get("band", True) and kept_refreshable(root)


def outside_part_step(root, what, path, shown):
    """The step of a guard or a band that runs from another Garrick than this one: a band in a download as it was released is refreshed;
    anything else is the person's own, and the report says what to do."""
    again = band_refresh(path, root) if what == "the Garrick band" else None
    if again:
        top, old, new = again
        aside = top.with_name("%s-%s" % (top.name, version_commit(top)))
        return (said_with("Refresh the Garrick band kept at %s, a download of Garrick %s: download Garrick %s from GitHub, "
                          "move %s to %s, and put the new one in its place" % (top, old, new, top, aside), top=top),
                lambda top=top, old=old, new=new: refresh_band(root, top, old, new))
    line = ("%s runs from %s, which differs from this Garrick's. Point your assistant's settings at a newer "
            "Garrick you keep outside the workspace" % (what[0].upper() + what[1:], shown))
    if what == "the Garrick band":
        line += ". " + BAND_BY_HAND % Path(path).parent.parent.parent
    return said_with(line, NEED_BAND if what == "the Garrick band" else NEED_HOOKS_OWN), None


def band_steps(root, if_unchanged=False):
    """The band's own steps of an update and no other: what Settings › About's Update the band runs (--band, #898). The places come from the
    assistant's settings and the kept copy, never from the caller."""
    steps = [outside_part_step(root, what, path, shown) for what, path, shown in outside_found(root)
             if what == "the Garrick band" and not kept_band(root, path)]
    return steps + outside_steps(root, sidebar=False, if_unchanged=if_unchanged)


def hooks_only(root, apply):
    """The kept hooks' own step of an update and no other: what the button beside its line in the app runs (--hooks, #955). The folders come
    from the assistant's settings, never from the caller, and each is held to hook_refresh()'s rules, as in an update. Only from the
    release the workspace runs. {"applied", "then", "needs"}; `needs` is empty once every guard is this Garrick's."""
    same_release(root, "The guard hooks come")
    steps, seen = [], set()
    for word, full in hook_words(root):
        folder = Path(full).parent if full else None
        if folder is None or folder in seen:
            continue
        seen.add(folder)
        names = hook_refresh(folder, root)
        if names:
            shown = shown_path(word).rsplit("/", 1)[0]
            steps.append(("Copy %s from this Garrick over the kept hooks at %s" % (", ".join(names), shown),
                          lambda folder=folder, shown=shown: refresh_hooks(root, folder, shown, accepted=True)))
    then = run_steps(steps) if apply else [what for what, _ in steps]
    if apply:
        then += [to_do(outside_part_step(root, what, path, shown)[0]) for what, path, shown in outside_found(root) if what != "the Garrick band"]
    return {"applied": bool(apply), "then": then, "needs": asked(then)}


def same_release(root, what):
    mine, theirs = release_of(REPO), install.lib().workspace_release(root)
    if not mine or mine != theirs:
        raise UpdateError("%s from Garrick %s, and this workspace runs %s. Nothing was changed." % (
            what, mine or "an unknown release", theirs or "an unknown release"))


def band_only(root, apply, if_unchanged=False):
    """{"then": [what each step said, or would do], "applied"}. Only from the release the workspace runs: another one's band would not match it."""
    same_release(root, "The band comes")
    steps = band_steps(root, if_unchanged)
    return {"applied": bool(apply), "then": run_steps(steps) if apply else [what for what, _ in steps]}


def outside_steps(root, sidebar=True, if_unchanged=False):
    """The steps that turn on, or keep on, the parts outside the workspace (#860, #862): none for a part whose marker
    is false, or whose program this Mac lacks; none at all when System/garrick-settings.json does not read (an update
    never turns on what it cannot read). A part with no marker is turned on once, and the step says how to turn it off."""
    if os.environ.get(install.NO_OUTSIDE) == "1":
        return []
    claude = install.claude_installed()
    markers = install.part_markers(root)
    cmux = install.cmux_cli()
    if markers is None:
        if claude or cmux:
            return [(said_with("System/garrick-settings.json does not read, so the Garrick band and the cmux sidebar are left as they "
                               "are. Mend the file, then update again", NEED_SETTINGS), None)]
        return []
    steps = []
    band = markers.get("band", True) and claude
    side = sidebar and markers.get("cmux-sidebar", True) and bool(cmux)
    stale = kept_stale(root) if band or side else None
    if stale:
        steps.append((said_with("Refresh the Garrick kept at %s, which the band and the cmux sidebar run from: move it beside itself, "
                                "copy this Garrick in its place, and remove any older copy an earlier update put there that is still as "
                                "Garrick shipped it" % stale, top=stale), lambda kept=stale: refresh_kept(kept, if_unchanged)))
    if band:
        state, why = install.band_line_state()
        first = "band" not in markers
        if state == "left":
            steps.append((said_with("%s. To load the band, add %s to %s in its env block" % (
                why, install.kept_release().joinpath(*install.BAND_IN_RELEASE), install.PLUGIN_DIRS), NEED_BAND_OFF), None))
        elif state == "missing":
            what = ("Turn the Garrick band on, once, as every install now has it: keep a copy of this Garrick at %s and "
                    "add its band to %s in ~/.claude/settings.json, after a backup. To turn it off, %s" if first else
                    "Keep the Garrick band on: keep a copy of this Garrick at %s and add its band to %s in "
                    "~/.claude/settings.json, after a backup. To turn it off, %s") % (
                install.kept_release(), install.PLUGIN_DIRS, install.TURN_OFF["band"])
            steps.append((what, lambda first=first: band_step(root, first)))
    if side:
        needs = sidebar_needs(install.kept_release())
        first = "cmux-sidebar" not in markers
        if needs:
            what = ("Turn the cmux sidebar on, once, as every install now has it: put in place %s, after a backup of any file "
                    "changed, and select it in cmux unless another sidebar is selected. To turn it off, %s" if first else
                    "Keep the cmux sidebar on: put back %s, after a backup of any file changed. To turn it off, %s") % (
                " and ".join(needs), install.TURN_OFF["cmux-sidebar"])
            steps.append((what, lambda first=first: sidebar_step(root, first)))
    return steps


def inside(a, b):
    """Whether folder `a` is `b` or lies under it, by resolved paths."""
    try:
        a, b = Path(a).resolve(), Path(b).resolve()
    except OSError:
        return True                      # cannot tell: treated as inside, so nothing is moved
    return a == b or b in a.parents


def same_place(a, b):
    try:
        return Path(a).resolve() == Path(b).resolve()
    except OSError:
        return False


def app_sources_missing(root):
    """The files System/status/app/sources.txt names that are not beside it, in the list's order. The app is built from
    that list (make-app.sh reads it too), so an update that stopped halfway never builds an app from some of its files."""
    app = root / "System" / "status" / "app"
    try:
        names = [n.strip() for n in (app / "sources.txt").read_text(encoding="utf-8").splitlines() if n.strip()]
    except OSError:
        return []                    # no list: an app of the old kind, which is one file
    return [n for n in names if not (app / n).is_file()]


# --------------------------------------------------------------------------- the app that runs, after a rebuild (#906)

APP_QUIT_WAIT = 20                  # seconds the app may take to quit: it stops its own assistant session first
APP_OPEN_WAIT = 15                  # seconds for the new one to be seen running
# Asks one process to quit, the way its own Quit does, and only when it is the app at the path given. It never forces, and does not ask
# while the app shows its Ask window or a dialog of the system's (window levels 3 and 8): an older Garrick cannot say so itself. A newer
# one refuses by itself too (AppRestart.swift).
APP_QUIT_SCRIPT = """
ObjC.import('AppKit'); ObjC.import('CoreGraphics');
function run(argv) {
  const pid = Number(argv[0]), app = $.NSRunningApplication.runningApplicationWithProcessIdentifier(pid);
  if (app.isNil()) return 'gone';
  const real = p => ObjC.unwrap($(p).stringByResolvingSymlinksInPath);
  if (app.bundleURL.isNil() || real(ObjC.unwrap(app.bundleURL.path)) !== real(argv[1])) return 'other';
  const seen = ObjC.deepUnwrap(ObjC.castRefToObject($.CGWindowListCopyWindowInfo($.kCGWindowListOptionOnScreenOnly, 0))) || [];
  if (seen.some(w => w.kCGWindowOwnerPID === pid && (w.kCGWindowLayer === 3 || w.kCGWindowLayer === 8))) return 'busy';
  return app.terminate ? 'asked' : 'refused';
}
"""


def mac_program(name, variable, real):
    """The program that asks an app to quit, or opens one: the one `variable` names, else macOS's own. In a fake home only the one named:
    macOS's `open` would start the app for the account, with the account's own settings, whatever HOME says."""
    return os.environ.get(variable) or (None if install.fake_home() else real)


def app_reachable(app):
    """Whether this run may quit and open the app at `app`. In a fake home, only one inside that home: never the account's own Garrick."""
    try:
        return not install.fake_home() or Path.home().resolve() in Path(app).resolve().parents
    except (OSError, RuntimeError):
        return False


def processes():
    """{pid: (parent, command)} of this account's processes; {} when ps does not answer."""
    try:
        r = subprocess.run(["/bin/ps", "-x", "-U", str(os.getuid()), "-o", "pid=,ppid=,command="], capture_output=True, text=True,
                           errors="replace", timeout=10)
    except (OSError, subprocess.SubprocessError):
        return {}
    out = {}
    for line in r.stdout.splitlines():
        parts = line.split(None, 2)
        if len(parts) == 3 and parts[0].isdigit() and parts[1].isdigit():
            out[int(parts[0])] = (int(parts[1]), parts[2])
    return out


def app_running(app, seen=None):
    """The processes that are the app at `app`, by the path they were started from: never by its identifier, which a build in another
    folder shares. `Garrick --remote-agent`, which answers one line and ends, is not the app."""
    seen = processes() if seen is None else seen
    programs = {str(top / "Contents" / "MacOS" / "Garrick") for top in (Path(app), Path(app).resolve())}
    return [pid for pid, (_, command) in seen.items() for program in programs
            if command == program or command.startswith(program + " ") and not command.startswith(program + " --remote-agent")]


def started_by(pid, seen):
    """Whether this update runs under `pid`: the person pressed Update now in the app itself."""
    at, steps = os.getpid(), 0
    while at in seen and steps < 64:
        if at == pid:
            return True
        at, steps = seen[at][0], steps + 1
    return at == pid


def app_at_work(pid, seen):
    """Whether the app has a request out: an Ask question, or a change a button asked for."""
    return any(parent == pid and (re.search(r"/page_action\.py(?:\s|$)", command) or
                                  re.search(r"/ask\.py(?:\s|$)", command) and not re.search(r"\s(?:keep|warm|stop)(?:\s|$)", command))
               for parent, command in seen.values())


def wait_until(ready, seconds):
    until = time.monotonic() + seconds
    while not ready():
        if time.monotonic() >= until:
            return False
        time.sleep(0.25)
    return True


def new_version():
    number = release_of(REPO)
    return number if number else "the new version"


def restart_app(app):
    """The app at `app`, just rebuilt, when it runs: asked to quit, and the new one opened (#906). "" when it does not run: it is not opened
    then. It is asked once and never forced: an app that stays is said, with the one thing to do."""
    by_hand = said_with("To do: Quit Garrick and open it again to run %s." % new_version(), NEED_QUIT, "restart")
    if not app_reachable(app):
        return ""
    seen = processes()
    pids = app_running(app, seen)
    if not pids:
        return ""
    if any(started_by(pid, seen) for pid in pids):
        return by_hand          # quitting it here would take this report away with it; Settings › About offers Restart
    quit_with = mac_program("osascript", "GARRICK_OSASCRIPT", "/usr/bin/osascript")
    open_with = mac_program("open", "GARRICK_OPEN", "/usr/bin/open")
    if not quit_with or not open_with or len(pids) != 1 or app_at_work(pids[0], seen):
        return by_hand
    try:
        r = subprocess.run([quit_with, "-l", "JavaScript", "-e", APP_QUIT_SCRIPT, str(pids[0]), str(app)], capture_output=True, text=True, timeout=30)
        asked = r.stdout.strip() if r.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        asked = ""
    if asked not in ("asked", "gone"):
        return by_hand
    if not wait_until(lambda: not app_running(app), APP_QUIT_WAIT):
        # It refused by itself, or it closes after this report: the words hold for both, since nothing opens it later
        return said_with("To do: Garrick was asked to quit and has not closed yet. Open it again once it has closed, to run %s. "
                         "If it stays open, quit it first." % new_version(), NEED_QUIT, "restart")
    try:
        opened = subprocess.run([open_with, "-g", str(app), "--args", "--after-update"], capture_output=True, timeout=60).returncode == 0
    except (OSError, subprocess.SubprocessError):
        opened = False
    if not opened or not wait_until(lambda: app_running(app), APP_OPEN_WAIT):
        return said_with("To do: Open Garrick to run %s: it quit for the update, and did not open again by itself." % new_version(), NEED_OPEN)
    return "Garrick restarted and now runs %s." % new_version()


# --------------------------------------------------------------------------- the remote access service (#909)

REMOTE_FOLDER = "System/remote/"
REMOTE_WAIT = 240                   # seconds the restart may take: launchd gives the old service time to stop, then the new one loads
REMOTE_BY_HAND = "In Garrick, open Settings › Remote access, choose Turn off, then Turn on"
# Run in a Python of its own, with the workspace's own remote access files as the update left them: `look` says whether a service of this
# workspace runs, and `restart` starts it again the way Resume does (settings_actions.py). Nothing of it is kept here but the order.
REMOTE_PROGRAM = r"""
import importlib.util, json, plistlib, sys, time
from pathlib import Path
ws, mode = Path(sys.argv[1]), sys.argv[2]
def out(state, say=""):
    print(json.dumps({"state": state, "say": say}))
    sys.exit(0)
key = "garrick_remote_settings_actions"
spec = importlib.util.spec_from_file_location(key, str(ws / "System" / "remote" / "settings_actions.py"))
act = importlib.util.module_from_spec(spec)
sys.modules[key] = act
spec.loader.exec_module(act)
st, la = act._sib("state"), act._sib("launchagent")
if st.status() != "on":
    out(st.status())
named = ""
if la.plist_path().is_file():
    with open(str(la.plist_path()), "rb") as f:
        args = plistlib.load(f).get("ProgramArguments") or []
    named = args[args.index("--workspace") + 1] if "--workspace" in args[:-1] else ""
elif la.written():
    named = (st.home() / la.WORKSPACE_FILE).read_text(encoding="utf-8").strip()
if not named or Path(named).resolve() != ws.resolve():
    out("not-ours")
if not la.running():
    out("stopped")
if mode == "look":
    out("running")
refusal = st.host_refusal(ws)
if refusal:
    out("failed", refusal)
if not st.runtime_current():
    out("setting-up" if act._setup_started(ws) else "failed", "The service software could not be set up here.")
def size():
    try:
        return (st.home() / st.LOG_FILE).stat().st_size
    except OSError:
        return 0
was, began = size(), int(time.time())       # its log names a start to the second, so a line that was added tells two in one second apart
got = act.start_if_on(ws, restart=True)
if not got.get("ok"):
    out("failed", str(got.get("say") or ""))
for _ in range(120):
    now = st._last_start()
    if now is not None and now >= began and size() != was and la.running():
        out("restarted")
    time.sleep(0.25)
out("failed", "The service did not start again.")
"""


def remote_service(root, mode):
    """What REMOTE_PROGRAM says: {"state", "say"}. An answer that does not come, or does not read, is a failure, never a traceback."""
    failed = {"state": "failed", "say": ""}
    try:
        r = subprocess.run([sys.executable, "-I", "-B", "-c", REMOTE_PROGRAM, str(root), mode], cwd=str(root), capture_output=True,
                           text=True, stdin=subprocess.DEVNULL, timeout=REMOTE_WAIT)
        said = json.loads(r.stdout.strip().splitlines()[-1]) if r.returncode == 0 and r.stdout.strip() else failed
    except (OSError, ValueError, subprocess.SubprocessError):
        return failed
    return said if isinstance(said, dict) and isinstance(said.get("state"), str) else failed


def remote_steps(root, p, written):
    """The remote access service after its files changed (#909): one that runs, for this workspace, starts again on the new files. One that
    is paused, off, stopped or another workspace's stays as it is, and nothing is said of it."""
    if not any(path.startswith(REMOTE_FOLDER) for path in written) or not (root / REMOTE_FOLDER / "service.py").is_file():
        return []
    if install.fake_home() and not os.environ.get("GARRICK_REMOTE_LAUNCHCTL"):
        return []                        # launchd knows the account and not HOME: a test's home never reaches this Mac's service
    look = remote_service(root, "look")["state"]
    if look == "failed":
        return [(said_with("Remote access: the update could not tell whether its service runs. If you use it, %s" % (
            REMOTE_BY_HAND[0].lower() + REMOTE_BY_HAND[1:]), NEED_REMOTE), None)]
    if look != "running":
        return []
    waits = [path for kind in ("replace", "add", "merge") for path in p["actions"][kind]
             if path.startswith(REMOTE_FOLDER) and path not in written]
    if waits:
        return [(said_with("Remote access: the service still runs the software from before the update, because not every file of it is new "
                           "yet (%s). Merge or commit %s first. Then, in Garrick, open Settings › Remote access, choose Turn off, then Turn on" % (
                               ", ".join(waits), "it" if len(waits) == 1 else "them"), NEED_REMOTE_MERGE), None)]
    return [("Restart the remote access service, which is running, so that it uses the new files. If it needs new service software, that is "
             "set up first, in the background", lambda: remote_restart(root))]


def remote_restart(root):
    got = remote_service(root, "restart")
    if got["state"] == "restarted":
        return "Remote access: the service restarted on the new software."
    if got["state"] == "setting-up":
        return ("Remote access: the service needs new software, which is being set up in the background. That takes a few minutes and needs "
                "the internet. Then the service restarts by itself. Settings › Remote access says when it is done.")
    if got["state"] != "failed":
        return said_with("Remote access: the service was not restarted, because it stopped or was paused during the update. Settings › "
                         "Remote access shows where it stands.", NEED_REMOTE_OFF)
    # launchagent.py's own sentence ends with another way to start it: the report gives one instruction, the one the docs name
    say = got["say"].replace("Turn remote access off and on again.", "").strip()
    return said_with("Remote access: the service did not restart. %s%s." % (say + " " if say else "", REMOTE_BY_HAND), NEED_REMOTE)


# --------------------------------------------------------------------------- the Telegram service (#1008)

TELEGRAM_RECEIVER = REPO / "extras" / "fetch" / "telegram_receiver.py"
TELEGRAM_STATE = "telegram-state.json"         # the receiver's record, in the jobs folder
TELEGRAM_BUSY = ("received", "queued", "running")   # of its states, those of a request still to do; "waiting" waits for you, not for it
TELEGRAM_WAIT = 300                             # seconds the restart waits for a request that is queued or runs
TELEGRAM_UP = 30                                # seconds launchctl has to show the new process
TELEGRAM_SETTLE = 6                             # seconds the new service must stay up: its check of the bot takes four
# Where the modules the service loads come from, in the order the update maps them to a workspace.
TELEGRAM_SOURCES = (("extras/status", "System/status"), ("extras/jobs", "System/jobs"), ("template/System/tools", "System/tools"),
                    ("template/System/skills", "System/skills"), ("extras/fetch", "System/fetch"))
NEED_TELEGRAM = "The Telegram service did not restart. Log out of your Mac and in again, or ask your assistant to restart it."
NEED_TELEGRAM_MERGE = "The Telegram service still runs the older software. After that choice, ask your assistant to restart it."
NEED_TELEGRAM_OLD = "The Telegram service runs from another Garrick download. Ask your assistant to update that download."


def module_references(path):
    """The names one source file may load: what it imports, at the top or inside a function, every "<name>.py" it names, and the
    names of a loop that loads each of them by path, which is how the receiver lists its own modules."""
    try:
        tree = ast.parse(Path(path).read_bytes())
    except (OSError, SyntaxError, ValueError):
        return set()
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and not node.level and node.module:
            found.add(node.module.split(".")[0])
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and re.fullmatch(r"(?:[\w./-]*/)?\w+\.py", node.value):
            found.add(Path(node.value).stem)
        elif (isinstance(node, ast.For) and isinstance(node.iter, (ast.Tuple, ast.List))
              and any(isinstance(n, ast.Attribute) and n.attr == "spec_from_file_location" for n in ast.walk(node))):
            found.update(e.value for e in node.iter.elts if isinstance(e, ast.Constant) and isinstance(e.value, str))
    return found


def telegram_modules():
    """{path in a workspace: source in this Garrick} of every module the receiver can load from a workspace: its own list and what
    those load in turn, read from their sources. It may name more than a run loads, never fewer."""
    index = {}
    for source, place in TELEGRAM_SOURCES:
        for path in sorted((REPO / source).rglob("*.py")):
            if "tests" not in path.parts and "app" not in path.parts:
                index.setdefault(path.stem, []).append(("%s/%s" % (place, path.relative_to(REPO / source).as_posix()), path))
    found, todo = {}, [TELEGRAM_RECEIVER]
    while todo:
        for name in module_references(todo.pop()):
            for rel, path in index.get(name, ()):
                if rel not in found:
                    found[rel] = path
                    todo.append(path)
    return found


def telegram_services(root):
    """The plists that run Garrick's receiver for this workspace: [{label, plist, receiver, env}]. Its config names the workspace."""
    folder, services = launch_agents(), []
    for plist in sorted(folder.glob("*.plist")) if folder.is_dir() else []:
        try:
            with plist.open("rb") as f:
                data = plistlib.load(f)
            args = [str(a) for a in data.get("ProgramArguments") or []]
            receiver = next(a for a in args if a.endswith("telegram_receiver.py"))
            config = Path(args[args.index("--config") + 1]).expanduser()
            named = json.loads(config.read_text(encoding="utf-8"))["workspace"]
            if "run" not in args or not same_place(Path(str(named)).expanduser(), root):
                continue
        except Exception:
            continue
        env = data.get("EnvironmentVariables")
        services.append({"label": str(data.get("Label") or plist.stem), "plist": plist, "receiver": Path(receiver),
                         "env": env if isinstance(env, dict) else {}})
    return services


def launchctl_program():
    """launchctl: GARRICK_LAUNCHCTL, else macOS's own; None in a fake home without the former, and off a Mac."""
    named = os.environ.get("GARRICK_LAUNCHCTL")
    return named or (None if install.fake_home() or not on_mac() else "/bin/launchctl")


def launchctl_run(program, *args):
    try:
        return subprocess.run([program, *args], capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None


def service_pid(program, label):
    """The pid of the running service, 0 when it is loaded and not running or not loaded, None when launchctl does not say."""
    r = launchctl_run(program, "print", "gui/%d/%s" % (os.getuid(), label))
    if r is None or r.returncode not in (0, 113):     # 113: launchd has no service of that name
        return None
    pid = re.search(r"(?m)^\s*pid = (\d+)\s*$", r.stdout)
    return int(pid.group(1)) if r.returncode == 0 and pid and re.search(r"(?m)^\s*state = running\s*$", r.stdout) else 0


def started_at(pid):
    """When the process `pid` started, by ps's time since then; None when ps does not say."""
    try:
        r = subprocess.run(["/bin/ps", "-o", "etime=", "-p", str(pid)], capture_output=True, text=True, timeout=30)
        parts = re.fullmatch(r"(?:(?:(\d+)-)?(\d+):)?(\d+):(\d+)", r.stdout.strip())
    except (OSError, subprocess.SubprocessError):
        return None
    if not parts:
        return None
    days, hours, minutes, seconds = (int(x or 0) for x in parts.groups())
    return time.time() - (days * 86400 + hours * 3600 + minutes * 60 + seconds)


def changed_since(path, moment):
    """Whether the file at `path` was written after `moment`. The change time counts too: unpacking a ZIP keeps the old written time."""
    try:
        info = os.stat(str(path))
    except OSError:
        return False
    return moment is not None and max(info.st_mtime, info.st_ctime) > moment


def telegram_busy(service):
    """Whether the receiver has a request queued or running, by its own record. A record that cannot be read counts as busy."""
    state = jobs_folder(service["env"]) / TELEGRAM_STATE
    if not state.exists():
        return False
    try:
        messages = json.loads(state.read_text(encoding="utf-8")).get("messages") or {}
        return any(m.get("state") in TELEGRAM_BUSY for m in messages.values())
    except (OSError, ValueError, AttributeError):
        return True


def telegram_by_hand(label):
    return "To restart it by hand, run launchctl kickstart -k gui/$(id -u)/%s" % shlex.quote(label)


def telegram_steps(root, p, written):
    """The Telegram service after an update (#1008): one that runs, for this workspace, restarts when a file it loads was replaced, or
    was written since the service started, so that a restart that did not happen is tried again by the next update. One that is off, not installed, stopped or another workspace's stays as it is,
    and nothing is said of it."""
    services = telegram_services(root)
    program = launchctl_program() if services else None
    if not program:
        return []
    steps, loads = [], telegram_modules()
    for service in services:
        label, receiver = service["label"], service["receiver"]
        pid = service_pid(program, label)
        if pid is None:
            steps.append((said_with("Telegram: the update could not tell whether its service runs. %s" % telegram_by_hand(label),
                                    NEED_TELEGRAM), None))
            continue
        if not pid:
            continue
        since = started_at(pid)
        download = receiver.parent.parent.parent      # <download>/extras/fetch/telegram_receiver.py
        older = read(receiver) != read(TELEGRAM_RECEIVER)
        if older:
            steps.append((said_with("Telegram: the service runs its receiver from %s, which is not the same as this Garrick's. This "
                                    "update does not write that folder. Bring it up to date (git pull in a clone, or unzip the new "
                                    "Garrick into it), or point %s at a newer download. Then run launchctl bootout and bootstrap "
                                    "for it, or log out and in again" % (download, service["plist"]), NEED_TELEGRAM_OLD), None))
        # Every file it loads, where it loads it from: the workspace's module, else the download's. One written since the service
        # started, by this update or before it, is one the service does not run yet.
        own = [receiver] + [root / rel if (root / rel).is_file() else download / source.relative_to(REPO) for rel, source in loads.items()]
        if not (any(path in loads for path in written) or any(changed_since(path, since) for path in own)):
            continue
        waits = [path for kind in ("replace", "add", "merge") for path in p["actions"][kind] if path in loads and path not in written]
        if waits:
            steps.append((said_with("Telegram: the service still runs the software from before the update, because not every file it "
                                    "loads is new yet (%s). Merge or commit %s first. %s" % (
                                        ", ".join(waits), "it" if len(waits) == 1 else "them", telegram_by_hand(label)),
                                    NEED_TELEGRAM_MERGE), None))
            continue
        steps.append(("Restart the Telegram service, which is running, so that it uses the new files. A request that is queued or "
                      "running is waited for first, at most %d minutes" % (TELEGRAM_WAIT // 60),
                      lambda service=service: telegram_restart(program, service)))
    return steps


def telegram_restart(program, service):
    label = service["label"]

    def failed(why):
        return said_with("Telegram: the service did not restart, %s. %s" % (why, telegram_by_hand(label)), NEED_TELEGRAM)
    before = service_pid(program, label)
    if not before:
        return failed("because it stopped or launchctl did not answer")
    if started_by(before, processes()):
        return failed("because this update runs inside it")
    if not wait_until(lambda: not telegram_busy(service), TELEGRAM_WAIT):
        return failed("because a request was still under way after %d minutes" % (TELEGRAM_WAIT // 60))
    r = launchctl_run(program, "kickstart", "-k", "gui/%d/%s" % (os.getuid(), label))
    if r is None or r.returncode != 0:
        return failed("because launchctl did not restart it")
    fresh = [0]

    def up():
        fresh[0] = service_pid(program, label) or 0
        return fresh[0] not in (0, before)
    if not wait_until(up, TELEGRAM_UP):
        return failed("because it did not start again")
    time.sleep(TELEGRAM_SETTLE)
    if service_pid(program, label) != fresh[0]:
        return failed("because it did not stay up")
    return "Telegram: the service restarted."


def next_steps(root, p, done=None):
    """What the extras need once their files are written: rebuild the Mac
    app (no page is built: 0.98.0), refresh the Obsidian
    plugin in each vault, point the desk command at the workspace's copy,
    and say which extras run from a copy outside it.
    `done` is apply()'s record; without it, what the plan would write. Returns
    [(what it is, a function that does it, or None when it is for you)]."""
    if done is None:
        written = (set(p["actions"]["replace"]) | set(p["actions"]["add"]) | set(p.get("merges", ()))) - set(p.get("held", ()))
        merged = set(p["actions"]["merge"]) - set(p.get("merges", ()))
    else:
        written = {path for kind in ("replace", "add", "restore", "merged") for path in done.get(kind, ())}
        merged = set(done["merge"])
    ours = written | set(p["current"])          # files that are, or will be, as this Garrick ships them
    steps, last, rebuilt = [], [], []           # last: the app restarts after every other step, so nothing of the update waits for it
    apps = garrick_apps(root) if any(path.startswith(STATUS_FOLDER) for path in written) else []

    if any(path.startswith(APP_SOURCES) for path in written):
        for app, args in apps:
            if any(path.startswith(APP_SOURCES) for path in merged):
                steps.append((said_with("Garrick.app in %s: merge the .new files under System/status first, then rebuild it "
                                        "with System/status/app/make-app.sh" % app.parent, NEED_APP_MERGE), None))
                continue
            absent = app_sources_missing(root)
            if absent:
                steps.append((said_with("Garrick.app in %s: %s is not in System/status/app, though sources.txt names it, so the "
                                        "app was not rebuilt; update again, then rebuild it with System/status/app/make-app.sh"
                                        % (app.parent, absent[0]), NEED_APP_AGAIN), None))
                continue
            cmd = ["/bin/bash", str(root / "System" / "status" / "app" / "make-app.sh"), "--workspace", str(root),
                   "--dest", str(app.parent), "--"] + args
            steps.append(("Rebuild Garrick.app in %s, with the flags it was built with%s" % (
                app.parent, ": " + " ".join(args) if args else " (none)"), lambda cmd=cmd, app=app: say_make_app(cmd, rebuilt, app)))
            steps += finder_steps(root, app.parent)
            last.append(("Restart Garrick.app in %s if it is open: ask it to quit, and open the new one. With an Ask exchange or a dialog "
                         "open it stays, and the report says what to do" % app.parent,
                         lambda app=app: restart_app(app) if app in rebuilt else ""))

    steps += remote_steps(root, p, written)
    steps += telegram_steps(root, p, written)

    # The Obsidian plugin is gone (#508): the Garrick App is the page's only host. A copy in a vault that is
    # still as a released Garrick wrote it is removed; one with changes stays, and the report names it.
    known = known_hashes()
    for copy in plugin_copies(root):
        vault = os.path.relpath(copy.parent.parent.parent, root)
        vault = "the workspace's top" if vault == "." else vault
        if plugin_unchanged(copy, known):
            steps.append(("Remove the Obsidian plugin in %s, which is as Garrick wrote it: the Garrick App is the page's only "
                          "host now" % vault, lambda copy=copy: remove_plugin(root, copy)))
        else:
            steps.append((said_with("The Obsidian plugin in %s has changes of yours, so it is left as it is; delete "
                                    ".obsidian/plugins/garrick-status in that vault when you no longer use it" % vault), None))

    if "cmux" in p.get("extras", ()) and DESK in ours:
        mine = (root / DESK).resolve() if (root / DESK).exists() else root / DESK
        for link, target in desk_links():
            if not same_place(target, mine):
                steps.append(("Point the desk command, %s, at the workspace's %s, in place of %s" % (link, DESK, target),
                              lambda link=link: relink(link, mine)))

    steps.extend(home_steps(root))
    steps.extend(ask_steps(root))
    steps.extend(before_quit_steps(root))

    # The kept copies first: a copy this run replaces whole brings this Garrick's hooks with it, so what is left of the hooks is asked only
    # once those steps have run (#955). `after` holds the hooks' steps until then.
    kept, after, outside = {}, [], []
    for word, full in hook_words(root):
        if full and Path(full).parent not in kept:
            names = hook_refresh(Path(full).parent, root)
            if names:
                kept[Path(full).parent] = (shown_path(word).rsplit("/", 1)[0], names)
    found, own = outside_found(root), outside_steps(root)
    for what, path, shown in found:
        if what == "the Garrick band" and not kept_band(root, path):     # the kept copy's: outside_steps() replaces it from this Garrick
            outside.append(outside_part_step(root, what, path, shown))
    tops = [Path(what.top) for what, _ in outside + own if getattr(what, "top", "")]
    said = set()
    for what, path, shown in found:
        if what == "the Garrick band":
            continue
        folder = Path(path).parent
        replaced = any(inside(folder, top) for top in tops)
        if replaced and done is None:
            continue                     # the report of what an update would do: the whole copy is replaced, its hooks with it
        if folder in kept:
            shown_folder, names = kept[folder]
            if folder not in said:
                said.add(folder)
                lines = " ".join("%s runs from %s, which differs from this Garrick's, in another version's hook files." % (
                    w[0].upper() + w[1:], s) for w, p2, s in found if Path(p2).parent == folder and w != "the Garrick band")
                after.append(("%s Refresh the kept hooks at %s: with --refresh-hooks, the update copies %s from this "
                              "Garrick over them. Your settings are not changed" % (lines, shown_folder, ", ".join(names)),
                              lambda folder=folder, shown_folder=shown_folder: refresh_hooks(root, folder, shown_folder)))
            continue
        step = outside_part_step(root, what, path, shown)
        if replaced:
            step = (step[0], lambda path=path, line=step[0]: to_do(line) if any(p2 == path for _, p2, _ in outside_found(root)) else "")
        after.append(step)
    for folder, (shown_folder, names) in kept.items():
        if folder not in said and not (done is None and any(inside(folder, top) for top in tops)):
            # both guards match, another hook file of the folder does not
            after.append(("The kept hooks at %s differ from this Garrick's in %s. Refresh them: with --refresh-hooks, the "
                          "update copies %s from this Garrick over them. Your settings are not changed" % (
                              shown_folder, ", ".join(names), ", ".join(names)),
                          lambda folder=folder, shown_folder=shown_folder: refresh_hooks(root, folder, shown_folder)))
    steps += outside + own + after
    if page_choices_lost(p):
        steps.append((PAGE_CHOICES[:-1], lambda: said_with(PAGE_CHOICES, NEED_CHOICES)))
    return steps + last


# Decision 3 of 0.97.0: the app no longer reads the old status page's own storage once. 0.96.0's app read those choices into its
# own settings, so only a workspace older than 0.96.0 is told. 0.96.0's release commit is dated 16 December 2026.
PAGE_CHOICES = ("Choices made in the old status page (theme, layout, the graph's zone, the way to open work, which apps are on) were "
                "not carried over: set them again in Garrick.app.")
PAGE_CHOICES_UNTIL = "2026-12-16"


def page_choices_lost(p):
    """Whether the workspace's stamp names a Garrick older than 0.96.0, by its date. A stamp with no date, or one that does not
    read as a date, says nothing (fails closed: no line rather than a guess)."""
    date = str((p.get("from") or {}).get("date") or "")
    return bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", date)) and date < PAGE_CHOICES_UNTIL


# The commands `desk shutdown` ran before quitting cmux (the `before_quit` setting in
# System/desk.json) have no desk to run them: "close for the day" quits nothing. They go
# into System/jobs/nightly.local, which the jobs extra's nightly run executes from the
# workspace root, or the update says why they could not (#442).
DESK_JSON = "System/desk.json"
NIGHTLY_LOCAL = "System/jobs/nightly.local"


def before_quit_commands(root):
    """[(command line)] from before_quit in System/desk.json; None when there are none or the file does not read."""
    try:
        given = json.loads((root / DESK_JSON).read_text(encoding="utf-8")).get("before_quit")
    except (OSError, ValueError, AttributeError):
        return None
    if not isinstance(given, list):
        return None
    out = []
    for c in given:
        if isinstance(c, str) and c.strip():
            out.append(c.strip())
        elif isinstance(c, list) and c and all(isinstance(a, str) for a in c):
            out.append(shlex.join(c))
    return out or None


def home_steps(root):
    """The Garrick App opens on the full page only, so a `"home"` key in
    System/garrick-settings.json is removed and the update says so in one line. Files a project holds under its
    own Files/ folder, from a copy kept or files moved in, stay where they are, and the projects that have them
    are named."""
    steps = []
    settings = root.joinpath(*install.lib().SETTINGS)
    try:
        data = json.loads(settings.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = None
    if isinstance(data, dict) and "home" in data:
        steps.append(('Remove "home" from System/garrick-settings.json: the Garrick App opens on the full page only',
                      lambda: remove_home_key(root)))
    kept = []
    zones = root / "Zones"
    try:
        for zone in sorted(zones.iterdir()):
            for project in sorted(zone.iterdir()) if zone.is_dir() and not zone.name.startswith((".", "_")) else []:
                files = project / "Files"
                if project.is_dir() and not project.name.startswith((".", "_")) and files.is_dir() \
                        and any(not f.name.startswith(".") for f in files.iterdir()):
                    kept.append("%s/%s" % (zone.name, project.name))
    except OSError:
        pass
    if kept:
        steps.append((said_with("Files kept under a project's Files/ folder stay where they are, in %s; they are ordinary files in the "
                                "project's folder" % ", ".join(kept)), None))
    return steps


def remove_home_key(root):
    """Take `"home"` out of System/garrick-settings.json, and nothing else."""
    settings = root.joinpath(*install.lib().SETTINGS)
    try:
        data = json.loads(settings.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or "home" not in data:
            return 'System/garrick-settings.json has no "home" to remove.'
        del data["home"]
        settings.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    except (OSError, ValueError) as exc:
        return said_with('Could not remove "home" from System/garrick-settings.json: %s.' % exc, NEED_SAVE)
    return 'Removed "home" from System/garrick-settings.json: the Garrick App opens on the full page only.'


def ask_steps(root):
    """Ask is on for everyone (#528), and its switch is Settings › Menu bar › Answer in the Ask box, `"ask"` in
    System/garrick-settings.json. A flags file that says `"ask": false` was a choice to keep it off, so the update
    writes the switch off, once: only while the settings file holds no `"ask"` of its own. Nothing else in the flags
    file is read, and it is not rewritten."""
    try:
        flags = json.loads(root.joinpath("System", "garrick-flags.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    try:
        saved = json.loads(root.joinpath(*install.lib().SETTINGS).read_text(encoding="utf-8"))
    except FileNotFoundError:
        saved = {}
    except (OSError, ValueError):
        return []
    if not isinstance(flags, dict) or flags.get("ask") is not False:
        return []
    if not isinstance(saved, dict) or "ask" in saved:
        return []
    return [('Switch Ask off in System/garrick-settings.json, as "ask": false was in System/garrick-flags.json: Ask is on for '
             'everyone now, and Settings under Menu bar, Answer in the Ask box, turns it on again',
             lambda: carry_ask_off(root))]


def carry_ask_off(root):
    """Write `"ask": false` into System/garrick-settings.json, beside what is there, and nothing else."""
    settings = root.joinpath(*install.lib().SETTINGS)
    try:
        try:
            data = json.loads(settings.read_text(encoding="utf-8"))
        except FileNotFoundError:
            data = {}
        if not isinstance(data, dict):
            return said_with('System/garrick-settings.json is not a settings file, so "ask": false was not carried over.', NEED_SAVE)
        if "ask" in data:
            return 'System/garrick-settings.json already has "ask"; it is left as it is.'
        data["ask"] = False
        settings.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
    except (OSError, ValueError) as exc:
        return said_with('Could not write "ask": false to System/garrick-settings.json: %s.' % exc, NEED_SAVE)
    return 'Ask is off, as System/garrick-flags.json had it: "ask": false is now in System/garrick-settings.json.'


def before_quit_steps(root):
    lines = before_quit_commands(root)
    if not lines:
        return []
    where = "before_quit in %s" % DESK_JSON
    if not (root / "System" / "jobs" / "nightly.py").is_file():
        return [(said_with("desk no longer runs %s, and the jobs extra is not installed: run %s yourself, or install the jobs "
                           "extra and put them in %s" % (where, "; ".join(lines), NIGHTLY_LOCAL), NEED_QUIT_COMMANDS), None)]
    if (root / NIGHTLY_LOCAL).exists():
        return [(said_with("desk no longer runs %s. %s is yours and is left as it is: add %s to it, then delete the setting" % (
            where, NIGHTLY_LOCAL, "; ".join(lines)), NEED_QUIT_COMMANDS), None)]
    return [("Move %s into %s, which the jobs extra's nightly run executes, and delete the setting" % (where, NIGHTLY_LOCAL),
             lambda: move_before_quit(root, lines))]


def move_before_quit(root, lines):
    target, config = root / NIGHTLY_LOCAL, root / DESK_JSON
    try:
        given = json.loads(config.read_text(encoding="utf-8"))
        body = ("#!/bin/sh\n# Moved from before_quit in System/desk.json: the commands \"close for the day\" used to run\n"
                "# before quitting cmux. The jobs extra's nightly run executes this file from the workspace root.\n"
                + "\n".join(lines) + "\n")
        target.write_text(body, encoding="utf-8")
        os.chmod(str(target), 0o755)
        del given["before_quit"]
        config.write_text(json.dumps(given, indent=2) + "\n", encoding="utf-8")
    except (OSError, ValueError, KeyError) as exc:
        return said_with("The before_quit commands were not moved: %s. Put them in %s by hand." % (exc, NIGHTLY_LOCAL), NEED_QUIT_COMMANDS)
    return "Moved the before_quit commands into %s; commit it with %s." % (NIGHTLY_LOCAL, DESK_JSON)


def say_make_app(cmd, rebuilt=None, app=None):
    code, last = make_app(cmd)
    if code == 0 and rebuilt is not None:
        rebuilt.append(app)
    return "Rebuilt Garrick.app: %s." % last if code == 0 else said_with("Garrick.app was not rebuilt: %s. Run %s by hand." % (
        last or "make-app.sh failed", " ".join(cmd[1:2])), NEED_APP)


def plugin_unchanged(copy, known):
    """Whether a vault's garrick-status folder holds Garrick's main.js and manifest.json as a released Garrick
    shipped them, and nothing else but what Obsidian writes itself."""
    try:
        names = {x.name for x in copy.iterdir()}
    except OSError:
        return False
    if not set(PLUGIN_FILES) <= names or names - set(PLUGIN_FILES) - set(PLUGIN_KEPT):
        return False
    return all(not (copy / f).is_symlink() and digest(read(copy / f) or b"") in known.get(PLUGIN_SOURCE + f, ())
               for f in PLUGIN_FILES)


def remove_plugin(root, copy):
    """Delete one vault's garrick-status plugin folder and take the plugin out of that vault's
    community-plugins.json. Where git tracks them, the change is committed as the update's own are."""
    if lib_link(root, copy):
        return said_with("Skipped the Obsidian plugin in %s: a symbolic link stands on the way to it." % copy, NEED_PLUGIN)
    listing = copy.parent.parent / "community-plugins.json"
    repo = repo_of(root, os.path.relpath(copy, root))
    rel = os.path.relpath(copy, repo)
    tracked = git(repo, "ls-files", "--", rel, check=False).stdout.strip() != ""
    if tracked and status(repo, rel):
        return said_with("Skipped the Obsidian plugin in %s: it has changes not committed." % copy, NEED_PLUGIN)
    try:
        text = listing.read_text(encoding="utf-8") if listing.is_file() else None
        enabled = json.loads(text) if text else None
        if tracked:
            git(repo, "rm", "-r", "-q", "--", rel)
        shutil.rmtree(str(copy), ignore_errors=True)
        if isinstance(enabled, list) and PLUGIN_ID in enabled:
            listing.write_text(json.dumps([x for x in enabled if x != PLUGIN_ID], indent=2) + "\n", encoding="utf-8")
        if tracked:
            paths = [rel]
            lrel = os.path.relpath(listing, repo)
            if git(repo, "ls-files", "--error-unmatch", "--", lrel, check=False).returncode == 0:
                git(repo, "add", "--", lrel)
                paths.append(lrel)
            git(repo, "commit", "-q", "-m", "Garrick: remove the Obsidian plugin", "--", *paths)
    except (OSError, ValueError, UpdateError) as exc:
        return said_with("The Obsidian plugin in %s could not be removed: %s." % (copy, exc), NEED_PLUGIN)
    return "Removed the Obsidian plugin in %s." % copy


def lib_link(root, path):
    return install.lib().link_on_the_way(root, path) is not None


def relink(link, target):
    tmp = link.with_name(link.name + ".garrick-tmp")
    try:
        if tmp.is_symlink() or tmp.exists():
            tmp.unlink()
        os.symlink(str(target), str(tmp))
        os.replace(str(tmp), str(link))
    except OSError as exc:
        return said_with("The desk command was not re-linked: %s. Run: ln -sf %s %s" % (exc, target, link), NEED_DESK)
    return "The desk command, %s, now runs %s." % (link, target)


# --------------------------------------------------------------------------- releases


# Where 0.1.0 kept the zone template, before it moved under System/templates.
OLD_ZONE_TEMPLATE = "template/Zones/_zone/"


def version_key(tag):
    """Sort key for a release tag: v0.7.0-rc2 before v0.7.0-rc10 before v0.7.0
    before v0.10.0.
    None for a tag that is not a version."""
    m = re.match(r"^v(\d+(?:\.\d+)*)(?:-(.+))?$", tag)
    if not m:
        return None
    pre = m.group(2)
    parts = tuple((0, int(x), "") if x.isdigit() else (1, 0, x) for x in re.findall(r"\d+|\D+", pre or ""))
    return tuple(int(x) for x in m.group(1).split(".")), pre is None, parts


def release_hashes(repo=REPO):
    """{path: [SHA-256, ...]} of the files every tagged release's template
    shipped, and its docs and extras where a workspace keeps them
    (System/garrick-docs for docs, System/status for extras/status), for
    release-hashes.json, and the texts of each release's zone
    template, since a zone's own files hold the zone's name and can only be
    recognised once it is filled in. `trees` has one fingerprint of each release
    whole, its commit and its date, to know a copy moved aside as that release (#907)."""
    def run(*args):
        return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, check=True).stdout
    tags = sorted((t for t in run("tag", "-l", "v*").decode().split() if version_key(t)), key=version_key)
    zone = "template/" + "/".join(install.lib().ZONE_TEMPLATE) + "/"
    paths, zone_texts, trees = {}, {}, {}
    for tag in tags:
        blobs = {}
        for entry in run("ls-tree", "-r", "-z", tag).decode("utf-8", "surrogateescape").split("\0"):
            if entry:
                meta, path = entry.split("\t", 1)
                blobs[path] = meta.split()[2]
        if "VERSION" in blobs:
            commit, date = run("log", "-1", "--format=%H %cs", tag).decode().split()
            blobs["VERSION"] = blob(version_parts(run("show", tag + ":VERSION"))[0])
            trees[tag] = {"commit": commit, "date": date, "files": tree_digest(blobs)}
        listed = run("ls-tree", "-r", "--name-only", tag).decode().splitlines()
        docs = set(install.shipped_docs([l[len("docs/"):] for l in listed if l.startswith("docs/")],
                                        lambda n: run("show", "%s:docs/%s" % (tag, n)).decode("utf-8", "replace")))
        for line in listed:
            in_zone = line.startswith((zone, OLD_ZONE_TEMPLATE))
            if line == "CHANGELOG.md":
                rel = "System/garrick-changelog.md"
            elif line.startswith("docs/") and line[len("docs/"):] in docs:
                rel = "/".join(install.lib().DOCS_COPY) + line[len("docs"):]
            elif line.startswith(OLD_ZONE_TEMPLATE):
                rel = None                  # copied into each zone, never to a path of its own
            elif line.startswith("template/") and line[len("template/"):] not in install.lib().UNLISTED:
                rel = line[len("template/"):]
            elif extra_place(line):
                rel = extra_place(line)
            else:
                continue
            data = run("show", "%s:%s" % (tag, line))
            if rel is not None:
                h = digest(data)
                paths.setdefault(rel, [])
                if h not in paths[rel]:
                    paths[rel].append(h)
            if in_zone:
                zone_prefix = zone if line.startswith(zone) else OLD_ZONE_TEMPLATE
                try:
                    text = data.decode("utf-8")
                except UnicodeDecodeError:
                    continue
                texts = zone_texts.setdefault(line[len(zone_prefix):], [])
                if text not in texts:
                    texts.append(text)
    return {"releases": tags, "paths": dict(sorted(paths.items())), "zone": dict(sorted(zone_texts.items())),
            "trees": trees}


# --------------------------------------------------------------------------- main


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
CLEAN_KINDS = ("people", "ledger", "pages")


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
        raise UpdateError("This workspace still holds the Walls table of Garrick 0.59, and this Garrick no longer "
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


# Garrick 0.62.0's own prose in a context.md, word for word: the paragraphs that describe the party flags. On the yes
# each one that is still exactly as shipped is replaced with the new template's wording; one the user changed stays.
OLD_PROSE = {
    "zones": ("A zone may name one party, which every file in the zone carries; leave it empty for none. New parties says what "
              "`scaffold.py party` proposes for a party added in the zone: walled or open."),
    "parties": ("Every organisation or person whose confidences you hold. The tag is what project and meeting frontmatter use.",
                "Domains are optional: the part after the @ in their mail addresses. Mail from a listed domain files itself under that "
                "party. Personal webmail, such as gmail.com, never names a party by itself.",
                "Walled says whether a party is walled, `yes` or `no`. A walled party's material goes only into work that names that "
                "party; an open party's material may go anywhere. The assistant checks this column before it uses a conversation in a project."),
}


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
        new = (TEMPLATE / "System" / "context.md").read_text(encoding="utf-8").splitlines()
    except OSError:
        return text, []
    lines, notes = text.splitlines(), []
    for title in ("zones", "parties"):
        span, fresh = _intro(lines, title), _intro(new, title)
        if span is None or fresh is None:
            continue
        old = OLD_PROSE[title]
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

def run_wall_check(check, root, final=False):
    """The walls findings of one check.py over `root`, each as its --json gives it. Raises UpdateError when it
    does not run: a diff made of half its parts would say nothing was released."""
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    if final:       # the zone flags the tables would hold count as written: what the zone rule refuses after the yes
        env["GARRICK_ZONE_FLAGS_FINAL"] = "1"
    else:
        env.pop("GARRICK_ZONE_FLAGS_FINAL", None)
    try:
        r = subprocess.run([sys.executable, "-B", str(check), "--root", str(root), "--walls-only", "--json"],
                           capture_output=True, text=True, timeout=WALL_TIMEOUT, env=env, cwd=str(root))
        data = json.loads(r.stdout)
        found = data["findings"]
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError) as exc:
        raise UpdateError("The walls check %s could not be run (%s), so the update cannot say what it would change. "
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
        return install.lib().refusal_kind(message)
    except (AttributeError, install.InstallError):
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
    lib = install.lib()
    old_check = old_check or root / "System" / "tools" / "check.py"
    new_check = new_check or TEMPLATE / "System" / "tools" / "check.py"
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
               "print(json.dumps([[f.path, check.finding_id(f)] for f in found if f.check == 'walls']))")
    try:
        r = subprocess.run([sys.executable, "-B", "-c", program, str(TEMPLATE / "System" / "tools"), str(root)],
                           capture_output=True, text=True, timeout=WALL_TIMEOUT, cwd=str(root),
                           env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
        live = {tuple(x) for x in json.loads(r.stdout)}
    except (OSError, subprocess.SubprocessError, ValueError, TypeError):
        return []
    stale = []
    for e in entries:
        if not (root / str(e.get("path", ""))).is_file() or (str(e.get("path")), str(e.get("id"))) not in live:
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
        git(repo, "rm", "-q", "--", page.relative_to(repo).as_posix())
        git(repo, "add", "--", *rels[:-1])
        git(repo, "commit", "-q", "-m", "Garrick: %s split per zone" % page.stem, "--", *rels)
    except (OSError, UpdateError) as exc:
        for p in written:
            try:
                p.unlink()
            except OSError:
                pass
        git(repo, "reset", "-q", "HEAD", "--", page.relative_to(repo).as_posix(), check=False)
        git(repo, "checkout", "--", page.relative_to(repo).as_posix(), check=False)
        return str(exc)
    return ""


# --------------------------------------------------------------------------- the one-time offer: links that open Obsidian (#747)

LINK_OFFER = "obsidian-links"


def nurture_links(root, *args):
    """What `nurture.py links` says, as JSON, or None when it did not run."""
    tool = root / "System" / "tools" / "nurture.py"
    if not tool.is_file():
        return None
    try:
        done = subprocess.run([sys.executable, str(tool), "links", "--root", str(root), "--json", *args], capture_output=True,
                              text=True, timeout=1800, stdin=subprocess.DEVNULL)
        data = json.loads(done.stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None
    return data if isinstance(data, dict) and "found" in data else None


def record_link_offer(root, answer):
    """Keep the answer in the version stamp, so the question is never asked again. "" or why it was not kept."""
    lib = install.lib()
    stamp = lib.read_version(root)
    if not stamp:
        return "there is no version stamp to keep it in"
    stamp["offers"] = dict(stamp.get("offers") or {}, **{LINK_OFFER: answer})
    rel = "/".join(lib.VERSION_STAMP)
    target = root / rel
    return commit_files(root, {rel: ((json.dumps(stamp, indent=2) + "\n").encode("utf-8"), target.stat().st_mode & 0o777)},
                        "Garrick: the offer to rewrite links that open Obsidian was answered")


def link_offer(root, result, answers, tty, as_json=False):
    """Once, after this release is installed: how many lines of the notes write a link that opens Obsidian, whatever app
    the user chose, and a yes to write the ones that lead to a file as links to it (nurture's fix, the same one). A no
    changes no note and says nurture can do it later. Nobody to ask is no answer: nothing is kept and the next update
    asks. An answer is kept in the version stamp and the question is never asked again; a run for a program (--json) asks nothing and keeps nothing. Returns (lines, data)."""
    if not (result["stamped"] or any(result["done"].values())):
        return [], None                               # nothing was installed: no release came with this run
    if os.environ.get("GARRICK_HEADLESS"):
        tty = False                                   # nobody is watching, whatever the terminal: nothing is asked or kept
    if LINK_OFFER in (install.lib().read_version(root).get("offers") or {}):
        return [], None
    found = nurture_links(root)
    if found is None:
        return [], None
    data = {"found": found["found"], "rewritable": found["rewritable"]}
    if not found["found"]:
        if tty and not as_json:
            record_link_offer(root, "none")       # an answer at a terminal; nobody there, nothing is kept
        return [], data
    n, m = found["found"], found["rewritable"]
    lines = ["", "%d line%s in your notes write%s a link that opens Obsidian, whatever app you chose; %d can become a link to "
                 "the file itself." % (n, "" if n == 1 else "s", "s" if n == 1 else "", m)]
    if as_json:
        return [], data
    if not m:
        lines.append("None of them leads to one file, so nothing can be rewritten. Nurture names each one.")
        if tty:
            record_link_offer(root, "none")
        return lines, dict(data, answer="none")
    if ask("Rewrite the %d now?" % m, answers, tty):
        done = nurture_links(root, "--yes")
        if done is None:
            lines.append("Some links could not be written. Nothing half-done stays; ask nurture to try again.")
            return lines, dict(data, answer="not run")        # nurture never ran: the yes reached nothing, so nothing is kept
        if done.get("stuck"):
            lines.append("Some links could not be written, and %s could not be put back, so %s what was written. "
                         "Look at %s before you ask nurture to try again." % (
                             ", ".join(done["stuck"]), "it keeps" if len(done["stuck"]) == 1 else "they keep",
                             "it" if len(done["stuck"]) == 1 else "them"))
        elif done.get("refused") or done.get("held"):
            lines.append("Some links could not be written. Nothing half-done stays; ask nurture to try again.")
        else:
            lines.append("Rewrote %d line%s as links to the file." % (done["fixed"], "" if done["fixed"] == 1 else "s"))
        if done.get("left"):
            lines.append("Left as they are, for you: %s." % ", ".join(done["left"]))
        answer = "yes"
    else:
        lines.append("Nothing was changed. To rewrite them later, say \"nurture the context\" in a session.")
        if not tty:
            return lines, dict(data, answer="no terminal")        # nobody was asked: the offer waits for an update someone watches
        answer = "no"
    why = record_link_offer(root, answer)
    if why:
        lines.append("The answer could not be kept (%s), so the question may come again." % why)
    return lines, dict(data, answer=answer)


def ask(question, answers, tty):
    """True on a yes: `answers` is True when the flag said so; a terminal is asked; no one to ask is a no."""
    if answers:
        return True
    if not tty:
        return False
    return input(question + " [y/N] ").strip().lower() in ("y", "yes")


def cleanups(root, clean, tty, as_json=False):
    """The three lists, each on its own yes: `clean` names the lists answered yes with `--clean`, a terminal asks.
    Returns (lines to print, data)."""
    lib = install.lib()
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
        if ask("Take these rows out of the People table?", "people" in clean, tty and not as_json):
            why = commit_files(root, {rel: (shown.encode("utf-8"), path.stat().st_mode & 0o777)
                                      for rel, (path, shown, _) in found.items()},
                               "Garrick: one People row for each person")
            out.append("Took them out." if not why else "Nothing was written: %s: %s." % (", ".join(sorted(found)), why))
        else:
            out.append("Left as they are. To take them out: python3 System/tools/release.py update --apply --clean people")
    stale = stale_allowances(root)
    data["ledger"] = len(stale)
    if stale:
        out += ["", "Allowances whose finding no longer exists (%d):" % len(stale)] + ["  %s (%s)" % (e.get("path"), e.get("rule")) for e in stale]
        if ask("Take these allowances out of the ledger?", "ledger" in clean, tty and not as_json):
            ledger = root / "System" / "walls-allowed.json"
            current = json.loads(ledger.read_text(encoding="utf-8"))
            drop = {(e.get("path"), e.get("id"), e.get("blob")) for e in stale}
            current["allowed"] = [e for e in current.get("allowed", []) if (e.get("path"), e.get("id"), e.get("blob")) not in drop]
            why = commit_files(root, {"System/walls-allowed.json": ((json.dumps(current, indent=2, ensure_ascii=False) + "\n").encode("utf-8"),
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
            if ask("Split %s per zone?" % page.name, "pages" in clean, tty and not as_json):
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
    why = commit_files(root, {"System/context.md": (text.encode("utf-8"), context.stat().st_mode & 0o777)},
                       "Garrick: a Walled flag on each zone, in System/context.md")
    if why:
        return False, (said + "\n\n" if said else "") + "Nothing was installed and nothing was written: System/context.md: %s." % why, data
    data["written"] = True
    return True, (said + "\n\n" if said else "") + "Wrote the Walled column of the Zones table, and took the Party and New parties " \
                                                    "columns and the Parties table's Walled column out." + "".join("\n" + n for n in prose_notes), data


def find_workspace(path):
    root = Path(path).expanduser()
    root = Path(os.path.abspath(root))
    if not (root / "System" / "rules.md").is_file():
        raise UpdateError("%s is not a Garrick workspace: it has no System/rules.md." % root)
    overlap = install.source_overlap(root)
    if overlap == "holds":
        raise UpdateError("The Garrick this update runs from, %s, is inside the workspace it would update. "
                          "Unzip the newer Garrick outside it (your Downloads folder will do), or export a release "
                          "from your clone with `git archive vX.Y.Z | tar -x -C <folder>`, and run install.py "
                          "from there." % REPO)
    if overlap:
        raise UpdateError("%s is the Garrick folder this update runs from, or inside it. "
                          "Name your workspace, such as ~/Garrick." % root)
    return root.resolve()


def main(argv=None):
    global NO_PROMPT, REFRESH_HOOKS
    ap = argparse.ArgumentParser(description="Update a Garrick workspace to this Garrick.")
    ap.add_argument("workspace", nargs="?", help="the workspace folder, such as ~/Garrick")
    ap.add_argument("--apply", action="store_true", help="make the changes; without it, only say what they would be")
    ap.add_argument("--only", default="", help="comma-separated paths, as the report lists them")
    ap.add_argument("--json", action="store_true", help="the report as JSON")
    ap.add_argument("--yes", action="store_true",
                    help="answer yes to the walls step: write the zone flags, then install (needs --apply)")
    ap.add_argument("--clean", action="append", default=[], choices=CLEAN_KINDS, metavar="LIST",
                    help="answer yes to one clean-up list after the walls step: %s (needs --apply; repeat for more)"
                         % ", ".join(CLEAN_KINDS))
    ap.add_argument("--rewrite-links", action="store_true",
                    help="answer yes to the one-time offer to write the links that open Obsidian as links to the files "
                         "(needs --apply)")
    ap.add_argument("--refresh-hooks", action="store_true",
                    help="answer yes to copying this Garrick's hook files over the kept hooks folder the report names "
                         "(needs --apply)")
    ap.add_argument("--band", action="store_true",
                    help="only the Garrick band's own steps: bring the copy your assistant loads to this release, and nothing else (needs --apply)")
    ap.add_argument("--if-unchanged", action="store_true",
                    help="with --band, replace the kept copy only when it is still the release it names, file for file (the app's own step)")
    ap.add_argument("--hooks", action="store_true",
                    help="only the guard hooks kept outside the workspace: copy this Garrick's over them, and nothing else (needs --apply)")
    ap.add_argument("--details", action="store_true",
                    help="with --apply, print the full report under the short one; without it, print the full report the last update left")
    ap.add_argument("--split", action="store_true",
                    help="move your own text out of Garrick's instruction files, into the local file beside each")
    ap.add_argument("--names", action="store_true",
                    help="move People and Aliases out of System/context.md into System/names.md, once, after your yes")
    ap.add_argument("--today", help=argparse.SUPPRESS)
    ap.add_argument("--release-hashes", action="store_true",
                    help="maintainers: rewrite release-hashes.json from this clone's tags")
    args = ap.parse_args(argv)
    applying = None         # the workspace, while an update is making its changes

    def ended(said):
        """An update that ended in an error is the last one, so its words take the place of the report before it."""
        if applying is not None:
            keep_report(applying, "The update did not finish.\n\n" + said)
        print(said, file=sys.stderr)
        return 1
    try:
        if args.release_hashes:
            RELEASE_HASHES.write_text(json.dumps(release_hashes(), indent=1) + "\n", encoding="utf-8")
            print("Wrote %s." % RELEASE_HASHES.name)
            return 0
        if not args.workspace:
            ap.error("name the workspace to update, such as ~/Garrick")
        whole_download()
        NO_PROMPT = bool(args.json)
        REFRESH_HOOKS = bool(args.refresh_hooks and args.apply)       # without --apply nothing runs, the flag included
        install.check_git()
        root = find_workspace(args.workspace)
        if args.details and not args.apply:
            print(kept_report(root).rstrip("\n"))
            return 0
        if args.hooks:
            got = hooks_only(root, args.apply)
            print(json.dumps(got, indent=2) if args.json else "\n".join(got["then"]) or "The guard hooks are up to date.")
            return 0
        if args.if_unchanged and not args.band:
            ap.error("--if-unchanged goes with --band")
        if args.band:
            got = band_only(root, args.apply, args.if_unchanged)
            print(json.dumps(got, indent=2) if args.json else "\n".join(got["then"]) or "The Garrick band is up to date.")
            return 0
        p = plan(root)
        only = [x.strip() for x in args.only.split(",") if x.strip()] or None
        if args.names:
            import names_move       # beside this file, from the same Garrick
            return names_move.main(root, args.apply, args.json)
        if args.split:
            import split        # beside this file, from the same Garrick
            return split.main(root, p, args.apply, only, args.json)
        if not args.apply:
            known = known_hashes(zones_of(root, install.lib().read_version(root))) if p["actions"]["merge"] else {}
            p["merges"] = [path for path in p["actions"]["merge"] if not isinstance(clean_merge(root, p, path, known), str)
                           or merged_before(repo_of(root, path), path_in_repo(root, path), p["files"][path][0])]
            held = would_wait(root, p, only)
            if held:                # said as the real run does it: the program waits, and with check.py the commit hooks
                p["held"] = held
                if CHECK in held and CHECK not in p["actions"]["merge"]:
                    p["hooks"], p["wiki_hook"] = [], ""
            p["then"] = [what for what, _ in next_steps(root, p)]
            _, said, walls = walls_step(root, False, False)
            if args.json:
                shown = {k: v for k, v in p.items() if k not in ("files", "recorded")}
                if shown.get("allowlist"):      # its files hold bytes, as p["files"] does
                    shown["allowlist"] = {k: v for k, v in shown["allowlist"].items() if k != "files"}
                shown["uncommitted"] = uncommitted_files(root, p)
                if walls is not None:
                    shown["walls"] = walls
                print(json.dumps(shown, indent=2))
            else:
                print(report(p))
                held = uncommitted_files(root, p)
                if held:
                    print("\nChanges not committed, so --apply skips %d file%s until they are committed: %s." % (
                        len(held), "" if len(held) == 1 else "s", ", ".join(h["path"] for h in held)))
                if said:
                    print("\n" + said)
            return 0
        go, said, walls = walls_step(root, args.yes, True, as_json=args.json, only=only is not None)
        if not go:
            if args.json:
                print(json.dumps({"walls": walls, "installed": False, "message": said}, indent=2))
            else:
                print(said)
            return 0
        applying = root
        result = apply(root, p, only, args.today)
        migrated = walls is not None
        tidy, tidy_data = ([], {})
        if migrated or args.clean:
            tidy, tidy_data = cleanups(root, set(args.clean), sys.stdin.isatty() and sys.stdout.isatty() and not args.json, args.json)
            if args.json:
                result["cleanup"] = tidy_data
        if walls is not None:
            result["walls"] = walls
        tty_now = sys.stdin.isatty() and sys.stdout.isatty() and not args.json
        result["short"] = short = short_report(p, result, only)
        full = [say_applied(p, result)] + (["", said] if said else []) + tidy
        if args.json:
            offer_data = link_offer(root, result, args.rewrite_links, tty_now, True)[1]
            if offer_data is not None:
                result["obsidian_links"] = offer_data
            keep_report(root, "\n".join([say_short(short), ""] + full))
            print(json.dumps(result, indent=2))
        else:
            offer, offered = link_offer(root, result, args.rewrite_links, tty_now)
            kept = keep_report(root, "\n".join([say_short(short), ""] + full + offer))
            print(say_short(short))
            # The full report follows where it was asked for, where the update did not finish, where the walls step or a clean-up list ran in
            # this run, and where it could not be kept to be read later. Else one line says how to read it, when there is something to do.
            if args.details or not kept or not short["finished"] or walls is not None or tidy:
                print("\n".join(["", "Details:"] + full + offer))
            else:
                if not short["good"]:
                    print("To read the details, run the update again with --details in place of --apply.")
                if offer and (tty_now or args.rewrite_links):
                    print("\n".join(offer))           # the question asked at the terminal, or the yes given with the flag, and what came of it
                elif offer and offered.get("rewritable"):
                    print(offer[1])                   # nobody was there to answer: the assistant passes the offer on
        return 1 if result["problems"] or result["unstamped"] else 0
    except (UpdateError, install.InstallError) as exc:
        return ended(str(exc))
    except OSError as exc:
        return ended("The update stopped: %s. Run it again without --apply to see where the workspace stands." % exc)
    finally:
        REFRESH_HOOKS = False            # the yes holds for this run only


if __name__ == "__main__":
    sys.exit(main())
