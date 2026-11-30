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
WIDTH_LEAST = 830                         # the least width of the window, in points: StatusApp.swift's windowWidthLeast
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

    def __init__(self, app: Path, fx: Fixture, log: Path):
        refuse_unless_scratch(app)
        self.fx = fx
        self.n = 0
        self.lines: "Queue[dict]" = Queue()
        self.events = []
        self.log = open(log, "w")
        self.proc = subprocess.Popen([str(app / "Contents" / "MacOS" / "Garrick"), "--drive", str(fx.base)], env=fx.env,
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.log, text=True, cwd=str(fx.ws))
        threading.Thread(target=self._read, daemon=True).start()
        if not self._wait(lambda m: m.get("ready"), 60):
            raise Cannot("the scratch app did not start (see %s)" % log)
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
        m = self._wait(lambda m: m.get("id") == n, 30)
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
    assert d.js(DRAFT) == typed and d.loads() == before, "the text did not survive the return"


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
    """A search box has the page's hold only while it has the keys and text in it: cleared, or left, it lets go."""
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


def case_ticks_waiting_hold_the_page(d, fx, base):
    """A tick not yet sent holds the page; once it is sent the newer page loads."""
    d.js("document.querySelector('.trow .tick').click();0")
    before = d.loads()
    settle_page(d, fx, base, "b")
    time.sleep(1.2)
    assert d.loads() == before and d.js(MARK) == "", "the page loaded with a tick waiting"
    d.wait(lambda: d.js(MARK) == "b", 30, "the newer page, once the tick was sent")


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


def head_trouble(d, width):
    """What is cut or overlapping in the page's head at `width`, as a list of sentences; empty where it fits."""
    d.ask("size", width=width, height=800, dark=False)
    d.js(TODO_OPEN)
    time.sleep(0.5)
    return json.loads(d.js(HEAD_FIT))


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
        layout = json.loads(d.js(TODO_ROWS))
        layout["head"] = sorted(set(json.loads(d.js(HEAD_FIT))))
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
    the tab row lies over the first lines of the page; from 821 the head fits and the long Todo lines of the fixture are not cut.
    What the drag step proves: the number the window keeps (its contentMinSize) is the one measured. What it does not prove: that AppKit
    holds a user's drag to it. A frame set from code is not held, so the drive raises the width itself; AppKit's own enforcement of a drag
    is the operating system's and is not tested here."""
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
         ("ticks waiting hold the page", case_ticks_waiting_hold_the_page),
         ("three builds make one load", case_three_builds_make_one_load),
         ("nothing to lose loads as before", case_nothing_to_lose_loads_as_before),
         ("a saved action builds at once", case_a_saved_action_builds_at_once),
         ("a reply that is not saved builds with the check", case_a_reply_that_is_not_saved_builds_with_the_check),
         ("an older action script still asks for the page", case_an_older_action_script_still_asks_for_the_page),
         ("a clock set back does not pass over new pages", case_a_clock_set_back_does_not_pass_over_new_pages),
         ("the window has a smallest width", case_the_window_has_a_smallest_width),
         ("the menu and the panel say the page's rows", case_the_menu_and_the_panel_say_the_page_rows)]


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
    add_long_rows(d)                      # the long lines the width was measured with
    for width in (WIDTH_LEAST, 1280):
        for dark in (False, True):
            d.ask("size", width=width, height=800, dark=dark)
            time.sleep(1.5)
            path = out / ("todo-%d-%s.png" % (width, "dark" if dark else "light"))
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
    ap.add_argument("--front", action="store_true", help="run with a window of another app in front, and fail if a case takes the front or the keys from it")
    ap.add_argument("--keep", action="store_true", help="leave the fixture and the app where they are, and say where")
    args = ap.parse_args(argv)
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
    try:
        fx = Fixture(base)
        fx.install()
        app = fx.build_app(base / "app")
        refuse_unless_scratch(app)
        original = fx.page.read_text(encoding="utf-8")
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
        if args.front:
            front = FrontApp(base)
        for n, (name, case) in enumerate(chosen):
            fx.put(original)
            d = None
            try:
                d = Drive(app, fx, base / ("app-%d.log" % n))
                case(d, fx, original)
                print("pass  %s" % name)
            except AssertionError as e:
                failed += 1
                print("FAIL  %s: %s" % (name, e))
            finally:
                if d:
                    d.close()
                wait_for_builds(fx)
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


if __name__ == "__main__":
    sys.exit(main())
