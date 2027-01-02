#!/usr/bin/env python3
"""view_settings.py: what Settings shows, as one document (#650).

The App's Settings dialog reads a good deal of the workspace: the choices it keeps, the fade settings, the notification
switches, the channels, the read guard's state and log, the preview flags, this computer's role. Until 0.79.0 the page
(`extras/status/status.py`) read each one for itself while it drew the dialog. This module is the one reader: it reads
the same files the page read and writes nothing, and the Garrick app draws what it returns through the read helper (no page
is built since 0.98.0).

`read(root)` returns the document; `view.settings()` is the way the helper calls it. It is not part of `view.build()`:
Settings is the page's own, never scoped to a zone, and it names every zone's walled flag, so it never rides in a
document built for one zone.

A few readers belong to the status extra (the channels, the Telegram receiver's state, the held actions, the read
guard's settings reader, this computer's role). They stay where they are; this module loads them from `extras`, the
folder the page runs from, and a reader that cannot be loaded leaves its field `None`, so the section draws as it does
when that module is missing. What stays with the helper, because it is this Mac's and no workspace's: the apps installed,
the launchd agents (the helper hands them in, for the notice rows), whether cmux is here.

Standard library only.
"""
from __future__ import annotations

import contextlib
import datetime as dt
import importlib.util
import json
import re
import os
import sys
from pathlib import Path
from typing import Dict, Iterable, List, Optional

sys.dont_write_bytecode = True

API = 1
PARTS = ("desk", "flags", "release", "usage", "walls", "notifications", "channels", "memory", "guard", "machine", "remote", "choices", "values")
HERE = Path(__file__).resolve().parent
DESK_AGENTS = ("claude", "codex")

# The jobs that send a row's notice, by the name their plist runs them under (job.py <name>): the todo sweep's morning
# summary, and the nightly job's Context digest.
NOTIFY_JOBS = {"todo-summary": (("gr-todo-sweep", "todo-sweep"), "the todo sweep"),
               "context-summary": (("gr-nightly", "nightly"), "the nightly job")}

_MODS: Dict[tuple, object] = {}


def _load(path: Path, name: str, need=()):
    """A module by its file, loaded once for as long as the file does not change; None when it is missing, does not load,
    or lacks a name in `need`."""
    try:
        key = (str(path), path.stat().st_mtime_ns)
    except OSError:
        return None
    if key not in _MODS:
        mod = None
        try:
            spec = importlib.util.spec_from_file_location(name, str(path))
            mod = importlib.util.module_from_spec(spec)
            sys.modules[name] = mod          # a dataclass in it looks its module up by name
            try:
                spec.loader.exec_module(mod)
            except BaseException:
                sys.modules.pop(name, None)
                raise
        except Exception:
            mod = None
        _MODS[key] = mod
    mod = _MODS[key]
    return mod if mod is not None and all(hasattr(mod, n) for n in need) else None


def own_lib(root: Path):
    """The workspace's own garrick_lib, from System/tools, the parser check.py uses; None when it is not there."""
    mod = _load(Path(root) / "System" / "tools" / "garrick_lib.py", "garrick_settings_own_lib", ("parse_frontmatter",))
    return mod if callable(getattr(mod, "parse_frontmatter", None)) else None


def prefs_lib(root: Path):
    """The garrick_lib that keeps the choices: the workspace's own, else the one beside this file."""
    for src in (Path(root) / "System" / "tools" / "garrick_lib.py", HERE / "garrick_lib.py"):
        mod = _load(src, "garrick_settings_prefs_lib")
        if mod is not None and callable(getattr(mod, "preferences", None)) and callable(getattr(mod, "save_preferences", None)):
            return mod
    return None


def notify_lib(root: Path):
    """System/tools/notifications.py: the workspace's own, else the one beside this file."""
    for src in (Path(root) / "System" / "tools" / "notifications.py", HERE / "notifications.py"):
        mod = _load(src, "garrick_settings_notifications")
        if mod is not None and callable(getattr(mod, "settings", None)) and hasattr(mod, "EVENTS"):
            return mod
    return None


def _extra(extras: Optional[Path], name: str, need=()):
    """A module of the status extra, by name, from the folder the page runs from."""
    if extras is None:
        return None
    return _load(Path(extras) / (name + ".py"), "garrick_settings_" + name, need)


def _shown(path: Path, root: Path) -> str:
    """A path as the document carries it: from the workspace when it is inside it, as it stands otherwise."""
    try:
        return Path(path).relative_to(root).as_posix()
    except ValueError:
        return str(path)


# --------------------------------------------------------------------------- the small readers

def desk_agent(root: Path) -> str:
    """The assistant a new cmux tab starts, as the desk reads it: `agent` in System/desk.json, or the file GARRICK_DESK_CONFIG
    names; claude when it is not set or the file does not read."""
    f = Path(os.environ.get("GARRICK_DESK_CONFIG") or Path(root) / "System" / "desk.json").expanduser()
    try:
        agent = json.loads(f.read_text(encoding="utf-8")).get("agent")
    except (OSError, ValueError, AttributeError):
        agent = None
    return agent if agent in DESK_AGENTS else "claude"


def preview_flags(root: Path) -> Dict[str, bool]:
    """System/garrick-flags.json: each flag it names and whether it is on (true, and nothing else, is on)."""
    try:
        data = json.loads(Path(root).joinpath("System", "garrick-flags.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    data = data if isinstance(data, dict) else {}
    return {str(k): v is True for k, v in data.items()}


def installed_line(root: Path) -> Optional[str]:
    """Which Garrick the workspace came from, in the words `check.py --version` uses, from the installer's stamp; None where
    the workspace's tools cannot say."""
    lib = own_lib(root)
    read, say = getattr(lib, "read_version", None), getattr(lib, "say_version", None)
    if not (callable(read) and callable(say)):
        return None
    try:
        stamp = read(root)
        said = [say(stamp)]
        changes = getattr(lib, "say_changes", None)
        if callable(changes):
            said.append(changes(root, stamp))
        return " ".join(s for s in said if s) or None
    except Exception:
        return None


def last_answer(root: Path, lib, number: str) -> str:
    """What GitHub last answered about the newest release, with when, from the kept answer (System/generated/garrick-release.json);
    "" where there is none, it is another repository's, or it does not read. Asks nobody."""
    try:
        kept = json.loads(Path(root).joinpath(*lib.RELEASE_CACHE).read_text(encoding="utf-8"))
        if kept.get("repository") != lib.release_repository(root):
            return ""
        at = dt.datetime.fromisoformat(str(kept["asked"]))
        when = "%d %s at %s" % (at.day, at.strftime("%B"), at.strftime("%H:%M"))
        if kept.get("failed"):
            return "GitHub did not answer on %s. Press Check now to ask again." % when
        newest, mine = lib.release_key(kept.get("latest")), lib.release_key(number)
        if not newest or not mine:
            return ""
        name = str(kept["latest"]).lstrip("v")
        return ("Garrick %s is out" if mine < newest else "Garrick %s is the newest") % name + ", asked on %s." % when
    except Exception:
        return ""


UPDATE_REPORT = ("System", "generated", "garrick-update.txt")      # the full report the last update left (update.py keeps it)
UPDATE_REPORT_MOST = 60000                                         # characters: far over any report, and no more than a window can draw


def update_report(root: Path) -> str:
    """The full report of the last update, "" where none is kept. Read again each time, so it is there after the app restarted."""
    path = Path(root).joinpath(*UPDATE_REPORT)
    try:
        if path.is_symlink() or not path.is_file():
            return ""
        with open(path, encoding="utf-8", errors="replace") as f:
            text = f.read(UPDATE_REPORT_MOST + 1)
    except OSError:
        return ""
    return text.strip() if len(text) <= UPDATE_REPORT_MOST else text[:UPDATE_REPORT_MOST] + "\n(The rest is in %s.)" % "/".join(UPDATE_REPORT)


STALE_AFTER = 30                    # days: an installed release older than this is said, while nobody looks for newer ones (#1081)


def old_since(root: Path, lib, number: str, notice_on: bool, today: dt.date) -> str:
    """The day the installed release is from, as "7 November", when the notice of a new release is off and that release is more than
    30 days old by the workspace's own changelog; else "", also where the changelog or its date does not read. Asks nobody."""
    if notice_on or not number:
        return ""
    try:
        text = Path(root).joinpath(*lib.CHANGELOG_COPY).read_text(encoding="utf-8")
        day = dt.date.fromisoformat(re.search(r"(?m)^## \[v?%s\] - (\d{4}-\d{2}-\d{2})\s*$" % re.escape(number), text).group(1))
    except Exception:
        return ""
    if (today - day).days <= STALE_AFTER:
        return ""
    return "%d %s%s" % (day.day, day.strftime("%B"), "" if day.year == today.year else " %d" % day.year)


def release_from(root: Path, today: dt.date) -> str:
    """`old_since` for a reader that has not read About's other facts: the Status tab."""
    try:
        lib = own_lib(root)
        return old_since(root, lib, str(lib.workspace_release(root) or ""), bool(lib.release_notice_on(root)), today)
    except Exception:
        return ""


def release(root: Path) -> dict:
    """About Garrick: the release the workspace runs (`number`, "" where unknown), the line `check.py --version` gives
    (`installed`, None where unknown), whether the check for a newer Garrick is on and its cadence in days (off and daily
    where it cannot be read), and a band kept outside the workspace from another commit (`stale`),
    what GitHub last answered (`last`), and the full report of the last update (`report`)."""
    lib = own_lib(root)
    read = getattr(lib, "workspace_release", None)
    try:
        number = str(read(root) or "") if callable(read) else ""
    except Exception:
        number = ""
    on, every = getattr(lib, "release_notice_on", None), getattr(lib, "release_every", None)
    try:
        choice = (bool(on(root)) if callable(on) else False, 7 if callable(every) and every(root).days == 7 else 1)
    except Exception:
        choice = (False, 1)
    found = getattr(lib, "stale_bands", None)
    try:
        stale = [str(x) for x in (found(root) if callable(found) else [])]
    except Exception:
        stale = []
    return {"number": number, "installed": installed_line(root), "notice_on": choice[0], "notice_every": choice[1], "stale": stale,
            "last": last_answer(root, lib, number), "report": update_report(root),
            "from": old_since(root, lib, number, choice[0], dt.date.today())}


def usage_on(root: Path) -> bool:
    """Whether the App counts which cards are opened (#651): on unless the settings say false."""
    lib = prefs_lib(root)
    try:
        return (lib.preferences(root) if lib is not None else {}).get("usage-counts") is not False
    except Exception:
        return True


def walls(root: Path) -> dict:
    """Each zone's walled flag as System/context.md gives it, and whether they are still read from the Parties and Zones
    tables (the update to zone walls is not accepted yet)."""
    lib = own_lib(root)
    try:
        ctx = lib.load_context(root) if lib is not None and callable(getattr(lib, "load_context", None)) else {}
    except Exception:
        ctx = {}
    return {"flags": {str(z): bool(v) for z, v in (ctx.get("zone_walled") or {}).items()}, "pending": bool(ctx.get("pending"))}


def own_way(lib, jobs: Optional[Dict[str, dict]]) -> Dict[str, str]:
    """Event -> a plain sentence, for each row whose job's launchd plist sets GARRICK_NOTIFY or GARRICK_NOTIFY_CMD: that job
    sends its notice its own way, past the switch, so the row says where it goes and its box is not in use."""
    out: Dict[str, str] = {}
    try:
        jobs_ = jobs or {}
        over = getattr(lib, "override", None)
        for event, (names, said) in NOTIFY_JOBS.items():
            job = next((jobs_[n] for n in names if n in jobs_), {})
            env = {str(k): str(v) for k, v in (job.get("env") or {}).items()}
            kinds = over(env) if callable(over) else ()
            if kinds:
                out[event] = ("Sent by %s to the command you set, not by this switch." if "GARRICK_NOTIFY_CMD" in kinds
                              else "Sent by %s as its own Mac notice, not by this switch.") % said
    except Exception:
        return {}
    return out


def notifications(root: Path, jobs: Optional[Dict[str, dict]] = None, extras: Optional[Path] = None) -> Optional[dict]:
    """The six notices and their switches, the minutes a long task takes, quiet hours (notifications.py), which rows a
    job sends its own way, and whether a Telegram chat is paired (`phone_paired`, #966; never which). None where notifications.py is not there."""
    lib = notify_lib(root)
    if lib is None or not hasattr(lib, "TELL"):
        return None
    try:
        cfg = lib.settings(root)
    except Exception:
        return None
    if callable(getattr(lib, "with_phone", None)):            # a notifications.py older than the phone choice has none, and no row is drawn
        cfg = dict(cfg, phone=cfg.get("phone") is True)
    return {"settings": cfg, "tell": [[e, label] for e, label in lib.TELL], "after_max": lib.AFTER_MAX, "own_way": own_way(lib, jobs),
            "notify_set_up": notify_set_up(lib, root), "phone_paired": phone_paired(root, extras)}


def phone_paired(root: Path, extras: Optional[Path]) -> bool:
    """Whether a private Telegram chat is paired with this workspace, as the sender itself reads it."""
    sender = _extra(extras, "telegram_delivery", ("pairing",))
    try:
        return sender is not None and sender.pairing(Path(root)) is not None
    except Exception:
        return False


def notify_set_up(lib, root: Path) -> bool:
    """Whether notifications are set up for an assistant on this computer, as the page's rows say it ("Not set up yet"): notifications.py's
    hooks(), only looking, names one as "on". False where it cannot say."""
    try:
        return any(str(v).startswith("on") for v in lib.hooks(Path(root)).values())
    except Exception:
        return False


def machine(root: Path, extras: Optional[Path]) -> dict:
    """This computer's role, its name and the home server's, as machine.py reads them: one computer with no name where
    there is no role file."""
    box = _extra(extras, "outbox")
    try:
        mod = box._machine(root) if box else None
        rec = mod.read() if mod else {}
        return {"role": str(rec.get("role") or "solo"), "name": str(rec.get("name") or ""), "server": str(rec.get("server") or "")}
    except Exception:
        return {"role": "solo", "name": "", "server": ""}


def channels(root: Path, extras: Optional[Path]) -> Optional[dict]:
    """Ask's and Telegram's tier, effort and autonomy, what the last capability check found, the Telegram receiver's state
    line, and the actions waiting for a yes. None where the channels cannot be read."""
    ch = _extra(extras, "channels", ("settings", "kept", "CHANNELS"))
    if ch is None:
        return None
    try:
        cfg = ch.settings(root)
        cap = ch.kept() or {"ok": True}
    except Exception:
        return None
    out = {"settings": cfg, "capability": cap, "names": list(ch.CHANNELS), "tiers": list(ch.TIERS), "efforts": list(ch.EFFORTS),
           "levels": {c: list(ch.LEVELS_FOR[c]) for c in ch.CHANNELS}, "telegram": None, "held": None}
    state = _extra(extras, "channel_state", ("row",))
    try:
        out["telegram"] = state.row() if state else None
    except Exception:
        out["telegram"] = None
    hold = _extra(extras, "hold", ("listing",))
    try:
        out["held"] = list(hold.listing()) if hold else None
    except Exception:
        out["held"] = None
    return out


@contextlib.contextmanager
def _tools_path(root: Path):
    """The workspace's System/tools/ first on the path while fade.py is loaded or asked, as it would be run there; the path
    and the modules it imported put back after, so nothing of one workspace stays for another."""
    path, before = list(sys.path), set(sys.modules)
    sys.path.insert(0, str(Path(root) / "System" / "tools"))
    try:
        yield
    finally:
        sys.path[:] = path
        for k in set(sys.modules) - before:
            sys.modules.pop(k, None)


def fade_lib(root: Path):
    """The workspace's own System/tools/fade.py; None when there is none, it does not load, or it lacks settings() and counts()."""
    src = Path(root) / "System" / "tools" / "fade.py"
    if not src.is_file():
        return None
    try:
        key = (str(src), src.stat().st_mtime_ns, "fade")
    except OSError:
        return None
    if key not in _MODS:
        mod = None
        name = "garrick_settings_fade"
        try:
            with _tools_path(root):
                spec = importlib.util.spec_from_file_location(name, str(src))
                mod = importlib.util.module_from_spec(spec)
                sys.modules[name] = mod             # its dataclasses look their module up by name
                spec.loader.exec_module(mod)
            if not (callable(getattr(mod, "settings", None)) and callable(getattr(mod, "counts", None))):
                mod = None
        except Exception:
            mod = None
        _MODS[key] = mod
    return _MODS[key]


def memory(root: Path, wikis: Iterable[str] = ("Meetings", "Knowledge")) -> Optional[dict]:
    """How older material fades: fade.py's settings and counts for each wiki, its two sentences (`age_said`, `wake_said`),
    and each wiki's full list where the last review wrote one. `error` names the kind of fault when fade.py gave no
    settings; `unreadable` is there, and True, when the settings file cannot be read. None where fade.py is not there."""
    lib = fade_lib(root)
    if lib is None:
        return None
    out = {"age_said": getattr(lib, "AGE_SAID", None), "wake_said": getattr(lib, "WAKE_SAID", None), "error": None,
           "settings": None, "counts": None, "full_list": {}}
    try:
        with _tools_path(root):
            out["settings"] = lib.settings(root)
            readable = getattr(lib, "settings_readable", None)
            if callable(readable) and not readable(root):
                out["settings"].pop("related", None)     # not a choice: Settings must not save it back
                out["unreadable"] = True                 # and Settings says the file cannot be read, not that the helper is older
            out["counts"] = lib.counts(root)
        cfg = out["settings"]
        cfg["wikis"], cfg["kinds"], cfg["pins"]          # the keys the section reads
    except Exception as e:
        out["error"] = type(e).__name__
        out["settings"] = out["counts"] = None
        return out
    paths = getattr(lib, "proposal_paths", None)
    for w in wikis:
        if w not in out["counts"]:
            continue
        path = paths(root, w)[0] if callable(paths) else Path(root) / "System" / "generated" / "fade" / ("%s.md" % w)
        if Path(path).is_file():
            out["full_list"][w] = _shown(Path(path), Path(root))
    return out


def guard(root: Path, extras: Optional[Path]) -> Optional[dict]:
    """The read guard as Settings shows it: whether its hook is registered, its mode and cross-wall choice, both tool lists,
    whether the connector filter can run, and what its log holds from the last week, as settings_guard.py reads them
    (`state`; each line's time as ISO text); and whether the assistant here is Codex. None where it cannot be read."""
    sg = _extra(extras, "settings_guard", ("read_state", "guard_block"))
    lib = prefs_lib(root)
    if sg is None or lib is None:
        return None
    try:
        state = sg.read_state(root, lib)
    except Exception:
        return None
    would = {z: [dict(i, when=i["when"].isoformat() if isinstance(i.get("when"), dt.datetime) else i.get("when")) for i in items]
             for z, items in (state.get("would") or {}).items()}
    ch = _extra(extras, "channels", ("assistant",))
    try:
        codex = ch.assistant() == "codex" if ch else False
    except Exception:
        codex = False
    return {"state": dict(state, would=would), "codex": codex}


def remote(root: Path) -> dict:
    """Remote access as Settings shows it: what the extra's own `state.py` says (`System/remote/state.py`, standard library, run on the
    Python macOS ships), or `{"installed": False, ...}` where the extra is not in this workspace or does not read. Reads; the extra's state
    folder is not made and nothing is written."""
    mod = _load(Path(root) / "System" / "remote" / "state.py", "garrick_settings_remote_state", ("view", "installed"))
    try:
        return dict(mod.view(Path(root))) if mod is not None else {"installed": False, "name": "Remote access"}
    except Exception:
        return {"installed": False, "name": "Remote access"}


def tidy(root: Path) -> str:
    """Whether Garrick tidies by itself, read as the tidy-ups read it (finding_queue.tidy_mode): "auto" unless the file says otherwise or cannot
    be read."""
    try:
        data = json.loads((Path(root) / "System" / "garrick-settings.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return "auto"
    except (OSError, ValueError):
        return "ask"
    return "auto" if not isinstance(data, dict) or data.get("tidy", "auto") == "auto" else "ask"


def choices(root: Path, extras: Optional[Path] = None) -> dict:
    """The choices Opening work and Look keep in System/garrick-settings.json, as saved and with nothing checked against a list of
    apps, colours or icons (those lists are the drawer's): `launchers` (the apps on each card: a dict of name to on or off, or a list
    of the names on, or None when nothing is saved; the 0.79.0 two-row form read as one row), `default` (what a click on a thread
    does, or None), `resume_in` and `open_with` (Settings' two choices, from `default` and the `open-with` key by
    view_launchers.carried; None where nothing is chosen), `zones` (a zone's colour and icon, strings only), `graph` (a kind's colour, strings only) and `graph_place`
    ("overview", or "window"), and `tidy` ("auto", or "ask", for a value nobody knows and a file that cannot be read too). The page drew these from the same file, in its own script and not from this document (#650)."""
    lib = prefs_lib(root)
    try:
        saved = lib.preferences(root) if lib is not None else {}
        raw = lib.read_settings(root) if lib is not None and callable(getattr(lib, "read_settings", None)) else {}
    except Exception:
        saved, raw = {}, {}
    on, default = saved.get("launchers"), saved.get("default")
    merged = getattr(_extra(extras, "prefs"), "launchers_merged", None)       # the status extra's own reading of the 0.79.0 rows
    if callable(merged):
        try:
            on, default = merged(on, default)
        except Exception:
            pass
    launchers = _load(HERE / "view_launchers.py", "garrick_settings_launchers", ("carried",))
    resume_in, open_with = launchers.carried(default, saved.get("open-with")) if launchers is not None else (None, None)
    zones = {}
    for zone, given in (saved.get("zones") if isinstance(saved.get("zones"), dict) else {}).items():
        if isinstance(given, dict):
            style = {k: v for k, v in given.items() if k in ("color", "icon") and isinstance(v, str) and v}
            if style:
                zones[str(zone)] = style
    graph = saved.get("graph")
    graph = {str(k): v for k, v in graph.items() if isinstance(v, str) and v} if isinstance(graph, dict) else {}
    place = raw.get("graph-place")
    return {"launchers": on if isinstance(on, (dict, list)) else None, "default": default if isinstance(default, str) else None,
            "resume_in": resume_in, "open_with": open_with,
            "zones": zones, "graph": graph, "graph_place": place if place in ("overview", "window") else "overview",
            "tidy": tidy(root)}


# --------------------------------------------------------------------------- what differs from Garrick's defaults (#1072)

ABSENT = object()


def _at(data, path):
    for key in path:
        data = data.get(key, ABSENT) if isinstance(data, dict) else ABSENT
        if data is ABSENT:
            return ABSENT
    return data


def values(root: Path, extras: Optional[Path] = None) -> dict:
    """Each value Settings keeps, by its place in the settings file ("memory.pins.todo"): `{"default", "value", "stored", "differs"}`.
    `default` is this Garrick's, `value` what holds now, `stored` whether the file has it, and `differs` whether it has it and it is not
    the default. It says that a value differs and never that somebody chose it: a Garrick before 0.116.0 saved a whole section at a time, so
    a stored value may be an older default. `row` is True: the helper beside this document saves one row at a time (`change`), which an
    older one does not, also where the settings cannot be read: nothing is said there of a value nobody can see, and no whole section is asked for."""
    lib = prefs_lib(root)
    try:
        if lib is None or not (callable(getattr(lib, "settings_readable", None)) and lib.settings_readable(root)):
            return {"row": True, "of": {}}
        raw = dict(lib.read_settings(root), **lib.preferences(root))
    except Exception:
        return {"row": True, "of": {}}
    out: Dict[str, dict] = {}

    def add(path, default, value=ABSENT):
        kept = _at(raw, path)
        stored = kept is not ABSENT
        now = value if value is not ABSENT else kept if stored else default
        out[".".join(path)] = {"default": default, "value": now, "stored": stored, "differs": stored and now != default}

    for key, default in (("ask", True), ("usage-counts", True), ("tidy", "auto"), ("graph-place", "overview"), ("release-notice", False),
                         ("release-notice-every", 1), ("read-guard-cross-zone", "deny")):
        kept = _at(raw, (key,))
        good = kept is ABSENT or type(kept) is type(default) and (key != "release-notice-every" or kept in (1, 7))
        add((key,), default, ABSENT if good else default)
    merged = getattr(_extra(extras, "prefs"), "launchers_merged", None)
    on, default = raw.get("launchers"), raw.get("default")
    if callable(merged):
        try:
            on, default = merged(on, default)
        except Exception:
            pass
    for way in ("note", "preview", "finder", "cmux", "codex", "claude"):
        now = way in on if isinstance(on, list) else (on.get(way, True) is not False if isinstance(on, dict) else True)
        add(("launchers", way), True, now)
        out["launchers." + way]["stored"] = isinstance(on, (list, dict)) and way in on
        out["launchers." + way]["differs"] = not now
    launchers = _load(HERE / "view_launchers.py", "garrick_settings_launchers", ("carried",))
    resume, shows = launchers.carried(default, raw.get("open-with")) if launchers is not None else (None, None)
    # Resume in and Open with have no fixed default: with nothing chosen, Garrick takes the first way this Mac has.
    out["resume-in"] = {"default": None, "value": resume, "stored": resume is not None, "differs": False}
    out["open-with"] = {"default": "note", "value": shows or "note", "stored": shows is not None, "differs": shows == "finder"}
    for kind in ("zones", "graph"):
        given = raw.get(kind) if isinstance(raw.get(kind), dict) else {}
        for name, v in given.items():
            for key, x in (v.items() if isinstance(v, dict) else ()) if kind == "zones" else ((None, v),):
                if isinstance(x, str) and x:
                    add((kind, str(name)) + ((key,) if key else ()), "", x)
    notify = notify_lib(root)
    if notify is not None and callable(getattr(notify, "normal", None)):
        now, base = notify.normal(raw.get("notifications")), notify.normal({})
        base["morning"] = getattr(notify, "MORNING_NEW", base["morning"])      # what a new workspace is given
        for event in now["tell"]:
            add(("notifications", "tell", event), base["tell"][event], now["tell"][event])
        for key in ("on", "from", "to"):
            add(("notifications", "quiet", key), base["quiet"][key], now["quiet"][key])
        for key in ("after", "morning"):
            add(("notifications", key), base[key], now[key])
        if callable(getattr(notify, "with_phone", None)):
            add(("notifications", "phone"), False, now.get("phone") is True)
    ch = _extra(extras, "channels", ("settings", "DEFAULTS", "CHANNELS"))
    if ch is not None:
        try:
            now = ch.settings(root)
            for channel in ch.CHANNELS:
                for key, default in ch.DEFAULTS.items():
                    add(("channels", channel, key), default, now[channel][key])
        except Exception:
            pass
    fade = fade_lib(root)
    try:
        now, base = fade.settings(root), fade.merged({})
        for part in ("wikis", "pins", "nightly"):
            for key in base[part]:
                add(("memory", part, key), base[part][key], now[part][key])
        for key in ("wake", "reach", "related"):
            if key in base:
                add(("memory", key), base[key], now[key])
        for name, kind in base["kinds"].items():         # a kind the workspace added has no default of Garrick's
            for key in ("dormant", "archived"):
                if name in now["kinds"]:
                    add(("memory", "kinds", name, key), kind[key], now["kinds"][name][key])
    except Exception:
        pass
    out["desk-agent"] = {"default": "claude", "value": desk_agent(root), "stored": desk_agent(root) != "claude", "differs": desk_agent(root) != "claude"}
    return {"row": True, "of": out}


# --------------------------------------------------------------------------- the document

def read(root, extras: Optional[Path] = None, jobs: Optional[Dict[str, dict]] = None, only: Optional[Iterable[str]] = None) -> dict:
    """What Settings shows, as one JSON-serialisable document. `extras` is the folder of the status extra; `jobs` this Mac's
    launchd agents as the page reads them (the notice rows need their environment); `only` names the parts to read, from
    `PARTS`, and a part not asked for is left out and not read. Reads; never writes."""
    root = Path(root)
    parts = set(PARTS) if only is None else set(only)
    out: dict = {"api": API}
    if "desk" in parts:
        out["desk_agent"] = desk_agent(root)
    if "flags" in parts:
        out["flags"] = preview_flags(root)
    if "release" in parts:
        out["release"] = release(root)
    if "usage" in parts:
        out["usage_counts"] = usage_on(root)
    if "walls" in parts:
        out["walls"] = walls(root)
    if "notifications" in parts:
        out["notifications"] = notifications(root, jobs, extras)
    if "channels" in parts:
        out["channels"] = channels(root, extras)
    if "memory" in parts:
        out["memory"] = memory(root)
    if "machine" in parts or "guard" in parts:
        out["machine"] = machine(root, extras)
    if "guard" in parts:
        out["read_guard"] = guard(root, extras)
    if "remote" in parts:
        out["remote"] = remote(root)
    if "choices" in parts:
        out.update(choices(root, extras))
    if "values" in parts:
        out["values"] = values(root, extras)
    return out
