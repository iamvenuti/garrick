"""The checks of check.py that are not the wall check, and what only they use.

check.py loads this file, from beside itself, the first time one of these
checks runs, and never for the wall check alone (--walls-only, --staged, the
commit hook). It is not run or imported on its own.

`core` is check.py: `core.name` is that name in the copy of check.py that
loaded this file, read when the line runs. It is set before this file runs, and
it is read only. Never `import check` here: that would be a second copy, with
caches and a Finding class of its own.

Standard library only, Python 3.9 or later.
"""

from __future__ import annotations

import datetime
import hashlib
import json
import os
import posixpath
import re
import shlex
import shutil
import subprocess
import unicodedata
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple
from urllib.parse import unquote


DELIVERABLE_RE = re.compile(r"^(\d{2})(\d{2})(\d{2}) - \S")
MEETING_NAME_RE = re.compile(r"^\d{6}-[a-z0-9][a-z0-9-]*$")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def folder_elsewhere(ws: "Workspace", project: Path, where: Path) -> str:
    """Where a hub's `folder:` lands when that is another zone or a wiki, in
    words ("the Personal zone", "the Meetings wiki", "Wikis/"); "" when it is
    in the project's own zone or outside both."""
    try:
        real = where.resolve()
    except OSError:
        return ""

    def inside(top: Path) -> Optional[Tuple[str, ...]]:
        try:
            return real.relative_to(top.resolve()).parts
        except (OSError, ValueError):
            return None

    wiki = inside(ws.root / "Wikis")
    if wiki is not None:
        return "the %s wiki" % wiki[0] if wiki else "Wikis/"
    zone = inside(ws.root / "Zones")
    if zone is None:
        return ""
    own = project.parent.name if project.parent.parent == ws.root / "Zones" else None
    if not zone:
        return "Zones/"
    return "" if zone[0] == own else "the %s zone" % zone[0]


def is_faded(ws: core.Workspace, path: Path) -> bool:
    """A page or record of a wiki that faded: anywhere under its dormant/ or
    archive/ folder."""
    parts = Path(core.rel(ws, path)).parts
    return len(parts) > 3 and parts[0] == "Wikis" and parts[2] in core.FADED


AS_SHIPPED = ["System/tools/"]


def setting_zones(ws: core.Workspace, key: str) -> List[Path]:
    names = set(ws.settings.get(key, []))
    return [z for z in ws.zones if z.name in names]


# ---------------------------------------------------------------------------
# Discovery
# ---------------------------------------------------------------------------
DECISION_STATUSES = ("valid", "superseded", "withdrawn")
DECISION_SECTIONS = ("Decision", "Assumptions", "Options turned down", "Revisit when")
DECISION_NAME = re.compile(r"^\d{6} - \S.*$")


# ---------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------

CLAUDE_NAMES = {"claude.md", "claude.local.md"}


def own_note_named_as_instructions(ws: core.Workspace, path: Path) -> bool:
    """A project's hub or a thread's note whose folder is called Claude or Agents (#982). The scaffold refuses the name now;
    a folder that has it already is a finding: an error for Claude, a warning for Agents. A zone's own
    `AGENTS.md` is where it belongs, whatever the zone is called."""
    return path.suffix.lower() == ".md" and core.is_instruction_name(path.stem) and path.stem.casefold() == path.parent.name.casefold() \
        and (path.parent.parent in ws.zones or path.parent.parent.name == "Threads")


def check_claude_md(ws: core.Workspace) -> List[core.Finding]:
    out = []
    for path in core.walk_files(ws.root):
        if own_note_named_as_instructions(ws, path):
            out.append(core.Finding(core.ERROR if path.name.lower() in CLAUDE_NAMES else core.WARNING, "claude-md", core.rel(ws, path),
                               "the note of a folder called %s is a file an assistant reads as its instructions; rename the "
                               "folder and its note, by asking the assistant to rename it" % path.parent.name,
                               "A folder is called %s, and an assistant reads its note as instructions" % path.parent.name))
        elif path.name.lower() in CLAUDE_NAMES:
            out.append(core.Finding(core.ERROR, "claude-md", core.rel(ws, path),
                               "Claude Code stops reading AGENTS.md while this file exists; delete it or rename it AGENTS.md",
                               "There is a CLAUDE file in the workspace, which switches off the instructions"))
    user_level = Path.home() / ".claude" / "CLAUDE.md"
    for folder in ws.root.resolve().parents:
        for name in ("CLAUDE.md", "CLAUDE.local.md", ".claude/CLAUDE.md"):
            path = folder / name
            if path.is_file() and path.resolve() != user_level.resolve():
                out.append(core.Finding(core.WARNING, "claude-md", str(path),
                                   "a CLAUDE file above the workspace can stop Claude Code reading AGENTS.md here",
                                   "A CLAUDE file above the workspace may switch off the instructions"))
    return out


def check_memory_index(ws: core.Workspace) -> List[core.Finding]:
    """The memory index is loaded whole by every session, so it has a budget, as System/rules.md has (#664): a warning,
    never an error, when it is over 8,000 characters or a line is over 160. One warning for each index, naming the
    longest lines by number and length, and the pointers of parked or done threads still in it. Without the `memory`
    setting, or with no index in the folder, nothing is said."""
    out = []
    for folder in core.memory_folders(ws.root, ws.settings.get("memory") or []):
        report = core.memory_index_report(ws.root, folder) if folder.is_dir() else {}
        if not report or not (report["over"] or report["long"]):
            continue
        said = []
        if report["over"]:
            said.append("it is %s characters, and the most is %s" % (format(report["chars"], ","), format(core.MEMORY_INDEX_MAX, ",")))
        if report["long"]:
            said.append("%d line%s over %d characters; the longest: %s" % (
                len(report["long"]), "" if len(report["long"]) == 1 else "s", core.MEMORY_LINE_MAX,
                ", ".join("line %d (%d characters)" % (n, size) for n, size in report["long"][:5])))
        if report["leaving"]:
            said.append("%d pointer%s of a thread that is parked or done %s still in it: %s. Parking a thread moves its "
                        "pointer to parked/; `nurture` moves the rest" % (
                            len(report["leaving"]), "" if len(report["leaving"]) == 1 else "s",
                            "is" if len(report["leaving"]) == 1 else "are", ", ".join(f for f, _ in report["leaving"][:8])))
        out.append(core.Finding(core.WARNING, "memory", str(folder / report["file"]), "the memory index " + "; ".join(said),
                           "The memory index is past its budget"))
    return out


def check_memory(ws: core.Workspace) -> List[core.Finding]:
    """Every learned entry says where it came from. A memory entry, in the
    folders `memory` names in the check settings, carries `source:` and
    `created:`; a row with a Learned cell in System/context.md has one that
    reads. Either whose only source is inbound is reported too. Without the
    setting no memory is read: where a harness keeps one is not Garrick's to
    guess. A row typed by hand has no Learned cell, and nothing is said."""
    out = check_memory_index(ws)
    for path in core.memory_entries(core.memory_folders(ws.root, ws.settings.get("memory") or [])):
        origin = core.memory_origin(core.read_text(path) or "")
        r = core.rel(ws, path)
        problems = core.origin_problems(origin)
        if problems:
            out.append(core.Finding(core.WARNING, "memory", r, "a learned entry with no origin: %s; %s" % (
                "; ".join(problems), core.ORIGIN_FIX), "A memory entry does not say where it came from"))
        elif core.inbound_only(core.as_sources(origin.get("source"))):
            out.append(core.Finding(core.WARNING, "memory", r, "a learned entry whose %s" % core.INBOUND_FIX,
                               "A memory entry came only from a mail, a transcript or a page"))
    ctx_path = "System/context.md"
    for entry in ws.context.get("learned", []):
        read = core.parse_learned(entry["cell"])
        where = "the %s row %s" % (entry["table"].capitalize(), entry["row"] or "with no name")
        if read is None:
            continue
        date, sources = read
        if not date or not sources or not all(core.is_origin(s) for s in sources):
            out.append(core.Finding(core.WARNING, "memory", "System/" + entry.get("file", "context.md"),
                               "%s has a Learned cell that does not read as `YYYY-MM-DD, source`: `%s`" % (where, entry["cell"]),
                               "A learned row in the context file does not say where it came from"))
        elif core.inbound_only(sources):
            out.append(core.Finding(core.WARNING, "memory", "System/" + entry.get("file", "context.md"),
                               "%s is learned, and %s" % (where, core.INBOUND_FIX),
                               "A row in the context file came only from a mail, a transcript or a page"))
    return out


def check_zones(ws: core.Workspace) -> List[core.Finding]:
    out = []
    if not (ws.root / "Zones").is_dir():
        return [core.Finding(core.ERROR, "zones", "Zones", "no Zones folder", "There is no Zones folder")]
    if not ws.zones:
        out.append(core.Finding(core.WARNING, "zones", "Zones", "no zones yet", "There are no zones yet"))
    for zone in ws.zones:
        r = core.rel(ws, zone)
        if not (zone / ".git").exists():
            out.append(core.Finding(core.ERROR, "zones", r, "not its own git repository; run `git init` inside it",
                               "The %s zone is not its own repository" % zone.name))
        elif (zone / ".git").is_dir() and not core.has_wall_hook(zone):
            out.append(core.Finding(core.WARNING, "zones", r,
                               "no pre-commit wall check; run `python3 System/tools/check.py --install-hooks`",
                               "The %s zone does not check the walls before a commit" % zone.name))
        elif (zone / ".git").is_dir() and not core.has_merge_hooks(zone):
            out.append(merge_hooks_finding(ws, zone, "zone"))
        for name in ("AGENTS.md", "Todo.md"):
            if not (zone / name).is_file():
                out.append(core.Finding(core.ERROR, "zones", r, "has no %s" % name,
                                   "The %s zone has no %s" % (zone.name, "to-do list" if name == "Todo.md" else "instructions")))
        if not (zone / core.INBOX).is_dir():
            out.append(core.Finding(core.WARNING, "zones", r, "has no %s/ folder; mail and files for this zone have nowhere to land" % core.INBOX,
                               "The %s zone has no inbox" % zone.name))
    wikis = ws.root / "Wikis"
    for wiki in [wikis] + core.visible_dirs(wikis):
        git_dir = wiki / ".git"
        if os.path.lexists(str(git_dir)) and (git_dir.is_symlink() or not git_dir.is_dir()):
            out.append(core.Finding(core.WARNING, "zones", core.rel(ws, wiki),
                               "its .git is a file or a link pointing elsewhere; Garrick checks a wiki only when "
                               "its .git is a folder inside it, so commits here are refused",
                               "The %s wiki's .git is not a folder inside it" % wiki.name))
        elif git_dir.is_dir() and not core.has_wall_hook(wiki):
            out.append(core.Finding(core.WARNING, "zones", core.rel(ws, wiki),
                               "no pre-commit wall check; a hand edit committed here is read by the next full check "
                               "alone. Run `python3 System/tools/check.py --install-hooks`",
                               "The %s wiki does not check the walls before a commit" % wiki.name))
        elif git_dir.is_dir() and not core.has_merge_hooks(wiki):
            out.append(merge_hooks_finding(ws, wiki, "wiki"))
    return out


def merge_hooks_finding(ws: core.Workspace, repo: Path, what: str) -> core.Finding:
    """A repository with Garrick's pre-commit hook and without its merge hooks: a merge that completes on its own
    runs no pre-commit hook, so the walls are not checked on what it brings in (#497)."""
    names = ", ".join(core.missing_merge_hooks(repo))
    foreign = [n for n in core.foreign_merge_hooks(repo) if n in core.missing_merge_hooks(repo)]
    fix = ("a hook of yours is in the place of %s, which --install-hooks leaves alone: %s" % (", ".join(foreign), core.merge_hook_advice(foreign))
           if foreign else "run `python3 System/tools/check.py --install-hooks`")
    return core.Finding(core.WARNING, "zones" if what != "project repository" else "hooks", core.rel(ws, repo),
                   "has the pre-commit wall check but not %s, so a merge, a fast-forward or a rebase brings changes in "
                   "with no wall check; %s" % (names, fix),
                   "The %s %s does not check the walls when a merge brings changes in" % (repo.name, what))


def hooks_elsewhere(repo: Path) -> Optional[Tuple[str, Path]]:
    """(the setting, the folder it names) when `core.hooksPath` sends git
    anywhere but the repository's own hooks folder, whichever config sets it:
    the repository's, the user's or the system's. None when it is unset, names
    the repository's own hooks, or `repo` is not the top of a repository."""
    if not _own_repo(repo):
        return None
    value = (core._git(["config", "--get", "core.hooksPath"], repo) or "").strip()
    if not value:
        return None
    common = (core._git(["rev-parse", "--git-common-dir"], repo) or "").strip() or ".git"
    own = repo / common / "hooks"
    where = Path(os.path.expanduser(value))
    if not where.is_absolute():
        where = repo / where  # git reads a relative hooks path from the top of the working tree
    try:
        if os.path.samefile(where, own):
            return None
    except OSError:
        if os.path.realpath(where) == os.path.realpath(own):
            return None
    return value, where


def has_remote(repo: Path) -> bool:
    return bool((core._git(["remote"], repo) or "").strip())


CMUX_CONFIG = (".config", "cmux", "cmux.json")


def _without_json_comments(text: str) -> str:
    """`text` with `//` and `/* */` comments taken out, outside strings: cmux.json may be JSONC."""
    return re.sub(r'"(?:[^"\\]|\\.)*"|//[^\n]*|/\*.*?\*/', lambda m: m.group(0) if m.group(0)[0] == '"' else " ", text, flags=re.S)


def check_cmux(ws: core.Workspace) -> List[core.Finding]:
    """cmux resumes the agent sessions of its tabs itself when it reopens (`terminal.autoResumeAgentSessions`, on by
    default). Warn once when `~/.config/cmux/cmux.json` turns it off: nothing resumes the tabs then (#440)."""
    if not (ws.root / "System" / "cmux").is_dir():
        return []                                # only a workspace with the cmux extra: no other run reads the home folder
    path = Path(os.path.expanduser("~")).joinpath(*CMUX_CONFIG)
    try:
        data = json.loads(_without_json_comments(path.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return []
    nested = data.get("terminal") if isinstance(data, dict) else None
    value = nested.get("autoResumeAgentSessions") if isinstance(nested, dict) else None
    if isinstance(data, dict) and "terminal.autoResumeAgentSessions" in data:
        value = data["terminal.autoResumeAgentSessions"]
    if value is not False:
        return []
    return [core.Finding(core.WARNING, "cmux", "~/" + "/".join(CMUX_CONFIG),
                    "turns `terminal.autoResumeAgentSessions` off, so cmux does not resume the agent sessions of its tabs "
                    "when it reopens; set it to true, or delete the key", "cmux does not resume the tabs of agent sessions")]


# ---------------------------------------------------------------------------
# The parts outside the workspace (#860, #862): the Garrick band, the Finder menu
# and the cmux sidebar come on with every install and every update. Each has an
# off, its key false in System/garrick-settings.json, read here as JSON. Reads
# only: settings files, a link, and what pluginkit -m and cmux's defaults say.
# ---------------------------------------------------------------------------

OUTSIDE_SETTINGS = ("System", "garrick-settings.json")
OUTSIDE_SIDEBAR_ID = "cmux.sidebar.custom.garrick"
OUTSIDE_OFF = {"band": '"band": false', "finder": '"finder": false', "cmux-sidebar": '"cmux-sidebar": false'}


def _outside_run(args: List[str]) -> Optional[subprocess.CompletedProcess]:
    """Run one of the programs this region reads. In the account's own home, the system's own in /usr/bin, never the first
    on PATH (L10); in a test's home, the one on PATH, so a test's fake answers."""
    tool = "/usr/bin/" + args[0] if _outside_own_home() else (shutil.which(args[0]) or "/usr/bin/" + args[0])
    try:
        return subprocess.run([tool] + args[1:], capture_output=True, text=True, timeout=10, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return None


def _outside_own_home() -> bool:
    """Whether HOME is the account's own home folder, not a test's."""
    try:
        import pwd
        return Path.home().resolve() == Path(pwd.getpwuid(os.getuid()).pw_dir).resolve()
    except (KeyError, OSError, ImportError, RuntimeError):
        return False


def _outside_program(env: str, name: str, places: Tuple[str, ...]) -> bool:
    """Whether a program is on this Mac: the one `env` names, else PATH or `places`. In a home folder that is not the
    account's own (a test's), only the one `env` names."""
    named = os.environ.get(env)
    if named:
        return os.path.isfile(os.path.expanduser(named)) and os.access(os.path.expanduser(named), os.X_OK)
    if not _outside_own_home():
        return False
    return bool(shutil.which(name)) or any(os.access(os.path.expanduser(p), os.X_OK) for p in places)


def check_outside_parts(ws: core.Workspace) -> List[core.Finding]:
    """Warn when the band, the Finder menu or the cmux sidebar is missing on a Mac that has Claude Code, Garrick.app or
    cmux, and was not turned off. A settings file that does not read says nothing here: the update leaves the parts then.
    Only for a workspace the setup skill has set up (System/setup.md), as check_cmux reads the home folder only with the
    cmux extra: a workspace a test installs in a temporary folder never has this Mac read."""
    if not (ws.root / "System" / "setup.md").is_file():
        return []
    try:
        saved = json.loads((ws.root.joinpath(*OUTSIDE_SETTINGS)).read_text(encoding="utf-8"))
    except FileNotFoundError:
        saved = {}
    except (OSError, ValueError):
        return []
    if not isinstance(saved, dict):
        return []
    on = {k: saved.get(k, True) is True for k in OUTSIDE_OFF}
    home, out = Path.home(), []
    fix = "run the update (python3 System/tools/release.py update --apply) to turn it on, or set %s in System/garrick-settings.json"
    if on["band"] and _outside_program("GARRICK_CLAUDE", "claude", ("~/.local/bin/claude", "~/.claude/local/claude")):
        try:
            env = json.loads((home / ".claude" / "settings.json").read_text(encoding="utf-8")).get("env")
            value = env.get("CLAUDE_CODE_PLUGIN_DIRS") if isinstance(env, dict) else None
            loaded = isinstance(value, str) and any(d.strip().rstrip("/").endswith("garrick-band") for d in re.split(r"[:,]", value))
        except FileNotFoundError:
            loaded = False
        except (OSError, ValueError, AttributeError):
            loaded = True                    # a file that does not read: the band may be there; nothing is said
        if not loaded:
            out.append(core.Finding(core.WARNING, "band", "~/.claude/settings.json",
                               "loads no Garrick band, though Claude Code is installed: %s" % (fix % OUTSIDE_OFF["band"]),
                               "The Garrick band is not on"))
    apps = [home / "Applications" / "Garrick.app"] + ([Path("/Applications/Garrick.app")] if _outside_own_home() else [])
    if on["finder"] and any((a / "Contents" / "PlugIns" / "GarrickFinder.appex").is_dir() for a in apps):
        done = _outside_run(["pluginkit", "-m", "-i", core.OUTSIDE_FINDER_ID])
        # A "-" election is the person's own off, made in System Settings: the build keeps it, so nothing is said.
        if done is not None and done.returncode == 0 and \
                not any(l.strip().startswith(("+", "-")) for l in done.stdout.splitlines()):
            out.append(core.Finding(core.WARNING, "finder", "Garrick.app",
                               "its Finder menu is switched off in System Settings: rebuild the app with make-app.sh, or switch "
                               "it on under Login Items & Extensions; to keep it off, set %s in System/garrick-settings.json"
                               % OUTSIDE_OFF["finder"], "The Finder menu is off"))
    if on["cmux-sidebar"] and _outside_program("GARRICK_CMUX", "cmux", ("/Applications/cmux.app/Contents/Resources/bin/cmux",
                                                                       "~/Applications/cmux.app/Contents/Resources/bin/cmux")):
        link = home / ".config" / "cmux" / "sidebars" / "garrick.js"
        if not link.is_file():
            out.append(core.Finding(core.WARNING, "cmux", "~/.config/cmux/sidebars/garrick.js",
                               "is not there, though cmux is installed: %s" % (fix % OUTSIDE_OFF["cmux-sidebar"]),
                               "The cmux sidebar is not linked"))
        else:
            done = _outside_run(["defaults", "read", "com.cmuxterm.app", "cmuxExtensionSidebarProviderId"])
            # Only cmux's own sidebar (no key) is said: another sidebar selected is the person's, which the install leaves (L6).
            if done is not None and done.returncode != 0 and "does not exist" in (done.stderr or ""):
                out.append(core.Finding(core.WARNING, "cmux", "~/.config/cmux/sidebars/garrick.js",
                                   "is linked but not selected in cmux: run cmux sidebar select garrick, or set %s in "
                                   "System/garrick-settings.json" % OUTSIDE_OFF["cmux-sidebar"],
                                   "The cmux sidebar is not selected"))
    return out


def check_hooks(ws: core.Workspace) -> List[core.Finding]:
    """A zone's wall check sits in its own .git/hooks, and git runs the hooks
    there only while `core.hooksPath` is unset or names that folder. Set
    anywhere else, in the repository, for the user or for the whole machine,
    every commit skips the check and nothing says so."""
    out = []
    wikis = ws.root / "Wikis"
    repos = [(z, True) for z in ws.zones] + [(w, False) for w in [wikis] + core.visible_dirs(wikis)]
    for repo, is_zone in repos:
        if not (repo / ".git").exists():
            continue
        found = hooks_elsewhere(repo)
        if found is None:
            continue
        value, where = found
        hook = where / "pre-commit"
        try:
            text = hook.read_text(encoding="utf-8", errors="replace")
            runs = core.WALL_HOOK_MARK in text and os.access(hook, os.X_OK)
            if runs and (is_zone or '--root "$dir"' in text):
                continue  # the folder it names runs the wall check too
            if runs:
                # A zone's hook looks for the check two folders up, which a wiki is not under (#340).
                out.append(core.Finding(core.WARNING, "hooks", core.rel(ws, repo),
                                   "git takes its hooks from %s (core.hooksPath), and the wall check there is the "
                                   "zone's, which looks for the check two folders up and refuses every commit in a "
                                   "wiki; use `git config core.hooksPath .git/hooks` in %s, and "
                                   "`python3 System/tools/check.py --install-hooks`" % (value, core.rel(ws, repo)),
                                   "Git runs a zone's wall check on the %s repository" % repo.name))
                continue
        except OSError:
            pass
        what = "the wall check in its .git/hooks" if is_zone or core.has_wall_hook(repo) else "any hook in its own .git/hooks"
        out.append(core.Finding(core.WARNING, "hooks", core.rel(ws, repo),
                           "git takes its hooks from %s (core.hooksPath), so %s never runs before a commit; "
                           "run `git config core.hooksPath .git/hooks` in %s" % (value, what, core.rel(ws, repo)),
                           ("Git skips the wall check in the %s zone" % repo.name) if is_zone
                           else "Git skips the hooks of the %s repository" % repo.name))
    # A repository inside a project is the likeliest to be pushed somewhere
    # public, and the zone's hook never sees its commits.
    for repo, project, _ in core.project_repos(ws):
        if (repo / ".git").is_dir() and core.has_wall_hook(repo) and not core.has_merge_hooks(repo):
            out.append(merge_hooks_finding(ws, repo, "project repository"))
        if not (repo / ".git").is_dir() or core.has_wall_hook(repo) or not has_remote(repo):
            continue
        out.append(core.Finding(core.WARNING, "hooks", core.rel(ws, repo),
                           "a repository inside %s, with a remote, and no wall check before its commits; "
                           "run `python3 System/tools/check.py --install-hooks`" % project.name,
                           "A repository inside %s pushes without a wall check" % project.name))
    return out


def _check_siblings(ws: core.Workspace, folders: List[Path], level: str, out: List[core.Finding]) -> None:
    """The three naming questions, folder by folder: can it be stored and does
    it read as a name (`is_display_name`, an error either way), does it say how
    it is said or carry a `spoken` form (a warning), and can a sibling be told
    from it by ear, through either's spoken form."""
    for folder in folders:
        ok, why = core.is_display_name(folder.name)
        if not ok:
            out.append(core.Finding(core.ERROR, "names", core.rel(ws, folder), "%s name will not work: %s" % (level, why),
                               "The %s name %s will not work" % (level, folder.name)))
            continue
        said, why = core.is_sayable(folder.name)
        spoken = core.spoken_of(folder)
        note = folder / (folder.name + ".md")
        where = core.rel(ws, note if note.is_file() else folder)
        if level == "zone":
            if not said:
                out.append(core.Finding(core.ERROR, "names", core.rel(ws, folder),
                                   "zone name does not say how it is said: %s, and a zone has no note to carry "
                                   "a `spoken` form" % why,
                                   "The zone name %s cannot be said as written" % folder.name))
        elif not said and not spoken:
            out.append(core.Finding(core.WARNING, "names", where,
                               "%s name does not say how it is said: %s; give the note a `spoken:` form, so "
                               "asking for it by ear finds it" % (level, why),
                               "The %s %s has no spoken form" % (level, folder.name)))
        elif spoken:
            ok, why = core.is_sayable(spoken)
            if not ok:
                out.append(core.Finding(core.WARNING, "names", where,
                                   "`spoken: %s` does not say how it is said either: %s" % (spoken, why),
                                   "The spoken form of %s cannot be said as written" % folder.name))
    for i, a in enumerate(folders):
        for b in folders[i + 1:]:
            clash = core.spoken_clash(a.name, b.name, core.spoken_of(a), core.spoken_of(b))
            if clash:
                heard = "" if clash == (a.name, b.name) else ", said \"%s\" and \"%s\"" % clash
                out.append(core.Finding(core.WARNING, "names", core.rel(ws, a.parent),
                                   "%ss \"%s\" and \"%s\" sound alike%s" % (level, a.name, b.name, heard),
                                   "The %ss %s and %s sound alike" % (level, a.name, b.name)))


def check_names(ws: core.Workspace) -> List[core.Finding]:
    out: List[core.Finding] = []
    _check_siblings(ws, ws.zones, "zone", out)
    for zone in ws.zones:
        _check_siblings(ws, core.project_dirs(zone), "project", out)
    for project, _ in ws.projects:
        _check_siblings(ws, core.visible_dirs(project / "Threads"), "thread", out)
    return out


# The values the templates and the threads skill write, and nothing else: a
# thread is set aside with parked and closed with done. A project takes the
# same three, since one with no thread notes is parked as a thread of its own.
# Any other word reads as live to every tool, whatever it meant.
THREAD_STATUSES = ("active", "parked", "done")
PROJECT_STATUSES = THREAD_STATUSES
ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def bad_dates(fm: dict) -> List[str]:
    """`created` and `updated` values that are not a real YYYY-MM-DD date."""
    out = []
    for key in ("created", "updated"):
        value = fm.get(key)
        if value is None:
            continue
        text = value.strip() if isinstance(value, str) else ""
        try:
            ok = bool(ISO_DATE_RE.match(text)) and bool(datetime.date(int(text[:4]), int(text[5:7]), int(text[8:])))
        except ValueError:
            ok = False
        if not ok:
            out.append("`%s` is %r, should be a date written YYYY-MM-DD" % (key, value))
    return out


def bad_status(fm: dict, allowed: Tuple[str, ...]) -> Optional[str]:
    """The `status` value when it is set to anything but one of `allowed`."""
    value = fm.get("status")
    if value is None:
        return None  # read as active by every tool
    if isinstance(value, str) and value.strip().lower() in allowed:
        return None
    return "`status` is %r, should be %s" % (value, " or ".join(", ".join(allowed).rsplit(", ", 1)))


def in_system(ws: core.Workspace, project: Path) -> bool:
    """A project about the workspace itself, kept in System/ rather than a zone."""
    return project.parent == ws.root / "System"


def renamed_note(folder: Path) -> str:
    """When `<Name>.md` is missing but `<Name>-v2.md` (or later) is there, a
    hint saying so: hub and thread notes are found by their exact name."""
    found = sorted(p.name for p in folder.glob("*.md") if re.fullmatch(re.escape(folder.name) + r"-v\d+\.md", p.name))
    return "; %s is there, but these notes are found by name, so rename it back" % found[-1] if found else ""


def own_resume(text: str) -> bool:
    """Does a hub hold the project's resume point itself, as a project that
    is one thread does: a `### Resume here` block, or its `### Outcome`?"""
    return any(l.strip().lower() in ("### resume here", "### outcome") for l in text.splitlines())


def link_names(text: str) -> set:
    """The last part of every wikilink in `text`, lower-cased, without .md."""
    out = set()
    for m in core.WIKILINK_RE.finditer(text):
        target = m.group(1).split("|", 1)[0].split("#", 1)[0].strip().rstrip("\\")
        if target:
            out.add(core._strip_md(tuple(target.split("/")))[-1].strip().lower())
    return out


def section(text: str, heading: str) -> str:
    """The body of a `## <heading>` section, up to the next `## ` heading."""
    m = re.search(r"(?ms)^## %s[ \t]*$(.*?)(?=^## |\Z)" % re.escape(heading), text)
    return m.group(1) if m else ""


LAYOUTS = ("thread-first",)
# The only folders a thread-first project keeps outside its threads.
THREAD_FIRST_ALLOWED = {"threads", "archive"}


def check_projects(ws: core.Workspace) -> List[core.Finding]:
    out = []
    for project, fm in ws.projects:
        hub = project / (project.name + ".md")
        r = core.rel(ws, hub)
        system = in_system(ws, project)
        spoken = "%s, %s" % (project.parent.name, project.name)
        if not hub.is_file():
            out.append(core.Finding(core.ERROR, "projects", core.rel(ws, project), "no hub note %s.md%s" % (project.name, renamed_note(project)),
                               "Project %s has no hub note" % spoken))
            continue
        if fm.get("type") != "project":
            out.append(core.Finding(core.ERROR, "projects", r, "frontmatter `type` is %r, should be project" % fm.get("type"),
                               "The %s hub note is not marked as a project" % project.name))
        if fm.get("zone") != project.parent.name and not (system and fm.get("zone") is None):
            out.append(core.Finding(core.ERROR, "projects", r,
                               "frontmatter `zone` is %r but the project sits in %s" % (fm.get("zone"), project.parent.name),
                               "The %s hub note names the wrong zone" % project.name))
        status = bad_status(fm, PROJECT_STATUSES)
        if status:
            out.append(core.Finding(core.ERROR, "projects", r, status, "Project %s has a status no tool reads" % project.name))
        for problem in bad_dates(fm):
            out.append(core.Finding(core.ERROR, "projects", r, problem, "The %s hub note has a date in the wrong form" % project.name))
        threads = core.visible_dirs(project / "Threads")
        text = core.read_text(hub) or ""
        if not threads and not own_resume(text) and str(fm.get("layout") or "").strip().lower() != "thread-first":
            out.append(core.Finding(core.WARNING, "projects", core.rel(ws, project),
                               "no threads, and no `### Resume here` block in the hub; a project that is one job "
                               "keeps its resume point in the hub, and separate jobs say `layout: thread-first`",
                               "Project %s has no threads" % project.name))
        # The hub is the project's index: it links every thread, and lists a
        # finished one under ## Finished.
        linked = link_names(text)
        finished = section(text, "Finished").lower()
        for thread in threads:
            if thread.name.lower() not in linked:
                out.append(core.Finding(core.WARNING, "projects", r, "does not link the thread %s; the hub lists every thread" % thread.name,
                                   "The %s hub note does not list the thread %s" % (project.name, thread.name)))
            elif str(core.parse_frontmatter(thread / (thread.name + ".md")).get("status") or "").strip().lower() == "done" \
                    and thread.name.lower() not in finished:
                out.append(core.Finding(core.WARNING, "projects", r,
                                   "the finished thread %s is not listed under `## Finished`" % thread.name,
                                   "The %s hub note does not list the finished thread %s" % (project.name, thread.name)))
        # Where the project's files are, when they are not in the project: a
        # folder left in place, such as a shared drive. Read, never written.
        if "folder" in fm:
            where = core.work_folder(ws.root, fm.get("folder"))
            if where is None:
                out.append(core.Finding(core.WARNING, "projects", r,
                                   "`folder` is empty; name the folder the project's files are in, or take the key out",
                                   "The %s hub note names no folder for its files" % project.name))
            elif not where.is_dir():
                out.append(core.Finding(core.WARNING, "projects", r,
                                   "`folder` is %s, which is %s" % (str(fm.get("folder")).strip(),
                                                                    "a file, not a folder" if where.exists() else "not there"),
                                   "The %s hub note points at a folder that is not there" % project.name))
            else:
                # The work's page lists the folder's file names, so a folder in
                # another zone or a wiki would show them across a zone's walls.
                crossed = folder_elsewhere(ws, project, where)
                if crossed:
                    out.append(core.Finding(core.WARNING, "projects", r,
                                       "`folder` is %s, which is %s; the work's page would list that folder's file "
                                       "names here. Name a folder outside the zones and wikis, or in this project's zone"
                                       % (str(fm.get("folder")).strip(), crossed),
                                       "The %s hub note points into %s" % (project.name, crossed)))
        layout = fm.get("layout")
        if layout is not None and layout not in LAYOUTS:
            out.append(core.Finding(core.WARNING, "projects", r, "`layout` is %r; the one there is: %s" % (layout, ", ".join(LAYOUTS)),
                               "The %s hub note names a layout no check knows" % project.name))
        elif layout == "thread-first":
            for folder in core.visible_dirs(project):
                if folder.name.lower() not in THREAD_FIRST_ALLOWED:
                    out.append(core.Finding(core.WARNING, "projects", core.rel(ws, folder),
                                       "the project is thread-first, so everything sits inside a thread: move it into "
                                       "Threads/<Thread>/, and give material with no thread a thread of its own",
                                       "Project %s keeps a folder outside its threads" % project.name))
    return out


MIXED_SPLIT = "; these threads look like separate jobs, so split the project into separate jobs instead"


def keeps_papers(folder: Path) -> bool:
    """Does the folder hold a file of its own that a Join would move? Only files git tracks count, and not a
    `.gitkeep`, a `.DS_Store`, or a `published.md` ledger with no row: the files `scaffold.py layout --join` never moves
    (N1). An empty folder is no papers, so the check must not name it. extras/status/status.py's `mixed_papers`
    applies the same test."""
    if not folder.is_dir():
        return False
    listing = core._git(["ls-files", "-z", "--", "."], folder) or ""
    for name in (n for n in listing.split("\0") if n):
        path = folder / name
        base = Path(name).name
        if base in (".gitkeep", ".DS_Store") or path.is_symlink() or not path.is_file():
            continue
        if name == "published.md" and folder.name == "Deliverables" and not any(
                l.strip().startswith("|") and len(cells := [c.strip() for c in l.strip().strip("|").split("|")]) > 1
                and cells[1] and not set(cells[0]) <= set("-: ") and cells[0].lower() != "date"
                for l in (core.read_text(path) or "").splitlines()):
            continue
        return True
    return False


def check_mixed_papers(ws: core.Workspace) -> List[core.Finding]:
    """A project that is one job with a thread holding `Sources/` or `Deliverables/` of its own (#632). In one job every
    thread uses the project's papers, so the files belong in the project's: the fix moves them up, in one commit that
    Undo takes back (`scaffold.py layout --join`). Where the threads look like separate jobs (the hub has no resume
    point, or every thread keeps its own papers), the other answer is to split the project. Read only."""
    out = []
    for project, pfm in ws.projects:
        if str(pfm.get("layout") or "").strip().lower() == "thread-first":
            continue
        threads = core.visible_dirs(project / "Threads")
        holding = [t for t in threads if any(keeps_papers(t / k) for k in ("Sources", "Deliverables"))]
        if not holding:
            continue
        hub = project / (project.name + ".md")
        text = core.read_text(hub) or ""
        looks_separate = len(holding) == len(threads) or not own_resume(text)
        names = ", ".join(t.name for t in holding[:3]) + (" and %d more" % (len(holding) - 3) if len(holding) > 3 else "")
        out.append(core.Finding(core.WARNING, "projects", core.rel(ws, hub),
                           "%s %s keeps its own Sources/ or Deliverables/; a thread of a one-job project uses the project's, "
                           "so move them up%s" % (core.MIXED_PAPERS, names, MIXED_SPLIT if looks_separate else ""),
                           "Project %s keeps papers in a thread of its own" % project.name))
    return out


def check_threads(ws: core.Workspace) -> List[core.Finding]:
    out = []
    for project, pfm in ws.projects:
        for thread in core.visible_dirs(project / "Threads"):
            note = thread / (thread.name + ".md")
            r = core.rel(ws, note)
            spoken = "%s, %s" % (project.name, thread.name)
            if not note.is_file():
                out.append(core.Finding(core.ERROR, "threads", core.rel(ws, thread), "no thread note %s.md%s" % (thread.name, renamed_note(thread)),
                                   "Thread %s has no note" % spoken))
                continue
            fm = core.parse_frontmatter(note)
            if fm.get("type") != "thread":
                out.append(core.Finding(core.ERROR, "threads", r, "frontmatter `type` is %r, should be thread" % fm.get("type"),
                                   "Thread %s is not marked as a thread" % spoken))
            status = bad_status(fm, THREAD_STATUSES)
            if status:
                out.append(core.Finding(core.ERROR, "threads", r, status, "Thread %s has a status no tool reads" % spoken))
            for problem in bad_dates(fm):
                out.append(core.Finding(core.ERROR, "threads", r, problem, "Thread %s has a date in the wrong form" % spoken))
            text = core.read_text(note) or ""
            lines = [l.strip() for l in text.splitlines()]
            try:
                sop = lines.index("## State of play")
            except ValueError:
                sop = -1
            done = str(fm.get("status") or "").strip().lower() == "done"
            if done:
                # A finished thread keeps an Outcome where the resume point was.
                outcome = next((i for i, l in enumerate(lines) if l.lower() == "### outcome"), -1)
                if outcome < 0:
                    out.append(core.Finding(core.ERROR, "threads", r, "status is done but there is no `### Outcome` block",
                                       "Thread %s is done but has no outcome" % spoken))
                elif sop >= 0 and outcome < sop:
                    out.append(core.Finding(core.ERROR, "threads", r, "`### Outcome` sits outside `## State of play`",
                                       "Thread %s has its outcome in the wrong place" % spoken))
            else:
                resume = next((i for i, l in enumerate(lines) if l.lower() == "### resume here"), -1)
                if sop < 0:
                    out.append(core.Finding(core.ERROR, "threads", r, "no `## State of play` section",
                                       "Thread %s has no state of play" % spoken))
                if resume < 0:
                    out.append(core.Finding(core.ERROR, "threads", r, "no `### Resume here` block",
                                       "Thread %s has no resume point" % spoken))
                elif sop >= 0 and resume < sop:
                    out.append(core.Finding(core.ERROR, "threads", r, "`### Resume here` sits outside `## State of play`",
                                       "Thread %s has its resume point in the wrong place" % spoken))
            link = str(fm.get("project") or "")
            if link and project.name.lower() not in link.lower():
                out.append(core.Finding(core.WARNING, "threads", r, "`project` is %s but the thread sits in %s" % (link, project.name),
                                   "Thread %s points at the wrong project" % spoken))
    out += _note_files(ws)
    return out


_NOTE_NAME = re.compile(r"^\d{6} - .+\.md$")


def _note_files(ws: core.Workspace) -> List[core.Finding]:
    """A note to yourself (`kind: note` in its frontmatter, #569) is a dated file, `YYMMDD - <title>.md`, in a
    Notes/ folder of its thread or project. One with no date in its name, or anywhere else, is out of place: the
    next wrap and the thread's opening look for notes only there."""
    out = []
    for project, _ in ws.projects:
        for path in core.walk_files(project):
            if path.suffix != ".md":
                continue
            try:
                with open(str(path), "rb") as f:
                    head = f.read(600).decode("utf-8", errors="replace")
            except OSError:
                continue
            if not head.startswith("---") or not re.search(r"^kind:\s*[\"']?note[\"']?\s*$", head.split("\n---", 1)[0], re.M):
                continue
            r = core.rel(ws, path)
            if path.parent.name != "Notes":
                out.append(core.Finding(core.WARNING, "threads", r, "a note to yourself (`kind: note`) sits outside a `Notes/` folder; "
                                   "move it to its thread's `Notes/`", "A note is outside a Notes folder"))
            if not _NOTE_NAME.match(path.name):
                out.append(core.Finding(core.WARNING, "threads", r, "a note to yourself has no date in its name; rename it "
                                   "`YYMMDD - <title>.md`", "A note has no date in its name"))
    return out


def check_history(ws: core.Workspace) -> List[core.Finding]:
    """A hub or thread note over `note-max-words`, and a Resume here block over `resume-max-words` (#502): each
    finding names the note, its words and the limit. The first is mechanical (history.py moves the older dated
    entries); the second is a rewrite: with `resume-trim` `ask` only the user's yes makes it, with `auto` an attended session does."""
    try:
        import history
    except ImportError:
        return []
    cap = history.limits(ws.root)
    mode = history.trim_mode(ws.root)       # "ask" under GARRICK_HEADLESS=1, whatever the file says (#527)
    out: List[core.Finding] = []
    for project, fm in ws.projects:
        notes = [("projects", project / (project.name + ".md"), project.name)]
        notes += [("threads", t / (t.name + ".md"), "%s, %s" % (project.name, t.name)) for t in core.visible_dirs(project / "Threads")]
        for name, note, spoken in notes:
            text = core.read_text(note) if note.is_file() else None
            if not text:
                continue
            words = history.note_words(text)
            if words > cap["note-max-words"]:
                out.append(core.Finding(core.WARNING, name, core.rel(ws, note), history.note_over(words, cap["note-max-words"]),
                                   "%s is %d words long, over its limit of %d" % (spoken, words, cap["note-max-words"])))
            block = history.resume_words(text)
            if block > cap["resume-max-words"]:
                out.append(core.Finding(core.WARNING, "resume", core.rel(ws, note), history.resume_over(block, cap["resume-max-words"], mode),
                                   "The resume point of %s is %d words long, over its limit of %d"
                                   % (spoken, block, cap["resume-max-words"])))
    return out


def check_changed_facts(ws: core.Workspace) -> List[core.Finding]:
    """A line under `## Changed facts` that gives two values with no date that reads between them, or one value twice (#760): `correct.py
    --changed` writes the line with its date and two values, so a hand or a later correction changed it. Only that heading is read, in hubs, thread notes, context.md and
    names.md, so a sentence with "since" and "until then" anywhere else is never one."""
    try:
        import correct
        broken = correct.broken_facts
    except (ImportError, AttributeError):
        return []
    notes = [(ws.root / "System" / name, name) for name in ("context.md", "names.md")]
    for project, _ in ws.projects:
        notes.append((project / (project.name + ".md"), project.name))
        notes += [(t / (t.name + ".md"), "%s, %s" % (project.name, t.name)) for t in core.visible_dirs(project / "Threads")]
    out: List[core.Finding] = []
    for note, spoken in notes:
        text = core.read_text(note) if note.is_file() else None
        for line, what in sorted(broken(text).items()) if text else ():
            if what == "same":
                out.append(core.Finding(core.WARNING, "changed", core.rel(ws, note),
                                   "line %d, under Changed facts, gives the same value twice, so it says nothing. Put the earlier value back, "
                                   "or take the line out" % line, "A changed fact in %s has the same value twice" % spoken))
                continue
            out.append(core.Finding(core.WARNING, "changed", core.rel(ws, note),
                               "line %d, under Changed facts, gives two values and no date that reads between them. Write it as "
                               "`- <new> since YYYY-MM-DD; <old> until then`" % line,
                               "A changed fact in %s has two values and no date that reads" % spoken))
    return out


MEETING_MAX_WORDS = 450


def check_concise_pages(ws: core.Workspace) -> List[core.Finding]:
    """A meeting or mail page over `meeting-max-words` words of body (450 unless the settings say), for the pages
    filed on or after the day `meetings-concise` names in System/garrick-settings.json, the day the user turned the
    concise format on (#479). Without that key the check says nothing, and a page filed before it never counts. A
    page's filed day is its `created:`."""
    settings = core.read_settings(ws.root)
    try:
        start = datetime.date.fromisoformat(str(settings.get("meetings-concise") or "").strip())
    except ValueError:
        return []
    limit = settings.get("meeting-max-words")
    if not isinstance(limit, int) or isinstance(limit, bool) or limit <= 0:
        limit = MEETING_MAX_WORDS
    out: List[core.Finding] = []
    for page, fm in sorted(ws.meetings.items()):
        if fm.get("type") not in ("meeting", "email"):
            continue
        try:
            filed = datetime.date.fromisoformat(str(fm.get("created") or "").strip())
        except ValueError:
            continue
        if filed < start:
            continue
        words = len(core.body_of(core.read_text(page) or "").split())
        if words > limit:
            out.append(core.Finding(core.WARNING, "meetings", core.rel(ws, page),
                               "its body is %d words, over the %d of `meeting-max-words`; a page is one line on who was there, "
                               "`## Key points` and `## Actions`, about 350 words" % (words, limit),
                               "A meeting page is %d words long, over its limit of %d" % (words, limit)))
    return out


RESUME_END_RE = re.compile(r"^(#{1,3} |---\s*$)")
TICK_RE = re.compile(r"`([^`\n]+)`")
PATHLIKE_RE = re.compile(r"^[\w./~ ()&',+-]+(\.[A-Za-z0-9]{1,5}|/)$")
COMMAND_RE = re.compile(r"^(python3?|bash|sh|node|open|cd|git|gh)\s")


def resume_block(text: str) -> List[str]:
    """The lines of a note's `### Resume here` block, up to the next heading or rule."""
    lines = text.splitlines()
    start = next((i for i, l in enumerate(lines) if l.strip().lower() == "### resume here"), -1)
    if start < 0:
        return []
    out = []
    for line in lines[start + 1:]:
        if RESUME_END_RE.match(line.strip()):
            break
        out.append(line)
    return out


RESUME_PROMPT_RE = re.compile(r"^\s*\|\s*(%s)\s*\|\s*<" % "|".join(re.escape(label) for label in core.RESUME_LABELS))
RESUME_DATE_PROMPT = "**Where it stands, <"


# A line that says its file sits on a shared or synced drive: the path is
# read there, not here, and the check cannot see it.
SHARE_RE = re.compile(r"\b(?:share|shared|sharepoint|onedrive|google drive|dropbox)\b", re.I)
# A part inside an Office file, which is a zip: `xl/workbook.xml`, `word/document.xml`.
OFFICE_PART_RE = re.compile(r"^(?:xl|ppt|word|docProps|customXml|_rels)/")
STALE_DAYS = 14
# Files that are not work on a thread: archives, build output, scripts and hidden files.
NOT_WORK_RE = re.compile(r"(?:^|/)(?:archive|render[^/]*|build)/|\.(?:py|sh)$|(?:^|/)\.", re.I)


def live_status(fm: dict) -> bool:
    return str(fm.get("status") or "").strip().lower() not in ("done", "parked")


def path_bases(ws: core.Workspace, project: Path, note: Path) -> List[Path]:
    """Where a relative path written in a note may start: the note's folder and
    those above it in the project, the project's own folders, the zone, the
    workspace, the wikis and the skills."""
    bases, d = [], note.parent
    while d == project or project in d.parents:
        bases.append(d)
        d = d.parent
    bases += [x for x in core.visible_dirs(project) if x not in bases]
    bases += [project.parent, ws.root / "Zones", ws.root, ws.root / "Wikis"] + core.visible_dirs(ws.root / "Wikis")
    bases += [ws.root / "System" / "skills"]
    return bases


def local_base_count(project: Path, note: Path) -> int:
    """How many of path_bases() are the note's own: its folder and those above
    it in the project, and the project's own folders."""
    bases, d = [], note.parent
    while d == project or project in d.parents:
        bases.append(d)
        d = d.parent
    return len(bases) + len([x for x in core.visible_dirs(project) if x not in bases])


Siblings = Tuple[set, List[Tuple[Path, Path]], Dict[Path, set]]


def sibling_bases(ws: core.Workspace, project: Path, note: Path) -> Siblings:
    """Where a path into another project of the same zone may start, as
    (base, the sibling project): each sibling's own folder and its threads'
    folders. A note may name a file one project over,
    `Deliverables/<deck>.pptx` of the project the work goes on from. Never a
    project outside the zone, nor one under System/; sibling_found holds every
    hit to the same. Worked out once per note; the third part caches each sibling's
    files as they are named on disk, listed on its first hit."""
    zone = project.parent
    if zone not in ws.zones:
        return set(), [], {}
    out: List[Tuple[Path, Path]] = []
    for other, _ in ws.projects:
        if other.parent != zone or other == project:
            continue
        out.append((other, other))
        out.extend((thread, other) for thread in core.visible_dirs(other / "Threads"))
    return set(), out, {}


def sibling_found(ws: core.Workspace, siblings: Siblings, path: str) -> bool:
    """Is `path` a file of a sibling project, read from one of its bases? Its
    real path must be one of that project's files as they are named on disk,
    in a project folder that sits in the zone: so a link or `..` leading into
    another zone confirms nothing, and nor does a path or a link spelt in
    another case, which a case-insensitive disk opens but which would read as
    no thread; a folder, every file in it."""
    mine, bases, listed = siblings
    for base, other in bases:
        candidate = base / path
        try:
            if not candidate.exists():
                continue
            home = other.resolve()
            if home.parent != other.parent.resolve():
                continue  # the project folder is itself a link out of the zone
            real = candidate.resolve()
        except (OSError, RuntimeError):
            continue
        if other not in listed:
            listed[other] = {home / f.relative_to(other) for f in core.walk_files(other, nested=True)}
        if real in listed[other]:
            files = [real]
        else:
            # A folder counts when it holds files, every one of them clear.
            files = [f for f in listed[other] if real in f.parents] if real.is_dir() else []
        if files:
            return True
    return False


def ticked_paths(line: str) -> List[str]:
    """The `backticked` paths on one line: not placeholders, commands, web
    addresses, globs, Office parts, scratch folders or a bare name."""
    out = []
    for m in TICK_RE.finditer(line):
        path = m.group(1).strip()
        if (path.startswith(("<", "/tmp/", "/private/", "/var/")) or "://" in path or "*" in path
                or COMMAND_RE.match(path) or OFFICE_PART_RE.match(path) or not PATHLIKE_RE.match(path)
                or "/" not in path.rstrip("/")):
            continue
        out.append(path)
    return out


# What ends a path written in prose or in a link: a space, a bracket, a quote,
# a comma, a pipe. A path inside a file name that holds one is read in pieces,
# which can only add paths to look at (#340).
_PATH_SPLIT_RE = re.compile(r"[\s`()\[\]<>\"'“”‘’,;|*{}]+")
_PATH_TAIL_RE = re.compile(r"(?::\d+)+$|#.*$")


def path_tokens(line: str) -> List[str]:
    """Every path-like token on a line, backticked or not: one with a `/` in
    it, read as it is and with any `%xx` undone, a `:12` or `#heading` taken
    off, a backslash read as a slash, a `file://` address as its path, and
    invisible marks dropped. Web addresses and other schemes are not paths."""
    out = []
    for raw in _PATH_SPLIT_RE.split(line):
        for token in {raw, unquote(raw)}:
            token = "".join(ch for ch in token if unicodedata.category(ch) != "Cf")
            if token.startswith("file://"):
                token = token[len("file://"):]
            elif "://" in token:
                continue
            token = _PATH_TAIL_RE.sub("", token.replace("\\", "/")).rstrip(".,:!?")
            if "/" in token.rstrip("/") and token not in out:
                out.append(token)
    return out


def _folded(parts) -> Tuple[str, ...]:
    return tuple(unicodedata.normalize("NFC", str(x)).casefold() for x in parts)


_LINK_SPAN_RE = re.compile(r"\]\([^)\n]*\)|\[\[[^\]\n]*\]\]|<[^>\n]*>|file://\S*")


def _marked_spans(line: str) -> List[Tuple[int, int]]:
    """Where a path on `line` is marked as one: between backticks, as a link
    target, or as a `file://` address."""
    return [m.span() for rx in (TICK_RE, _LINK_SPAN_RE) for m in rx.finditer(line)]


def _bare_path(token: str, line: str, spans: List[Tuple[int, int]]) -> bool:
    """A path-like word in prose: not marked as a path, with no file
    extension, so `work/life balance` is words and not a place."""
    if token.startswith(("~", "/")) or re.search(r"\.[A-Za-z0-9]{1,5}$", token.rstrip("/")):
        return False
    folded, text = token.casefold(), line.casefold()
    if len(text) != len(line) or folded not in text:    # folding moved the spans (ß), or read after rewriting: never bare
        return False
    return not any(folded in text[a:b] for a, b in spans)


def other_zone_paths(ws: core.Workspace, note: Path, bases: List[Path], lines: List[str],
                     local: int = 0) -> List[str]:
    """The paths in `lines`, backticked or not, that land in a zone other than
    the note's. Zone names are compared folded (case, Unicode form), so a
    case-insensitive disk opens `personal/` as `Personal/`. A path is first
    read from the note's own folder and project (the first `local` of `bases`):
    where it is there, it is that file, and it is across a zone only if it
    leads there by a link. Else, from any place a path may start, cleaned of
    `..` or with every link resolved, it lands in another zone or not. Zones
    never reference each other unless asked (#340). A bare word in prose, not
    marked as a path and with no extension, counts only when the path it names
    is there in the other zone ("work/life balance" is not a path). A marked
    path on a remote drive (`share:Shared Projects/x`), or in a folder whose
    name only ends as a zone's does, is not that zone's (#945, elsewhere())."""
    # A remote path's start: `share:` or `user@host:`, and no file, drive letter or line number.
    prefix = re.compile(r"(?!file:|\d+:)(?:[\w+-]{2,}|[\w.+-]+@[\w.-]+):(?=[^\s/])", re.I)
    try:
        mine = next((z.resolve() for z in ws.zones if z.resolve() in note.resolve().parents), None)
        others = [_folded(z.resolve().parts) for z in ws.zones if z.resolve() != mine]
    except (OSError, RuntimeError):
        return []
    if mine is None:
        return []

    def lands(start: Path) -> bool:
        try:
            forms = [Path(os.path.normpath(str(start))), start.resolve()]
        except (OSError, RuntimeError):
            forms = [Path(os.path.normpath(str(start)))]
        return any(f[:len(z)] == z for z in others for f in (_folded(x.parts) for x in forms))

    def crosses(variants: List[str], bare: bool = False) -> bool:
        first = variants[0]
        if first.startswith(("~", "/")):
            return any(lands(Path(v).expanduser()) for v in variants)
        present = [b / v for v in variants for b in bases[:local] if (b / v).exists()]
        if bare:
            # Prose: only a path that is there, from any place one may start.
            return any(lands(b / v) for v in variants for b in bases if (b / v).exists())
        return any(lands(start) for start in (present or [b / v for v in variants for b in bases]))

    def elsewhere(text: str) -> bool:
        """Is the marked `text` surely no path into another zone, for every zone's name in it? In doubt, no."""
        remote = prefix.match(text)
        path = text[remote.end():] if remote else text
        spelled = [(z, re.escape(unicodedata.normalize("NFC", z.name)).replace("\\ ", r"\s+").replace("'", "['’]"))
                   for z in ws.zones if z.name in names]
        found = [(z, m) for z, n in spelled for m in re.finditer(r"(?<=/)%s(?!\w)/?|%s/" % (n, n), path, re.I)]
        if not found or path != path.strip() or re.search(r"[`\[\]<>|:;]", path):
            return False
        for z, m in found:
            parts, below = path[:m.start()].split("/"), path[m.end():].lstrip("/")
            words = [w for part in parts if part.split() != [part] for w in part.split()]
            # The words of a folder's name (`Shared Projects/`), not of a command or a sentence (`see Projects/`).
            verb = r"(?!(?:see|open|read|copy|move|use|edit|from|to|in|and|with|the)$)"
            tail = parts[-1][-1:].isspace() and parts[-1].strip() and all(re.match(verb + r"[\w&'’-]+$", w, re.I) for w in words)
            sure = tail and all(w[0].isupper() or w[0].isdigit() for w in words)
            if ".." in below.split("/") or not (sure or remote and (tail or parts == [""])):
                return False
            cuts = [below] + [below[:i] for i, ch in enumerate(below) if ch.isspace()]
            # `share:Projects/x`, `Review Projects/x`: maybe a label or a verb, so the zone must not even have that project.
            cuts = [_PATH_TAIL_RE.sub("", c).rstrip(" .,:!?") for c in cuts] + ([] if sure and remote else [below.split("/")[0]])
            if any((c or not sure) and (z / c).exists() for c in cuts):
                return False
        read = tuple(m.group(0).rstrip("/") + "/" for _, m in found)
        return not any(crosses([t]) for t in [path] * all(m.start() for _, m in found)
                       + [t for t in path_tokens(path) if not t.startswith(read)])

    names = [z.name for z in ws.zones if z.resolve() != mine]
    out = []
    for line in lines:
        # A line that is rewritten to be read, or whose backticks do not pair, keeps every path in it. The escaped
        # bar of a table row, `\|`, rewrites nothing outside the marked text it stands in, and a text that holds it
        # is never clear; on such a line only a remote path can be, and none that starts with a folder there is. Any
        # other backslash keeps every path, and so does a bar straight after a mark that may close a path, as before.
        asis = line == unicodedata.normalize("NFC", unquote(line)) and not re.search(r"\\(?!\|)|(?:[.,:!?]|:\d+)\\|``", line)
        if asis and line.count("`") % 2 == 0 and not any(unicodedata.category(ch) == "Cf" for ch in line):
            for a, b in _marked_spans(line):
                text = line[a:b].strip("`[]()<>")
                try:
                    clear = (line[a] != "<" and ("\\" not in line or prefix.match(text) is not None
                                                 and not any(os.path.lexists(str(b / text.split("/")[0])) for b in bases))
                             and elsewhere(text))                   # `<2 of these, then -> that` is prose
                except (OSError, ValueError):                       # the disk cannot say (a name too long): reported
                    clear = False
                if clear:
                    line = line[:a] + line[a:b].replace(text, " " * len(text)) + line[b:]
        spans = _marked_spans(line)
        for path in path_tokens(line):
            if path not in out and crosses([path], _bare_path(path, line, spans)) \
                    and not any(same_path_text(path, o) for o in out):
                out.append(path)
        # A zone's name may hold a space or an apostrophe (rules.md allows both),
        # which splits a path in pieces. So the line is also searched for each
        # other zone's name followed by `/`, written as it is, with the path
        # before it and the words after it; it is a crossing unless the path
        # that starts there is in the note's own project (#340).
        plain = "".join(ch for ch in unquote(line).replace("\\", "/") if unicodedata.category(ch) != "Cf")
        plain = unicodedata.normalize("NFC", plain)
        for name in names:
            spelled = re.escape(unicodedata.normalize("NFC", name)).replace("\\ ", r"\s+").replace("'", "['’]")
            # The name followed by `/`, or a whole path part after a `/`.
            for m in re.finditer(r"(?:(?<=/)%s(?![\w])|%s/)" % (spelled, spelled), plain, re.I):
                before = re.search(r"[\w.~%/-]*$", plain[:m.start()]).group(0)
                rest = re.split(r"[`()\[\]<>\"|\n]", plain[m.end():], 1)[0]
                full = _PATH_TAIL_RE.sub("", before + name + ("/" if m.group(0).endswith("/") else "") + rest)
                full = full.rstrip(" .,:!?")
                variants = [full] + [full[:i].rstrip() for i in range(len(full) - 1, 0, -1) if full[i] == " "]
                variants = [v for v in variants if "/" in v]
                shown = full[:60]
                # Fail closed: a line that was rewritten to be read (escapes,
                # invisible marks) keeps its offsets unknown, so it is not bare.
                bare = (plain == line and not any(a <= m.start() < b for a, b in _marked_spans(line))
                        and all(_bare_path(v, line, []) for v in variants))
                if variants and not any(same_path_text(shown, o) for o in out) and crosses(variants, bare):
                    out.append(shown)
    return out


def same_path_text(a: str, b: str) -> bool:
    """One path written twice, in any case or Unicode form, one maybe with
    words of prose after it."""
    x, y = _folded([a])[0], _folded([b])[0]
    return x.startswith(y) or y.startswith(x)


def zone_crossings(ws: core.Workspace, note: Path, bases: List[Path], lines: List[str], spoken: str,
                   where: str, local: int = 0) -> List[core.Finding]:
    return [core.Finding(core.ERROR, "links", core.rel(ws, note),
                    "%s names `%s`, a path in another zone; zones never reference each other unless asked"
                    % (where, path), "Thread %s names a path in another zone" % spoken)
            for path in other_zone_paths(ws, note, bases, lines, local)]


def unfound_paths(ws: core.Workspace, project: Path, note: Path, line: str, bases: List[Path],
                  inside: List[Optional[List[str]]], shared: bool,
                  siblings: Optional[List[Optional[Siblings]]] = None) -> List[str]:
    """The `backticked` paths on one line that are not there. Placeholders,
    commands, web addresses, globs, Office parts and anything on another
    machine are not paths, and a line that says its file sits on a shared drive
    is left alone: the check does not read one. Nor is anything under
    System/generated/, which a tool writes only in some states. `inside` caches
    the project's own files, nested repositories included, listed on the first
    path not found. A path not in the project is looked for in the other
    projects of its zone, and never beyond; `siblings` caches where
    (sibling_bases), worked out on the first path not found. The Resume here block and
    the checkpoint beside it are read the same way, which is why this is one
    function and not two."""
    out = []
    for path in ticked_paths(line):
        if core.is_generated(ws, Path(path).expanduser() if path.startswith(("~", "/")) else ws.root / path):
            continue  # the tools' own, there or not as their state says
        if path.startswith(("~", "/")):
            found = Path(path).expanduser().exists()
        else:
            found = any((b / path).exists() for b in bases)
            if not found:
                # Relative to a folder the line names elsewhere: any file in
                # the project whose path ends the same way, code checked out
                # inside it too, since this only asks whether the file exists.
                if inside[0] is None:
                    inside[0] = ["/" + f.relative_to(project).as_posix() for f in core.walk_files(project, nested=True)]
                tail = "/" + path.strip("./").rstrip("/")
                found = any(f.endswith(tail) or (path.endswith("/") and tail + "/" in f) for f in inside[0])
            if not found:
                siblings = siblings if siblings is not None else [None]
                if siblings[0] is None:
                    siblings[0] = sibling_bases(ws, project, note)
                found = sibling_found(ws, siblings[0], path)
        if not found and (shared or SHARE_RE.search(line)):
            continue  # on a shared drive, which the check does not read
        if not found:
            out.append(path)
    return out


def resume_findings(ws: core.Workspace, project: Path, note: Path, block: List[str], spoken: str,
                    files: List[Optional[core.PathIndex]], shared: bool) -> List[core.Finding]:
    """Findings for one Resume here block: still the template's, a link that
    leads nowhere, a file path that is not there."""
    out = []
    unfilled = [m.group(1) for m in (RESUME_PROMPT_RE.match(line) for line in block) if m]
    if unfilled or any(RESUME_DATE_PROMPT in line for line in block):
        out.append(core.Finding(core.WARNING, "resume", core.rel(ws, note),
                           "Resume here is still the template's (%s not filled in); say \"wrap %s\" to fill it"
                           % (", ".join(unfilled).lower() or "its date", spoken.rsplit(", ", 1)[-1]),
                           "Thread %s has no real resume point yet" % spoken))
    bases = path_bases(ws, project, note)
    out += zone_crossings(ws, note, bases, block, spoken, "Resume here", local_base_count(project, note))
    inside: List[Optional[List[str]]] = [None]  # the project's files, listed on the first path not found
    siblings: List[Optional[Siblings]] = [None]  # the zone's other projects, likewise
    for line in block:
        for m in core.WIKILINK_RE.finditer(re.sub(r"`[^`]*`", "", line)):
            target = m.group(1).split("|")[0].split("#")[0].strip().rstrip("\\")
            if not target or target.startswith("<") or "://" in target:
                continue
            if files[0] is None:
                files[0] = core.PathIndex(ws, core.walk_files(ws.root))
            if not core.resolve(ws, note, target, files[0]):
                out.append(core.Finding(core.WARNING, "resume", core.rel(ws, note),
                                   "Resume here links [[%s]], which leads nowhere" % target,
                                   "Thread %s points at a note that is not there" % spoken))
        for path in unfound_paths(ws, project, note, line, bases, inside, shared, siblings):
            out.append(core.Finding(core.WARNING, "resume", core.rel(ws, note),
                               "Resume here names `%s`, which is not there" % path,
                               "Thread %s names a file that is not there" % spoken))
    return out


# ---------------------------------------------------------------------------
# The checkpoint beside a resume point
# ---------------------------------------------------------------------------

# `### Checkpoint` under Resume here: what a session recorded as the work
# happened and has not wrapped yet. The check reads the block and never
# changes it. A hand edit is the user's, and the next wrap folds the block in
# and removes it; everything here is a warning, because unconfirmed work in
# the note is better than unconfirmed work nowhere.
CHECKPOINT_HEAD_RE = re.compile(r"(?mi)^###[ \t]+Checkpoint[ \t]*$")
STATE_OF_PLAY_RE = re.compile(r"(?mi)^##[ \t]+State of play[ \t]*$")
SECTION_RE = re.compile(r"(?m)^##[ \t]+")
# A path into the Meetings wiki, written as a path: `Wikis/Meetings/...` or
# `Meetings/...`. A bare [[link]] that answers to a page there is resolved.
MEETINGS_IN_PATH_RE = re.compile(r"(?i)(?:\bWikis[\\/])?\bMeetings[\\/]")
# A Decided line as the tool writes it: the words quoted, then who said them
# and when. Either half missing and the decision has no source.
DECIDED_RE = re.compile(r'^"(?P<said>[^"]*)"(?P<by>.*)$')
# Where a date sits on the lines that may carry one: last on a To file line,
# first on a Deadline one. Neither reads a comma, so "by hand, no date given"
# is not a date claimed badly.
CHECKPOINT_DATES = {"action": re.compile(r",[ \t]+by[ \t]+([^,]+)$"),
                    "deadline": re.compile(r"^([^,]*),")}


def _now() -> datetime.datetime:
    """Now, with this machine's offset: the one clock the check reads, for how
    long a checkpoint has gone unconfirmed."""
    return datetime.datetime.now().astimezone()


def checkpoint_age(at: str) -> Optional[int]:
    """How many days ago a checkpoint was written, or None where its stamp
    cannot be read."""
    try:
        when = datetime.datetime.fromisoformat(at)
    except (TypeError, ValueError):
        return None
    now = _now()
    if when.tzinfo is None:
        now = now.replace(tzinfo=None)
    return (now - when).days


def checkpoint_findings(ws: core.Workspace, project: Path, note: Path, text: str, spoken: str, status: str,
                        files: List[Optional[core.PathIndex]], shared: bool) -> List[core.Finding]:
    """Findings for the checkpoint beside a resume point: where the block sits,
    whether it can be read at all, whether the resume point moved out from
    under it, whether its items still name what they say, and how long it has
    gone unconfirmed. A parked thread keeps its checkpoint silently; a finished
    one is holding work that is on no list."""
    out: List[core.Finding] = []
    heads = [m.start() for m in CHECKPOINT_HEAD_RE.finditer(text)]
    block = core.read_checkpoint(text)
    if not heads and block is None:
        return out
    name = spoken.rsplit(", ", 1)[-1]
    said_at = core.said_time(block["at"]) if block and block.get("at") else "an unreadable time"

    def warn(message: str, said: str) -> None:
        out.append(core.Finding(core.WARNING, "resume", core.rel(ws, note), message, said))

    if len(heads) > 1 or (block is not None and block["extra"]):
        warn("it has more than one `%s` block, and one thread has one unwrapped checkpoint; keep the newer "
             "and delete the rest, or say \"wrap %s\" to fold them in" % (core.CHECKPOINT_HEADING, name),
             "Thread %s has more than one checkpoint" % spoken)
    resume = core.RESUME_HEAD_RE.search(text)
    if heads and resume is not None and min(heads) < resume.start():
        warn("its `%s` block sits above Resume here; State of play opens with the confirmed resume point, "
             "and the checkpoint goes under it" % core.CHECKPOINT_HEADING,
             "Thread %s has its checkpoint above its resume point" % spoken)
    play = STATE_OF_PLAY_RE.search(text)
    if heads and play is not None:
        after = SECTION_RE.search(text, play.end())
        stop = after.start() if after else len(text)
        if any(not play.end() <= h < stop for h in heads):
            warn("its `%s` block sits outside `## State of play`, where nothing that reads the resume point "
                 "will find it" % core.CHECKPOINT_HEADING,
                 "Thread %s has its checkpoint outside State of play" % spoken)
    if block is None:
        return out

    # Meeting material is reported whether the block can be read or not: a
    # checkpoint carries none, and an invalid block is still in the note.
    for line in block["content"]:
        hit = "a path into the Meetings wiki" if MEETINGS_IN_PATH_RE.search(line) else None
        if hit is None:
            for m in core.WIKILINK_RE.finditer(re.sub(r"`[^`]*`", "", line)):
                target = m.group(1).split("|")[0].split("#")[0].strip().rstrip("\\")
                if not target or target.startswith("<") or "://" in target:
                    continue
                if files[0] is None:
                    files[0] = core.PathIndex(ws, core.walk_files(ws.root))
                wiki = ws.root / "Wikis" / "Meetings"
                if any(wiki == f or wiki in f.parents for f in core.resolve(ws, note, target, files[0])):
                    hit = "[[%s]]" % target
                    break
        if hit is not None:
            warn("its checkpoint names %s; a checkpoint carries no meeting material, and a decision that "
                 "rests on a meeting waits for the wrap, where the wall check runs" % hit,
                 "Thread %s has a checkpoint naming meeting material" % spoken)
    # Like meeting material, whether the block can be read or not (#340).
    out += zone_crossings(ws, note, path_bases(ws, project, note), block["content"], spoken, "its checkpoint",
                          local_base_count(project, note))
    if not block["valid"]:
        warn("the checkpoint %s; read it, do not resume from it, and say \"wrap %s\" to settle it"
             % (block["why"], name), "Thread %s has a checkpoint that cannot be read" % spoken)
        return out

    if block["base"] != core.resume_hash(text):
        warn("the checkpoint from %s was written against an older resume point, so a wrap or a hand edit has "
             "left it behind; read it, do not resume from it, and wrap %s to settle it" % (said_at, name),
             "Thread %s has a checkpoint older than its resume point" % spoken)
    bases = path_bases(ws, project, note)
    inside: List[Optional[List[str]]] = [None]
    siblings: List[Optional[Siblings]] = [None]
    for item in block["items"]:
        if item["kind"] == "made":
            for path in unfound_paths(ws, project, note, item["text"], bases, inside, shared, siblings):
                warn("its checkpoint records making `%s`, which is not there; the item stands as a note that "
                     "the file has gone, and the wrap asks about it" % path,
                     "Thread %s has a checkpoint naming a file that is not there" % spoken)
        if item["kind"] == "decided":
            m = DECIDED_RE.match(item["text"])
            missing = "no words quoted" if m is None else ("nobody named" if not m.group("by").strip() else "")
            if missing:
                warn("its checkpoint's Decided item `%s` has %s, and a decision is recorded in the words it "
                     "was made in, with who made it" % (item["id"], missing),
                     "Thread %s has a checkpoint decision with no source" % spoken)
        pattern = CHECKPOINT_DATES.get(item["kind"])
        found = pattern.search(item["text"]) if pattern else None
        given = found.group(1).strip() if found else ""
        if given and given != "no date given" and not ISO_DATE_RE.match(given):
            warn("its checkpoint's %s item gives `%s` as a date, and a date in a checkpoint is an ISO date "
                 "somebody gave; with none it says \"no date given\""
                 % (core.CHECKPOINT_LABELS[item["kind"]], given[:40]),
                 "Thread %s has a checkpoint date that is not a date" % spoken)
    days = checkpoint_age(block["at"])
    if days is not None and days > core.CHECKPOINT_DAYS:
        warn("its checkpoint from %s has gone %d days unconfirmed; wrap %s to settle it, or drop it: until it "
             "is wrapped its To file actions are on no list" % (said_at, days, name),
             "Thread %s has a checkpoint more than a week old" % spoken)
    if status == "done":
        warn("it is finished and still holds the checkpoint from %s, so whatever that block has not filed is "
             "on no list; read it and file what is left" % said_at,
             "Thread %s is finished with an unwrapped checkpoint" % spoken)
    return out


def stale_resume(ws: core.Workspace, project: Path, notes: List[Path]) -> Optional[core.Finding]:
    """A resume point left behind: files added to the project more than
    STALE_DAYS days after the newest `updated` of its hub and the notes
    holding its resume points. Only files git saw added count, with renames
    followed, since a rename or a sweep of small fixes is not work."""
    dates = []
    for n in notes:
        value = core.parse_frontmatter(n).get("updated")
        if isinstance(value, str) and ISO_DATE_RE.match(value.strip()):
            try:
                dates.append(datetime.date.fromisoformat(value.strip()))
            except ValueError:
                pass
    if not dates or core._repo_top(ws, project) is None:
        return None
    resume = max(dates)
    log = core._git(["log", "--diff-filter=A", "-M", "--name-only", "--format=%ad", "--date=short",
                "--since", resume.isoformat(), "--", "."], project) or ""
    newest = day = None
    for line in log.splitlines():
        if re.match(r"^\d{4}-\d{2}-\d{2}$", line):
            day = datetime.date.fromisoformat(line)
        elif line and day and not NOT_WORK_RE.search(line):
            newest = max(newest or day, day)
    if newest and (newest - resume).days > STALE_DAYS:
        return core.Finding(core.WARNING, "resume", core.rel(ws, project / (project.name + ".md")),
                       "files were added on %s, but the resume point was last updated on %s; wrap the thread "
                       "so it says where things stand" % (newest.isoformat(), resume.isoformat()),
                       "The resume point of %s may be out of date" % project.name)
    return None


def check_resume(ws: core.Workspace) -> List[core.Finding]:
    """A resume point is the signpost a cold resume follows first. Every link
    and file path in a live thread's Resume here block must still lead
    somewhere: a deliverable renamed or moved shows here the day it happens,
    not when someone opens the thread months later. Placeholders, commands,
    web addresses and anything on another machine are not paths. A hub that
    keeps the resume point of a project that is one thread is read the same
    way, and a resume point that work has left behind is reported.

    The checkpoint beside the block is read too, on every thread and not only
    a live one: a finished thread still holding one has unfiled work nobody
    can see (checkpoint_findings)."""
    out = []
    files: List[Optional[core.PathIndex]] = [None]  # every file in the workspace, indexed on the first link
    for project, pfm in ws.projects:
        hub = project / (project.name + ".md")
        if not hub.is_file():
            continue
        shared = bool(str(pfm.get("share") or "").strip())
        state = str(pfm.get("status") or "").strip().lower()
        live = live_status(pfm)
        holding = [hub]
        hub_text = core.read_text(hub) or ""
        block = resume_block(hub_text)
        if live and block:
            out += resume_findings(ws, project, hub, block, project.name, files, shared)
        out += checkpoint_findings(ws, project, hub, hub_text, project.name, state, files, shared)
        for thread in core.visible_dirs(project / "Threads"):
            note = thread / (thread.name + ".md")
            text = core.read_text(note) if note.is_file() else None
            if not text:
                continue
            spoken = "%s, %s" % (project.name, thread.name)
            own = str(core.parse_frontmatter(note).get("status") or "").strip().lower()
            # A parked project holds every thread in it parked, whatever its
            # own note says, and a finished one holds them finished.
            out += checkpoint_findings(ws, project, note, text, spoken, own if live else state, files, shared)
            block = resume_block(text)
            if block:
                holding.append(note)
            if not live or own in ("done", "parked"):
                continue  # finished, or set aside: nobody resumes it until it is woken
            out += resume_findings(ws, project, note, block, spoken, files, shared)
        if live:
            stale = stale_resume(ws, project, holding)
            if stale:
                out.append(stale)
    return out


# What sits in a Deliverables/ folder without being a deliverable: build
# intermediates, a readme or ledger about the folder, scripts, hidden and
# lock files. They keep the names they have.
NOT_DELIVERABLE_RE = re.compile(r"^(?:build|render.*|specs|archive|published\.md|readme\.md)$|^[.~]|\.(?:py|sh)$", re.I)
BUILD_CONTAINER_RE = re.compile(r"^(?:render.*|build.*\.(?:py|sh)|deploy\.sh)$", re.I)


def deliverable_folders(project: Path) -> List[Path]:
    """A project's Deliverables/ and each thread's own, as a thread-first
    project keeps them, and the archive/ in each: a deliverable keeps its
    date when it is archived."""
    out = [project / "Deliverables"]
    out += [t / "Deliverables" for t in core.visible_dirs(project / "Threads")]
    out += [f / a for f in list(out) if f.is_dir() for a in os.listdir(f) if a.lower() == "archive"]
    return [f for f in out if f.is_dir()]


def undated(folder: Path, depth: int = 0) -> List[Path]:
    """Entries of a Deliverables/ folder that should carry their date and do
    not. A folder of build output is an intermediate by what it holds; an
    undated folder holding dated entries groups deliverables, and its entries
    are read instead; any other folder is a deliverable in itself."""
    out = []
    for path in sorted(folder.iterdir()):
        if NOT_DELIVERABLE_RE.search(path.name):
            continue
        m = DELIVERABLE_RE.match(path.name)
        if m and 1 <= int(m.group(2)) <= 12 and 1 <= int(m.group(3)) <= 31:
            continue
        if path.is_dir():
            inside = [p.name for p in path.iterdir()]
            if any(BUILD_CONTAINER_RE.match(x) for x in inside):
                continue
            if depth == 0 and any(DELIVERABLE_RE.match(x) for x in inside):
                out += undated(path, 1)
                continue
        out.append(path)
    return out


def check_deliverables(ws: core.Workspace) -> List[core.Finding]:
    out = []
    for project, _ in ws.projects:
        for folder in deliverable_folders(project):
            for path in undated(folder):
                out.append(core.Finding(core.WARNING, "deliverables", core.rel(ws, path),
                                   "name does not start with its creation date, `YYMMDD - <name>`",
                                   "A deliverable in %s lacks its date" % project.name))
        # What left the workspace: a row drift.py cannot read is a file nobody watches.
        # A history row (`withdrawn`, `replaced` or `sent` before its date) reads, and is not watched on purpose.
        found = [f / "published.md" for f in [project / "Deliverables"] + [t / "Deliverables" for t in core.visible_dirs(project / "Threads")]
                 if (f / "published.md").is_file()]
        if found:
            from drift import ledger_rows
        for ledger in found:
            for line in ledger_rows(ledger)[1]:
                out.append(core.Finding(core.WARNING, "deliverables", core.rel(ws, ledger),
                                   "a row does not read as `| YYYY-MM-DD | `file` | `destination` | recipients | "
                                   "share or here |`, so its file is not watched for drift: %s" % line[:80],
                                   "A row of what %s published does not read" % project.name))
    return out


# ---------------------------------------------------------------------------
# Anonymous projects
# ---------------------------------------------------------------------------

OFFICE_SUFFIXES = {".docx", ".xlsx", ".pptx"}


def office_text(path: Path) -> str:
    """The XML text inside an Office file, which is a zip of XML parts; an
    unreadable one gives nothing."""
    import zipfile
    try:
        with zipfile.ZipFile(str(path)) as z:
            return "\n".join(z.read(n).decode("utf-8", errors="replace") for n in z.namelist()
                             if n.endswith(".xml") and not n.startswith("docProps/")  # who saved it, not what it says
                             and z.getinfo(n).file_size <= core.MAX_SCAN_BYTES)
    except Exception:     # a damaged file: zlib, EOF and zip errors alike
        return ""


def _anonymous_forms(ws: core.Workspace, tags: set) -> List[str]:
    """The names of the parties in `tags` that an anonymous project keeps out of its deliverables, as word runs: a
    party's name, a person of it by full name, an alias that means either, and its domains as they are written. A
    tag is not looked for: it can be an everyday word. Used by this check alone; no wall reads a name."""
    forms: List[str] = []
    names = set()
    for tag in tags:
        row = ws.context["parties"].get(tag) or {}
        names.add(" ".join(core.words(row.get("party") or "")))
        forms += [d.lower() for d in row.get("domains", [])]
    for person in ws.context["people"]:
        if person["party"] in tags and len(core.words(person["name"])) > 1:
            names.add(" ".join(core.words(person["name"])))
    for heard, means in ws.context["aliases"].items():
        if " ".join(core.words(means)) in names:
            names.add(" ".join(core.words(heard)))
    return sorted(n for n in names if n) + forms


def _names_any(text: str, forms: List[str]) -> bool:
    """Does `text` hold any of `forms`: a word run on word boundaries, or a domain as written?"""
    padded = " " + " ".join(core.words(text)) + " "
    lower = text.lower()
    return any((" %s " % f in padded) if " " in f or "." not in f else f in lower for f in forms)


def check_anonymous(ws: core.Workspace) -> List[core.Finding]:
    """A project marked `anonymous` in its hub makes things that name nobody,
    such as templates built from real cases: nothing in its deliverables names
    another party of its zone, or one of their people, aliases or domains.
    `anonymous` may also list further names to keep out. What it received, in
    Sources/, may name anyone. Party tags are not looked for, since a tag can
    be an everyday word."""
    out = []
    for project, fm in ws.projects:
        value = fm.get("anonymous")
        extra = [str(v) for v in value] if isinstance(value, list) else []
        if not (value is True or extra or str(value).strip().lower() == "true"):
            continue
        own = {core.strip_tag(t) for t in core.as_list(fm.get("party"))}
        zone = project.parent.name
        others = {t for t, e in ws.context["parties"].items()
                  if t not in own and e.get("zone", "").strip() in ("", zone)}
        forms = _anonymous_forms(ws, others) + [" ".join(core.words(n)) for n in extra if core.words(n)]
        if not forms:
            continue
        for folder in deliverable_folders(project):
            for path in core.walk_files(folder):
                if path.name.startswith((".", "~")):
                    continue
                suffix = path.suffix.lower()
                text = path.stem
                if suffix in core.TEXT_SUFFIXES:
                    text += "\n" + (core.read_text(path) or "")
                elif suffix in OFFICE_SUFFIXES:
                    text += "\n" + re.sub(r"<[^>]+>", " ", office_text(path))
                if _names_any(text, forms):
                    out.append(core.Finding(core.WARNING, "anonymous", core.rel(ws, path),
                                       "names another party of its zone, one of their people, or a name the hub keeps out; "
                                       "%s is anonymous, so what it makes names nobody" % project.name,
                                       "A deliverable of %s names someone" % project.name))
    return out


# ---------------------------------------------------------------------------
# To-do lists
# ---------------------------------------------------------------------------

TODO_LABEL_RE = re.compile(r"^- \[ \] \[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|[^\]]*)?\]\]:")
# Obsidian Tasks reads its fields from the end of a line only: a date with
# any text after it stays part of the description, unread.
TASKS_FIELD_RE = re.compile(r"(?:\s*(?:[🔺⏫🔼🔽⏬]\uFE0F?|(?:📅|📆|🗓|⏳|⌛|🛫|➕|✅|❌)\uFE0F? *\d{4}-\d{2}-\d{2}|#(?!\d+(?![\w/-]))[^\s#]+))$")
TASKS_DATE_RE = re.compile(r"(?:📅|📆|🗓|⏳|⌛|🛫|➕)\uFE0F? *\d{4}-\d{2}-\d{2}")
# Every task line of a list, ticked or not, and the `<angle bracket>` placeholder
# that marks the example line a new zone's Todo.md opens with to show the shape.
# The example is a task like any other, so it goes when a real action arrives.
TODO_TASK_RE = re.compile(r"^- \[[ xX]\] ")
TODO_EXAMPLE_RE = re.compile(r"<[^<>\n]+>")
INBOX_GROWTH = 20  # open actions added to a list's Inbox in a week, past which triage is not keeping up
TODO_LONG = 200  # characters of a line as Obsidian shows it, past which it is a log entry rather than an action
# A Tasks field wherever it stands on a line, a source the sweep folded onto
# it, and a link as Obsidian shows it: its alias, or its target.
TODO_FIELD_ANY_RE = re.compile(r"\s*(?:[🔺⏫🔼🔽⏬]\uFE0F?|(?:📅|📆|🗓|⏳|⌛|🛫|➕|✅|❌)\uFE0F? *\d{4}-\d{2}-\d{2})")
TODO_WIKILINK_RE = re.compile(r"\[\[(?:[^\]|]*\|)?([^\]]+)\]\]")
TODO_MDLINK_RE = re.compile(r"\[([^\]]*)\]\([^)]*\)")
# Distil (#591): open lines a thread should hold at most (`todo-thread-cap`, `0` for none), and the clause a
# Waiting on line carries to name the line of the user's it blocks.
TODO_THREAD_CAP = 5
TODO_BLOCKS_RE = re.compile(r"\s+—\s+blocks:\s*(.+?)\s*(?:·|#waiting|[⏳📅]|$)")


def tasks_description(line: str) -> str:
    """A task line without the fields and tags at its end."""
    d = line.rstrip()
    m = TASKS_FIELD_RE.search(d)
    while m:
        d = d[:m.start()].rstrip()
        m = TASKS_FIELD_RE.search(d)
    return d


def inbox_count(text: str) -> int:
    n, sec = 0, None
    for line in text.splitlines():
        if line.startswith("## "):
            sec = line[3:].strip().lower()
        elif sec == "inbox" and line.startswith("- [ ] "):
            n += 1
    return n


def todo_action(line: str) -> str:
    """A task line as the action it names: no box, no dates or priority
    wherever they stand, no tags at its end, no source the sweep folded onto
    it, spaces collapsed and case folded. A line ticked as it was written
    gives what it gave while it was open."""
    text = TODO_FIELD_ANY_RE.sub("", line.rstrip()[6:])
    text = core.TODO_ALSO_RE.sub("", tasks_description(text))
    return " ".join(text.split()).casefold()


def todo_shown(line: str) -> str:
    """A task line as Obsidian shows it: no box, no fields or tags at its end,
    no folded sources, each link as its text."""
    text = core.TODO_ALSO_RE.sub("", tasks_description(line)[6:])
    text = TODO_MDLINK_RE.sub(r"\1", TODO_WIKILINK_RE.sub(r"\1", text))
    return " ".join(text.split())


def todo_opened(zone: Path) -> Optional[set]:
    """Every action the zone's history holds as an open line of its Todo.md,
    as `todo_action` gives it, read in one git process for the whole history:
    every line a commit added, and nothing else. None when there is no history
    of the list to read: no repository, no commit, or a list never committed."""
    data = core._git_bytes(["-c", "log.showRoot=true", "log", "-p", "-U0", "--no-color", "--no-ext-diff", "--no-renames",
                       "--format=", "--", "Todo.md"], zone)
    if not data:
        return None
    return {todo_action(l[1:]) for l in data.decode("utf-8", "replace").splitlines() if l.startswith("+- [ ] ")}


def system_threads(ws: core.Workspace) -> set:
    """The hub and thread note names, lower-cased, of every project kept in
    System/. Such a project has no Todo.md of its own: its actions live in a
    zone's, opening with its thread's link."""
    out = set()
    for project, _ in ws.projects:
        if in_system(ws, project):
            out.add(project.name.lower())
            out.update(t.name.lower() for t in core.visible_dirs(project / "Threads") if (t / (t.name + ".md")).is_file())
    return out


def todo_thread_cap(ws: core.Workspace, zone: Path) -> int:
    """The open lines one thread should hold in this zone: `todo-thread-cap`, a number or one per zone;
    TODO_THREAD_CAP otherwise, 0 for none."""
    value = ws.settings.get("todo-thread-cap")
    if isinstance(value, dict):
        value = value.get(zone.name)
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else TODO_THREAD_CAP


def todo_owners(ws: core.Workspace, zone: Path):
    """Whose line each link of the zone's list names: work.py's `Owners`, the one answer every reader uses (#1082). None where work.py is
    missing or older, and then nothing is said of it."""
    try:
        import garrick_lib
        return garrick_lib.work.Owners(ws.root, zone)
    except Exception:
        return None


def todo_link_findings(ws: core.Workspace, zone: Path, text: str, r: str, owners) -> List[core.Finding]:
    """A line whose link fits two notes belongs to neither, and stands under no thread: the link to write instead (#1082)."""
    if owners is None:
        return []
    fits: Dict[str, List[Path]] = {}
    for line in text.splitlines():
        m = TODO_LABEL_RE.match(line)
        if m and not m.group(1).strip().startswith("<") and m.group(1).strip() not in fits:
            fits[m.group(1).strip()] = owners.fits(m.group(1))
    two = {link: notes for link, notes in fits.items() if len(notes) > 1}
    if not two:
        return []
    return [core.Finding(core.WARNING, "todo", r,
                    "open actions name %s, and Garrick cannot tell which it is, so they stand under no thread; write the link in full" % "; ".join(
                        "[[%s]], which fits %d notes (%s)" % (link, len(notes), ", ".join("[[%s]]" % owners.link_for(n) for n in notes))
                        for link, notes in sorted(two.items())),
                    "Some open actions in %s name two threads at once" % zone.name)]


def todo_next_findings(ws: core.Workspace, zone: Path, text: str, r: str, owners) -> List[core.Finding]:
    """The mark of a thread's next step, `#next`, where it cannot count (#1082): on two open lines of one thread, on a line that is waited
    on, on a line whose thread cannot be told. Garrick writes none of the three; a hand edit can."""
    try:
        import next_step as steps
    except Exception:
        return []
    if owners is None:
        return []
    lines = text.split("\n")
    marked = [i for i, l in enumerate(lines) if steps.is_open(l) and steps.tagged(l)]
    waits = [i for i in marked if steps.waiting(lines, i)]
    by_note: Dict[Path, int] = {}
    lost = system = 0
    for i in marked:
        if i in waits:
            continue
        note = owners.of_line(lines[i])
        if note is not None and zone not in note.parents:
            system += 1
        elif note is None:
            lost += 1
        else:
            by_note[note] = by_note.get(note, 0) + 1
    out = []
    two = sorted(owners.link_for(n) for n, count in by_note.items() if count > 1)
    if two:
        out.append(core.Finding(core.WARNING, "todo", r,
                           "%s ha%s more than one open action marked #next, so no next step is shown; leave the mark on one"
                           % (", ".join("[[%s]]" % n for n in two), "s" if len(two) == 1 else "ve"),
                           "A thread in the %s list has two next steps" % zone.name))
    if waits:
        out.append(core.Finding(core.WARNING, "todo", r,
                           "%d action%s waited on and marked #next; what somebody else does is never your next step, so take the mark off"
                           % (len(waits), " is" if len(waits) == 1 else "s are"),
                           "An action you wait on in %s is marked as your next step" % zone.name))
    if system:
        out.append(core.Finding(core.WARNING, "todo", r,
                           "%d action%s marked #next for work kept in System/, whose next step stays in its own note; take the mark off"
                           % (system, " is" if system == 1 else "s are"),
                           "A next step in the %s list is for work kept in System" % zone.name))
    if lost:
        out.append(core.Finding(core.WARNING, "todo", r,
                           "%d action%s marked #next and Garrick cannot tell the thread; open the line with its thread's link, in full where two "
                           "threads share the name" % (lost, " is" if lost == 1 else "s are"),
                           "A next step in the %s list belongs to no thread" % zone.name))
    return out


def next_review_findings(ws: core.Workspace, zone: Path) -> List[core.Finding]:
    """The next steps written before a next step could be a line of the list, which no list shows (#1082): said until the user goes
    through them or says no. `todo.py review` decides which rows count, and keeps the answer."""
    try:
        import importlib.util
        src = ws.root / "System" / "skills" / "todo" / "todo.py"
        spec = importlib.util.spec_from_file_location("garrick_check_todo", str(src))
        todo = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(todo)
        if todo.review_result(ws.root, zone.name):
            return []
        n = len(todo.review_rows(ws.root, zone))
    except (Exception, SystemExit):                 # a todo skill older than this check has no review
        return []
    if not n:
        return []
    return [core.Finding(core.WARNING, "todo", core.rel(ws, zone / "Todo.md"),
                    "%d thread%s a next action that no to-do list shows; say \"review my next steps in %s\" to choose which are to-dos, or that you "
                    "do not want to, and this is not said again" % (n, " has" if n == 1 else "s have", zone.name),
                    "Some next steps in %s are on no to-do list" % zone.name)]


def todo_thread_findings(ws: core.Workspace, zone: Path, text: str, r: str, owners=None) -> List[core.Finding]:
    """Two warnings on a zone's open lines, by thread: a thread over its soft cap, and a Waiting on line that
    names no open line of the user's in the same thread. Warnings only: nothing is dropped or moved. Whose a line is comes from
    `owners`; a line that fits two threads counts for neither."""
    mine: Dict[str, List[str]] = {}
    theirs: Dict[str, List[str]] = {}
    section = ""
    for line in text.splitlines():
        if line.startswith("## "):
            section = line[3:].strip().lower()
            continue
        m = TODO_LABEL_RE.match(line)
        if not m or m.group(1).strip().startswith("<") or TODO_EXAMPLE_RE.search(line):
            continue
        name = m.group(1).strip().rsplit("/", 1)[-1]
        if owners is not None:
            if len(owners.fits(m.group(1))) > 1:
                continue
            note = owners.find(m.group(1))
            name = owners.link_for(note) if note else name
        waiting = "#waiting" in line or section == "waiting on"
        (theirs if waiting else mine).setdefault(name, []).append(line)
    out = []
    cap = todo_thread_cap(ws, zone)
    over = {n: len(mine.get(n, [])) + len(theirs.get(n, [])) for n in set(mine) | set(theirs)}
    over = {n: c for n, c in over.items() if cap and c > cap}
    if over:
        out.append(core.Finding(core.WARNING, "todo", r,
                           "%s hold%s more than %d open lines (%s); a thread owes a few commitments, so merge the "
                           "steps of one deliverable into one line" % (
                               ", ".join("[[%s]]" % n for n in sorted(over)), "s" if len(over) == 1 else "", cap,
                               ", ".join("%d" % over[n] for n in sorted(over))),
                           "A thread in the %s list holds more open lines than its cap" % zone.name))
    loose = []
    for name, lines in sorted(theirs.items()):
        own = [todo_action(l).casefold() for l in mine.get(name, [])]
        for line in lines:
            named = TODO_BLOCKS_RE.search(line)
            if not own or (named and not any(named.group(1).casefold() in o for o in own)):
                loose.append(name)
                break
    if loose:
        out.append(core.Finding(core.WARNING, "todo", r,
                           "a Waiting on line in %s names no open line of yours in its thread; it waits only when "
                           "it blocks one of your lines, and the clause ` — blocks: <that line's words>` says which"
                           % ", ".join("[[%s]]" % n for n in loose),
                           "Waiting on lines in the %s list block nothing of yours" % zone.name))
    return out


def check_todo(ws: core.Workspace) -> List[core.Finding]:
    """Each zone's Todo.md: an open action that opens with a thread's link
    leads to a live note, in the zone or a project in System/; its dates come
    last, where Obsidian Tasks reads them; the example action a new list is
    started with is gone once a real one has arrived; the Inbox does not grow
    by more than INBOX_GROWTH in a week. In a zone the check settings name
    under `todo-labels`, every open action opens with its thread's link.
    The list holds actions, not records: a ticked line was once open in the
    zone's history, and no line runs past TODO_LONG characters."""
    out = []
    strict = set(setting_zones(ws, "todo-labels"))
    system = system_threads(ws)
    for zone in ws.zones:
        todo = zone / "Todo.md"
        text = core.read_text(todo) if todo.is_file() else None
        if text is None:
            continue
        r = core.rel(ws, todo)
        open_lines = [l for l in text.splitlines() if l.startswith("- [ ] ")]
        stems = {p.stem.lower() for p, _ in core.zone_notes(ws, zone)} | system
        broken, unlabelled = set(), 0
        for line in open_lines:
            m = TODO_LABEL_RE.match(line)
            if not m:
                unlabelled += 1
            elif m.group(1).strip().startswith("<"):
                continue  # the template's example line, still to be replaced
            elif m.group(1).strip().rsplit("/", 1)[-1].lower() not in stems:
                broken.add(m.group(1).strip())
        if broken:
            out.append(core.Finding(core.WARNING, "todo", r,
                               "open actions name %s, which lead to no live note; the thread was renamed or archived"
                               % ", ".join("[[%s]]" % b for b in sorted(broken)),
                               "Open actions in %s name a thread that is not there" % zone.name))
        if zone in strict and unlabelled:
            out.append(core.Finding(core.WARNING, "todo", r,
                               ("1 open action does not open with its thread's link, `[[Thread]]: `" if unlabelled == 1 else
                                "%d open actions do not open with their thread's link, `[[Thread]]: `" % unlabelled),
                               "Open actions in %s do not name their thread" % zone.name))
        tasks = [l for l in text.splitlines() if TODO_TASK_RE.match(l)]
        examples = [l for l in tasks if TODO_EXAMPLE_RE.search(l)]
        real = len(tasks) - len(examples)
        if examples and real:
            out.append(core.Finding(core.WARNING, "todo", r,
                               "the example action the list was started with is still here, under %d real one%s; "
                               "it is a task like any other, so anything that counts open actions counts it and "
                               "anything that reads the nearest deadline trips over its `<YYYY-MM-DD>`: take it out"
                               % (real, "" if real == 1 else "s"),
                               "The %s list still holds the example action it was started with" % zone.name))
        unread = sum(1 for l in open_lines if TASKS_DATE_RE.search(tasks_description(l)))
        if unread:
            out.append(core.Finding(core.WARNING, "todo", r,
                               "%d open action%s a date with text after it, which Obsidian Tasks does not read; "
                               "put the dates last" % (unread, " has" if unread == 1 else "s have"),
                               "Some actions in %s have a date that is not read" % zone.name))
        long = sum(1 for l in tasks if not TODO_EXAMPLE_RE.search(l) and len(todo_shown(l)) > TODO_LONG)
        if long:
            out.append(core.Finding(core.WARNING, "todo", r,
                               "%d line%s longer than %d characters; a line names one action, and what came of "
                               "it goes in the thread note's dated entry" % (long, " is" if long == 1 else "s are", TODO_LONG),
                               "Some lines in the %s list read as log entries" % zone.name))
        ticked = [l for l in tasks if l[3] in "xX" and not TODO_EXAMPLE_RE.search(l)]
        opened = todo_opened(zone) if ticked and (zone / ".git").exists() else None
        if opened is not None:
            records = [l for l in ticked if todo_action(l) not in opened]
            if records:
                threads = sorted({m.group(1).strip() for m in (re.match(r"^- \[[xX]\] \[\[([^\]|#]+)", l)
                                                                  for l in records) if m})
                out.append(core.Finding(core.WARNING, "todo", r,
                                   "%d ticked line%s never open in the zone's history%s: a record of work already "
                                   "done, or an outcome written onto the tick. Both belong in the thread note's dated "
                                   "entry; take the line out, or put it back as it was written with only its tick and "
                                   "its ✅ date" % (len(records), " was" if len(records) == 1 else "s were",
                                                    " (%s)" % ", ".join("[[%s]]" % t for t in threads) if threads else ""),
                                   "The %s list holds records of work done, not actions" % zone.name))
        owners = todo_owners(ws, zone)
        out.extend(todo_link_findings(ws, zone, text, r, owners))
        out.extend(todo_next_findings(ws, zone, text, r, owners))
        out.extend(next_review_findings(ws, zone))
        out.extend(todo_thread_findings(ws, zone, text, r, owners))
        if (zone / ".git").exists():
            then = core._git(["log", "-1", "--before=7.days", "--format=%H", "--", "Todo.md"], zone)
            old = core._git(["show", "%s:Todo.md" % then.strip()], zone) if then and then.strip() else None
            if old is not None:
                grew = inbox_count(text) - inbox_count(old)
                if grew > INBOX_GROWTH:
                    out.append(core.Finding(core.WARNING, "todo", r,
                                       "the Inbox grew by %d open actions in a week; triage is not keeping up" % grew,
                                       "The %s to-do Inbox is growing faster than it is sorted" % zone.name))
    return out


# ---------------------------------------------------------------------------
# Links
# ---------------------------------------------------------------------------

CLOUD_PATH_RE = re.compile(r"Library/CloudStorage/")
TICKED_NOTE_RE = re.compile(r"(?<!`)`([^`\n*~/][^`\n*]*?\.md)`(?!`)")


QUESTION_STATUSES = ("open", "answered", "later")
# A wiki question (#224) can also be closed, with nothing to work in, or done,
# once the pages its answer changes are worked in. The home reads neither.
WIKI_QUESTION_STATUSES = QUESTION_STATUSES + ("closed", "done")


def question_findings(ws: core.Workspace, f: Path, reader: str, say: str,
                      statuses: Tuple[str, ...] = QUESTION_STATUSES, wiki: Optional[Path] = None) -> List[core.Finding]:
    """What a question file needs before `reader` can ask it: `type:
    question`, a status it reads (open, answered or later; in a wiki also
    closed or done), a `later:` date
    when it is put off, an `answer:` once answered, and a bold line that is the
    question. A file without them is left out, so the question is never seen."""
    out = []
    r = core.rel(ws, f)
    fm = core.parse_frontmatter(f)
    if fm.get("type") != "question":
        out.append(core.Finding(core.WARNING, "questions", r, "frontmatter `type` is %r, should be question" % fm.get("type"), say))
    status = str(fm.get("status") or "").strip().lower()
    if status not in statuses:
        out.append(core.Finding(core.WARNING, "questions", r, "`status` is %r; %s reads %s" % (
            fm.get("status"), reader, ", ".join(statuses)), say))
    if status == "later" and not re.match(r"^\d{4}-\d\d-\d\d$", str(fm.get("later") or "")):
        out.append(core.Finding(core.WARNING, "questions", r, "put off with no `later:` date, so it never comes back", say))
    if status == "answered" and not str(fm.get("answer") or "").strip():
        out.append(core.Finding(core.WARNING, "questions", r, "answered, with no `answer:`", say))
    if wiki is not None and status in ("answered", "done") and str(fm.get("answer") or "").strip():
        record = raw_answer_there(wiki, fm.get("answer"))
        if record is None:
            out.append(core.Finding(core.WARNING, "questions", r, "%s, but its `answer:` points at no raw answer in raw/answers/, "
                               "so the page it changes has nothing to cite" % status, say))
        elif not own_answer(record, f, fm):
            out.append(core.Finding(core.WARNING, "questions", r, "%s, but its `answer:` is not a record of this question, "
                               "with its zone and parties, so the page it changes may not cite it" % status, say))
    try:
        body = f.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return out
    if not re.search(r"(?m)^\s*\*\*.+\*\*\s*$", body):
        out.append(core.Finding(core.WARNING, "questions", r, "no bold line to ask, so %s leaves it out" % reader, say))
    return out


def raw_answer_there(wiki: Path, value) -> Optional[Path]:
    """The file a wiki question's `answer:` links in the wiki's raw/answers/
    (#224), written with or without its extension; None when there is none."""
    m = re.fullmatch(r"\[\[([^\]|#]+)(?:[#|][^\]]*)?\]\]", str(value).strip())
    if not m:
        return None
    target = m.group(1).strip()
    folder = wiki.joinpath(*core.WIKI_ANSWERS).resolve()
    for name in (target, target + ".md"):
        p = (wiki / name).resolve()
        if p.is_file() and folder in p.parents:
            return p
    return None


def own_answer(record: Path, question: Path, qfm: dict) -> bool:
    """Whether a raw answer is this question's own: it carries the question's
    zone and parties, and its `question:` link lands on the question's file."""
    rfm = core.parse_frontmatter(record)
    if core.frontmatter_form_problem(core.read_text(record) or "") or rfm.get("type") != "answer":
        return False
    if str(rfm.get("zone") or "").strip() != str(qfm.get("zone") or "").strip():
        return False
    if sorted(core.strip_tag(t) for t in core.as_list(rfm.get("parties"))) != sorted(core.strip_tag(t) for t in core.as_list(qfm.get("parties"))):
        return False
    wiki = question.parent
    while wiki.name != core.WIKI_QUESTIONS and wiki != wiki.parent:
        wiki = wiki.parent
    wiki = wiki.parent
    m = re.fullmatch(r"\[\[([^\]|#]+)(?:[#|][^\]]*)?\]\]", str(rfm.get("question") or "").strip())
    if not m:
        return False
    return any((wiki / n).resolve() == question.resolve() for n in (m.group(1).strip(), m.group(1).strip() + ".md"))


def check_questions(ws: core.Workspace) -> List[core.Finding]:
    """A Needs you question (#175) is a file in the folder of the work it
    blocks, `Needs you/<YYMMDD> - <slug>.md`, which the status page's
    Waiting on you now card lists and answers. A wiki question (#224) is the same file in the
    wiki's own `questions/`, for what an ingest or a lint found that only the
    user can settle, and belongs to no thread. Both are held to what
    question_findings() asks. A Meetings question also carries the `zone`
    and `parties` the walls read, as a meeting page does: without both it is
    unfinished, and nothing in it may be used. A Knowledge question carries
    neither, which check_knowledge() holds it to with every Knowledge file."""
    out = []
    for project, _ in ws.projects:
        for box in [project / "Needs you"] + [t / "Needs you" for t in core.visible_dirs(project / "Threads")]:
            if not box.is_dir():
                continue
            for f in sorted(box.glob("*.md")):
                if f.name.startswith((".", "_")):
                    continue
                out += question_findings(ws, f, "Garrick", "A Needs you question Garrick cannot read")
    for wiki in core.visible_dirs(ws.root / "Wikis"):
        for f in core.wiki_questions(wiki):
            out += question_findings(ws, f, "Garrick", "A %s question Garrick cannot read" % wiki.name,
                                     WIKI_QUESTION_STATUSES, wiki)
            if f in ws.meeting_questions:
                out += zone_findings(ws, "questions", core.rel(ws, f), ws.meeting_raw.get(f, ws.meetings[f]), "Meetings question",
                                      "ask it once for each side")
                if party_keys_problem(core.read_text(f) or ""):
                    out.append(core.Finding(core.WARNING, "questions", core.rel(ws, f), "carries both `party` and `parties`, or spells one in "
                                       "capitals, which a reader could take two ways; the walls read `parties:` alone, so it "
                                       "is placed nowhere", "A Meetings question names its parties two ways"))
        for f in core.wiki_answers(wiki):
            if f in ws.meeting_answers:
                out += zone_findings(ws, "questions", core.rel(ws, f), ws.meeting_raw.get(f, ws.meetings[f]), "Meetings answer",
                                      "file it once for each side")
    return out


# A decision's status moves only on the user's say-so (#224, point 5). The user's
# own save through the panel files their words as a raw answer the same day; a
# hand edit of `status:` with no such record that day is the assistant's guess,
# or a slip, and is warned about. A change older than this is no longer asked about.
DECISION_STATUS_DAYS = 30


def decision_sections(text: str) -> set:
    """The `## ` headings of a decision page, outside fences."""
    names, fence = set(), None
    for line in core.body_of(text).splitlines():
        m = re.match(r"^\s*(`{3,}|~{3,})", line)
        if m:
            mark = m.group(1)
            if fence is None:
                fence = mark
            elif mark[0] == fence[0] and len(mark) >= len(fence):
                fence = None
            continue
        if fence is None:
            h = re.match(r"^##\s+(.+?)\s*#*\s*$", line)
            if h:
                names.add(h.group(1).strip())
    return names


def link_target(value) -> str:
    """The target of a `[[link]]` or a bare path, without brackets or `.md`, for comparing."""
    v = str(value or "").strip()
    m = re.fullmatch(r"\[\[([^\]|#]+)(?:[#|][^\]]*)?\]\]", v)
    v = (m.group(1) if m else v).strip()
    return v[:-3] if v.endswith(".md") else v


def day_record(wiki: Path, day: str, fm: dict) -> bool:
    """Whether the wiki holds a raw answer dated `day` (YYYY-MM-DD) that is the
    one for this decision's own question: it names the same question as the
    decision's `question:`, and carries the decision's zone and parties. Any
    other record that day does not count."""
    want = link_target(fm.get("question"))
    if not want:
        return False
    parties = sorted(core.strip_tag(t) for t in core.as_list(fm.get("parties")))
    short = day[2:4] + day[5:7] + day[8:10]
    for f in core.wiki_answers(wiki):
        rfm = core.parse_frontmatter(f)
        if rfm.get("type") != "answer" or core.frontmatter_form_problem(core.read_text(f) or ""):
            continue
        if str(rfm.get("answered") or "").strip() != day and not f.name.startswith(short + " - "):
            continue
        # only the raw record `question-decide` files carries the marker: an answer filed by `question-answer`
        # is not the act that settles a decision
        if str(rfm.get("outcome") or "").strip() != "decision":
            continue
        if link_target(rfm.get("question")) == want and str(rfm.get("zone") or "").strip() == str(fm.get("zone") or "").strip() \
                and sorted(core.strip_tag(t) for t in core.as_list(rfm.get("parties"))) == parties:
            return True
    return False


def decision_events(ws: core.Workspace, wiki: Path) -> List[dict]:
    """What git, and the disk against git's last commit, show of the decision
    pages of one wiki (renames followed): {"path", "day", "kind": "new" |
    "status", "what", "fm"}. A page new to the history, or moved into the
    folder, is "new" (its day is its own `decided:`); a page whose `status:`
    changed, in place or with a rename in the same commit, is "status"
    (its day is the commit's, or today's for an uncommitted change). Changes
    older than DECISION_STATUS_DAYS are no longer asked about."""
    top = core._git(["rev-parse", "--show-toplevel"], wiki)
    if not top:
        return []
    top_path = Path(top.strip()).resolve()
    try:
        spec = (wiki.resolve() / Path(*core.WIKI_DECISIONS)).relative_to(top_path).as_posix()
    except ValueError:
        return []
    today = datetime.date.today()
    out: List[dict] = []

    def fm_of(text: Optional[str]) -> dict:
        return core.parse_frontmatter_text(text) if text is not None else {}

    def state(text: Optional[str]) -> str:
        return str(fm_of(text).get("status") or "").strip().lower()

    def add(path: str, day: str, old: Optional[str], new: Optional[str], moved_in: bool = False) -> None:
        if not path.endswith(".md") or new is None:
            return
        if old is None or moved_in:
            out.append({"path": path, "day": str(fm_of(new).get("decided") or "").strip()[:10], "kind": "new",
                        "what": state(new) or "none", "fm": fm_of(new)})
        elif state(old) != state(new):
            out.append({"path": path, "day": day, "kind": "status", "fm": fm_of(new),
                        "what": "%s to %s" % (state(old) or "none", state(new) or "none")})
    # -m --first-parent: a merge commit is read against its first parent too, since a plain log shows no diff for
    # a merge and a status set in one would pass unseen.
    log = core._git(["log", "-m", "--first-parent", "--format=%x01%H %cs", "-M", "--name-status", "-z", "--", spec], top_path) or ""
    for commit, st, path, before in name_status(log):
        sha, _, day = (commit or "").partition(" ")
        try:
            if (today - datetime.date.fromisoformat(day.strip())).days > DECISION_STATUS_DAYS:
                continue
        except ValueError:
            continue
        new = core._git(["show", "%s:%s" % (sha, path)], top_path)
        if st[:1] == "A":
            add(path, day.strip(), None, new)
        elif st[:1] == "M":
            add(path, day.strip(), core._git(["show", "%s^:%s" % (sha, path)], top_path), new)
        elif st[:1] == "R":
            inside = (before or "").startswith(spec + "/")
            add(path, day.strip(), core._git(["show", "%s^:%s" % (sha, before)], top_path) if inside else None, new, moved_in=not inside)
    diff = core._git(["diff", "HEAD", "-M", "--name-status", "-z", "--", spec], top_path) or ""
    for _, st, path, before in name_status(diff):
        disk = core.read_text(top_path / path)
        if st[:1] == "A":
            add(path, today.isoformat(), None, disk)
        elif st[:1] == "M":
            add(path, today.isoformat(), core._git(["show", "HEAD:%s" % path], top_path), disk)
        elif st[:1] == "R":
            inside = (before or "").startswith(spec + "/")
            add(path, today.isoformat(), core._git(["show", "HEAD:%s" % before], top_path) if inside else None, disk, moved_in=not inside)
    for path in (core._git(["ls-files", "--others", "--exclude-standard", "-z", "--", spec], top_path) or "").split("\0"):
        if path:
            add(path, today.isoformat(), None, core.read_text(top_path / path))
    out_unique, seen = [], set()
    for e in out:
        key = (e["path"], e["kind"], e["what"], e["day"])
        if key not in seen:
            seen.add(key)
            out_unique.append(e)
    for e in out_unique:
        e["top"] = top_path
    return out_unique


def party_keys_problem(text: str) -> bool:
    """Whether a Meetings question or decision spells its party keys so that
    a reader could take them two ways: `party:` beside `parties:`, or either
    in capitals. The walls read `parties:` alone there."""
    m = re.match(r"---\n(.*?)\n---", text or "", re.S)
    if not m:
        return False
    keys = [k for k in re.findall(r"(?m)^([A-Za-z_][\w-]*)\s*:", m.group(1)) if k.lower() in ("party", "parties")]
    return bool(keys) and (len({k.lower() for k in keys}) > 1 or any(k != k.lower() for k in keys))


def check_decisions(ws: core.Workspace) -> List[core.Finding]:
    """A decision page (#224, point 5) is `wiki/decisions/<YYMMDD> - <slug>.md`
    in the Meetings wiki, `type: decision`, with its question's `zone:` and
    `parties:`, a `status:` of valid, superseded or withdrawn, the raw answer
    it rests on in `source:`, and four sections. Its zone and parties are its
    raw answer's, never wider. A change of `status:` with no raw answer dated
    the same day is warned about: only the user settles a decision."""
    out = []
    wiki = ws.root / "Wikis" / "Meetings"
    for f in sorted(ws.meeting_decisions):
        r = core.rel(ws, f)
        text = core.read_text(f) or ""
        fm = ws.meeting_raw.get(f, ws.meetings.get(f, {}))
        raw = core.parse_frontmatter_text(text)
        if raw.get("type") != "decision":
            out.append(core.Finding(core.WARNING, "decisions", r, "frontmatter `type` is %r, should be decision" % raw.get("type"),
                               "A decision page is not marked as one"))
        status = str(raw.get("status") or "").strip().lower()
        if status not in DECISION_STATUSES:
            out.append(core.Finding(core.WARNING, "decisions", r, "`status` is %r; a decision is %s" % (raw.get("status"), ", ".join(DECISION_STATUSES)),
                               "A decision page has a status Garrick does not read"))
        if not DECISION_NAME.match(f.stem):
            out.append(core.Finding(core.WARNING, "decisions", r, "file name should be `YYMMDD - slug.md`", "A decision page is misnamed"))
        out += zone_findings(ws, "decisions", r, fm, "Meetings decision", "decide it once for each zone")
        have = decision_sections(text)
        lacking = [n for n in DECISION_SECTIONS if n not in have]
        if lacking:
            out.append(core.Finding(core.WARNING, "decisions", r, "no `## %s` section" % "`, `## ".join(lacking),
                               "A decision page lacks one of its four sections"))
        record = raw_answer_there(wiki, raw.get("source")) if raw.get("source") else None
        if record is None:
            out.append(core.Finding(core.WARNING, "decisions", r, "rests on no raw answer: `source:` points at none in raw/answers/",
                               "A decision page cites no raw answer"))
        else:
            rfm = core.parse_frontmatter(record)
            if str(rfm.get("zone") or "").strip() != str(raw.get("zone") or "").strip() or \
                    sorted(core.strip_tag(t) for t in core.as_list(rfm.get("parties"))) != sorted(core.strip_tag(t) for t in core.as_list(raw.get("parties"))):
                out.append(core.Finding(core.WARNING, "decisions", r, "carries a zone or parties that are not its raw answer's, which it must copy exactly",
                                   "A decision page carries other parties than its raw answer"))
        if party_keys_problem(text):
            out.append(core.Finding(core.WARNING, "decisions", r, "carries both `party` and `parties`, or spells one in capitals, which a "
                               "reader could take two ways; the walls read `parties:` alone, so it is placed nowhere",
                               "A decision page names its parties two ways"))
    for e in decision_events(ws, wiki):
        r = core.rel(ws, e["top"] / e["path"])
        if e["kind"] == "new":
            if e["what"] != "valid":
                out.append(core.Finding(core.WARNING, "decisions", r, "is new with `status: %s`; a decision starts valid, by your own save, "
                                   "and only you move it on" % e["what"], "A new decision page does not start valid"))
            elif not (e["day"] and day_record(wiki, e["day"], e["fm"])):
                out.append(core.Finding(core.WARNING, "decisions", r, "is new, with no raw answer dated %s for its own question, zone and "
                                   "parties; only your own answer settles a decision" % (e["day"] or "its day"),
                                   "A new decision page has no raw answer of its own"))
        elif not day_record(wiki, e["day"], e["fm"]):
            out.append(core.Finding(core.WARNING, "decisions", r,
                               "`status:` changed (%s) on %s, with no raw answer dated that day for its own question; only your "
                               "own answer settles a decision, so file it, or put the status back" % (e["what"], e["day"]),
                               "A decision's status changed without a raw answer the same day"))
    return out


def check_links(ws: core.Workspace) -> List[core.Finding]:
    """Links that cross a boundary or lead somewhere fragile: a link from one
    zone into another; an absolute path into a cloud-synced folder; a link to
    a name both wikis hold, which Obsidian resolves to either. In the zones
    the check settings name: a note with no `parent:` link to its thread or
    hub (`parent-links`), and a note named as code rather than linked
    (`note-links`)."""
    out = []
    zones = {z.name: z for z in ws.zones}
    for path, text in core.zone_notes(ws):
        zone = next(z for z in ws.zones if z in path.parents)
        r = core.rel(ws, path)
        if path.name != "AGENTS.md" and ("[[" in text or "](" in text or "obsidian:" in text):
            for written, target in core.extract_links(text):
                other = None
                parts = [p for p in target.replace("\\", "/").split("/") if p and p != "."]
                if target.startswith("obsidian:"):
                    other = target.split(":", 2)[1]
                elif len(parts) > 1 and parts[0] == "Zones":
                    other = parts[1]
                elif target.startswith(("./", "../")):
                    try:
                        dest = (path.parent / target).resolve()
                    except (OSError, RuntimeError):
                        dest = None
                    other = next((n for n, z in zones.items() if dest and (z == dest or z.resolve() in dest.parents)), None)
                if other in zones and other != zone.name:
                    out.append(core.Finding(core.ERROR, "links", r,
                                       "links %s, in the %s zone; zones never reference each other unless asked" % (written, other),
                                       "A note in %s links into the %s zone" % (zone.name, other)))
                    break
        if CLOUD_PATH_RE.search(text):
            line = next(i for i, l in enumerate(text.splitlines(), 1) if CLOUD_PATH_RE.search(l))
            out.append(core.Finding(core.WARNING, "links", "%s:%d" % (r, line),
                               "writes the absolute path of a cloud-synced folder; reach it through a link inside the "
                               "workspace, since the provider renames that folder",
                               "A note in %s writes a cloud folder's full path" % zone.name))
    out += wiki_name_links(ws)
    for zone in setting_zones(ws, "parent-links"):
        out += parent_links(ws, zone)
    for zone in setting_zones(ws, "note-links"):
        out += note_refs(ws, zone)
    return out


# Folders whose files are not working notes: the record, what was put away, and in a project what it received and finished.
HELD_FOLDERS = {"archive", "raw"}
HELD_IN_PROJECTS = {"sources", "deliverables"}


def held_note(ws: core.Workspace, path: Path) -> bool:
    """Is the note at `path` the record, put away, received or final: a file nothing rewrites a link in?"""
    parts = {p.lower() for p in Path(core.rel(ws, path)).parts[:-1]}
    return bool(parts & HELD_FOLDERS) or (not core.rel(ws, path).startswith("Wikis/") and bool(parts & HELD_IN_PROJECTS))


def check_obsidian_links(ws: core.Workspace) -> List[core.Finding]:
    """A warning, never a refusal (#747): a live note that writes an `obsidian://`
    link opens Obsidian whatever app the user chose. One finding for each line,
    named by file and line; nurture rewrites the ones that lead to a file. A
    wiki's `raw/`, an `archive/` folder, and a project's Sources/ and
    Deliverables/ are the record or final wording and are never read. A link
    in a code span or a code block is text, not a link. It reads no token for
    the walls: it only finds the text."""
    out = []
    notes = list(core.zone_notes(ws))
    for page in ws.wiki_files:
        notes.append((page, ""))
    notes += [(p, "") for project, _ in ws.projects if in_system(ws, project)
              for p in core.live_files(project) if p.suffix.lower() == ".md"]
    for path, text in notes:
        if held_note(ws, path):
            continue
        text = text or core.read_text(path) or ""
        if "obsidian://" not in text:
            continue
        r = core.rel(ws, path)
        fence = False
        for n, line in enumerate(text.split("\n"), 1):
            if line.lstrip().startswith(("```", "~~~")):
                fence = not fence
            elif not fence and "obsidian://" in core.CODE_RE.sub("", line):
                out.append(core.Finding(core.WARNING, "links", "%s:%d" % (r, n),
                                   "line %d writes an `obsidian://` link, which opens Obsidian whatever app you chose; "
                                   "write a link to the file instead" % n,
                                   "A note has a link that opens Obsidian"))
    return out


def wiki_name_links(ws: core.Workspace) -> List[core.Finding]:
    """A page name both wikis hold resolves to either in Obsidian, by the
    shortest path. A link to one must name its wiki: `[[Meetings/wiki/...]]`."""
    out = []
    wikis = ws.root / "Wikis"
    by_suffix: Dict[Tuple[str, str], List[Path]] = {}
    for page in ws.wiki_files:
        parts = Path(core.rel(ws, page)).parts  # Wikis/<wiki>/wiki/<folder>/<name>.md
        if len(parts) == 5 and parts[2] == "wiki":
            by_suffix.setdefault((parts[3], page.stem.lower()), []).append(page)
    both = {k: v for k, v in by_suffix.items() if len({Path(core.rel(ws, p)).parts[1] for p in v}) > 1}
    if not both:
        return out
    registry = wikis / "Registry"
    for (folder, name), pages in sorted(both.items()):
        if registry.is_dir() and not (registry / (pages[0].stem + ".md")).is_file():
            out.append(core.Finding(core.WARNING, "links", "Wikis/Registry",
                               "wiki/%s/%s is in both wikis with no Registry note to say which holds what"
                               % (folder, pages[0].stem),
                               "A name both wikis hold has no registry note"))
    index = core.PathIndex(ws, [p for v in both.values() for p in v])
    names = {name for _, name in both}
    others = [p for p in ws.wiki_files if "raw" not in Path(core.rel(ws, p)).parts[:3] and p != registry / "index.md"
              and not is_faded(ws, p)]
    others += [ws.root / p for p in core.ROOT_INSTRUCTIONS + core.ROOT_LOCALS if (ws.root / p).is_file()]
    others += [p for project, _ in ws.projects if in_system(ws, project)
               for p in core.live_files(project) if p.suffix.lower() == ".md"]
    scanned = list(core.zone_notes(ws)) + [(p, core.read_text(p) or "") for p in others]
    for path, text in scanned:
        if "[[" not in text or not any(n in text.lower() for n in names):
            continue
        # A wiki's own pages link inside that wiki, which is where a link
        # from one of them lands first (see check_knowledge).
        parts = Path(core.rel(ws, path)).parts
        own = parts[1] if parts[0] == "Wikis" and len(parts) > 2 else None
        for m in core.WIKILINK_RE.finditer(re.sub(r"`[^`\n]*`", "", text)):
            target = m.group(1).split("|", 1)[0].split("#", 1)[0].strip().rstrip("\\")
            if target.split("/", 1)[0] in ("Meetings", "Knowledge", "Wikis") or target.startswith(("./", "../", "/")):
                continue
            hits = {Path(core.rel(ws, h)).parts[1] for h in core.resolve(ws, path, target, index)}
            if len(hits) > 1 and own not in hits:
                out.append(core.Finding(core.WARNING, "links", core.rel(ws, path),
                                   "links [[%s]], a name both wikis hold, so Obsidian picks one; name the wiki, "
                                   "[[Meetings/...]] or [[Knowledge/...]]" % target,
                                   "A link names a page both wikis hold"))
                break
    return out


PARENT_RE = re.compile(r'^parent:\s*["\']?\[\[([^\]|#]+)', re.M)
PROJECT_LINK_RE = re.compile(r'^project:\s*["\']?\[\[([^\]|#]+)', re.M)


def links_hub(fm_text: str, zone: str, project: str) -> bool:
    """Does a thread note's `project:` link its own hub: `[[<Project>]]`,
    `[[<Project>/<Project>]]` or `[[Zones/<its zone>/<Project>/<Project>]]`?
    The thread template writes the first, and it places the note in the graph
    as a `parent:` would. A path to a hub of the same name in another zone is
    not its hub."""
    m = PROJECT_LINK_RE.search(fm_text)
    if not m:
        return False
    target = m.group(1).strip()
    target = target[:-3] if target.endswith(".md") else target
    return target in (project, "%s/%s" % (project, project), "Zones/%s/%s/%s" % (zone, project, project))


def parent_links(ws: core.Workspace, zone: Path) -> List[core.Finding]:
    """Every live note in a project, other than its hub and the ledger of
    what it published, carries `parent:`, a link to its thread note or hub
    that leads to a live note, so the graph attaches it to its project
    whatever its prose says. A thread note whose `project:` links its hub
    needs no `parent:` as well. The ledger, `Deliverables/published.md` in the
    project or in a thread of a thread-first one, is a table for drift.py, and
    its folder already says whose it is."""
    out = []
    notes = core.zone_notes(ws, zone)
    stems = {p.stem for p, _ in notes}
    for path, text in notes:
        parts = path.relative_to(zone).parts
        if len(parts) < 2 or not (zone / parts[0] / (parts[0] + ".md")).is_file() or path == zone / parts[0] / (parts[0] + ".md"):
            continue  # loose in the zone, outside any project, or the hub itself
        if parts[-2:] == ("Deliverables", "published.md") and (len(parts) == 3 or len(parts) == 5 and parts[1] == "Threads"):
            continue  # the ledger of what was published
        block = parse_frontmatter_block(text)
        m = PARENT_RE.search(block)
        if not m and len(parts) == 4 and parts[1] == "Threads" and parts[3] == parts[2] + ".md" \
                and links_hub(block, zone.name, parts[0]):
            continue  # a thread note, whose `project:` links its hub
        if not m:
            out.append(core.Finding(core.WARNING, "links", core.rel(ws, path), "no `parent:`, a link to its thread note or hub",
                               "A note in %s does not say which thread it belongs to" % zone.name))
        elif m.group(1).strip().rsplit("/", 1)[-1] not in stems and not (zone / (m.group(1).strip() + ".md")).is_file():
            out.append(core.Finding(core.WARNING, "links", core.rel(ws, path),
                               "`parent: [[%s]]` leads to no live note" % m.group(1).strip(),
                               "A note in %s names a parent that is not there" % zone.name))
    return out


def parse_frontmatter_block(text: str) -> str:
    """The frontmatter of `text`, as text."""
    m = re.match(r"---[^\n]*\n(.*?)\n(?:---|\.\.\.)", text, re.S)
    return m.group(1) if m else ""


def note_refs(ws: core.Workspace, zone: Path) -> List[core.Finding]:
    """A hub or thread note names another note as a wikilink, never as a
    path in backticks, which draws no link in the graph. Only a path that
    reaches a live note counts. Deliverables/ and Sources/ are left alone:
    their wording is final, or received."""
    out = []
    for project in core.project_dirs(zone):
        hub = project / (project.name + ".md")
        if not hub.is_file():
            continue
        scan = [hub] + [p for folder in ("Threads", "Notes") for p in core.live_files(project / folder)
                        if p.suffix.lower() == ".md" and not {"Deliverables", "Sources", "history"} & set(p.relative_to(project).parts)]
        subs = core.visible_dirs(project)
        for path in scan:
            text = core.read_text(path) or ""
            fence = found = False
            for line in core.body_of(text).splitlines():
                if line.lstrip().startswith(("```", "~~~")):
                    fence = not fence
                if fence or found:
                    continue
                for ref in TICKED_NOTE_RE.findall(line):
                    bases, d = [], path.parent
                    while d == project or project in d.parents:
                        bases.append(d)
                        d = d.parent
                    bases += subs + ([zone] if "/" in ref else [])
                    hit = next((b / ref for b in bases if (b / ref).is_file()), None)
                    if hit is not None and not {p.lower() for p in hit.relative_to(zone).parts[:-1]} & {"archive"}:
                        out.append(core.Finding(core.WARNING, "links", core.rel(ws, path),
                                           "names `%s` as code; write it as a wikilink, so the graph sees it" % ref,
                                           "A note in %s names another note as code" % zone.name))
                        found = True
                        break
    return out


def link_stem(value: str) -> str:
    """A link's target as a bare name: `[[raw/2026/x.txt|X]]` reads x."""
    return Path(str(value).strip().strip("[]").split("|", 1)[0].split("#", 1)[0].strip()).stem


def check_splits(ws: core.Workspace) -> List[core.Finding]:
    """Pages that share a raw record are a declared split: each names every
    other in `split-with:`, so each is read with its own parties and a
    brief or a wall never takes one for the whole call. Two pages on one
    record without it are one conversation filed twice, or a split nobody
    declared."""
    out = []
    by_raw: Dict[Path, List[Path]] = {}
    for page, fm in ws.meetings.items():
        if not any(fm.get(k) for k in core.RAW_FIELDS) or is_faded(ws, page):
            continue                                  # only working pages that name their record
        for raw in core.meeting_raws(ws, page, fm):
            by_raw.setdefault(raw, []).append(page)
    for raw, pages in sorted(by_raw.items()):
        pages = sorted(set(pages))
        if len(pages) < 2:
            continue
        for page in pages:
            named = {link_stem(v) for v in core.as_list(ws.meetings[page].get("split-with"))}
            missing = [o.stem for o in pages if o != page and o.stem not in named]
            if missing:
                out.append(core.Finding(core.ERROR, "meetings", core.rel(ws, page),
                                   "shares its raw record %s with %s, and its split-with does not name %s; each page of "
                                   "a split names every other, or the two are one conversation filed twice"
                                   % (raw.name, ", ".join(o.stem for o in pages if o != page), ", ".join(missing)),
                                   "Two meeting pages share one record without saying they split it"))
    return out


def zone_findings(ws: core.Workspace, code: str, r: str, fm: dict, what: str, apart: str) -> List[core.Finding]:
    """The zone the walls read on a Meetings page or question (`what`): there, a zone of the workspace, and one
    only, for which `apart` is the fix when two are named."""
    zone_names = {z.name for z in ws.zones} | set(ws.context["zones"])
    zone = fm.get("zone")
    if not zone:
        return [core.Finding(core.WARNING, code, r, "unfinished: no zone; nothing on it may be used in a project",
                        "One %s has no zone" % what)]
    named = [z.strip() for z in (zone if isinstance(zone, list) else re.split(r"\s*,\s*", str(zone))) if z.strip()]
    if len(named) > 1:
        return [core.Finding(core.WARNING, code, r, "names more than one zone, so no zone may use it; " + apart,
                        "A %s names more than one zone" % what)]
    if zone_names and named and named[0] not in zone_names:
        return [core.Finding(core.WARNING, code, r, "`zone` %s is not a zone" % named[0], "A %s names an unknown zone" % what)]
    return []


def check_meeting_zones(ws: core.Workspace) -> List[core.Finding]:
    """Every page of the Meetings wiki carries one `zone:` (#481). A source page with none, or two, is unfinished.
    An entity or people page takes the zone of the sources it cites, or, a people page with none, of its party's row
    in the Parties table, and is reported with that zone proposed. A page whose sources are in two walled zones is
    reported with its split as the fix: one page per zone, each citing only that zone's sources. A source in an open
    zone forces no split. Read by `party:` nowhere: it only proposes. While the migration to zone walls waits (the
    context is `pending`), an entity or people page with no zone is not asked about: the migration lists them."""
    out = []
    for page, fm in ws.meetings.items():
        if not (is_faded(ws, page) or page in ws.meeting_questions):
            out += zone_findings(ws, "meetings", core.rel(ws, page), ws.meeting_raw.get(page, fm), "meeting page",
                                 "if it was two conversations, file them as two pages")
    if ws.meeting_links is None:
        ws.meeting_links = core.meeting_index(ws)
    for page, kind in sorted(core.page_names(ws).kinds.items()):
        if kind not in ("person page", "entity page") or page.suffix.lower() != ".md" or is_faded(ws, page):
            continue
        text = core.read_text(page) or ""
        fm = core.parse_frontmatter_text(text) if text else core.parse_frontmatter(page)
        own = core.zone_from_frontmatter(ws.root, fm)
        cited = {m for _, target in core.extract_links(text) for m in core.resolve(ws, page, target, ws.meeting_links) if m in ws.meetings}
        cited -= ws.meeting_questions
        zones = {core.zone_from_frontmatter(ws.root, ws.meetings[m]) for m in cited}
        closed = {z for z in zones | ({own} if own != core.UNZONED else set()) if core.walled(ws.context, z)}
        r = core.rel(ws, page)
        what = "A %s" % kind
        if len(closed) > 1:
            out.append(core.Finding(core.WARNING, "meetings", r,
                               "cites sources of %s, which are walled from each other, so no zone may use it; split it into one "
                               "page per zone, each citing only the sources of its zone" % " and ".join(sorted(closed)),
                               "%s draws on two walled zones" % what))
        elif own == core.UNZONED and not fm.get("zone") and not ws.context["pending"]:       # until the migration, none is asked
            by_sources = {z for z in zones if z != core.UNZONED}
            # an open source forces no split: with one walled zone among the sources, it is that one
            candidates = {z for z in by_sources if core.walled(ws.context, z)} or by_sources
            proposal = next(iter(candidates)) if len(candidates) == 1 else core.party_zone(ws, fm) if not by_sources else core.UNZONED
            if proposal != core.UNZONED:
                out.append(core.Finding(core.WARNING, "meetings", r,
                                   "no `zone:`; %s, so it takes %s" % (
                                       "the sources it cites are in the %s zone" % proposal if cited else
                                       "its party's row in the Parties table is in the %s zone" % proposal, proposal),
                                   "%s has no zone" % what))
            else:
                out.append(core.Finding(core.WARNING, "meetings", r,
                                   "no `zone:`, and nothing says which: its sources are in more than one zone and none is walled, "
                                   "or it cites none and names no party of one zone; give it the zone it belongs to", "%s has no zone" % what))
    return out


def check_meetings(ws: core.Workspace) -> List[core.Finding]:
    out = check_splits(ws) + check_meeting_zones(ws)
    for page, fm in ws.meetings.items():
        if is_faded(ws, page) or page in ws.meeting_questions:
            continue                                  # read by the walls only; a question, by check_questions
        r = core.rel(ws, page)
        if fm and fm.get("type") not in (None, "meeting", "email"):
            out.append(core.Finding(core.WARNING, "meetings", r, "`type` is %r, should be meeting or email" % fm.get("type"),
                                   "A meeting page is not marked as a meeting"))
        if not MEETING_NAME_RE.match(page.stem):
            out.append(core.Finding(core.WARNING, "meetings", r, "file name should be `YYMMDD-slug.md`",
                                   "A meeting page is misnamed"))
        for problem in bad_dates(fm):
            out.append(core.Finding(core.ERROR, "meetings", r, problem, "A meeting page has a date in the wrong form"))
    return out


PEOPLE = ("Wikis", "Meetings", "wiki", "people")
# fade.py writes person pages into dormant/ and archive/ too, and the walls
# read them there as they do in wiki/ (#340).
PEOPLE_FOLDERS = (PEOPLE, ("Wikis", "Meetings", "dormant", "wiki", "people"),
                  ("Wikis", "Meetings", "archive", "wiki", "people"))


def folded_dirs(ws: core.Workspace, parts) -> List[Path]:
    """Every folder at `parts` under the workspace, a part matching in any case
    or Unicode form, so a person page in `Wiki/People/` is found as one in
    `wiki/people/` is (#340). The folder as spelt comes first."""
    here = [ws.root]
    for part in parts:
        want = unicodedata.normalize("NFC", part).casefold()
        nxt = []
        for base in here:
            try:
                names = sorted(os.listdir(str(base)))
            except OSError:
                continue
            nxt += [base / n for n in names if unicodedata.normalize("NFC", n).casefold() == want]
        here = nxt
    out = [d for d in here if d.is_dir() or d.is_symlink()]
    exact = ws.root.joinpath(*parts)
    return sorted(out, key=lambda d: (d != exact, str(d)))


# What str.splitlines() ends a line at and YAML reads as text (#330).
_LINE_BREAKS = frozenset("\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029")


_SHAPE_KEY = re.compile(r"^([a-z][a-z0-9_-]*):(?: +(.*?))? *$")


_SHAPE_ITEM = re.compile(r"^(?:  )?- +(.*?) *$")


_FLOW_ITEM = re.compile(r"""^(?:[A-Za-z0-9_#. -]+|"[^"\\,]*"|'[^',]*')$""")


def _plain_scalar(value: str) -> bool:
    """A value as one plain or simply quoted scalar: double quotes with no
    escape inside, single quotes with no quote inside, a wikilink
    `[[...]]` written bare, or a plain word that opens with none of the
    characters that start another kind of YAML node and holds no `: `, nor
    ends in `:`, which would make it a mapping."""
    if value.startswith('"'):
        return re.fullmatch(r'"[^"\\]*"', value) is not None
    if value.startswith("'"):
        return re.fullmatch(r"'[^']*'", value) is not None
    if value.startswith("[["):
        return re.fullmatch(r"\[\[[^\[\]{}]+\]\]", value) is not None
    if ": " in value or value.endswith(":"):
        return False                      # YAML reads `organisation: x` there as a mapping
    return value[:1] not in set("{[]}&*|>!%@`?#,'\"") and not value.startswith("- ") and value != "-"


def _flow_list(value: str) -> bool:
    """A one-line flow list of plain or simply quoted words, `[acme, birch]`,
    with no brackets, braces, `&`, `*` or `:` inside it."""
    m = re.fullmatch(r"\[([^\[\]{}&*:]*)\]", value)
    if m is None:
        return False
    inner = m.group(1).strip()
    return not inner or all(_FLOW_ITEM.match(item.strip()) for item in inner.split(","))


def _holds_link(value: str) -> bool:
    """Does a frontmatter value hold a wikilink or a Markdown link?"""
    return "[[" in value or "](" in value


def person_shape_problem(text: str) -> bool:
    """Is a person page's frontmatter anything but the strict shape every
    tool here writes (#330)? A YAML reader can find an `organisation:` in
    forms a line reader never sees: a byte-order mark, a value on the next
    line or after a comment, a quoted, escaped, tagged or `?` key, an anchor
    and a merge key, a block scalar holding `---`, the whole frontmatter as
    one flow mapping. So, rather than guess at YAML, only this passes, from
    a `---` that opens the file (a byte-order mark aside) to the next `---`
    at the left margin: blank lines; `key: value` lines, the key lower-case
    ASCII and unquoted, the value empty, one plain or simply quoted scalar
    (_plain_scalar) or a one-line flow list of words (_flow_list), with a
    ` # comment` after it allowed; and
    `- item` lines, at the margin or two spaces in, straight under a key
    with no value. No key twice, no key but the schema's (PERSON_KEYS), no
    link in any value but `organisation`'s, no list under `organisation`,
    no tab, no lone carriage return, and
    no character str.splitlines() ends a line at but YAML reads as text
    (U+2028, U+2029, U+0085, \v, \f, \x1c to \x1e).
    A file with no frontmatter has nothing to misread."""
    if text.startswith("﻿"):
        text = text[1:]
    first = text.split("\n", 1)[0].rstrip("\r")
    if first != "---":
        return first.strip().startswith("---") or first.strip() == "..."
    text = text.replace("\r\n", "\n")
    lines = text.split("\n")[1:]
    end = next((i for i, l in enumerate(lines) if l == "---"), None)
    if end is None:
        return True
    keys, open_key = set(), None
    for line in lines[:end]:
        if "\t" in line or "\r" in line or any(ch in _LINE_BREAKS for ch in line):
            return True
        if not line.strip():
            open_key = None
            continue
        item = _SHAPE_ITEM.match(line)
        if item and open_key is not None and line[:1] in (" ", "-"):
            if open_key == "organisation" or not _plain_scalar(item.group(1)) or _holds_link(item.group(1)):
                return True
            continue
        m = _SHAPE_KEY.match(line)
        if m is None:
            return True
        key, value = m.group(1), m.group(2) or ""
        # Only the keys the schema has (#340): Obsidian draws a graph edge
        # from a link in any property, so a key of another name, or spelled
        # with a lookalike letter, could carry one the walls never read.
        if key in keys or key not in core.PERSON_KEYS or (key != "organisation" and _holds_link(value)):
            return True
        keys.add(key)
        if value[:1] in ('"', "'", "["):
            value = re.sub(r"(?<=[\]\"'])[ ]+#.*$", "", value)     # a comment after a quoted value, as the schema shows
        if value and not (_plain_scalar(value) or _flow_list(value)):
            return True
        if key == "pinned" and value.strip().strip("\"'") not in ("true", "false"):
            return True         # fade.py keep writes `pinned: true`; nothing else is a pin
        open_key = key if not value else None
    return False


def check_people(ws: core.Workspace) -> List[core.Finding]:
    """A person page is read on both sides of every wall. It says who someone
    is and which party they belong to, and holds nothing learned in a meeting."""
    out = []
    folders = [d for f in PEOPLE_FOLDERS for d in folded_dirs(ws, f)]
    if not any(f.is_dir() for f in folders):
        return out
    for page in sorted(p for f in folders if f.is_dir() for p in f.rglob("*.md")):
        r = core.rel(ws, page)
        text = core.read_text(page) or ""
        fm = core.parse_frontmatter_text(text) if text else core.parse_frontmatter(page)
        name = str(fm.get("title") or page.stem)
        if fm and fm.get("type") not in (None, "person"):
            out.append(core.Finding(core.WARNING, "people", r, "`type` is %r, should be person" % fm.get("type"),
                               "The page for %s is not marked as a person" % name))
        for problem in bad_dates(fm):
            out.append(core.Finding(core.ERROR, "people", r, problem, "The page for %s has a date in the wrong form" % name))
    return out


# ---------------------------------------------------------------------------
# What a note points at
# ---------------------------------------------------------------------------


# First names that are also everyday words are not matched on their own.
COMMON_WORD_NAMES = frozenset("""
will mark may june april august bill frank grace hope pat sue rich dawn faith joy rose summer
chase hunter art max page ray bob sky april autumn
""".split())


def without_party_field(text: str) -> str:
    """The file's text with its own frontmatter `party:` and `zone:` fields blanked out: structure, not prose (#465)."""
    if not text.startswith("---"):
        return text
    lines = text.split("\n")
    in_party = False
    for i, line in enumerate(lines[1:], 1):
        if line.rstrip("\r") in ("---", "..."):        # a `---` alone at the margin ends it, as for YAML
            break
        if re.match(r"(?:party|zone)\s*:", line):
            lines[i], in_party = "", True
        elif in_party and (line[:1].isspace() or line.startswith("-")):
            lines[i] = ""
        else:
            in_party = False
    return "\n".join(lines)


def meeting_wording(ws: core.Workspace, text: str, exempt: set, source: Path) -> List[Path]:
    """The finished meeting pages whose page or raw record shares a run of
    SHINGLE words with `text`, the text of the file at `source`, leaving out
    the runs in `exempt`."""
    index = core.quote_index(ws)
    found = set()
    for h in core.runs(text, core.shared_link(ws, source), core.template_structure(ws)):
        if h in exempt:
            continue
        found.update(o for o in index.owners.get(h, ()) if o in ws.meetings and core.finished(ws.meetings[o]))
    return sorted(found)


def fold_format(text: str) -> str:
    """`text` with Unicode format characters (zero-width spaces and joiners, bidi marks, soft hyphens) taken out
    and every kind of space made a plain one, so a name cut by one still reads as the name. Initials stay a limit."""
    return "".join(" " if unicodedata.category(c) == "Zs" else c for c in text if unicodedata.category(c) != "Cf")


def padded_words(text: str) -> str:
    """`text` as its words, with a space either side, for names_hit."""
    return " %s " % " ".join(core.words(text))


def near_wording(root: Path, pairs: List[Tuple[str, str]]) -> List[bool]:
    """For each (file, source), the file root-relative and the source a lower-cased page stem or root-relative path:
    whether a run of words the file shares with the source is also held by a file or meeting page of the file's own
    zone, the near side that wording_findings does not count as a leak. Read only: it discovers the workspace
    without a cache and writes nothing. The update asks it of the finding a rule it replaces made, whatever that
    finding's own message said. False for anything it cannot place."""
    core._BLOBS.clear()
    ws = core.discover(Path(root).resolve(), None)
    index = core.quote_index(ws)
    out: List[bool] = []
    for rel_path, source in pairs:
        path = ws.root / rel_path
        found = False
        try:
            text = core.read_text(path)
            project = core.project_of(ws, path)
            dest = core.zone_of(ws.root, path)
            if text and project is not None and dest not in (None, core.UNZONED):
                project, sent = project[0], core._in_sources(project[0], path)
                for h in core.runs(core.transcript_text(path, text), core.shared_link(ws, path), core.template_structure(ws)):
                    owners = index.owners.get(h)
                    if not owners or h in index.common or h in index.widespread:
                        continue
                    if not any((o.stem.lower() == source) if o in ws.meetings else (core.rel(ws, o).lower() == source)
                               for o in owners if o != path):
                        continue
                    for o in owners:
                        if o == path or o in ws.meeting_questions:
                            continue
                        if o in ws.meetings:
                            there = core.zone_from_frontmatter(ws.root, ws.meetings[o])
                        elif o in index.own or sent or (index.project.get(o) == project and not core._in_sources(project, o)):
                            continue          # a zone's own file vouches for nothing
                        else:
                            there = core.zone_of(ws.root, o)
                        if there == dest:
                            found = True
                            break
                    if found:
                        break
        except (OSError, ValueError):
            found = False
        out.append(found)
    return out


TEMPLATE_HINT_PROJECTS = 4   # projects of one other walled zone that hold a file's shared wording (#662)
TEMPLATE_HINT_NOTES = 4      # files of the file's own zone that hold every one of those shared runs


def template_hints(root: Path, paths: List[str]) -> Dict[str, List[dict]]:
    """For each file of `paths` (root-relative), the other walled zones whose wording it repeats in a way that looks like an old
    note template (#662): `[{"zone", "projects", "notes"}]`. A zone is listed when the file's shared runs, the ones
    wording_findings reports across the wall, are held by files of TEMPLATE_HINT_PROJECTS projects or more of that zone, and every
    one of those runs is also held by TEMPLATE_HINT_NOTES files or more of the file's own zone, itself among them. `projects` is how many
    projects of that zone (`names` their folder names, for matching findings and never shown), `notes` the fewest files of the own zone that hold one of the runs. Counts and a zone's name, nothing the
    runs say. It reads the index wording_findings reads and decides nothing about a finding: the wall check is not changed, and a file
    this cannot place has no entry. Read only."""
    core._BLOBS.clear()
    ws = core.discover(Path(root).resolve(), None)
    index = core.quote_index(ws)
    out: Dict[str, List[dict]] = {}
    for rel_path in paths:
        path = ws.root / rel_path
        try:
            text = core.read_text(path)
            project = core.project_of(ws, path)
            dest = core.zone_of(ws.root, path)
            if not text or project is None or dest in (None, core.UNZONED):
                continue
            project, sent = project[0], core._in_sources(project[0], path)
            if sent:
                continue
            zones: Dict[str, dict] = {}
            for h in core.runs(core.transcript_text(path, text), core.shared_link(ws, path), core.template_structure(ws)):
                owners = index.owners.get(h)
                if not owners or h in index.common or h in index.widespread:
                    continue
                pages, files, clear = False, [], False
                for o in owners:
                    if o == path:
                        continue
                    mfm = ws.meetings.get(o)
                    if o in index.own:
                        continue              # a zone's own file is in no project, and vouches for nothing
                    if mfm is not None:
                        if not core.may_flow(ws.context, core.zone_from_frontmatter(ws.root, mfm), dest):
                            pages = True
                        elif o in ws.meeting_questions:
                            continue
                        else:
                            clear = True
                            break
                    elif index.project.get(o) == project and not core._in_sources(project, o) \
                            and not any(not core.may_flow(ws.context, z, dest) for z in index.tags.get(o, ())):
                        continue
                    elif any(not core.may_flow(ws.context, z, dest) for z in index.tags.get(o, ())):
                        files.append(o)
                    else:
                        clear = True
                        break
                if clear or pages or not files:
                    continue
                own = sum(1 for o in owners if o not in ws.meetings and o not in index.own and core.zone_of(ws.root, o) == dest)
                for o in files:
                    there = core.zone_of(ws.root, o)
                    got = zones.setdefault(there, {"projects": set(), "notes": own})
                    got["projects"].add(index.project[o])
                    got["notes"] = min(got["notes"], own)
            hints = [{"zone": zone, "projects": len(got["projects"]), "notes": got["notes"],
                      "names": sorted(pr.name for pr in got["projects"])}
                     for zone, got in sorted(zones.items())
                     if len(got["projects"]) >= TEMPLATE_HINT_PROJECTS and got["notes"] >= TEMPLATE_HINT_NOTES]
            if hints:
                out[rel_path] = hints
        except (OSError, ValueError):
            continue
    return out


def _own_repo(folder: Path) -> bool:
    """Is `folder` the top of its own git repository?"""
    top = core._git(["rev-parse", "--show-toplevel"], folder) if (folder / ".git").exists() else None
    return top is not None and Path(top.strip()).resolve() == folder.resolve()


def check_inbox(ws: core.Workspace) -> List[core.Finding]:
    """Mail and files in a zone's Inbox, and transcripts in the Meetings inbox,
    are waiting to be filed. They never enter any history, a recording comes
    in as its transcript, and once filed no copy stays behind."""
    out = []
    by_size: Optional[Dict[int, List[Path]]] = None
    inboxes: List[Tuple[Path, str]] = []  # (folder, how to say it)
    for zone in ws.zones:
        inbox = zone / core.INBOX
        if not inbox.is_dir():
            continue
        inboxes.append((inbox, "the %s inbox" % zone.name))
        if _own_repo(zone):
            listing = core._git(["ls-files", "-z", "--", core.INBOX], zone) or ""
            for name in sorted(n for n in listing.split("\0") if n and Path(n).name != ".gitkeep"):
                out.append(core.Finding(core.ERROR, "inbox", core.rel(ws, zone / name),
                                   "committed into the %s zone's history from its inbox, which is never committed: "
                                   "`git rm --cached` it, then file it where it belongs" % zone.name,
                                   "Something in the %s inbox was committed" % zone.name))
    shared = ws.root / core.INBOX               # mail sent to one address for every zone, waiting for its zone
    if shared.is_dir():
        inboxes.append((shared, "the workspace's inbox"))
        if _own_repo(ws.root):
            listing = core._git(["ls-files", "-z", "--", core.INBOX], ws.root) or ""
            for name in sorted(n for n in listing.split("\0") if n and Path(n).name != ".gitkeep"):
                out.append(core.Finding(core.ERROR, "inbox", core.rel(ws, ws.root / name),
                                   "committed into the workspace's history from its inbox, which is never committed: "
                                   "`git rm --cached` it, then file it where it belongs",
                                   "Something in the workspace's inbox was committed"))
    minbox = ws.root.joinpath(*core.MEETINGS_INBOX)
    if minbox.is_dir():
        inboxes.append((minbox, "the Meetings inbox"))
        top = core._repo_top(ws, minbox)
        if top is not None:
            listing = core._git(["ls-files", "-z", "--", minbox.resolve().relative_to(top).as_posix()], top) or ""
            for name in sorted(n for n in listing.split("\0") if n and Path(n).name != ".gitkeep"):
                out.append(core.Finding(core.ERROR, "inbox", core.rel(ws, top / name),
                                   "committed from the Meetings inbox, which is never committed: "
                                   "`git rm --cached` it, then ingest it with the meetings skill",
                                   "Something in the Meetings inbox was committed"))
    for inbox, spoken in inboxes:
        for path in sorted(p for p in inbox.iterdir() if p.is_file() and not p.name.startswith(".")):
            if path.suffix.lower() in core.MEDIA_EXTS:
                out.append(core.Finding(core.WARNING, "inbox", core.rel(ws, path),
                                   "audio or video is never read; put its transcript (.txt, .md or .vtt) in "
                                   "Wikis/Meetings/raw/inbox/ instead",
                                   "A recording in %s cannot be read" % spoken))
                continue
            if by_size is None:
                # Where a filed item ends up: a Meetings or Knowledge raw record, or a project's Sources/.
                by_size = {}
                places = [ws.root / "Wikis" / w / "raw" for w in ("Meetings", "Knowledge")]
                places += [project / "Sources" for project, _ in ws.projects]
                for place in places:
                    for r in (core.walk_files(place) if place.is_dir() else []):
                        if r.is_file() and not r.name.startswith(".") and r.parent.name != "inbox":
                            by_size.setdefault(r.stat().st_size, []).append(r)
            data = path.read_bytes()
            # Mail filed as reading is frozen without the reader's addresses, so compare that form too.
            forms = [data]
            if path.suffix.lower() in (".eml", ".md", ".txt"):
                forms += [core.strip_recipients(data, path.suffix), core.strip_recipients(data, path.suffix, ws.context.get("me", []))]
            twin = next((r for f in forms for r in by_size.get(len(f), []) if r.read_bytes() == f), None)
            if twin is not None:
                out.append(core.Finding(core.WARNING, "inbox", core.rel(ws, path),
                                   "already filed as %s; this copy was left behind, so delete it" % core.rel(ws, twin),
                                   "Something in %s was filed but not moved" % spoken))
    return out


_FM_KEY = re.compile(r"""^(\s*)((?:-\s+)*)([A-Za-z0-9_][A-Za-z0-9_ .-]*?)\s*:(?:\s+(.*))?$""")
_FM_DQ = re.compile(r'''^"(?:[^"\\]|\\.)*"\s*(?:#.*)?$''')
_FM_SQ = re.compile(r"""^'(?:[^']|'')*'\s*(?:#.*)?$""")
_FM_ITEM = r"""\s*(?:"(?:[^"\\]|\\.)*"|'(?:[^']|'')*'|[^\s,\[\]{}:\\"'&!*?][^,\[\]{}:\\"']*)?\s*"""
_FM_LIST = re.compile(r"^\[(?:%s(?:,%s)*)?\]\s*(?:#.*)?$" % (_FM_ITEM, _FM_ITEM))


def _frontmatter_value_ok(value: str) -> bool:
    """A value the allowlist reads: empty, a block scalar's opener, a quoted scalar, a one-line flow list whose
    items are plain scalars (none holding `{ [ ] : \\`, none starting `& ! * ?`) or quoted scalars (which may
    hold anything), or a plain scalar that does not start with a flow, anchor, tag, alias or key mark."""
    v = value.strip()
    if not v or v[0] in "|>":
        return True
    if v[0] == '"':
        return bool(_FM_DQ.match(v))
    if v[0] == "'":
        return bool(_FM_SQ.match(v))
    if v[0] == "[":
        return bool(_FM_LIST.match(v))
    return v[0] not in "{&!*?" and not v.startswith("<<")


# A character some YAML readers take as a line break or cannot print: C0 and C1 controls but tab, and U+2028 and
# U+2029. `a party: b` after one is a key to such a reader (#388).
_FM_ODD_CHAR = re.compile("[\x00-\x08\x0b-\x1f\x7f-\x9f\u2028\u2029]")


def scan_frontmatter(text: str, names) -> tuple:
    """Read a Knowledge page's frontmatter against an allowlist (#388): (names among `names` used as keys,
    whether any line cannot be read plainly). A line is blank, a comment, `key: value` or `key:` with an
    unquoted key of letters, digits, `_`, space, `.` and `-`, a block list item `- value`, or a line of a block
    scalar (`|` or `>`) opened above; a value is a plain or quoted scalar or a one-line flow list of scalars.
    Anything else could spell `parties` in a way a scan cannot see, so the page is refused. A key with no value
    and nothing under it is not counted."""
    body = core._frontmatter_body(text) or []
    found, unreadable, block = [], False, None
    for i, line in enumerate(body):
        if _FM_ODD_CHAR.search(line):
            unreadable = True
        indent = len(line) - len(line.lstrip())
        if block is not None and (not line.strip() or indent > block):
            continue
        block = None
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        m = _FM_KEY.match(line)
        if m:
            value = (m.group(4) or "")
            if not _frontmatter_value_ok(value):
                unreadable = True
            if value.strip()[:1] in ("|", ">") and value.strip():
                block = indent
            key = m.group(3).strip().lower()
            if key in names:
                plain = value.split(" #")[0].strip()
                nested = False
                for nxt in body[i + 1:]:
                    if nxt.strip() and not nxt.lstrip().startswith("#"):
                        nested = (len(nxt) - len(nxt.lstrip())) > indent or nxt.lstrip().startswith("- ")
                        break
                if plain not in ("", "[]", "''", '""', "null", "~") or nested:
                    found.append(key)
            continue
        item = re.match(r"^\s*-\s+(.*)$", line)
        if item and "\t" not in line[:indent] and _frontmatter_value_ok(item.group(1)):
            if item.group(1).strip()[:1] in ("|", ">"):
                block = indent
            continue
        unreadable = True
    return found, unreadable


def check_knowledge(ws: core.Workspace) -> List[core.Finding]:
    """Knowledge holds published material, which every side may use. A page
    carries no party and no zone, links nowhere into Meetings, and neither it
    nor its raw record repeats a meeting: wording found here counts as common
    to every side, so a conversation copied in would cross every wall."""
    out = []
    kroot = ws.root / "Wikis" / "Knowledge"
    mroot = ws.root / "Wikis" / "Meetings"
    if not kroot.is_dir():
        return out
    kfiles = core.PathIndex(ws, core.walk_files(kroot))
    mfiles = core.PathIndex(ws, (p for p in ws.wiki_files if mroot in p.parents), lambda p: core.grade_places(ws, p))
    beyond = None
    raws = [kroot / home for home in core.RAW_HOMES]
    schema, problems = core.knowledge_schema(ws.root)
    for problem in problems:
        out.append(core.Finding(core.WARNING, "knowledge", "Wikis/Knowledge/schema.json", problem,
                           "The Knowledge wiki's schema has a problem"))
    sources = kroot / "wiki" / "sources"
    stype, sfields = schema["source"]["type"], schema["source"]["fields"]
    known_types = {stype, "concept", "entity"}
    declared = (kroot / "schema.json").is_file()      # a wiki that declares its layout is held to it
    for path in core.walk_files(kroot):
        suffix = path.suffix.lower()
        if suffix not in core.TEXT_SUFFIXES and suffix != ".eml":
            continue
        text = core.read_text(path) or ""
        if not any(raw in path.parents for raw in raws) and suffix != ".eml":
            fm = {}
            if suffix == ".md":  # read once; a page too big to scan still has its fields read
                fm = core.parse_frontmatter_text(text) if text else core.parse_frontmatter(path)
                if isinstance(fm.get("type"), list):   # a stray `- [..]` line reads as a list; not a kind of page
                    fm["type"] = str(fm["type"])
            if suffix == ".md" and fm and path.parent == sources and declared:
                lacking = [f for f in sfields if not core.as_list(fm.get(f))]
                if fm.get("type") != stype or lacking:
                    out.append(core.Finding(core.WARNING, "knowledge", core.rel(ws, path),
                                       "a source page %s; the wiki's schema asks for `type: %s` and %s" % (
                                           "has `type: %s`" % fm.get("type") if fm.get("type") != stype
                                           else "has no %s" % ", ".join("`%s`" % f for f in lacking),
                                           stype, ", ".join("`%s`" % f for f in sfields)),
                                       "A Knowledge source page does not follow the wiki's schema"))
            elif suffix == ".md" and fm.get("type") and fm.get("type") not in known_types \
                    and kroot / "wiki" in path.parents \
                    and not (fm.get("type") == "report" and kroot / "wiki" / "lint" in path.parents):
                # A lint report, `wiki/lint/<date>.md`, is the knowledge skill's own output.
                out.append(core.Finding(core.WARNING, "knowledge", core.rel(ws, path),
                                   "`type: %s` is not a kind of page the wiki's schema knows (%s); the graph draws it "
                                   "as other notes" % (fm.get("type"), ", ".join(sorted(known_types))),
                                   "A Knowledge page has a type the schema does not know"))
            carried = [k for k in ("party", "parties", "zone") if core.as_list(fm.get(k))]
            unreadable = False
            if suffix == ".md":
                named, unreadable = scan_frontmatter(text, ("party", "parties", "zone"))
                carried += [k for k in named if k not in carried]
            if carried:
                carried.sort(key=("party", "parties", "zone").index)
                out.append(core.Finding(core.ERROR, "knowledge", core.rel(ws, path),
                                   "carries %s; Knowledge holds published material, which carries nobody's confidence. "
                                   "Take the field out, or file the item in Meetings if it is a conversation"
                                   % " and ".join("`%s`" % k for k in carried),
                                   "A Knowledge page carries parties"))
            if unreadable:
                out.append(core.Finding(core.ERROR, "knowledge", core.rel(ws, path),
                                   "frontmatter the check cannot read plainly; Knowledge carries nobody's confidence. "
                                   "Write each key on a line of its own, unquoted and without tags, anchors or braces",
                                   "A Knowledge page has frontmatter the check cannot read"))
            for problem in ([] if is_faded(ws, path) else bad_dates(fm)):
                out.append(core.Finding(core.ERROR, "knowledge", core.rel(ws, path), problem,
                                   "A Knowledge page has a date in the wrong form"))
            for written, target in core.extract_links(text):
                explicit = "Meetings/" in target.replace("\\", "/") or target.startswith("obsidian:Meetings:")
                if not explicit and core.resolve(ws, path, target, kfiles):
                    continue  # the link lands inside Knowledge, which is where Obsidian looks first
                if core.resolve(ws, path, target, mfiles):
                    out.append(core.Finding(core.ERROR, "knowledge", core.rel(ws, path),
                                       "links %s, a Meetings page; Knowledge must not carry anyone's confidence" % written,
                                       "A Knowledge page links into Meetings"))
        if ws.quick:
            continue
        if beyond is None:
            beyond = core.quote_index(ws).common_beyond_knowledge
        heard = meeting_wording(ws, core.body_of(core.transcript_text(path, text)), beyond, path)
        if heard:
            more = " and %d more" % (len(heard) - 1) if len(heard) > 1 else ""
            noun = core.meeting_noun(ws, heard[0])
            out.append(core.Finding(core.WARNING, "knowledge", core.rel(ws, path),
                               "shares eight or more words in a row with %s %s%s; wording in Knowledge is common to "
                               "every side, so a conversation copied here crosses every wall. If the %s quoted "
                               "this published text, nothing needs changing" % (noun, heard[0].stem, more, noun),
                               "A Knowledge page repeats a Meetings question" if noun == "question"
                               else "A Knowledge page repeats a meeting"))
    return out


def name_status(data: str) -> Iterable[Tuple[Optional[str], str, str, Optional[str]]]:
    """(commit, status, path, renamed from) for each entry of git's
    `--name-status -z` output, from `log` (each commit opened by a line
    `\\x01<hash>`, as `--format=%x01%H` writes it) or from `diff` (no commit)."""
    tokens = data.split("\0")
    commit = None
    i = 0
    while i < len(tokens):
        token = tokens[i].lstrip("\n")
        i += 1
        if not token:
            continue
        if token.startswith("\x01"):
            commit = token[1:]
            continue
        if token[:1] in "RC" and i + 1 < len(tokens):
            yield commit, token, tokens[i + 1], tokens[i]
            i += 2
        elif i < len(tokens):
            yield commit, token, tokens[i], None
            i += 1


# What git stores for one file: whether it is a symbolic link, and the id of its content.
RawBlob = Tuple[bool, str]


def raw_events(data: Optional[bytes]) -> Iterable[Tuple[Optional[str], bool, str, str, Optional[str], RawBlob]]:
    """(commit, whether it has no parent, status, path, renamed from, what the
    file then was) for each entry of git's `--raw --no-abbrev -z` output, from
    `log -c` (each commit opened by `\\x01<hash> <parents>`) or from `diff` (no
    commit). An entry a merge made itself, unlike every parent, has one letter
    for each: gone is D, changed is M, and new is A."""
    tokens = (data or b"").decode("utf-8", "replace").split("\0")
    commit, first, i = None, False, 0
    while i < len(tokens):
        token = tokens[i].lstrip("\n")
        i += 1
        if token.startswith("\x01"):
            commit, _, parents = token[1:].partition(" ")
            first = not parents.strip()
            continue
        olds = len(token) - len(token.lstrip(":"))
        fields = token[olds:].split(" ")
        if not olds or len(fields) != 2 * olds + 3 or i >= len(tokens):
            continue
        status, blob, before = fields[-1], (fields[olds].startswith("12"), fields[2 * olds + 1]), None
        if olds > 1:
            status = "D" if "D" in status else "M" if set(status) & set("MT") else "A"
        elif status[:1] in "RC" and i + 1 < len(tokens):
            before = tokens[i] if status[0] == "R" else None
            status = status if before is not None else "A"
            i += 1
        yield commit, first, status, tokens[i], before, blob
        i += 1


def raw_now(top: Path, names: Iterable[str]) -> Dict[str, List[RawBlob]]:
    """What is on the disk now under each of `names` in the repository `top`,
    as git would store it: as it is, and with its line endings as git keeps
    them. A file with a `filter` of the user's own, an `ident` or a
    `working-tree-encoding` is read only as it is: each can make other content
    look the same. No entry for a name with no file there, one past a folder
    that is a link included; an empty list for one that cannot be read."""
    out: Dict[str, List[RawBlob]] = {}
    plain = []

    def ask(args: List[str], given: bytes) -> List[str]:
        try:
            res = subprocess.run(["git", *args], cwd=str(top), input=given, capture_output=True,
                                 timeout=60, env=core._git_env(top))
        except (OSError, subprocess.SubprocessError):
            return []
        return res.stdout.decode("utf-8", "replace").split("\0" if "-z" in args else None) if res.returncode == 0 else []

    for name in names:
        path = top / name
        try:
            if os.path.realpath(str(path.parent)) != str(path.parent) or not os.path.lexists(str(path)):
                continue
            if path.is_symlink():
                out[name] = [(True, sha) for sha in ask(["hash-object", "--stdin"], os.fsencode(os.readlink(str(path))))]
            elif path.is_file():
                out[name] = []
                if os.access(str(path), os.R_OK):
                    plain.append(name)
        except (OSError, ValueError):
            continue
    if plain:
        about = ask(["check-attr", "-z", "--stdin", "filter", "ident", "working-tree-encoding"],
                    "\0".join(plain).encode("utf-8") + b"\0")
        changed = {name for name, value in zip(about[0::3], about[2::3]) if value not in ("unspecified", "unset")}
        own = set(about[0::3]) - changed                # git changes the line endings of these at most
        for args, asked in ((["hash-object", "--no-filters", "--stdin-paths"], plain),
                            (["hash-object", "--stdin-paths"], [n for n in plain if n in own])):
            # Quoted as git quotes a path, so that one with a line break in it stays one line.
            given = "".join('"%s"\n' % "".join("\\%03o" % b if b < 32 or b in b'"\\' else chr(b) for b in n.encode("utf-8"))
                            for n in asked).encode("latin-1")
            shas = ask(args, given) if asked else []
            if len(shas) == len(asked):
                for name, sha in zip(asked, shas):
                    out[name].append((False, sha))
    return out


def check_raw(ws: core.Workspace) -> List[core.Finding]:
    """A raw record holds what it held at its first commit, unless the check
    settings accept a change (`raw-accepted`): then it holds what it held in
    that commit, and only a later change counts.

    The history says which records were ever changed; of those, one that is on
    the disk now with its first content is not reported, whatever happened in
    between (#1076). Where git cannot say what the first content was, it is.
    Line endings that git is set to convert (`text`, `core.autocrlf`) are not
    content: a record that differs in them alone is not reported.

    A rename that keeps the content byte for byte is not a change: a name heard
    wrong gets corrected, and a record moves with its page when the page fades
    or wakes. A rename that also changes the content is an edit, reported under
    the record's new name, and so is an earlier change to a record since moved."""
    out = []
    accepted = {k: v.strip() for k, v in ws.settings.get("raw-accepted", {}).items()
                if isinstance(v, str) and core.COMMIT_RE.fullmatch(v.strip())}     # a commit, never an option for git
    wikis = ws.root / "Wikis"
    if not wikis.is_dir():
        return out
    root = ws.root.resolve()
    tops: Dict[Path, Optional[Path]] = {}
    for wiki in core.visible_dirs(wikis):
        # One pathspec for each home, so that a move from one to another is
        # seen whole: a rename out of the pathspecs shows as a deletion.
        specs: Dict[Path, List[str]] = {}
        inbox = None
        for home in core.RAW_HOMES:
            folder = wiki / home
            where = (folder if folder.is_dir() else wiki).resolve()
            if where not in tops:
                top = core._git(["rev-parse", "--show-toplevel"], where)
                tops[where] = Path(top.strip()).resolve() if top else None
            top_path = tops[where]
            if top_path is None:
                continue  # not a git repository, or git is not installed: nothing to compare against
            if top_path != root and root not in top_path.parents:
                continue  # the repository belongs to something outside the workspace
            try:
                spec = (folder.resolve() if folder.is_dir() else where / home).relative_to(top_path).as_posix()
            except ValueError:
                continue
            specs.setdefault(top_path, []).append(spec)
            if home == "raw":
                inbox = (top_path, spec + "/inbox/")
        for top_path, paths in specs.items():
            waiting = inbox[1] if inbox and inbox[0] == top_path else None
            for name, how in sorted(raw_changes(ws, top_path, paths, waiting, accepted, out).items()):
                out.append(core.Finding(core.ERROR, "raw", core.rel(ws, top_path / name),
                                   "raw record %s after its first commit; restore it from git and correct the summary instead" % how,
                                   "A raw record in %s was %s" % (wiki.name, how)))
    return out


def raw_changes(ws: core.Workspace, top_path: Path, paths: List[str], waiting: Optional[str], accepted: Dict[str, str],
                out: List[core.Finding]) -> Dict[str, str]:
    """{record: "edited" or "deleted"} for the raw folders `paths` of one
    repository. `waiting` is its inbox, whose files are no records yet. An
    accepted commit that git does not know is added to `out`."""
    after: Dict[str, Optional[set]] = {}
    unknown = set()

    def settled(name: str, commit: Optional[str], change: bool) -> Optional[str]:
        """The accepted commit that settles what `commit` did to `name`: the
        check settings accept that record as it was in it, and `commit` is it
        or one before it."""
        ok = accepted.get(core.rel(ws, top_path / name)) if accepted else None
        if commit is None or not ok:
            return None
        if ok not in after:
            later = core._git(["rev-list", ok + "..HEAD"], top_path)
            after[ok] = set(later.split()) if later is not None else None
        if after[ok] is None and change and ok not in unknown:
            unknown.add(ok)
            out.append(core.Finding(core.WARNING, "raw", core.rel(ws, top_path / name),
                               "the check settings accept a change to it in commit %s, which git does not know" % ok,
                               "An accepted change names a commit git does not know"))
        return None if after[ok] is None or commit in after[ok] else ok

    # A record: `first`, its first content, None when git did not show it; `root`, whether that commit has no
    # parent; `born`, that commit, for a name no record had; `how` it changed, and `gone`, the last commit that
    # deleted it; `ok`, the accepted commit and the record's name in it.
    records: Dict[str, dict] = {}
    lost: List[Tuple[str, dict]] = []                # a deleted record whose name another one was moved to
    log = core._git_bytes(["log", "-z", "-M", "-c", "--reverse", "--diff-filter=ADMRT", "--raw", "--no-abbrev",
                      "--format=%x01%H %P", "--", *paths], top_path)
    # What is uncommitted, staged or not, against the last commit.
    diff = core._git_bytes(["diff", "HEAD", "-z", "-M", "--diff-filter=ADMRT", "--raw", "--no-abbrev", "--", *paths], top_path)
    # Oldest first, so that a change follows its record through every later move.
    for commit, root, status, name, before, blob in [*raw_events(log), *raw_events(diff)]:
        if before is not None and waiting and before.startswith(waiting):
            status, before = "A", None                  # filed out of the inbox: its first commit as a record
        elif before is not None and waiting and name.startswith(waiting):
            status, name, before = "D", before, None    # back in the inbox, where anything may be edited: no record
        if waiting and name.startswith(waiting):
            continue
        if before is not None:
            record = records.pop(before, None) or {}    # the record keeps its history under its new name
            if (records.get(name) or {}).get("how"):
                lost.append((name, records[name]))
            records[name] = record
        elif name in records:
            record = records[name]
        else:
            record = records[name] = {"born": commit, "first": blob if commit else None, "root": root} if status == "A" else {}
        changed = status not in ("A", "R100")
        ok = settled(name, commit, changed)
        if ok:
            record["ok"] = (ok, name)
        elif changed:
            record["how"] = "deleted" if status == "D" else "edited"
            if status == "D":
                record["gone"] = commit
    hurt = [(name, r, False) for name, r in records.items() if r.get("how")] + [(name, r, True) for name, r in lost]
    if not hurt:
        return {}

    def listed(*args: str) -> set:
        got = core._git_bytes(["ls-files", "-z", *args, "--", *paths], top_path) or b""
        return {n for n in got.decode("utf-8", "replace").split("\0") if n and not (waiting and n.startswith(waiting))}

    def as_accepted(ok: str, name: str) -> Optional[RawBlob]:
        for entry in (core._git_bytes(["ls-tree", "-z", ok, "--", name], top_path) or b"").decode("utf-8", "replace").split("\0"):
            about, _, path = entry.partition("\t")
            if path == name and len(about.split(" ")) == 3:
                return about.startswith("12"), about.split(" ")[2]
        return None                                     # not there in that commit: nothing to compare with

    shallow = (core._git(["rev-parse", "--is-shallow-repository"], top_path) or "").strip() != "false"
    for name, r, _ in hurt:
        if r.get("ok"):
            r["first"] = as_accepted(*r["ok"])
        elif shallow and r.get("root"):
            r["first"] = None                           # the history is cut there: what came before is not known
    # A file git neither holds nor would take in is no record, whatever it says.
    new = listed("--others", "--exclude-standard")
    held = {unicodedata.normalize("NFC", n) for n in listed("--cached") | new}
    now = raw_now(top_path, [name for name, _, other in hurt if not other and unicodedata.normalize("NFC", name) in held])
    changes: Dict[str, str] = {}
    missing = []
    for name, r, other in hurt:
        if other or name not in now:
            missing.append((name, r))
        elif r.get("first") is None:
            changes[name] = r["how"]
        elif r["first"] not in now[name]:
            changes[name] = "edited"
    if missing:
        # A record restored under another name: a file whose own first commit comes after the deletion, with the
        # deleted record's first content. Each one stands for one record: of two alike, one is still gone.
        wanted = {r["first"] for _, r in missing if r.get("first") and "gone" in r}
        young = {n: r["born"] for n, r in records.items() if "born" in r and (r["born"] is None or r["first"] in wanted)}
        young.update((n, None) for n in new if n not in records)
        there = raw_now(top_path, sorted(young)) if wanted else {}
        spare: Dict[RawBlob, List[str]] = {}
        for n in sorted(there):
            for blob in set(there[n]) & wanted:
                spare.setdefault(blob, []).append(n)
        follows: Dict[Tuple[Optional[str], Optional[str]], bool] = {}
        for name, r in sorted(missing, key=lambda x: x[0]):
            for n in spare.get(r.get("first"), []) if "gone" in r else []:
                pair = (r["gone"], young[n])
                if pair not in follows:
                    follows[pair] = pair[1] is None or pair[0] is not None and core._git_bytes(
                        ["merge-base", "--is-ancestor", *pair], top_path) is not None
                if follows[pair]:
                    for names in spare.values():
                        if n in names:
                            names.remove(n)
                    break
            else:
                changes.setdefault(name, "deleted")
    return changes


def check_generated(ws: core.Workspace) -> List[core.Finding]:
    """System/generated/ holds pages a tool rebuilds, such as the status page,
    which shows every zone at once. It must never enter the workspace's git
    history: the root repository ignores it, and nothing in it is tracked."""
    out = []
    folder = ws.root / Path(*core.GENERATED)
    if not (ws.root / ".git").exists():
        return out
    def git(*args):
        try:
            return subprocess.run(["git", "-C", str(ws.root), *args], capture_output=True, text=True, timeout=30,
                                  env=core._git_env(ws.root))
        except (OSError, subprocess.TimeoutExpired):
            return None
    tracked = git("ls-files", "--", "/".join(core.GENERATED))
    for line in (tracked.stdout.splitlines() if tracked and tracked.returncode == 0 else []):
        out.append(core.Finding(core.ERROR, "generated", line,
                           "generated output is committed; run `git rm --cached` on it and let the .gitignore keep it out",
                           "A generated file is in the workspace history"))
    probe = "/".join(core.GENERATED) + "/probe.html"
    ignored = git("check-ignore", "-q", "--no-index", probe)
    if folder.is_dir() and ignored is not None and ignored.returncode == 1:
        out.append(core.Finding(core.WARNING, "generated", ".gitignore",
                           "the root repository does not ignore System/generated/; add that line to .gitignore",
                           "The generated folder is not ignored"))
    return out


RECALL_FILE_RE = re.compile(r"(?:^|/)(?:\.recall\.sqlite[^/]*|\.sessions/.*)$")


def check_recall(ws: core.Workspace) -> List[core.Finding]:
    """Recall's search indexes (`.recall.sqlite*`) are a cache, and the
    sessions it extracts (`.sessions/`) are private to this Mac (#341). Neither
    may be staged or committed in any repository of the workspace: the root's,
    a zone's, or the wikis'."""
    out = []
    repos = [ws.root] + list(ws.zones)
    wikis = ws.root / "Wikis"
    repos += [wikis] + (sorted(p for p in wikis.iterdir() if p.is_dir()) if wikis.is_dir() else [])
    for repo in repos:
        if not (repo / ".git").exists():
            continue
        try:
            r = subprocess.run(["git", "-C", str(repo), "ls-files", "-z"], capture_output=True, text=True, timeout=60,
                               env=core._git_env(repo))
        except (OSError, subprocess.TimeoutExpired):
            continue
        if r.returncode != 0:
            continue
        for name in r.stdout.split("\0"):
            if name and RECALL_FILE_RE.search(name):
                path = (repo / name).relative_to(ws.root).as_posix() if repo != ws.root else name
                out.append(core.Finding(core.ERROR, "recall", path,
                                   "a search index or an extracted session is staged or committed; run `git rm --cached` "
                                   "on it and let the .gitignore keep it out",
                                   "A Recall index or session file is in the workspace history"))
    return out


def check_preferences(ws: core.Workspace) -> List[core.Finding]:
    """The choices made once and kept -- each zone's colour and icon, and how
    a thread opens -- are saved in the settings file, which is committed with
    the workspace. That is what carries them through a rebuild of
    System/generated/, which is never committed, and through a workspace
    restored from its own history. A settings file left out of git loses
    them."""
    out = []
    if not (ws.root / core.PREFERENCES_FILE).is_file() or not (ws.root / ".git").exists():
        return out
    try:
        tracked = subprocess.run(["git", "-C", str(ws.root), "ls-files", "--", core.PREFERENCES_FILE],
                                 capture_output=True, text=True, timeout=30, env=core._git_env(ws.root))
    except (OSError, subprocess.TimeoutExpired):
        return out
    if tracked.returncode == 0 and not tracked.stdout.strip():
        out.append(core.Finding(core.WARNING, "preferences", core.PREFERENCES_FILE,
                           "the choices kept here are not in the workspace's history, so a restore loses them; "
                           "`git add` it and commit it",
                           "The settings file is not committed"))
    return out


# The review record, System/nurture-review.md (#258): the nurture skill's
# guided review keeps its decisions there, in the root repository, which no
# wall hook checks. So each cell is one of a fixed few, and nothing in it can
# carry a file name, an answer or a reason in someone's words.
REVIEW_RECORD = "System/nurture-review.md"
REVIEW_KEY_RE = re.compile(r"^[0-9a-f]{12}$")            # nurture.py's key for a finding
REVIEW_TOOLS = ("check.py", "wiki_lint.py", "drift.py", "fade.py")
REVIEW_SOURCES = REVIEW_TOOLS + ("audit",)
REVIEW_DECISION_RE = re.compile(r"^(?:fixed [0-9a-f]{7,40}|answered|deferred to \d{4}-\d{2}-\d{2}|skipped|source failed)$")
REVIEW_REASONS = ("another session holds the file", "waiting on someone", "needs the user's own records",
                  "source did not run", "not now")
REVIEW_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
REVIEW_COUNTS = ("fixed", "answered", "deferred")       # the frontmatter's counts, which the status page shows


def check_review(ws: core.Workspace) -> List[core.Finding]:
    """Each row of the review record's table is an Id that is a key from
    `nurture.py --json`, or the tool's name for a source that did not run; a
    Source of tool names; a Decision and a Reason from the fixed sets; and a
    date; and in the frontmatter, `fixed`, `answered` and `deferred`, where
    given, are whole numbers. A finding names the row and the column, or the
    key, never what the cell says."""
    out = []
    text = core.read_text(ws.root / REVIEW_RECORD)
    if text is None:
        return out
    fm = core.parse_frontmatter_text(text)
    for key in REVIEW_COUNTS:
        if key in fm and fm[key] not in (None, "") and not re.fullmatch(r"\d+", str(fm[key]).strip(), re.ASCII):
            out.append(core.Finding(core.WARNING, "review", REVIEW_RECORD,
                               "`%s` in the frontmatter is not a whole number; it counts decisions and holds "
                               "nothing else" % key, "A count in the review record is not a number"))
    row = 0
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if cells and (cells[0] == "Id" or set("".join(cells)) <= set("-: ")):
            continue                                   # the header and the line under it
        row += 1
        wrong = []
        if len(cells) != 5:
            wrong.append("does not have the five columns Id, Source, Decision, Reason and Date")
        else:
            key, source, decision, reason, date = cells
            failed = decision == "source failed"
            if not (key in REVIEW_TOOLS if failed else REVIEW_KEY_RE.match(key)):
                wrong.append("has an Id that is not a key from `nurture.py --json`"
                             + (", nor the name of the tool that did not run" if failed else ""))
            if not all(s.strip() in REVIEW_SOURCES for s in source.split(",")):
                wrong.append("has a Source that is not %s" % ", ".join(REVIEW_SOURCES))
            if not REVIEW_DECISION_RE.match(decision):
                wrong.append("has a Decision that is not fixed and a commit, answered, deferred to a date, "
                             "skipped or source failed")
            if reason and reason not in REVIEW_REASONS:
                wrong.append("has a Reason that is not one of the skill's own")
            if not REVIEW_DATE_RE.match(date):
                wrong.append("has a Date not written YYYY-MM-DD")
        for problem in wrong:
            out.append(core.Finding(core.WARNING, "review", REVIEW_RECORD,
                               "row %d %s; the record holds keys and fixed words only, and an answer goes into "
                               "the files it changes" % (row, problem),
                               "A row of the review record is outside its fixed form"))
    return out


def check_updates(ws: core.Workspace) -> List[core.Finding]:
    """An update leaves Garrick's newer version of a file you changed beside it,
    as `<name>.new`, for you and your assistant to merge. Until then the file
    keeps the older version's wording. Only files Garrick ships can have one:
    those the version stamp lists, and System/rules.md. A stamp with no list,
    from before 0.4.0 and not yet updated, means walking the workspace."""
    out = []
    stamp_path = ws.root.joinpath(*core.VERSION_STAMP)
    stamp = core.read_version(ws.root)
    if stamp_path.is_file() and not stamp:
        out.append(core.Finding(core.WARNING, "updates", "/".join(core.VERSION_STAMP),
                           "does not read as JSON; `check.py --version` cannot say which Garrick this is, and an "
                           "update cannot tell your changes from Garrick's",
                           "The version stamp cannot be read"))
    files = stamp.get("files")
    if isinstance(files, dict):
        # Garrick's own code is changed in Garrick, never here: an update
        # would find the change and leave its newer version beside it.
        prefixes = ws.settings.get("as-shipped", AS_SHIPPED)
        for path, want in sorted(files.items()):
            if not isinstance(want, str) or not any(path.startswith(p) for p in prefixes):
                continue
            here = ws.root / path
            try:
                have = core.fingerprint(here) if here.is_file() else None
            except OSError:
                have = None
            if have is None:
                out.append(core.Finding(core.WARNING, "updates", path,
                                   "is missing; it is Garrick's, so take it back from an update",
                                   "A file Garrick ships is missing"))
            elif have != want:
                out.append(core.Finding(core.WARNING, "updates", path,
                                   "differs from what Garrick shipped; it is Garrick's, so change it in Garrick instead, "
                                   "or the next update leaves its version beside yours as .new",
                                   "A file Garrick ships was changed here"))
    if isinstance(files, dict):
        candidates = sorted(set(files) | {"System/rules.md"})
    else:
        candidates = sorted(core.rel(ws, new.with_suffix("")) for new in core.walk_files(ws.root)
                            if new.suffix == ".new" and new.with_suffix("").is_file())
    for path in candidates:
        if (ws.root / (path + ".new")).is_file():
            out.append(core.Finding(core.WARNING, "updates", path + ".new",
                               "Garrick's newer %s waits to be merged into yours; merge it, then delete the .new "
                               "(say \"update Garrick\")" % path,
                               "An update left a file to merge"))
    # Garrick's lines in a .gitignore sit between its markers, and an update
    # replaces them: a line changed there is lost at the next one. A file with
    # no block yet gets one from the next update, its own lines kept.
    for path, lines in sorted(core.garrick_ignores([z.name for z in ws.zones]).items()):
        try:
            text = (ws.root / path).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        inside = core.ignore_parts(text)[1]
        if inside is not None and [x.rstrip() for x in inside] != lines.rstrip("\n").splitlines():
            out.append(core.Finding(core.WARNING, "updates", path,
                               "the lines between Garrick's markers differ from what Garrick ships, and the next "
                               "update puts Garrick's back; move your own lines outside the markers",
                               "A .gitignore has changes inside Garrick's block"))
    return out


def check_connector_tools(ws: core.Workspace) -> List[core.Finding]:
    """A service the assistant used whose results are not checked yet, only while the check on reads is On (#614, #1070): off,
    or on trial, nothing is said, because nothing is held back. A service Garrick knows as holding nobody's messages
    (known_services.py), or one on either list in the settings, is not named; one that waits for the user's answer in Settings
    is, by its plain name. The read guard notes the name of each connector tool it sees, and nothing else about the call. The
    tools of one service make one warning. A settings file that cannot be read counts as On, as the guard counts it."""
    if core.settings_readable(ws.root) and core.read_guard_mode(ws.root) != "enforce":
        return []
    try:
        seen = json.loads((core.read_guard_dir() / "tools-seen.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if not isinstance(seen, dict):
        return []
    try:
        from known_services import kind
    except ImportError:                 # a workspace half updated: every service is asked about, none is taken as known
        def kind(name):
            return ""
    listed = core.connector_patterns(ws.root) + core.connector_skips(ws.root)
    services: Dict[str, str] = {}
    for name in sorted(seen):
        if isinstance(name, str) and not core.tool_matches(listed, name):
            service = core.service_name(name) or name
            if kind(service) != "leave":
                services.setdefault(service.casefold(), service)
    return [core.Finding(core.WARNING, "connectors", "System/garrick-settings.json",
                    "%s is not checked against the walls yet. Say whether it holds your mail, calendar or messages in Settings › "
                    "Walls › Keep zones apart when reading" % service,
                    "a service the assistant used is not checked against the walls yet", token=service)
            for service in services.values()]


# --------------------------------------------------------------------------- guard hooks (#685)
GUARD_NAMES = {"zone_guard.py": "the zone guard", "read_guard.py": "the read guard"}
GUARD_SETTINGS = (".claude/settings.json", ".codex/hooks.json")


def hook_path(word: str) -> Optional[str]:
    """The full path a hook command word names, or None. One reader of a hook path, written alike in settings_guard.py,
    update.py, read_guard.py and here (the hooks stay self-contained: #670, #685): the shell's `$HOME`, `${HOME}` and `~`
    expand, any other variable the same way, and a word that is still not a full path is dropped."""
    path = os.path.expanduser(os.path.expandvars(word))
    return path if os.path.isabs(path) else None


def hook_word(word: str) -> Optional[str]:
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


def guard_shown(word: str) -> str:
    """A hook path as the settings write it, with the home folder as `~` and a variable by its name, never its value: as
    settings_guard.shown_path and update.shown_path show it, printable and at most 200 characters."""
    word = "".join(c for c in word if c.isprintable())
    for var in ("$HOME", "${HOME}"):
        if word == var or word.startswith(var + "/"):
            return ("~" + word[len(var):])[:200]
    home = str(Path.home())
    if "$" not in word and home not in ("", "/") and (word == home or word.startswith(home + "/")):
        return ("~" + word[len(home):])[:200]
    return word[:200]


def guard_words(home: Path) -> List[str]:
    """The words of each hook `command` in the assistants' settings that name the zone guard or the read guard, once each, in
    the order found. Only a hook's command names a hook; a settings file that does not read names none."""
    out: List[str] = []

    def walk(node, depth=0):
        if depth > 64:
            return
        if isinstance(node, dict):
            command = node.get("command")
            if isinstance(command, str):
                try:
                    words = shlex.split(command)
                except ValueError:
                    words = command.split()
                for w in words:
                    w = hook_word(w) if posixpath.basename(w) in GUARD_NAMES else None
                    if w and posixpath.basename(w) in GUARD_NAMES and w not in out:
                        out.append(w)
            for value in node.values():
                walk(value, depth + 1)
        elif isinstance(node, list):
            for value in node:
                walk(value, depth + 1)

    for rel_ in GUARD_SETTINGS:
        try:
            walk(json.loads((home / rel_).read_text(encoding="utf-8")))
        except (OSError, ValueError, UnicodeDecodeError, RecursionError):
            continue
    return out


def check_guard_hooks(ws: core.Workspace) -> List[core.Finding]:
    """Each guard hook the assistants' settings name, the zone guard or the read guard, that is not this release's (#685): a
    file with other bytes ("another version"), a path inside the workspace, which the update never refreshes, and a path
    that does not exist, where the assistant runs no guard at all. Quiet when no assistant registers a guard: the guard is
    optional. Names each path as the settings write it, with the home folder as `~`, and nothing else from the settings."""
    out: List[core.Finding] = []
    root = Path(os.path.abspath(str(ws.root)))
    for word in guard_words(Path.home()):
        name = posixpath.basename(word)
        what, shown = GUARD_NAMES[name], guard_shown(word)
        full = hook_path(word)
        path = Path(os.path.abspath(full)) if full else None
        if path is not None and (path == root or root in path.parents):
            out.append(core.Finding(core.WARNING, "guard-hooks", shown,
                               "your assistant runs %s from %s, inside the workspace, where the update never refreshes it. %s"
                               % (what, shown, core.GUARD_FIX_POINT),
                               "%s runs from inside the workspace" % what.capitalize()))
            continue
        if path is None:
            out.append(core.Finding(core.WARNING, "guard-hooks", shown,
                               "your assistant names %s as %s, which is not a full path, so the check cannot tell which file "
                               "it runs. %s" % (what, shown, core.GUARD_FIX_POINT),
                               "%s your assistant names is not a full path" % what.capitalize()))
            continue
        data = None
        if path is not None:
            try:
                data = path.read_bytes() if path.is_file() else None
            except OSError:
                data = None
        if data is None:
            out.append(core.Finding(core.WARNING, "guard-hooks", shown,
                               "your assistant names %s at %s, a path that does not exist, so it runs no guard at all. %s"
                               % (what, shown, core.GUARD_FIX_POINT),
                               "%s your assistant names is not there" % what.capitalize()))
            continue
        if hashlib.sha256(data).hexdigest() != core.GUARD_RELEASE[name]:
            out.append(core.Finding(core.WARNING, "guard-hooks", shown,
                               "your assistant runs %s from %s, another version than this release's. %s"
                               % (what, shown, core.GUARD_FIX_REPLACE),
                               "%s your assistant runs is another version" % what.capitalize()))
    return out


# --------------------------------------------------------------------------- machines (#612)

# What a sync tool leaves beside a file both machines changed.
SYNCTHING_CONFLICT_RE = re.compile(r"\.sync-conflict-")
DROPBOX_CONFLICT_RE = re.compile(r" \([^()]*conflicted copy[^()]*\)", re.I)
SERVER_PATH_FILE = ("System", "generated", "server-path.json")     # the server's path, for the roaming copy to compare: a file the sync carries
CONFLICT_SHOWN = 5                                              # file names a finding lists, per place


def _machine():
    """tools/machine.py, or None when it is not beside this file."""
    try:
        import machine
        return machine
    except Exception:
        return None


def conflict_copy(name: str, machines: set) -> bool:
    """Whether a file's name is a sync conflict copy: Syncthing's `*.sync-conflict-*`, Dropbox's `* (… conflicted
    copy …)*`, OneDrive's `<name>-<machine>.<ext>` where <machine> is a machine name machine.json knows."""
    if SYNCTHING_CONFLICT_RE.search(name) or DROPBOX_CONFLICT_RE.search(name):
        return True
    stem = name.rsplit(".", 1)[0] if "." in name.strip(".") else name
    return any(stem.casefold().endswith("-" + m) and len(stem) > len(m) + 1 for m in machines)


def conflict_copies(root: Path, machines: set) -> Dict[str, List[str]]:
    """{place: [workspace-relative names]} of every conflict copy under `root`, by the zone, the wiki or the workspace
    it is in. Links are not followed: a share is somebody else's folder. .git is read for its names, but not objects/."""
    found: Dict[str, List[str]] = {}
    for top, dirs, files in os.walk(str(root)):
        here = Path(top)
        dirs[:] = sorted(d for d in dirs if d not in core.SKIP_DIRS - {".git"} and not (here.name == ".git" and d == "objects")
                         and not (here / d).is_symlink())
        for f in sorted(files):
            if not conflict_copy(f, machines):
                continue
            path = (here / f).relative_to(root)
            parts = path.parts
            place = "/".join(parts[:2]) if len(parts) > 2 and parts[0] in ("Zones", "Wikis") else "the workspace"
            found.setdefault(place, []).append(path.as_posix())
    return found


def launchd_labels() -> List[str]:
    """The launchd agents loaded for this user that are Garrick's: a label that starts `garrick.`, or the label of a
    plist in ~/Library/LaunchAgents that runs job.py. [] where there is no launchctl."""
    import plistlib
    import subprocess as sp
    try:
        done = sp.run(["launchctl", "list"], capture_output=True, text=True, timeout=20)
    except (OSError, sp.SubprocessError):
        return []
    if done.returncode != 0:
        return []
    loaded = [line.split("\t")[-1].strip() for line in done.stdout.splitlines()[1:] if line.strip()]
    ours = set()
    folder = Path(os.environ.get("HOME") or os.path.expanduser("~")) / "Library" / "LaunchAgents"
    for plist in sorted(folder.glob("*.plist")) if folder.is_dir() else []:
        try:
            data = plistlib.loads(plist.read_bytes())
            if any(str(a).endswith("job.py") for a in data.get("ProgramArguments", [])) and isinstance(data.get("Label"), str):
                ours.add(data["Label"])
        except Exception:
            continue
    return sorted(l for l in loaded if l.startswith("garrick.") or l in ours)


def check_home_setting(ws: core.Workspace) -> List[core.Finding]:
    """The Garrick App opens on the full page only (#503). A `"home"` key left in the settings file does nothing:
    one warning, with the fix. `update.py` takes the key out."""
    if "home" not in core.read_settings(ws.root):
        return []
    return [core.Finding(core.WARNING, "home", "System/garrick-settings.json",
                    "holds a `home` setting. The Garrick App opens on the full page only and no longer reads it; "
                    "delete the line, or run the update, which takes it out",
                    "a setting the Garrick App no longer reads")]


NIGHTLY_JOB, SESSIONS_JOB = "garrick.gr-nightly", "garrick.gr-sessions"


def two_night_jobs(ws: core.Workspace) -> List[core.Finding]:
    """One warning when this machine has loaded both the nightly job and the one for a second computer (#974), which runs
    two of its steps. launchd is asked only where the workspace has the jobs extra."""
    if not (ws.root / "System" / "jobs" / "nightly.py").is_file():
        return []
    loaded = launchd_labels()
    if NIGHTLY_JOB not in loaded or SESSIONS_JOB not in loaded:
        return []
    return [core.Finding(core.WARNING, "machines", "this machine",
                    "has both %s and %s loaded, so the time record and the saved sessions are made twice each night: the "
                    "nightly job does that work already. %s is for a second computer that does not run the nightly job. Unload "
                    "it here with `launchctl bootout gui/$(id -u)/%s`, and take its plist out of ~/Library/LaunchAgents"
                    % (NIGHTLY_JOB, SESSIONS_JOB, SESSIONS_JOB, SESSIONS_JOB),
                    "two jobs on this machine save the same sessions each night")]


def server_quiet(ws: core.Workspace) -> List[core.Finding]:
    """On a laptop copy, one warning when the home server left no sign of life for longer than the limit, or when its sign says nothing
    (#931): server_sign.py's words, the same as the status page's and the notice's. It reads one small file."""
    try:
        import server_sign
        sign = server_sign.read(ws.root)
        old, unknown = server_sign.said(sign), server_sign.unknown(sign)
        limit = server_sign.hours(sign["limit"]) if old else ""
    except Exception:
        return []
    if old:
        return [core.Finding(core.WARNING, "machines", "this machine",
                        "%s, and this computer allows %s. The server may have stopped, or the sync between the two may have. Look at the "
                        "server first, then at the sync. For a planned stop, silence this with `python3 System/tools/machine.py set "
                        "--role roaming --server-silent-until YYYY-MM-DD`" % (old, limit), old)]
    if unknown:
        return [core.Finding(core.WARNING, "machines", "this machine",
                        "%s, so nothing here says whether the home server runs. The next sign replaces it. If this stays, look at the "
                        "clocks of the two computers and at the sync" % unknown, "the home server's last sign says nothing")]
    return []


def check_machines(ws: core.Workspace) -> List[core.Finding]:
    """What the machine's role asks of the workspace (#612). On `solo`, the default, only whether two jobs do the same
    work: no file is read but machine.json, and no other finding is made."""
    mach = _machine()
    if mach is None:
        return []
    record = mach.read()
    role = record["role"]
    out: List[core.Finding] = two_night_jobs(ws) if role != "roaming" else []        # there, each loaded job is an error of its own
    if role == "solo":
        return out
    local = str(ws.root.resolve())
    if role == "server":
        for place, names in sorted(conflict_copies(ws.root, mach.known_names()).items()):
            shown = ", ".join(names[:CONFLICT_SHOWN]) + (" and %d more" % (len(names) - CONFLICT_SHOWN) if len(names) > CONFLICT_SHOWN else "")
            out.append(core.Finding(core.WARNING, "machines", place,
                               "holds %d sync conflict cop%s: %s. Both machines changed one file; keep the right one and delete the other"
                               % (len(names), "y" if len(names) == 1 else "ies", shown),
                               "the sync left conflict copies in the workspace"))
        recorded = ws.root.joinpath(*SERVER_PATH_FILE)
        try:
            same = json.loads(recorded.read_text(encoding="utf-8")).get("path") == local
        except (OSError, ValueError, AttributeError):
            same = False
        if not same:
            try:
                recorded.parent.mkdir(parents=True, exist_ok=True)
                recorded.write_text(json.dumps({"path": local, "machine": record["name"]}) + "\n", encoding="utf-8")
            except OSError:
                pass
    if role == "roaming":
        try:
            theirs = json.loads(ws.root.joinpath(*SERVER_PATH_FILE).read_text(encoding="utf-8")).get("path")
        except (OSError, ValueError, AttributeError):
            theirs = None
        if isinstance(theirs, str) and theirs and theirs != local:
            out.append(core.Finding(core.WARNING, "machines", "System/generated/server-path.json",
                               "says the server's workspace is at %s, and this copy is at %s. Hooks, memory folders and links "
                               "hold absolute paths, so the copy must sit at the same path" % (theirs, local),
                               "the workspace is at another path on this machine than on the server"))
        for label in launchd_labels():
            out.append(core.Finding(core.ERROR, "machines", "this machine",
                               "has the launchd agent %s loaded. A roaming machine runs no jobs: the server does, and two "
                               "machines running one job commit twice into a folder a sync is writing. Unload it with "
                               "`launchctl bootout gui/$(id -u)/%s`" % (label, label),
                               "a scheduled job is loaded on a roaming machine"))
        out += server_quiet(ws)
    recorded_here = record["workspace"]
    if recorded_here and os.path.realpath(recorded_here) != local:
        out.append(core.Finding(core.WARNING, "machines", "~/.config/garrick/machine.json",
                           "records the workspace at %s, and this one is at %s" % (recorded_here, local),
                           "the workspace is at another path than machine.json records"))
    return out


# ---------------------------------------------------------------------------
# Extras health (#872). Each extra's manifest, extras/<name>/extra.json, says how
# to tell that it works, so an extra needs no check code of its own. The
# manifests are read through extra_manifest.py beside this file, which finds
# them in two places only: the extra's own copy in the workspace and the Garrick
# kept outside it. Only for a workspace the setup skill has set up on this Mac
# (System/setup.md), as check_outside_parts reads the home folder. A command
# check runs a script in the extra's own folder with this Python, no shell and a
# time limit; a network check runs only when GARRICK_EXTRAS_NETWORK=1. One
# warning for each health check that failed. check.py adds the checks to its
# lists, before the home setting, which stays last.
# ---------------------------------------------------------------------------

def _extras_runner(args: List[str], timeout: int) -> Optional[subprocess.CompletedProcess]:
    """Run one program for a health check, with no shell, no input and its time limit. launchctl is the system's own in the
    account's own home, never the first on PATH; in a test's home, the one on PATH, so a test's fake answers (as _outside_run)."""
    if args and args[0] == "launchctl":
        args = ["/bin/launchctl" if _outside_own_home() else (shutil.which("launchctl") or "/bin/launchctl")] + list(args[1:])
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def check_extras(ws: core.Workspace) -> List[core.Finding]:
    """Warn for each health check an installed extra fails, as its manifest declares it."""
    if not (ws.root / "System" / "setup.md").is_file():
        return []
    try:
        import extra_manifest
    except ImportError:
        return []
    home = Path.home()
    cx = extra_manifest.Context(ws.root, home, run=True, runner=_extras_runner)
    out: List[core.Finding] = []
    for name, (path, m) in sorted(extra_manifest.found(ws.root, home).items()):
        result = extra_manifest.evaluate(m, path, cx)
        try:
            shown = path.relative_to(ws.root).as_posix()
        except ValueError:
            shown = "~/" + path.relative_to(home).as_posix() if home in path.parents else str(path)
        for what in result["failed"]:
            out.append(core.Finding(core.WARNING, "extras", shown,
                               "%s is installed, but this is not so: %s. Its page says how to set it up: %s" % (m["title"], what, m["page"]),
                               "%s is not working" % m["title"], token="%s: %s" % (name, what)))
    return out


def check_app_behind(ws: core.Workspace) -> List[core.Finding]:
    """A warning when an installed Garrick.app of this workspace is older than the code in System/status/app/ (#933),
    such as on a second computer that got the files by a sync tool. app_hash.py holds the one definition of the hash
    and of the mismatch; this check only reports its line, with the command to run."""
    if not ws.root.joinpath("System", "status", "app", "make-app.sh").is_file():
        return []
    try:
        import app_hash
        said = app_hash.app_behind(ws.root, core.APP_FOLDERS)
    except Exception:
        return []
    if not said:
        return []
    return [core.Finding(core.WARNING, "extras", "System/status/app", said, "Garrick.app is older than its code")]
