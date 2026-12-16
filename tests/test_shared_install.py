"""T1 (0.97.0): the shared install a module copies for each test, and the check that no test writes it.

    cd tests && python3 -m unittest test_shared_install
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import shared_install
from shared_install import MasterChanged, SharedInstall

HERE = Path(__file__).resolve().parent


def make(base):
    (base / "ws" / "Zones").mkdir(parents=True)
    (base / "ws" / "note.md").write_text("# note\n")
    (base / "ws" / "link").symlink_to(base / "ws" / "note.md")     # an absolute link, as git and the installer write paths


class SharedInstallTest(unittest.TestCase):
    def setUp(self):
        self.shared = SharedInstall(make)
        self.shared.make()
        root = self.shared.root
        self.addCleanup(shutil.rmtree, root, True)     # whatever a test did to the master, its folder goes

    def test_each_copy_is_fresh_at_the_path_the_master_was_installed_at(self):
        base = self.shared.copy()
        self.assertEqual(self.shared.base, base)
        self.assertTrue(os.path.islink(base / "ws" / "link"))
        self.assertEqual("# note\n", (base / "ws" / "link").read_text())      # the absolute link holds in the copy
        (base / "ws" / "note.md").write_text("changed by a test\n")
        (base / "ws" / "new.md").write_text("x")
        self.shared.release()
        again = self.shared.copy()
        self.assertEqual("# note\n", (again / "ws" / "note.md").read_text())
        self.assertFalse((again / "ws" / "new.md").exists())
        self.shared.close()                                                    # the master is untouched: no error

    def test_a_test_that_writes_the_master_fails_the_module(self):
        self.shared.copy()
        (self.shared.master / "ws" / "note.md").write_text("written by a test\n")
        with self.assertRaises(MasterChanged):
            self.shared.close()

    def test_a_changed_mode_or_a_new_file_in_the_master_is_caught_too(self):
        os.chmod(self.shared.master / "ws" / "note.md", 0o600)
        with self.assertRaises(MasterChanged):
            self.shared.check()
        os.chmod(self.shared.master / "ws" / "note.md", 0o644)
        self.shared.digest = shared_install.tree_hash(self.shared.master)
        (self.shared.master / "ws" / "Zones" / "extra.md").write_text("")
        with self.assertRaises(MasterChanged):
            self.shared.check()


class AFailedInstall(unittest.TestCase):
    """L1: an install that fails leaves nothing set, so the next copy tries the install again and shows its own error."""

    def test_nothing_is_kept_of_a_failed_install(self):
        calls = []

        def make_fails_once(base):
            calls.append(base)
            if len(calls) == 1:
                raise RuntimeError("the install failed")
            make(base)

        shared = SharedInstall(make_fails_once)
        with self.assertRaisesRegex(RuntimeError, "the install failed"):
            shared.copy()
        self.assertEqual((None, None, None, None), (shared.root, shared.base, shared.master, shared.digest))
        self.assertFalse(calls[0].parent.exists())
        base = shared.copy()
        self.assertEqual("# note\n", (base / "ws" / "note.md").read_text())
        shared.close()                  # checks and removes it; the module cleanup the copy registered then finds nothing

    def test_close_after_a_failed_install_says_nothing_of_a_master(self):
        shared = SharedInstall(lambda base: (_ for _ in ()).throw(RuntimeError("no")))
        with self.assertRaises(RuntimeError):
            shared.make()
        shared.close()


class MadeAtTheFirstCopy(unittest.TestCase):
    """A module that imports another's test case gets the master at its first copy. The master is checked and removed
    when that module ends only through a tearDownModule: Python 3.9's unittest runs module cleanups only for a module
    that has one (M1). Each case runs a real suite in a child process, on this Python and on /usr/bin/python3, with a
    TMPDIR of its own, so a master left behind shows."""

    MODULE = (
        "import unittest\n"
        "from shared_install import SharedInstall\n"
        "def make(base):\n"
        "    (base / 'ws').mkdir()\n"
        "    (base / 'ws' / 'note.md').write_text('# note')\n"
        "SHARED = SharedInstall(make)\n"
        "class Case(unittest.TestCase):\n"
        "    def setUp(self):\n"
        "        self.base = SHARED.copy()\n"
        "    def tearDown(self):\n"
        "        SHARED.release()\n"
        "    def test_one(self):\n"
        "        {write}\n"
        "    def test_two(self):\n"
        "        self.assertEqual('# note', (self.base / 'ws' / 'note.md').read_text())\n"
        "{teardown}"
    )
    TEARDOWN = "def tearDownModule():\n    SHARED.close()\n"

    def run_suite(self, python, write, teardown):
        tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, tmp, True)
        own = tmp / "tmp"
        own.mkdir()
        (tmp / "test_fixture_shared.py").write_text(self.MODULE.format(
            write="(SHARED.master / 'ws' / 'note.md').write_text('written')" if write else "pass",
            teardown=self.TEARDOWN if teardown else ""))
        env = dict(os.environ, TMPDIR=str(own), PYTHONPATH=os.pathsep.join([str(tmp), str(HERE)]), PYTHONDONTWRITEBYTECODE="1")
        done = subprocess.run([python, "-m", "unittest", "test_fixture_shared"], cwd=str(tmp), env=env,
                              capture_output=True, text=True, timeout=120)
        return done, sorted(p.name for p in own.iterdir())

    def pythons(self):
        found = [sys.executable]
        if os.path.exists("/usr/bin/python3") and os.path.realpath("/usr/bin/python3") != os.path.realpath(sys.executable):
            found.append("/usr/bin/python3")
        return found

    def test_a_module_with_a_teardown_that_writes_the_master_fails_and_leaves_nothing(self):
        for python in self.pythons():
            with self.subTest(python=python):
                done, left = self.run_suite(python, write=True, teardown=True)
                self.assertNotEqual(0, done.returncode, done.stderr)
                self.assertIn("MasterChanged", done.stderr)
                self.assertEqual([], [n for n in left if n.startswith("garrick-shared-")])

    def test_a_module_with_a_teardown_that_leaves_the_master_passes_and_leaves_nothing(self):
        for python in self.pythons():
            with self.subTest(python=python):
                done, left = self.run_suite(python, write=False, teardown=True)
                self.assertEqual(0, done.returncode, done.stderr)
                self.assertEqual([], [n for n in left if n.startswith("garrick-shared-")])

    def test_every_module_that_takes_test_updates_case_has_a_teardown(self):
        takes = re.compile(r"^\s*(?:import test_update\b|from test_update import )", re.M)
        teardown = re.compile(r"^(?:def tearDownModule\(|tearDownModule\s*=|from test_update import [^\n]*\btearDownModule\b)", re.M)
        missing = [p.name for p in sorted(HERE.glob("test*.py"))
                   if p.name != "test_update.py" and takes.search(p.read_text(encoding="utf-8"))
                   and not teardown.search(p.read_text(encoding="utf-8"))]
        self.assertEqual([], missing, "a module that takes test_update's Case needs tearDownModule, or Python 3.9 never checks its master")


if __name__ == "__main__":
    unittest.main()
