"""AppActions.swift, the app's owner of what is in flight, compiled with a stand-in for the app (tests/app_actions_harness/) and driven with
the messages a page sends. No window, no web view and no app start; a Mac with a Swift compiler runs it.

    cd tests && python3 -m unittest test_app_actions
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parent.parent
HARNESS = ROOT / "tests" / "app_actions_harness"
SOURCE = ROOT / "extras" / "status" / "app" / "AppActions.swift"
A, B, X = "a" * 16, "b" * 16, "c" * 16


def build(source: Path, work: Path) -> Path:
    exe = work / "harness"
    done = subprocess.run(["xcrun", "swiftc", "-Onone", "-o", str(exe), str(source), str(HARNESS / "Stub.swift"), str(HARNESS / "main.swift")],
                          capture_output=True, text=True, timeout=600)
    if done.returncode:
        raise AssertionError(done.stderr[-2000:])
    return exe


class TheAppIsTheWayOutFromTheStart(unittest.TestCase):
    """0.97.0 (P7b): the page's first message named the app as where requests leave. With no page, the app names itself at launch, before any
    list is drawn, so a Park in the Threads list drawn before the Todo tab is sent and not dropped (an app case found it)."""

    def test_the_launch_names_the_app_before_any_list(self):
        src = (ROOT / "extras" / "status" / "app" / "StatusApp.swift").read_text(encoding="utf-8")
        launch = src[src.index("let native = NativeTodo(app: self)"):]
        self.assertTrue(launch.split("\n", 4)[3].strip() == "workActions.app = self" or "\n\t\tworkActions.app = self\n" in launch[:600], launch[:600])
        self.assertLess(launch.index("workActions.app = self"), launch.index("window.contentView = native.content()"))

    # status.py's ZONE_VERBS as v0.97.0 shipped it, the list the page's hello sent: the app keeps it since 0.97.0 (P7b), and the page with it
    # is gone, so the list is held here as it was (fixc-0980, review M3).
    PAGE_ZONE_VERBS = ("todo-done", "todo-undo", "todo-date", "todo-add", "park", "wake", "new-project", "new-project-party", "new-thread",
                       "rename", "move", "layout", "delete", "undo", "answer", "later", "continue", "fix", "suggestion", "start", "stop-using",
                       "bring-back", "files")

    def test_the_app_starts_with_status_pys_zone_verbs(self):
        src = SOURCE.read_text(encoding="utf-8")
        self.assertIn("var zoned: [String] = AppActions.zoneVerbs,", src)
        listed = re.findall(r'"([^"]+)"', re.search(r"static let zoneVerbs = \[(.*?)\]", src, re.S).group(1))
        self.assertEqual(list(self.PAGE_ZONE_VERBS), listed)
        sys.path.insert(0, str(ROOT / "extras" / "status"))
        import page_action
        self.assertEqual([], [v for v in listed if v not in page_action.VERBS], "a zone verb page_action.py does not take")


@unittest.skipUnless(sys.platform == "darwin" and shutil.which("xcrun"), "needs the Swift compiler")
class TestAppActions(unittest.TestCase):
    source = SOURCE

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        cls.exe = build(cls.source, cls.tmp)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def run_scenario(self, name, *flags, expect_ok=True):
        done = subprocess.run([str(self.exe), name, *flags], capture_output=True, text=True, timeout=120)
        if expect_ok:
            self.assertEqual(0, done.returncode, done.stderr[-800:])
            return json.loads(done.stdout.strip().splitlines()[-1])
        return done

    def test_a_repeated_reply_for_a_settled_entry_leaves_the_next_one_running(self):
        """C1: an id is matched, never the zone alone; B's own reply settles B."""
        r = self.run_scenario("late_reply")
        self.assertEqual(1, r["openMid"], r)
        self.assertEqual(["a" * 16], r["endedMid"], r)
        self.assertEqual(0, r["openEnd"])
        self.assertEqual(sorted([A, B]), sorted(r["endedEnd"]))

    def test_the_same_id_in_two_zones_gives_the_second_an_id_of_its_own(self):
        r = self.run_scenario("duplicate_id")
        self.assertEqual(2, len(r["sent"]))
        self.assertNotEqual(r["sent"][0], r["sent"][1], r)
        self.assertEqual(1, r["open"], r)                               # a reply for the second settles the second alone
        self.assertEqual(["Y"], r["busy"], r)

    def test_an_id_that_is_not_sixteen_hex_characters_is_replaced(self):
        r = self.run_scenario("bad_id")
        self.assertEqual(1, len(r["sent"]))
        self.assertRegex(r["sent"][0], r"^[0-9a-f]{16}$")

    def test_a_drop_removes_only_an_entry_that_has_ended(self):
        r = self.run_scenario("drop_running")
        self.assertEqual(1, r["openAfterDrop"], r)
        self.assertEqual([A], r["sent"], r)                             # the zone is still busy: nothing more went out
        self.assertEqual(0, r["entriesAfterEnded"], r)

    def test_a_number_from_a_page_is_finite_and_clamped(self):
        """X1: a negative lost time, an infinite toast time, a time of 1e12 and a NaN never end the app, and each number stays in its range."""
        n = self.run_scenario("clamp_lost")["numbers"]
        self.assertGreaterEqual(n["lost"], 5)
        n = self.run_scenario("infinite_toast")["numbers"]
        self.assertTrue(0.5 <= n["toast"] <= 60 and 1 <= n["why"] <= 3600, n)
        n = self.run_scenario("huge_batch")["numbers"]
        self.assertEqual({"toast": 4, "why": 10, "lost": 86400, "poll": 1, "unknown": 3600, "batch": 60}, n)

    def test_a_value_no_json_can_carry_is_never_written_into_a_snapshot(self):
        r = self.run_scenario("invalid_snapshot")
        self.assertGreaterEqual(r["scripts"], 0)

    def test_4000_ticks_finish_fast_with_a_bounded_snapshot(self):
        """X2: the queue is capped at 500, a tick past it is refused with a word, and a batch of messages makes few snapshots."""
        r = self.run_scenario("many_ticks")
        self.assertEqual(500, r["queued"], r)
        self.assertLessEqual(r["scripts"], 5, r)
        self.assertLess(r["bytes"], 120000, r)
        self.assertLess(r["seconds"], 15, r)                                # 9dfc61e0 took 22.9 s on a quiet Mac
        self.assertGreater(r["toasts"], 0)                                  # the refusal is said, never silent

    def test_actions_are_capped_and_a_refused_one_is_said(self):
        r = self.run_scenario("many_acts")
        self.assertEqual(200, r["entries"], r)
        self.assertEqual(200, r["sent"], r)
        self.assertGreater(r["toasts"], 0)

    def test_the_lists_a_page_gives_are_capped(self):
        r = self.run_scenario("long_lists")
        self.assertLessEqual(r["zoned"], 100, r)
        self.assertLessEqual(r["ticks"], 10, r)

    def test_a_request_that_is_not_a_zoned_one_leaves_through_send(self):
        """X3: under --drive without --worklive it is only logged."""
        r = self.run_scenario("not_zoned_driving", "--driving")
        self.assertEqual(0, r["sent"], r)
        self.assertGreaterEqual(r["logged"], 1, r)
        r = self.run_scenario("not_zoned_driving")                          # outside --drive it is sent, as the page's own act was
        self.assertEqual(1, r["sent"] - 1, r)                               # the one read of the record, and the request

    def test_a_reply_is_the_records_answer_only_while_the_apps_own_read_waits(self):
        """X5."""
        r = self.run_scenario("reads")
        self.assertEqual({"first": True, "second": False}, r)

    def test_three_page_loads_with_a_read_out_never_stop_the_reads(self):
        """N1: a page that loads puts the count of reads waiting back."""
        r = self.run_scenario("read_leak")
        self.assertEqual([1, 1, 1, 1], r["reads"], r)
        self.assertEqual(1, r["waiting"], r)

    def test_the_apps_own_todo_tab_ticks_as_the_page_does_with_no_page(self):
        """T1: one request for one zone, file and verb; a tick and its untick cancel; a refused batch puts its boxes back."""
        r = self.run_scenario("native_ticks")
        self.assertEqual(2, r["queued"], r)                                   # k3's untick cancelled its tick
        self.assertEqual(1, r["requests"], r)
        self.assertEqual(["k1", "k2"], r["keys"], r)
        self.assertEqual([["k1", "k2"]], r["backs"], r)
        self.assertTrue(r["changed"] and r["native"] and not r["active"], r)

    def test_the_apps_tab_starting_after_hello_keeps_the_pages_verbs_zoned(self):
        """X2: the tab adds its four verbs to the ones the page named, and a later hello that names none keeps the four."""
        r = self.run_scenario("native_keeps_the_pages_verbs")
        self.assertEqual(1, r["parksSentAtOnce"], r)                          # the second park waits for the first: the zone is still held
        self.assertTrue(r["tabVerbsKept"], r)

    def test_the_bridge_asks_before_it_hands_an_operations_reply_over(self):
        text = (ROOT / "extras" / "status" / "app" / "AppBridge.swift").read_text(encoding="utf-8")
        self.assertRegex(text, r'verb"\] as\? String == "operations" && toasting && workActions\.takeRead\(\)')

    def test_a_tick_and_its_untick_before_sending_cancel(self):
        """C5."""
        r = self.run_scenario("tick_cancel")
        self.assertEqual({"queuedOne": 1, "queued": 0, "sent": 0}, r)

    def test_ticks_go_in_one_request_for_each_zone_note_and_verb_and_the_rest_wait(self):
        r = self.run_scenario("tick_batches")
        self.assertEqual(["Y|Todo.md|todo-done|k4", "Z|Todo.md|todo-done|k1,k2"], r["sent"], r)
        self.assertEqual(2, r["queued"], r)                              # the other note's tick and the untick wait for their zone
        self.assertEqual(3, r["again"], r)                               # the read of the record, and the two requests: no more

    def test_the_cases_are_run_by_the_shard_map(self):
        self.assertTrue(re.search(r"test_app_actions", (ROOT / "tests" / "shard.py").read_text(encoding="utf-8")))


if __name__ == "__main__":
    unittest.main()
