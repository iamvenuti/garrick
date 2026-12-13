#!/usr/bin/env python3
"""The app's Todo tab beside the page's, Flat and Threaded, light and dark, at one width (a development tool, not shipped).

    python3 tools/tab_pairs.py DIR [--width 1100] [--height 900] [--theme light dark] [--view flat threaded]

A scratch app on a fixture workspace; the page of that workspace in a headless shell (tools/render.py's, on a pipe). Writes `Todo, <View> - pair - <theme>.png`: the window's tab
on the left, the page's on the right. Never starts a browser app and never reads this Mac's workspace.
"""
import argparse
import base64
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render  # noqa: E402
import settings_pairs as P  # noqa: E402

PAGE_VIEW = """(function(v,z){document.querySelector('.tabs [data-tab="todo"]').click();
var zb=[].filter.call(document.querySelectorAll('.todotab .seg button'),function(x){return x.textContent.trim().indexOf(z)===0})[0];if(zb)zb.click();
var b=[].filter.call(document.querySelectorAll('.todotab .seg button'),function(x){return x.textContent.trim().toLowerCase().indexOf(v)===0})[0];if(b)b.click();return !!b})(%s,%s)"""


PAGE_TAB = "(function(t){document.querySelector('.tabs [data-tab=\"'+t+'\"]').click();return true})(%s)"


def page_shot(page, width, height, theme, view, path, tab="todo", zone="Example"):
    cdp, session, close = P.shell(width, height, theme, page, None)
    try:
        P.ev(cdp, session, PAGE_VIEW % (json.dumps(view), json.dumps(zone)) if tab == "todo" else PAGE_TAB % json.dumps({"context": "questions"}.get(tab, tab)))
        time.sleep(0.6)
        data = cdp.call("Page.captureScreenshot", {"format": "png", "clip": {"x": 0, "y": 0, "width": width, "height": height, "scale": 1}}, session)["data"]
        Path(path).write_bytes(base64.b64decode(data))
    finally:
        close()


GROUND = {"light": (244, 242, 237), "dark": (15, 15, 14)}       # the page's --page in each theme: the shorter picture of a pair is followed by it


def seed_jobs(fx):
    """Four jobs in the fixture's jobs folder, two of Garrick's and two of the user's, one of them failed (a heartbeat each), and the page built again with them."""
    import json
    folder = fx.home / "jobs"
    folder.mkdir(exist_ok=True)
    when = time.strftime("%Y-%m-%d %H:%M:%S")
    for name, code in (("gr-brief", 0), ("gr-digest", 0), ("acme-export", 1), ("birch-sync", 0)):
        (folder / ("%s.heartbeat.json" % name)).write_text(json.dumps({"job": name, "exit": code, "finished": when}), encoding="utf-8")
    fx.build_page()


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--width", type=int, default=1100)
    ap.add_argument("--height", type=int, default=820)
    ap.add_argument("--theme", nargs="+", default=["light"], choices=["light", "dark"])
    ap.add_argument("--view", nargs="+", default=["flat", "threaded"], choices=["flat", "threaded"])
    ap.add_argument("--tab", nargs="+", default=["todo"], choices=["todo", "overview", "context", "status"], help="the Todo tab (each view), or the Overview, Context or Status tab (the window's whole picture)")
    a = ap.parse_args(argv)
    import app_check
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    base = Path(tempfile.mkdtemp(prefix="garrick-tabpairs-"))
    try:
        fx = app_check.Fixture(base)
        fx.install()
        if "status" in a.tab:
            seed_jobs(fx)              # the same jobs for the window (the helper's own document) and the page (built now): one workspace on both sides
        app = fx.build_app(base / "app")
        app_check.refuse_unless_scratch(app)
        d = app_check.Drive(app, fx, base / "app.log")
        try:
            app_check.native_ready(d)
            for theme in a.theme:
              for tab in a.tab:
                for view in (a.view if tab == "todo" else [""]):
                    if tab == "todo":
                        d.ask("todofold", do=view)
                        d.ask("todoact", do="zone", zone="Example")
                    native = {"context": "questions"}.get(tab, tab)        # the app's own name for the Context tab is the page's: "questions"
                    d.ask("todoact", do="tab", tab=native)
                    d.wait(lambda: d.ask("todo")["selected"] == native, 20, "the %s tab" % tab)
                    d.ask("size", width=a.width, height=a.height, dark=theme == "dark")
                    time.sleep(1.5)
                    win, page = base / "win.png", base / "page.png"
                    got = d.ask("windowshot", path=str(win))
                    if not got.get("ok"):
                        raise render.RenderError("no picture of the tab: %s" % got)
                    page_shot(str(fx.page), a.width, a.height, theme, view, page, tab)
                    name = ("Todo, %s" % view.capitalize()) if tab == "todo" else tab.capitalize()
                    P.put_beside(win, page, out / ("%s - pair - %s.png" % (name, theme)), fill=GROUND[theme])
        finally:
            d.ask("todofold", do="flat")
            d.close()
    finally:
        shutil.rmtree(base, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
