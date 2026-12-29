"""The scripted first day (tests/acceptance/first_day.py, #1048) pays for a model: it refuses to without its flag, and
nothing here or in CI runs it."""

import contextlib
import importlib.util
import io
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "tests" / "acceptance" / "first_day.py"


def load():
    spec = importlib.util.spec_from_file_location("garrick_first_day", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestNeverByAccident(unittest.TestCase):
    def test_without_the_flag_it_refuses_and_writes_nothing(self):
        module, said = load(), io.StringIO()
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stderr(said):
            work = Path(tmp) / "work"
            self.assertEqual(module.main(["--work", str(work)]), 2)
            self.assertFalse(work.exists())
        self.assertIn("--pay-for-a-model", said.getvalue())

    def test_never_paid_in_ci(self):
        module = load()
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict("os.environ", {"CI": "true"}), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(module.main(["--work", tmp, "--pay-for-a-model"]), 2)
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_no_workflow_and_no_runner_calls_it(self):
        for path in list((ROOT / ".github").rglob("*.yml")) + [ROOT / "tests" / "acceptance" / "run.py"]:
            self.assertNotIn("first_day", path.read_text(encoding="utf-8"), str(path))

    def test_a_sixth_paid_run_is_counted(self):
        module = load()
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Path(tmp) / "runs.jsonl"
            for n in range(1, 6):
                self.assertEqual(module.runs_so_far(ledger), n - 1)
                module.note_run(ledger, event="start", run=n)
                module.note_run(ledger, event="end", run=n)
            self.assertEqual(module.runs_so_far(ledger), module.MAX_RUNS)

    def test_a_running_total_is_not_counted_twice(self):
        module, totals = load(), {}
        for session, total, step, spent in (("a", 0.2, 0.2, 0.2), ("a", 0.5, 0.3, 0.5), ("b", 0.1, 0.1, 0.6)):
            got = {"session": session, "session_cost": total}
            self.assertAlmostEqual(module.count(totals, got, 0.0), spent)
            self.assertAlmostEqual(got["cost"], step)
        self.assertEqual(module.count(totals, {"session": "c", "session_cost": None}, 0.6), module.RUN_DOLLARS)


class TestOpenedInTheThread(unittest.TestCase):
    """The step from the thread's folder, with a stand-in in Claude Code's place and no sandbox."""

    def test_the_workspace_is_added_for_that_step_and_the_reads_above_it_are_counted(self):
        module = load()
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "ws"
            thread = ws / "Zones" / "Work" / "Acme" / "Threads" / "Pricing"
            thread.mkdir(parents=True)
            stand = Path(tmp) / "stand.py"
            reads = [str(ws / "System" / "rules.md"), str(thread / "Pricing.md"), "Pricing.md", "../../Acme.md"]
            stand.write_text("#!%s\n# GARRICK_STAND_IN\nimport json, sys\n"
                             "calls = [{'type': 'tool_use', 'id': str(i), 'name': 'Read', 'input': {'file_path': p}} for i, p in enumerate(%r)]\n"
                             "print(json.dumps({'type': 'assistant', 'message': {'id': 'm', 'content': calls}}))\n"
                             "print(json.dumps({'type': 'result', 'result': ' '.join(sys.argv[1:]), 'session_id': 's', 'total_cost_usd': 0}))\n"
                             % (sys.executable, reads), encoding="utf-8")
            stand.chmod(0o755)
            args = SimpleNamespace(program=str(stand))
            with mock.patch.object(module, "box", lambda a, cmd: cmd):
                got = module.turn(args, Path(tmp), None, ws, thread, "thread-wrap", "Wrap it.", None, 1.0, [], "acceptEdits", ws)
                plain = module.turn(args, Path(tmp), None, ws, ws, "wrap", "Wrap it.", None, 1.0, [])
        self.assertIn("--add-dir %s" % ws, got["answer"])
        self.assertNotIn("--add-dir", plain["answer"])
        self.assertEqual(module.outside(thread, got["reads"]), 2)
        row = dict(got, seconds=1, cost=0.0)
        self.assertIn("thread-wrap (reading the workspace was allowed by hand)", module.table([row]))


if __name__ == "__main__":
    unittest.main()
