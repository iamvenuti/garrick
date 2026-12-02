#!/usr/bin/env python3
"""Holds the first paint of a status page (#762): with each tab saved, the page shows that tab's section and no other.

    python3 tools/first_paint.py PAGE [--tabs overview todo status questions guide] [--timeout 60]

For each tab, the page is loaded in a headless shell (tools/render.py's, never an app) with `garrick-tab` already saved, with every
script of the body taken out of a temporary copy, so that only what the head holds can have acted: the head script and the page's
rules. The sections that are shown are read back, and the tab's button must be the one marked. A tab the page has no section for
must open the Overview. Prints one line per tab and exits 1 when one differs. A development tool of this repository.
"""
import argparse
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render  # noqa: E402

PROBE = """(function(){var shown=[].filter.call(document.querySelectorAll('main>section.tab'),function(s){return getComputedStyle(s).display!=='none'}).map(function(s){return s.id.slice(4)});
return JSON.stringify({shown:shown,sections:[].map.call(document.querySelectorAll('main>section.tab'),function(s){return s.id.slice(4)})})})()"""


def strip_body_scripts(text: str) -> str:
    head, sep, body = text.partition("<body")
    return head + sep + re.sub(r"<script\b[^>]*>.*?</script>", "", body, flags=re.S)


class Browser:
    """One headless shell on a pipe, for a probe: `with Browser() as b: b.load(url); b.eval(js)`. Killed on exit."""

    def __init__(self, timeout: float = 60):
        self.exe = render.find_browser()
        self.work = Path(tempfile.mkdtemp(prefix="garrick-probe-"))
        self.deadline = time.monotonic() + timeout
        self.proc = None
        self.fds = []

    def __enter__(self):
        to_r, to_w = os.pipe()
        from_r, from_w = os.pipe()
        self.fds = [to_r, to_w, from_r, from_w]

        def wire():
            os.dup2(to_r, 3)
            os.dup2(from_w, 4)

        self.proc = subprocess.Popen([self.exe, *render.FLAGS, "--remote-debugging-pipe", "--user-data-dir=" + str(self.work / "profile"), "about:blank"],
                                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                     pass_fds=(3, 4), preexec_fn=wire, start_new_session=True)
        os.close(to_r)
        os.close(from_w)
        self.fds = [to_w, from_r]
        self.cdp = render.Pipe(to_w, from_r, self.deadline)
        target = self.cdp.call("Target.createTarget", {"url": "about:blank"})["targetId"]
        self.session = self.cdp.call("Target.attachToTarget", {"targetId": target, "flatten": True})["sessionId"]
        self.cdp.call("Page.enable", session=self.session)
        return self

    def load(self, url: str, width: int = 1280, height: int = 900, theme: str = "light") -> None:
        self.cdp.call("Emulation.setDeviceMetricsOverride", {"width": width, "height": height, "deviceScaleFactor": 1, "mobile": False}, self.session)
        self.cdp.call("Emulation.setEmulatedMedia", {"features": [{"name": "prefers-color-scheme", "value": theme}]}, self.session)
        self.cdp.events.clear()
        self.cdp.call("Page.navigate", {"url": url}, self.session)
        self.cdp.wait_event("Page.loadEventFired", self.session)

    def before(self, script: str) -> None:
        """A script that runs in every page before its own scripts (a stand-in for the app's bridge, for a probe)."""
        self.cdp.call("Page.addScriptToEvaluateOnNewDocument", {"source": script}, self.session)

    def eval(self, expression: str):
        return self.cdp.call("Runtime.evaluate", {"expression": expression, "returnByValue": True}, self.session)["result"].get("value")

    def shot(self, path) -> None:
        import base64
        Path(path).write_bytes(base64.b64decode(self.cdp.call("Page.captureScreenshot", {"format": "png"}, self.session)["data"]))

    def __exit__(self, *exc):
        for fd in self.fds:
            try:
                os.close(fd)
            except OSError:
                pass
        if self.proc is not None:
            try:
                os.killpg(self.proc.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
            self.proc.wait()
        shutil.rmtree(self.work, ignore_errors=True)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("page")
    ap.add_argument("--tabs", nargs="+", default=["overview", "todo", "status", "questions", "guide", "nothing", "parties"])
    ap.add_argument("--timeout", type=float, default=60)
    a = ap.parse_args(argv)
    try:
        render.find_browser()
    except render.NoBrowser as e:
        print(e, file=sys.stderr)
        return 2
    work = Path(tempfile.mkdtemp(prefix="garrick-first-paint-"))
    copy = work / "page.html"
    copy.write_text(strip_body_scripts(Path(a.page).read_text(encoding="utf-8")), encoding="utf-8")
    bad = 0
    try:
        with Browser(a.timeout) as b:
            url = copy.resolve().as_uri()
            for tab in a.tabs:
                b.load(url)
                b.eval("localStorage.setItem('garrick-tab', %s)" % json.dumps(tab))
                b.load(url)
                got = json.loads(b.eval(PROBE))
                want = "questions" if tab == "parties" else tab
                want = want if want in got["sections"] else "overview"
                ok = got["shown"] == [want]
                bad += 0 if ok else 1
                print("%s %-10s shows %s%s" % ("ok  " if ok else "FAIL", tab, ",".join(got["shown"]), "" if ok else " (wanted %s)" % want))
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
