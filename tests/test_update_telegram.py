"""What an update does about the Telegram service (#1008): one that runs, for this workspace, restarts when a file it loads was replaced,
after the request it is working on; one that is off, stopped, not installed or another workspace's is left as it is.

    cd tests && python3 -m unittest test_update_telegram

A stand-in `launchctl` starts and stops a program for real and writes down how it was called. Nothing here reaches this Mac's launchd.
"""

from __future__ import annotations

import json
import os
os.environ["GARRICK_NO_OUTSIDE"] = "1"   # no install or update started here reaches this Mac's home (H1)
import plistlib
import shutil
import signal
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

import test_update as tu  # noqa: E402
from test_update import tearDownModule  # noqa: E402,F401  M1: checks and removes the shared master on Python 3.9 too

update = tu.update
REPO = tu.REPO
LABEL = "garrick.gr-telegram"
MODULE = "System/status/hold.py"
OLD_LINE = "# of an older Garrick\n"

LAUNCHCTL = r'''#!%(python)s
"""launchctl for one job: print, kickstart and nothing else."""
import json, os, signal, subprocess, sys, time
here = os.path.dirname(os.path.abspath(__file__))
job = os.path.join(here, "job.json")
with open(os.path.join(here, "calls.log"), "a") as f:
    f.write("%%.3f %%s\n" %% (time.time(), " ".join(sys.argv[1:])))
def held():
    try:
        with open(job) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None
def alive(pid):
    r = subprocess.run(["/bin/ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True)
    return r.returncode == 0 and not r.stdout.strip().startswith("Z")
def start():
    p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)"], stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    with open(job, "w") as f:
        json.dump({"pid": p.pid}, f)
    with open(os.path.join(here, "started.log"), "a") as f:
        f.write("%%d\n" %% p.pid)
def stop(pid):
    if alive(pid):
        os.kill(pid, signal.SIGKILL)
        for _ in range(100):
            if not alive(pid):
                break
            time.sleep(0.05)
verb, now = sys.argv[1], held()
if verb == "start":
    start()
elif verb == "print":
    if os.path.exists(os.path.join(here, "mute")):
        sys.exit(5)
    if now is None:
        sys.exit(113)
    if alive(now["pid"]):
        print("\tstate = running\n\tpid = %%d" %% now["pid"])
    else:
        print("\tstate = not running")
elif verb == "kickstart":
    if os.path.exists(os.path.join(here, "refuse")):
        sys.exit(1)
    if now:
        stop(now["pid"])
    start()
    if os.path.exists(os.path.join(here, "dies")):
        time.sleep(0.1)
        stop(held()["pid"])
else:
    sys.exit(64)
'''


class Case(tu.Case):
    """An installed workspace, a Garrick download of its own for the service to run from, and a plist and config that name both."""

    def setUp(self):
        super().setUp()
        self.bin, self.jobs, self.download = self.base / "lc", self.base / "jobs", self.base / "dl load"
        self.bin.mkdir()
        self.jobs.mkdir()
        ctl = self.bin / "launchctl"
        ctl.write_text(LAUNCHCTL % {"python": sys.executable})
        ctl.chmod(0o755)
        more = mock.patch.dict(os.environ, {"GARRICK_LAUNCHCTL": str(ctl)})
        more.start()
        self.addCleanup(more.stop)
        for name, value in (("TELEGRAM_SETTLE", 0.3), ("TELEGRAM_WAIT", 20), ("TELEGRAM_UP", 3)):
            patch = mock.patch.object(update, name, value, create=True)
            patch.start()
            self.addCleanup(patch.stop)
        self.receiver = self.download / "extras" / "fetch" / "telegram_receiver.py"
        self.receiver.parent.mkdir(parents=True)
        shutil.copy2(str(REPO / "extras" / "fetch" / "telegram_receiver.py"), str(self.receiver))
        self.config = self.base / "home" / "telegram.json"
        self.write_config(self.root)
        self.write_plist()

    def tearDown(self):
        for pid in self.lines("started.log"):
            try:
                os.kill(int(pid), signal.SIGKILL)
            except (OSError, ValueError):
                pass
        super().tearDown()

    def write_config(self, workspace):
        self.config.write_text(json.dumps({"workspace": str(workspace), "chat_id": 7}))

    def write_plist(self, label=LABEL, program=("/usr/bin/python3",)):
        folder = self.base / "home" / "Library" / "LaunchAgents"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / (label + ".plist")).write_bytes(plistlib.dumps({
            "Label": label, "ProgramArguments": list(program) + [str(self.receiver), "run", "--config", str(self.config)],
            "EnvironmentVariables": {"GARRICK_JOBS_DIR": str(self.jobs)}, "KeepAlive": True, "RunAtLoad": True}))

    def lines(self, name):
        try:
            return (self.bin / name).read_text().splitlines()
        except OSError:
            return []

    def start(self):
        """The service, running since a moment after its download was written."""
        time.sleep(1.1)          # ps tells a process's age in whole seconds
        update.subprocess.run([str(self.bin / "launchctl"), "start"], check=True)
        (self.bin / "calls.log").write_text("")
        return self.pid()

    def pid(self):
        try:
            return json.loads((self.bin / "job.json").read_text())["pid"]
        except (OSError, ValueError):
            return None

    def verbs(self):
        return [line.split()[1] for line in self.lines("calls.log")]

    def request(self, state):
        (self.jobs / "telegram-state.json").write_text(json.dumps({"messages": {"1": {"state": state}}}))

    def older(self, path=MODULE):
        self.as_if_older(path, (self.root / path).read_text() + OLD_LINE)

    def said(self, result):
        return [line for line in result["then"] if "Telegram" in line]

    def short(self, result):
        return update.short_report(self.plan(), result)


class TestARunningServiceRestarts(Case):
    def restarted(self, before, result):
        self.assertEqual(["Telegram: the service restarted."], self.said(result))
        self.assertNotEqual(before, self.pid(), "the service was not restarted")
        self.assertIn("kickstart", self.verbs())

    def test_a_replaced_module_restarts_it(self):
        before = self.start()
        self.older()
        result = self.apply()
        self.assertIn(MODULE, result["done"]["replace"])
        self.restarted(before, result)

    def test_the_intake_script_counts(self):
        before = self.start()
        self.older("System/skills/intake/intake.py")
        self.restarted(before, self.apply())

    def test_a_receiver_written_since_it_started_counts(self):
        """A clone brought up to date in place: the workspace has nothing new, the running program is the old one."""
        before = self.start()
        time.sleep(1.1)
        self.receiver.write_bytes(self.receiver.read_bytes())
        self.restarted(before, self.apply())

    def test_the_report_says_it_first_and_touches_nothing(self):
        before = self.start()
        self.older()
        steps = [w for w, _ in update.next_steps(self.root, self.plan()) if "Telegram" in w]
        self.assertEqual(1, len(steps), steps)
        self.assertIn("Restart the Telegram service", steps[0])
        self.assertIn("at most 0 minutes", steps[0])
        self.assertEqual(before, self.pid())
        self.assertEqual({"print"}, set(self.verbs()))

    def test_a_label_of_its_own_and_a_launcher_before_python(self):
        (self.base / "home" / "Library" / "LaunchAgents" / (LABEL + ".plist")).unlink()
        self.write_plist("me.bot", ("/somewhere/Garrick Telegram",))
        self.start()
        self.older()
        self.apply()
        self.assertIn("kickstart -k gui/%d/me.bot" % os.getuid(), " ".join(self.lines("calls.log")))

    def test_it_waits_for_a_request_that_runs(self):
        for state in ("received", "queued", "running"):
            with self.subTest(state):
                self.start()
                self.request(state)
                self.older()
                done = []
                timer = threading.Timer(1.5, lambda: (done.append(time.time()), self.request("completed")))
                timer.start()
                self.apply()
                timer.join()
                kicked = [float(l.split()[0]) for l in self.lines("calls.log") if "kickstart" in l]
                self.assertEqual(1, len(kicked), kicked)
                self.assertGreaterEqual(kicked[0], done[0], "restarted while the request was under way")

    def test_a_question_that_waits_for_you_is_not_waited_for(self):
        before = self.start()
        self.request("waiting")
        self.older()
        self.restarted(before, self.apply())


class TestAServiceThatCannotRestart(Case):
    def left(self, before, why):
        self.older()
        result = self.apply()
        [said] = self.said(result)
        self.assertIn("the service did not restart", said)
        self.assertIn(why, said)
        self.assertIn("launchctl kickstart -k gui/$(id -u)/" + LABEL, said)
        short = self.short(result)
        self.assertFalse(short["good"])
        self.assertIn(update.NEED_TELEGRAM, [n["say"] for n in short["needs"]])
        self.assertTrue(result["stamped"])
        return result

    def test_a_request_that_does_not_end(self):
        before = self.start()
        self.request("running")
        with mock.patch.object(update, "TELEGRAM_WAIT", 1):
            self.left(before, "a request was still under way")
        self.assertEqual(before, self.pid())
        self.assertNotIn("kickstart", self.verbs())

    def test_a_record_that_cannot_be_read_counts_as_busy(self):
        before = self.start()
        (self.jobs / "telegram-state.json").write_text("{not json")
        with mock.patch.object(update, "TELEGRAM_WAIT", 1):
            self.left(before, "a request was still under way")
        self.assertEqual(before, self.pid())

    def test_launchctl_refuses(self):
        before = self.start()
        (self.bin / "refuse").write_text("")
        self.left(before, "launchctl did not restart it")

    def test_one_that_does_not_stay_up(self):
        before = self.start()
        (self.bin / "dies").write_text("")
        with mock.patch.object(update, "TELEGRAM_SETTLE", 0.5):
            self.older()
            result = self.apply()
        [said] = self.said(result)
        self.assertIn("did not", said)
        self.assertFalse(self.short(result)["good"])
        self.assertNotEqual(before, self.pid())

    def test_an_update_run_by_the_service_itself(self):
        before = self.start()
        with mock.patch.object(update, "started_by", return_value=True):
            self.left(before, "this update runs inside it")
        self.assertEqual(before, self.pid())

    def test_the_next_update_restarts_one_that_did_not(self):
        """M4: nothing is left to write, and the running service is still older than the files it loads."""
        before = self.start()
        time.sleep(1.1)          # so that what the update writes is newer than the service by the clock ps reads
        (self.bin / "refuse").write_text("")
        self.left(before, "launchctl did not restart it")
        (self.bin / "refuse").unlink()
        result = self.apply()
        self.assertNotIn(MODULE, result["done"].get("replace", []))
        self.assertEqual(["Telegram: the service restarted."], self.said(result))
        self.assertNotEqual(before, self.pid())

    def test_the_next_update_after_a_merge_restarts_it(self):
        before = self.start()
        self.older()
        other = "System/status/channel_state.py"
        text = (self.root / other).read_text()
        self.as_if_older(other, text + OLD_LINE, user_text=text + "# mine\n")
        self.apply()
        self.assertEqual(before, self.pid())
        time.sleep(1.1)
        (self.root / other).write_text(text)          # the user merges it
        self.commit(self.root, "merged")
        result = self.apply()
        self.assertEqual(["Telegram: the service restarted."], self.said(result))
        self.assertNotEqual(before, self.pid())

    def test_another_download_is_not_called_older(self):
        self.assertIn("another Garrick download", update.NEED_TELEGRAM_OLD)
        self.assertNotIn("older", update.NEED_TELEGRAM_OLD)

    def test_launchctl_does_not_say(self):
        self.start()
        (self.bin / "mute").write_text("")
        self.older()
        result = self.apply()
        [said] = self.said(result)
        self.assertIn("could not tell whether its service runs", said)
        self.assertFalse(self.short(result)["good"])

    def test_a_file_it_loads_waits_to_be_merged(self):
        before = self.start()
        self.older()
        other = "System/status/channel_state.py"
        text = (self.root / other).read_text()
        self.as_if_older(other, text + OLD_LINE, user_text=text + "# mine\n")
        result = self.apply()
        [said] = self.said(result)
        self.assertIn("not every file it loads is new yet", said)
        self.assertIn(other, said)
        self.assertEqual(before, self.pid())


class TestAServiceThatStaysAsItIs(Case):
    def unchanged(self, before):
        self.older()
        result = self.apply()
        self.assertIn(MODULE, result["done"]["replace"])
        self.assertEqual([], self.said(result))
        self.assertEqual(before, self.pid())
        self.assertNotIn("kickstart", self.verbs())

    def test_off(self):
        self.unchanged(None)

    def test_stopped(self):
        before = self.start()
        os.kill(before, signal.SIGKILL)
        self.unchanged(before)

    def test_another_workspaces(self):
        before = self.start()
        self.write_config(self.base / "other")
        self.unchanged(before)
        self.assertEqual(set(), set(self.verbs()) - {"print"})          # read, never touched

    def test_not_installed(self):
        (self.base / "home" / "Library" / "LaunchAgents" / (LABEL + ".plist")).unlink()
        self.unchanged(None)
        self.assertEqual(set(), set(self.verbs()) - {"print"})

    def test_nothing_it_loads_changed(self):
        before = self.start()
        self.as_if_older("System/rules.md", "# Older rules\n")
        result = self.apply()
        self.assertEqual([], self.said(result))
        self.assertEqual(before, self.pid())

    def test_a_fake_home_with_no_stand_in_never_asks_launchd(self):
        self.start()
        self.older()
        with mock.patch.dict(os.environ), mock.patch.object(update, "launchctl_run", side_effect=AssertionError("asked")):
            del os.environ["GARRICK_LAUNCHCTL"]
            self.assertEqual([], self.said(self.apply()))


class TestAnOlderReceiver(Case):
    def test_it_is_said_and_the_new_modules_are_still_loaded(self):
        self.receiver.write_text(self.receiver.read_text() + OLD_LINE)
        before = self.start()
        self.older()
        result = self.apply()
        said = self.said(result)
        self.assertEqual(2, len(said), said)
        self.assertIn(str(self.download), said[0])
        self.assertIn("not the same as this Garrick's", said[0])
        self.assertEqual("Telegram: the service restarted.", said[1])
        self.assertNotEqual(before, self.pid())
        short = self.short(result)
        self.assertFalse(short["good"])
        self.assertIn(update.NEED_TELEGRAM_OLD, [n["say"] for n in short["needs"]])


# Run in a process of its own, with a hook that writes down every source file the receiver opens: it loads the workspace's modules the
# receiver's own way, then puts a note, a question and an assistant's turn through it.
PROBE = r'''
import importlib.util, json, sys, time
from pathlib import Path
opened = set()
sys.addaudithook(lambda event, args: opened.add(str(args[0])) if event == "open" and str(args[0]).endswith(".py") else None)
repo, ws, extra = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
sys.path.insert(0, str(repo / "tests"))
from test_telegram import FakeApi
spec = importlib.util.spec_from_file_location("probe_receiver", str(repo / "extras" / "fetch" / "telegram_receiver.py"))
rcv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rcv)
mods = rcv.load_modules(ws)
api = FakeApi()
def runner(cmd, tier, cwd, env):
    return 0, {"text": "Fine.", "session_id": "s", "usage": {"input_tokens": 1}}
rx = rcv.Receiver(ws, mods["telegram_delivery"].Bot("1:x", api.url), 4242, mods, runner, time.time, lambda s: None)
rx.cap = mods["channels"].evaluate(ws, "--resume --allowedTools --strict-mcp-config --effort <level> Bash(git *)", True)
for text in ("note buy ink", "where are we?", "done"):
    api.say(text)
    rx.poll_once(0)
got = mods["engine"].run(ws, "telegram", "hello", "Work", {"id": "probe", "session": None}, runner, rx.cap, fresh=True, context="")
rx.recover()
rx.beat()
mods["channel_state"].row()
if extra:
    exec(open(extra).read())
api.close()
ws, loaded = ws.resolve(), set(opened)
loaded.update(str(getattr(m, "__file__", None) or "") for m in list(sys.modules.values()))
print(json.dumps(sorted(Path(p).resolve().relative_to(ws).as_posix() for p in loaded
                        if p.endswith(".py") and Path(p).exists() and ws in Path(p).resolve().parents)))
'''


class TestTheFilesTheServiceLoads(tu.Case):
    """The update's list, held against a receiver that runs."""

    def loaded(self, extra=""):
        probe = self.base / "probe.py"
        probe.write_text(PROBE)
        r = update.subprocess.run([sys.executable, "-B", str(probe), str(REPO), str(self.root), extra], capture_output=True, text=True,
                                  env=dict(os.environ, GARRICK_JOBS_DIR=str(self.base / "jobs"), GARRICK_HARNESS="claude"), timeout=300)
        self.assertEqual(0, r.returncode, r.stderr)
        return set(json.loads(r.stdout.strip().splitlines()[-1]))

    def test_every_module_it_loads_is_counted(self):
        loaded, counted = self.loaded(), set(update.telegram_modules())
        for name in ("engine", "hold", "channels", "dispatcher", "exchanges", "channel_state", "telegram_delivery"):
            self.assertIn("System/status/%s.py" % name, loaded)
        self.assertIn("System/skills/intake/intake.py", loaded)
        self.assertEqual(set(), loaded - counted, "the receiver loads files the update does not count")

    def test_a_load_the_list_lacks_is_seen(self):
        (self.root / "System" / "status" / "planted.py").write_text("x = 1\n")
        extra = self.base / "extra.py"
        extra.write_text("sys.path.insert(0, str(ws / 'System' / 'status'))\nimport planted\n")
        self.assertIn("System/status/planted.py", self.loaded(str(extra)) - set(update.telegram_modules()))


if __name__ == "__main__":
    unittest.main()
