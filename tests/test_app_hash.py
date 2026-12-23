"""Whether Garrick.app is older than the code it is built from (#933): the one hash (app_hash.py), what it says of a folder, and
what an install and an update record of it.

    cd tests && python3 -m unittest test_app_hash

The classes of the hash read folders of the test's own. The record classes install the example and update it, in a home of their own.
"""

from __future__ import annotations

import json
import os
os.environ["GARRICK_NO_OUTSIDE"] = "1"   # no install or update started here reaches this Mac's home (H1)
import plistlib
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.dont_write_bytecode = True

import test_update as tu  # noqa: E402
from test_update import tearDownModule  # noqa: E402,F401  M1: checks and removes the shared master on Python 3.9 too
from test_update import setUpModule  # noqa: E402,F401

REPO = tu.REPO
sys.path.insert(0, str(REPO / "template" / "System" / "tools"))
try:
    import app_hash  # noqa: E402
except ImportError:
    app_hash = None


def need():
    if app_hash is None:
        raise AssertionError("template/System/tools/app_hash.py is not there")


def workspace(base, sources=("A.swift", "B.swift")):
    ws = base / "ws"
    app = ws / "System" / "status" / "app"
    app.mkdir(parents=True)
    (app / "sources.txt").write_text("".join(n + "\n" for n in sources))
    for name in ("make-app.sh", "GarrickFinder.swift") + tuple(sources):
        (app / name).write_text("// %s\n" % name)
    return ws, app


class TestHash(unittest.TestCase):
    def setUp(self):
        need()
        self.base = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, str(self.base), True)
        self.ws, self.app = workspace(self.base)

    def hash(self):
        return app_hash.source_hash(self.app)

    def test_it_is_the_same_twice_and_ignores_time_stamps(self):
        first = self.hash()
        self.assertEqual(64, len(first))
        os.utime(self.app / "A.swift", (time.time() - 99999,) * 2)
        self.assertEqual(first, self.hash())

    def test_it_ignores_what_the_build_does_not_read(self):
        first = self.hash()
        for name in (".DS_Store", "._A.swift", "A.swift.new", "A.sync-conflict-20260101.swift", "Garrick"):
            (self.app / name).write_bytes(b"noise")
        (self.app / "__pycache__").mkdir()
        (self.app / "__pycache__" / "x.pyc").write_bytes(b"noise")
        self.assertEqual(first, self.hash())

    def test_every_file_the_build_reads_changes_it(self):
        for name in ("A.swift", "B.swift", "make-app.sh", "GarrickFinder.swift", "sources.txt"):
            first = self.hash()
            with (self.app / name).open("a") as f:
                f.write("\n// more\n")
            self.assertNotEqual(first, self.hash(), name)

    def test_each_file_of_the_agent_the_build_copies_changes_it(self):
        agent = self.ws / "System" / "remote" / "agent"
        agent.mkdir(parents=True)
        for name in ("garrick.remote.plist", "garrick-remote"):
            first = self.hash()
            (agent / name).write_text("one\n")
            there = self.hash()
            self.assertNotEqual(first, there, name)
            (agent / name).write_text("two\n")
            self.assertNotEqual(there, self.hash(), name)

    def test_an_agent_unlike_the_record_waits(self):
        agent = self.ws / "System" / "remote" / "agent"
        agent.mkdir(parents=True)
        (agent / "garrick-remote").write_text("as the update left it\n")
        (self.ws / "System" / "garrick-version.json").write_text(json.dumps({"app_hash": self.hash()}))
        self.assertEqual("rebuild", app_hash.state(self.ws, "old")["state"])
        (agent / "garrick-remote").write_text("half synced\n")
        self.assertEqual("wait", app_hash.state(self.ws, "old")["state"])

    def test_a_half_written_folder_has_none(self):
        (self.app / "B.swift").unlink()
        self.assertEqual("", self.hash())


class TestState(unittest.TestCase):
    def setUp(self):
        need()
        self.base = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, str(self.base), True)
        self.ws, self.app = workspace(self.base)
        self.disk = app_hash.source_hash(self.app)

    def record(self, value):
        (self.ws / "System" / "garrick-version.json").write_text(json.dumps({"app_hash": value}))

    def test_an_app_built_from_the_folder_is_ok(self):
        self.assertEqual("ok", app_hash.state(self.ws, self.disk)["state"])

    def test_an_older_app_rebuilds_only_from_a_folder_the_update_recorded(self):
        self.record(self.disk)
        self.assertEqual("rebuild", app_hash.state(self.ws, "old")["state"])
        for recorded in ("something else", ""):
            self.record(recorded)
            got = app_hash.state(self.ws, "old", flags=["--no-graph"])
            self.assertEqual("wait", got["state"], recorded)
            self.assertIn("make-app.sh", got["say"])
            self.assertIn("-- --no-graph", got["command"])
        (self.ws / "System" / "garrick-version.json").write_text("not json")
        self.assertEqual("wait", app_hash.state(self.ws, "old")["state"])

    def test_a_folder_with_a_missing_file_is_never_built(self):
        self.record(self.disk)
        (self.app / "B.swift").unlink()
        self.assertEqual("wait", app_hash.state(self.ws, "")["state"])

    def test_no_app_folder_is_ok(self):
        shutil.rmtree(self.app)
        self.assertEqual("ok", app_hash.state(self.ws, "")["state"])

    def installed(self, built, ident=app_hash.APP_ID if app_hash else "", ws=None):
        folder = self.base / "Applications"
        contents = folder / "Garrick.app" / "Contents"
        contents.mkdir(parents=True, exist_ok=True)
        info = {"CFBundleIdentifier": ident, "GarrickWorkspace": str(ws or self.ws), "GarrickStatusArgs": []}
        if built is not None:
            info["GarrickAppHash"] = built
        with (contents / "Info.plist").open("wb") as f:
            plistlib.dump(info, f)
        return [folder]

    def test_app_behind_says_why_only_for_an_older_app_of_this_workspace(self):
        self.record(self.disk)
        self.assertIsNone(app_hash.app_behind(self.ws, [self.base / "nothing"]))
        self.assertIsNone(app_hash.app_behind(self.ws, self.installed(self.disk)))
        for built in ("old", None):          # None: an app from before the hash was written
            said = app_hash.app_behind(self.ws, self.installed(built))
            self.assertIn("older than its code", said or "", built)
            self.assertIn("make-app.sh", said)
        self.assertIsNone(app_hash.app_behind(self.ws, self.installed("old", "local.garrick.status.scratch")))
        self.assertIsNone(app_hash.app_behind(self.ws, self.installed("old", ws=self.base / "other")))


class TestTheCommand(unittest.TestCase):
    def test_the_app_and_make_app_read_the_answers(self):
        need()
        base = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, str(base), True)
        ws, app = workspace(base)
        run = lambda *a: subprocess.run([sys.executable, "-I", "-B", app_hash.__file__, *a], capture_output=True, text=True)
        self.assertEqual(app_hash.source_hash(app), run("hash", str(app)).stdout.strip())
        got = json.loads(run("state", "--root", str(ws), "--built", "old", "--app", "/tmp/x/Garrick.app", "--", "--no-graph").stdout)
        self.assertEqual("wait", got["state"])
        self.assertIn("--dest", got["command"])
        self.assertIn("-- --no-graph", got["command"])
        self.assertEqual(64, run("state", "--built", "x").returncode)


class TestTheAppStartsIt(unittest.TestCase):
    def test_isolated_and_writing_no_cache(self):
        behind = (REPO / "extras" / "status" / "app" / "AppBehind.swift").read_text(encoding="utf-8")
        self.assertIn('["-I", "-B", appHashScript.path, "state"', behind)


class TestTheRecord(tu.Case):
    def shipped(self):
        """The hash of what this Garrick ships, with the agent's files only where the workspace has them."""
        need()
        has = (self.root / "System" / "remote" / "agent").is_dir()
        agent = [REPO / "extras" / "remote" / "agent" / n for n in app_hash.AGENT] if has else []
        return app_hash.source_hash(REPO / "extras" / "status" / "app", agent)

    def older(self):
        stamp = self.stamp()
        stamp["commit"] = tu.OLDER
        stamp.pop("app_hash", None)
        self.set_stamp(stamp)

    def test_an_install_records_what_the_app_folder_holds(self):
        self.assertEqual(self.shipped(), self.stamp().get("app_hash"))
        self.assertEqual(self.shipped(), app_hash.source_hash(self.root / "System" / "status" / "app"))

    def test_an_update_records_what_it_put_there(self):
        self.older()
        self.apply()
        self.assertEqual(self.shipped(), self.stamp().get("app_hash"))
        self.assertEqual("rebuild", app_hash.state(self.root, "old")["state"])

    def test_an_update_where_remote_access_is_installed_records_the_agent_too(self):
        # The branch of install.app_hash that takes the agent's files: never run by the other cases, whose workspaces have none.
        need()
        agent = self.root / "System" / "remote" / "agent"
        agent.mkdir(parents=True, exist_ok=True)
        for name in app_hash.AGENT:
            shutil.copy2(REPO / "extras" / "remote" / "agent" / name, agent / name)
        self.older()
        self.apply()
        self.assertNotEqual(app_hash.source_hash(REPO / "extras" / "status" / "app", []), self.shipped())
        self.assertEqual(self.shipped(), self.stamp().get("app_hash"))
        self.assertEqual(self.shipped(), app_hash.source_hash(self.root / "System" / "status" / "app"))
        self.assertEqual("rebuild", app_hash.state(self.root, "old")["state"])

    def test_a_source_of_yours_leaves_the_folder_unlike_the_record(self):
        path = "System/status/app/AppNotice.swift"
        self.as_if_older(path, "// as an older Garrick wrote it\n", user_text="// and changed by me\n")
        self.apply()
        self.assertEqual(self.shipped(), self.stamp().get("app_hash"))
        self.assertEqual("wait", app_hash.state(self.root, "old")["state"])


if __name__ == "__main__":
    unittest.main()
