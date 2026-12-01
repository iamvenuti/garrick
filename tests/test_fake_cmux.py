"""The tests that build the status page, and desk's, never reach an installed cmux (0.88.0, B3).

    cd tests && python3 -m unittest test_fake_cmux

The page asks `cmux sessions list` for the sessions open in tabs, whenever a cmux is on the PATH. A test that builds the
page on a Mac with cmux installed would ask the real one. These cases put a script named `cmux` first on the PATH, as an
installed one would be, and a temporary HOME, and run the page's tests and desk's in a process of their own: the script
must hear nothing.

The script here is the recorder. `tests/fake_cmux.py` is the fake the tests use instead.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True

import fake_cmux  # noqa: E402

TESTS = Path(__file__).resolve().parent
EXTRAS = TESTS.parent / "extras"

RECORDER = """#!/bin/sh
echo "$*" >> "$RECORDER_LOG"
case "$1 $2" in "sessions list") echo '{"sessions":[]}';; *) echo '{}';; esac
"""

# Quick cases that build the page, or hand a prompt to a tab, each of which asked cmux before this change.
PAGE_AND_DESK = ("test_page_hold", "test_your_work", "test_threads_card", "test_waiting_card", "test_agents_working", "test_status_find",
                 "test_status_graph_ignored", "test_cmux.HandOverTest.test_a_multiline_prompt_with_unicode_and_a_backslash_n_is_one_paste_and_one_submit",
                 "test_cmux.HandOverTest.test_a_byte_that_is_not_utf8_is_refused_on_every_path_that_takes_a_prompt")


class Installed(unittest.TestCase):
    """A cmux the machine has, as a script first on the PATH, and a HOME of its own."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name).resolve()
        self.log = self.tmp / "recorder.log"
        recorder = self.tmp / "installed" / "cmux"
        recorder.parent.mkdir()
        recorder.write_text(RECORDER, encoding="utf-8")
        recorder.chmod(0o755)
        (self.tmp / "home").mkdir()
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith(("GIT_CONFIG", "GARRICK_", "FAKE_CMUX", "CMUX_"))}
        self.env.update(PATH=str(recorder.parent) + os.pathsep + os.environ.get("PATH", ""), HOME=str(self.tmp / "home"),
                        RECORDER_LOG=str(self.log), PYTHONDONTWRITEBYTECODE="1")

    def heard(self):
        return self.log.read_text(encoding="utf-8").splitlines() if self.log.is_file() else []

    def run_py(self, *args, timeout=600):
        return subprocess.run([sys.executable, *args], cwd=str(TESTS), env=self.env, capture_output=True, text=True,
                              timeout=timeout, stdin=subprocess.DEVNULL)

    def test_the_recorder_hears_a_page_that_does_not_use_the_fake(self):
        # The control: with nothing in the way, the library asks the script on the PATH. Without this the cases below hold nothing.
        done = self.run_py("-c", "import sys; sys.path.insert(0, %r); import cmuxlib as cx; print(cx.records())"
                                 % str(EXTRAS / "cmux"))
        self.assertEqual(0, done.returncode, done.stderr)
        self.assertEqual(["sessions list --json --all"], self.heard())

    def test_the_page_and_desk_tests_call_no_installed_cmux(self):
        done = self.run_py("-m", "unittest", *PAGE_AND_DESK)
        self.assertEqual(0, done.returncode, done.stderr[-2000:])
        self.assertEqual([], self.heard())


class EveryPageBuild(unittest.TestCase):
    def test_a_module_that_builds_the_page_has_the_fake(self):
        # The list of modules above is picked by hand; this one finds the next module that builds the page.
        bare = [p.name for p in sorted(TESTS.glob("test_*.py")) if p.name != Path(__file__).name
                and "status.build(" in p.read_text(encoding="utf-8") and "fake_cmux" not in p.read_text(encoding="utf-8")]
        self.assertEqual([], bare, "these build the page with no fake cmux: call fake_cmux.start() in setUpModule")


class TheFake(unittest.TestCase):
    def test_it_comes_first_on_the_path_and_answers_with_no_sessions(self):
        sys.path.insert(0, str(EXTRAS / "cmux"))
        try:
            import cmuxlib as cx
        finally:
            sys.path.pop(0)
        fake = fake_cmux.use(self, home=True)
        self.assertEqual(str(fake.path), cx.binary())
        self.assertEqual(str(fake.path.parent), os.environ["PATH"].split(os.pathsep)[0])
        self.assertEqual([], cx.records())
        self.assertEqual([["sessions", "list", "--json", "--all"]], fake.calls())
        self.assertEqual(str(fake.log.parent.parent / "home"), os.environ["HOME"])

    def test_it_is_undone_when_the_test_ends(self):
        before = dict(os.environ)
        inner = unittest.TestCase()
        fake_cmux.use(inner)
        self.assertNotEqual(before.get("GARRICK_CMUX"), os.environ["GARRICK_CMUX"])
        inner.doCleanups()
        self.assertEqual(before.get("GARRICK_CMUX"), os.environ.get("GARRICK_CMUX"))
        self.assertEqual(before["PATH"], os.environ["PATH"])

    def test_the_module_form_stops_what_it_started(self):
        before = dict(os.environ)
        fake = fake_cmux.start()
        self.assertEqual(str(fake.path), os.environ["GARRICK_CMUX"])
        fake_cmux.stop()
        self.assertEqual(before.get("GARRICK_CMUX"), os.environ.get("GARRICK_CMUX"))
        self.assertFalse(fake.path.exists())


if __name__ == "__main__":
    unittest.main()
