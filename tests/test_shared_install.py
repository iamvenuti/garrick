"""T1 (0.97.0): the shared install a module copies for each test, and the check that no test writes it.

    cd tests && python3 -m unittest test_shared_install
"""

import os
import shutil
import unittest

import shared_install
from shared_install import MasterChanged, SharedInstall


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


class MadeAtTheFirstCopy(unittest.TestCase):
    """A module that imports another's test case, with no setUpModule of its own, gets the master at its first copy."""

    def test_the_first_copy_makes_the_master_and_the_module_closes_it(self):
        shared = SharedInstall(make)
        base = shared.copy()
        self.assertTrue((base / "ws" / "note.md").is_file())
        self.assertIsNotNone(shared.master)
        root = shared.root
        self.addCleanup(shutil.rmtree, root, True)
        unittest.case.doModuleCleanups()            # as unittest does when the module ends
        self.assertIsNone(shared.master)
        self.assertFalse(root.exists())


if __name__ == "__main__":
    unittest.main()
