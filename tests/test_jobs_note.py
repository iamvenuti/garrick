"""The Scheduled jobs card where Garrick runs no backup or no nightly check (#1057), and *Not now* (`jobs-note-hide`).

    python3 -m unittest test_jobs_note      (from tests/)
"""

import io
import json
import os
import plistlib
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True
os.environ["GARRICK_NO_OUTSIDE"] = "1"

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tests"))
sys.path.insert(0, str(REPO / "template" / "System" / "tools"))
import view_status  # noqa: E402
from test_update import case_env, install_example, tearDownModule  # noqa: E402,F401

PA = REPO / "extras" / "status" / "page_action.py"
BOTH = ('Garrick runs no backup and no nightly check on this Mac. Both are optional. To add them, say "set up scheduled jobs" '
        "to your assistant.")
NO_BACKUP = 'Garrick runs no backup on this Mac. It is optional. To add it, say "set up scheduled jobs" to your assistant.'
NO_NIGHTLY = 'Garrick runs no nightly check on this Mac. It is optional. To add it, say "set up scheduled jobs" to your assistant.'
NOW = view_status.dt.datetime(2026, 12, 30, 12, 0, 0)


class Card(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.base, ignore_errors=True)
        self.ws, self.agents = self.base / "ws", self.base / "LaunchAgents"
        (self.ws / "System").mkdir(parents=True)
        self.agents.mkdir()
        self.home = self.base / "home"
        (self.home / ".config" / "garrick").mkdir(parents=True)
        patch = mock.patch.dict(os.environ, {"HOME": str(self.home)})
        patch.start()
        self.addCleanup(patch.stop)

    def job(self, name, label=None):
        label = label or "garrick." + name
        (self.agents / (label + ".plist")).write_bytes(plistlib.dumps(
            {"Label": label, "ProgramArguments": ["/usr/bin/python3", "/x/job.py", name], "StartCalendarInterval": {"Hour": 3, "Minute": 0}}))

    def jobs(self):
        return view_status.document(self.ws, self.base / "jobs", NOW, self.agents)["jobs"]

    def role(self, role):
        (self.home / ".config" / "garrick" / "machine.json").write_text(json.dumps({"role": role}))

    def said(self):
        got = self.jobs()
        return got["note"], got["offer"], got["empty"]

    def test_with_no_job_the_card_says_both_are_missing_with_not_now(self):
        self.assertEqual((BOTH, True, "No scheduled jobs found."), self.said())

    def test_with_the_nightly_job_only_it_names_the_backup(self):
        self.job("gr-nightly")
        self.assertEqual((NO_BACKUP, True, "No scheduled jobs found."), self.said())

    def test_with_the_backup_only_it_names_the_nightly_check(self):
        self.job("gr-backup")
        self.assertEqual((NO_NIGHTLY, True, "No scheduled jobs found."), self.said())

    def test_with_both_it_says_nothing_extra(self):
        self.job("gr-backup")
        self.job("gr-nightly")
        self.assertEqual(("", False, "No scheduled jobs found."), self.said())

    def test_only_the_backup_and_the_nightly_job_count_never_the_users_own(self):
        self.job("backup", "com.example.backup")
        self.job("gr-backup", "com.example.gr-backup")
        self.job("gr-fetch")
        self.assertEqual(BOTH, self.said()[0])

    def test_a_job_under_its_old_name_counts(self):
        self.job("backup", "garrick.backup")
        self.assertEqual(NO_NIGHTLY, self.said()[0])
        self.job("nurture", "garrick.nurture")
        self.assertEqual("", self.said()[0])

    def test_the_server_is_told_and_a_laptop_copy_never(self):
        self.role("server")
        self.assertEqual(BOTH, self.said()[0])
        self.role("roaming")
        self.assertEqual(("", False, "No scheduled jobs found."), self.said())
        (self.ws / "System" / "garrick-settings.json").write_text('{"jobs-note": "hidden"}')
        self.assertEqual(("", False, "No scheduled jobs found."), self.said())

    def test_after_not_now_the_card_says_no_scheduled_jobs_as_a_fact(self):
        (self.ws / "System" / "garrick-settings.json").write_text('{"jobs-note": "hidden"}')
        self.assertEqual(("", False, "No scheduled jobs"), self.said())
        self.job("gr-nightly")                      # it hides the one-line form for good too
        self.assertEqual(("", False, "No scheduled jobs"), self.said())

    def test_the_text_adds_no_warning_no_figure_and_no_failed_or_late_job(self):
        doc = view_status.document(self.ws, self.base / "jobs", NOW, self.agents)
        self.assertEqual({"on": False, "why": []}, doc["warning"])
        self.assertEqual((0, 0, False), (doc["jobs"]["failed"], doc["jobs"]["late"], doc["jobs"]["present"]))


class NotNow(unittest.TestCase):
    """`jobs-note-hide` through page_action.py, as the app's bridge sends it, on a real install."""

    def setUp(self):
        self.base = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.base, ignore_errors=True)
        install_example(self.base)
        self.ws = self.base / "ws"
        self.env = dict(case_env(self.base), GARRICK_NO_OUTSIDE="1", GARRICK_JOBS_DIR=str(self.base / "jobs"))

    def settings(self):
        return json.loads((self.ws / "System" / "garrick-settings.json").read_text(encoding="utf-8"))

    def ask(self, via="page"):
        code = ("import sys; sys.path.insert(0, %r + '/System/status'); import page_action as p; p.page_route = lambda ws: %s; "
                "sys.exit(p.main(['--workspace', %r, '--via', 'page']))" % (str(self.ws), via == "page", str(self.ws)))
        r = subprocess.run([sys.executable, "-B", "-c", code], input='{"verb": "jobs-note-hide"}', capture_output=True, text=True,
                           env=self.env, timeout=120)
        return json.loads(r.stdout)

    def test_it_is_kept_beside_every_other_choice(self):
        before = self.settings()
        self.assertTrue(self.ask()["ok"])
        self.assertEqual(dict(before, **{"jobs-note": "hidden"}), self.settings())

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.ws), *args], capture_output=True, text=True, env=self.env, check=True).stdout

    def mine(self):
        """A change of the person's own that is staged and one that is not, neither of them the settings file."""
        (self.ws / "staged.md").write_text("mine\n", encoding="utf-8")
        self.git("add", "staged.md")
        with (self.ws / "AGENTS.local.md").open("a", encoding="utf-8") as f:
            f.write("mine\n")
        return self.git("status", "--porcelain")

    def test_it_commits_the_settings_file_alone_and_leaves_the_index_as_it_was(self):
        before, head = self.mine(), self.git("rev-parse", "HEAD")
        self.assertTrue(self.ask()["ok"])
        self.assertEqual(before, self.git("status", "--porcelain"))
        self.assertEqual(head, self.git("rev-parse", "HEAD~1"))
        self.assertEqual("System/garrick-settings.json\n", self.git("show", "--name-only", "--format=", "HEAD"))

    def test_a_settings_file_with_a_change_of_yours_is_left_uncommitted(self):
        path = self.ws / "System" / "garrick-settings.json"
        path.write_text(json.dumps(dict(self.settings(), mine=1)), encoding="utf-8")
        head = self.git("rev-parse", "HEAD")
        self.assertTrue(self.ask()["ok"])
        self.assertEqual(head, self.git("rev-parse", "HEAD"))
        self.assertEqual("hidden", self.settings()["jobs-note"])

    def test_a_commit_a_hook_refuses_keeps_the_choice_and_says_nothing_of_it(self):
        hook = self.ws / ".git" / "hooks" / "pre-commit"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        hook.chmod(0o755)
        head = self.git("rev-parse", "HEAD")
        self.assertEqual({"ok": True, "say": "Hidden."}, {k: v for k, v in self.ask().items() if k in ("ok", "say")})
        self.assertEqual(head, self.git("rev-parse", "HEAD"))
        self.assertEqual("", self.git("diff", "--cached", "--name-only"))
        self.assertEqual("hidden", self.settings()["jobs-note"])

    def test_a_wall_refusal_puts_the_file_back_and_says_the_sentence_alone(self):
        sentence = "A wall holds some material back from this project, so I have not used it. Nothing was written."
        path, before = self.ws / "System" / "garrick-settings.json", self.git("status", "--porcelain")
        held, head = path.read_bytes(), self.git("rev-parse", "HEAD")
        hook = self.ws / ".git" / "hooks" / "pre-commit"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text("#!/bin/sh\necho 'Commit refused: 1 line reaches into another walled zone. Take it out and commit again.' >&2\nexit 1\n",
                        encoding="utf-8")
        hook.chmod(0o755)
        said = self.ask()
        self.assertFalse(said["ok"])
        self.assertEqual(sentence, said["say"])
        self.assertEqual((held, head, before), (path.read_bytes(), self.git("rev-parse", "HEAD"), self.git("status", "--porcelain")))

    def test_only_the_apps_bridge_may_send_it(self):
        before = self.settings()
        self.assertFalse(self.ask(via="session")["ok"])
        self.assertEqual(before, self.settings())

    def test_a_settings_file_that_does_not_read_is_not_written(self):
        path = self.ws / "System" / "garrick-settings.json"
        path.write_text("{not json", encoding="utf-8")
        self.assertFalse(self.ask()["ok"])
        self.assertEqual("{not json", path.read_text(encoding="utf-8"))


class AfterAnUpdate(unittest.TestCase):
    """A real update of a workspace v0.113.0 installed keeps *Not now*, and the card then says the plain line."""

    def test_an_update_from_the_last_release_keeps_it(self):
        base = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, base, ignore_errors=True)
        archive = subprocess.run(["git", "-C", str(REPO), "archive", "--format=tar", "v0.113.0"], capture_output=True)
        if archive.returncode != 0:
            self.skipTest("this clone has no v0.113.0 tag")
        old = base / "old"
        with tarfile.open(fileobj=io.BytesIO(archive.stdout)) as tar:
            tar.extractall(old, **({"filter": "data"} if hasattr(tarfile, "data_filter") else {}))
        (base / "home").mkdir()
        (base / "gitconfig").write_text("[user]\n\tname = Test Runner\n\temail = test@example.invalid\n[commit]\n\tgpgsign = false\n")
        env = dict(case_env(base), GARRICK_NO_OUTSIDE="1", GARRICK_INSTALL_APP="off")
        ws = base / "ws"

        def run(*args):
            r = subprocess.run([sys.executable, *args], capture_output=True, text=True, env=env, timeout=600)
            self.assertEqual(0, r.returncode, r.stdout + r.stderr)

        run(str(old / "install.py"), "--config", str(old / "examples" / "acme.json"), "--target", str(ws))
        path = ws / "System" / "garrick-settings.json"
        path.write_text(json.dumps(dict(json.loads(path.read_text(encoding="utf-8")), **{"jobs-note": "hidden"}), indent=1) + "\n",
                        encoding="utf-8")
        run(str(REPO / "install.py"), "--update", str(ws), "--apply")
        self.assertEqual("hidden", json.loads(path.read_text(encoding="utf-8")).get("jobs-note"))
        with mock.patch.dict(os.environ, {"HOME": str(base / "home")}):
            jobs = view_status.document(ws, base / "jobs", NOW, base / "no-agents")["jobs"]
        self.assertEqual(("", "No scheduled jobs"), (jobs["note"], jobs["empty"]))


if __name__ == "__main__":
    unittest.main()
