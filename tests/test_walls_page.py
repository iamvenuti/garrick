"""The Context queue's wall question: page_action.py's `walls-look` and `walls-allow` (#548, #550).

    cd tests && python3 -m unittest test_walls_page

A wall false alarm in a fictional workspace (Acme, a Garden project of the Personal zone): the page asks which file the finding is
about, reads the words both files share into its reply, and, only from the app's bridge, writes one allowance after that.
"""

from __future__ import annotations

import datetime as dt
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

import fixtures  # noqa: E402
from fixtures import GIT_ENV, build_workspace, git, write  # noqa: E402

import importlib.util  # noqa: E402
import app_source
import page_source

REPO = Path(__file__).resolve().parent.parent


def _load():
    spec = importlib.util.spec_from_file_location("garrick_page_action", REPO / "extras" / "status" / "page_action.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


pa = _load()

SENTENCE = "the harvest plan for the whole autumn season stays with the garden club members"
COPY = "Zones/Work/Acme Review/Threads/Pricing/Copy.md"
SOURCE = "Zones/Personal/Garden/Notes.md"
LEDGER = "System/walls-allowed.json"


class WallsPageCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        base = Path(self._tmp.name).resolve()
        self.root = base / "Workspace"
        self.jobs = base / "jobs"
        env = mock.patch.dict(os.environ, dict(GIT_ENV, GARRICK_JOBS_DIR=str(self.jobs)))
        env.start()
        self.addCleanup(env.stop)
        build_workspace(self.root)
        shutil.copytree(REPO / "template" / "System" / "tools", self.root / "System" / "tools", dirs_exist_ok=True)
        write(self.root / SOURCE, "# Notes\n\n%s\n" % SENTENCE)
        write(self.root / COPY, "# Copy\n\nFrom the club: %s, and nothing else.\n" % SENTENCE)
        for zone in ("Work", "Personal"):
            shutil.rmtree(self.root / "Zones" / zone / ".git")
            git(self.root / "Zones" / zone, "init", "-q")
        git(self.root, "init", "-q")
        write(self.root / ".gitignore", "Zones/\nWikis/\nSystem/tools/\n")
        git(self.root, "add", ".gitignore")
        git(self.root, "commit", "-q", "-m", "start")

    def send(self, req, via="page"):
        """One request as page_action.py's own command reads it: JSON on stdin, the reply on stdout. The audit log is written.
        The app's bridge says `--via page`; `via=None` sends no `--via` at all, as a stray process would."""
        argv = ["--workspace", str(self.root)] + (["--via", via] if via else [])
        out = io.StringIO()
        # The app's bridge is Garrick.app's own process: the test stands in for it by replacing the one check, in this process.
        with mock.patch.object(pa, "page_route", return_value=via == "page"), \
                mock.patch.object(sys, "stdin", io.StringIO(json.dumps(req))), mock.patch.object(sys, "stdout", out):
            pa.main(argv)
        return json.loads(out.getvalue())

    def findings(self, path=COPY):
        got = self.send({"verb": "walls-look", "place": "Zones/Work", "path": path})
        self.assertTrue(got["ok"], got)
        return got

    def wording(self):
        return next(f for f in self.findings()["findings"] if f["rule"] == "wording")

    def look(self, **more):
        f = self.wording()
        return self.send(dict({"verb": "walls-look", "place": "Zones/Work", "path": COPY, "id": f["id"]}, **more))

    def ledger(self):
        path = self.root / LEDGER
        return json.loads(path.read_text(encoding="utf-8"))["allowed"] if path.exists() else []

    def head(self):
        return git(self.root, "rev-parse", "HEAD").strip()

    def log_text(self):
        path = self.jobs / "page-actions.log"
        return path.read_text(encoding="utf-8") if path.exists() else ""


class TestLook(WallsPageCase):
    def test_it_names_the_file_and_the_other_zone(self):
        got = self.findings()
        f = [f for f in got["findings"] if f["path"] == COPY][0]
        self.assertEqual((COPY, "wording"), (f["path"], f["rule"]))
        self.assertIn("points into private material from Personal", f["sentence"])
        self.assertIn("“Copy” in Work", f["sentence"])
        self.assertRegex(f["id"], r"^[0-9a-f]{10}$")

    def test_a_place_wide_look_finds_the_same_finding_by_its_key(self):
        got = self.send({"verb": "walls-look", "place": "Zones/Work"})
        self.assertTrue(got["ok"], got)
        self.assertIn(COPY, [f["path"] for f in got["findings"]])
        self.assertTrue(all(f["path"].startswith("Zones/Work/") for f in got["findings"]))
        fq = pa.finding_queue()
        self.assertEqual(fq.later_key("wall", COPY), [f for f in got["findings"] if f["path"] == COPY][0]["key"])
        there = self.send({"verb": "walls-look", "place": "Zones/Personal"})["findings"]
        self.assertTrue(all(f["path"].startswith("Zones/Personal/") for f in there))                         # a place holds its own findings only

    def test_it_returns_the_shared_run_and_words_around_it_from_both_files(self):
        got = self.look()
        self.assertTrue(got["ok"], got)
        self.assertEqual(SENTENCE, got["a"]["run"].lower())
        self.assertEqual(SENTENCE, got["b"]["run"].lower())
        self.assertEqual("Copy From the club: ", got["a"]["before"])
        self.assertEqual(", and nothing else", got["a"]["after"])
        self.assertEqual("Notes ", got["b"]["before"])
        self.assertEqual("In “Copy”", got["a"]["where"])
        self.assertEqual("In “Notes”", got["b"]["where"])
        self.assertRegex(got["blob"], r"^[0-9a-f]{40}$")

    def test_the_texts_are_in_the_reply_and_nowhere_else(self):
        self.look()
        self.assertNotIn("harvest", self.log_text())                                   # the audit log: the request and the sentence
        self.assertFalse((self.jobs / "operations.jsonl").exists())                    # no journal record
        self.assertFalse((self.root / LEDGER).exists())                                # nothing was written
        for path in self.root.rglob("*"):
            if path.is_file() and ".git" not in path.parts and path.suffix in (".json", ".log") and path != self.root / COPY:
                self.assertNotIn("harvest", path.read_text(encoding="utf-8", errors="ignore"), str(path))
        for path in self.jobs.rglob("*"):
            if path.is_file():
                self.assertNotIn("harvest", path.read_text(encoding="utf-8", errors="ignore"), str(path))
        self.assertIn("walls-look", self.log_text())                                   # the request itself is logged, as every one is

    def test_s9_json_with_no_via_is_a_session_and_is_refused_the_page_only_verbs(self):
        """#600 S9: with no `--via`, a request on stdin was taken as the page. It is a session, whatever its form."""
        f = self.wording()
        req = {"verb": "walls-look", "place": "Zones/Work", "path": COPY, "id": f["id"]}
        got = self.send(req, None)
        self.assertFalse(got["ok"])
        self.assertNotIn("run", got)
        self.assertNotIn("harvest", json.dumps(got))
        self.assertTrue(self.send(req, "page")["ok"])                                  # the explicit page is accepted as before
        look = self.look()
        before = self.head()
        allow = {"verb": "walls-allow", "path": COPY, "id": f["id"], "blob": look["blob"]}
        self.assertFalse(self.send(allow, None)["ok"])
        self.assertEqual(before, self.head())
        self.assertEqual([], self.ledger())                                            # nothing was written

    def test_s9_the_apps_bridge_says_via_page(self):
        swift = app_source.read(REPO / "extras" / "status" / "app")
        line = next(l for l in swift.splitlines() if "p.arguments = [script.path," in l)
        self.assertIn('"--via", "page"', line)
        self.assertEqual(1, swift.count('appendingPathComponent("page_action.py")'), "one place starts page_action.py")

    def test_only_the_apps_bridge_may_ask(self):
        f = self.wording()
        req = {"verb": "walls-look", "place": "Zones/Work", "path": COPY, "id": f["id"]}
        for via in ("ask", "session"):
            got = self.send(req, via)
            self.assertFalse(got["ok"], via)
            self.assertNotIn("run", got)
            self.assertNotIn("harvest", json.dumps(got))
        self.assertTrue(self.send(req, "page")["ok"])
        self.assertNotIn("walls-look", pa.CLI_FIELDS)                                  # the command line has no verb for it
        with self.assertRaises(SystemExit):
            pa.command_parser().parse_args(["walls-look"])

    def test_a_file_outside_the_place_is_refused(self):
        got = self.send({"verb": "walls-look", "place": "Zones/Personal", "path": COPY})
        self.assertFalse(got["ok"])
        self.assertIn("not in the place", got["say"])
        for place in ("Zones", "Zones/Work/Acme Review", "../Zones/Work", "Zones/Nowhere", "System"):
            self.assertFalse(self.send({"verb": "walls-look", "place": place, "path": COPY})["ok"], place)
        for path in ("/etc/hosts", "../x.md", "Zones/Work/Acme Review/Threads/Pricing", "Zones/Work/Nothing.md"):
            self.assertFalse(self.send({"verb": "walls-look", "place": "Zones/Work", "path": path})["ok"], path)

    def test_an_id_the_check_does_not_give_is_refused(self):
        got = self.send({"verb": "walls-look", "place": "Zones/Work", "path": COPY, "id": "0123456789"})
        self.assertFalse(got["ok"])
        self.assertIn("does not give that finding", got["say"])
        self.assertFalse(self.send({"verb": "walls-look", "place": "Zones/Work", "path": COPY, "id": "nope"})["ok"])
        self.assertFalse(self.send({"verb": "walls-look", "place": "Zones/Work", "id": self.wording()["id"]})["ok"])   # an id needs its file

    def test_a_file_with_no_finding_shows_nothing(self):
        got = self.send({"verb": "walls-look", "place": "Zones/Work", "path": "Zones/Work/Acme Review/Acme Review.md"})
        self.assertTrue(got["ok"])
        self.assertEqual([], got["findings"])
        self.assertIn("finds nothing", got["say"])

    def test_the_request_cannot_name_the_other_file_or_the_words(self):
        f = self.wording()
        for extra in ({"other": SOURCE}, {"run": "x"}, {"words": "x"}):
            got = self.send({"verb": "walls-look", "place": "Zones/Work", "path": COPY, "id": f["id"], **extra})
            self.assertFalse(got["ok"], extra)
            self.assertNotIn("harvest", json.dumps(got))


class TestGone(WallsPageCase):
    """#900: a wall finding of the last Nurture run leaves the queue only on a whole check that ran to its end over its own file and no longer finds it."""

    def setUp(self):
        super().setUp()
        self.fq = pa.finding_queue()
        self.today = dt.date(2026, 12, 18)
        self.record(COPY)

    def record(self, *paths, kind="wall"):
        standing = [dict({"kind": kind, "path": p, "line": "%s: points into the Personal zone, a walled zone." % p}) for p in paths]
        write(self.root / "System" / "generated" / "nurture" / ("%s.json" % self.today.isoformat()), json.dumps({
            "date": self.today.isoformat(), "standing": standing, "debt": {"total": len(standing), "kinds": {}, "scopes": {}, "whole": True, "threshold": 40}}))

    def gone(self, place="Zones/Work", tool=None):
        self.assertTrue(callable(getattr(self.fq, "walls_gone", None)), "nothing says which wall findings a whole check no longer finds")
        return self.fq.walls_gone(self.root, place, tool or pa.walls_tool(self.root), self.today)

    def key(self, path=COPY):
        return self.fq.later_key("wall", path)

    def mend(self):
        write(self.root / COPY, "# Copy\n\nOur own words.\n")

    def test_a_finding_that_still_stands_is_not_gone(self):
        self.assertEqual([], self.gone())

    def test_a_finding_the_whole_check_no_longer_finds_is_gone_for_its_own_place_alone(self):
        self.mend()
        self.assertEqual([self.key()], self.gone())
        self.assertEqual([], self.gone("Zones/Personal"))

    def test_one_the_user_kept_is_gone(self):
        f = self.wording()
        texts = self.look()
        self.assertTrue(self.send({"verb": "walls-allow", "path": COPY, "id": f["id"], "blob": texts["blob"]})["ok"])
        self.assertEqual([self.key()], self.gone())

    def test_only_what_the_last_record_holds_is_named(self):
        self.mend()
        self.record()
        self.assertEqual([], self.gone())
        self.record(COPY, kind="judgment")
        self.assertEqual([], self.gone())

    def test_a_check_that_stopped_or_raised_settles_nothing(self):
        self.mend()
        tool = pa.walls_tool(self.root)
        self.assertEqual([self.key()], self.gone(tool=tool))

        def stop(ws):
            raise ValueError("no")
        stop.__name__ = "check_walls"
        with mock.patch.object(tool, "ALL_CHECKS", [stop if c is tool.check_walls else c for c in tool.ALL_CHECKS]):
            self.assertEqual([], self.gone(tool=tool))
        with mock.patch.object(tool, "run_checks", side_effect=TimeoutError("slow")):
            self.assertEqual([], self.gone(tool=tool))
        with mock.patch.object(tool, "_more", side_effect=FileNotFoundError("check_more.py is missing")):      # S3: most checks did not run
            self.assertEqual([], self.gone(tool=tool))

    def test_a_file_the_check_cannot_read_stays(self):
        self.mend()
        tool = pa.walls_tool(self.root)
        read = tool.read_text
        with mock.patch.object(tool, "read_text", side_effect=lambda p: None if str(p).endswith("Copy.md") else read(p)):
            self.assertEqual([], self.gone(tool=tool))
        (self.root / COPY).write_bytes(b"\x00\x01" * 400)
        self.assertEqual([], self.gone())
        (self.root / COPY).unlink()
        self.assertEqual([], self.gone(), "a file that is not there was not checked")
        (self.root / COPY).symlink_to(self.root / SOURCE)
        self.assertEqual([], self.gone())

    def test_a_file_the_check_leaves_out_stays(self):
        """The words are still in a file git ignores: the whole check no longer reads it, which is a smaller scope and no answer."""
        write(self.root / "Zones" / "Work" / ".gitignore", "Copy.md\n")
        tool = pa.walls_tool(self.root)
        self.assertFalse([f for f in tool.run_checks(self.root) if f.path == COPY and f.check == "walls"], "the seed is still read by the check")
        self.assertEqual([], self.gone())

    def test_a_file_outside_every_project_stays(self):
        loose = "Zones/Work/Loose.md"
        write(self.root / loose, "Our own words.\n")
        self.record(loose)
        self.assertEqual([], self.gone())

    def test_a_path_the_record_spells_another_way_stays(self):
        """The check names a file one way. A record that names it another way is never matched to the check's answer, so nothing is settled, mended or not."""
        others = [COPY.replace("Zones/Work/", "Zones/Work/" + odd, 1) for odd in ("./", "/", "../Work/")]
        self.record(*others)
        self.assertEqual([], self.gone(), "a finding that stands is called gone")
        self.mend()
        self.assertEqual([], self.gone())
        self.record(COPY, *others)
        self.assertEqual([self.key()], self.gone())

    def test_a_file_that_changed_while_the_check_ran_stays(self):
        self.mend()
        tool = pa.walls_tool(self.root)
        run = tool.run_checks

        def edited(*a, **k):
            got = run(*a, **k)
            write(self.root / COPY, "# Copy\n\nFrom the club: %s.\n" % SENTENCE)
            return got
        with mock.patch.object(tool, "run_checks", side_effect=edited):
            self.assertEqual([], self.gone(tool=tool))

    def test_the_words_of_a_wall_in_another_check_keep_the_finding(self):
        self.mend()
        tool = pa.walls_tool(self.root)
        run = tool.run_checks
        other = tool.Finding("warning", "people", COPY, "repeats eight or more words from zone Personal;", "x")
        with mock.patch.object(tool, "run_checks", side_effect=lambda *a, **k: run(*a, **k) + [other]):
            self.assertEqual([], self.gone(tool=tool))

    def test_the_look_at_a_place_says_which_are_gone_and_the_look_at_a_file_does_not(self):
        self.today = dt.date.today()
        self.record(COPY)
        self.assertEqual([], self.send({"verb": "walls-look", "place": "Zones/Work"})["gone"])
        self.assertNotIn("gone", self.findings())
        self.mend()
        got = self.send({"verb": "walls-look", "place": "Zones/Work"})
        self.assertEqual(([], [self.key()]), (got["findings"], got["gone"]))
        self.assertNotIn("Copy", json.dumps(got))

    def test_the_look_at_a_place_says_which_the_whole_check_still_finds(self):
        """One the walls check alone cannot name stands all the same, so the card does not say that it could not be checked."""
        self.today = dt.date.today()
        self.record(COPY)
        look = lambda: self.send({"verb": "walls-look", "place": "Zones/Work"})
        self.assertEqual([self.key()], look().get("standing"), "nothing says which findings still stand")
        self.assertNotIn("standing", self.findings())
        self.mend()
        self.assertEqual(([], [self.key()]), (look()["standing"], look()["gone"]))
        tool = pa.walls_tool(self.root)
        run = tool.run_checks
        other = tool.Finding("warning", "people", COPY, "repeats eight or more words from zone Personal;", "x")
        with page_source.replace(pa, "walls_tool", return_value=tool), mock.patch.object(tool, "run_checks", side_effect=lambda ws, **k: run(ws, **k) + ([] if k.get("walls_only") else [other])):
            got = look()
        self.assertEqual(([], [self.key()], []), (got["findings"], got["standing"], got["gone"]))
        self.assertNotIn("Copy", json.dumps(got))
        with page_source.replace(pa, "walls_tool", return_value=tool), mock.patch.object(tool, "run_checks", side_effect=lambda ws, **k: run(ws, **k) if k.get("walls_only") else 1 / 0):
            got = look()
        self.assertEqual(([], []), (got["standing"], got["gone"]), "a check that stopped says one stands")

    def test_it_writes_nothing(self):
        self.mend()
        files = lambda: {str(p): (p.stat().st_mtime_ns, p.stat().st_size) for p in self.root.rglob("*") if p.is_file() and "/.git/" not in str(p) and "__pycache__" not in str(p)}
        before = files()
        self.gone()
        self.assertEqual(before, files())


class TestAllow(WallsPageCase):
    def allow(self, via="page", **more):
        look = self.look()
        req = {"verb": "walls-allow", "path": COPY, "id": self.wording()["id"], "blob": look["blob"]}
        req.update(more)
        return self.send(req, via), look

    def test_after_a_look_it_writes_one_entry_by_page_and_commits_the_ledger_alone(self):
        before = self.head()
        got, look = self.allow()
        self.assertTrue(got["ok"], got)
        entries = self.ledger()
        self.assertEqual(1, len(entries))
        self.assertEqual((COPY, "page", "wording", look["blob"]), (entries[0]["path"], entries[0]["by"], entries[0]["rule"], entries[0]["blob"]))
        self.assertNotEqual(before, self.head())
        self.assertEqual([LEDGER], git(self.root, "show", "--name-only", "--format=", "HEAD").split())
        self.assertEqual("", git(self.root, "status", "--porcelain", "--untracked-files=no").strip())
        self.assertNotIn("harvest", json.dumps(entries))                               # the ledger names no token

    def test_the_wall_check_then_lets_that_file_through_until_it_changes(self):
        import check
        self.assertTrue(any(f.path == COPY for f in check.run_checks(self.root, walls_only=True)))
        got, _ = self.allow()
        self.assertTrue(got["ok"], got)
        self.assertFalse(any(f.path == COPY for f in check.run_checks(self.root, walls_only=True)))
        write(self.root / COPY, "# Copy\n\nChanged: %s, and more.\n" % SENTENCE)
        self.assertTrue(any(f.path == COPY for f in check.run_checks(self.root, walls_only=True)))

    def test_the_ask_box_and_a_session_are_refused_and_write_nothing(self):
        before = self.head()
        for via in ("ask", "session"):
            got, _ = self.allow(via)
            self.assertFalse(got["ok"], via)
            self.assertEqual([], self.ledger(), via)
            self.assertEqual(before, self.head(), via)
            self.assertFalse((self.root / LEDGER).exists(), via)
        self.assertNotIn("walls-allow", pa.CLI_FIELDS)
        with self.assertRaises(SystemExit):
            pa.command_parser().parse_args(["walls-allow"])

    def test_a_blob_that_is_not_the_files_now_is_refused_and_writes_nothing(self):
        before = self.head()
        got, look = self.allow(blob="a" * 40)
        self.assertFalse(got["ok"])
        self.assertIn("changed since you looked", got["say"])
        write(self.root / COPY, "# Copy\n\nChanged after the look: %s.\n" % SENTENCE)      # and a file that changed after the look
        got = self.send({"verb": "walls-allow", "path": COPY, "id": self.wording()["id"], "blob": look["blob"]})
        self.assertFalse(got["ok"])
        self.assertEqual([], self.ledger())
        self.assertEqual(before, self.head())

    def test_a_ledger_commit_that_fails_is_refused_and_leaves_no_entry(self):
        before = self.head()
        look = self.look()
        write(self.root / ".git" / "index.lock", "")                       # git cannot commit while another holds the index
        self.addCleanup(lambda: (self.root / ".git" / "index.lock").unlink(missing_ok=True))
        got = self.send({"verb": "walls-allow", "path": COPY, "id": self.wording()["id"], "blob": look["blob"]})
        self.assertFalse(got["ok"], got)
        self.assertEqual([], self.ledger())
        self.assertEqual(before, self.head())

    def test_a_refusing_hook_leaves_nothing_staged_and_keeps_a_committed_allowance(self):
        # An older allowance for the same file and id, committed by the terminal, against another blob.
        f = self.wording()
        old = {"allowed": [{"path": COPY, "id": f["id"], "blob": "b" * 40, "rule": "wording", "date": "2026-01-02", "by": "terminal"}]}
        write(self.root / LEDGER, json.dumps(old, indent=2) + "\n")
        git(self.root, "add", "-f", LEDGER)
        git(self.root, "commit", "-q", "-m", "an older allowance")
        before, committed = self.head(), (self.root / LEDGER).read_text(encoding="utf-8")
        hook = self.root / ".git" / "hooks" / "pre-commit"
        hook.parent.mkdir(parents=True, exist_ok=True)
        hook.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        hook.chmod(0o755)
        look = self.look()
        got = self.send({"verb": "walls-allow", "path": COPY, "id": f["id"], "blob": look["blob"]})
        self.assertFalse(got["ok"], got)
        self.assertEqual(before, self.head())
        self.assertEqual(committed, (self.root / LEDGER).read_text(encoding="utf-8"))
        self.assertEqual("", git(self.root, "diff", "--cached", "--name-only").strip())

    def test_an_allowance_is_taken_away_once_and_by_any_caller(self):
        self.assertTrue(self.allow()[0]["ok"])
        before, take = self.head(), {"verb": "walls-unallow", "path": COPY, "id": self.ledger()[0]["id"]}
        self.assertFalse(self.send(dict(take, id="0123456789"))["ok"])
        self.assertEqual(1, len(self.ledger()))
        got = self.send(take, via="session")                                # it only makes the wall refuse more
        self.assertEqual((True, True), (got["ok"], got.get("written")), got)
        self.assertEqual([], self.ledger())
        self.assertNotEqual(before, self.head())
        self.assertFalse(self.send(take)["ok"])

    def test_a_malformed_request_is_refused(self):
        f = self.wording()
        for req in ({"path": COPY, "id": f["id"]}, {"path": COPY, "id": f["id"], "blob": "xyz"}, {"path": COPY, "id": "nope", "blob": "a" * 40},
                    {"path": "../x.md", "id": f["id"], "blob": "a" * 40}, {"path": COPY, "id": "0123456789", "blob": "a" * 40},
                    {"path": COPY, "id": f["id"], "blob": "a" * 40, "by": "terminal"}):
            self.assertFalse(self.send(dict(req, verb="walls-allow"))["ok"], req)
        self.assertEqual([], self.ledger())

    def test_the_terminals_rule_is_unchanged(self):
        import garrick_lib
        self.assertFalse(garrick_lib.allow_may_write("page"))
        self.assertFalse(garrick_lib.allow_may_write("assistant"))

    def test_no_skill_doc_or_ask_tool_names_the_verb(self):
        for folder in ("template/System/skills", "docs", "template/System/garrick-docs"):
            for path in (REPO / folder).rglob("*") if (REPO / folder).is_dir() else []:
                if path.is_file() and path.suffix in (".md", ".py", ".json", ".txt"):
                    text = path.read_text(encoding="utf-8", errors="ignore")
                    if path == REPO / "docs" / "reference" / "remote-actions.md":
                        # Only the generated list of the remote access manifest, which must list every verb: there it names
                        # `walls-allow` as one a remote assistant can never run. The rest of the page is read as any other.
                        text = re.sub(r"<!-- the actions, .*?<!-- /the actions -->", "", text, flags=re.S)
                    self.assertIsNone(re.search(r"walls-allow(?!ed)", text), str(path))
        for path in (REPO / "extras" / "status").glob("ask*"):
            self.assertIsNone(re.search(r"walls-allow(?!ed)", path.read_text(encoding="utf-8", errors="ignore")), str(path))


class OtherFileNameTest(unittest.TestCase):
    """The other file of a wording finding, read from check.py's message: a path or a stem may hold spaces and commas."""

    def name(self, message):
        m = pa.WALL_OTHER_PATH_RE.search(message) or pa.WALL_OTHER_FROM_RE.search(message)
        return m.group(1) if m else None

    def test_a_project_path_with_spaces(self):
        self.assertEqual(self.name("repeats wording from Zones/Personal/Garden Club/Threads/Seed Swap/Seed Swap.md, in project "
                                   "Garden Club of Personal; that zone is walled and this file is in Work"),
                         "Zones/Personal/Garden Club/Threads/Seed Swap/Seed Swap.md")

    def test_a_path_with_a_comma_and_more_files(self):
        self.assertEqual(self.name("repeats wording from Zones/Personal/Cedar, Maple/Notes one.md and 2 more of its files, in project "
                                   "Cedar, Maple of Personal; that zone is walled"), "Zones/Personal/Cedar, Maple/Notes one.md")

    def test_a_meeting_stem_with_spaces(self):
        self.assertEqual(self.name("repeats wording from meeting 261101 - Seed swap review, a meeting of Personal; that zone is walled"),
                         "261101 - Seed swap review")
        self.assertEqual(self.name("repeats wording from person page Jo Cedar, a person page that names no zone, so nothing says"),
                         "Jo Cedar")

    def check_tool(self):
        sys.path.insert(0, str(REPO / "template" / "System" / "tools"))
        try:
            import check
        finally:
            sys.path.pop(0)
        return check

    def test_the_files_are_found(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp).resolve()
            write(ws / "Zones/Personal/Garden Club/Notes one.md", "x")
            write(ws / "Wikis/Meetings/wiki/sources/261101 - Seed swap review.md", "---\nzone: Personal\n---\nx")
            got = pa.walls_other_files(ws, "repeats wording from Zones/Personal/Garden Club/Notes one.md, in project Garden Club of Personal; x")
            self.assertEqual([p.name for p in got], ["Notes one.md"])
            got = pa.walls_other_files(ws, "repeats wording from meeting 261101 - Seed swap review, a meeting of Personal; x", self.check_tool())
            self.assertEqual([p.name for p in got], ["261101 - Seed swap review.md"])

    def test_a_meeting_is_its_page_and_its_raw_record_and_no_other_file_of_the_name(self):
        message = "repeats wording from meeting 261101 - Seed swap review, a meeting of Personal; x"
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp).resolve()
            write(ws / "Wikis/Meetings/wiki/sources/261101 - Seed swap review.md", "---\nzone: Personal\nraw: 261101 - Seed swap review\n---\nx")
            write(ws / "Wikis/Meetings/raw/261101 - Seed swap review.md", "the call")
            write(ws / "Wikis/Meetings/raw/inbox/261101 - Seed swap review.md", "an unfiled copy")      # a name the page does not claim
            got = pa.walls_other_files(ws, message, self.check_tool())
            self.assertEqual(["wiki/sources/261101 - Seed swap review.md", "raw/261101 - Seed swap review.md"],
                             [str(p.relative_to(ws / "Wikis" / "Meetings")) for p in got])

    def test_a_name_used_twice_shows_nothing(self):
        message = "repeats wording from meeting 261101 - Seed swap review, a meeting of Personal; x"
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp).resolve()
            write(ws / "Wikis/Meetings/wiki/sources/261101 - Seed swap review.md", "---\nzone: Personal\n---\nx")
            write(ws / "Wikis/Meetings/wiki/sources/more/261101 - Seed swap review.md", "---\nzone: Work\n---\ny")
            self.assertEqual([], pa.walls_other_files(ws, message, self.check_tool()))

    def test_a_name_that_is_no_page_of_the_check_shows_nothing(self):
        message = "repeats wording from meeting 261101 - Seed swap review, a meeting of Personal; x"
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp).resolve()
            write(ws / "Wikis/Meetings/wiki/meetings/261101 - Seed swap review.md", "---\nzone: Personal\n---\nx")     # not where the check reads pages
            write(ws / "Wikis/Knowledge/261101 - Seed swap review.md", "x")
            self.assertEqual([], pa.walls_other_files(ws, message, self.check_tool()))
            self.assertEqual([], pa.walls_other_files(ws, message, None))                       # no check.py in this workspace: nothing

    def test_more_than_one_raw_record_shows_nothing(self):
        message = "repeats wording from meeting 261101 - Seed swap review, a meeting of Personal; x"
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp).resolve()
            write(ws / "Wikis/Meetings/wiki/sources/261101 - Seed swap review.md",
                  "---\nzone: Personal\nraw: [raw/one.md, raw/two.md]\n---\nx")
            write(ws / "Wikis/Meetings/raw/one.md", "a")
            write(ws / "Wikis/Meetings/raw/two.md", "b")
            self.assertEqual([], pa.walls_other_files(ws, message, self.check_tool()))


if __name__ == "__main__":
    unittest.main()
