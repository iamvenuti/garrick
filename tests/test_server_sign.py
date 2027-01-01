"""The home server's sign of life (#931): who writes it, the one reader, what check.py, the status page and the notice say.

    cd tests && python3 -m unittest test_server_sign

A fake HOME, a jobs folder of its own and invented names in every test. No notice leaves this Mac: the way out is a stand-in.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

from fixtures import build_workspace, write  # noqa: E402

import check  # noqa: E402  (fixtures puts the tools folder on sys.path)
import garrick_lib  # noqa: E402
import machine  # noqa: E402
import notifications  # noqa: E402
import server_sign as ss  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
TOOLS = REPO / "template" / "System" / "tools"
JOB = REPO / "extras" / "jobs" / "job.py"
sys.path.insert(0, str(REPO / "extras" / "status"))
import duties  # noqa: E402
import live_case  # noqa: E402

HOUR = 3600
NOW = dt.datetime(2026, 11, 4, 9, 0).timestamp()          # this computer's 09:00 on a Wednesday


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        base = Path(self._tmp.name).resolve()
        self.home, self.jobs, self.root = base / "home", base / "jobs", base / "Workspace"
        self.home.mkdir()
        self.jobs.mkdir()
        build_workspace(self.root)
        patch = mock.patch.dict(os.environ, {"HOME": str(self.home), "GARRICK_JOBS_DIR": str(self.jobs)})
        patch.start()
        self.addCleanup(patch.stop)
        for name in ("GARRICK_NOTIFY", "GARRICK_NOTIFY_CMD", "GARRICK_WORKSPACE"):
            os.environ.pop(name, None)
        self.file = self.root / "System" / "generated" / "server-sign.json"

    def role(self, role, **more):
        write(self.home / ".config" / "garrick" / "machine.json", json.dumps(dict(role=role, **more)))

    def laptop(self, **more):
        self.role("roaming", name="laptop", server="mini", **more)

    def sign(self, at, **more):
        stamp = dt.datetime.fromtimestamp(at, dt.timezone.utc).strftime(ss.STAMP)
        write(self.file, json.dumps(dict({"server": "mini", "at": stamp, "job": "gr-nightly"}, **more)))


class Writing(Base):
    def test_a_home_server_leaves_its_name_the_time_and_the_job_and_nothing_else(self):
        self.role("server", name="mini")
        for job in ("gr-nightly", "gr-backup"):
            self.assertTrue(ss.write(self.root, job, NOW))
            data = json.loads(self.file.read_text())
            self.assertEqual({"server": "mini", "at": dt.datetime.fromtimestamp(NOW, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "job": job}, data)
        self.assertEqual(["server-sign.json"], [p.name for p in self.file.parent.iterdir() if "sign" in p.name])

    def test_no_other_role_and_no_other_job_leaves_one(self):
        for role in ("solo", "roaming"):
            self.role(role, name="laptop")
            self.assertFalse(ss.write(self.root, "gr-nightly", NOW))
        self.role("server", name="mini")
        self.assertFalse(ss.write(self.root, "gr-notes", NOW))
        self.assertFalse(self.file.exists())

    def test_a_write_that_fails_leaves_the_last_sign_and_no_temporary_file(self):
        self.role("server", name="mini")
        ss.write(self.root, "gr-backup", NOW - HOUR)
        was = self.file.read_text()
        with mock.patch.object(ss.os, "replace", side_effect=OSError("full")), self.assertRaises(OSError):
            ss.write(self.root, "gr-nightly", NOW)
        self.assertEqual(was, self.file.read_text())
        self.assertEqual([], [p.name for p in self.file.parent.iterdir() if p.name.endswith(".tmp")])

    def test_the_sign_is_never_committed(self):
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        write(self.root / ".gitignore", "\n".join(garrick_lib.garrick_ignores(["Work"]).values()))
        self.role("server", name="mini")
        ss.write(self.root, "gr-backup", NOW)
        said = subprocess.run(["git", "-C", str(self.root), "check-ignore", str(self.file)], capture_output=True, text=True)
        self.assertEqual(0, said.returncode, "git would take the sign into the history")


class TheJobRunner(Base):
    """extras/jobs/job.py, run as a scheduler runs it, on a workspace with the core tools."""

    def setUp(self):
        super().setUp()
        for name in ("server_sign.py", "machine.py"):
            write(self.root / "System" / "tools" / name, (TOOLS / name).read_text(encoding="utf-8"))

    def job(self, name, code="pass", start=False):
        cmd = [sys.executable, str(JOB), name, "--cwd", str(self.root), "--", sys.executable, "-c", code]
        if start:
            return subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return subprocess.run(cmd, capture_output=True, text=True, timeout=60)

    def log(self, name):
        return (self.jobs / (name + ".log")).read_text()

    def test_the_nightly_job_and_the_backup_leave_a_sign_whatever_their_exit(self):
        self.role("server", name="mini")
        for name, code, exit_ in (("gr-nightly", "pass", 0), ("gr-backup", "raise SystemExit(3)", 3)):
            with self.subTest(name):
                self.file.unlink(missing_ok=True)
                done = self.job(name, code)
                self.assertEqual(exit_, done.returncode, done.stderr)
                self.assertEqual(name, json.loads(self.file.read_text())["job"])

    def test_a_run_that_was_stopped_leaves_one(self):
        self.role("server", name="mini")
        proc = self.job("gr-nightly", "import time; print('up', flush=True); time.sleep(60)", start=True)
        try:
            until = time.time() + 30
            while time.time() < until and not ((self.jobs / "gr-nightly.log").exists() and "up" in self.log("gr-nightly").split()):
                time.sleep(0.05)
            proc.send_signal(signal.SIGTERM)
            self.assertEqual(143, proc.wait(30))
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
        self.assertEqual("gr-nightly", json.loads(self.file.read_text())["job"])

    def test_no_other_job_and_no_other_computer_leaves_one(self):
        self.role("server", name="mini")
        self.assertEqual(0, self.job("gr-notes").returncode)
        self.assertFalse(self.file.exists())
        for role in ("solo", "roaming"):
            self.role(role, name="laptop")
            self.assertEqual(0, self.job("gr-nightly").returncode)
            self.assertFalse(self.file.exists(), role)

    def test_a_sign_that_cannot_be_written_costs_a_line_in_the_log_and_nothing_else(self):
        self.role("server", name="mini")
        generated = self.root / "System" / "generated"
        self.assertFalse(generated.exists())
        generated.write_text("a file where the folder should be")
        self.assertEqual(0, self.job("gr-nightly").returncode)
        self.assertIn("job: the home server's sign of life was not written", self.log("gr-nightly"))
        beat = json.loads((self.jobs / "gr-nightly.heartbeat.json").read_text())
        self.assertEqual((0, True, None), (beat["exit"], beat["ok"], beat["reason"]))


class Reading(Base):
    def state(self, now=NOW):
        return ss.read(self.root, now)["state"]

    def test_each_state(self):
        self.laptop()
        self.assertEqual("never", self.state())
        for hours, state in ((0, "fresh"), (25.9, "fresh"), (26, "fresh"), (26.1, "old"), (24 * 40, "old"), (-0.05, "fresh"), (-0.2, "future"), (-48, "future")):
            with self.subTest(hours):
                self.sign(NOW - hours * HOUR)
                self.assertEqual(state, self.state())

    def test_what_is_not_a_sign_is_unreadable_and_never_an_alarm(self):
        self.laptop()
        for text in ("", "{", "[]", "null", "7", '"x"', "{}", '{"at": 7}', '{"at": null}', '{"at": "yesterday"}', '{"at": "2026-13-01T00:00:00Z"}',
                     '{"at": "2026-11-01T00:00:00"}', '{"at": "2026-11-01T00:00:00+02:00"}', '{"at": "0001-01-01T00:00:00Z"}',
                     '{"at": "2026-11-01T00:00:00Z", "pad": "%s"}' % ("x" * 5000), "[" * 4000):
            with self.subTest(text[:40]):
                write(self.file, text)
                sign = ss.read(self.root, NOW)
                self.assertEqual("unreadable", sign["state"])
                self.assertEqual("", ss.said(sign, NOW))
        self.file.unlink()
        self.file.mkdir()
        self.assertEqual("unreadable", self.state())

    def test_only_a_laptop_copy_reads_it(self):
        self.sign(NOW - 90 * HOUR)
        self.assertEqual("", self.state())
        for role in ("solo", "server", "primary"):
            self.role(role, name="mini")
            self.assertEqual("", self.state(), role)

    def test_the_words_are_in_this_computers_own_time_and_never_say_that_it_is_down(self):
        self.laptop()
        write(self.file, json.dumps({"server": "mini", "at": "2026-10-31T23:30:00Z", "job": "gr-backup"}))
        was = os.environ.get("TZ")
        try:
            for zone, words in (("Asia/Tokyo", "Sun 1 Nov at 08:30"), ("America/New_York", "Sat 31 Oct at 19:30")):
                os.environ["TZ"] = zone
                time.tzset()
                sign = ss.read(self.root, NOW)
                self.assertEqual("No sign of the home server since " + words, ss.said(sign, NOW))
        finally:
            os.environ.pop("TZ") if was is None else os.environ.update(TZ=was)
            time.tzset()

    def test_the_limit_and_the_day_of_silence_are_this_computers_own(self):
        self.sign(NOW - 30 * HOUR)
        self.laptop(server_limit=48)
        self.assertEqual("fresh", self.state())
        self.laptop(server_limit=12)
        self.assertEqual("old", self.state())
        for bad in ("48", None, 0, -3, True, 1e9, [48]):
            self.laptop(server_limit=bad)
            self.assertEqual(("old", 26), (self.state(), ss.read(self.root, NOW)["limit"]), bad)
        for day, state in (("2026-11-05", "silenced"), ("2026-11-04", "old"), ("2026-11-03", "old"), ("2026-02-30", "old"), ("soon", "old"), (7, "old")):
            self.laptop(server_silent_until=day)
            self.assertEqual(state, self.state(), day)
        self.sign(NOW)
        self.laptop(server_silent_until="2026-11-05")
        self.assertEqual("fresh", self.state())


    def test_a_time_no_clock_here_can_show_is_unknown_and_stops_nothing(self):
        self.laptop()
        was = os.environ.get("TZ")
        def zone(name):
            os.environ.pop("TZ", None) if name is None else os.environ.update(TZ=name)
            time.tzset()
        try:
            for name in ("Asia/Tokyo", "America/New_York"):
                zone(name)
                for at in ("9999-12-31T23:59:59Z", "9999-12-31T00:00:00Z", "0001-01-01T00:00:00Z"):
                    with self.subTest(name, at=at):
                        write(self.file, json.dumps({"server": "mini", "at": at, "job": "gr-nightly"}))
                        sign = ss.read(self.root, NOW)
                        self.assertIn(sign["state"], ("future", "unreadable"))
                        self.assertTrue(ss.unknown(sign, NOW))
                        self.assertEqual("", ss.said(sign, NOW))
                        with mock.patch("sys.stdout"):
                            self.assertEqual(0, ss.main(["--root", str(self.root)]))
                        found = [f for f in check.server_quiet(mock.Mock(root=self.root))]
                        self.assertEqual(1, len(found))
                        self.assertIn("so nothing here says whether the home server runs", found[0].message)
                        self.assertEqual("", ss.tell(self.root, lambda *a: True, self.jobs, NOW)["sent"])
        finally:
            zone(was)


class TheRoleFile(Base):
    def run_set(self, *args):
        with mock.patch("sys.stdout"), mock.patch("sys.stderr"):
            try:
                return machine.main(["set", *args])
            except SystemExit as exc:
                return exc.code

    def record(self):
        return json.loads(machine.path().read_text())

    def test_set_changes_its_own_setting_and_keeps_the_rest(self):
        self.laptop(peers=["tablet"], workspace="/Users/jo/Garrick")
        self.assertEqual(0, self.run_set("--role", "roaming", "--server-limit", "48"))
        self.assertEqual(0, self.run_set("--role", "roaming", "--server-silent-until", "2026-12-01"))
        self.assertEqual({"role": "roaming", "name": "laptop", "server": "mini", "workspace": "/Users/jo/Garrick", "peers": ["tablet"],
                          "server_limit": 48, "server_silent_until": "2026-12-01"}, self.record())
        self.assertEqual(0, self.run_set("--role", "roaming", "--server-silent-until", "none"))
        self.assertNotIn("server_silent_until", self.record())
        self.assertEqual(48, self.record()["server_limit"])

    def test_a_change_of_role_keeps_both(self):
        self.laptop(server_limit=48, server_silent_until="2026-12-01")
        self.assertEqual(0, self.run_set("--role", "solo"))
        self.assertEqual({"role": "solo", "server_limit": 48, "server_silent_until": "2026-12-01"}, self.record())
        machine.write("roaming", "laptop", "mini", "", [])            # as Settings calls it
        self.assertEqual(48, self.record()["server_limit"])

    def test_a_value_that_cannot_be_kept_is_refused_and_nothing_is_written(self):
        self.laptop()
        was = machine.path().read_text()
        for args in (("--server-limit", "0"), ("--server-limit", "nan"), ("--server-limit", "inf"), ("--server-limit", "many"), ("--server-silent-until", "tomorrow"),
                     ("--server-silent-until", "2026-02-30"), ("--role", "solo", "--server-limit", "0"), (), ("--name", "other"), ("--server-limit", "30", "--name", "other")):
            for role in ((), ("--role", "roaming")) if "--role" not in args else ((),):
                if args and "other" not in args or not role:            # with a role, () and a name alone are a change of role, as shipped
                    self.assertTrue(self.run_set(*role, *args), (role, args))
                    self.assertEqual(was, machine.path().read_text(), (role, args))

    def test_a_file_that_does_not_read_is_not_written_over(self):
        write(machine.path(), "{broken")
        self.assertEqual(1, self.run_set("--role", "roaming", "--server-limit", "48"))
        self.assertEqual("{broken", machine.path().read_text())

    def test_a_record_without_them_reads_as_it_always_did(self):
        self.laptop()
        self.assertEqual({"role", "name", "server", "workspace", "peers"}, set(machine.read()))


class TheCheck(Base):
    def found(self, **how):
        with mock.patch.object(check._more(), "launchd_labels", return_value=[]):
            return [f for f in check.run_checks(self.root, **how) if f.check == "machines"]

    def test_an_old_sign_is_one_warning_in_the_ordinary_check_and_the_quick_one(self):
        self.laptop()
        at = time.time() - 50 * HOUR
        self.sign(at)
        for how in ({}, {"quick": True}):
            found = self.found(**how)
            self.assertEqual(["warning"], [f.severity for f in found])
            self.assertTrue(found[0].message.startswith("No sign of the home server since %s, and this computer allows 26 hours." % ss.when(at)), found[0].message)
            self.assertNotRegex(found[0].message, r"\bis down\b")

    def test_the_wall_check_never_says_it(self):
        self.laptop()
        self.sign(time.time() - 50 * HOUR)
        with mock.patch.object(ss, "read", side_effect=AssertionError("read")):
            self.assertEqual([], self.found(walls_only=True))
            subprocess.run(["git", "init", "-q", str(self.root / "Zones" / "Work")], check=True)
            self.assertEqual([], self.found(staged=self.root / "Zones" / "Work"))

    def test_an_unknown_sign_says_so_and_a_fresh_silenced_or_missing_one_says_nothing(self):
        self.laptop()
        self.assertEqual([], self.found())
        self.sign(time.time() - HOUR)
        self.assertEqual([], self.found())
        self.sign(time.time() + 3 * HOUR)
        self.assertIn("is dated", self.found()[0].message)
        write(self.file, "{")
        self.assertIn("cannot be read, so nothing here says whether the home server runs", self.found()[0].message)
        self.laptop(server_silent_until="2999-01-01")
        self.sign(time.time() - 50 * HOUR)
        self.assertEqual([], self.found())

    def test_no_other_role_is_told(self):
        self.sign(time.time() - 50 * HOUR)
        self.assertEqual([], self.found())
        self.role("server", name="mini")
        self.assertEqual([], self.found())

    def test_it_is_no_question_of_the_context_tab(self):
        import finding_kinds as FK
        self.laptop()
        for text in (lambda: self.sign(time.time() - 50 * HOUR), lambda: self.sign(time.time() + 3 * HOUR)):
            text()
            f = self.found()[0]
            self.assertEqual(FK.CLOSED, FK.row({"kind": "judgment", "check": f.check, "path": f.path, "message": f.message}).cls)

    def test_the_context_tab_says_what_to_do_about_each_sign(self):
        """An old sign and one that says nothing are two rows: each has what to look at, and none says that Garrick cannot reach the server,
        which it never tries. The words for an old sign are the Overview row's."""
        import finding_kinds as FK
        self.laptop()

        def row():
            f = self.found()[0]
            return FK.row({"kind": "judgment", "check": f.check, "path": f.path, "message": f.message})
        self.sign(time.time() - 50 * HOUR)
        old = row()
        self.assertEqual("%s %s" % (LOOK, QUIET), old.why)
        self.sign(time.time() + 3 * HOUR)
        unknown = row()
        self.assertNotEqual(old.what, unknown.what)
        self.assertIn("clocks of the two computers", unknown.why)
        self.assertIn("sync", unknown.why)
        for r in (old, unknown):
            self.assertNotIn("cannot reach", r.why)

    def test_an_assistant_finds_how_to_keep_it_quiet(self):
        """The row says to ask the assistant: the page of Garrick's docs that ships in the workspace has the day and the command."""
        said = (REPO / "docs" / "machines.md").read_text(encoding="utf-8")
        part = said.split("### When the home server goes quiet", 1)[1].split("\n## ", 1)[0]
        self.assertIn("For a planned stop", part)
        self.assertIn("machine.py set --role roaming --server-silent-until", part)


class TheNotice(Base):
    """tell(): one look of the hourly round. `self.at` is the laptop's clock."""

    def setUp(self):
        super().setUp()
        self.laptop()
        self.sent, self.goes = [], True

    def look(self, hours):
        self.at = NOW + hours * HOUR
        return ss.tell(self.root, self.send, self.jobs, self.at)["sent"]

    def send(self, event, title, message):
        self.assertEqual(("home-server", "Home server"), (event, title))
        if self.goes:
            self.sent.append(message)
        return self.goes

    def test_once_when_the_limit_is_passed_once_a_day_after_and_once_when_it_is_back(self):
        self.sign(NOW)
        said = {h: self.look(h) for h in range(0, 80)}
        self.assertEqual({27: "old", 51: "old", 75: "old"}, {h: s for h, s in said.items() if s})
        self.assertIn(ss.said(ss.read(self.root, self.at), self.at), self.sent[0])
        self.sign(NOW + 80 * HOUR)
        self.assertEqual(["back", "", ""], [self.look(h) for h in (80, 81, 82)])
        self.assertEqual(4, len(self.sent))
        self.assertIn("The home server is back", self.sent[-1])

    def test_a_laptop_that_slept_two_days_waits_for_its_sync_before_it_says_so(self):
        self.sign(NOW)
        for h in range(0, 10):
            self.look(h)
        self.assertEqual("", self.look(58))                      # awake again: the copy is as old as the sleep
        self.assertEqual("", self.look(58.1))                    # Refresh, pressed at once
        self.sign(NOW + 57 * HOUR)                               # the sync has run
        self.assertEqual("", self.look(59))
        self.assertEqual([], self.sent)

    def test_a_server_that_really_stopped_is_told_at_the_next_look(self):
        self.sign(NOW)
        self.look(0)
        self.assertEqual(["", "", "old", ""], [self.look(h) for h in (58, 58.1, 59, 60)])

    def test_a_laptop_that_is_never_awake_for_long_is_told_all_the_same(self):
        self.sign(NOW)
        self.assertEqual(["", "", "old", ""], [self.look(h) for h in (48, 52, 72, 76)])      # the third time awake, a day after the first

    def week(self, looks, sign_at):
        """The notices of a week that starts at NOW; looks in hours, `sign_at(hours)` the hour of the sign that the sync has brought by then."""
        out = []
        for h in looks:
            self.sign(NOW + sign_at(h) * HOUR)
            if self.look(h):
                out.append(h)
        return out

    OFFICE = [d * 24 + h for d in range(7) for h in range(10)]

    def test_a_healthy_server_whose_sync_lands_twenty_minutes_after_each_wake_gives_no_notice(self):
        nightly = lambda h: h // 24 * 24 - 5.5 - (0 if h % 24 >= 20 / 60 else 24)                 # noqa: E731
        looks = sorted(self.OFFICE + [d * 24 + m / 60 for d in range(7) for m in (5, 16)])
        self.assertEqual([], self.week(looks, nightly))

    def test_a_sign_that_passes_the_limit_just_after_a_wake_waits_for_the_sync_too(self):
        self.assertEqual([], self.week([0, 9, 24, 24.27, 25], lambda h: -1.9 if h < 24.33 else 23))

    def test_a_lid_opened_for_a_minute_twice_a_day_gives_no_notice_when_the_sign_moves_on(self):
        self.assertEqual([], self.week([d * 24 + h for d in range(7) for h in (0, 4)], lambda h: h // 24 * 24 - 29.5))

    def test_a_server_that_stopped_is_told_each_day_in_office_hours(self):
        self.assertEqual([d * 24 + 1 for d in range(7)], self.week(self.OFFICE, lambda h: -40))

    def test_a_wait_from_days_ago_is_no_wait(self):
        self.sign(NOW)
        self.assertEqual(["", "", "old"], [self.look(h) for h in (48, 100, 101)])

    def test_a_kept_file_that_lacks_the_count_of_wakes_stops_no_look(self):
        self.sign(NOW)
        write(self.jobs / "server-sign.json", json.dumps({"looked": NOW + 47.9 * HOUR, "woke": NOW + 47.8 * HOUR, "sign": NOW, "since": NOW + 27 * HOUR}))
        self.assertEqual(["", "old"], [self.look(48), self.look(49)])

    def test_a_notice_that_did_not_go_is_tried_again(self):
        self.sign(NOW)
        self.goes = False
        self.assertEqual({""}, {self.look(h) for h in range(0, 32)})
        self.goes = True
        self.assertEqual(["old", ""], [self.look(32), self.look(33)])
        self.goes = False
        self.sign(NOW + 34 * HOUR)
        self.assertEqual("", self.look(34))
        self.goes = True
        self.assertEqual(["back", ""], [self.look(35), self.look(36)])

    def test_never_unreadable_in_the_future_or_silenced_sends_nothing(self):
        def silent(hours):
            for h in hours:
                self.assertEqual("", self.look(h))
        silent(range(0, 60, 1))                                  # never seen
        write(self.file, "{")
        silent(range(60, 90))
        self.sign(NOW + 900 * HOUR)
        silent(range(90, 120))
        self.sign(NOW)
        self.laptop(server_silent_until="2027-01-01")
        silent(range(120, 180))
        self.assertEqual([], self.sent)
        self.laptop()
        self.assertEqual("old", self.look(180))

    def test_an_unknown_sign_after_a_warning_is_no_return(self):
        self.sign(NOW)
        for h in range(20, 28):
            self.look(h)
        self.assertEqual(1, len(self.sent))
        write(self.file, "{")
        self.assertEqual("", self.look(28))
        self.sign(NOW + 28 * HOUR)
        self.assertEqual("back", self.look(29))

    def test_what_was_told_is_outside_the_workspace_and_nothing_goes_when_it_cannot_be_kept(self):
        self.sign(NOW)
        before = sorted(p for p in self.root.rglob("*"))
        for h in range(20, 28):
            self.look(h)
        self.assertEqual(before, sorted(p for p in self.root.rglob("*")))
        self.assertTrue((self.jobs / "server-sign.json").is_file())
        self.sent.clear()
        blocked = self.jobs / "a-file"
        blocked.write_text("x")
        for h in (60, 61, 62):
            self.assertEqual("", ss.tell(self.root, self.send, blocked, NOW + h * HOUR)["sent"])
        self.assertEqual([], self.sent)

    def test_a_laptop_with_another_role_looks_at_nothing(self):
        self.sign(NOW)
        self.role("solo")
        self.assertEqual({"state": "", "sent": ""}, ss.tell(self.root, self.send, self.jobs, NOW + 50 * HOUR))
        self.assertFalse((self.jobs / "server-sign.json").exists())


class TheRoute(Base):
    """Through notifications.py: on with the *job fails* row, and at night not held in the workspace, which a laptop copy only receives."""

    def send(self, hour, **settings):
        write(self.root / "System" / "garrick-settings.json", json.dumps({"notifications": settings}))
        ran = []
        with mock.patch.object(notifications, "_run", side_effect=lambda a, **k: ran.append(a) or subprocess.CompletedProcess(a, 0, "", "")), \
                mock.patch.object(notifications.sys, "platform", "darwin"):
            went = notifications.send("home-server", "Home server", "No sign", root=self.root, now=dt.datetime(2026, 11, 4, hour, 0), env={})
        return went, len(ran)

    def test_by_day_it_goes_at_night_it_waits_for_the_next_look(self):
        self.assertEqual((True, 1), self.send(9))
        self.assertEqual((False, 0), self.send(23))
        self.assertFalse((self.root / "System" / "generated" / "notifications" / "held.json").exists())

    def test_the_job_row_switches_it(self):
        self.assertEqual((False, 0), self.send(9, tell={"job-failed": False}))
        self.assertNotIn("home-server", notifications.TELL_NAMES)


class TheDuty(Base):
    """What already runs on the laptop: the duties the app's helper runs. The notice goes with each run of `release`."""

    def setUp(self):
        super().setUp()
        for name in ("server_sign.py", "machine.py", "notifications.py"):
            write(self.root / "System" / "tools" / name, (TOOLS / name).read_text(encoding="utf-8"))
        self.none = {n: lambda ws: {} for n in duties.DUTIES}

    def test_it_runs_with_the_apps_round_on_a_laptop_copy_and_nowhere_else(self):
        looks = []
        run = lambda *names: duties.run(self.root, names, server=lambda ws: looks.append(1) or {"state": "fresh", "sent": ""}, **self.none)      # noqa: E731
        for role in ("solo", "server"):
            self.role(role)
            self.assertEqual({"outbox", "check", "release"}, set(run(*duties.DUTIES)))
        self.assertEqual([], looks)
        self.laptop()
        self.assertEqual({"outbox", "check", "release", "server"}, set(run(*duties.DUTIES)))
        self.assertEqual({"outbox"}, set(run("outbox")))
        self.assertEqual({}, run("server"))
        self.assertEqual(1, len(looks))

    def test_two_looks_send_one_notice(self):
        self.laptop()
        self.sign(time.time() - 50 * HOUR)
        write(self.jobs / "server-sign.json", json.dumps({"looked": time.time() - HOUR, "woke": time.time() - 2 * HOUR}))
        sent = []
        for _ in range(2):
            duties.server_watch(self.root, lambda *a: sent.append(a) or True)
        self.assertEqual(1, len(sent))


LOOK = "The server may have stopped, or the sync may have. Look at the server first, then at the sync."
QUIET = "For a planned stop, ask your assistant to keep this quiet until a day you name."


class ThePage(unittest.TestCase):
    """The row of *Waiting on you now*, as the read helper sends it to the app."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ws, self.home, self.jobs = live_case.workspace(Path(self.tmp.name))
        for name in ("server_sign.py", "machine.py"):
            write(self.ws / "System" / "tools" / name, (TOOLS / name).read_text(encoding="utf-8"))
        self.now = dt.datetime.fromisoformat(live_case.NOW).timestamp()

    def rows(self, hours, role="roaming", **more):
        write(self.home / ".config" / "garrick" / "machine.json", json.dumps(dict({"role": role, "name": "laptop", "server": "mini"}, **more)))
        at = dt.datetime.fromtimestamp(self.now - hours * HOUR, dt.timezone.utc).strftime(ss.STAMP)
        write(self.ws / "System" / "generated" / "server-sign.json", json.dumps({"server": "mini", "at": at, "job": "gr-backup"}))
        h = live_case.Helper(self.ws, self.home, self.jobs)
        try:
            h.get(pred=lambda m: m["type"] == "hello")
            h.send({"type": "inputs", "draws": ["menu", "waiting"]})
            body = h.doc("waiting", timeout=60)["body"]
        finally:
            h.stop()
        return [r for r in body["all"] if "home server" in r["text"]]

    def test_an_old_sign_is_one_row_with_the_same_words(self):
        row, = self.rows(50)
        self.assertEqual("No sign of the home server since %s" % ss.when(self.now - 50 * HOUR, self.now), row["text"])
        self.assertEqual(("todo", "warn", ""), (row["group"], row["level"], row["zone"]))

    def test_the_row_says_itself_what_to_do_and_leads_nowhere(self):
        """The finding is in Context's closed line, so a link to the check opened a page that says "Nothing needs you". The row has the words,
        in the parts the app draws in its main colour (`note`, as the note of a commit), and no button."""
        row, = self.rows(50)
        self.assertEqual([("note", LOOK, []), ("note", QUIET, [])], [(p["kind"], p["text"], p["buttons"]) for p in row["parts"]])
        self.assertEqual([], row["buttons"])
        self.assertNotRegex(" ".join(p["text"] for p in row["parts"]), r"[`/]|\.py|--|role|roaming")

    def test_no_row_when_fresh_unknown_silenced_or_another_role(self):
        self.assertEqual([], self.rows(3))
        self.assertEqual([], self.rows(-9))
        self.assertEqual([], self.rows(50, server_silent_until="2999-01-01"))
        self.assertEqual([], self.rows(50, role="solo"))


if __name__ == "__main__":
    unittest.main()
