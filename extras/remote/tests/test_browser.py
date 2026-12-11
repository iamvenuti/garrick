"""The sign-in in a real browser (#825): the consent page of a scratch service, in the headless shell that tools/render.py uses.

    <runtime python> -m unittest test_browser        (from extras/remote/tests)

Every other sign-in test posts the form with a test client that sends no `Origin`. A browser sends one, and `null` under the wrong referrer
policy. This test loads the page, types the pairing code, presses Connect and waits for the redirect to the client's address.

Without a headless shell it skips and says so (`GARRICK_HEADLESS_SHELL`, Playwright's cache, or `chrome-headless-shell` on PATH). The CI job
that runs this folder has no shell, so the release gate runs it where one exists. The shell is started with its own empty profile and never
reaches beyond 127.0.0.1; the redirect goes to a listener this test binds to port 0.
"""
from __future__ import annotations

import fcntl
import importlib.util
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from remote_fixture import REPO, mod  # noqa: E402
from service_fixture import Raw, ServiceCase, request_of  # noqa: E402


def render_tool():
    spec = importlib.util.spec_from_file_location("garrick_render_tool", str(REPO / "tools" / "render.py"))
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    return tool


class Callback:
    """The client's redirect address: one request is kept, and answered with a short page."""

    def __init__(self):
        seen = self.seen = []

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                seen.append(self.path)
                self.send_response(200)
                self.send_header("Content-Type", "text/plain")
                self.end_headers()
                self.wfile.write(b"signed in")

            def log_message(self, *a):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = "http://127.0.0.1:%d/callback" % self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(5)


class Browser:
    """One headless shell on the DevTools pipe, with an empty profile of its own. Closed by `close()`; never touches another browser."""

    def __init__(self, tool, exe):
        self.tool = tool
        self.profile = tempfile.mkdtemp(prefix="garrick-browser-test-")
        # descriptors 3 and 4 are the protocol's, in the child: this process holds sockets of its own, so keep the pipes clear of both
        to_r, to_w, from_r, from_w = [fcntl.fcntl(fd, fcntl.F_DUPFD_CLOEXEC, 10) for fd in (*os.pipe(), *os.pipe())]

        def wire():
            os.dup2(to_r, 3)
            os.dup2(from_w, 4)

        self.proc = subprocess.Popen([exe, *tool.FLAGS, "--remote-debugging-pipe", "--user-data-dir=" + self.profile, "about:blank"],
                                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                     close_fds=False, preexec_fn=wire, start_new_session=True)
        os.close(to_r)
        os.close(from_w)
        self.fds = [to_w, from_r]
        self.cdp = tool.Pipe(to_w, from_r, time.monotonic() + 60)
        target = self.cdp.call("Target.createTarget", {"url": "about:blank"})["targetId"]
        self.session = self.cdp.call("Target.attachToTarget", {"targetId": target, "flatten": True})["sessionId"]
        self.cdp.call("Page.enable", session=self.session)

    def go(self, url):
        self.cdp.events.clear()
        self.cdp.call("Page.navigate", {"url": url}, self.session)
        self.cdp.wait_event("Page.loadEventFired", self.session)

    def run(self, script):
        got = self.cdp.call("Runtime.evaluate", {"expression": script, "returnByValue": True}, self.session)
        return got.get("result", {}).get("value")

    def close(self):
        for fd in self.fds:
            try:
                os.close(fd)
            except OSError:
                pass
        try:
            os.killpg(self.proc.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
        self.proc.wait()
        shutil.rmtree(self.profile, ignore_errors=True)


class SignIn(ServiceCase):
    def setUp(self):
        super().setUp()
        self.tool = render_tool()
        try:
            self.exe = self.tool.find_browser()
        except self.tool.NoBrowser as e:
            self.skipTest("no headless shell: %s" % str(e).splitlines()[0])
        mod("service").Guard.SLOW_SECONDS = 0
        self.addCleanup(lambda: setattr(mod("service").Guard, "SLOW_SECONDS", 1.5))

    def test_the_code_typed_in_a_real_browser_finishes_the_sign_in(self):
        served = self.serve()
        served.__enter__()
        self.addCleanup(lambda: served.__exit__(None, None, None))
        callback = Callback()
        self.addCleanup(callback.close)
        raw = Raw(served, self, redirect=callback.url)
        raw.register()
        page = raw.authorize().headers["location"]
        self.assertTrue(page.startswith(served.url + "/consent?p="), page)        # the issuer is the page's own origin, as the browser sees it
        pid = parse_qs(urlsplit(page).query)["p"][0]
        code = mod("settings_actions").run(self.ws, {"action": "pair", "request": request_of(pid)})["code"]
        browser = Browser(self.tool, self.exe)
        self.addCleanup(browser.close)
        browser.go(page)
        self.assertIn("Connect an assistant", browser.run("document.body.innerText"))
        browser.run("document.querySelector('input[name=code]').value=%s;document.querySelector('button[type=submit]').click();1" % json.dumps(code))
        for _ in range(150):
            if callback.seen:
                break
            time.sleep(0.1)
        said = browser.run("document.body ? document.body.innerText : ''")
        self.assertTrue(callback.seen, "the browser was not sent to the client; the page says: %r" % said)
        query = parse_qs(urlsplit(callback.seen[0]).query)
        self.assertTrue(query.get("code"), callback.seen[0])
        self.assertEqual(query.get("state"), ["st1"])
        self.assertNotIn("That did not come from this page", said or "")
        self.assertEqual(raw.token(query["code"][0]).status_code, 200)             # and the code it was given is good


if __name__ == "__main__":
    unittest.main()
