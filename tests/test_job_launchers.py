"""Each job Garrick ships starts through a launcher named after it, so Login Items says Garrick and which job (#995).

    cd tests && python3 -m unittest test_job_launchers

Nothing here loads a job or asks launchd anything.
"""

from __future__ import annotations

import io
import json
import os
import plistlib
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path

sys.dont_write_bytecode = True

from test_notes import REPO  # noqa: E402

os.environ.setdefault("GARRICK_INSTALL_APP", "off")   # no run from here builds the app (test_install_app.py)

JOBS = REPO / "extras" / "jobs"
LAUNCHERS = JOBS / "launchers"
TOOLS = REPO / "template" / "System" / "tools"
for folder in (JOBS, TOOLS, REPO / "extras" / "status"):
    sys.path.insert(0, str(folder))


def load(name, path):
    import importlib.util
    spec = importlib.util.spec_from_file_location(name, str(path))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def shipped():
    """{job: its plist as shipped} of every plist Garrick ships."""
    return {p.name[len("garrick."):-len(".plist")]: plistlib.loads(p.read_bytes())
            for p in sorted((JOBS / "launchd").glob("garrick.*.plist"))}


def title_of(job, plist):
    """The title the Status list gives the job (#992): the one source the launchers' names come from."""
    status = load("garrick_launchers_status", TOOLS / "view_status.py")
    return status.job_title(job, {}, plist.get("EnvironmentVariables", {}))


class TestTheNames(unittest.TestCase):
    def test_every_shipped_plist_starts_a_launcher_named_after_its_job(self):
        jobs = shipped()
        self.assertEqual(9, len(jobs))
        names = []
        for job, plist in jobs.items():
            with self.subTest(job):
                first = plist["ProgramArguments"][0]
                name = "Garrick " + title_of(job, plist)
                self.assertEqual(name, first.rsplit("/", 1)[-1])
                home = "/Users/<you>/garrick/extras/" if job == "gr-telegram" else "/Users/<you>/Garrick/System/"
                self.assertEqual(home + "jobs/launchers/" + name, first)
                names.append(name)
        self.assertEqual(len(names), len(set(names)), "two jobs share a name")
        self.assertEqual(sorted(names), sorted(p.name for p in LAUNCHERS.iterdir()), "a launcher with no job, or a job with none")

    def test_the_page_lists_every_name(self):
        page = (REPO / "docs" / "extras" / "scheduled-jobs.md").read_text(encoding="utf-8")
        for p in LAUNCHERS.iterdir():
            self.assertIn("*%s*" % p.name, page)

    def test_every_launcher_is_executable_and_the_same_program(self):
        texts = set()
        for p in LAUNCHERS.iterdir():
            self.assertTrue(os.access(str(p), os.X_OK), p.name)
            texts.add(p.read_bytes())
        self.assertEqual(1, len(texts))
        self.assertIn(b'\nexec /usr/bin/python3 "$@"\n', texts.pop())


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()


@unittest.skipUnless(os.path.exists("/usr/bin/python3"), "needs /usr/bin/python3")
class TestTheLauncherPassesTheJobOn(Case):
    """In a workspace that is not ~/Garrick, at a path with a space."""

    def setUp(self):
        super().setUp()
        self.ws = self.base / "My Work space"
        shutil.copytree(str(JOBS), str(self.ws / "System" / "jobs"), ignore=shutil.ignore_patterns("__pycache__"))
        self.launcher = str(self.ws / "System" / "jobs" / "launchers" / "Garrick Backup")
        self.jobs = self.base / "logs"
        self.env = {"PATH": "/usr/bin:/bin", "HOME": str(self.base), "GARRICK_JOBS_DIR": str(self.jobs), "GARRICK_NOTIFY_CMD": "true",
                    "ANSWER": "a b"}

    def job(self, code):
        return [self.launcher, str(self.ws / "System" / "jobs" / "job.py"), "gr-backup", "--cwd", str(self.ws), "--",
                sys.executable, "-c", code]

    def test_the_job_runs_as_before_with_its_exit_status_and_environment(self):
        r = subprocess.run(self.job("import os, sys; print(os.environ['ANSWER'], os.getcwd()); sys.exit(7)"), env=self.env,
                           capture_output=True, text=True, timeout=120, cwd=str(self.base))
        self.assertEqual(7, r.returncode, r.stderr)
        self.assertEqual(7, json.loads((self.jobs / "gr-backup.heartbeat.json").read_text())["exit"])
        self.assertIn("a b %s" % self.ws, (self.jobs / "gr-backup.log").read_text())

    def test_the_launcher_adds_nothing_to_the_environment(self):
        """Run from an environment as bare as launchd's. SHLVL is left out: the shell that runs the launcher sets it."""
        code = "import json, os; print(json.dumps(dict(os.environ)))"
        seen = []
        for first in ([self.launcher], ["/usr/bin/python3"]):
            r = subprocess.run(first + ["-c", code], env={"A": "1"}, cwd="/", capture_output=True, text=True, timeout=120)
            self.assertEqual(0, r.returncode, r.stderr)
            found = json.loads(r.stdout)
            found.pop("SHLVL", None)
            seen.append(found)
        self.assertEqual(seen[1], seen[0])

    def test_the_process_is_the_jobs_own_so_a_signal_reaches_it(self):
        """exec: launchd's pid is the program's, which KeepAlive and the restart of an update rest on."""
        out = self.base / "pid"
        code = "import os, sys, time; open(sys.argv[1], 'w').write(str(os.getpid())); time.sleep(60)"
        p = subprocess.Popen([self.launcher, "-c", code, str(out)], env=self.env)
        self.addCleanup(lambda: p.poll() is None and p.kill())
        until = time.time() + 60
        while not (out.is_file() and out.read_text()) and time.time() < until:
            time.sleep(0.05)
        inner = int(out.read_text())
        self.assertEqual(p.pid, inner)
        p.send_signal(signal.SIGTERM)
        self.assertEqual(-signal.SIGTERM, p.wait(30))

    def test_a_stopped_job_says_so_as_before(self):
        p = subprocess.Popen(self.job("import time; time.sleep(60)"), env=self.env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(lambda: p.poll() is None and p.kill())
        until = time.time() + 60
        while not (self.jobs / "gr-backup.lock").exists() and time.time() < until:
            time.sleep(0.05)
        time.sleep(0.5)
        p.send_signal(signal.SIGTERM)
        self.assertEqual(143, p.wait(30))


class TestEveryReaderOfAPlist(Case):
    """Each reader finds the job behind a plist that starts a launcher, and behind one that starts Python."""

    def plists(self):
        folder = self.base / "Library" / "LaunchAgents"
        folder.mkdir(parents=True, exist_ok=True)
        ws = self.base / "Work space"
        (ws / "System" / "jobs").mkdir(parents=True, exist_ok=True)
        for job, plist in shipped().items():
            if job == "gr-telegram":
                continue
            text = plistlib.dumps(plist).replace(b"/Users/&lt;you&gt;/Garrick", str(ws).encode())
            with_launcher = plistlib.loads(text)
            self.assertIn("launchers", with_launcher["ProgramArguments"][0])
            plain = dict(with_launcher, ProgramArguments=["/usr/bin/python3"] + with_launcher["ProgramArguments"][1:])
            yield job, ws, {"launcher": with_launcher, "python": plain}

    def test_status_run_now_check_and_the_scripts_check(self):
        view = load("garrick_launchers_view_jobs", TOOLS / "view_jobs.py")
        page = load("garrick_launchers_page_action", REPO / "extras" / "status" / "page_action.py")
        jobpy = load("garrick_launchers_job", JOBS / "job.py")
        for job, ws, both in self.plists():
            for kind, plist in both.items():
                with self.subTest(job=job, kind=kind):
                    folder = self.base / kind / job / "Library" / "LaunchAgents"
                    folder.mkdir(parents=True)
                    path = folder / ("garrick.%s.plist" % job)
                    path.write_bytes(plistlib.dumps(plist))
                    found = view.agents(folder)[job]
                    self.assertEqual("garrick." + job, found["label"])
                    self.assertEqual("garrick." + job, page.job_label(job, folder))
                    self.assertEqual([], jobpy.direct_calls(path))
                    r = subprocess.run([sys.executable, "-c", CHECK_PROBE, str(TOOLS)], capture_output=True, text=True,
                                       env=dict(os.environ, HOME=str(folder.parent.parent), PATH="%s:/usr/bin:/bin" % self.stand_in()))
                    self.assertIn("garrick." + job, r.stdout, r.stderr)

    def test_the_scripts_check_follows_a_launcher_to_the_script(self):
        script = self.base / "mine.py"
        script.write_text("claude -p hello\n")
        jobpy = load("garrick_launchers_job2", JOBS / "job.py")
        path = self.base / "a.plist"
        path.write_bytes(plistlib.dumps({"ProgramArguments": [str(LAUNCHERS / "Garrick Backup"), str(JOBS / "job.py"), "x", "--",
                                                              "/usr/bin/python3", str(script)]}))
        self.assertEqual(1, len(jobpy.direct_calls(path)))

    def stand_in(self):
        """A launchctl that lists one job of every name, never the Mac's own."""
        folder = self.base / "bin"
        folder.mkdir(exist_ok=True)
        tool = folder / "launchctl"
        rows = "".join("1\\t0\\tgarrick.%s\\n" % job for job in shipped())
        tool.write_text("#!/bin/sh\nprintf 'PID\\tStatus\\tLabel\\n%s'\n" % rows)
        tool.chmod(0o755)
        return str(folder)


CHECK_PROBE = """
import sys
sys.path.insert(0, sys.argv[1])
import check
print(check.launchd_labels())
"""


class TestTheDownloadKeepsThemExecutable(Case):
    """A ZIP made by git archive, as garrick.zip is, unpacked the way release.py unpacks it, then installed."""

    @unittest.skipUnless((REPO / ".git").exists(), "needs a git checkout")
    def test_from_the_zip_into_a_workspace(self):
        data = subprocess.run(["git", "-C", str(REPO), "archive", "--format=zip", "--prefix=garrick/", "HEAD"],
                              capture_output=True, check=True).stdout
        release = load("garrick_launchers_release", TOOLS / "release.py")
        top = release.unpack(data, self.base / "unzipped folder")
        names = sorted(p.name for p in LAUNCHERS.iterdir())
        self.assertEqual(names, sorted(p.name for p in (top / "extras" / "jobs" / "launchers").iterdir()))
        for name in names:
            self.assertTrue(os.access(str(top / "extras" / "jobs" / "launchers" / name), os.X_OK), name)
        install = load("garrick_launchers_install", top / "install.py")
        writer_root = self.base / "Another name"
        writer_root.mkdir()
        writer = install.Writer(writer_root)
        self.assertTrue(install.put_extra(writer, writer_root, "jobs"))
        for name in names:
            self.assertTrue(os.access(str(writer_root / "System" / "jobs" / "launchers" / name), os.X_OK), name)


if __name__ == "__main__":
    unittest.main()
