"""Why the Context tab has a list, or has none (#969): what a run covers, the document's `state`, *Look now*, and a sentence in the pane for
every state.

    cd tests && python3 -m unittest test_context_states
"""
from __future__ import annotations

import contextlib
import datetime as dt
import importlib.util
import io
import json
import os
import re
import shutil
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

from fixtures import GIT_ENV, HAVE_GIT, build_workspace, git, write  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
TOOLS = REPO / "template" / "System" / "tools"
STATUS = REPO / "extras" / "status"
sys.path[:0] = [str(TOOLS), str(STATUS)]
SIX = ["Zones/Work", "Zones/Personal", "Wikis/Meetings", "Wikis/Knowledge"]


def load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


class Base(unittest.TestCase):
    def setUp(self):
        if not HAVE_GIT:
            self.skipTest("git is not installed")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = {k: v for k, v in GIT_ENV.items() if k.startswith("GIT_")}
        env.pop("GIT_DIR", None)
        patch = mock.patch.dict(os.environ, env)
        patch.start()
        self.addCleanup(patch.stop)
        os.environ.pop("GARRICK_HEADLESS", None)
        self.ws = Path(tmp.name).resolve() / "Workspace"
        build_workspace(self.ws)
        shutil.copytree(str(TOOLS), str(self.ws / "System" / "tools"), dirs_exist_ok=True)
        self.nurture = load("garrick_nurture_states", self.ws / "System" / "tools" / "nurture.py")
        self.today = dt.date.today()

    def run_tool(self, *args, today=None):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.nurture.main(list(args) + ["--root", str(self.ws), "--today", (today or self.today).isoformat()])

    def record(self, day=None):
        return json.loads((self.ws / "System" / "generated" / "nurture" / ("%s.json" % (day or self.today).isoformat())).read_text())

    def scoped(self, scopes, today=None):
        args = ["list"]
        for s in scopes:
            args += ["--scope", s]
        self.run_tool(*args, today=today)
        return self.record(today)

    def document(self):
        fq = load("garrick_states_fq", STATUS / "finding_queue.py")
        S = types.SimpleNamespace()
        import context_lines
        import status_reads
        import status_rows
        for m in (status_reads, context_lines, status_rows):
            S.__dict__.update({k: v for k, v in vars(m).items() if not k.startswith("__")})
        S._NURTURE.clear()
        vc = load("garrick_states_vc", self.ws / "System" / "tools" / "view_context.py")
        return vc.document(self.ws, self.today, lambda root, today: fq.build_document(root, S, dt.datetime.now(), C=None))


class WholeRuns(Base):
    def test_a_run_that_names_every_zone_and_wiki_is_whole(self):
        rec = self.scoped(SIX)
        self.assertTrue(rec["debt"]["whole"])
        self.assertEqual(sorted(SIX), sorted(rec["looked"]))

    def test_one_left_out_is_partial(self):
        self.assertFalse(self.scoped(SIX[:-1])["debt"]["whole"])

    def test_a_zone_added_later_makes_the_next_such_run_partial(self):
        self.assertTrue(self.scoped(SIX)["debt"]["whole"])
        (self.ws / "Zones" / "Studio").mkdir()
        self.assertFalse(self.scoped(SIX)["debt"]["whole"])

    def test_a_zone_added_after_a_whole_record_of_an_earlier_day(self):
        yesterday = self.today - dt.timedelta(days=1)
        self.scoped(SIX, today=yesterday)
        (self.ws / "Zones" / "Studio").mkdir()
        self.assertEqual("partial", self.nurture.coverage(self.ws, self.today)["state"])
        self.assertFalse(self.scoped(SIX)["debt"]["whole"])
        self.assertEqual(["Studio"], self.nurture.coverage(self.ws, self.today)["missing"])

    def test_a_scope_written_another_way_still_counts(self):
        ways = ["./Zones/Work/", "Zones/Personal", str(self.ws / "Wikis" / "Meetings"), "Wikis/Meetings/../Knowledge"]
        if (self.ws / "zones").exists():                       # a case-insensitive disk
            ways[1] = "zones/personal"
        rec = self.scoped(ways)
        self.assertTrue(rec["debt"]["whole"], rec["looked"])

    def test_a_folder_above_covers_and_one_below_does_not(self):
        self.assertTrue(self.scoped(["Zones", "Wikis"])["debt"]["whole"])
        shutil.rmtree(str(self.ws / "System" / "generated" / "nurture"))
        rec = self.scoped(["Zones/Work/Acme Review", "Zones/Personal", "Wikis"])
        self.assertFalse(rec["debt"]["whole"])
        self.assertNotIn("Zones/Work", rec["looked"])

    def test_a_record_of_an_older_garrick_that_names_everything_covers_it(self):
        self.scoped(SIX)
        path = self.ws / "System" / "generated" / "nurture" / ("%s.json" % self.today.isoformat())
        rec = json.loads(path.read_text())
        del rec["looked"]
        rec["debt"]["whole"] = False                           # what v0.105.0 wrote for this run
        path.write_text(json.dumps(rec))
        self.assertEqual("whole", self.nurture.coverage(self.ws, self.today)["state"])


class Documents(Base):
    def setUp(self):
        super().setUp()
        write(self.ws / "Zones" / "Work" / "Acme Review" / "Notes.md", "Their tender, see [[Zones/Personal/Todo]].\n")      # a crossing: a question in Work

    def test_no_record_says_so(self):
        doc = self.document()
        self.assertEqual(("none", False, []), (doc["state"], doc["readable"], doc["scopes"]))

    def test_a_partial_record_lists_its_places_and_names_the_others(self):
        self.scoped(["Zones/Work"])
        doc = self.document()
        self.assertEqual("partial", doc["state"])
        self.assertEqual(["Personal", "the Knowledge wiki", "the Meetings wiki"], sorted(doc["missing"]))
        self.assertTrue(doc["readable"])
        self.assertEqual(["Zones/Work"], [s["scope"] for s in doc["scopes"]])

    def test_a_partial_record_with_nothing_to_ask_is_not_readable(self):
        self.scoped(["Zones/Personal"])
        doc = self.document()
        self.assertEqual(("partial", False), (doc["state"], doc["readable"]))

    def test_a_run_that_names_everything_lists_the_questions(self):
        self.scoped(SIX)
        doc = self.document()
        self.assertEqual(("whole", True, []), (doc["state"], doc["readable"], doc["missing"]))
        self.assertIn("Zones/Work", [x["scope"] for x in doc["scopes"]])

    def test_a_whole_workspace_with_nothing_left_is_the_empty_one(self):
        (self.ws / "Zones" / "Work" / "Acme Review" / "Notes.md").unlink()
        for path in (self.ws / "Zones" / "Work" / "Acme Review", self.ws / "Zones" / "Work" / "Birch Entry"):
            shutil.rmtree(str(path))
        self.scoped(SIX)
        doc = self.document()
        self.assertEqual("whole", doc["state"])
        self.assertFalse([t for t in doc["lines"] if t.startswith("Nothing needs you")], "the pane says that itself")

    def test_a_queue_that_cannot_be_built_is_a_fault(self):
        vc = load("garrick_states_vc_f", self.ws / "System" / "tools" / "view_context.py")

        def broken(root, today):
            raise RuntimeError("no")
        for source in (broken, None, lambda r, t: {"api": 9}):
            doc = vc.document(self.ws, self.today, source)
            self.assertEqual(("fault", False), (doc["state"], doc["readable"]))


class LookNow(Base):
    def setUp(self):
        super().setUp()
        self.pa = load("garrick_states_pa", STATUS / "page_action.py")
        self.ops = self.pa.ops_lib(self.ws)

    def spawned(self):
        calls = []
        return calls, mock.patch.object(self.pa.subprocess, "Popen", lambda args, **kw: calls.append((args, kw)))

    def test_it_is_for_the_apps_own_button_alone(self):
        self.assertIn("look-now", self.pa.PAGE_ONLY)
        calls, patch = self.spawned()
        with patch:
            for via in ("ask", "session", "remote", "outbox"):
                got = self.pa.perform(self.ws, {"verb": "look-now"}, self.ops, via=via)[0]
                self.assertFalse(got["ok"], via)
            got = self.pa.perform(self.ws, {"verb": "look-now", "zone": "Work"}, self.ops, via="page")[0]
            self.assertFalse(got["ok"], "a field it does not declare")
        self.assertEqual([], calls)

    def test_it_starts_one_run_over_the_whole_workspace_and_a_second_press_says_so(self):
        import fcntl
        calls, patch = self.spawned()
        with patch:
            got = self.pa.look_now(self.ws)
            self.assertEqual(1, len(calls))
            args, kw = calls[0]
            self.assertEqual(["--root", str(self.ws), "look"], args[2:])
            self.assertEqual("1", kw["env"]["GARRICK_HEADLESS"])
            held = os.open(str(self.ws / "System" / "generated" / "nurture" / "look.lock"), os.O_RDWR)
            try:
                fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)           # the run that is going
                self.assertEqual("running", self.nurture.look_state(self.ws))
                self.assertIn("already", self.pa.look_now(self.ws)["say"])
            finally:
                os.close(held)
        self.assertEqual(1, len(calls))
        self.assertEqual("failed", self.nurture.look_state(self.ws), "a run that ended without saying done")

    def test_the_run_records_the_whole_workspace_commits_nothing_and_says_done(self):
        before = sorted(p.name for p in (self.ws / "Zones").iterdir())
        self.run_tool("look")
        self.assertTrue(self.record()["debt"]["whole"])
        self.assertEqual("", self.nurture.look_state(self.ws))
        self.assertEqual(before, sorted(p.name for p in (self.ws / "Zones").iterdir()))
        self.assertEqual([], self.record()["fixed"])
        self.assertNotIn("claude", (TOOLS / "nurture.py").read_text().split("def main(")[1].split('a.action == "look"')[1][:600])

    def test_a_kept_older_nurture_that_cannot_look_is_said_and_the_pane_hears_of_it(self):
        """Release review Low 13: the run would fail on its first argument, after the press had said that Garrick is looking."""
        write(self.ws / "System" / "tools" / "nurture.py", "# an older one, the user's own\n")
        calls, patch = self.spawned()
        with patch:
            got = self.pa.perform(self.ws, {"verb": "look-now"}, self.ops, via="page")[0]
        self.assertFalse(got["ok"])
        self.assertIn("older than this button", json.dumps(got))
        self.assertEqual([], calls)
        sr = load("garrick_states_sr", STATUS / "status_reads.py")
        said = sr.coverage(self.ws, self.today)
        self.assertEqual(("partial", "failed"), (said["state"], said["look"]))


class TheSentences(unittest.TestCase):
    """Every state the reader can send has words in the pane, and none of the words a person who is not technical cannot use."""

    def setUp(self):
        src = (STATUS / "app" / "AppContext.swift").read_text(encoding="utf-8")
        start = src.index("var whyNoList:")
        self.body = src[start:src.index("func whyPressed()", start)]

    def test_every_state_has_a_case(self):
        vc = load("garrick_states_vc_s", TOOLS / "view_context.py")
        cases = set(re.findall(r'case "([a-z]+)":', self.body))
        self.assertEqual(set(vc.STATES) - {"", "fault"}, cases)
        self.assertIn("default:", self.body)                  # fault, and an older document with no state
        self.assertIn("!loaded", self.body)
        self.assertIn('look == "running"', self.body)
        self.assertIn('look == "failed"', self.body)

    def test_the_words_are_plain(self):
        said = re.findall(r'"((?:[^"\\]|\\.)*)"', self.body)
        sentences = [s for s in said if " " in s]
        self.assertGreaterEqual(len(sentences), 9)
        for s in sentences:
            self.assertNotRegex(s.lower(), r"\b(scope|record|nurture|check|build|python3)\b")
        self.assertIn("Garrick has not looked through your whole workspace yet, so it cannot list what needs you.", sentences)
        self.assertIn("Garrick could not read the list.", sentences)


if __name__ == "__main__":
    unittest.main()
