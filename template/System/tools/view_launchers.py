#!/usr/bin/env python3
"""view_launchers.py: which apps a project or a thread can be opened in, and why one cannot, as one document the core builds and
the App only draws (0.90.0, L1).

Until 0.89.1 `status.py` asked the Mac while it built the page (`launcher_state()`, `launchers_installed()`, `launcher_choices()`).
This module is the one reader. It never starts an app and never writes a file. What only the App knows (which apps are
installed and able) is given as an argument; `state()` reads folders of apps it is handed, which a test fills with fake ones.

    state(folders, mac=True)                   -> {key: None | why}       what `status.launcher_state()` answered
    installed(state)                           -> (key, ...)              the keys that will work, in the order the page offers them
    document(installed, why=None, left_out=()) -> LAUNCHERS
    ways(installed, on, default, folder=True, host=True) -> WAYS         what a row offers and which one runs on a click
    carried(default, open_with)                -> (resume_in, open_with)  the two choices of Settings › Opening work, from what is saved (0.99.0)

What the caller gives, because only the App knows it:

    installed  the keys of the apps that will work on this Mac, in the order the page offers them
    why        {key: reason} for the ones that will not, where the caller knows; a key left out of both is not installed
    left_out   keys that work but were left out when the page was built (`--no-cmux`)
    on         the choices Settings keeps: {key: bool} (a key not named is on), and `note` the same
    default    the app a click on a name opens: a key, or "note"

The document (every field name is stable; `tests/test_contract_launchers.py` holds each one)

    LAUNCHERS {"api": 1,
               "installed": ["finder", "cmux"],          # the apps that will work, in the page's order
               "launchers": [LAUNCHER, ...]}             # every launcher, in the page's order

    LAUNCHER  {"key": "cmux", "label": "cmux", "verb": "Open in cmux",     # the row's words; Finder says "Reveal in Finder"
               "ok": true,                                                  # it will work here
               "why": null | "Not installed on this computer",              # why it will not
               "new_session": false}                                         # it opens a new session through its URL scheme (Claude, Codex)

    WAYS      {"ways": ["note", "finder", "cmux"],       # what the Resume menu lists, in the page's order: the apps, a divider, the folder and the note
               "default": "note",                         # what Resume itself runs
               "main": "Resume"}                          # the button's word
"""
from __future__ import annotations

import plistlib
import sys
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

sys.dont_write_bytecode = True

API = 1

# key, label, bundle id, the names its .app may carry: the order the page offers them, as `status.LAUNCHERS` has it.
LAUNCHERS = (("finder", "Finder", "com.apple.finder", ()),
             ("cmux", "cmux", "com.cmuxterm.app", ("cmux",)),
             ("codex", "Codex", "com.openai.codex", ("Codex", "ChatGPT")),
             ("claude", "Claude", "com.anthropic.claudefordesktop", ("Claude",)))
VERB = {"finder": "Reveal in Finder", "cmux": "Open in cmux", "codex": "Codex", "claude": "Claude"}
# The apps that open a new session through their URL scheme, and the scheme each must register.
NEW_SESSION = {"claude": ("claude", "Claude"), "codex": ("codex", "Codex")}
RESUME = {"cmux": "Resume in cmux", "claude": "Resume in Claude", "codex": "Resume in Codex", "finder": "Open folder", "note": "Open the note"}

NOT_ON_A_MAC = "Opening an app is a Mac's own; this page was built elsewhere"
NOT_INSTALLED = "Not installed on this computer"
NO_NEW_SESSION = "Installed, but this version cannot open a new session: update the %s app"
LEFT_OUT = "Left out when this page was built"

FIELDS = {
    "launchers": ("api", "installed", "launchers"),
    "launcher": ("key", "label", "verb", "ok", "why", "new_session"),
    "ways": ("ways", "default", "main"),
}


def url_schemes(app: Path) -> Tuple[str, ...]:
    """The URL schemes an app's Info.plist registers (CFBundleURLTypes), lower case; none when it does not read."""
    try:
        with (app / "Contents" / "Info.plist").open("rb") as f:
            types = plistlib.load(f).get("CFBundleURLTypes")
    except (OSError, ValueError, plistlib.InvalidFileException):
        return ()
    out: List[str] = []
    for t in types if isinstance(types, list) else []:
        for scheme in (t.get("CFBundleURLSchemes") if isinstance(t, dict) else None) or []:
            if isinstance(scheme, str):
                out.append(scheme.lower())
    return tuple(out)


def bundle_id(app: Path) -> Optional[str]:
    try:
        with (app / "Contents" / "Info.plist").open("rb") as f:
            return plistlib.load(f).get("CFBundleIdentifier")
    except (OSError, ValueError, plistlib.InvalidFileException):
        return None


def mac_app(name: str, folders: Iterable[Path]) -> Optional[Path]:
    for folder in folders:
        app = Path(folder) / (name + ".app")
        if app.is_dir():
            return app
    return None


def state(folders: Iterable[Path], mac: bool = True) -> Dict[str, Optional[str]]:
    """Every launcher, to None where it will work or to why it will not, from the folders given (the page's were
    /Applications and ~/Applications). An app is known by its bundle id, so the ChatGPT app is not taken for Codex; one with
    no readable Info.plist is taken at its name. Reads; never opens an app."""
    folders = list(folders)
    if not mac:
        return {key: NOT_ON_A_MAC for key, _, _, _ in LAUNCHERS}
    out: Dict[str, Optional[str]] = {}
    for key, _, bundle, names in LAUNCHERS:
        if key == "finder":
            out[key] = None                      # every Mac has it
            continue
        app = next((a for a in (mac_app(name, folders) for name in names) if a is not None and bundle_id(a) in (bundle, None)), None)
        if app is None:
            out[key] = NOT_INSTALLED
        elif key in NEW_SESSION and NEW_SESSION[key][0] not in url_schemes(app):
            out[key] = NO_NEW_SESSION % NEW_SESSION[key][1]
        else:
            out[key] = None
    return out


def installed(found: Dict[str, Optional[str]]) -> Tuple[str, ...]:
    """The keys that will work, in the order the page offers them."""
    return tuple(key for key, _, _, _ in LAUNCHERS if found.get(key) is None and key in found)


def document(installed_keys: Iterable[str], why: Optional[Dict[str, Optional[str]]] = None, left_out: Iterable[str] = ()) -> dict:
    """LAUNCHERS: what each launcher is and whether it works, from what the caller gives. A key the caller names as installed
    works; any other has the reason given, else that it is not installed. A key left out of the build says so."""
    have = [str(k) for k in installed_keys or ()]
    why = why or {}
    left = set(left_out or ())
    rows = []
    for key, label, _, _ in LAUNCHERS:
        ok = key in have and key not in left
        reason = None if ok else (LEFT_OUT if key in have else (why.get(key) or NOT_INSTALLED))
        rows.append({"key": key, "label": label, "verb": VERB[key], "ok": ok, "why": reason, "new_session": key in NEW_SESSION})
    return {"api": API, "installed": [k for k, _, _, _ in LAUNCHERS if k in have and k not in left], "launchers": rows}


RESUME_KEYS = ("claude", "codex", "cmux")       # the apps that start or join a session: what *Resume in* chooses among (0.99.0, #899)
OPEN_KEYS = ("note", "finder")                  # the ways that show the material: what *Open with* chooses among


def carried(default: object = None, open_with: object = None) -> Tuple[Optional[str], Optional[str]]:
    """(*Resume in*, *Open with*) as saved, each None where nothing is chosen and its own default holds. Until 0.99.0 one key, `default`, held
    what a click did: an assistant's app there is *Resume in*, and Finder or the note is *Open with*. `open-with`, the new key, wins for *Open
    with* where a file has both. Reads two values and writes nothing: the file stays as it is until a person changes a choice."""
    resume = default if isinstance(default, str) and default in RESUME_KEYS else None
    if isinstance(open_with, str) and open_with in OPEN_KEYS:
        return resume, open_with
    return resume, default if isinstance(default, str) and default in OPEN_KEYS else None


def ways(installed_keys: Iterable[str], on: Optional[Dict[str, bool]] = None, default: str = "note", folder: bool = True,
         host: bool = True) -> dict:
    """What a row of Your work offers (the page's `Panel.opener`): the note unless Settings turned it off, then the apps that are
    on and installed where the row has a folder and the host is the App. When the default is not among them it is the first.
    The menu lists the apps (cmux, Claude, Codex), then the folder and the note."""
    on = on or {}
    have = [k for k, _, _, _ in LAUNCHERS if k in set(installed_keys or ()) and on.get(k) is not False]
    found = ([] if on.get("note") is False else ["note"]) + (have if folder and host else [])
    if not found:
        found = ["note"]
    if default not in found:
        default = found[0]
    apps = [k for k in ("cmux", "claude", "codex") if k in found]
    rest = [k for k in ("finder", "note") if k in found]
    return {"ways": apps + rest, "default": default, "main": "Resume"}
