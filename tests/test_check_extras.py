"""check.py's extras health region (#872): the check runs the health checks an extra's manifest declares, so an extra needs no
check code of its own.

    cd tests && python3 -m unittest test_check_extras

Every case runs in a home folder of its own, with a fake `launchctl` first on PATH that writes down that it was called. A case
refuses to run when HOME is this account's own home folder. A command check runs only what a manifest Garrick ships declares, in the
places the loader reads, with no shell and a time limit; the network is not asked unless GARRICK_EXTRAS_NETWORK=1. Invented names.
"""

from __future__ import annotations

import http.server
import json
import os
import pwd
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True
REPO = Path(__file__).resolve().parent.parent
TOOLS = REPO / "template" / "System" / "tools"
ACCOUNT_HOME = Path(pwd.getpwuid(os.getuid()).pw_dir).resolve()

# The remote extra's health checks as Garrick ships them, written here so that the case reads the same on a tree without manifests.
REMOTE = {
    "schema": 1, "name": "remote", "title": "Remote access (preview)", "summary": "A service.", "page": "docs/extras/remote-access.md",
    "requires": {"extras": [], "tools": []}, "secrets": [],
    "installed": [{"kind": "file", "path": "System/remote/service.py"}],
    "on": [{"kind": "setting", "file": "~/Library/Application Support/Garrick/remote/settings.json", "key": "status", "equals": "on"}],
    "health_checks": [
        {"kind": "command", "argv": ["{python}", "{extra}/service.py", "--workspace", "{workspace}", "--check"], "expect": "ok",
         "timeout": 10, "what": "the service would start"},
        {"kind": "launchd", "label": "garrick.remote", "what": "the service is loaded"}],
    "setup_time": "Twenty minutes", "cost": "Nothing", "leaves_machine": {"nothing": True}}


class Region(unittest.TestCase):
    """A workspace set up on a Mac of its own: System/setup.md, the check's tools, and the remote extra switched on."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="check-extras-")).resolve()
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        self.home, self.bin, self.ws = self.tmp / "home", self.tmp / "bin", self.tmp / "ws"
        for d in (self.home, self.bin, self.ws / "System" / "tools", self.ws / "System" / "remote", self.ws / "Zones"):
            d.mkdir(parents=True)
        for f in ("check.py", "garrick_lib.py", "extra_manifest.py", "machine.py"):
            if (TOOLS / f).is_file():
                shutil.copy(TOOLS / f, self.ws / "System" / "tools" / f)
        (self.ws / "System" / "context.md").write_text("# Context\n", encoding="utf-8")
        (self.ws / "System" / "rules.md").write_text("# Rules\n", encoding="utf-8")
        (self.ws / "System" / "setup.md").write_text("# How I work here\n", encoding="utf-8")
        self.calls = self.tmp / "launchctl.log"
        self.launchctl("PID\tStatus\tLabel\n-\t0\tgarrick.remote\n")
        self.manifest(REMOTE)
        self.service("print('Remote access has no address yet.')\n")
        self.switch("on")
        env = {"HOME": str(self.home), "PATH": "%s:/usr/bin:/bin" % self.bin}
        patch = mock.patch.dict(os.environ, env)
        patch.start()
        self.addCleanup(patch.stop)
        os.environ.pop("GARRICK_EXTRAS_NETWORK", None)
        self.assertNotEqual(ACCOUNT_HOME, Path.home().resolve())

    def launchctl(self, out):
        p = self.bin / "launchctl"
        p.write_text("#!/bin/sh\necho \"$*\" >> '%s'\nprintf '%%s' '%s'\n" % (self.calls, out), encoding="utf-8")
        p.chmod(0o755)

    def manifest(self, m):
        (self.ws / "System" / "remote" / "extra.json").write_text(json.dumps(m), encoding="utf-8")

    def service(self, body):
        (self.ws / "System" / "remote" / "service.py").write_text(body, encoding="utf-8")

    def switch(self, status):
        state = self.home / "Library" / "Application Support" / "Garrick" / "remote"
        state.mkdir(parents=True, exist_ok=True)
        (state / "settings.json").write_text(json.dumps({"status": status}), encoding="utf-8")

    def run_check(self, timeout=60):
        done = subprocess.run([sys.executable, str(self.ws / "System" / "tools" / "check.py"), "--root", str(self.ws), "--json"],
                              capture_output=True, text=True, timeout=timeout, env=dict(os.environ), stdin=subprocess.DEVNULL)
        data = json.loads(done.stdout)
        return [f for f in data["findings"] if f["check"] == "extras"]

    def test_a_failed_health_check_is_one_warning_with_the_extras_words(self):
        found = self.run_check()
        self.assertEqual(len(found), 1, found)
        f = found[0]
        self.assertEqual((f["severity"], f["path"]), ("warning", "System/remote/extra.json"))
        self.assertIn("Remote access (preview) is installed, but this is not so: the service would start", f["message"])
        self.assertIn("docs/extras/remote-access.md", f["message"])
        self.assertEqual(f["ear"], "Remote access (preview) is not working")

    def test_a_healthy_extra_says_nothing(self):
        self.service("print('ok')\n")
        self.assertEqual(self.run_check(), [])
        self.assertIn("list", self.calls.read_text(encoding="utf-8"))

    def test_an_extra_that_is_off_is_not_asked(self):
        self.switch("off")
        self.service("import pathlib\npathlib.Path(%r).write_text('ran')\nprint('ok')\n" % str(self.tmp / "ran"))
        self.assertEqual(self.run_check(), [])
        self.assertFalse((self.tmp / "ran").exists())

    def test_a_workspace_not_set_up_on_this_mac_reads_nothing_outside_it(self):
        (self.ws / "System" / "setup.md").unlink()
        self.service("import pathlib\npathlib.Path(%r).write_text('ran')\nprint('ok')\n" % str(self.tmp / "ran"))
        self.assertEqual(self.run_check(), [])
        self.assertFalse((self.tmp / "ran").exists())
        self.assertFalse(self.calls.exists())

    def test_a_command_the_schema_refuses_never_runs(self):
        bad = json.loads(json.dumps(REMOTE))
        bad["health_checks"][0]["argv"] = ["/bin/sh", "-c", "touch %s; echo ok" % (self.tmp / "ran")]
        self.manifest(bad)
        self.run_check()
        self.assertFalse((self.tmp / "ran").exists())
        bad["health_checks"][0]["argv"] = ["{python}", "{extra}/service.py; touch %s" % (self.tmp / "ran")]
        self.manifest(bad)
        self.run_check()
        self.assertFalse((self.tmp / "ran").exists())

    def test_a_manifest_outside_the_places_an_extra_lives_never_runs(self):
        (self.ws / "System" / "remote" / "extra.json").unlink()
        other = self.ws / "System" / "acme"
        other.mkdir()
        (other / "extra.json").write_text(json.dumps(REMOTE), encoding="utf-8")
        (other / "service.py").write_text("import pathlib\npathlib.Path(%r).write_text('ran')\n" % str(self.tmp / "ran"), encoding="utf-8")
        self.assertEqual(self.run_check(), [])
        self.assertFalse((self.tmp / "ran").exists())

    def test_a_command_that_runs_too_long_is_stopped_at_its_limit(self):
        slow = json.loads(json.dumps(REMOTE))
        slow["health_checks"][0]["timeout"] = 1
        self.manifest(slow)
        self.service("import time\ntime.sleep(30)\nprint('ok')\n")
        t0 = time.monotonic()
        found = self.run_check(timeout=25)
        self.assertLess(time.monotonic() - t0, 20)
        self.assertEqual([f["token"] for f in found], ["remote: the service would start"])

    def test_the_network_is_not_asked_unless_switched_on(self):
        hits = []

        class Answer(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                hits.append(self.path)
                self.send_response(200)
                self.end_headers()

            def log_message(self, *a):
                pass

        server = http.server.HTTPServer(("127.0.0.1", 0), Answer)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        m = json.loads(json.dumps(REMOTE))
        m["health_checks"] = [{"kind": "http", "url": "http://127.0.0.1:%d/health" % server.server_port, "expect": 200,
                               "what": "the service answers"}]
        self.manifest(m)
        self.assertEqual(self.run_check(), [])
        self.assertEqual(hits, [])
        os.environ["GARRICK_EXTRAS_NETWORK"] = "1"
        self.assertEqual(self.run_check(), [])
        self.assertEqual(hits, ["/health"])

    def test_the_check_is_listed_before_the_home_setting(self):
        sys.path.insert(0, str(self.ws / "System" / "tools"))
        self.addCleanup(sys.path.remove, str(self.ws / "System" / "tools"))
        import importlib.util
        spec = importlib.util.spec_from_file_location("check_for_extras", self.ws / "System" / "tools" / "check.py")
        check = importlib.util.module_from_spec(spec)
        sys.modules["check_for_extras"] = check
        self.addCleanup(sys.modules.pop, "check_for_extras", None)
        spec.loader.exec_module(check)
        names = [f.__name__ for f in check.ALL_CHECKS]
        self.assertIn("check_extras", names)
        self.assertEqual(names[-1], "check_home_setting")
        self.assertEqual(check.CHECKS[-2:], [("extras", "Extras"), ("home", "Home setting")])
        self.assertIn("extras", check.EAR_GROUP)


if __name__ == "__main__":
    unittest.main()
