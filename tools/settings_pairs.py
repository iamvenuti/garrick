#!/usr/bin/env python3
"""The page's Settings dialog in a headless shell, one picture or one list for each section (a development tool, not shipped).

    python3 tools/settings_pairs.py PAGE --out DIR [--width 780] [--theme light dark] [--section look ...]
    python3 tools/settings_pairs.py PAGE --measure            # the page's own measures of each section, as JSON
    python3 tools/settings_pairs.py --window DIR [--width 980] [--height 1300] [--theme light dark] [--section look ...]
                                                              # a scratch app and a fixture workspace; the window's picture, the page's, and the two side by side

The page is the one a build wrote (System/generated/status.html of a scratch workspace; never a real one). A stand-in for the app's bridge
is put in before the page loads, so the dialog shows the rows the app shows, and the dialog is opened as its cog opens it. A section is
cut out of the dialog at the width asked, so that it can be put beside the same section of the window (`Settings, <section> - pair - <theme>.png`).
Never starts a browser app: the headless shell of tools/render.py, on a pipe, killed at the end.
"""
import argparse
import base64
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render  # noqa: E402

# The window's section ids, by the page's.
WINDOW_ID = {"opening": "launchers", "ask": "ask", "notify": "notify", "memory": "memory", "walls": "walls", "remote": "remote", "look": "look", "about": "about"}
NAMES = {"opening": "Opening work", "ask": "Ask", "notify": "Notifications", "memory": "Older pages", "walls": "Walls", "remote": "Remote access", "look": "Look", "about": "About"}
# The section of the page that a section of the window is put beside: the page's section of the same name (the page's dialog lists Ask too).
BESIDE = {}

SECTIONS = [("opening", "launcher-settings", "Opening work"), ("ask", "ask-settings", "Ask"), ("notify", "notify-settings", "Notifications"),
            ("memory", "memory-settings", "Older pages"), ("walls", "walls-settings", "Walls"), ("remote", "remote-settings", "Remote access"),
            ("look", "look-settings", "Look"), ("about", "about-settings", "About")]

# What the app tells the page about itself (GarrickAppSet), so the rows only the app shows are shown with the values the window's cases use.
APP = {"menubar": True, "style": "icon", "login": False, "hotkey": "⌘K", "ask": True, "askhotkey": "⌘G", "askclose": "both", "dictation": "off",
       "finder": "on", "said": {}}

STUB = """
window.webkit={messageHandlers:{garrick:{postMessage:function(){}}}};
window.__ready=false;
"""

OPEN = """
(function(){var a=%s;window.GarrickAppSet&&window.GarrickAppSet(a);
var d=document.getElementById('settings');if(!d.open){document.getElementById('open-settings').click()}
document.querySelectorAll('#settings [hidden].apponly,#settings .apponly[hidden]').forEach(function(e){e.hidden=false});
document.querySelectorAll('#settings details.setfold').forEach(function(e){e.open=false});
return d.open})()
"""

# A section's own box, the nav's, and the measures the window takes: where the control column starts, the rows' height, the type.
MEASURE = """
(function(id){var s=document.getElementById(id);if(!s)return null;var d=document.getElementById('settings'),main=document.getElementById('settings-main');
function box(e){var r=e.getBoundingClientRect();return{x:Math.round(r.left*10)/10,y:Math.round(r.top*10)/10,w:Math.round(r.width*10)/10,h:Math.round(r.height*10)/10}}
function css(e,p){return getComputedStyle(e)[p]}
var out={section:box(s),main:box(main),rows:[]};
var ctl=s.querySelector('.srow>.sctl');if(ctl)out.control=box(ctl);var q=s.querySelector('.srow>.qhelp');if(q)out.help=box(q);
var lab=s.querySelector('.srow .launcher-choice');if(lab)out.label={font:css(lab,'fontSize'),weight:css(lab,'fontWeight')};
var h=s.querySelector('h3');if(h)out.heading={font:css(h,'fontSize'),weight:css(h,'fontWeight')};
var l=s.querySelector('.setlede');if(l)out.lede={font:css(l,'fontSize'),colour:css(l,'color')};
var sm=s.querySelector('small');if(sm)out.hint={font:css(sm,'fontSize'),colour:css(sm,'color')};
s.querySelectorAll('.srow').forEach(function(r){if(r.offsetParent===null)return;var c=r.querySelector('.sctl'),b=box(r);out.rows.push({y:b.y,h:b.h,cx:c?box(c).x:null})});
return out})(%s)
"""


def shell(width, height, theme, page, work):
    """A page loaded in one headless shell: (pipe, session, cleanup)."""
    exe = render.find_browser()
    profile = Path(tempfile.mkdtemp(prefix="garrick-pairs-"))
    deadline = time.monotonic() + 240
    tr, tw = os.pipe()
    fr, fw = os.pipe()

    def wire():
        os.dup2(tr, 3)
        os.dup2(fw, 4)
    proc = subprocess.Popen([exe, *render.FLAGS, "--remote-debugging-pipe", "--user-data-dir=" + str(profile), "about:blank"],
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, pass_fds=(3, 4),
                            preexec_fn=wire, start_new_session=True)
    os.close(tr)
    os.close(fw)
    cdp = render.Pipe(tw, fr, deadline)
    target = cdp.call("Target.createTarget", {"url": "about:blank"})["targetId"]
    session = cdp.call("Target.attachToTarget", {"targetId": target, "flatten": True})["sessionId"]
    cdp.call("Page.enable", session=session)
    cdp.call("Page.addScriptToEvaluateOnNewDocument", {"source": STUB}, session)
    cdp.call("Emulation.setDeviceMetricsOverride", {"width": width, "height": height, "deviceScaleFactor": 2, "mobile": False}, session)
    cdp.call("Emulation.setEmulatedMedia", {"features": [{"name": "prefers-color-scheme", "value": theme}]}, session)
    cdp.call("Page.navigate", {"url": render.page_url(page)}, session)
    cdp.wait_event("Page.loadEventFired", session)
    time.sleep(0.5)

    def close():
        for fd in (tw, fr):
            try:
                os.close(fd)
            except OSError:
                pass
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
        proc.wait()
        shutil.rmtree(profile, ignore_errors=True)
    return cdp, session, close


def ev(cdp, session, js):
    got = cdp.call("Runtime.evaluate", {"expression": js, "returnByValue": True, "awaitPromise": True}, session)
    if "exceptionDetails" in got:
        raise render.RenderError("page script failed: %s" % got["exceptionDetails"].get("text"))
    return got["result"].get("value")


def open_dialog(cdp, session, app=None):
    app = APP if app is None else app
    ev(cdp, session, OPEN % json.dumps(app))
    time.sleep(0.4)
    ev(cdp, session, OPEN % json.dumps(app))
    time.sleep(0.3)


def shoot_section(cdp, session, sid, path):
    """The section cut out of the scrolled dialog, as the picture of the dialog shows it."""
    ev(cdp, session, "document.getElementById(%s).scrollIntoView({block:'start'})" % json.dumps(sid))
    time.sleep(0.2)
    box = ev(cdp, session, "(function(){var r=document.getElementById(%s).getBoundingClientRect();return {x:r.left,y:r.top,w:r.width,h:r.height}})()" % json.dumps(sid))
    main = ev(cdp, session, "(function(){var r=document.getElementById('settings-main').getBoundingClientRect();return {x:r.left,y:r.top,w:r.width,h:r.height}})()")
    # the picture is the main column from the section's top to its bottom or the column's, whichever ends first
    top = max(box["y"] - 18, main["y"])
    clip = {"x": main["x"], "y": top, "width": main["w"], "height": max(40, min(box["y"] + box["h"] + 10, main["y"] + main["h"]) - top), "scale": 1}
    data = cdp.call("Page.captureScreenshot", {"format": "png", "clip": clip}, session)["data"]
    Path(path).write_bytes(base64.b64decode(data))


def full_lists(fx):
    """The lists the last review of each wiki wrote, so that Older pages shows its Full list on the page and in the window; the page is built again."""
    folder = fx.ws / "System" / "generated" / "fade"
    folder.mkdir(parents=True, exist_ok=True)
    for wiki in ("Meetings", "Knowledge"):
        (folder / ("%s.md" % wiki)).write_text("# Older pages in %s\n\nNothing here is real: a fixture's list.\n" % wiki, encoding="utf-8")
    fx.build_page()


def dialog_shot(cdp, session, sid, path):
    """The whole dialog with only this section in it, as the dialog draws it at the width asked: the page's side of a pair."""
    ev(cdp, session, "(function(id){var st=document.getElementById('pair-only');if(!st){st=document.createElement('style');st.id='pair-only';document.head.appendChild(st)}"
       "st.textContent='#settings .setsec{display:none!important}#settings #'+id+'{display:block!important}#settings{max-height:none!important}';"
       "document.querySelectorAll('#settings .setnav a').forEach(function(a){if(a.dataset.setgo===id)a.setAttribute('aria-current','true');else a.removeAttribute('aria-current')});document.getElementById(id).scrollIntoView();document.activeElement&&document.activeElement.blur&&document.activeElement.blur()})(%s)" % json.dumps(sid))
    time.sleep(0.25)
    box = ev(cdp, session, "(function(){var r=document.getElementById('settings').getBoundingClientRect();return {x:r.left+scrollX,y:r.top+scrollY,w:r.width,h:r.height}})()")
    data = cdp.call("Page.captureScreenshot", {"format": "png", "clip": {"x": box["x"], "y": box["y"], "width": box["w"], "height": box["h"], "scale": 1}}, session)["data"]
    Path(path).write_bytes(base64.b64decode(data))


def put_beside(left, right, path, label=("window", "page"), fill=(128, 128, 128)):
    """Two pictures side by side, top aligned, a gap between them (Pillow, which a development machine has)."""
    from PIL import Image
    a, b = Image.open(left).convert("RGB"), Image.open(right).convert("RGB")
    if a.width != b.width:                      # the window's picture is at the display's scale, the page's at the shell's: one scale for both
        scale = a.width / b.width
        b = b.resize((a.width, round(b.height * scale)))
    gap = 24
    out = Image.new("RGB", (a.width + gap + b.width, max(a.height, b.height)), fill)      # the shorter picture is followed by `fill`: pass the theme's ground, never white
    out.paste(a, (0, 0))
    out.paste(b, (a.width + gap, 0))
    out.save(path)


def window_pairs(a):
    """The window's section and the page's, each at the width asked, in a scratch app on a fixture workspace; the three files of a pair into a.window."""
    import app_check
    import app_check_settings as S
    from PIL import Image  # noqa: F401  (fail early when Pillow is missing)
    out = Path(a.window)
    out.mkdir(parents=True, exist_ok=True)
    base = Path(tempfile.mkdtemp(prefix="garrick-pairs-ws-"))
    todo = [s for s in SECTIONS if not a.section or s[0] in a.section]
    fx = app_check.Fixture(base)
    try:
        fx.install()
        full_lists(fx)
        app = fx.build_app(base / "app")
        app_check.refuse_unless_scratch(app)
        d = app_check.Drive(app, fx, base / "app.log")
        S.attach({"CASES": [], "Cannot": app_check.Cannot})
        try:
            S.feed(d, S.seed(fx))
            for theme in a.theme:
                dark = theme == "dark"
                pages = {}
                cdp, session, close = shell(a.width + 32, a.height + 48, theme, str(fx.page), None)
                try:
                    open_dialog(cdp, session)
                    for key, sid, _ in todo:
                        page_key = BESIDE.get(key, key)
                        psid = dict((k, i) for k, i, _ in SECTIONS)[page_key]
                        pages[key] = out / ("page-%s-%s.png" % (page_key, theme))
                        dialog_shot(cdp, session, psid, pages[key])
                finally:
                    close()
                for key, sid, _ in todo:
                    S.view(d, WINDOW_ID[key], a.width, a.height, dark)
                    time.sleep(0.8)
                    win = out / ("window-%s-%s.png" % (key, theme))
                    got = d.ask("settingsshot", path=str(win))
                    if not got.get("ok"):
                        raise render.RenderError("no picture of the window: %s" % got)
                    put_beside(win, pages[key], out / ("Settings, %s - pair - %s.png" % (NAMES[key], theme)))
        finally:
            S.clean(d)
            d.close()
    finally:
        if not a.keep:
            shutil.rmtree(base, ignore_errors=True)
        else:
            print("kept", base)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("page", nargs="?")
    ap.add_argument("--window", metavar="DIR")
    ap.add_argument("--keep", action="store_true")
    ap.add_argument("--out")
    ap.add_argument("--width", type=int, default=None)
    ap.add_argument("--height", type=int, default=None)
    ap.add_argument("--theme", nargs="+", default=["light"], choices=["light", "dark"])
    ap.add_argument("--section", nargs="*", default=[])
    ap.add_argument("--measure", action="store_true")
    ap.add_argument("--name", default="page")
    a = ap.parse_args(argv)
    if a.window:
        a.width, a.height = a.width or 980, a.height or 820
        return window_pairs(a)
    if not a.page:
        ap.error("a page, or --window DIR")
    a.width, a.height = a.width or 1100, a.height or 2200
    todo = [s for s in SECTIONS if not a.section or s[0] in a.section]
    result = {}
    for theme in a.theme:
        cdp, session, close = shell(a.width, a.height, theme, a.page, None)
        try:
            open_dialog(cdp, session)
            for key, sid, _ in todo:
                if a.measure:
                    result.setdefault(key, ev(cdp, session, MEASURE % json.dumps(sid)))
                if a.out:
                    out = Path(a.out)
                    out.mkdir(parents=True, exist_ok=True)
                    shoot_section(cdp, session, sid, out / ("%s - %s - %s.png" % (a.name, key, theme)))
        finally:
            close()
    if a.measure:
        print(json.dumps(result, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
