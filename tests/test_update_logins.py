"""What an update says of jobs that are already loaded and show as python3 in Login Items (#995): it offers the change, edits no plist
itself, and the lines it gives change one string and can be taken back.

    cd tests && python3 -m unittest test_update_logins

The lines are run here on plists in a home of the test's own, with a `launchctl` that only writes down how it was called.
"""

from __future__ import annotations

import json
import os
os.environ["GARRICK_NO_OUTSIDE"] = "1"   # no install or update started here reaches this Mac's home (H1)
import plistlib
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

import test_update as tu  # noqa: E402
from test_update import tearDownModule  # noqa: E402,F401  M1: checks and removes the shared master on Python 3.9 too

update = tu.update
REPO = tu.REPO
JOBS = ("gr-backup", "gr-fetch", "gr-nightly", "gr-notes", "gr-reading-sweep", "gr-sessions", "gr-todo-sweep", "gr-whats-open")

LAUNCHCTL = r'''#!/bin/sh
here=$(dirname "$0")
echo "$*" >> "$here/calls.log"
label=${2##*/}
if [ "$1" = print ]; then
    grep -qx "$label" "$here/loaded" 2>/dev/null || exit 113
    printf '\tstate = not running\n\tpath = %s\n' "$HOME/Library/LaunchAgents/$label.plist"
fi
exit 0
'''


class Case(tu.ExtrasCase):
    def setUp(self):
        super().setUp()
        self.install_extra("jobs")
        self.commit(self.root, "jobs")
        self.agents = self.base / "home" / "Library" / "LaunchAgents"
        self.agents.mkdir(parents=True)
        self.bin = self.base / "stand-ins"
        self.bin.mkdir()
        ctl = self.bin / "launchctl"
        ctl.write_text(LAUNCHCTL)
        ctl.chmod(0o755)
        (self.bin / "loaded").write_text("")
        for patch in (mock.patch.dict(os.environ, {"GARRICK_LAUNCHCTL": str(ctl)}), mock.patch.object(update, "on_mac", lambda: True)):
            patch.start()
            self.addCleanup(patch.stop)

    def launcher(self, job):
        name = Path(update.shipped_jobs()[job][0]).name
        return self.root / "System" / "jobs" / "launchers" / name

    def text(self, job, program="/usr/bin/python3"):
        """The plist as a user of 0.108.0 has it: the shipped one, filled, starting Python."""
        raw = (REPO / "extras" / "jobs" / "launchd" / ("garrick.%s.plist" % job)).read_text(encoding="utf-8")
        start = raw.index("<key>ProgramArguments</key>")
        first = raw.index("<string>", start) + len("<string>")
        raw = raw[:first] + program + raw[raw.index("</string>", first):]
        return raw.replace("/Users/&lt;you&gt;/Garrick", str(self.root)).replace("&lt;you&gt;", "sam")

    def put(self, job, text=None, name=None, loaded=True):
        path = self.agents / (name or "garrick.%s.plist" % job)
        path.write_bytes((self.text(job) if text is None else text).encode("utf-8"))
        if loaded:
            with (self.bin / "loaded").open("a") as f:
                f.write(path.stem + "\n")
        return path

    def logins(self, p=None):
        p = self.plan() if p is None else p
        self.assertIn("logins", p, "the update says nothing of the names in Login Items")
        return p["logins"]

    def offered(self):
        return [Path(o["plist"]).name for o in self.logins()["offers"]]

    def run_lines(self, lines):
        env = dict(os.environ, HOME=str(self.base / "home"), PATH="%s:/usr/bin:/bin" % self.bin)
        for line in lines:
            r = subprocess.run(["/bin/sh", "-c", line], env=env, capture_output=True, text=True)
            self.assertEqual(0, r.returncode, line + "\n" + r.stderr)

    def calls(self):
        try:
            return (self.bin / "calls.log").read_text().splitlines()
        except OSError:
            return []


class TestTheOffer(Case):
    def test_each_shipped_job_is_offered_and_its_lines_change_one_string_and_back(self):
        before = {job: self.put(job).read_bytes() for job in JOBS}
        logins = self.logins()
        self.assertEqual(sorted("garrick.%s.plist" % j for j in JOBS), sorted(Path(o["plist"]).name for o in logins["offers"]))
        self.assertEqual([], logins["stay"])
        self.assertEqual(before, {j: (self.agents / ("garrick.%s.plist" % j)).read_bytes() for j in JOBS})
        for o in logins["offers"]:
            job = o["label"][len("garrick."):]
            with self.subTest(job):
                path = Path(o["plist"])
                (self.bin / "calls.log").write_text("")
                self.run_lines(o["commands"])
                want = before[job].replace(b"<string>/usr/bin/python3</string>",
                                           ("<string>%s</string>" % self.launcher(job)).encode(), 1)
                self.assertEqual(want, path.read_bytes())
                self.assertEqual(["bootout gui/%d/garrick.%s" % (os.getuid(), job), "bootstrap gui/%d %s" % (os.getuid(), path),
                                  "print gui/%d/garrick.%s" % (os.getuid(), job)], self.calls())
                self.run_lines(o["back"])
                self.assertEqual(before[job], path.read_bytes())

    def test_a_schedule_and_options_of_the_users_own_stay(self):
        text = self.text("gr-backup").replace("<key>Hour</key>", "<!-- mine -->\n<key>Hour</key>", 1).replace(
            "<string>gr-backup</string>\n", "<string>gr-backup</string>\n    <string>--timeout</string>\n    <string>99</string>\n", 1)
        path = self.put("gr-backup", text)
        [o] = self.logins()["offers"]
        self.run_lines(o["commands"])
        after = path.read_text()
        self.assertEqual(text.replace("<string>/usr/bin/python3</string>", "<string>%s</string>" % self.launcher("gr-backup"), 1), after)
        self.assertEqual([], self.offered(), "offered again once it is done")

    def test_the_warning_and_the_way_back_come_before_anything_is_run(self):
        self.put("gr-backup")
        p = self.plan()
        report = update.report(p)
        self.assertTrue(hasattr(update, "LOGIN_WARNING"), "the update has no warning about folder access")
        self.assertIn(update.LOGIN_WARNING, report)
        self.assertLess(report.index(update.LOGIN_WARNING), report.index("launchctl bootout"))
        self.assertIn("To go back:", report)
        result = update.apply(self.root, p)
        self.assertIn(update.LOGIN_WARNING, update.say_applied(p, result))

    NEED = "1 scheduled job still shows as python3 in Login Items. Ask your assistant to give it Garrick's name."

    def test_the_need_is_only_in_the_update_that_brings_the_launchers(self):
        """M3: a user who says no, or takes the change back, is not asked again at every update; the full report keeps the offer."""
        shutil.rmtree(self.root / "System" / "jobs" / "launchers")
        self.commit(self.root, "a jobs extra from before the launchers")
        self.put("gr-backup")
        p = self.plan()
        self.assertIn(self.NEED, [n["say"] for n in update.short_report(p, update.apply(self.root, p))["needs"]])
        p = self.plan()
        result = update.apply(self.root, p)
        short = update.short_report(p, result)
        self.assertNotIn(self.NEED, [n["say"] for n in short["needs"]])
        self.assertIn("launchctl bootout", update.say_applied(p, result))

    def test_the_lines_are_for_a_job_that_is_not_running_and_end_by_showing_it(self):
        """L10."""
        self.put("gr-backup")
        [o] = self.logins()["offers"]
        for lines in (o["commands"], o["back"]):
            self.assertEqual("launchctl print gui/$(id -u)/garrick.gr-backup", lines[-1])
        self.assertIn("while the job is not running", update.report(self.plan()))
        skill = (REPO / "template" / "System" / "skills" / "update" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("while the job is not running", " ".join(skill.split()))

    def test_no_issue_number_reaches_the_report(self):
        """L11."""
        self.put("gr-backup")
        self.assertNotIn("#995", update.report(self.plan()))

    def test_the_page_says_which_jobs_are_offered_and_which_are_named(self):
        """L11, L14."""
        page = " ".join((REPO / "docs" / "extras" / "scheduled-jobs.md").read_text(encoding="utf-8").split())
        self.assertIn("the report names the first two", page)
        self.assertIn("under the job name Garrick ships", page)

    def test_the_update_edits_no_plist_and_runs_no_line(self):
        path = self.put("gr-backup")
        before = path.read_bytes()
        self.apply()
        self.assertEqual(before, path.read_bytes())
        self.assertEqual({"print"}, {line.split()[0] for line in self.calls()})

    def test_launchers_this_update_brings_are_offered_before_it_writes_them(self):
        self.assertTrue((self.root / "System" / "jobs" / "launchers").is_dir(), "the jobs extra brings no launchers")
        shutil.rmtree(self.root / "System" / "jobs" / "launchers")
        self.commit(self.root, "a jobs extra from before the launchers")
        self.put("gr-backup")
        p = self.plan()
        self.assertEqual(1, len(self.logins(p)["offers"]))
        update.apply(self.root, p)
        self.assertTrue(os.access(str(self.launcher("gr-backup")), os.X_OK))
        self.assertEqual(1, len(self.logins(p)["offers"]))


class TestWhatStaysAsItIs(Case):
    def only_said(self, *words):
        logins = self.logins()
        self.assertEqual([], logins["offers"])
        self.assertEqual(1, len(logins["stay"]), logins["stay"])
        for word in words:
            self.assertIn(word, logins["stay"][0])

    def test_what_stays_is_said_under_its_own_heading(self):
        """L11: with nothing to offer, the sentence still says what it is about."""
        self.put("gr-backup", self.text("gr-backup", "/opt/homebrew/bin/python3"))
        said = update.say_logins(self.logins())
        self.assertIn("Login Items", said[1])
        self.assertIn("/opt/homebrew/bin/python3", said[2])

    def test_another_python(self):
        self.put("gr-backup", self.text("gr-backup", "/opt/homebrew/bin/python3"))
        self.only_said("garrick.gr-backup.plist", "/opt/homebrew/bin/python3", "stays as it is")

    def test_a_job_of_the_users_own(self):
        text = self.text("gr-backup")
        self.put("gr-backup", text.replace("<string>gr-backup</string>", "<string>digest</string>"), "com.acme.digest.plist")
        self.put("gr-backup", text.replace("backup.py", "my_own.py"), "com.acme.other.plist")
        self.put("gr-backup", text.replace("<string>gr-backup</string>", "<string>gr-digest</string>"), "com.acme.third.plist")
        self.put("gr-backup", text.replace(str(self.root), "/somewhere/else"), "com.acme.elsewhere.plist")
        self.assertEqual({"offers": [], "stay": []}, self.logins())

    def test_half_way_through_a_rename(self):
        """The job has its new name and the plist its old label: the rename is offered first, and the program is left."""
        self.put("gr-backup", self.text("gr-backup").replace("garrick.gr-backup</string>", "garrick.backup</string>"),
                 "garrick.backup.plist")
        self.assertEqual(1, len(self.plan()["renames"]))
        self.only_said("new job name to take first")

    def test_one_laid_out_by_hand(self):
        text = self.text("gr-backup").replace("<array>\n    <string>", "<array><!-- python -->\n    <string>", 1)
        self.put("gr-backup", text)
        self.only_said("by hand")

    def test_a_binary_plist(self):
        path = self.put("gr-backup")
        path.write_bytes(plistlib.dumps(plistlib.loads(path.read_bytes()), fmt=plistlib.FMT_BINARY))
        self.only_said("by hand")

    def test_loaded_with_no_plist(self):
        (self.bin / "loaded").write_text("garrick.gr-fetch\n")
        self.only_said("garrick.gr-fetch is loaded, but its plist is gone")

    def test_a_plist_that_is_not_loaded_is_not_loaded_by_the_lines(self):
        self.put("gr-backup", loaded=False)
        [o] = self.logins()["offers"]
        self.assertFalse(o["loaded"])
        self.assertFalse([c for c in o["commands"] + o["back"] if c.startswith("launchctl")])

    def test_off_a_mac_nothing(self):
        self.put("gr-backup")
        with mock.patch.object(update, "on_mac", lambda: False):
            self.assertEqual({}, self.logins())


class TestTheTelegramService(Case):
    def put_telegram(self, launchers=True):
        download = self.base / "dl load"
        (download / "extras" / "fetch").mkdir(parents=True)
        shutil.copy2(str(REPO / "extras" / "fetch" / "telegram_receiver.py"), str(download / "extras" / "fetch"))
        if launchers:
            self.assertTrue((REPO / "extras" / "jobs" / "launchers").is_dir(), "this Garrick ships no launchers")
            shutil.copytree(str(REPO / "extras" / "jobs" / "launchers"), str(download / "extras" / "jobs" / "launchers"))
        config = self.base / "home" / "telegram.json"
        config.write_text(json.dumps({"workspace": str(self.root)}))
        text = self.text("gr-telegram").replace("/Users/sam/garrick", str(download)).replace("/Users/&lt;you&gt;/garrick", str(download))
        text = text.replace("/Users/sam/.config/garrick/telegram.json", str(config))
        return download, self.put("gr-telegram", text)

    def test_it_is_offered_the_launcher_of_its_own_download(self):
        download, path = self.put_telegram()
        before = path.read_bytes()
        [o] = self.logins()["offers"]
        self.run_lines(o["commands"])
        args = plistlib.loads(path.read_bytes())["ProgramArguments"]
        self.assertEqual(str(download / "extras" / "jobs" / "launchers" / "Garrick Telegram"), args[0])
        self.assertEqual(plistlib.loads(before)["ProgramArguments"][1:], args[1:])

    def test_a_garrick_with_no_shipped_plists_does_not_stop_the_update(self):
        """L9."""
        self.put_telegram()
        with mock.patch.object(update.jobs_part(), "shipped_jobs", lambda: {}):
            p = self.plan()
            result = update.apply(self.root, p)
            self.assertEqual([], self.logins(p)["offers"])
            self.assertTrue(update.short_report(p, result)["line"])

    def test_a_download_with_no_launcher_stays(self):
        self.put_telegram(launchers=False)
        logins = self.logins()
        self.assertEqual([], logins["offers"])
        self.assertIn("is not there, so it stays as it is", " ".join(logins["stay"]))


if __name__ == "__main__":
    unittest.main()
