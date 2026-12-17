"""The owners of the page build's three duties (`extras/status/duties.py`, 0.93.1): the outbox replay, the check's kept
result and the release check each run with no page build, and the read helper runs them when the app asks.

    cd tests && python3 -m unittest test_duties

Fake workspaces and a fake network; invented names only. No test starts a page build or reaches this Mac.
"""
from __future__ import annotations

import ast
import datetime as dt
import fcntl
import importlib.util
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

import live_case as lc  # noqa: E402
import test_outbox as TO  # noqa: E402
import test_release as TR  # noqa: E402
from fixtures import write  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
DUTIES = REPO / "extras" / "status" / "duties.py"
sys.path.insert(0, str(DUTIES.parent))
import duties  # noqa: E402
import status  # noqa: E402

NO_PAGE = mock.patch.object(status, "main", side_effect=AssertionError("a duty must never run the page build"))


def live_words():
    """The helper's sentence for a disk without locks, as live.py sends it: the app's own fallback is the same."""
    return 'let stNoLockWords = "No duty ran: this disk does not allow file locks."'


class TheModule(unittest.TestCase):
    def test_it_imports_nothing_that_draws_the_page(self):
        imported = set()
        for node in ast.walk(ast.parse(DUTIES.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                imported |= {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom):
                imported.add((node.module or "").split(".")[0])
        for bad in ("status", "live", "page_action", "outbox", "release", "socket", "urllib", "http", "ssl"):
            self.assertNotIn(bad, imported, bad)

    def test_it_is_in_the_extras_files_the_installer_copies(self):
        self.assertTrue(DUTIES.is_file())
        self.assertEqual(DUTIES.parent, (REPO / "extras" / "status"))


class NoLocks(unittest.TestCase):
    """L2: a disk that refuses `flock` runs no duty, and says so apart from a duty another runner holds."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.ws = Path(self._tmp.name).resolve() / "Workspace"
        write(self.ws / "System" / "generated" / "keep.txt", "x")

    def refuse(self, code):
        return mock.patch.object(duties.fcntl, "flock", side_effect=OSError(code, "refused"))

    def test_a_refused_lock_is_no_lock_and_runs_nothing(self):
        import errno
        fakes = {n: mock.Mock(side_effect=AssertionError("ran")) for n in duties.DUTIES}
        with self.refuse(errno.ENOLCK):
            done = duties.run(self.ws, duties.DUTIES, **fakes)
        self.assertEqual({n: {"no-lock": True} for n in duties.DUTIES}, done)

    def test_a_lock_held_by_another_runner_is_still_busy(self):
        import errno
        with self.refuse(errno.EWOULDBLOCK):
            done = duties.run(self.ws, ["check"], check=mock.Mock(side_effect=AssertionError("ran")))
        self.assertEqual({"check": {"busy": True}}, done)

    def test_the_command_line_says_it_in_one_line_on_standard_error(self):
        import errno
        import io
        err = io.StringIO()
        with self.refuse(errno.ENOLCK), mock.patch("sys.stderr", err), mock.patch("sys.stdout", io.StringIO()):
            duties.main(["--workspace", str(self.ws), "check"])
        self.assertEqual(1, len(err.getvalue().strip().splitlines()), err.getvalue())
        self.assertIn("No duty ran", err.getvalue())


class TheOutbox(TO.OutboxCase):
    def test_a_server_applies_what_reached_it_with_no_page_build(self):
        self.role("roaming", name="laptop")
        self.tick()
        self.assertEqual(1, len(self.outbox()))
        self.role("server", name="mini")
        with NO_PAGE:
            done = duties.run(self.root, ["outbox"])
        self.assertEqual("server", done["outbox"]["role"])
        self.assertIn("✅", self.todo())
        self.assertEqual([], self.outbox())

    def test_a_roaming_machine_turns_a_tick_made_by_hand_into_a_request(self):
        self.role("roaming", name="laptop")
        duties.run(self.root, ["outbox"])                  # the first run notes the list as it is
        (self.work / "Todo.md").write_text(self.todo().replace(TO.LINE_B, TO.LINE_B.replace("- [ ]", "- [x]")))
        with NO_PAGE:
            done = duties.run(self.root, ["outbox"])
        self.assertEqual({"role": "roaming", "queued": 1}, done["outbox"])
        self.assertEqual(1, len(self.outbox()))

    def test_a_solo_machine_does_nothing(self):
        before = self.todo()
        self.assertEqual({"outbox": {"role": "solo"}}, duties.run(self.root, ["outbox"]))
        self.assertEqual(before, self.todo())


class TheCheck(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.ws = Path(self._tmp.name).resolve() / "Workspace"
        write(self.ws / "System" / "generated" / "keep.txt", "x")
        write(self.ws / "System" / "tools" / "check.py",
              'import json, sys\nprint(json.dumps({"errors": 0, "findings": [], "args": sys.argv[1:]}))  # supports --quick\n')

    def kept(self):
        return self.ws / "System" / "generated" / "status.check.json"

    def test_it_keeps_the_result_where_the_page_and_the_core_look_for_it(self):
        now = dt.datetime(2026, 12, 1, 9, 0)
        with NO_PAGE:
            done = duties.run(self.ws, ["check"], check=lambda ws: duties.check_refresh(ws, now))
        self.assertEqual({"ran": True, "kept": True}, done["check"])
        data = json.loads(self.kept().read_text())
        self.assertEqual({"workspace": str(self.ws), "at": now.timestamp()}, {k: data[k] for k in ("workspace", "at")})
        self.assertEqual(["--root", str(self.ws), "--json", "--quick"], data["result"]["args"])
        kept = status.kept_check(self.kept(), self.ws, now + dt.timedelta(minutes=1))     # the page reads it back as it reads its own
        self.assertEqual(0, kept["errors"])
        self.assertTrue(kept["kept"])

    def test_a_workspace_reached_through_a_link_keeps_the_result_the_page_accepts(self):    # M4
        link = Path(self._tmp.name).resolve() / "Link"
        link.symlink_to(self.ws)
        now = dt.datetime(2026, 12, 1, 9, 0)
        with NO_PAGE:
            done = duties.run(link, ["check"], check=lambda ws: duties.check_refresh(ws, now))
        self.assertEqual({"ran": True, "kept": True}, done["check"])
        self.assertEqual(str(self.ws), json.loads(self.kept().read_text())["workspace"])      # the spelling the page accepts
        kept = status.kept_check(self.kept(), self.ws, now + dt.timedelta(minutes=1))
        self.assertIsNotNone(kept)
        self.assertEqual(0, kept["errors"])

    def test_a_check_that_did_not_answer_is_never_kept(self):
        write(self.ws / "System" / "tools" / "check.py", "print('not json')\n")
        self.assertEqual({"ran": True, "kept": False}, duties.check_refresh(self.ws))
        self.assertFalse(self.kept().exists())

    def test_a_workspace_with_no_check_runs_nothing(self):
        (self.ws / "System" / "tools" / "check.py").unlink()
        self.assertEqual({"ran": False, "why": "no check"}, duties.check_refresh(self.ws))


class TheReleaseCheck(TR.ReleaseCase):
    def run_in_process(self):
        """The spawn a test gives: release.py's own main, here, on the faked network, instead of a detached process."""
        def spawn(cmd, cwd):
            self.assertEqual(["latest", "--background"], cmd[-2:])
            with mock.patch("sys.stdout", new_callable=lambda: __import__("io").StringIO()):
                TR.release.main(cmd[2:])
        return spawn

    def test_switched_on_and_due_it_asks_once_and_keeps_the_answer(self):
        self.setting()
        net = self.net(answers={"https://api.github.com": TR.latest("v0.16.0")})
        with NO_PAGE:
            done = duties.run(self.root, ["release"], release=lambda ws: duties.release_check(ws, self.run_in_process()))
        self.assertEqual({"release": {"started": True}}, done)
        self.assertEqual(1, len(net.requests))
        self.assertEqual("v0.16.0", self.read_cache()["latest"])

    def test_switched_off_it_never_reaches_the_network(self):
        net = self.net(answers={"https://api.github.com": TR.latest()})
        spawn = mock.Mock()
        self.assertEqual({"started": False}, duties.release_check(self.root, spawn))
        spawn.assert_not_called()
        self.assertEqual([], net.requests)

    def test_asked_within_its_cadence_it_starts_nothing(self):
        self.setting()
        self.cache(asked=dt.datetime.now() - dt.timedelta(hours=2))
        spawn = mock.Mock()
        self.assertEqual({"started": False}, duties.release_check(self.root, spawn))
        spawn.assert_not_called()

    def test_the_real_spawn_is_one_detached_question(self):
        self.setting()
        with mock.patch.object(duties.subprocess, "Popen") as popen:
            self.assertEqual({"started": True}, duties.release_check(self.root))
        cmd, kw = popen.call_args[0][0], popen.call_args[1]
        self.assertEqual([str(self.root / "System" / "tools" / "release.py"), "--root", str(self.root), "latest", "--background"], cmd[1:])
        self.assertTrue(kw["start_new_session"])


class OneAtATime(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.ws = Path(self._tmp.name).resolve() / "Workspace"
        write(self.ws / "System" / "generated" / "keep.txt", "x")

    def test_two_runners_at_once_run_a_duty_once(self):
        inside, release, calls = threading.Event(), threading.Event(), []

        def slow(ws):
            calls.append(1)
            inside.set()
            release.wait(10)
            return {"ran": True}

        first = {}
        t = threading.Thread(target=lambda: first.update(duties.run(self.ws, ["check"], check=slow)))
        t.start()
        self.assertTrue(inside.wait(10))
        second = duties.run(self.ws, ["check"], check=slow)         # the other runner, while the first is inside
        release.set()
        t.join(10)
        self.assertEqual({"check": {"busy": True}}, second)
        self.assertEqual({"check": {"ran": True}}, first)
        self.assertEqual(1, len(calls))
        self.assertEqual({"check": {"ran": True}}, duties.run(self.ws, ["check"], check=slow))   # the lock is let go

    def test_a_lock_held_by_another_process_is_respected(self):
        path = self.ws / "System" / "generated" / "status-duty-outbox.lock"
        with open(path, "w") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            self.assertEqual({"outbox": {"busy": True}, "release": {"started": False}},
                             duties.run(self.ws, ["outbox", "release"]))

    def test_a_workspace_with_no_generated_folder_runs_nothing(self):
        bare = Path(self._tmp.name) / "Bare"
        bare.mkdir()
        self.assertEqual({"check": {"busy": True}}, duties.run(bare, ["check"]))


class TheAppAsksForThem(unittest.TestCase):
    """M9, L1: the app's two requests for the duties are held in its source (the cases cannot run with the screen locked, and a deleted line changed nothing a test saw)."""

    APP = Path(__file__).resolve().parent.parent / "extras" / "status" / "app"

    def code(self, name):
        import re
        return re.sub(r"//[^\n]*", "", (self.APP / name).read_text(encoding="utf-8"))

    def test_the_helpers_start_asks_for_all_three_after_its_hello_and_its_inputs(self):
        live = self.code("AppLive.swift")
        start = live.split('"type": "hello"', 1)[1].split("\n\t}\n", 1)[0]
        self.assertIn("liveDuties(check: ", start)
        self.assertLess(start.index("liveSendInputs()"), start.index("liveDuties(check: "))

    def test_the_helpers_start_asks_for_every_duty_since_no_build_runs_them(self):          # 0.97.0, P7a: the app builds no page, so the start always asks
        live = self.code("AppLive.swift")
        start = live.split('"type": "hello"', 1)[1].split("\n\t}\n", 1)[0]
        self.assertIn("liveDuties(check: true, tidy: tidy)", start)
        self.assertNotIn("modified(page)", start)
        self.assertEqual(1, start.count("liveDuties("))

    def test_an_app_gone_reads_the_launchers_again_and_builds_nothing(self):          # 0.97.0, P7a
        opens = self.code("AppOpen.swift")
        self.assertNotIn("freshen(", opens)
        self.assertEqual(3, opens.count("rescanLaunchers()"))

    def test_the_helpers_no_lock_error_reaches_the_status_tab_in_its_own_words(self):          # M3: the error stream is the null device, so the error line is all the app has
        live = self.code("AppLive.swift")
        error = live.split('case "error":', 1)[1].split("default:", 1)[0]
        self.assertIn('message["code"] as? String == "no-lock"', error)
        self.assertIn('nativeStatus.noLock(message["message"] as? String ?? "")', error)
        status = self.code("AppStatus.swift")
        self.assertIn('func noLock(_ words: String) { model.noLock = words.isEmpty ? stNoLockWords : words }', status)
        self.assertIn('accessibilityIdentifier("status-nolock")', status)
        self.assertIn(live_words(), status)

    def test_a_duties_answer_is_handed_to_the_status_tab(self):          # M4 (L4): the line a check that did not run is said by
        live = self.code("AppLive.swift")
        answer = live.split('case "duties":', 1)[1].split('case "error":', 1)[0]
        self.assertIn('nativeStatus.duties(message["ran"] as? [String: Any] ?? [:])', answer)

    def test_the_request_is_a_request_only_and_names_the_duties_it_asks_for(self):
        live = self.code("AppLive.swift")
        send = live.split("func liveDuties(", 1)[1].split("\n\t}\n", 1)[0]
        self.assertIn('["outbox", "check", "release"] : ["outbox", "release"]', send)
        self.assertIn('"type": "duties"', send)
        self.assertIn('if tidy { run.append("tidy") }', send)
        self.assertIn('"asked": tidy', send)

    def test_the_duties_keep_a_builds_cadence_with_no_build(self):          # 0.97.0, P7a: at the start, at Refresh, hourly, and the outbox when its folder changes
        app = self.code("StatusApp.swift")
        self.assertIn("withTimeInterval: 3600, repeats: true) { [weak self] _ in self?.liveHourly() }", app)       # M2: liveHourly asks for the duties
        self.assertIn("if helper.running { return liveDuties(check: true) }", self.code("AppLive.swift"))
        live = self.code("AppLive.swift")
        refresh = live.split("func refresh(asked: Bool = false) {", 1)[1].split("\n\t}\n", 1)[0]
        self.assertIn("liveDuties(check: true, tidy: asked", refresh)
        self.assertIn("if !names.subtracting(helper.outboxNames ?? []).isEmpty { liveAskOutbox() }", live)
        self.assertIn('only: ["outbox"]', live.split("func liveAskOutbox()", 1)[1].split("\n\t}\n", 1)[0])
        self.assertIn('"explore", "outbox"]', live.split("let liveDraws = ", 1)[1].split("\n", 1)[0], "the app names the outbox document in its draws")
        self.assertIn('"draws": liveDraws.filter', live.split("func liveInputs()", 1)[1])

    def test_only_the_persons_refresh_asks_for_the_tidy_ups(self):          # decision 5: the head's button and View › Refresh, nothing else
        calls = []
        for f in sorted(self.APP.glob("*.swift")):
            code = self.code(f.name)
            calls += [(f.name, line.strip()) for line in code.splitlines() if "refresh(asked: true)" in line]
        self.assertEqual({"AppTodo.swift", "AppMainMenu.swift"}, {n for n, _ in calls}, calls)
        self.assertNotIn("tidy: true", "".join(self.code(f.name) for f in self.APP.glob("*.swift")))


class TheTidyDuty(unittest.TestCase):
    """0.97.0, decision 5: a fourth duty starts the tidy-ups (#763), only on a person's Refresh, never from a headless call."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.ws = Path(self._tmp.name) / "ws"
        (self.ws / "System" / "generated").mkdir(parents=True)
        self.calls = []

    def fake(self, ws):
        self.calls.append(ws)
        return {"started": True}

    def test_asked_it_starts_the_tidy_ups(self):
        done = duties.run(self.ws, ["tidy"], asked=True, tidy=self.fake)
        self.assertEqual({"started": True}, done["tidy"])
        self.assertEqual(1, len(self.calls))

    def test_not_asked_it_starts_nothing(self):
        done = duties.run(self.ws, ["outbox", "tidy"], outbox=lambda ws: {"role": "solo"}, tidy=self.fake)
        self.assertEqual({"started": False, "why": "not asked"}, done["tidy"])
        self.assertEqual([], self.calls)

    def test_a_headless_job_or_a_background_process_never_starts_it_even_asked(self):
        for name in ("GARRICK_HEADLESS", "GARRICK_BACKGROUND"):
            with mock.patch.dict("os.environ", {name: "1"}):
                done = duties.run(self.ws, ["tidy"], asked=True, tidy=self.fake)
            self.assertEqual({"started": False, "why": "not asked"}, done["tidy"], name)
        self.assertEqual([], self.calls)

    def test_the_command_line_refuses_it(self):           # a headless call: the nightly job, a shell
        with mock.patch.object(duties, "run", side_effect=AssertionError("ran")), mock.patch("sys.stderr"):
            with self.assertRaises(SystemExit) as e:
                duties.main(["--workspace", str(self.ws), "tidy"])
        self.assertEqual(2, e.exception.code)

    def test_the_command_lines_default_is_the_three(self):
        seen = {}
        with mock.patch.object(duties, "run", side_effect=lambda ws, names: seen.setdefault("names", names) and {}), mock.patch("builtins.print"):
            duties.main(["--workspace", str(self.ws)])
        self.assertEqual(("outbox", "check", "release"), tuple(seen["names"]))

    def test_its_start_marks_the_run_present_and_builds_no_page(self):
        import finding_queue as fq
        started = []
        with mock.patch.object(fq, "tidy_jobs", return_value=[{"path": "x"}]), mock.patch.object(fq, "tidy_present", return_value=False), \
                mock.patch.object(fq, "spawn", side_effect=lambda cmd, **kw: started.append((cmd, kw)) or mock.MagicMock()):
            self.assertFalse(fq.tidy_start(self.ws, [{"kind": "x"}]))        # a build that was not asked: nobody present, nothing starts
            self.assertTrue(fq.tidy_start(self.ws, [{"kind": "x"}], present=True, page=False))
        cmd, kw = started[0]
        self.assertEqual("--no-page", cmd[-1])
        self.assertEqual("1", kw["env"][fq.TIDY_BUILD])

    def test_the_tidy_run_with_no_page_builds_none_after(self):
        import finding_queue as fq
        with mock.patch.object(fq, "tidy_present", return_value=True), mock.patch.object(fq, "tidy_lock", return_value="t"), \
                mock.patch.object(fq, "tidy_unlock"), mock.patch.object(fq, "tidy_run", return_value=[{"made": 1}]), \
                mock.patch.object(fq, "spawn", side_effect=AssertionError("a build was started")), mock.patch("sys.stdin", mock.MagicMock(read=lambda *a: "[]")), \
                mock.patch.object(fq.json, "load", return_value=[]):
            self.assertEqual(0, fq.main(["tidy", "--workspace", str(self.ws), "--no-page"]))
        self.assertFalse(hasattr(fq, "tidy_rebuild"))           # 0.98.0 (P7k): no tidy-up builds a page, with --no-page or without


class TheHelperRunsThemWhenAsked(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.ws, self.home, self.jobs = lc.workspace(Path(self._tmp.name))
        self.helpers = []
        self.addCleanup(lambda: [h.stop() for h in self.helpers])

    def start(self):
        h = lc.Helper(self.ws, self.home, self.jobs)
        self.helpers.append(h)
        h.first_docs()
        return h

    def test_it_runs_nothing_until_asked(self):
        h = self.start()
        h.send({"type": "reread"})
        h.doc("menu")
        self.assertFalse((self.ws / "System" / "generated" / "status-duty-check.lock").exists())
        self.assertEqual([], [m for m in h.messages if m["type"] == "duties"])

    def test_it_answers_a_request_with_what_each_duty_did(self):
        h = self.start()
        h.send({"type": "duties"})
        said = h.get(pred=lambda m: m["type"] == "duties")
        self.assertEqual({"outbox", "check", "release"}, set(said["ran"]))
        self.assertEqual("solo", said["ran"]["outbox"]["role"])
        self.assertEqual({"started": False}, said["ran"]["release"])
        self.assertTrue((self.ws / "System" / "generated" / "status.check.json").is_file())

    def test_it_runs_only_the_duties_named_and_ignores_others(self):
        h = self.start()
        h.send({"type": "duties", "run": ["release", "teleport"]})
        said = h.get(pred=lambda m: m["type"] == "duties")
        self.assertEqual(["release"], list(said["ran"]))

    def test_the_tidy_duty_is_left_out_unless_the_request_says_asked(self):          # 0.97.0, decision 5
        h = self.start()
        h.send({"type": "duties", "run": ["release", "tidy"]})
        said = h.get(pred=lambda m: m["type"] == "duties")
        self.assertEqual(["release"], list(said["ran"]))
        h.send({"type": "duties", "run": ["tidy"], "asked": True})
        said = h.get(pred=lambda m: m["type"] == "duties")
        self.assertEqual(["tidy"], list(said["ran"]))
        self.assertIn("started", said["ran"]["tidy"])

    def slow_check(self, seconds=1.5):
        """A workspace whose check takes a moment and leaves a mark when it starts and when it ends; returns the two mark files."""
        tools = self.ws / "System" / "tools"
        self.assertTrue(tools.is_symlink())                                                  # the workspace's tools are the repository's: never written through
        tools.unlink()
        tools.mkdir()
        starts, ends = self.ws / "check-starts.txt", self.ws / "check-ends.txt"
        write(tools / "check.py", "import json, time\nopen(%r, 'a').write('x')\ntime.sleep(%s)\nopen(%r, 'a').write('x')\n"
                                   "print(json.dumps({'errors': 0, 'findings': []}))  # supports --quick\n" % (str(starts), seconds, str(ends)))
        return starts, ends

    def duty_answers(self, h, count, timeout=10):
        return [h.get(timeout, pred=lambda m: m["type"] == "duties") for _ in range(count)]

    def test_a_request_while_one_runs_is_answered_busy_and_kept_for_after_it(self):          # L2 (was L10's one-at-a-time): never two at once, never lost
        starts, ends = self.slow_check()
        h = self.start()
        h.send({"type": "duties", "run": ["check"]})
        h.send({"type": "duties", "run": ["check"]})
        first, kept, after = self.duty_answers(h, 3)
        self.assertTrue(first.get("busy"), first)                       # the second request meets the first, and says so
        self.assertTrue(first.get("kept"), first)                       # and says it is kept
        self.assertTrue(kept["ran"]["check"]["ran"], kept)              # the first one's run
        self.assertTrue(after["ran"]["check"]["ran"], after)            # the kept request, run after it
        self.assertEqual(("xx", "xx"), (starts.read_text(), ends.read_text()), "two runs in a row, each whole")

    def test_requests_kept_while_one_runs_are_run_once_together_and_in_order(self):
        starts, _ends = self.slow_check()
        h = self.start()
        h.send({"type": "duties", "run": ["check"]})
        h.send({"type": "duties", "run": ["release"]})
        h.send({"type": "duties", "run": ["outbox", "release"]})
        answers = self.duty_answers(h, 4)
        self.assertEqual([True, True], [a.get("busy", False) for a in answers[:2]])
        self.assertEqual(["check"], list(answers[2]["ran"]))
        self.assertEqual(["outbox", "release"], list(answers[3]["ran"]))
        self.assertEqual("xx"[:1], starts.read_text(), "the check ran once: nobody asked for it again")

    def test_quitting_does_not_cut_a_run_in_flight(self):                    # L2: the helper ends when its input closes, after the run it has begun
        _starts, ends = self.slow_check()
        h = self.start()
        h.send({"type": "duties", "run": ["check"]})
        lc.time.sleep(0.5)                                                    # the check has begun
        h.close_input()
        self.assertEqual(0, h.wait(20))
        self.assertTrue(ends.exists() and ends.read_text() == "x", "the check was cut")
        self.assertTrue((self.ws / "System" / "generated" / "status.check.json").is_file(), "its result was never kept")
        self.assertEqual(b"", h.rest, "a line cut short")

    def test_quitting_runs_no_request_that_was_only_kept(self):
        starts, _ends = self.slow_check()
        h = self.start()
        h.send({"type": "duties", "run": ["check"]})
        h.send({"type": "duties", "run": ["check"]})
        lc.time.sleep(0.5)
        h.close_input()
        self.assertEqual(0, h.wait(20))
        self.assertEqual("x", starts.read_text(), "work began after the app had gone")

    def test_a_disk_without_locks_says_no_duty_ran_in_one_line(self):         # L2: not busy for ever, and not silent
        fake = Path(self._tmp.name) / "fake"
        fake.mkdir()
        (fake / "sitecustomize.py").write_text(
            "import errno, fcntl\n_real = fcntl.flock\n"
            "def flock(fd, op):\n    raise OSError(errno.ENOLCK, 'No locks available')\n"
            "fcntl.flock = flock\n", encoding="utf-8")
        h = lc.Helper(self.ws, self.home, self.jobs, PYTHONPATH=str(fake))
        self.helpers.append(h)
        h.first_docs()
        h.send({"type": "duties"})
        said = h.get(pred=lambda m: m["type"] == "duties")
        self.assertEqual({"outbox", "check", "release"}, set(said["ran"]))
        for name, did in said["ran"].items():
            self.assertTrue(did.get("no-lock"), (name, did))
            self.assertFalse(did.get("busy"), (name, did))
        errors = [m for m in h.messages if m["type"] == "error" and m["code"] == "no-lock"]
        self.assertEqual(1, len(errors), h.messages)
        self.assertFalse(errors[0]["fatal"])
        self.assertNotIn("/", errors[0]["message"])                           # a plain sentence: no path
        self.assertFalse((self.ws / "System" / "generated" / "status.check.json").is_file())

    def test_it_never_runs_the_page_build(self):
        text = lc.LIVE.read_text(encoding="utf-8")
        code = "\n".join(l for l in text.splitlines() if not l.lstrip().startswith("#"))
        self.assertNotIn("status.main", code)
        self.assertNotIn("import status", code)



class AQuitInTheOneLineWindow(unittest.TestCase):
    """0.95.0, L7: the app quits after a run's answer was decided and before the kept request starts. The kept request must not start after
    the app has gone: whether it starts is decided under the lock that the quit takes, so it either began before the quit (a run in flight,
    finished whole) or it never begins."""

    def test_a_kept_request_never_starts_after_the_quit(self):
        spec = importlib.util.spec_from_file_location("garrick_live_l7", str(lc.LIVE))
        live = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(live)
        h = live.Helper(live.Emitter(fd=0), live.Clock())
        h.ws = Path(tempfile.mkdtemp())
        runs = []

        class Duties:
            @staticmethod
            def run(ws, names):
                runs.append(list(names))
                if len(runs) == 1:
                    with h.duty_lock:                       # a request that came while this one ran: kept for after it
                        h.duty_kept |= {"release"}
                return {n: {"ran": True} for n in names}

        class Out:
            def send(self, message):
                if message.get("type") == "duties" and "ran" in message and not message.get("busy"):
                    with h.duty_lock:                       # the app quits just after the first run's answer: the one-line window
                        h.closing = True

        h.out = Out()
        import types
        stand_in = types.SimpleNamespace(name="garrick_live_duties", loader=types.SimpleNamespace(exec_module=lambda mod: None))
        real_spec, real_module = importlib.util.spec_from_file_location, importlib.util.module_from_spec
        with mock.patch.object(live.importlib.util, "spec_from_file_location", lambda name, path: stand_in if name == "garrick_live_duties" else real_spec(name, path)), \
                mock.patch.object(live.importlib.util, "module_from_spec", lambda spec: Duties if spec is stand_in else real_module(spec)):
            h.duties(["check"])
            h.duty_thread.join(10)
        self.assertEqual([["check"]], runs, "the kept request ran after the app had gone")
        self.assertFalse(h.duty_busy, "the helper still thinks a run is going")

if __name__ == "__main__":
    unittest.main()
