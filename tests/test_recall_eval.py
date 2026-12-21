"""The Recall test and the search log (#868).

    cd tests && python3 -m unittest test_recall_eval

`recall.py eval FIXTURE` runs a fixture of questions, each with the scope to ask
in and the notes that answer it, and says at what rank the first answer came.
It writes nothing to the workspace. `search` and `read` append one line each to
a log beside the zone's index, named after it, so the `.recall.sqlite*` ignore
line keeps it out of git and check.py's recall check refuses it in a commit.
The log holds query words: it is never written for the root scope, and never
into System/. Invented names only: the demo's Acme Corp, Birch & Co and the
house, and the fixtures' Acme and Birch.
"""

from __future__ import annotations

import datetime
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
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from fixtures import GIT_ENV, commit_all, git_init, write  # noqa: E402
from test_recall import ACME, BIRCH, Base  # noqa: E402

import check  # noqa: E402
import garrick_lib  # noqa: E402
import recall  # noqa: E402

REPO = HERE.parent
DEMO = REPO / "examples" / "demo"
FIXTURE = HERE / "recall_eval" / "demo.json"
BASELINE = HERE / "recall_eval" / "baseline.json"
LOG = Path("Zones") / "Work" / (recall.INDEX_NAME + ".log")


def demo_context() -> str:
    """System/context.md for the demo, from its config, every zone walled as the installer makes it."""
    cfg = json.loads((DEMO / "config.json").read_text(encoding="utf-8"))
    rows = ["# Context", "", "## Me", "", "%s. %s" % (cfg["owner"]["name"], cfg["owner"]["description"]), "",
            "## Zones", "", "| Zone | Holds | Walled |", "|---|---|---|"]
    rows += ["| %s | %s | yes |" % (z["name"], z["holds"]) for z in cfg["zones"]]
    rows += ["", "## Parties", "", "| Party | What it is | Zone | Tag | Domains |", "|---|---|---|---|---|"]
    rows += ["| %s | %s | %s | `%s` | %s |" % (p["name"], p["what"], p["zone"], p["tag"], ", ".join(p["domains"]))
             for p in cfg["parties"]]
    rows += ["", "## People", "", "| Name | Party | Role |", "|---|---|---|"]
    rows += ["| %s | `%s` | %s |" % (p["name"], p["party"], p["role"]) for p in cfg["people"]]
    rows += ["", "## Aliases", "", "| Heard | Means |", "|---|---|"]
    rows += ["| %s | %s |" % (a["heard"], a["means"]) for a in cfg["aliases"]]
    return "\n".join(rows) + "\n"


def demo_workspace(target: Path) -> Path:
    """The demo's notes and wikis as its content/ tree holds them, with its context, and no install:
    what Recall reads, nothing more."""
    for top in ("Zones", "Wikis"):
        shutil.copytree(str(DEMO / "content" / top), str(target / top))
    write(target / "System" / "context.md", demo_context())
    write(target / "System" / "rules.md", "# Rules\n")            # what marks a workspace's root
    return target.resolve()


def tree(root: Path):
    """Every file under root, with its size and modified time."""
    out = {}
    for dirpath, _, names in os.walk(str(root)):
        for name in names:
            p = Path(dirpath) / name
            st = p.stat()
            out[p.relative_to(root).as_posix()] = (st.st_size, st.st_mtime_ns)
    return out


def at(days_ago: float) -> str:
    when = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=days_ago)
    return when.strftime("%Y-%m-%dT%H:%M:%SZ")


class LogTest(Base):
    def log_rows(self, rel=LOG):
        path = self.root / rel
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.is_file() else []

    def test_a_search_and_a_read_each_append_one_line_beside_the_zones_index(self):
        found = self.find("quokkaplan")
        self.assertTrue(found)
        rows = self.log_rows()
        self.assertEqual(1, len(rows))
        self.assertEqual(("search", "work", "quokkaplan", [r.id for r in found]),
                         (rows[0]["op"], rows[0]["scope"], rows[0]["q"], rows[0]["ids"]))
        self.assertTrue(rows[0]["at"].endswith("Z"))
        self.assertIsNotNone(recall.read(found[0].id, project=ACME, root=self.root))
        rows = self.log_rows()
        self.assertEqual(2, len(rows))
        self.assertEqual(("read", found[0].id, [found[0].id]), (rows[1]["op"], rows[1]["q"], rows[1]["ids"]))
        self.assertEqual((self.root / LOG).parent, (self.root / "Zones" / "Work" / recall.INDEX_NAME).parent)
        self.assertEqual(0o600, (self.root / LOG).stat().st_mode & 0o777)

    def test_the_root_scope_writes_no_log_and_a_zone_session_never_writes_into_system(self):
        self.find("quokkaplan", None)
        self.assertEqual([], [p for p in self.root.rglob("*.log")])           # the root scope: no log anywhere
        self.find("quokkaplan")
        self.find("wombatplan", BIRCH)
        self.assertEqual([], list((self.root / "System").glob(".recall*")))
        self.assertEqual([], list(self.root.glob(".recall*")))
        self.assertEqual({"Zones/Work/.recall.sqlite.log", "Zones/Personal/.recall.sqlite.log"},
                         {p.relative_to(self.root).as_posix() for p in self.root.rglob("*.log")})
        # A root session that names a zone's scope writes no log: its words may come from any zone, so they
        # never land in that zone's folder, nor in System/ (review L2).
        recall.search("numbat", project=None, root=self.root, scope="work")
        recall.read(self.find("quokkaplan")[0].id, project=None, root=self.root, scope="work")
        self.assertEqual([], list((self.root / "System").glob(".recall*")))
        self.assertNotIn("numbat", [r["q"] for r in self.log_rows()])
        self.assertEqual(["search", "search"], [r["op"] for r in self.log_rows()])

    def test_a_root_session_naming_a_zone_on_the_command_line_writes_no_log(self):
        self.cli(self.root, "search", "numbat", "--scope", "work", env=self.at_root)
        self.cli(self.root, "search", "numbat", env=dict(self.at_root, **{recall.SCOPE_ENV: "work"}))
        self.assertEqual([], [p for p in self.root.rglob("*.log")])
        # the zone's own session, on the command line, still counts its searches
        self.cli(self.root / ACME, "search", "quokkaplan")
        self.assertEqual(["quokkaplan"], [r["q"] for r in self.log_rows()])

    def test_a_root_session_whose_shell_stands_in_a_zones_project_writes_no_log(self):
        # N4 (0.98.0 confirmation): the harness opened the session at the root (or in System/); its shell moved into a Work project
        found = self.cli(self.root / ACME, "search", "numbat", env=self.at_root)
        self.assertEqual(0, found[0], found)
        self.cli(self.root / ACME, "read", self.find("quokkaplan", None)[0].id, env=self.at_root)
        self.cli(self.root / ACME, "search", "numbat", env={"CLAUDE_PROJECT_DIR": str(self.root / "System")})
        self.assertEqual([], [p for p in self.root.rglob("*.log")])
        # a session opened in the project itself still counts its searches
        self.cli(self.root / ACME, "search", "quokkaplan", env={"CLAUDE_PROJECT_DIR": str(self.root / ACME)})
        self.assertEqual(["quokkaplan"], [r["q"] for r in self.log_rows()])

    def test_a_log_left_in_system_is_removed_and_a_zones_log_is_kept(self):
        planted = write(self.root / "System" / (recall.INDEX_NAME + ".log"), '{"q": "quokkaplan"}\n')
        self.find("quokkaplan")
        self.assertFalse(planted.exists())
        self.assertTrue((self.root / LOG).is_file())
        recall.build(self.root, rebuild=True)
        self.assertTrue((self.root / LOG).is_file())

    def test_the_log_is_ignored_like_the_index_and_refused_in_a_commit(self):
        zone = self.root / "Zones" / "Work"
        shutil.rmtree(str(zone / ".git"), ignore_errors=True)
        git_init(zone)
        recall._IGNORED.clear()
        write(zone / ".gitignore", garrick_lib.RECALL_IGNORES)
        self.find("quokkaplan")
        self.assertTrue((self.root / LOG).is_file())
        ignored = subprocess.run(["git", "-C", str(zone), "check-ignore", "-q", str(self.root / LOG)], env=GIT_ENV)
        self.assertEqual(0, ignored.returncode)
        commit_all(zone)
        self.assertEqual([], [f for f in check.run_checks(self.root) if f.check == "recall"])
        (zone / ".gitignore").unlink()
        commit_all(zone)                                    # no ignore file: the log is committed
        found = [f for f in check.run_checks(self.root) if f.check == "recall"]
        self.assertIn("Zones/Work/.recall.sqlite.log", {f.path for f in found})
        self.assertEqual({"error"}, {f.severity for f in found})

    def test_no_ignore_line_means_no_log(self):
        zone = self.root / "Zones" / "Work"
        shutil.rmtree(str(zone / ".git"), ignore_errors=True)
        git_init(zone)
        recall._IGNORED.clear()
        recall._IGNORE_SAID.clear()
        with mock.patch("sys.stderr"):
            self.assertTrue(self.find("quokkaplan"))
        self.assertFalse((self.root / LOG).exists())

    def test_an_ignore_line_for_the_index_alone_means_no_log(self):
        """git ignores the index by another pattern than Garrick's block (review L1): the log asks for itself."""
        zone = self.root / "Zones" / "Work"
        shutil.rmtree(str(zone / ".git"), ignore_errors=True)
        git_init(zone)
        recall._IGNORED.clear()
        recall._IGNORE_SAID.clear()
        write(zone / ".gitignore", "*.sqlite\n.recall.sqlite-*\n.sessions/\n")
        with mock.patch("sys.stderr"):
            self.assertTrue(self.find("quokkaplan"))
        self.assertTrue((zone / recall.INDEX_NAME).is_file())
        self.assertFalse((self.root / LOG).exists())

    def test_lines_older_than_ninety_days_go_when_the_next_is_appended(self):
        old = {"at": at(100), "scope": "work", "op": "search", "q": "oldword", "ids": []}
        young = {"at": at(10), "scope": "work", "op": "search", "q": "youngword", "ids": []}
        write(self.root / LOG, json.dumps(old) + "\n" + json.dumps(young) + "\n")
        self.find("quokkaplan")
        self.assertEqual(["youngword", "quokkaplan"], [r["q"] for r in self.log_rows()])
        self.assertEqual([], list((self.root / LOG).parent.glob("*.log.new-*")))

    def test_log_false_and_an_unknown_id_write_what_they_say(self):
        recall.search("quokkaplan", project=ACME, root=self.root, log=False)
        self.assertEqual([], self.log_rows())
        self.assertIsNone(recall.read("work:Zones/Personal/Birch Entry/x.md", project=ACME, root=self.root))
        self.assertEqual([("read", [])], [(r["op"], r["ids"]) for r in self.log_rows()])

    def test_the_log_report_counts_reads_of_top_results(self):
        rows = [{"at": at(1.0), "op": "search", "q": "a", "ids": ["x:1", "x:2"]},
                {"at": at(0.99), "op": "read", "q": "x:2", "ids": ["x:2"]},
                {"at": at(0.9), "op": "search", "q": "b", "ids": ["x:3"]},
                {"at": at(0.8), "op": "search", "q": "c", "ids": ["x:4"]},
                {"at": at(0.79), "op": "read", "q": "x:9", "ids": ["x:9"]},
                {"at": at(0.5), "op": "search", "q": "d", "ids": ["x:5"]},
                {"at": at(0.1), "op": "read", "q": "x:5", "ids": ["x:5"]}]       # long after: counts as no read
        write(self.root / LOG, "".join(json.dumps(dict(r, scope="work")) + "\n" for r in rows))
        report = recall.log_report(self.root, recall.Scope("zone", "Work"))
        self.assertEqual([{"zone": "Work", "searches": 4, "read_top": 1, "read_other": 1, "no_read": 2, "reads": 3}], report)
        code, out, _ = self.cli(self.root / ACME, "eval", "--log")
        self.assertEqual(0, code)
        self.assertIn("Work: 4 searches; 1 followed by a read of a top-5 result, 1 by a read of another, 2 by no read.", out)
        self.assertNotIn("Personal", out)                     # a zone session reads its own zone's log only


class EvalTest(Base):
    def fixture(self):
        return {"today": "2026-04-01", "questions": [
            {"id": "a", "q": "quokkaplan", "scope": "work", "answers": ["Wikis/Meetings/wiki/sources/260310-acme-kickoff.md"]},
            {"id": "b", "q": "wombatplan", "scope": "personal", "answers": ["Wikis/Meetings/wiki/sources/260312-birch-kickoff.md"]},
            {"id": "c", "q": "wombatplan", "scope": "work", "answers": ["Wikis/Meetings/wiki/sources/260312-birch-kickoff.md"]},
            {"id": "d", "q": "renewal bands", "scope": "work", "answers": [ACME + "/Threads/Pricing/Pricing.md"]},
            {"id": "e", "q": "anything", "scope": "nowhere", "answers": ["x.md"]}]}

    def test_eval_reports_the_rank_and_writes_nothing(self):
        before = tree(self.root)
        report = recall.evaluate(self.fixture(), self.root, recall.ROOT)
        self.assertEqual(before, tree(self.root))             # no index, no log: the workspace as it was
        got = {r["id"]: (r["run"], r["rank"], r["top5"], r["top10"]) for r in report["questions"]}
        self.assertEqual((True, 1, True, True), got["a"])
        self.assertEqual((True, 1, True, True), got["b"])
        self.assertEqual((True, None, False, False), got["c"])    # behind the wall: never found
        self.assertEqual(1, got["d"][1])
        self.assertEqual((False, None, False, False), got["e"])
        self.assertEqual({"questions": 5, "run": 4, "top5": 3, "top10": 3, "missed": 1, "not_run": 1}, report["total"])

    def test_an_index_already_there_is_read_and_left_as_it_was(self):
        self.find("quokkaplan")
        (self.root / LOG).unlink()
        before = tree(self.root)
        self.assertTrue((self.root / "Zones" / "Work" / recall.INDEX_NAME).is_file())
        write_after = recall.evaluate(self.fixture(), self.root, recall.ROOT)
        self.assertEqual(before, tree(self.root))
        self.assertEqual(1, {r["id"]: r["rank"] for r in write_after["questions"]}["a"])

    def test_two_runs_on_one_index_give_the_same_numbers(self):
        self.assertEqual(recall.evaluate(self.fixture(), self.root, recall.ROOT),
                         recall.evaluate(self.fixture(), self.root, recall.ROOT))

    def test_a_zone_session_runs_its_own_scopes_questions_and_reads_nothing_its_search_does_not(self):
        """Two zones, both walled: the test from Work reads only what a search from Work reads."""
        real = recall.read_text

        def reading(seen):
            def read_text(path):
                seen.add(Path(path).resolve().relative_to(self.root).as_posix())
                return real(path)
            return read_text
        by_search, by_eval = set(), set()
        with mock.patch.object(recall, "read_text", reading(by_search)):
            for q in ("quokkaplan", "wombatplan", "renewal bands"):
                recall.search(q, project=ACME, root=self.root, log=False)
        with mock.patch.object(recall, "read_text", reading(by_eval)):
            report = recall.evaluate(self.fixture(), self.root, recall.Scope("zone", "Work"))
        got = {r["id"]: (r["run"], r["why"]) for r in report["questions"]}
        self.assertEqual((False, "not this session's scope"), got["b"])
        self.assertTrue(got["a"][0] and got["c"][0])
        self.assertTrue(by_eval)
        self.assertEqual(set(), by_eval - by_search)
        self.assertEqual([], [p for p in by_eval if p.startswith("Zones/Personal/")])

    def test_the_command_line_takes_the_sessions_scope(self):
        path = write(self.tmp / "fixture.json", json.dumps(self.fixture()))
        code, out, _ = self.cli(self.root / ACME, "eval", str(path))
        self.assertEqual(0, code)
        self.assertIn("not run: not this session's scope", out)
        self.assertIn("5 questions: 2 in the top 5, 2 in the top 10, 1 missed; 2 not run.", out)
        code, out, _ = self.cli(self.root, "eval", str(path), "--json", env=self.at_root)
        self.assertEqual(0, code)
        self.assertEqual(3, json.loads(out)["total"]["top10"])
        self.assertEqual([], [p for p in self.root.rglob("*.log")])
        code, _, err = self.cli(self.root / ACME, "eval")
        self.assertEqual(2, code)


class OnOpen(Base):
    thread = ACME + "/Threads/Pallet Forecast/Pallet Forecast.md"

    def setUp(self):
        super().setUp()
        self.set_flags()
        write(self.root / self.thread, "# Pallet Forecast\n\n[[Rates]]\n")

    def line(self, *args, cwd=ACME, env=None, path=None, build=True):
        """What the command prints. The check reads the index as it was built and builds none (R1), so one is built here first."""
        if build:
            recall.build(self.root)
        code, out, err = self.cli(self.root / cwd, "related", path or self.thread, "--on-open", *args, env=env)
        self.assertEqual((0, ""), (code, err))
        return out

    def test_links_both_ways_and_a_search_with_each_zone_and_no_writes(self):
        write(self.root / ACME / "Rates.md", "# Freight rates\n")
        write(self.root / ACME / "Calendar.md", "# Calendar\n\n[[Pallet Forecast]]\n")
        write(self.root / "Wikis/Knowledge/wiki/sources/ship.md", "# Shipping\n\nPallet forecast for June.\n")
        recall.build(self.root)
        before = tree(self.root)
        out = self.line(build=False)
        self.assertEqual(1, len(out.splitlines()))
        for name in ("Freight rates (Work)", "Calendar (Work)", "Shipping (Knowledge)"):
            self.assertIn(name, out)
        self.assertEqual("Three related notes, want them?\n", self.line("--voice", build=False))
        self.assertEqual(before, tree(self.root))

    def test_the_thread_zone_applies_even_at_the_root_and_when_a_wall_changes(self):
        before = self.line()
        self.assertEqual("", before)
        write(self.root / BIRCH / "Rates.md", "# Freight rates\nPallet forecast\n")
        self.assertEqual(before, self.line())
        self.assertEqual("", self.line("--voice"))
        self.assertEqual("", self.line(cwd="", env=self.at_root))
        self.assertEqual("", self.line(cwd=BIRCH))
        self.assertEqual("", self.line(cwd="", env=dict(self.at_root, GARRICK_RECALL_SCOPE="personal")))
        self.set_flags(personal=False)
        recall.build(self.root)
        self.assertIn("Freight rates (Personal)", self.line())
        self.assertEqual("One related note, want it?\n", self.line("--voice"))
        self.set_flags()
        recall.build(self.root)
        snapshot = tree(self.root)
        self.assertEqual("", self.line(cwd="", env=self.at_root, build=False))
        self.assertEqual("", self.line("--voice", build=False))
        self.assertEqual(snapshot, tree(self.root))

    def test_voice_offer_rechecks_the_wall_and_switch_before_naming_notes(self):
        write(self.root / ACME / "Rates.md", "# Rates\n")
        write(self.root / BIRCH / "Private.md", "# Private rates\nPallet forecast\n")
        write(self.root / ACME / "Shipping.md", "# Shipping\nPallet forecast\n")
        self.set_flags(personal=False)
        self.assertEqual("Three related notes, want them?\n", self.line("--voice"))
        self.set_flags()  # A yes arrives after the wall changed.
        self.assertIn("Rates (Work)", self.line())
        self.assertNotIn("Private", self.line())
        self.assertEqual("Two related notes, want them?\n", self.line("--voice"))
        write(self.root / "System/garrick-settings.json", '{"memory":{"related":false}}')
        self.assertEqual("", self.line())
        self.assertEqual("", self.line("--voice"))

    def test_command_line_voice_and_written_forms_read_the_same_switch(self):
        write(self.root / ACME / "Rates.md", "# Rates\n")
        command = [sys.executable, "-B", str(REPO / "template/System/tools/recall.py"),
                   "related", self.thread, "--on-open"]
        env = dict(os.environ, CLAUDE_PROJECT_DIR=str(self.root / ACME))
        env.pop("GARRICK_RECALL_SCOPE", None)
        for enabled in (False, True):
            write(self.root / "System/garrick-settings.json", json.dumps({"memory": {"related": enabled}}))
            recall.build(self.root)
            before = tree(self.root)
            for flags, line in ((["--voice"], "One related note, want it?\n"), ([], "Related notes: Rates (Work)\n")):
                run = subprocess.run(command + flags, cwd=self.root / ACME, env=env, capture_output=True, text=True)
                self.assertEqual((0, line if enabled else "", ""), (run.returncode, run.stdout, run.stderr))
            self.assertEqual(before, tree(self.root))

    def test_a_one_word_thread_name_needs_the_word_in_a_title_or_a_link(self):
        notes = ACME + "/Threads/Notes/Notes.md"
        write(self.root / notes, "# Notes\n")
        for n in range(6):
            write(self.root / ACME / ("Minutes %d.md" % n), "# Minutes %d\nSome notes for the week\n" % n)
        self.assertEqual("", self.line(path=notes))
        self.assertEqual("", self.line("--voice", path=notes))
        write(self.root / ACME / "Notes on rates.md", "# Notes on rates\n")
        self.assertEqual("Related notes: Notes on rates (Work)\n", self.line(path=notes))
        write(self.root / notes, "# Notes\n\n[[Minutes 3]]\n")
        self.assertEqual("Related notes: Minutes 3 (Work); Notes on rates (Work)\n", self.line(path=notes))

    def test_titles_are_joined_with_semicolons(self):
        write(self.root / ACME / "Freight rates.md", "# Freight rates\nPallet forecast\n")
        write(self.root / ACME / "Shipping plan.md", "# Shipping plan\nPallet forecast\n")
        out = self.line()
        self.assertEqual(1, out.count("; "))
        self.assertNotIn(", ", out)

    def test_a_meeting_of_another_walled_zone_linked_from_the_thread_is_never_named_or_counted(self):
        write(self.root / "Wikis/Meetings/wiki/sources/261201-birch-sync.md",
              "---\ntitle: Birch sync\nzone: Personal\n---\n\n# Birch sync\nPallet forecast\n")
        write(self.root / self.thread, "# Pallet Forecast\n\n[[Rates]] [[Birch sync]] [[Meetings/wiki/sources/261201-birch-sync]]\n")
        write(self.root / ACME / "Rates.md", "# Rates\n")
        for flags in ([], ["--voice"]):
            out = self.line(*flags)
            self.assertNotIn("Birch", out)
            self.assertIn("Rates (Work)" if not flags else "One related note, want it?", out)
        self.set_flags(personal=False)
        recall.build(self.root)
        self.assertIn("Birch sync", self.line())
        self.set_flags()
        self.assertNotIn("Birch", self.line())

    def test_one_offer_per_note_at_most_three(self):
        write(self.root / ACME / "Rates.md", "# Rates\n[[Pallet Forecast]]\n")
        self.assertEqual("Related notes: Rates (Work)\n", self.line())
        for n in range(6):
            write(self.root / ACME / ("plan%d.md" % n), "# Plan %d\nPallet forecast\n" % n)
        self.assertEqual(3, self.line().count("(Work)"))
        self.assertEqual(1, self.line().count("Rates (Work)"))

    def test_no_guess_from_a_partial_match_or_a_missing_thread(self):
        write(self.root / "Zones/Work/Todo.md", "# Work to do\n[[Pallet Forecast]]\n")
        write(self.root / ACME / "Health.md", "# Weather forecast\n")
        write(self.root / ACME / "Old.md", "---\nsuperseded: Later\n---\n# Pallet forecast\n")
        write(self.root / ACME / "archive/Past.md", "# Pallet forecast\n")
        self.assertEqual("", self.line())
        self.assertEqual("", self.line("--voice"))
        self.assertEqual("", self.line(path=self.thread.replace("Pallet", "Missing")))
        self.assertEqual("", self.line(path=ACME + "/Health.md"))

    def test_no_line_with_the_setting_off_or_the_gate_unreadable(self):
        write(self.root / ACME / "Rates.md", "# Rates\n")
        self.assertTrue(self.line())
        for value in (None, float("nan"), 0, "0"):
            with mock.patch.object(recall, "OPEN_GATE", value):
                self.assertEqual("", self.line())
        cfg = self.root / "System/garrick-settings.json"
        for text in ('{"memory":{"related":false}}', '{"memory":{"related":"yes"}}', "{"):
            write(cfg, text)
            with mock.patch.object(recall, "Index", side_effect=AssertionError("read while off")):
                self.assertEqual("", self.line(build=False))
                self.assertEqual("", self.line("--voice", build=False))

    def opened(self):
        """on_open() itself, with every refresh of an index counted."""
        runs = []
        real = recall.Refresher.run

        def counted(refresher, *args, **kwargs):
            runs.append(refresher.scope.key)
            return real(refresher, *args, **kwargs)
        with mock.patch.object(recall.Refresher, "run", counted):
            said = recall.on_open(self.root, recall.Scope("zone", "Work"), self.thread, False)
        return said, len(runs)

    def test_a_stale_index_gives_no_line_and_is_not_rebuilt(self):
        write(self.root / ACME / "Rates.md", "# Rates\n")
        recall.build(self.root)
        self.assertEqual(("Related notes: Rates (Work)", 0), self.opened())
        self.set_flags(personal=False)                  # the walls changed: the index is stale
        self.assertEqual(("", 0), self.opened())

    def test_no_index_gives_no_line_and_none_is_built(self):
        write(self.root / ACME / "Rates.md", "# Rates\n")
        before = tree(self.root)
        self.assertEqual(("", 0), self.opened())
        self.assertEqual(before, tree(self.root))

    def test_a_note_changed_since_the_build_is_left_out_without_a_refresh(self):
        """The index's row says what the note was. A note that moved to another zone since is never named from it."""
        page = self.root / "Wikis/Meetings/wiki/sources/261201-acme-sync.md"
        write(page, "---\ntitle: Acme sync\nzone: Work\n---\n\n# Acme sync\nPallet forecast\n")
        write(self.root / ACME / "Rates.md", "# Rates\n")
        recall.build(self.root)
        self.assertIn("Acme sync", self.opened()[0])
        write(page, "---\ntitle: Acme sync\nzone: Personal\n---\n\n# Acme sync\nPallet forecast\n")
        self.assertEqual(("Related notes: Rates (Work)", 0), self.opened())
        (self.root / ACME / "Rates.md").unlink()
        self.assertEqual(("", 0), self.opened())

    def test_the_skill_offers_before_reading_and_saves_nothing(self):
        skill = (REPO / "template/System/skills/threads/reference/open.md").read_text(encoding="utf-8")
        for words in ("--on-open", "--voice", "on a yes", "Never save"):
            self.assertIn(words, skill)


class DemoFixtureTest(unittest.TestCase):
    """The twenty questions on the demo workspace, and the keyword-only baseline they were first run at."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        cls.root = demo_workspace(cls.tmp / "ws")
        cls.fixture = recall.load_fixture(FIXTURE)
        cls.report = recall.evaluate(cls.fixture, cls.root, recall.ROOT)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(str(cls.tmp), ignore_errors=True)

    def test_on_open_uses_the_demo_answers_as_its_score_gate(self):
        # The last first answer in the demo still counts. The next rank does not.
        ranks = [row["rank"] for row in self.report["questions"]]
        self.assertTrue(all(ranks))
        self.assertTrue(hasattr(recall, "OPEN_GATE"))
        self.assertEqual(1.0 / (recall.RRF_K + max(ranks) + 1), recall.OPEN_GATE)

    def test_twenty_questions_each_with_a_scope_and_answers_that_exist(self):
        qs = self.fixture["questions"]
        self.assertEqual(20, len(qs))
        self.assertEqual(20, len({q["id"] for q in qs}))
        self.assertEqual({"work", "birch", "personal"}, {q["scope"] for q in qs})
        for q in qs:
            self.assertTrue(q["q"] and q["answers"], q["id"])
            for a in q["answers"]:
                self.assertTrue((DEMO / "content" / a).is_file(), a)
                self.assertNotIn("/Inbox/", a)
                zone = a.split("/")[1] if a.startswith("Zones/") else None
                self.assertIn(zone, (None, q["scope"].capitalize()), "%s answers from another zone" % q["id"])

    def test_every_question_runs_and_two_runs_give_the_same_numbers(self):
        self.assertEqual(20, self.report["total"]["run"])
        self.assertEqual(self.report, recall.evaluate(self.fixture, self.root, recall.ROOT))
        self.assertEqual([], [p for p in tree(self.root) if ".recall" in p])

    def test_no_question_that_passed_at_the_baseline_fails_now(self):
        """The gate for any change to ranking or results (#869, #761): a question in the
        top 10 at the baseline is in the top 10 now."""
        base = json.loads(BASELINE.read_text(encoding="utf-8"))
        now = {r["id"]: r for r in self.report["questions"]}
        for top in ("top5", "top10"):
            lost = [q for q in base[top] if not now[q][top]]
            self.assertEqual([], lost, "questions in the %s at the baseline and not now" % top)
        self.assertEqual(sorted(base["top10"]), sorted(base["ranks"]))


if __name__ == "__main__":
    unittest.main()
