"""The parts outside the workspace that every install now turns on (#860, #862): the Garrick band, through a kept copy
of Garrick and CLAUDE_CODE_PLUGIN_DIRS in Claude Code's settings, and the cmux sidebar, through a link, its settings in
cmux.json and cmux's selection. Each has an off: its key false in System/garrick-settings.json.

Every case runs in a home folder of its own, with a fake `claude`, `cmux` and `defaults` that only write down how they
were called. A case refuses to run when HOME is this account's own home folder, so none can reach this Mac's settings.

    python3 -m unittest test_outside_parts
"""

from __future__ import annotations

import importlib.util
import json
import os
import pwd
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

REPO = Path(__file__).resolve().parent.parent
EXAMPLE = REPO / "examples" / "acme.json"
PLUGIN = REPO / "extras" / "mods" / "garrick-band" / ".claude-plugin" / "plugin.json"
ACCOUNT_HOME = Path(pwd.getpwuid(os.getuid()).pw_dir).resolve()


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


sys.path.insert(0, str(REPO))
import install  # noqa: E402
import update  # noqa: E402


def recorder(folder, name, log, out="", code=0):
    """A program called `name` in `folder` that writes its arguments to `log` and prints `out`."""
    path = Path(folder) / name
    path.write_text("#!/bin/sh\necho \"%s $*\" >> \"%s\"\nprintf '%%s' '%s'\nexit %d\n" % (name, log, out, code))
    path.chmod(0o755)
    return path


class Home(unittest.TestCase):
    """A home of its own, a fake `claude` named by GARRICK_CLAUDE, fake programs first on PATH, and an installed workspace."""

    claude = True
    workspace = True

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        self.home = self.tmp / "home"
        self.home.mkdir()
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        self.log = self.tmp / "calls.log"
        self.log.write_text("")
        gitconfig = self.tmp / "gitconfig"
        gitconfig.write_text("[user]\n\tname = Test Runner\n\temail = test@example.invalid\n[commit]\n\tgpgsign = false\n")
        env = {"HOME": str(self.home), "PATH": str(self.bin) + os.pathsep + "/usr/bin:/bin",
               "GIT_CONFIG_GLOBAL": str(gitconfig), "GIT_CONFIG_NOSYSTEM": "1", "GARRICK_INSTALL_NO_PAGE": "1",
               "GARRICK_CALLER_BUILDS_PAGE": "1", "GARRICK_CMUX": str(self.tmp / "no-cmux"),
               "GARRICK_CLAUDE": str(recorder(self.bin, "claude", self.log) if self.claude else self.tmp / "no-claude")}
        patch = mock.patch.dict(os.environ, env)
        patch.start()
        self.addCleanup(patch.stop)
        os.environ.pop("GARRICK_NO_OUTSIDE", None)
        # Never this account's own home: every write below lands in the folder made above.
        self.assertNotEqual(ACCOUNT_HOME, Path.home().resolve())
        self.assertFalse(str(Path.home().resolve()).startswith(str(ACCOUNT_HOME) + "/"))
        self.settings = self.home / ".claude" / "settings.json"
        self.kept = self.home / "Library" / "Application Support" / "Garrick" / "garrick"
        self.band = self.kept / "extras" / "mods" / "garrick-band"
        if self.workspace:
            self.root = install.install(json.loads(EXAMPLE.read_text()), self.tmp / "ws", quiet=True)

    def marker(self, **parts):
        path = self.root / "System" / "garrick-settings.json"
        data = json.loads(path.read_text())
        data.update({k.replace("_", "-"): v for k, v in parts.items()})
        path.write_text(json.dumps(data, indent=1) + "\n")

    def dirs(self):
        return json.loads(self.settings.read_text())["env"]["CLAUDE_CODE_PLUGIN_DIRS"]

    def backups(self):
        return sorted(self.settings.parent.glob("settings.json.garrick-backup-*"))

    def steps(self, word):
        return [(w, fn) for w, fn in update.next_steps(self.root, update.plan(self.root)) if word in w]


class TestInstallTurnsTheBandOn(Home):
    def test_fresh_the_kept_copy_and_the_line(self):
        said = install.outside_parts(self.root)
        self.assertTrue(install.is_garrick(self.kept))
        self.assertFalse((self.kept / ".git").exists())
        self.assertEqual(PLUGIN.read_bytes(), (self.band / ".claude-plugin" / "plugin.json").read_bytes())
        self.assertEqual(str(self.band), self.dirs())
        self.assertEqual([], self.backups())                       # nothing was there to back up
        text = " ".join(said)
        self.assertIn(str(self.kept), text)
        self.assertIn('"band": false', text)                      # how to turn it off

    def test_other_plugin_dirs_are_kept_and_the_file_is_backed_up(self):
        self.settings.parent.mkdir(parents=True)
        before = json.dumps({"model": "x", "env": {"CLAUDE_CODE_PLUGIN_DIRS": "/opt/one:/opt/two", "OTHER": "1"}}, indent=4)
        self.settings.write_text(before)
        install.outside_parts(self.root)
        data = json.loads(self.settings.read_text())
        self.assertEqual("/opt/one:/opt/two:%s" % self.band, data["env"]["CLAUDE_CODE_PLUGIN_DIRS"])
        self.assertEqual(("x", "1"), (data["model"], data["env"]["OTHER"]))
        [saved] = self.backups()
        self.assertEqual(before, saved.read_text())

    def test_a_comma_list_gets_a_comma(self):
        self.settings.parent.mkdir(parents=True)
        self.settings.write_text(json.dumps({"env": {"CLAUDE_CODE_PLUGIN_DIRS": "/opt/one,/opt/two"}}))
        install.outside_parts(self.root)
        self.assertEqual("/opt/one,/opt/two,%s" % self.band, self.dirs())

    def test_a_band_of_the_users_own_is_left(self):
        self.settings.parent.mkdir(parents=True)
        before = json.dumps({"env": {"CLAUDE_CODE_PLUGIN_DIRS": "/opt/garrick/extras/mods/garrick-band/"}})
        self.settings.write_text(before)
        install.outside_parts(self.root)
        self.assertEqual(before, self.settings.read_text())
        self.assertEqual([], self.backups())

    def test_a_jsonc_file_is_left_alone_and_said(self):
        self.settings.parent.mkdir(parents=True)
        before = '{\n  // my own note\n  "env": {"CLAUDE_CODE_PLUGIN_DIRS": "/opt/one"}\n}\n'
        self.settings.write_text(before)
        said = " ".join(install.outside_parts(self.root))
        self.assertEqual(before, self.settings.read_text())
        self.assertEqual([], self.backups())
        self.assertIn("does not read as JSON", said)
        self.assertIn("by hand", said)

    def test_an_env_that_is_not_an_object_is_left(self):
        self.settings.parent.mkdir(parents=True)
        before = json.dumps({"env": ["CLAUDE_CODE_PLUGIN_DIRS"]})
        self.settings.write_text(before)
        install.outside_parts(self.root)
        self.assertEqual(before, self.settings.read_text())

    def test_turned_off_stays_off(self):
        self.marker(band=False)
        self.assertEqual([], install.outside_parts(self.root))
        self.assertFalse(self.settings.exists())
        self.assertFalse(self.kept.exists())

    def test_a_settings_file_that_does_not_read_is_no_marker_at_install(self):
        (self.root / "System" / "garrick-settings.json").write_text("{not json")
        install.outside_parts(self.root)
        self.assertEqual(str(self.band), self.dirs())

    def test_garrick_no_outside_writes_nothing(self):
        with mock.patch.dict(os.environ, {install.NO_OUTSIDE: "1"}):
            self.assertEqual([], install.outside_parts(self.root))
        self.assertFalse(self.settings.exists())

    def test_something_else_where_the_copy_goes_is_left(self):
        self.kept.mkdir(parents=True)
        (self.kept / "mine.txt").write_text("x")
        said = " ".join(install.outside_parts(self.root))
        self.assertEqual(["mine.txt"], [p.name for p in self.kept.iterdir()])
        self.assertFalse(self.settings.exists())
        self.assertIn("is not a Garrick", said)


class TestNoClaude(Home):
    claude = False

    def test_without_claude_code_nothing_is_written(self):
        self.assertEqual([], install.outside_parts(self.root))
        self.assertFalse((self.home / ".claude").exists())
        self.assertFalse(self.kept.exists())

    def test_in_a_fake_home_a_claude_on_the_path_does_not_count(self):
        self.assertTrue(install.fake_home())
        recorder(self.bin, "claude", self.log)
        (self.home / ".claude").mkdir()
        os.environ.pop("GARRICK_CLAUDE")
        self.assertFalse(install.claude_installed())
        self.assertEqual([], install.outside_parts(self.root))
        self.assertFalse(self.settings.exists())


class TestTheInstallerSaysIt(Home):
    workspace = False

    def test_install_py_turns_the_band_on_and_says_how_to_turn_it_off(self):
        done = subprocess.run([sys.executable, str(REPO / "install.py"), "--config", str(EXAMPLE), "--target", str(self.tmp / "ws")],
                              capture_output=True, text=True, env=dict(os.environ), timeout=300)
        self.assertEqual(0, done.returncode, done.stderr)
        self.assertEqual(str(self.band), self.dirs())
        self.assertIn('"band": false', done.stdout)


class TestUpdateKeepsTheBandOn(Home):
    def test_no_marker_the_report_says_it_and_writes_nothing(self):
        [(what, fn)] = self.steps("Garrick band on")
        self.assertIn("once", what)
        self.assertIn('"band": false', what)
        with mock.patch("sys.stdout"):
            self.assertEqual(0, update.main([str(self.root)]))          # the report alone: nothing runs
        self.assertFalse(self.settings.exists())
        self.assertFalse(self.kept.exists())
        self.assertNotIn("band", json.loads((self.root / "System" / "garrick-settings.json").read_text()))

    def test_no_marker_apply_turns_it_on_once_and_records_it(self):
        [(_, fn)] = self.steps("Garrick band on")
        fn()
        self.assertEqual(str(self.band), self.dirs())
        self.assertIs(True, json.loads((self.root / "System" / "garrick-settings.json").read_text())["band"])
        self.assertEqual([], self.steps("Garrick band on"))               # done once: nothing more to say

    def test_the_line_taken_out_with_the_marker_true_is_put_back(self):
        self.marker(band=True)
        install.outside_parts(self.root)
        self.settings.write_text(json.dumps({"env": {}}))
        [(what, fn)] = self.steps("Garrick band on")
        self.assertTrue(what.startswith("Keep the Garrick band on"))
        fn()
        self.assertEqual(str(self.band), self.dirs())

    def test_the_marker_false_is_left_off(self):
        self.marker(band=False)
        self.settings.parent.mkdir(parents=True)
        self.settings.write_text("{}")
        self.assertEqual([], self.steps("band"))
        self.assertEqual("{}", self.settings.read_text())

    def test_a_settings_file_that_does_not_read_turns_nothing_on(self):
        (self.root / "System" / "garrick-settings.json").write_text("{not json")
        [(what, fn)] = self.steps("does not read")
        self.assertIsNone(fn)
        self.assertEqual([], self.steps("Garrick band on"))

    def test_a_kept_copy_of_another_garrick_is_moved_aside_and_replaced(self):
        install.outside_parts(self.root)
        (self.band / ".claude-plugin" / "plugin.json").write_text("an older band\n")
        [(what, fn)] = self.steps("Refresh the Garrick kept at")
        said = fn()
        self.assertEqual(PLUGIN.read_bytes(), (self.band / ".claude-plugin" / "plugin.json").read_bytes())
        asides = [p for p in self.kept.parent.iterdir() if p.name.startswith("garrick-")]
        self.assertEqual(1, len(asides))
        self.assertEqual("an older band\n", (asides[0] / "extras" / "mods" / "garrick-band" / ".claude-plugin" / "plugin.json").read_text())
        self.assertIn(str(asides[0]), said)
        self.assertEqual([], self.steps("Refresh the Garrick kept at"))

    def test_the_kept_copy_is_not_also_downloaded(self):
        install.outside_parts(self.root)
        (self.band / ".claude-plugin" / "plugin.json").write_text("an older band\n")
        self.assertEqual([], self.steps("download Garrick"))


if __name__ == "__main__":
    unittest.main()
