"""App cases of the Settings the app draws (0.93.0, S3, S4): the window ⌘, opens, the eight sections read from the helper's `settings` document, the request each control
sends, the role refusal beside the role, and what the app keeps for itself, checked in the scratch app's own defaults.

tools/app_check.py attaches them: `attach(names)` hands this file its helpers and adds the cases to CASES. Each case feeds the app a `settings` document of its own (the
core's `view_settings.read` of the fixture workspace, with values changed so that none is a default; invented names only) and acts as a person does: ⌘, opens the window,
a press on a control is the press a screen reader sends (the accessibility tree), a menu or a typed field is set through the model's own method. What a control must send is
held against the page's own: for the notices, the older pages and the apps on each card, the page's dialog (hidden while the app draws Settings) is set to the same values
and its own script says its request; for the rest the request is the one the page's script builds, written out here.

An accessibility read, a pointer or a key is posted only with the lid open (`ioreg ... AppleClamshellState` says No) and the scratch app the front app of its own events: a case
that cannot be judged says "not run: lid closed" and counts as run, never as a pass (it raises Cannot).
"""
import copy
import json
import os
import plistlib
import re
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

A = None          # tools/app_check.py, as the run loaded it
ROOT = Path(__file__).resolve().parent.parent
SCRATCH = "local.garrick.status.scratch"
LEAST = 640       # settingsWidthLeast in AppSettings.swift: the window's least width, in points
SIZES = (LEAST, 1280)
SHOTS = {"dir": os.environ.get("APP_CHECK_SETTINGS_SHOTS")}
WINDOW = {}       # the Settings window's content area as the last accessibility read gave it (x, y, w, h), in screen points
sys.path[:0] = [str(ROOT / "extras" / "status"), str(ROOT / "template" / "System" / "tools")]


class _Names:
    """The names of tools/app_check.py, read as attributes whichever way the file was loaded."""

    def __init__(self, names):
        self._names = names

    def __getattr__(self, name):
        try:
            return self._names[name]
        except KeyError:
            raise AttributeError(name)


def traced(case):
    """A case that says where it failed, when the run asks for it (APP_CHECK_TRACE=1): an assertion's message is not always the place."""
    import functools
    import traceback

    @functools.wraps(case)
    def run(d, fx, base):
        try:
            return case(d, fx, base)
        except Exception:
            if os.environ.get("APP_CHECK_TRACE"):
                sys.stderr.write(traceback.format_exc())
            raise
    return run


def attach(names):
    global A
    A = _Names(names)
    names["CASES"].extend((name, traced(case)) for name, case in CASES)


# ---- the screen -------------------------------------------------------------------------------------------------------

def lid_open():
    """Whether the lid is open: an accessibility read, a pointer or a key is judged only then."""
    try:
        out = subprocess.run("ioreg -r -k AppleClamshellState -d 4 | grep AppleClamshellState", shell=True, capture_output=True, text=True, timeout=20).stdout
    except (OSError, subprocess.SubprocessError):
        return True
    return "Yes" not in out


def need_screen():
    if not lid_open():
        raise A.Cannot("not run: lid closed (an accessibility read of the Settings window is not judged with the lid shut)")


# ---- the documents the app is fed -------------------------------------------------------------------------------------

@contextmanager
def fixture_home(fx):
    """The core's readers see the fixture's home folder, never this Mac's: its settings, its assistants' hook files, its remote state."""
    keep = {k: os.environ.get(k) for k in ("HOME", "GARRICK_REMOTE_HOME", "GARRICK_REMOTE_LAUNCHCTL", "GARRICK_DESK_CONFIG")}
    os.environ["HOME"] = str(fx.home)
    os.environ["GARRICK_REMOTE_HOME"] = str(fx.base / "remote-state")
    os.environ["GARRICK_REMOTE_LAUNCHCTL"] = str(fx.base / "no-launchctl-here")
    os.environ.pop("GARRICK_DESK_CONFIG", None)
    try:
        yield
    finally:
        for k, v in keep.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def seed(fx, **over):
    """The helper's `settings` document for the fixture workspace, with every value changed from its default so that a control that shows the default shows a fault."""
    import view_launchers
    import view_settings
    with fixture_home(fx):
        doc = view_settings.read(fx.ws, ROOT / "extras" / "status", {})
    doc = json.loads(json.dumps(doc))
    doc["launchers"] = {"note": True, "preview": False, "finder": True, "cmux": False, "codex": False, "claude": True}
    doc["default"] = "finder"
    doc["resume_in"], doc["open_with"] = view_launchers.carried("finder")          # the two choices the helper reads from that one (0.99.0)
    doc["desk_agent"] = "codex"
    doc["zones"] = {"Work": {"color": "Teal", "icon": "briefcase"}, "Personal": {"color": "Rose"}}
    doc["graph"] = {"project": "Teal", "thread": "Indigo"}
    doc["graph_place"] = "window"
    n = doc["notifications"]["settings"]
    n["tell"].update({"needs-you": False, "finished": True, "todo-summary": False, "context-summary": True, "job-failed": False, "release": True})
    n["after"], n["quiet"], n["morning"] = 7, {"on": True, "from": "21:30", "to": "06:45"}, "each"
    ch = doc["channels"]
    ch["settings"]["ask"] = {"tier": "opus", "effort": "high", "autonomy": "full"}
    ch["settings"]["telegram"] = {"tier": "haiku", "effort": "low", "autonomy": "read"}
    ch["telegram"] = {"state": "running", "said": "", "last": ""}
    ch["held"] = [{"what": "send a note to Acme", "where": "mail", "channel": "ask", "hours_left": 5}]
    mem = doc["memory"]["settings"]
    mem["wikis"] = {"Meetings": False, "Knowledge": True}
    mem["kinds"]["meetings"].update({"dormant": 5, "archived": 14})
    mem["kinds"]["newsletters"].update({"dormant": 4, "archived": 10})
    mem["kinds"]["reports"].update({"dormant": 20, "archived": None})
    mem["pins"] = {"thread": False, "project": True, "todo": False, "pinned": True}
    mem["wake"], mem["reach"], mem["nightly"] = False, "working", {"on": False, "min": 25}
    doc["memory"]["counts"]["Knowledge"].update({"working": 12, "dormant": 3, "to_dormant": 2})
    doc["release"].update({"number": "0.93.0", "notice_on": True, "notice_every": 7})
    doc["notifications"]["notify_set_up"] = False
    doc["usage_counts"] = False
    doc["read_guard"]["state"].update({"mode": "warn", "cross": "ask", "would": {"Work": [{"when": "2026-12-10T09:05:00", "tool": "mcp__Mail__search", "session": "s1"},
                                                                                           {"when": "2026-12-10T09:00:00", "tool": "Read", "decision": "deny", "session": "s1"}]}})
    doc["read_guard"]["state"]["services"] = [{"name": "Gmail", "choice": "check", "patterns": ["mcp__Gmail__*"], "unmatched": []},
                                              {"name": "Acme Calendar", "choice": "", "patterns": [], "unmatched": []}]
    doc["flags"] = {"effort": False}
    doc["walls"]["flags"] = {"Work": True, "Personal": True, "Example": False}
    for k, v in over.items():
        doc[k] = v
    return with_values(doc)


# Where the document keeps a value of the settings file, as the app reads it (SettingsModel.place in AppSettings.swift).
PLACES = {"release-notice": ("release", "notice_on"), "release-notice-every": ("release", "notice_every"), "usage-counts": ("usage_counts",),
          "graph-place": ("graph_place",), "desk-agent": ("desk_agent",), "open-with": ("open_with",), "resume-in": ("resume_in",)}


def with_values(doc):
    """`values` of the document (#1072) as the helper would say it of what the case changed in it: what differs from Garrick's default is stored and differs."""
    for key, row in doc["values"]["of"].items():
        path = key.split(".")
        at = PLACES.get(key) or ((path[0], "settings") + tuple(path[1:]) if path[0] in ("memory", "notifications", "channels") else tuple(path))
        now = doc
        for k in at:
            now = now.get(k) if isinstance(now, dict) else None
        if now is None and not key.endswith(".archived"):
            continue
        row["value"] = now
        if key != "resume-in":
            row["stored"] = row["differs"] = now != row["default"]
    for kind, colour in (doc.get("graph") or {}).items():
        doc["values"]["of"]["graph." + kind] = {"default": "", "value": colour, "stored": True, "differs": True}
    return doc


def older(doc):
    """The document of a helper from before 0.116.0: it saves a whole section and says nothing of the defaults."""
    doc = copy.deepcopy(doc)
    doc.pop("values", None)
    return doc


def change(path, value):
    """The request of one row: {"verb": "settings", "change": …} with this value at this place and nothing else."""
    for k in reversed(path.split(".")):
        value = {k: value}
    return {"verb": "settings", "change": value}


def remote_view(status="on", **over):
    """What `view_settings.remote()` says of the extra, for a connection with one walled zone and one open one; invented names."""
    v = {"installed": True, "name": "Remote access", "status": status, "port": 8123, "notice": "Turning on {zone} lets this assistant read what it holds.",
         "address": {"adapter": "relay", "url": "https://relay.acme.example", "connector": "https://relay.acme.example/mcp"}, "pairing": {"waiting": True, "locked": False, "request": ""},
         "requests": [{"id": "r1", "name": "Acme phone", "started": "10:02"}, {"id": "r2", "name": "Birch tablet", "started": "10:07"}],
         "steps": [{"key": "pick", "done": True, "text": "Choose how your assistant reaches this Mac", "note": ""}, {"key": "code", "done": False, "text": "Show a code", "note": "Once, for five minutes"}],
         "grants": [{"id": "g1", "name": "Acme phone", "classes": ["read", "write"], "kind": "", "created": "2026-12-01", "last_used": "2026-12-09", "writes": [],
                     "reach": [{"zone": "Work", "walled": True, "read": False, "write": False, "since": ""}, {"zone": "Example", "walled": False, "read": True, "write": True, "since": ""}]}],
         "limits": {"calls_per_minute": 60, "records_per_day": 5000, "body_kb": 256}}
    v.update(over)
    return v


# ---- what a person does ------------------------------------------------------------------------------------------------

def feed(d, doc, **kw):
    """The settings document as the helper would send it. The helper's own is passed over while a case runs, so a case's stays."""
    d.ask("settingsfeed", frozen=True, forced=False, doc=doc, **kw)


def state(d):
    return d.ask("settings")


def sent(d, clear=True):
    """The requests the controls sent since the last read, in order (the owner's own read of what runs is not one)."""
    got = [r for r in state(d)["sent"] if r.get("verb") != "operations" and "reread" not in r and r.get("action") != "waiting"]
    if clear:
        d.ask("settingsfeed", clear=True, frozen=True)
    return got


def rereads(d):
    return [r for r in state(d)["sent"] if "reread" in r]


def view(d, section, width=1280, height=800, dark=False):
    d.ask("settingsact", do="open", text=section)
    d.ask("settingsact", do="section", text=section)
    d.ask("settingsact", do="size", width=width, height=height, dark=dark)
    time.sleep(0.5)


def ax(d):
    """The elements of the Settings window by identifier."""
    need_screen()
    got = d.ask("settingsax")
    if os.environ.get("APP_CHECK_TRACE") and not got["items"]:
        sys.stderr.write("ax: %s\n" % {k: v for k, v in got.items() if k != "items"})
    if not got.get("trusted", True) and not got["items"]:
        raise A.Cannot("not run: the scratch app has no accessibility permission, so its tree is not read")
    WINDOW.update(got.get("win") or {})
    return {i["ident"]: i for i in got["items"]}


def ax_wait(d, ident, seconds=10):
    end = time.time() + seconds
    items = {}
    while time.time() < end:
        items = ax(d)
        if ident in items:
            return items
        time.sleep(0.3)
    tree = d.ask("settingstree").get("tree") if not items else ""
    raise AssertionError("the Settings window has no %s (it has %s)%s" % (ident, sorted(items)[:30], ("; the tree: " + " / ".join(tree)) if tree else ""))


def pick(d, control, title):
    """A menu chosen through the control itself: the item with this title is selected in the pop-up button and its action sent, as a click on the item does."""
    got = d.ask("settingsact", do="set", control=control, title=title)
    assert got.get("ok"), "the menu %s did not take %r: %s" % (control, title, got)
    time.sleep(0.3)


def typed(d, control, value):
    """A field typed in and left with the keyboard, through the field itself (its own editor and its own end of editing)."""
    got = d.ask("settingsact", do="set", control=control, value=value)
    assert got.get("ok"), "the field %s did not take %r: %s" % (control, value, got)
    time.sleep(0.3)


def press(d, ident):
    got = d.ask("settingspress", ident=ident)
    assert got.get("pressed") == 0, "the press on %s did not land: %s" % (ident, got)
    time.sleep(0.3)


def val(items, ident):
    assert ident in items, "no %s in the Settings window (it has %s)" % (ident, sorted(items)[:40])
    it = items[ident]
    return it["value"] if (it["value"] or it["role"] not in ("AXStaticText", "AXHeading", "AXGroup")) else it["label"]


def txt(it):
    """What an element says: its value, or its label for a text the tree gives no value."""
    return it["value"] or it["label"]


def on(items, ident):
    return val(items, ident) in ("1", "true", "True")


def each_view(d, section, check, shot=None, doc=None, shots=(1280,)):
    """The section at the least width and at 1280, light and dark: `check(items)` holds at each. With a `shot` name and a folder asked for, a picture of it."""
    for width in SIZES:
        for dark in (False, True):
            view(d, section, width, 800, dark)
            items = ax_wait(d, "set-heading")
            check(items)
            st = state(d)
            assert st["width"] >= LEAST - 1, "the window is %s wide, less than its least %s" % (st["width"], LEAST)
            held_inside(items, width)
            if shot and SHOTS["dir"] and width in shots:
                shoot(d, shot, dark, width)
    view(d, section, 1280, 800, False)


def held_inside(items, width):
    """No element of the section draws past the window's sides: a row that does not fit at the least width is clipped there, and a label that clips is unread."""
    w = WINDOW
    assert w.get("w"), "the accessibility read did not say where the window is"
    out = []
    for ident, it in items.items():
        if it["w"] <= 0 or ident in ("app-settings",):
            continue
        if it["x"] < w["x"] - 1 or it["x"] + it["w"] > w["x"] + w["w"] + 1:
            out.append((ident, round(it["x"] - w["x"]), round(it["w"]), round(w["w"])))
    assert not out, "elements outside the window at %d: %s" % (width, out[:8])


def shoot(d, name, dark, width=1280):
    folder = Path(SHOTS["dir"])
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / ("Settings, %s - %s - %d.png" % (name, "dark" if dark else "light", width))
    got = d.ask("settingsshot", path=str(path))
    assert got.get("ok"), "no picture of %s: %s" % (name, got)


def headings(items):
    return txt(items.get("set-heading", {"value": "", "label": ""}))


def fold(d, name, inside):
    """A fold opened by pressing its own control, as a person does: it is shut first, it is open after, and what is in it (`inside`) shows only then (M6)."""
    items = ax_wait(d, "set-fold-" + name)
    assert val(items, "set-fold-" + name) == "0" and inside not in items, "the fold %s is not shut when the section opens (it holds %s)" % (name, inside in items)
    press(d, "set-fold-" + name)
    items = ax_wait(d, inside)
    assert val(items, "set-fold-" + name) == "1", "the press on the fold %s did not open it" % name
    press(d, "set-fold-" + name)
    time.sleep(0.3)
    items = ax(d)
    assert val(items, "set-fold-" + name) == "0" and inside not in items, "a second press on the fold %s did not shut it" % name
    press(d, "set-fold-" + name)
    return ax_wait(d, inside)


def more(d, name, inside=None):
    """*More choices* of a section, open whatever state it was left in, by a press on its own control."""
    ident = "set-fold-" + (name if name.startswith("graph") else "more-" + name)
    if val(ax_wait(d, ident), ident) != "1":
        press(d, ident)
    return ax_wait(d, inside) if inside else ax(d)


def clean(d):
    try:
        d.ask("settingsfeed", frozen=True, folds=[])
        d.ask("settingsact", do="close")
        d.ask("settingsfeed", frozen=False, forced=False, off=True, clear=True)
        d.ask("bridge", clear=True)
    except Exception:
        pass


# The page's words (page_tree, page_section, page_words, page_slabs, words_are_the_pages) retired in 0.98.0's fix round (M1 of its review):
# each case held the window's words to the same section of a page built for the comparison, and no build writes one now. The window's
# words are held against the last tag's window by tools/settings_controls.py, as tests/retired_gates.json says.


# ---- ⌘, and the page's dialog ---------------------------------------------------------------------------------------------

def case_command_comma_opens_settings_in_a_window_of_its_own(d, fx, base):
    """⌘, is the menu's key equivalent: it opens the app's Settings window. A section asked for opens the window at it. Without a helper's
    document the app draws no Settings. (Until 0.97.0 the page's own dialog was held shut beside it, and a page link asked for a section;
    there is no page now, P7b.)"""
    need_screen()
    try:
        feed(d, seed(fx))
        st = state(d)
        assert st["enabled"] and not st["open"], st
        d.ask("settingsact", do="key", text="cmd-,")
        end = time.time() + 10
        while time.time() < end and not state(d)["open"]:
            time.sleep(0.2)
        st = state(d)
        assert st["open"], "⌘, did not open the Settings window: %s" % st
        d.ask("settingsact", do="close")
        assert not state(d)["open"]
        d.ask("settingsact", do="open", text="remote")
        end = time.time() + 10
        while time.time() < end and not state(d)["open"]:
            time.sleep(0.2)
        st = state(d)
        assert st["open"] and st["section"] == "remote", "the window did not open at Remote access: %s" % st
        d.ask("settingsact", do="close")
        d.ask("settingsfeed", off=True)
        assert not state(d)["enabled"], state(d)
    finally:
        clean(d)


# ---- Opening work -------------------------------------------------------------------------------------------------------

def fake_apps(folder, *which):
    """Apps the window can see in a folder of the case's own: a cmux and a Claude as the scan reads them (a bundle id and, for Claude, its URL scheme)."""
    table = {"cmux": ("cmux", "com.cmuxterm.app", None), "claude": ("Claude", "com.anthropic.claudefordesktop", "claude")}
    for key in which:
        name, bundle, scheme = table[key]
        info = folder / (name + ".app") / "Contents"
        info.mkdir(parents=True, exist_ok=True)
        plist = {"CFBundleIdentifier": bundle}
        if scheme:
            plist["CFBundleURLTypes"] = [{"CFBundleURLSchemes": [scheme]}]
        with (info / "Info.plist").open("wb") as f:
            plistlib.dump(plist, f)


def case_settings_opening_work_reads_the_document_and_sends_the_pages_request(d, fx, base):
    """Opening work: the apps on each card, *Resume in* and *Open with*, the assistant in a new cmux tab, and the menu's rows, as the document and the app say them; an app that is not
    here says why on its row; a press on a box or a choice in a menu sends one request with both halves. The one default of before 0.99.0 is shown in its own half. Unticking the way
    *Resume* or *Open* runs moves it to the next one that is on, and the section says so."""
    need_screen()
    empty = fx.base / "no-apps"
    empty.mkdir(exist_ok=True)
    d.ask("launcherfolders", folders=[str(empty)])
    try:
        doc = seed(fx)
        feed(d, doc)

        def check(items):
            assert val(items, "set-heading") == "Opening work", val(items, "set-heading")
            assert val(items, "set-open-with") == "finder", "Open with says %s" % val(items, "set-open-with")       # the one default of before 0.99.0, in its own half
            assert val(items, "set-resume-in") == "" and txt(items["set-hint-resume-in"]) == "None of cmux, Codex and Claude is on this computer.", items.get("set-hint-resume-in")
            assert val(items, "set-menu-show") in ("0", "1")
            assert "set-menu-hotkey" in items and "set-menu-login" in items
            if "set-launch-note" not in items:                 # More choices is shut: its line says what in it is not the default
                assert txt(items["set-note-more-says-launchers"]) == "Not Garrick's default: Apps in the menus, Assistant in a new cmux tab.", items.get("set-note-more-says-launchers")
                return
            for k, want in (("note", True), ("preview", False), ("finder", True), ("cmux", False), ("codex", False), ("claude", True)):
                assert on(items, "set-launch-" + k) == want, "the box of %s says %s, the document says %s" % (k, on(items, "set-launch-" + k), want)
            for k in ("cmux", "codex", "claude"):
                assert "set-hint-launch-" + k in items and txt(items["set-hint-launch-" + k]) == "Not installed on this computer", "no reason on %s: %s" % (k, items.get("set-hint-launch-" + k))
                assert not items["set-launch-" + k]["enabled"], "the box of %s is not greyed out" % k
            assert "set-desk-agent" not in items, "the assistant of a new cmux tab is drawn while cmux is not here"
        each_view(d, "launchers", check, shot="Opening work")
        more(d, "launchers", "set-launch-note")
        each_view(d, "launchers", check, shot="Opening work, More choices")
        items = ax(d)
        sent(d)
        press(d, "set-launch-preview")
        got = sent(d)
        assert got == [change("launchers.preview", True)], "the box sent %s" % got
        pick(d, "open-with", "The note")
        got = sent(d)
        assert got == [change("open-with", "note")], "Open with sent %s" % got
        items = ax(d)
        assert on(items, "set-launch-preview") and val(items, "set-open-with") == "note", "the window did not follow the change"
        # M3: unticking the way Open runs moves Open to the other one, and the section says so; what the person chose stays in the file
        pick(d, "open-with", "Finder")
        sent(d)
        press(d, "set-launch-finder")
        assert sent(d) == [change("launchers.finder", False)]
        items = ax(d)
        assert val(items, "set-open-with") == "note", "a way that is off is still what Open runs"
        assert "Open now opens the note." in txt(items["set-note-launch"]), items.get("set-note-launch")
        # apps here, none of them ticked: each can be chosen, and the choice ticks it. No row sends the person to another row first (#1072).
        apps = fx.base / "some-apps"
        apps.mkdir(exist_ok=True)
        fake_apps(apps, "cmux", "claude")
        d.ask("launcherfolders", folders=[str(apps)])
        none = seed(fx, launchers={k: False for k in ("note", "preview", "finder", "cmux", "codex", "claude")}, default=None, resume_in=None, open_with=None)
        feed(d, none)
        view(d, "launchers")
        items = ax_wait(d, "set-resume-in")
        assert not any("below first" in txt(i) for i in items.values()), "a row sends the person to another row"
        pick(d, "resume-in", "Claude")
        assert sent(d) == [{"verb": "settings", "change": {"default": "claude", "launchers": {"claude": True}}}], sent(d, clear=False)
        pick(d, "open-with", "Finder")
        assert sent(d) == [{"verb": "settings", "change": {"open-with": "finder", "launchers": {"finder": True}}}]
        # the assistant of a new cmux tab is chosen through its menu
        feed(d, seed(fx))
        view(d, "launchers")
        ax_wait(d, "set-desk-agent")
        press(d, "set-launch-cmux")
        assert sent(d) == [change("launchers.cmux", True)]
        pick(d, "desk-agent", "Claude Code")
        assert sent(d) == [change("desk-agent", "claude")]
        pick(d, "resume-in", "cmux")
        assert sent(d) == [change("default", "cmux")]
        # unticking the app Resume runs moves it to the next one that is on; Resume in keeps the choice in the file and says what opens until it is ticked again
        press(d, "set-launch-cmux")
        assert sent(d) == [change("launchers.cmux", False)]
        items = ax(d)
        assert "Resume now opens Claude." in txt(items["set-note-launch"]), "the section does not say Resume moved"
        assert txt(items["set-hint-resume-in"]) == "cmux is not ticked, so Resume opens Claude." and val(items, "set-resume-in") == "claude", items.get("set-hint-resume-in")
        # the files of before 0.99.0 know one default and refuse a request that names *Open with*: it is never sent to them, by no change and not by the second one either
        # (and one from before 0.116.0 takes the whole section)
        whole = older(seed(fx))
        feed(d, whole)
        press(d, "set-launch-preview")
        assert sent(d) == [{"verb": "settings", "launchers": ["note", "preview", "finder", "claude"], "default": "finder", "open-with": "finder"}]
        old = older(seed(fx, default="cmux"))
        del old["resume_in"], old["open_with"]
        feed(d, old)
        sent(d)
        for ident in ("set-launch-finder", "set-launch-finder", "set-launch-cmux"):
            press(d, ident)
            got = sent(d)
            assert len(got) == 1 and set(got[0]) == {"verb", "launchers", "default"}, "to older files %s sent %s" % (ident, got)
        feed(d, old)
        press(d, "set-launch-cmux")                  # off in the seed: ticked, so that Resume runs it
        pick(d, "resume-in", "Claude")
        got = sent(d)
        assert set(got[-1]) == {"verb", "launchers", "default"} and got[-1]["default"] == "claude", "to older files Resume in sent %s" % got
        pick(d, "open-with", "Finder")
        assert sent(d) == [], "Open with sent a request older files cannot keep"
        items = ax(d)
        assert "Update Garrick, then choose again." in txt(items["set-note-launch"]) and val(items, "set-open-with") == "note", "the section does not say why Open with stays"
    finally:
        d.ask("launcherfolders", folders=None)
        clean(d)


def case_settings_click_shortcuts(d, fx, base):
    """Send a click to the scratch window and let it route the next key without giving the field focus by hand. While a field has the keyboard it shows "Press keys..." in place
    of the stored shortcut (K2); Escape, a click elsewhere and a taken shortcut each put the stored one back."""
    need_screen()
    subprocess.run(["defaults", "delete", SCRATCH], capture_output=True)
    prompt = "Press keys\u2026"
    try:
        feed(d, seed(fx))
        sent(d)
        for section, field, key, code, mods in (
            ("launchers", "set-menu-hotkey", "hotkey", "KeyK", ["cmd", "shift"]),
            ("ask", "set-menu-askkey", "askHotkey", "KeyJ", ["ctrl", "cmd"]),
            ("ask", "set-menu-dictkey", "askDictationKey", "KeyD", ["alt"]),
        ):
            view(d, section)
            if field == "set-menu-dictkey":
                more(d, "ask", "set-menu-dictation")
                pick(d, "menu-dictation", "My dictation app")
            ax_wait(d, field)
            assert state(d)["app"]["recording"] is False, field
            click = d.ask("settingsact", do="clickfield", ident=field)
            assert click.get("focused") and state(d)["app"]["recording"], "%s did not record on click: %s" % (field, click)
            took = d.ask("settingsact", do="windowkey", code=code, mods=mods, shows=field)
            assert (took.get("shows") or "").endswith(code[-1]), "%s reads %r at once after the shortcut was taken, not the new one" % (field, took.get("shows"))
            time.sleep(0.5)
            saved = scratch_default(key) or ""
            assert code in saved and all(mod in saved for mod in mods), (field, saved)
            stored = val(ax(d), field)
            assert code[-1] in stored, (field, stored)
            for how in ("escape", "clickaway", "resign"):
                click = d.ask("settingsact", do="clickfield", ident=field)
                assert click.get("focused") and state(d)["app"]["recording"], "%s did not record on a second click: %s" % (field, click)
                time.sleep(0.3)
                got = val(ax(d), field)
                assert got == prompt, "%s shows %r while it records, not %r (stored %r)" % (field, got, prompt, stored)
                if how == "escape":
                    d.ask("settingsact", do="windowkey", code="Escape", mods=[])
                else:
                    d.ask("settingsact", do=how)          # a click on blank space, or the window stops being the key window (L8)
                time.sleep(0.3)
                assert state(d)["app"]["recording"] is False, "%s still records after %s" % (field, how)
                assert val(ax(d), field) == stored, "%s shows %r after %s, not %r" % (field, val(ax(d), field), how, stored)
                assert scratch_default(key) == saved, "%s changed the saved shortcut of %s" % (how, field)
        # L1: the last field has the keyboard; the section changes with no `leave`, and the app's hot keys come back
        d.ask("settingsact", do="clickfield", ident="set-menu-dictkey")
        assert state(d)["app"]["recording"], "the last field should be recording"
        view(d, "walls")
        for _ in range(20):
            if state(d)["app"]["recording"] is False:
                break
            time.sleep(0.25)
        assert state(d)["app"]["recording"] is False, "a section change left the shortcut recording on"
        assert sent(d) == [], "a shortcut was sent to the helper"
        if SHOTS["dir"]:                  # the picture seeds: each field idle with its shortcut, recording and empty, at the least width and at 1280, light and dark
            for section, field, name in (("launchers", "set-menu-hotkey", "menu shortcut"), ("ask", "set-menu-askkey", "Ask shortcut"), ("ask", "set-menu-dictkey", "Dictation shortcut")):
                for width in SIZES:
                    for dark in (False, True):
                        view(d, section, width, 800, dark)
                        if field == "set-menu-dictkey":
                            pick(d, "menu-dictation", "My dictation app")
                        ax_wait(d, field)
                        shoot(d, "K1 %s idle" % name, dark, width)
                        d.ask("settingsact", do="clickfield", ident=field)
                        time.sleep(0.4)
                        shoot(d, "K1 %s recording" % name, dark, width)
                        d.ask("settingsact", do="leave")
                        time.sleep(0.3)
                press(d, field + "-clear")            # the empty field, idle
                time.sleep(0.4)
                for width in SIZES:
                    for dark in (False, True):
                        view(d, section, width, 800, dark)
                        ax_wait(d, field)
                        shoot(d, "K2 %s empty" % name, dark, width)
    finally:
        subprocess.run(["defaults", "delete", SCRATCH], capture_output=True)
        clean(d)


def case_settings_the_menus_rows_and_shortcuts_are_the_apps_own_and_keep_in_its_own_domain(d, fx, base):
    """The menu's rows on Opening work and the Ask box's shortcut: Show the menu, its shortcut and Clear, the Finder button, and the Ask box's shortcut with Clear are
    pressed and typed as a person does (a shortcut by a key sent to its field), and each is kept in the scratch app's own settings, never sent to page_action.py. The app
    takes no system-wide key under --drive, and Open in Finder's pane is not opened."""
    need_screen()
    subprocess.run(["defaults", "delete", SCRATCH], capture_output=True)
    try:
        feed(d, seed(fx))
        view(d, "launchers")
        items = ax_wait(d, "set-menu-hotkey")
        sent(d)
        before = on(items, "set-menu-show")
        press(d, "set-menu-show")
        time.sleep(0.5)
        assert state(d)["app"]["menubar"] is (not before), "Show the menu did not change what the app keeps: %s" % state(d)["app"].get("menubar")
        press(d, "set-menu-show")
        assert state(d)["app"]["menubar"] is before
        # a key sent to the field is taken as the shortcut (⌘⇧K), shown in the field and kept
        d.ask("settingsact", do="keyevent", ident="set-menu-hotkey", code="KeyK", mods=["cmd", "shift"])
        time.sleep(0.5)
        assert scratch_default("hotkey") is not None and "KeyK" in scratch_default("hotkey"), "the shortcut was not kept: %s" % scratch_default("hotkey")
        items = ax_wait(d, "set-menu-hotkey")
        assert "K" in val(items, "set-menu-hotkey"), "the field does not show the shortcut: %r" % val(items, "set-menu-hotkey")
        press(d, "set-menu-hotkey-clear")
        time.sleep(0.4)
        assert "KeyK" not in (scratch_default("hotkey") or ""), "Clear did not clear the shortcut"
        # a plain key is refused with the page's sentence, and nothing is kept
        d.ask("settingsact", do="keyevent", ident="set-menu-hotkey", code="KeyK", mods=[])
        time.sleep(0.3)
        assert "Use \u2318, \u2303 or \u2325 with the key." in txt(ax(d)["set-hint-menu-hotkey"]), txt(ax(d)["set-hint-menu-hotkey"])
        more(d, "launchers")
        # the Finder button hands the pane to the app, which opens none under --drive
        assert "set-menu-finder" in ax(d), "Opening work draws no Finder button (M6: a window without it must not pass)"
        press(d, "set-menu-finder")
        assert "finder-extensions" in state(d)["opened"], state(d)["opened"]
        # the Ask box's shortcut and Clear, on the Ask section
        view(d, "ask")
        ax_wait(d, "set-menu-askkey")
        d.ask("settingsact", do="keyevent", ident="set-menu-askkey", code="KeyJ", mods=["ctrl", "cmd"])
        time.sleep(0.5)
        assert "KeyJ" in (scratch_default("askHotkey") or ""), "the Ask shortcut was not kept: %s" % scratch_default("askHotkey")
        press(d, "set-menu-askkey-clear")
        time.sleep(0.4)
        assert "KeyJ" not in (scratch_default("askHotkey") or "")
        assert [r for r in sent(d) if r.get("verb") == "page_action"] == [], "a choice of the app's own was sent"
    finally:
        subprocess.run(["defaults", "delete", SCRATCH], capture_output=True)
        clean(d)


# ---- Ask ----------------------------------------------------------------------------------------------------------------

def case_settings_ask_reads_the_document_and_sends_the_pages_request(d, fx, base):
    """Ask: the Ask box, Answers and how far it may go for Ask and for Telegram, what waits for your yes, and Set up Telegram; each request is the page's."""
    need_screen()
    try:
        feed(d, seed(fx))

        def check(items):
            assert val(items, "set-heading") == "Ask"
            assert val(items, "set-ch-ask-answers") == "fuller", "Ask's Answers is not Fuller"
            assert val(items, "set-ch-telegram-answers") == "faster", "Telegram's Answers is not Faster"
            assert val(items, "set-ch-ask-autonomy") == "full" and val(items, "set-ch-telegram-autonomy") == "read"
            assert "set-note-held" in items and txt(items["set-note-held"]) == "Nothing runs until you say so:"
        each_view(d, "ask", check, shot="Ask")
        items = ax(d)
        sent(d)
        pick(d, "ch-ask-answers", "Faster")
        pick(d, "ch-telegram-answers", "Fuller")
        pick(d, "ch-telegram-autonomy", "Act")
        pick(d, "ch-ask-autonomy", "Read")
        press(d, "set-menu-ask")
        got = sent(d)
        want = [{"verb": "channel-answers", "channel": "ask", "answers": "faster"}, {"verb": "channel-answers", "channel": "telegram", "answers": "fuller"},
                change("channels.telegram.autonomy", "act"), change("channels.ask.autonomy", "read"), change("ask", False)]
        assert got == want, "the requests are %s, not %s" % (got, want)
        # Telegram is not set up: one line, no choice, and the button hands the words to the assistant
        doc = seed(fx)
        doc["channels"]["telegram"] = {"state": "off", "said": "", "last": ""}
        feed(d, doc)
        items = ax_wait(d, "set-telegram-setup")
        assert "set-ch-telegram-answers" not in items and "set-ch-telegram-autonomy" not in items, "Telegram's settings are drawn while no chat is connected"
        assert txt(items["set-note-telegram-service"]) == "Telegram is not connected."
        press(d, "set-telegram-setup")
        assert state(d)["handed"][-1:] == ["set up Telegram"], state(d)["handed"]
    finally:
        clean(d)


# ---- Notifications ------------------------------------------------------------------------------------------------------

def page_notify_request(d, tell, after, quiet, morning):
    """The page's own request for these values, as its script (GarrickNotify.request in status.py) builds it: every switch, the minutes kept
    from 0 to 240, the quiet hours and the morning summary. Until 0.97.0 the page in the window was set to them and asked (P7e)."""
    return {"tell": {k: bool(v) for k, v in tell.items()}, "after": max(0, min(240, int(after))),
            "quiet": {"on": bool(quiet["on"]), "from": quiet["from"] or "22:00", "to": quiet["to"] or "07:00"}, "morning": morning}


def case_settings_notifications_read_the_document_and_send_the_pages_request(d, fx, base):
    """Notifications: the six switches, the minutes, quiet hours and the morning summary; a change sends the page's whole notifications request."""
    need_screen()
    try:
        doc = seed(fx)
        feed(d, doc)
        tell = doc["notifications"]["settings"]["tell"]

        def check(items):
            assert val(items, "set-heading") == "Notifications"
            assert "set-nt-release" not in items, "the notice of a newer Garrick is not beside Check for updates"
            for e in ("needs-you", "finished", "todo-summary", "context-summary", "job-failed"):
                assert on(items, "set-nt-" + e) == tell[e], "the switch %s says %s, the document %s" % (e, on(items, "set-nt-" + e), tell[e])
            assert "set-n-after" not in items and val(items, "set-n-from") == "21:30" and val(items, "set-n-to") == "06:45"
            assert on(items, "set-n-quiet")
            if "set-n-morning" in items:
                assert val(items, "set-n-morning") == "each"
            else:
                assert txt(items["set-note-more-says-notify"]) == "Not Garrick's default: Morning summary.", items.get("set-note-more-says-notify")
        each_view(d, "notify", check, shot="Notifications")
        more(d, "notify", "set-n-morning")
        each_view(d, "notify", check, shot="Notifications, More choices")
        items = ax(d)
        # the hint "Not set up yet" is the document's own answer: shown while notifications are not set up for an assistant here, gone when they are
        assert doc["notifications"]["notify_set_up"] is False
        unset = "Not set up yet. Ask your assistant to set up notifications."
        assert txt(items["set-hint-nt-needs-you"]) == unset and txt(items["set-hint-nt-finished"]) == unset + " A task that ran 7 minutes or more.", items["set-hint-nt-finished"]
        done = copy.deepcopy(doc)
        done["notifications"]["notify_set_up"] = True
        feed(d, done)
        items = ax_wait(d, "set-nt-finished")
        assert txt(items["set-hint-nt-finished"]) == "A task that ran 7 minutes or more." and "set-hint-nt-needs-you" not in items, "the hint stays after notifications are set up"
        feed(d, doc)
        ax_wait(d, "set-hint-nt-finished")
        sent(d)
        press(d, "set-nt-finished")
        press(d, "set-n-quiet")
        typed(d, "n-from", "20:00")
        typed(d, "n-to", "08:15")
        pick(d, "n-morning", "One for all zones")
        got = sent(d)
        want = [change("notifications.tell.finished", False), change("notifications.quiet.on", False), change("notifications.quiet.from", "20:00"),
                change("notifications.quiet.to", "08:15"), change("notifications.morning", "all")]
        assert got == want, "the requests are %s, not %s" % (got, want)
        # the two summaries are one box once they agree, which a press on either makes them do; one box changes both
        press(d, "set-nt-todo-summary")
        assert sent(d) == [change("notifications.tell.todo-summary", True)]
        items = ax(d)
        assert "set-nt-context-summary" not in items and txt(items["set-label-nt-todo-summary"]) == "the morning summary is ready", sorted(i for i in items if "summary" in i)
        press(d, "set-nt-todo-summary")
        assert sent(d) == [{"verb": "settings", "change": {"notifications": {"tell": {"todo-summary": False, "context-summary": False}}}}]
        # a helper from before 0.116.0 takes the page's whole section
        feed(d, older(doc))
        press(d, "set-nt-finished")
        want = page_notify_request(d, dict(tell, finished=False), 7, {"on": True, "from": "21:30", "to": "06:45"}, "each")
        assert sent(d) == [{"verb": "settings", "notifications": want}]
        # a time the page would refuse is said and not sent
        typed(d, "n-from", "25:99")
        assert sent(d) == [] and "notify" in state(d)["bad"], "a time that is no time was sent"
    finally:
        clean(d)


# ---- Older pages --------------------------------------------------------------------------------------------------------

def page_memory_request(d, cfg):
    """The page's own request for these values, as its script (GarrickMemory.request in status.py) builds it: each wiki, each kind with its
    wiki, types, domains, months and Never archive (archived at least dormant), the pins and the three more choices. Until 0.97.0 the page
    in the window was set to them and asked (P7e)."""
    kinds = {}
    for k, v in cfg["kinds"].items():
        kinds[k] = {"wiki": v.get("wiki"), "types": v.get("types"), "domains": v.get("domains"), "dormant": v["dormant"],
                    "archived": None if v["archived"] is None else max(v["dormant"], v["archived"])}
    out = {"wikis": {k: bool(v) for k, v in cfg["wikis"].items()}, "kinds": kinds, "pins": {k: bool(v) for k, v in cfg["pins"].items()},
           "wake": bool(cfg["wake"]), "reach": "dormant" if cfg["reach"] != "working" else "working",
           "nightly": {"on": bool(cfg["nightly"]["on"]), "min": cfg["nightly"]["min"]}}
    if "related" in cfg:                  # the related-notes switch (L2), sent only when the helper's document has it
        out["related"] = cfg["related"] is True
    return out


def case_settings_older_pages_read_the_document_and_send_the_pages_request(d, fx, base):
    """Older pages: each wiki's switch, each kind's months and Never archive, what keeps a page working, the three more choices and the morning summary's number."""
    need_screen()
    try:
        doc = seed(fx)
        feed(d, doc)
        cfg = doc["memory"]["settings"]

        def check(items):
            assert val(items, "set-heading") == "Older pages"
            assert not on(items, "set-mem-wiki-Meetings") and on(items, "set-mem-wiki-Knowledge") and "set-mem-old" not in items, "two wikis that differ are not two boxes"
            assert "set-differs-mem-wiki-Meetings" in items and "set-differs-mem-wiki-Knowledge" not in items, "the note does not stand under the wiki that differs"
            assert txt(items["set-mem-ready"]) == "2 pages are ready.", items.get("set-mem-ready")
            if "set-mem-pin-todo" not in items:
                assert "set-mem-meetings-dormant" not in items and "Months" in txt(items["set-note-more-says-memory"]), items.get("set-note-more-says-memory")
                return
            assert val(items, "set-mem-meetings-dormant") == "5" and val(items, "set-mem-meetings-archived") == "14"
            assert on(items, "set-mem-reports-never") and not on(items, "set-mem-meetings-never")
            assert val(items, "set-mem-reports-dormant") == "20"
            assert "set-memory-count-Knowledge" in items and txt(items["set-memory-count-Knowledge"]) == "Knowledge: 12 working · 3 dormant. 2 pages would move.", items.get("set-memory-count-Knowledge")
        each_view(d, "memory", check, shot="Older pages")
        # the closed fold is opened for the pins, as a person opens it
        fold(d, "more-memory", "set-mem-pin-todo")
        each_view(d, "memory", check, shot="Older pages, More choices")
        items = ax(d)
        assert items["set-mem-reports-archived"]["enabled"] is False, "Archived after takes a number while Never archive is ticked"
        assert items["set-mem-meetings-archived"]["enabled"] is True
        sent(d)
        press(d, "set-mem-reports-never")
        typed(d, "mem-meetings-dormant", 9)
        typed(d, "mem-meetings-archived", 16)
        press(d, "set-mem-pin-todo")
        press(d, "set-m-wake")
        press(d, "set-m-reach")
        press(d, "set-m-night")
        typed(d, "m-min", 30)
        got = sent(d)
        months = max(cfg["kinds"]["reports"]["dormant"], 12)
        want = [change("memory.kinds.reports.archived", months), change("memory.kinds.meetings.dormant", 9), change("memory.kinds.meetings.archived", 16),
                change("memory.pins.todo", True), change("memory.wake", True), change("memory.reach", "dormant"), change("memory.nightly.on", True), change("memory.nightly.min", 30)]
        assert got == want, "the requests are %s, not %s" % (got, want)
        typed(d, "mem-meetings-dormant", 20)                  # later than its archived: both go, so that a page is never archived before it is dormant
        assert sent(d) == [{"verb": "settings", "change": {"memory": {"kinds": {"meetings": {"dormant": 20, "archived": 20}}}}}]
        press(d, "set-mem-meetings-never")
        assert sent(d) == [change("memory.kinds.meetings.never", True)]
        press(d, "set-mem-review")
        assert state(d)["handed"][-1:] == ["what would fade in Knowledge"], state(d)["handed"]
        press(d, "set-mem-wiki-Meetings")
        assert sent(d) == [change("memory.wikis.Meetings", True)]
        press(ax_wait(d, "set-mem-old") and d, "set-mem-old")          # they agree now: one box, which changes both
        assert sent(d) == [{"verb": "settings", "change": {"memory": {"wikis": {"Meetings": False, "Knowledge": False}}}}]
        # a helper from before 0.116.0 takes the page's whole section
        feed(d, older(doc))
        press(d, "set-mem-pin-todo")
        cfg2 = copy.deepcopy(cfg)
        cfg2["pins"]["todo"] = True
        assert sent(d) == [{"verb": "settings", "memory": page_memory_request(d, cfg2)}]
    finally:
        clean(d)


def open_more(d):
    """Opening work's More choices, where the related notes are since 0.116.0."""
    return more(d, "launchers", "set-m-related")


def case_settings_related_notes_switch_reads_the_document_and_sends_the_memory_request(d, fx, base):
    """Opening work, More choices: *Suggest related notes when I open a thread* is on when the document says true, off for any other value, and a press sends the memory
    request through the settings verb with `related` set the other way. A document with no such key (an older helper, which refuses it) draws the switch disabled with one
    line, a press sends nothing, and a change to another memory choice never carries `related`. L2 (#871)."""
    need_screen()
    try:
        for stored, shows, then in ((True, True, False), ("yes", False, True), (None, True, None)):
            doc = seed(fx)
            cfg = doc["memory"]["settings"]
            cfg.pop("related", None)
            if stored is not None:
                cfg["related"] = stored
            feed(d, doc)
            view(d, "launchers")
            items = open_more(d)
            assert "Suggest related notes when I open a thread" in " ".join(txt(i) for i in items.values()), "the row is not drawn"
            assert on(items, "set-m-related") is shows, "related %r shows %s" % (stored, not shows)
            assert ("set-m-related-old" in items) is (then is None), "the one line is drawn only without the key"
            assert items["set-m-related"]["enabled"] is (then is not None), "the switch is enabled only when the document has the key"
            sent(d)
            if then is None:
                got = d.ask("settingspress", ident="set-m-related")          # a disabled switch takes no press; whatever it answers, nothing is sent
                time.sleep(0.3)
                assert sent(d) == [], "a press on the switch of a document without the key sent a request"
                feed(d, older(doc))                       # a helper with no such choice takes the whole section, and another choice never carries this one
                view(d, "memory")
                more(d, "memory", "set-m-wake")
                press(d, "set-m-wake")
                got = sent(d)
                assert len(got) == 1 and got[0]["verb"] == "settings" and "related" not in got[0]["memory"], "another memory choice carried related: %s" % got
                assert got[0]["memory"] == page_memory_request(d, dict(cfg, wake=not cfg["wake"])), got[0]
                continue
            press(d, "set-m-related")
            got = sent(d)
            assert got == [change("memory.related", then)], "pressed from %r, sent %s" % (stored, got)
        # P1: a settings file the helper cannot read: it says so, under the switch, and the switch is off and sends nothing
        broken = seed(fx)
        broken["memory"]["settings"].pop("related", None)
        broken["memory"]["unreadable"] = True
        before = seed(fx)
        before["memory"]["settings"].pop("related", None)
        for doc, ident, words in ((broken, "set-m-related-unreadable", "Garrick cannot read your settings file."), (before, "set-m-related-old", "Update this workspace to change this.")):
            feed(d, doc)
            view(d, "launchers")
            items = open_more(d)
            assert ident in items and txt(items[ident]) == words, "no %r: %s" % (words, sorted(i for i in items if i.startswith("set-m-related")))
            assert items[ident]["y"] >= items["set-m-related"]["y"] + items["set-m-related"]["h"] - 1, "the reason is beside the switch, not under it: %s %s" % (items["set-m-related"], items[ident])
            assert items["set-m-related"]["enabled"] is False
            if ident == "set-m-related-unreadable":
                assert not on(items, "set-m-related") and "set-m-related-old" not in items, items["set-m-related"]
                sent(d)
                d.ask("settingspress", ident="set-m-related")
                time.sleep(0.3)
                assert sent(d) == [], "a press on the switch of an unreadable file sent a request"
        if SHOTS["dir"]:                  # the picture seeds: the row inside More choices, at the least width and at 1280, light and dark
            feed(d, seed(fx))
            for width in SIZES:
                for dark in (False, True):
                    view(d, "launchers", width, 1500, dark)          # tall, so the row under More choices is in the picture
                    open_more(d)
                    shoot(d, "L2 related notes", dark, width)
            for doc, name in ((broken, "P1 related notes unreadable"), (before, "P1 related notes older helper")):
                feed(d, doc)
                for width in SIZES:
                    for dark in (False, True):
                        view(d, "launchers", width, 1500, dark)
                        open_more(d)
                        shoot(d, name, dark, width)
    finally:
        clean(d)


def case_settings_tidy_switch_reads_the_document_and_sends_one_choice(d, fx, base):
    """Older pages: *Tidy small things by itself* shows `tidy` of the document, a press sends that one choice through the settings verb, the night's limit stands
    under it in one sentence, and a document with no such choice (an older helper, which refuses it) draws no row. context-01070 (#970)."""
    need_screen()
    try:
        for value, then in (("auto", "ask"), ("ask", "auto")):
            feed(d, seed(fx, tidy=value))
            view(d, "memory")
            items = ax_wait(d, "set-m-tidy")
            assert on(items, "set-m-tidy") is (value == "auto"), "%s shows %s" % (value, not (value == "auto"))
            assert txt(items["set-m-tidy-limit"]) == (
                "Each night Garrick may use your assistant for up to 10 pages and up to 3 dollars; the rest waits for the next night." if value == "auto"
                else "With this off, Garrick does not use your assistant for these at night; Context asks you instead."), value
            sent(d)
            press(d, "set-m-tidy")
            got = sent(d)
            assert got == [change("tidy", then)], "pressed from %s, sent %s" % (value, got)
        if SHOTS["dir"]:
            feed(d, seed(fx, tidy="auto"))
            for width in SIZES:
                for dark in (False, True):
                    view(d, "memory", width, 900, dark)
                    shoot(d, "X2 tidy switch", dark, width)
        before = seed(fx)
        before.pop("tidy", None)
        feed(d, before)
        view(d, "memory")
        items = ax_wait(d, "set-heading")
        assert "set-m-tidy" not in items and "set-m-tidy-limit" not in items, "an older helper's document has the row"
    finally:
        clean(d)


# ---- Walls --------------------------------------------------------------------------------------------------------------

def guard_doc(fx, mode, **st):
    """The document with the check on reads as `mode` has it, and what the helper says beside it."""
    doc = seed(fx)
    state_ = doc["read_guard"]["state"]
    state_.update({"mode": mode, "cross": "deny", "fault": "", "unreadable": False, "problem": "", "timed_out": 0, "waiting": [], "answered": [],
                   "stopped": {"files": 0, "messages": 0, "asked": 0, "rows": []}, "codex_too": False}, **st)
    doc["read_guard"]["codex"] = False
    return doc


STOPPED = {"files": 2, "messages": 1, "asked": 0, "rows": [{"when": "2026-12-10T09:05:00", "zone": "Work", "what": "held back from Gmail"},
                                                           {"when": "2026-12-10T09:00:00", "zone": "Work", "what": "a file"}]}
WAITING = [{"name": "Birch Recorder", "known": False}, {"name": "Acme Notes", "known": False}]
GUARD_ROWS = ("set-rg-ask", "set-rg-question", "set-rg-stopped", "set-fold-rg-answers", "set-rg-codex")


def case_settings_walls_reads_the_document_and_sends_the_pages_request(d, fx, base):
    """Walls (#1070): each zone's flag and Change…, and one switch for the check on reads. Off shows the switch alone; On adds the tick box and what was stopped."""
    need_screen()
    try:
        feed(d, guard_doc(fx, "off", waiting=WAITING))

        def check(items):
            assert val(items, "set-heading") == "Walls"
            assert val(items, "set-wall-state-Work") == "Walled" and val(items, "set-wall-state-Example") == "Open"
            assert not on(items, "set-rg-on"), "the switch is on in a document that says off"
            assert not [i for i in GUARD_ROWS if i in items], "Off shows more than the switch"
            said = " ".join(txt(i) for i in items.values()).lower()
            assert not [w for w in ("read guard", "connected service", "not decided") if w in said], said
        each_view(d, "walls", check, shot="Walls, Off")
        sent(d)
        press(d, "set-wall-change-Work")
        assert state(d)["handed"][-1:] == ["Make Work open"], state(d)["handed"]
        press(d, "set-rg-on")
        items = ax_wait(d, "set-rg-ask")
        assert on(items, "set-rg-on") and not on(items, "set-rg-ask")
        press(d, "set-rg-ask")
        press(d, "set-rg-on")
        got = sent(d)
        assert got == [{"verb": "read-guard", "mode": "enforce"}, {"verb": "read-guard", "cross": "ask"}, {"verb": "read-guard", "mode": "off"}], got
        feed(d, guard_doc(fx, "enforce", stopped=STOPPED))
        view(d, "walls")
        items = ax_wait(d, "set-rg-stopped")
        assert txt(items["set-rg-stopped"]) == "Stopped in the last 7 days: 2 files and 1 mail or calendar result.", txt(items["set-rg-stopped"])
        items = fold(d, "rg-list", "set-rg-row-0")
        assert txt(items["set-rg-row-0"]) == "10 Dec 09:05, held back from Gmail, in a session in Work", txt(items["set-rg-row-0"])
        d.ask("reply", request={"verb": "read-guard", "mode": "enforce"}, said={"ok": True, "say": "Saved."})
        time.sleep(0.2)
        assert rereads(d), "no `reread` for settings after a change of the check"
    finally:
        clean(d)


def case_settings_walls_asks_about_a_service_only_under_on(d, fx, base):
    """#1070: one question at a time, under On, with the sentence that says what a Yes can cost; the answer is sent and can be changed. On trial: two buttons and no question."""
    need_screen()
    try:
        feed(d, guard_doc(fx, "warn", waiting=WAITING))

        def trial(items):
            assert "set-rg-turn-on" in items and "set-rg-turn-off" in items and not [i for i in GUARD_ROWS if i in items]
            assert "Trying it out: nothing is stopped yet." in " ".join(txt(i) for i in items.values())
        each_view(d, "walls", trial, shot="Walls, on trial")
        sent(d)
        press(d, "set-rg-turn-on")
        assert sent(d) == [{"verb": "read-guard", "mode": "enforce"}]
        feed(d, guard_doc(fx, "enforce", waiting=WAITING))

        def asked(items):
            assert txt(items["set-rg-question"]) == "Does Birch Recorder hold your mail, calendar or messages?"
            assert txt(items["set-rg-unchecked"]) == "Until you answer, Birch Recorder is not checked."
            assert txt(items["set-rg-no-address"]) == "Garrick checks by email address. If this service shows none, your assistant will get nothing from it in a project."
            assert items["set-rg-no-address"]["y"] < items["set-rg-yes"]["y"], "the sentence is not before the Yes"
            assert txt(items["set-rg-more"]) == "Also not checked yet: Acme Notes."
        each_view(d, "walls", asked, shot="Walls, On with an unknown service")
        press(d, "set-rg-yes")
        assert txt(ax_wait(d, "set-rg-question")["set-rg-question"]) == "Does Acme Notes hold your mail, calendar or messages?"
        press(d, "set-rg-no")
        items = fold(d, "rg-answers", "set-svc-change-Birch Recorder")
        assert "set-rg-question" not in items
        press(d, "set-svc-change-Birch Recorder")
        svc = {"verb": "connected-service", "service": "Birch Recorder"}
        assert sent(d) == [dict(svc, choice="check"), {"verb": "connected-service", "service": "Acme Notes", "choice": "leave"}, dict(svc, choice="leave")]
    finally:
        clean(d)


TRIAL = {"lines": ["In the last 7 days it would have stopped 1 mail or calendar result across 1 session in Example.", "In the last 7 days it would have stopped 1 file and asked you about 1 more, across 1 session in Work."],
         "unread": False, "zones": [{"zone": "Example", "rows": [{"when": "2026-12-10T09:05:00", "zone": "Example", "what": "Gmail, would be stopped"}]},
                                    {"zone": "Work", "rows": [{"when": "2026-12-10T09:00:00", "zone": "Work", "what": "Read, would be stopped"},
                                                              {"when": "2026-12-09T18:00:00", "zone": "Work", "what": "Grep, would ask you first"}]}]}


def case_settings_walls_on_trial_shows_what_the_trial_found(d, fx, base):
    """W1 (#1084): on trial, one line for each zone in the helper's words, and *Show* opens the list: when, the tool, whether it would be stopped or asked about, and the session's zone. A
    trial that found nothing has the sentence and no *Show*; a log that cannot be read is said in place of "nothing"; a helper from before draws neither. Off and On draw nothing of it."""
    need_screen()
    rows = {"set-rg-trial-row-0-0": "10 Dec 09:05, Gmail, would be stopped, in a session in Example", "set-rg-trial-row-1-0": "10 Dec 09:00, Read, would be stopped, in a session in Work",
            "set-rg-trial-row-1-1": "09 Dec 18:00, Grep, would ask you first, in a session in Work"}
    mine = lambda items: sorted(i for i in items if i.startswith(("set-rg-trial", "set-fold-rg-trial")))
    try:
        feed(d, guard_doc(fx, "warn", trial=TRIAL), folds=[])

        def found(items):
            assert [txt(items["set-rg-trial-%d" % i]) for i in (0, 1)] == TRIAL["lines"]
            assert items_label(items, "set-fold-rg-trial").startswith("Show") and val(items, "set-fold-rg-trial") == "0" and not [i for i in rows if i in items]
        each_view(d, "walls", found, shot="Walls, on trial with reads")
        press(d, "set-fold-rg-trial")
        ax_wait(d, "set-rg-trial-row-0-0")

        def shown(items):
            assert {i: txt(items[i]) for i in items if i.startswith("set-rg-trial-row-")} == rows, {i: txt(items[i]) for i in items if i.startswith("set-rg-trial-row-")}
        each_view(d, "walls", shown, shot="Walls, on trial with the list open")
        press(d, "set-fold-rg-trial")
        assert not [i for i in rows if i in ax(d)], "Show does not close its list"
        for lines, unread, name in ((["In the last 7 days it would have stopped nothing."], False, "that found nothing"), (["Garrick cannot read what the trial found."], True, "that cannot be read")):
            feed(d, guard_doc(fx, "warn", trial={"lines": lines, "unread": unread, "zones": []}))

            def one(items):
                assert mine(items) == ["set-rg-trial-0"] and txt(items["set-rg-trial-0"]) == lines[0], (mine(items), lines)
            each_view(d, "walls", one, shot="Walls, on trial " + name)
        for mode, st in (("warn", {}), ("off", {"trial": TRIAL}), ("enforce", {"trial": TRIAL})):
            feed(d, guard_doc(fx, mode, **st))
            view(d, "walls")
            assert not mine(ax_wait(d, "set-rg-turn-on" if mode == "warn" else "set-rg-on")), "%s draws a trial" % mode
    finally:
        clean(d)


def case_settings_walls_keeps_the_faults_in_front(d, fx, base):
    """#1070: what stops the check from working is never in a fold: no hook, another version, a settings file or a Parties table that cannot be read, a laptop copy, Codex."""
    need_screen()
    try:
        for mode, st, ident, words in (("off", {"fault": "unregistered"}, "set-note-rg-unregistered", "Nothing is stopped now."),
                                       ("off", {"fault": "version"}, "set-note-rg-version", "another version of Garrick"),
                                       ("enforce", {"unreadable": True}, "set-note-rg-unreadable", "cannot read your settings file"),
                                       ("enforce", {"problem": "parties"}, "set-note-rg-cannot", "held back until this is repaired"),
                                       ("enforce", {"codex_too": True}, "set-note-rg-codex", "In Codex, mail and calendar results are not checked.")):
            feed(d, guard_doc(fx, mode, **st))
            view(d, "walls", 690)
            items = ax_wait(d, ident)
            assert words in txt(items[ident]), txt(items[ident])
            if st.get("unreadable"):        # the hook stops no file then: the page says so, and never the opposite
                assert "notes and files from another walled zone are not stopped" in txt(items[ident]), txt(items[ident])
                assert "can't open notes" not in " ".join(txt(i) for i in items.values())
        feed(d, guard_doc(fx, "enforce", waiting=[{"name": "db", "known": False, "short": True}]))
        view(d, "walls", 690)
        items = ax_wait(d, "set-rg-short")
        assert "another name" in txt(items["set-rg-short"]) and "set-rg-yes" not in items and "set-rg-no" not in items
        doc = guard_doc(fx, "enforce", waiting=WAITING)
        doc["machine"]["role"] = "roaming"
        feed(d, doc)
        view(d, "walls")
        items = ax_wait(d, "set-heading")
        assert "This is set on the home server." in " ".join(txt(i) for i in items.values()) and not [i for i in GUARD_ROWS if i in items]
    finally:
        clean(d)


def case_settings_walls_counts_the_reads_the_guard_gave_up_on(d, fx, base):
    """K3 (#919): on trial and under On, one line says how many checks were given up because they were slow, only when the helper's document counts them and the count is above zero."""
    need_screen()
    try:
        for count, mode, line in ((3, "warn", "gave up on 3 checks"), (1, "warn", "gave up on 1 check "), (0, "warn", None),
                                  (3, "enforce", "gave up on 3 checks"), (0, "enforce", None), (3, "off", None)):
            feed(d, guard_doc(fx, mode, timed_out=count))
            view(d, "walls")
            items = ax_wait(d, "set-rg-turn-on" if mode == "warn" else "set-rg-on")
            if line is None:
                assert "set-rg-slow" not in items, "count %r under %s draws a line: %s" % (count, mode, items.get("set-rg-slow"))
                continue
            text = txt(ax_wait(d, "set-rg-slow")["set-rg-slow"])
            assert text.startswith("In the last 7 days Garrick ") and line in text and text.endswith("because it was slow."), text
    finally:
        clean(d)


# ---- Remote access ------------------------------------------------------------------------------------------------------

def case_settings_remote_access_draws_the_extras_state_and_sends_the_seven_requests(d, fx, base):
    """Remote access: not installed, then installed and on: the address, the waiting sign-ins, the steps, the connection and what it may reach. Each of the seven actions sends the
    page's request: enable, pause, resume, off, pair, zone and revoke."""
    need_screen()
    try:
        feed(d, seed(fx, remote={"installed": False, "name": "Remote access"}))
        view(d, "remote")
        items = ax_wait(d, "set-remote-add")
        assert val(items, "set-remote-state") == "Not installed"
        press(d, "set-remote-add")
        assert state(d)["handed"][-1].startswith("copy the folder extras/remote of my Garrick download"), state(d)["handed"]
        feed(d, seed(fx, remote=dict(remote_view("on"), label="Preview")))          # an extra from before 0.106.0 still sends its label: the app draws none

        def check(items):
            assert val(items, "set-heading") == "Remote access" and val(items, "set-remote-state").lower() == "on"
            assert not [i for i in items if "preview" in str(val(items, i)).lower()] and "set-hint-remote-pill" not in items, "the pane still says Preview (#968)"
            assert "https://relay.acme.example/mcp" == val(items, "set-remote-address")
            assert "set-remote-pause" not in items, "Pause is still drawn"
            assert "set-remote-pair" in items and "set-remote-off" in items and "set-remote-enable" not in items
            assert "set-remote-revoke-g1" in items and "set-remote-request-r1" in items
        each_view(d, "remote", check, shot="Remote access")
        sent(d)
        press(d, "set-remote-off")
        press(d, "set-remote-revoke-g1")
        ax_wait(d, "set-remote-revoke-yes")                     # Revoke asks first (#897)
        press(d, "set-remote-revoke-yes")
        press(d, "set-remote-request-r2")
        press(d, "set-remote-pair")
        got = sent(d)
        want = [{"verb": "remote", "action": "off"}, {"verb": "remote", "action": "revoke", "grant": "g1"},
                {"verb": "remote", "action": "pair", "request": "r2"}]
        assert got[:2] == want[:2] and got[-1] == want[2], "the requests are %s" % got
        # turning a walled zone on shows its notice first and sends nothing until the yes; turning it off goes at once
        fold(d, "reach-g1", "set-remote-g1-Work-read")
        press(d, "set-remote-g1-Work-read")
        assert sent(d) == [], "a walled zone was turned on without its notice"
        press(d, "set-remote-confirm")
        assert sent(d) == [{"verb": "remote", "action": "zone", "grant": "g1", "zone": "Work", "read": True, "write": False, "acknowledged": True}]
        # the Write box asks too, and Cancel on the notice sends nothing and takes the question away
        press(d, "set-remote-g1-Work-write")
        assert sent(d) == [], "Write was turned on without its notice"
        press(d, "set-remote-cancel")
        assert sent(d) == [] and "set-remote-confirm" not in ax(d), "Cancel left the notice or sent a request"
        press(d, "set-remote-g1-Work-write")
        press(d, "set-remote-confirm")
        assert sent(d) == [{"verb": "remote", "action": "zone", "grant": "g1", "zone": "Work", "read": False, "write": True, "acknowledged": True}]
        # a zone turned off goes at once, with no notice
        on_view = remote_view("on")
        on_view["grants"][0]["reach"][0].update({"read": True, "write": False, "since": "2026-12-08"})
        feed(d, seed(fx, remote=on_view))
        ax_wait(d, "set-remote-g1-Work-read")
        press(d, "set-remote-g1-Work-read")
        assert sent(d) == [{"verb": "remote", "action": "zone", "grant": "g1", "zone": "Work", "read": False, "write": False, "acknowledged": False}]
        feed(d, seed(fx, remote=remote_view("on")))
        more(d, "remote", "set-remote-recheck")
        press(d, "set-remote-recheck")
        assert sent(d) == [{"verb": "remote", "action": "enable", "adapter": "relay"}], "Check the address again did not send the saved way"
        feed(d, seed(fx, remote=remote_view("paused")))
        items = ax_wait(d, "set-remote-resume")
        assert "set-remote-pair" not in items and "set-remote-off" in items and txt(items["set-note-remote-paused"]) == "Nothing gets in until you choose Resume."
        press(d, "set-remote-resume")
        assert sent(d) == [{"verb": "remote", "action": "resume"}]
        feed(d, seed(fx, remote=remote_view("off")))
        ax_wait(d, "set-remote-enable")
        press(d, "set-remote-enable")
        assert sent(d) == [{"verb": "remote", "action": "enable", "adapter": "relay"}]
    finally:
        clean(d)


# ---- Look ---------------------------------------------------------------------------------------------------------------

def case_settings_look_reads_the_document_and_sends_the_pages_request(d, fx, base):
    """Look: a colour and an icon for each zone, where the graph is drawn, the graph's colours and Reset colours; each request is the page's."""
    need_screen()
    try:
        feed(d, seed(fx))

        def check(items):
            assert val(items, "set-heading") == "Look"
            assert val(items, "set-zone-color-Work") == "Teal" and val(items, "set-zone-icon-Work") == "briefcase"
            assert val(items, "set-zone-color-Personal") == "Rose" and val(items, "set-zone-color-Example") == ""
            if "set-graph-place" in items:
                assert val(items, "set-graph-place") == "window"
            else:
                assert txt(items["set-note-more-says-look"]) == "Not Garrick's default: The graph, Graph colours.", items.get("set-note-more-says-look")
        each_view(d, "look", check, shot="Look")
        more(d, "look", "set-graph-place")
        each_view(d, "look", check, shot="Look, More choices")
        items = ax(d)
        sent(d)
        pick(d, "zone-color-Example", "Blue")
        pick(d, "zone-icon-Work", "Rocket")
        pick(d, "graph-place", "On the Overview")
        fold(d, "graph-colours", "set-graph-color-meeting")
        pick(d, "graph-color-meeting", "Green")
        press(d, "set-graph-reset")
        got = sent(d)
        want = [change("zones.Example.color", "Blue"), change("zones.Work.icon", "rocket"), change("graph-place", "overview"), change("graph.meeting", "Green"),
                {"verb": "settings", "change": {"graph": {"project": None, "thread": None, "meeting": None}}}]
        assert got == want, "the requests are %s, not %s" % (got, want)
        # the two that were the page's (0.95.0, P2): the app's own setting and views (there is no page control to leave alone since 0.97.0)
        was = state(d)["follows"]
        press(d, "set-graph-follow")
        end = time.time() + 5
        while time.time() < end and state(d)["follows"] is was:
            time.sleep(0.2)
        assert state(d)["follows"] is (not was), "the box did not follow the press"
        press(d, "set-reset-view")
        end = time.time() + 5
        while time.time() < end and state(d)["resets"] != 1:
            time.sleep(0.2)
        assert state(d)["resets"] == 1 and state(d)["follows"] is True, "Reset view did not put the app's views back"
        assert sent(d) == [], "the two controls of the page's own storage sent a request"
    finally:
        clean(d)


# ---- About and This computer --------------------------------------------------------------------------------------------

def case_settings_about_reads_the_document_and_sends_the_pages_request(d, fx, base):
    """About: the release, Check for updates and how often, the count of cards, This computer with its role, and the links."""
    need_screen()
    try:
        feed(d, seed(fx))

        def check(items):
            assert val(items, "set-heading") == "About" and val(items, "set-version") == "Garrick 0.93.0"
            assert on(items, "set-rel-on") and val(items, "set-rel-every") == "7" and on(items, "set-nt-release")
            if "set-usage-on" in items:
                assert not on(items, "set-usage-on")
            else:
                assert txt(items["set-note-more-says-about"]) == "Not Garrick's default: Count which cards I open.", items.get("set-note-more-says-about")
            assert val(items, "set-machine-role-said") == "One computer"
        each_view(d, "about", check, shot="About")
        more(d, "about", "set-usage-on")
        each_view(d, "about", check, shot="About, More choices")
        items = ax(d)
        sent(d)
        pick(d, "rel-every", "Daily")
        press(d, "set-nt-release")
        press(d, "set-rel-on")
        items = ax(d)
        assert not items["set-rel-every"]["enabled"] and "set-nt-release" not in items, "How often, or the notice, is open while Check for updates is off"
        press(d, "set-usage-on")
        press(d, "set-rel-check")
        got = sent(d)
        want = [change("release-notice-every", 1), change("notifications.tell.release", False), change("release-notice", False), change("usage-counts", True), {"verb": "release-check"}]
        assert got == want, "the requests are %s, not %s" % (got, want)
        press(d, "set-link-Report a bug")
        assert state(d)["opened"][-1].startswith("https://github.com/iamvenuti/garrick/issues/new?template=bug.yml"), state(d)["opened"]
        # the role: Change… opens the three choices; a laptop copy needs the home server's name
        press(d, "set-role-change")
        ax_wait(d, "set-role-yes")
        press(d, "set-role-pick-roaming")
        press(d, "set-role-yes")
        assert sent(d) == [], "a laptop copy was sent with no home server named"
        assert "set-role-error" in ax(d), "no sentence says a laptop copy needs the home server's name"
        typed(d, "role-server", "mini")
        typed(d, "role-name", "laptop")
        press(d, "set-role-yes")
        assert sent(d) == [{"verb": "machine-role", "role": "roaming", "name": "laptop", "server": "mini"}]
        # Cancel takes the choices away and sends nothing
        press(d, "set-role-change")
        ax_wait(d, "set-role-no")
        press(d, "set-role-no")
        assert sent(d) == [] and "set-role-yes" not in ax(d), "Cancel left the choices or sent a request"
        assert "set-fold-preview" not in ax(d), "the preview features are still drawn: a person can change nothing there"
    finally:
        clean(d)


def case_settings_a_role_change_refused_while_remote_access_serves_says_its_sentence_beside_the_role(d, fx, base):
    """S4: with remote access on, a role change to a laptop copy is refused by page_action.py itself (its reply is the shape tests/test_role_refusal.py pins from the real script, with a fake service), and the
    section shows "Turn remote access off first. A laptop copy cannot serve it." beside the role, not "This did not finish."."""
    need_screen()
    sentence = "Turn remote access off first. A laptop copy cannot serve it."
    reply = refused_reply(fx, base)
    try:
        feed(d, seed(fx, remote=remote_view("on")))
        view(d, "about")
        ax_wait(d, "set-role-change")
        press(d, "set-role-change")
        ax_wait(d, "set-role-yes")
        press(d, "set-role-pick-roaming")
        d.ask("settingsact", do="set", control="role-server", value="mini")
        press(d, "set-role-yes")
        got = sent(d)
        assert got == [{"verb": "machine-role", "role": "roaming", "server": "mini"}], got
        rereads_before = len(rereads(d))
        d.ask("reply", request=got[0], said=reply)
        time.sleep(0.4)
        assert len(rereads(d)) > rereads_before, "the refusal did not ask for the document again (the reread is the reply's, not the window's opening)"

        def check(items):
            assert val(items, "set-hint-machine-role") == sentence, "the line beside the role is %r" % val(items, "set-hint-machine-role")
            assert "did not finish" not in val(items, "set-hint-machine-role").lower()
            assert val(items, "set-machine-role-said") == "One computer", "the role changed though the change was refused"
        each_view(d, "about", check, shot="About, role refused")
    finally:
        clean(d)


def refused_reply(fx, base):
    """What page_action.py answers to a role change to a laptop copy while remote access serves, in the shape tests/test_role_refusal.py pins from the real script
    (a fake service, a fixture home): the sentence is the reply's `say` and its plain row's band, and the panel's view comes back."""
    sentence = "Turn remote access off first. A laptop copy cannot serve it."
    return {"ok": False, "say": sentence, "failure": "role-remote", "plain": {"say": sentence, "band": sentence, "code": "role-remote"}, "remote_view": remote_view("on")}


def scratch_default(key):
    """One value of the scratch app's own settings domain (never this Mac's): what the app kept for itself."""
    out = subprocess.run(["defaults", "read", SCRATCH, key], capture_output=True, text=True)
    return out.stdout.strip() if out.returncode == 0 else None


def case_settings_the_app_keeps_its_own_choices_in_its_own_domain(d, fx, base):
    """The menu bar item, its style, open at login, the Ask box's close keys and the dictation choice are the app's own: a control on the Opening work and Ask sections keeps
    each in the scratch app's settings domain (`local.garrick.status.scratch`, never this Mac's) and sends nothing to page_action.py. Each is chosen or pressed through the
    control itself (a menu by its item, a box by a press). Open at login is kept, and the scratch app never registers itself among this Mac's login items; a dictation key is
    typed as a shortcut, and no permission is asked for under --drive."""
    need_screen()
    subprocess.run(["defaults", "delete", SCRATCH], capture_output=True)
    try:
        feed(d, seed(fx))
        view(d, "launchers")
        more(d, "launchers", "set-menu-style")
        sent(d)
        pick(d, "menu-style", "Panel from the left")
        press(d, "set-menu-login")
        time.sleep(0.5)
        assert scratch_default("menuStyle") == "left", "the style was not kept in the scratch domain: %s" % scratch_default("menuStyle")
        assert state(d)["app"]["style"] == "left" and state(d)["app"]["login"] in (True, 1), state(d)["app"]
        view(d, "ask")
        more(d, "ask", "set-menu-askclose-click")
        press(d, "set-menu-askclose-click")
        pick(d, "menu-dictation", "My dictation app")
        time.sleep(0.5)
        assert scratch_default("askClose") == "both", "the Ask box's close keys were not kept: %s" % scratch_default("askClose")
        assert scratch_default("askDictation") == "key", scratch_default("askDictation")
        ax_wait(d, "set-menu-dictkey")
        d.ask("settingsact", do="keyevent", ident="set-menu-dictkey", code="KeyD", mods=["alt"])
        time.sleep(0.5)
        assert "KeyD" in (scratch_default("askDictationKey") or ""), "the dictation key was not kept: %s" % scratch_default("askDictationKey")
        press(d, "set-menu-dictkey-clear")
        time.sleep(0.3)
        assert scratch_default("askDictationKey") is None
        pick(d, "menu-dictation", "macOS Dictation")
        time.sleep(0.4)
        assert scratch_default("askDictation") == "macos", scratch_default("askDictation")
        assert state(d)["app"]["askclose"] == "both" and state(d)["app"]["dictation"] == "macos", state(d)["app"]
        assert sent(d) == [], "a choice of the app's own was sent to page_action.py: %s" % sent(d, clear=False)
        items = ax(d)
        assert on(items, "set-menu-askclose-esc") and on(items, "set-menu-askclose-click"), "the window does not show both close keys"
        # each says that it is not Garrick's default, and puts it back in the app's own domain
        press(d, "set-default-askclose")
        press(d, "set-default-dictation")
        time.sleep(0.4)
        items = ax(d)
        assert state(d)["app"]["askclose"] == "escape" and state(d)["app"]["dictation"] == "off" and "set-default-askclose" not in items, state(d)["app"]
    finally:
        subprocess.run(["defaults", "delete", SCRATCH], capture_output=True)
        clean(d)


def case_closing_settings_while_a_field_is_typed_in_keeps_what_was_typed(d, fx, base):
    """A time typed in a field is kept when the window is closed with the keyboard still in the field, as the page's dialog kept it when it closed: the request is
    sent once, with the typed value, and no field is left holding the keyboard."""
    need_screen()
    try:
        feed(d, seed(fx))
        view(d, "notify")
        ax_wait(d, "set-n-from")
        sent(d)
        got = d.ask("settingsact", do="type", ident="set-n-from", text="20:15")
        assert got.get("editing"), "the field was not being typed in: %s" % got
        assert sent(d, clear=False) == [], "a request was sent before the field ended"
        d.ask("settingsact", do="close")
        time.sleep(0.4)
        got = sent(d)
        assert len(got) == 1 and got[0] == change("notifications.quiet.from", "20:15"), "closing did not keep the typed time: %s" % got
        st = state(d)
        assert not st["open"] and not st["typing"], st
    finally:
        clean(d)


# ---- the update's answers (H2) -------------------------------------------------------------------------------------------

BAND_DOWNLOAD = ("The Garrick band was not updated: Garrick could not download the release. "
                 "Check the internet connection, then press Update the band again.")
NEWER = {"ok": True, "release": {"state": "newer", "line": "Garrick 0.94.0 is out. You have 0.93.0.", "url": "https://github.com/iamvenuti/garrick/releases/tag/v0.94.0",
                                 "asked": "2026-12-12T09:41:00"}}


def case_settings_update_now_draws_the_held_files_and_the_three_answers_and_the_report(d, fx, base):
    """H2: Update now meets Garrick files with changes not committed. The window lists them by repository and offers the page's three answers; each answer sends the page's
    request (`held`), and the report of an update that finished (files replaced and added, the .new files, what is left, what the check found) and of one that waits
    (the wall step's text) is drawn in the page's words. Not now takes the offer away, and a press on Check for updates is not open while an answer is awaited.
    (Until 0.98.0 the words were also held to be in status.py's page script; no page is built now, so the window's own words are held, M1 of the review.)"""
    need_screen()
    try:
        feed(d, seed(fx))
        view(d, "about")
        ax_wait(d, "set-rel-check")
        sent(d)
        press(d, "set-rel-check")
        assert sent(d) == [{"verb": "release-check"}]
        assert not ax(d)["set-rel-check"]["enabled"], "Check for updates is open while its answer is awaited"
        d.ask("reply", request={"verb": "release-check"}, said=NEWER)
        items = ax_wait(d, "set-rel-update")
        assert "Asked at" in txt(items["set-hint-rel-on"]) and txt(items["set-hint-rel-on"]).startswith("Garrick 0.94.0 is out."), txt(items["set-hint-rel-on"])
        assert items["set-rel-check"]["enabled"]
        press(d, "set-rel-later")
        assert "set-rel-update" not in ax(d), "Not now left the offer"
        press(d, "set-rel-check")
        d.ask("reply", request={"verb": "release-check"}, said=NEWER)
        ax_wait(d, "set-rel-update")
        sent(d)
        press(d, "set-rel-update")
        assert sent(d) == [{"verb": "release-update"}]
        held = {"ok": True, "release": {"state": "held", "line": "2 Garrick files have changes not committed. Nothing was updated yet.",
                                        "was": "2 Garrick files have changes not committed. Nothing was updated yet.", "needs": [],
                                        "uncommitted": [{"path": "System/rules.md", "repo": "."}, {"path": "AGENTS.md", "repo": "Zones/Work"}]}}
        d.ask("reply", request={"verb": "release-update"}, said=held)

        ax_wait(d, "set-rel-commit")

        def check(items):
            assert txt(items["set-rep-line"]) == "2 Garrick files have changes not committed. Nothing was updated yet."
            assert txt(items["set-rep-files-0"]) == "\u2022 System/rules.md (the workspace)" and txt(items["set-rep-files-1"]) == "\u2022 AGENTS.md (Zones/Work)", \
                (txt(items.get("set-rep-files-0", {"value": "", "label": ""})))
            for ident in ("set-rel-commit", "set-rel-rest", "set-rel-cancel"):
                assert ident in items, "the answer %s is not drawn: %s" % (ident, sorted(i for i in items if "rel" in i or "rep" in i))
        each_view(d, "about", check, shot="About, update held")
        corpus = " ".join(txt(i) for i in ax(d).values())
        for phrase in ("Commit these and update saves these files first, by repository:", "Commit these and update", "Update the rest"):
            assert phrase in corpus, "the words %r are not in the window" % phrase
        press(d, "set-rel-rest")
        assert sent(d) == [{"verb": "release-update", "held": "rest"}], "Update the rest sent %s" % sent(d, clear=False)
        done = {"ok": True, "release": {"state": "updated", "line": "Garrick is now 0.94.0.", "was": "Updated to 0.94.0 from 0.93.0.",
                                        "needs": [{"say": "1 file needs your choice: say \u201cmerge the update\u201d to your assistant.", "act": ""}], "url": "https://github.com/iamvenuti/garrick/releases/tag/v0.94.0",
                                        "replaced": 12, "added": 3, "new": ["System/rules.md"], "split": ["AGENTS.md"], "skipped": [["System/old.md", "not a Garrick file"]],
                                        "then": ["Say merge the update"], "problems": ["one check warned"]}}
        d.ask("reply", request={"verb": "release-update", "held": "rest"}, said=done)
        items = ax_wait(d, "set-rep-need-0")
        assert "System/" not in shown(items) and items["set-rep-ask-0"]["enabled"], "a file is named on the page, or its line has no button"
        press(d, "set-rep-ask-0")
        assert "merge the update" in " ".join(state(d)["handed"]), state(d)["handed"]
        corpus = copied(d)
        assert "12 files replaced, 3 added." in corpus
        for phrase in ("System/rules.md.new", "AGENTS.md", "System/old.md: not a Garrick file", "say \u201cmerge the update\u201d to your assistant.", "After the files:", "The check found:",
                       "one check warned", "Updated to 0.94.0 from 0.93.0."):
            assert phrase in corpus, "%r is not in the report: %s" % (phrase, corpus[-500:])
        own = (ROOT / "extras" / "status" / "app" / "AppSettingsViews.swift").read_text(encoding="utf-8")      # the report's words are the app's own now
        for phrase in ("Written as .new beside the file you changed. Merge each, then remove the .new.", "Instruction files you changed, left as they are (Split):", "Skipped:",
                       "After the files:", "The check found:"):
            assert phrase in own, "the app's Settings do not say %r" % phrase
        # an update that waits shows the text of the wall step; Commit these and update sends the other answer
        d.ask("reply", request={"verb": "release-update"}, said={"ok": True, "release": {"state": "waits", "line": "A step waits for your yes.", "was": "A step waits for your yes.",
                                                                                       "needs": [{"say": "Say \u201cfinish the update\u201d to your assistant.", "act": ""}],
                                                                                       "text": "The wall step: nothing installed."}})
        ax_wait(d, "set-rep-need-0")
        items = ax_wait(d, "set-rep-text")                    # in front: a yes to it is about zones
        assert txt(items["set-rep-text"]) == "The wall step: nothing installed."
        d.ask("reply", request={"verb": "release-update"}, said=held)
        ax_wait(d, "set-rel-commit")
        sent(d)
        press(d, "set-rel-commit")
        assert sent(d) == [{"verb": "release-update", "held": "commit"}]
        d.ask("reply", request={"verb": "release-update", "held": "commit"}, said=held)
        ax_wait(d, "set-rel-cancel")
        press(d, "set-rel-cancel")
        assert "set-rel-commit" not in ax(d) and txt(ax(d)["set-hint-rel-on"]) == "Nothing was changed."
    finally:
        clean(d)


# ---- the update says only what needs you (#955) ----------------------------------------------------------------------------

FULL = {"replaced": 12, "added": 3, "new": [], "split": [], "skipped": [], "problems": [], "commits": ["abc1234 in the workspace"], "was": "Updated to 0.94.0 from 0.93.0.",
        "then": ["Rebuilt Garrick.app: /Users/dana/Applications/Garrick.app. Built with SDK 26.5", "Garrick restarted and now runs 0.94.0."]}
HOOKS_NEED = {"say": "The guard hooks are from an older Garrick.", "act": "hooks-refresh"}
RESTART_NEED = {"say": "Quit Garrick and open it again.", "act": "restart"}


def shown(items):
    return " ".join(txt(i) for i in items.values())


def updated(d, needs, **more):
    """The About section with the reply of an update that finished, and what it left to do."""
    d.ask("reply", request={"verb": "release-update"}, said={"ok": True, "release": dict(FULL, state="updated", line="Garrick is now 0.94.0.", needs=needs, **more)})
    return ax_wait(d, "set-rep-line")


def report_lines(items):
    """What the report shows, by identifier, but the button that copies the whole of it and its warning, which are always there."""
    assert txt(items["set-rep-copy-warning"]) == COPY_WARNING, items.get("set-rep-copy-warning")
    return {k: txt(v) for k, v in items.items() if k.startswith("set-rep-") and not k.startswith("set-rep-copy")}


COPY_WARNING = "It holds the names of your files. Read it before you send it to anybody."


def copied(d, button="set-rep-copy"):
    """The report as the button copies it: under --drive on a pasteboard of the scratch app's own."""
    press(d, button)
    got = [h for h in state(d)["handed"] if h.startswith("copy:")]
    assert got, "the button copied nothing: %s" % state(d)["handed"]
    return got[-1][5:]


def case_settings_an_update_with_nothing_left_to_do_says_all_good_and_nothing_more(d, fx, base):
    """#955: the line and "All good."; the SDK, the restart, the path of the app and the commits are in the report that the button copies, and not on the page."""
    need_screen()
    try:
        feed(d, seed(fx))
        view(d, "about")
        updated(d, [])

        def check(items):
            assert report_lines(items) == {"set-rep-line": "Garrick is now 0.94.0.", "set-rep-good": "All good."}, report_lines(items)
            for word in ("SDK", "/Users", "restarted", "abc1234"):
                assert word not in shown(items), "%r is on the page" % word
        each_view(d, "about", check, shot="About, update all good", shots=SIZES)
        # a failed update never says All good
        d.ask("reply", request={"verb": "release-update"}, said={"ok": True, "say": "x", "release": dict(
            FULL, state="stopped", line="The update did not finish.", needs=[{"say": "Ask your assistant to look at it.", "act": ""}])})
        items = ax_wait(d, "set-rep-need-0")
        assert "set-rep-good" not in items and txt(items["set-rep-line"]) == "The update did not finish.", report_lines(items)
    finally:
        clean(d)


def case_settings_an_update_with_one_thing_to_do_shows_one_line_and_its_button(d, fx, base):
    """#955: the kept hooks' line has a button that sends its request, with no path in it, through the bridge; the answer takes the line away, and what was
    done is in the copied report. A refused one says so in place and keeps the line. A restart is one line with its button, and no second line about the build shows."""
    need_screen()
    try:
        feed(d, seed(fx))
        view(d, "about")
        updated(d, [HOOKS_NEED])
        each_view(d, "about", one, shot="About, update one thing", shots=SIZES)
        sent(d)
        press(d, "set-rep-hooks")
        assert sent(d) == [{"verb": "hooks-refresh"}], sent(d, clear=False)
        items = ax(d)
        assert not items["set-rep-hooks"]["enabled"], "a second press is open while the first is answered"
        d.ask("reply", request={"verb": "hooks-refresh"}, said={"ok": False, "say": "The guard hooks were not updated.", "plain": {
            "code": "hooks-refresh", "band": "The guard hooks were not updated.", "say": "The guard hooks were not updated.", "next": "why"}})
        items = ax_wait(d, "set-rep-need-0")
        assert "The guard hooks were not updated." in shown(items) and "set-rep-good" not in items
        assert items["set-rep-hooks"]["enabled"]
        d.ask("reply", request={"verb": "hooks-refresh"}, said={"ok": True, "say": "The guard hooks are up to date.", "detail": "Kept hooks: ~/kept now holds this Garrick's."})
        items = ax_wait(d, "set-rep-good")
        assert "set-rep-need-0" not in items and "~/kept" not in shown(items), report_lines(items)
        assert "Kept hooks: ~/kept now holds this Garrick's." in copied(d)
        items = updated(d, [RESTART_NEED])
        items = ax_wait(d, "set-rep-need-0")
        said = [txt(v) for v in items.values() if "open it again" in txt(v) or "estart" in txt(v)]
        assert txt(items["set-rep-need-0"]) == RESTART_NEED["say"] and "set-restart" not in items, said
        assert items["set-rep-restart"]["enabled"]
    finally:
        clean(d)


def one(items):
    """One line to do and its button, and nothing else of the report."""
    seen = report_lines(items)
    assert seen.pop("set-rep-hooks", None) is not None, "no button beside the hooks' line: %s" % sorted(items)
    assert seen == {"set-rep-line": "Garrick is now 0.94.0.", "set-rep-need-0": HOOKS_NEED["say"]}, seen


KEPT = ("Garrick is now 0.94.0.\nAll good.\n\nUpdated 12 files.\nRefreshed the wall check in Work.\n"
        "Added 2 allow rules to .claude/settings.json.\nSystem/garrick-version.json now records 0.94.0.")


def case_settings_the_full_report_of_the_last_update_is_there_after_a_restart(d, fx, base):
    """R1 of the 0.105.0 review: About has the report as the update kept it, every line, with no reply of an update in the window: what a window opened after
    Restart has. The button copies it, with the warning beside it, and no line of it is on the page; a workspace no update has left a report in has no such row."""
    need_screen()
    try:
        feed(d, seed(fx, release=dict(seed(fx)["release"], report=KEPT)))
        view(d, "about")
        items = more(d, "about", "set-update-kept")

        def check(items):
            assert "set-rep-line" not in items and "allow rules" not in shown(items) and "settings.json" not in shown(items), sorted(items)
            assert txt(items["set-hint-update-kept"]) == COPY_WARNING, items["set-hint-update-kept"]
        each_view(d, "about", check, shot="About, update full report", shots=SIZES)
        assert copied(d, "set-update-kept") == KEPT
        feed(d, seed(fx, release=dict(seed(fx)["release"], report="")))
        time.sleep(0.5)
        assert "set-update-kept" not in ax(d), "a row with nothing in it"
    finally:
        clean(d)


def case_settings_an_updates_details_hold_every_line_of_the_report(d, fx, base):
    """#955, decision 7, and #1072: *Copy the report* holds what the report said before: counts, .new files, split files, skipped ones, each step, what the check found, the commits."""
    need_screen()
    try:
        feed(d, seed(fx))
        view(d, "about")
        updated(d, [{"say": "1 file needs your choice: say \u201cmerge the update\u201d to your assistant.", "act": ""}], new=["System/status/status.py"], split=["AGENTS.md"],
                merged=[["System/skills/todo/SKILL.md", "1 line added"]], undo=["def5678 in the workspace"],
                waits=[["System/status/status.py", "you and Garrick changed the same lines"]],
                skipped=[["System/old.md", "a symbolic link stands on the way to it"]], problems=["System/x.md: a line"])
        seen = copied(d)
        for line in (FULL["was"], "12 files replaced, 3 added.", "System/status/status.py.new", "AGENTS.md", "System/skills/todo/SKILL.md: 1 line added",
                     "def5678 in the workspace", "System/status/status.py: you and Garrick changed the same lines", "System/old.md: a symbolic link stands on the way to it",
                     FULL["then"][0], FULL["then"][1], "System/x.md: a line", "abc1234 in the workspace"):
            assert line in seen, "%r is not in the copied report: %s" % (line, seen[-900:])

        def check(items):
            for word in ("System/", "/Users", "abc1234", "def5678", "Skipped"):
                assert word not in shown(items), "%r is on the page" % word
        each_view(d, "about", check, shot="About, update with much to say", shots=SIZES)
    finally:
        clean(d)


# ---- Remote access with its own address (H1) ------------------------------------------------------------------------------

def own_view(status="off"):
    return remote_view(status, address={"adapter": "own", "url": "https://mcp.birch.example"})


def case_settings_remote_access_with_its_own_address_sends_that_way_and_never_a_relay(d, fx, base):
    """H1: on a Mac set up with an address of its own, the window shows that way and the address, and Turn on and Check the address again send `adapter: own` with that address
    (what the page's menu and field send), not a relay. A menu pick of the other way and a typed address are sent as picked; nothing is sent with a relay the person did not choose."""
    need_screen()
    try:
        d.ask("settingsact", do="close")            # a menu pick of an earlier case is forgotten with its window
        time.sleep(0.5)
        feed(d, seed(fx, remote=own_view("off")))
        view(d, "remote")
        ax_wait(d, "set-remote-enable")
        items = more(d, "remote", "set-remote-adapter")
        assert val(items, "set-remote-adapter") == "own", "the menu does not show the saved way: %r" % val(items, "set-remote-adapter")
        assert val(items, "set-remote-url") == "https://mcp.birch.example", "the field does not show the saved address: %r" % val(items, "set-remote-url")
        sent(d)
        press(d, "set-remote-enable")
        want = {"verb": "remote", "action": "enable", "adapter": "own", "address": "https://mcp.birch.example"}
        assert sent(d) == [want], "Turn on sent %s" % sent(d, clear=False)
        feed(d, seed(fx, remote=own_view("on")))
        ax_wait(d, "set-remote-recheck")
        press(d, "set-remote-recheck")
        assert sent(d) == [want], "Check the address again sent %s" % sent(d, clear=False)
        # a typed address replaces it; the menu then shows the other way and sends it
        feed(d, seed(fx, remote=own_view("off")))
        ax_wait(d, "set-remote-url")
        typed(d, "remote-url", "https://mcp.acme.example")
        press(d, "set-remote-enable")
        assert sent(d) == [dict(want, address="https://mcp.acme.example")]
        pick(d, "remote-adapter", "Through a relay")
        press(d, "set-remote-enable")
        assert sent(d) == [{"verb": "remote", "action": "enable", "adapter": "relay"}]
        items = ax(d)
        assert val(items, "set-remote-adapter") == "relay" and "set-remote-url" not in items, "the menu springs back to the saved way"
        if SHOTS["dir"]:
            d.ask("settingsact", do="close")        # the relay picked above is kept until the window closes
            time.sleep(0.5)
            feed(d, seed(fx, remote=own_view("off")))
            for dark in (False, True):
                view(d, "remote", 1280, 800, dark)
                ax_wait(d, "set-remote-url")
                shoot(d, "Remote access, own address", dark)
    finally:
        clean(d)


# ---- the page's dialog open when the app takes Settings over (M1) -----------------------------------------------------------

# ---- one request at a time (M2) --------------------------------------------------------------------------------------------

def case_settings_saves_leave_one_at_a_time_and_a_refusal_puts_back_only_its_own_change(d, fx, base):
    """M2: a second change made while the first is in flight waits for the reply; a change of another row waits behind it, and a newer change of the same row replaces the one that waits.
    A refusal of the one in flight puts back the document as it was before that change, drops what waited, and a refusal never restores another request's older copy."""
    need_screen()
    try:
        doc = seed(fx)
        feed(d, doc)
        d.ask("settingsfeed", hold=True, clear=True)
        view(d, "notify")
        ax_wait(d, "set-nt-finished")
        press(d, "set-nt-finished")
        press(d, "set-nt-needs-you")
        typed(d, "n-from", "20:00")
        typed(d, "n-from", "20:30")
        st = state(d)
        assert len(sent(d, clear=False)) == 1, "a second request left while the first was in flight: %s" % sent(d, clear=False)
        first = sent(d, clear=False)[0]
        assert st["inFlight"] == first == change("notifications.tell.finished", False), st["inFlight"]
        queued = st["waiting"]
        assert queued == [change("notifications.tell.needs-you", True), change("notifications.quiet.from", "20:30")], "each row does not wait once, with its newest value: %s" % queued
        d.ask("reply", request=first, said={"ok": True, "say": "Saved."})
        time.sleep(0.4)
        got = sent(d, clear=False)
        assert got == [first, queued[0]], "the waiting request did not leave once the first was answered: %s" % got
        assert state(d)["waiting"] == queued[1:]
        # the second is refused: the document goes back to what it was before that change (the first change stays), and nothing else is restored
        d.ask("reply", request=got[1], said={"ok": False, "say": "That did not work."})
        time.sleep(0.4)
        items = ax_wait(d, "set-nt-finished")
        assert not on(items, "set-nt-finished"), "the first change, which was saved, was undone"
        assert val(items, "set-n-from") == "21:30", "a change that was dropped stayed: %s" % val(items, "set-n-from")
        assert not on(items, "set-nt-needs-you"), "the refused change stayed"
        assert state(d)["inFlight"] is None or state(d)["inFlight"] == {}, state(d)["inFlight"]
        # a change after a refusal leaves at once (nothing is left in flight)
        sent(d)
        press(d, "set-nt-needs-you")
        assert len(sent(d, clear=False)) == 1
    finally:
        d.ask("settingsfeed", hold=False)
        clean(d)


# ---- the window's own lifecycle (L1, L4, L6) ------------------------------------------------------------------------------

def case_settings_window_reads_the_document_when_it_opens_and_keeps_a_typed_field_when_the_helper_goes(d, fx, base):
    """L1: opening the window asks for the document again, so a file changed outside the app (a role set from a shell) shows. L6: a time typed in a field when the helper goes (the
    window closes unasked) is kept and sent, not lost. L4: a shortcut field that has the keyboard hands the app's hot keys back when the window stops being the key window."""
    need_screen()
    try:
        feed(d, seed(fx))
        d.ask("settingsact", do="close")
        sent(d)
        d.ask("settingsact", do="open", text="notify")
        time.sleep(0.4)
        assert rereads(d), "opening the window did not ask for the document again"
        ax_wait(d, "set-n-from")
        got = d.ask("settingsact", do="type", ident="set-n-from", text="20:15")
        assert got.get("editing"), got
        d.ask("settingsfeed", off=True)
        time.sleep(0.5)
        sends = [r for r in state(d)["sent"] if r.get("verb") == "settings"]
        assert sends and sends[-1] == change("notifications.quiet.from", "20:15"), "the typed time was lost when the window closed unasked: %s" % state(d)["sent"]
        assert not state(d)["open"]
        feed(d, seed(fx))
        view(d, "launchers")
        ax_wait(d, "set-menu-hotkey")
        d.ask("settingsact", do="focus", ident="set-menu-hotkey")
        assert state(d)["app"].get("recording") is True, "the shortcut field does not hold the keyboard: %s" % state(d)["app"]
        d.ask("settingsact", do="resign")
        assert state(d)["app"].get("recording") is False, "the app's hot keys stay off after the window stops being the key window"
    finally:
        clean(d)


# ---- the 0.93.1 leftovers (N2, N3, L6, M6) ------------------------------------------------------------------------------------

def case_settings_a_refusal_drops_only_the_waiting_changes_of_its_own_section_and_says_so(d, fx, base):
    """N2: with a change in flight and two waiting (one of its own section, one of another), a refusal of the one in flight drops the one of its own section, sends the other,
    and the line beside the section says "The changes after it were not sent."; a refusal with nothing waiting says no such thing."""
    need_screen()
    try:
        feed(d, seed(fx))
        d.ask("settingsfeed", hold=True, clear=True)
        view(d, "notify")
        ax_wait(d, "set-nt-finished")
        press(d, "set-nt-finished")
        first = sent(d, clear=False)[0]
        press(d, "set-nt-needs-you")
        view(d, "ask")
        ax_wait(d, "set-menu-ask")
        press(d, "set-menu-ask")
        st = state(d)
        assert st["inFlight"] == first and len(st["waiting"]) == 2, "two requests should wait behind the first: %s" % st["waiting"]
        d.ask("reply", request=first, said={"ok": False, "say": "That did not work."})
        time.sleep(0.5)
        st = state(d)
        got = sent(d, clear=False)
        assert [r for r in got if "ask" in r.get("change", {})] == [change("ask", False)], "the change of another section did not leave: %s" % got
        assert not [r for r in got[1:] if "notifications" in r.get("change", {})], "a change of the refused section was sent after the refusal: %s" % got
        assert "The changes after it were not sent." in st["said"].get("save", ""), "the line does not say that changes were dropped: %r" % st["said"].get("save")
        assert st["waiting"] == [], st["waiting"]
        before = len(rereads(d))                 # the refusal's own reread is already in
        d.ask("reply", request=change("ask", False), said={"ok": True, "say": "Settings saved"})
        time.sleep(0.4)
        assert len(rereads(d)) == before + 1, "the refusal put the whole window back and no document was asked for once the saves that waited were done: %d rereads before the reply, %d after" % (before, len(rereads(d)))   # L9
        view(d, "notify")
        ax_wait(d, "set-nt-finished")
        press(d, "set-nt-finished")
        lone = sent(d, clear=False)[-1]
        d.ask("reply", request=lone, said={"ok": False, "say": "That did not work."})
        time.sleep(0.4)
        assert "were not sent" not in state(d)["said"].get("save", ""), "the line claims dropped changes when none waited: %r" % state(d)["said"].get("save")
    finally:
        d.ask("settingsfeed", hold=False)
        clean(d)


def case_settings_a_shortcut_field_stops_recording_when_the_window_stops_being_key(d, fx, base):
    """L8: the window stops being the key window (a click in another window or app). The shortcut field lets go of the keyboard, shows its stored shortcut and the app's
    hot keys come back; the window becoming the key window again starts no recording."""
    need_screen()
    try:
        feed(d, seed(fx))
        view(d, "launchers")
        items = ax_wait(d, "set-menu-hotkey")
        stored = val(items, "set-menu-hotkey")
        d.ask("settingsact", do="focus", ident="set-menu-hotkey")
        assert state(d)["app"].get("recording") is True, "the shortcut field does not hold the keyboard: %s" % state(d)["app"]
        d.ask("settingsact", do="resign")
        time.sleep(0.3)
        assert state(d)["app"].get("recording") is False, "the hot keys stay off after the window stops being the key window"
        assert val(ax(d), "set-menu-hotkey") == stored, "the field shows %r after the window stopped being the key window, not %r" % (val(ax(d), "set-menu-hotkey"), stored)
        d.ask("settingsact", do="becomekey")
        time.sleep(0.3)
        assert state(d)["app"].get("recording") is False, "the field records again by itself when the window comes back"
    finally:
        clean(d)


def case_settings_a_click_on_another_section_ends_a_field_being_typed_in(d, fx, base):
    """L6: a time typed in a field and not yet ended is kept and sent when a row of the sidebar is pressed, and the section changes."""
    need_screen()
    try:
        feed(d, seed(fx))
        view(d, "notify")
        ax_wait(d, "set-n-from")
        sent(d)
        got = d.ask("settingsact", do="type", ident="set-n-from", text="20:15")
        assert got.get("editing"), "the field is not being typed in: %s" % got
        assert sent(d, clear=False) == [], "the request left before the field ended"
        press(d, "set-nav-look")
        time.sleep(0.5)
        sends = [r for r in sent(d) if r.get("verb") == "settings"]
        assert sends and sends[-1] == change("notifications.quiet.from", "20:15"), "the typed time was lost on the click: %s" % sends
        assert state(d)["section"] == "look", state(d)["section"]
    finally:
        clean(d)


def case_settings_each_row_of_the_sidebar_is_pressed_and_opens_its_section(d, fx, base):
    """M6: the eight rows are pressed, not set through the drive: each marks itself, shows its section's heading and leaves the others unmarked."""
    need_screen()
    names = ("launchers", "ask", "notify", "memory", "walls", "remote", "look", "about")
    try:
        feed(d, seed(fx))
        view(d, "about")                      # opened at the last row, so that the press on the first is a move and a dead row fails (L10)
        ax_wait(d, "set-nav-ask")
        heads = []
        for sid in names:
            press(d, "set-nav-" + sid)
            time.sleep(0.4)
            items = ax_wait(d, "set-heading")
            assert state(d)["section"] == sid, "the press on %s left the window at %s" % (sid, state(d)["section"])
            assert val(items, "set-nav-" + sid) == "1" and all(val(items, "set-nav-" + o) == "0" for o in names if o != sid), "the rows do not mark %s alone" % sid
            heads.append(headings(items))
        assert len(set(heads)) == len(names), "two sections show one heading: %s" % heads
    finally:
        clean(d)


def case_settings_each_section_keeps_one_column_of_fields_and_its_help_at_the_far_right(d, fx, base):
    """The page's grid, measured in the window: in Notifications every row's switch is at one x, with its extra fields (after N min, the quiet hours) after it; in Opening work
    the pop-up and the shortcut field start at the column the switches of the cards' column leave free; in Older pages every month field and every box is at one x; and the "?"
    of every row is at one x, to the right of the column of fields, at each width."""
    need_screen()
    try:
        feed(d, seed(fx))

        def column(items, idents, what):
            xs = {round(items[i]["x"]) for i in idents if i in items}
            assert len(xs) == 1, "%s are not at one x: %s" % (what, {i: round(items[i]["x"]) for i in idents if i in items})
            return xs.pop()

        def check_notify(items):
            switches = ["set-nt-needs-you", "set-nt-finished", "set-nt-todo-summary", "set-nt-context-summary", "set-nt-job-failed", "set-n-quiet"]
            x = column(items, switches, "the switches of Notifications")
            assert items["set-n-from"]["x"] > x + 16, "the quiet hours' field is not after its switch"
            assert abs(items["set-n-morning"]["x"] - x) < 2, "the morning pop-up is not at the switches' column: %s, %s" % (items["set-n-morning"]["x"], x)
            helps = [i for i in items if i.startswith("set-help-") and not i.startswith("set-help-text") and items[i]["w"] > 0 and "section" not in i]
            hx = {round(items[i]["x"]) for i in helps}
            assert len(hx) == 1 and min(hx) > x + 200, "the help buttons are not at one x at the far right: %s (the column is at %s)" % (sorted(hx), x)
        view(d, "notify")
        more(d, "notify", "set-n-morning")
        each_view(d, "notify", check_notify)

        def check_memory(items):
            fields = [i for i in items if i.startswith("set-mem-") and (i.endswith("-dormant") or i.endswith("-archived") or i.endswith("-never")) and items[i]["w"] > 0]
            assert fields, "no month fields in Older pages: %s" % sorted(items)[:20]
            column(items, fields, "the months' fields of Older pages")
        view(d, "memory")
        more(d, "memory", "set-mem-meetings-dormant")
        each_view(d, "memory", check_memory)
    finally:
        clean(d)


def case_settings_older_pages_full_list_opens_the_wikis_list_through_the_apps_link_check(d, fx, base):
    """Older pages has a Full list button for each wiki that has one, as the page's dialog has; a press opens that file of the workspace and nothing else."""
    need_screen()
    try:
        doc = seed(fx)
        doc["memory"]["full_list"] = {"Meetings": "System/generated/fade/Meetings.md", "Knowledge": "../outside.md"}
        feed(d, doc)
        view(d, "memory")
        items = more(d, "memory", "set-mem-full-Meetings")
        assert "set-mem-full-Knowledge" in items, "Full list is missing for a wiki that has a list"
        d.ask("settingsfeed", clear=True, frozen=True)
        press(d, "set-mem-full-Meetings")
        assert state(d)["opened"] == ["file:System/generated/fade/Meetings.md"], "the press opened %s" % state(d)["opened"]
        press(d, "set-mem-full-Knowledge")
        assert state(d)["opened"] == ["file:System/generated/fade/Meetings.md"], "a path that goes up was opened: %s" % state(d)["opened"]
    finally:
        clean(d)


def case_settings_remote_access_text_holds_in_a_region_that_groups_digits(d, fx, base):
    """#849, in an Italian region at the least width and at 1280: the update note is a line of its own (its own element, below the step), the port is written 8781 and never 8.781, and the
    message for no sign-in waiting wraps whole inside the window. The scratch app is started with AppleLocale it_IT in its own defaults; the key is removed in the end."""
    need_screen()
    subprocess.run(["defaults", "write", SCRATCH, "AppleLocale", "it_IT"], capture_output=True)
    d2 = None
    try:
        d2 = A.Drive(d.app, fx, d.log.name + ".region")
        before = "The service runs the software from before the update. Choose Turn off, then Turn on."
        steps = [{"key": "service", "done": True, "text": "The service starts when you log in", "note": before}, {"key": "assistant", "done": False, "text": "An assistant is connected"}]
        feed(d2, seed(fx, remote=remote_view("on", port=8781, requests=[], steps=steps, grants=[], address={"adapter": "own", "url": "https://mcp.birch.example"})))

        def check(items):
            assert val(items, "set-remote-step-note-service") == before, "the update note is not a line of its own: %r" % val(items, "set-remote-step-note-service")
            assert "set-remote-step-service" not in items, "a step that is done is listed"
            said = val(items, "set-remote-step-assistant")
            assert said == "Next: Give your assistant the address. When its sign-in page opens, choose Show a code here.", "the next step is cut: %r" % said
        each_view(d2, "remote", check)
        sent(d2)
        press(d2, "set-remote-again")                        # the button that repairs it: off, then on the way it was
        assert sent(d2) == [{"verb": "remote", "action": "off"}, {"verb": "remote", "action": "enable", "adapter": "own", "address": "https://mcp.birch.example"}], sent(d2, clear=False)
        items = more(d2, "remote", "set-note-remote-port")
        assert "8781" not in shown(items) and "8.781" not in shown(items), "the port is on the page"
        press(d2, "set-remote-port-ask")
        assert "how my own address must reach" in state(d2)["handed"][-1], state(d2)["handed"]
    finally:
        if d2 is not None:
            d2.close()
        subprocess.run(["defaults", "delete", SCRATCH, "AppleLocale"], capture_output=True)
        clean(d)


CASES = [
    ("Settings opens with ⌘, in a window of its own", case_command_comma_opens_settings_in_a_window_of_its_own),
    ("Settings, Opening work, is read from the document and sends the page's request", case_settings_opening_work_reads_the_document_and_sends_the_pages_request),
    ("Settings, Ask, is read from the document and sends the page's request", case_settings_ask_reads_the_document_and_sends_the_pages_request),
    ("Settings, Notifications, are read from the document and send the page's request", case_settings_notifications_read_the_document_and_send_the_pages_request),
    ("Settings, Older pages, are read from the document and send the page's request", case_settings_older_pages_read_the_document_and_send_the_pages_request),
    ("L2: Older pages has a switch for related notes that sends `related` through the settings verb", case_settings_related_notes_switch_reads_the_document_and_sends_the_memory_request),
    ("X2: Older pages has the tidy switch with the night's limit under it", case_settings_tidy_switch_reads_the_document_and_sends_one_choice),
    ("Settings, Walls, is read from the document and sends the page's request", case_settings_walls_reads_the_document_and_sends_the_pages_request),
    ("Settings, Remote access, draws the extra's state and sends the seven requests", case_settings_remote_access_draws_the_extras_state_and_sends_the_seven_requests),
    ("Settings, Look, is read from the document and sends the page's request", case_settings_look_reads_the_document_and_sends_the_pages_request),
    ("Settings, About, is read from the document and sends the page's request", case_settings_about_reads_the_document_and_sends_the_pages_request),
    ("Settings, the app keeps its own choices in its own domain", case_settings_the_app_keeps_its_own_choices_in_its_own_domain),
    ("Settings closed while a field is typed in keeps what was typed", case_closing_settings_while_a_field_is_typed_in_keeps_what_was_typed),
    ("K1: clicking each shortcut field starts recording and saves the next keys", case_settings_click_shortcuts),
    ("K3: Walls counts the reads the guard gave up on, under Watch and On and only above zero", case_settings_walls_counts_the_reads_the_guard_gave_up_on),
    ("Settings, Walls, asks about a service only under On", case_settings_walls_asks_about_a_service_only_under_on),
    ("Settings, Walls, keeps the faults in front", case_settings_walls_keeps_the_faults_in_front),
    ("Settings, Opening work's menu rows and shortcuts are the app's own and keep in its own domain", case_settings_the_menus_rows_and_shortcuts_are_the_apps_own_and_keep_in_its_own_domain),
    ("Settings, Update now draws the held files, the three answers and the report", case_settings_update_now_draws_the_held_files_and_the_three_answers_and_the_report),
    ("Settings, an update with nothing left to do says All good and nothing more", case_settings_an_update_with_nothing_left_to_do_says_all_good_and_nothing_more),
    ("Settings, an update with one thing to do shows one line and its button", case_settings_an_update_with_one_thing_to_do_shows_one_line_and_its_button),
    ("Settings, an update's Details hold every line of the report", case_settings_an_updates_details_hold_every_line_of_the_report),
    ("Settings, the full report of the last update is there after a restart", case_settings_the_full_report_of_the_last_update_is_there_after_a_restart),
    ("Settings, Remote access with an address of its own sends that way and never a relay", case_settings_remote_access_with_its_own_address_sends_that_way_and_never_a_relay),
    ("Settings, saves leave one at a time and a refusal puts back only its own change", case_settings_saves_leave_one_at_a_time_and_a_refusal_puts_back_only_its_own_change),
    ("Settings, the window reads the document when it opens and keeps a typed field when the helper goes", case_settings_window_reads_the_document_when_it_opens_and_keeps_a_typed_field_when_the_helper_goes),
    ("Settings, a role change refused while remote access serves says its sentence beside the role", case_settings_a_role_change_refused_while_remote_access_serves_says_its_sentence_beside_the_role),
    ("Settings, Remote access, the update note, the port and the no-sign-in message hold in a region that groups digits", case_settings_remote_access_text_holds_in_a_region_that_groups_digits),
    ("Settings, a refusal drops only the waiting changes of its own section and says so", case_settings_a_refusal_drops_only_the_waiting_changes_of_its_own_section_and_says_so),
    ("Settings, a shortcut field stops recording when the window stops being the key window", case_settings_a_shortcut_field_stops_recording_when_the_window_stops_being_key),
    ("Settings, a click on another section ends a field being typed in", case_settings_a_click_on_another_section_ends_a_field_being_typed_in),
    ("Settings, each row of the sidebar is pressed and opens its section", case_settings_each_row_of_the_sidebar_is_pressed_and_opens_its_section),
    ("Settings, each section keeps one column of fields and its help at the far right", case_settings_each_section_keeps_one_column_of_fields_and_its_help_at_the_far_right),
    ("Settings, Older pages' Full list opens the wiki's list through the app's link check", case_settings_older_pages_full_list_opens_the_wikis_list_through_the_apps_link_check),
    ("Settings, Walls, on trial shows what the trial found", case_settings_walls_on_trial_shows_what_the_trial_found),      # 0.117.0 (#1084)
]


# ---- remote-0950: Remote access's spacing (R1, #856) and the controls no case pressed (R5, L5) ----------------------------
# This block is remote-0950's; the rest of the file is the shell's. Each case here shuts every fold it finds open, before and after, so no case sees a fold
# an earlier one left open (`shut_folds`).

R1_SHOTS = os.environ.get("APP_CHECK_REMOTE_SHOTS")         # where the four pictures of Remote access go: "Remote access - <theme> - <width>.png"
GROUP_GAP = 12        # the least gap between two groups of a section, as read from the tree: PageMeasure.groupGap (16) less a text line's own leading


def shut_folds(d):
    """Every fold open in any section is shut by a press on its own control, as a person shuts it (never through the model): a case starts and ends with none open."""
    for section in state(d).get("sections") or []:
        view(d, section)
        for _ in range(12):
            items = ax(d)
            open_ = [i for i, it in items.items() if i.startswith("set-fold-") and it["value"] == "1"]
            if not open_:
                break
            press(d, open_[0])


def frame(items, ident):
    assert ident in items, "no %s in the Settings window (it has %s)" % (ident, sorted(i for i in items if "remote" in i)[:40])
    it = items[ident]
    return it["x"], it["y"], it["w"], it["h"]


def gap(items, above, below):
    """The room between the bottom of `above` and the top of `below`, in points."""
    _, ay, _, ah = frame(items, above)
    _, by, _, _ = frame(items, below)
    return by - (ay + ah)


def remote_shot(d, width, dark):
    if not R1_SHOTS:
        return
    folder = Path(R1_SHOTS)
    folder.mkdir(parents=True, exist_ok=True)
    got = d.ask("settingsshot", path=str(folder / ("Remote access - %s - %d.png" % ("dark" if dark else "light", width))))
    assert got.get("ok"), "no picture of Remote access: %s" % got


def case_settings_remote_access_is_spaced_as_the_other_sections(d, fx, base):
    """R1 (#856): at the least width and at 1280, light and dark, the pill sits level with the section's name (its mid-line within two points of the name's, not between the
    name and its line under it); the address with its sign-ins, the buttons, the steps and the first connection's card are each a group's gap from the next; the last
    step ends clear of the card. Read from the accessibility tree only."""
    need_screen()
    try:
        shut_folds(d)
        feed(d, seed(fx, remote=remote_view("on", requests=[], steps=[{"key": "service", "done": False, "text": "The service starts when you log in"}])))
        for width in SIZES:
            for dark in (False, True):
                view(d, "remote", width, 800, dark)
                items = ax_wait(d, "set-remote-steps")
                where = "at %d %s" % (width, "dark" if dark else "light")
                wrong = []
                _, ly, _, lh = frame(items, "set-label-remote-pill")
                _, py, _, ph = frame(items, "set-remote-state")
                if abs((py + ph / 2) - (ly + lh / 2)) > 2:
                    wrong.append("the pill's mid-line (%.1f) is not level with the name's (%.1f)" % (py + ph / 2, ly + lh / 2))
                pairs = (("set-remote-state", "set-remote-address"), ("set-remote-step-service", "set-remote-pair"),
                         ("set-note-remote-waiting", "set-remote-shared"))
                for a, b in pairs:
                    if a not in items or b not in items:
                        wrong.append("no %s to measure from" % (a if a not in items else b))
                    elif gap(items, a, b) < GROUP_GAP:
                        wrong.append("%s is %.1f points from %s, less than %d" % (b, gap(items, a, b), a, GROUP_GAP))
                assert not wrong, "%s: %s" % (where, "; ".join(wrong))
                held_inside(items, width)
                remote_shot(d, width, dark)
    finally:
        shut_folds(d)
        clean(d)


def case_settings_release_notes_and_each_link_of_about_are_pressed_and_open_their_page(d, fx, base):
    """R5 (L5): *Release notes* beside a newer release opens that release's page; each link under About (Report a bug, Suggest a change, Release notes) opens its page
    on the project's site, and nothing is sent to page_action.py for any of them."""
    need_screen()
    project = "https://github.com/iamvenuti/garrick"
    try:
        shut_folds(d)
        feed(d, seed(fx))
        view(d, "about")
        ax_wait(d, "set-rel-check")
        sent(d)
        press(d, "set-rel-check")
        assert sent(d) == [{"verb": "release-check"}]
        d.ask("reply", request={"verb": "release-check"}, said=NEWER)
        ax_wait(d, "set-rel-notes")
        press(d, "set-rel-notes")
        assert state(d)["opened"] == [NEWER["release"]["url"]], "Release notes opened %s" % state(d)["opened"]
        for label, tail in (("Report a bug", "/issues/new?template=bug.yml&garrick=0.93.0"), ("Suggest a change", "/discussions/new?category=ideas"),
                            ("Release notes", "/releases")):
            press(d, "set-link-" + label)
            assert state(d)["opened"][-1] == project + tail, "the link %s opened %s" % (label, state(d)["opened"][-1])
        assert len(state(d)["opened"]) == 4, state(d)["opened"]
        assert sent(d) == [], "a link sent a request: %s" % sent(d, clear=False)
    finally:
        shut_folds(d)
        clean(d)


def case_settings_the_help_buttons_of_a_section_a_group_a_row_and_the_links_open_their_words(d, fx, base):
    """R5 (L5): the "?" of a section's heading (Remote access), of a group's heading (Ask's Telegram), of a row (About's Check for updates) and of About's links: a press
    shows its words and a second press takes them away. The group's words have no element of their own, so the row under the group's heading moves down while they show."""
    need_screen()
    try:
        shut_folds(d)
        feed(d, seed(fx, remote=remote_view("on")))
        for section, button, words in (("remote", "set-help-section-Remote access", "set-help-text"), ("about", "set-help-rel-on", "set-help-text-rel-on"),
                                       ("about", "set-help-links", "set-note-links")):
            view(d, section)
            items = ax_wait(d, button)
            assert words not in items, "the words of %s show before its press" % button
            press(d, button)
            items = ax_wait(d, words)
            assert txt(items[words]), "the words of %s are empty" % button
            press(d, button)
            time.sleep(0.3)
            assert words not in ax(d), "a second press on %s did not take its words away" % button
        view(d, "ask")
        button = "set-help-sub-Telegram"
        items = ax_wait(d, button)
        _, hy, _, hh = frame(items, button)
        below = sorted((it["y"], i) for i, it in items.items() if it["y"] > hy + hh and it["w"] > 0 and not i.startswith("set-help"))
        assert below, "nothing is drawn under the Telegram heading"
        first = below[0][1]
        was = items[first]["y"]
        press(d, button)
        time.sleep(0.3)
        now = ax(d)[first]["y"]
        assert now > was + 10, "the press on %s showed no words: %s stayed at %.1f (was %.1f)" % (button, first, now, was)
        press(d, button)
        time.sleep(0.3)
        assert abs(ax(d)[first]["y"] - was) < 2, "a second press on %s did not take its words away" % button
    finally:
        shut_folds(d)
        clean(d)


def case_settings_the_ask_boxs_escape_is_pressed_and_kept_in_the_apps_own_domain(d, fx, base):
    """R5 (L5): the Ask box's Escape box, pressed as a screen reader presses it. With both ways to close on, a press on Escape leaves a click only; a second press gives
    both back. Each is kept in the scratch app's own settings domain and nothing is sent; the key is removed in the end."""
    need_screen()
    subprocess.run(["defaults", "delete", SCRATCH, "askClose"], capture_output=True)
    try:
        shut_folds(d)
        feed(d, seed(fx))
        view(d, "ask")
        items = more(d, "ask", "set-menu-askclose-esc")
        assert on(items, "set-menu-askclose-esc") and not items["set-menu-askclose-esc"]["enabled"], "with Escape alone the box is not on and held"
        sent(d)
        press(d, "set-menu-askclose-click")
        time.sleep(0.4)
        assert scratch_default("askClose") == "both", scratch_default("askClose")
        press(d, "set-menu-askclose-esc")
        time.sleep(0.4)
        assert scratch_default("askClose") == "click", "a press on Escape left %s" % scratch_default("askClose")
        items = ax(d)
        assert not on(items, "set-menu-askclose-esc") and on(items, "set-menu-askclose-click"), "the window does not show a click only"
        assert not items["set-menu-askclose-click"]["enabled"], "the last way to close is not held"
        press(d, "set-menu-askclose-esc")
        time.sleep(0.4)
        assert scratch_default("askClose") == "both", "a second press on Escape left %s" % scratch_default("askClose")
        assert sent(d) == [], "the Ask box's close keys were sent to page_action.py: %s" % sent(d, clear=False)
    finally:
        subprocess.run(["defaults", "delete", SCRATCH, "askClose"], capture_output=True)
        shut_folds(d)
        clean(d)


CASES_REMOTE_0950 = [
    ("Settings, Remote access is spaced as the other sections, the pill level with its name", case_settings_remote_access_is_spaced_as_the_other_sections),
    ("Settings, Release notes and each link of About are pressed and open their page", case_settings_release_notes_and_each_link_of_about_are_pressed_and_open_their_page),
    ("Settings, the help buttons of a section, a group, a row and the links open their words", case_settings_the_help_buttons_of_a_section_a_group_a_row_and_the_links_open_their_words),
    ("Settings, the Ask box's Escape is pressed and kept in the app's own domain", case_settings_the_ask_boxs_escape_is_pressed_and_kept_in_the_apps_own_domain),
]
CASES.extend(CASES_REMOTE_0950)


# ---- Settings › About's extras rows (extras-0980: G3, #872) -----------------------------------------------------------------
# This block is extras-0980's. One case: the rows the helper's `settings` document lists under `extras`, drawn in About, read from the
# tree at the least width and at 1280, light and dark; no control among them, and no request sent. An accessibility read only: no
# pointer and no key. With APP_CHECK_EXTRAS_SHOTS set, a picture of the window at each width and theme: "Settings, Extras - <theme> - <width>.png".

EXTRAS_SHOTS = os.environ.get("APP_CHECK_EXTRAS_SHOTS")
EXTRAS_HEIGHT = 1100      # tall enough that About's extras rows are in the picture, under the role and above the links


def extras_rows():
    """Four rows in the four kinds of state, in the words extra_manifest.py gives them, from the manifests this tree ships."""
    import extra_manifest
    m = {n: json.loads((ROOT / "extras" / n / "extra.json").read_text(encoding="utf-8")) for n in ("status", "jobs", "cmux", "remote")}

    def row(name, installed, on, healthy, state, why=""):
        return {"name": name, "title": m[name]["title"], "installed": installed, "on": on, "healthy": healthy, "state": state, "why": why,
                "sends": extra_manifest.sends_line(m[name]), "short": extra_manifest.sends_short(m[name]), "page": m[name]["page"]}
    return [row("status", True, True, True, "Working"),
            row("jobs", True, True, False, "Not working", "Garrick checks that the settings that stop a scheduled job from sending, sharing or deleting anything are in place, and found otherwise."),
            row("cmux", False, False, None, "Not installed"),
            row("remote", True, False, None, "Off")]


def case_settings_about_draws_each_extra_installed_healthy_and_what_it_sends(d, fx, base):
    """G3: About draws one row per extra of the document, in its order: the name, what it sends under it, and on the right its state in the
    helper's words, with what is not so in red. The rows hold no control and send nothing; a document with no `extras` draws no heading."""
    need_screen()
    try:
        feed(d, seed(fx))
        view(d, "about")
        assert "set-extras" not in ax_wait(d, "set-heading"), "a document with no extras rows drew the extras"
        rows = extras_rows()
        doc = seed(fx)
        doc["extras"] = rows
        feed(d, doc)
        sent(d)
        view(d, "about")
        assert txt(ax_wait(d, "set-note-more-wrong-about")["set-note-more-wrong-about"]) == "Not working: %s." % rows[1]["title"], "a fault in the fold is not said in front"
        more(d, "about", "set-extras")
        for width in SIZES:
            for dark in (False, True):
                view(d, "about", width, EXTRAS_HEIGHT, dark)
                items = ax_wait(d, "set-extras")
                labels = ["set-label-extra-" + r["name"] for r in rows]
                assert [val(items, i) for i in labels] == [r["title"] for r in rows], [val(items, i) for i in labels]
                ys = [items[i]["y"] for i in labels]
                assert ys == sorted(ys), "the rows are not in the document's order: %s" % ys
                for r in rows:
                    rid = "extra-" + r["name"]
                    assert val(items, "set-%s-state" % rid) == r["state"], (rid, val(items, "set-%s-state" % rid))
                    assert val(items, "set-hint-" + rid) == r["short"] and len(r["short"]) <= 80, (rid, val(items, "set-hint-" + rid))
                    assert (("set-help-" + rid) in items) == (r["short"] != r["sends"]), "the whole of what %s sends is not under its ?" % rid
                    assert (("set-%s-why" % rid) in items) == bool(r["why"]), rid
                    if r["why"]:
                        assert val(items, "set-%s-why" % rid) == r["why"]
                own = [i for i in items if "extra-" in i and not re.match(r"^set-(label|hint|help)-extra-\w+$|^set-extra-\w+-(state|why)$", i)]
                assert own == [], "the extras rows hold a control: %s" % own
                held_inside(items, width)
                if EXTRAS_SHOTS:
                    folder = Path(EXTRAS_SHOTS)
                    folder.mkdir(parents=True, exist_ok=True)
                    path = folder / ("Settings, Extras - %s - %d.png" % ("dark" if dark else "light", width))
                    got = d.ask("settingsshot", path=str(path))
                    assert got.get("ok"), "no picture of the extras rows: %s" % got
        press(d, "set-help-extra-jobs")
        assert val(ax_wait(d, "set-help-text-extra-jobs"), "set-help-text-extra-jobs") == rows[1]["sends"], "the ? of Scheduled jobs does not say what it sends"
        press(d, "set-help-extra-jobs")
        assert sent(d) == [], "reading the extras rows sent a request"
    finally:
        clean(d)


def case_settings_about_says_in_one_line_that_the_band_is_older_and_has_one_row_for_updates(d, fx, base):
    """#898: the band's warning is one line, with what to do under it, and no path or commit anywhere (#1072); a document with no stale band draws no such row.
    *Check for updates* is one row: the schedule, *Check now*, and the last answer in small text, which the answer to a press replaces. Read from the tree; the one
    request, the check itself, is recorded and answered by the case."""
    need_screen()
    stale = ("The Garrick band that your settings name (/Users/dana/garrick-release/extras/mods/garrick-band) is from 3b61b83 of 2026-10-01; the workspace runs "
             "c16b738a of 2026-11-10. Run `python3 update.py` from the newer Garrick, or see Updating.")
    last = "Garrick 0.93.0 is the newest, asked on 1 December at 12:33."
    try:
        feed(d, seed(fx))
        view(d, "about")
        assert "set-label-band" not in ax_wait(d, "set-rel-check"), "a band that is not older is warned about"
        doc = seed(fx)
        doc["release"].update(stale=[stale], last=last)
        feed(d, doc)
        sent(d)

        def check(items):
            assert val(items, "set-label-band") == "The Garrick band is older than this Garrick", val(items, "set-label-band")
            assert val(items, "set-hint-band") == "The band is the line about your work in Claude Code.", val(items, "set-hint-band")
            assert "set-band-update" in items, "the line has no Update the band"
            said = " ".join(txt(i) for i in items.values())
            assert "3b61b83" not in said and "garrick-release" not in said, "the path or a commit is in the section before the ? is pressed"
            assert [i for i in items if i.startswith("set-label-rel-")] == ["set-label-rel-on"], "Check for updates has more than one row: %s" % [i for i in items if "rel-" in i]
            assert val(items, "set-hint-rel-on") == last, val(items, "set-hint-rel-on")
            assert "set-rel-check" in items and "set-rel-every" in items
        ax_wait(d, "set-label-band")
        each_view(d, "about", check, shot="About, an older band")
        assert "set-help-band" not in ax(d), "a ? with nothing to say"
        # Update the band (0.100.0, U4): one request with nothing in it, one plain sentence under the line, and the tool's own words, without a folder, only under the "?".
        press(d, "set-band-update")
        assert sent(d) == [{"verb": "band-update"}], "Update the band sent %s" % sent(d, clear=False)
        assert not ax(d)["set-band-update"]["enabled"], "Update the band is open while its answer is awaited"
        d.ask("reply", request={"verb": "band-update"}, said={"ok": False, "say": "the band was not updated: offline", "plain": {"band": BAND_DOWNLOAD}})
        assert val(ax_wait(d, "set-band-update"), "set-hint-band") == BAND_DOWNLOAD
        press(d, "set-help-band")
        assert txt(ax_wait(d, "set-help-text-band")["set-help-text-band"]) == "Reason: offline", "the ? does not hold the reason"
        press(d, "set-help-band")
        sent(d)
        press(d, "set-band-update")
        said, steps = "The Garrick band is up to date. New Claude Code sessions show it.", "The Garrick kept at /Users/dana/kept is now from this Garrick."
        d.ask("reply", request={"verb": "band-update"}, said={"ok": True, "say": said, "detail": steps})
        doc["release"].pop("stale")
        feed(d, doc)
        items = ax_wait(d, "set-hint-band")
        assert (val(items, "set-label-band"), val(items, "set-hint-band")) == ("The Garrick band", said), "the step's answer went with the warning"
        assert "set-band-update" not in items and "/Users/dana" not in " ".join(txt(i) for i in items.values()), "a folder is in the row"
        press(d, "set-help-band")
        assert txt(ax_wait(d, "set-help-text-band")["set-help-text-band"]) == "The Garrick kept at a folder on this Mac is now from this Garrick.", "the ? does not hold the step's own answer without its folder"
        press(d, "set-help-band")
        sent(d)
        press(d, "set-rel-check")
        assert sent(d) == [{"verb": "release-check"}]
        d.ask("reply", request={"verb": "release-check"}, said=NEWER)
        assert txt(ax_wait(d, "set-rel-update")["set-hint-rel-on"]).startswith("Garrick 0.94.0 is out."), "the answer did not take the last one's place"
    finally:
        clean(d)


def case_settings_the_dictation_key_message_names_the_pane_of_the_version_and_opens_it(d, fx, base):
    """#946: the two messages name the permission as the version calls it (the case feeds the version, never this Mac's), 27.3 the new name and every
    other the old. The line in the Ask box and the one under Settings' Dictation row each have a button that opens the pane, which the drive only records."""
    need_screen()
    new, old = "System & App Protection Override", "Accessibility"
    try:
        for version, name in (("27.3", new), ("27.3.1", new), ("27.4", old), ("27.2", old), ("26.1", old), ("15.6", old)):
            got = d.ask("dictation", version=version)
            assert got.get("pane") == name, "%s is called %r, not %s" % (version, got.get("pane"), name)
            for key in ("missing", "allow"):
                assert "Privacy & Security › %s," % name in got[key], "%s, %s: %s" % (version, key, got[key])
        got = d.ask("dictation", version="27.3", clear=True, missing=True)
        assert got["line"] == got["missing"] and new in got["line"], "the Ask box says %r" % got["line"]
        if SHOTS["dir"]:                  # the picture seeds: the Ask box's line and Settings' row, both names, at both widths, light and dark
            folder = Path(SHOTS["dir"])
            folder.mkdir(parents=True, exist_ok=True)
            for version in ("27.3", "26.1"):
                d.ask("dictation", version=version, missing=True)
                for width in SIZES:
                    for dark in (False, True):
                        d.ask("dictation", shot=str(folder / ("Ask, permission %s - %s - %d.png" % (version, "dark" if dark else "light", width))), width=width, dark=dark)
                        feed(d, seed(fx))
                        view(d, "ask", width, 800, dark)
                        more(d, "ask", "set-dictation-pane")
                        shoot(d, "A10 dictation row %s" % version, dark, width)
            d.ask("dictation", version="27.3", missing=True)
        got = d.ask("dictation", press=True)
        assert got["opened"] == ["x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility"], "the Ask box's button opened %s" % got["opened"]
        S = seed(fx)
        feed(d, S)
        for width in SIZES:               # the button is in the row's control column, under the Dictation menu: it takes no line of its own
            view(d, "ask", width)
            items = more(d, "ask", "set-dictation-pane")
            menu, button = items["set-menu-dictation"], items["set-dictation-pane"]
            assert abs(button["x"] - menu["x"]) <= 8, "%d: the button's left edge is at %s, the menu's at %s" % (width, button["x"], menu["x"])
            assert -4 <= button["y"] - (menu["y"] + menu["h"]) <= 16, "%d: the button is not directly under the menu: %s, %s" % (width, button, menu)
        assert "System Settings ›" not in d.ask("dictation", version="27.3")["allow"], "the row's 27.3 message still names System Settings, as its button does"
        view(d, "ask")
        ax_wait(d, "set-dictation-pane")
        press(d, "set-dictation-pane")
        assert len(d.ask("dictation")["opened"]) == 2, "Settings' button opened nothing"
    finally:
        d.ask("dictation", clear=True)
        clean(d)


CASES_EXTRAS_0980 = [
    ("Settings, About says in one line that the band is older and has one row for updates", case_settings_about_says_in_one_line_that_the_band_is_older_and_has_one_row_for_updates),
    ("G3: Settings, About draws each extra installed, healthy and what it sends", case_settings_about_draws_each_extra_installed_healthy_and_what_it_sends),
]
CASES.extend(CASES_EXTRAS_0980)


# ---- remote-0990: the address (R1, #896) and the names (R2, #897) ------------------------------------------------------------
# This block is remote-0990's. Accessibility reads and presses on the scratch app only: no pointer and no key. The person's clipboard is never read or
# written: under --drive, Copy writes a pasteboard of the scratch app's own, and what that one then holds comes back in `handed`.

def case_settings_remote_access_shows_the_address_with_mcp_and_copy_copies_exactly_it(d, fx, base):
    """R1 (#896): on and paused, the address with /mcp stands alone in its element, inside the window at the least width and at 1280, and Copy puts exactly that
    string on the pasteboard: no label, no space, no new line. Nothing is sent to page_action.py. An extra that gives no such address shows the plain one and no Copy."""
    need_screen()
    whole = "https://a-rather-long-name-for-a-relay.birch-and-co.example/mcp"
    given = {"adapter": "relay", "url": whole[:-4], "connector": whole}
    try:
        shut_folds(d)
        for status in ("on", "paused"):
            feed(d, seed(fx, remote=remote_view(status, address=given)))

            def check(items):
                assert val(items, "set-remote-address") == whole, "%s: the address reads %r" % (status, val(items, "set-remote-address"))
                assert val(items, "set-remote-address-label") == "Give your assistant this address:"
            each_view(d, "remote", check)
            ax_wait(d, "set-remote-copy")
            sent(d)
            press(d, "set-remote-copy")
            got = state(d)["handed"]
            assert got == ["copy:" + whole], "%s: Copy left %r on the pasteboard" % (status, got)
            assert sent(d) == [], "%s: Copy sent a request" % status
        feed(d, seed(fx, remote=remote_view("on", address={"adapter": "relay", "url": "https://relay.acme.example"})))
        view(d, "remote")
        items = ax_wait(d, "set-remote-address")
        assert val(items, "set-remote-address") == "Your address: https://relay.acme.example" and "set-remote-copy" not in items, "an address that is not the one to enter has a Copy"
    finally:
        shut_folds(d)
        clean(d)


def named_view(**over):
    """Remote access on, with two connections of one client that the owner named and one from before this release: also the design gate's seed."""
    base = remote_view("on", requests=[], pairing={"waiting": False, "locked": False, "request": ""})["grants"][0]
    grants = [dict(base, id="g1", name="Claude", label="Claude, personal account", short="3f2a91c0", returns="claude.ai", created="2026-12-01", last_used="2026-12-09",
                   connected_at="2026-12-01 09:12", used_at="2026-12-09 18:40"),
              dict(base, id="g2", name="Claude 2", label="Claude, Acme account", short="b81c04de", returns="this computer", created="2026-12-08", last_used="",
                   connected_at="2026-12-08 14:03", used_at=""),
              dict(base, id="g3", name="Birch tablet", label="", short="77d0e5aa", returns="", created="2026-11-20", last_used="2026-12-02", connected_at="", used_at="")]
    return remote_view("on", **dict({"requests": [], "pairing": {"waiting": False, "locked": False, "request": ""}, "grants": grants}, **over))


def case_settings_remote_access_names_each_connection_and_revoke_asks_by_name(d, fx, base):
    """R2 (#897): two connections of one client show the owner's names with the client's own beside them, where the sign-in returns to, the times and the short id; one from
    before shows the client's name and the days only. One line above the cards says that every device using the sign-in shares it. A name typed in sends `rename` with the card's id. Revoke
    asks first, with the name and the short id: Cancel sends nothing, the yes sends that card's id. A name that is Markdown or markup is drawn as it was typed."""
    need_screen()
    shared = "A connection is one sign-in. Every device that uses this sign-in shares it."
    try:
        shut_folds(d)
        feed(d, seed(fx, remote=named_view()))

        def check(items):
            assert (val(items, "set-remote-name-shown-g1"), val(items, "set-remote-client-g1")) == ("Claude, personal account", "Claude")
            assert (val(items, "set-remote-name-shown-g2"), val(items, "set-remote-client-g2")) == ("Claude, Acme account", "Claude 2")
            assert val(items, "set-remote-facts-g1") == ("Can read and write. Connected 2026-12-01 09:12, last used 2026-12-09 18:40. Signed in from claude.ai. "
                                                         "Connection 3f2a91c0."), val(items, "set-remote-facts-g1")
            assert val(items, "set-remote-facts-g2") == ("Can read and write. Connected 2026-12-08 14:03, not used yet. Signed in from an app on a computer. "
                                                         "Connection b81c04de."), val(items, "set-remote-facts-g2")
            assert val(items, "set-remote-name-shown-g3") == "Birch tablet" and "set-remote-client-g3" not in items, "a connection from before has two names"
            assert val(items, "set-remote-facts-g3") == "Can read and write. Connected 2026-11-20, last used 2026-12-02. Connection 77d0e5aa.", val(items, "set-remote-facts-g3")
            assert val(items, "set-remote-shared") == shared, "the cards do not say who shares a connection"
        for width in SIZES:
            for dark in (False, True):
                view(d, "remote", width, 1100, dark)
                items = ax_wait(d, "set-remote-name-shown-g1")
                check(items)
                held_inside(items, width)
                if R1_SHOTS:
                    folder = Path(R1_SHOTS)
                    folder.mkdir(parents=True, exist_ok=True)
                    d.ask("settingsshot", path=str(folder / ("Remote access, named - %s - %d.png" % ("dark" if dark else "light", width))))
        view(d, "remote", 1280, 1100, False)
        items = ax_wait(d, "set-remote-name-g1")
        assert val(items, "set-remote-name-g1") == "Claude, personal account" and val(items, "set-remote-name-g3") == "", "a field does not show the saved name"
        sent(d)
        typed(d, "remote-name-g2", "Claude, the tablet")
        assert sent(d) == [{"verb": "remote", "action": "rename", "grant": "g2", "name": "Claude, the tablet"}]
        press(d, "set-remote-revoke-g2")
        items = ax_wait(d, "set-remote-revoke-ask")
        assert val(items, "set-remote-revoke-ask") == "Revoke Claude, Acme account (Claude 2), connection b81c04de? %s None of them can use it after this." % shared, \
            val(items, "set-remote-revoke-ask")
        assert sent(d) == [], "Revoke did not ask first"
        press(d, "set-remote-revoke-no")
        assert sent(d) == [] and "set-remote-revoke-ask" not in ax(d), "Cancel sent a request or left the question"
        press(d, "set-remote-revoke-g2")
        ax_wait(d, "set-remote-revoke-yes")
        press(d, "set-remote-revoke-yes")
        assert sent(d) == [{"verb": "remote", "action": "revoke", "grant": "g2"}], "the yes did not revoke the connection it names"
        # a sign-in approved while a name is typed takes the first place in the list: the typed name stays with its own connection
        feed(d, seed(fx, remote=named_view()))
        sent(d)
        assert d.ask("settingsact", do="set", control="remote-name-g2", value="Claude, the kitchen", stay=True).get("ok")
        more = named_view()
        more["grants"].insert(0, dict(more["grants"][1], id="g0", name="Claude 3", label="", short="00aa11bb"))
        feed(d, seed(fx, remote=more))
        ax_wait(d, "set-remote-name-shown-g0")
        d.ask("settingsact", do="leave")
        time.sleep(0.3)
        got = sent(d)
        assert got == [{"verb": "remote", "action": "rename", "grant": "g2", "name": "Claude, the kitchen"}], "the name typed for g2 was sent as %s" % got
        assert val(ax(d), "set-remote-name-g0") == "", "the typed name is in the new connection's field"
        tricky = "[Claude](https://birch.example) **x** <b>y</b>"
        odd = named_view()
        odd["grants"][0]["label"] = tricky
        feed(d, seed(fx, remote=odd))
        view(d, "remote", 1280, 1100, False)
        assert val(ax_wait(d, "set-remote-name-shown-g1"), "set-remote-name-shown-g1") == tricky, "a typed name is read as markup"
    finally:
        shut_folds(d)
        clean(d)


def several_view():
    """Remote access on, with one connection that holds three walled zones and has a fourth one off: also the design gate's seed for #908. The words are the extra's own."""
    here = Path(__file__).resolve().parent.parent / "extras" / "remote"
    first, second = [(here / n).read_text(encoding="utf-8").strip() for n in ("notice.md", "notice-second.md")]
    v = named_view(notice=first)
    zone = lambda name, read, write, since: {"zone": name, "walled": True, "read": read, "write": write, "since": since, "notice": second}
    v["grants"] = [dict(v["grants"][0], reach=[zone("Work", True, True, "2026-12-08"), zone("Acme", True, False, "2026-12-09"), zone("Birch", True, True, "2026-12-09"),
                                               zone("Personal", False, False, ""), {"zone": "Example", "walled": False, "read": True, "write": True, "since": ""}]),
                   dict(v["grants"][1], reach=[{"zone": "Work", "walled": True, "read": False, "write": False, "since": ""}])]
    return v


def case_settings_remote_access_gives_one_connection_several_walled_zones(d, fx, base):
    """#908: one connection shows three walled zones on and a fourth off. Turning the fourth on shows the notice of a second walled zone, which says what a chat remembers and
    advises a separate chat for each zone, and sends nothing until the yes. Another connection's first walled zone shows the first notice."""
    need_screen()
    try:
        shut_folds(d)
        feed(d, seed(fx, remote=several_view()))
        view(d, "remote", 1280, 1400, False)
        fold(d, "reach-g1", "set-remote-g1-Personal-read")
        items = ax(d)
        got = {z: (on(items, "set-remote-g1-%s-read" % z), on(items, "set-remote-g1-%s-write" % z)) for z in ("Work", "Acme", "Birch", "Personal")}
        assert got == {"Work": (True, True), "Acme": (True, False), "Birch": (True, True), "Personal": (False, False)}, got
        sent(d)
        press(d, "set-remote-g1-Personal-read")
        items = ax_wait(d, "set-remote-notice")
        text = val(items, "set-remote-notice")
        assert val(items, "set-remote-reach-advice-g1").startswith("Use a separate chat for each zone."), "new chat advice is not first"
        assert "stays off until you turn it on here again" in val(items, "set-remote-reach-advice-g1")
        assert "A chat must name the zone it works in." in text
        assert text.startswith("Use a separate chat for each zone. A chat remembers what it read before a change of zone."), text
        assert "Turning on Personal gives this connection one more zone." in text and "{zone}" not in text, text
        assert sent(d) == [], "a walled zone was turned on without its notice"
        for width in SIZES:
            for dark in (False, True):
                d.ask("settingsact", do="size", width=width, height=1400, dark=dark)
                time.sleep(0.5)
                items = ax_wait(d, "set-remote-notice")
                held_inside(items, width)
                if SHOTS["dir"]:
                    shoot(d, "Remote access, a fourth walled zone at %d" % width, dark)
        press(d, "set-remote-confirm")
        assert sent(d) == [{"verb": "remote", "action": "zone", "grant": "g1", "zone": "Personal", "read": True, "write": False, "acknowledged": True}]
        fold(d, "reach-g2", "set-remote-g2-Work-read")
        press(d, "set-remote-g2-Work-read")
        items = ax_wait(d, "set-remote-notice")
        assert val(items, "set-remote-notice").startswith("Turning on Work lets a connected assistant see"), "a first walled zone shows %r" % val(items, "set-remote-notice")
        press(d, "set-remote-cancel")
        assert sent(d) == [], "Cancel sent a request"
    finally:
        shut_folds(d)
        clean(d)


# voice-01100 (#1014): a row for every zone, open and walled; also the design gate's seeds.
CARD_ZONES = (("Home", False), ("Studio", False), ("Work", True), ("Acme", True))


def zones_view(held=(), kind="", switches=(), walls=()):
    """Remote access on, with one connection that holds these zones: {name: (read, write)}. `walls` are the open ones of CARD_ZONES that are walled now."""
    here = Path(__file__).resolve().parent.parent / "extras" / "remote"
    words = {n: (here / ("notice%s.md" % n)).read_text(encoding="utf-8").strip() for n in ("", "-second", "-reader")}
    held, rows = dict(held), []
    for name, walled in CARD_ZONES:
        read, write = held.get(name, (False, False))
        walled = walled or name in walls
        row = {"zone": name, "walled": walled, "read": read, "write": write, "since": "2026-12-08" if read or write else ""}
        if walled and not kind and set(held) - {name}:
            row["notice"] = words["-second"]
        if name in walls and not (read or write):
            row["why"] = "Off since it became walled"
        rows.append(row)
    v = named_view(notice=words[""])
    g = dict(v["grants"][0], zones=rows, reach=[r for r in rows if r["walled"]], switches=list(switches), kind=kind)
    if kind:
        g.update(classes=["read"], notice=words["-reader"])
    v["grants"] = [g]
    return v


def zone_boxes(items):
    return {z: (on(items, "set-remote-g1-%s-read" % z), on(items, "set-remote-g1-%s-write" % z)) for z, _ in CARD_ZONES}


CARD_STATES = (("no zone", {}, ""), ("one zone", {"Home": (True, True)}, ""),
               ("four zones", {"Home": (True, True), "Studio": (True, False), "Work": (True, True), "Acme": (False, True)}, ""),
               ("a zone that became walled", {"Work": (True, True)}, "Home"))


CARD_SIZES = (LEAST, 840, 1280)


def open_reach(d):
    """What it may reach, open: a new seed leaves the fold as the last one had it."""
    if val(ax_wait(d, "set-fold-reach-g1"), "set-fold-reach-g1") == "0":
        fold(d, "reach-g1", "set-remote-g1-Home-read")
    return ax_wait(d, "set-remote-g1-Home-read")


def files_words():
    """The files switch as the extra says it of a connection that writes ("") and of one that only reads."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("app_check_switches", str(Path(__file__).resolve().parent.parent / "extras" / "remote" / "switches.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return {"": mod.words(mod.row("files"), "write"), "reader": mod.words(mod.row("files"), "reader")}


FILES = files_words()


def middle(d, items, ident):
    """The colour in the middle of an empty box."""
    return seen(d, items, [ident])[ident][0]


LONG_ZONE = "Workshop for invented instruments and Unbrokenwordthatdoesnotendanywhere"


def in_columns(items, zones):
    """Every zone's Read box is under the one above it, its Write box too, and the day or the reason; no part of a row lies over another."""
    for part in ("set-remote-g1-%s-read", "set-remote-g1-%s-write", "set-remote-since-g1-%s", "set-remote-zone-g1-%s"):
        at = {z: round(frame(items, part % z)[0]) for z in zones if part % z in items}
        assert len(at) == len(zones) or "since" in part, "%s is missing in a row: %s" % (part, sorted(at))       # a zone never turned on has no words there
        assert len(set(at.values())) < 2, "%s does not line up: %s" % (part, at)
    bottom = 0
    for z in zones:
        name, read, write = (frame(items, i % z) for i in ("set-remote-zone-g1-%s", "set-remote-g1-%s-read", "set-remote-g1-%s-write"))
        assert name[0] + name[2] <= read[0] and read[0] + read[2] < write[0], "the parts of %s's row lie over each other" % z
        assert min(name[1], read[1]) >= bottom - 1, "%s's row lies over the one above" % z
        bottom = max(name[1] + name[3], read[1] + read[3])


def case_settings_remote_access_has_the_same_row_for_every_zone(d, fx, base):
    """#1014: an open zone has the boxes a walled one has and is off until it is turned on; it goes on at once, a walled one after its notice; a connection with none says so."""
    need_screen()
    try:
        shut_folds(d)
        for name, held, walled in CARD_STATES:
            feed(d, seed(fx, remote=zones_view(held, walls=(walled,))))
            view(d, "remote", 1280, 1400, False)
            open_reach(d)
            for width in CARD_SIZES:
                for dark in (False, True):
                    d.ask("settingsact", do="size", width=width, height=1400, dark=dark)
                    time.sleep(0.5)
                    items = ax_wait(d, "set-remote-g1-Home-read")
                    held_inside(items, width)
                    if walled and width > LEAST:             # why it is off, on one line
                        assert frame(items, "set-remote-since-g1-" + walled)[3] <= frame(items, "set-remote-since-g1-Work")[3] + 1, "the reason takes two lines at %d" % width
                    assert zone_boxes(items) == {z: held.get(z, (False, False)) for z, _ in CARD_ZONES}, (name, zone_boxes(items))
                    in_columns(items, [z for z, _ in CARD_ZONES])
                    assert (items["set-remote-g1-Home-read"]["label"], items["set-remote-g1-Work-write"]["label"]) == ("Home, Read", "Work, Write")
                    says = {z: val(items, "set-remote-since-g1-" + z) for z, _ in CARD_ZONES if "set-remote-since-g1-" + z in items and val(items, "set-remote-since-g1-" + z)}
                    assert says == dict({z: "On since 2026-12-08" for z in held}, **({walled: "Off since it became walled"} if walled else {})), (name, says)
                    if not held:                             # what to do after a sign-in is no hint: it reads as well as the words on sessions, in both themes
                        ground, ink = seen(d, items, ["set-note-remote-nozone-g1"])["set-note-remote-nozone-g1"]
                        assert contrast(ground, ink) >= 7, "the line for no zone is too light: %.1f" % contrast(ground, ink)
                    assert bool([i for i in items if i.endswith("remote-nozone-g1")]) == (not held), "%s: the line for no zone is wrong: %s" % (name, sorted(items))
                    assert "A zone is off until you turn it on here, open or walled." in val(items, "set-remote-reach-advice-g1")
                    assert not [i for i in items if i.startswith("set-remote-switch-")], "a part for switches with none in the list"
                    if SHOTS["dir"]:
                        shoot(d, "V4 card, " + name, dark, width)
            feed(d, seed(fx, remote=zones_view()))
        long = zones_view({"Home": (True, True), "Studio": (True, False)}, walls=("Home",))
        for row in long["grants"][0]["zones"]:
            row["zone"] = LONG_ZONE if row["zone"] == "Studio" else row["zone"]
        feed(d, seed(fx, remote=long))
        for width in CARD_SIZES:
            view(d, "remote", width, 1400, False)
            items = open_reach(d)
            held_inside(items, width)
            in_columns(items, ["Home", LONG_ZONE, "Work", "Acme"])
            assert val(items, "set-remote-zone-g1-" + LONG_ZONE) == LONG_ZONE
            assert frame(items, "set-remote-zone-g1-" + LONG_ZONE)[3] > 1.8 * frame(items, "set-remote-zone-g1-Home")[3], "the long name does not go on in a second line"
            if SHOTS["dir"]:
                shoot(d, "V4 card, a long zone name", False, width)
        feed(d, seed(fx, remote=zones_view()))
        view(d, "remote", 1280, 1400, False)
        open_reach(d)
        sent(d)
        press(d, "set-remote-g1-Home-read")
        assert "set-remote-notice" not in ax(d), "an open zone shows a notice"
        assert sent(d) == [{"verb": "remote", "action": "zone", "grant": "g1", "zone": "Home", "read": True, "write": False, "acknowledged": False}]
        press(d, "set-remote-g1-Work-read")
        assert val(ax_wait(d, "set-remote-notice"), "set-remote-notice").startswith("Turning on Work lets a connected assistant see")
        assert sent(d) == [], "a walled zone was turned on without its notice"
        press(d, "set-remote-cancel")
    finally:
        shut_folds(d)
        clean(d)


def items_label(items, ident):
    assert ident in items, ident
    return items[ident]["label"] or items[ident]["value"]


def turned_on(d, ident, warning, request):
    """A tick sends nothing: the whole warning stands under the box with Turn on and Cancel. Cancel leaves it off; Turn on sends that the warning was read (#1072)."""
    for answer in ("no", "yes"):
        press(d, "set-" + ident)
        items = ax_wait(d, "set-%s-warning" % ident)
        assert val(items, "set-%s-warning" % ident) == warning, val(items, "set-%s-warning" % ident)
        assert sent(d) == [] and not on(items, "set-" + ident), "a tick turned it on before the warning was read"
        press(d, "set-%s-%s" % (ident, answer))
        assert sent(d) == ([] if answer == "no" else [dict(request, on=True, acknowledged=True)]), "%s sent %s" % (answer, sent(d, clear=False))
        assert "set-%s-warning" % ident not in ax(d), "the warning stays after its answer"


def case_settings_remote_access_shows_a_connections_switches_and_a_reader(d, fx, base):
    """#1014: each switch the extra lists has a box, with what it gives away in short under its title; a tick shows all of it, and only *Turn on* sends its key. A connection that only reads has the rows, and the
    reason a switch is not for it."""
    need_screen()
    row = lambda on_, cannot="": {"key": "seeded", "title": "Do the seeded thing", "says": "In short.", "detail": "What it gives away.", "on": on_, "cannot": cannot}
    try:
        shut_folds(d)
        for name, kind, was, cannot in (("switch off", "", False, ""), ("switch on", "", True, ""), ("reader", "reader", False, "This is not for a connection that only reads.")):
            told = zones_view({"Studio": (True, not kind), "Work": (True, False)}, kind, [row(was, cannot), dict(FILES[kind], key="files", on=False, cannot="")])
            for g in told["grants"]:
                g.pop("writes", None)            # what it saved is no part of this case, and its line would push the zones out of the picture
            feed(d, seed(fx, remote=told))
            view(d, "remote", 1280, 1400, False)
            open_reach(d)
            for width in CARD_SIZES:
                for dark in (False, True):
                    d.ask("settingsact", do="size", width=width, height=1400, dark=dark)
                    time.sleep(0.5)
                    items = ax_wait(d, "set-remote-switch-g1-seeded")
                    held_inside(items, width)
                    assert on(items, "set-remote-switch-g1-seeded") == was, name
                    in_columns(items, [z for z, _ in CARD_ZONES])
                    boxes = ["set-remote-g1-Home-read", "set-remote-g1-Home-write"]                     # both off: only what can be pressed looks like it
                    assert [items[b]["enabled"] for b in boxes] == [True, not kind], (name, [items[b]["enabled"] for b in boxes])
                    grounds = [middle(d, items, b) for b in boxes]
                    assert (grounds[0] == grounds[1]) == (not kind), "%s: the Write box looks as the Read box does: %s" % (name, grounds)
                    assert val(items, "set-remote-switch-g1-files-says") == FILES[kind]["detail"], name          # an extra with no short sentence: all of it in the open
                    assert items["set-remote-switch-g1-files"]["label"] == FILES[kind]["title"], name
                    assert val(items, "set-remote-switch-g1-seeded-says") == (cannot or "In short."), val(items, "set-remote-switch-g1-seeded-says")
                    assert val(items, "set-remote-reach-advice-g1").startswith("A zone is off" if kind else "Use a separate chat for each zone."), name
                    if SHOTS["dir"]:
                        shoot(d, "V4 card, " + name, dark, width)
            sent(d)
            if not kind:
                if not was:
                    turned_on(d, "remote-switch-g1-seeded", "What it gives away.", {"verb": "remote", "action": "switch", "grant": "g1", "name": "seeded"})
                else:
                    press(d, "set-help-remote-switch-g1-seeded")
                    assert val(ax_wait(d, "set-remote-switch-g1-seeded-full"), "set-remote-switch-g1-seeded-full") == "What it gives away."
                    press(d, "set-help-remote-switch-g1-seeded")
                    press(d, "set-remote-switch-g1-seeded")
                    assert sent(d) == [{"verb": "remote", "action": "switch", "grant": "g1", "name": "seeded", "on": False}], "turning it off asked something"
    finally:
        shut_folds(d)
        clean(d)


def case_settings_remote_access_draws_an_older_extra_as_it_was(d, fx, base):
    """#1014: an extra from before 0.110.0 sends no `zones`: an open zone is always in its reach, so it has no box, and the words are those of before."""
    need_screen()
    try:
        shut_folds(d)
        feed(d, seed(fx, remote=remote_view("on")))
        view(d, "remote", 1280, 1400, False)
        fold(d, "reach-g1", "set-remote-g1-Work-read")
        items = ax(d)
        advice = val(items, "set-remote-reach-advice-g1")
        assert "set-remote-g1-Example-read" not in items, "an open zone of an older extra has a box that does nothing"
        assert "Walled zones are off by default." in advice and "one walled zone at a time" in advice, advice
        assert not [i for i in items if i.endswith("remote-nozone-g1")]
    finally:
        shut_folds(d)
        clean(d)


CASES_VOICE_01100 = [
    ("Settings, Remote access has the same row for every zone, open and walled", case_settings_remote_access_has_the_same_row_for_every_zone),
    ("Settings, Remote access shows a connection's switches, and a reader", case_settings_remote_access_shows_a_connections_switches_and_a_reader),
    ("Settings, Remote access draws an older extra as it was", case_settings_remote_access_draws_an_older_extra_as_it_was),
]
CASES.extend(CASES_VOICE_01100)


CASES_REMOTE_0990 = [
    ("Settings, Remote access names each connection and Revoke asks by name", case_settings_remote_access_names_each_connection_and_revoke_asks_by_name),
    ("Settings, Remote access shows the address with /mcp and Copy copies exactly it", case_settings_remote_access_shows_the_address_with_mcp_and_copy_copies_exactly_it),
]
CASES.extend(CASES_REMOTE_0990)
CASES.append(("Settings, the dictation key message names the pane of the version and opens it", case_settings_the_dictation_key_message_names_the_pane_of_the_version_and_opens_it))
CASES.append(("Settings, Remote access gives one connection several walled zones, each after its notice", case_settings_remote_access_gives_one_connection_several_walled_zones))


# ---- away-01060 (#966): the one notice that leaves this computer ----------------------------------------------------------

def phone_doc(fx, paired, on):
    doc = seed(fx)
    doc["notifications"]["notify_set_up"] = True
    doc["notifications"]["settings"]["tell"]["needs-you"] = True
    doc["notifications"]["settings"]["phone"], doc["notifications"]["phone_paired"] = on, paired
    return doc


PHONE_WHAT = "When a session needs you and this computer is locked or not in use: one Telegram message that names the thread, with a link to Claude."
SESSIONS_WARNING = ("A session can change files and run programs on this Mac, also outside its zone. The assistant can start one without you: Garrick cannot check that you said yes. "
                    "What your Claude Code settings allow runs without asking.\n\nTurning this off ends no session that is open.")
SESSIONS_SAYS = "It can start one without asking you. A session can change files and run programs on this Mac, also outside its zone."


def seen(d, items, idents):
    """What the window's own picture shows of each element: (its ground, the pixel farthest from it). No screen is read."""
    px = sys.modules["app_check_status"].png_pixels
    out = {}
    with tempfile.TemporaryDirectory() as tmp:
        shot = Path(tmp) / "window.png"
        got = d.ask("settingsshot", path=str(shot))
        assert got.get("ok"), "no picture of the Settings window: %s" % got
        w, h, rows = px(shot)
    win = d.ask("settingsax")["win"]                       # the tree's places are the screen's, the picture is the window's with its title bar
    scale = w / win["w"]
    left, top = win["x"], win["y"] - (h / scale - win["h"])
    for ident in idents:
        x, y, wide, high = frame(items, ident)
        x, y = x - left, y - top
        part = [row[int(x * scale):int((x + wide) * scale)] for row in rows[int(y * scale):int((y + high) * scale)]]
        assert part and part[0], "%s is not in the picture" % ident
        flat = [p for row in part for p in row]
        ground = max(set(flat), key=flat.count)
        out[ident] = (ground, max(flat, key=lambda p: sum((a - b) ** 2 for a, b in zip(p, ground))))
    return out


def contrast(a, b):
    def lum(c):
        r, g, b = [(v / 255 / 12.92 if v / 255 <= 0.04045 else ((v / 255 + 0.055) / 1.055) ** 2.4) for v in c]
        return 0.2126 * r + 0.7152 * g + 0.0722 * b
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def reads_well(d, items, idents):
    """Each of these lines is drawn with 4.5 to 1 or more against its ground."""
    weak = {i: round(contrast(*c), 2) for i, c in seen(d, items, idents).items() if contrast(*c) < 4.5}
    assert not weak, "lines that must be read are drawn too faint: %s" % weak


def greyed(d, items, shut, free):
    """The box that cannot be pressed is filled with another colour than one that can."""
    got = seen(d, items, [shut, free])
    a, b = got[shut][0], got[free][0]
    assert sum(abs(x - y) for x, y in zip(a, b)) >= 30, "%s cannot be pressed and looks as %s does: %s and %s" % (shut, free, a, b)


def case_settings_tell_my_phone_is_off_until_a_chat_is_paired_and_sends_its_own_verb(d, fx, base):
    """B4 (#966): with no chat paired there is no row (#1072); paired it is off until pressed, and a press sends the app's own
    verb and nothing with the other notices; on it is on; a chat gone since leaves it open to be turned off, and an older helper draws no row."""
    need_screen()
    try:
        def says(items):              # one line under the row, always there, two lines of text at most at the least width
            assert txt(items.get("set-nt-phone-what", {"value": "", "label": ""})) == PHONE_WHAT, "the row does not say what is sent and when"
            assert frame(items, "set-nt-phone-what")[3] <= 40, "the line under the row takes %.0f points" % frame(items, "set-nt-phone-what")[3]
        feed(d, phone_doc(fx, False, False))
        view(d, "notify")
        assert not [i for i in ax_wait(d, "set-nt-needs-you") if "nt-phone" in i], "the row is drawn with no chat to send to"
        feed(d, phone_doc(fx, True, False))

        def off(items):
            assert not on(items, "set-nt-phone") and items["set-nt-phone"]["enabled"] and "set-hint-nt-phone" not in items, items["set-nt-phone"]
            says(items)
        each_view(d, "notify", off, shot="Notifications, phone off", shots=SIZES)
        sent(d)
        press(d, "set-nt-phone")
        assert sent(d) == [{"verb": "channel-answers", "channel": "telegram", "away": True}]
        assert on(ax(d), "set-nt-phone")
        press(d, "set-nt-finished")
        got = sent(d)
        assert len(got) == 1 and got[0]["verb"] == "settings" and got[0]["change"] == {"notifications": {"tell": {"finished": False}}}, got
        each_view(d, "notify", lambda items: on(items, "set-nt-phone") or (_ for _ in ()).throw(AssertionError("the box is not on")),
                  shot="Notifications, phone on", shots=SIZES)
        feed(d, phone_doc(fx, False, True))
        time.sleep(0.5)
        items = ax(d)
        assert items["set-nt-phone"]["enabled"], "a chat gone since holds the box on"
        assert txt(items["set-hint-nt-phone"]) == "No Telegram chat is connected, so nothing is sent.", items.get("set-hint-nt-phone")
        press(d, "set-nt-phone")
        assert sent(d) == [{"verb": "channel-answers", "channel": "telegram", "away": False}]
        before = phone_doc(fx, True, False)
        del before["notifications"]["settings"]["phone"]
        feed(d, before)
        time.sleep(0.5)
        assert "set-nt-phone" not in ax(d), "an older helper's document draws the row"
    finally:
        clean(d)


CASES.append(("Settings, Tell my phone is off until a chat is paired and sends its own verb", case_settings_tell_my_phone_is_off_until_a_chat_is_paired_and_sends_its_own_verb))


def sessions_view():
    """Remote access on with the switch for a Claude Code session (#952) off, on, and not to be turned on; the third card is an extra's from before, with none."""
    v = named_view()
    v["grants"] = [dict(v["grants"][0], sessions={"on": False, "cannot": ""}), dict(v["grants"][1], sessions={"on": True, "cannot": "", "open": 2}),
                   dict(v["grants"][2], kind="reader", classes=["read"], sessions={"on": False, "cannot": "This connection only reads, so it cannot start a session."}),
                   dict(v["grants"][2], id="g4", short="90ab12cd")]
    return v


def case_settings_remote_access_lets_a_connection_start_a_session_only_when_it_is_turned_on(d, fx, base):
    """B2 (#952): each card has its own switch, off until pressed; a press sends that card's id and what was asked. One that cannot be turned on is greyed out and says why;
    one that is on with a reason against it can still be turned off, and a card of an older extra has no switch."""
    need_screen()
    try:
        shut_folds(d)
        feed(d, seed(fx, remote=sessions_view()))

        def check(items):
            assert not on(items, "set-remote-sessions-g1") and items["set-remote-sessions-g1"]["enabled"], "the switch is not off and open"
            assert on(items, "set-remote-sessions-g2"), "a switch that is on is drawn off"
            for g in ("g1", "g2"):          # what it gives away is in the open, on or off, in short
                assert val(items, "set-remote-sessions-%s-says" % g) == SESSIONS_SAYS, val(items, "set-remote-sessions-%s-says" % g)
                assert items["set-remote-sessions-" + g]["label"] == "Open a Claude Code session that you continue in the Claude app", items["set-remote-sessions-" + g]
                assert "set-remote-sessions-%s-warning" % g not in items, "the whole warning is there with nobody asking"
            assert val(items, "set-remote-sessions-open-g2") == "2 sessions are open." and "set-remote-sessions-open-g1" not in items, "the open sessions are not counted"
            assert not on(items, "set-remote-sessions-g3") and not items["set-remote-sessions-g3"]["enabled"], "one that cannot be turned on is open"
            assert val(items, "set-remote-sessions-g3-says") == "This connection only reads, so it cannot start a session."
            assert "set-help-remote-sessions-g3" not in items, "a switch that cannot be turned on has a ?"
            assert "set-remote-sessions-g4" not in items, "an older extra's card has the switch"
        for width in SIZES:
            for dark in (False, True):
                view(d, "remote", width, 1500, dark)
                items = ax_wait(d, "set-remote-sessions-g1")
                check(items)
                held_inside(items, width)
                if SHOTS["dir"]:
                    shoot(d, "Remote access, a session at %d" % width, dark)
        shut = sessions_view()                # the one that cannot be turned on first, so that it and the next card are both in the window
        shut["grants"] = shut["grants"][2:3] + shut["grants"][:2]
        feed(d, seed(fx, remote=shut))
        for width in SIZES:
            for dark in (False, True):
                view(d, "remote", width, 1500, dark)
                items = ax_wait(d, "set-remote-sessions-g3")
                reads_well(d, items, ["set-remote-sessions-g3-says", "set-remote-sessions-g1-says"])
                greyed(d, items, "set-remote-sessions-g3", "set-remote-sessions-g1")
                if SHOTS["dir"]:
                    shoot(d, "Remote access, a session that cannot be turned on at %d" % width, dark)
        feed(d, seed(fx, remote=sessions_view()))
        view(d, "remote", 1280, 1500, False)
        ax_wait(d, "set-remote-sessions-g1")
        sent(d)
        turned_on(d, "remote-sessions-g1", SESSIONS_WARNING, {"verb": "remote", "action": "sessions", "grant": "g1"})
        press(d, "set-remote-sessions-g2")
        assert sent(d) == [{"verb": "remote", "action": "sessions", "grant": "g2", "on": False}]
        assert items_label(ax(d), "set-remote-sessions-end-g2") == "End its sessions"
        press(d, "set-remote-sessions-end-g2")
        ax_wait(d, "set-remote-end-yes")                      # it asks first (#1083)
        press(d, "set-remote-end-yes")
        assert sent(d) == [{"verb": "remote", "action": "sessions-end", "grant": "g2"}]
        gone = sessions_view()
        gone["grants"][1]["sessions"]["open"] = 1
        gone["grants"][1]["sessions"]["cannot"] = "Claude Code is not on this Mac."
        feed(d, seed(fx, remote=gone))
        time.sleep(0.5)
        items = ax_wait(d, "set-remote-sessions-g2")
        assert items["set-remote-sessions-g2"]["enabled"], "one that is on cannot be turned off"
        assert val(items, "set-remote-sessions-open-g2") == "1 session is open.", "one open session is not counted"
        press(d, "set-remote-sessions-g2")
        assert sent(d) == [{"verb": "remote", "action": "sessions", "grant": "g2", "on": False}]
    finally:
        shut_folds(d)
        clean(d)


CASES.append(("Settings, Remote access lets a connection start a session only when it is turned on",
              case_settings_remote_access_lets_a_connection_start_a_session_only_when_it_is_turned_on))


def ending_view(open1=2, open2=2):
    """Two connections with one name, each with sessions open: only the card says which is asked about."""
    v = sessions_view()
    for g, n in ((v["grants"][0], open1), (v["grants"][1], open2)):
        g.update(label="Claude, Acme account", sessions={"on": True, "cannot": "", "open": n})
    return v


def case_settings_remote_access_asks_before_it_ends_the_sessions_of_a_connection(d, fx, base):
    """E1 (#1083): the first press of *End its sessions* sends nothing and asks on that card, with the connection's name and the number; Cancel closes the question; the yes sends that
    card's id, though another card has the same name. The number follows the document while the question is open, one is a session, and none closes it for good. *Revoke*'s question
    and this one are never open together."""
    need_screen()
    asks = "End the %s of Claude, Acme account? Work %s doing now stops."

    def two(a, b):
        feed(d, seed(fx, remote=ending_view(a, b)))
        time.sleep(0.4)
        return ax(d)
    try:
        shut_folds(d)
        feed(d, seed(fx, remote=ending_view()))
        view(d, "remote", 1280, 1500, False)
        ax_wait(d, "set-remote-sessions-end-g2")
        sent(d)
        press(d, "set-remote-sessions-end-g2")
        assert sent(d) == [], "the first press of End its sessions sent a request"
        items = ax_wait(d, "set-remote-end-ask")
        assert val(items, "set-remote-end-ask") == asks % ("2 sessions", "they are"), val(items, "set-remote-end-ask")
        assert (items_label(items, "set-remote-end-yes"), items_label(items, "set-remote-end-no")) == ("End its sessions", "Cancel")
        assert frame(items, "set-remote-grant-g2")[1] <= frame(items, "set-remote-end-ask")[1] <= frame(items, "set-remote-grant-g2")[1] + frame(items, "set-remote-grant-g2")[3], "the question is not on the card it is about"
        press(d, "set-remote-end-no")
        items = ax(d)
        assert sent(d) == [] and "set-remote-end-ask" not in items and "set-remote-sessions-end-g2" in items, "Cancel sent a request or left the question"
        press(d, "set-remote-sessions-end-g2")
        ax_wait(d, "set-remote-end-ask")
        first = len(rereads(d))
        assert first >= 1, "the press did not ask for the document again"
        d.wait(lambda: len(rereads(d)) > first + 1, 20, "the document to be asked for again while the question is open")
        items = two(2, 3)
        assert val(items, "set-remote-end-ask") == asks % ("3 sessions", "they are"), "the question keeps an old number: %s" % val(items, "set-remote-end-ask")
        items = two(2, 1)
        assert val(items, "set-remote-end-ask") == asks % ("1 session", "it is"), val(items, "set-remote-end-ask")
        for width in SIZES:
            for dark in (False, True):
                view(d, "remote", width, 1500, dark)
                items = ax_wait(d, "set-remote-end-ask")
                held_inside(items, width)
                if SHOTS["dir"]:
                    shoot(d, "Remote access, end one session", dark, width)
        view(d, "remote", 1280, 1500, False)
        press(d, "set-remote-revoke-g1")
        items = ax_wait(d, "set-remote-revoke-ask")
        assert "set-remote-end-ask" not in items, "both questions are open"
        press(d, "set-remote-sessions-end-g2")
        items = ax_wait(d, "set-remote-end-ask")
        assert "set-remote-revoke-ask" not in items, "both questions are open"
        assert "set-remote-end-ask" not in two(2, 0), "the question stays with no session to end"
        assert "set-remote-end-ask" not in two(2, 2), "the question came back by itself"
        assert sent(d) == [], "a question that closed by itself sent a request"
        press(d, "set-remote-sessions-end-g2")
        ax_wait(d, "set-remote-end-yes")
        press(d, "set-remote-end-yes")
        assert sent(d) == [{"verb": "remote", "action": "sessions-end", "grant": "g2"}], "the yes did not end the sessions of its own card"
        assert "set-remote-end-ask" not in ax(d), "the question stays after its yes"
        sent(d)
        time.sleep(6)
        assert rereads(d) == [], "the document is still asked for with no question open"
        press(d, "set-remote-sessions-end-g2")
        ax_wait(d, "set-remote-end-ask")
        view(d, "look", 1280, 1500, False)
        sent(d)
        time.sleep(6)
        assert rereads(d) == [], "the question goes on behind another section"
    finally:
        shut_folds(d)
        clean(d)


CASES.append(("Settings, Remote access asks before it ends the sessions of a connection", case_settings_remote_access_asks_before_it_ends_the_sessions_of_a_connection))


# ---- Ask where it does not answer (the design verdict of 0.113.0) -------------------------------------------------------------
# A second app of the same build in each state. Where Ask does not answer, the rows under its switch are dimmed and take no press, the box still
# shows the owner's choice, and the stored choices are as they were.

ASK_ROWS = ("set-menu-askkey", "set-menu-askclose-click", "set-menu-dictation", "set-ch-ask-answers", "set-ch-ask-autonomy")


def ask_state(d, fx, claude, shot, check, after=None):
    need_screen()
    two = None
    try:
        two = A.ask_app(d, fx, claude)
        feed(two, seed(fx))
        view(two, "ask", 840, 800)
        ax_wait(two, "set-menu-ask")
        check(more(two, "ask", "set-menu-dictation"))
        if SHOTS["dir"]:
            for dark in (False, True):
                view(two, "ask", 840, 800, dark)
                ax_wait(two, "set-menu-ask")
                shoot(two, shot, dark, 840)
        if after:
            after(two)
    finally:
        if two:
            two.close()


def dimmed(items):
    live = [i for i in ASK_ROWS if items[i]["enabled"]]
    assert not live, "rows that still take input: %s" % live


def case_settings_ask_with_no_assistant_dims_its_rows_and_says_why(d, fx, base):
    def check(items):
        assert "Claude Code was not found" in txt(items["set-hint-menu-ask"]), txt(items["set-hint-menu-ask"])
        assert on(items, "set-menu-ask") and items["set-menu-ask"]["enabled"], "the box does not show the choice, open to a no: %s" % items["set-menu-ask"]
        dimmed(items)

    def no(two):                              # a no before an assistant is there: taken, sent, and nothing says any more that Ask comes on
        sent(two)
        press(two, "set-menu-ask")
        assert sent(two) == [change("ask", False)], "the no was not sent"
        items = ax_wait(two, "set-menu-ask")
        assert not on(items, "set-menu-ask"), "the box did not take the no"
        assert "comes on" not in txt(items["set-hint-menu-ask"]), "it still says that Ask comes on"
    ask_state(d, fx, fx.base / "no-claude-here", "Ask with no assistant", check, no)


def case_settings_ask_with_no_deny_list_dims_its_rows_and_says_why(d, fx, base):
    claude = fx.base / "stand-in-claude"
    A.stand_in_claude(claude)
    kept = [(p, p.read_bytes()) for p in (fx.ws / "System").glob("*/headless-settings.json")]
    assert kept, "the fixture has no deny list to take away"

    def check(items):
        said = txt(items["set-hint-menu-ask"])
        assert said and ".json" not in said and "a file of Garrick's" in said, said
        assert on(items, "set-menu-ask") and items["set-menu-ask"]["enabled"], items["set-menu-ask"]
        dimmed(items)
    try:
        for p, _ in kept:
            p.unlink()
        ask_state(d, fx, claude, "Ask with no deny list", check)
    finally:
        for p, data in kept:
            p.write_bytes(data)


def case_settings_ask_switched_off_dims_its_rows(d, fx, base):
    claude = fx.base / "stand-in-claude"
    A.stand_in_claude(claude)
    path = fx.ws / "System" / "garrick-settings.json"
    before = path.read_bytes() if path.exists() else None
    saved = json.loads(before) if before else {}
    stored = json.dumps(dict(saved, ask=False))

    def check(items):
        assert not on(items, "set-menu-ask") and items["set-menu-ask"]["enabled"], "the switch is not open to be ticked: %s" % items["set-menu-ask"]
        dimmed(items)
    try:
        path.write_text(stored)
        ask_state(d, fx, claude, "Ask switched off", check)
        assert path.read_text() == stored, "looking at the section changed a stored choice"
    finally:
        if before is None:
            path.unlink(missing_ok=True)
        else:
            path.write_bytes(before)


CASES_ASK_STATES = [("Settings, Ask with no assistant dims its rows and says why", case_settings_ask_with_no_assistant_dims_its_rows_and_says_why),
                    ("Settings, Ask with no deny list dims its rows and says why", case_settings_ask_with_no_deny_list_dims_its_rows_and_says_why),
                    ("Settings, Ask switched off dims its rows", case_settings_ask_switched_off_dims_its_rows)]
CASES.extend(CASES_ASK_STATES)


# ---- 0.120.0 (A1, #1081): an old release while nobody looks for newer ones -------------------------------------------------

def case_settings_about_says_an_old_garrick_and_offers_to_check_or_to_tell(d, fx, base):
    """About, with the check off and a release the document dates: the line, *Check now* asking once, *Tell me when one is out* turning the check on, and what that
    sends beside it. With the check on, or no day in the document, there is no line."""
    need_screen()
    doc = seed(fx)
    doc["release"].update({"notice_on": False, "from": "7 November"})
    try:
        feed(d, doc)

        def check(items):
            assert val(items, "set-old-line") == "This Garrick is from 7 November. It does not look for newer ones by itself.", items.get("set-old-line")
            assert val(items, "set-old-sends") == "Telling you asks GitHub once a day, and sends nothing about your workspace."
            assert "set-old-check" in items and "set-old-tell" in items
        each_view(d, "about", check, shot="About, an old Garrick")
        sent(d)
        press(d, "set-old-check")
        assert sent(d) == [{"verb": "release-check"}]
        press(d, "set-old-tell")
        assert sent(d) == [change("release-notice", True)]
        assert "set-old-line" not in ax(d), "the line is still there with the check on"
        older_doc = seed(fx)
        older_doc["release"].update({"notice_on": False})
        older_doc["release"].pop("from", None)
        feed(d, older_doc)
        assert "set-old-line" not in ax_wait(d, "set-version"), "a document with no day drew the line"
    finally:
        clean(d)


CASES.append(("A1: Settings, About says an old Garrick and offers to check or to tell", case_settings_about_says_an_old_garrick_and_offers_to_check_or_to_tell))
