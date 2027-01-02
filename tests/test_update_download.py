"""update.py and its own parts, update_jobs.py and update_walls.py (0.119.0): files of the download, never of a workspace.

    cd tests && python3 -m unittest test_update_download
"""

import importlib.util
import os
os.environ["GARRICK_NO_OUTSIDE"] = "1"   # no install or update started here reaches this Mac's home
os.environ["GARRICK_INSTALL_APP"] = "off"   # and none builds the app
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

import test_update
from test_update import REPO, Case, case_env, tearDownModule, update  # noqa: F401  (tearDownModule: shared_install.py says why)

NAMES = ("update_jobs.py", "update_walls.py")


def setUpModule():
    test_update.setUpModule()


def another(name):
    """One more copy of update.py in this process."""
    spec = importlib.util.spec_from_file_location(name, str(REPO / "update.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestThePartsAndTheirCore(unittest.TestCase):
    def test_every_part_is_named_and_loads(self):
        self.assertEqual(set(NAMES), set(update.UPDATE_PARTS))
        update.whole_download()
        for name, last in update.UPDATE_PARTS.items():
            functions = [line for line in (REPO / name).read_text(encoding="utf-8").splitlines() if line.startswith("def ")]
            self.assertTrue(functions[-1].startswith("def %s(" % last), "%s no longer ends with %s()" % (name, last))

    def test_a_part_reads_and_writes_the_names_of_its_main_file(self):
        one = another("update_one")
        core = one.walls_part().core
        self.assertIs(one.git, core.git)
        with mock.patch.object(one, "git", "replaced"):
            self.assertEqual("replaced", core.git)
        core.NO_PROMPT = True
        self.assertIs(True, one.NO_PROMPT)
        with self.assertRaises(AttributeError):
            core.no_such_name

    def test_two_copies_in_one_process_stay_apart(self):
        one, two = another("update_one"), another("update_two")
        for load in ("jobs_part", "walls_part"):
            mine, theirs = getattr(one, load)(), getattr(two, load)()
            self.assertIsNot(mine, theirs)
            self.assertIs(mine, getattr(one, load)())
            self.assertNotIn(mine, list(sys.modules.values()))
            with mock.patch.object(one, "UpdateError", ValueError):
                self.assertIs(ValueError, mine.core.UpdateError)
                self.assertIs(two.UpdateError, theirs.core.UpdateError)
        with mock.patch.object(one.jobs_part(), "shipped_jobs", lambda: {}):
            self.assertEqual({}, one.shipped_jobs())
            self.assertTrue(two.shipped_jobs())

    def test_a_refusal_raised_in_a_part_is_the_main_files_own(self):
        one = another("update_one")
        with self.assertRaises(one.UpdateError):
            one.run_wall_check(REPO / "no-such-check.py", REPO)


class TestTheDownload(Case):
    def garrick(self):
        """This Garrick, as a download in a folder with a space in its name."""
        top = self.base / "My Downloads" / "garrick"
        shutil.copytree(REPO, top, ignore=shutil.ignore_patterns(".git", "tests", "presentation", "examples", "__pycache__"))
        return top

    def run_from(self, top, *args):
        return subprocess.run([sys.executable, str(top / "install.py"), "--update", str(self.root), *args], capture_output=True, text=True,
                              env=dict(os.environ, **case_env(self.base)), cwd=str(self.base))

    def test_no_workspace_gets_them(self):
        shipped = dict(update.shipped(["Work"]), **update.extras_shipped([name for name, _, _ in update.EXTRAS]))
        self.assertEqual([], [path for path in shipped if Path(path).name in NAMES + ("update.py",)])
        self.assertEqual([], [p for p in self.root.rglob("update_*.py") if p.name in NAMES])

    def test_the_kept_copy_has_them(self):
        there = self.base / "kept"
        update.install.copy_garrick(self.garrick(), there)
        for name in NAMES:
            self.assertEqual((REPO / name).read_bytes(), (there / name).read_bytes())

    def test_a_folder_with_a_space_in_its_name(self):
        r = self.run_from(self.garrick())
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertIn("Up to date", r.stdout)

    def test_a_start_through_a_link_to_the_file(self):
        link = self.base / "up.py"
        link.symlink_to(self.garrick() / "update.py")
        r = subprocess.run([sys.executable, str(link), str(self.root)], capture_output=True, text=True,
                           env=dict(os.environ, **case_env(self.base)), cwd=str(self.base))
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertIn("Up to date", r.stdout)

    def test_a_damaged_download_says_so_before_it_writes_anything(self):
        top = self.garrick()
        self.as_if_older("System/tools/scaffold.py", "# older\n")
        before = (self.head(self.root), (self.root / "System/tools/scaffold.py").read_bytes())
        for name in NAMES:
            whole = (top / name).read_bytes()
            for how, data in (("gone", None), ("empty", b""), ("cut short", whole[:len(whole) // 2]), ("not text", b"\0\xff\xfe")):
                with self.subTest(name=name, how=how):
                    (top / name).unlink()
                    if data is not None:
                        (top / name).write_bytes(data)
                    for args in ((), ("--apply",), ("--apply", "--json"), ("--band", "--apply"), ("--hooks", "--apply")):
                        r = self.run_from(top, *args)
                        self.assertEqual(1, r.returncode, r.stdout)
                        self.assertEqual("", r.stdout)
                        self.assertEqual("This Garrick is not whole: %s, which the update needs, is missing or cannot be read. Nothing was changed. "
                                         "Download Garrick again, and update from the new folder.\n" % name, r.stderr)
                    self.assertEqual(before, (self.head(self.root), (self.root / "System/tools/scaffold.py").read_bytes()))
                    self.assertFalse((self.root / update.LAST_REPORT).exists())
                    (top / name).write_bytes(whole)
        self.assertEqual(0, self.run_from(top, "--apply").returncode)


if __name__ == "__main__":
    unittest.main()
