"""What an update does about the Garrick.app that runs (#906): after a rebuild the app built from that folder is asked to quit, once, and the
new one is opened. One that stays, for an open Ask exchange or a dialog, is said with the one thing to do; nothing is ever forced.

    cd tests && python3 -m unittest test_update_app

The running app is a `sleep` under the app's own path, in a folder of the test's, and stand-ins take the place of osascript and open. The last
class shows that the account's own Garrick.app is out of reach from a home of a test's own.
"""

from __future__ import annotations

import json
import os
os.environ["GARRICK_NO_OUTSIDE"] = "1"   # no install or update started here reaches this Mac's home (H1)
import signal
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

import test_update as tu  # noqa: E402
from test_update import tearDownModule  # noqa: E402,F401  M1: checks and removes the shared master on Python 3.9 too

update = tu.update
REPO = tu.REPO

ASK = '''#!%(python)s
"""osascript, as the update uses it: writes down how it was called and does what `mode` beside it says."""
import json, os, signal, sys
here = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(here, "asked.log"), "a") as f:
    f.write(json.dumps(sys.argv[1:]) + "\\n")
mode = open(os.path.join(here, "mode")).read().strip()
if mode == "quits":
    os.kill(int(sys.argv[-2]), signal.SIGTERM)
if mode == "error":
    sys.exit(1)
print({"quits": "asked", "stays": "asked"}.get(mode, mode))
'''
OPEN = '''#!%(python)s
"""open, as the update uses it: writes down how it was called and starts a stand-in of the app."""
import json, os, subprocess, sys
here = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(here, "opened.log"), "a") as f:
    f.write(json.dumps(sys.argv[1:]) + "\\n")
mode = open(os.path.join(here, "mode-open")).read().strip()
if mode == "fails":
    sys.exit(1)
if mode == "opens":
    app = [a for a in sys.argv[1:] if a.endswith(".app")][0]
    p = subprocess.Popen([app + "/Contents/MacOS/Garrick", "600"], executable="/bin/sleep", stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
    with open(os.path.join(here, "new.pid"), "w") as f:
        f.write(str(p.pid))
'''


class Case(tu.ExtrasCase):
    def setUp(self):
        super().setUp()
        self.bin = self.base / "stand-ins"
        self.bin.mkdir()
        for name, text in (("osascript", ASK), ("open", OPEN)):
            (self.bin / name).write_text(text % {"python": sys.executable})
            (self.bin / name).chmod(0o755)
        self.mode("quits")
        self.home = self.base / "home"
        self.home.mkdir(exist_ok=True)
        self.app = self.home / "Applications" / "Garrick.app"
        (self.app / "Contents" / "MacOS").mkdir(parents=True)
        env = mock.patch.dict(os.environ, {"HOME": str(self.home), "GARRICK_OSASCRIPT": str(self.bin / "osascript"), "GARRICK_OPEN": str(self.bin / "open")})
        env.start()
        self.addCleanup(env.stop)
        for name, seconds in (("APP_QUIT_WAIT", 1.5), ("APP_OPEN_WAIT", 1.5)):
            p = mock.patch.object(update, name, seconds, create=True)      # an older update.py has no such wait
            p.start()
            self.addCleanup(p.stop)

    def mode(self, quit, opens="opens"):
        (self.bin / "mode").write_text(quit)
        (self.bin / "mode-open").write_text(opens)

    def start(self, app=None, argv=("600",), **kw):
        """A process whose command is the app's own program, as macOS starts it."""
        program = str((app or self.app) / "Contents/MacOS/Garrick")
        p = subprocess.Popen([program] + list(argv), executable="/bin/sleep", **kw)
        self.addCleanup(self.end, p)
        self.listed(p, program)
        return p

    def listed(self, p, program):
        """Wait until the stand-in shows in the process list under `program`, as update.py reads it. One that has ended already,
        as `sleep` does with a word it refuses, is not waited for."""
        until = time.monotonic() + 30
        while p.poll() is None and not update.processes().get(p.pid, (0, ""))[1].startswith(program):
            self.assertLess(time.monotonic(), until, "the stand-in never showed in the process list")
            time.sleep(0.05)

    def end(self, p):
        if p.poll() is None:
            p.terminate()
        p.wait(10)

    def tearDown(self):
        new = self.bin / "new.pid"
        if new.is_file():
            try:
                os.kill(int(new.read_text()), signal.SIGTERM)
            except OSError:
                pass
        super().tearDown()

    def log(self, name):
        path = self.bin / name
        return [json.loads(line) for line in path.read_text().splitlines()] if path.is_file() else []

    @property
    def number(self):
        return update.release_of(REPO)

    @property
    def by_hand(self):
        return "To do: Quit Garrick and open it again to run %s." % self.number

    @property
    def not_closed(self):
        return ("To do: Garrick was asked to quit and has not closed yet. Open it again once it has closed, to run %s. "
                "If it stays open, quit it first." % self.number)

    def reaped(self, p):
        """A process this test started stays a zombie until it is waited for, as no app of a user's does."""
        import threading
        t = threading.Thread(target=p.wait, daemon=True)
        t.start()
        return p


class TestTheRunningAppRestarts(Case):
    def test_it_is_asked_to_quit_and_the_new_one_is_opened(self):
        p = self.reaped(self.start())
        self.assertEqual("Garrick restarted and now runs %s." % self.number, update.restart_app(self.app))
        self.assertIsNotNone(p.wait(5))
        [asked] = self.log("asked.log")
        self.assertEqual(["-l", "JavaScript", "-e"], asked[:3])
        self.assertEqual([str(p.pid), str(self.app)], asked[-2:])
        self.assertEqual([["-g", str(self.app), "--args", "--after-update"]], self.log("opened.log"))

    def test_one_that_does_not_run_is_not_opened(self):
        self.assertEqual("", update.restart_app(self.app))
        self.assertEqual([[], []], [self.log("asked.log"), self.log("opened.log")])

    def test_one_that_stays_is_asked_once_and_never_stopped(self):
        """`busy`: Ask or a dialog is open. `stays`: the app refused by itself, or is still at it when the wait ends."""
        for mode in ("busy", "stays", "refused", "other", "error"):       # `stays` may still close after the report, so its words differ
            with self.subTest(mode):
                self.mode(mode)
                p = self.start()
                began = time.monotonic()
                self.assertEqual(self.not_closed if mode == "stays" else self.by_hand, update.restart_app(self.app))
                self.assertLess(time.monotonic() - began, 10)
                self.assertIsNone(p.poll(), "the app was stopped")
                self.assertEqual(1, len(self.log("asked.log")))
                self.assertEqual([], self.log("opened.log"))
                (self.bin / "asked.log").unlink()
                self.end(p)

    def test_one_with_a_request_out_is_not_asked(self):
        for script, held in (("ask.py --json ask", True), ("page_action.py --via page", True), ("ask.py --json keep", False), ("live.py", False)):
            with self.subTest(script):
                seen = {10: (1, "app"), 11: (10, "/usr/bin/python3 /w/System/status/" + script)}
                self.assertEqual(held, update.app_at_work(10, seen))
        self.start()
        with mock.patch.object(update, "app_at_work", return_value=True):
            self.assertEqual(self.by_hand, update.restart_app(self.app))
        self.assertEqual([], self.log("asked.log"))

    def test_one_that_does_not_open_again_is_said(self):
        for mode in ("fails", "nothing"):
            with self.subTest(mode):
                self.mode("quits", mode)
                self.reaped(self.start())
                self.assertIn("To do: Open Garrick to run %s" % self.number, update.restart_app(self.app))

    def test_an_update_started_from_the_app_leaves_it_open_and_says_what_to_do(self):
        """Quitting it would end the update's own parent, and the report with it."""
        me = os.getpid()
        seen = {me: (50, "python3 update.py"), 50: (40, "python3 release.py"), 40: (30, "python3 page_action.py"),
                30: (1, str(self.app / "Contents/MacOS/Garrick"))}
        with mock.patch.object(update, "processes", return_value=seen):
            self.assertEqual(self.by_hand, update.restart_app(self.app))
        self.assertEqual([], self.log("asked.log"))

    def test_only_the_app_of_this_folder(self):
        """A scratch build, or Garrick in another folder, shares the identifier and not the path."""
        other = self.home / "Elsewhere" / "Garrick.app"
        p = self.start(other)
        agent = self.start(argv=("600", "--remote-agent"))      # sleep refuses the word and ends; its command is read below all the same
        self.end(agent)
        self.assertEqual([], update.app_running(self.app, {7: (1, "%s/Contents/MacOS/Garrick --remote-agent status" % self.app),
                                                           8: (1, "vi %s/Contents/MacOS/Garrick" % self.app)}))
        self.assertEqual("", update.restart_app(self.app))
        self.assertIsNone(p.poll())
        self.assertEqual([], self.log("asked.log"))


class TestTheStepOfAnUpdate(Case):
    def setUp(self):
        super().setUp()
        self.install_extra("status")
        self.as_if_older("System/status/app/make-app.sh", "#!/bin/bash\n# older\n")
        self.built_app()
        self.app = self.base / "Applications" / "Garrick.app"

    def run_update(self, code=0):
        with mock.patch.object(update, "on_mac", lambda: True), mock.patch.object(update, "make_app", return_value=(code, "x")), \
                mock.patch.object(update, "restart_app", return_value="restarted") as restart:
            p = self.plan()
            steps = [w for w, _ in update.next_steps(self.root, p)]
            self.assertFalse(restart.called)                # the report changes nothing
            return steps, update.apply(self.root, p), restart

    def test_the_app_that_runs_after_the_update_is_the_new_one(self):
        """The whole way: an update that builds the app again while it runs. The old one quit, and a new one runs from the same place."""
        old = self.reaped(self.start())
        with mock.patch.dict(os.environ, {"HOME": str(self.base)}), mock.patch.object(update, "on_mac", lambda: True), \
                mock.patch.object(update, "make_app", return_value=(0, str(self.app))):
            result = self.apply()
        try:
            old.wait(5)
        except subprocess.TimeoutExpired:
            self.fail("the app from before the update still runs: %s" % result["then"])
        self.assertTrue((self.bin / "new.pid").is_file(), "the new app was not opened")
        self.assertEqual("Garrick restarted and now runs %s." % self.number, result["then"][-1])

    def test_it_is_the_last_step_and_the_report_says_it_first(self):
        steps, result, restart = self.run_update()
        self.assertIn("Restart Garrick.app in %s if it is open" % self.app.parent, steps[-1])
        self.assertEqual("restarted", result["then"][-1])
        restart.assert_called_once_with(self.app)

    def short(self, app_answer, build=(0, "/Users/dana/Applications/Garrick.app. Built with SDK 26.5")):
        """What the update prints, with the app built and `app_answer` the running app's part."""
        import contextlib
        import io
        with mock.patch.object(update, "on_mac", lambda: True), mock.patch.object(update, "make_app", return_value=build), \
                mock.patch.object(update, "restart_app", return_value=app_answer), contextlib.redirect_stdout(io.StringIO()) as said:
            self.assertEqual(0, update.main([str(self.root), "--apply"]))
        return [line for line in said.getvalue().splitlines() if not line.startswith("To read the details")]

    def test_an_app_that_restarted_by_itself_leaves_nothing_to_do(self):
        """#955: "Garrick is now X. All good.", and nothing of the SDK, the restart or where the app is."""
        self.assertEqual(["Garrick is now %s." % self.number, "All good."], self.short("Garrick restarted and now runs %s." % self.number))

    def test_an_app_to_restart_is_exactly_one_line(self):
        with mock.patch.object(update, "app_at_work", return_value=True), mock.patch.dict(os.environ, {"HOME": str(self.base)}):
            self.start()
            answer = update.restart_app(self.app)
        self.assertEqual(self.by_hand, answer)
        self.assertEqual(["Garrick is now %s." % self.number, "- Quit Garrick and open it again."], self.short(answer))

    def test_an_app_that_was_not_built_is_said(self):
        self.assertEqual(["Garrick is now %s." % self.number, "- The Garrick app was not rebuilt. Ask your assistant to rebuild it."],
                         self.short("", (1, "error: /Users/dana/x.swift:3: no")))

    def test_a_failed_build_restarts_nothing(self):
        _, result, restart = self.run_update(code=1)
        self.assertFalse(restart.called)
        self.assertEqual([], [line for line in result["then"] if "estart" in line or not line])

    def test_the_build_leaves_the_running_app_to_this_step(self):
        self.assertEqual("1", update.make_app_env()["GARRICK_KEEP_RUNNING"])
        script = (REPO / "extras/status/app/make-app.sh").read_text()
        self.assertIn('if [ "${GARRICK_KEEP_RUNNING:-}" != 1 ] && ps ', script)


class TestTheAccountsOwnApp(Case):
    """From a fake home, as every test runs in, the real Garrick.app is never asked and never opened."""

    def test_its_path_is_out_of_reach(self):
        real = Path(update.install.account_home()) / "Applications" / "Garrick.app"
        for app in (real, Path("/Applications/Garrick.app")):
            with self.subTest(str(app)), mock.patch.object(update, "processes", side_effect=AssertionError("looked for the real app")):
                self.assertFalse(update.app_reachable(app))
                self.assertEqual("", update.restart_app(app))
        self.assertEqual([[], []], [self.log("asked.log"), self.log("opened.log")])

    def test_without_stand_ins_nothing_is_asked_or_opened(self):
        """macOS's own `open` starts the app for the account, whatever HOME says: in a fake home it is never reached."""
        p = self.start()
        with mock.patch.dict(os.environ):
            del os.environ["GARRICK_OSASCRIPT"], os.environ["GARRICK_OPEN"]
            self.assertIsNone(update.mac_program("open", "GARRICK_OPEN", "/usr/bin/open"))
            self.assertEqual(self.by_hand, update.restart_app(self.app))
        self.assertIsNone(p.poll())

    def test_a_link_in_the_fake_home_does_not_lead_there(self):
        link = self.home / "Linked.app"
        link.symlink_to(Path(update.install.account_home()) / "Applications" / "Garrick.app")
        self.assertFalse(update.app_reachable(link))

    def test_nothing_is_ever_forced(self):
        text = (REPO / "update.py").read_text()
        part = text[text.index("# --------------------------------------------------------------------------- the app that runs"):text.index(
            "# --------------------------------------------------------------------------- the remote access service")]
        for word in ("forceTerminate", "os.kill", "killall", "pkill", "SIGKILL", "SIGTERM"):
            self.assertNotIn(word, part)


if __name__ == "__main__":
    unittest.main()
