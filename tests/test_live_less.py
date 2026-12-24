"""The read helper reads less for each change (0.107.0, #938), and says the same.

    cd tests && python3 -m unittest test_live_less

    same        every document's text is the same as with a whole view model for each reader and no kept answer, over the demo workspace and over
                a workspace with wall refusals
    one model   a pass builds the view model `waiting` and `tabs` share once, and never asks it for the graph
    git         a lock, a log or a file monitor's cookie in a `.git` folder starts no pass, nor does the app's own report in the jobs folder;
                a commit, a branch switch, a merge, a rebase and a worktree's `.git` file do

The kept answers of the wall refusals are held in test_refusals.
"""
from __future__ import annotations

import datetime as dt
import json
import os
os.environ["GARRICK_NO_OUTSIDE"] = "1"   # the demo's install reaches nothing of this computer's home
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

import fake_cmux  # noqa: E402
import live_case as lc  # noqa: E402
from fixtures import HAVE_GIT, commit_all, git, git_init, write  # noqa: E402
from test_live_waiting import Seeded  # noqa: E402

sys.path.insert(0, str(lc.LIVE.parent))
sys.path.insert(0, str(lc.REPO / "template" / "System" / "tools"))
import garrick_lib  # noqa: E402
import live  # noqa: E402

NOW = dt.datetime(2026, 11, 22, 9, 0)
SAME = live.ALL


def setUpModule():
    fake_cmux.start()


def tearDownModule():
    fake_cmux.stop()


class Still(live.Clock):
    """A clock that stands, so that two builds say the same times."""

    def __init__(self, now):
        super().__init__()
        self._now = now

    def now(self):
        return self._now


class AsBefore(live.Builder):
    """The builder that reads all it can: a whole view model for each reader that asks, and no answer kept."""

    def model(self, status, today):
        getattr(status.workspace_lib(self.ws), "_OVERRIDDEN", {}).clear()
        return status.view_model(self.ws, today=today)


class Fresh(unittest.TestCase):
    """The readers keep the first workspace they read: each test begins and ends with none."""

    def setUp(self):
        self.addCleanup(Seeded.forget, os.path.realpath(tempfile.gettempdir()))
        self.clear()

    @staticmethod
    def clear():
        Seeded.drop_readers()
        for key in [k for k in sys.modules if k.startswith("garrick_view")]:
            sys.modules.pop(key, None)

    def builder(self, kind, ws, jobs, now=NOW):
        return kind(ws, jobs, live.Readers(ws), live.Inputs(), Still(now))

    def texts(self, builder):
        builder.passes += 1
        return {name: live.canon(builder.build(name)) for name in SAME}

    def held_the_same(self, ws, jobs, now=NOW):
        before = self.texts(self.builder(AsBefore, ws, jobs, now))
        self.clear()
        builder = self.builder(live.Builder, ws, jobs, now)
        for n in (1, 2):                    # the second pass is made of what the first one kept
            after = self.texts(builder)
            for name in SAME:
                self.assertEqual(before[name], after[name], "%s, pass %d" % (name, n))
        return {name: json.loads(text) for name, text in after.items()}


@unittest.skipUnless(HAVE_GIT, "git is not installed")
class SameDocuments(Fresh):
    def test_over_the_demo_workspace(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d).resolve()
            env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
            made = subprocess.run([sys.executable, str(lc.REPO / "examples" / "demo" / "build.py"), "--target", str(base / "demo"),
                                   "--today", "2026-11-04"], env=env, capture_output=True, text=True)
            self.assertEqual(0, made.returncode, made.stderr[-2000:])
            (base / "jobs").mkdir()
            write(base / "demo" / "Zones" / "Work" / "Loose.md", "# Not committed\n")
            docs = self.held_the_same(base / "demo", base / "jobs", dt.datetime(2026, 11, 4, 9, 0))
            self.assertTrue(docs["waiting"]["all"])
            self.assertTrue(docs["tabs"]["tabs"])
            Seeded.forget(str(base))

    def test_over_a_workspace_with_refusals(self):
        with tempfile.TemporaryDirectory() as d:
            ws, _, jobs = lc.workspace(Path(d))
            git_init(ws / "Zones" / "Work")
            now = dt.datetime.now().astimezone()
            rows = [now - dt.timedelta(hours=h) for h in (1, 30, 200)] + [now]
            for at, day in ((rows[1], "a"), (rows[0], "b")):
                write(ws / "Zones" / "Work" / (day + ".md"), "# %s\n" % day)
                when = (at + dt.timedelta(minutes=2)).isoformat()
                with mock.patch.dict(commit_all.__globals__["GIT_ENV"], {"GIT_COMMITTER_DATE": when, "GIT_AUTHOR_DATE": when}):
                    commit_all(ws / "Zones" / "Work", day)
            record = ws.joinpath(*garrick_lib.REFUSALS)
            write(record, "".join(json.dumps({"at": at.isoformat(timespec="seconds"), "zone": "Work", "repo": "zone", "kind": "link",
                                              "walled": True}) + "\n" for at in rows))
            self.assertEqual(2, len(garrick_lib.refusal_override_times(ws)))
            docs = self.held_the_same(ws, jobs, now.replace(tzinfo=None))
            self.assertEqual(2, len(docs["context"]["overrides"]), docs["context"].get("overrides"))
            Seeded.forget(os.path.realpath(d))


class OneModel(Fresh):
    def test_a_pass_builds_the_shared_model_once_and_never_with_the_graph(self):
        with tempfile.TemporaryDirectory() as d:
            ws, _, jobs = lc.workspace(Path(d))
            builder = self.builder(live.Builder, ws, jobs)
            status = builder.reads()
            view = status.view_reader(ws)
            asked = []
            real = view.build

            def build(root, scope=None, only=None, today=None):
                asked.append(None if only is None else set(only))
                return real(root, scope, only, today)
            with mock.patch.object(view, "build", build):
                for n in (1, 2):
                    del asked[:]
                    builder.passes += 1
                    builder.build("waiting")
                    builder.build("tabs")
                    self.assertEqual(1, len(asked), "pass %d: %s" % (n, asked))
                    self.assertIsNotNone(asked[0], "every part was asked for")
                    self.assertFalse({"graph", "wikis"} & asked[0])
            Seeded.forget(os.path.realpath(d))


def passes_after(watch, ws, jobs, change):
    """How many build passes begin after `change`, in a helper that is up and at rest."""
    read_end, write_end = os.pipe()
    threading.Thread(target=lambda: [None for _ in iter(lambda: os.read(read_end, 1 << 20), b"")], daemon=True).start()
    helper = live.Helper(live.Emitter(fd=write_end), live.Clock(lc.NOW), watch)
    helper.read_input = lambda: None
    helper.lines.put(("line", json.dumps({"type": "hello", "protocol": 1, "workspace": str(ws), "jobs": str(jobs)}).encode()))
    helper.lines.put(("line", json.dumps({"type": "inputs", "draws": ["menu"]}).encode()))
    helper.events.put(("input",))
    runner = threading.Thread(target=helper.run, daemon=True)
    runner.start()
    try:
        end = time.monotonic() + 30
        while len(helper.pass_starts) < 1 and time.monotonic() < end:
            time.sleep(0.05)
        was = -1
        while was != len(helper.pass_starts) and time.monotonic() < end:      # at rest: what the setup left in the file events has come
            was = len(helper.pass_starts)
            time.sleep(2.2)
        change()
        time.sleep(2.6)
        return len(helper.pass_starts) - was
    finally:
        helper.lines.put(("eof",))
        helper.events.put(("input",))
        runner.join(20)
        os.close(write_end)


@unittest.skipUnless(HAVE_GIT, "git is not installed")
class WhatStartsAPass(unittest.TestCase):
    watch = None

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.ws, self.home, self.jobs = lc.workspace(Path(self._tmp.name))
        env = mock.patch.dict(os.environ, {"GARRICK_JOBS_DIR": str(self.jobs), "HOME": str(self.home)})
        env.start()
        self.addCleanup(env.stop)
        self.zone = self.ws / "Zones" / "Work"
        git_init(self.zone)
        commit_all(self.zone, "start")
        git(self.zone, "branch", "side")
        (self.zone / ".git" / "fsmonitor--daemon" / "cookies").mkdir(parents=True)
        (self.zone / ".git" / "logs").mkdir(exist_ok=True)

    def after(self, change):
        return passes_after(self.watch, self.ws, self.jobs, change)

    def test_a_lock_a_cookie_a_log_and_the_apps_own_report_start_none(self):
        dot = self.zone / ".git"

        def change():
            lock = dot / "index.lock"
            lock.write_text("x")
            lock.unlink()
            cookie = dot / "fsmonitor--daemon" / "cookies" / "1-2"
            cookie.write_text("")
            cookie.unlink()
            (dot / "logs" / "HEAD").write_text("a line\n")
            (dot / "gc.pid").write_text("1")
            held = dot / "refs" / "heads" / "main.lock"
            held.write_text("x")
            held.unlink()
            for n in range(2):                          # the app's safe save: a file beside it, then the name
                beside = self.jobs / ("garrick-app-menu.json.sb-%d" % n)
                beside.write_text("{}")
                os.replace(beside, self.jobs / "garrick-app-menu.json")
        self.assertEqual(0, self.after(change))

    def test_a_commit_starts_one(self):
        self.assertGreater(self.after(lambda: commit_all(self.zone, "a commit with nothing in it")), 0)

    def test_a_branch_switch_starts_one(self):
        self.assertGreater(self.after(lambda: git(self.zone, "checkout", "-q", "side")), 0)

    def test_a_change_in_the_jobs_folder_starts_one(self):
        self.assertGreater(self.after(lambda: (self.jobs / "gr-x.log").write_text("ran\n")), 0)


class WhatStartsAPassPolled(WhatStartsAPass):
    watch = "poll"


@unittest.skipUnless(HAVE_GIT, "git is not installed")
class WhatGitTouches(unittest.TestCase):
    """The files a git command changes, each put to the rule: one of them at least counts."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.ws = Path(self._tmp.name).resolve() / "w"
        self.zone = self.ws / "Zones" / "Work"
        self.zone.mkdir(parents=True)
        self.rule = live.Classifier(self.ws, self.ws.parent / "jobs")
        git_init(self.zone)
        write(self.zone / "a.md", "a\n")
        commit_all(self.zone, "a")
        self.main = git(self.zone, "symbolic-ref", "--short", "HEAD").strip()
        git(self.zone, "checkout", "-q", "-b", "side")
        write(self.zone / "b.md", "b\n")
        commit_all(self.zone, "b")
        git(self.zone, "checkout", "-q", self.main)
        write(self.zone / "c.md", "c\n")
        commit_all(self.zone, "c")

    def counted(self, act):
        def stamps():
            return {str(p): (p.stat().st_mtime_ns, p.stat().st_size, p.stat().st_ino) for p in self.zone.rglob("*") if p.is_file()}
        was = stamps()
        act()
        now = stamps()
        changed = [p for p in set(was) | set(now) if was.get(p) != now.get(p)]
        return {str(Path(p).relative_to(self.zone)) for p in changed if ".git" in Path(p).relative_to(self.zone).parts[:-1] and self.rule.kinds(p)}

    def test_each_of_them_counts(self):
        me = ("-c", "user.name=Jo", "-c", "user.email=jo@example.com", "-c", "commit.gpgsign=false")
        self.assertTrue(self.counted(lambda: commit_all(self.zone, "empty")))
        self.assertIn(".git/HEAD", self.counted(lambda: git(self.zone, "checkout", "-q", "side")))
        self.assertTrue(self.counted(lambda: git(self.zone, *me, "rebase", "-q", self.main)))
        git(self.zone, "checkout", "-q", self.main)
        self.assertTrue(self.counted(lambda: git(self.zone, *me, "merge", "-q", "--no-ff", "-m", "both", "side")))
        self.assertIn(".git/packed-refs", self.counted(lambda: git(self.zone, "pack-refs", "--all")))
        self.assertTrue(self.counted(lambda: git(self.zone, "tag", "v1")))

    def test_a_worktree_is_seen_by_its_own_file_and_by_its_folder_in_the_repository(self):
        tree = self.ws / "Zones" / "Work" / "Tree"
        self.assertIn(".git/worktrees/Tree/HEAD", self.counted(lambda: git(self.zone, "worktree", "add", "-q", str(tree), "side")))
        self.assertTrue((tree / ".git").is_file())
        self.assertTrue(self.rule.kinds(str(tree / ".git")))                    # the file that says where its repository is
        self.assertIn(".git/worktrees/Tree/HEAD", self.counted(lambda: git(tree, "checkout", "-q", "--detach")))

    def test_the_paths_that_count_and_those_that_do_not(self):
        for rel in ("HEAD", "index", "packed-refs", "config", "modules/a/config", "refs/heads/main", "refs/heads/a/b", "refs/tags/v1", "refs", "worktrees/w/HEAD", "worktrees/w/index",
                    "modules/a/b/HEAD", "modules/a/refs/heads/main", "modules/a/modules/b/index"):
            self.assertTrue(self.rule.kinds(str(self.zone / ".git" / rel)), rel)
        for rel in ("index.lock", "HEAD.lock", "config.lock", "packed-refs.lock", "refs/heads/main.lock", "fsmonitor--daemon/cookies/1-0", "fsmonitor--daemon.ipc",
                    "logs/HEAD", "logs/refs/heads/main", "objects/ab/cd", "objects/pack/x.pack", "COMMIT_EDITMSG", "FETCH_HEAD", "gc.pid",
                    "worktrees/w/index.lock", "worktrees/w/logs/HEAD", "modules/a/objects/ab/cd", "modules/a/logs/HEAD"):
            self.assertEqual(set(), self.rule.kinds(str(self.zone / ".git" / rel)), rel)
        for rel in (".gitignore", "refs/note.md", "index", "a/HEAD"):           # a name of git's outside a .git folder is a file like any other
            self.assertTrue(self.rule.kinds(str(self.zone / rel)), rel)


if __name__ == "__main__":
    unittest.main()
