"""No test and no example build reaches the parts outside the workspace (0.96.0, H1). Since 0.96.0 an install and an
update write the account's home: a kept copy of Garrick, Claude Code's settings, cmux's sidebar. A test or a builder that
starts install.py or update.py does so with GARRICK_NO_OUTSIDE=1, so it fails closed whatever HOME says; this module reads
every one that starts them, and runs each builder with its subprocess call recorded, never the installer itself."""

from __future__ import annotations

import ast
import importlib.util
import os
import pwd
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("GARRICK_INSTALL_APP", "off")   # no run from here builds the app (test_install_app.py)

sys.dont_write_bytecode = True

REPO = Path(__file__).resolve().parent.parent
ACCOUNT_HOME = Path(pwd.getpwuid(os.getuid()).pw_dir).resolve()
BUILDERS = (REPO / "examples" / "demo" / "build.py", REPO / "examples" / "example-work" / "build.py")
# Names that hold the path of install.py, update.py or a builder, in the files read below.
NAMES = {"INSTALL", "UPDATE", "INSTALLER", "BUILD"}
ENDS = ("install.py", "update.py", "build.py")
# The one module that runs the outside parts on purpose: its setUp sets a HOME of its own and asserts it is not the
# account's, before anything runs.
ON_PURPOSE = {"tests/test_outside_parts.py"}


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def mentions(node):
    for n in ast.walk(node):
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and n.value.rstrip().endswith(ENDS):
            return True
        if isinstance(n, ast.Name) and n.id in NAMES:
            return True
        if isinstance(n, ast.Attribute) and n.attr == "installer":
            return True
    return False


def starts(tree):
    """The line of the first call that starts install.py, update.py or a builder: a command list whose program, or
    whose first argument after the interpreter, names one; or install.main / update.main called in this process."""
    for n in ast.walk(tree):
        if not isinstance(n, ast.Call):
            continue
        f = n.func
        if isinstance(f, ast.Attribute) and f.attr == "main" and isinstance(f.value, ast.Name) and \
                f.value.id in ("install", "update", "up", "installer"):
            return n.lineno
        for a in n.args:
            if isinstance(a, (ast.List, ast.Tuple)) and a.elts and (
                    mentions(a.elts[0]) or len(a.elts) > 1 and "executable" in ast.dump(a.elts[0]) and mentions(a.elts[1])):
                return n.lineno
    return None


def switched_off_at_import(tree):
    """Whether the module sets os.environ["GARRICK_NO_OUTSIDE"] = "1" at its top level, before any test runs."""
    for n in tree.body:
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Subscript):
            t = n.targets[0]
            if ast.unparse(t.value) == "os.environ" and ast.unparse(t.slice).strip("'\"") == "GARRICK_NO_OUTSIDE" and \
                    isinstance(n.value, ast.Constant) and n.value.value == "1":
                return True
    return False


class EveryRunnerSwitchesTheOutsideOff(unittest.TestCase):

    def test_the_scan_finds_the_known_runners(self):
        """The reader below is no use if it finds nothing: it finds the builders and the modules known to install."""
        found = {str(p.relative_to(REPO)) for p in REPO.glob("tests/*.py") if starts(ast.parse(p.read_text(encoding="utf-8")))}
        for known in ("tests/test_example.py", "tests/test_demo.py", "tests/test_install.py", "tests/test_update.py"):
            self.assertIn(known, found)

    def test_each_test_module_that_starts_an_install_switches_the_outside_off(self):
        missing = []
        # tools/app_check.py and tools/app_seed_overview.py install into a Fake of their own, whose HOME is its own folder.
        for path in sorted(REPO.glob("tests/*.py")):
            rel = str(path.relative_to(REPO))
            if rel in ON_PURPOSE or path.name == "test_outside_home.py":
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"))
            line = starts(tree)
            if line and not switched_off_at_import(tree):
                missing.append("%s:%d" % (rel, line))
        self.assertEqual([], missing, "these start install.py, update.py or a builder without "
                                      'os.environ["GARRICK_NO_OUTSIDE"] = "1" at the top of the module')

    def test_the_module_that_runs_them_on_purpose_has_a_home_of_its_own(self):
        text = (REPO / "tests" / "test_outside_parts.py").read_text(encoding="utf-8")
        self.assertIn("self.assertNotEqual(ACCOUNT_HOME, Path.home().resolve())", text)
        self.assertIn('os.environ.pop("GARRICK_NO_OUTSIDE", None)', text)


class EachBuilderSwitchesTheOutsideOff(unittest.TestCase):
    """Each builder is run with its subprocess call recorded: the install it starts carries GARRICK_NO_OUTSIDE=1
    whatever the caller's environment holds. Nothing is installed: the recorded call answers a failure."""

    def test_the_install_each_builder_starts_carries_the_switch(self):
        for path in BUILDERS:
            with self.subTest(builder=str(path.relative_to(REPO))), tempfile.TemporaryDirectory() as tmp:
                module = load("garrick_builder_%s" % path.parent.name.replace("-", "_"), path)
                calls = []

                def record(args, *a, **kw):
                    calls.append((list(map(str, args)), dict(kw.get("env") or os.environ)))
                    return subprocess.CompletedProcess(args, 1, "", "recorded, not run")

                with mock.patch.object(module.subprocess, "run", side_effect=record), \
                        mock.patch.dict(os.environ, {"GARRICK_NO_OUTSIDE": "0"}):
                    with self.assertRaises(module.BuildError):
                        module.build(Path(tmp) / "ws")
                installs = [env for args, env in calls if any(a.endswith(("install.py", "update.py")) for a in args)]
                self.assertTrue(installs, "the builder started no install")
                for env in installs:
                    self.assertEqual("1", env.get("GARRICK_NO_OUTSIDE"))


class TheInstallInATestHomeWritesOnlyThere(unittest.TestCase):
    """The paths the outside parts would write, read from install.py with HOME set to a folder of the test's own: each
    is under that folder, and with the switch on, the install's outside step turns nothing on and writes nothing."""

    def test_every_outside_path_follows_home_and_the_switch_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp).resolve() / "home"
            home.mkdir()
            with mock.patch.dict(os.environ, {"HOME": str(home), "GARRICK_NO_OUTSIDE": "1"}):
                self.assertNotEqual(ACCOUNT_HOME, Path.home().resolve())
                install = load("garrick_install_for_outside_home", REPO / "install.py")
                places = [install.kept_release(), Path.home().joinpath(*install.CLAUDE_SETTINGS_FILE),
                          Path.home().joinpath(*install.SIDEBAR_LINK), Path.home().joinpath(*install.CMUX_JSON)]
                for place in places:
                    self.assertTrue(str(place.resolve()).startswith(str(home) + "/"), place)
                    self.assertFalse(str(place.resolve()).startswith(str(ACCOUNT_HOME) + "/"), place)
                ws = Path(tmp) / "ws"
                (ws / "System").mkdir(parents=True)
                with mock.patch.object(install, "band_on", side_effect=AssertionError("band_on ran")), \
                        mock.patch.object(install, "sidebar_on", side_effect=AssertionError("sidebar_on ran")), \
                        mock.patch.object(install, "claude_installed", return_value=True), \
                        mock.patch.object(install, "cmux_cli", return_value="/usr/bin/true"):
                    self.assertEqual([], install.outside_parts(ws))
                self.assertEqual([], list(home.iterdir()))


if __name__ == "__main__":
    unittest.main()
