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
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx2

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from remote_fixture import REPO, mod  # noqa: E402
from service_fixture import Raw, Served, ServiceCase, request_of  # noqa: E402


def render_tool():
    spec = importlib.util.spec_from_file_location("garrick_render_tool", str(REPO / "tools" / "render.py"))
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    return tool


class Callback:
    """The client's redirect address: one request is kept, and answered with a short page."""

    def __init__(self, start_page=""):
        seen = self.seen = []
        self.start_page = start_page

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path.startswith("/start"):                       # a page of another site that sends the browser on, as the client's app does
                    body = self.server.owner.start_page.encode()
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html")
                    self.end_headers()
                    self.wfile.write(body)
                    return
                seen.append(self.path)
                self.send_response(200)
                self.send_header("Content-Type", "text/plain")
                self.end_headers()
                self.wfile.write(b"signed in")

            def log_message(self, *a):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.server.owner = self
        self.port = self.server.server_address[1]
        self.url = "http://127.0.0.1:%d/callback" % self.port
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(5)


class HttpsServed(Served):
    """The scratch service behind a certificate of its own, under the name `maple.example.test`: the SDK takes an issuer that is not loopback
    only over https. The certificate is made for this test in a temporary folder, and the shell is told to accept it."""

    def __init__(self, case):
        super().__init__(case)
        self.url = "https://maple.example.test:%d" % self.port
        self.folder = Path(tempfile.mkdtemp(prefix="garrick-cert-"))
        case.addCleanup(shutil.rmtree, str(self.folder), True)
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", str(self.folder / "k.pem"), "-out", str(self.folder / "c.pem"),
                        "-days", "1", "-subj", "/CN=maple.example.test", "-addext", "subjectAltName=DNS:maple.example.test"],
                       check=True, capture_output=True)

    def __enter__(self):
        import asyncio
        import uvicorn
        case = self.case
        case.state.set_address(self.url, "own")
        case.state.set_status("on")
        self.built = mod("service").build(case.ws, fetch=self.fetch, tools=self.tools)
        config = uvicorn.Config(self.built.app, log_level="warning", access_log=False, proxy_headers=False, lifespan="on",
                                ssl_certfile=str(self.folder / "c.pem"), ssl_keyfile=str(self.folder / "k.pem"))
        self.server = uvicorn.Server(config)
        self.thread = threading.Thread(target=lambda: asyncio.run(self.server.serve(sockets=[self.sock])), daemon=True)
        self.thread.start()
        for _ in range(200):
            if self.server.started:
                return self
            time.sleep(0.05)
        raise RuntimeError("the service did not start")


class Browser:
    """One headless shell on the DevTools pipe, with an empty profile of its own. Closed by `close()`; never touches another browser."""

    def __init__(self, tool, exe, flags=()):
        self.tool = tool
        self.profile = tempfile.mkdtemp(prefix="garrick-browser-test-")
        # descriptors 3 and 4 are the protocol's, in the child: this process holds sockets of its own, so keep the pipes clear of both
        to_r, to_w, from_r, from_w = [fcntl.fcntl(fd, fcntl.F_DUPFD_CLOEXEC, 10) for fd in (*os.pipe(), *os.pipe())]

        def wire():
            os.dup2(to_r, 3)
            os.dup2(from_w, 4)

        self.proc = subprocess.Popen([exe, *tool.FLAGS, *flags, "--remote-debugging-pipe", "--user-data-dir=" + self.profile, "about:blank"],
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

    def test_the_sign_in_under_a_name_that_is_not_loopback_reached_through_a_cross_site_redirect(self):
        """M2: the page's origin is `http://maple.example.test:<port>`, which equals the issuer only if the comparison is right; the
        loopback exception cannot let it through. The browser maps the two names to 127.0.0.1 and starts on a page of another site."""
        served = HttpsServed(self)
        served.__enter__()
        self.addCleanup(lambda: served.__exit__(None, None, None))
        callback = Callback()
        self.addCleanup(callback.close)
        raw = Raw(served, self, redirect=callback.url)
        raw.http.close()
        raw.http = httpx2.Client(base_url="https://127.0.0.1:%d" % served.port, follow_redirects=False, timeout=20, verify=False,
                                 headers={"Host": "maple.example.test:%d" % served.port})
        self.addCleanup(raw.http.close)
        raw.register()
        query = urlencode({"response_type": "code", "client_id": raw.client_id, "redirect_uri": callback.url, "state": "st1",
                           "code_challenge": raw.challenge, "code_challenge_method": "S256", "scope": "read",
                           "resource": served.mcp_url})
        authorize = served.url + "/authorize?" + query
        callback.start_page = '<!doctype html><meta charset="utf-8"><a id="go" href="%s">Connect</a>' % authorize.replace("&", "&amp;")
        browser = Browser(self.tool, self.exe, ["--host-resolver-rules=MAP maple.example.test 127.0.0.1,MAP start.example.test 127.0.0.1", "--ignore-certificate-errors"])
        self.addCleanup(browser.close)
        browser.go("http://start.example.test:%d/start" % callback.port)
        browser.cdp.events.clear()
        browser.run("document.getElementById('go').click();1")
        browser.cdp.wait_event("Page.loadEventFired", browser.session)
        self.assertEqual(browser.run("location.origin"), served.url)                  # the consent page is on the issuer's name
        pid = parse_qs(urlsplit(browser.run("location.href")).query)["p"][0]
        code = mod("settings_actions").run(self.ws, {"action": "pair", "request": request_of(pid)})["code"]
        browser.run("document.querySelector('input[name=code]').value=%s;document.querySelector('button[type=submit]').click();1" % json.dumps(code))
        for _ in range(150):
            if callback.seen:
                break
            time.sleep(0.1)
        said = browser.run("document.body ? document.body.innerText : ''")
        self.assertTrue(callback.seen, "the browser was not sent to the client; the page says: %r" % said)
        self.assertTrue(parse_qs(urlsplit(callback.seen[0]).query).get("code"))


if __name__ == "__main__":
    unittest.main()
