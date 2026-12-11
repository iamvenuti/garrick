"""Remote access (preview): the start-up agent keeps the service running (#822).

    cd tests && python3 -m unittest test_remote_launchagent

Standard library only. A fake launchd stands in for this Mac: nothing here calls the real launchctl, and no test waits (the sleep is a recorder).
"""
from __future__ import annotations

import json
import sys
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "extras" / "remote" / "tests"))

from remote_fixture import RemoteCase, mod  # noqa: E402


class FakeLaunchd:
    """launchctl as launchd behaves on a clean Mac: `bootout` returns before the job is gone (it stays visible to `print` for `lingers` calls,
    and a `bootstrap` meanwhile fails with 5), and the first `bootstrap` may fail with `first_fails` codes in a row."""

    def __init__(self, lingers=3, fail_bootstraps=0, loaded_from=None):
        self.lock = threading.Lock()
        self.calls = []
        self.lingers = lingers
        self.left = 0
        self.fail_bootstraps = fail_bootstraps
        self.path = loaded_from            # the plist the loaded job runs, or None
        self.sleeps = []

    def verbs(self):
        return [c[0] for c in self.calls]

    def count(self, verb):
        return self.verbs().count(verb)

    def __call__(self, argv, **kw):
        verb = argv[1]
        with self.lock:
            self.calls.append((verb,) + tuple(argv[2:]))
            if verb == "print":
                if self.path is None:
                    return SimpleNamespace(returncode=113, stdout="", stderr="Could not find service")
                if self.left > 0:
                    self.left -= 1
                    if self.left == 0:
                        self.path = None
                return SimpleNamespace(returncode=0, stdout="gui/501/garrick.remote = {\n\tstate = running\n\tpath = %s\n}\n" % (self.path or "gone"), stderr="")
            if verb == "bootout":
                if self.path is not None:
                    self.left = self.lingers + 1 if self.lingers else 0
                    if not self.lingers:
                        self.path = None
                return SimpleNamespace(returncode=0, stdout="", stderr="")
            if verb == "bootstrap":
                if self.path is not None or self.fail_bootstraps > 0:
                    self.fail_bootstraps = max(0, self.fail_bootstraps - 1)
                    return SimpleNamespace(returncode=5, stdout="", stderr="Bootstrap failed: 5: Input/output error")
                self.path = argv[3]
                return SimpleNamespace(returncode=0, stdout="", stderr="")
        return SimpleNamespace(returncode=0, stdout="", stderr="")


class Case(RemoteCase):
    def setUp(self):
        super().setUp()
        self.la = mod("launchagent")
        self.fake = FakeLaunchd()
        real = self.la.pause
        self.la.pause = lambda seconds: self.fake.sleeps.append(seconds)
        self.addCleanup(lambda: setattr(self.la, "pause", real))
        self.logs = self.state.home() / "logs"

    def install(self, python="/x/python3", fake=None):
        return self.la.install(self.ws, Path(python), Path("/x/service.py"), self.logs, runner=fake or self.fake)


class Loading(Case):
    def test_it_waits_until_launchd_no_longer_finds_the_old_job_then_loads(self):
        self.fake.path = "/old/place.plist"
        self.assertEqual(self.install(), {"ok": True})
        verbs = self.fake.verbs()
        self.assertLess(verbs.index("bootout"), verbs.index("bootstrap"))
        between = verbs[verbs.index("bootout"):verbs.index("bootstrap")]
        self.assertGreaterEqual(between.count("print"), 4)           # the job stayed visible for three calls
        self.assertEqual(self.fake.count("bootstrap"), 1)
        self.assertEqual(self.fake.path, str(self.la.plist_path()))
        self.assertTrue(self.la.loaded(self.fake))
        self.assertFalse((self.logs / "launchctl.json").exists())    # nothing failed

    def test_the_wait_is_bounded_and_the_bootstrap_still_runs(self):
        self.fake.lingers = 10 ** 6
        self.fake.path = "/old/place.plist"
        self.install()
        self.assertEqual(self.fake.count("bootstrap"), 2)              # tried, retried
        self.assertLessEqual(self.fake.count("print"), self.la.BOOTOUT_POLLS + 1)
        self.assertLessEqual(sum(self.fake.sleeps), 5 + 1 + 0.01)

    def test_a_failed_bootstrap_is_tried_once_more_after_one_second(self):
        self.fake.fail_bootstraps = 1
        self.assertEqual(self.install(), {"ok": True})
        self.assertEqual(self.fake.count("bootstrap"), 2)
        self.assertIn(1.0, self.fake.sleeps)
        self.assertTrue(self.la.loaded(self.fake))

    def test_two_failures_say_so_and_leave_the_last_one_in_the_log(self):
        self.fake.fail_bootstraps = 2
        out = self.install()
        self.assertFalse(out["ok"])
        self.assertEqual(out["say"], "The service did not start. Turn remote access off and on again.")
        self.assertEqual(self.fake.count("bootstrap"), 2)
        note = json.loads((self.logs / "launchctl.json").read_text())
        self.assertEqual(note["returncode"], 5)
        self.assertIn("Input/output error", note["stderr"])
        self.assertEqual(note["call"], "bootstrap")
        self.assertTrue(str(self.logs / "launchctl.json").startswith(str(self.state.home())))

    def test_the_log_keeps_the_last_failure_only(self):
        self.fake.fail_bootstraps = 2
        self.install()
        first = (self.logs / "launchctl.json").read_text()
        self.fake.fail_bootstraps = 1
        self.fake.path = None
        self.install()                                                  # fails once, then loads: its failure is the last one
        second = json.loads((self.logs / "launchctl.json").read_text())
        self.assertEqual(second["returncode"], 5)
        self.assertEqual(len(list(self.logs.glob("launchctl.json*"))), 1)
        self.assertIsInstance(json.loads(first), dict)

    def test_a_launchctl_that_cannot_be_run_is_a_failure_with_a_note(self):
        def gone(argv, **kw):
            raise FileNotFoundError("no launchctl")
        out = self.install(fake=gone)
        self.assertFalse(out["ok"])
        self.assertEqual(json.loads((self.logs / "launchctl.json").read_text())["returncode"], -1)


class AlreadyRunning(Case):
    def test_a_job_that_runs_this_plist_unchanged_is_left_alone(self):
        self.assertTrue(self.install()["ok"])
        before = self.la.plist_path().read_bytes()
        self.fake.calls.clear()
        self.assertEqual(self.install(), {"ok": True})
        self.assertEqual(set(self.fake.verbs()), {"print"})           # no bootout, no bootstrap
        self.assertEqual(self.la.plist_path().read_bytes(), before)
        self.assertEqual(self.fake.path, str(self.la.plist_path()))   # still loaded

    def test_check_the_address_again_never_stops_a_running_service(self):
        self.turn_on()
        python = self.state.runtime_dir() / "python" / "bin" / "python3"
        python.parent.mkdir(parents=True)
        python.write_text("#!/bin/sh\n", encoding="utf-8")
        (self.state.runtime_dir() / "ready.json").write_text('{"ok": true, "lock": "%s"}' % self.state.lock_hash(), encoding="utf-8")
        act = mod("settings_actions")
        real = self.la._run
        self.la._run = self.fake
        self.addCleanup(lambda: setattr(self.la, "_run", real))
        self.assertTrue(act.start_if_on(self.ws)["ok"])
        self.fake.calls.clear()
        self.assertTrue(act.start_if_on(self.ws)["ok"])
        self.assertEqual(set(self.fake.verbs()), {"print"})

    def test_a_job_from_another_plist_or_with_other_bytes_is_replaced(self):
        self.assertTrue(self.install()["ok"])
        self.fake.calls.clear()
        self.assertTrue(self.install(python="/y/other-python3")["ok"])       # the file would change
        self.assertEqual(self.fake.count("bootout"), 1)
        self.assertEqual(self.fake.count("bootstrap"), 1)
        self.fake.calls.clear()
        self.fake.path = "/somewhere/else.plist"                             # same bytes, but launchd runs another file
        self.assertTrue(self.install(python="/y/other-python3")["ok"])
        self.assertEqual(self.fake.count("bootout"), 1)

    def test_a_job_that_is_not_loaded_is_loaded_even_when_the_file_is_there(self):
        self.assertTrue(self.install()["ok"])
        self.fake.path = None
        self.fake.calls.clear()
        self.assertTrue(self.install()["ok"])
        self.assertEqual(self.fake.count("bootstrap"), 1)
        self.assertEqual(self.fake.path, str(self.la.plist_path()))

    def test_text_that_does_not_read_is_not_taken_for_a_running_job(self):
        self.assertTrue(self.install()["ok"])

        class Odd(FakeLaunchd):
            def __call__(self, argv, **kw):
                r = super().__call__(argv, **kw)
                if argv[1] == "print" and r.returncode == 0:
                    r.stdout = "something else entirely"
                return r
        odd = Odd(lingers=0)
        odd.path = str(self.la.plist_path())
        self.assertTrue(self.install(fake=odd)["ok"])
        self.assertEqual(odd.count("bootout"), 1)                            # when unsure: the restart path, never a silent stale job


class AtOnce(Case):
    def test_two_installs_at_once_leave_one_job_loaded(self):
        fake = FakeLaunchd(lingers=0)
        results = []
        gate = threading.Barrier(2)

        def go():
            gate.wait()
            results.append(self.install(fake=fake))
        threads = [threading.Thread(target=go) for _ in range(2)]
        [t.start() for t in threads]
        [t.join(30) for t in threads]
        self.assertEqual(results, [{"ok": True}, {"ok": True}])
        self.assertEqual(fake.count("bootstrap"), 1)                    # the second found the first's job and did nothing
        self.assertEqual(fake.path, str(self.la.plist_path()))


if __name__ == "__main__":
    unittest.main()
