"""The installer's app (#1044). The guard first: nothing in this repository runs the installer
without saying that no app is to be built, or where a test's app goes, so no run of a test, a gate
or a tool can reach ~/Applications. Then what the last step of an install does, with a stand-in for
make-app.sh: no Swift is compiled here.
"""

from __future__ import annotations

import importlib.util
import os
import plistlib
import re
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

REPO = Path(__file__).resolve().parent.parent
os.environ.setdefault("GARRICK_INSTALL_APP", "off")


def installer():
    spec = importlib.util.spec_from_file_location("garrick_install_app", REPO / "install.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# A line that hands install.py to something to run, or calls its main.
CALLS = re.compile(r"""install\.py["']|\bINSTALLER\b|\binstall(?:er)?\.main\(""")
SAYS = re.compile(r"GARRICK_INSTALL_NO_PAGE|GARRICK_INSTALL_APP\b|\bNO_PAGE\b|\bAPP_TO\b")
# Names the file only as a changed file, never runs it.
MAPS_ONLY = {"tests/shard.py"}


def callers(root=REPO):
    for folder in ("tests", "tools", "examples", ".github"):
        for path in sorted((root / folder).rglob("*")):
            if path.suffix in (".py", ".sh", ".yml", ".yaml") and path.is_file() and "__pycache__" not in path.parts:
                if CALLS.search(path.read_text(encoding="utf-8", errors="replace")):
                    yield path.relative_to(root).as_posix(), path


class TestNothingRunsTheInstallerUnguarded(unittest.TestCase):
    def test_every_caller_says_where_the_app_goes_or_that_none_is_built(self):
        found = list(callers())
        self.assertGreater(len(found), 10, "the guard finds no callers, so it guards nothing")
        bare = [name for name, path in found
                if name not in MAPS_ONLY and not SAYS.search(path.read_text(encoding="utf-8"))]
        self.assertEqual([], bare, 'set GARRICK_INSTALL_APP ("off" or a folder) or GARRICK_INSTALL_NO_PAGE=1 in: ' + ", ".join(bare))

    def test_the_guard_sees_a_bare_caller(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "tools").mkdir()
            (Path(tmp) / "tools" / "x.py").write_text('subprocess.run([sys.executable, ROOT / "install.py"])\n')
            self.assertEqual(["tools/x.py"], [n for n, p in callers(Path(tmp)) if not SAYS.search(p.read_text())])


class Tty:
    def __init__(self, yes):
        self.yes = yes

    def isatty(self):
        return self.yes

    def write(self, text):
        return len(text)

    def flush(self):
        pass


class TestTheLastStep(unittest.TestCase):
    """make_app() with a stand-in make-app.sh that writes a bundle, fails or hangs."""

    GOOD = textwrap.dedent("""\
        echo "$@" >> "$0.args"
        while [ $# -gt 0 ]; do [ "$1" = --workspace ] && ws="$2"; [ "$1" = --dest ] && d="$2"; shift; done
        mkdir -p "$d/Garrick.app/Contents"
        printf '<?xml version="1.0"?><plist version="1.0"><dict><key>GarrickWorkspace</key><string>%s</string></dict></plist>' "$ws" > "$d/Garrick.app/Contents/Info.plist"
        """)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.ws, self.dest = self.base / "ws", self.base / "apps"
        (self.ws / "System" / "status" / "app").mkdir(parents=True)
        self.dest.mkdir()
        self.said = []
        self.install = installer()
        env = mock.patch.dict(os.environ, {"GARRICK_INSTALL_APP": str(self.dest), "GARRICK_INSTALL_NO_PAGE": "",
                                           "GARRICK_INSTALL_APP_SECONDS": ""})
        env.start()
        self.addCleanup(env.stop)
        mac = mock.patch.object(sys, "platform", "darwin")        # the stand-in builds nothing, so this runs anywhere
        mac.start()
        self.addCleanup(mac.stop)

    def build(self, script, terminal=True):
        (self.ws / "System" / "status" / "app" / "make-app.sh").write_text(script)
        with mock.patch.object(sys, "stdin", Tty(terminal)), mock.patch.object(sys, "stdout", Tty(terminal)):
            self.install.make_app(self.ws, say=self.said.append)
        return " ".join(self.said)

    def args(self):
        path = self.ws / "System" / "status" / "app" / "make-app.sh.args"
        return path.read_text() if path.exists() else ""

    def test_a_person_at_a_terminal_gets_a_scratch_build_in_the_tests_folder_and_it_is_opened(self):
        self.assertIn("open on Start here", self.build(self.GOOD))
        self.assertIn("--scratch", self.args())
        self.assertEqual(str(self.dest / "Garrick.app"), (self.dest / "opened").read_text().strip())

    def test_no_terminal_no_build(self):
        self.assertIn("only from a terminal", self.build(self.GOOD, terminal=False))
        self.assertEqual("", self.args())

    def test_off_and_no_page_build_nothing(self):
        for name, value in (("GARRICK_INSTALL_APP", "off"), ("GARRICK_INSTALL_NO_PAGE", "1")):
            with mock.patch.dict(os.environ, {name: value}):
                self.assertEqual("", self.build(self.GOOD))
        self.assertEqual("", self.args())

    def test_a_home_that_is_not_the_accounts_gets_no_real_build(self):
        with mock.patch.dict(os.environ, {"GARRICK_INSTALL_APP": "", "HOME": str(self.base)}):
            self.assertIsNone(self.install.app_place())
            self.assertIn("offers it", self.build(self.GOOD))
        self.assertEqual("", self.args())

    def test_another_workspaces_app_is_left_as_it_is(self):
        other = self.dest / "Garrick.app" / "Contents"
        other.mkdir(parents=True)
        with open(other / "Info.plist", "wb") as f:
            plistlib.dump({"GarrickWorkspace": str(self.base / "theirs")}, f)
        before = (other / "Info.plist").read_bytes()
        self.assertIn("another workspace", self.build(self.GOOD))
        self.assertEqual("", self.args())
        self.assertEqual(before, (other / "Info.plist").read_bytes())
        self.assertFalse((self.dest / "opened").exists())

    def test_a_build_that_fails_is_one_sentence(self):
        said = self.build('echo "make-app: no Swift compiler. Install the command line tools." >&2\nexit 1\n')
        self.assertIn("was not made (no Swift compiler", said)
        self.assertIn("set up Garrick", said)
        self.assertFalse((self.dest / "opened").exists())

    def test_a_build_that_hangs_is_stopped(self):
        with mock.patch.dict(os.environ, {"GARRICK_INSTALL_APP_SECONDS": "1"}):
            self.assertIn("took too long", self.build("sleep 60\n"))


if __name__ == "__main__":
    unittest.main()
