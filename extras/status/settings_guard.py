#!/usr/bin/env python3
"""settings_guard.py: Settings › This machine, and the Read guard block in Settings › Walls (#621).

Two features that 0.73.0 shipped could only be set by hand: the role of a computer (#612) and the read guard with its
connector filter (#613, #614). Both are set here, in the app, with no terminal and no file edit:

- *This machine* shows the role in words, **One computer**, **Home server** or **Laptop copy**, and the server's name for a
  laptop copy. *Change…* opens a dialog with the three choices, each explained, says what changes on this computer and asks
  for a yes before anything is sent.
- The *Read guard* block has four rows: Off, Watch only or On; Refuse or Ask me across a wall; the mail and calendar tools
  the filter checks; and the tools with nothing to check. Under Watch only it says what the log holds: what the guard would
  have stopped in the last 7 days, one line for each zone, since no count adds two zones.

The words are the ones the docs use. The explanations are the issue's, word for word. This file builds markup and reads;
it writes nothing: the page's two verbs, `machine-role` and `read-guard`, do (page_action.py). Standard library only.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import html
import importlib.util
import json
import os
import re
import shlex
import sys
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

HERE = Path(__file__).resolve().parent
WINDOW_DAYS = 7
LIST_MAX = 50           # the most a list in Show names, newest first

# The three roles in the words a person reads, and what each is, word for word as the help says it.
ROLE_WORDS = (("solo", "One computer"), ("server", "Home server"), ("roaming", "Laptop copy"))
ROLE_TEXT = {
    "solo": "Everything happens here: your sessions, the nightly jobs and your Todo lists.",
    "server": "This computer is always on and holds the real workspace. The nightly jobs run here, and it applies the ticks "
              "your laptop sends.",
    "roaming": "This computer keeps a copy that only receives. You can read everything, even with no network. A tick on a "
               "Todo list waits until the home server applies it. Nightly jobs do not run here.",
}
MACHINE_TEXT = ("Most people use Garrick on one computer and can leave this as it is. Change it only if your workspace lives "
                "on a computer that stays on at home and a laptop keeps a copy of it. This setting stays on this computer, "
                "so the other computer keeps its own.")
# What the dialog says will change on this computer, for the choice made, before the yes.
ROLE_CHANGES = {
    "solo": "This computer works on its own again. Its sessions, jobs and Todo lists all run here.",
    "server": "This computer becomes the home server. Its nightly jobs keep running, and it applies the ticks a laptop sends. "
              "Set up the sync so the laptop receives the workspace from here.",
    "roaming": "This computer stops writing in the workspace. You can still read everything, ticks wait for the home server, "
               "and nightly jobs stop running here.",
}
ROLE_FOOT = "This changes this computer only. Nothing in your workspace changes, and the other computer keeps its own role."

GUARD_TEXT = {
    "readguard": "Walls already stop your assistant from writing one zone's material into another. The read guard does the "
                 "same for reading. In a session for one project, it stops the assistant from opening notes, meetings and "
                 "mail that sit behind another wall.",
    "rg-mode": "Watch lets every read through and keeps a list of what it would have stopped. Start with it for a week "
               "and look at the list. When the list holds nothing you needed, choose On, and those reads are stopped.",
    "rg-cross": "Refuse stops every read across a wall, with no question. Ask me asks you each time, so you can allow one "
                "read for one session.",
    "rg-tools": "A mail or calendar search can return messages from every part of your life in one list. Before your "
                "assistant sees the list, Garrick removes what belongs behind another wall. These are the tools it checks. "
                "Add one when you connect a new mail or calendar service.",
    "rg-skip": "Tools that return nothing tied to a person or a company, such as a weather service. Garrick does not check "
               "them and does not warn you about them.",
    "rg-services": "A mail or calendar search can return messages from every zone. Garrick takes out what sits behind another "
                   "wall before your assistant sees it.",
}
CODEX_LINE = "Codex cannot have its mail and calendar results checked. Only the instructions keep them apart."
UNREADABLE = ("Garrick cannot read your settings file. The mail and calendar check treats the read guard as On until it reads "
              "again.")
CODEX_TRUST = "Codex runs the read guard only after you trust it in its hooks screen, and again after each change you make here."
MODES = (("off", "Off"), ("warn", "Watch only"), ("enforce", "On"))
CROSS = (("deny", "Refuse"), ("ask", "Ask me"))
CANNOT = {
    "parties": "Garrick cannot read the list of parties it matches addresses against, so the mail and calendar check cannot run.",
    "intake": "A part of Garrick that matches addresses is missing, so the mail and calendar check cannot run. Update Garrick.",
}
CANNOT_NEXT = {
    "off": "",
    "warn": " Watch only lets every result through, and notes that it could not decide.",
    "enforce": " While the read guard is On, every result from those tools is held back.",
}


def esc(text) -> str:
    return html.escape(str(text), quote=True)


# ---------------------------------------------------------------------------------------------------- connected services (#683)
# One line for each connected service, by its plain name: each service on either list, and each one the assistant used that
# is on neither. The page never shows a pattern: Check it puts `mcp__<Service>__*` and `mcp__claude_ai_<Service>__*` on `connector-tools`, Leave it on
# `connector-tools-skip`, and a pattern written by hand keeps its own line, named from it. The settings keep their format.
SERVICE_CHOICES = (("check", "Check it", "It returns mail, events or messages."),
                   ("leave", "Leave it", "It returns nothing about people."))
NOT_DECIDED = "Not decided"
EVERY_SERVICE = "Every connected service"          # the line of a pattern that names no service, such as one of wildcards only
SERVICE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9 _-]{0,59}")
# Names whose pattern would match every connected tool, or every tool of one assistant: refused, as a list refuses `*`.
TOO_WIDE = {"mcp", "claude", "claudeai", "claude ai", "ai"}


class ServiceRefused(ValueError):
    """A service's choice that is not saved, with the sentence that says why."""


def service_patterns(name: str) -> List[str]:
    """The two patterns Check it or Leave it writes for a service, its spaces as underscores: `mcp__<Service>__*` and
    `mcp__claude_ai_<Service>__*`. Each names the whole server part of a tool's name, so "mail" never takes in Gmail's tools
    nor "Chat" Google Chat's, whether or not they were seen yet. `garrick_lib.service_name()` reads both back as <Service>."""
    part = "_".join(str(name).split())
    return ["mcp__%s__*" % part, "mcp__claude_ai_%s__*" % part]


SERVICE_MIN = 3                      # the fewest letters or digits a name a pattern is built from may have
CLAUDE_PREFIX = "claude_ai"          # a name inside it would take in every tool of one assistant's connectors


def seen_tools(lib) -> List[str]:
    """The names of the connector tools the read guard noted, from its own folder. [] when there is none, or it does not read."""
    try:
        seen = json.loads((Path(lib.read_guard_dir()) / "tools-seen.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, AttributeError):
        return []
    return sorted(k for k in seen if isinstance(k, str) and k.startswith("mcp__")) if isinstance(seen, dict) else []


def service_lines(tools: List[str], skip: List[str], seen: List[str], name_of: Callable[[str], str],
                  matches: Callable[[List[str], str], bool]) -> List[dict]:
    """The lines of Connected services, in order: one for each name the two lists give, then one for each service the
    assistant used that no pattern matches. Each is {"name", "choice", "patterns", "unmatched"}: `choice` is `check`, `leave` or
    "" (Not decided), `patterns` the stored patterns the line stands for. A name on both lists is Check it, since the filter
    checks it. A tool no pattern matches, of a service that has a line, makes that line Not decided: the check warns about it."""
    lines: Dict[str, dict] = {}
    for choice, patterns in (("check", tools), ("leave", skip)):
        for pattern in patterns:
            name = name_of(pattern) or EVERY_SERVICE        # a pattern of wildcards only names no service: its line says so
            line = lines.setdefault(name.casefold(), {"name": name, "choice": choice, "patterns": [], "unmatched": False})
            if choice == "check":
                line["choice"] = "check"
            if pattern not in line["patterns"]:
                line["patterns"].append(pattern)
    for tool in seen:
        if matches(list(tools) + list(skip), tool):
            continue
        name = name_of(tool)
        if not name:
            continue
        line = lines.setdefault(name.casefold(), {"name": name, "choice": "", "patterns": [], "unmatched": False})
        line["choice"], line["unmatched"] = "", True
    return list(lines.values())


def service_choice(tools: List[str], skip: List[str], seen: List[str], name, choice, add: bool,
                   name_of: Callable[[str], str], matches: Callable[[List[str], str], bool]) -> Tuple[List[str], List[str]]:
    """The two lists once `name` is given `choice` (`check` or `leave`), or ServiceRefused with the sentence that says why.
    A line's own patterns move to the list chosen; a service with none, or one the assistant used that no pattern matches,
    gets `service_patterns(name)`, both together. *Add a service* (`add`) refuses a name a pattern cannot be built from, and one whose pattern
    sits on the other list already: the user did not pick to move it. The mail and calendar list never ends empty."""
    if choice not in ("check", "leave"):
        raise ServiceRefused("A service is checked or not checked.")
    name = " ".join(name.split()) if isinstance(name, str) else ""
    lines = service_lines(tools, skip, seen, name_of, matches)
    line = next((l for l in lines if l["name"].casefold() == name.casefold()), None)
    if add and line is not None and line["choice"]:
        if line["choice"] != choice:
            raise ServiceRefused("%s is on the list already. Change it there." % (line["name"] or EVERY_SERVICE))
        return list(tools), list(skip)
    moving = list(line["patterns"]) if line is not None else []
    if not moving or (line is not None and line["unmatched"]):
        if not SERVICE_NAME.fullmatch(name) or "*" in name or "__" in name:
            raise ServiceRefused("A service's name is letters and numbers, with spaces, dashes or underscores.")
        key = " ".join(name.casefold().replace("_", " ").replace("-", " ").split())
        if (key in TOO_WIDE or not name_of(service_patterns(name)[0]) or sum(c.isalnum() for c in name) < SERVICE_MIN
                or "_".join(name.casefold().split()) in CLAUDE_PREFIX):
            raise ServiceRefused("That name would take in every service. Type the name of one service.")
        built = service_patterns(name)
        others = sorted({name_of(t) for t in seen if matches(built, t) and name_of(t).casefold() != name.casefold()})
        if others:                       # fail closed: a pattern never decides for a service the user did not name
            raise ServiceRefused("That name would also take in %s. Type the name of one service." % ", ".join(others))
        other = skip if choice == "check" else tools
        if add and {b.lower() for b in built} & {p.lower() for p in other}:
            raise ServiceRefused("%s is on the list already. Change it there." % name)
        moving.extend(b for b in built if b.lower() not in {m.lower() for m in moving})
    low = {p.lower() for p in moving}
    new_tools = [p for p in tools if p.lower() not in low]
    new_skip = [p for p in skip if p.lower() not in low]
    target = new_tools if choice == "check" else new_skip
    for p in moving:
        if p.lower() not in [x.lower() for x in target]:
            target.append(p)
    if not new_tools:
        raise ServiceRefused("At least one service stays checked, so that mail and calendar results are still checked.")
    return new_tools, new_skip


# ---------------------------------------------------------------------------------------------------- what the guard holds


HOOK_NAME = re.compile(r".*(?:zone_guard|read_guard|waiting_hook)\.py", re.S)

# The two files that make a hooks folder Garrick's, with the SHA-256 of each as this release ships it. A folder an assistant's
# settings name is only trusted when both files read the same as the ones beside this page, or, where this page has none
# beside it (an installed page), the same as these digests. A planted copy, and a file of an older Garrick, pass neither.
# `tests/test_settings_actions.py` fails when a release changes a hook file and leaves its digest here behind.
RELEASE_HOOKS = {
    "zone_guard.py": "c78a9f7a3a602dc7aaefc46d448397323897629ce2b6a9374c0cffc1563ef799",
    "read_guard.py": "98ff9f9af8d1821b7ded5edb17f52f47076d1d401ffd7670453fe1151050b4e0",
}


def _bytes(path: Path) -> Optional[bytes]:
    try:
        return path.read_bytes() if path.is_file() else None
    except OSError:
        return None


def clone_hooks() -> Optional[Path]:
    """`extras/hooks/` beside the page when the page runs from `extras/status/` of a Garrick clone (#671), else None. An
    installed page runs from `System/status/`, where `hooks/` is no folder Garrick makes: nothing there is trusted or
    listed, whatever it holds."""
    return HERE.parent / "hooks" if HERE.parent.name == "extras" else None


def trusted_hook_folder(folder: Path) -> bool:
    """Whether `folder` holds Garrick's own `zone_guard.py` and `read_guard.py`, as this release ships them. In a clone the
    folder beside the page passes; any other passes only on the same bytes as the clone's, or, where the page has no clone
    beside it (an installed page), the same as `RELEASE_HOOKS`. Reads the files; never imports them."""
    beside = clone_hooks()
    try:
        if beside is not None and folder.resolve() == beside.resolve() and (folder / "read_guard.py").is_file():
            return True
    except OSError:
        return False
    for name, digest in RELEASE_HOOKS.items():
        have = _bytes(folder / name)
        if have is None:
            return False
        ours = _bytes(beside / name) if beside is not None else None
        if ours is not None:
            if have != ours:
                return False
        elif hashlib.sha256(have).hexdigest() != digest:
            return False
    return True


def hook_path(word: str) -> Optional[str]:
    """The full path a hook command word names, or None. One reader of a hook path, written alike in settings_guard.py, update.py
    and read_guard.py (the hooks stay self-contained: #670): the shell's `$HOME`, `${HOME}` and `~` expand, any other variable
    the same way, and a word that is still not a full path is dropped."""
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


def hook_scripts(text: str) -> List[str]:
    """The Garrick hook files an assistant's settings text names: the words of each hook `command`, split as a shell splits
    them, that end in zone_guard.py, read_guard.py or waiting_hook.py. A path with a space in it stays whole when quoted.
    A text that is not JSON names none."""
    out: List[str] = []

    def walk(node):
        if isinstance(node, dict):
            command = node.get("command")
            if isinstance(command, str):
                try:
                    words = shlex.split(command)
                except ValueError:
                    words = command.split()
                kept = [hook_word(w) for w in words if HOOK_NAME.fullmatch(w)]
                out.extend(w for w in kept if w and HOOK_NAME.fullmatch(w))
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    try:
        walk(json.loads(text))
    except ValueError:
        pass
    return out


def named_folders(home: Optional[str] = None) -> List[Path]:
    """The folders of the Garrick hooks the assistants' settings name, and, in a clone, the one beside the page, trusted or
    not. An installed page lists no folder of its own (#671)."""
    home = home or str(Path.home())
    folders = [clone_hooks()] if clone_hooks() is not None else []
    for rel in (".claude/settings.json", ".codex/hooks.json"):
        try:
            text = (Path(home) / rel).read_text(encoding="utf-8")
        except OSError:
            continue
        for found in hook_scripts(text):
            there = hook_path(found)
            if there:
                folders.append(Path(there).parent)
    out: List[Path] = []
    for f in folders:
        if f not in out:
            out.append(f)
    return out


def hook_folders(home: Optional[str] = None) -> List[Path]:
    """Where read_guard.py can be: `extras/hooks/` beside the status page in a clone, then the folder of any Garrick hook
    the assistants' settings already point at (the zone guard runs from the Garrick you keep outside the workspace). A
    folder a settings file names is kept only when `trusted_hook_folder` says it holds Garrick's own two files. The
    workspace has no copy of its own: the hooks stay where the Garrick download is."""
    return [f for f in named_folders(home) if (f / "read_guard.py").is_file() and trusted_hook_folder(f)]


REASONS = ("not a full path", "no read_guard.py beside it", "another version's hook files", "used")


def shown_path(word: str, home: Optional[str] = None) -> str:
    """A hook path as the settings file writes it, with the home folder as `~` (#672): `$HOME/x` and `${HOME}/x` show as `~/x`,
    a path under the home folder shows with `~`, and any other word shows as written, a variable by its name and never its
    value."""
    for var in ("$HOME", "${HOME}"):
        if word == var or word.startswith(var + "/"):
            return "~" + word[len(var):]
    home = home or str(Path.home())
    if "$" not in word and home not in ("", "/") and (word == home or word.startswith(home + "/")):
        return "~" + word[len(home):]
    return word


def named_hooks(home: Optional[str] = None) -> List[Tuple[str, str]]:
    """What Settings found: each Garrick hook path the assistants' settings name, once, as [(path as written, reason)]. The
    reason is one of `REASONS`: "not a full path" (it stays relative or names an unset variable), "no read_guard.py beside it",
    "another version's hook files" (both files are there but are not this release's) or "used". Nothing else from the
    settings is returned, and no variable's value."""
    home = home or str(Path.home())
    used = hook_folders(home)
    out: List[Tuple[str, str]] = []
    for rel in (".claude/settings.json", ".codex/hooks.json"):
        try:
            text = (Path(home) / rel).read_text(encoding="utf-8")
        except OSError:
            continue
        for word in hook_scripts(text):
            shown = shown_path(word, home)
            if any(shown == s for s, _ in out):
                continue
            full = hook_path(word)
            if full is None:
                reason = REASONS[0]
            elif not (Path(full).parent / "read_guard.py").is_file():
                reason = REASONS[1]
            elif Path(full).parent in used:
                reason = REASONS[3]
            else:
                reason = REASONS[2]
            out.append(("".join(c for c in shown if c.isprintable())[:200], reason))
    return out


def other_version(home: Optional[str] = None) -> bool:
    """Whether a folder the settings name holds both hook files but they are not this release's: the Garrick download the
    user keeps is another version. Reads the files; never imports them."""
    return any((f / "zone_guard.py").is_file() and (f / "read_guard.py").is_file() and not trusted_hook_folder(f)
               for f in named_folders(home))


def load_hook(folder: Path, name: str):
    """read_guard.py from a folder `hook_folders()` returned, or an exception. The standard modules it imports are loaded
    first, so a file beside it cannot stand in for one; the folder goes last on the path, not first."""
    import hashlib, json, os, re, select, shlex, shutil, signal, sys, tempfile, threading, time, types  # noqa: F401,E401
    src = folder / "read_guard.py"
    spec = importlib.util.spec_from_file_location(name, str(src))
    mod = importlib.util.module_from_spec(spec)
    added = str(folder) not in sys.path
    if added:
        sys.path.append(str(folder))
    try:
        spec.loader.exec_module(mod)
    finally:
        if added and str(folder) in sys.path:
            sys.path.remove(str(folder))
    return mod, src


def guard_module():
    """read_guard.py, from the first of `hook_folders()` that loads, or None."""
    for folder in hook_folders():
        try:
            return load_hook(folder, "garrick_read_guard_settings")[0]
        except Exception:
            continue
    return None


def log_lines(folder: Path, now: dt.datetime, days: int = WINDOW_DAYS) -> List[dict]:
    """What the read guard's log holds from the last `days`: its lines as the hook wrote them, a time, a tool, a decision, the
    scope's zone and a hash. Never a file's or a message's content: a line holds the workspace-relative path of a file in the workspace, its project and zone, and a hash of the session."""
    cutoff = now - dt.timedelta(days=days)
    out = []
    for name in ("read-guard.log.1", "read-guard.log"):
        try:
            text = (Path(folder) / name).read_text(encoding="utf-8")
        except OSError:
            continue
        for line in text.splitlines():
            try:
                item = json.loads(line)
                when = dt.datetime.strptime(str(item["t"])[:19], "%Y-%m-%dT%H:%M:%S")
            except (ValueError, KeyError, TypeError):
                continue
            if when >= cutoff and isinstance(item, dict):
                out.append(dict(item, when=when))
    return sorted(out, key=lambda i: i["when"], reverse=True)


def log_unread(folder: Path) -> bool:
    """Whether some of the log cannot be read: a file of it that does not open or is no text, or a line that is no line of the hook's.
    `log_lines()` passes over these, and a page that then says "nothing" says more than it knows (#1084). No log at all is read: nothing
    was noted."""
    for name in ("read-guard.log.1", "read-guard.log"):
        try:
            text = (Path(folder) / name).read_text(encoding="utf-8")
        except FileNotFoundError:
            continue
        except (OSError, UnicodeDecodeError):
            return True
        for line in text.splitlines():
            try:
                dt.datetime.strptime(str(json.loads(line)["t"])[:19], "%Y-%m-%dT%H:%M:%S")
            except (ValueError, KeyError, TypeError):
                return True
    return False


def would_have_stopped(lines: List[dict]) -> Dict[str, List[dict]]:
    """The lines that are a read the guard would have stopped, by the zone of the session that made it: one list for each
    zone, so no figure adds two zones. A session at the workspace root has no zone and no line here."""
    out: Dict[str, List[dict]] = {}
    for item in lines:
        if item.get("decision") in ("deny", "confirm") and item.get("zone") and item.get("zone") not in ("root", "other", "wiki"):
            out.setdefault(str(item["zone"]), []).append(item)
    return dict(sorted(out.items(), key=lambda kv: kv[0].casefold()))


def known_services(ws: Path):
    """known_services.py (#1070): the workspace's own copy, else the clone's. None when there is none, and then every service is unknown."""
    for src in (Path(ws) / "System" / "tools" / "known_services.py", HERE.parent / "tools" / "known_services.py",
                HERE.parent.parent / "template" / "System" / "tools" / "known_services.py"):
        if src.is_file():
            try:
                spec = importlib.util.spec_from_file_location("garrick_known_services", str(src))
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                return mod
            except Exception:
                return None
    return None


def waiting_services(lines: List[dict], kind: Callable[[str], str], refused: Callable[[str], bool] = lambda name: False) -> List[dict]:
    """The services the assistant used that are not checked and wait for an answer, as [{"name", "known"}]: `known` is True for
    one Garrick knows holds messages. A service Garrick knows holds nobody's messages is never here. One whose name takes no answer
    (`refused`: a name of one or two letters, or one whose pattern takes in another service) has `short` too and comes last, so that it never stands before one that can be answered."""
    out = [{"name": l["name"], "known": kind(l["name"]) == "check"} for l in lines if not l["choice"] and kind(l["name"]) != "leave"]
    short = [dict(w, short=True) for w in out if refused(w["name"])]
    return [w for w in out if not refused(w["name"])] + short


def takes_no_answer(state: dict, seen: List[str], name_of: Callable[[str], str], matches: Callable[[List[str], str], bool]) -> Callable[[str], bool]:
    """Whether both answers to the question about a service would be refused, by the function that stores an answer."""
    def refused(name: str) -> bool:
        for choice in ("check", "leave"):
            try:
                service_choice(state["tools"], state["skip"], seen, name, choice, False, name_of, matches)
                return False
            except ServiceRefused:
                pass
        return True
    return refused


def answered_services(lines: List[dict], seen: List[str], name_of: Callable[[str], str], kind: Callable[[str], str]) -> List[dict]:
    """The services whose answer can be changed, as [{"name", "checked"}]: each one the assistant used, and each one whose choice is
    not what Garrick does by itself. One Garrick or the assistant ships, left alone, is not here."""
    used = {name_of(t).casefold() for t in seen}
    out = []
    for l in lines:
        if not l["choice"]:
            continue
        own = kind(l["name"])
        if own == "leave" and l["choice"] == "leave":
            continue
        # A mail or calendar service that is not checked is always here, used or not: the check can be on beside it.
        if l["name"].casefold() in used or l["choice"] == "leave" or (own != l["choice"] and l["name"].casefold() not in ("gmail", "calendar")):
            out.append({"name": l["name"], "checked": l["choice"] == "check"})
    return out


ON_SINCE = "on-since"           # beside the guard's log: when the check was turned on, so that what a trial let through is not counted as stopped


def on_since(folder: Path) -> Optional[dt.datetime]:
    try:
        return dt.datetime.strptime((Path(folder) / ON_SINCE).read_text(encoding="utf-8").strip()[:19], "%Y-%m-%dT%H:%M:%S")
    except (OSError, ValueError):
        return None


def note_on(folder: Path, on: bool, now: Optional[dt.datetime] = None) -> None:
    """Keep, or take away, when the check was turned on. Raises nothing: without the note, the last 7 days are counted."""
    path = Path(folder) / ON_SINCE
    try:
        if on:
            if not path.is_file():
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text((now or dt.datetime.now()).strftime("%Y-%m-%dT%H:%M:%S") + "\n", encoding="utf-8")
        else:
            path.unlink()
    except OSError:
        pass


# The kinds of line that name one file or folder, or one mail or calendar result, held back. A search over several zones (`span`) is not
# one: the assistant is told to use Recall and goes on. Nor is a command or a result the guard could not read (`unparsed`, `error`).
STOPPED_FILE = ("wall", "folder", "unlabelled", "unread")


def what_was_stopped(lines: List[dict], since: Optional[dt.datetime] = None, name_of: Callable[[str], str] = lambda t: t) -> dict:
    """What *What was stopped* shows: how many files, and how many mail or calendar results, the check held back, and a row for each, newest
    first, at most `LIST_MAX`. A file read again in one session counts once. A row names the session's zone, and never the file, its zone or
    whose the message was: a page that names them would carry them across the wall."""
    files: Dict[tuple, dict] = {}
    messages = asked = 0
    rows = []
    for i in lines:                     # newest first
        if since is not None and i["when"] < since:
            continue
        tool, kind, decision = str(i.get("tool", "")), i.get("kind") or "", i.get("decision")
        mail = tool.startswith("mcp__")
        if decision not in ("deny", "confirm") or kind in ("span", "unparsed", "error") or not (mail or kind in STOPPED_FILE):
            continue
        if decision == "confirm":
            asked += 1
            what = "asked you first"
        elif mail:
            messages += 1
            what = "held back from %s" % (name_of(tool) or "a service")
        else:
            key = (i.get("session"), i.get("id"))
            if key in files:
                continue
            files[key] = i
            what = "a folder" if kind == "folder" else "a file"
        zone = str(i.get("zone") or "")
        rows.append({"when": i["when"].isoformat(), "zone": "" if zone in ("root", "other", "wiki") else zone, "what": what})
    return {"files": len(files), "messages": messages, "asked": asked, "rows": rows[:LIST_MAX]}


def guard_named(home: Path) -> bool:
    """Whether an assistant's settings name a read guard at all, whatever copy it is."""
    for rel in (".claude/settings.json", ".codex/hooks.json"):
        try:
            if any(w.endswith("read_guard.py") for w in hook_scripts((Path(home) / rel).read_text(encoding="utf-8"))):
                return True
        except OSError:
            continue
    return False


def timed_out(lines: List[dict]) -> int:
    """How many calls the guard gave up on because it was slow (#919): its lines that say `timed out` in place of a decision,
    from every session, since the count says nothing about what was read or which zone holds it."""
    return sum(1 for item in lines if item.get("decision") == "timed out")


HARNESS_FOLDERS = {"Claude Code": ".claude", "Codex": ".codex"}


def installed_harness(line: str, home: Path) -> bool:
    """Whether a line of `check_lines()` is about an assistant that is installed here: its folder holds something. A folder
    with nothing in it is no installation, so a Claude-only registration beside an empty Codex folder is a registration
    (C6). Any other line, and an assistant whose folder holds anything yet no registration, counts: the guard is Off until
    every assistant that is installed has it, so Settings never shows On for one that was not set up."""
    name = line.split(":", 1)[0]
    folder = HARNESS_FOLDERS.get(name)
    if folder is None:
        return True
    try:
        return any(True for _ in (Path(home) / folder).iterdir())
    except OSError:
        return True


def _beside(name: str):
    """The module `name` from the folder of this file, whoever loaded this one and from where; None when it is not there or does not load."""
    try:
        spec = importlib.util.spec_from_file_location("garrick_guard_" + name, str(Path(__file__).resolve().parent / (name + ".py")))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    except Exception:
        return None


def read_state(ws: Path, lib, home: Optional[Path] = None, now: Optional[dt.datetime] = None) -> dict:
    """What Settings shows of the read guard: whether its hook is registered, its mode and cross-wall choice, both lists,
    whether the connector filter can run, what the log holds, and how many calls of the last 7 days the guard gave up on
    because it was slow (`timed_out`). Reads only; never raises."""
    home = Path(home) if home is not None else Path.home()
    state = {"registered": False, "mode": "off", "cross": "deny", "tools": [], "skip": [], "problem": "", "would": {}, "unreadable": False,
             "services": None, "timed_out": 0, "fault": "", "waiting": [], "answered": [],
             "stopped": {"files": 0, "messages": 0, "asked": 0, "rows": []}, "codex_too": False}
    try:
        state["cross"] = lib.read_guard_cross(ws)
        state["tools"] = list(lib.connector_patterns(ws))
        state["skip"] = list(lib.connector_skips(ws))
        state["problem"] = lib.connector_filter_problem(ws)
    except Exception:
        pass
    try:                                    # a garrick_lib older than #683 names no service: the list is left out
        name_of = getattr(lib, "service_name", None)
        if callable(name_of):
            state["services"] = service_lines(state["tools"], state["skip"], seen_tools(lib), name_of, lib.tool_matches)
    except Exception:
        state["services"] = None
    guard = guard_module()
    try:
        lines, _ = guard.check_lines(str(home)) if guard is not None else ([], False)
        used = [l for l in lines if installed_harness(l, home)]
        state["registered"] = bool(used) and all("is registered" in l for l in used)
    except Exception:
        pass
    try:
        on = lib.read_guard_mode(ws)
        state["mode"] = "off" if not state["registered"] else ("enforce" if on == "enforce" else "warn")
        if state["registered"] and not lib.settings_readable(ws):
            state["mode"], state["unreadable"] = "enforce", True      # the connector filter reads such a file as On
        if not state["registered"] and guard_named(home) and other_version(str(home)):
            state["fault"] = "version"
        elif not state["registered"] and on == "enforce":
            state["fault"] = "unregistered"         # chosen On, and nothing stops a read: never shown as a plain Off
    except Exception:
        pass
    try:
        state["codex_too"] = any(True for _ in (Path(home) / ".codex").iterdir())
    except OSError:
        pass
    try:                                    # what waits for an answer, and what was answered (#1070): under On only
        if state["mode"] == "enforce" and state["services"] is not None:
            known = known_services(ws)
            kind = known.kind if known is not None else (lambda name: "")
            seen = seen_tools(lib)
            state["waiting"] = waiting_services(state["services"], kind, takes_no_answer(state, seen, lib.service_name, lib.tool_matches))
            state["answered"] = answered_services(state["services"], seen, lib.service_name, kind)
    except Exception:
        pass
    whole = False                           # the log's lines were all gone through
    try:
        lines = log_lines(lib.read_guard_dir(), now or dt.datetime.now())
        state["timed_out"] = timed_out(lines)               # always there, 0 when none: Settings draws the line only above 0
        state["would"] = would_have_stopped(lines)
        name_of = getattr(lib, "service_name", None)
        if state["mode"] == "enforce":
            state["stopped"] = what_was_stopped(lines, on_since(lib.read_guard_dir()), name_of if callable(name_of) else (lambda t: "a service"))
        if callable(name_of):               # a mail or calendar result is shown by its service's name, never the tool's (#683)
            for items in state["would"].values():
                for i in items:
                    if str(i.get("tool", "")).startswith("mcp__"):
                        i["service"] = name_of(i["tool"])
        whole = True
    except Exception:
        pass
    if state["mode"] == "warn":             # what a trial shows (#1084). Under Off and On the state is as it was
        try:
            unread = log_unread(lib.read_guard_dir()) or not whole
        except Exception:
            unread = True
        words = _beside("settings_readguard")
        if words is not None:
            try:
                state["trial"] = words.trial(sys.modules[__name__], state["would"], unread)
            except Exception:               # a line the hook did not write: said, and the rest of Settings stands
                state["trial"] = {"lines": [words.UNREAD], "unread": True, "zones": []}
    return state


# ---------------------------------------------------------------------------------------------------- markup


def machine_section(role: str, name: str, server: str, help_button: Callable, help_text: Callable) -> str:
    """Settings › This machine. The role in words and, for a laptop copy, the home server's name; *Change…* in the app only.
    The dialog holds the three choices."""
    words = dict(ROLE_WORDS)
    role = role if role in words else "solo"
    shown = words[role] + (" of %s" % server if role == "roaming" and server else "")
    choices = "".join(
        '<label class="rolechoice"><input type="radio" name="role-pick" value="%s"%s> <span><b>%s</b><small>%s</small></span></label>'
        % (k, " checked" if k == role else "", esc(v), esc(ROLE_TEXT[k])) for k, v in ROLE_WORDS)
    row = ('<div class="launcher-row mrole" id="machine-role" data-role="%s" data-name="%s" data-server="%s">'
           '<span class="launcher-choice"><span id="machine-role-said">%s<small>%s</small></span></span>'
           '<button class="act apponly" type="button" id="role-change" data-rolechange="1">Change…</button>%s</div>%s'
           % (esc(role), esc(name), esc(server), esc(shown), esc(ROLE_TEXT[role]), help_button("This computer's role", "machine-role"),
              help_text("machine-role", esc(ROLE_TEXT[role]))))
    dialog = ('<div id="role-dialog" class="rolebox" role="dialog" aria-modal="true" aria-labelledby="role-title" hidden><div class="rolepanel" id="role-form">'
              '<h3 id="role-title" tabindex="-1">This machine</h3><fieldset class="rolepick"><legend>This computer is</legend>%s</fieldset>'
              '<div class="rolefields"><label id="role-name-row">This computer\'s name (optional)'
              '<input type="text" id="role-name" maxlength="40" autocomplete="off" placeholder="laptop"></label>'
              '<label id="role-server-row" hidden>The home server\'s name'
              '<input type="text" id="role-server" maxlength="40" autocomplete="off" placeholder="mini"></label></div>'
              '<p class="rolesays" id="role-says" aria-live="polite"></p><p class="hint rolefoot">%s</p>'
              '<p class="roleerr" id="role-err" role="alert" hidden></p>'
              '<div class="roleacts"><button class="act" type="button" id="role-yes">Change the role</button>'
              '<button class="act" type="button" id="role-no">Cancel</button></div></div>'
              '<script type="application/json" id="role-changes">%s</script></div>'
              % (choices, esc(ROLE_FOOT), json.dumps(ROLE_CHANGES).replace("<", "\\u003c")))
    return ('<section class="setsec" id="machine-settings"><h3>This machine%s</h3><p class="setlede">%s</p>%s%s%s</section>'
            % (help_button("This machine", "machine"), esc("Whether this computer works alone, holds the workspace, or keeps a copy of it."),
               help_text("machine", esc(MACHINE_TEXT)), row, dialog))


def radios(name: str, group: str, choices, current: str, label: str, help_btn: str = "") -> str:
    return ('<span class="rgchoices" role="radiogroup" aria-label="%s">%s</span>'
            % (esc(label), "".join('<label class="rgchoice"><input type="radio" name="%s" value="%s"%s> %s</label>'
                                   % (name, esc(k), " checked" if k == current else "", esc(v)) for k, v in choices)))


def item_list(key: str, items: List[str], label: str) -> str:
    rows = "".join('<li class="rgitem" data-item="%s"><span class="rgtool">%s</span>'
                   '<button class="act rgrem" type="button" data-rg-remove="%s" data-list="%s" aria-label="Remove %s">Remove</button></li>'
                   % (esc(i), esc(i), esc(i), key, esc(i)) for i in items) or '<li class="rgnone hint">None.</li>'
    return ('<ul class="rgitems" data-list="%s">%s</ul><span class="rgadd"><input type="text" class="rgnew" data-list="%s" '
            'maxlength="100" autocomplete="off" aria-label="%s" placeholder="mcp__*Mail*">'
            '<button class="act" type="button" data-rg-add="%s">Add</button></span>' % (key, rows, key, esc(label), key))


def show_list(would: Dict[str, List[dict]]) -> str:
    """The list behind *Show*: what the log holds for each zone, a time, the tool and the decision, newest first."""
    out = ""
    for zone, items in would.items():
        body = "".join("<li>%s, %s, %s</li>" % (esc(i["when"].strftime("%d %b %H:%M")), esc(i.get("tool", "")),
                                                  esc("would be stopped" if i.get("decision") == "deny" else "would ask you"))
                       for i in items[:LIST_MAX])
        out += '<div class="rglistzone"><b>%s sessions</b><ul>%s</ul></div>' % (esc(zone), body)
    return out


def would_lines(would: Dict[str, List[dict]]) -> List[str]:
    """The sentence under Watch only: one line, or one for each zone when sessions of more than one zone are in the log. A read that would
    only have been asked about is never counted as stopped."""
    def said(items: List[dict]) -> str:
        asked = sum(1 for i in items if i.get("decision") == "confirm")
        stopped = len(items) - asked
        reads = lambda n: "no reads" if n == 0 else "1 read" if n == 1 else "%d reads" % n
        if not asked:
            return "stopped " + reads(stopped)
        return "stopped %s and asked you about %d more" % (reads(stopped), asked) if stopped else "asked you about " + reads(asked)
    if len(would) <= 1:
        zone = " in %s sessions" % next(iter(would)) if would else ""
        return ["In the last %d days it would have %s%s." % (WINDOW_DAYS, said([i for v in would.values() for i in v]), zone)]
    return ["In %s sessions, in the last %d days it would have %s." % (z, WINDOW_DAYS, said(v)) for z, v in would.items()]


def title(text: str, button: str) -> str:
    return '<span class="rgtitle">%s%s</span>' % (esc(text), button)


ROAMING_LINE = "The read guard is set on the home server."


def guard_block(state: dict, codex: bool, help_button: Callable, help_text: Callable, role: str = "solo") -> str:
    """The Read guard block of Settings › Walls: four rows, in the app only. Under Watch only, what the log holds. The two
    tool lists give way to one line for Codex, which cannot have a result replaced. On a laptop copy the rows give way to
    one line: the read guard's settings are the workspace's, and this computer only receives it."""
    if role == "roaming":
        return ('<div class="rgblock apponly" id="readguard-settings" hidden data-roaming="1"><h4 class="nsub">Read guard</h4>'
                '<p class="hint rgroaming" id="rg-roaming">%s</p></div>' % esc(ROAMING_LINE))
    mode = state["mode"]
    problem = state.get("problem") or ""
    mode_row = ('<div class="rgrow" data-rg="mode" data-was="%s">%s%s</div>%s'
                '<p class="hint rgfoot">Watch only and On add the read guard to your assistant\'s settings on this computer. Off takes it out.</p>'
                % (esc(mode), title("Read guard", help_button("Read guard: Off, Watch only, On", "rg-mode")),
                   radios("rg-mode", "mode", MODES, mode, "Read guard"), help_text("rg-mode", esc(GUARD_TEXT["rg-mode"]))))
    seen = ""
    if mode == "warn":
        lines = would_lines(state["would"])
        seen = ('<div class="rgseen" id="rg-seen"><p class="hint rgline">%s%s</p>%s</div>'
                % (" ".join(esc(l) for l in lines),
                   ' <button class="act rgsmall" type="button" id="rg-show" aria-expanded="false" aria-controls="rg-list">Show</button>' if state["would"] else "",
                   '<div class="rglist" id="rg-list" hidden>%s</div>' % show_list(state["would"]) if state["would"] else ""))
    if state.get("unreadable"):
        seen += '<p class="hint rgcannot" id="rg-unreadable" role="status">%s</p>' % esc(UNREADABLE)
    cannot = ""
    if problem:
        cannot = '<p class="hint rgcannot" id="rg-cannot" role="status">%s%s</p>' % (esc(CANNOT.get(problem, CANNOT["parties"])), esc(CANNOT_NEXT.get(mode, "")))
    cross_row = ('<div class="rgrow" data-rg="cross" data-was="%s">%s%s</div>%s'
                 % (esc(state["cross"]), title("Across a wall", help_button("Across a wall: Refuse, Ask me", "rg-cross")),
                    radios("rg-cross", "cross", CROSS, state["cross"], "Across a wall"), help_text("rg-cross", esc(GUARD_TEXT["rg-cross"]))))
    if codex:
        lists = ('<p class="hint rgcodex" id="rg-codex">%s</p><p class="hint rgtrust" id="rg-trust">%s</p>'
                 % (esc(CODEX_LINE), esc(CODEX_TRUST)))
    else:
        lists = ('<div class="rgrow rglist-row" data-rg="tools">%s<div class="rgbody">%s</div></div>%s'
                 '<div class="rgrow rglist-row" data-rg="skip">%s<div class="rgbody">%s</div></div>%s'
                 % (title("Mail and calendar tools", help_button("Mail and calendar tools", "rg-tools")),
                    item_list("tools", state["tools"], "A mail or calendar tool to check"), help_text("rg-tools", esc(GUARD_TEXT["rg-tools"])),
                    title("Tools with nothing to check", help_button("Tools with nothing to check", "rg-skip")),
                    item_list("skip", state["skip"], "A tool with nothing to check"), help_text("rg-skip", esc(GUARD_TEXT["rg-skip"]))))
    return ('<div class="rgblock apponly" id="readguard-settings" hidden data-tools="%s" data-skip="%s"><h4 class="nsub">Read guard%s</h4>%s%s%s%s%s'
            '<p class="hint rgsaid" id="rg-said" role="status" hidden></p></div>'
            % (esc(json.dumps(state["tools"])), esc(json.dumps(state["skip"])), help_button("Read guard", "readguard"),
               help_text("readguard", esc(GUARD_TEXT["readguard"])), mode_row, seen + cannot, cross_row, lists))


# ---------------------------------------------------------------------------------------------------- style and script

# New rules only, in a block of their own: nothing here changes a token or a rule of the page's.
CSS = r"""
/* Settings › This machine and Settings › Walls › Read guard (#621) */
.launcher-row .qhelp{margin-left:8px;align-self:center}.rgtitle .qhelp{margin-left:0}
#machine-settings .mrole{align-items:center}
.rolebox{position:fixed;inset:0;z-index:20;display:flex;align-items:center;justify-content:center;padding:16px;background:rgba(0,0,0,.35)}.rolebox[hidden]{display:none}
.rolepanel{max-width:min(520px,100%);width:100%;max-height:100%;overflow:auto;box-sizing:border-box;padding:18px 20px;border:1px solid var(--line);border-radius:12px;color:var(--ink);background:var(--surface)}
.rolebox h3{margin:0 0 10px}.rolepick{border:0;margin:0;padding:0;display:flex;flex-direction:column;gap:8px}.rolepick legend{font-size:var(--fs-meta);color:var(--muted);padding:0;margin-bottom:6px}
.rolechoice{display:flex;gap:8px;align-items:flex-start;padding:8px 10px;border:1px solid var(--line);border-radius:10px;cursor:pointer}
.rolechoice:has(input:checked){border-color:var(--accent);background:var(--wash)}
.rolechoice small{display:block;color:var(--muted);font-size:var(--fs-meta);font-weight:400}
.rolefields{display:flex;flex-direction:column;gap:8px;margin:12px 0 4px}.rolefields label{display:flex;flex-direction:column;gap:3px;font-size:var(--fs-meta);color:var(--muted)}
.rolefields input{font:inherit;font-size:var(--fs-body);padding:5px 8px;color:var(--ink);background:var(--surface);border:1px solid var(--line);border-radius:7px}
.rolesays{margin:10px 0 4px;font-size:var(--fs-body);color:var(--ink)}.roleerr{margin:6px 0;color:var(--critical);font-size:var(--fs-meta)}
.roleacts{display:flex;gap:8px;justify-content:flex-end;margin-top:12px}
.rgblock{margin:12px 0 0;padding-top:10px;border-top:1px solid var(--line)}.rgblock .nsub{margin:0 0 6px}
.rgblock[hidden]{display:none}.rgchoices{display:inline-flex;gap:12px;flex-wrap:wrap;align-items:center}.rgchoice{display:inline-flex;gap:5px;align-items:center;font-size:var(--fs-body)}
.rgrow{display:flex;flex-wrap:wrap;gap:6px 14px;align-items:center;padding:4px 0}.rgtitle{flex:0 0 190px;display:inline-flex;align-items:center;gap:6px;font-size:var(--fs-body)}
.rglist-row{align-items:flex-start}.rgbody{flex:1 1 260px;min-width:0}.rgitems{list-style:none;margin:0 0 6px;padding:0;display:flex;flex-direction:column;gap:4px}
.rgitem{display:flex;align-items:center;gap:8px;font-size:var(--fs-meta)}.rgitem .rgtool{flex:1;min-width:0;overflow-wrap:anywhere;font-family:var(--mono,monospace)}
.rgadd{display:flex;gap:6px;align-items:center}#readguard-settings .rgsmall,#readguard-settings .rgrem,#readguard-settings .rgadd .act{padding:2px 9px;min-height:0;line-height:1.5;font-size:var(--fs-meta)}.rgadd input{flex:1;min-width:0;font:inherit;font-size:var(--fs-meta);padding:3px 7px;color:var(--ink);background:var(--surface);border:1px solid var(--line);border-radius:7px}
.rgseen,.rgcannot,.rgcodex,.rgtrust,.rgfoot,.rgsaid{margin:4px 0}.rgcannot{color:var(--critical)}.rglist{margin:6px 0 0;padding:8px 10px;border:1px solid var(--line);border-radius:8px;max-height:200px;overflow:auto;font-size:var(--fs-meta)}
.rglist ul{margin:2px 0 8px;padding-left:18px}.rglistzone b{font-weight:560}
.rgsaid.bad{color:var(--critical)}.rgsaid details{margin-top:4px}.rgsaid pre{white-space:pre-wrap;overflow-wrap:anywhere;margin:4px 0 0;font-size:var(--fs-meta)}
"""

JS = r"""
(function(){var host=window.webkit&&window.webkit.messageHandlers&&window.webkit.messageHandlers.garrick,sd=document.getElementById('settings');
var ms=document.getElementById('machine-settings'),rg=document.getElementById('readguard-settings');if(!sd||!host||!(ms||rg))return;
if(rg)rg.hidden=false;
var pending=null,said=document.getElementById('rg-said');
function fix(t){return String(t==null?'':t)}
function send(q){if(pending)return false;pending=q;host.postMessage({act:q});return true}
/* what each reply does: a refusal puts the controls back as they were, says the one sentence and keeps the tool's words under Details */
function tell(out){if(!said)return;said.hidden=false;said.className='hint rgsaid'+(out.ok?'':' bad');said.textContent='';
var p=out.plain&&out.plain.say;said.appendChild(document.createTextNode(out.ok?fix(out.say):fix(p||'That did not work.')));
if(!out.ok&&out.say&&out.say!==p){var d=document.createElement('details'),s=document.createElement('summary'),pre=document.createElement('pre');
s.textContent='Details';pre.textContent=fix(out.say);d.appendChild(s);d.appendChild(pre);said.appendChild(d)}}
/* ---- the role ---- */
var dlg=document.getElementById('role-dialog');
if(ms&&dlg){var row=document.getElementById('machine-role'),pick=function(){var c=dlg.querySelector('input[name="role-pick"]:checked');return c?c.value:'solo'},
changes={};try{changes=JSON.parse(document.getElementById('role-changes').textContent)}catch(e){}
var srv=document.getElementById('role-server'),nm=document.getElementById('role-name'),err=document.getElementById('role-err');
function show(){var r=pick();document.getElementById('role-server-row').hidden=r!=='roaming';document.getElementById('role-name-row').hidden=r==='solo';
document.getElementById('role-says').textContent=changes[r]||'';err.hidden=true}
dlg.querySelectorAll('input[name="role-pick"]').forEach(function(i){i.onchange=show});srv.oninput=function(){err.hidden=true};
document.getElementById('role-change').onclick=function(){var cur=row.dataset.role||'solo';
dlg.querySelectorAll('input[name="role-pick"]').forEach(function(i){i.checked=i.value===cur});srv.value=row.dataset.server||'';nm.value=row.dataset.name||'';show();
dlg.hidden=false;nm.focus()};
document.getElementById('role-no').onclick=function(){dlg.hidden=true};dlg.addEventListener('keydown',function(e){if(e.key==='Escape'){e.stopPropagation();e.preventDefault();dlg.hidden=true}});
document.getElementById('role-yes').onclick=function(){var r=pick(),s=srv.value.trim(),n=nm.value.trim();
if(r==='roaming'&&!s){err.textContent='A laptop copy needs the name of the home server.';err.hidden=false;srv.focus();return}
var q={verb:'machine-role',role:r};if(r!=='solo'&&n)q.name=n;if(r==='roaming')q.server=s;
if(send(q))dlg.hidden=true}}
/* ---- the read guard ---- */
function was(el){return el.dataset.was}
function svcBack(li){var b=li.querySelector('input[value="'+li.dataset.was+'"]');li.querySelectorAll('input[type=radio]').forEach(function(x){x.checked=x===b})}
if(rg){
/* a connected service's choice sends its plain name and Check it or Leave it; the page writes the pattern (#683) */
function bad(t){if(said){said.hidden=false;said.className='hint rgsaid bad';said.textContent=t}}
rg.addEventListener('change',function(e){var i=e.target;if(!i.matches('input[type=radio]'))return;var li=i.closest('.rgsvc');
if(li){if(!send({verb:'connected-service',service:li.dataset.service,choice:i.value}))svcBack(li);return}
var r=i.closest('[data-rg]');if(!r)return;var k=r.dataset.rg,q={verb:'read-guard'};
q[k]=i.value;if(!send(q)){var back=r.querySelector('input[value="'+was(r)+'"]');if(back)back.checked=true}});
rg.addEventListener('click',function(e){var b=e.target.closest('button');if(!b)return;
if(b.classList.contains('qhelp')&&b.closest('summary')){e.preventDefault();return}
if(b.id==='rg-show'){var l=document.getElementById('rg-list');l.hidden=!l.hidden;b.setAttribute('aria-expanded',String(!l.hidden));return}
if(b.dataset.rgServiceAdd){var inp=document.getElementById('rg-add-name'),v=inp.value.replace(/\s+/g,' ').trim();
if(!/^[A-Za-z0-9][A-Za-z0-9 _-]{0,59}$/.test(v)){bad('A service\'s name is letters and numbers, with spaces, dashes or underscores.');return}
send({verb:'connected-service',service:v,choice:'check',add:true})}});
rg.addEventListener('keydown',function(e){if(e.key==='Enter'&&e.target.id==='rg-add-name'){e.preventDefault();var a=document.getElementById('rg-add');if(a)a.click()}})}
var prev=window.GarrickActed;window.GarrickActed=function(q,out){
if(q&&(q.verb==='machine-role'||q.verb==='read-guard'||q.verb==='connected-service')){pending=null;tell(out||{ok:false,say:'That did not work.'});
if(!(out&&out.ok)&&rg){rg.querySelectorAll('[data-rg][data-was]').forEach(function(r){var b=r.querySelector('input[value="'+was(r)+'"]');if(b)b.checked=true});
rg.querySelectorAll('.rgsvc').forEach(svcBack)}
else if(rg&&q.verb==='connected-service'&&!q.add){rg.querySelectorAll('.rgsvc').forEach(function(li){if(li.dataset.service===q.service)li.dataset.was=q.choice})}
return}
if(prev)return prev(q,out)};
})();
"""
