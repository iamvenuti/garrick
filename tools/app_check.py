#!/usr/bin/env python3
"""The app cases: the Mac app's window, in real WebKit, on a fixture workspace.

    python3 tools/app_check.py                  # build a scratch app, run every case
    python3 tools/app_check.py --only edit      # one case, by a word of its name
    python3 tools/app_check.py --list           # the cases
    python3 tools/app_check.py --shots DIR      # the window with "A newer page is waiting", light and dark, at 390 and 1280 wide
    python3 tools/app_check.py --width-shots DIR  # the Todo tab at the window's least width and at 1280, light and dark

What it does, and does not do. It installs a fixture workspace from this repository into a temporary folder, with a
home folder of its own, and builds a scratch app (make-app.sh --scratch) beside it. The scratch app has an identity
of its own, so it never answers for the app that is installed, and it starts with --drive, which shows no Dock icon,
opens no port and needs no permission: the case writes one JSON command per line to the app's stdin and reads one
answer per line from its stdout. Nothing here starts the installed app or a browser, and nothing reads this Mac's own
workspace. The window it opens is shown without taking the keys from the app in front.

The cases are in CASES. Each starts an app of its own on the fixture, and each is read from the page as the user
would see it: what is in the field, what is on the screen, how often the page loaded, and what reached the bridge.
It exits 0 where every case it ran passed, 1 where one failed, and 2 where it could not run (no Mac, no compiler).
"""
import argparse
import hashlib
import json
import os
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from pathlib import Path
from queue import Empty, Queue

ROOT = Path(__file__).resolve().parent.parent
GENERATION_META = '<meta name="garrick-generation" content="%s">'
GENERATION_RE = re.compile(r'<meta name="garrick-generation" content="(\d+)">')
WAITING = "A newer page is waiting"
WIDTH_LEAST = 840                         # the least width of the window, in points: StatusApp.swift's windowWidthLeast
HINT = "A newer page is waiting. Choose Reload to see it."      # the window's subtitle while a reload is held (Garrick.swift)
SETTLE = 2.5                              # the app waits half a second before it loads a page it was told of
BATCH = 2.5                               # the page waits two seconds after a tick before it sends it


class Cannot(Exception):
    """The case could not run: that is neither a pass nor a failure of the app."""


def refuse_unless_scratch(app: Path) -> None:
    """A case starts only an app with a scratch identity: its bundle identifier ends in .scratch."""
    try:
        with open(app / "Contents" / "Info.plist", "rb") as f:
            ident = plistlib.load(f).get("CFBundleIdentifier", "")
    except (OSError, ValueError):
        raise Cannot("%s is not an app bundle." % app)
    if not str(ident).endswith(".scratch"):
        raise Cannot("%s is not a scratch build, so no case starts it (make-app.sh --scratch makes one)." % app)


def run(cmd, env, cwd=None, timeout=900):
    r = subprocess.run(cmd, env=env, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0:
        raise Cannot("%s failed:\n%s%s" % (" ".join(map(str, cmd[:3])), r.stdout[-800:], r.stderr[-1500:]))
    return r.stdout


class Fixture:
    """A workspace installed from this repository into a folder of its own, a home folder of its own, and its page."""

    def __init__(self, base: Path):
        self.base = base
        self.home = base / "home"
        self.ws = base / "ws"
        self.home.mkdir(parents=True)
        self.env = dict(os.environ, HOME=str(self.home), GARRICK_JOBS_DIR=str(self.home / "jobs"),
                        GIT_CONFIG_GLOBAL=str(self.home / ".gitconfig"))
        for k in ("GARRICK_WORKSPACE", "GIT_CONFIG_COUNT", "GIT_CONFIG_KEY_0", "GIT_CONFIG_VALUE_0"):
            self.env.pop(k, None)
        (self.home / ".gitconfig").write_text("[user]\n\tname = Fixture\n\temail = fixture@acme.example\n", encoding="utf-8")

    def install(self):
        run([sys.executable, str(ROOT / "install.py"), "--config", str(ROOT / "examples" / "acme.json"), "--example",
             "--target", str(self.ws)], self.env)
        self.build_page()

    def install_seed(self, name="overview"):
        """A workspace of a seed of this repository's own (tools/app_seed_overview.py) in place of the example, with its page built."""
        if name != "overview":
            raise Cannot("no seed named %s" % name)
        import app_seed_overview
        app_seed_overview.make(self.ws, self.env)

    @property
    def page(self) -> Path:
        return self.ws / "System" / "generated" / "status.html"

    def build_page(self) -> str:
        run([sys.executable, str(self.ws / "System" / "status" / "status.py"), "--workspace", str(self.ws)], self.env)
        return self.page.read_text(encoding="utf-8")

    def build_app(self, dest: Path) -> Path:
        env = dict(self.env, GARRICK_SWIFT_OPT="-Onone")
        # The copy the installer put in the fixture, so the app runs the fixture's own status.py and page_action.py,
        # which a case may stand a script in for, and never a file of this repository's.
        run(["bash", str(self.ws / "System" / "status" / "app" / "make-app.sh"), "--scratch", "--dest", str(dest),
             "--workspace", str(self.ws)], env)
        return dest / "Garrick.app"

    def put(self, text: str) -> None:
        """Put a page in place whole, as a build does: a temporary file beside it, renamed over it."""
        tmp = self.page.with_name("status.html.case%d" % time.monotonic_ns())
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, self.page)


def variant(text: str, mark: str, generation=None) -> str:
    """The page as a build would have made it, told apart by a mark on the body, and with a generation where given."""
    out = text.replace("<body ", '<body data-check="%s" ' % mark, 1)
    if generation is not None:
        meta = GENERATION_META % generation
        if GENERATION_RE.search(out):
            out = GENERATION_RE.sub(meta, out, 1)
        else:
            out = out.replace('<title>', meta + "<title>", 1)
    return out


class Drive:
    """One scratch app, started with --drive, and the lines it answers."""

    def __init__(self, app: Path, fx: Fixture, log: Path, live=False, page=True, extra=()):
        refuse_unless_scratch(app)
        self.app = app
        self.fx = fx
        self.n = 0
        self.lines: "Queue[dict]" = Queue()
        self.events = []
        self.log = open(log, "w")
        self.proc = subprocess.Popen([str(app / "Contents" / "MacOS" / "Garrick"), "--drive", str(fx.base)] + (["--worklive"] if live else []) + list(extra), env=fx.env,
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.log, text=True, cwd=str(fx.ws))
        threading.Thread(target=self._read, daemon=True).start()
        if not self._wait(lambda m: m.get("ready"), 60):
            raise Cannot("the scratch app did not start (see %s)" % log)
        # A case with no page (0.95.0) waits for no load, and neither does an app of 0.97.0 or later, whose window holds no web view (P7b):
        # its `js` says so. Only an older app (--app-from, --fail-first-on) is waited for, as it loads the page into its window.
        if page and not str(self.ask("js", code="1").get("error") or "").startswith("no page"):
            self.wait(lambda: self.js("document.readyState") == "complete" and self.loads() >= 1, 60, "the page to load")

    def _read(self):
        for line in self.proc.stdout:
            if line.startswith("@drive "):
                try:
                    self.lines.put(json.loads(line[7:]))
                except ValueError:
                    pass

    def _wait(self, want, seconds):
        end = time.time() + seconds
        while time.time() < end:
            try:
                m = self.lines.get(timeout=0.2)
            except Empty:
                continue
            if want(m):
                return m
            self.events.append(dict(m, at=time.time()))
        return None

    def event(self, want, seconds, after=0):
        """The first line the app said on its own (a reply to an action, a finished build) that `want` accepts."""
        end = time.time() + seconds
        seen = 0
        while time.time() < end:
            for m in self.events[seen:]:
                if want(m) and m["at"] >= after:
                    return m
            seen = len(self.events)
            self._wait(lambda m: False, 0.3)
        return None

    def ask(self, op, **kw):
        self.n += 1
        n = self.n
        try:
            self.proc.stdin.write(json.dumps(dict(kw, op=op, id=n)) + "\n")
            self.proc.stdin.flush()
        except (BrokenPipeError, OSError):
            raise AssertionError("the app quit while the case ran (%s)" % self.log.name)
        m = self._wait(lambda m: m.get("id") == n, float(os.environ.get("APP_CHECK_ASK_SECONDS", "30")))      # a loaded Mac may need longer
        if m is None:
            raise Cannot("the app did not answer %s" % op)
        return m

    def js(self, code):
        m = self.ask("js", code=code)
        if m.get("error"):
            raise Cannot("the page's script failed: %s" % m["error"])
        return m.get("result")

    def state(self):
        return self.ask("state")

    def loads(self):
        return self.state()["loads"]

    def bridge(self, clear=False):
        return self.ask("bridge", clear=clear)["messages"]

    def wait(self, test, seconds, what):
        end = time.time() + seconds
        while time.time() < end:
            if test():
                return
            time.sleep(0.2)
        raise AssertionError("gave up waiting for %s" % what)

    def close(self):
        try:
            self.proc.stdin.close()
            self.proc.wait(timeout=10)
        except Exception:
            self.proc.kill()
        self.log.close()


# What the page reads and does, as the user's hands would.
TYPE = ("(function(){document.querySelector('[data-tab=\"overview\"]').click();var f=document.getElementById('tfind');f.focus();f.value='';"
        "document.execCommand('insertText',false,'harbour deal');return f.value+'|'+f.selectionStart+'|'+(document.activeElement===f)})()")
FIELD = "(function(){var f=document.getElementById('tfind');return f.value+'|'+f.selectionStart+'|'+(document.activeElement===f)})()"
CLEAR = "(function(){var f=document.getElementById('tfind');f.value='';f.dispatchEvent(new Event('input',{bubbles:true}));f.blur()})()"
# A text area, which holds a draft whether or not it has the keys (a search box does only while it has them).
ADD_DRAFT = ("(function(){var t=document.createElement('textarea');t.id='case-draft';document.body.appendChild(t);t.focus();"
             "document.execCommand('insertText',false,'harbour deal');return 0})()")
DRAFT = "(function(){var f=document.getElementById('case-draft');return f.value+'|'+f.selectionStart})()"
CLEAR_DRAFT = "(function(){var f=document.getElementById('case-draft');f.value='';f.dispatchEvent(new Event('input',{bubbles:true}));f.blur()})()"
MARK = "document.body.getAttribute('data-check')||''"
# The cases never bring the scratch app forward (what a person is working in keeps the keyboard), so the web view is never
# the window that has the keys, and document.hasFocus() answers false. A field's hold depends on that answer (the page's BUSY_JS),
# so a case that needs "the keys" gives the page the answer a web view with the keys would give, and one that needs them gone, the other.
HAS_KEYS = "document.hasFocus=function(){return true};0"
NO_KEYS = "document.hasFocus=function(){return false};0"


def generation_of(base: str) -> int:
    """The generation the fixture's own page carries; one a long way back where it carries none."""
    m = GENERATION_RE.search(base)
    return int(m.group(1)) if m else 10 ** 18


def settle_page(d: Drive, fx: Fixture, base: str, mark: str, generation=None):
    """Publish the page as a build that started after the one on show: a number past it, unless the case names one."""
    fx.later = getattr(fx, "later", 0) + 1
    fx.put(variant(base, mark, generation if generation is not None else generation_of(base) + 1000 * fx.later))


def case_edit_survives_a_build(d, fx, base):
    """Text typed in a field stays, with its caret, when a build lands; it loads once the field is empty."""
    d.js(ADD_DRAFT)
    typed = d.js(DRAFT)
    assert typed == "harbour deal|12", "the field did not take the text: %r" % typed
    before = d.loads()
    settle_page(d, fx, base, "b")
    time.sleep(SETTLE)
    assert d.js(DRAFT) == typed, "the text or the caret moved: %r" % d.js(DRAFT)
    assert d.loads() == before and d.js(MARK) == "", "the page loaded under the text"
    d.js(CLEAR_DRAFT)
    d.wait(lambda: d.js(MARK) == "b", 8, "the newer page, once the field was empty")
    assert d.loads() == before + 1, "more than one load"


def case_edit_survives_a_loss_of_focus(d, fx, base):
    """The hold stays when the app is left, and when it is brought back."""
    d.js(ADD_DRAFT)
    typed = d.js(DRAFT)
    assert typed.startswith("harbour deal|"), "the textarea did not take the text: %r" % typed
    before = d.loads()
    d.ask("leave")
    settle_page(d, fx, base, "b")
    time.sleep(SETTLE)
    assert d.loads() == before and d.js(MARK) == "", "the page loaded while the app was left"
    d.ask("back")
    time.sleep(1)
    assert d.js(DRAFT) == typed and d.loads() == before, "the text did not survive the return: %r then %r" % (typed, d.js(DRAFT))


def case_one_click_one_request(d, fx, base):
    """One click on a line's box sends one request over the bridge, however long the page waits."""
    d.bridge(clear=True)
    d.js("document.querySelector('.trow .tick').click();0")
    time.sleep(BATCH + 1.5)
    # The page also reads the record of what is running ("operations"), which changes nothing: only a request that acts counts.
    acts = [m for m in d.bridge() if "act" in m and m["act"].get("verb") != "operations"]
    assert len(acts) == 1, "%d requests at the bridge, not one: %r" % (len(acts), acts)
    assert acts[0]["act"].get("verb") in ("todo-done", "todo-undo"), acts[0]


def case_an_older_build_that_finishes_last_loses(d, fx, base):
    """Two builds, the second started later and published first: the window keeps the newer page."""
    g1, g2 = generation_of(base) + 5, generation_of(base) + 10
    settle_page(d, fx, base, "g2", g2)
    d.wait(lambda: d.js(MARK) == "g2", 10, "the newer page")
    shown = d.loads()
    settle_page(d, fx, base, "g1", g1)
    time.sleep(SETTLE)
    assert d.js(MARK) == "g2" and d.loads() == shown, "the older page replaced the newer: %r" % d.js(MARK)


def stand_in_for_the_action_script(fx: Fixture, reply: dict):
    """Put a script in page_action.py's place that answers every request with `reply`, and say how to put it back.
    The scratch app is not the installed one, so page_action.py takes its requests for a session's (page_route) and
    asks for the page as a session's do: what a request from the installed app gets is a reply with no `built`, or,
    from a script of before this release, one with it. The app's half of that is what these cases are about."""
    script = fx.ws / "System" / "status" / "page_action.py"
    original = script.read_text(encoding="utf-8")
    script.write_text("import json, sys\nsys.stdin.read()\nprint(json.dumps(%r))\n" % reply, encoding="utf-8")
    return lambda: script.write_text(original, encoding="utf-8")


REQUEST = {"verb": "todo-done", "zone": "Example", "file": "Todo.md", "keys": ["0000000000000000"], "op": "00000000000000aa"}


def case_a_saved_action_builds_at_once(d, fx, base):
    """The reply of an action of the app's own that saved says nothing of a build: the app builds at once, with the
    check's kept result, and the page it makes is in place before the old ten seconds' wait would have ended."""
    restore = stand_in_for_the_action_script(fx, {"ok": True, "outcome": "saved", "say": "Saved."})
    check = fx.ws / "System" / "generated" / "status.check.json"
    try:
        kept = check.stat().st_mtime_ns
        before = d.loads()
        start = time.time()
        d.ask("act", request=REQUEST)
        acted = d.event(lambda m: "acted" in m, 30, after=start)
        assert acted and acted["ok"] and acted["built"] is False, "the reply: %r" % acted
        d.wait(lambda: d.loads() > before, 60, "the page the app built")
        page = time.time() - start
        print("      reply to the new page %.1f s" % page)
        assert d.event(lambda m: "rebuilt" in m and m["rebuilt"] == 0, 1), "the app did not build the page itself"
        assert page < 10, "the page took %.1f s: the build waited" % page
        assert check.stat().st_mtime_ns == kept, "the check ran again: the kept result was not used"
    finally:
        restore()


def case_a_reply_that_is_not_saved_builds_with_the_check(d, fx, base):
    """A refusal is followed by a build that runs the check, as it always was."""
    restore = stand_in_for_the_action_script(fx, {"ok": False, "say": "No."})
    check = fx.ws / "System" / "generated" / "status.check.json"
    try:
        ran = check.stat().st_mtime_ns
        before = d.loads()
        d.ask("act", request=REQUEST)
        d.wait(lambda: d.loads() > before, 90, "the page the app built")
        assert check.stat().st_mtime_ns != ran, "the check did not run"
    finally:
        restore()


def case_an_older_action_script_still_asks_for_the_page(d, fx, base):
    """A page_action.py from before this release asks for the page itself and says so: the app builds no second one."""
    restore = stand_in_for_the_action_script(fx, {"ok": True, "outcome": "saved", "say": "Saved.", "built": True})
    try:
        start = time.time()
        d.ask("act", request=REQUEST)
        acted = d.event(lambda m: "acted" in m, 30, after=start)
        assert acted and acted["ok"] and acted["built"] is True, "the reply: %r" % acted
        time.sleep(6)
        assert not d.event(lambda m: "rebuilt" in m, 0.5, after=start), "the app built a page as well"
    finally:
        restore()


def case_a_saved_setting_does_not_hold_the_page(d, fx, base):
    """A number field changed and left (a setting, saved on change) is nothing to lose: the page loads."""
    d.js("(function(){var f=document.getElementById('n-after');f.focus();f.value='7';"
         "f.dispatchEvent(new Event('input',{bubbles:true}));f.dispatchEvent(new Event('change',{bubbles:true}));f.blur();0})()")
    d.wait(lambda: d.state()["busy"] is False, 5, "the page to say it is idle")
    before = d.loads()
    settle_page(d, fx, base, "b")
    d.wait(lambda: d.js(MARK) == "b", 8, "the newer page")
    assert d.loads() == before + 1


def case_a_search_typed_and_cleared_or_left_does_not_hold_the_page(d, fx, base):
    """A search box has the page's hold only while it has the keys and text in it: cleared, or left, it lets go.
    The box is the Threads card's, which the app hides while it draws its own list: the case shows the page's card first, by the
    app's own switch, as a person does."""
    wait_helper(d)
    d.wait(lambda: d.ask("worklist").get("threads"), 90, "the app to draw the Threads list")
    # While the app draws the Overview the page's web view is not on the window, so its search box cannot take keys from a person: nothing is held,
    # and a newer page loads as it does when nothing is typed.
    assert d.ask("overview")["webShown"] is False, "the page's web view is on the window under the app's Overview"
    settle_page(d, fx, base, "a")
    d.wait(lambda: d.js(MARK) == "a", 10, "a newer page, with nothing typed")
    # The page's own search box is in its document and not drawn (the Overview is the app's): the case shows it, as the page does in a browser, to test
    # the page's own hold, which is still the page's.
    d.js("document.getElementById('tab-overview').style.setProperty('display','block','important');document.getElementById('threads').style.setProperty('display','block','important');0")
    d.ask("focus")                                   # the web view first responder inside the scratch app; the app stays where it is
    d.js(HAS_KEYS)
    typed = d.js(TYPE)
    assert typed == "harbour deal|12|true", "the search box did not take the text: %r" % typed
    before = d.loads()
    settle_page(d, fx, base, "b")
    time.sleep(SETTLE)
    assert d.loads() == before, "the page loaded under the text"
    assert d.js(FIELD) == typed, "the text or the caret of the page's own field moved: %r" % d.js(FIELD)
    d.js(CLEAR)
    d.wait(lambda: d.js(MARK) == "b", 8, "the newer page, once the box was empty")
    d.ask("focus")
    d.js(HAS_KEYS)                                   # the new page is a new document: it is told again
    d.js(TYPE)                                       # typed again on the new page, and now left without clearing
    d.js("document.getElementById('tfind').blur();0")
    d.wait(lambda: d.state()["busy"] is False, 5, "the page to say it is idle")
    settle_page(d, fx, base, "c")
    d.wait(lambda: d.js(MARK) == "c", 8, "the newest page, once the box was left")
    # And with the keys gone to another app, text in the search box is nothing to lose either.
    d.ask("focus")
    d.js(HAS_KEYS)
    d.js(TYPE)
    d.js(NO_KEYS)
    d.js("document.dispatchEvent(new Event('focusout',{bubbles:true}));0")
    d.wait(lambda: d.state()["busy"] is False, 5, "the page to say it is idle, with the keys gone")
    settle_page(d, fx, base, "d")
    d.wait(lambda: d.js(MARK) == "d", 8, "the newest page, with the keys gone")
    d.js("['tab-overview','threads'].forEach(function(i){document.getElementById(i).style.removeProperty('display')});0")


def case_a_refusal_only_says_how_to_see_the_newer_page(d, fx, base):
    """With a newer page held by a dialog, a refused action loads nothing: the subtitle says to choose Reload. A read's
    reply says nothing. The dialog's end lets the page in."""
    restore = stand_in_for_the_action_script(fx, {"ok": False, "say": "No."})
    try:
        d.js("document.getElementById('tadd').showModal();0")
        d.wait(lambda: d.state()["busy"] is True, 5, "the page to say it is busy")
        settle_page(d, fx, base, "b")
        time.sleep(SETTLE)
        assert d.js(MARK) == "" and WAITING in d.state()["subtitle"]
        before = d.loads()
        d.ask("act", request={"verb": "memory-preview"})              # a read: no word of it
        d.event(lambda m: "acted" in m, 20)
        time.sleep(0.5)
        assert d.state()["subtitle"] == WAITING, d.state()["subtitle"]
        d.ask("act", request=REQUEST)
        d.event(lambda m: "acted" in m and m.get("acted") == "todo-done", 20)
        d.wait(lambda: d.state()["subtitle"] in (HINT, "Rebuilding\u2026"), 5, "the hint")
        time.sleep(1)
        assert d.loads() == before and d.js(MARK) == "", "the refusal loaded the page"
        d.js("document.getElementById('tadd').close();0")
        d.wait(lambda: d.loads() > before, 10, "the page, once the dialog closed")
    finally:
        restore()


def case_a_refusal_under_typed_text_says_how_to_see_the_newer_page(d, fx, base):
    """Text the user typed stays; the subtitle says to choose Reload."""
    restore = stand_in_for_the_action_script(fx, {"ok": False, "say": "No."})
    try:
        d.js(ADD_DRAFT)
        typed = d.js(DRAFT)
        before = d.loads()
        settle_page(d, fx, base, "b")
        time.sleep(SETTLE)
        d.ask("act", request=REQUEST)
        d.event(lambda m: "acted" in m, 20)
        time.sleep(0.5)
        assert d.state()["subtitle"] in (HINT, "Rebuilding\u2026"), d.state()["subtitle"]
        assert d.js(DRAFT) == typed and d.loads() == before, "the text was lost"
        d.wait(lambda: d.state()["subtitle"] == HINT, 60, "the hint, once the build ended")
    finally:
        restore()


def case_a_dialog_holds_the_page(d, fx, base):
    """An open dialog stays open while a build lands, and the page loads once it is closed."""
    d.js("document.getElementById('tadd').showModal();0")
    before = d.loads()
    settle_page(d, fx, base, "b")
    time.sleep(SETTLE)
    assert d.js("document.getElementById('tadd').open") is True and d.loads() == before, "the dialog was lost"
    d.js("document.getElementById('tadd').close();0")
    d.wait(lambda: d.js(MARK) == "b", 8, "the newer page, once the dialog closed")


def case_a_drag_holds_the_page(d, fx, base):
    """A drag under way holds the page, and its end lets the newer one in."""
    d.js("document.querySelector('.grip').dispatchEvent(new Event('dragstart',{bubbles:true}));0")
    before = d.loads()
    settle_page(d, fx, base, "b")
    time.sleep(SETTLE)
    assert d.loads() == before and d.js(MARK) == "", "the page loaded during the drag"
    d.js("document.querySelector('.grip').dispatchEvent(new Event('dragend',{bubbles:true}));0")
    d.wait(lambda: d.js(MARK) == "b", 8, "the newer page, once the drag ended")


def case_ticks_waiting_survive_a_build(d, fx, base):
    """A tick not yet sent is the app's, not the page's: a newer page loads at once, draws the line as clicked, and the tick
    is sent once, as it was clicked (0.89.0: the queue is held where what is in flight is held)."""
    row = "document.querySelector('.trow')"
    was = d.js("%s.classList.contains('done')" % row)
    d.bridge(clear=True)
    d.js("document.querySelector('.trow .tick').click();0")
    clicked = d.js("%s.classList.contains('done')" % row)
    assert clicked != was, "the click did not change the line"
    before = d.loads()
    settle_page(d, fx, base, "b")
    d.wait(lambda: d.js(MARK) == "b", 30, "the newer page: nothing the page holds is the tick's, so nothing holds it")
    assert d.loads() == before + 1, "%d loads" % (d.loads() - before)
    d.wait(lambda: d.js("%s.classList.contains('done')" % row) == clicked, 10, "the line drawn as clicked on the new page")
    time.sleep(BATCH + 1.5)
    acts = [m for m in d.bridge() if "act" in m and m["act"].get("verb") != "operations"]
    assert len(acts) == 1 and acts[0]["act"]["verb"] in ("todo-done", "todo-undo"), "the tick went %d times: %r" % (len(acts), acts)


def case_three_builds_make_one_load(d, fx, base):
    """Three builds during one hold end in one load, of the newest."""
    d.js(ADD_DRAFT)
    before = d.loads()
    for i, mark in enumerate(("b1", "b2", "b3")):
        settle_page(d, fx, base, mark, generation_of(base) + 100 + i)
        time.sleep(0.8)
    time.sleep(SETTLE)
    assert d.loads() == before, "the page loaded during the hold"
    d.wait(lambda: WAITING in d.state()["subtitle"], 5, "the window to say a page is waiting")
    d.js(CLEAR_DRAFT)
    d.wait(lambda: d.js(MARK) == "b3", 8, "the newest page")
    time.sleep(SETTLE)
    assert d.loads() == before + 1, "%d loads for one hold" % (d.loads() - before)
    assert d.state()["subtitle"] == "", "the subtitle stayed after the load"


def case_nothing_to_lose_loads_as_before(d, fx, base):
    """With nothing to lose, a new page loads at once."""
    before = d.loads()
    settle_page(d, fx, base, "b")
    d.wait(lambda: d.js(MARK) == "b", 8, "the page, which has nothing to lose")
    time.sleep(1)
    assert d.loads() == before + 1, "%d loads for one page" % (d.loads() - before)


def case_a_clock_set_back_does_not_pass_over_new_pages(d, fx, base):
    """The window keeps the generation of the page on show. One more than a day past the clock (the clock was set back since)
    is not one a build here made: the next page loads. One within the day still holds an older page back (V2)."""
    now_ns = time.time_ns()
    d.ask("shown", generation=str(now_ns + 3 * 86400 * 10 ** 9))
    before = d.loads()
    settle_page(d, fx, base, "b", now_ns)
    d.wait(lambda: d.js(MARK) == "b", 8, "the next build's page, with the clock three days behind the window's generation")
    assert d.loads() == before + 1, "%d loads for one page" % (d.loads() - before)
    d.ask("shown", generation=str(now_ns + 3600 * 10 ** 9))
    settle_page(d, fx, base, "c", now_ns - 10 ** 9)
    time.sleep(SETTLE)
    assert d.js(MARK) == "b" and d.loads() == before + 1, "an older page replaced a newer one within the day: %r" % d.js(MARK)


# The Todo tab's rows, as the page lays them out at the window's width: whether the page scrolls sideways, and for each row on show whether
# its text, its tick or its date is cut off by the window's edge. The page's narrow layout (820 px and under, the date under the text)
# is a layout that works: wrapped text is not a cut. A group is opened to be read.
TODO_OPEN = ("(function(){document.querySelector('button[data-tab=\"todo\"]').click();"
             "var z=[].filter.call(document.querySelectorAll('#todolist .tz'),function(p){return p.querySelector('.trow')})[0];if(z&&window.TodoZone)TodoZone(z.dataset.zone);"
             "[].forEach.call(document.querySelectorAll('#todolist details'),function(g){g.open=true});return 0})()")
TODO_ROWS = ("(function(){var W=window.innerWidth;return JSON.stringify({scroll:document.documentElement.scrollWidth>W,rows:[].filter.call("
             "document.querySelectorAll('#todolist .trow'),function(r){return r.offsetParent!==null}).map(function(r){"
             "return [].some.call(r.querySelectorAll('.tick,.ttext,.tdate'),function(e){var b=e.getBoundingClientRect();"
             "return b.width>0&&(b.left<-0.5||b.right>W+0.5)})?1:0})})})()")


# Long Todo lines (about 90 characters), put in the visible zone's first group as copies of its first row: the fixture's own lines are
# short. They make the page's rows long, so that a cut would show. The text carries no markup; the copies are the page's own markup.
LONG_LINES = ("Send the revised price book to the Birch and Co finance team and confirm the review date with Theo",
              "Write up the Harbour renewal options for the steering group, with the three prices side by side",
              "Ask Dana to check the Maple contract terms against the last version before the call on Friday")


def add_long_rows(d):
    d.js(TODO_OPEN)
    d.js("(function(L){var r=[].filter.call(document.querySelectorAll('#todolist .trow'),function(x){return x.offsetParent!==null})[0];"
         "if(!r)return 0;L.forEach(function(t){var c=r.cloneNode(true);c.querySelector('.ttext').textContent=t;r.parentNode.insertBefore(c,r)});return L.length})(%s)"
         % json.dumps(list(LONG_LINES)))


# The page's head, as the window's width lays it out (Marco's answer 1, 0.88.0: measure with the head): the mark and name, the tab row,
# the buttons at its end with the theme control, and the Todo tab's zone strip and filters. Nothing may be cut by the window's edge or by
# the box that holds it, nothing may lie outside the header's own height (where a wrapped row lay over the first heading; a tab's underline may sit two points over the header's border, as
# the page draws it), and no two of
# the header's groups may overlap, the theme control among them.
HEAD_FIT = ("(function(){var W=window.innerWidth,h=document.querySelector('header.bar'),bad=[];if(!h)return JSON.stringify(['no header']);"
            "var R=function(e){return e.getBoundingClientRect()},vis=function(e){return e.offsetParent!==null&&R(e).width>0},hb=R(h);"
            "var inside=function(e,name,box){var b=R(e);if(b.left<-0.5||b.right>W+0.5)bad.push(name+' is cut by the window');"
            "if(box){var c=R(box);if(b.right>c.right+0.5||b.left<c.left-0.5)bad.push(name+' is cut by its box')}};"
            "var tabs=h.querySelector('.tabs');[].filter.call(h.querySelectorAll('.brand,.tabs button,.bacts,.bacts button,.seg button'),vis).forEach(function(e,i){"
            "var n=(e.dataset&&e.dataset.tab)||e.className||e.tagName;inside(e,n,e.closest('.tabs')?tabs:null);var b=R(e);"
            "if(b.bottom>hb.bottom+2.5||b.top<hb.top-2.5)bad.push(n+' lies outside the header')});"
            "var g=['.brand','.tabs','.bacts'].map(function(q){return h.querySelector(q)}).filter(function(e){return e&&vis(e)});"
            "for(var i=0;i<g.length;i++)for(var j=i+1;j<g.length;j++){var a=R(g[i]),b=R(g[j]);"
            "if(a.left<b.right-0.5&&b.left<a.right-0.5&&a.top<b.bottom-0.5&&b.top<a.bottom-0.5)bad.push(g[i].className+' overlaps '+g[j].className)}"
            "[].filter.call(document.querySelectorAll('.tbar,.tbar .seg'),vis).forEach(function(e){inside(e,'the zone strip')});"
            "if(document.documentElement.scrollWidth>W)bad.push('the page scrolls sideways');return JSON.stringify(bad)})()")


def head_all(d):
    """The head's trouble on every tab, Overview first, then Status and Todo (the page's head is the same markup on each, but a tab's own
    content decides how the header wraps: the Overview's row lay over its first card up to 836 points when only Todo was read). It ends on Todo."""
    out = []
    for tab in ("overview", "status", "todo"):
        d.js("(function(){var b=document.querySelector('button[data-tab=\"%s\"]');if(b)b.click();return 0})()" % tab)
        time.sleep(0.2)
        out += ["%s tab: %s" % (tab, x) for x in json.loads(d.js(HEAD_FIT))]
    return sorted(set(out))


def head_trouble(d, width):
    """What is cut or overlapping in the page's head at `width`, as a list of sentences; empty where it fits."""
    d.ask("size", width=width, height=800, dark=False)
    time.sleep(0.5)
    return head_all(d)


def todo_layout(d, width):
    """The page's layout with the window `width` points wide: {scroll, rows: [1 where a row is cut], head: [what the head cuts or overlaps]},
    and the width the window really has. Every width is reached from the wide window, and read again until two readings 0.4 s apart agree: a page that has just been given
    another width lays itself out in steps, and what it says in the middle of them is neither the old width's nor the new one's."""
    d.ask("size", width=1280, height=800, dark=False)          # always from the wide window, as a window pulled narrower comes to it
    d.js(TODO_OPEN)
    time.sleep(0.3)
    got = d.ask("size", width=width, height=800, dark=False)
    d.js(TODO_OPEN)
    time.sleep(0.4)
    seen = None
    for _ in range(12):
        head = head_all(d)
        d.js(TODO_OPEN)
        layout = json.loads(d.js(TODO_ROWS))
        layout["head"] = head
        if layout == seen:
            break
        seen = layout
        time.sleep(0.4)
    return layout, got.get("width")


def cut_at(d, width, count=None):
    """Whether the page scrolls sideways at `width`, or a Todo row is cut by the window's edge, or its head is cut or overlaps. The rows on show are counted: a row that
    is missing is a cut too."""
    layout, got = todo_layout(d, width)
    assert got == width, "the window is %r wide, not %r" % (got, width)
    assert layout["rows"], "no Todo row is on show at %d" % width
    if count is not None and len(layout["rows"]) != count:
        return True
    return layout["scroll"] or any(layout["rows"]) or bool(layout["head"])


def measure_todo_width(d, count, low=100, high=1280):
    """The narrowest width, to a point, at which the page needs no sideways scroll, no Todo row is cut and its head (the tab row, the
    theme control, the zone strip) is neither cut nor overlapping: found by halving. The drive's
    `size` sets the content size outright, so the search goes below the window's own least width. It assumes a page that fits at a
    width fits at every width above it, and the case checks that at a few."""
    assert not cut_at(d, high, count), "the page is cut in the widest window"
    assert cut_at(d, low, count), "the page is not cut at %d points: nothing to measure" % low
    while high - low > 1:
        mid = (low + high) // 2
        if cut_at(d, mid, count):
            low = mid
        else:
            high = mid
    return high


def case_the_window_has_a_smallest_width(d, fx, base):
    """The window keeps a least width: the narrowest at which the page needs no sideways scroll, cuts no Todo row, and cuts or overlaps nothing
    in its head (the tab row, the theme buttons, the zone strip). The width is measured here, on the fixture with long Todo lines, rounded
    up to ten. From 820 points down the page's narrow layout puts the head in two rows that the header's own height does not hold, so
    the tab row lies over the first lines of the page, and on the Overview tab the row still wraps over its first card up to 836; the head
    clears on all three tabs from 838, and the long Todo lines of the fixture are not cut.
    What the drag step proves: the number the window keeps (its contentMinSize) is the one measured. What it does not prove: that AppKit
    holds a user's drag to it. A frame set from code is not held, so the drive raises the width itself; AppKit's own enforcement of a drag
    is the operating system's and is not tested here."""
    d.ask("todoact", do="off")      # this measures the page's own Todo tab, which an app that does not draw it, or a machine with an outbox, still shows
    pulled = d.ask("drag", width=200)
    assert pulled["least"] == WIDTH_LEAST, "the window keeps a least width of %r, not %d" % (pulled["least"], WIDTH_LEAST)
    assert pulled["width"] == WIDTH_LEAST, "the window's edge was pulled to 200 and it is %r wide: it should stop at %d" % (pulled["width"], WIDTH_LEAST)
    d.ask("size", width=1280, height=800, dark=False)
    add_long_rows(d)
    count = len(todo_layout(d, 1280)[0]["rows"])
    assert count > len(LONG_LINES), "the long rows are not on show: %d rows" % count
    measured = measure_todo_width(d, count)
    print("      the page fits from %d points; the least width is %d" % (measured, WIDTH_LEAST))
    assert measured <= WIDTH_LEAST < measured + 10, \
        "the least width, %d, is not the measure, %d, to the next ten" % (WIDTH_LEAST, measured)
    assert not cut_at(d, WIDTH_LEAST, count), "the page is cut at the least width, %d" % WIDTH_LEAST
    for width in (WIDTH_LEAST + 10, 900, 1000, 1200):
        assert not cut_at(d, width, count), "the page is cut at %d, wider than the least width" % width
    if measured > 10 and WIDTH_LEAST < measured + 10:
        assert cut_at(d, WIDTH_LEAST - 10, count), "the page fits ten points under the least width: it could be narrower"
    d.ask("size", width=1280, height=800, dark=False)
    assert d.ask("drag", width=200)["width"] == WIDTH_LEAST, "the least width is gone after the measure"


def case_the_menu_and_the_panel_say_the_page_rows(d, fx, base):
    """The rows the app would draw for its menu and its panel are the rows the page sent, line for line, and the same twice."""
    import app_snapshot
    sent = [m["menu"] for m in d.bridge() if "menu" in m]
    assert sent, "the page sent no menu"
    rows = d.ask("rows")["rows"]
    assert rows == d.ask("rows")["rows"], "two readings of the rows differ"
    left = app_snapshot.differences(app_snapshot.normalise(rows, fx.ws), app_snapshot.page_rows(sent[-1]), "fixture")
    assert not left, "the rows differ from the page's: %r" % (left[:3],)


# ---- the read helper, from the app's side (AppLive.swift, #650). Each case starts a scratch app that starts the fixture's own live.py.

def live(d):
    return d.ask("live")


def wait_helper(d, name="menu", seconds=60):
    d.wait(lambda: live(d)["applied"].get(name, 0) >= 1, seconds, "the helper's %s document" % name)


def rows_text(d):
    return "\n".join(d.ask("rows")["rows"])


def first_project(d):
    """(zone, project, folder) of a row the menu lists: the first project of the first zone that has one, with the graph told to show that
    zone (the menu lists the zone the graph shows) and the menu waited for until it does."""
    sent = [m["menu"] for m in d.bridge() if "menu" in m]
    assert sent, "the page sent no menu"
    zones = [z for z in sent[-1]["data"]["zones"] if z["p"]]
    assert zones, "no zone of the fixture has a live project"
    zone, row = zones[0]["z"], zones[0]["p"][0]
    d.js("localStorage.setItem('garrick-graph-place',%s);document.dispatchEvent(new Event('change',{bubbles:true}));0" % json.dumps(zone))
    d.wait(lambda: ("row: " + row["n"]) in rows_text(d), 10, "the menu to list %s" % row["n"])
    return zone, row["n"], row.get("f")


def add_thread(fx, zone, project, name):
    run([sys.executable, str(fx.ws / "System" / "tools" / "scaffold.py"), "--root", str(fx.ws), "thread", "--zone", zone,
         "--project", project, "--name", name], fx.env, cwd=str(fx.ws))


def keep_check(fx, errors):
    path = fx.ws / "System" / "generated" / "status.check.json"
    path.write_text(json.dumps({"workspace": str(fx.ws.resolve()), "at": time.time() - 60, "result": {"errors": errors, "warnings": 0}}), encoding="utf-8")


def mark_says_trouble(d):
    return "mark: Garrick: something on the status tab failed" in rows_text(d)


def case_the_helper_starts_and_the_menu_reads_its_document(d, fx, base):
    """The app starts the helper, which answers with an identity and its documents, and the menu and the panel are drawn from the
    `menu` document: they say what the page's own rows say, line for line."""
    import app_snapshot
    wait_helper(d)
    st = live(d)
    assert st["running"] and st["identity"] and st["held"].get("menu", 0) >= 1, st
    assert sorted(st["applied"]) == ["check", "jobs", "menu", "todo"] or {"menu", "todo"} <= set(st["applied"]), st
    sent = [m["menu"] for m in d.bridge() if "menu" in m]
    assert sent, "the page sent no menu"
    left = app_snapshot.differences(app_snapshot.normalise(d.ask("rows")["rows"], fx.ws), app_snapshot.page_rows(sent[-1]), "fixture")
    assert not left, "the rows differ from the page's: %r" % (left[:3],)


def case_a_note_edited_with_the_window_closed_shows_in_the_menu_within_two_seconds(d, fx, base):
    """The helper reads a new thread while the window is out of sight, and the menu lists it two seconds later at most."""
    wait_helper(d)
    zone, project, _ = first_project(d)
    d.ask("leave")
    add_thread(fx, zone, project, "Fresh Cedar")
    start = time.time()
    d.wait(lambda: "row: Fresh Cedar" in rows_text(d), 2.0, "the new thread in the menu")
    print("      the thread showed %.1f s after it was written" % (time.time() - start))
    # The change also asks for a page build, with no 30 minute age rule and no button: the web tabs then show the thread too.
    before = d.loads()
    assert d.event(lambda m: m.get("rebuilt") == 0, 45, after=start), "the change asked for no page build"
    d.wait(lambda: d.loads() > before, 30, "the page the helper's change asked for")
    d.wait(lambda: "Fresh Cedar" in (d.js("(document.getElementById('menu-data')||{}).textContent") or ""), 15, "the new thread in the page's own menu data")
    d.ask("back")


def case_a_job_a_check_result_and_a_session_reach_the_menu_with_no_note_changed(d, fx, base):
    """A failed job in the jobs folder, a new check result and a waiting session each reach the menu, and no note or Todo list was
    written: the Todo document is the one it was."""
    wait_helper(d)
    zone, project, folder = first_project(d)
    jobs = fx.home / "jobs"
    jobs.mkdir(exist_ok=True)
    keep_check(fx, 0)
    d.wait(lambda: not mark_says_trouble(d), 8, "no trouble, with a check that found none")
    todo = live(d)["held"]["todo"]
    (jobs / "gr-brief.heartbeat.json").write_text(json.dumps({"job": "gr-brief", "exit": 1, "finished": time.strftime("%Y-%m-%d %H:%M:%S")}), encoding="utf-8")
    d.wait(lambda: mark_says_trouble(d), 5, "the red dot for a job that failed")
    (jobs / "gr-brief.heartbeat.json").unlink()
    d.wait(lambda: not mark_says_trouble(d), 5, "the dot gone with the job")
    keep_check(fx, 2)
    d.wait(lambda: mark_says_trouble(d), 5, "the red dot for a check that found errors")
    keep_check(fx, 0)
    d.wait(lambda: not mark_says_trouble(d), 5, "the dot gone with the errors")
    cmux = fx.ws / "System" / "cmux"
    if not (cmux / "cmuxlib.py").is_file():                 # a session shows where the cmux extra is: the fixture has its library
        cmux.mkdir(exist_ok=True)
        shutil.copy(ROOT / "extras" / "cmux" / "cmuxlib.py", cmux / "cmuxlib.py")
        before = live(d)["identity"]
        time.sleep(11)
        d.ask("livekill")
        d.wait(lambda: not live(d)["running"], 5, "the helper to end")
        d.ask("liveopen")
        d.wait(lambda: live(d)["running"] and live(d)["identity"] != before, 30, "a new helper, which sees the cmux library")
    assert folder, "the page's first row has no folder to hold a session"
    assert ("row: %s | dot=" % project) not in rows_text(d), "a dot before any session"
    d.ask("livewatch", rows=[{"id": "s1", "folder": folder, "state": "waiting", "where": "cmux"}])
    d.wait(lambda: "row: %s | dot=green" % project in rows_text(d), 5, "the green dot for a session waiting on you")
    assert live(d)["held"]["todo"] == todo, "the Todo document changed: a note was written"


def case_a_killed_helper_is_replaced_and_the_menu_shows_the_action(d, fx, base):
    """The helper is killed; the rows stay, saying they may be old; an action is saved; the menu is opened: a new helper starts
    (a new identity) and the menu shows what the action did."""
    wait_helper(d)
    zone, project, _ = first_project(d)
    before = live(d)
    time.sleep(11)                                           # the menu starts a helper again no sooner than ten seconds after the last start
    d.ask("livekill")
    d.wait(lambda: not live(d)["running"], 5, "the helper to end")
    assert "Live view has stopped, so these rows may be old." in rows_text(d), "the rows do not say they may be old"
    add_thread(fx, zone, project, "Saved While It Was Down")
    d.ask("liveopen")
    d.wait(lambda: live(d)["running"] and live(d)["identity"] not in (None, before["identity"]), 20, "a new helper")
    d.wait(lambda: "row: Saved While It Was Down" in rows_text(d), 10, "the saved thread in the menu")
    assert "Live view has stopped" not in rows_text(d), "the rows still say they may be old"


def case_an_older_document_is_dropped_and_a_restarted_helpers_first_are_applied(d, fx, base):
    """The order rule at the app: a document at or below the generation held, or of another start, is dropped; a higher one of
    this start is applied; a restarted helper's first documents (generation 1, a new identity) are applied."""
    wait_helper(d)
    body = {"api": 1, "trouble": {"on": False, "why": []}, "launchers": {"installed": [], "folders": False, "drive": False},
            "intake": {"count": 0, "by": []}, "zones": [{"zone": "Elsewhere", "linked": False, "projects": []}]}
    def doc(identity, generation):
        return {"type": "doc", "name": "menu", "identity": identity, "generation": generation, "built": "2026-11-22T09:00:00", "body": body}
    st = live(d)
    ident, gen = st["identity"], st["held"]["menu"]
    d.ask("livefeed", message=doc(ident, gen))                # not above the generation held: late
    d.ask("livefeed", message=doc(ident, max(0, gen - 1)))
    d.ask("livefeed", message=doc("0" * 32, gen + 9))         # another start's
    assert "header: Elsewhere" not in rows_text(d), "a late or foreign document was applied"
    assert live(d)["held"]["menu"] >= gen, live(d)
    d.ask("livefeed", message=doc(ident, 10 ** 6))            # higher, and of this start: applied
    assert live(d)["held"]["menu"] == 10 ** 6 and "header: Elsewhere" in rows_text(d), "a newer document was not applied"
    time.sleep(11)
    d.ask("livekill")
    d.wait(lambda: not live(d)["running"], 5, "the helper to end")
    d.ask("liveopen")
    d.wait(lambda: live(d)["running"] and live(d)["identity"] != ident and 0 < live(d)["held"].get("menu", 0) < 10 ** 6, 30, "the new start's first document")
    assert "header: Elsewhere" not in rows_text(d), "the new start's first document was not applied"


def case_after_the_mac_wakes_everything_is_read_again(d, fx, base):
    """A wake makes the helper send every document again, changed or not: each generation rises."""
    wait_helper(d, "check")
    before = dict(live(d)["held"])
    d.ask("livewake")
    d.wait(lambda: all(live(d)["held"].get(k, 0) > v for k, v in before.items()), 10, "every document again")


def case_the_helper_gets_the_request_for_the_duties(d, fx, base):
    """The app's request to run the page build's three duties reaches the helper, which runs them through duties.py and answers
    with what each did (0.93.1). The case seeds the state it reads: no kept check result, then one is there after the request."""
    wait_helper(d)
    kept = fx.ws / "System" / "generated" / "status.check.json"
    try:
        kept.unlink()
    except FileNotFoundError:
        pass
    before = live(d)
    assert d.ask("liveduties", check=True)["ok"], "the helper is not running"
    d.wait(lambda: live(d)["dutiesAnswered"] > before["dutiesAnswered"], 60, "the helper's answer to the request for the duties")
    st = live(d)
    assert st["dutiesAsked"] > before["dutiesAsked"], st
    assert st["dutiesRan"] == ["check", "outbox", "release"], "the answer names %r" % (st["dutiesRan"],)
    d.wait(lambda: kept.is_file(), 30, "the check's kept result, written by the helper's duty")
    kept.unlink()


def case_the_helper_gets_none_of_the_test_variables(d, fx, base):
    """The environment the helper starts with is built from a list: a session's GARRICK_LIVE_NOW, GARRICK_LIVE_WATCH and
    GARRICK_LIVE_SLOW_WRITE never reach it."""
    import copy
    fx2 = copy.copy(fx)
    fx2.env = dict(fx.env, GARRICK_LIVE_NOW="2000-01-01T00:00:00", GARRICK_LIVE_WATCH="poll", GARRICK_LIVE_SLOW_WRITE="1")
    d2 = Drive(d.app, fx2, d.log.name + ".env")
    try:
        wait_helper(d2)
        pid = live(d2)["pid"]
        seen = subprocess.run(["ps", "eww", "-p", str(pid)], capture_output=True, text=True).stdout
        assert "PYTHONDONTWRITEBYTECODE" in seen, "could not read the helper's environment: %r" % seen[-200:]
        for name in ("GARRICK_LIVE_NOW", "GARRICK_LIVE_WATCH", "GARRICK_LIVE_SLOW_WRITE"):
            assert name not in seen, "%s reached the helper" % name
    finally:
        d2.close()


STUB_MISMATCH = ("import json, sys\nsys.stdin.readline()\nprint(json.dumps({'type': 'error', 'code': 'protocol-mismatch', "
                 "'message': 'The app speaks protocol 1 and the helper speaks protocol 2.', 'fatal': True}), flush=True)\nsys.exit(3)\n")


def case_a_helper_of_another_protocol_sends_the_app_back_to_the_pages_rows(d, fx, base):
    """A helper that answers with a protocol error ends for good: the app tries it no more and the menu and the panel are the
    page's rows, as they were."""
    import app_snapshot
    script = fx.ws / "System" / "status" / "live.py"
    original = script.read_text(encoding="utf-8")
    script.write_text(STUB_MISMATCH, encoding="utf-8")
    d2 = Drive(d.app, fx, d.log.name + ".mismatch")
    try:
        d2.wait(lambda: live(d2)["fatal"] == "protocol-mismatch", 30, "the fatal error")
        time.sleep(1)
        assert not live(d2)["running"] and live(d2)["started"] == 1, "the app started the helper again: %r" % live(d2)
        sent = [m["menu"] for m in d2.bridge() if "menu" in m]
        left = app_snapshot.differences(app_snapshot.normalise(d2.ask("rows")["rows"], fx.ws), app_snapshot.page_rows(sent[-1]), "fixture")
        assert not left and "Live view" not in rows_text(d2), "the rows are not the page's: %r" % (left[:3],)
    finally:
        d2.close()
        script.write_text(original, encoding="utf-8")


def case_without_a_helper_the_page_fills_the_menu_and_actions_work(d, fx, base):
    """This app with no live.py and v0.87.0's page_action.py: the page's rows fill the menu, nothing says they may be old, and an
    action is answered."""
    import app_snapshot
    script, action = fx.ws / "System" / "status" / "live.py", fx.ws / "System" / "status" / "page_action.py"
    kept_script, kept_action = script.read_text(encoding="utf-8"), action.read_text(encoding="utf-8")
    script.unlink()
    old = subprocess.run(["git", "-C", str(ROOT), "show", "v0.87.0:extras/status/page_action.py"], capture_output=True, text=True)
    if old.returncode == 0:
        action.write_text(old.stdout, encoding="utf-8")
    d2 = Drive(d.app, fx, d.log.name + ".none")
    try:
        assert live(d2)["missing"] and not live(d2)["running"], live(d2)
        sent = [m["menu"] for m in d2.bridge() if "menu" in m]
        left = app_snapshot.differences(app_snapshot.normalise(d2.ask("rows")["rows"], fx.ws), app_snapshot.page_rows(sent[-1]), "fixture")
        assert not left and "Live view" not in rows_text(d2), "the rows are not the page's: %r" % (left[:3],)
        start = time.time()
        d2.ask("act", request={"verb": "memory-preview"})
        assert d2.event(lambda m: "acted" in m, 30, after=start), "the action was not answered"
    finally:
        d2.close()
        script.write_text(kept_script, encoding="utf-8")
        action.write_text(kept_action, encoding="utf-8")


def case_the_menu_keeps_the_choices_the_page_stored(d, fx, base):
    """The zone the graph shows, the way a thread opens and the launchers that are on were in the page's storage. The app takes them
    over, and a new launch whose page has lost its storage still draws the menu with them."""
    wait_helper(d)
    sent = [m["menu"] for m in d.bridge() if "menu" in m]
    zones = [z["z"] for z in sent[-1]["data"]["zones"]]
    assert len(zones) >= 1
    pick = zones[-1]
    d.js("localStorage.setItem('garrick-graph-place',%s);localStorage.setItem('garrick-default','note');"
         "localStorage.setItem('garrick-launchers',JSON.stringify({finder:false}));document.dispatchEvent(new Event('change',{bubbles:true}));0" % json.dumps(pick))
    d.wait(lambda: ("header: " + pick) in rows_text(d), 10, "the zone the page now shows")
    d.js("localStorage.removeItem('garrick-graph-place');localStorage.removeItem('garrick-default');localStorage.removeItem('garrick-launchers');0")
    d.close()
    d2 = Drive(d.app, fx, d.log.name + ".again")
    try:
        d2.js("localStorage.removeItem('garrick-graph-place');0")
        wait_helper(d2)
        assert ("header: " + pick) in rows_text(d2), "the zone the page showed is not the one the menu has"
        assert "Reveal in Finder" not in rows_text(d2), "a launcher that was off is on"
    finally:
        d2.close()


def case_the_update_from_the_last_release_keeps_the_saved_choices(d, fx, base):
    """A workspace installed from the last release (v0.87.0) holds, in its page's storage, the choices Settings saved: the launchers that
    are on and the default way. The update from this tree, then the new app, keep them: the menu offers the launchers that were on and
    starts the default way, with no choice made again. (The release is taken from this clone's tags.)"""
    rev = "v0.87.0"
    if subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--verify", "-q", rev + "^{commit}"], capture_output=True).returncode:
        raise Cannot("%s is not in this clone: fetch the tags to run this case." % rev)
    work = fx.base / "update-from"
    release = work / "release"
    release.mkdir(parents=True)
    git = subprocess.Popen(["git", "-C", str(ROOT), "archive", rev], stdout=subprocess.PIPE)
    subprocess.run(["tar", "-x", "-C", str(release)], stdin=git.stdout, check=True)
    git.stdout.close()
    git.wait()
    old = Fixture(work)
    run([sys.executable, str(release / "install.py"), "--config", str(release / "examples" / "acme.json"), "--example",
         "--target", str(old.ws)], old.env)
    old.build_page()
    old_app = old.build_app(work / "old-app")
    d1 = Drive(old_app, old, work / "old.log")
    try:
        zone = next((z["z"] for z in [m["menu"] for m in d1.bridge() if "menu" in m][-1]["data"]["zones"] if z["p"]), "Example")
        d1.js("localStorage.setItem('garrick-launchers',JSON.stringify({note:true,finder:false,cmux:true}));"
              "localStorage.setItem('garrick-default','cmux');localStorage.setItem('garrick-graph-place',%s);0" % json.dumps(zone))
        assert "finder" in d1.js("document.body.dataset.launchers"), "the release's page lists no Finder to switch off"
    finally:
        d1.close()
    run([sys.executable, str(ROOT / "install.py"), "--update", str(old.ws), "--apply"], old.env)
    assert (old.ws / "System" / "status" / "live.py").is_file(), "the update brought no helper"
    new_app = old.build_app(work / "new-app")
    d2 = Drive(new_app, old, work / "new.log")
    try:
        wait_helper(d2)
        d2.wait(lambda: "Open in cmux*" in rows_text(d2), 20, "the default way the release's page had saved")
        assert "Reveal in Finder" not in rows_text(d2), "a launcher that was off is on"
    finally:
        d2.close()


# What is in flight, as the app keeps it (0.89.0, AppActions.swift). These cases ask the scratch app to send what the page asks for, for real.
WORK_OP = "dddddddddddddddd"
PARK_ASK = "GarrickAct({verb:'park',zone:'Example',file:'Birch/Birch.md',op:'%s'},'Parking…')"
PAGE_ZONED = ["park", "wake", "todo-done", "todo-undo", "todo-date", "todo-add"]


def stand_in_with_record(fx: Fixture, reply: dict, ops: dict, sleep=0.0):
    """A script in page_action.py's place: the record's read gets `ops`, every other request gets `reply` after `sleep` seconds."""
    script = fx.ws / "System" / "status" / "page_action.py"
    original = script.read_text(encoding="utf-8")
    script.write_text("import json, sys, time\nq = json.loads(sys.stdin.read() or '{}')\n"
                      "if q.get('verb') == 'operations':\n    print(json.dumps(%r))\nelse:\n    time.sleep(%r)\n    print(json.dumps(%r))\n"
                      % (ops, sleep, reply), encoding="utf-8")
    def restore():
        # A request the app sent may still be starting (a loaded Mac takes long to start Python): the script stays until none is left.
        end = time.time() + 90
        while time.time() < end and subprocess.run(["pgrep", "-f", str(script)], capture_output=True).returncode == 0:
            time.sleep(1)
        script.write_text(original, encoding="utf-8")
    return restore


def silent_record():
    return {"ok": True, "durable": False}


def load_page_as(d, fx, base, mark, change, hello=True):
    """The page, changed by `change`, published as a build that came after the one on show, and loaded."""
    fx.later = getattr(fx, "later", 0) + 1
    fx.put(variant(change(base), mark, generation_of(base) + 1000 * fx.later))
    d.wait(lambda: d.js(MARK) == mark, 30, "the page called %s" % mark)
    if hello:
        d.wait(lambda: d.ask("work")["active"], 30, "the page to say it reads the snapshot")


def case_a_reply_that_never_comes_ends_lost_and_the_zone_is_free(d, fx, base):
    """A request with no reply is given up after the lost time: the zone is free, the end says so, nothing is sent again, and a late reply changes nothing."""
    restore = stand_in_with_record(fx, {"ok": True, "outcome": "saved", "say": "Saved."}, silent_record(), sleep=18)
    try:
        load_page_as(d, fx, base, "lost", lambda t: re.sub(r"LOST=\d+,", "LOST=6,", t, count=1))
        d.bridge(clear=True)
        assert d.js(PARK_ASK % WORK_OP) is True
        d.wait(lambda: d.js("GarrickBusy('Example')"), 10, "the zone to be busy")
        d.wait(lambda: d.js("GarrickBusy('Example')") == "", 20, "the zone to be free again")
        said = d.js("document.getElementById('work').textContent")
        assert "No reply after" in said, "the page says: %r" % said
        w = d.ask("work")
        assert w["lost"] == 1 and w["busy"] == [], w
        time.sleep(14)                                        # the late reply comes, and changes nothing
        w = d.ask("work")
        assert w["lost"] == 1 and w["busy"] == [] and w["open"] == 0, w
        acts = [m for m in d.bridge() if "act" in m and m["act"].get("verb") != "operations"]
        assert len(acts) == 1, "%d requests were sent: %r" % (len(acts), acts)
    finally:
        restore()


def case_a_restart_in_the_middle_shows_the_end_once(d, fx, base):
    """The app is quit while an action runs. The next one asks the record at launch, shows the end it finds once, and never again."""
    restore = stand_in_with_record(fx, {"ok": True, "outcome": "saved", "say": "Saved."}, silent_record(), sleep=30)
    try:
        d.js(PARK_ASK % WORK_OP)
        d.wait(lambda: d.ask("work")["busy"] == ["Example"], 10, "the action to run")
        log = Path(d.log.name).with_suffix(".again.log")
        d.close()
        now = time.time()
        record = {"ok": True, "durable": True, "verbs": PAGE_ZONED,
                  "ops": [{"op": WORK_OP, "verb": "park", "zone": "Example", "state": "completed", "outcome": "saved", "say": "Parked Birch.",
                           "label": "Parking…", "at": now - 20, "done": now - 2}]}
        restore()
        restore = stand_in_with_record(fx, {"ok": True, "outcome": "saved", "say": "Saved."}, record)
        d2 = Drive(d.app, fx, log, live=True)
        try:
            d2.wait(lambda: WORK_OP in d2.ask("work")["seen"], 20, "the record to be read at launch")
            assert "Parked Birch." in d2.js("document.getElementById('work').textContent"), "the end is not shown"
            assert d2.ask("work")["busy"] == []
            d2.wait(lambda: d2.ask("work")["entries"] == 0, 20, "the card to fade")
            # The relaunched app may ask for a build of its own a few seconds after it starts (the read helper finds the page differs from
            # what it read, AppLive.liveAskBuild), and a build is numbered by the clock, far past base + 1000: a page numbered from `base`
            # would be older than the page on show and rightly not loaded. So the build is waited out, and the page this case publishes
            # is numbered past whatever the file holds.
            d2.event(lambda m: "rebuilt" in m, 10)
            wait_for_builds(fx)
            settle_page(d2, fx, base, "again", generation_of(fx.page.read_text(encoding="utf-8")) + 1000)    # a page loaded later does not show it again
            d2.wait(lambda: d2.js(MARK) == "again", 30, "the page")
            time.sleep(BATCH + 2)
            w = d2.ask("work")
            assert w["entries"] == 0 and w["seen"].count(WORK_OP) == 1, w
            assert d2.js("document.getElementById('work').textContent") == "", "the end was shown twice"
        finally:
            d2.close()
    finally:
        restore()


def case_the_same_reply_twice_is_applied_once(d, fx, base):
    """A reply delivered twice settles its entry once: one notice for a saved batch, one card for a refusal."""
    restore = stand_in_with_record(fx, {"ok": True, "outcome": "saved", "say": "Saved."}, silent_record(), sleep=25)
    try:
        saved_op, refused_op = "eeeeeeeeeeeeeeee", "ffffffffffffffff"
        ticks = {"verb": "todo-done", "zone": "Example", "file": "Todo.md", "keys": ["0000000000000001"], "op": saved_op}
        d.js("GarrickAct(%s,'Ticking it…')" % json.dumps(ticks))
        d.wait(lambda: d.ask("work")["open"] == 1, 10, "the action to run")
        before = d.ask("work")["toasts"]
        for _ in range(2):
            d.ask("reply", request=ticks, said={"ok": True, "outcome": "saved", "say": "Saved."})
        w = d.ask("work")
        assert w["toasts"] == before + 1 and w["entries"] == 0 and w["busy"] == [], "applied more than once: %r" % w
        refused = {"verb": "park", "zone": "Example", "file": "Birch/Birch.md", "op": refused_op}
        d.js("GarrickAct(%s,'Parking…')" % json.dumps(refused))
        d.wait(lambda: d.ask("work")["open"] == 1, 10, "the second action to run")
        for _ in range(2):
            d.ask("reply", request=refused, said={"ok": False, "say": "No."})
        w = d.ask("work")
        assert w["entries"] == 1 and w["ended"] == [refused_op] and w["busy"] == [], w
        d.wait(lambda: d.js("document.querySelectorAll('#work .wk').length") == 1, 10, "the card")
    finally:
        restore()


def case_the_app_and_the_web_overview_agree_a_zone_is_busy(d, fx, base):
    """What the app says is busy and what the page holds are the same zone, and both let go together."""
    restore = stand_in_with_record(fx, {"ok": True, "outcome": "saved", "say": "Saved."}, silent_record(), sleep=8)
    try:
        d.js(PARK_ASK % WORK_OP)
        d.wait(lambda: d.js("GarrickBusy('Example')"), 10, "the page to hold the zone")
        w = d.ask("work")
        assert w["busy"] == ["Example"], w
        held = d.js("(document.getElementById('work-hold')||{textContent:''}).textContent")
        assert '[data-zone="Example"]' in held, "the page holds nothing for the zone: %r" % held
        d.wait(lambda: d.ask("work")["busy"] == [], 30, "the app to let the zone go")
        d.wait(lambda: d.js("GarrickBusy('Example')") == "", 10, "the page to let the zone go")
        assert (d.js("(document.getElementById('work-hold')||{textContent:''}).textContent") or "") == ""
    finally:
        restore()


def case_an_older_app_with_the_new_page_still_acts(d, fx, base):
    """An app that does not say it owns what is in flight: the page keeps its own, sends each request once and shows its end."""
    restore = stand_in_with_record(fx, {"ok": False, "say": "No."}, silent_record(), sleep=2)
    try:
        d.ask("workoff", off=True)
        d.wait(lambda: d.js("typeof window.GarrickWork") == "undefined" and d.js("typeof window.GarrickAct") == "function", 30, "the page without the flag")
        d.bridge(clear=True)
        d.js(PARK_ASK % WORK_OP)
        d.wait(lambda: d.js("GarrickBusy('Example')"), 10, "the page to hold the zone itself")
        assert d.ask("work")["entries"] == 0 and not d.ask("work")["active"], d.ask("work")
        try:
            d.wait(lambda: "This was not saved" in d.js("document.getElementById('work').textContent"), 30, "the failure shown")
        except AssertionError as e:
            raise AssertionError("%s; the box says %r, the bridge %r" % (e, d.js("document.getElementById('work').innerHTML"), d.bridge()))
        sent = d.bridge()
        acts = [m for m in sent if "act" in m and m["act"].get("verb") != "operations"]
        assert len(acts) == 1 and not [m for m in sent if "work" in m], sent
    finally:
        restore()


def case_a_new_app_with_an_older_page_leaves_the_pages_own_state_alone(d, fx, base):
    """A page that does not say it reads the snapshot keeps what it did: the app starts no queue and no poll of its own."""
    restore = stand_in_with_record(fx, {"ok": False, "say": "No."}, silent_record(), sleep=2)
    try:
        load_page_as(d, fx, base, "older", lambda t: t.replace("var NEW=!!window.GarrickWork;", "var NEW=false;", 1), hello=False)
        d.bridge(clear=True)
        d.js(PARK_ASK % WORK_OP)
        d.wait(lambda: d.js("GarrickBusy('Example')"), 10, "the page to hold the zone itself")
        w = d.ask("work")
        assert not w["active"] and w["entries"] == 0, w
        d.wait(lambda: "This was not saved" in d.js("document.getElementById('work').textContent"), 30, "the failure shown")
        sent = d.bridge()
        assert len([m for m in sent if "act" in m and m["act"].get("verb") != "operations"]) == 1 and not [m for m in sent if "work" in m], sent
    finally:
        restore()


for _live in (case_a_reply_that_never_comes_ends_lost_and_the_zone_is_free, case_a_restart_in_the_middle_shows_the_end_once,
              case_the_same_reply_twice_is_applied_once, case_the_app_and_the_web_overview_agree_a_zone_is_busy,
              case_an_older_app_with_the_new_page_still_acts, case_a_new_app_with_an_older_page_leaves_the_pages_own_state_alone):
    _live.live = True


# ---- the app's own Todo tab and tab row (0.89.0, T1) ----

def native_ready(d, seconds=90):
    """The app draws the tab row and Todo once the helper has sent its `todo` document and the page has said which tabs it has."""
    d.wait(lambda: d.ask("todo").get("enabled"), seconds, "the app to draw the tab row and the Todo tab")
    d.ask("todofold", do="flat")          # a case before this one may have left the Threaded view saved; an app without the command answers an error, which is fine
    d.ask("todofold", do="show", value="all")
    return d.ask("todo")


def recording_stand_in(fx: Fixture, reply: dict, sleep=0.0, ops=None):
    """A script in page_action.py's place that writes each request it gets (not the record's read) to requests.jsonl, then answers `reply`."""
    log = fx.base / "requests.jsonl"
    log.unlink(missing_ok=True)
    script = fx.ws / "System" / "status" / "page_action.py"
    original = script.read_text(encoding="utf-8")
    script.write_text("import json, sys, time\nraw = sys.stdin.read()\nq = json.loads(raw or '{}')\n"
                      "if q.get('verb') == 'operations':\n    print(json.dumps(%r))\nelse:\n    open(%r, 'a').write(raw + '\\n')\n    time.sleep(%r)\n    print(json.dumps(%r))\n"
                      % (ops or {"ok": True, "durable": False}, str(log), sleep, reply), encoding="utf-8")

    def restore():
        end = time.time() + 90
        while time.time() < end and subprocess.run(["pgrep", "-f", str(script)], capture_output=True).returncode == 0:
            time.sleep(1)
        script.write_text(original, encoding="utf-8")
    return restore, log


def requests_of(log: Path):
    return [json.loads(l) for l in log.read_text(encoding="utf-8").splitlines() if l.strip()] if log.exists() else []


def page_rows_of_todo(d, zone=None):
    """The page's own Todo tab (still in its document, never shown under the app's) as the lines the app's tab says (AppTodo.swift lines()),
    for the zone the app's tab shows."""
    if zone is None:
        zone = next((l.split("*")[0].split(": ")[-1].split(", ")[-1].split(" ")[0] for l in d.ask("todo", rows=True)["rows"] if l.startswith("  zone:")), "")
    d.js("window.TodoZone&&TodoZone(%s);0" % json.dumps(zone))
    return json.loads(d.js(PAGE_TODO_LINES))


PAGE_TODO_LINES = r"""(function(){var t=document.getElementById('todolist');if(!t)return JSON.stringify(['todo:']);var out=['todo:'];
var panes=[].slice.call(t.querySelectorAll('.tz')),cur=panes.filter(function(p){return !p.hidden})[0]||panes[0];
out.push('  zone: '+[].map.call(t.querySelectorAll('.zseg [data-tz]'),function(b){var n=b.querySelector('.n');return b.dataset.tz+(cur&&b.dataset.tz===cur.dataset.zone?'*':'')+(n?' '+n.textContent:'')}).join(', '));
var f=t.dataset.tf||'all',v=t.dataset.view==='threaded'?'threaded':'flat',s=t.dataset.ts||'alpha';
out.push('  show: '+['all','late','nodate'].map(function(x){return x+(x===f?'*':'')}).join(', ')+' | view: '+v+'* | sort: '+s+'*');
if(!cur)return JSON.stringify(out);
var b=[].map.call(cur.querySelectorAll('.tsum b'),function(x){return x.textContent});out.push('  summary: '+b[0]+' open, '+b[1]+' late, '+b[2]+' without a date');
[].forEach.call(cur.querySelectorAll('.tflat details.tgroup'),function(g){out.push('  group: '+g.querySelector('.tname').textContent+' ('+g.querySelector('summary .n').textContent+')');
[].forEach.call(g.querySelectorAll('.trow'),function(r){var thr=r.querySelector('.tplace .thr'),zn=r.querySelector('.tplace .tzone'),meta=[].map.call(r.querySelectorAll('.tmeta span:not(.tsec)'),function(x){return x.textContent}).join('; ');
out.push('    row: ['+(r.classList.contains('done')?'x':' ')+'] '+(thr?thr.textContent:'')+' | '+(zn?zn.textContent:'')+' | '+r.querySelector('.ttext').textContent+' | '+r.querySelector('.tdate').textContent+(meta?' | '+meta:''))})});
return JSON.stringify(out)})()"""


def page_rows_of_work(d):
    """The page's own Your work card (still in its document, never shown beside the app's list) as the lines the app's list says (AppWork.swift lines())."""
    return json.loads(d.js(PAGE_WORK_LINES)) + json.loads(d.js(PAGE_THREADS_LINES)) + json.loads(d.js(PAGE_NEEDS_LINES))


PAGE_NEEDS_LINES = r"""(function(){var c=document.getElementById('waiting-now');if(!c)return JSON.stringify([]);
var t=function(x){return x?x.textContent.replace(/\s+/g,' ').trim():''};var out=['waiting: '+t(c.querySelector('h2'))];
[].forEach.call(c.querySelectorAll('#wneeds .wgroup'),function(g){var rows=[].filter.call(g.querySelectorAll('.wneed'),function(r){return !r.hidden});if(!rows.length)return;
var h=g.querySelector('.wgh');out.push('  group: '+(h&&h.firstChild?h.firstChild.textContent.trim():'')+' | '+rows.length);
var PART='.wlate .trow,.wfu,.wnote';
var labels=function(r,p){return [].filter.call(r.querySelectorAll('.act,.alt'),function(e){var hh=e.closest('[hidden]');if(e.closest('.webonly')||(hh&&hh!==c&&c.contains(hh)))return false;var o=e.closest(PART);return p?o===p:!o}).map(t).join(', ')};
var bare=function(x){var k=x.cloneNode(true);[].forEach.call(k.querySelectorAll('.act,.alt,button'),function(y){y.remove()});return t(k)};
rows.forEach(function(r){out.push('    need: '+t(r.querySelector('.wname'))+' | '+t(r.querySelector('.wwhat'))+' | '+t(r.querySelector('.wfor'))+' | '+labels(r,null));
[].forEach.call(r.querySelectorAll(PART),function(p){out.push('      '+(p.classList.contains('wfu')?'followup':p.classList.contains('wnote')?'note':'line')+': '+bare(p)+' | '+labels(r,p))})})});
[].forEach.call(c.querySelectorAll('#wrows .wrow'),function(r){var go=r.querySelector('[data-wgo]');out.push('  session: '+t(r.querySelector('.wname'))+' | '+t(r.querySelector('.wwhat'))+' | '+(go?t(go):t(r.querySelector('.wwhere'))))});
return JSON.stringify(out)})()"""


PAGE_THREADS_LINES = r"""(function(){var c=document.getElementById('threads');if(!c)return JSON.stringify(['threads:']);var out=['threads:'];
var t=function(x){return x?x.textContent.replace(/\s+/g,' ').trim():''};
function row(r,pad){var ch=r.querySelector('.tchip.todo'),n=ch?(/\d+/.exec(t(ch))||[''])[0]:'';
out.push(pad+'row: '+t(r.querySelector('.t>a'))+' |  | '+t(r.querySelector(':scope>.num'))+(n?' | todo '+n:''))}
function emit(box,pad){[].forEach.call(box.children,function(u){if(!u.classList.contains('tunit'))return;var head=u.querySelector(':scope>.thread.proj');
if(head){out.push(pad+'unit: '+t(head.querySelector('.t>a'))+' | '+t(head.querySelector('.subn')).replace(/ \u00b7 \d+ without a resume block/,''));
[].forEach.call(u.querySelectorAll(':scope>.subthreads>.thread'),function(r){row(r,pad+'  ')})}else{var r=u.querySelector(':scope>.thread');if(r)row(r,pad)}})}
[].forEach.call(c.querySelectorAll('details.zone'),function(z){out.push('  zone: '+z.dataset.zone+' | '+t(z.querySelector(':scope>summary .meta')));
emit(z,'    ');var f=z.querySelector(':scope>details.parked');if(f){out.push('    parked: '+t(f.querySelector(':scope>summary .n')));emit(f,'      ')}});
return JSON.stringify(out)})()"""


PAGE_WORK_LINES = r"""(function(){var c=document.getElementById('your-work');if(!c)return JSON.stringify(['work: none']);
var rows=[].slice.call(c.querySelectorAll('.yrow')),out=[];
var n=rows.length,sub=c.querySelector('.sub,.csub,.cardsub');out.push('work: '+n+' piece'+(n===1?'':'s')+', most recent first');
var t=function(x){return x?x.textContent.replace(/\s+/g,' ').trim():''};
rows.slice(0,10).forEach(function(r){var nm=r.querySelector('.yline b'),zn=r.querySelector('.yzone'),nx=r.querySelector('.ynext'),mt=r.querySelector('.ymeta'),
st=r.querySelector('.ystate .st'),w=r.querySelector('.ywait'),ch=r.querySelector('.tchips .chip');
var next=nx?[].filter.call(nx.childNodes,function(k){return k.nodeType===3||(k.nodeType===1&&k.tagName!=='SMALL')}).map(function(k){return k.textContent}).join('').replace(/\s+/g,' ').trim():'';
var why='';if(w){var cl=w.cloneNode(true);[].forEach.call(cl.querySelectorAll('.ycue,.yrest'),function(k){k.remove()});why=t(cl)}
var state=t(st);out.push('  row: '+t(nm)+' | '+t(zn)+' | '+next+' | '+t(mt)+' | '+(state==='Fine'?'':state)+' | '+why+' | '+t(ch))});
if(n>10){var b=c.querySelector('#yall');out.push('  more: '+(b?b.textContent.trim():''))}
return JSON.stringify(out)})()"""


def case_the_app_draws_your_work_and_the_page_hides_its_card(d, fx, base):
    """The app draws Your work above the page once the helper has sent its `work` document, the page's own card is hidden (one place, never two),
    the app's lines are the card's, Resume opens the row, and with the helper gone the page's card comes back."""
    d.wait(lambda: d.ask("worklist").get("enabled"), 90, "the app to draw Your work")
    d.ask("todoact", do="tab", tab="status")             # on another tab the list is not drawn
    assert d.ask("worklist")["shown"] is False
    d.ask("todoact", do="tab", tab="overview")
    st = d.ask("worklist")
    assert st["shown"] and st["rows"] > 0 and len(st["ids"]) > 0, st
    assert d.ask("overview")["webShown"] is False, "the page's web view is shown under the app's Overview"
    try:
        d.wait(lambda: d.ask("worklist", rows=True)["rows"] == page_rows_of_work(d), 20, "the app's lines to be the page's card")
    except AssertionError:
        import difflib
        raise AssertionError("the lines differ: %s" % list(difflib.unified_diff(page_rows_of_work(d), d.ask("worklist", rows=True)["rows"], "page", "app", lineterm="", n=0))[:12])
    d.ask("worklistact", **{"do": "resume", "row": st["ids"][0]})
    assert len(d.ask("worklist")["opened"]) == 1
    d.ask("worklistfeed", off=True)
    assert d.ask("overview")["webShown"] is True, "the page's own Overview is not back without the helper"
    assert d.ask("worklist")["shown"] is False


def case_a_late_tab_from_the_page_does_not_overwrite_the_tab_the_app_chose(d, fx, base):
    """The app chooses a tab and tells the page, which says it back. A tab the page said before it heard that, arriving after the app's choice, is older: the app
    stays on the tab it chose and the page's web view does not come back over its Overview. Since 0.96.0 (P6e) the tab is the app's own: a tab the page says
    afterwards moves it no more (the page's row is not shown where the app draws its own)."""
    d.wait(lambda: d.ask("worklist").get("enabled"), 90, "the app to draw Your work")
    d.ask("todoact", do="tab", tab="status")
    d.ask("contextact", do="chooseandlate", text="overview|status")        # the app chooses the Overview; the page's older "status" lands in the same turn
    st = d.ask("todo")
    assert st["selected"] == "overview", "a late tab from the page put the app on %r after it chose the Overview" % st["selected"]
    assert d.ask("overview")["webShown"] is False, "the page's web view came back over the app's Overview"
    time.sleep(0.8)                                              # the moment in which the page says the tab back is over
    d.ask("contextact", do="pagetab", text="status")            # the page says Status, later
    time.sleep(0.5)
    assert d.ask("todo")["selected"] == "overview", "a tab the page said moved the app's own tab (P6e)"
    d.ask("todoact", do="tab", tab="overview")


PAGE_FIND_KEYS = ("(function(q){return JSON.stringify(window.GarrickFind.find(q).map(function(h){return h.z+'\\n'+(h.k==='p'?h.n:h.p)+'\\n'+(h.k==='p'?'':h.n)}))})(%s)")


def case_a_search_in_the_apps_threads_list_shows_what_the_pages_search_shows(d, fx, base):
    """The app's Threads list has a search box. A word typed there gives the results the page's own search gives for it, in the same order
    and with the same words over them; cleared, the whole list returns; a helper document that lands while a word is typed leaves it be;
    and the box never holds the page: a newer page loads under a typed word, which stays."""
    wait_helper(d)
    d.wait(lambda: d.ask("worklist").get("threads"), 90, "the app to draw the Threads list")
    d.ask("todoact", do="tab", tab="overview")
    d.wait(lambda: d.ask("worklist")["search"]["ready"], 30, "Find to know what it looks through")
    items = json.loads(d.js("JSON.stringify(JSON.parse(document.getElementById('find-data').textContent).items.map(function(i){return i.n}))"))
    word = next(w for n in items for w in re.findall(r"[A-Za-z]{4,}", n))[:4].lower()
    full = d.ask("worklist", rows=True)["rows"]
    rows_before = len(d.ask("worklist")["threadRows"])
    for q in (word, word + "q" * 6):                         # a word with results, and one with none
        d.ask("worklistact", do="search", text=q)
        st = d.ask("worklist")["search"]
        want = json.loads(d.js(PAGE_FIND_KEYS % json.dumps(q)))[:60]
        assert st["finding"] and st["q"] == q, st
        assert st["keys"] == want, "the app's results differ from the page's for %r: %r against %r" % (q, st["keys"], want)
        d.wait(lambda: d.js("document.getElementById('tfound-n').textContent") == d.ask("worklist")["search"]["said"], 10,
               "the words over the results to be the page's")
        assert bool(want) == ("match" in st["said"]), st["said"]
        if not want:
            assert st["said"] == "Nothing by that name in any zone, live, parked or finished.", st["said"]
    d.ask("worklistact", do="search", text="")
    st = d.ask("worklist")
    assert st["search"]["finding"] is False and st["search"]["keys"] == [], st["search"]
    assert d.ask("worklist", rows=True)["rows"] == full, "the whole list did not return"
    # A helper document while a word is typed, and a newer page: the word stays, and the page is not held.
    d.ask("worklistact", do="search", text=word)
    zone, project, _ = first_project(d)
    add_thread(fx, zone, project, "Saved While Typing")
    d.wait(lambda: len(d.ask("worklist")["threadRows"]) > rows_before, 20, "the helper's new thread")
    st = d.ask("worklist")["search"]
    assert st["q"] == word and st["finding"], "the word did not stay: %r" % st
    before = d.loads()
    settle_page(d, fx, base, "b")
    d.wait(lambda: d.js(MARK) == "b", 10, "the newer page, which the app's own box does not hold")
    assert d.loads() > before
    assert d.ask("worklist")["search"]["q"] == word, "the page's load took the word"
    d.ask("worklistact", do="search", text="")


def case_park_and_wake_in_the_apps_list_are_the_web_buttons_request(d, fx, base):
    """The app draws the Threads card; Park sends the bytes the page's own button sends (the card's `pa`), the row moves at once, a refusal puts it
    back with the words the reply gave, and Wake is the same request the other way. The page's card is hidden while the list is drawn."""
    d.wait(lambda: d.ask("worklist").get("threads"), 90, "the app to draw the Threads list")
    d.ask("todoact", do="tab", tab="overview")
    assert d.ask("overview")["webShown"] is False
    cards = json.loads(d.js("JSON.stringify([].map.call(document.querySelectorAll('.tview .thread[data-card]'),function(r){try{var c=JSON.parse(r.dataset.card);"
                            "return c.pa&&!c.h?{pa:c.pa,s:c.s}:null}catch(e){return null}}).filter(Boolean))"))
    pa = next(c["pa"] for c in cards if not c["s"])
    rows = d.ask("worklist")["threadRows"]
    row = next(i for i in rows if i.split("\x01")[0] == pa[0] and i.split("\x01")[3] == "Zones/%s/%s" % (pa[0], pa[1]))
    assert rows[row] is False
    d.bridge(clear=True)
    d.ask("worklistact", do="park", row=row)
    assert d.ask("worklist")["threadRows"][row] is True                     # at once, before any reply
    sent = [m["act"] for m in d.bridge() if "act" in m]
    assert len(sent) == 1, sent
    q = dict(sent[0])
    q.pop("op", None)
    assert q == {"verb": "park", "zone": pa[0], "file": pa[1]}, q          # the bytes of the page's button
    d.ask("reply", request=sent[0], said={"ok": False, "say": "Not now."})
    d.wait(lambda: d.ask("worklist")["threadRows"][row] is False, 10, "the refused row to come back")
    assert d.ask("worklist")["said"] == "Not now."
    d.bridge(clear=True)                                                   # the same click again: the old refusal is not this request's
    d.ask("worklistact", do="park", row=row)
    time.sleep(1.5)
    assert d.ask("worklist")["threadRows"][row] is True, "an old refusal put the retried row back"
    again = [m["act"] for m in d.bridge() if "act" in m]
    assert len(again) == 1, again
    d.ask("reply", request=again[0], said={"ok": False, "say": "Still not now."})
    d.wait(lambda: d.ask("worklist")["threadRows"][row] is False, 10, "the second refusal to put the row back")
    assert d.ask("worklist")["said"] == "Still not now."
    parked = [c["pa"] for c in cards if c["s"]]
    if parked:
        wid = next(i for i in rows if i.split("\x01")[0] == parked[0][0] and i.split("\x01")[3] == "Zones/%s/%s" % tuple(parked[0]))
        d.bridge(clear=True)
        d.ask("worklistact", do="wake", row=wid)
        assert d.ask("worklist")["threadRows"][wid] is False
        q = dict([m["act"] for m in d.bridge() if "act" in m][-1])
        q.pop("op", None)
        assert q == {"verb": "wake", "zone": parked[0][0], "file": parked[0][1]}, q


def case_the_app_draws_waiting_on_you_now_and_the_page_hides_its_card(d, fx, base):
    """The app draws the whole card above the page: the lead sentence, the needs by group (the inbox row among them) and the waiting sessions. The page's
    own card is hidden while it does, the app's lines are the card's, and a button in the list presses the page's own button; with the helper gone the
    page's card comes back."""
    d.wait(lambda: d.ask("worklist").get("needsDrawn"), 90, "the app to draw Waiting on you now")
    d.ask("todoact", do="tab", tab="overview")
    assert d.ask("overview")["webShown"] is False
    d.wait(lambda: d.ask("worklist", rows=True)["rows"] == page_rows_of_work(d), 20, "the app's lines to be the page's card")
    lines = d.ask("worklist", rows=True)["rows"]
    assert any(l.startswith("waiting: ") for l in lines), lines
    needs = [l for l in lines if l.startswith("    need: ")]
    assert needs, "the fixture's card has no need"
    pressed = [(l.split(" | ")[0][len("    need: "):], l.split(" | ")[3].split(", ")[0]) for l in needs if l.split(" | ")[3]]
    assert pressed, "no need has a button"
    text, label = pressed[0]
    d.js("window.__nat=[];document.addEventListener('click',function(e){var b=e.target.closest('[data-nat]');if(b){window.__nat.push(b.textContent.trim());e.preventDefault();e.stopPropagation()}},true);0")
    d.ask("needsact", row=text, label=label)
    d.wait(lambda: label in json.loads(d.js("JSON.stringify(window.__nat||[])")), 10, "the page's own button to be pressed")
    assert label in d.ask("worklist")["needsSent"]
    d.ask("worklistfeed", off=True)
    assert d.ask("overview")["webShown"] is True


WAITING_TEST_ROWS = (
    '<section class="wgroup" data-g="todo" id="zz-test"><h3 class="wgh">To do <span class="wgn">2</span></h3>'
    '<div class="wrow wneed" data-nz="B" hidden><span class="wico warn"></span><span class="wname">B files not committed</span><span class="wwhat">B</span>'
    '<button class="act" type="button" data-t="B">Commit them</button></div>'
    '<div class="wrow wneed" data-nz="A"><span class="wico warn"></span><span class="wname">A files not committed</span><span class="wwhat">A</span>'
    '<span class="wacts"><button class="act apponly" type="button" data-t="A">Commit them</button><button class="act webonly" type="button" data-t="Aweb">Commit them</button></span>'
    '<div class="wnote">Refused: the wall check. <button class="act" type="button" data-t="A-why">Show why</button></div>'
    '<div class="wfu"><span class="wfut">Chase Dana</span><span class="wacts"><button class="alt" type="button" data-t="A-chase">Chase</button>'
    '<button class="alt" type="button" data-t="A-done">Done</button></span></div></div></section>')


def case_a_waiting_button_reaches_only_its_own_row(d, fx, base):
    """Two zones with a need each, the zone in view changed twice: the one button the app draws presses the button of its own row, never an old one
    in a row that is hidden. A refused commit's sentence with its button, and a follow-up row with a button for each action, are in the list as
    the page's card has them, and a button the page hides is not offered twice."""
    d.wait(lambda: d.ask("worklist").get("needsDrawn"), 90, "the app to draw Waiting on you now")
    d.ask("todoact", do="tab", tab="overview")
    # Since 0.96.0 (P6a) the list is whole from the helper; the page's card is read where the helper's document is missing, as here.
    d.ask("waitingfeed", pageonly=True)
    try:
        waiting_button_rows(d)
    finally:
        d.ask("waitingfeed", pageonly=False)


def waiting_button_rows(d):
    d.js("document.getElementById('wneeds').insertAdjacentHTML('beforeend',%s);window.__nat=[];"
         "document.addEventListener('click',function(e){var b=e.target.closest('[data-nat]');if(b){window.__nat.push(b.dataset.t);e.preventDefault();e.stopPropagation()}},true);0" % json.dumps(WAITING_TEST_ROWS))
    zone = lambda a, b: d.js("var A=document.querySelector('[data-nz=A]'),B=document.querySelector('[data-nz=B]');A.hidden=%s;B.hidden=%s;0" % (json.dumps(a), json.dumps(b)))
    lines = lambda: d.ask("worklist", rows=True)["rows"]
    d.wait(lambda: any("need: A files not committed" in l for l in lines()), 15, "zone A's row")
    zone(True, False)
    d.wait(lambda: any("need: B files" in l for l in lines()) and not any("need: A files" in l for l in lines()), 15, "zone B's row only")
    zone(False, True)
    d.wait(lambda: any("need: A files" in l for l in lines()) and not any("need: B files" in l for l in lines()), 15, "zone A's row only")
    d.wait(lambda: lines() == page_rows_of_work(d), 15, "the app's lines to be the page's card")
    text = "\n".join(lines())
    assert "      note: Refused: the wall check. | Show why" in text, text
    assert "      followup: Chase Dana | Chase, Done" in text, text
    assert "need: A files not committed | A |  | Commit them\n" in text + "\n", text           # one Commit them: the page's webonly copy is not offered
    d.ask("needsact", row="A files", label="Commit them")
    d.wait(lambda: json.loads(d.js("JSON.stringify(window.__nat)")) != [], 10, "the page's own button to be pressed")
    assert json.loads(d.js("JSON.stringify(window.__nat)")) == ["A"], d.js("JSON.stringify(window.__nat)")


def case_a_launcher_change_reaches_the_apps_lists(d, fx, base):
    """What the page says about the launchers (which are on, the default way) reaches the app's lists; a change in the page's storage changes what
    the list offers, and a cmux session needs no note. The list's own words come from the app's shared state."""
    d.wait(lambda: d.ask("worklist").get("enabled"), 90, "the app to draw its lists")
    d.js("localStorage.setItem('garrick-default','note');document.dispatchEvent(new Event('change',{bubbles:true}));0")
    d.wait(lambda: d.ask("worklist")["default"] == "note", 10, "the default way to be the note")
    d.wait(lambda: d.ask("worklist")["launchers"], 30, "the page's launchers to reach the list")
    before = d.ask("worklist")["launchers"]
    off = json.dumps({name: False for name in before} or {"finder": False})
    d.js("localStorage.setItem('garrick-launchers',JSON.stringify(%s));document.dispatchEvent(new Event('change',{bubbles:true}));0" % off)
    d.wait(lambda: not d.ask("worklist")["launchers"], 10, "the launchers that are off to leave the list (was %s, now %s, storage %s)"
           % (before, d.ask("worklist")["launchers"], d.js("localStorage.getItem('garrick-launchers')")))
    on = json.dumps({name: True for name in before})
    d.js("localStorage.setItem('garrick-launchers',JSON.stringify(%s));document.dispatchEvent(new Event('change',{bubbles:true}));0" % on)
    d.wait(lambda: d.ask("worklist")["launchers"] == before, 10, "the launchers that are on again to come back (was %s, now %s)" % (before, d.ask("worklist")["launchers"]))
    # An app installed and one removed (fake apps in a folder of their own, not the on/off choice): no note changed, no page build.
    apps = Path(tempfile.mkdtemp(prefix="garrick-apps-"))
    built = lambda: d.js("document.body.dataset.built")
    page = built()
    try:
        d.ask("launcherfolders", folders=[str(apps)])
        d.wait(lambda: d.ask("worklist")["launchers"] == ["finder"], 15, "only Finder to be left with no app installed (now %s)" % d.ask("worklist")["launchers"])
        for name, bundle, scheme in (("cmux", "com.cmuxterm.app", None), ("Claude", "com.anthropic.claudefordesktop", "claude")):
            info = apps / (name + ".app") / "Contents"
            info.mkdir(parents=True)
            plist = {"CFBundleIdentifier": bundle}
            if scheme:
                plist["CFBundleURLTypes"] = [{"CFBundleURLSchemes": [scheme]}]
            with (info / "Info.plist").open("wb") as f:
                plistlib.dump(plist, f)
        d.ask("launcherfolders", folders=[str(apps)])
        d.wait(lambda: d.ask("worklist")["launchers"] == ["finder", "cmux", "claude"], 15, "the installed apps to reach the list (now %s)" % d.ask("worklist")["launchers"])
        shutil.rmtree(apps / "cmux.app")
        d.ask("launcherfolders", folders=[str(apps)])
        d.wait(lambda: d.ask("worklist")["launchers"] == ["finder", "claude"], 15, "the removed app to leave the list (now %s)" % d.ask("worklist")["launchers"])
        time.sleep(2)
        assert built() == page, "a page build was asked for"
    finally:
        d.ask("launcherfolders", folders=None)
        shutil.rmtree(apps, ignore_errors=True)


def case_a_cmux_session_reaches_the_apps_lists_with_no_note_changed(d, fx, base):
    """A session opens in a folder (a fake cmux: the app's minute watch is told what it found) and the rows of the app's Threads list under that
    folder show it; it closes and the mark goes. No note and no Todo list was written."""
    wait_helper(d)
    wait_helper(d, "todo")
    zone, project, folder = first_project(d)
    cmux = fx.ws / "System" / "cmux"
    if not (cmux / "cmuxlib.py").is_file():                 # a session shows where the cmux extra is: the fixture has its library
        cmux.mkdir(exist_ok=True)
        shutil.copy(ROOT / "extras" / "cmux" / "cmuxlib.py", cmux / "cmuxlib.py")
        before = live(d)["identity"]
        time.sleep(11)
        d.ask("livekill")
        d.wait(lambda: not live(d)["running"], 5, "the helper to end")
        d.ask("liveopen")
        d.wait(lambda: live(d)["running"] and live(d)["identity"] != before, 30, "a new helper, which sees the cmux library")
        wait_helper(d, "todo")
    d.wait(lambda: d.ask("worklist").get("threads"), 90, "the app to draw the Threads list")
    marked = lambda: [i for i, v in d.ask("worklist")["marks"].items() if v]
    assert not marked(), "a mark before any session"
    notes = lambda: sorted((str(f), f.stat().st_mtime_ns) for f in (fx.ws / "Zones").rglob("*.md"))
    before_notes = notes()
    built = lambda: d.js("document.body.dataset.built")
    page = built()
    d.ask("livewatch", rows=[{"id": "s1", "folder": folder, "state": "waiting", "where": "cmux"}])
    d.wait(lambda: marked(), 10, "a thread row to show the session open under its folder")
    assert notes() == before_notes, "a note or a Todo list was written"
    d.ask("livewatch", rows=[])
    d.wait(lambda: not marked(), 10, "the mark to go with the session")
    # A session that opens and closes with nothing waiting: the desk's own list (a fake one), no note changed, no page build.
    d.ask("deskstatus", json=json.dumps([{"session_id": "x1", "agent": "claude", "tab": "t", "state": "working", "folder": folder, "note": None}]))
    d.wait(lambda: marked(), 10, "a mark for a session that waits for nothing")
    assert d.ask("worklist")["marks"] and "working" in d.ask("worklist")["marks"].values(), d.ask("worklist")["marks"]
    d.ask("deskstatus", json="[]")
    d.wait(lambda: not marked(), 10, "the mark to go when the session closes")
    # A tab with no prompt yet is idle (the page's reading), a tab with no folder has no row, and the workspace itself is a folder.
    d.ask("deskstatus", json=json.dumps([{"session_id": "x2", "agent": "claude", "tab": "t", "state": "empty", "folder": folder, "note": None},
                                         {"session_id": "x3", "agent": "claude", "tab": "t", "state": "working", "folder": "", "note": None}]))
    d.wait(lambda: marked(), 10, "a mark for a tab with no prompt yet")
    assert set(d.ask("worklist")["marks"].values()) <= {"", "idle"}, "an empty tab, or a tab with no folder, read as working: %r" % d.ask("worklist")["marks"]
    # A read that gives nothing usable gives the page's own answer back, not the last one for good.
    d.ask("deskstatus", json="")
    d.wait(lambda: not marked(), 10, "the mark to go when the desk's read gave nothing")
    time.sleep(2)
    assert notes() == before_notes, "a note or a Todo list was written"
    assert built() == page, "a page build was asked for"


def case_the_app_draws_the_tab_row_and_the_todo_tab(d, fx, base):
    """The app draws the row and Todo; the other tabs stay the page's, chosen from the app's row; the saved tab is kept, and an unknown one opens Overview."""
    st = native_ready(d)
    assert st["tabs"][:2] == ["overview", "todo"] and "status" in st["tabs"] and "guide" in st["tabs"], st
    assert d.js("document.documentElement.classList.contains('apptodo')") is True
    assert d.js("getComputedStyle(document.querySelector('.bar .tabs')).visibility") == "hidden"
    d.ask("todoact", do="tab", tab="todo")
    st = d.ask("todo")
    assert st["selected"] == "todo" and st["paneShown"] and not st["webShown"], st
    d.wait(lambda: d.js("localStorage.getItem('garrick-tab')") == "todo", 10, "the saved tab to be Todo")
    d.ask("todoact", do="tab", tab="status")
    st = d.ask("todo")
    assert st["selected"] == "status" and st["webShown"] and not st["paneShown"], st
    assert d.js("document.documentElement.getAttribute('data-tab')") == "status" and d.js("document.body.dataset.tab") == "status"
    # the page chooses a tab (a link inside it): the app's row follows
    d.js("StatusTab('guide');0")
    d.wait(lambda: d.ask("todo")["selected"] == "guide", 10, "the app's row to follow the page")
    # the saved tab is kept across a load; an unknown one opens Overview
    d.js("localStorage.setItem('garrick-tab','nothing');0")
    before = d.loads()
    d.js("location.reload();0")
    d.wait(lambda: d.loads() == before + 1, 30, "the page to load again")
    d.wait(lambda: d.ask("todo")["selected"] == "overview" and d.js("document.body.dataset.tab") == "overview", 20, "Overview for an unknown saved tab")


def case_an_older_app_gets_the_pages_todo_tab_and_row(d, fx, base):
    """An app that does not draw Todo (a build that failed, an older one): the page's row and its Todo tab are as they were and work."""
    native_ready(d)
    d.ask("todoact", do="off")
    d.wait(lambda: d.js("document.documentElement.classList.contains('apptodo')") is False, 10, "the page's own row back")
    assert d.js("getComputedStyle(document.querySelector('.bar .tabs')).visibility") == "visible"
    d.js("document.querySelector('[data-tab=\"todo\"]').click();0")
    assert d.js("(function(){var s=document.getElementById('tab-todo');return !s.hidden&&getComputedStyle(s).display!=='none'})()") is True
    assert d.js("document.querySelectorAll('#tab-todo .trow').length") > 0
    assert d.ask("todo")["webShown"] and not d.ask("todo")["paneShown"]


def case_a_page_that_does_not_say_its_tabs_keeps_its_own_row(d, fx, base):
    """A page of before this release sends no tab row: the app draws none, and the page's Todo tab is as it was."""
    load_page_as(d, fx, base, "older", lambda t: t.replace("tabHost.postMessage({tabs:rows,add:add,outbox:ob})", "0", 1).replace("if(tabHost&&window.GarrickTabs)tabHost.postMessage({tab:n})", "0", 1))
    seen = []
    def gone():
        seen.append((d.ask("todo")["enabled"], [list(m)[0] for m in d.bridge()][-6:]))
        return not seen[-1][0]
    end = time.time() + 30
    while time.time() < end and not gone():
        time.sleep(1)
    assert seen[-1][0] is False, "the app still draws its own row for a page that says no tabs: %r" % (seen[-2:],)
    st = d.ask("todo")
    d.js("document.querySelector('[data-tab=\"todo\"]').click();0")
    assert d.js("document.querySelectorAll('#tab-todo .trow').length") > 0 and d.js("document.documentElement.classList.contains('apptodo')") is False


def case_a_machine_with_an_outbox_keeps_the_pages_todo_tab(d, fx, base):
    """A roaming or server machine holds ticks in its outbox. Until 0.96.0 the page's tab showed them and the app's did not, so the page's Todo tab
    and row stayed. Since 0.96.0 (P6d) the helper's `todo` document says it read the outbox (`outboxRead`) and carries what it holds: a page that says
    outbox leaves the app's own tab in place. (The case keeps its name, so the count and the list of cases stay as they were.)"""
    native_ready(d)
    d.wait(lambda: d.ask("todo").get("outboxRead"), 30, "the helper's todo document to say it read the outbox")
    load_page_as(d, fx, base, "outbox", lambda t: t.replace("<body ", '<body data-outbox-role="1" ', 1))
    d.wait(lambda: d.ask("todo").get("outbox"), 30, "the app to hear the page's outbox")
    end = time.time() + 5
    while time.time() < end:
        assert d.ask("todo")["enabled"], "the app gave an outbox machine's Todo tab to the page with the helper's outbox read: %r" % d.ask("todo")
        time.sleep(0.5)


def zone_rows(d):
    """(zone, file, key) of each line the page holds for the zone the page shows, from its own markup."""
    return json.loads(d.js("JSON.stringify([].map.call(document.querySelectorAll('.tz:not([hidden]) .tflat .trow:not(.done)'),function(r){return [r.dataset.z,r.dataset.f,r.dataset.k]}))"))


def case_a_native_tick_is_the_web_ticks_request_and_a_refused_one_puts_the_box_back(d, fx, base):
    """Ticks go as one request for one zone, file and verb, with the bytes the web tab's tick sends; a refusal puts the box back and says the sentence."""
    sentence = "A wall holds some material back from this project, so I have not used it. Nothing was written."
    restore, log = recording_stand_in(fx, {"ok": False, "outcome": "refused", "say": sentence})
    try:
        native_ready(d)
        d.js("window.TodoZone&&TodoZone('Example');0")             # the page keeps its zone from one run to the next; choose it, as the case below does
        rows = zone_rows(d)
        assert len(rows) >= 3, rows
        (z, f, k1), (_, f2, k2) = rows[0], rows[1]
        d.ask("todoact", do="tick", key=k1)
        d.ask("todoact", do="tick", key=k2)
        st = d.ask("todo")
        assert st["overrides"], st                                  # the boxes show as clicked at once
        time.sleep(BATCH + 3)
        sent = requests_of(log)
        assert sent, "nothing was sent"
        d.wait(lambda: d.ask("todo")["said"] == sentence, 45, "the refusal's sentence, word for word")
        d.wait(lambda: not d.ask("todo")["overrides"], 45, "the boxes put back")
        n_native = len(sent)
        # a tick on the web tab (the page's own button, through the same owner) sends the same request
        d.js("document.querySelector('.tz:not([hidden]) .tflat .trow[data-k=\"%s\"] .tick').click();0" % rows[2][2])
        time.sleep(BATCH + 3)
        sent = requests_of(log)
        assert len(sent) == n_native + 1, sent
        web = sent[-1]
        shape = lambda r: {k: v for k, v in r.items() if k not in ("op", "keys", "file")}
        assert all(shape(r) == shape(web) for r in sent), sent
        assert sorted(sent[0]["keys"]) == sorted([k1, k2]) if f == f2 else True, sent
    finally:
        restore()


def case_the_selected_line_stays_selected_after_an_edit_changes_its_key(d, fx, base):
    """A date set on a line changes its key; the reply says the new one and the selected line follows it."""
    restore, log = recording_stand_in(fx, {"ok": True, "outcome": "saved", "say": "Saved.", "new_key": "f" * 16})
    try:
        native_ready(d)
        z, f, k = zone_rows(d)[0]
        row = "%s\x01%s\x01%s" % (z, f, k)
        d.ask("todoact", do="select", key=k)
        assert d.ask("todo")["selectedRow"] == row, d.ask("todo")
        d.ask("todoact", do="date", key=k, date="2026-12-24")
        d.wait(lambda: d.ask("todo")["selectedRow"] == "%s\x01%s\x01%s" % (z, f, "f" * 16), 60, "the selection to follow the new key")
        sent = requests_of(log)
        assert sent and sent[-1]["verb"] == "todo-date" and sent[-1]["date"] == "2026-12-24", sent
    finally:
        restore()


def case_a_session_editing_todo_md_updates_the_list_and_the_draft_stays(d, fx, base):
    """A document arrives (a session edited Todo.md) while a line is typed: the list changes, the draft is the same text, and the field is not made again."""
    st = native_ready(d)
    d.ask("todoact", do="type", text="harbour deal, the second draft")
    built = d.ask("todo")["field"]
    doc = d.ask("todo", doc=True)["doc"]
    zone = next(z for z in doc["zones"] if z["groups"] and z["groups"][0]["rows"])
    d.ask("todoact", do="zone", zone=zone["zone"])
    before = d.ask("todo", rows=True)["rows"]
    row = dict(zone["groups"][0]["rows"][0], key="e" * 16, text="A line a session added while it was typed")
    zone["groups"][0]["rows"].insert(0, row)
    zone["open"] += 1
    d.ask("todofeed", doc=doc)
    after = d.ask("todo", rows=True)
    assert after["rows"] != before and any("A line a session added" in l for l in after["rows"]), after["rows"]
    assert after["draft"] == "harbour deal, the second draft" and after["field"] == built, after


def case_native_todo_and_web_overview_agree_a_zone_is_busy(d, fx, base):
    """What the app's Todo tab and the page's Overview hold busy is one set, from the one owner."""
    restore, log = recording_stand_in(fx, {"ok": True, "outcome": "saved", "say": "Saved."}, sleep=8)
    try:
        native_ready(d)
        d.js(PARK_ASK % WORK_OP)
        d.wait(lambda: d.js("GarrickBusy('Example')"), 10, "the page to hold the zone")
        d.wait(lambda: d.ask("todo")["busy"] == ["Example"], 10, "the native tab to hold the zone")
        assert d.ask("work")["busy"] == ["Example"], d.ask("work")
        d.wait(lambda: d.ask("todo")["busy"] == [] and d.js("GarrickBusy('Example')") == "", 30, "both to let it go")
    finally:
        restore()


def case_a_click_on_a_name_opens_the_note_the_page_link_opens(d, fx, base):
    """The bold name opens what the same line's link on the page opens, with the same place (recorded; nothing is opened)."""
    native_ready(d)
    d.js("window.TodoZone&&TodoZone('Example');0")        # the zone with lines, whatever zone the page opened on
    d.bridge(clear=True)
    info = json.loads(d.js("""(function(){var a=document.querySelector('.tz:not([hidden]) .tflat .trow .tplace a.thr');if(!a)return 'null';
        var r=a.closest('.trow');return JSON.stringify({z:r.dataset.z,f:r.dataset.f,k:r.dataset.k,href:a.href,place:a.dataset.place||''})})()"""))
    assert info, "no line with a linked name in the fixture"
    d.js("document.querySelector('.tz:not([hidden]) .tflat .trow[data-k=\"%s\"] .tplace a.thr').click();0" % info["k"])
    web = [m for m in d.bridge() if "open" in m]
    d.ask("todoact", do="open", key=info["k"])
    opened = d.ask("todo")["opened"]
    assert web and opened, (web, opened)
    flat = lambda t: t.replace("file:///private/", "file:///").replace("/private/var/", "/var/")
    assert flat(opened[-1]["open"]) == flat(web[-1]["open"]) and flat(opened[-1]["place"]) == flat(web[-1].get("place") or ""), (opened, web)


def case_a_click_on_a_name_of_a_note_that_is_no_hub_or_thread_gives_no_place(d, fx, base):
    """The page gives a place (and so Opening work's default) only to a hub, a System project note or a thread's own note: a line that names
    a note in Sources, or another note of a thread, opens as a file, as the page opens it."""
    zone = "Example"
    todo = fx.ws / "Zones" / zone / "Todo.md"
    project = next(p for p in sorted((fx.ws / "Zones" / zone).iterdir()) if (p / (p.name + ".md")).is_file())
    note = project / "Sources" / "Brief.md"
    note.parent.mkdir(exist_ok=True)
    note.write_text("# Brief\n\nInvented.\n", encoding="utf-8")
    threads = project / "Threads"
    other = next(iter(sorted(t for t in threads.iterdir() if t.is_dir())), None) if threads.is_dir() else None
    call = None
    if other is not None:
        call = other / "Call notes.md"
        call.write_text("# Call notes\n\nInvented.\n", encoding="utf-8")
    text = todo.read_text(encoding="utf-8")
    todo.write_text(text.rstrip("\n") + "\n- [ ] [[Brief]]: Read the invented brief\n"
                    + ("- [ ] [[Call notes]]: Ask Dana for the invented figures\n" if call else ""), encoding="utf-8")
    native_ready(d)

    def keyed(word):
        return next((r["key"] for z in d.ask("todo", doc=True)["doc"]["zones"] for g in z["groups"] for r in g["rows"] if word in r["text"]), None)
    d.wait(lambda: keyed("invented brief"), 60, "the helper's document with the new line")
    d.ask("todoact", do="open", key=keyed("invented brief"))
    opened = d.ask("todo")["opened"]
    assert opened and opened[-1]["place"] == "" and opened[-1]["open"].endswith("Brief.md"), opened
    if call:
        d.wait(lambda: keyed("invented figures"), 60, "the second new line")
        d.ask("todoact", do="open", key=keyed("invented figures"))
        opened = d.ask("todo")["opened"]
        assert opened[-1]["place"] == "" and opened[-1]["open"].endswith("Call%20notes.md"), opened


def case_a_helper_that_stops_with_the_tab_on_gives_the_page_its_tab_back(d, fx, base):
    """C1: the app draws the Todo tab only while the helper gives it a list. The helper is killed: after a few seconds the page's own Todo tab and
    row are back and the app's list is gone; a new helper brings the app's tab back."""
    native_ready(d)
    assert d.js("document.documentElement.classList.contains('apptodo')") is True
    d.ask("livekill")
    d.wait(lambda: not live(d)["running"], 10, "the helper to end")
    d.wait(lambda: d.ask("todo").get("enabled") is False, 30, "the app's tab to go when the helper is not running")
    assert d.js("document.documentElement.classList.contains('apptodo')") is False, "the page's Todo tab is still hidden"
    state = d.ask("todo")
    assert not state.get("ids") and not state.get("selectedRow"), "a stale list stays: %s" % state.get("ids")
    time.sleep(11)                                           # the menu starts a helper again no sooner than ten seconds after the last start
    d.ask("liveopen")
    d.wait(lambda: live(d)["running"], 30, "a new helper")
    native_ready(d, 60)


def case_the_native_tab_says_what_the_page_tab_says(d, fx, base):
    """The tab's lines, a zone at a time, equal the page's own Todo rows by name, place, action, date and meta line."""
    import app_snapshot
    native_ready(d)
    d.wait(lambda: d.ask("todo", rows=True)["rows"] and len(d.ask("todo", rows=True)["rows"]) > 3, 30, "the tab's rows")
    left = app_snapshot.differences(d.ask("todo", rows=True)["rows"], page_rows_of_todo(d), "fixture")
    assert not left, "the tab differs from the page's rows: %r" % (left[:3],)


def case_a_line_typed_in_the_tab_is_added_with_its_zone_thread_and_date(d, fx, base):
    """The new line is one todo-add request with what the page's dialog sends (zone, target, date, text), and the field empties."""
    restore, log = recording_stand_in(fx, {"ok": True, "outcome": "saved", "say": "Saved."})
    try:
        native_ready(d)
        d.ask("todoact", do="type", text="Call Dana about the quarter")
        d.ask("todoact", do="add")
        d.wait(lambda: requests_of(log), 20, "the request")
        q = requests_of(log)[-1]
        assert q["verb"] == "todo-add" and q["text"] == "Call Dana about the quarter" and q["target"] == "-" and q["date"] == "-" and q["zone"], q
        assert d.ask("todo")["draft"] == ""
    finally:
        restore()


def case_every_rows_action_text_starts_at_one_place_in_the_native_tab(d, fx, base):
    """Measured where SwiftUI drew it: one x for the action text of every row, at the window's least width and at 1280."""
    native_ready(d)
    d.ask("todoact", do="tab", tab="todo")
    for width in (WIDTH_LEAST, 1280):
        d.ask("size", width=width, height=800)
        d.wait(lambda: d.ask("todo")["textRows"] >= 3, 20, "the rows to be drawn")
        time.sleep(1)
        xs = d.ask("todo")["textX"]
        assert len(xs) == 1, "the text starts at %r at %d points" % (xs, width)


for _live in (case_a_native_tick_is_the_web_ticks_request_and_a_refused_one_puts_the_box_back,
              case_the_selected_line_stays_selected_after_an_edit_changes_its_key, case_native_todo_and_web_overview_agree_a_zone_is_busy,
              case_a_line_typed_in_the_tab_is_added_with_its_zone_thread_and_date):
    _live.live = True


# ---- mixed versions of the app's own Todo tab (0.89.0, T1): run with --mixed ----

def old_page_action(rev="v0.88.0"):
    got = subprocess.run(["git", "-C", str(ROOT), "show", rev + ":extras/status/page_action.py"], capture_output=True, text=True)
    if got.returncode:
        raise Cannot("%s is not in this clone: fetch the tags to run the mixed cases." % rev)
    return got.stdout


def case_this_app_with_the_last_releases_page_action_ticks_natively(d, fx, base):
    """This app with v0.88.0's page_action.py: a tick of the native tab is done, and the line is ticked in the file."""
    script = fx.ws / "System" / "status" / "page_action.py"
    kept = script.read_text(encoding="utf-8")
    script.write_text(old_page_action(), encoding="utf-8")
    try:
        native_ready(d)
        d.wait(lambda: d.ask("todo")["ids"], 30, "the tab's lines")
        z, f, k = d.ask("todo")["ids"][0].split("\x01")
        d.ask("todoact", do="tick", key=k)
        end = time.time() + 90
        todo = fx.ws / "Zones" / z / f
        while time.time() < end and "- [x]" not in todo.read_text(encoding="utf-8"):
            time.sleep(1)
        assert "- [x]" in todo.read_text(encoding="utf-8"), "the tick was not done by v0.88.0's page_action.py: %r" % d.ask("todo")
        assert not d.ask("todo")["said"], d.ask("todo")["said"]
    finally:
        end = time.time() + 60
        while time.time() < end and subprocess.run(["pgrep", "-f", str(script)], capture_output=True).returncode == 0:
            time.sleep(1)
        script.write_text(kept, encoding="utf-8")


def case_the_last_releases_app_with_this_page_keeps_the_todo_tab_usable(d, fx, base):
    """v0.88.0's app, which says nothing of drawing Todo, on this release's page: the page's row and its Todo tab are as before, and a tick is one request."""
    assert d.js("typeof window.GarrickTodo") == "undefined"
    assert d.js("document.documentElement.classList.contains('apptodo')") is False
    assert d.js("getComputedStyle(document.querySelector('.bar .tabs')).visibility") == "visible"
    d.js("document.querySelector('[data-tab=\"todo\"]').click();0")
    assert d.js("(function(){var s=document.getElementById('tab-todo');return !s.hidden&&getComputedStyle(s).display!=='none'})()") is True
    assert d.js("document.querySelectorAll('#tab-todo .trow .tplace').length") > 0, "the name column is not on the page's Todo tab"
    d.bridge(clear=True)
    d.js("document.querySelector('.trow .tick').click();0")
    end = time.time() + 40
    while time.time() < end:
        sent = d.bridge()
        acts = [m for m in sent if "act" in m and m["act"].get("verb") != "operations"]
        if acts:
            break
        time.sleep(1)
    time.sleep(BATCH)                       # and no second request after the first
    sent = d.bridge()
    acts = [m for m in sent if "act" in m and m["act"].get("verb") != "operations"]
    assert len(acts) == 1 and acts[0]["act"]["verb"] in ("todo-done", "todo-undo"), sent


# ---- what the surfaces share (S1, AppShared.swift): Find, the counts, an action's feedback, and Explore in a view of its own -------------

def shared(d):
    return d.ask("shared")


def explore_ready(d, seconds=60):
    """Explore's own view, opened as View > Explore opens it, and waited for until it has said it is up."""
    assert d.ask("exploreopen").get("ok"), "the app has no Explore view to open"
    d.wait(lambda: d.ask("explorestate").get("ready"), seconds, "the Explore view")
    d.wait(lambda: d.ask("explorejs", code="document.readyState==='complete'&&!!window.GarrickGraph&&!!GarrickGraph.cam").get("result") is True, seconds, "the graph to draw")


def ejs(d, code):
    m = d.ask("explorejs", code=code)
    if m.get("error"):
        raise AssertionError("the Explore view's script failed: %s" % m["error"])
    return m.get("result")


FIRST_NODE = ("(function(){var n=GarrickGraph.cam.notes().filter(function(x){return x.u})[0];if(!n)return null;"
              "var p=GarrickGraph.cam.screen(n);return JSON.stringify({u:n.u,pl:n.pl||'',x:p[0],y:p[1]})})()")


def case_explore_keeps_its_zone_its_preview_its_open_action_and_its_count_in_its_own_view(d, fx, base):
    """S1: Explore leaves the Overview and is a view of its own that keeps its zone choice (and where it is saved), its note preview, its open
    action (recorded, nothing opened) and its count."""
    assert d.js("window.GarrickExplore===true") is True, "the app does not say it draws Explore"
    d.wait(lambda: d.js("document.getElementById('graph')===null"), 20, "the Overview to leave its Explore card")
    other_zone = fx.ws / "Zones" / "Personal" / "Garden bench" / "Garden bench.md"      # a second place to pick: a zone with a note in it
    other_zone.parent.mkdir(parents=True, exist_ok=True)
    other_zone.write_text("---\ntype: project\nzone: Personal\nstatus: active\n---\n# Garden bench\n\nAn invented project.\n", encoding="utf-8")
    fx.build_page()
    explore_ready(d)
    # its count: the figure under the graph is what the graph draws
    said = ejs(d, "document.getElementById('gsum').textContent")
    m = re.match(r"^(.+) · (\d+) notes?, (\d+) links? · names only$", said or "")
    assert m, "the count reads %r" % said
    drawn = int(ejs(d, "GarrickGraph.cam.notes().length"))
    assert int(m.group(2)) == drawn and drawn > 0, (said, drawn)
    # its note preview: a note's preview button reads the note through the app and shows it
    note = json.loads(ejs(d, """(function(){var G=JSON.parse(document.getElementById('graph-data').textContent),z=GarrickGraph.place();
        var n=G.nodes.filter(function(x){return x.z===z&&x.m!=null&&G.pr[x.z]})[0];if(!n)return 'null';
        return JSON.stringify({path:G.pr[n.z]+'/'+n.m+'.md',title:n.n})})()"""))
    assert note, "no note in the zone the view shows"
    ejs(d, """(function(p,t){var h=document.createElement('div');h.innerHTML=GarrickNote.button(p,t);var b=h.firstChild;document.body.appendChild(b);b.click()})(%s,%s);0""" % (json.dumps(note["path"]), json.dumps(note["title"])))
    try:
        d.wait(lambda: (ejs(d, "var b=document.querySelector('dialog.nview[open] .nv-body');b?b.textContent.length:0") or 0) > 0, 60, "the preview to show the note")
    except AssertionError as e:
        raise AssertionError("%s; the view says %r (path %s)" % (e, ejs(d, "var s=document.querySelector('.nv-said');s?s.textContent:'no dialog'"), note["path"]))
    assert ejs(d, "GarrickNote.shown()") is True
    assert d.js("window.GarrickNote?GarrickNote.shown():false") is False, "the preview opened in the Overview, not in the view"
    ejs(d, "document.querySelector('dialog.nview [data-nv=close]').click();0")
    # its zone choice: picked here, kept by the app, shown by the page and the menu, and still chosen after the view loads again
    options = json.loads(ejs(d, "JSON.stringify([].map.call(document.querySelector('.gzsel').options,function(o){return o.value}))"))
    here = ejs(d, "GarrickGraph.place()")
    other = next(o for o in options if o != here)
    ejs(d, "(function(s){s.value=%s;s.dispatchEvent(new Event('change',{bubbles:true}))})(document.querySelector('.gzsel'));0" % json.dumps(other))
    d.wait(lambda: shared(d)["place"] == other, 10, "the app to keep the zone")
    d.wait(lambda: d.js("localStorage.getItem('garrick-graph-place')") == other, 10, "the page to keep the zone")
    ejs(d, "setTimeout(function(){location.reload()},50);0")
    d.wait(lambda: ejs(d, "document.readyState==='complete'&&!!window.GarrickGraph?GarrickGraph.place():''") == other, 30, "the view to open on the zone it was left on")
    assert ejs(d, "GarrickNote.button('Zones/x.md','x')!==''") is True, "after the view loads again the preview is not offered: %s" % ejs(d, "JSON.stringify([window.GarrickReadsNotes,window.GarrickPrefs&&GarrickPrefs.launchers(),window.GarrickShared&&GarrickShared.launch])")
    # its open action: a double-click on a note asks the app to open that note's file, with the place the page gives it
    node = json.loads(ejs(d, FIRST_NODE))
    assert node, "no note with a file in the view"
    ejs(d, """(function(x,y){var cv=document.getElementById('gcv'),r=cv.getBoundingClientRect();
        cv.dispatchEvent(new MouseEvent('dblclick',{clientX:r.left+x,clientY:r.top+y,bubbles:true}))})(%s,%s);0""" % (node["x"], node["y"]))
    d.wait(lambda: d.ask("explorestate")["opened"], 10, "the view to ask the app to open the note")
    opened = d.ask("explorestate")["opened"][-1]
    flat = lambda u: u.replace("file:///private/", "file:///").replace("/private/var/", "/var/")
    assert flat(opened["open"]) == flat(node["u"]), (opened, node)


def case_a_request_that_changes_a_thread_is_refused_in_the_explore_view(d, fx, base):
    """S1: the Explore view never writes. A park or a wake sent from it reaches no script; a note's preview still does."""
    explore_ready(d)
    restore, log = recording_stand_in(fx, {"ok": True, "say": "Done.", "outcome": "saved"})
    try:
        ejs(d, """(function(h){h.postMessage({act:{verb:'park',zone:'Example',file:'Kestle chair launch/Threads/Launch campaign/Launch campaign.md'}});
            h.postMessage({act:{verb:'wake',zone:'Example',project:'Kestle chair launch'}});
            h.postMessage({act:{verb:'note-open',path:'Zones/Example/AGENTS.md'}})})(window.webkit.messageHandlers.garrick);0""")
        end = time.time() + 30
        while time.time() < end and not [q for q in requests_of(log) if q.get("verb") == "note-open"]:
            time.sleep(0.5)
        verbs = [q.get("verb") for q in requests_of(log)]
        assert "note-open" in verbs, "the note's opening did not reach the script: %r" % verbs
        assert "park" not in verbs and "wake" not in verbs, "the Explore view changed a thread: %r" % verbs
    finally:
        restore()


def case_find_started_in_one_surface_shows_in_each(d, fx, base):
    """S1: one Find. Typed in the page, it is the query, the results and the selection of the menu and the panel; started in the menu or the
    panel, it shows in the page; the owner's results are the page's own."""
    d.wait(lambda: shared(d)["find"]["q"] == "" and d.js("typeof GarrickFind")  == "object", 30, "the page's Find")
    d.js("(function(){var f=document.getElementById('tfind');f.value='kestle';f.dispatchEvent(new Event('input',{bubbles:true}))})();0")
    d.wait(lambda: shared(d)["find"]["q"] == "kestle", 10, "the app to hold the query typed in the page")
    s = shared(d)
    assert s["find"]["n"] >= 1, s["find"]
    mine = json.loads(d.js("JSON.stringify(GarrickFind.keys('kestle'))"))
    assert s["find"]["keys"] == mine, ("the owner's results are not the page's", s["find"]["keys"], mine)
    lines = d.ask("sharedlines")
    assert lines["panel"]["filter"] == "kestle" and lines["menu"]["field"] == "kestle", lines
    # started in the menu
    d.ask("sharedfind", **{"from": "menu", "text": "stand"})
    d.wait(lambda: d.js("document.getElementById('tfind').value") == "stand", 10, "the page's box to show what the menu typed")
    mine = json.loads(d.js("JSON.stringify(GarrickFind.keys('stand'))"))
    assert shared(d)["find"]["keys"] == mine and mine, (shared(d)["find"], mine)
    assert d.ask("sharedlines")["panel"]["filter"] == "stand"
    # started in the panel
    d.ask("sharedfind", **{"from": "panel", "text": "pitch"})
    d.wait(lambda: d.js("document.getElementById('tfind').value") == "pitch", 10, "the page's box to show what the panel typed")
    assert d.ask("sharedlines")["menu"]["field"] == "pitch"
    # the selection: a result the page moves to is the selection everywhere
    d.js("(function(){var a=document.querySelector('#tfound-list .sres .t>a');a.dispatchEvent(new FocusEvent('focusin',{bubbles:true}))})();0")
    d.wait(lambda: shared(d)["find"]["sel"], 10, "the selection")
    key = shared(d)["find"]["sel"]
    assert key in shared(d)["find"]["keys"], (key, shared(d)["find"])
    assert d.js("document.querySelectorAll('#tfound-list .sres[aria-current]').length") == 1
    # cleared where it was started
    d.ask("sharedfind", **{"from": "page", "text": ""})
    d.wait(lambda: d.js("document.getElementById('tfind').value") == "", 10, "the box to clear")
    lines = d.ask("sharedlines")
    assert lines["panel"]["filter"] == "" and lines["menu"]["field"] == "", lines


def inbox_count_on_the_page(d):
    return json.loads(d.js("JSON.stringify((JSON.parse(document.getElementById('menu-data').textContent).intake||{}).c)"))


def case_the_counts_are_the_same_on_the_page_the_menu_the_panel_and_the_icon(d, fx, base):
    """S1: the inbox, the questions and the sessions that wait are counted once. With files waiting, the page's figure, the owner's, the menu's,
    the panel's and the icon's say the same."""
    inbox = fx.ws / "Zones" / "Example" / "Inbox"
    inbox.mkdir(exist_ok=True)
    for n in range(3):
        (inbox / ("invented-%d.md" % n)).write_text("# Invented %d\n" % n, encoding="utf-8")
    fx.build_page()
    d.wait(lambda: inbox_count_on_the_page(d) == 3, 90, "the page that counts the files")
    d.wait(lambda: shared(d)["counts"]["inbox"] == 3, 60, "the owner to count them")
    lines = d.ask("sharedlines")
    assert "3 waiting" in lines["menu"]["inbox"] and "3 waiting" in lines["panel"]["inbox"], lines
    assert d.ask("sharedlines")["menu"]["context"].startswith("Context") and lines["panel"]["context"].startswith("Context"), lines
    d.ask("sharedwaiting", rows=[{"id": "s1", "state": "waiting", "where": "desktop", "folder": str(fx.ws), "agent": "claude"}])
    d.wait(lambda: shared(d)["counts"]["waiting"] == 1, 10, "the owner to count the waiting session")


def case_one_actions_feedback_is_the_same_in_the_page_and_the_view(d, fx, base):
    """S1: an action's feedback has one owner: the same sentence, in the owner, the page and the Explore view."""
    explore_ready(d)
    stand_in = {"ok": False, "say": "Nothing was changed: that line is not there any more."}
    restore, log = recording_stand_in(fx, stand_in)
    try:
        d.ask("act", request={"verb": "todo-done", "zone": "Example", "file": "Todo.md", "line": "invented"})
        d.wait(lambda: shared(d)["feedback"]["seq"] >= 1 and shared(d)["feedback"]["ok"] is False, 30, "the feedback")
        owner = shared(d)["feedback"]["sentence"]
        assert owner, shared(d)["feedback"]
        page = d.js("document.getElementById('toast').textContent")
        view = ejs(d, "document.getElementById('toast').textContent")
        assert page == owner == view, (page, owner, view)
    finally:
        restore()


def case_the_explore_view_stays_on_its_page_takes_no_find_from_it_and_offers_a_new_session(d, fx, base):
    """Fix round: a script cannot take Explore's view to another page, the view cannot set what Find looks through or the query, and a new
    session in Claude or Codex, the card's button, sends the page's own request (and no other button's)."""
    explore_ready(d)
    ejs(d, "setTimeout(function(){location.href='https://example.invalid/away'},0);0")
    d.wait(lambda: [o for o in d.ask("explorestate")["opened"] if "navigation" in o], 20, "the view's navigation to be handed to the app")
    assert ejs(d, "location.pathname").endswith("/explore.html"), "the view left its page"
    ejs(d, "window.webkit.messageHandlers.garrick.postMessage({shared:{findData:{items:[]},find:{q:'zzz'}}});0")
    time.sleep(3)
    assert shared(d)["find"]["q"] == "", "the view set the Find query"
    d.ask("sharedfind", **{"from": "page", "text": "kestle"})
    d.wait(lambda: shared(d)["find"]["n"] >= 1, 10, "Find to look through the page's items")
    d.ask("explorestate", clear=True)
    ejs(d, """(function(){var q={verb:'session-url',key:'claude',folder:'/nowhere'},k={verb:'park',zone:'Example'};
        [q,k].forEach(function(r){var b=document.createElement('button');b.dataset.act=JSON.stringify(r);b.textContent='x';document.body.appendChild(b);b.click()})})();0""")
    time.sleep(3)
    verbs = [m["act"]["verb"] for m in d.ask("explorestate", bridge=True)["bridge"] if "act" in m]
    assert verbs == ["session-url"], verbs


def case_a_graph_choice_made_on_the_page_is_read_in_the_explore_view(d, fx, base):
    """Fix round: the two web views are the app's, and the graph's display choices live in the page's storage. Set one on the page and read it in
    Explore's view: the docs say whichever this shows."""
    d.js("localStorage.setItem('garrick-graph-spin','off-from-the-page');0")
    explore_ready(d)
    got = ejs(d, "localStorage.getItem('garrick-graph-spin')")
    assert got == "off-from-the-page", "the view's storage is its own: %r" % got


SHARED_FIVE = ("explore keeps its zone, its preview, its open action and its count in its own view", "a request that changes a thread is refused in the explore view",
               "find started in one surface shows in each", "the counts are the same on the page, the menu, the panel and the icon",
               "one action's feedback is the same in the page and the view",
               "the explore view stays on its page, takes no find from it and offers a new session", "a graph choice made on the page is read in the explore view")
BEFORE_DIALOGS = "f27a9fab"      # the head of release-0.90.0 that run 2 started from: an app with no native dialogs
LAST_RELEASE = "v0.89.1"          # what the shared-state cases call the last release: its app, and its page_action.py


def case_the_last_releases_app_with_this_page_keeps_the_explore_card_and_find(d, fx, base):
    """S1, mixed: the last release's app, which says nothing of drawing Explore or sharing Find, on this page: the Overview keeps its Explore card
    with its graph, and the Find box finds as it did and tells the app nothing."""
    assert d.js("typeof window.GarrickExplore") == "undefined" and d.js("typeof window.GarrickShared") == "undefined"
    assert d.js("document.documentElement.classList.contains('appexplore')") is False
    assert d.js("(function(){var g=document.getElementById('graph');return !!g&&getComputedStyle(g).display!=='none'})()") is True, "the Explore card is gone"
    d.wait(lambda: d.js("typeof GarrickGraph==='object'&&!!GarrickGraph.cam&&GarrickGraph.cam.notes().length") or 0, 30, "the card's graph")
    assert d.js("getComputedStyle(document.getElementById('explore-go')).display") != "none"
    d.bridge(clear=True)
    d.js("(function(){var f=document.getElementById('tfind');f.value='kestle';f.dispatchEvent(new Event('input',{bubbles:true}))})();0")
    assert d.js("document.querySelectorAll('#tfound-list .sres').length") >= 1, "Find found nothing"
    assert not [m for m in d.bridge() if "shared" in m or "explore" in m], "the page told an app that does not share Find"


def case_this_app_with_the_last_releases_page_action_previews_a_note_in_explore(d, fx, base):
    """S1, mixed: this app with the last release's page_action.py: a note's preview in the Explore view reads the note, and nothing is lost."""
    script = fx.ws / "System" / "status" / "page_action.py"
    kept = script.read_text(encoding="utf-8")
    script.write_text(old_page_action(LAST_RELEASE), encoding="utf-8")
    try:
        explore_ready(d)
        note = json.loads(ejs(d, """(function(){var G=JSON.parse(document.getElementById('graph-data').textContent),z=GarrickGraph.place();
            var n=G.nodes.filter(function(x){return x.z===z&&x.m!=null&&G.pr[x.z]})[0];if(!n)return 'null';
            return JSON.stringify({path:G.pr[n.z]+'/'+n.m+'.md',title:n.n})})()"""))
        ejs(d, """(function(p,t){var h=document.createElement('div');h.innerHTML=GarrickNote.button(p,t);var b=h.firstChild;document.body.appendChild(b);b.click()})(%s,%s);0""" % (json.dumps(note["path"]), json.dumps(note["title"])))
        d.wait(lambda: (ejs(d, "var b=document.querySelector('dialog.nview[open] .nv-body');b?b.textContent.length:0") or 0) > 0, 90, "the preview to show the note")
    finally:
        end = time.time() + 60
        while time.time() < end and subprocess.run(["pgrep", "-f", str(script)], capture_output=True).returncode == 0:
            time.sleep(1)
        script.write_text(kept, encoding="utf-8")


for _live in (case_this_app_with_the_last_releases_page_action_ticks_natively,):
    _live.live = True

# ---- the dialogs the app draws (0.90.0, AppDialogs.swift) ----

COMMIT = "ab" * 20


def dialog_cards(d):
    """The `mg` of every card the page holds that its own dialogs would act on: [zone, project, thread, files, open, threads, layout]."""
    return json.loads(d.js("JSON.stringify([].map.call(document.querySelectorAll('[data-card]'),function(e){try{var c=JSON.parse(e.dataset.card);"
                           "return c.mg&&!c.held?c.mg:null}catch(x){return null}}).filter(Boolean))"))


def dialog_target(d, thread):
    """The card of a thread (thread=True) or of a project the dialogs can act on, as [zone, project, thread, ...]."""
    cards = [m for m in dialog_cards(d) if bool(m[2]) == thread]
    assert cards, "the fixture's page holds no %s card with dialog data" % ("thread" if thread else "project")
    return cards[0]


def dialog(d, do, **kw):
    return d.ask("dialog", **dict(kw, do=do))


# The page's own button for a dialog, as its card's menu draws it (the cards are drawn in a panel when asked for), pressed.
CLICK_MANAGE = ("function(m,k){var h=document.getElementById('case-manage');if(!h){h=document.createElement('div');h.id='case-manage';h.hidden=true;document.body.appendChild(h)}"
                "h.innerHTML=window.GarrickManage({mg:m});h.querySelector('[data-manage=\"'+k+'\"]').click()}")


def web_dialog(d, mg, kind, fill=None, go=False):
    """The page's own dialog for `kind`, opened as an app that does not draw it would: the dialog's text, and with `go` its request sent."""
    d.js("window.GarrickDialogs=[];0")
    d.js("(%s)(%s,%s);0" % (CLICK_MANAGE, json.dumps(mg), json.dumps(kind)))
    d.wait(lambda: d.js("!!document.getElementById('gmanage')"), 10, "the page's dialog")
    if fill:
        for k, v in fill.items():
            d.js("(function(){var i=document.getElementById(%s);i.value=%s;i.dispatchEvent(new Event('input',{bubbles:true}))})();0" % (json.dumps(k), json.dumps(v)))
    text = json.loads(d.js("JSON.stringify({title:document.querySelector('#gmanage h3').textContent,notes:[].map.call(document.querySelectorAll('#gmanage .mg-msg:not(.mg-dup)'),function(x){return x.textContent}).filter(Boolean),"
                           "items:[].map.call(document.querySelectorAll('#gmanage li'),function(x){return x.textContent})})"))
    if go:
        d.js("document.querySelector('#gmanage [data-go]').click();0")
    else:
        d.js("document.getElementById('gmanage').close();0")
    return text


def page_offers_no_undo(d):
    """The page keeps no Undo of its own for a change the app's dialog made: nothing stored for it, and no bar to press (a second undo of one commit)."""
    time.sleep(1.5)                                   # the reply reaches the page after the dialog
    stored = d.js("localStorage.getItem('garrick-undo')")
    bar = d.js("!!document.getElementById('mg-undo')")
    assert stored is None and bar is False, "the page offers its own Undo beside the dialog's: %r %r" % (stored, bar)


def without_op(q):
    q = dict(q)
    q.pop("op", None)
    return q


def case_the_apps_rename_shows_its_plan_before_it_writes_and_cancel_writes_nothing(d, fx, base):
    """The app draws Rename (the page draws none): it opens on the card's data, shows its plan on Review and has written nothing. Cancel, Escape and Back at each stage
    send nothing, and a name that changes nothing is refused in the page's words."""
    restore, log = recording_stand_in(fx, {"ok": True, "outcome": "saved", "say": "Renamed.", "commit": COMMIT})
    try:
        native_ready(d)
        assert d.js("window.GarrickDialogs") == ["rename", "move", "delete", "new-thread", "new-project", "layout"], d.js("window.GarrickDialogs")
        zone, project, thread = dialog_target(d, True)[:3]
        st = dialog(d, "open", kind="rename", zone=zone, project=project, thread=thread)
        assert st["open"] and st["stage"] == "form" and st["kind"] == "rename", st
        assert st["rows"][0] == "dialog: Rename " + thread, st["rows"]
        st = dialog(d, "review")                                   # the name is as it was: refused, in the page's words
        assert st["stage"] == "form" and st["message"] == "Give it a new name.", st
        dialog(d, "set", field="name", value=thread + " Two")
        st = dialog(d, "review")
        assert st["stage"] == "plan", st
        assert "  plan: Rename %s to %s Two." % (thread, thread) in st["rows"], st["rows"]
        assert "  plan: Its folder, its note and every link to it in %s follow, in one commit. The old name stays a heard name for it." % zone in st["rows"], st["rows"]
        assert requests_of(log) == [] and dialog(d, "sent")["requests"] == [], "a request left before the plan was confirmed"
        assert dialog(d, "back")["stage"] == "form"
        assert dialog(d, "review")["stage"] == "plan"
        assert dialog(d, "escape")["open"] is False                # Escape, with the plan on show
        assert dialog(d, "confirm")["open"] is False and dialog(d, "sent")["requests"] == [], "a closed dialog confirmed"
        dialog(d, "open", kind="rename", zone=zone, project=project, thread=thread)
        assert dialog(d, "cancel")["open"] is False                # Cancel, at the form
        dialog(d, "open", kind="rename", zone=zone, project=project, thread=thread)
        dialog(d, "set", field="name", value="Another")
        dialog(d, "review")
        assert dialog(d, "cancel")["open"] is False                # Cancel, at the plan
        time.sleep(2)
        assert requests_of(log) == [] and dialog(d, "sent")["requests"] == [], requests_of(log)
        # a project's own card renames the project, with no thread in the request
        zone, project = dialog_target(d, False)[:2]
        dialog(d, "open", kind="rename", zone=zone, project=project)
        dialog(d, "set", field="name", value=project + " Two")
        st = dialog(d, "review")
        assert st["stage"] == "plan" and "  plan: Rename %s to %s Two." % (project, project) in st["rows"], st
        dialog(d, "cancel")
        assert requests_of(log) == []
    finally:
        restore()


case_the_apps_rename_shows_its_plan_before_it_writes_and_cancel_writes_nothing.live = True


def case_the_apps_rename_sends_the_web_dialogs_request_once_and_undo_puts_it_back(d, fx, base):
    """Confirm sends exactly one request through the owner of what is in flight, the bytes the page's own dialog sends; a double confirm sends nothing more; the saved
    reply offers Undo, and Undo sends the page's undo request once. A refusal is shown in the reply's words and nothing else is sent."""
    restore, log = recording_stand_in(fx, {"ok": True, "outcome": "saved", "say": "Renamed.", "commit": COMMIT})
    try:
        native_ready(d)
        zone, project, thread = dialog_target(d, True)[:3]
        web = web_dialog(d, [zone, project, thread] + dialog_target(d, True)[3:], "rename", fill={"mg-name": thread + " Two"}, go=True)
        d.wait(lambda: len(requests_of(log)) == 1, 30, "the page's own request")
        time.sleep(3)
        wire = without_op(requests_of(log)[0])
        assert wire == {"verb": "rename", "zone": zone, "project": project, "thread": thread, "to": thread + " Two"}, wire
        d.js("window.GarrickDialogs=['rename'];0")
        wait_for_builds(fx)
        d.js("try{localStorage.removeItem('garrick-undo')}catch(e){};var u=document.getElementById('mg-undo');u&&u.remove();0")       # the page's own dialog stored its Undo; the app's is the one under test
        log.unlink()
        dialog(d, "open", kind="rename", zone=zone, project=project, thread=thread)
        dialog(d, "set", field="name", value=thread + " Two")
        dialog(d, "review")
        for _ in range(3):
            dialog(d, "confirm")                                   # a double click, and one more
        d.wait(lambda: len(requests_of(log)) >= 1, 30, "the request")
        time.sleep(2)
        sent = requests_of(log)
        assert len(sent) == 1 and without_op(sent[0]) == wire, sent
        st = d.ask("dialog", do="state")
        d.wait(lambda: d.ask("dialog", do="state")["stage"] == "done", 30, "the saved reply")
        st = d.ask("dialog", do="state")
        assert st["result"]["ok"] and st["result"]["undo"], st
        page_offers_no_undo(d)
        for _ in range(2):
            dialog(d, "undo")
        d.wait(lambda: len(requests_of(log)) >= 2, 30, "the undo request")
        time.sleep(2)
        sent = requests_of(log)
        assert len(sent) == 2 and without_op(sent[1]) == {"verb": "undo", "zone": zone, "commit": COMMIT}, sent
        dialog(d, "cancel")
    finally:
        restore()
    # a refusal: the dialog shows the reply's words and writes nothing more
    sentence = "A wall holds some material back from this project, so I have not used it. Nothing was written."
    restore, log = recording_stand_in(fx, {"ok": False, "outcome": "refused", "say": sentence})
    try:
        wait_for_builds(fx)
        dialog(d, "open", kind="rename", zone=zone, project=project, thread=thread)
        dialog(d, "set", field="name", value="Third")
        dialog(d, "review")
        dialog(d, "confirm")
        d.wait(lambda: d.ask("dialog", do="state")["stage"] == "done", 30, "the refusal")
        st = d.ask("dialog", do="state")
        assert st["result"]["ok"] is False and st["result"]["say"] == sentence and not st["result"]["undo"], st
        time.sleep(2)
        assert len(requests_of(log)) == 1, requests_of(log)
        dialog(d, "cancel")
    finally:
        restore()


case_the_apps_rename_sends_the_web_dialogs_request_once_and_undo_puts_it_back.live = True


def case_the_apps_rename_plan_says_what_the_pages_dialog_says_and_an_app_without_it_gets_the_page_dialog(d, fx, base):
    """The plan's title and sentence are the page dialog's, on the same card. A page told the app draws Rename opens no dialog of its own and tells the app; a page
    told nothing (an older app, a browser) opens its own, and tells the app nothing."""
    native_ready(d)
    mg = dialog_target(d, True)
    zone, project, thread = mg[:3]
    web = web_dialog(d, mg, "rename", fill={"mg-name": thread + " Two"})
    d.js("window.GarrickDialogs=['rename'];0")
    st = dialog(d, "open", kind="rename", zone=zone, project=project, thread=thread)
    dialog(d, "set", field="name", value=thread + " Two")
    st = dialog(d, "review")
    assert st["rows"][0] == "dialog: " + web["title"], (st["rows"], web)
    assert [r[len("  plan: "):] for r in st["rows"] if r.startswith("  plan: ")][1:] == web["notes"], (st["rows"], web)
    dialog(d, "cancel")
    # the card's own button, with the flag: the app is told, the page draws nothing
    click = "(function(){(%s)(%s,'rename');return !!document.getElementById('gmanage')})()" % (CLICK_MANAGE, json.dumps(mg))
    d.bridge(clear=True)
    assert d.js(click) is False, "the page drew a dialog the app draws"
    d.wait(lambda: any("dialog" in m for m in d.bridge()), 10, "the page to tell the app")
    sent = [m["dialog"] for m in d.bridge() if "dialog" in m]
    assert sent == [{"kind": "rename", "zone": zone, "project": project, "thread": thread}], sent
    d.wait(lambda: d.ask("dialog", do="state")["open"], 10, "the app's dialog")
    dialog(d, "cancel")
    # an app that does not say it draws Rename
    d.js("window.GarrickDialogs=undefined;0")
    d.bridge(clear=True)
    assert d.js(click) is True, "the page drew no dialog of its own"
    assert not [m for m in d.bridge() if "dialog" in m], d.bridge()
    d.js("document.getElementById('gmanage').close();0")


def case_this_app_with_the_last_releases_page_action_renames_and_undo_puts_it_back(d, fx, base):
    """This app with v0.89.1's page_action.py: the app's Rename is done by it, the folder has the new name, and Undo, the page's own request, puts the old one back."""
    script = fx.ws / "System" / "status" / "page_action.py"
    kept = script.read_text(encoding="utf-8")
    script.write_text(old_page_action(LAST_RELEASE), encoding="utf-8")
    try:
        native_ready(d)
        zone, project, thread = dialog_target(d, True)[:3]
        folder = fx.ws / "Zones" / zone / project / "Threads"
        assert (folder / thread).is_dir(), folder
        dialog(d, "open", kind="rename", zone=zone, project=project, thread=thread)
        dialog(d, "set", field="name", value=thread + " Two")
        dialog(d, "review")
        dialog(d, "confirm")
        d.wait(lambda: d.ask("dialog", do="state")["stage"] == "done", 120, "the reply")
        st = d.ask("dialog", do="state")
        assert st["result"]["ok"] and st["result"]["undo"], st
        assert (folder / (thread + " Two")).is_dir() and not (folder / thread).is_dir(), sorted(p.name for p in folder.iterdir())
        dialog(d, "undo")
        d.wait(lambda: (folder / thread).is_dir() and not (folder / (thread + " Two")).is_dir(), 120, "the old name back")
        dialog(d, "cancel")
    finally:
        end = time.time() + 60
        while time.time() < end and subprocess.run(["pgrep", "-f", str(script)], capture_output=True).returncode == 0:
            time.sleep(1)
        script.write_text(kept, encoding="utf-8")


case_this_app_with_the_last_releases_page_action_renames_and_undo_puts_it_back.live = True


def case_an_older_app_with_this_page_keeps_every_dialog_usable_from_the_page(d, fx, base):
    """An app that does not say it draws the dialogs (the last release's, and the one before this run's): the card's button opens the page's own Rename, and its request,
    sent once, is the bytes the app that draws it sends. Nothing is told to an app that does not know the message."""
    restore, log = recording_stand_in(fx, {"ok": True, "outcome": "saved", "say": "Renamed.", "commit": COMMIT})
    try:
        d.wait(lambda: d.js("document.readyState") == "complete", 30, "the page")
        assert d.js("typeof window.GarrickDialogs") == "undefined", "the older app says it draws dialogs"
        mg = dialog_target_page(d)
        zone, project, thread = mg[:3]
        d.bridge(clear=True)
        web_dialog(d, mg, "rename", fill={"mg-name": thread + " Two"}, go=True)
        # An older build runs the page_action.py that came with it, not this workspace's stand-in, so what it was sent is read at the bridge,
        # and that the change was done by the folder.
        want = {"verb": "rename", "zone": zone, "project": project, "thread": thread, "to": thread + " Two"}
        d.wait(lambda: [m for m in d.bridge() if isinstance(m.get("act"), dict) and m["act"].get("verb") == "rename"], 30, "the page's own request")
        sent = [without_op(m["act"]) for m in d.bridge() if isinstance(m.get("act"), dict) and m["act"].get("verb") == "rename"]
        assert sent == [want], sent
        folder = fx.ws / "Zones" / zone / project / "Threads"
        d.wait(lambda: (folder / (thread + " Two")).is_dir(), 90, "the older app to do the rename")
        assert not [m for m in d.bridge() if "dialog" in m], d.bridge()
    finally:
        restore()


case_an_older_app_with_this_page_keeps_every_dialog_usable_from_the_page.live = True


def dialog_target_page(d):
    """dialog_target for an app that has no dialog command: the same cards, read from the page."""
    cards = json.loads(d.js("JSON.stringify([].map.call(document.querySelectorAll('[data-card]'),function(e){try{var c=JSON.parse(e.dataset.card);"
                            "return c.mg&&!c.held&&c.mg[2]?c.mg:null}catch(x){return null}}).filter(Boolean))"))
    assert cards, "no thread card with dialog data"
    return cards[0]


# What each dialog sends, as the page's own sends it (status.py's MANAGE_JS), against what the app's dialog is typed with.
def dialog_kinds(d):
    """For each dialog kind: how to open it on the fixture, what to type, the plan's first line, the request the page's dialog sends, and how the page's dialog is filled."""
    th = dialog_target(d, True)
    pr = dialog_target(d, False)
    zone, project, thread = th[:3]
    zones = json.loads(d.js(MANAGE_READ))
    mine = zones["zones"][zone]["projects"]
    return {
        "move": dict(open=dict(zone=zone, project=project, thread=thread), mg=th, type={"project": [p for p in mine if p != project][0]}, web={"mg-project": [p for p in mine if p != project][0]},
                     request={"verb": "move", "zone": zone, "project": project, "thread": thread, "to": [p for p in mine if p != project][0]},
                     plan="Move %s to %s." % (thread, [p for p in mine if p != project][0]), undo=True),
        "new-thread": dict(open=dict(zone=pr[0], project=pr[1], thread=""), mg=pr, type={"name": "Fresh thread"}, web={"mg-name": "Fresh thread"},
                           request={"verb": "new-thread", "zone": zone, "project": pr[1], "name": "Fresh thread"},
                           plan="Make the thread Fresh thread in %s, in %s." % (pr[1], pr[0]), undo=False, project=pr),
        "new-project": dict(open=dict(zone="", project="", thread=""), mg=None, type={"name": "Fresh project", "thread": "First"}, web={"mg-name": "Fresh project", "mg-thread": "First"},
                            request={"verb": "new-project", "zone": zones["place"], "name": "Fresh project", "thread": "First"},
                            plan="Make the project Fresh project in %s, as one job." % zones["place"], undo=False),
        "delete": dict(open=dict(zone=zone, project=project, thread=thread), mg=th, type={}, web={},
                       request={"verb": "delete", "zone": zone, "project": project, "thread": thread, "confirm": thread},
                       plan="Deleting %s removes:" % thread, undo=True),
    }


MANAGE_READ = "(function(){return window.GarrickManageRead('','','')})()"


def case_each_dialog_shows_its_plan_before_it_writes_and_cancel_writes_nothing(d, fx, base):
    """For move, delete, new thread and new project: the app's dialog opens on the page's data, shows its plan (the page dialog's words) before any request leaves, and
    Cancel, Escape and Back at each stage send nothing; a form the page's dialog would refuse is refused in its words."""
    restore, log = recording_stand_in(fx, {"ok": True, "outcome": "saved", "say": "Done.", "commit": COMMIT})
    try:
        native_ready(d)
        kinds = dialog_kinds(d)
        for kind in NATIVE_KINDS:
            spec = kinds[kind]
            st = dialog(d, "open", kind=kind, **spec["open"])
            assert st["open"] and st["kind"] == kind, (kind, st)
            if kind != "delete":                                    # a delete opens at its plan, with the list of what goes
                assert st["stage"] == "form", (kind, st)
                for k, v in spec["type"].items():
                    dialog(d, "set", field=k, value=v)
                assert dialog(d, "escape")["open"] is False
                st = dialog(d, "open", kind=kind, **spec["open"])
                for k, v in spec["type"].items():
                    dialog(d, "set", field=k, value=v)
                st = dialog(d, "review")
            assert st["stage"] == "plan", (kind, st)
            assert "  plan: " + spec["plan"] in st["rows"], (kind, st["rows"])
            assert requests_of(log) == [] and dialog(d, "sent")["requests"] == [], "%s: a request left before the plan was confirmed" % kind
            assert dialog(d, "escape")["open"] is False
            dialog(d, "open", kind=kind, **spec["open"])
            if kind != "delete":
                for k, v in spec["type"].items():
                    dialog(d, "set", field=k, value=v)
                dialog(d, "review")
                assert dialog(d, "back")["stage"] == "form"
                dialog(d, "review")
            assert dialog(d, "cancel")["open"] is False
            assert dialog(d, "confirm")["open"] is False
        time.sleep(2)
        assert requests_of(log) == [] and dialog(d, "sent")["requests"] == [], requests_of(log)
        # the page's own refusals, in its words
        if "new-thread" in NATIVE_KINDS:
            dialog(d, "open", kind="new-thread", **dict(kinds["new-thread"]["open"], project=""))
            st = dialog(d, "review")
            assert st["stage"] == "form" and st["message"] == "Pick a project and give the thread a name.", st
            dialog(d, "cancel")
        if "new-project" in NATIVE_KINDS:
            dialog(d, "open", kind="new-project", **kinds["new-project"]["open"])
            st = dialog(d, "review")
            assert st["stage"] == "form" and st["message"] == "A project needs a name.", st
            dialog(d, "cancel")
        if "move" in NATIVE_KINDS:
            dialog(d, "open", kind="move", **kinds["move"]["open"])
            dialog(d, "set", field="project", value="")
            st = dialog(d, "review")
            assert st["stage"] == "form" and st["message"] == "Pick a project.", st
            dialog(d, "cancel")
        assert requests_of(log) == []
    finally:
        restore()


case_each_dialog_shows_its_plan_before_it_writes_and_cancel_writes_nothing.live = True


def case_each_dialog_sends_the_web_dialogs_request_once(d, fx, base):
    """For move, delete, new thread and new project: Confirm sends exactly one request, the bytes the page's own dialog sends; a double confirm sends nothing more;
    a saved reply that names its commit offers Undo where the page's dialog has one, and a refusal is shown in the reply's words."""
    restore, log = recording_stand_in(fx, {"ok": True, "outcome": "saved", "say": "Done.", "commit": COMMIT})
    try:
        native_ready(d)
        kinds = dialog_kinds(d)
        for kind in NATIVE_KINDS:
            spec = kinds[kind]
            log.unlink(missing_ok=True)
            d.js("window.GarrickDialogs=[];0")
            web = web_dialog(d, spec["mg"], kind if kind != "new-project" else "new-project", fill=spec["web"], go=True) if spec["mg"] else web_new_project(d, spec["web"])
            d.wait(lambda: len(requests_of(log)) == 1, 30, "the page's own %s request" % kind)
            time.sleep(1.5)
            wire = without_op(requests_of(log)[0])
            assert wire == spec["request"], (kind, wire, spec["request"])
            wait_for_builds(fx)
            d.js("window.GarrickDialogs=%s;0" % json.dumps(NATIVE_KINDS))
            d.js("try{localStorage.removeItem('garrick-undo')}catch(e){};var u=document.getElementById('mg-undo');u&&u.remove();0")
            log.unlink()
            dialog(d, "open", kind=kind, **spec["open"])
            for k, v in spec["type"].items():
                dialog(d, "set", field=k, value=v)
            if kind != "delete":
                dialog(d, "review")
            for _ in range(3):
                dialog(d, "confirm")
            try:
                d.wait(lambda: len(requests_of(log)) >= 1, 30, "the %s request" % kind)
            except AssertionError:
                raise AssertionError("no %s request left: dialog %r, sent %r" % (kind, d.ask("dialog", do="state"), dialog(d, "sent")["requests"]))
            time.sleep(1.5)
            sent = requests_of(log)
            assert len(sent) == 1 and without_op(sent[0]) == spec["request"], (kind, sent)
            d.wait(lambda: d.ask("dialog", do="state")["stage"] == "done", 30, "the saved reply")
            st = d.ask("dialog", do="state")
            assert st["result"]["ok"] and bool(st["result"]["undo"]) == spec["undo"], (kind, st)
            page_offers_no_undo(d)
            if spec["undo"]:
                dialog(d, "undo")
                dialog(d, "undo")
                d.wait(lambda: len(requests_of(log)) >= 2, 30, "the undo request")
                time.sleep(1.5)
                sent = requests_of(log)
                assert len(sent) == 2 and without_op(sent[1]) == {"verb": "undo", "zone": spec["request"]["zone"], "commit": COMMIT}, (kind, sent)
                page_offers_no_undo(d)
            dialog(d, "cancel")
            wait_for_builds(fx)
    finally:
        restore()
    sentence = "A wall holds some material back from this project, so I have not used it. Nothing was written."
    restore, log = recording_stand_in(fx, {"ok": False, "outcome": "refused", "say": sentence})
    try:
        for kind in NATIVE_KINDS:
            spec = kinds[kind]
            log.unlink(missing_ok=True)
            dialog(d, "open", kind=kind, **spec["open"])
            for k, v in spec["type"].items():
                dialog(d, "set", field=k, value=v)
            if kind != "delete":
                dialog(d, "review")
            dialog(d, "confirm")
            d.wait(lambda: d.ask("dialog", do="state")["stage"] == "done", 30, "the %s refusal" % kind)
            st = d.ask("dialog", do="state")
            assert st["result"]["ok"] is False and st["result"]["say"] == sentence and not st["result"]["undo"], (kind, st)
            time.sleep(1.5)
            assert len(requests_of(log)) == 1, (kind, requests_of(log))
            dialog(d, "cancel")
    finally:
        restore()


case_each_dialog_sends_the_web_dialogs_request_once.live = True


def web_new_project(d, fill):
    d.js("window.GarrickDialogs=[];0")
    d.js("document.querySelector('button[data-manage=\"new-project\"]').click();0")
    d.wait(lambda: d.js("!!document.getElementById('gmanage')"), 10, "the page's dialog")
    for k, v in fill.items():
        d.js("(function(){var i=document.getElementById(%s);i.value=%s;i.dispatchEvent(new Event('input',{bubbles:true}))})();0" % (json.dumps(k), json.dumps(v)))
    d.js("document.querySelector('#gmanage [data-go]').click();0")


NATIVE_KINDS = ["move", "delete", "new-thread", "new-project"]      # the kinds this run has made native, in order; each commit adds its own


def layout_card(d):
    """A project card that offers a change of layout: its mg and the way (split or join)."""
    for m in dialog_cards(d):
        if not m[2] and len(m) > 6 and m[6]:
            return m, ("split" if "split" in m[6] else "join")
    raise Cannot("the fixture's page holds no project that offers a change of layout")


LAYOUT_PLAN = {"what": "Split the project into separate jobs", "moves": [["Papers/Notes.md", "Threads/First/Notes.md"]], "left": [["Papers/Loose.md", "no thread named in it"]], "threads": ["First"],
               "resume_block": True, "opens_resume": False, "next_actions": [], "resume_from": ""}


def layout_stand_in(fx):
    """A script in page_action.py's place for the layout dialog: a request that is the look is answered with a plan, and the change and the undo with their
    sentences; every request is written to requests.jsonl. The real script believes a layout request only from the installed app's identity, never a scratch build's."""
    log = fx.base / "requests.jsonl"
    log.unlink(missing_ok=True)
    script = fx.ws / "System" / "status" / "page_action.py"
    original = script.read_text(encoding="utf-8")
    script.write_text("import json, sys\nraw = sys.stdin.read()\nq = json.loads(raw or '{}')\nif q.get('verb') == 'operations':\n    print(json.dumps({'ok': True, 'durable': False}))\n"
                      "else:\n    open(%r, 'a').write(raw + '\\n')\n    if q.get('check'):\n        print(json.dumps({'ok': True, 'say': 'It would move one file.', 'plan': %r}))\n"
                      "    elif q.get('verb') == 'undo':\n        print(json.dumps({'ok': True, 'outcome': 'saved', 'say': 'Undone.'}))\n"
                      "    else:\n        print(json.dumps({'ok': True, 'outcome': 'saved', 'say': 'Split the project into separate jobs.\\nChanged in commit %s.'}))\n"
                      % (str(log), LAYOUT_PLAN, COMMIT), encoding="utf-8")

    def restore():
        end = time.time() + 90
        while time.time() < end and subprocess.run(["pgrep", "-f", str(script)], capture_output=True).returncode == 0:
            time.sleep(1)
        script.write_text(original, encoding="utf-8")
    return restore, log


def case_the_apps_layout_dialog_asks_for_its_plan_first_and_changes_the_project_only_on_its_confirm(d, fx, base):
    """Split or Join from a project's card: the app asks for the plan (a request that writes nothing), shows what moves and what is left, and Cancel sends nothing more.
    Confirm then sends the change once, the result says it was committed, and Undo sends the page's own request."""
    restore, log = layout_stand_in(fx)
    try:
        native_ready(d)
        mg, way = layout_card(d)
        zone, project = mg[0], mg[1]
        key = "heading" if way == "split" else "join"
        st = dialog(d, "open", kind="layout", zone=zone, project=project, layout=way)
        assert st["open"] and st["kind"] == "layout", st
        try:
            d.wait(lambda: d.ask("dialog", do="state")["stage"] == "plan", 60, "the plan")
        except AssertionError:
            raise AssertionError("no plan: %r %r" % (d.ask("dialog", do="state"), dialog(d, "sent")))
        st = d.ask("dialog", do="state")
        look = {"verb": "layout", "zone": zone, "project": project, key: True, "check": True, "plan": True}
        assert [without_op(q) for q in dialog(d, "sent")["requests"]] == [look], dialog(d, "sent")
        assert "  plan: Split the project into separate jobs." in st["rows"] and "  item: Notes.md to First" in st["rows"] and "  item: Loose.md (no thread named in it)" in st["rows"], st["rows"]
        assert [without_op(q) for q in requests_of(log)] == [look]
        assert dialog(d, "cancel")["open"] is False and dialog(d, "confirm")["open"] is False
        time.sleep(1.5)
        assert len(requests_of(log)) == 1, "a closed dialog sent a change"
        dialog(d, "open", kind="layout", zone=zone, project=project, layout=way)
        d.wait(lambda: d.ask("dialog", do="state")["stage"] == "plan", 60, "the plan, again")
        for _ in range(3):
            dialog(d, "confirm")
        d.wait(lambda: d.ask("dialog", do="state")["stage"] == "done", 120, "the change")
        st = d.ask("dialog", do="state")
        assert st["result"]["ok"] and st["result"]["say"] == "Split the project into separate jobs. It was committed." and st["result"]["undo"], st
        page_offers_no_undo(d)
        time.sleep(1.5)
        changes = [without_op(q) for q in requests_of(log) if not q.get("check")]
        assert changes == [{"verb": "layout", "zone": zone, "project": project, key: True}], changes
        dialog(d, "undo")
        dialog(d, "undo")
        d.wait(lambda: [q for q in requests_of(log) if q.get("verb") == "undo"], 60, "the undo")
        time.sleep(1.5)
        assert [without_op(q) for q in requests_of(log) if q.get("verb") == "undo"] == [{"verb": "undo", "zone": zone, "commit": COMMIT}], requests_of(log)
        page_offers_no_undo(d)
        dialog(d, "cancel")
    finally:
        restore()


case_the_apps_layout_dialog_asks_for_its_plan_first_and_changes_the_project_only_on_its_confirm.live = True


def case_a_held_return_confirms_nothing_and_a_page_message_does_not_replace_a_dialog(d, fx, base):
    """A plan that writes has no default key but Delete's, which is Cancel (as the page focuses Cancel); Review is the form's default; and a `dialog` message from the
    page while a dialog is open changes nothing: the dialog on show stays, at its stage."""
    restore, log = recording_stand_in(fx, {"ok": True, "outcome": "saved", "say": "Done.", "commit": COMMIT})
    try:
        native_ready(d)
        zone, project, thread = dialog_target(d, True)[:3]
        st = dialog(d, "open", kind="rename", zone=zone, project=project, thread=thread)
        assert st["default"] == "Review", st
        dialog(d, "set", field="name", value=thread + " Two")
        st = dialog(d, "review")
        assert st["stage"] == "plan" and st["default"] == "", st            # Return confirms nothing on a rename plan
        shown = st["shown"]
        st = dialog(d, "frompage", kind="delete", zone=zone, project=project, thread=thread)
        assert st["kind"] == "rename" and st["stage"] == "plan" and st["shown"] == shown, st      # the page cannot put a Delete under a held key
        dialog(d, "cancel")
        st = dialog(d, "open", kind="delete", zone=zone, project=project, thread=thread)
        assert st["stage"] == "plan" and st["default"] == "Cancel", st       # a thread's Delete opens at its plan, and Return cancels
        dialog(d, "cancel")
        st = dialog(d, "frompage", kind="move", zone=zone, project=project, thread=thread)       # with none open the page's message opens one
        assert st["open"] and st["kind"] == "move", st
        dialog(d, "cancel")
        time.sleep(1.5)
        assert requests_of(log) == [] and dialog(d, "sent")["requests"] == [], "a key or a message wrote"
    finally:
        restore()


case_a_held_return_confirms_nothing_and_a_page_message_does_not_replace_a_dialog.live = True


# G1 (0.90.1): the Overview is one surface. The window at 1400 by 900 points on a workspace of 70 pieces of work, 17 needs and threads in three zones
# (tools/app_seed_overview.py). The measures come from the window's views (the drive's `viewtree`) and from the page's own document, never from pixels;
# the picture is kept for a person to look at. A measure that cannot be read fails the case: it never passes on a guess.
G1_SHOT = {"path": None}          # where the case saves the window's picture (--g1-shot); a temporary file when it is not named
G1_NEEDS = 17
G1_WORK = 70
OVERVIEW_CARDS = ("(function(){var out=[];[].forEach.call(document.querySelectorAll('#tab-overview details.card'),function(c){"
                  "var vis=c.getClientRects().length>0&&getComputedStyle(c).visibility!=='hidden'&&!c.closest('[hidden]');"
                  "var g=function(q){var e=c.querySelector(q);return !!e&&e.getClientRects().length>0&&getComputedStyle(e).visibility!=='hidden'};"
                  "out.push({id:c.id,shown:vis,grip:g('.tools .grip'),move:g('.tools .totab'),hide:g('.tools .hide')})});"
                  "return JSON.stringify({tab:document.documentElement.getAttribute('data-tab')||'overview',cards:out,"
                  "bar:(function(){var b=document.querySelector('header.bar');return !!b&&b.getClientRects().length>0})(),"
                  "needs:document.querySelectorAll('#waiting-now .wneed').length,"
                  "work:(function(){var m=document.querySelector('#your-work .meta');return m?m.textContent:''})()})})()")
NAMED_CARDS = ("waiting-now", "your-work", "threads")


def clear_layout(d):
    """The web view keeps a card's place and what was hidden in its own storage, which a scratch app shares from one run to the next (it is kept by the
    app's identifier). A case that reads the cards as the build wrote them starts from none, and one that changes them puts none back."""
    if d.js("localStorage.getItem('garrick-status-layout')") is None:
        return
    before = d.loads()
    d.js("localStorage.removeItem('garrick-status-layout');location.reload();0")
    d.wait(lambda: d.loads() == before + 1, 30, "the page to load again")
    d.wait(lambda: d.js("document.readyState") == "complete", 30, "the page")
    time.sleep(1.0)


def tree_of(d):
    t = d.ask("viewtree")
    if t.get("error") or not t.get("nodes"):
        raise AssertionError("the app gave no view tree (%s)" % (t.get("error") or "no nodes"))
    return t


def tree_measures(t):
    """What the window's views say, as numbers, from the drive's `viewtree` answer: the scroll areas, the web view's box against the tab row and the
    window, the height of the lists' box, and every other visible view that lies over the web view. Pure: tests feed it a tree of their own."""
    nodes = t["nodes"]
    shown = lambda n: not n["hidden"] and n["width"] > 0.5 and n["height"] > 0.5      # noqa: E731
    role = lambda r: [n for n in nodes if n["role"] == r]                              # noqa: E731
    web, tab, lists = role("web"), role("tabrow"), role("lists")
    out = {"window": [t["width"], t["height"]], "scrolls": [(n["class"], round(n["top"]), round(n["height"])) for n in nodes if n["scroll"] and shown(n) and n.get("ident") != "overview-scroll"],
           "web": None, "webbox": None, "tabrow": None, "gap": None, "lists": None, "overlaps": [],
           "head": None, "nativescroll": 0, "nativebox": None, "graphs": [], "webs": [], "ax": t.get("ax") or []}
    # G2 (0.91.0): the native Overview, the app's head and the graph card are found by the accessibility identifiers the app gives them, so the same read
    # works on an older app (which has none: nothing is found, and the page's reading stands).
    ident = lambda n: n.get("ident", "")                                                # noqa: E731
    heads = [n for n in nodes if ident(n) == "app-head" and shown(n)]
    if heads:
        out["head"] = (round(heads[0]["top"], 1), round(heads[0]["top"] + heads[0]["height"], 1))
    natives = [n for n in nodes if ident(n) == "overview-scroll" and shown(n)]
    out["nativescroll"] = len(natives)
    out["heads"] = len(heads)
    out["strays"], out["hosts"] = [], []
    if natives:
        n = natives[0]
        out["nativebox"] = (round(n["top"], 1), round(n["top"] + n["height"], 1), round(n["left"], 1), round(n["left"] + n["width"], 1))
        # M2 (0.91.0 review): any other shown view over the native Overview. Its own ancestors and what it holds are not "other"; the head, the tab row, the
        # web views and the graph card's are named elsewhere. The hosting view the cards sit in is read for the check that the cards lie inside it.
        at = nodes.index(n)
        ancestors, depth = set(), n["depth"]
        for k in range(at - 1, -1, -1):
            if nodes[k]["depth"] < depth:
                ancestors.add(k)
                depth = nodes[k]["depth"]
        end = at + 1
        while end < len(nodes) and nodes[end]["depth"] > n["depth"]:
            end += 1
        for k in range(at + 1, end):
            v = nodes[k]
            if v["class"] == "_PlatformDraggingDestinationView" and shown(v):          # the AppKit view SwiftUI makes around each card: the window's own box of it
                out["hosts"].append((round(v["top"], 1), round(v["top"] + v["height"], 1), round(v["left"], 1), round(v["left"] + v["width"], 1)))
        for k, v in enumerate(nodes):
            if k == at or k in ancestors or at < k < end or v["depth"] == 0 or not shown(v) or v["scroll"]:
                continue
            if ident(v) in ("app-head", "overview-graph") or v["role"] in ("web", "tabrow") or v["class"] in ("WKWebView", "CardWebView"):
                continue
            across = min(v["top"] + v["height"], n["top"] + n["height"]) - max(v["top"], n["top"])
            along = min(v["left"] + v["width"], n["left"] + n["width"]) - max(v["left"], n["left"])
            if across > 1.0 and along > 1.0:
                out["strays"].append((v["class"], v["role"], round(v["top"]), round(v["left"]), round(v["width"]), round(v["height"])))
    for n in nodes:
        if n["class"] in ("WKWebView", "CardWebView") and n["role"] != "web" and shown(n):
            box = (round(n["top"], 1), round(n["top"] + n["height"], 1), round(n["left"], 1), round(n["left"] + n["width"], 1))
            (out["graphs"] if ident(n) == "overview-graph" else out["webs"]).append(box)
    out["webshown"] = bool(web and shown(web[0]))
    if web and shown(web[0]):
        w = web[0]
        out["web"] = (round(w["top"], 1), round(w["height"], 1))
        out["webbox"] = (round(w["top"], 1), round(w["top"] + w["height"], 1), round(w["left"], 1), round(w["left"] + w["width"], 1))      # top, bottom, left, right
        for n in nodes:
            if n is w or n["depth"] == 0 or n["role"] == "web" or not shown(n) or ident(n) in ("app-head", "overview-graph"):
                continue
            across = min(n["top"] + n["height"], w["top"] + w["height"]) - max(n["top"], w["top"])
            along = min(n["left"] + n["width"], w["left"] + w["width"]) - max(n["left"], w["left"])
            if across > 1.0 and along > 1.0:
                out["overlaps"].append((n["class"], n["role"], round(n["top"]), round(n["left"]), round(n["width"]), round(n["height"])))
    if tab and shown(tab[0]):
        out["tabrow"] = (round(tab[0]["top"], 1), round(tab[0]["top"] + tab[0]["height"], 1))
    if out["web"] and out["tabrow"]:
        out["gap"] = round(out["web"][0] - (out["head"][1] if out["head"] else out["tabrow"][1]), 1)
    out["lists"] = round(lists[0]["height"], 1) if lists and shown(lists[0]) else 0
    return out


def ax_cards(m):
    """{card id: {"box": (top, bottom, left, right), "grip": bool, "move": bool, "hide": bool}} for the cards the native Overview draws, from the
    accessibility elements of its hosted views: a card is `overview-card-<id>`, and its parts `overview-grip-<id>`, `overview-move-<id>` and
    `overview-hide-<id>`. A part counts when it lies inside its card's box. Pure."""
    found = {}
    for e in m.get("ax") or []:
        ident = e.get("ident", "")
        if e.get("width", 0) <= 0.5 or e.get("height", 0) <= 0.5:
            continue
        for kind in ("card", "grip", "move", "hide", "content"):
            if ident.startswith("overview-%s-" % kind):
                found.setdefault(ident[len("overview-%s-" % kind):], {})[kind] = e
    out = {}
    for cid, parts in found.items():
        card = parts.get("card")
        if card is None:
            continue
        box = (card["top"], card["top"] + card["height"], card["left"], card["left"] + card["width"])

        def inside(e, box=box):
            return e is not None and e["top"] >= box[0] - 1.0 and e["top"] + e["height"] <= box[1] + 1.0 and e["left"] >= box[2] - 1.0 and e["left"] + e["width"] <= box[3] + 1.0
        out[cid] = {"box": tuple(round(v, 1) for v in box), "grip": inside(parts.get("grip")), "move": inside(parts.get("move")), "hide": inside(parts.get("hide"))}
        content = parts.get("content")
        if content is not None:
            out[cid]["content"] = (round(content["left"], 1), round(content["left"] + content["width"], 1))
    return out


def card_showings(page, st, lists_height):
    """{card id: how many times it is shown}: once for the page's own card when it is displayed, once more for the app's list of the same card when the
    app draws one in the window (its model says so and its box is on the window)."""
    native = {"waiting-now": bool(st.get("needsDrawn")), "your-work": bool(st.get("enabled")) and st.get("rows", 0) > 0, "threads": bool(st.get("threadsDrawn", st.get("threads")))}
    if st.get("enabled") is not True or not lists_height:
        native = {k: False for k in native}      # a list that is not on the window is not a showing, whatever the model holds
    return {c["id"]: (1 if c["shown"] else 0) + (1 if native.get(c["id"]) else 0) for c in page["cards"]}, native


def overview_measures(d):
    """What the window holds on the Overview, as numbers: the scroll areas, the web view against the tab row and the window, the cards' showings and their grips.
    The page's cards count only while the page is on the window (0.91.0: a native Overview has no page under it); the native cards come from the accessibility
    read of the app's own views, and the 0.90.0 lists from the drive's `worklist` (an app that has none says so)."""
    out = tree_measures(tree_of(d))
    out["page"] = json.loads(d.js(OVERVIEW_CARDS))
    if out["nativescroll"] or not out["webshown"]:
        for c in out["page"]["cards"]:
            c["shown"] = False
    st = d.ask("worklist")
    if st.get("error"):
        st = {}
    out["showings"], out["native"] = card_showings(out["page"], st, out["lists"])
    if out["nativescroll"]:
        out["treeax"] = out["ax"]                         # what the accessibility walk of the window's views says (viewtree)
        said = d.ask("overview")
        out["ax"] = said.get("frames") or []        # what the app says its cards' frames are (SwiftUI geometry)
        out["visible"] = said.get("visible")
        out["places"] = said.get("places")
    out["axcards"] = ax_cards(out)
    if out["nativescroll"]:
        out["showings"], out["native"] = {}, {}          # the app's own cards are counted from what its views say, below, and nothing else
        out["natives"] = {"rows": st.get("rows")}
    for cid, c in out["axcards"].items():
        out["showings"][cid] = out["showings"].get(cid, 0) + 1
    out["nativecount"] = len([1 for _ in out["axcards"]])
    out["state"] = {"enabled": st.get("enabled"), "shown": st.get("shown"), "listsOn": st.get("listsOn")}
    return out


G1_SIZE = (1400, 900)
G2_SIZES = ((1400, 900), (2560, 1440))        # G2 (0.91.0): the Overview is measured at both, with the graph card on and off (E1)


def one_surface_faults(m, size=G1_SIZE, require_native=False):
    """The faults of a window that should be one surface. Two kinds of window pass: the page's (a web view from the tab row, or the head, down to the
    window's bottom, no other scroll area), and the native Overview (one scroll area of the app's own, the main web view hidden, the graph card's web
    view counted as a card). A reading that is missing is a fault. `require_native` (0.91.0 and later) makes the page's own Overview a fault too."""
    faults = []
    native = m.get("nativescroll", 0)
    if require_native and not native:
        faults.append("the app draws no native Overview: the page's own is on the window")
    if abs(m["window"][0] - size[0]) > 1.0 or abs(m["window"][1] - size[1]) > 1.0:
        faults.append("the window's content is %s points, not %d by %d" % (m["window"], size[0], size[1]))
    if m["tabrow"] is None:
        faults.append("the tab row is not in the window's view tree")
    ref = m["head"][1] if m.get("head") else (m["tabrow"][1] if m["tabrow"] else None)
    if native and not m.get("head"):
        faults.append("the native Overview has no app head over it")
    if m.get("head") and m["tabrow"] and abs(m["head"][0] - m["tabrow"][1]) > 1.0:
        faults.append("the head's top is %s, not the tab row's bottom %s" % (m["head"][0], m["tabrow"][1]))
    if native:
        others = [s for s in m["scrolls"] if not (s[1] == round(m["nativebox"][0]) and s[2] == round(m["nativebox"][1] - m["nativebox"][0]))]
        if native > 1:
            faults.append("%d native Overview scroll areas, not one" % native)
        if m.get("heads", 1 if m.get("head") else 0) != 1:
            faults.append("the window holds %d app heads, not one" % m.get("heads", 0))
        if m["page"].get("bar"):
            faults.append("the page's own head is shown beside the app's")
        # H2 and M1 (0.91.0 review): a card's reported frame is checked against the window's own views, the AppKit view around it, so a card that is reported and
        # not drawn there is a fault, and one drawn twice (two views with one box) is too.
        for cid, c in sorted((m.get("axcards") or {}).items()):
            if not any(all(abs(a - b) <= 1.5 for a, b in zip(c["box"], h)) for h in m.get("hosts") or []):
                faults.append("the card %s is reported at %s and no view of the window is there" % (cid, c["box"]))
        # A view of the window that holds no reported card and is none (a stack's drop target holds the cards it stacks; a card's own is the card's box) is a card
        # the app reports once and draws twice. A card the layout lists twice is the same fault, from the model.
        boxes = [c["box"] for c in (m.get("axcards") or {}).values()]
        near = lambda a, b: all(abs(x - y) <= 1.5 for x, y in zip(a, b))              # noqa: E731
        within = lambda a, b: a[0] <= b[0] + 1.5 and a[1] >= b[1] - 1.5 and a[2] <= b[2] + 1.5 and a[3] >= b[3] - 1.5      # noqa: E731
        for h in m.get("hosts") or []:
            if not any(near(h, b) or within(h, b) for b in boxes):
                faults.append("a view of the window at %s is a card the app does not report: a card drawn twice" % (h,))
        counts = {}
        for place in (m.get("places") or {}).values():
            for cid in place:
                counts[cid] = counts.get(cid, 0) + 1
        for cid, n in sorted(counts.items()):
            if n > 1:
                faults.append("the layout puts the card %s in %d places: a card drawn twice" % (cid, n))
        if m.get("strays"):
            faults.append("%d other view%s lie%s over the native Overview: %s" % (len(m["strays"]), "" if len(m["strays"]) == 1 else "s", "s" if len(m["strays"]) == 1 else "", m["strays"][:3]))
        if others:
            faults.append("%d scroll area%s besides the Overview's own: %s" % (len(others), "" if len(others) == 1 else "s", others))
        if m["web"] is not None:
            faults.append("the page's web view is on the window under or over the native Overview (top/height %s)" % (m["web"],))
        if m.get("webs"):
            faults.append("%d web view%s other than the graph card on the window: %s" % (len(m["webs"]), "" if len(m["webs"]) == 1 else "s", m["webs"][:3]))
        top, bottom, left, right = m["nativebox"]
        if ref is not None and abs(top - ref) > 1.0:
            faults.append("the Overview's top is %s points from the %s's bottom (%s against %s)" % (round(top - ref, 1), "head" if m.get("head") else "tab row", top, ref))
        if abs(bottom - m["window"][1]) > 1.0:
            faults.append("the Overview's bottom is %s, not the window's bottom %s" % (bottom, m["window"][1]))
        if abs(left) > 1.0 or abs(right - m["window"][0]) > 1.0:
            faults.append("the Overview does not fill the window's width: it runs from %s to %s of %s" % (left, right, m["window"][0]))
        faults += native_card_faults(m)
    else:
        if m["web"] is None:
            faults.append("the web view is not in the window's view tree")
        if m["scrolls"]:
            faults.append("%d scroll area%s besides the web view: %s" % (len(m["scrolls"]), "" if len(m["scrolls"]) == 1 else "s", m["scrolls"]))
        if m["gap"] is None or abs(m["gap"]) > 1.0:
            faults.append("the web view's top is %s points from the %s's bottom (web %s, tab row %s)" % (m["gap"], "head" if m.get("head") else "tab row", m["web"], m["tabrow"]))
        if m["webbox"] is not None:
            top, bottom, left, right = m["webbox"]
            if abs(bottom - m["window"][1]) > 1.0:
                faults.append("the web view's bottom is %s, not the window's bottom %s" % (bottom, m["window"][1]))
            if abs(left) > 1.0 or abs(right - m["window"][0]) > 1.0:
                faults.append("the web view does not fill the window's width: it runs from %s to %s of %s" % (left, right, m["window"][0]))
        if m["overlaps"]:
            faults.append("%d other view%s lie%s over the web view: %s" % (len(m["overlaps"]), "" if len(m["overlaps"]) == 1 else "s", "s" if len(m["overlaps"]) == 1 else "", m["overlaps"][:3]))
    page = m["page"]
    if page["tab"] != "overview":
        faults.append("the page is on %r, not the Overview" % page["tab"])
    ids = list(m.get("axcards") or {}) if native else [c["id"] for c in page["cards"]] + list(m.get("axcards") or {})
    for need in NAMED_CARDS:
        if need not in ids:
            faults.append("the Overview has no card %s" % need)
    if native:
        # H1 (0.91.0 review): the window's own cards are what is counted, each of the three named ones and each the app says it shows, once.
        if m.get("visible") is None:
            faults.append("the app did not say which cards it shows")
        for cid in sorted(set(NAMED_CARDS) | set(m.get("visible") or [])):
            if cid != "graph" and m["showings"].get(cid, 0) == 0:
                faults.append("the card %s is shown 0 times in the native Overview" % cid)
        for cid in sorted(m.get("axcards") or {}):
            if m.get("visible") is not None and cid not in m["visible"] and cid != "graph":
                faults.append("the card %s is on the window and the app does not list it as shown" % cid)
    for cid, n in sorted(m["showings"].items()):
        if n != 1:
            faults.append("the card %s is shown %d times (the page %d, the app %d)" % (cid, n, 1 if any(c["id"] == cid and c["shown"] for c in page["cards"]) else 0,
                                                                                    (1 if m["native"].get(cid) else 0) + (1 if cid in (m.get("axcards") or {}) else 0)))
    for c in page["cards"]:
        if c["shown"] and not (c["grip"] and c["move"] and c["hide"]):
            faults.append("the card %s lacks its grip, its Move to or its Hide (grip %s, move %s, hide %s)" % (c["id"], c["grip"], c["move"], c["hide"]))
    if not native and page["needs"] != G1_NEEDS:
        faults.append("the seed gives %d needs on the page, not %d" % (page["needs"], G1_NEEDS))
    if not native and "%d pieces" % G1_WORK not in page["work"]:
        faults.append("the seed gives %r for Your work, not %d pieces" % (page["work"], G1_WORK))
    if native and m.get("natives"):
        if m["natives"]["rows"] != G1_WORK:
            faults.append("the seed gives %s pieces of work in the app's list, not %d" % (m["natives"]["rows"], G1_WORK))

    return faults


def native_card_faults(m):
    """The native Overview's cards: each in the Overview's box, each with its grip, Move to and Hide inside it, the graph card's web view only where the
    switch says there is one (m["graph"] is "on", "off" or None where the build has no such card)."""
    faults = []
    cards = m.get("axcards") or {}
    top, bottom, left, right = m["nativebox"]
    for cid, c in sorted(cards.items()):
        if not (c["grip"] and c["move"] and c["hide"]):
            faults.append("the card %s lacks its grip, its Move to or its Hide (grip %s, move %s, hide %s)" % (cid, c["grip"], c["move"], c["hide"]))
        if c["box"][2] < left - 1.0 or c["box"][3] > right + 1.0:
            faults.append("the card %s is not inside the Overview's width (%s)" % (cid, c["box"]))
    # N3 (0.91.0): a column is no wider than 1200 points and is centred; a card's content reaches its card's edge, less its padding (16 points each side at most).
    side = any(a["box"][2] >= b["box"][3] - 1.0 and a["box"][0] < b["box"][1] and b["box"][0] < a["box"][1] for a in cards.values() for b in cards.values())
    for cid, c in sorted(cards.items()):
        if c["box"][3] - c["box"][2] > 1200 + 1.0 and not side:          # with two columns, a card above or below both spans them
            faults.append("the card %s is %.0f points wide, more than a column's 1200" % (cid, c["box"][3] - c["box"][2]))
        if c.get("content"):
            if c["content"][0] - c["box"][2] > 16.0 or c["box"][3] - c["content"][1] > 16.0:
                faults.append("the card %s's content (%s) does not reach its card's edge (%s)" % (cid, c["content"], c["box"][2:]))
    if cards:
        low = min(c["box"][2] for c in cards.values())
        high = max(c["box"][3] for c in cards.values())
        if abs((low - left) - (right - high)) > 18.0:          # the scroller takes up to 17 points on the right
            faults.append("the cards are not centred in the Overview: %.1f points on the left and %.1f on the right" % (low - left, right - high))
    graph = m.get("graph")
    if graph == "on":
        if len(m.get("graphs") or []) != 1:
            faults.append("the graph card is on and the window holds %d graph web views, not one" % len(m.get("graphs") or []))
        if "graph" not in cards:
            faults.append("the graph card is on and no card graph is on the window")
        elif len(m.get("graphs") or []) == 1:
            g, box = m["graphs"][0], cards["graph"]["box"]
            if g[0] < box[0] - 2.0 or g[1] > box[1] + 2.0 or g[2] < box[2] - 2.0 or g[3] > box[3] + 2.0:
                faults.append("the graph's web view %s is not inside the graph card %s" % (g, box))
            if g[1] - g[0] < 100.0 or g[3] - g[2] < 200.0:
                faults.append("the graph's web view is only %.0f by %.0f points" % (g[3] - g[2], g[1] - g[0]))
    elif graph == "off":
        if m.get("graphs"):
            faults.append("the graph card is off and the window holds %d graph web views" % len(m["graphs"]))
        if "graph" in cards:
            faults.append("the graph card is off and a card graph is on the window")
    elif m.get("graphs"):
        faults.append("a graph web view is on the window, and the switch is not read")
    return faults


G2_ONLY = {"sizes": None}        # --g2-size WxH, repeatable: the sizes the case measures (both by default)
G2_GRAPH = ("on", "off")         # the graph card's states the case runs with (E1); a run against an older app that has no such setting names (None,)


def g2_shot(base, fx, size, graph, tail=""):
    """Where the picture for one size and one graph state goes: --g1-shot names a stem (a path ending .png) or a folder; a temporary folder otherwise."""
    name = "g2-%dx%d%s%s.png" % (size[0], size[1], "" if graph is None else "-graph-" + graph, tail)
    given = G1_SHOT["path"]
    if given and given.endswith(".png"):
        stem = Path(given)
        return stem.with_name(stem.stem + name[2:])
    return Path(given) / name if given else base_dir_of(fx) / name


def set_graph_place(d, fx, graph):
    """The setting "graph-place" in the scratch workspace's settings file, as the Settings row keeps it, and the app told to read it (what it does when Settings closes
    or a page loads). graph is "on" (overview), "off" (window) or None (the file as it was)."""
    path = fx.ws / "System" / "garrick-settings.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    if graph is None:
        data.pop("graph-place", None)
    else:
        data["graph-place"] = "overview" if graph == "on" else "window"
    path.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
    d.ask("overviewact", do="graphsync")


def g2_measure_once(d, size, graph, fx=None):
    if graph is not None and fx is not None:
        set_graph_place(d, fx, graph)
    d.ask("todoact", do="tab", tab="overview")
    d.wait(lambda: d.ask("todo").get("enabled"), 90, "the app's tab row")
    d.ask("size", width=size[0], height=size[1], dark=False)
    d.wait(lambda: d.js("document.readyState") == "complete", 30, "the page")
    clear_layout(d)
    d.js("(function(){var b=document.querySelector('[data-tab=overview]');b&&b.click();return 0})()")
    wait_helper(d, "work")                  # the helper's document has come: an app that draws lists draws them now, and one that does not, never will
    if graph == "on" and fx is not None:
        d.wait(lambda: any(e["ident"] == "overview-card-graph" for e in d.ask("overview").get("frames") or []), 60, "the graph card to be drawn")
        d.wait(lambda: d.ask("overview")["graphLoads"] >= 1, 60, "the graph's page to load in the card")
    time.sleep(SETTLE + 2)
    first = overview_measures(d)
    time.sleep(2)
    m = overview_measures(d)
    m["graph"] = graph
    first["graph"] = graph
    if any(first[k] != m[k] for k in ("gap", "scrolls", "lists", "webbox", "overlaps", "window", "nativebox", "head", "graphs", "axcards", "strays")):
        raise AssertionError("the window had not settled: %s then %s" % (first, m))
    return m


def app_is_older(said):
    """Whether the app is one from before 0.91.0, by what its drive answers to `overview`: such an app does not know the command. An app that knows it is
    held to the native Overview whatever else it answers, an error of its own too. Pure."""
    return str((said or {}).get("error") or "").startswith("unknown command")


def case_the_overview_is_one_surface(d, fx, base):
    clear_layout(d)
    # An app from before 0.91.0 (--app-from, or a gate's tree of an older release under these tools) has no native Overview and no graph card. It is
    # measured as the page's own Overview, with no graph state: the case still names 0.90.0's faults there and still passes 0.90.1's page.
    older = app_is_older(d.ask("overview"))
    if older:
        print("g2: this app does not know the Overview's commands, as an app from before 0.91.0: measured as the page's own Overview, no graph card")
    sizes = [tuple(int(v) for v in s.split("x")) for s in G2_ONLY["sizes"]] if G2_ONLY["sizes"] else list(G2_SIZES)
    faults = []
    for size in sizes:
        for graph in ((None,) if older else G2_GRAPH):
            m = g2_measure_once(d, size, graph, fx)
            shot = g2_shot(base, fx, size, graph)
            shot.parent.mkdir(parents=True, exist_ok=True)
            assert d.ask("windowshot", path=str(shot)).get("ok"), "no picture of the window"
            print("g2 measures at %dx%d%s: window %s, head %s, tab row %s, web view top/height %s (top, bottom, left, right %s), gap %s, native Overview %s (%s), lists box %s, scroll areas %s, "
                  "other web views %s, graph web views %s, views over the web view %d, page cards %s, native cards %s, showings %s, needs %d, %s"
                  % (size[0], size[1], "" if graph is None else " (graph card " + graph + ")", m["window"], m["head"], m["tabrow"], m["web"], m["webbox"], m["gap"], m["nativescroll"],
                     m["nativebox"], m["lists"], m["scrolls"], m["webs"], m["graphs"], len(m["overlaps"]), [c["id"] for c in m["page"]["cards"] if c["shown"]],
                     m["axcards"], m["showings"], m["page"]["needs"], m["page"]["work"]))
            print("g2 picture: %s" % shot)
            found = ["at %dx%d: %s" % (size[0], size[1], f) for f in one_surface_faults(m, size, require_native=not older)]
            # The page loaded again (a rebuild the app loads, or a reload): what the app told the page about its cards is gone with the old page, and the window must still
            # show each card once, once the helper and the app have had their time. A build that hides a card by a class it set on the old page shows it twice here.
            before = d.loads()
            d.js("location.reload();0")
            d.wait(lambda: d.loads() == before + 1, 30, "the page to load again")
            d.wait(lambda: d.js("document.readyState") == "complete", 30, "the page")
            d.js("(function(){var b=document.querySelector('[data-tab=overview]');b&&b.click();return 0})()")
            time.sleep(SETTLE + 3)
            again = overview_measures(d)
            again["graph"] = graph
            print("g2 measures after the page loaded again at %dx%d: showings %s, scroll areas %s, gap %s, lists box %s, views over the web view %d"
                  % (size[0], size[1], again["showings"], again["scrolls"], again["gap"], again["lists"], len(again["overlaps"])))
            d.ask("windowshot", path=str(g2_shot(base, fx, size, graph, "-reloaded")))
            found += ["at %dx%d after the page loaded again: %s" % (size[0], size[1], f) for f in one_surface_faults(again, size)]
            faults += found
    set_graph_place(d, fx, None)
    if faults:
        raise AssertionError("the Overview is not one surface: " + "; ".join(faults))


# E1 (0.91.0): the graph card, and the switch that takes it off the Overview.
def card_js(d, code):
    m = d.ask("cardjs", code=code)
    assert not m.get("error"), m
    return m["result"]


def case_the_graph_card_is_explores_own_view_with_its_grip_move_and_hide(d, fx, base):
    clear_layout(d)
    set_graph_place(d, fx, "on")
    try:
        overview_ready(d)
        d.wait(lambda: d.ask("overview")["graphLoads"] >= 1, 60, "the graph's page to load in the card")
        d.wait(lambda: "graph" in native_cards(d), 30, "the graph card to be drawn")
        c = native_cards(d)["graph"]
        assert c["grip"] and c["move"] and c["hide"], c
        assert d.ask("overview")["graphOn"] is True and "graph" in d.ask("overview")["visible"]
        # Explore's own page, in the view mode the window has, and its message that it is up
        d.wait(lambda: d.ask("cardjs", code="document.readyState").get("result") == "complete", 30, "the card's page")
        assert card_js(d, "window.GarrickExploreView===true") is True, "the card's page is not told it is Explore's view"
        assert d.ask("cardjs", code="1")["ready"] is True, "the card's page never said it is up"
        # the head's graph icon goes to the card while there is one (the window opens from it only with the card off: the case below)
        d.ask("headact", do="graph")
        d.wait(lambda: head_of(d).get("graphWent") == "card", 10, "the head's icon to go to the card")
        assert d.ask("explorestate").get("open") is not True, "the window opened as well"
    finally:
        set_graph_place(d, fx, None)


def case_the_graph_switch_takes_the_card_off_and_is_kept(d, fx, base):
    """Settings › Look › The graph, as the page sends it (`settings` with graph-place): In its own window takes the card away and the head's icon still opens the window;
    the choice is in the settings file, and a page built again, an app started again and a Settings that saves another choice leave it as it was."""
    clear_layout(d)
    set_graph_place(d, fx, None)
    path = fx.ws / "System" / "garrick-settings.json"
    try:
        st = overview_ready(d)
        d.wait(lambda: "graph" in d.ask("overview")["visible"], 60, "the graph card (the default is the Overview)")
        assert d.js("(function(){var s=document.getElementById('graph-place');return s?s.value:null})()") == "overview", "Settings has no graph row, or it is not On the Overview"
        # the page's own Settings row, as a person sets it, and what closing Settings sends
        d.js("(function(){var s=document.getElementById('graph-place');s.value='window';s.dispatchEvent(new Event('change',{bubbles:true}));return 0})()")
        # the verb itself, in the scratch workspace's own page_action.py (a scratch app takes no request from the page: page_route), as the page's Settings sends it
        code = ("import sys,pathlib;sys.path.insert(0,sys.argv[1]);import page_action as p;ws=pathlib.Path(sys.argv[2]);"
                "print(p.save_settings(ws,{'verb':'settings','graph-place':sys.argv[3]}))")
        out = run([sys.executable, "-c", code, str(fx.ws / "System" / "status"), str(fx.ws), "window"], fx.env, cwd=str(fx.ws))
        assert "Settings saved" in (out or ""), "page_action.py's save_settings said %r" % out
        d.wait(lambda: json.loads(path.read_text(encoding="utf-8")).get("graph-place") == "window", 30, "the choice to be kept in the settings file")
        d.ask("overviewact", do="graphsync")
        d.wait(lambda: "graph" not in d.ask("overview")["visible"] and d.ask("overview")["graphOn"] is False, 20, "the card to go")
        # the accessibility tree may hold the card's view a moment after the card went (L5: this read was the case's one failure in four)
        d.wait(lambda: "graph" not in native_cards(d) and not tree_measures(tree_of(d))["graphs"], 10, "the card's view to leave the window's tree")
        d.ask("headact", do="graph")
        d.wait(lambda: d.ask("explorestate").get("open") is True, 20, "the window to open from the head's icon")
        # a page built again and an app started again
        before = d.loads()
        d.js("location.reload();0")
        d.wait(lambda: d.loads() >= before + 1, 30, "the page to load again")        # a build the settings writes started may land in the same poll (L5)
        time.sleep(SETTLE)
        assert d.ask("overview")["graphOn"] is False, "a rebuild put the card back"
        d.close()
        d2 = Drive(d.app, fx, fx.base / "app-graph.log")
        try:
            native_ready(d2)
            wait_helper(d2, "work")
            d2.ask("todoact", do="tab", tab="overview")
            d2.wait(lambda: d2.ask("overview")["shown"], 60, "the Overview after the restart")
            time.sleep(SETTLE)
            assert d2.ask("overview")["graphOn"] is False and d2.ask("overview")["graphPlace"] == "window", "the restart put the card back"
        finally:
            d2.close()
        assert json.loads(path.read_text(encoding="utf-8")).get("graph-place") == "window", "the choice is no longer kept: %r" % path.read_text(encoding="utf-8")
    finally:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            data.pop("graph-place", None)
            path.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
        except (OSError, ValueError):
            pass


# N4 (0.91.0): one head. The app draws it under the tab row, above every tab; the page's own is not drawn beside it.
def head_of(d):
    return d.ask("todo")["head"]


def head_node(d):
    t = tree_of(d)
    shown = [n for n in t["nodes"] if n.get("ident") == "app-head" and not n["hidden"] and n["height"] > 0.5]
    tab = [n for n in t["nodes"] if n["role"] == "tabrow" and not n["hidden"]]
    assert shown and tab, "the head or the tab row is not in the window's view tree"
    return shown[0], tab[0]


def case_every_tab_shows_the_same_one_head(d, fx, base):
    """The head is the app's, under the tab row, at one height on every tab; the page's own head is not drawn (no tab shows two)."""
    native_ready(d)
    d.ask("size", width=1400, height=900, dark=False)
    heights = set()
    for tab in ("overview", "todo", "status"):          # the Guide opens in a window of its own from 0.95.0 (P4): it is no tab the head sits over
        d.ask("todoact", do="tab", tab=tab)
        d.wait(lambda: d.ask("todo")["selected"] == tab, 10, "the tab " + tab)
        time.sleep(0.5)
        head, row = head_node(d)
        assert abs(head["top"] - (row["top"] + row["height"])) <= 1.0, "the head is not under the tab row on %s: %s" % (tab, (head["top"], row["top"] + row["height"]))
        heights.add(round(head["height"]))
        assert head_of(d)["shown"] is True, head_of(d)
        assert d.js("getComputedStyle(document.querySelector('header.bar')).display") == "none", "the page draws its own head on " + tab
    assert len(heights) == 1, "the head's height changed from tab to tab: %s" % heights
    assert d.js("document.documentElement.classList.contains('apphead')") is True
    d.ask("todoact", do="off")
    d.wait(lambda: d.js("document.documentElement.classList.contains('apphead')") is False, 10, "the page's own head back")
    assert d.js("getComputedStyle(document.querySelector('header.bar')).display") != "none"
    assert head_of(d)["shown"] is False


def case_the_heads_built_words_follow_the_page_shown(d, fx, base):
    """Built ... ago says the page's own words for the page shown, and follows a newer page."""
    native_ready(d)
    d.wait(lambda: head_of(d)["built"] is not None, 20, "the head to read when the page was built")
    st = head_of(d)
    built = d.js("Date.parse(document.body.dataset.built)")
    assert abs(st["built"] - built) < 1.0, (st["built"], built)
    assert re.fullmatch(r"(\d+ min ago|\d+ h ago|\d+ days ago|just now)", st["age"]), st["age"]
    settle_page(d, fx, base, "newer")
    d.wait(lambda: d.js(MARK) == "newer", 20, "a newer page")
    d.wait(lambda: abs((head_of(d)["built"] or 0) - d.js("Date.parse(document.body.dataset.built)")) < 1.0, 20, "the head to follow the newer page")


def case_the_heads_buttons_refresh_open_the_graph_and_settings(d, fx, base):
    """Refresh rebuilds; the graph opens Explore; Settings is always the app's own (0.96.0, P6e): with the app's turned off, the page's dialog is not shown
    over the tab, the tab stays, and the app asks the helper for its document again."""
    native_ready(d)
    d.ask("settingsfeed", forced=True)             # the app's own Settings turned off: before 0.96.0 the page's dialog came over the tab
    d.ask("todoact", do="tab", tab="todo")
    d.wait(lambda: d.ask("todo")["paneShown"], 10, "the Todo tab")
    before = d.loads()
    d.ask("headact", do="refresh")
    d.wait(lambda: d.loads() > before, 60, "the page to be built again and loaded")
    time.sleep(SETTLE + 2)
    d.ask("headact", do="graph")
    assert head_of(d)["clicks"][-2:] == ["refresh", "graph"], head_of(d)["clicks"]
    d.ask("todoact", do="tab", tab="todo")           # the graph button went to the card, on the Overview: the Settings check is made over the Todo tab, as before
    d.wait(lambda: d.ask("todo")["paneShown"], 10, "the Todo tab")
    asked = head_of(d)["settingsAsked"]
    d.ask("headact", do="settings")
    d.wait(lambda: head_of(d)["settingsAsked"] == asked + 1, 10, "Settings to be asked of the helper again")
    st = d.ask("todo")
    assert st["paneShown"] and not st["webShown"] and not head_of(d)["settingsOver"], st
    time.sleep(1)
    assert not d.js("document.getElementById('settings').open===true"), "the page's Settings dialog was opened"


def case_the_heads_theme_buttons_switch_the_app_and_the_page(d, fx, base):
    """A theme button sets the theme the page keeps, and the head says it; each of the three."""
    native_ready(d)
    for t in ("dark", "light", "auto"):
        d.ask("headact", do="theme", theme=t)
        d.wait(lambda: head_of(d)["theme"] == t, 5, "the head's theme " + t)
        want = None if t == "auto" else t
        assert d.js("document.documentElement.getAttribute('data-theme')") == want, t
        assert d.js("localStorage.getItem('garrick-status-theme')") == t


def base_dir_of(fx):
    return fx.base


case_the_overview_is_one_surface.seed = "overview"


# N1 and N2 (0.91.0): the app draws the whole Overview, and keeps where each card is.
def overview_ready(d):
    d.ask("overviewact", do="forget")
    clear_layout(d)
    native_ready(d)
    wait_helper(d, "work")
    d.ask("todoact", do="tab", tab="overview")
    d.wait(lambda: d.ask("overview")["shown"], 90, "the app's Overview")
    d.wait(lambda: set(NAMED_CARDS) <= set(d.ask("overview")["visible"]), 60, "the three cards to be drawn")
    time.sleep(SETTLE)
    return d.ask("overview")


def native_cards(d):
    return ax_cards({"ax": d.ask("overview").get("frames") or []})


def whole_overview(d, big=False):
    st = overview_ready(d)
    assert st["webShown"] is False and st["drawn"] is True, st
    m = tree_measures(tree_of(d))
    assert m["nativescroll"] == 1 and m["web"] is None, "the Overview is not one native scroll area with no web view: %s" % {k: m[k] for k in ("nativescroll", "web", "scrolls")}
    cards = native_cards(d)
    for cid in NAMED_CARDS:
        assert cid in cards, "the card %s is not on the window (%s)" % (cid, sorted(cards))
        c = cards[cid]
        assert c["grip"] and c["move"] and c["hide"], "the card %s lacks its grip, Move to or Hide: %s" % (cid, c)
    # the page's own Overview is in its document, not drawn
    assert d.js("document.querySelectorAll('#tab-overview details.card').length") >= 3
    if big:
        assert d.ask("worklist")["rows"] == G1_WORK, "the app lists %s pieces of work, not %d" % (d.ask("worklist")["rows"], G1_WORK)
        page = json.loads(d.js(OVERVIEW_CARDS))                 # the page's own cards are in its document, and its Waiting on you now card is what the app reads
        assert page["needs"] == G1_NEEDS and ("%d pieces" % G1_WORK) in page["work"], page
    d.ask("worklistfeed", off=True)                           # the helper is gone: the page's own Overview is back
    st = d.ask("overview")
    assert st["webShown"] is True and st["shown"] is False, st
    d.wait(lambda: set(NAMED_CARDS) <= {c["id"] for c in json.loads(d.js(OVERVIEW_CARDS))["cards"] if c["shown"]}, 15,
           "the page's own three cards (%s; %s)" % (d.js(OVERVIEW_CARDS), d.js("(function(){var c=document.getElementById('your-work');return document.documentElement.className+'|'+getComputedStyle(c).display+'|'+c.hidden+'|'+(c.closest('[hidden]')&&c.closest('[hidden]').id)+'|'+c.parentNode.id+'|'+c.getClientRects().length})()")))
    got = [c["id"] for c in json.loads(d.js(OVERVIEW_CARDS))["cards"] if c["shown"]]
    assert set(NAMED_CARDS) <= set(got), "the page's own three cards are not back: %s" % got


def case_the_app_draws_the_whole_overview(d, fx, base):
    whole_overview(d)


def case_the_app_draws_the_whole_overview_on_70_pieces_of_work(d, fx, base):
    whole_overview(d, big=True)


case_the_app_draws_the_whole_overview_on_70_pieces_of_work.seed = "overview"


def card_tops(d):
    return [cid for cid, c in sorted(native_cards(d).items(), key=lambda kv: (kv[1]["box"][0], kv[1]["box"][2]))]


def case_settings_left_open_by_a_page_that_loads_again_gives_the_app_its_overview_back(d, fx, base):
    """Settings never leaves the page over the app's Overview: since 0.96.0 (P6e) the page's dialog is not opened from the app, so with the app's own
    Settings off nothing comes over the Overview, and a page that loads again leaves the app's Overview shown."""
    overview_ready(d)
    d.ask("settingsfeed", forced=True)
    d.ask("headact", do="settings")
    time.sleep(1)
    assert head_of(d)["settingsOver"] is False and d.ask("overview")["webShown"] is False, d.ask("overview")
    before = d.loads()
    d.js("location.reload();0")
    d.wait(lambda: d.loads() == before + 1, 30, "the page to load again")
    st = d.ask("overview")
    assert st["shown"] is True and st["webShown"] is False, st


def case_reset_view_clears_the_apps_overview_layout(d, fx, base):
    """Reset view in Settings (the page's own button) puts the app's cards back as built: the layout, the note that the page's was read, and the folds."""
    st = overview_ready(d)
    default_places = st["places"]
    d.ask("overviewact", do="move", card="threads", to="top", before="waiting-now")
    d.ask("overviewact", do="hide", card="your-work")
    d.ask("overviewact", do="fold", card="threads")
    moved = d.ask("overview")
    assert moved["places"] != default_places and "your-work" in moved["hidden"] and "threads" in moved["folded"], moved
    before = d.loads()
    d.js("(function(){var b=document.getElementById('reset-view');b.click();return 0})()")
    d.wait(lambda: d.loads() == before + 1, 30, "the page to load again after Reset view")
    d.wait(lambda: d.ask("overview")["places"] == default_places, 20, "the app's cards to be back in their first places")
    time.sleep(SETTLE)
    st = d.ask("overview")
    assert st["hidden"] == [] and st["folded"] == [] and st["places"] == default_places, st
    assert set(NAMED_CARDS) <= set(st["visible"]), st["visible"]
    assert any("reset" in m for m in st["moves"]), st["moves"]


def case_the_heads_graph_button_goes_to_the_card_when_there_is_one_else_the_window(d, fx, base):
    """The head's graph button: with the graph on the Overview and drawn, it shows the Overview and scrolls to the card; with the card off it opens Explore's window."""
    clear_layout(d)
    set_graph_place(d, fx, "on")
    try:
        overview_ready(d)
        d.wait(lambda: "graph" in d.ask("overview")["visible"], 60, "the graph card")
        d.ask("todoact", do="tab", tab="todo")
        d.wait(lambda: d.ask("todo")["paneShown"], 10, "the Todo tab")
        d.ask("headact", do="graph")
        d.wait(lambda: head_of(d).get("graphWent") == "card", 10, "the button to go to the card")
        d.wait(lambda: d.ask("overview")["shown"], 10, "the Overview to be shown")
        assert d.ask("explorestate").get("open") is not True, "the window opened as well"
        set_graph_place(d, fx, "off")
        d.wait(lambda: "graph" not in d.ask("overview")["visible"], 20, "the card to go")
        d.ask("headact", do="graph")
        d.wait(lambda: head_of(d).get("graphWent") == "window", 10, "the button to open the window")
        d.wait(lambda: d.ask("explorestate").get("open") is True, 20, "Explore's window")
    finally:
        set_graph_place(d, fx, None)


def case_a_card_moved_hidden_or_dragged_stays_so_after_a_rebuild_and_a_restart(d, fx, base):
    st = overview_ready(d)
    try:
        assert st["places"]["top"][:3] == ["start", "waiting-now", "your-work"] and st["places"]["left"] == ["threads"], st["places"]
        # dragged: a card dropped before another is a move before it
        d.ask("overviewact", do="move", card="threads", to="top", before="waiting-now")
        # Move to…: one card to the bottom; hidden: another
        d.ask("overviewact", do="move", card="your-work", to="bottom")
        d.ask("overviewact", do="hide", card="waiting-now")
        want = d.ask("overview")
        assert want["places"]["top"][:2] == ["start", "threads"] and want["places"]["bottom"] == ["your-work"], want["places"]
        assert "waiting-now" in want["hidden"] and "waiting-now" not in want["visible"], want
        d.wait(lambda: [c for c in card_tops(d) if c != "graph"] == ["threads", "your-work"], 10, "the cards to be drawn in their new places (%s)" % card_tops(d))
        assert any(m.get("hide") == "waiting-now" for m in want["moves"]), want["moves"]
        kept = lambda st: (st["places"], st["hidden"])
        # a rebuild, and a page loaded again
        for how in ("build", "reload"):
            before = d.loads()
            if how == "build":
                settle_page(d, fx, base, "kept")
            else:
                d.js("location.reload();0")
            d.wait(lambda: d.loads() == before + 1, 30, "the page to load again")
            time.sleep(SETTLE)
            assert kept(d.ask("overview")) == kept(want), "the layout changed after a %s: %s" % (how, d.ask("overview")["places"])
        assert d.ask("overview")["webShown"] is False
        # a restart of the app: the layout is the app's own, and is read from its settings
        d.close()
        d2 = Drive(d.app, fx, fx.base / "app-restart.log")
        try:
            native_ready(d2)
            wait_helper(d2, "work")
            d2.ask("todoact", do="tab", tab="overview")
            d2.wait(lambda: d2.ask("overview")["shown"], 60, "the Overview after the restart")
            assert kept(d2.ask("overview")) == kept(want), "the layout changed after a restart: %s" % d2.ask("overview")["places"]
            d2.ask("overviewact", do="show", card="waiting-now")
            assert "waiting-now" not in d2.ask("overview")["hidden"]
            d2.ask("overviewact", do="forget")
        finally:
            d2.close()
    finally:
        try:
            d.ask("overviewact", do="forget")
        except Exception:
            pass


def case_the_layout_the_page_kept_is_read_once(d, fx, base):
    """The first launch reads the page's `garrick-status-layout` once: the order, the tab and the hidden cards. Absent, another version or not JSON: the default order,
    and nothing else is lost. Nothing is written back to the page's storage."""
    native_ready(d)
    wait_helper(d, "work")
    default = {"top": ["start", "waiting-now", "your-work"], "left": ["threads"], "right": ["graph"], "bottom": []}
    page = json.dumps({"v": 2, "c": {"top": ["your-work", "waiting-now"], "left": ["threads"], "right": [], "bottom": [], "status-left": ["checks"], "status-right": ["start"]}, "h": ["threads"]})
    def read(text):
        d.ask("overviewact", do="forget")
        if text is None:
            d.js("localStorage.removeItem('garrick-status-layout');0")
        else:
            d.js("localStorage.setItem('garrick-status-layout',%s);0" % json.dumps(text))
        d.ask("overviewact", do="import")
        if text:
            d.wait(lambda: d.ask("overview")["imported"], 10, "the page's layout to be read")      # a page with nothing kept says nothing, and the app asks again at its next load
        else:
            time.sleep(1.5)
        return d.ask("overview")
    try:
        st = read(page)
        assert st["places"]["top"] == ["your-work", "waiting-now", "start"] and st["places"]["left"] == ["threads"], st["places"]
        assert st["hidden"] == ["threads"], st["hidden"]             # the order, the hidden card, and a card the page had on another tab is back at its default place
        assert d.js("localStorage.getItem('garrick-status-layout')") == page, "the page's key was written"
        d.js("localStorage.setItem('garrick-status-layout',%s);0" % json.dumps(json.dumps({"v": 2, "c": {"top": ["threads"]}, "h": []})))
        d.ask("overviewact", do="import")
        time.sleep(1)
        assert d.ask("overview")["hidden"] == ["threads"], "the page's layout was read a second time"
        d.ask("overviewact", do="reload")
        assert d.ask("overview")["places"]["top"] == ["your-work", "waiting-now", "start"], "the layout read was not kept in the app's own settings"
        for text in (None, "", json.dumps({"v": 1, "c": {"top": ["threads"]}, "h": ["your-work"]}), "this is not json", json.dumps([1, 2, 3])):
            st = read(text)
            assert st["places"] == default and st["hidden"] == [], (text, st["places"], st["hidden"])
            assert st["head"]["shown"] is True and d.ask("todo")["enabled"], "something else was lost"
    finally:
        d.ask("overviewact", do="forget")
        d.js("localStorage.removeItem('garrick-status-layout');0")


def same_zone(d):
    """Since 0.96.0 (P6a) the app's rows are the helper's, shown for the app's zone in view, and the page's for the page's. A case that holds the two
    against each other seeds one zone in both, Work first as the page's own build chooses: the page by its own picker's hook, the app by its place.
    Returns the app's place before, for the case to put back."""
    zs = json.loads(d.js("(document.getElementById('waiting-now')||{dataset:{}}).dataset.zones||'[]'") or "[]")
    z = "Work" if "Work" in zs else (zs[0] if zs else "")
    if not z:
        return None
    d.js("window.GarrickWaitingZone&&GarrickWaitingZone(%s);0" % json.dumps(z))
    return d.ask("shellplace", zone=z).get("was")


def case_the_waiting_card_keeps_its_buttons_when_the_pages_saved_layout_put_it_on_another_tab_or_hid_it(d, fx, base):
    """A layout the page kept before 0.91.0 can put Waiting on you now on the Status tab, or hide it in the page. The page's own card then sits under a hidden
    tab, and the app, which keeps the page on the Overview, reads it there: its buttons are still the card's, so the app's card still has each of them
    (the extract once dropped a button under any hidden ancestor, the card's own tab among them, and the press refused the click)."""
    overview_ready(d)
    d.wait(lambda: d.ask("worklist").get("needsDrawn"), 90, "the app to draw Waiting on you now")

    def page_labels():
        page = json.loads(d.js(PAGE_NEEDS_LINES))
        return sorted(page_card_button_labels([l for l in page if l.startswith("    need: ") or l.startswith("      ")]))
    was = same_zone(d)
    default = page_labels()
    assert default, "the page's card has no button with the default layout"

    def chosen(label):
        lead = next((l for l in d.ask("worklist", rows=True)["rows"] if l.startswith("waiting: ")), "waiting: ")[len("waiting: "):]
        return sorted(lb for role, lb in card_buttons_in_the_tree(d) if role == "AXButton" and lb not in ("Fold " + lead, "Open " + lead, "Hide " + lead))
    try:
        # The app reads the page's layout once, and takes a hidden card as hidden in its own Overview too; so the hidden layout is set after the app has its own,
        # and only the page's copy of it is read again (a person who hid the card in the page before the app, and showed it in the app).
        for name, layout, imp in (("the card on the Status tab", {"v": 2, "c": {"status-left": ["waiting-now"]}, "h": []}, True),
                                  ("the card hidden in the page", {"v": 2, "c": {}, "h": ["waiting-now"]}, False)):
            if imp:
                d.ask("overviewact", do="forget")
            d.js("localStorage.setItem('garrick-status-layout',%s);0" % json.dumps(json.dumps(layout)))
            before = d.loads()
            d.js("location.reload();0")
            d.wait(lambda: d.loads() == before + 1, 30, "the page to load again")
            d.wait(lambda: d.js("document.readyState") == "complete", 30, "the page")
            if imp:
                d.ask("overviewact", do="import")
            same_zone(d)
            d.ask("todoact", do="tab", tab="overview")
            d.wait(lambda: d.ask("overview")["shown"] and d.ask("worklist").get("needsDrawn") and "waiting-now" in d.ask("overview")["visible"], 60, "the app's Overview with the card (%s)" % name)
            assert page_labels() == default, "%s: the page's card has %s, not %s" % (name, page_labels(), default)
            try:
                d.wait(lambda: chosen(name) == default, 30, "the card's buttons (%s)" % name)
            except AssertionError:
                raise AssertionError("%s: the card's buttons in the accessibility tree are %s, the page's are %s" % (name, chosen(name), default))
    finally:
        d.ask("overviewact", do="forget")
        d.js("localStorage.removeItem('garrick-status-layout');0")
        d.ask("shellplace", zone=was or "")


case_the_waiting_card_keeps_its_buttons_when_the_pages_saved_layout_put_it_on_another_tab_or_hid_it.seed = "overview"


def case_a_click_on_a_waiting_row_acts_only_when_its_first_button_is_a_link(d, fx, base):
    """A click on the row itself runs the row's first button only when that button is a link on the page (it goes somewhere). A first button that is a
    button may write (answer, commit, process an inbox), so a click on its row does nothing; the buttons themselves work as before."""
    overview_ready(d)
    d.wait(lambda: d.ask("worklist").get("needsDrawn"), 90, "the app to draw Waiting on you now")
    rows = json.loads(d.js("JSON.stringify([].filter.call(document.querySelectorAll('#waiting-now #wneeds .wneed'),function(r){return !r.hidden}).map(function(r){"
                           "var b=r.querySelector('.act,.alt');return [r.querySelector('.wname').textContent.replace(/\\s+/g,' ').trim(),b?b.tagName:'']}))"))
    plain = [n for n, tag in rows if tag and tag != "A"]
    links = [n for n, tag in rows if tag == "A"]
    assert plain, "the fixture's card has no row whose first button is a button: %s" % rows
    sent = lambda: d.ask("worklist")["needsSent"]        # noqa: E731
    before = list(sent())
    d.ask("needsact", row=plain[0], rowclick=True)
    time.sleep(1.5)
    assert sent() == before, "a click on the row %r, whose first button is a button, pressed %s" % (plain[0], sent()[len(before):])
    if links:
        d.ask("needsact", row=links[0], rowclick=True)
        d.wait(lambda: len(sent()) == len(before) + 1, 10, "a click on a row whose first button is a link to press it")


case_a_click_on_a_waiting_row_acts_only_when_its_first_button_is_a_link.seed = "overview"


def case_a_layout_made_by_the_last_release_survives_the_update(d, fx, base):
    """A layout made in v0.90.1's own app and page (a card hidden, another moved to the Status tab) is read by this app after the update."""
    rev = "v0.90.1"
    if subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--verify", "-q", rev + "^{commit}"], capture_output=True).returncode:
        raise Cannot("%s is not in this clone: fetch the tags to run this case." % rev)
    work = fx.base / "update-from-layout"
    release = work / "release"
    release.mkdir(parents=True)
    git = subprocess.Popen(["git", "-C", str(ROOT), "archive", rev], stdout=subprocess.PIPE)
    subprocess.run(["tar", "-x", "-C", str(release)], stdin=git.stdout, check=True)
    git.stdout.close()
    git.wait()
    old = Fixture(work)
    run([sys.executable, str(release / "install.py"), "--config", str(release / "examples" / "acme.json"), "--example", "--target", str(old.ws)], old.env)
    old.build_page()
    old_app = old.build_app(work / "old-app")
    d1 = Drive(old_app, old, work / "old.log")
    try:
        d1.js("localStorage.removeItem('garrick-status-layout');0")
        d1.js("document.querySelector('#threads .hide').click();0")
        d1.js("document.querySelector('#your-work .totab').click();0")
        d1.js("(function(){var b=document.querySelector('.moveto [data-to=tab-status]');b&&b.click();return 0})()")
        d1.wait(lambda: d1.js("!!document.querySelector('#tab-status #your-work')") is True, 10, "Your work on the Status tab")
        kept = json.loads(d1.js("localStorage.getItem('garrick-status-layout')"))
        assert kept["v"] == 2 and "threads" in kept["h"], kept
    finally:
        d1.close()
    run([sys.executable, str(ROOT / "install.py"), "--update", str(old.ws), "--apply"], old.env)
    new_app = old.build_app(work / "new-app")
    d.ask("overviewact", do="forget")                         # the scratch app's settings are shared by every run: the new app has not read a layout yet
    time.sleep(6)                                             # the old page's storage reaches the disk some seconds after its app is closed; a person's update comes long after
    d2 = Drive(new_app, old, work / "new.log")
    try:
        native_ready(d2)
        wait_helper(d2, "work")
        d2.ask("todoact", do="tab", tab="overview")
        d2.wait(lambda: d2.ask("overview")["imported"] and d2.ask("overview")["shown"], 90, "the new app to read the old layout and draw the Overview")
        st = d2.ask("overview")
        assert "threads" in st["hidden"] and "threads" not in st["visible"], "the old layout was not read (the page's storage holds %r): hidden %s, saved %s" % (
            d2.js("localStorage.getItem('garrick-status-layout')"), st["hidden"], st["saved"])
        assert "your-work" in st["visible"] or d2.ask("worklist")["rows"] == 0, "the card the old page had put on another tab is lost: %s" % st
        assert d2.js("localStorage.getItem('garrick-status-layout')") == json.dumps(kept, separators=(",", ":")) or d2.js("JSON.parse(localStorage.getItem('garrick-status-layout')).v") == 2
    finally:
        # No layout left for the next case or the next run: every launch of the scratch app shares the page's storage and the app's own settings.
        try:
            d2.ask("overviewact", do="forget")
            d2.js("localStorage.removeItem('garrick-status-layout');0")
        except (Cannot, AssertionError):
            pass
        d2.close()
        time.sleep(6)                                         # the removal reaches the disk as the old page's write did, some seconds after its app is closed


def case_the_pages_own_park_and_wake_buttons_are_still_the_apps(d, fx, base):
    native_ready(d)
    wait_helper(d, "work")
    time.sleep(SETTLE)
    d.ask("todoact", do="tab", tab="overview")
    cards = json.loads(d.js("JSON.stringify([].map.call(document.querySelectorAll('.tview .thread[data-card]'),function(r){try{var c=JSON.parse(r.dataset.card);"
                            "return c.pa&&!c.h?{pa:c.pa,s:c.s}:null}catch(e){return null}}).filter(Boolean))"))
    assert cards, "the page's Threads card names no thread to park"
    pa = next(c["pa"] for c in cards if not c["s"])
    d.bridge(clear=True)
    before = d.ask("work")["entries"]
    d.wait(lambda: d.js("typeof window.GarrickAct") == "function", 20, "the page to have the app's owner")
    took = d.js("(function(){var r=GarrickAct({verb:'park',zone:%s,file:%s},'Parking\u2026');return r===true})()" % (json.dumps(pa[0]), json.dumps(pa[1])))
    assert took is True, "the page did not hand Park to the app: the app does not own it"
    d.wait(lambda: d.ask("work")["entries"] == before + 1, 10, "the app's list of requests to hold Park")
    sent = [m["act"] for m in d.bridge() if "act" in m]
    assert len(sent) == 1 and sent[0]["verb"] == "park" and sent[0]["zone"] == pa[0] and sent[0]["file"] == pa[1], sent
    d.ask("reply", request=sent[0], said={"ok": False, "say": "Not now."})
    d.wait(lambda: not d.ask("work")["busy"], 10, "the zone to be free again")


def case_a_thought_left_in_the_page_shows_once_at_the_top_of_the_overview(d, fx, base):
    """The page's old A thought card is gone; text still held in its storage is shown once at the top of the Overview with Copy and Close, and Close takes it out of the
    page's storage. Blank text is dropped without being shown. (Copy needs the clipboard, which a case never touches: it is held by the unit test.)"""
    st = overview_ready(d)
    try:
        assert st["thought"] is None, st["thought"]
        d.js("localStorage.setItem('garrick-thought','   ');0")
        d.ask("overviewact", do="thoughtread")
        d.wait(lambda: d.js("localStorage.getItem('garrick-thought')") is None, 10, "the blank note to be dropped")
        assert d.ask("overview")["thought"] is None
        d.js("localStorage.setItem('garrick-thought','ring the harbour office on Monday');0")
        d.ask("overviewact", do="thoughtread")
        d.wait(lambda: d.ask("overview")["thought"] == "ring the harbour office on Monday", 10, "the note to be shown")
        d.wait(lambda: any(e["ident"] == "overview-card-waiting-now" for e in d.ask("overview").get("frames") or []), 10, "the cards")
        assert d.js("localStorage.getItem('garrick-thought')") == "ring the harbour office on Monday", "showing it took it from the page"
        d.ask("overviewact", do="thoughtclose")
        d.wait(lambda: d.js("localStorage.getItem('garrick-thought')") is None, 10, "Close to take the note out of the page's storage")
        assert d.ask("overview")["thought"] is None and d.ask("overview")["thoughtDone"] == ["close"]
        d.ask("overviewact", do="thoughtread")
        time.sleep(1)
        assert d.ask("overview")["thought"] is None, "the note came back"
    finally:
        d.js("localStorage.removeItem('garrick-thought');0")
        for key in ("overview.thought", "overview.thoughtRead"):          # 0.96.0: the app keeps a thought once read (P6e)
            subprocess.run(["defaults", "delete", "local.garrick.status.scratch", key], capture_output=True)


# 0.91.1 (#790, #791, #797): the Overview's two columns on a laptop, one Explore title in the graph card, and the card's own scrolling.
LAPTOP = (1512, 982)             # a 14-inch laptop's default, in points


def card_boxes(d, *ids):
    c = native_cards(d)
    missing = [i for i in ids if i not in c]
    assert not missing, "the cards %s are not drawn (%s)" % (missing, sorted(c))
    return [c[i]["box"] for i in ids]


def case_a_left_and_a_right_card_sit_side_by_side_on_a_laptop_and_stack_when_narrow(d, fx, base):
    """#790: Left column and Right column show two columns from the width where each is at least 560 points, not from 2 x 1200. At 1512 x 982 two cards share a vertical band;
    below the width they stack, and the app says so (the Move to menu names the narrow window)."""
    set_graph_place(d, fx, "on")
    try:
        overview_ready(d)
        d.wait(lambda: "graph" in d.ask("overview")["visible"], 60, "the graph card")
        d.ask("overviewact", do="move", card="threads", to="left")
        d.ask("overviewact", do="move", card="graph", to="right")
        d.ask("size", width=LAPTOP[0], height=LAPTOP[1], dark=False)
        time.sleep(SETTLE + 1)
        t, g = card_boxes(d, "threads", "graph")                         # (top, bottom, left, right)
        assert d.ask("overview")["narrow"] is False, "the app calls a laptop window narrow"
        assert t[0] < g[1] and g[0] < t[1], "at %dx%d Threads (left) and the graph (right) do not share a vertical band: %s, %s" % (LAPTOP[0], LAPTOP[1], t, g)
        assert t[3] <= g[2] + 1, "the two columns overlap across: %s, %s" % (t, g)
        assert t[3] - t[2] >= 560 - 1 and g[3] - g[2] >= 560 - 1, "a column is under 560 points: %s, %s" % (t, g)
        d.ask("size", width=1100, height=LAPTOP[1], dark=False)
        time.sleep(SETTLE + 1)
        t, g = card_boxes(d, "threads", "graph")
        assert d.ask("overview")["narrow"] is True, "the app does not say the window is too narrow for columns"
        assert t[1] <= g[0] + 1 or g[1] <= t[0] + 1, "in a narrow window the two cards do not stack: %s, %s" % (t, g)
    finally:
        d.ask("size", width=1200, height=800, dark=False)
        d.ask("overviewact", do="reset")
        set_graph_place(d, fx, None)


PAGE_TITLES = ("(function(){var n=0;[].forEach.call(document.querySelectorAll('h1,h2,h3,h4,summary'),function(e){"
               "if(e.getClientRects().length&&/^\\s*Explore\\s*$/.test(e.textContent))n++});return n})()")


def case_the_graph_card_shows_one_explore_title_and_the_graph_fills_it(d, fx, base):
    """#791: inside the Overview's graph card the page draws the graph and its controls, no title, margin or frame; the app's card has the one title."""
    set_graph_place(d, fx, "on")
    try:
        overview_ready(d)
        d.wait(lambda: "graph" in d.ask("overview")["visible"], 60, "the graph card")
        d.wait(lambda: d.ask("cardjs", code="document.readyState").get("result") == "complete", 30, "the card's page")
        assert card_js(d, "document.documentElement.classList.contains('excard')") is True, "the page is not told it is in a card"
        assert card_js(d, PAGE_TITLES) == 0, "the card's page draws its own Explore title"
        assert card_js(d, "getComputedStyle(document.querySelector('.exview')).paddingTop") == "0px", "the page keeps a margin in the card"
        assert card_js(d, "getComputedStyle(document.querySelector('.exview>details.card')).borderTopWidth") == "0px", "the page keeps a frame in the card"
        h = card_js(d, "document.querySelector('.gwrap').getBoundingClientRect().height")
        total = card_js(d, "window.innerHeight")
        assert h >= total - 90, "the graph is %s points of the card's %s: it does not fill it (%s)" % (h, total, card_js(d, "JSON.stringify([].map.call(document.querySelectorAll('.exview,.exview>details,.exview>details>.body,.gwrap,.glegend,.gsum'),function(e){var r=e.getBoundingClientRect();return [e.className||e.tagName,Math.round(r.top),Math.round(r.height),getComputedStyle(e).display]}))"))
        # the card's own title is the Overview's: the card's box holds one
        assert "graph" in native_cards(d)
    finally:
        set_graph_place(d, fx, None)


SCROLL_PANEL = ("(function(){var p=document.getElementById('gpop');p.hidden=false;p.innerHTML='<h4>Many links</h4><div class=\"glinks\">'+"
                "Array.apply(null,Array(90)).map(function(_,i){return '<button type=\"button\"><i></i><span>note '+i+'</span></button>'}).join('')+'</div>';"
                "p.scrollTop=0;var r=p.getBoundingClientRect();return JSON.stringify({x:r.left+r.width/2,y:r.top+Math.min(r.height,200)/2,h:p.scrollHeight>p.clientHeight})})()")


def hover_card(d, x, y, selector=None):
    """The pointer moved over a point of the card's page: a mouse move on the element there, as the page hears it."""
    card_js(d, "(function(){var e=document.elementFromPoint(%s,%s);e.dispatchEvent(new MouseEvent('mousemove',{bubbles:true,clientX:%s,clientY:%s}));return 0})()" % (x, y, x, y))


def case_a_scroll_over_the_details_panel_moves_it_and_over_the_graph_moves_the_overview(d, fx, base):
    """#797: over a part of the card's page that scrolls, the wheel moves that part; over the graph it moves the Overview; at the part's end it goes on to the Overview."""
    set_graph_place(d, fx, "on")
    try:
        overview_ready(d)
        d.wait(lambda: "graph" in d.ask("overview")["visible"], 60, "the graph card")
        d.ask("overviewact", do="move", card="graph", to="top", before="waiting-now")
        d.ask("size", width=1200, height=700, dark=False)
        d.wait(lambda: d.ask("cardjs", code="document.readyState").get("result") == "complete", 30, "the card's page")
        time.sleep(SETTLE + 1)
        panel = json.loads(card_js(d, SCROLL_PANEL))
        assert panel["h"], "the panel the case fills does not scroll (%s)" % card_js(d, "(function(){var p=document.getElementById('gpop'),c=getComputedStyle(p);return JSON.stringify([p.hidden,c.display,c.overflowY,c.maxHeight,p.scrollHeight,p.clientHeight,p.getBoundingClientRect().height,p.children.length])})()")
        gbox = json.loads(card_js(d, "(function(){var r=document.getElementById('gcv').getBoundingClientRect();return JSON.stringify({x:r.left+60,y:r.top+r.height/2})})()"))
        # over the graph: the Overview moves, the panel does not
        hover_card(d, gbox["x"], gbox["y"])
        d.wait(lambda: d.ask("cardwheel", dy=0)["over"] is False, 10, "the app to hear that the pointer is over the graph")
        before = card_js(d, "document.getElementById('gpop').scrollTop")
        r = d.ask("cardwheel", dy=-240, x=gbox["x"], y=gbox["y"])
        assert r["made"] and r["range"] > 50, "the Overview has nothing to scroll, so the case would prove nothing: %s" % r
        assert r["sent"] and r["sent"][-1] is False, "a scroll over the graph went to the page: %s" % r
        assert r["after"] > r["before"], "a scroll over the graph did not move the Overview: %s" % r
        assert card_js(d, "document.getElementById('gpop').scrollTop") == before, "a scroll over the graph moved the panel"
        # over the panel: the scroll goes to the page, not to the Overview. (A wheel event made by the case has no window, so WebKit itself does not scroll the
        # panel for it: the panel's own scroll is the page's, and the case holds where the app sends the event and what the page reports.)
        d.ask("cardwheel", dy=500, x=gbox["x"], y=gbox["y"])                      # the Overview back to the top
        card_js(d, "document.getElementById('gpop').scrollTop=0")
        hover_card(d, panel["x"], panel["y"])
        d.wait(lambda: d.ask("cardwheel", dy=0)["over"] is True and d.ask("cardwheel", dy=0)["atTop"] is True, 10, "the app to hear that the pointer is over the panel, at its top")
        r = d.ask("cardwheel", dy=-240, x=panel["x"], y=panel["y"])
        assert r["sent"][-1] is True, "a scroll over the panel did not go to the page: %s" % r
        assert r["after"] == r["before"], "a scroll over the panel moved the Overview: %s" % r
        r = d.ask("cardwheel", dy=240, x=panel["x"], y=panel["y"])              # up, at the panel's top: nothing left to scroll there
        assert r["sent"][-1] is False, "a scroll up at the panel's top did not go on to the Overview: %s" % r
        # the panel moves under the page's own scroll (what a wheel does to it), and the page tells the app it is at its end
        card_js(d, "(function(){var p=document.getElementById('gpop');p.scrollTop=p.scrollHeight;return 0})()")
        d.wait(lambda: d.ask("cardwheel", dy=0)["atBottom"] is True, 10, "the app to hear that the panel is at its end")
        assert d.ask("cardwheel", dy=0)["atTop"] is False
        r = d.ask("cardwheel", dy=240, x=panel["x"], y=panel["y"])              # up from the end: the panel's
        assert r["sent"][-1] is True, "a scroll up from the panel's end did not go to the page: %s" % r
        r = d.ask("cardwheel", dy=-240, x=panel["x"], y=panel["y"])             # down at the end: the Overview's
        assert r["sent"][-1] is False, "at the panel's end the scroll did not go on to the Overview: %s" % r
        assert r["after"] > r["before"], "at the panel's end the Overview did not move: %s" % r
        # a gesture is decided when it begins and kept to the end of its momentum: one that begins on the graph and moves onto the panel stays the Overview's, and the reverse
        card_js(d, "document.getElementById('gpop').scrollTop=0")
        def gesture(start, end):
            hover_card(d, start["x"], start["y"])
            d.wait(lambda: d.ask("cardwheel", dy=0)["over"] is (start is panel), 10, "the pointer to be where the gesture begins")
            n = len(d.ask("cardwheel", dy=0)["sent"])
            d.ask("cardwheel", dy=-60, x=start["x"], y=start["y"], phase=1)
            hover_card(d, end["x"], end["y"])
            d.wait(lambda: d.ask("cardwheel", dy=0)["over"] is (end is panel), 10, "the pointer to cross onto the other part")
            for dy, phase, momentum in ((-60, 2, 0), (-30, 4, 0), (-20, 0, 1), (-10, 0, 2), (-1, 0, 3)):
                kw = {"phase": phase} if phase else {"momentum": momentum}
                r = d.ask("cardwheel", dy=dy, x=end["x"], y=end["y"], **kw)
            return r["sent"][n:]
        went = gesture(gbox, panel)
        assert len(went) >= 5 and went == [False] * len(went), "a gesture that began on the graph switched to the panel half way: %s" % went
        went = gesture(panel, gbox)
        assert len(went) >= 5 and went == [True] * len(went), "a gesture that began on the panel switched to the Overview half way: %s" % went
    finally:
        d.ask("size", width=1200, height=800, dark=False)
        d.ask("overviewact", do="reset")
        set_graph_place(d, fx, None)


# C3 (0.91.1): the card's buttons as rendered. The 0.91.0 card drew its buttons link-style, which the accessibility tree has as links: a read for
# buttons found none in the card, and the cases compared only the lines the model held (PAGE_NEEDS_LINES), never the views.
def card_buttons_in_the_tree(d):
    """The AXButton and AXLink elements inside the Waiting on you now card, from the app's own accessibility tree, less the card's own Fold and Hide:
    [(role, label)]. The card is found by its identifier, and a control counts when it lies inside the card's box."""
    items = d.ask("axtree")["items"]
    cards = [e for e in items if e["ident"] == "overview-card-waiting-now"]
    assert cards, "the accessibility tree has no card for Waiting on you now"
    c = cards[0]
    out = []
    for e in items:
        if e["role"] not in ("AXButton", "AXLink") or e["w"] <= 0.5 or e["h"] <= 0.5:
            continue
        if e["x"] >= c["x"] - 1 and e["x"] + e["w"] <= c["x"] + c["w"] + 1 and e["y"] >= c["y"] - 1 and e["y"] + e["h"] <= c["y"] + c["h"] + 1:
            out.append((e["role"], e["label"]))
    return out


def page_card_button_labels(lines):
    """The labels of the buttons the page's own card has, from PAGE_NEEDS_LINES: each need's, and each part's (late action, follow-up, note). Pure."""
    out = []
    for l in lines:
        if l.startswith("    need: "):
            out += [x for x in l.split(" | ")[3].split(", ") if x]
        elif l.startswith("      ") and ": " in l:
            out += [x for x in l.rsplit(" | ", 1)[1].split(", ") if x]
    return out


def case_every_row_of_waiting_on_you_now_has_the_pages_buttons_in_the_accessibility_tree(d, fx, base):
    """Read as a screen reader reads it, the card has one button for each button the page's card has, with the page's label, and no link. A read of the model's
    lines does not show a button the view draws as something else."""
    overview_ready(d)
    d.wait(lambda: d.ask("worklist").get("needsDrawn"), 90, "the app to draw Waiting on you now")
    was = same_zone(d)
    try:
        page = json.loads(d.js(PAGE_NEEDS_LINES))
        lines = [l for l in page if l.startswith("    need: ") or l.startswith("      ")]
        want = sorted(page_card_button_labels(lines))
        assert want, "the page's card has no button"

        def read():
            got = card_buttons_in_the_tree(d)
            lead = next(l for l in d.ask("worklist", rows=True)["rows"] if l.startswith("waiting: "))[len("waiting: "):]
            return got, sorted(label for role, label in got if role == "AXButton" and label not in ("Fold " + lead, "Open " + lead, "Hide " + lead))
        try:
            d.wait(lambda: read()[1] == want, 15, "the app's card in the zone in view")
        except AssertionError:
            pass                                    # the assertion below says what differs
        got, shown = read()
        links = [label for role, label in got if role == "AXLink"]
        assert not links, "the card has links in the accessibility tree, not buttons: %s" % links
        assert shown == want, "the card's buttons in the accessibility tree are %s, the page's are %s" % (shown, want)
    finally:
        d.ask("shellplace", zone=was or "")


case_every_row_of_waiting_on_you_now_has_the_pages_buttons_in_the_accessibility_tree.seed = "overview"


def case_open_the_list_on_a_late_action_row_lands_on_the_todo_tab(d, fx, base):
    """The press a screen reader sends to the button of the late-actions row does what the page's button does: the Todo tab is shown."""
    overview_ready(d)
    d.wait(lambda: d.ask("worklist").get("needsDrawn"), 90, "the app to draw Waiting on you now")
    d.wait(lambda: any(l.startswith("    need: ") and "Open the list" in l for l in d.ask("worklist", rows=True)["rows"]), 20, "the late-actions row")
    assert d.ask("todo")["selected"] == "overview"
    r = d.ask("axtree", press={"role": "AXButton", "label": "Open the list", "nth": 0})
    assert r.get("pressed") == 0 and r.get("count", 0) >= 1, "no button Open the list in the accessibility tree to press: %s" % r
    d.wait(lambda: d.ask("todo")["selected"] == "todo", 15, "the Todo tab after Open the list")
    d.ask("todoact", do="tab", tab="overview")


case_open_the_list_on_a_late_action_row_lands_on_the_todo_tab.seed = "overview"


CASES = [("edit survives a build", case_edit_survives_a_build),
         ("it survives a loss of focus", case_edit_survives_a_loss_of_focus),
         ("one click sends one request", case_one_click_one_request),
         ("an older build that finishes last loses", case_an_older_build_that_finishes_last_loses),
         ("a dialog holds the page", case_a_dialog_holds_the_page),
         ("a drag holds the page", case_a_drag_holds_the_page),
         ("a saved setting does not hold the page", case_a_saved_setting_does_not_hold_the_page),
         ("a search typed and cleared or left does not hold the page", case_a_search_typed_and_cleared_or_left_does_not_hold_the_page),
         ("a refusal only says how to see the newer page", case_a_refusal_only_says_how_to_see_the_newer_page),
         ("a refusal under typed text says how to see the newer page", case_a_refusal_under_typed_text_says_how_to_see_the_newer_page),
         ("ticks waiting survive a build", case_ticks_waiting_survive_a_build),
         ("three builds make one load", case_three_builds_make_one_load),
         ("nothing to lose loads as before", case_nothing_to_lose_loads_as_before),
         ("a saved action builds at once", case_a_saved_action_builds_at_once),
         ("a reply that is not saved builds with the check", case_a_reply_that_is_not_saved_builds_with_the_check),
         ("an older action script still asks for the page", case_an_older_action_script_still_asks_for_the_page),
         ("a clock set back does not pass over new pages", case_a_clock_set_back_does_not_pass_over_new_pages),
         ("the window has a smallest width", case_the_window_has_a_smallest_width),
         ("the menu and the panel say the page's rows", case_the_menu_and_the_panel_say_the_page_rows),
         ("the helper starts and the menu reads its document", case_the_helper_starts_and_the_menu_reads_its_document),
         ("a note edited with the window closed shows in the menu", case_a_note_edited_with_the_window_closed_shows_in_the_menu_within_two_seconds),
         ("a job, a check result and a session reach the menu", case_a_job_a_check_result_and_a_session_reach_the_menu_with_no_note_changed),
         ("a killed helper is replaced", case_a_killed_helper_is_replaced_and_the_menu_shows_the_action),
         ("an older document is dropped", case_an_older_document_is_dropped_and_a_restarted_helpers_first_are_applied),
         ("after the Mac wakes everything is read again", case_after_the_mac_wakes_everything_is_read_again),
         ("the helper gets the request for the duties", case_the_helper_gets_the_request_for_the_duties),
         ("the helper gets none of the test variables", case_the_helper_gets_none_of_the_test_variables),
         ("a helper of another protocol sends the app back to the page", case_a_helper_of_another_protocol_sends_the_app_back_to_the_pages_rows),
         ("without a helper the page fills the menu", case_without_a_helper_the_page_fills_the_menu_and_actions_work),
         ("the menu keeps the choices the page stored", case_the_menu_keeps_the_choices_the_page_stored),
         ("the update from the last release keeps the saved choices", case_the_update_from_the_last_release_keeps_the_saved_choices),
         ("a reply that never comes ends lost and the zone is free", case_a_reply_that_never_comes_ends_lost_and_the_zone_is_free),
         ("a restart in the middle shows the end once", case_a_restart_in_the_middle_shows_the_end_once),
         ("the same reply twice is applied once", case_the_same_reply_twice_is_applied_once),
         ("the app and the web Overview agree a zone is busy", case_the_app_and_the_web_overview_agree_a_zone_is_busy),
         ("an older app with the new page still acts", case_an_older_app_with_the_new_page_still_acts),
         ("a new app with an older page leaves the page's own state alone", case_a_new_app_with_an_older_page_leaves_the_pages_own_state_alone),
         ("a search in the apps threads list shows what the pages search shows", case_a_search_in_the_apps_threads_list_shows_what_the_pages_search_shows),
         ("park and wake in the apps list are the web buttons request", case_park_and_wake_in_the_apps_list_are_the_web_buttons_request),
         ("a cmux session reaches the apps lists with no note changed", case_a_cmux_session_reaches_the_apps_lists_with_no_note_changed),
         ("the app draws your work and the page hides its card", case_the_app_draws_your_work_and_the_page_hides_its_card),
         ("a late tab from the page does not overwrite the tab the app chose", case_a_late_tab_from_the_page_does_not_overwrite_the_tab_the_app_chose),
         ("the app draws waiting on you now and the page hides its card", case_the_app_draws_waiting_on_you_now_and_the_page_hides_its_card),
         ("a waiting button reaches only its own row", case_a_waiting_button_reaches_only_its_own_row),
         ("a launcher change reaches the apps lists", case_a_launcher_change_reaches_the_apps_lists),
         ("the app draws the tab row and the todo tab", case_the_app_draws_the_tab_row_and_the_todo_tab),
         ("an older app gets the pages todo tab and row", case_an_older_app_gets_the_pages_todo_tab_and_row),
         ("a page that does not say its tabs keeps its own row", case_a_page_that_does_not_say_its_tabs_keeps_its_own_row),
         ("a machine with an outbox keeps the pages todo tab", case_a_machine_with_an_outbox_keeps_the_pages_todo_tab),
         ("a native tick is the web ticks request and a refused one puts the box back", case_a_native_tick_is_the_web_ticks_request_and_a_refused_one_puts_the_box_back),
         ("the selected line stays selected after an edit changes its key", case_the_selected_line_stays_selected_after_an_edit_changes_its_key),
         ("a session editing todo md updates the list and the draft stays", case_a_session_editing_todo_md_updates_the_list_and_the_draft_stays),
         ("native todo and web overview agree a zone is busy", case_native_todo_and_web_overview_agree_a_zone_is_busy),
         ("a click on a name opens the note the page link opens", case_a_click_on_a_name_opens_the_note_the_page_link_opens),
         ("the native tab says what the page tab says", case_the_native_tab_says_what_the_page_tab_says),
         ("a line typed in the tab is added", case_a_line_typed_in_the_tab_is_added_with_its_zone_thread_and_date),
         ("every row's action text starts at one place in the native tab", case_every_rows_action_text_starts_at_one_place_in_the_native_tab),
         ("a click on a name of a note that is no hub or thread gives no place", case_a_click_on_a_name_of_a_note_that_is_no_hub_or_thread_gives_no_place),
         ("a helper that stops with the tab on gives the page its tab back", case_a_helper_that_stops_with_the_tab_on_gives_the_page_its_tab_back),
         ("explore keeps its zone, its preview, its open action and its count in its own view", case_explore_keeps_its_zone_its_preview_its_open_action_and_its_count_in_its_own_view),
         ("a request that changes a thread is refused in the explore view", case_a_request_that_changes_a_thread_is_refused_in_the_explore_view),
         ("find started in one surface shows in each", case_find_started_in_one_surface_shows_in_each),
         ("the counts are the same on the page, the menu, the panel and the icon", case_the_counts_are_the_same_on_the_page_the_menu_the_panel_and_the_icon),
         ("one action's feedback is the same in the page and the view", case_one_actions_feedback_is_the_same_in_the_page_and_the_view),
         ("the explore view stays on its page, takes no find from it and offers a new session", case_the_explore_view_stays_on_its_page_takes_no_find_from_it_and_offers_a_new_session),
         ("a graph choice made on the page is read in the explore view", case_a_graph_choice_made_on_the_page_is_read_in_the_explore_view),
         ("the app's rename shows its plan before it writes and cancel writes nothing", case_the_apps_rename_shows_its_plan_before_it_writes_and_cancel_writes_nothing),
         ("the app's rename sends the web dialog's request once and undo puts it back", case_the_apps_rename_sends_the_web_dialogs_request_once_and_undo_puts_it_back),
         ("the app's rename plan says what the page's dialog says and an app without it gets the page's dialog", case_the_apps_rename_plan_says_what_the_pages_dialog_says_and_an_app_without_it_gets_the_page_dialog),
         ("this app with the last release's page_action renames and undo puts it back", case_this_app_with_the_last_releases_page_action_renames_and_undo_puts_it_back),
         ("each dialog the app draws shows its plan before it writes and cancel writes nothing", case_each_dialog_shows_its_plan_before_it_writes_and_cancel_writes_nothing),
         ("each dialog the app draws sends the web dialog's request once", case_each_dialog_sends_the_web_dialogs_request_once),
         ("the app's layout dialog asks for its plan first and changes the project only on its confirm", case_the_apps_layout_dialog_asks_for_its_plan_first_and_changes_the_project_only_on_its_confirm),
         ("a held return confirms nothing and a page message does not replace a dialog", case_a_held_return_confirms_nothing_and_a_page_message_does_not_replace_a_dialog),
         ("the Overview is one surface", case_the_overview_is_one_surface),
         ("every tab shows the same one head", case_every_tab_shows_the_same_one_head),
         ("the head's built words follow the page shown", case_the_heads_built_words_follow_the_page_shown),
         ("the head's buttons refresh, open the graph and settings", case_the_heads_buttons_refresh_open_the_graph_and_settings),
         ("Settings left open by a page that loads again gives the app its Overview back", case_settings_left_open_by_a_page_that_loads_again_gives_the_app_its_overview_back),
         ("Reset view clears the app's Overview layout", case_reset_view_clears_the_apps_overview_layout),
         ("the head's graph button goes to the card when there is one, else the window", case_the_heads_graph_button_goes_to_the_card_when_there_is_one_else_the_window),
         ("the head's theme buttons switch the app and the page", case_the_heads_theme_buttons_switch_the_app_and_the_page),
         ("the app draws the whole Overview and the page's own is back without the helper", case_the_app_draws_the_whole_overview),
         ("the app draws the whole Overview on 70 pieces of work", case_the_app_draws_the_whole_overview_on_70_pieces_of_work),
         ("a card moved, hidden or dragged stays so after a rebuild and a restart", case_a_card_moved_hidden_or_dragged_stays_so_after_a_rebuild_and_a_restart),
         ("the layout the page kept is read once, and a layout that cannot be read gives the default order", case_the_layout_the_page_kept_is_read_once),
         ("the Waiting card keeps its buttons when the page's saved layout put it on another tab or hid it", case_the_waiting_card_keeps_its_buttons_when_the_pages_saved_layout_put_it_on_another_tab_or_hid_it),
         ("a click on a waiting row acts only when its first button is a link", case_a_click_on_a_waiting_row_acts_only_when_its_first_button_is_a_link),
         ("a layout made by the last release survives the update", case_a_layout_made_by_the_last_release_survives_the_update),
         ("the page's own Park and Wake buttons are still the app's", case_the_pages_own_park_and_wake_buttons_are_still_the_apps),
         ("a thought left in the page shows once at the top of the Overview", case_a_thought_left_in_the_page_shows_once_at_the_top_of_the_overview),
         ("the graph card is Explore's own view with its grip, Move to and Hide", case_the_graph_card_is_explores_own_view_with_its_grip_move_and_hide),
         ("the graph switch takes the card off and is kept", case_the_graph_switch_takes_the_card_off_and_is_kept),
         ("a left and a right card sit side by side on a laptop and stack when narrow", case_a_left_and_a_right_card_sit_side_by_side_on_a_laptop_and_stack_when_narrow),
         ("the graph card shows one Explore title and the graph fills it", case_the_graph_card_shows_one_explore_title_and_the_graph_fills_it),
         ("a scroll over the details panel moves it and over the graph moves the Overview", case_a_scroll_over_the_details_panel_moves_it_and_over_the_graph_moves_the_overview),
         ("every row of Waiting on you now has the page's buttons in the accessibility tree", case_every_row_of_waiting_on_you_now_has_the_pages_buttons_in_the_accessibility_tree),
         ("Open the list on a late-action row lands on the Todo tab", case_open_the_list_on_a_late_action_row_lands_on_the_todo_tab)]


def notes_of(fx: Fixture):
    """What the fixture's notes hold now, by file. A case may leave one added or changed (a thread started for the helper to find), and the
    page built at install is then older than the workspace: the helper reads the notes as they are, the page put back says what they were."""
    return sorted((str(f.relative_to(fx.ws)), hashlib.sha256(f.read_bytes()).hexdigest())
                  for top in ("Zones", "Wikis") for f in (fx.ws / top).rglob("*.md") if f.is_file())


def wait_for_builds(fx: Fixture, seconds=120):
    """A build the closed app started (after a refused action, say) must end before the next case, or the page it
    publishes, numbered later than the next case's own, would stand in its way."""
    end = time.time() + seconds
    while time.time() < end:
        if subprocess.run(["pgrep", "-f", str(fx.ws / "System" / "status" / "status.py")], capture_output=True).returncode != 0:
            return
        time.sleep(0.5)


def take_width_shots(d, out: Path):
    """The Todo tab at the window's least width and at 1280, light and dark, as the app draws it."""
    out.mkdir(parents=True, exist_ok=True)
    native = native_ready(d).get("enabled")
    if native:
        d.ask("todoact", do="tab", tab="todo")      # the app's own tab, drawn from the helper's document
    else:
        add_long_rows(d)                  # the long lines the width was measured with
    for width in (WIDTH_LEAST, 1280):
        for dark in (False, True):
            d.ask("size", width=width, height=800, dark=dark)
            time.sleep(1.5)
            path = out / ("%s-%d-%s.png" % ("todo-native" if native else "todo", width, "dark" if dark else "light"))
            assert d.ask("snapshot", path=str(path)).get("ok"), "no snapshot of the window"
            print("shot  %s" % path)


def take_shots(d, fx, base, out: Path):
    """The window while a newer page waits, as the app draws it, light and dark, narrow and wide. The app draws its own
    window into the file: no screen is read and no permission is asked."""
    out.mkdir(parents=True, exist_ok=True)
    d.js(ADD_DRAFT)                       # text in a field the page holds a draft in: a search box no longer counts as one to lose
    settle_page(d, fx, base, "b")
    time.sleep(SETTLE)
    assert WAITING in d.state()["subtitle"], "the window did not say a page is waiting"
    for width in (390, 1280):
        for dark in (False, True):
            d.ask("size", width=width, height=800, dark=dark)
            time.sleep(1.5)
            path = out / ("waiting-%d-%s.png" % (width, "dark" if dark else "light"))
            assert d.ask("snapshot", path=str(path)).get("ok"), "no snapshot of the window"
            print("shot  %s" % path)


# A window of another app, to stand in front while the cases run: a few lines of AppKit, compiled into the run's own folder, with no
# Dock icon and nothing of a user's. It writes a file when it has become the active app and another when it has stopped being one, so
# a case that took the keys, or the front, from "the app the person works in" shows.
FRONT_SWIFT = """import AppKit
let marks = CommandLine.arguments[1]
final class Front: NSObject, NSApplicationDelegate {
    func applicationDidBecomeActive(_ n: Notification) { FileManager.default.createFile(atPath: marks + "/active", contents: Data()) }
    func applicationDidResignActive(_ n: Notification) { FileManager.default.createFile(atPath: marks + "/resigned", contents: Data()) }
}
let app = NSApplication.shared
let front = Front()
app.delegate = front
app.setActivationPolicy(.accessory)
let window = NSWindow(contentRect: NSRect(x: 40, y: 40, width: 320, height: 200), styleMask: [.titled], backing: .buffered, defer: false)
window.title = "Standing in front"
window.makeKeyAndOrderFront(nil)
app.activate(ignoringOtherApps: true)
app.run()
"""


class FrontApp:
    """The stand-in for another app, started before the cases and asked, at the end, whether it was ever put behind."""

    def __init__(self, base: Path):
        self.marks = base / "front-marks"
        self.marks.mkdir()
        src = base / "front.swift"
        src.write_text(FRONT_SWIFT, encoding="utf-8")
        exe = base / "front"
        run(["xcrun", "swiftc", "-Onone", "-o", str(exe), str(src)], dict(os.environ))
        self.proc = subprocess.Popen([str(exe), str(self.marks)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        end = time.time() + 15
        while time.time() < end and not (self.marks / "active").exists():
            time.sleep(0.2)
        if not (self.marks / "active").exists():
            self.stop()
            raise Cannot("the stand-in app did not come to the front: no case can say what happens with another app in front.")

    def still_in_front(self) -> bool:
        return not (self.marks / "resigned").exists()

    def stop(self):
        self.proc.terminate()                    # the one process this tool started itself
        try:
            self.proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.proc.kill()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Run the app cases on a scratch app and a fixture workspace.")
    ap.add_argument("--only", action="append", default=[], metavar="WORD", help="run the cases whose name has this word (repeatable)")
    ap.add_argument("--list", action="store_true", help="name the cases and stop")
    ap.add_argument("--shots", metavar="DIR", help="take the four pictures of the waiting subtitle into DIR, and run no case")
    ap.add_argument("--width-shots", metavar="DIR", help="take the Todo tab at the least width and at 1280, light and dark, into DIR, and run no case")
    ap.add_argument("--mixed", action="store_true", help="run the two mixed-version cases of the app's own Todo tab: this app with v0.88.0's page_action.py, and v0.88.0's app on this page")
    ap.add_argument("--mixed-shared", action="store_true", help="run the two mixed-version cases of the shared state and Explore's view: the last release's app on this page, and this app with the last release's page_action.py")
    ap.add_argument("--mixed-dialogs", action="store_true", help="run the mixed-version cases of the dialogs the app draws: the last release's app and the one before this run's, each on this page, and this app with the last release's page_action.py")
    ap.add_argument("--fail-first", nargs="?", const="v0.89.1", metavar="REF", help="REF (the last release by default) is the tree whose app the cases run against. Run the five cases of the shared state and Explore's view against the last release's app: each must fail there, as its test failed before the work was done")
    ap.add_argument("--fail-first-on", metavar="REF", help="run the cases --only chooses against the app of REF (the tree before the work), built from REF's "
                    "extras/status/app on this fixture: each must fail there. A case that passes there proves nothing, and the run fails")
    ap.add_argument("--fail-first-settings", metavar="REF", help="run the cases of the Settings the app draws (0.93.0) against the app of REF, the tree before the work: each must fail there")
    ap.add_argument("--front", action="store_true", help="run with a window of another app in front, and fail if a case takes the front or the keys from it")
    ap.add_argument("--g1-shot", metavar="PATH", help="where the case *the Overview is one surface* saves its pictures, one per size and graph state: a folder, or a path ending .png taken as a stem (a temporary folder by default)")
    ap.add_argument("--g2-size", action="append", default=[], metavar="WxH", help="the size the case *the Overview is one surface* measures, such as 1400x900 (repeatable; 1400x900 and 2560x1440 by default)")
    ap.add_argument("--app-from", metavar="REF", help="run the cases that name a seed on the app of REF (a tag or a commit) instead of this tree's: REF's extras/status is built "
                    "with this tree's AppDrive.swift laid over it, which adds only the drive's `viewtree` command, so the case can read what REF's window holds")
    ap.add_argument("--swift-cache", metavar="DIR", help="keep the app's compiled binaries in DIR and copy them when the sources, flags, SDK and compiler "
                    "are the same (make-app.sh's GARRICK_SWIFT_CACHE); every later build step still runs. Off by default. A GARRICK_SWIFT_CACHE already "
                    "set reaches make-app.sh too")
    ap.add_argument("--keep", action="store_true", help="leave the fixture and the app where they are, and say where")
    args = ap.parse_args(argv)
    if args.swift_cache:      # S2 (0.97.0): every build of this run, the fixture's, a seed's or an older tree's, reads the same folder
        os.environ["GARRICK_SWIFT_CACHE"] = str(Path(args.swift_cache).expanduser().resolve())
    if args.list:
        for name, _ in CASES:
            print(name)
        return 0
    chosen = [(n, f) for n, f in CASES if not args.only or any(w.lower() in n.lower() for w in args.only)]
    if sys.platform != "darwin":
        print("app_check: the cases run in the Mac app's own web view; nothing run here.", file=sys.stderr)
        return 2
    base = Path(tempfile.mkdtemp(prefix="garrick-app-check-"))
    failed = 0
    front = None
    G1_SHOT["path"] = args.g1_shot
    G2_ONLY["sizes"] = args.g2_size or None
    only_seed = bool(chosen) and all(getattr(c, "seed", None) for _, c in chosen) and not (args.shots or args.width_shots or args.mixed or args.mixed_shared or args.mixed_dialogs or args.fail_first or args.fail_first_on)
    try:
        fx = Fixture(base)
        if only_seed:
            app, original = None, ""
        else:
            fx.install()
            app = fx.build_app(base / "app")
            refuse_unless_scratch(app)
            original = fx.page.read_text(encoding="utf-8")
            notes = notes_of(fx)
        if args.shots:
            d = Drive(app, fx, base / "app-shots.log")
            try:
                take_shots(d, fx, original, Path(args.shots))
            finally:
                d.close()
            return 0
        if args.width_shots:
            d = Drive(app, fx, base / "app-width-shots.log")
            try:
                take_width_shots(d, Path(args.width_shots))
            finally:
                d.close()
            return 0
        if args.mixed:
            import app_compare
            for label, case, which in (("this app with v0.88.0's page_action.py", case_this_app_with_the_last_releases_page_action_ticks_natively, app),
                                       ("v0.88.0's app with this page", case_the_last_releases_app_with_this_page_keeps_the_todo_tab_usable, None)):
                fx.put(original)
                if which is None:
                    tree = app_compare.archive_tree("v0.88.0", base / "old-tree")
                    which = app_compare.build(tree, fx.ws, base / "old-app", base, "old")
                d = Drive(which, fx, base / ("app-mixed-%d.log" % failed), live=getattr(case, "live", False))
                try:
                    case(d, fx, original)
                    print("pass  %s" % label)
                except AssertionError as e:
                    failed += 1
                    print("FAIL  %s: %s" % (label, e))
                finally:
                    d.close()
                    wait_for_builds(fx)
            return 1 if failed else 0
        if args.fail_first:
            import app_compare
            tree = app_compare.archive_tree(args.fail_first, base / "old-tree")
            which = app_compare.build(tree, fx.ws, base / "old-app", base, "old")
            for name, case in [c for c in CASES if c[0] in (SHARED_FIVE if args.fail_first == LAST_RELEASE else SHARED_FIVE[-2:])]:
                fx.put(original)
                d = Drive(which, fx, base / "app-ff.log")
                try:
                    case(d, fx, original)
                    print("PASSED (the case proves nothing)  %s" % name)
                    failed += 1
                except Exception as e:
                    print("failed first, as it must  %s: %s" % (name, str(e)[:120]))
                finally:
                    d.close()
                    wait_for_builds(fx)
            return 1 if failed else 0
        if args.fail_first_on:
            import app_compare
            tree = app_compare.archive_tree(args.fail_first_on, base / "old-tree-on")
            which = app_compare.build(tree, fx.ws, base / "old-app-on", base, "oldon")
            for name, case in chosen:
                if getattr(case, "seed", None):
                    print("not run (a seed case: use --app-from)  %s" % name)
                    continue
                fx.put(original)
                if getattr(case, "no_page", False):
                    fx.page.unlink()
                d = None
                try:
                    d = Drive(which, fx, base / "app-ffon.log", live=getattr(case, "live", False), page=not getattr(case, "no_page", False))
                    case(d, fx, original)
                    print("PASSED (the case proves nothing)  %s" % name)
                    failed += 1
                except Exception as e:
                    print("failed first, as it must  %s: %s" % (name, str(e)[:160]))
                finally:
                    if d:
                        d.close()
                    wait_for_builds(fx)
            return 1 if failed else 0
        if args.fail_first_settings:
            import app_compare
            tree = app_compare.archive_tree(args.fail_first_settings, base / "old-tree")
            which = app_compare.build(tree, fx.ws, base / "old-app", base, "old")
            for name, case in [c for c in CASES if c[0].startswith("Settings")]:
                fx.put(original)
                d = Drive(which, fx, base / "app-ff.log")
                try:
                    case(d, fx, original)
                    print("PASSED (the case proves nothing)  %s" % name)
                    failed += 1
                except Exception as e:
                    print("failed first, as it must  %s: %s" % (name, str(e)[:120]))
                finally:
                    d.close()
                    wait_for_builds(fx)
            return 1 if failed else 0
        if args.mixed_shared:
            import app_compare
            for label, case, which in (("the last release's app with this page", case_the_last_releases_app_with_this_page_keeps_the_explore_card_and_find, None),
                                       ("this app with the last release's page_action.py", case_this_app_with_the_last_releases_page_action_previews_a_note_in_explore, app)):
                fx.put(original)
                if which is None:
                    tree = app_compare.archive_tree(LAST_RELEASE, base / "old-tree")
                    which = app_compare.build(tree, fx.ws, base / "old-app", base, "old")
                d = Drive(which, fx, base / ("app-mixed-%d.log" % failed), live=getattr(case, "live", False))
                try:
                    case(d, fx, original)
                    print("pass  %s" % label)
                except AssertionError as e:
                    failed += 1
                    print("FAIL  %s: %s" % (label, e))
                finally:
                    d.close()
                    wait_for_builds(fx)
            return 1 if failed else 0
        if args.mixed_dialogs:
            import app_compare
            for label, case, which, rev in (("this app with the last release's page_action.py", case_this_app_with_the_last_releases_page_action_renames_and_undo_puts_it_back, app, None),
                                            ("the last release's app with this page", case_an_older_app_with_this_page_keeps_every_dialog_usable_from_the_page, None, LAST_RELEASE),
                                            ("the app before this run's dialogs with this page", case_an_older_app_with_this_page_keeps_every_dialog_usable_from_the_page, None, BEFORE_DIALOGS)):
                fx.put(original)
                if which is None:
                    tree = app_compare.archive_tree(rev, base / ("old-tree-" + rev))
                    which = app_compare.build(tree, fx.ws, base / ("old-app-" + rev), base, "old" + rev)
                d = Drive(which, fx, base / ("app-mixed-%d.log" % failed), live=getattr(case, "live", False))
                try:
                    case(d, fx, original)
                    print("pass  %s" % label)
                except AssertionError as e:
                    failed += 1
                    print("FAIL  %s: %s" % (label, e))
                finally:
                    d.close()
                    wait_for_builds(fx)
            # Fail first: every case of the dialogs, against the app that has none, must fail there (the page has the new buttons; the app has no `dialog` command).
            tree = app_compare.archive_tree(BEFORE_DIALOGS, base / "old-tree-fail-first")
            before = app_compare.build(tree, fx.ws, base / "old-app-fail-first", base, "oldff")
            for name, case in [c for c in CASES if ("dialog" in c[0] or c[0].startswith("the app's rename")) and "older app" not in c[0] and "last release" not in c[0] and c[0] != "a dialog holds the page"]:
                fx.put(original)
                d = Drive(before, fx, base / "app-ff.log", live=getattr(case, "live", False))
                try:
                    case(d, fx, original)
                    failed += 1
                    print("PASSED ON THE OLD APP (should fail)  %s" % name)
                except (AssertionError, Exception) as e:
                    print("fails first, as wanted  %s: %s" % (name, str(e)[:80]))
                finally:
                    d.close()
                    wait_for_builds(fx)
            return 1 if failed else 0
        if args.front:
            front = FrontApp(base)
        seeded = {}
        for n, (name, case) in enumerate(chosen):
            use_fx, use_app = fx, app
            if getattr(case, "seed", None):
                if case.seed not in seeded:
                    sfx = Fixture(base / ("seed-" + case.seed))
                    sfx.install_seed(case.seed)
                    if args.app_from:
                        import app_compare
                        tree = app_compare.archive_tree(args.app_from, base / "old-tree-seed")
                        shutil.copy(ROOT / "extras" / "status" / "app" / "AppDrive.swift", tree / "AppDrive.swift")
                        os.environ.setdefault("GARRICK_SWIFT_OPT", "-Onone")
                        sapp = app_compare.build(tree, sfx.ws, base / "old-app-seed", base, "oldseed")
                    else:
                        sapp = sfx.build_app(base / ("app-seed-" + case.seed))
                    refuse_unless_scratch(sapp)
                    seeded[case.seed] = (sfx, sapp)
                use_fx, use_app = seeded[case.seed]
            else:
                # A case before this one may have left the fixture's notes changed. The page put back is then built again from the workspace as it
                # is, before the app starts: a case that holds what the helper reads against the page's card compares two readings of the same files.
                # A page that was not built again is no case run (Cannot), never a pass.
                now = notes_of(fx)
                if now != notes:
                    fx.put(original)
                    built = fx.build_page()
                    if built == original or generation_of(built) <= generation_of(original):
                        raise Cannot("the fixture's notes changed in an earlier case and its page was not built again")
                    original, notes = built, now
                fx.put(original)
            if getattr(case, "no_page", False):        # the app starts on a workspace whose page was taken away after the build (0.95.0); the next case puts it back
                use_fx.page.unlink()
            d = None
            try:
                d = Drive(use_app, use_fx, base / ("app-%d.log" % n), live=getattr(case, "live", False), page=not getattr(case, "no_page", False))
                case(d, use_fx, original)
                print("pass  %s" % name)
            except AssertionError as e:
                failed += 1
                print("FAIL  %s: %s" % (name, e))
                if os.environ.get("APP_CHECK_TRACE"):
                    traceback.print_exc()
            finally:
                if d:
                    d.close()
                wait_for_builds(use_fx)
            if front and not front.still_in_front():
                failed += 1
                print("FAIL  %s: the app in front was put behind" % name)
                front.stop()
                front = None
        if front:
            print("front  the app in front was never put behind")
    except Cannot as e:
        print("app_check: %s" % e, file=sys.stderr)
        if os.environ.get("APP_CHECK_TRACE"):
            traceback.print_exc()
        return 2
    finally:
        if front:
            front.stop()
        if args.keep:
            print("kept: %s" % base)
        else:
            shutil.rmtree(base, ignore_errors=True)
    return 1 if failed else 0


sys.path.insert(0, str(Path(__file__).resolve().parent))
import app_check_work                      # the cases of the Overview's Your work and Threads rows (0.91.1), in a file of their own

app_check_work.attach(globals())
import app_check_todo                      # the cases of the Todo tab's Threaded view (0.91.2), in a file of their own

app_check_todo.attach(globals())
import app_check_threads                   # the cases of the Threads card's lone project, zone headings and first paint (0.92.0), in a file of their own

app_check_threads.attach(globals())
import app_check_context                   # the cases of the Context queue the app draws (0.92.0), in a file of their own

app_check_context.attach(globals())
import app_check_settings                  # the cases of the Settings the app draws (0.93.0), in a file of their own

app_check_settings.attach(globals())
import app_check_status                    # the cases of the Status tab the app draws (0.93.1), in a file of their own

app_check_status.attach(globals())
import app_check_shell                     # the cases of the app's data without the page (0.95.0, run 1), in a file of their own

app_check_shell.attach(globals())
import app_check_nopage                    # the cases of the window with no page (0.97.0, P7), in a file of their own

app_check_nopage.attach(globals())


if __name__ == "__main__":
    sys.exit(main())
