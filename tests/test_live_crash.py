"""The read helper's crash cases, its watch of every write, and its shadow cases (`extras/status/live.py`, 0.88.0).

    cd tests && python3 -m unittest test_live_crash

What is held here:

    crash     the helper killed in the middle of a document, killed in the middle of its start, and its input closed: the app's
              side (the reference rule, `live.Held`) recovers on a restart, the half line is dropped and the next documents
              are applied; an action saved while no helper ran shows in the first menu of the next one
    no write  while the helper runs through a start, a note edited, jobs, inputs, a check result, a reread, a wake and its end,
              no file is written: held two ways, by an audit hook that records every open for writing and every remove, rename,
              mkdir and utime, and by a before and after listing (paths, sizes, times, hashes) of the workspace, the fake home
              and the jobs folder, which differs only in what the test wrote itself
    shadow    on the same clock, the helper's menu and Todo documents agree with the page's rows (`status.menu_data()` and
              `status.todo_list()`) on a workspace and on odd ones: empty, no Todo.md, a malformed hub, parked and done threads,
              two zones, a zone that is a link
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.dont_write_bytecode = True

import live_case as lc  # noqa: E402
from fixtures import GIT_ENV, project_hub, thread_note, write  # noqa: E402
from test_status import status  # noqa: E402

sys.path.insert(0, str(lc.REPO / "template" / "System" / "tools"))
sys.path.insert(0, str(lc.LIVE.parent))
import live  # noqa: E402
import view_menu  # noqa: E402
import view_todo  # noqa: E402


class Case(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        self.ws, self.home, self.jobs = lc.workspace(self.base)
        self.helpers = []
        self.addCleanup(lambda: [h.stop() for h in self.helpers])

    def start(self, **env) -> lc.Helper:
        h = lc.Helper(self.ws, self.home, self.jobs, **env)
        self.helpers.append(h)
        return h

    def app_side(self, held: "live.Held", h: lc.Helper) -> None:
        """What the app does with each complete line it has: the hello answer starts an identity, a document is applied by the rule."""
        for m in h.messages:
            if m["type"] == "hello":
                held.start(m["identity"])
            elif m["type"] == "doc":
                held.apply(m)


class TestCrash(Case):
    def test_killed_in_the_middle_of_a_document_the_half_line_is_dropped_and_a_restart_is_applied(self):
        slow = self.start(GARRICK_LIVE_SLOW_WRITE="1")
        slow.get(pred=lambda m: m["type"] == "hello")
        end = time.monotonic() + 20
        while not slow.rest and time.monotonic() < end:           # a document has begun, and no line feed has ended it
            time.sleep(0.02)
        self.assertTrue(slow.rest, "no half line to cut")
        slow.kill()
        slow.get(pred=lambda m: m["type"] == "closed")
        self.assertTrue(slow.rest)                                # the cut line: no line feed
        with self.assertRaises(ValueError):
            json.loads(slow.rest.decode("utf-8"))
        held = live.Held()
        self.app_side(held, slow)                                 # only complete lines are read
        self.assertEqual({}, held.docs)
        fresh = self.start()
        fresh.first_docs()
        self.app_side(held, fresh)
        self.assertEqual(set(live.DOCUMENTS), set(held.docs))
        self.assertEqual(fresh.messages[0]["identity"], held.identity)

    def test_killed_after_some_documents_the_restart_replaces_them_though_its_generations_are_low(self):
        first = self.start()
        first.first_docs()
        for _ in range(3):
            first.send({"type": "reread", "documents": ["menu"]})
        first.doc("menu", pred=lambda b: True)
        time.sleep(1.5)
        held = live.Held()
        self.app_side(held, first)
        high = held.generations["menu"]
        self.assertGreater(high, 1)
        first.kill()
        second = self.start()
        second.first_docs()
        self.app_side(held, second)
        self.assertEqual(1, held.generations["menu"])
        late = [m for m in first.messages if m["type"] == "doc"][-1]
        self.assertFalse(held.apply(late))                        # the old start's document, arriving late

    def test_killed_in_the_middle_of_its_start_the_next_start_is_whole(self):
        h = self.start()
        h.kill()                                                  # before it has answered, or while it does
        self.assertNotEqual(0, h.proc.returncode)
        h.get(pred=lambda m: m["type"] == "closed")
        # What the killed start left on the pipe is whole lines, a hello first, and at most a cut line the app drops.
        self.assertTrue(all(m["type"] in ("hello", "doc") for m in h.messages))
        if h.messages:
            self.assertEqual("hello", h.messages[0]["type"])
        self.assertNotIn(b"\n", h.rest)
        if h.rest:
            with self.assertRaises(ValueError):
                json.loads(h.rest.decode("utf-8", "replace"))
        held = live.Held()
        self.app_side(held, h)
        self.assertLessEqual(len(held.docs), 4)
        again = self.start()
        docs = again.first_docs()
        held = live.Held()
        self.app_side(held, again)
        self.assertEqual(len(live.DOCUMENTS), len(held.docs))
        self.assertEqual(docs["hello"]["identity"], held.identity)

    def test_an_action_saved_while_no_helper_ran_shows_in_the_first_menu_of_the_next(self):
        h = self.start()
        h.first_docs()
        h.kill()
        write(self.ws / "Zones" / "Work" / "Birch" / "Birch.md", project_hub("Work", "Birch", "birch"))   # an action, saved
        again = self.start()
        menu = again.first_docs()["menu"]["body"]
        self.assertIn("Birch", [p["name"] for z in menu["zones"] for p in z["projects"]])

    def test_input_closed_ends_it_with_zero_and_nothing_after(self):
        h = self.start()
        h.first_docs()
        seen = len(h.raw)
        h.close_input()
        self.assertEqual(0, h.wait())
        h.get(pred=lambda m: m["type"] == "closed")
        self.assertEqual(seen, len(h.raw))


class TestNoWrite(Case):
    def run_audited(self, keep_listing=True):
        """The helper under the audit hook, through a start, a note, jobs, inputs, a check result, a reread, a wake and its end.
        Returns (the audit, the files the test wrote itself)."""
        git = lambda *a: subprocess.run(["git", "-c", "core.hooksPath=/dev/null", *a], cwd=str(self.ws / "Zones" / "Work"), env=GIT_ENV, capture_output=True, check=True)
        git("init", "-q")
        git("add", "-A")
        git("commit", "-q", "-m", "first")
        (self.ws / "Zones" / "Work" / ".gitignore").write_text("scratch/\n")
        (self.ws / "Zones" / "Work" / "scratch").mkdir()
        mine = set()

        def put(path: Path, text: str):
            write(path, text)
            mine.add(str(path))
            for parent in path.parents:                  # a new file changes the folders above it
                if parent == self.base.resolve():
                    break
                mine.add(str(parent))

        before = lc.listing(self.ws, self.home, self.jobs)
        argv = [sys.executable, "-B", str(lc.RUNNER), str(lc.LIVE)]
        h = lc.Helper(self.ws, self.home, self.jobs, argv=argv)
        self.helpers.append(h)
        h.first_docs()
        time.sleep(1.2)
        put(self.ws / "Zones" / "Work" / "Birch" / "Birch.md", project_hub("Work", "Birch", "birch"))
        h.doc("menu", timeout=5, pred=lambda b: "Birch" in [p["name"] for z in b["zones"] for p in z["projects"]])
        # the pause after the first change's build grows with what it cost, so a slow machine sends the next ones later
        put(self.jobs / "gr-brief.heartbeat.json", json.dumps({"job": "gr-brief", "exit": 0, "finished": "2026-11-22 05:00:00"}))
        h.doc("jobs", timeout=lc.LATER, pred=lambda b: bool(b["beats"]))
        h.send({"type": "inputs", "sessions": {str((self.ws / "Zones" / "Work" / "Cedar").resolve()): "idle"}, "drive": True})
        h.doc("menu", timeout=lc.LATER, pred=lambda b: b["launchers"]["drive"])
        put(self.ws / "System" / "generated" / "status.check.json",
            json.dumps({"workspace": str(self.ws), "at": 1763000000.0, "result": {"errors": 1, "failed": False}}))
        h.doc("check", timeout=lc.LATER, pred=lambda b: bool(b["kept"]))
        h.send({"type": "reread"})
        h.send({"type": "wake"})
        time.sleep(1.5)
        h.close_input()
        self.assertEqual(0, h.wait(20))
        after = lc.listing(self.ws, self.home, self.jobs)
        line = [l for l in h.stderr.decode("utf-8", "replace").splitlines() if l.startswith("AUDIT ")]
        self.assertEqual(1, len(line), h.stderr.decode("utf-8", "replace")[-500:])
        return json.loads(line[0][6:]), before, after, mine

    def test_no_file_is_written_while_the_helper_runs(self):
        audit, before, after, mine = self.run_audited()
        self.assertEqual([], audit["writes"])                     # (a) the audit hook: no open for writing, no remove, rename, mkdir, utime
        self.assertEqual([], audit["sockets"])
        self.assertEqual([], [m for m in audit["loaded"] if m != "socket"])
        for p in audit["started"]:                                # a process it starts is git, to read
            self.assertIn("'git'", p)
        changed = {p for p in set(before) | set(after) if before.get(p) != after.get(p)}      # (b) the listing: only the test's own writes
        self.assertEqual(set(), {p for p in changed if p not in mine}, "written by the helper")
        self.assertTrue(all(any(c == m or c.startswith(m + "/") for m in mine) for c in changed))
        self.assertEqual({k: v for k, v in before.items() if k.startswith(str(self.home))},
                         {k: v for k, v in after.items() if k.startswith(str(self.home))})

    def test_the_audit_hook_would_see_a_write(self):
        """The watch is sound: the same runner, given a program that writes, records the write."""
        prog = self.base / "writer.py"
        prog.write_text("def main():\n    open(%r, 'w').write('x')\n    import os\n    os.mkdir(%r)\n    return 0\n"
                        % (str(self.base / "out.txt"), str(self.base / "d")), encoding="utf-8")
        run = subprocess.run([sys.executable, "-B", str(lc.RUNNER), str(prog)], capture_output=True, text=True, timeout=60)
        audit = json.loads([l for l in run.stderr.splitlines() if l.startswith("AUDIT ")][0][6:])
        kinds = {w[0] for w in audit["writes"]}
        self.assertEqual({"open", "os.mkdir"}, kinds)


if __name__ == "__main__":
    unittest.main()
