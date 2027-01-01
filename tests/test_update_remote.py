"""What an update does about the remote access service (#909): one that runs, for this workspace, starts again on the new files through the
extra's own way; one that is paused, off, stopped or another workspace's is left as it is.

    cd tests && python3 -m unittest test_update_remote

A stand-in `launchctl` starts and stops a program for real, from a start-up file in a home of the test's own, so a test sees which code the
service runs. Nothing here reaches this Mac's launchd, its store or its port. The program is a small stand-in for the service, and, where
GARRICK_TEST_REMOTE_PYTHON names an interpreter with the extra's packages, the real one, on loopback and a free port.
"""

from __future__ import annotations

import json
import os
os.environ["GARRICK_NO_OUTSIDE"] = "1"   # no install or update started here reaches this Mac's home (H1)
import plistlib
import shutil
import signal
import socket
import sys
import time
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

import test_update as tu  # noqa: E402
from test_update import tearDownModule  # noqa: E402,F401  M1: checks and removes the shared master on Python 3.9 too

update = tu.update
REPO = tu.REPO
SERVICE = "System/remote/service.py"
REAL = os.environ.get("GARRICK_TEST_REMOTE_PYTHON", "")

LAUNCHCTL = r'''#!%(python)s
"""launchctl, as the extra uses it: one job, started and stopped for real."""
import json, os, plistlib, signal, subprocess, sys, time
here = os.path.dirname(os.path.abspath(__file__))
job = os.path.join(here, "job.json")
with open(os.path.join(here, "calls.log"), "a") as f:
    f.write(" ".join(sys.argv[1:]) + "\n")
def held():
    try:
        with open(job) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None
def alive(pid):
    r = subprocess.run(["/bin/ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True)
    return r.returncode == 0 and not r.stdout.strip().startswith("Z")
def start(path):
    with open(path, "rb") as f:
        plist = plistlib.load(f)
    env = dict(os.environ, **plist.get("EnvironmentVariables", {}))
    p = subprocess.Popen(plist["ProgramArguments"], env=env, stdin=subprocess.DEVNULL, stdout=open(plist["StandardOutPath"], "ab"),
                         stderr=open(plist["StandardErrorPath"], "ab"), start_new_session=True)
    with open(job, "w") as f:
        json.dump({"pid": p.pid, "path": path}, f)
verb, now = sys.argv[1], held()
if verb == "print":
    if now is None:
        sys.exit(113)
    print("\tstate = %%s\n\tpath = %%s" %% ("running" if alive(now["pid"]) else "not running", now["path"]))
elif verb == "bootout" and now:
    if alive(now["pid"]):
        os.kill(now["pid"], signal.SIGTERM)
        for _ in range(100):
            if not alive(now["pid"]):
                break
            time.sleep(0.05)
    os.unlink(job)
elif verb == "bootstrap":
    if now is not None or os.path.exists(os.path.join(here, "refuse")):
        sys.exit(5)
    start(sys.argv[3])
'''

# What stands in for the service: it writes the log line the real one writes once it is up, and the code it was started from.
STAND_IN = '''#!/bin/sh
exec "%(python)s" -I -B -c '
import datetime, json, os, sys, time
home, service = os.environ["GARRICK_REMOTE_HOME"], sys.argv[1]
with open(service) as f:
    ran = f.read().splitlines()[-1]
with open(os.path.join(home, "ran.log"), "a") as f:
    f.write(ran + "\\n")
with open(os.path.join(home, "service.log"), "a") as f:
    f.write(json.dumps({"t": datetime.datetime.now().astimezone().isoformat(timespec="seconds"), "tool": "service", "outcome": "started"}) + "\\n")
time.sleep(600)
' "$@"
'''
OLD_LINE = "# the service of an older Garrick"


class Case(tu.Case):
    """An installed workspace with the remote access files of an older Garrick, its service running from them."""

    running_code = OLD_LINE

    def setUp(self):
        super().setUp()
        self.store, self.bin = self.base / "r", self.base / "lc"
        self.bin.mkdir()
        ctl = self.bin / "launchctl"
        ctl.write_text(LAUNCHCTL % {"python": sys.executable})
        ctl.chmod(0o755)
        more = mock.patch.dict(os.environ, {"GARRICK_REMOTE_HOME": str(self.store), "GARRICK_REMOTE_LAUNCHCTL": str(ctl),
                                            "GARRICK_REMOTE_APP": str(self.base / "no-app"), "GARRICK_REMOTE_RELAY_CLI": str(self.base / "no-relay")})
        more.start()
        self.addCleanup(more.stop)
        shutil.copytree(str(REPO / "extras" / "remote"), str(self.root / "System" / "remote"), ignore=shutil.ignore_patterns("tests", "__pycache__"))
        self.commit(self.root, "remote access")
        self.shipped = (self.root / SERVICE).read_text()
        self.as_if_older(SERVICE, self.older(self.shipped))
        self.runtime()
        self.write_store("on")
        (self.store / "logs").mkdir()

    def tearDown(self):
        self.stop_job()                      # before the folder goes, and job.json with it: a service must not outlive its test
        super().tearDown()

    def older(self, text):
        return text + OLD_LINE + "\n"

    def runtime(self, lock=None):
        python = self.store / "runtime" / "python" / "bin" / "python3"
        python.parent.mkdir(parents=True, exist_ok=True)
        python.write_text(STAND_IN % {"python": sys.executable})
        python.chmod(0o755)
        self.ready(lock or tu.sha((self.root / "System/remote/requirements.lock").read_bytes()))
        return python

    def ready(self, lock):
        (self.store / "runtime" / "ready.json").write_text(json.dumps({"ok": True, "lock": lock}))

    def write_store(self, status, port=1):
        (self.store / "settings.json").write_text(json.dumps(
            {"status": status, "port": port, "address": {"url": "http://127.0.0.1:%d" % port, "adapter": "own"}}))

    def start(self, workspace=None):
        """The service as Garrick starts it, from the files that are there now."""
        ws = workspace or self.root
        args = [str(self.store / "runtime" / "python" / "bin" / "python3"), str(ws / SERVICE), "--workspace", str(ws)]
        path = self.base / "home" / "Library" / "LaunchAgents" / "garrick.remote.plist"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(plistlib.dumps({"Label": "garrick.remote", "ProgramArguments": args, "StandardOutPath": str(self.store / "logs" / "o"),
                                         "StandardErrorPath": str(self.store / "logs" / "e")}))
        update.subprocess.run([str(self.bin / "launchctl"), "bootstrap", "gui/0", str(path)], check=True)
        self.wait(lambda: (self.store / "service.log").is_file())
        (self.bin / "calls.log").write_text("")
        return self.pid()

    def wait(self, ready, seconds=30):
        until = time.time() + seconds
        while not ready():
            self.assertLess(time.time(), until, "it did not come up")
            time.sleep(0.05)

    def pid(self):
        try:
            return json.loads((self.bin / "job.json").read_text())["pid"]
        except (OSError, ValueError):
            return None

    def alive(self, pid):
        r = update.subprocess.run(["/bin/ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True)
        return r.returncode == 0 and not r.stdout.strip().startswith("Z")

    def stop_job(self):
        pid = self.pid()
        if not pid or not self.alive(pid):
            return
        os.kill(pid, signal.SIGTERM)
        until = time.time() + 5
        while self.alive(pid) and time.time() < until:
            time.sleep(0.05)
        if self.alive(pid):
            os.kill(pid, signal.SIGKILL)

    def ran(self):
        return (self.store / "ran.log").read_text().splitlines()

    def calls(self):
        return [line.split()[0] for line in (self.bin / "calls.log").read_text().splitlines()]

    def remote_said(self, result):
        return [line for line in result["then"] if "emote access" in line]


class TestARunningServiceRestarts(Case):
    def test_it_runs_the_new_files_after_the_update(self):
        before = self.start()
        self.assertEqual([OLD_LINE], self.ran())
        result = self.apply()
        self.assertIn(SERVICE, result["done"]["replace"])
        self.assertEqual(self.shipped, (self.root / SERVICE).read_text())
        self.assertNotEqual(before, self.pid(), "the service was not restarted")
        self.assertFalse(self.alive(before))
        self.assertTrue(self.alive(self.pid()))
        self.assertEqual([OLD_LINE, self.shipped.splitlines()[-1]], self.ran())
        self.assertEqual(["Remote access: the service restarted on the new software."], self.remote_said(result))

    def test_the_report_says_it_first_and_touches_nothing(self):
        before = self.start()
        steps = [w for w, _ in update.next_steps(self.root, self.plan()) if "remote access" in w]
        self.assertEqual(1, len(steps), steps)
        self.assertIn("Restart the remote access service", steps[0])
        self.assertEqual(before, self.pid())
        self.assertEqual({"print"}, set(self.calls()))

    def test_a_service_that_does_not_come_back_is_said_and_the_update_is_done(self):
        self.start()
        (self.bin / "refuse").write_text("")
        result = self.apply()
        [said] = self.remote_said(result)
        self.assertIn("the service did not restart", said)
        self.assertIn("choose Turn off, then Turn on", said)
        self.assertNotIn("off and on again", said)        # one instruction, not two that differ
        self.assertTrue(result["stamped"])
        self.assertEqual([], result["problems"])

    def test_a_new_lock_sets_the_software_up_first_as_resume_does(self):
        before = self.start()
        self.ready("0" * 64)
        asked = self.base / "setup.log"
        (self.root / "System/remote/setup_runtime.py").write_text("import sys\nopen(%r, 'w').write(' '.join(sys.argv[1:]))\n" % str(asked))
        self.commit(self.root, "a set-up that only writes down how it was called")
        with mock.patch.object(update, "extras_shipped", lambda names, real=update.extras_shipped: {
                k: v for k, v in real(names).items() if k != "System/remote/setup_runtime.py"}):
            result = self.apply()
        [said] = self.remote_said(result)
        self.assertIn("is being set up in the background", said)
        self.wait(asked.is_file)
        self.wait(lambda: asked.read_text())
        self.assertEqual("--workspace %s --then-start" % self.root, asked.read_text())
        self.assertEqual(before, self.pid())


class TestAServiceThatStaysAsItIs(Case):
    def unchanged(self, before):
        result = self.apply()
        self.assertIn(SERVICE, result["done"]["replace"])
        self.assertEqual([], self.remote_said(result))
        self.assertEqual(before, self.pid())
        self.assertEqual(set(), set(self.calls()) - {"print"})

    def test_paused_or_off(self):
        before = self.start()
        for status in ("paused", "off"):
            with self.subTest(status):
                self.write_store(status)
                self.as_if_older(SERVICE, self.older(self.shipped))
                self.unchanged(before)
                self.assertTrue(self.alive(before))

    def test_another_workspaces_service(self):
        """Two workspaces on one Mac, one service: only the workspace whose it is restarts it."""
        other = self.base / "other"
        shutil.copytree(str(self.root / "System" / "remote"), str(other / "System" / "remote"))
        self.unchanged(self.start(workspace=other))

    def test_one_that_stopped(self):
        before = self.start()
        os.kill(before, signal.SIGTERM)
        self.wait(lambda: not self.alive(before))
        self.unchanged(before)

    def test_none_was_ever_started(self):
        (self.bin / "calls.log").write_text("")
        self.unchanged(None)

    def test_the_files_did_not_change(self):
        before = self.start()
        self.apply()
        pid = self.pid()
        self.assertNotEqual(before, pid)
        (self.bin / "calls.log").write_text("")
        self.as_if_older("System/rules.md", "# Older rules\n")
        result = self.apply()
        self.assertIn("System/rules.md", result["done"]["replace"])
        self.assertEqual([], self.remote_said(result))
        self.assertEqual((pid, []), (self.pid(), self.calls()))

    def test_a_file_of_it_waits_to_be_merged(self):
        before = self.start()
        limits = (self.root / "System/remote/limits.py").read_text()
        self.as_if_older("System/remote/limits.py", limits + "# older\n", user_text=limits + "# mine\n")
        result = self.apply()
        [said] = self.remote_said(result)
        self.assertIn("To do: Remote access: the service still runs the software from before the update", said)
        self.assertIn("System/remote/limits.py", said)
        self.assertEqual(before, self.pid())

    def test_a_fake_home_with_no_stand_in_never_asks_launchd(self):
        self.start()
        with mock.patch.dict(os.environ), mock.patch.object(update, "remote_service", side_effect=AssertionError("asked")):
            del os.environ["GARRICK_REMOTE_LAUNCHCTL"]
            self.assertEqual([], update.remote_steps(self.root, self.plan(), {SERVICE}))

    def test_an_answer_that_does_not_come_is_one_line(self):
        plan = self.plan()          # the plan asks git about a program's parts: only the service's answer stays out here
        with mock.patch.object(update.subprocess, "run", side_effect=update.subprocess.TimeoutExpired("python3", 1)):
            [(what, fn)] = update.remote_steps(self.root, plan, {SERVICE})
        self.assertIsNone(fn)
        self.assertIn("could not tell whether its service runs", what)


@unittest.skipUnless(REAL, "GARRICK_TEST_REMOTE_PYTHON names no interpreter with the extra's packages")
class TestTheRealService(Case):
    """The extra's own service, on loopback and a free port, with a store of the test's own."""

    def older(self, text):
        old = text.replace('{"status": "ok"}', '{"status": "from before"}')
        assert old != text
        return old

    def runtime(self, lock=None):
        python = super().runtime(lock)
        python.unlink()
        python.write_text('#!/bin/sh\nexec "%s" "$@"\n' % REAL)
        python.chmod(0o755)

    def health(self):
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with opener.open("http://127.0.0.1:%d/health" % self.port, timeout=2) as r:
                return json.loads(r.read())["status"]
        except (OSError, ValueError):
            return None

    def test_the_new_code_answers_after_the_update(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.write_store("on", self.port)
        self.start()
        self.wait(self.health)
        self.assertEqual("from before", self.health())
        result = self.apply()
        self.assertEqual(["Remote access: the service restarted on the new software."], self.remote_said(result))
        self.wait(self.health)
        self.assertEqual("ok", self.health())


if __name__ == "__main__":
    unittest.main()
