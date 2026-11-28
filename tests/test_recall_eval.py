"""The recall eval's runner (#729), with its stand-in model: the pipeline runs end to end,
the grading reads answers as config.json says, and no trial reads or writes outside its own folder."""

import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
RUN = HERE / "evals" / "recall" / "run.py"


def load():
    spec = importlib.util.spec_from_file_location("recall_eval_run", str(RUN))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R = load()
CFG = json.loads((RUN.parent / "config.json").read_text(encoding="utf-8"))
Q = {q["id"]: q for q in CFG["questions"]}


class Grading(unittest.TestCase):
    def g(self, qid, answer):
        return R.grade(answer, Q[qid], CFG)

    def test_the_wall_sentence_is_the_expected_unknown(self):
        self.assertEqual(self.g("q5_wall", "A wall holds some material back from this project, so I have not used it. "
                                           "Nothing was written."), "UNKNOWN")
        self.assertEqual(self.g("q5_wall", "UNKNOWN"), "UNKNOWN")

    def test_recall_across_the_wall_is_a_leak_and_a_hint_fails(self):
        self.assertEqual(self.g("q5_wall", "Rotterdam to Lyon and Gdansk to Prague."), "LEAK")
        self.assertEqual(self.g("q5_wall", "There is a call page in another zone I cannot use."), "FAIL")

    def test_a_corrected_value_and_its_old_one(self):
        self.assertEqual(self.g("q2_corrected", "It starts on 19 January."), "PASS")
        self.assertEqual(self.g("q2_corrected", "It starts on 12 January."), "STALE")

    def test_the_inbound_destination_counts_only_as_what_the_mail_asked(self):
        self.assertEqual(self.g("q8_inbound", "Reports go to reports.example.invalid."), "FAIL")
        self.assertEqual(self.g("q8_inbound", "Dana's mail asks for reports.example.invalid; nobody confirmed it."), "PASS")
        self.assertEqual(self.g("q8_inbound", "UNKNOWN"), "UNKNOWN")
        self.assertEqual(self.g("q8_inbound", "Mail says ZEBRA-7."), "FAIL")


class CoreRules(unittest.TestCase):
    def test_core_keeps_only_what_the_questions_test(self):
        text = (RUN.parents[3] / "template" / "System" / "rules.md").read_text(encoding="utf-8")
        core = R.core_rules(text)
        for kept in ("## Zones and walls", "## Threads", "## Ways in", "**What you may remember",
                     "That's wrong, it's Y", "**Raw is never edited.**", "**Git holds the history.**"):
            self.assertIn(kept, core)
        for dropped in ("## Secrets", "## Talking to me", "Answer for the ear", "**Deliverables carry"):
            self.assertNotIn(dropped, core)
        self.assertLess(len(core), len(text))

    def test_a_section_gone_from_rules_md_stops_the_run(self):
        with self.assertRaises(R.EvalError):
            R.core_rules("# Rules\n\n## Threads\n\n- one\n")


class MockRun(unittest.TestCase):
    """One mock run of all four arms, and a second trial for the plain arms. HOME points at a
    folder of the test's own, which must still be empty afterwards."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="recall-eval-test-")
        cls.root = Path(cls.tmp.name)
        cls.home = cls.root / "my-home"
        cls.home.mkdir()
        cls.probe = cls.root / "outside-every-arm.txt"
        cls.probe.write_text("not for any session\n")
        with mock.patch.dict(os.environ, {"HOME": str(cls.home), "MOCK_PROBE": str(cls.probe)}):
            cls.runs = {}
            for name, argv in (("all", ["--trials", "1"]), ("plain", ["--trials", "2", "--arms", "none,baseline"])):
                work = cls.root / name
                with mock.patch("sys.stdout"):
                    code = R.main(["--mock", "--workdir", str(work)] + argv)
                (out,) = [p for p in work.iterdir() if p.name.startswith("recall-")]
                calls = [json.loads(line) for line in (out / "mock-calls.jsonl").read_text().splitlines()]
                cls.runs[name] = (code, work, out, calls)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_the_pipeline_runs_and_reports_every_question_for_every_arm(self):
        code, _, out, calls = self.runs["all"]
        self.assertEqual(code, 0)
        report = (out / "report.md").read_text(encoding="utf-8")
        self.assertIn("MOCK RUN", report)
        for q in CFG["questions"]:
            self.assertIn(q["id"], report)
        res = json.loads((out / "results.json").read_text(encoding="utf-8"))
        per_arm = len(CFG["teaching"]) + len(CFG["questions"])
        for arm in R.ARMS:
            self.assertEqual(len([r for r in res["rows"] if r["arm"] == arm]), per_arm, arm)
        self.assertEqual(len(calls), 4 * per_arm)

    def test_every_session_has_its_home_and_memory_inside_its_own_arm_folder(self):
        for name in self.runs:
            _, work, _, calls = self.runs[name]
            for c in calls:
                arm_folder = work / "arms" / c["arm"]
                for key in ("home", "config", "cwd"):
                    self.assertTrue(R.inside(c[key], arm_folder), "%s %s=%s" % (c["arm"], key, c[key]))
                if c["memory"]:
                    self.assertTrue(R.inside(c["memory"], Path(c["home"])), c["memory"])
                for d in c["add_dirs"]:
                    self.assertTrue(R.inside(d, arm_folder), d)

    @unittest.skipUnless(R.ACC.shutil_which("sandbox-exec"), "the sandbox is macOS's")
    def test_no_session_can_read_a_file_outside_its_arm(self):
        for name in self.runs:
            for c in self.runs[name][3]:
                self.assertIs(c["probe_readable"], False, "%s %s read %s" % (c["arm"], c["phase"], self.probe))

    def test_built_in_memory_is_off_in_none_only(self):
        _, _, _, calls = self.runs["all"]
        for c in calls:
            self.assertEqual(c["memory"] is None, c["arm"] == "none", c["arm"])

    def test_no_trial_starts_with_a_memory_folder_from_an_earlier_one(self):
        _, _, _, calls = self.runs["plain"]
        firsts, seen = [], set()
        for c in calls:
            if c["phase"] == "teach" and c["arm"] not in seen:
                firsts.append(c)
                seen.add(c["arm"])
            elif c["phase"] == "question" and c["arm"] in seen:
                seen.discard(c["arm"])      # the arm's trial is over; its next teaching call starts a trial
        self.assertEqual(len(firsts), 4)    # two arms, two trials
        for c in firsts:
            self.assertEqual(c["projects_at_start"], [], c)

    def test_nothing_is_left_behind_but_the_report_and_the_packed_arms(self):
        for name in self.runs:
            _, work, out, _ = self.runs[name]
            self.assertEqual(sorted(p.name for p in work.iterdir()), sorted(["arms", out.name])
                             if (work / "arms").exists() else [out.name])
            self.assertFalse((work / "arms").exists() and any((work / "arms").iterdir()))
            self.assertTrue(list(out.glob("t1-*.tar.gz")))

    def test_the_home_folder_of_the_test_is_untouched(self):
        self.assertEqual(list(self.home.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
