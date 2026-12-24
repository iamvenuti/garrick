"""The fetch job (#976): extras/jobs/fetch_job.py, with stand-in sources that are small Python scripts.

    cd tests && python3 -m unittest test_fetch_job

Invented names only: Acme Corp and Birch & Co.
"""

from __future__ import annotations

import importlib.util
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
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

import test_notes_mail  # noqa: E402
import test_update  # noqa: E402
from test_jobs import JOBS, REPO, agent  # noqa: E402

sys.path.insert(0, str(JOBS))
spec = importlib.util.spec_from_file_location("garrick_fetch_job", str(JOBS / "fetch_job.py"))
fj = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fj)

sys.path.insert(0, str(REPO / "template" / "System" / "tools"))
import view_status  # noqa: E402


def setUpModule():
    test_update.setUpModule()


def tearDownModule():
    test_update.tearDownModule()


def py(code: str) -> list:
    return [sys.executable, "-c", code]


def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()[:1] not in ("", "Z")


def gone(pid: int, wait: float = 10) -> bool:
    end = time.time() + wait
    while time.time() < end:
        if not alive(pid):
            return True
        time.sleep(0.05)
    return False


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        self.ws = self.tmp / "ws"
        (self.ws / "System").mkdir(parents=True)
        self.inbox = self.ws / "Inbox"
        self.inbox.mkdir()
        self.jobs = self.tmp / "jobs"
        self.env = dict(os.environ, HOME=str(self.tmp / "home"), GARRICK_JOBS_DIR=str(self.jobs), GARRICK_NOTIFY="0",
                        GARRICK_HARNESS="claude", PYTHONDONTWRITEBYTECODE="1")
        for k in ("GARRICK_JOB", "GARRICK_STARTED_BY", "GARRICK_ITEMS_FILE", "GARRICK_STEPS_FILE", "GARRICK_WORKSPACE"):
            self.env.pop(k, None)
        self.pids = []
        self.addCleanup(lambda: [os.kill(p, signal.SIGKILL) for p in self.pids if alive(p)])

    def sources(self, *entries):
        (self.ws / "System" / "fetch-sources.json").write_text(json.dumps({"sources": list(entries)}), encoding="utf-8")

    def good(self, name="good", n=2):
        return {"name": name, "title": "Mail, Work", "timeout": 30, "command": py(
            "open('Inbox/%s.eml','w').write('x'); print('SUBJECT: the Acme price'); print('ITEMS %d')" % (name, n))}

    def fetch(self, *args, limit=None):
        argv = [sys.executable, str(JOBS / "fetch_job.py"), "--workspace", str(self.ws), "--retry-after", "0"]
        if limit:
            argv += ["--limit", str(limit)]
        return subprocess.run(argv + list(args), env=self.env, capture_output=True, text=True, timeout=120)

    def job(self, *args):
        return subprocess.run([sys.executable, str(JOBS / "job.py"), "gr-fetch", "--cwd", str(self.ws), "--timeout", "60", "--",
                               sys.executable, str(JOBS / "fetch_job.py"), "--workspace", str(self.ws), "--retry-after", "0",
                               *args], env=self.env, capture_output=True, text=True, timeout=120)

    def beat(self, name="gr-fetch"):
        return json.loads((self.jobs / (name + ".heartbeat.json")).read_text())

    def state(self):
        return json.loads((self.jobs / fj.STATE).read_text())

    def all_kept_text(self):
        return "".join(p.read_text(errors="replace") for p in self.jobs.rglob("*") if p.is_file())


class TestThreeSources(Case):
    def test_one_failing_and_one_that_never_ends_do_not_stop_the_third_and_the_heartbeat_names_both(self):
        pid_file = self.tmp / "child.pid"
        hang = ("import subprocess,sys,time; p=subprocess.Popen([sys.executable,'-c','import time; time.sleep(600)']); "
                "open(%r,'a').write('%%d\\n' %% p.pid); time.sleep(600)" % str(pid_file))
        self.sources({"name": "hang", "title": "Recordings", "timeout": 5, "command": py(hang)},
                     {"name": "bad", "title": "Mail, Home", "timeout": 30, "command": py("print('Dana: secret'); raise SystemExit(3)")},
                     self.good())
        r = self.job("--limit", "40")
        self.pids += [int(x) for x in pid_file.read_text().split()]
        self.assertEqual(1, r.returncode, r.stdout + r.stderr)
        self.assertTrue((self.inbox / "good.eml").exists())
        hb = self.beat()
        steps = {s["step"]: s["exit"] for s in hb["steps"]}
        self.assertEqual({"Recordings": 124, "Mail, Home": 3, "Mail, Work": 0}, steps)
        self.assertEqual("Recordings timed out", hb["reason"])
        state = self.state()
        self.assertEqual(("timed out after 5 s", "exited with code 3", ""), tuple(state[n]["error"] for n in ("hang", "bad", "good")))
        self.assertEqual(2, state["good"]["items"])
        self.assertNotIn("last_ok", state["bad"])
        self.assertIn("last_ok", state["good"])
        self.assertEqual(2, len(self.pids), "each of the two was tried twice")
        for pid in self.pids:
            self.assertTrue(gone(pid), "a child of the source outlived its limit")
        for secret in ("secret", "the Acme price"):
            self.assertNotIn(secret, self.all_kept_text() + r.stdout + r.stderr)

    def test_stopping_the_job_ends_the_sources_group(self):
        pid_file = self.tmp / "child.pid"
        code = ("import subprocess,sys,time; p=subprocess.Popen([sys.executable,'-c','import time; time.sleep(600)']); "
                "open(%r,'w').write(str(p.pid)); time.sleep(600)" % str(pid_file))
        self.sources({"name": "hang", "timeout": 600, "command": py(code)})
        proc = subprocess.Popen([sys.executable, str(JOBS / "job.py"), "gr-fetch", "--cwd", str(self.ws), "--", sys.executable,
                                 str(JOBS / "fetch_job.py"), "--workspace", str(self.ws)], env=self.env,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(proc.wait)
        end = time.time() + 30
        while not (pid_file.exists() and pid_file.read_text()) and time.time() < end:
            time.sleep(0.05)
        child = int(pid_file.read_text())
        self.pids.append(child)
        proc.send_signal(signal.SIGTERM)
        proc.wait(timeout=30)
        self.assertTrue(gone(child), "the source's child outlived the stop")

    def test_the_second_try_can_answer(self):
        flag = self.tmp / "tried"
        self.sources({"name": "flaky", "command": py("import os,sys; f=%r; ok=os.path.exists(f); open(f,'w').close(); "
                                                      "print('ITEMS 1'); sys.exit(0 if ok else 1)" % str(flag))})
        r = self.fetch()
        self.assertEqual(0, r.returncode, r.stdout + r.stderr)
        self.assertEqual("", self.state()["flaky"]["error"])

    def test_an_answer_with_no_items_line_is_a_failure(self):
        self.sources({"name": "quiet", "command": py("print('done')")})
        self.assertEqual(1, self.fetch().returncode)
        self.assertEqual("answered without an ITEMS line", self.state()["quiet"]["error"])


class TestNothingNew(Case):
    def test_a_run_with_nothing_new_calls_no_assistant(self):
        calls = self.tmp / "calls"
        stub = self.tmp / "bin" / "claude"
        stub.parent.mkdir()
        stub.write_text("#!/bin/sh\necho called >> %s\n" % calls)
        stub.chmod(0o755)
        self.env.update(PATH="%s:%s" % (stub.parent, self.env["PATH"]), GARRICK_CLAUDE=str(stub))
        self.sources(self.good(n=0))
        r = self.job()
        self.assertEqual(0, r.returncode, r.stdout + r.stderr)
        self.assertFalse(calls.exists())
        self.assertEqual(0, self.beat()["items"])
        self.assertFalse((self.jobs / "ledger.jsonl").exists())


class TestTheFile(Case):
    def test_an_unknown_name_after_only_is_a_usage_error_and_runs_nothing(self):
        self.sources(self.good())
        r = self.fetch("--only", "good", "--only", "nope")
        self.assertEqual(agent.EXIT_USAGE, r.returncode)
        self.assertFalse((self.inbox / "good.eml").exists())
        self.assertIn("nope", r.stderr)

    def test_only_runs_that_source_alone_and_keeps_the_others_results(self):
        self.sources(self.good("one"), self.good("two"))
        self.assertEqual(0, self.fetch().returncode)
        (self.inbox / "one.eml").unlink()
        (self.inbox / "two.eml").unlink()
        self.assertEqual(0, self.fetch("--only", "two").returncode)
        self.assertEqual(["two.eml"], sorted(p.name for p in self.inbox.iterdir()))
        self.assertEqual({"one", "two"}, set(self.state()))

    def test_no_file_says_how_to_make_one_and_is_no_failure(self):
        r = self.job()
        self.assertEqual(0, r.returncode, r.stdout + r.stderr)
        self.assertIn("fetch-sources.json", (self.jobs / "gr-fetch.log").read_text())

    def test_a_broken_file_names_the_fault_and_never_what_is_in_it(self):
        (self.ws / "System" / "fetch-sources.json").write_text('{"sources": [{"command": ["hunter2"}]}')
        r = self.fetch()
        self.assertEqual(1, r.returncode)
        self.assertIn("not JSON at line 1", r.stderr)
        self.assertNotIn("hunter2", r.stdout + r.stderr)

    def test_a_source_with_a_fault_does_not_stop_the_others(self):
        self.sources({"name": "Bad Name", "command": ["x"]}, {"name": "shell", "command": "rm -rf /"},
                     {"name": "slow", "timeout": 100000, "command": ["x"]}, {"name": "good", "command": self.good()["command"]},
                     {"name": "good", "command": ["x"]})
        r = self.fetch()
        self.assertEqual(1, r.returncode)
        self.assertTrue((self.inbox / "good.eml").exists())
        self.assertNotIn("rm -rf", r.stdout + r.stderr)
        state = self.state()
        self.assertEqual("", state["good"]["error"])
        self.assertIn("list", state["shell"]["error"])
        self.assertIn("timeout", state["slow"]["error"])
        self.assertIn("another source", state["source-5"]["error"])
        self.assertIn("name", state["source-1"]["error"])

    def test_a_tilde_is_expanded_and_no_shell_reads_the_words(self):
        (self.tmp / "home").mkdir()
        (self.tmp / "home" / "s.py").write_text("import sys; open('Inbox/args.txt','w').write(' '.join(sys.argv[1:])); print('ITEMS 0')")
        self.sources({"name": "s", "command": [sys.executable, "~/s.py", "$HOME;ls"]})
        with mock.patch.dict(os.environ, {"HOME": str(self.tmp / "home")}):
            self.assertEqual(0, self.fetch().returncode)
        self.assertEqual("$HOME;ls", (self.inbox / "args.txt").read_text())

    def test_an_update_leaves_the_users_file_as_it_was(self):
        self.assertFalse(list((REPO / "template").rglob("fetch-sources.json")) + list((REPO / "extras").rglob("fetch-sources.json")))
        self.assertNotIn("fetch-sources.json", (REPO / "release-hashes.json").read_text())


class TestTheUpdate(test_update.ExtrasCase):
    def test_an_update_leaves_the_users_sources_file_as_it_was(self):
        self.install_extra("jobs")
        path = self.root / "System" / "fetch-sources.json"
        path.write_text('{"sources": []}\n')
        self.commit(self.root, "my sources")
        was = path.read_bytes()
        planned = self.plan()
        listed = planned["current"] + [x for found in planned["actions"].values() for x in found]
        self.assertFalse([x for x in listed if "fetch-sources" in str(x)])
        self.apply()
        self.assertEqual(was, path.read_bytes())


class TestStartedByFetch(Case):
    def test_a_job_a_source_starts_is_listed_as_started_by_fetch(self):
        inner = "%r" % str(JOBS / "job.py")
        self.sources({"name": "rec", "command": py(
            "import subprocess,sys; subprocess.run([sys.executable, %s, 'check-recording', '--detach', '--', sys.executable, "
            "'-c', 'import os; open(\"by.txt\",\"w\").write(os.environ.get(\"GARRICK_STARTED_BY\",\"\"))']); print('ITEMS 1')" % inner)})
        r = self.job()
        self.assertEqual(0, r.returncode, r.stdout + r.stderr)
        end = time.time() + 30
        while not (self.jobs / "check-recording.heartbeat.json").exists() and time.time() < end:
            time.sleep(0.05)
        self.assertEqual("fetch", self.beat("check-recording")["started_by"])
        self.assertEqual("fetch", (self.ws / "by.txt").read_text())
        self.assertNotIn("started_by", self.beat())
        with mock.patch.dict(os.environ, self.env):
            rows = view_status.judged(self.jobs, __import__("datetime").datetime.now(), {}, lambda lock, at: False)
        words = {r["name"]: r["words"] for r in rows}
        self.assertEqual("started by fetch", words["check-recording"])

    def test_a_job_started_any_other_way_is_not(self):
        r = subprocess.run([sys.executable, str(JOBS / "job.py"), "mine", "--cwd", str(self.ws), "--", sys.executable, "-c", "pass"],
                           env=self.env, capture_output=True, text=True)
        self.assertEqual(0, r.returncode)
        self.assertNotIn("started_by", self.beat("mine"))

    def test_the_ledger_line_of_its_call_says_so(self):
        with mock.patch.dict(os.environ, {"GARRICK_STARTED_BY": "fetch"}):
            self.assertEqual("fetch", agent.ledger_entry(0.0, "check-recording", "sonnet", {}, 1.0, 0)["by"])
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("GARRICK_STARTED_BY", None)
            self.assertNotIn("by", agent.ledger_entry(0.0, "x", "sonnet", {}, 1.0, 0))


class TestNotesByMailAsASource(test_notes_mail.NotesMailCase):
    """notes_mail.py run as a source of the fetch job, against its stand-in IMAP server on loopback: the count reaches the state
    file, and no address and no subject of a mail reaches anything the job keeps."""

    def test_the_count_is_kept_and_no_address_or_subject_is(self):
        server = self.server((test_notes_mail.mail(), "\\Sent"))
        wrapper = Path(self.config).parent / "run_notes.py"
        wrapper.write_text(
            "import imaplib, sys\n"
            "sys.dont_write_bytecode = True\n"
            "sys.path.insert(0, %r)\n"
            "import notes_mail\n"
            "factory = lambda host, port, ssl_context=None: imaplib.IMAP4('127.0.0.1', %d)\n"
            "sys.exit(notes_mail.main(sys.argv[1:], factory, lambda: %r))\n"
            % (str(REPO / "extras" / "fetch"), server.server_address[1], test_notes_mail.PASSWORD), encoding="utf-8")
        (self.root / "System" / "fetch-sources.json").write_text(json.dumps({"sources": [
            {"name": "notes", "title": "Notes by mail", "timeout": 60,
             "command": [sys.executable, str(wrapper), "--config", str(self.config), "--workspace", str(self.root)]}]}))
        jobs = Path(self.config).parent / "jobs"
        env = dict(os.environ, GARRICK_JOBS_DIR=str(jobs), GARRICK_NOTIFY="0", PYTHONDONTWRITEBYTECODE="1")
        r = subprocess.run([sys.executable, str(JOBS / "job.py"), "gr-fetch", "--cwd", str(self.root), "--", sys.executable,
                            str(JOBS / "fetch_job.py"), "--workspace", str(self.root), "--retry-after", "0"],
                           env=env, capture_output=True, text=True, timeout=120)
        kept = "".join(p.read_text(errors="replace") for p in jobs.rglob("*") if p.is_file()) + r.stdout + r.stderr
        self.assertEqual(0, r.returncode, kept)
        self.assertEqual(1, json.loads((jobs / fj.STATE).read_text())["notes"]["items"], kept)
        for secret in (test_notes_mail.OWNER, test_notes_mail.BOX, "Acme, pricing", test_notes_mail.MARK,
                       test_notes_mail.PASSWORD):
            self.assertNotIn(secret, kept)


class TestThePlist(unittest.TestCase):
    def test_it_runs_hourly_and_the_runs_limit_is_under_the_watchdogs(self):
        plist = plistlib.loads((JOBS / "launchd" / "garrick.gr-fetch.plist").read_bytes())
        args = plist["ProgramArguments"]
        self.assertEqual(3600, plist["StartInterval"])
        self.assertNotIn("--only", args)
        self.assertNotIn("--agent", args)
        self.assertLessEqual(fj.LIMIT + 300, int(args[args.index("--timeout") + 1]))
        self.assertEqual("Fetch", plist["EnvironmentVariables"]["GARRICK_JOB_TITLE"])


if __name__ == "__main__":
    unittest.main()
