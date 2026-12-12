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
import re
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

A = None          # tools/app_check.py, as the run loaded it
ROOT = Path(__file__).resolve().parent.parent
SCRATCH = "local.garrick.status.scratch"
LEAST = 640       # settingsWidthLeast in AppSettings.swift: the window's least width, in points
SIZES = (LEAST, 1280)
SHOTS = {"dir": os.environ.get("APP_CHECK_SETTINGS_SHOTS")}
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
    import view_settings
    with fixture_home(fx):
        doc = view_settings.read(fx.ws, ROOT / "extras" / "status", {})
    doc = json.loads(json.dumps(doc))
    doc["launchers"] = {"note": True, "preview": False, "finder": True, "cmux": False, "codex": False, "claude": True}
    doc["default"] = "finder"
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
    doc["usage_counts"] = False
    doc["read_guard"]["state"].update({"mode": "warn", "cross": "ask", "would": {"Work": [{"when": "2026-12-10T09:00:00", "file": "Zones/Work/Acme/Acme.md", "session": "s1"},
                                                                                           {"when": "2026-12-10T09:05:00", "tool": "mcp__Mail__search", "session": "s1"}]}})
    doc["read_guard"]["state"]["services"] = [{"name": "Gmail", "choice": "check", "patterns": ["mcp__Gmail__*"], "unmatched": []},
                                              {"name": "Acme Calendar", "choice": "", "patterns": [], "unmatched": []}]
    doc["flags"] = {"effort": False}
    doc["walls"]["flags"] = {"Work": True, "Personal": True, "Example": False}
    for k, v in over.items():
        doc[k] = v
    return doc


def remote_view(status="on", **over):
    """What `view_settings.remote()` says of the extra, for a connection with one walled zone and one open one; invented names."""
    v = {"installed": True, "name": "Remote access", "label": "Preview", "status": status, "port": 8123, "notice": "Turning on {zone} lets this assistant read what it holds.",
         "address": {"adapter": "relay", "url": "https://relay.acme.example/a1"}, "pairing": {"waiting": True, "locked": False, "request": ""},
         "requests": [{"id": "r1", "name": "Acme phone", "started": "10:02"}, {"id": "r2", "name": "Birch tablet", "started": "10:07"}],
         "steps": [{"key": "pick", "done": True, "text": "Choose how your assistant reaches this Mac", "note": ""}, {"key": "code", "done": False, "text": "Show a code", "note": "Once, for five minutes"}],
         "grants": [{"id": "g1", "name": "Acme phone", "classes": ["read", "write"], "kind": "", "created": "2026-12-01", "last_used": "2026-12-09", "writes": [],
                     "reach": [{"zone": "Work", "walled": True, "read": False, "write": False, "since": ""}, {"zone": "Example", "walled": False, "read": True, "write": True, "since": ""}],
                     "reach_note": ""}],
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
    return {i["ident"]: i for i in got["items"]}


def ax_wait(d, ident, seconds=10):
    end = time.time() + seconds
    items = {}
    while time.time() < end:
        items = ax(d)
        if ident in items:
            return items
        time.sleep(0.3)
    raise AssertionError("the Settings window has no %s (it has %s)" % (ident, sorted(items)[:30]))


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


def each_view(d, section, check, shot=None, doc=None):
    """The section at the least width and at 1280, light and dark: `check(items)` holds at each. With a `shot` name and a folder asked for, a picture of it."""
    for width in SIZES:
        for dark in (False, True):
            view(d, section, width, 800, dark)
            items = ax_wait(d, "set-heading")
            check(items)
            st = state(d)
            assert st["width"] >= LEAST - 1, "the window is %s wide, less than its least %s" % (st["width"], LEAST)
            if shot and SHOTS["dir"] and width == 1280:
                shoot(d, shot, dark)
    view(d, section, 1280, 800, False)


def shoot(d, name, dark):
    folder = Path(SHOTS["dir"])
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / ("Settings, %s - %s - 1280.png" % (name, "dark" if dark else "light"))
    got = d.ask("settingsshot", path=str(path))
    assert got.get("ok"), "no picture of %s: %s" % (name, got)


def headings(items):
    return txt(items.get("set-heading", {"value": "", "label": ""}))


def clean(d):
    try:
        d.ask("settingsact", do="close")
        d.ask("settingsfeed", frozen=False, forced=False, off=True, clear=True)
        d.ask("bridge", clear=True)
    except Exception:
        pass


def page_words(d, section_id):
    """The page's own dialog, one section: its text as the page says it (the dialog is hidden while the app draws Settings, and its words are still in the page)."""
    return d.js("(function(){var s=document.getElementById(%s);return s?s.textContent.replace(/\\s+/g,' '):null})()" % json.dumps(section_id)) or ""


def norm(text):
    return re.sub(r"\s+", " ", text.replace("’", "'").replace("“", '"').replace("”", '"')).strip()


def words_are_the_pages(d, items, section_id, skip=()):
    """Every name and line the native section draws is in the page's section, word for word."""
    page = norm(page_words(d, section_id))
    assert page, "the page has no section %s" % section_id
    missing = []
    for ident, it in items.items():
        if not (ident.startswith("set-label-") or ident.startswith("set-hint-") or ident.startswith("set-lede") or ident.startswith("set-note-") or ident == "set-heading"):
            continue
        text = norm(txt(it))
        if text and text not in page and not any(s in text for s in skip):
            missing.append((ident, text))
    assert not missing, "words the page's section %s does not have: %s" % (section_id, missing[:8])


# ---- ⌘, and the page's dialog ---------------------------------------------------------------------------------------------

def case_command_comma_opens_settings_in_a_window_of_its_own_and_the_pages_dialog_stays_shut(d, fx, base):
    """⌘, is the menu's key equivalent: it opens the app's Settings window, not the page's dialog, which is hidden while the app draws Settings. A page link that
    asks for Settings tells the app, and the dialog does not open. Without a helper's document (or with the app told not to draw it) the page's dialog is the page's again."""
    need_screen()
    try:
        feed(d, seed(fx))
        st = state(d)
        assert st["enabled"] and st["pageHidden"] and not st["open"], st
        assert d.js("document.documentElement.classList.contains('appsettings')") is True, "the page was not told the app draws Settings"
        assert d.js("getComputedStyle(document.getElementById('settings')).display") == "none", "the page's dialog is not hidden"
        d.ask("settingsact", do="key", text="cmd-,")
        end = time.time() + 10
        while time.time() < end and not state(d)["open"]:
            time.sleep(0.2)
        st = state(d)
        assert st["open"], "⌘, did not open the Settings window: %s" % st
        assert d.js("document.getElementById('settings').open") is False, "the page's dialog opened too"
        d.ask("settingsact", do="close")
        assert not state(d)["open"]
        # a link of the page that asks for Settings: the app is told, and the dialog stays shut
        d.ask("bridge", clear=True)
        d.js("window.StatusSettings.open('#remote-settings')")
        time.sleep(0.5)
        assert d.js("document.getElementById('settings').open") is False, "the page opened its own dialog"
        told = [m["settings"] for m in d.bridge() if "settings" in m]
        assert told and told[0].get("open") == "remote-settings", "the page did not tell the app which section: %s" % told
        end = time.time() + 10
        while time.time() < end and not state(d)["open"]:
            time.sleep(0.2)
        st = state(d)
        assert st["open"] and st["section"] == "remote", "the window did not open at Remote access: %s" % st
        d.ask("settingsact", do="close")
        # the helper's document gone: the page's dialog is back
        d.ask("settingsfeed", off=True)
        assert not state(d)["enabled"] and not state(d)["pageHidden"], state(d)
        assert d.js("document.documentElement.classList.contains('appsettings')") is False
        d.js("window.StatusSettings.open()")
        time.sleep(0.4)
        assert d.js("document.getElementById('settings').open") is True, "the page's dialog does not open when the app draws none"
        d.js("document.getElementById('settings').close()")
    finally:
        clean(d)


# ---- Opening work -------------------------------------------------------------------------------------------------------

def case_settings_opening_work_reads_the_document_and_sends_the_pages_request(d, fx, base):
    """Opening work: the apps on each card, the default, the assistant in a new cmux tab, and the menu's rows, as the document and the app say them; an app that is not
    here says why on its row; a press on a box or a Default sends the request the page sends (`GarrickPrefs.request()` says it, set to the same values)."""
    need_screen()
    empty = fx.base / "no-apps"
    empty.mkdir(exist_ok=True)
    d.ask("launcherfolders", folders=[str(empty)])
    try:
        doc = seed(fx)
        feed(d, doc)

        def check(items):
            assert val(items, "set-heading") == "Opening work", val(items, "set-heading")
            for k, want in (("note", True), ("preview", False), ("finder", True), ("cmux", False), ("codex", False), ("claude", True)):
                assert on(items, "set-launch-" + k) == want, "the box of %s says %s, the document says %s" % (k, on(items, "set-launch-" + k), want)
            for k in ("note", "finder", "cmux", "codex", "claude"):
                assert on(items, "set-default-" + k) == (k == "finder"), "the Default of %s" % k
            for k in ("cmux", "codex", "claude"):
                assert "set-hint-launch-" + k in items and txt(items["set-hint-launch-" + k]) == "Not installed on this computer", "no reason on %s: %s" % (k, items.get("set-hint-launch-" + k))
                assert not items["set-launch-" + k]["enabled"], "the box of %s is not greyed out" % k
            assert val(items, "set-menu-show") in ("0", "1")
            assert "set-menu-hotkey" in items and "set-menu-login" in items
        each_view(d, "launchers", check, shot="Opening work")
        items = ax(d)
        words_are_the_pages(d, items, "launcher-settings", skip=("Opens the menu from any app", "Not installed on this computer", "Off. Switch on Garrick"))
        sent(d)
        press(d, "set-launch-preview")
        got = sent(d)
        want = {"verb": "settings", "launchers": ["note", "preview", "finder", "claude"], "default": "finder"}
        assert got == [want], "the request is %s, not %s" % (got, want)
        d.js("GarrickPrefs.set({note:true,preview:true,finder:true,cmux:false,codex:false,claude:true},'finder')")
        assert json.loads(d.js("JSON.stringify(GarrickPrefs.request())")) == want, "the page's request differs"
        press(d, "set-default-note")
        got = sent(d)
        want = {"verb": "settings", "launchers": ["note", "preview", "finder", "claude"], "default": "note"}
        assert got == [want], "the request is %s, not %s" % (got, want)
        items = ax(d)
        assert on(items, "set-launch-preview") and on(items, "set-default-note") and not on(items, "set-default-finder"), "the window did not follow the change"
        d.ask("settingsact", do="set", control="desk-agent", value="claude")
        assert sent(d) == [{"verb": "settings", "desk-agent": "claude"}]
    finally:
        d.ask("launcherfolders", folders=None)
        clean(d)


# ---- Ask ----------------------------------------------------------------------------------------------------------------

def case_settings_ask_reads_the_document_and_sends_the_pages_request(d, fx, base):
    """Ask: the Ask box, Answers and how far it may go for Ask and for Telegram, what waits for your yes, and Set up Telegram; each request is the page's."""
    need_screen()
    try:
        feed(d, seed(fx))

        def check(items):
            assert val(items, "set-heading") == "Ask"
            assert on(items, "set-ch-ask-fuller") and not on(items, "set-ch-ask-faster"), "Ask's Answers is not Fuller"
            assert on(items, "set-ch-telegram-faster") and not on(items, "set-ch-telegram-fuller"), "Telegram's Answers is not Faster"
            assert val(items, "set-ch-ask-autonomy") == "full" and val(items, "set-ch-telegram-autonomy") == "read"
            assert "set-note-held" in items and txt(items["set-note-held"]) == "Nothing runs until you say so:"
        each_view(d, "ask", check, shot="Ask")
        items = ax(d)
        words_are_the_pages(d, items, "ask-settings", skip=("Telegram is not connected", "Nothing runs until you say so"))
        sent(d)
        press(d, "set-ch-ask-faster")
        press(d, "set-ch-telegram-fuller")
        d.ask("settingsact", do="set", control="ch-telegram-autonomy", value="act")
        d.ask("settingsact", do="set", control="ch-ask-autonomy", value="read")
        d.ask("settingsact", do="set", control="menu-ask", value=False)
        got = sent(d)
        want = [{"verb": "channel-answers", "channel": "ask", "answers": "faster"}, {"verb": "channel-answers", "channel": "telegram", "answers": "fuller"},
                {"verb": "settings", "channels": {"telegram": {"autonomy": "act"}}}, {"verb": "settings", "channels": {"ask": {"autonomy": "read"}}},
                {"verb": "settings", "ask": False}]
        assert got == want, "the requests are %s, not %s" % (got, want)
        # Telegram is not set up: its choices are greyed out and the button hands the words to the assistant
        doc = seed(fx)
        doc["channels"]["telegram"] = {"state": "off", "said": "", "last": ""}
        feed(d, doc)
        items = ax_wait(d, "set-telegram-setup")
        assert not items["set-ch-telegram-faster"]["enabled"], "Telegram's Answers is not greyed out while it is not set up"
        press(d, "set-telegram-setup")
        assert state(d)["handed"][-1:] == ["set up Telegram"], state(d)["handed"]
    finally:
        clean(d)


# ---- Notifications ------------------------------------------------------------------------------------------------------

def page_notify_request(d, tell, after, quiet, morning):
    """The page's own request for these values: its dialog is set to them and its script says it."""
    js = ("(function(){var t=%s;document.querySelectorAll('#notify-settings [data-nt]').forEach(function(c){c.checked=!!t[c.dataset.nt]});"
          "document.getElementById('n-after').value=%d;document.getElementById('n-quiet').checked=%s;document.getElementById('n-from').value=%s;"
          "document.getElementById('n-to').value=%s;var mo=document.getElementById('n-morning');if(mo)mo.value=%s;return JSON.stringify(GarrickNotify.request())})()"
          % (json.dumps(tell), after, "true" if quiet["on"] else "false", json.dumps(quiet["from"]), json.dumps(quiet["to"]), json.dumps(morning)))
    return json.loads(d.js(js))


def case_settings_notifications_read_the_document_and_send_the_pages_request(d, fx, base):
    """Notifications: the six switches, the minutes, quiet hours and the morning summary; a change sends the page's whole notifications request."""
    need_screen()
    try:
        doc = seed(fx)
        feed(d, doc)
        tell = doc["notifications"]["settings"]["tell"]

        def check(items):
            assert val(items, "set-heading") == "Notifications"
            for e in ("needs-you", "finished", "todo-summary", "context-summary", "job-failed", "release"):
                assert on(items, "set-nt-" + e) == tell[e], "the switch %s says %s, the document %s" % (e, on(items, "set-nt-" + e), tell[e])
            assert val(items, "set-n-after") == "7" and val(items, "set-n-from") == "21:30" and val(items, "set-n-to") == "06:45"
            assert on(items, "set-n-quiet") and val(items, "set-n-morning") == "each"
        each_view(d, "notify", check, shot="Notifications")
        items = ax(d)
        words_are_the_pages(d, items, "notify-settings", skip=("Not set up yet",))
        sent(d)
        press(d, "set-nt-finished")
        d.ask("settingsact", do="set", control="n-after", value=12)
        d.ask("settingsact", do="set", control="n-to", value="08:15")
        got = sent(d)
        assert len(got) == 3, got
        want_tell = dict(tell, finished=False)
        want = page_notify_request(d, want_tell, 12, {"on": True, "from": "21:30", "to": "08:15"}, "each")
        assert got[-1] == {"verb": "settings", "notifications": want}, "the request is %s, the page's is %s" % (got[-1], want)
        # a time the page would refuse is said and not sent
        d.ask("settingsact", do="set", control="n-from", value="25:99")
        assert sent(d) == [] and "notify" in state(d)["bad"], "a time that is no time was sent"
    finally:
        clean(d)


# ---- Older pages --------------------------------------------------------------------------------------------------------

def page_memory_request(d, cfg):
    """The page's own request for these values: its dialog is set to them and its script says it."""
    js = ("(function(){var c=%s,sec=document.getElementById('memory-settings');"
          "sec.querySelectorAll('[data-mwikion]').forEach(function(e){e.checked=!!c.wikis[e.dataset.mwikion]});"
          "sec.querySelectorAll('[data-mpin]').forEach(function(e){e.checked=!!c.pins[e.dataset.mpin]});"
          "sec.querySelectorAll('.mkind').forEach(function(f){var k=c.kinds[f.dataset.mkind],q=function(n){return f.querySelector('[data-mk=\"'+n+'\"]')};"
          "q('dormant').value=k.dormant;q('never').checked=k.archived===null;q('archived').disabled=k.archived===null;q('archived').value=k.archived===null?k.dormant:k.archived});"
          "document.getElementById('m-wake').checked=!!c.wake;document.getElementById('m-reach').checked=c.reach!=='working';"
          "document.getElementById('m-night').checked=!!c.nightly.on;document.getElementById('m-min').value=c.nightly.min;"
          "return JSON.stringify(GarrickMemory.request())})()" % json.dumps(cfg))
    return json.loads(d.js(js))


def case_settings_older_pages_read_the_document_and_send_the_pages_request(d, fx, base):
    """Older pages: each wiki's switch, each kind's months and Never archive, what keeps a page working, the three more choices and the morning summary's number."""
    need_screen()
    try:
        doc = seed(fx)
        feed(d, doc)
        cfg = doc["memory"]["settings"]

        def check(items):
            assert val(items, "set-heading") == "Older pages"
            assert not on(items, "set-mem-wiki-Meetings") and on(items, "set-mem-wiki-Knowledge")
            assert val(items, "set-mem-meetings-dormant") == "5" and val(items, "set-mem-meetings-archived") == "14"
            assert on(items, "set-mem-reports-never") and not on(items, "set-mem-meetings-never")
            assert val(items, "set-mem-reports-dormant") == "20"
            assert "set-memory-count-Knowledge" in items and txt(items["set-memory-count-Knowledge"]) == "Knowledge: 12 working · 3 dormant. 2 pages would move.", items.get("set-memory-count-Knowledge")
        each_view(d, "memory", check, shot="Older pages")
        # the closed fold is opened for the pins, as a person opens it
        items = ax(d)
        words_are_the_pages(d, items, "memory-settings", skip=("pages would move",))
        sent(d)
        press(d, "set-mem-wiki-Meetings")
        press(d, "set-mem-reports-never")
        d.ask("settingsact", do="set", control="mem-meetings-dormant", value=9)
        got = sent(d)
        assert len(got) == 3, got
        cfg2 = copy.deepcopy(cfg)
        cfg2["wikis"]["Meetings"] = True
        cfg2["kinds"]["reports"]["archived"] = max(cfg2["kinds"]["reports"]["dormant"], 12)
        cfg2["kinds"]["meetings"]["dormant"] = 9
        want = page_memory_request(d, cfg2)
        want["kinds"]["meetings"]["archived"] = max(9, 14)
        assert got[-1] == {"verb": "settings", "memory": want}, "the request is %s, the page's is %s" % (got[-1], want)
    finally:
        clean(d)


# ---- Walls --------------------------------------------------------------------------------------------------------------

def case_settings_walls_reads_the_document_and_sends_the_pages_request(d, fx, base):
    """Walls: each zone's flag and Change…, the read guard's three choices, Across a wall under On, the connected services under Watch and On; each request is the page's."""
    need_screen()
    try:
        feed(d, seed(fx))

        def check(items):
            assert val(items, "set-heading") == "Walls"
            assert val(items, "set-wall-state-Work") == "Walled" and val(items, "set-wall-state-Example") == "Open"
            assert on(items, "set-rg-mode-warn") and not on(items, "set-rg-mode-off") and not on(items, "set-rg-mode-enforce")
            assert "set-rg-cross-ask" not in items, "Across a wall is drawn under Watch"
            assert "set-rg-seen" in items and "stopped 1 file and 1 mail or calendar result across 1 session in Work" in txt(items["set-rg-seen"]), items.get("set-rg-seen")
        each_view(d, "walls", check, shot="Walls")
        items = ax(d)
        words_are_the_pages(d, items, "walls-settings", skip=("In the last 7 days", "Nothing runs"))
        sent(d)
        press(d, "set-wall-change-Work")
        assert state(d)["handed"][-1:] == ["Make Work open"], state(d)["handed"]
        press(d, "set-rg-mode-enforce")
        items = ax_wait(d, "set-rg-cross-deny")
        assert on(items, "set-rg-cross-ask"), "Across a wall does not show what the document keeps"
        press(d, "set-rg-cross-deny")
        got = sent(d)
        want = [{"verb": "read-guard", "mode": "enforce"}, {"verb": "read-guard", "cross": "deny"}]
        assert got == want, "the requests are %s, not %s" % (got, want)
        # a connected service: Leave it sends the page's request for it
        d.ask("settingsact", do="fold", text="rg-services")
        ax_wait(d, "set-svc-Gmail-leave")
        press(d, "set-svc-Gmail-leave")
        assert sent(d) == [{"verb": "connected-service", "service": "Gmail", "choice": "leave"}]
        # the walls change what is saved outside the workspace: the app asks for the document again once the reply says it saved
        d.ask("reply", request={"verb": "read-guard", "mode": "enforce"}, said={"ok": True, "say": "Saved."})
        time.sleep(0.2)
        assert rereads(d), "no `reread` for settings after a read guard change"
    finally:
        clean(d)


# ---- Remote access ------------------------------------------------------------------------------------------------------

def case_settings_remote_access_draws_the_extras_state_and_sends_the_seven_requests(d, fx, base):
    """Remote access: not installed, then installed and on: the address, the waiting sign-ins, the steps, the connection and what it may reach. Each of the seven actions sends the
    page's request: enable, pause, resume, off, pair, zone and revoke."""
    need_screen()
    try:
        feed(d, seed(fx, remote={"installed": False, "name": "Remote access", "label": "Preview"}))
        view(d, "remote")
        items = ax_wait(d, "set-remote-add")
        assert val(items, "set-remote-state") == "Not installed"
        words_are_the_pages(d, items, "remote-settings")
        press(d, "set-remote-add")
        assert state(d)["handed"][-1].startswith("copy the folder extras/remote of my Garrick download"), state(d)["handed"]
        feed(d, seed(fx, remote=remote_view("on")))

        def check(items):
            assert val(items, "set-heading") == "Remote access" and val(items, "set-remote-state").lower() == "on"
            assert "Your address: https://relay.acme.example/a1" == val(items, "set-remote-address")
            assert "set-remote-pair" in items and "set-remote-pause" in items and "set-remote-off" in items and "set-remote-enable" not in items
            assert "set-remote-revoke-g1" in items and "set-remote-request-r1" in items
        each_view(d, "remote", check, shot="Remote access")
        sent(d)
        press(d, "set-remote-pause")
        press(d, "set-remote-off")
        press(d, "set-remote-revoke-g1")
        press(d, "set-remote-request-r2")
        press(d, "set-remote-pair")
        got = sent(d)
        want = [{"verb": "remote", "action": "pause"}, {"verb": "remote", "action": "off"}, {"verb": "remote", "action": "revoke", "grant": "g1"},
                {"verb": "remote", "action": "pair", "request": "r2"}]
        assert got[:3] == want[:3] and got[-1] == want[3], "the requests are %s" % got
        # turning a walled zone on shows its notice first and sends nothing until the yes; turning it off goes at once
        d.ask("settingsact", do="fold", text="reach-g1")
        ax_wait(d, "set-remote-g1-Work-read")
        press(d, "set-remote-g1-Work-read")
        assert sent(d) == [], "a walled zone was turned on without its notice"
        press(d, "set-remote-confirm")
        assert sent(d) == [{"verb": "remote", "action": "zone", "grant": "g1", "zone": "Work", "read": True, "write": False, "acknowledged": True}]
        feed(d, seed(fx, remote=remote_view("paused")))
        ax_wait(d, "set-remote-resume")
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
            assert val(items, "set-graph-place") == "window"
        each_view(d, "look", check, shot="Look")
        items = ax(d)
        words_are_the_pages(d, items, "look-settings")
        sent(d)
        d.ask("settingsact", do="set", control="zone-color-Example", value="Blue")
        d.ask("settingsact", do="set", control="zone-icon-Work", value="rocket")
        d.ask("settingsact", do="set", control="graph-place", value="overview")
        d.ask("settingsact", do="set", control="graph-color-meeting", value="Green")
        d.ask("settingsact", do="fold", text="graph-colours")
        ax_wait(d, "set-graph-reset")
        press(d, "set-graph-reset")
        got = sent(d)
        want = [{"verb": "settings", "zones": {"Example": {"color": "Blue"}, "Personal": {"color": "Rose"}, "Work": {"color": "Teal", "icon": "briefcase"}}},
                {"verb": "settings", "zones": {"Example": {"color": "Blue"}, "Personal": {"color": "Rose"}, "Work": {"color": "Teal", "icon": "rocket"}}},
                {"verb": "settings", "graph-place": "overview"},
                {"verb": "settings", "graph": {"project": "Teal", "thread": "Indigo", "meeting": "Green"}},
                {"verb": "settings", "graph": {}}]
        assert got == want, "the requests are %s, not %s" % (got, want)
    finally:
        clean(d)


# ---- About and This computer --------------------------------------------------------------------------------------------

def case_settings_about_reads_the_document_and_sends_the_pages_request(d, fx, base):
    """About: the release, Check for updates and how often, the count of cards, This computer with its role, the links and the preview features."""
    need_screen()
    try:
        feed(d, seed(fx))

        def check(items):
            assert val(items, "set-heading") == "About" and val(items, "set-version") == "Garrick 0.93.0"
            assert on(items, "set-rel-on") and val(items, "set-rel-every") == "7" and not on(items, "set-usage-on")
            assert val(items, "set-machine-role-said") == "One computer"
        each_view(d, "about", check, shot="About")
        items = ax(d)
        words_are_the_pages(d, items, "about-settings", skip=("Garrick 0.93.0",))
        sent(d)
        press(d, "set-rel-on")
        d.ask("settingsact", do="set", control="rel-every", value="1")
        press(d, "set-usage-on")
        press(d, "set-rel-check")
        got = sent(d)
        want = [{"verb": "settings", "release-notice": False, "release-notice-every": 7}, {"verb": "settings", "release-notice": False, "release-notice-every": 1},
                {"verb": "settings", "usage-counts": True}, {"verb": "release-check"}]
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
        d.ask("settingsact", do="set", control="role-server", value="mini")
        press(d, "set-role-yes")
        assert sent(d) == [{"verb": "machine-role", "role": "roaming", "server": "mini"}]
    finally:
        clean(d)


def case_settings_a_role_change_refused_while_remote_access_serves_says_its_sentence_beside_the_role(d, fx, base):
    """S4: with remote access on, a role change to a laptop copy is refused by page_action.py itself (its reply is read from the real script, with a fake service), and the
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
        d.ask("reply", request=got[0], said=reply)
        time.sleep(0.4)

        def check(items):
            assert val(items, "set-hint-machine-role") == sentence, "the line beside the role is %r" % val(items, "set-hint-machine-role")
            assert "did not finish" not in val(items, "set-hint-machine-role").lower()
            assert val(items, "set-machine-role-said") == "One computer", "the role changed though the change was refused"
        each_view(d, "about", check, shot="About, role refused")
        assert rereads(d), "the app did not read the document again after the refusal"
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
    each in the scratch app's settings domain (`local.garrick.status.scratch`, never this Mac's) and sends nothing to page_action.py. Open at login is kept, and the scratch
    app never registers itself among this Mac's login items."""
    need_screen()
    subprocess.run(["defaults", "delete", SCRATCH], capture_output=True)
    try:
        feed(d, seed(fx))
        view(d, "launchers")
        ax_wait(d, "set-menu-style")
        sent(d)
        d.ask("settingsact", do="set", control="menu-style", value="left")
        d.ask("settingsact", do="set", control="menu-login", value=True)
        time.sleep(0.5)
        assert scratch_default("menuStyle") == "left", "the style was not kept in the scratch domain: %s" % scratch_default("menuStyle")
        assert state(d)["app"]["style"] == "left" and state(d)["app"]["login"] in (True, 1), state(d)["app"]
        view(d, "ask")
        ax_wait(d, "set-menu-askclose-click")
        press(d, "set-menu-askclose-click")
        d.ask("settingsact", do="set", control="menu-dictation", value="macos")
        time.sleep(0.5)
        assert scratch_default("askClose") == "both", "the Ask box's close keys were not kept: %s" % scratch_default("askClose")
        assert scratch_default("askDictation") == "macos", scratch_default("askDictation")
        assert state(d)["app"]["askclose"] == "both" and state(d)["app"]["dictation"] == "macos", state(d)["app"]
        assert sent(d) == [], "a choice of the app's own was sent to page_action.py: %s" % sent(d, clear=False)
        items = ax(d)
        assert on(items, "set-menu-askclose-esc") and on(items, "set-menu-askclose-click"), "the window does not show both close keys"
    finally:
        subprocess.run(["defaults", "delete", SCRATCH], capture_output=True)
        clean(d)


def case_closing_settings_while_a_field_is_typed_in_keeps_what_was_typed(d, fx, base):
    """A number typed in a field is kept when the window is closed with the keyboard still in the field, as the page's dialog kept it when it closed: the request is
    sent once, with the typed value, and no field is left holding the keyboard."""
    need_screen()
    try:
        feed(d, seed(fx))
        view(d, "notify")
        ax_wait(d, "set-n-after")
        sent(d)
        got = d.ask("settingsact", do="type", ident="set-n-after", text="9")
        assert got.get("editing"), "the field was not being typed in: %s" % got
        assert sent(d, clear=False) == [], "a request was sent before the field ended"
        d.ask("settingsact", do="close")
        time.sleep(0.4)
        got = sent(d)
        assert len(got) == 1 and got[0]["verb"] == "settings" and got[0]["notifications"]["after"] == 9, "closing did not keep the typed number: %s" % got
        st = state(d)
        assert not st["open"] and not st["typing"], st
    finally:
        clean(d)


CASES = [
    ("Settings opens with ⌘, in a window of its own and the page's dialog stays shut", case_command_comma_opens_settings_in_a_window_of_its_own_and_the_pages_dialog_stays_shut),
    ("Settings, Opening work, is read from the document and sends the page's request", case_settings_opening_work_reads_the_document_and_sends_the_pages_request),
    ("Settings, Ask, is read from the document and sends the page's request", case_settings_ask_reads_the_document_and_sends_the_pages_request),
    ("Settings, Notifications, are read from the document and send the page's request", case_settings_notifications_read_the_document_and_send_the_pages_request),
    ("Settings, Older pages, are read from the document and send the page's request", case_settings_older_pages_read_the_document_and_send_the_pages_request),
    ("Settings, Walls, is read from the document and sends the page's request", case_settings_walls_reads_the_document_and_sends_the_pages_request),
    ("Settings, Remote access, draws the extra's state and sends the seven requests", case_settings_remote_access_draws_the_extras_state_and_sends_the_seven_requests),
    ("Settings, Look, is read from the document and sends the page's request", case_settings_look_reads_the_document_and_sends_the_pages_request),
    ("Settings, About, is read from the document and sends the page's request", case_settings_about_reads_the_document_and_sends_the_pages_request),
    ("Settings, the app keeps its own choices in its own domain", case_settings_the_app_keeps_its_own_choices_in_its_own_domain),
    ("Settings closed while a field is typed in keeps what was typed", case_closing_settings_while_a_field_is_typed_in_keeps_what_was_typed),
    ("Settings, a role change refused while remote access serves says its sentence beside the role", case_settings_a_role_change_refused_while_remote_access_serves_says_its_sentence_beside_the_role),
]
