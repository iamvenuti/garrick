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
SIDEBAR = REPO / "extras" / "cmux" / "garrick-sidebar.js"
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

    def test_the_settings_file_keeps_its_mode_and_its_characters(self):
        """M1: a settings file kept private stays private, and a value with characters outside ASCII is written as it was."""
        self.settings.parent.mkdir(parents=True)
        self.settings.write_text(json.dumps({"env": {"ANTHROPIC_API_KEY": "sk-test", "NOTE": "Café Ł"}}, ensure_ascii=False),
                                 encoding="utf-8")
        self.settings.chmod(0o600)
        install.outside_parts(self.root)
        self.assertEqual(str(self.band), self.dirs())
        self.assertEqual(0o600, self.settings.stat().st_mode & 0o777)
        self.assertIn("Café Ł", self.settings.read_text(encoding="utf-8"))

    def test_a_lone_surrogate_in_the_settings_file_leaves_a_sentence_not_a_traceback(self):
        """N3: "\\ud83d" alone reads as JSON but cannot be written back unescaped. The install and the update each say the band
        is not on and why, and the file is left as it was, with nothing half written beside it."""
        self.settings.parent.mkdir(parents=True)
        before = '{"env": {"NOTE": "\\ud83d"}}'
        self.settings.write_text(before, encoding="utf-8")
        said = " ".join(install.outside_parts(self.root))
        self.assertIn("The Garrick band is not on", said)
        self.assertIn("left as it is", said)
        self.assertEqual(before, self.settings.read_text(encoding="utf-8"))
        self.assertEqual([], list(self.settings.parent.glob(".*garrick-tmp")))
        said = update.band_step(self.root, True)
        self.assertIn("The Garrick band is not on", said)
        self.assertEqual(before, self.settings.read_text(encoding="utf-8"))

    def test_a_lone_surrogate_in_the_workspaces_settings_records_no_marker_and_raises_nothing(self):
        """N3: the marker's writer answers False, as for a file that does not read."""
        path = self.root / "System" / "garrick-settings.json"
        path.write_text('{"note": "\\ud83d"}\n', encoding="utf-8")
        self.assertFalse(install.set_markers(self.root, ["band"]))
        self.assertEqual('{"note": "\\ud83d"}\n', path.read_text(encoding="utf-8"))
        self.assertIn("was not recorded", update.marker_said(self.root, "band"))

    def test_a_new_settings_file_is_the_accounts_alone(self):
        install.outside_parts(self.root)
        self.assertEqual(0o600, self.settings.stat().st_mode & 0o777)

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

    def test_a_linked_settings_file_is_left(self):
        self.settings.parent.mkdir(parents=True)
        mine = self.tmp / "dotfiles-settings.json"
        mine.write_text("{}")
        self.settings.symlink_to(mine)
        said = " ".join(install.outside_parts(self.root))
        self.assertTrue(self.settings.is_symlink())
        self.assertEqual("{}", mine.read_text())
        self.assertIn("is a link", said)

    def test_a_clone_gives_only_the_files_git_tracks(self):
        src = self.tmp / "clone"
        shutil.copytree(str(REPO / "extras" / "mods"), str(src / "extras" / "mods"))
        for name in ("install.py", "update.py"):
            (src / name).write_text("# x\n")
        subprocess.run(["git", "init", "-q", str(src)], check=True)
        subprocess.run(["git", "-C", str(src), "add", "-A"], check=True)
        (src / ".venv").mkdir()
        (src / ".venv" / "big").write_text("not Garrick's")
        install.outside_parts(self.root, source=src)
        self.assertTrue(install.is_garrick(self.kept))
        self.assertFalse((self.kept / ".venv").exists())
        self.assertFalse((self.kept / ".git").exists())

    def test_a_clone_git_will_not_list_is_not_copied(self):
        """L3: a clone whose `git ls-files` answers an error (here a .git that names no repository) is not copied whole: nothing is kept, the band is
        not on, and it is said."""
        src = self.tmp / "clone"
        shutil.copytree(str(REPO / "extras" / "mods"), str(src / "extras" / "mods"))
        for name in ("install.py", "update.py"):
            (src / name).write_text("# x\n")
        (src / ".git").write_text("gitdir: %s\n" % (self.tmp / "no-such-repository"))
        (src / ".env").write_text("SECRET=not Garrick's\n")
        said = " ".join(install.outside_parts(self.root, source=src))
        self.assertFalse(self.kept.exists())
        self.assertFalse(self.settings.exists())
        self.assertIn("The Garrick band is not on", said)
        self.assertEqual([], [p.name for p in self.kept.parent.iterdir()] if self.kept.parent.exists() else [])

    def test_a_git_that_times_out_leaves_no_traceback(self):
        """L3: subprocess.TimeoutExpired is no OSError; the install says the band is not on, and no half copy is left."""
        with mock.patch.object(install, "copy_garrick", side_effect=subprocess.TimeoutExpired(["git"], 60)):
            said = " ".join(install.outside_parts(self.root))
        self.assertIn("The Garrick band is not on", said)
        self.assertFalse(self.kept.exists())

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

    def test_the_first_turn_on_says_it_changed_the_settings_file(self):
        """L5: the marker is written after the update's commits, so the step says System/garrick-settings.json changed and is not committed."""
        [(_, fn)] = self.steps("Garrick band on")
        said = fn()
        self.assertIn("System/garrick-settings.json", said)
        self.assertIn("not committed", said)

    def test_a_linked_settings_file_is_not_replaced_by_a_plain_one(self):
        """L5: the marker is never written through a link: the link stays, and the step says the marker was not recorded."""
        path = self.root / "System" / "garrick-settings.json"
        real = self.tmp / "kept-settings.json"
        real.write_text(path.read_text())
        path.unlink()
        path.symlink_to(real)
        before = real.read_text()
        [(_, fn)] = self.steps("Garrick band on")
        said = fn()
        self.assertTrue(path.is_symlink())
        self.assertEqual(before, real.read_text())
        self.assertIn("not recorded", said)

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

    def test_a_refresh_that_times_out_puts_the_old_copy_back(self):
        """L3: a refresh whose git times out puts the old copy back and says so; the update does not end in a traceback."""
        install.outside_parts(self.root)
        (self.band / ".claude-plugin" / "plugin.json").write_text("an older band\n")
        [(what, fn)] = self.steps("Refresh the Garrick kept at")
        with mock.patch.object(install, "copy_garrick", side_effect=subprocess.TimeoutExpired(["git"], 60)):
            said = fn()
        self.assertIn("was not refreshed", said)
        self.assertEqual("an older band\n", (self.band / ".claude-plugin" / "plugin.json").read_text())
        self.assertEqual([], [p for p in self.kept.parent.iterdir() if p.name.startswith("garrick-")])

    def test_an_old_kept_copy_that_is_a_link_is_said(self):
        """L11: a kept copy that is a link is never refreshed (kept_stale), and the band's own "differs" step skipped it as the kept
        copy. An old one is now said, with what to do by hand, and nothing behind the link is changed."""
        install.outside_parts(self.root)
        elsewhere = self.tmp / "my-garrick"
        shutil.move(str(self.kept), str(elsewhere))
        os.symlink(str(elsewhere), str(self.kept))
        (elsewhere / "extras" / "mods" / "garrick-band" / ".claude-plugin" / "plugin.json").write_text("an older band\n")
        self.assertEqual([], self.steps("Refresh the Garrick kept at"))
        steps = [(w, fn) for w, fn in update.next_steps(self.root, update.plan(self.root)) if "band" in w.lower()]
        self.assertTrue([w for w, _ in steps if "differs" in w and str(self.kept) in w], steps)
        self.assertEqual("an older band\n", (elsewhere / "extras" / "mods" / "garrick-band" / ".claude-plugin" / "plugin.json").read_text())

    def test_the_kept_copy_is_not_also_downloaded(self):
        install.outside_parts(self.root)
        (self.band / ".claude-plugin" / "plugin.json").write_text("an older band\n")
        self.assertEqual([], self.steps("download Garrick"))


@unittest.skipUnless(shutil.which("git"), "needs git")
class CopiesSetAside(Home):
    """#907: a later refresh removed every copy an earlier one had moved aside, by its folder's name, the person's changes with it. Now a
    copy goes only when it is, file for file, the release it names. The releases here are made by git, in a repository of the test's own,
    and each copy is unpacked from `git archive`, as a download is."""

    def setUp(self):
        super().setUp()
        self.repo = self.tmp / "releases"
        self.repo.mkdir()
        self.git("init", "-q")
        self.commits = {}
        for version, word in (("0.97.0", "first"), ("0.98.0", "second")):
            for rel, text in (("install.py", "# install\n"), ("update.py", "# update %s\n" % word), ("docs/guide.md", "# The guide\n"),
                              ("CHANGELOG.md", "# Changelog\n\n## [%s] - 2026-12-01\n" % version), (".gitattributes", "VERSION export-subst\n"),
                              ("VERSION", "# Which Garrick\ncommit: $Format:%h$\ndate: $Format:%cs$\n"),
                              ("extras/mods/garrick-band/band.py", "BAND = '%s'\n" % word)):
                (self.repo / rel).parent.mkdir(parents=True, exist_ok=True)
                (self.repo / rel).write_text(text)
            self.git("add", "-A")
            self.git("commit", "-q", "-m", version)
            self.git("tag", "-a", "v" + version, "-m", version)
            self.commits[version] = self.git("rev-parse", "--short", "HEAD")
        hashes = self.tmp / "release-hashes.json"
        hashes.write_text(json.dumps(update.release_hashes(self.repo)))
        patch = mock.patch.object(update, "RELEASE_HASHES", hashes)
        patch.start()
        self.addCleanup(patch.stop)
        install.outside_parts(self.root)
        (self.band / ".claude-plugin" / "plugin.json").write_text("an older band\n")

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.repo), "-c", "tag.gpgsign=false", *args], check=True, capture_output=True, text=True).stdout.strip()

    def copy(self, version="0.98.0", name=None, ref=None):
        """A download of one release, where an earlier update put it aside."""
        import io
        import tarfile
        there = self.kept.parent / (name or "garrick-" + self.commits[version])
        data = subprocess.run(["git", "-C", str(self.repo), "archive", ref or "v" + version], check=True, capture_output=True).stdout
        with tarfile.open(fileobj=io.BytesIO(data)) as tar:
            tar.extractall(str(there))
        return there

    def refresh(self):
        [(what, fn)] = self.steps("Refresh the Garrick kept at")
        return fn()

    def kept_with(self, there, *words):
        said = self.refresh()
        self.assertTrue(there.is_dir(), "the copy set aside was removed, with what the person changed in it")
        self.assertIn("Kept the older copy at %s: " % there, said)
        for word in words:
            self.assertIn(word, said)
        self.assertNotIn("removed", said)
        return said


class TestACopySetAsideIsRemovedOnlyWhenItIsItsRelease(CopiesSetAside):
    def test_a_changed_copy_is_kept_and_named(self):
        there = self.copy()
        (there / "extras" / "mods" / "garrick-band" / "band.py").write_text("BAND = 'my own'\n")
        self.kept_with(there, "its files differ from Garrick 0.98.0, so it may hold changes of yours")
        self.assertEqual("BAND = 'my own'\n", (there / "extras" / "mods" / "garrick-band" / "band.py").read_text())

    def test_the_steps_of_the_report(self):
        """#907 as reported: a file changed in the kept copy, an update that moves it aside, a later update."""
        shutil.rmtree(str(self.kept))
        self.copy(name="garrick")
        (self.band / "band.py").write_text("BAND = 'my own'\n")
        self.refresh()
        there = self.kept.parent / ("garrick-" + self.commits["0.98.0"])
        self.assertEqual("BAND = 'my own'\n", (there / "extras" / "mods" / "garrick-band" / "band.py").read_text())
        (self.band / ".claude-plugin" / "plugin.json").write_text("the next older band\n")
        self.kept_with(there, "differ from Garrick 0.98.0")

    def test_copies_still_as_shipped_go_and_the_one_just_moved_aside_stays(self):
        older = [self.copy("0.97.0"), self.copy("0.98.0"), self.copy("0.98.0", name="garrick-%s-2" % self.commits["0.98.0"])]
        said = self.refresh()
        self.assertEqual([], [p for p in older if p.exists()])
        self.assertIn("3 older copies put aside by earlier updates were removed, still as Garrick shipped them.", said)
        [left] = [p for p in self.kept.parent.iterdir() if p.name.startswith("garrick-")]
        self.assertEqual("an older band\n", (left / "extras" / "mods" / "garrick-band" / ".claude-plugin" / "plugin.json").read_text())

    def test_a_copy_of_a_clone_at_its_release_goes_and_a_later_one_stays(self):
        raw = "# Which Garrick\ncommit: $Format:%h$\ndate: $Format:%cs$\n"
        same, later = self.copy(name="garrick-0.98.0"), self.copy(name="garrick-0.98.0-2")
        (same / "VERSION").write_text(raw)
        (later / "VERSION").write_text(raw)
        (later / "update.py").write_text("# after the release\n")
        self.kept_with_one_gone(same, later)

    def kept_with_one_gone(self, gone, stays):
        said = self.refresh()
        self.assertFalse(gone.exists())
        self.assertTrue(stays.is_dir())
        self.assertIn("1 older copy put aside by earlier updates was removed, still as Garrick shipped it.", said)
        self.assertIn("Kept the older copy at %s: " % stays, said)

    def test_what_cannot_be_compared_is_kept(self):
        (self.repo / "update.py").write_text("# between releases\n")
        self.git("commit", "-q", "-am", "between")
        between = self.git("rev-parse", "--short", "HEAD")
        for label, name, change, word in (
                ("a commit between releases", "garrick-" + between, None, "commit %s" % between),
                ("no release known", "garrick-0a1b2c3", lambda t: (t / "VERSION").write_text("commit: 0a1b2c3\ndate: 2026-12-01\n"), "0a1b2c3"),
                ("a time in its name", "garrick-20261201-101500", None, "gives a time"),
                ("no VERSION", "garrick-0.98.0", lambda t: (t / "VERSION").unlink(), "no VERSION"),
                ("a line added to VERSION", None, lambda t: (t / "VERSION").write_text((t / "VERSION").read_text() + "mine: 1\n"), "differ")):
            with self.subTest(label):
                there = self.copy(name=name, ref="HEAD" if "between" in label else None)
                if change:
                    change(there)
                self.kept_with(there, word)
                shutil.rmtree(str(there))
                (self.band / ".claude-plugin" / "plugin.json").write_text("an older band, %s\n" % label)
                for left in self.kept.parent.glob("garrick-*"):
                    shutil.rmtree(str(left))

    def test_nothing_extra_nothing_missing_no_link_and_no_unreadable_file(self):
        outside = self.tmp / "my-notes"
        outside.mkdir()
        (outside / "notes.md").write_text("mine\n")
        cases = (("an extra file", lambda t: (t / "docs" / "mine.md").write_text("mine\n")),
                 ("an extra folder", lambda t: (t / "mine").mkdir()),
                 ("a missing file", lambda t: (t / "docs" / "guide.md").unlink()),
                 ("a link to a folder outside", lambda t: os.symlink(str(outside), str(t / "docs" / "notes"))),
                 ("a link in a file's place", lambda t: ((t / "docs" / "guide.md").unlink(), os.symlink(str(outside / "notes.md"), str(t / "docs" / "guide.md")))),
                 ("a pipe", lambda t: os.mkfifo(str(t / "docs" / "pipe"))),
                 ("a file that cannot be read", lambda t: (t / "docs" / "guide.md").chmod(0)),
                 ("a text named as Finder's file", lambda t: (t / "docs" / ".DS_Store").write_text("my words\n")),
                 ("a text among the bytecode", lambda t: ((t / "__pycache__").mkdir(), (t / "__pycache__" / "notes.md").write_text("my words\n"))),
                 ("a text named as bytecode", lambda t: ((t / "__pycache__").mkdir(), (t / "__pycache__" / "update.cpython-39.pyc").write_text("my own words, long enough\n"))),
                 ("bytecode of no module here", lambda t: ((t / "__pycache__").mkdir(), (t / "__pycache__" / "mine.cpython-39.pyc").write_bytes(b"a\r\r\n" + b"\0" * 40))))
        for label, change in cases:
            with self.subTest(label):
                shutil.rmtree(str(self.kept.parent / ("garrick-" + self.commits["0.98.0"])), True)
                there = self.copy()
                change(there)
                self.kept_with(there)
                self.assertEqual("mine\n", (outside / "notes.md").read_text())
                (self.band / ".claude-plugin" / "plugin.json").write_text("an older band, %s\n" % label)
                for left in self.kept.parent.glob("garrick-*"):
                    shutil.rmtree(str(left))

    def test_what_the_system_wrote_is_not_the_persons_change(self):
        there = self.copy()
        (there / "docs" / ".DS_Store").write_bytes(b"\0\0\0\1Bud1" + b"\0" * 40)
        (there / "__pycache__").mkdir()
        (there / "__pycache__" / "update.cpython-39.pyc").write_bytes(b"a\r\r\n" + b"\0" * 40)
        self.assertIn("1 older copy", self.refresh())
        self.assertFalse(there.exists())

    def test_a_change_made_between_the_look_and_the_removal_is_kept(self):
        """The copy is looked at again before the first file goes, and each file right before it goes."""
        there = self.copy()
        real, mine = update.aside_unchanged, there / "docs" / "guide.md"

        def then_changed(*args):
            out = real(*args)
            mine.write_text("# My guide\n")
            return out
        with mock.patch.object(update, "aside_unchanged", then_changed):
            self.kept_with(there, "changed while")
        self.assertEqual("# My guide\n", mine.read_text())
        self.assertTrue((there / "install.py").is_file())

    def test_a_file_saved_while_the_copy_goes_stays(self):
        there = self.copy()
        real, seen = os.lstat, []

        def lstat(path, *a, **k):
            if str(path).endswith("docs/guide.md"):
                seen.append(path)
                if len(seen) == 3:                # the compare, the second look, then right before it goes
                    (there / "docs" / "guide.md").write_text("# My guide\n")
            return real(path, *a, **k)
        with mock.patch.object(update.os, "lstat", lstat):
            said = self.refresh()
        self.assertEqual("# My guide\n", (there / "docs" / "guide.md").read_text())
        self.assertIn("Kept the older copy at %s: docs/guide.md changed" % there, said)

    def test_a_folder_that_is_not_an_aside_is_not_looked_at(self):
        """A folder named otherwise, a link, and a folder that is no Garrick are the person's."""
        parent = self.kept.parent
        mine, target = self.copy(name="garrick-mine"), self.fake_garrick(self.tmp / "elsewhere")
        (parent / "garrick-1234abc").mkdir()
        (parent / "garrick-1234abc" / "notes.txt").write_text("mine\n")
        os.symlink(str(target), str(parent / "garrick-fedcba9"))
        said = self.refresh()
        self.assertTrue(install.is_garrick(mine) and install.is_garrick(target) and (parent / "garrick-fedcba9").is_symlink())
        self.assertTrue((parent / "garrick-1234abc" / "notes.txt").is_file())
        self.assertNotIn("older cop", said)

    def test_a_dry_run_removes_nothing(self):
        there = self.copy()
        import contextlib
        import io
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(0, update.main([str(self.root)]))
        self.assertIn("Refresh the Garrick kept at", out.getvalue())
        self.assertIn("remove any older copy an earlier update put there that is still as Garrick shipped it", out.getvalue())
        self.assertTrue((there / "install.py").is_file())

    def fake_garrick(self, folder):
        (folder / "extras" / "mods" / "garrick-band").mkdir(parents=True)
        for name in ("install.py", "update.py"):
            (folder / name).write_text("# an older Garrick\n")
        return folder


class TestTheKeptHooksAfterTheKeptCopy(CopiesSetAside):
    """#955: the assistant's settings run the guards from the kept copy, and the same update replaces that copy with the new release. The hooks
    there are then this Garrick's, so nothing is left to say of them. Until 0.105.0 the update asked for a copy that would change nothing."""

    HOOKS = ("zone_guard.py", "read_guard.py", "parked_hint.py", "waiting_hook.py", "README.md")

    def setUp(self):
        super().setUp()
        self.hooks = self.kept / "extras" / "hooks"
        for name in ("read_guard.py", "parked_hint.py"):
            (self.hooks / name).write_text("# an older hook\n")
        self.name_guard(self.hooks)

    def name_guard(self, folder):
        data = json.loads(self.settings.read_text())
        data["hooks"] = {"PreToolUse": [{"hooks": [{"type": "command", "command": "python3 '%s/%s'" % (folder, name)} for name in ("zone_guard.py", "read_guard.py")]}]}
        self.settings.write_text(json.dumps(data))

    def then(self):
        return update.apply(self.root, update.plan(self.root))["then"]

    def current(self, folder):
        return [name for name in self.HOOKS if (folder / name).read_bytes() != (REPO / "extras" / "hooks" / name).read_bytes()]

    def test_a_folder_the_update_replaced_gets_no_line(self):
        then = self.then()
        self.assertIn("The Garrick kept at %s is now this one" % self.kept, " ".join(then))
        self.assertEqual([], self.current(self.hooks))                                       # the same as the release
        self.assertEqual([], [line for line in then if "hooks" in line and "kept hooks" in line.lower() or "guard runs" in line])

    def test_the_report_of_what_it_would_do_does_not_offer_them_either(self):
        self.assertEqual([], [w for w, _ in update.next_steps(self.root, update.plan(self.root)) if "kept hooks" in w])

    def test_a_folder_the_update_does_not_replace_keeps_its_line_and_its_button(self):
        other = self.home / "another" / "extras" / "hooks"
        shutil.copytree(str(self.hooks), str(other))
        self.name_guard(other)
        (line,) = [line for line in self.then() if "kept hooks" in line]
        self.assertIn("Nothing was copied to the kept hooks at", line)
        self.assertEqual(("hooks-refresh", update.NEED_HOOKS), (line.act, line.need))
        self.assertEqual(["read_guard.py", "parked_hint.py"], self.current(other))

    def test_a_copy_that_could_not_be_replaced_leaves_the_line(self):
        with mock.patch.object(install, "copy_garrick", side_effect=OSError(28, "No space left on device")):
            then = self.then()
        self.assertTrue([line for line in then if "Nothing was copied to the kept hooks" in line], then)


class TestTheBandAlone(CopiesSetAside):
    """#898, *Update the band*: the band's own steps of the update, and no other, by the same rules for what is the person's."""

    def setUp(self):
        super().setUp()
        patch = mock.patch.object(install.lib(), "workspace_release", lambda root: update.release_of(update.REPO))
        patch.start()
        self.addCleanup(patch.stop)

    def refresh(self):
        return " ".join(update.band_only(self.root, True)["then"])

    def test_it_brings_the_kept_copy_up_and_leaves_the_workspace(self):
        head = subprocess.run(["git", "-C", str(self.root), "rev-parse", "HEAD"], capture_output=True, text=True).stdout
        said = self.refresh()
        self.assertIn(str(self.kept), said)
        self.assertEqual(PLUGIN.read_bytes(), (self.band / ".claude-plugin" / "plugin.json").read_bytes())
        self.assertEqual(head, subprocess.run(["git", "-C", str(self.root), "rev-parse", "HEAD"], capture_output=True, text=True).stdout)
        self.assertEqual([], update.band_only(self.root, True)["then"])          # done: nothing left to say

    def test_a_copy_set_aside_goes_only_when_it_is_its_release(self):
        changed, whole = self.copy("0.97.0"), self.copy("0.98.0")
        (changed / "docs" / "guide.md").write_text("# Mine\n")
        said = self.refresh()
        self.assertEqual((True, False), (changed.is_dir(), whole.is_dir()), said)
        self.assertIn("Kept the older copy at %s: " % changed, said)

    def test_without_apply_it_only_says(self):
        then = update.band_only(self.root, False)["then"]
        self.assertTrue(then)
        self.assertEqual("an older band\n", (self.band / ".claude-plugin" / "plugin.json").read_text())

    def test_a_band_of_the_persons_own_is_left_and_named(self):
        mine = self.tmp / "my-garrick"
        shutil.copytree(str(self.kept), str(mine))
        (mine / ".git").mkdir()
        band = mine / "extras" / "mods" / "garrick-band"
        data = json.loads(self.settings.read_text())
        data["env"]["CLAUDE_CODE_PLUGIN_DIRS"] = str(band)
        self.settings.write_text(json.dumps(data))
        said = self.refresh()
        self.assertIn("To do: The Garrick band runs from %s" % band, said)
        self.assertEqual("an older band\n", (band / ".claude-plugin" / "plugin.json").read_text())

    def test_the_sidebar_is_not_its_business(self):
        with mock.patch.object(install, "cmux_cli", return_value="/x/cmux"), mock.patch.object(update, "sidebar_needs", side_effect=AssertionError("asked")):
            update.band_only(self.root, False)

    def test_another_release_changes_nothing(self):
        with mock.patch.object(install.lib(), "workspace_release", lambda root: "0.1.0"), self.assertRaises(update.UpdateError):
            update.band_only(self.root, True)
        self.assertEqual("an older band\n", (self.band / ".claude-plugin" / "plugin.json").read_text())


class TestUpdateSaysPageChoicesWereNotCarried(Home):
    """Decision 3 of 0.97.0: the app no longer reads the old status page's own storage once. A workspace older than 0.96.0, whose
    app never read those choices into its own settings, is told so in one line; 0.96.0 or newer, or a stamp with no date, is not."""

    claude = False
    LINE = ("Choices made in the old status page (theme, layout, the graph's zone, the way to open work, which apps are on) were not "
            "carried over: set them again in Garrick.app.")

    def said(self, date):
        path = self.root / "System" / "garrick-version.json"
        stamp = json.loads(path.read_text())
        if date is None:
            stamp.pop("date", None)
        else:
            stamp["date"] = date
        path.write_text(json.dumps(stamp))
        p = update.plan(self.root)
        steps = [(w, fn) for w, fn in update.next_steps(self.root, p) if "old status page" in w]
        report = update.report(dict(p, then=[w for w, _ in update.next_steps(self.root, p)]))
        return steps, report

    def test_older_than_0_96_0_is_told_once_in_the_report_and_on_apply(self):
        steps, report = self.said("2026-12-14")
        self.assertEqual(1, len(steps))
        self.assertEqual(1, report.count(self.LINE))
        self.assertEqual(self.LINE, steps[0][1]())                  # on apply, the same line, not a to-do

    def test_0_96_0_or_newer_or_no_date_says_nothing(self):
        for date in ("2026-12-16", "2026-12-20", None, "", "not a date"):
            steps, report = self.said(date)
            self.assertEqual([], steps, date)
            self.assertNotIn("old status page", report, date)


class Cmux(Home):
    """A fake cmux named by GARRICK_CMUX, and a fake `defaults` that answers which sidebar cmux has selected."""

    selected = None             # None: cmux's own (no key); else the id it answers

    def setUp(self):
        super().setUp()
        os.environ["GARRICK_CMUX"] = str(recorder(self.bin, "cmux", self.log))
        if self.selected is None:
            path = self.bin / "defaults"
            path.write_text("#!/bin/sh\necho \"defaults $*\" >> \"%s\"\necho 'The domain/default pair of (com.cmuxterm.app, "
                            "cmuxExtensionSidebarProviderId) does not exist' >&2\nexit 1\n" % self.log)
            path.chmod(0o755)
        else:
            recorder(self.bin, "defaults", self.log, self.selected + "\n")
        self.link = self.home / ".config" / "cmux" / "sidebars" / "garrick.js"
        self.cmux_json = self.home / ".config" / "cmux" / "cmux.json"

    def calls(self):
        return [l for l in self.log.read_text().splitlines() if l.startswith(("cmux ", "defaults "))]

    def cmux_backups(self):
        return sorted(self.cmux_json.parent.glob("cmux.json.garrick-backup-*"))


class TestInstallTurnsTheSidebarOn(Cmux):
    claude = False

    def test_fresh_link_settings_and_selection(self):
        said = " ".join(install.outside_parts(self.root))
        self.assertTrue(self.link.is_symlink())
        self.assertEqual(str(self.kept / "extras" / "cmux" / "garrick-sidebar.js"), os.readlink(str(self.link)))
        self.assertEqual(SIDEBAR.read_bytes(), self.link.read_bytes())
        self.assertEqual({"sidebar": {"branchLayout": "inline", "pathLastSegmentOnly": True, "notificationMessageLineLimit": 1}},
                         json.loads(self.cmux_json.read_text()))
        self.assertEqual(["defaults read com.cmuxterm.app cmuxExtensionSidebarProviderId", "cmux sidebar select garrick"], self.calls())
        self.assertIn('"cmux-sidebar": false', said)
        self.assertFalse(self.settings.exists())                     # no Claude Code: no band

    def test_a_jsonc_file_keeps_its_comments_and_the_users_values(self):
        self.cmux_json.parent.mkdir(parents=True)
        before = ('{\n  // cmux settings\n  "app": {"appearance": "dark"}, /* mine */\n'
                  '  "sidebar": {\n    // my own\n    "branchLayout": "vertical"\n  }\n}\n')
        self.cmux_json.write_text(before)
        install.outside_parts(self.root)
        text = self.cmux_json.read_text()
        self.assertIn("// cmux settings", text)
        self.assertIn("/* mine */", text)
        self.assertIn("// my own", text)
        data = install.read_jsonc(text)
        self.assertEqual({"branchLayout": "vertical", "pathLastSegmentOnly": True, "notificationMessageLineLimit": 1}, data["sidebar"])
        self.assertEqual({"appearance": "dark"}, data["app"])
        [saved] = self.cmux_backups()
        self.assertEqual(before, saved.read_text())

    def test_a_commented_out_block_gets_a_block_of_its_own(self):
        self.cmux_json.parent.mkdir(parents=True)
        self.cmux_json.write_text('{\n  // "sidebar": {"branchLayout": "vertical"},\n  "sidebar.showPorts": false\n}\n')
        install.outside_parts(self.root)
        data = install.read_jsonc(self.cmux_json.read_text())
        self.assertEqual("inline", data["sidebar"]["branchLayout"])
        self.assertIs(False, data["sidebar.showPorts"])

    def test_an_empty_object_and_a_dotted_key(self):
        self.cmux_json.parent.mkdir(parents=True)
        self.cmux_json.write_text('{"sidebar.pathLastSegmentOnly": false, "sidebar": {}}')
        install.outside_parts(self.root)
        data = install.read_jsonc(self.cmux_json.read_text())
        self.assertEqual({"branchLayout": "inline", "notificationMessageLineLimit": 1}, data["sidebar"])
        self.assertIs(False, data["sidebar.pathLastSegmentOnly"])

    def test_a_linked_cmux_json_is_left(self):
        self.cmux_json.parent.mkdir(parents=True)
        mine = self.tmp / "dotfiles-cmux.json"
        mine.write_text("{}")
        self.cmux_json.symlink_to(mine)
        said = " ".join(install.outside_parts(self.root))
        self.assertTrue(self.cmux_json.is_symlink())
        self.assertEqual("{}", mine.read_text())
        self.assertIn("is a link", said)

    def test_cmux_json_keeps_its_mode_and_its_characters(self):
        """M1: cmux.json, written whole or with keys added, keeps its mode and its characters."""
        self.cmux_json.parent.mkdir(parents=True)
        self.cmux_json.write_text('{"title": "Café Ł", "sidebar": {}}', encoding="utf-8")
        self.cmux_json.chmod(0o600)
        install.outside_parts(self.root)
        self.assertEqual(0o600, self.cmux_json.stat().st_mode & 0o777)
        self.assertIn("Café Ł", self.cmux_json.read_text(encoding="utf-8"))
        self.assertEqual("inline", install.read_jsonc(self.cmux_json.read_text(encoding="utf-8"))["sidebar"]["branchLayout"])

    def test_nothing_missing_writes_nothing(self):
        self.cmux_json.parent.mkdir(parents=True)
        before = '{"sidebar": {"branchLayout": "stacked", "pathLastSegmentOnly": false, "notificationMessageLineLimit": 3}}'
        self.cmux_json.write_text(before)
        install.outside_parts(self.root)
        self.assertEqual(before, self.cmux_json.read_text())
        self.assertEqual([], self.cmux_backups())

    def test_a_file_that_does_not_read_is_left_and_said(self):
        self.cmux_json.parent.mkdir(parents=True)
        before = '{"sidebar": {"branchLayout": "vertical",}, oops}'
        self.cmux_json.write_text(before)
        said = " ".join(install.outside_parts(self.root))
        self.assertEqual(before, self.cmux_json.read_text())
        self.assertEqual([], self.cmux_backups())
        self.assertIn("does not read", said)
        self.assertTrue(self.link.is_symlink())                       # the link and the selection do not wait on it

    def test_a_file_of_the_users_in_the_links_place_is_left(self):
        self.link.parent.mkdir(parents=True)
        self.link.write_text("// mine\n")
        said = " ".join(install.outside_parts(self.root))
        self.assertEqual("// mine\n", self.link.read_text())
        self.assertNotIn("cmux sidebar select garrick", self.calls())
        self.assertIn("left as it is", said)

    def test_turned_off_stays_off(self):
        self.marker(cmux_sidebar=False)
        self.assertEqual([], install.outside_parts(self.root))
        self.assertFalse(self.link.exists() or self.link.is_symlink())
        self.assertFalse(self.cmux_json.exists())
        self.assertEqual([], self.calls())


class TestAnotherSidebarStaysSelected(Cmux):
    claude = False
    selected = "cmux.sidebar.custom.zones"

    def test_the_link_and_settings_but_no_selection(self):
        said = " ".join(install.outside_parts(self.root))
        self.assertTrue(self.link.is_symlink())
        self.assertEqual(["defaults read com.cmuxterm.app cmuxExtensionSidebarProviderId"], self.calls())
        self.assertIn("another sidebar selected", said)


class TestNoCmux(Home):
    claude = False

    def test_without_cmux_nothing_is_written(self):
        self.assertEqual([], install.outside_parts(self.root))
        self.assertFalse((self.home / ".config").exists())

    def test_in_a_fake_home_a_cmux_on_the_path_does_not_count(self):
        recorder(self.bin, "cmux", self.log)
        os.environ.pop("GARRICK_CMUX")
        self.assertIsNone(install.cmux_cli())
        self.assertEqual([], install.outside_parts(self.root))
        self.assertEqual("", self.log.read_text())


class TestTheInstallerSelectsIt(Cmux):
    claude = False
    workspace = False

    def test_install_py_links_and_selects_the_sidebar(self):
        done = subprocess.run([sys.executable, str(REPO / "install.py"), "--config", str(EXAMPLE), "--target", str(self.tmp / "ws")],
                              capture_output=True, text=True, env=dict(os.environ), timeout=300)
        self.assertEqual(0, done.returncode, done.stderr)
        self.assertEqual(SIDEBAR.read_bytes(), self.link.read_bytes())
        self.assertIn("cmux sidebar select garrick", self.calls())
        self.assertIn('"cmux-sidebar": false', done.stdout)


class TestUpdateKeepsTheSidebarOn(Cmux):
    claude = False

    def test_no_marker_report_then_apply_once(self):
        [(what, fn)] = self.steps("cmux sidebar on")
        self.assertIn("once", what)
        self.assertIn('"cmux-sidebar": false', what)
        self.assertFalse(self.link.exists() or self.link.is_symlink())          # the report wrote nothing
        fn()
        self.assertTrue(self.link.is_symlink())
        self.assertIn("cmux sidebar select garrick", self.calls())
        self.assertIs(True, json.loads((self.root / "System" / "garrick-settings.json").read_text())["cmux-sidebar"])
        self.assertEqual([], self.steps("cmux sidebar on"))

    def test_a_missing_key_is_added_and_the_link_follows_the_new_copy(self):
        self.marker(cmux_sidebar=True)
        install.outside_parts(self.root)
        self.cmux_json.write_text('{"sidebar": {"branchLayout": "vertical"}}')
        (self.kept / "extras" / "cmux" / "garrick-sidebar.js").write_text("// an older sidebar\n")
        refresh = self.steps("Refresh the Garrick kept at")
        keep = self.steps("Keep the cmux sidebar on")
        self.assertEqual((1, 1), (len(refresh), len(keep)))
        refresh[0][1]()
        keep[0][1]()
        self.assertEqual(SIDEBAR.read_bytes(), self.link.read_bytes())            # the same link, the new release
        self.assertEqual({"branchLayout": "vertical", "pathLastSegmentOnly": True, "notificationMessageLineLimit": 1},
                         install.read_jsonc(self.cmux_json.read_text())["sidebar"])

    def test_the_marker_false_is_left_off(self):
        self.marker(cmux_sidebar=False)
        self.assertEqual([], self.steps("sidebar"))

    def test_a_link_of_the_persons_own_records_no_marker(self):
        """L11: the link in place is the person's own, to a sidebar of theirs: the step leaves it, and records no marker, so the
        sidebar is not counted as Garrick's and on."""
        theirs = self.tmp / "my-sidebar.js"
        theirs.write_text("// mine\n")
        self.link.parent.mkdir(parents=True)
        os.symlink(str(theirs), str(self.link))
        said = update.sidebar_step(self.root, True)
        self.assertEqual(str(theirs), os.readlink(str(self.link)))
        self.assertNotIn("cmux-sidebar", json.loads((self.root / "System" / "garrick-settings.json").read_text()))
        self.assertNotIn("now says", said)


class TestUpdateSaysTheFinderMenuOnce(Home):
    """make-app.sh switches the Finder menu on for a build into an Applications folder; the update's report says so once."""

    ON = "+    local.garrick.status.finder(1.0)\n"
    OFF = "-    local.garrick.status.finder(1.0)\n"

    def setUp(self):
        super().setUp()
        recorder(self.bin, "pluginkit", self.log, self.ON)         # never this Mac's pluginkit: the election is the test's

    def test_no_marker_said_once_and_recorded(self):
        recorder(self.bin, "pluginkit", self.log, "     local.garrick.status.finder(1.0)\n")     # no election before the rebuild
        [(what, fn)] = update.finder_steps(self.root, self.home / "Applications")
        recorder(self.bin, "pluginkit", self.log, self.ON)                                      # on after it
        self.assertIn("once", what)
        self.assertIn('"finder": false', what)
        self.assertIn('"finder": false', fn())
        self.assertIs(True, json.loads((self.root / "System" / "garrick-settings.json").read_text())["finder"])
        self.assertFalse([w for w, _ in update.finder_steps(self.root, self.home / "Applications") if "comes on" in w])     # once

    def test_no_marker_and_already_on_is_not_said_to_come_on(self):
        """L11: a fresh 0.96.0 install has the menu on and no marker. Its first update does not say the menu comes on with
        this rebuild; it says it stays on, and records the marker once it is still on after the rebuild."""
        [(what, fn)] = update.finder_steps(self.root, self.home / "Applications")
        self.assertNotIn("comes on", what)
        self.assertIn("stays on", what)
        self.assertIn('"finder": false', what)
        said = fn()
        self.assertIn("is on", said)
        self.assertIs(True, self.saved()["finder"])
        data = self.saved()
        data.pop("finder")
        (self.root / "System" / "garrick-settings.json").write_text(json.dumps(data))
        [(what, fn)] = update.finder_steps(self.root, self.home / "Applications")
        recorder(self.bin, "pluginkit", self.log, self.OFF)                  # the rebuild's second switch failed
        self.assertIn("could not switch it back on", fn())
        self.assertNotIn("finder", self.saved())

    def test_off_another_folder_or_a_file_that_does_not_read(self):
        self.assertEqual([], update.finder_steps(self.root, self.tmp / "Elsewhere"))
        self.marker(finder=False)
        self.assertEqual([], update.finder_steps(self.root, self.home / "Applications"))
        (self.root / "System" / "garrick-settings.json").write_text("{not json")
        [(what, fn)] = update.finder_steps(self.root, Path("/Applications"))
        self.assertIsNone(fn)
        self.assertIn("does not read", what)

    def saved(self):
        return json.loads((self.root / "System" / "garrick-settings.json").read_text())

    def test_a_minus_election_stays_off_and_is_not_recorded(self):
        """N2: the person switched the menu off in System Settings; the build keeps it off, so the update says so and writes nothing."""
        recorder(self.bin, "pluginkit", self.log, self.OFF)
        [(what, fn)] = update.finder_steps(self.root, self.home / "Applications")
        self.assertIsNone(fn)
        self.assertIn("stays off", what)
        self.assertNotIn("comes on", what)
        self.assertNotIn("finder", self.saved())
        self.assertFalse([l for l in self.log.read_text().splitlines() if l.startswith("pluginkit -e")])      # reads only

    def test_not_on_after_the_rebuild_is_not_recorded(self):
        """No election before; the rebuild leaves none on (a pluginkit that failed): nothing is recorded, and it is not said to be on."""
        recorder(self.bin, "pluginkit", self.log, "     local.garrick.status.finder(1.0)\n")
        [(what, fn)] = update.finder_steps(self.root, self.home / "Applications")
        said = fn()
        self.assertNotIn("is on", said)
        self.assertIn("nothing was recorded", said)
        self.assertNotIn("finder", self.saved())

    def test_a_failed_second_switch_is_not_the_persons_off(self):
        """On before the rebuild, "-" after it: make-app.sh's second `pluginkit -e use` failed. The update says the rebuild could not
        switch it back on, never that it stays off as the person set it, and writes no marker either way."""
        self.marker(finder=True)
        [(what, fn)] = update.finder_steps(self.root, self.home / "Applications")
        recorder(self.bin, "pluginkit", self.log, self.OFF)         # after the rebuild
        said = fn()
        self.assertIn("could not switch it back on", said)
        self.assertNotIn("as you switched it off", said)
        self.assertIs(True, self.saved()["finder"])

    def test_on_with_a_marker_and_still_on(self):
        self.marker(finder=True)
        [(what, fn)] = update.finder_steps(self.root, self.home / "Applications")
        self.assertEqual("The Finder menu is still on.", fn())


class TestTheCheckSaysWhatIsMissing(Cmux):
    """I5: check.py warns when a part is missing on a Mac that has its program, and not when it was turned off."""

    def setUp(self):
        super().setUp()
        sys.path.insert(0, str(REPO / "template" / "System" / "tools"))
        self.addCleanup(sys.path.remove, str(REPO / "template" / "System" / "tools"))
        self.check = load("check_outside_i5", REPO / "template" / "System" / "tools" / "check.py")
        (self.root / "System" / "setup.md").write_text("# Setup\n")

    def test_a_workspace_not_set_up_is_not_read(self):
        (self.root / "System" / "setup.md").unlink()
        self.assertEqual([], self.found())

    def found(self):
        import types
        return sorted((f.check, f.ear) for f in self.check.check_outside_parts(types.SimpleNamespace(root=self.root)))

    def test_in_the_checks_every_run_makes(self):
        self.assertIn(self.check.check_outside_parts, self.check.ALL_CHECKS)

    def test_all_missing_then_all_in_place(self):
        appex = self.home / "Applications" / "Garrick.app" / "Contents" / "PlugIns" / "GarrickFinder.appex"
        appex.mkdir(parents=True)
        recorder(self.bin, "pluginkit", self.log, "     local.garrick.status.finder(1.0)\n")     # no election
        self.assertEqual([("band", "The Garrick band is not on"), ("cmux", "The cmux sidebar is not linked"),
                          ("finder", "The Finder menu is off")], self.found())
        install.outside_parts(self.root)
        recorder(self.bin, "pluginkit", self.log, "+    local.garrick.status.finder(1.0)\n")
        recorder(self.bin, "defaults", self.log, "cmux.sidebar.custom.garrick\n")
        self.assertEqual([], self.found())
        recorder(self.bin, "defaults", self.log, "cmux.sidebar.custom.zones\n")
        self.assertEqual([], self.found())             # L6: another sidebar selected is left on purpose (decision 7): nothing to say
        path = self.bin / "defaults"                    # cmux's own sidebar, no key: the install would have selected Garrick's
        path.write_text("#!/bin/sh\necho 'The domain/default pair of (com.cmuxterm.app, cmuxExtensionSidebarProviderId) does not exist' >&2\n"
                        "exit 1\n")
        path.chmod(0o755)
        self.assertEqual([("cmux", "The cmux sidebar is not selected")], self.found())
        self.assertFalse([l for l in self.log.read_text().splitlines() if l.startswith("pluginkit -e")])   # reads only

    def test_turned_off_says_nothing(self):
        (self.home / "Applications" / "Garrick.app" / "Contents" / "PlugIns" / "GarrickFinder.appex").mkdir(parents=True)
        recorder(self.bin, "pluginkit", self.log, "-    local.garrick.status.finder(1.0)\n")
        self.marker(band=False, finder=False, cmux_sidebar=False)
        self.assertEqual([], self.found())

    def test_switched_off_in_system_settings_says_nothing(self):
        """M2: a `-` election is the person's own off, made where the app's Settings sends them: the build keeps it, and
        the check does not ask for a rebuild that would not switch it on."""
        (self.home / "Applications" / "Garrick.app" / "Contents" / "PlugIns" / "GarrickFinder.appex").mkdir(parents=True)
        recorder(self.bin, "pluginkit", self.log, "-    local.garrick.status.finder(1.0)\n")
        self.marker(band=False, cmux_sidebar=False)
        self.assertEqual([], self.found())

    def test_make_app_counts_a_minus_election_as_off(self):
        """M2, read from make-app.sh: the election it reads before the build sets the off for a `-` as for a false marker.
        test_status_finder builds the app against a `-` election and holds the calls."""
        text = (REPO / "extras" / "status" / "app" / "make-app.sh").read_text(encoding="utf-8")
        self.assertRegex(text, r'case "\$ELECTION" in [^\n]*"-"\*[^\n]*FINDER_OFF=1')

    def test_outside_a_test_the_programs_are_the_systems_own(self):
        """L10: in the account's own home the region runs /usr/bin/pluginkit and /usr/bin/defaults, never the first on PATH; in a
        test's home, the fakes on PATH. Nothing real is run here: subprocess.run is replaced."""
        recorder(self.bin, "pluginkit", self.log, "")
        recorder(self.bin, "defaults", self.log, "")
        ran = []
        fake = lambda argv, **kw: ran.append(argv[0]) or subprocess.CompletedProcess(argv, 0, "", "")
        with mock.patch.object(self.check.subprocess, "run", side_effect=fake):
            with mock.patch.object(self.check._more(), "_outside_own_home", return_value=True):
                self.check._more()._outside_run(["pluginkit", "-m", "-i", self.check.OUTSIDE_FINDER_ID])
                self.check._more()._outside_run(["defaults", "read", "com.cmuxterm.app", "cmuxExtensionSidebarProviderId"])
            with mock.patch.object(self.check._more(), "_outside_own_home", return_value=False):
                self.check._more()._outside_run(["pluginkit", "-m", "-i", self.check.OUTSIDE_FINDER_ID])
                self.check._more()._outside_run(["defaults", "read", "com.cmuxterm.app", "cmuxExtensionSidebarProviderId"])
        self.assertEqual(["/usr/bin/pluginkit", "/usr/bin/defaults", str(self.bin / "pluginkit"), str(self.bin / "defaults")], ran)

    def test_without_the_programs_nothing_is_said(self):
        os.environ["GARRICK_CLAUDE"] = str(self.tmp / "no-claude")
        os.environ["GARRICK_CMUX"] = str(self.tmp / "no-cmux")
        self.assertEqual([], self.found())


JSC = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/A/Helpers/jsc"
NODE = shutil.which("node")
JS_HARNESS = """
var sidebar = function () {};
var run = function (code, calls) {
  var f = new Function("sidebar", code + "\\nreturn {workName: typeof workName === 'function' ? workName : null, tabName: tabName};");
  var api = f(sidebar);
  return JSON.stringify(calls.map(function (c) { return api[c[0]].apply(null, c[1]); }));
};
"""


@unittest.skipUnless(NODE or os.path.exists(JSC), "no JavaScript runtime")
class TestTheSidebarNamesTheWork(unittest.TestCase):
    """#862: a tab is named "Project" or "Project / Thread" from the folder its agent started in, by the rule
    page_action.cmux_folder holds for a project and a thread."""

    def js(self, *calls):
        code = SIDEBAR.read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as t:
            script = Path(t) / "h.js"
            if NODE:
                script.write_text(JS_HARNESS + "process.stdout.write(run(require('fs').readFileSync(process.argv[2], 'utf8'), "
                                  "JSON.parse(process.argv[3])));\n")
                args = [NODE, str(script), str(SIDEBAR), json.dumps(calls)]
            else:
                script.write_text(JS_HARNESS + "print(run(readFile(arguments[0]), JSON.parse(arguments[1])));\n")
                args = [JSC, str(script), "--", str(SIDEBAR), json.dumps(calls)]
            done = subprocess.run(args, capture_output=True, text=True, timeout=60)
        self.assertEqual(0, done.returncode, done.stderr)
        return json.loads(done.stdout)

    def test_the_name_is_cmux_folders_for_every_project_and_thread(self):
        pa = load("page_action_sidebar", REPO / "extras" / "status" / "page_action.py")
        with tempfile.TemporaryDirectory() as t:
            ws = Path(t).resolve()
            cases = []
            for zone, project, thread in (("Work", "Acme Corp", None), ("Work", "Acme Corp", "Pricing"),
                                          ("Personal", "Birch & Co", "Q3 plan"), ("Work", "Birch & Co", "Pricing")):
                folder = ws / "Zones" / zone / project / ("Threads/" + thread if thread else "")
                folder.mkdir(parents=True, exist_ok=True)
                (folder / (folder.name + ".md")).write_text("x")
                hub = ws / "Zones" / zone / project
                (hub / (project + ".md")).write_text("x")
                _, said = pa.cmux_folder(ws, {"zone": zone, "project": project, "thread": thread})
                want = " / ".join(said.split(", "))
                for below in ("", "/Sources", "/Drafts/old"):
                    cases.append((str(folder).rstrip("/") + below, want))
            got = self.js(*[["workName", [f]] for f, _ in cases])
            self.assertEqual([w for _, w in cases], got)

    def test_a_project_folder_that_is_no_thread_names_the_project(self):
        got = self.js(["workName", ["/w/Zones/Work/Acme Corp/Sources/Threads/X"]], ["workName", ["/w/Zones/Work/Acme Corp/Threads"]],
                      ["workName", ["/w/Zones/Work/Acme Corp/Threads/_old"]])
        self.assertEqual(["Acme Corp", "Acme Corp", "Acme Corp"], got)

    def test_outside_a_project_there_is_no_work_name(self):
        got = self.js(*[["workName", [f]] for f in ("/w/Zones/Work", "/w/Zones/Work/Inbox/x", "/w/Zones/.shared/Acme",
                                                     "/w/Zones/Work/.hidden", "/w/System", "/tmp", "", "/w/Zones/Work/Sources/Threads/X")])
        self.assertEqual([""] * 8, got)

    def test_the_tab_takes_the_work_name_else_keeps_its_rule(self):
        pricing = "/Users/sam/Garrick/Zones/Work/Acme Review/Threads/Pricing"
        got = self.js(["tabName", [{"title": "Pricing terms", "directory": pricing}, {}]],
                      ["tabName", [{"id": "a", "title": "✳ Claude Code", "directory": "/Users/sam"},
                                   {"agents": [{"panelId": "a", "cwd": pricing + "/Sources"}]}]],
                      ["tabName", [{"title": "Notes", "directory": "/Users/sam/Garrick/System"}, {}]],
                      ["tabName", [{"title": "-zsh", "directory": "/Users/sam/Garrick/System"}, {}]],
                      ["tabName", [{"title": "", "directory": ""}, {}]])
        self.assertEqual(["Acme Review / Pricing", "Acme Review / Pricing", "Notes", "System", "Tab"], got)


class TestNothingPointsBackAtTheDownload(Cmux):
    """install.sh runs install.py from a temporary folder and removes that folder (#1065): nothing installed may need it."""

    workspace = False

    def test_no_file_no_link_and_no_name_holds_the_temporary_folder(self):
        word = "garrick-install." + "%012x" % int.from_bytes(os.urandom(6), "big")        # never this file's own text, which the kept copy holds
        source = self.tmp / word / "garrick"
        names = subprocess.run(["git", "ls-files", "-z"], cwd=str(REPO), capture_output=True, check=True).stdout.decode().split("\0")
        for name in filter(None, names):
            if (REPO / name).is_file():
                (source / name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(str(REPO / name), str(source / name))
        (source / "VERSION").write_text("commit: 0123abc\ndate: 2026-01-01\n")
        for name in ("open", "cmux", "claude"):
            recorder(self.bin, name, self.log)
        env = {k: v for k, v in os.environ.items() if k not in ("GARRICK_INSTALL_NO_PAGE", "GARRICK_CALLER_BUILDS_PAGE")}
        env.update({"GARRICK_INSTALL_APP": "off", "PYTHONDONTWRITEBYTECODE": "1", "GARRICK_JOBS_DIR": str(self.tmp / "jobs")})
        self.assertNotEqual(ACCOUNT_HOME, Path(env["HOME"]).resolve())
        r = subprocess.run([sys.executable, str(source / "install.py"), "--config", str(source / "examples" / "acme.json"),
                            "--target", str(self.home / "Garrick"), "--example"], env=env, cwd=str(self.home), capture_output=True, text=True)
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertNotIn(word, r.stdout + r.stderr, "the installer names a folder that is about to go")
        shutil.rmtree(str(self.tmp / word))
        self.assertEqual(str(self.band), self.dirs())
        self.assertEqual(PLUGIN.read_bytes(), (Path(self.dirs()) / ".claude-plugin" / "plugin.json").read_bytes())
        self.assertEqual(SIDEBAR.read_bytes(), self.link.read_bytes())
        self.assertTrue((self.home / "Garrick" / "System" / "generated").is_dir(), "the first run did not happen, so its files were not looked at")
        found, looked = [], 0
        for path in self.home.rglob("*"):
            held = os.readlink(str(path)) if path.is_symlink() else path.name
            looked += 1
            if word in held or (path.is_file() and not path.is_symlink() and word.encode() in path.read_bytes()):
                found.append(str(path.relative_to(self.home)))
        self.assertEqual([], found)
        self.assertGreater(looked, 1000)
        kept = subprocess.run([sys.executable, str(self.kept / "install.py"), "--allowlist", str(self.home / "Garrick")], env=env,
                              capture_output=True, text=True)
        self.assertEqual(0, kept.returncode, kept.stderr)          # the kept copy runs by itself


if __name__ == "__main__":
    unittest.main()
