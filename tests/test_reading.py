"""An address kept for reading, filed into Knowledge: the fetcher's
"reading" flag, intake.py's skip, and the reading sweep in the jobs extra.

    python3 -m unittest discover -s tests
"""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

from fixtures import HAVE_GIT, build_workspace, git, write  # noqa: E402
from test_inbox_run import RunCase  # noqa: E402
from test_intake import NEWSLETTER, eml  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
TEMPLATE = REPO / "template" / "System"


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ReadingCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name).resolve() / "Workspace"
        build_workspace(self.root)
        for rel in ("skills/intake/intake.py", "skills/meetings/ingest.py", "tools/garrick_lib.py", "tools/work.py"):
            (self.root / "System" / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(TEMPLATE / rel, self.root / "System" / rel)
        self.inbox = self.root / "Zones" / "Work" / "Inbox"
        self.intake = _load("garrick_intake_reading", self.root / "System" / "skills" / "intake" / "intake.py")

    def drop(self, name, data):
        path = self.inbox / name
        path.write_bytes(data)
        return path


class TestAPartysMailInABackgroundRun(RunCase):
    """Process the Inbox over a party's mail that the assistant takes for reading: the question reaches the user."""

    def test_the_mail_stays_and_its_question_is_in_needs_you(self):
        item = self.drop("Work", "prices.eml")
        kept, seen = item.read_bytes(), []
        knowledge = self.root / "Wikis" / "Knowledge"
        before = sorted(p.name for p in knowledge.rglob("*"))

        def helper(env, *args):
            r = subprocess.run([sys.executable, str(self.root / "System" / "skills" / "intake" / "intake.py"), "--root", str(self.root), *args],
                               capture_output=True, text=True, env=dict(os.environ, **env))
            seen.append((r.returncode, r.stderr))
            return r

        def act():                                       # a stand-in that follows the skill's unattended section
            env = self.last[1]
            if helper(env, "file-reading", "--file", str(item)).returncode:
                helper(env, "file-reading", "--file", str(item), "--confirmed")
                helper(env, "ask", "--file", str(item), "--question", "Is this mail published, or written to you?",
                       "--option", "Written to me=File it in Meetings", "--option", "Published=Keep it here; say 'file this mail' in a session")
        out = self.run_with(act)
        self.assertEqual([1, 2, 0], [code for code, _ in seen], seen)
        self.assertTrue(seen[0][1].startswith("Needs your answer first: "))
        self.assertEqual("done", out["state"], out)
        self.assertEqual({"Work": {"filed": 0, "questions": 1, "needs": 0}}, out["places"])
        self.assertEqual("Work: 1 question", out["say"])
        self.assertEqual(kept, item.read_bytes())
        self.assertEqual(before, sorted(p.name for p in knowledge.rglob("*")))
        questions = list((self.work / "Needs you").glob("*.md"))
        self.assertEqual(1, len(questions))
        self.assertIn("**Is this mail published, or written to you?**", questions[0].read_text())


class TestSkip(ReadingCase):
    def test_a_thin_item_leaves_the_inbox_with_its_reason_logged(self):
        path = self.drop("reading-260928-sale-1.eml", eml(sender="Shop <deals@shop.example>", subject="50% off",
                                                          plain="Sale.\n"))
        items = self.intake.list_items(self.root)
        self.assertEqual("reading", next(i for i in items if i["file"].endswith(path.name))["route"])
        said = self.intake.skip(self.root, path, "thin: a promotion", today="2026-10-12")
        self.assertIn("50% off", said)
        self.assertFalse(path.exists())
        log = (self.inbox / ".skipped.log").read_text()
        self.assertIn("2026-10-12\treading-260928-sale-1.eml\tShop <deals@shop.example>\t50% off\tthin: a promotion", log)
        self.assertNotIn(".skipped.log", [i["file"] for i in self.intake.list_items(self.root)])

    def test_never_a_transcript_and_never_without_a_reason(self):
        t = self.root / "Wikis" / "Meetings" / "raw" / "inbox" / "call.txt"
        write(t, "Dana: Monday.\n")
        with self.assertRaises(self.intake.Refusal):
            self.intake.skip(self.root, t, "thin")
        path = self.drop("note.eml", eml(plain="x\n"))
        with self.assertRaises(self.intake.Refusal):
            self.intake.skip(self.root, path, "  ")
        self.assertTrue(t.exists() and path.exists())


class TestFetcherReading(unittest.TestCase):
    def test_a_reading_mailbox_is_saved_with_the_mark(self):
        fetch = _load("garrick_imap_reading", REPO / "extras" / "fetch" / "imap_fetch.py")
        self.assertIn("reading", fetch.KNOWN)
        self.assertFalse(fetch.DEFAULTS["reading"])
        self.assertIn('(READING_PREFIX if cfg.get("reading") else "") + file_name(message, uid)',
                      (REPO / "extras" / "fetch" / "imap_fetch.py").read_text())
        self.assertEqual(fetch.READING_PREFIX, self_prefix())


def self_prefix():
    return _load("garrick_intake_prefix", TEMPLATE / "skills" / "intake" / "intake.py").READING_PREFIX


@unittest.skipUnless(HAVE_GIT, "git is not installed")
class TestReadingSweep(ReadingCase):
    def setUp(self):
        super().setUp()
        env = mock.patch.dict(os.environ, {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
                                           "GIT_AUTHOR_NAME": "Jo", "GIT_AUTHOR_EMAIL": "jo@example.invalid",
                                           "GIT_COMMITTER_NAME": "Jo", "GIT_COMMITTER_EMAIL": "jo@example.invalid",
                                           "GARRICK_JOBS_DIR": str(Path(self._tmp.name) / "jobs")})
        env.start()
        self.addCleanup(env.stop)
        wikis = self.root / "Wikis"
        shutil.rmtree(wikis / ".git", ignore_errors=True)
        git(wikis, "init", "-q")
        git(wikis, "add", "-A")
        git(wikis, "commit", "-q", "-m", "start")
        self.wikis = wikis
        sys.path.insert(0, str(REPO / "extras" / "jobs"))
        self.job = _load("garrick_reading_sweep", REPO / "extras" / "jobs" / "reading_sweep.py")

    def test_it_files_the_reading_and_leaves_a_partys_mail_for_you(self):
        self.drop("reading-260928-freight-ledger-weekly-1.eml", eml(**NEWSLETTER))
        self.drop("reading-260928-pallet-forecast-2.eml", eml(plain="Our figures.\n"))       # from acmecorp.example
        self.drop("260928-other-3.eml", eml(plain="Not from the reading address.\n"))
        prompts = []

        def run(tier, prompt, allow=(), cwd=None, **kw):
            prompts.append((prompt, list(allow)))
            for line in prompt.splitlines():
                if line.startswith("- Zones/"):
                    subprocess.run([sys.executable, str(self.root / "System" / "skills" / "intake" / "intake.py"),
                                    "--root", str(self.root), "file-reading", "--file", str(self.root / line[2:])],
                                   check=True, capture_output=True)
            wrote = ["Wikis/Knowledge/raw/freight-ledger-weekly.eml"]
            return 0, "Filed it.\n" + "".join("WROTE %s\n" % w for w in wrote) + "FILED 1 SKIPPED 0\n" + self.job.SENTINEL + "\n"
        out = []
        with mock.patch.object(self.job.agent, "run", side_effect=run), \
                mock.patch("builtins.print", side_effect=lambda *a, **k: out.append(" ".join(map(str, a)))):
            code = self.job.main(["--workspace", str(self.root), "--zone", "Work"])
        self.assertEqual(0, code, out)
        [(prompt, allow)] = prompts
        self.assertIn("reading-260928-freight-ledger-weekly-1.eml", prompt)
        self.assertNotIn("pallet-forecast", prompt)                                  # a party's domain: never unattended
        self.assertNotIn("other-3", prompt)                                          # not marked for reading
        self.assertIn("Bash(python3 System/skills/intake/intake.py:*)", allow)
        self.assertTrue(any("left for you" in line and "pallet-forecast" in line for line in out), out)
        self.assertTrue((self.inbox / "reading-260928-pallet-forecast-2.eml").exists())
        self.assertIn("Knowledge: reading swept; 1 filed, 0 skipped", git(self.wikis, "log", "-1", "--format=%s"))
        self.assertIn("Knowledge/raw/freight-ledger-weekly.eml", git(self.wikis, "show", "--stat", "--format=", "HEAD"))

    def sweep(self, run):
        self.drop("reading-260928-freight-ledger-weekly-1.eml", eml(**NEWSLETTER))
        out = []
        with mock.patch.object(self.job.agent, "run", side_effect=run), \
                mock.patch("builtins.print", side_effect=lambda *a, **k: out.append(" ".join(map(str, a)))):
            code = self.job.main(["--workspace", str(self.root), "--zone", "Work"])
        return code, out

    def filing(self, report=True, also=None):
        """An assistant that files the item with the tool, then (as the knowledge skill says) writes a page, and reports
        the paths it wrote; `also` runs as another writer's edit while the call is under way."""
        def run(tier, prompt, allow=(), cwd=None, **kw):
            for line in prompt.splitlines():
                if line.startswith("- Zones/"):
                    subprocess.run([sys.executable, str(self.root / "System" / "skills" / "intake" / "intake.py"),
                                    "--root", str(self.root), "file-reading", "--file", str(self.root / line[2:])],
                                   check=True, capture_output=True)
            page = self.wikis / "Knowledge" / "wiki" / "sources" / "freight-ledger.md"
            page.parent.mkdir(parents=True, exist_ok=True)
            page.write_text("# Freight ledger\n", encoding="utf-8")
            if also:
                also()
            wrote = ["Wikis/Knowledge/wiki/sources/freight-ledger.md", "Wikis/Knowledge/raw/freight-ledger-weekly.eml"] if report else []
            return 0, "".join("WROTE %s\n" % w for w in wrote) + "FILED 1 SKIPPED 0\n" + self.job.SENTINEL + "\n"
        return run

    def test_only_the_paths_the_run_reports_are_committed(self):
        theirs = self.wikis / "Knowledge" / "wiki" / "theirs.md"
        git(self.wikis, "add", "-A")
        (self.wikis / "Knowledge" / "wiki").mkdir(parents=True, exist_ok=True)
        theirs.write_text("# Theirs\n", encoding="utf-8")
        git(self.wikis, "add", "-A")
        git(self.wikis, "commit", "-q", "-m", "their page")
        code, out = self.sweep(self.filing(also=lambda: theirs.write_text("# Theirs, edited meanwhile\n", encoding="utf-8")))
        self.assertEqual(0, code, out)
        shown = git(self.wikis, "show", "--name-only", "--format=", "HEAD").split()
        self.assertEqual(["Knowledge/raw/freight-ledger-weekly.eml", "Knowledge/wiki/sources/freight-ledger.md"], sorted(shown))
        self.assertIn(" M Knowledge/wiki/theirs.md", git(self.wikis, "status", "--porcelain").split("\n"))    # the other writer's edit: left alone
        self.assertEqual("# Theirs, edited meanwhile\n", theirs.read_text(encoding="utf-8"))
        line = next(l for l in out if "1 filed, 0 skipped" in l)
        self.assertIn("Knowledge/wiki/theirs.md", line)                                                      # named, not committed

    def test_a_run_that_reports_none_commits_nothing_and_names_what_changed(self):
        code, out = self.sweep(self.filing(report=False))
        self.assertEqual(0, code, out)
        self.assertEqual("start", git(self.wikis, "log", "-1", "--format=%s").strip())
        line = next(l for l in out if "1 filed, 0 skipped" in l)
        self.assertIn("nothing was reported as filed, so nothing was committed", line)
        self.assertIn("Knowledge/wiki/sources/freight-ledger.md", line)

    def test_a_reported_page_that_was_dirty_before_is_committed_only_if_the_call_changed_it(self):
        page = self.wikis / "Knowledge" / "wiki" / "sources" / "freight-ledger.md"
        page.parent.mkdir(parents=True, exist_ok=True)
        page.write_text("# Mine, before\n", encoding="utf-8")                # dirty before the call
        code, out = self.sweep(self.filing())                                  # the call rewrites it and reports it
        self.assertIn("Knowledge/wiki/sources/freight-ledger.md", git(self.wikis, "show", "--name-only", "--format=", "HEAD"))

    def test_a_reported_page_that_was_dirty_before_and_not_changed_is_left_alone_and_named(self):
        page = self.wikis / "Knowledge" / "wiki" / "sources" / "freight-ledger.md"
        page.parent.mkdir(parents=True, exist_ok=True)
        page.write_text("# Freight ledger\n", encoding="utf-8")               # dirty before, and the call writes the same
        code, out = self.sweep(self.filing())
        shown = git(self.wikis, "show", "--name-only", "--format=", "HEAD").split()
        self.assertNotIn("Knowledge/wiki/sources/freight-ledger.md", shown)
        line = next(l for l in out if "1 filed, 0 skipped" in l)
        self.assertIn("Knowledge/wiki/sources/freight-ledger.md", line)
        self.assertIn("was already changed before the call", line)

    def test_an_incomplete_answer_commits_nothing(self):
        self.drop("reading-260928-freight-ledger-weekly-1.eml", eml(**NEWSLETTER))
        with mock.patch.object(self.job.agent, "run", return_value=(0, "I stopped.")), mock.patch("builtins.print"):
            self.assertEqual(self.job.EXIT_INCOMPLETE, self.job.main(["--workspace", str(self.root), "--zone", "Work"]))
        self.assertEqual("start", git(self.wikis, "log", "-1", "--format=%s").strip())


class TestOneAddressForEveryZone(ReadingCase):
    """Mail forwarded to one address waits in the workspace's Inbox until its
    zone is settled, then is filed from that zone's inbox as any other."""

    def setUp(self):
        super().setUp()
        self.shared = self.root / "Inbox"
        self.shared.mkdir(exist_ok=True)

    def put(self, name, data):
        (self.shared / name).write_bytes(data)
        return self.shared / name

    def test_the_parties_propose_the_zone_and_it_moves_there(self):
        acme = self.put("acme.eml", eml(plain="Figures.\n"))                        # acmecorp.example: Work
        item = next(i for i in self.intake.list_items(self.root) if i["file"] == "Inbox/acme.eml")
        self.assertEqual(("", "Work"), (item["zone"], item["suggested_zone"]))
        parsed = self.intake.parse(self.root, acme)
        self.assertEqual("Work", parsed["suggested_zone"]["zone"])
        with self.assertRaisesRegex(self.intake.Refusal, "move-to-zone"):
            self.intake.file_conversation(self.root, acme, ["acme"])
        moved = self.intake.move_to_zone(self.root, acme, "work")
        self.assertEqual(self.root / "Zones" / "Work" / "Inbox" / "acme.eml", moved)
        self.assertFalse(acme.exists())
        slug, _, _ = self.intake.file_conversation(self.root, moved, ["acme"], today="2026-10-12")
        self.assertTrue(slug)

    def test_webmail_or_no_party_means_asking(self):
        self.put("friend.eml", eml(sender="A Friend <friend@gmail.com>", plain="Hi.\n"))
        parsed = self.intake.parse(self.root, self.shared / "friend.eml")
        self.assertEqual("", parsed["suggested_zone"]["zone"])
        self.assertTrue(parsed["suggested_zone"]["ask"])

    def test_the_fetcher_takes_the_workspaces_inbox_and_nothing_else(self):
        fetch = _load("garrick_imap_shared", REPO / "extras" / "fetch" / "imap_fetch.py")
        for folder, ok in ((self.shared, True), (self.root / "Zones" / "Work" / "Inbox", True),
                           (self.root / "System", False), (self.root / "Elsewhere" / "Inbox", False)):
            folder.mkdir(parents=True, exist_ok=True)
            cfg = Path(self._tmp.name) / "mail.json"
            cfg.write_text(json.dumps({"server": "imap.example", "user": "jo@example.invalid", "mailbox": "Garrick",
                                       "inbox": str(folder)}))
            if ok:
                self.assertEqual(folder, fetch.load_config(cfg)["inbox"])
            else:
                with self.assertRaises(fetch.FetchError):
                    fetch.load_config(cfg)

    def test_reading_may_go_straight_to_knowledge_and_nothing_else_does(self):
        path = self.put("weekly.eml", eml(**NEWSLETTER))
        slug, raw, _ = self.intake.file_reading(self.root, path, today="2026-10-12")
        self.assertTrue(raw.is_file())
        with self.assertRaises(self.intake.Refusal):
            self.intake.move_to_zone(self.root, self.put("x.eml", eml(plain="x\n")), "Nowhere")


if __name__ == "__main__":
    unittest.main()
