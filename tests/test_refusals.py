"""The record of wall refusals (#437): one line per refused finding, by kind and zone, with no content.

    cd tests && python3 -m unittest test_refusals
"""

from __future__ import annotations

import datetime
import io
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

from fixtures import HAVE_GIT, commit_all, git, write  # noqa: E402
from walls_fixture import build  # noqa: E402

import check  # noqa: E402
import garrick_lib as lib  # noqa: E402

NAMES = ("Acme", "acme", "Birch", "birch", "Dana", "Whitlock", "Theo", "Marsh", "Northwind", "Harbour", "Notes.md", "Garden", "Plan", "Leak")


@unittest.skipUnless(HAVE_GIT, "git is not installed")
class RefusalRecord(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name).resolve() / "Workspace"
        build(self.root)
        self.work = self.root / "Zones" / "Work"
        env = mock.patch.dict(os.environ, {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"})
        env.start()
        self.addCleanup(env.stop)
        git(self.work, "init", "-q")
        commit_all(self.work, "start")
        self.record = self.root.joinpath(*lib.REFUSALS)

    def refuse(self):
        write(self.work / "Northwind" / "Threads" / "Pricing" / "Leak.md", "# N\n\nSee [[Zones/Personal/Garden/Threads/Beds/Plan]].\n")
        git(self.work, "add", "-A")
        found = [f for f in check.run_checks(self.root, staged=self.work) if f.severity == "error"]
        lib.record_refusals(self.root, self.work, [f.message for f in found])
        return found

    def rows(self):
        return [json.loads(line) for line in self.record.read_text(encoding="utf-8").splitlines()]

    def test_a_refusal_leaves_one_line_per_finding_with_no_content(self):
        found = self.refuse()
        rows = self.rows()
        self.assertEqual(len(found), len(rows))
        self.assertEqual({"at", "zone", "repo", "kind", "walled"}, set(rows[0]))
        self.assertEqual(("Work", "zone", "link", True), (rows[0]["zone"], rows[0]["repo"], rows[0]["kind"], rows[0]["walled"]))
        text = self.record.read_text(encoding="utf-8")
        for name in NAMES:
            self.assertNotIn(name, text)
        self.assertTrue(all(r["kind"] in lib.REFUSAL_KINDS for r in rows))

    def test_the_hook_route_records_it_too(self):
        write(self.work / "Northwind" / "Threads" / "Pricing" / "Leak.md", "# N\n\nSee [[Zones/Personal/Garden/Threads/Beds/Plan]].\n")
        git(self.work, "add", "-A")
        cwd = os.getcwd()
        os.chdir(self.work)
        try:
            code = check.main(["--root", str(self.root), "--staged", "--walls-only"])
        finally:
            os.chdir(cwd)
        self.assertEqual(1, code)
        self.assertEqual("link", self.rows()[0]["kind"])

    def test_the_kinds(self):
        for message, kind in (("repeats wording from a page", "wording"), ("writes the path x, a path that leads", "path"),
                              ("names X, or one of its people", "name"), ("links y, a page that names no zone, so nothing says whose it is", "unlabelled"),
                              ("is a copy, whole, of a file of the Home zone", "copy"),
                              ("holds NUL bytes, so the walls cannot read it", "unreadable"), ("links z, a note of q", "link")):
            self.assertEqual(kind, lib.refusal_kind(message), message)

    def test_the_card_counts_thirty_days_and_the_overridden_commits(self):
        self.refuse()
        commit_all(self.work, "went through anyway")          # a commit within ten minutes of the refusal
        old = {"at": (datetime.datetime.now().astimezone() - datetime.timedelta(days=45)).isoformat(timespec="seconds"),
               "zone": "Work", "repo": "zone", "kind": "link", "walled": True}
        with self.record.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(old) + "\n")
        got = lib.refusal_counts(self.root)
        self.assertEqual({"link": 1}, got["kinds"])        # one refusal, whatever its lines; the old line is outside the 30 days
        self.assertEqual(1, got["refusals"])
        self.assertEqual(1, got["overridden"])
        self.assertEqual(1, len(got["days"]))

    def test_the_times_of_the_overrides_are_read_beside_the_count(self):
        """#530: the card says "1 wall override since Tuesday" from these; times only, and the same refusals the count calls overridden."""
        time.sleep(1.1)                                      # git dates a commit to the second: the setup's must fall before the refusal's
        self.refuse()
        self.assertEqual([], lib.refusal_override_times(self.root))        # refused, and no commit followed
        commit_all(self.work, "went through anyway")
        self.lines((datetime.datetime.now().astimezone() - datetime.timedelta(days=45)).isoformat(timespec="seconds"), 1)
        self.lines(datetime.datetime.now().astimezone().isoformat(timespec="seconds"), 4000, repo="nested", kind="path")
        got = lib.refusal_override_times(self.root)
        self.assertEqual(lib.refusal_counts(self.root)["overridden"], len(got))
        self.assertEqual(1, len(got))
        datetime.datetime.fromisoformat(got[0])
        for name in NAMES:
            self.assertNotIn(name, got[0])

    def git_asked(self):
        """What garrick_lib asks git for from here on, by its first word."""
        asked, real = [], lib.git
        patch = mock.patch.object(lib, "git", lambda args, cwd: (asked.append(args[0]), real(args, cwd))[1])
        patch.start()
        self.addCleanup(patch.stop)
        return asked

    def commit_at(self, when, message, *more):
        with mock.patch.dict("fixtures.GIT_ENV", {"GIT_COMMITTER_DATE": when.isoformat(), "GIT_AUTHOR_DATE": when.isoformat()}):
            git(self.work, "-c", "commit.gpgsign=false", "-c", "core.hooksPath=" + os.devnull, "commit", "-q", "--allow-empty", "-m", message, *more)

    def test_an_old_refusal_is_asked_of_git_once(self):
        """#938: the app's helper asks on every pass."""
        now = datetime.datetime.now().astimezone()
        for n in range(50):
            self.lines((now - datetime.timedelta(hours=1, minutes=11 * n)).isoformat(timespec="seconds"), 1)
        self.commit_at(now - datetime.timedelta(minutes=58), "anyway")
        asked = self.git_asked()
        first = lib.refusal_override_times(self.root)
        self.assertEqual((1, 50), (len(first), asked.count("log")))
        del asked[:]
        self.assertEqual(first, lib.refusal_override_times(self.root))
        self.assertEqual(0, asked.count("log"))
        self.lines(now.isoformat(timespec="seconds"), 1)            # its ten minutes are not over
        for _ in range(2):
            del asked[:]
            lib.refusal_override_times(self.root)
            self.assertEqual(1, asked.count("log"))
        self.commit_at(now + datetime.timedelta(seconds=1), "and this one")
        self.assertEqual(2, len(lib.refusal_override_times(self.root)))

    def test_the_kept_answers_go_when_history_is_rewritten_or_brings_in_an_older_commit(self):
        now = datetime.datetime.now().astimezone()
        early, late = (now - datetime.timedelta(hours=h) for h in (30, 5))
        for at in (early, late):
            self.lines(at.isoformat(timespec="seconds"), 1)
        inside = datetime.timedelta(minutes=3)
        self.commit_at(now - datetime.timedelta(hours=40), "base", "--amend")
        main = git(self.work, "symbolic-ref", "--short", "HEAD").strip()
        times = lambda: lib.refusal_override_times(self.root)

        def fresh():
            kept = dict(lib._OVERRIDDEN)
            lib._OVERRIDDEN.clear()
            got = times()
            lib._OVERRIDDEN.clear()
            lib._OVERRIDDEN.update(kept)
            return got
        self.assertEqual([], times())
        git(self.work, "checkout", "-q", "-b", "side")
        self.commit_at(early + inside, "on a branch")
        self.assertEqual((1, fresh()), (len(times()), times()))
        git(self.work, "checkout", "-q", main)                      # the branch is left: its commit is not below this one
        self.assertEqual(([], fresh()), (times(), times()))
        self.commit_at(late + inside, "here")
        self.assertEqual((1, fresh()), (len(times()), times()))
        when = {"GIT_COMMITTER_DATE": now.isoformat(), "GIT_AUTHOR_DATE": now.isoformat()}
        with mock.patch.dict("fixtures.GIT_ENV", when):
            git(self.work, "-c", "commit.gpgsign=false", "-c", "core.hooksPath=" + os.devnull, "merge", "-q", "--no-ff", "-m", "both", "side")
        self.assertEqual((2, fresh()), (len(times()), times()))     # a commit on top, that brings in one from inside the first refusal's ten minutes
        git(self.work, "reset", "-q", "--hard", "HEAD~1")
        self.assertEqual((1, fresh()), (len(times()), times()))
        self.commit_at(now, "said again, today", "--amend")
        self.assertEqual(([], fresh()), (times(), times()))

    def test_check_refusals_prints_the_summary(self):
        """#541: the 30-day summary the Checks card no longer carries is read from the terminal."""
        self.refuse()
        shown = check.refusals_report(self.root)
        self.assertIn("Wall refusals, 30 days", shown)
        self.assertIn("link", shown)
        self.assertNotIn("Plan", shown)
        for name in NAMES:
            self.assertNotIn(name, shown)

    def test_check_refusals_prints_nothing_with_no_refusal_file(self):
        self.assertFalse(self.record.exists())
        self.assertEqual("", check.refusals_report(self.root))
        out = io.StringIO()
        with mock.patch("sys.stdout", out):
            self.assertEqual(0, check.main(["--root", str(self.root), "--refusals"]))
        self.assertEqual("", out.getvalue())

    def test_check_refusals_is_the_command_line_flag(self):
        self.refuse()
        out = io.StringIO()
        with mock.patch("sys.stdout", out):
            self.assertEqual(0, check.main(["--root", str(self.root), "--refusals"]))
        self.assertEqual(check.refusals_report(self.root) + "\n", out.getvalue())
        self.assertEqual(1, out.getvalue().count("\n"))             # the summary and nothing else: no check ran

    def lines(self, at, n, zone="Work", repo="zone", kind="link"):
        self.record.parent.mkdir(parents=True, exist_ok=True)
        with self.record.open("a", encoding="utf-8") as fh:
            for _ in range(n):
                fh.write(json.dumps({"at": at, "zone": zone, "repo": repo, "kind": kind, "walled": True}) + "\n")

    def test_refusals_are_counted_not_lines_and_nested_and_outside_repositories_are_apart(self):
        now = datetime.datetime.now().astimezone()
        at = lambda h: (now - datetime.timedelta(hours=h)).isoformat(timespec="seconds")
        self.lines(at(5), 3, kind="wording")                     # one refusal, three lines
        self.lines(at(5), 2, kind="link")                        # the same refusal, another kind
        self.lines(at(9), 1, kind="name")                        # a kind this release no longer produces
        self.lines(at(7), 4000, repo="nested", kind="path")      # one refused commit of fixtures in a nested repository
        self.lines(at(7), 50, zone="", repo="nested", kind="copy")    # a repository outside the workspace
        self.lines(at(3), 1, zone="Garden", repo="wiki", kind="link")
        got = lib.refusal_counts(self.root, now=now)
        self.assertEqual(3, got["refusals"])
        self.assertEqual({"wording": 1, "link": 2, "name": 1}, got["kinds"])
        self.assertEqual(1, got["nested"])
        self.assertEqual({"path": 1}, got["nested_kinds"])
        self.assertEqual(["name"], got["older"])
        self.assertNotIn("copy", got["kinds"])
        self.assertNotIn("copy", got["nested_kinds"])

    def test_the_summary_says_refusals_with_one_unit_and_marks_an_older_kind(self):
        now = datetime.datetime.now().astimezone()
        self.lines((now - datetime.timedelta(hours=2)).isoformat(timespec="seconds"), 500, kind="name")
        self.lines((now - datetime.timedelta(hours=1)).isoformat(timespec="seconds"), 900, repo="nested", kind="path")
        shown = check.refusals_report(self.root)
        self.assertIn("1 refusal, of kinds name 1 (older release)", shown)
        self.assertIn("Overridden: 0 of 1", shown)
        self.assertIn("1 refusal in repositories nested in a zone, of kinds path 1", shown)
        self.assertNotIn("500", shown)
        self.assertNotIn("900", shown)


if __name__ == "__main__":
    unittest.main()
