"""The read helper (`extras/status/live.py`, 0.88.0), at its pipes: the protocol, the documents, what makes it read again.

    cd tests && python3 -m unittest test_live

What is held here:

    protocol    the first message and its answer, the version check (a mismatch ends it before the workspace is read), the
                errors, and the end when its input closes
    order       the app's rule: a late older document is dropped, a restarted helper's first documents are applied
    documents   the menu and the Todo tab as the core readers give them; the jobs and the check documents
    reread      a note edited with no window, a change in the jobs folder, an input from the app, a new check result, midnight
                (on a clock the test sets) and a wake; a burst of events gives one build at a time, never more than one a
                second, and the last change is never lost
    never       the helper does not import `status.py`'s `main` and opens no socket

The crash cases and the watch of every write are in `test_live_crash`.
"""
from __future__ import annotations

import ast
import json
import sys
import tempfile
import time
import unittest
from unittest import mock
from pathlib import Path

sys.dont_write_bytecode = True

import live_case as lc  # noqa: E402
from fixtures import project_hub, thread_note, write  # noqa: E402

TOOLS = lc.REPO / "template" / "System" / "tools"
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(lc.LIVE.parent))
import live  # noqa: E402
import view_menu  # noqa: E402
import view_todo  # noqa: E402

TODAY = lc.cf.TODAY


class Case(unittest.TestCase):
    watch = None            # "poll" to force the fallback

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.ws, self.home, self.jobs = lc.workspace(Path(self._tmp.name))
        self.helpers = []
        self.addCleanup(lambda: [h.stop() for h in self.helpers])

    def start(self, **env) -> lc.Helper:
        if self.watch:
            env.setdefault("GARRICK_LIVE_WATCH", self.watch)
        h = lc.Helper(self.ws, self.home, self.jobs, **env)
        self.helpers.append(h)
        return h

    def names(self, body):
        return [p["name"] for z in body["zones"] for p in z["projects"]]


class TestHeld(unittest.TestCase):
    """The rule the app applies, as the reference function has it."""

    def doc(self, identity, name, generation, body=None):
        return {"type": "doc", "name": name, "identity": identity, "generation": generation, "body": body or {}}

    def test_a_late_older_document_is_dropped(self):
        held = live.Held()
        held.start("a")
        self.assertTrue(held.apply(self.doc("a", "menu", 1, {"n": 1})))
        self.assertTrue(held.apply(self.doc("a", "menu", 3, {"n": 3})))
        self.assertFalse(held.apply(self.doc("a", "menu", 2, {"n": 2})))
        self.assertFalse(held.apply(self.doc("a", "menu", 3, {"n": 9})))
        self.assertEqual({"n": 3}, held.docs["menu"])

    def test_each_document_has_its_own_generation(self):
        held = live.Held()
        held.start("a")
        self.assertTrue(held.apply(self.doc("a", "menu", 5)))
        self.assertTrue(held.apply(self.doc("a", "todo", 1)))       # a slow document is not held back by a fast one

    def test_a_restarted_helpers_first_documents_are_applied_though_their_generation_is_low(self):
        held = live.Held()
        held.start("old")
        held.apply(self.doc("old", "menu", 40, {"from": "old"}))
        held.start("new")
        self.assertFalse(held.apply(self.doc("old", "menu", 41, {"from": "old"})))      # the old start is over
        self.assertTrue(held.apply(self.doc("new", "menu", 1, {"from": "new"})))
        self.assertEqual({"from": "new"}, held.docs["menu"])

    def test_a_document_before_any_hello_or_of_another_identity_is_dropped(self):
        held = live.Held()
        self.assertFalse(held.accepts(self.doc("a", "menu", 1)))
        held.start("a")
        self.assertFalse(live.accepts(held, self.doc("b", "menu", 1)))
        self.assertFalse(held.accepts(self.doc("a", "menu", True)))
        self.assertFalse(held.accepts(self.doc("a", "menu", 2.0)))
        self.assertFalse(held.accepts({"type": "error"}))


class TestProtocol(Case):
    def test_the_first_answer_names_the_protocol_and_an_identity_then_every_document(self):
        docs = self.start().first_docs()
        self.assertEqual(1, docs["hello"]["protocol"])
        self.assertRegex(docs["hello"]["identity"], r"^[0-9a-f]{32}$")
        self.assertEqual(set(live.DOCUMENTS), set(docs) - {"hello"})
        for name in live.DOCUMENTS:
            self.assertEqual((docs["hello"]["identity"], 1), (docs[name]["identity"], docs[name]["generation"]), name)
            self.assertIn("built", docs[name])
        self.assertEqual("hello", self.helpers[0].messages[0]["type"])

    def test_each_start_has_its_own_identity(self):
        a, b = self.start().first_docs(), self.start().first_docs()
        self.assertNotEqual(a["hello"]["identity"], b["hello"]["identity"])

    def test_a_version_the_helper_does_not_speak_gets_one_error_naming_both_and_an_exit_before_the_workspace_is_read(self):
        h = lc.Helper(self.ws / "no-such-folder", self.home, self.jobs, hello=False)
        self.helpers.append(h)
        h.send({"type": "hello", "protocol": 2, "workspace": str(self.ws / "no-such-folder")})
        err = h.get()
        self.assertEqual(("error", "protocol-mismatch", True), (err["type"], err["code"], err["fatal"]))
        self.assertEqual((2, 1), (err["app"], err["helper"]))
        self.assertIn("2", err["message"])
        self.assertIn("1", err["message"])
        self.assertEqual(3, h.wait())
        self.assertEqual(1, len(h.messages))                       # nothing else was said: no hello, no document

    def test_only_the_integer_one_passes_the_version_check(self):
        for given in (1.0, True, "1", None, 2, 0):
            h = lc.Helper(self.ws, self.home, self.jobs, hello=False)
            self.helpers.append(h)
            h.send({"type": "hello", "protocol": given, "workspace": str(self.ws)})
            err = h.get()
            self.assertEqual(("protocol-mismatch", True), (err["code"], err["fatal"]), repr(given))
            self.assertEqual(3, h.wait(), repr(given))

    def test_a_mismatch_does_not_read_the_workspace(self):
        h = lc.Helper(self.ws, self.home, self.jobs, hello=False, GARRICK_LIVE_SLOW_WRITE="0")
        self.helpers.append(h)
        h.send({"type": "hello", "protocol": "1", "workspace": str(self.ws)})      # the number as text is not the number
        self.assertEqual("protocol-mismatch", h.get()["code"])
        self.assertEqual(3, h.wait())
        self.assertEqual([], [m for m in h.messages if m["type"] == "doc"])

    def test_a_first_message_that_is_not_hello_is_fatal(self):
        h = lc.Helper(self.ws, self.home, self.jobs, hello=False)
        self.helpers.append(h)
        h.send({"type": "wake"})
        self.assertEqual(("no-hello", True), (h.get()["code"], True))
        self.assertEqual(2, h.wait())

    def test_a_nul_in_the_jobs_path_is_refused_with_a_sentence_not_a_trace(self):
        h = lc.Helper(self.ws, self.home, self.jobs, hello=False)
        self.helpers.append(h)
        h.send({"type": "hello", "protocol": 1, "workspace": str(self.ws), "jobs": "/tmp/jobs\u0000x"})
        err = h.get()
        self.assertEqual(("error", "no-hello", True), (err["type"], err["code"], err["fatal"]))
        self.assertEqual(2, h.wait())
        self.assertNotIn(b"Traceback", h.stderr)
        self.assertEqual(1, len(h.messages))

    def test_a_hello_with_no_workspace_is_fatal(self):
        h = lc.Helper(self.ws, self.home, self.jobs, hello=False)
        self.helpers.append(h)
        h.send({"type": "hello", "protocol": 1})
        self.assertEqual("no-hello", h.get()["code"])
        self.assertEqual(2, h.wait())

    def test_a_workspace_with_no_usable_readers_is_a_fatal_error_that_says_so(self):
        import os
        from unittest import mock
        read_end, write_end = os.pipe()
        helper = live.Helper(live.Emitter(fd=write_end), live.Clock(lc.NOW))
        helper.read_input = lambda: None
        helper.lines.put(("line", json.dumps({"type": "hello", "protocol": 1, "workspace": str(self.ws)}).encode()))
        with mock.patch.object(live, "Readers", side_effect=FileNotFoundError("view.py")):
            self.assertEqual(2, helper.start())
        os.close(write_end)
        said = [json.loads(l) for l in os.read(read_end, 65536).decode().splitlines()]
        os.close(read_end)
        self.assertEqual([("error", "no-readers", True)], [(m["type"], m["code"], m["fatal"]) for m in said])

    def test_bad_lines_unknown_messages_and_a_second_hello_are_errors_and_the_helper_goes_on(self):
        h = self.start()
        h.first_docs()
        h.send(b"not json\n")
        h.send(b"[1, 2]\n")
        h.send({"type": "teleport"})
        h.send({"type": "hello", "protocol": 1, "workspace": str(self.ws)})
        codes = [h.get(pred=lambda m: m["type"] == "error")["code"] for _ in range(4)]
        self.assertEqual(["bad-line", "bad-line", "unknown-message", "bad-hello"], codes)
        h.send({"type": "reread", "documents": ["jobs"]})
        self.assertEqual(2, h.doc("jobs")["generation"])

    def test_a_line_over_four_mebibytes_is_refused_and_the_next_line_is_read(self):
        h = self.start()
        h.first_docs()
        h.send(b'{"type":"x","pad":"' + b"a" * (live.MAX_LINE + 10) + b'"}\n')
        self.assertEqual("too-long", h.get(pred=lambda m: m["type"] == "error")["code"])
        h.send({"type": "reread", "documents": ["check"]})
        self.assertEqual(2, h.doc("check")["generation"])

    def test_lines_waiting_to_be_read_are_few_and_the_pipe_pushes_back(self):
        import subprocess
        import threading
        self.assertLessEqual(live.LINE_QUEUE, 8)
        # A helper that is slow to answer (every line it writes takes over a second): the lines pile up unless the reader waits.
        h = self.start(GARRICK_LIVE_SLOW_WRITE="1")
        h.get(timeout=60, pred=lambda m: m["type"] == "hello")
        line = b'{"type":"x","pad":"' + b"a" * (live.MAX_LINE - 100) + b'"}\n'
        def sender():
            try:
                for _ in range(40):
                    h.send(line)
            except (OSError, ValueError):
                pass                                          # the helper was killed while the pipe was full

        threading.Thread(target=sender, daemon=True).start()
        peak = 0
        end = time.monotonic() + 8
        while time.monotonic() < end:
            out = subprocess.run(["ps", "-o", "rss=", "-p", str(h.proc.pid)], capture_output=True, text=True).stdout.strip()
            peak = max(peak, int(out) if out.isdigit() else 0)
            time.sleep(0.05)
        # 40 lines held whole would be 160 MiB above a base of about 50.
        self.assertLess(peak / 1024, 120, "peak %d MiB" % (peak / 1024))
        h.kill()

    def test_an_input_of_the_wrong_shape_is_refused_by_field_and_the_others_apply(self):
        h = self.start()
        h.first_docs()
        h.send({"type": "inputs", "sessions": {"/x": "sleeping"}, "drive": True})
        err = h.get(pred=lambda m: m["type"] == "error")
        self.assertEqual(("bad-input", "sessions"), (err["code"], err["field"]))
        self.assertTrue(h.doc("menu", pred=lambda b: b["launchers"]["drive"])["body"]["launchers"]["drive"])

    def test_the_helper_judges_the_desk_itself_by_the_pages_rule_when_the_app_says_nothing(self):
        # 0.96.0, P6c: an app of this release sends no `drive`; the helper reads the page's own rule (`status.desk_ready`: the cmux
        # extra is here and finds cmux) and every document that carries the desk says it. A `drive` the app does send still wins.
        fake = self.home / "bin" / "cmux"
        fake.parent.mkdir()
        fake.write_text("#!/bin/sh\nexit 99\n")
        fake.chmod(0o755)
        h = self.start(GARRICK_CMUX=str(fake))
        docs = h.first_docs()
        self.assertIs(True, docs["menu"]["body"]["launchers"]["drive"])
        self.assertIs(True, docs["sessions"]["body"]["desk"])
        h.send({"type": "inputs", "drive": False})
        self.assertIs(False, h.doc("menu", pred=lambda b: not b["launchers"]["drive"])["body"]["launchers"]["drive"])
        gone = self.start()                                    # GARRICK_CMUX names nothing: no desk
        docs = gone.first_docs()
        self.assertIs(False, docs["menu"]["body"]["launchers"]["drive"])
        self.assertIs(False, docs["sessions"]["body"]["desk"])

    def test_a_document_the_app_does_not_draw_is_not_built(self):
        h = self.start()
        h.first_docs()
        h.send({"type": "inputs", "draws": ["menu", "work"]})
        h.send({"type": "reread"})
        names = set()
        end = time.monotonic() + 3
        while time.monotonic() < end:
            try:
                m = h.get(0.5, lambda m: m.get("type") == "doc")
            except AssertionError:
                continue
            names.add(m["name"])
        self.assertTrue(names and names <= {"menu", "work"}, names)
        h.send({"type": "inputs", "draws": ["nothing"]})
        err = h.get(pred=lambda m: m["type"] == "error")
        self.assertEqual(("bad-input", "draws"), (err["code"], err["field"]))

    def docs_in(self, h, seconds=2.5):
        got = []
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            try:
                m = h.get(0.4, lambda m: m.get("type") == "doc")
            except AssertionError:
                continue
            got.append((m["name"], m["generation"]))
        return got

    def test_the_same_draws_and_inputs_again_build_nothing_and_raise_no_generation(self):
        h = self.start()
        h.first_docs()
        draws = ["menu", "todo", "work"]
        h.send({"type": "inputs", "draws": draws})
        self.docs_in(h)
        for _ in range(3):
            h.send({"type": "inputs", "draws": draws})
        self.assertEqual([], self.docs_in(h), "an inputs message with nothing changed sent a document")
        h.send({"type": "inputs", "draws": draws, "drive": False, "launchers": []})
        self.assertEqual([], self.docs_in(h), "the same values again sent a document")

    def test_a_document_newly_drawn_is_built_once_and_one_still_drawn_is_not_built_again(self):
        h = self.start()
        h.first_docs()
        h.send({"type": "inputs", "draws": ["menu"]})
        self.docs_in(h)
        h.send({"type": "inputs", "draws": ["menu", "todo"]})
        got = self.docs_in(h)
        self.assertEqual(["todo"], [n for n, g in got], got)
        h.send({"type": "inputs", "draws": ["menu", "todo"]})
        self.assertEqual([], self.docs_in(h))

    def test_the_context_document_is_built_only_for_an_app_that_names_it(self):
        """0.92.0 (C1): an app that sends no `draws`, or a list without `context`, never gets the Context queue's document."""
        h = self.start()
        first = h.first_docs()
        self.assertNotIn("context", first)
        h.send({"type": "reread"})
        h.send({"type": "wake"})
        self.assertNotIn("context", [n for n, g in self.docs_in(h)])
        h.send({"type": "inputs", "draws": ["menu", "todo"]})
        h.send({"type": "reread"})
        self.assertNotIn("context", [n for n, g in self.docs_in(h)])
        h.send({"type": "inputs", "draws": ["menu", "todo", "context"]})
        got = h.doc("context")
        self.assertEqual((1, 1, []), (got["generation"], got["body"]["api"], got["body"]["left"]))          # nothing is left to the page (0.97.0, P7c)
        self.assertIn("readable", got["body"])
        self.assertEqual({"api", "today", "readable", "scopes", "left", "lines", "kept", "kepthelp", "tidied", "small", "overrides", "wallgo",
                          "changed", "copies", "state", "missing", "look"}, set(got["body"]))
        h.send({"type": "inputs", "draws": ["menu", "todo", "context"]})
        self.assertEqual([], self.docs_in(h), "the same list again built a document")
        h.send({"type": "reread", "documents": ["context"]})
        self.assertEqual([("context", 2)], self.docs_in(h))

    def test_when_its_input_closes_it_exits_with_zero_and_says_nothing_more(self):
        h = self.start()
        h.first_docs()
        seen = len(h.messages)
        h.close_input()
        self.assertEqual(0, h.wait())
        self.assertEqual("closed", h.get(pred=lambda m: m["type"] == "closed")["type"])
        self.assertEqual(seen, len(h.messages))
        self.assertEqual(b"", h.rest)

    def test_input_closed_before_any_hello_ends_it_with_zero_and_no_output(self):
        h = lc.Helper(self.ws, self.home, self.jobs, hello=False)
        self.helpers.append(h)
        h.close_input()
        self.assertEqual(0, h.wait())
        h.get(pred=lambda m: m["type"] == "closed")
        self.assertEqual(b"", h.raw)


class TestWorkFigures(Case):
    def setUp(self):
        super().setUp()
        self.builder = live.Builder(self.ws, self.jobs, live.Readers(self.ws), live.Inputs(), live.Clock(lc.NOW))
        self.flags = self.ws / "System" / "garrick-flags.json"
        self.store = self.jobs / "effort.jsonl"
        self.check = self.ws / "System" / "generated" / "status.check.json"

    def rows(self):
        return {(r["zone"], r["project"], r["thread"]): r for r in self.builder.build("work")["rows"]}

    def test_only_the_recorded_days_of_this_thread_no_transcripts_or_writes(self):
        base = dict(zone="Work", project="Cedar", thread="Fence", day="2026-11-22", seconds=900, cost=1.5)
        lines = [base, dict(base, day="2026-10-24", seconds=3600, cost=1),
                 dict(base, zone="Home"), dict(base, project="Birch"), dict(base, thread=""),
                 dict(base, day="2026-10-23"), dict(base, day="2026-11-23"),
                 dict(base, thread="Pricing", unpriced=1), dict(base, project="Harbour", thread="Harbour", cost=0.001)]
        write(self.store, "bad line\n" + "\n".join(map(json.dumps, lines)))
        for flag in (None, False, 1, "true", True):
            with self.subTest(flag=flag):
                if flag is not None:
                    write(self.flags, json.dumps({"effort": flag}))
                before = lc.listing(self.ws, self.jobs)
                rows = self.rows()
                self.assertEqual(before, lc.listing(self.ws, self.jobs))
                if flag is True:
                    self.assertEqual("1 h 15 min · $2.50 at list price", rows["Work", "Cedar", "Fence"].get("effort"))
                    self.assertEqual("15 min · price unknown", rows["Work", "Cedar", "Pricing"].get("effort"))
                    self.assertEqual("15 min · <$0.01 at list price", rows["Work", "Harbour", "Harbour"].get("effort"))
                else:
                    self.assertFalse(any("effort" in r for r in rows.values()))

    def test_hub_and_same_named_thread_have_separate_figures(self):
        project = self.ws / "Zones/Work/Cedar"
        hub = project / "Cedar.md"
        write(hub, project_hub("Work", "Cedar", threads=("Fence", "Pricing", "Cedar"))
              + "\n## State of play\n\n### Resume here\n\n**Where it stands.** Drafting.\n")
        thread = project / "Threads/Cedar/Cedar.md"
        write(thread, thread_note("Cedar", "Cedar"))
        write(self.flags, '{"effort": true}')
        base = dict(zone="Work", project="Cedar", day="2026-11-22", seconds=600, cost=1.0)
        write(self.store, "\n".join(map(json.dumps, [dict(base, thread=""), dict(base, thread="Cedar", cost=2.0)])))
        rows = {r["note"]: r for r in self.builder.build("work")["rows"]}
        self.assertEqual("10 min · $1.00 at list price", rows[hub.relative_to(self.ws).as_posix()].get("effort"))
        self.assertEqual("10 min · $2.00 at list price", rows[thread.relative_to(self.ws).as_posix()].get("effort"))

    def test_broken_optional_reader_does_not_stop_work(self):
        write(self.flags, '{"effort": true}')
        original = live.beside
        def broken(name):
            if name == "effort":
                raise SyntaxError("unfinished file")
            return original(name)
        with mock.patch.object(live, "beside", side_effect=broken):
            rows = self.rows()
        self.assertIn(("Work", "Cedar", "Fence"), rows)
        self.assertFalse(any("effort" in r for r in rows.values()))

    def test_no_record_or_damaged_record_does_not_invent_zero(self):
        write(self.flags, '{"effort": true}')
        self.assertFalse(any("effort" in r for r in self.rows().values()))
        for cost in (None, -1, "1", float("inf"), float("nan")):
            write(self.store, json.dumps(dict(zone="Work", project="Cedar", thread="Fence", day="2026-11-22", seconds=60, cost=cost)))
            self.assertFalse(any("effort" in r for r in self.rows().values()))

    def test_only_explained_errors_of_this_folder_and_this_workspace_when_on(self):
        error = dict(path="Zones/Work/Cedar/Threads/Fence/Fence.md:3", severity="error", check="walls", message="private")
        items = [error, dict(error, severity="warning"), dict(error, check="unknown"),
                 dict(error, path="Zones/Work/Cedar/Threads/Fencepost/Fencepost.md")]
        for flag, workspace in ((False, self.ws), (True, self.home), (True, self.ws)):
            write(self.flags, json.dumps({"effort": flag}))
            write(self.check, json.dumps(dict(workspace=str(workspace), at=1, result=dict(findings=items))))
            rows = self.rows()
            marks = {key: row["checks"] for key, row in rows.items() if "checks" in row}
            if flag and workspace == self.ws:
                self.assertEqual([("Work", "Cedar", "Fence")], list(marks))
                words = marks["Work", "Cedar", "Fence"]
                self.assertEqual(1, len(words))
                self.assertIn("wall", words[0])
                self.assertNotIn("private", words[0])
            else:
                self.assertEqual({}, marks)


class TestDocuments(Case):
    def test_the_menu_and_the_todo_are_what_the_core_readers_give(self):
        docs = self.start().first_docs()
        want = json.loads(json.dumps(view_menu.menu(self.ws)))
        self.assertEqual(want, docs["menu"]["body"])
        today = lc.cf.TODAY
        self.assertEqual(dict(json.loads(json.dumps(view_todo.tab(self.ws, today))), outboxRead=True), docs["todo"]["body"])
        self.assertEqual(sorted(view_menu.FIELDS["menu"]), sorted(docs["menu"]["body"]))
        self.assertEqual(sorted(list(view_todo.FIELDS["tab"]) + ["outboxRead"]), sorted(docs["todo"]["body"]))     # P6d: the helper adds what it read of the outbox

    def test_what_the_app_passes_in_goes_into_the_menu_as_arguments(self):
        h = self.start()
        h.first_docs()
        folder = str(Path(self.ws / "Zones" / "Work" / "Cedar").resolve())
        h.send({"type": "inputs", "sessions": {folder: "working"}, "launchers": ["finder", "cmux"], "drive": True,
                "warning": {"on": True, "why": ["job-critical"]}})
        doc = h.doc("menu", pred=lambda b: b["launchers"]["drive"])
        # the dot is the core's verdict, which a workspace with no failed job or check does not give: what the app passes is not it
        want = view_menu.menu(self.ws, sessions={folder: "working"}, launchers=["finder", "cmux"], drive=True,
                              warning={"on": False, "why": []})
        self.assertEqual(json.loads(json.dumps(want)), doc["body"])
        cedar = [p for z in doc["body"]["zones"] if z["zone"] == "Work" for p in z["projects"] if p["name"] == "Cedar"][0]
        self.assertEqual("working", cedar["session"])

    def test_an_input_that_changes_nothing_sends_no_document(self):
        h = self.start()
        h.first_docs()
        h.send({"type": "inputs", "launchers": []})
        h.send({"type": "reread", "documents": ["check"]})
        self.assertEqual(2, h.doc("check")["generation"])
        self.assertEqual([], [m for m in h.messages if m.get("name") == "menu" and m["generation"] > 1])

    def test_the_jobs_document_holds_the_heartbeats_the_folder_holds(self):
        write(self.jobs / "gr-nightly.heartbeat.json", json.dumps({"job": "gr-nightly", "exit": 0, "finished": "2026-11-22 06:00:00"}))
        docs = self.start().first_docs()
        self.assertEqual(["gr-nightly"], [b["name"] for b in docs["jobs"]["body"]["beats"]])
        self.assertEqual("gr-nightly.heartbeat.json", docs["jobs"]["body"]["files"][0][0])

    def test_the_check_document_holds_the_kept_result_as_written(self):
        kept = {"workspace": str(self.ws), "at": 1763000000.0, "result": {"errors": 2, "failed": False, "findings": [
            {"check": "threads", "severity": "error", "path": "Zones/Work/Acme/Threads/P/P.md", "message": "no `### Resume here` block"}]}}
        write(self.ws / "System" / "generated" / "status.check.json", json.dumps(kept))
        body = self.start().first_docs()["check"]["body"]
        self.assertEqual(kept, body["kept"])
        self.assertEqual({"errors": 1, "warnings": 0}, body["yours"], "what stands in Context's closed line is counted (#970)")


class Reread:
    """Each fact that makes the helper read again, with no window and no other cause."""

    def test_a_note_edited_shows_in_the_menu_within_two_seconds(self):
        h = self.start()
        h.first_docs()
        time.sleep(1.2)                                   # the first pass is over, as it is after any start
        t0 = time.monotonic()
        write(self.ws / "Zones" / "Work" / "Birch" / "Birch.md", project_hub("Work", "Birch", "birch", ["Gate"]))
        write(self.ws / "Zones" / "Work" / "Birch" / "Threads" / "Gate" / "Gate.md", thread_note("Birch", "Gate", "birch"))
        doc = h.doc("menu", timeout=5, pred=lambda b: "Birch" in self.names(b))
        self.assertLess(time.monotonic() - t0, 2.0)
        self.assertEqual(json.loads(json.dumps(view_menu.menu(self.ws))), doc["body"])

    def test_todo_md_edited_shows_in_the_todo_document(self):
        h = self.start()
        h.first_docs()
        time.sleep(1.2)
        todo = self.ws / "Zones" / "Work" / "Todo.md"
        todo.write_text(todo.read_text(encoding="utf-8") + "- [ ] Call Jo about the fence\n", encoding="utf-8")
        h.doc("todo", timeout=5, pred=lambda b: "Call Jo about the fence" in json.dumps(b))

    def test_a_change_in_the_jobs_folder_gives_a_new_jobs_document_and_no_note_changed(self):
        h = self.start()
        h.first_docs()
        write(self.jobs / "gr-brief.heartbeat.json", json.dumps({"job": "gr-brief", "exit": 1, "finished": "2026-11-22 05:00:00"}))
        doc = h.doc("jobs", timeout=5, pred=lambda b: bool(b["beats"]))
        self.assertEqual("gr-brief", doc["body"]["beats"][0]["name"])
        self.assertEqual([], [m for m in h.messages if m.get("name") == "todo" and m["generation"] > 1])
        for m in h.messages:             # the menu changes only in its dot: the failed run is a critical job
            if m.get("name") == "menu" and m["generation"] > 1:
                self.assertEqual({"on": True, "why": ["job-critical"]}, m["body"]["trouble"])

    def test_a_jobs_folder_that_does_not_exist_yet_is_picked_up_when_it_appears(self):
        later = self.jobs.parent / "later-jobs"
        self.jobs.rmdir()
        self.jobs = later
        h = self.start()
        h.first_docs()
        write(later / "gr-x.heartbeat.json", json.dumps({"job": "gr-x", "exit": 0}))
        h.doc("jobs", timeout=6, pred=lambda b: bool(b["beats"]))

    def test_a_new_waiting_session_sent_by_the_app_gives_a_new_menu_and_no_note_changed(self):
        h = self.start()
        h.first_docs()
        folder = str((self.ws / "Zones" / "Work" / "Cedar").resolve())
        h.send({"type": "inputs", "sessions": {folder: "idle"}})
        doc = h.doc("menu", pred=lambda b: any(p["session"] for z in b["zones"] for p in z["projects"]))
        self.assertEqual(2, doc["generation"])

    def test_a_new_check_result_gives_a_new_check_document_and_no_note_changed(self):
        h = self.start()
        h.first_docs()
        kept = {"workspace": str(self.ws), "at": 1763000000.0, "result": {"errors": 1, "failed": False}}
        write(self.ws / "System" / "generated" / "status.check.json", json.dumps(kept))
        doc = h.doc("check", timeout=5, pred=lambda b: bool(b["kept"]))
        self.assertEqual(kept, doc["body"]["kept"])
        self.assertEqual([], [m for m in h.messages if m.get("name") == "todo" and m["generation"] > 1])
        for m in h.messages:             # the menu changes only in its dot: the kept check found an error
            if m.get("name") == "menu" and m["generation"] > 1:
                self.assertEqual({"on": True, "why": ["check-errors"]}, m["body"]["trouble"])

    def test_the_rest_of_system_generated_is_not_watched(self):
        h = self.start()
        h.first_docs()
        write(self.ws / "System" / "generated" / "status.html", "<p>page</p>")
        write(self.ws / "System" / "generated" / "other.json", "{}")
        write(self.ws / "Zones" / "Work" / ".git" / "objects" / "ab" / "cdef", "x")
        time.sleep(2.6)
        self.assertEqual([], [m for m in h.messages if m["type"] == "doc" and m["generation"] > 1])

    def test_at_midnight_a_line_turns_late(self):
        h = self.start(GARRICK_LIVE_NOW="2026-11-22T23:59:58")
        first = h.first_docs()["todo"]["body"]
        due = [r for z in first["zones"] for g in z["groups"] for r in g["rows"] if r["text"] == "Pay the invoice"]
        today_line = [r for z in first["zones"] for g in z["groups"] for r in g["rows"] if r["text"] == "Send the plan"][0]
        self.assertEqual(("2026-11-22", False), (first["today"], today_line["late"]))
        self.assertTrue(due[0]["late"])
        doc = h.doc("todo", timeout=8, pred=lambda b: b["today"] == "2026-11-23")
        now = [r for z in doc["body"]["zones"] for g in z["groups"] for r in g["rows"] if r["text"] == "Send the plan"][0]
        self.assertTrue(now["late"])
        self.assertEqual(dict(json.loads(json.dumps(view_todo.tab(self.ws, __import__("datetime").date(2026, 11, 23)))), outboxRead=True), doc["body"])

    def test_after_wake_everything_is_read_again_and_sent_even_when_nothing_changed(self):
        h = self.start()
        h.first_docs()
        h.send({"type": "wake"})
        for name in live.DOCUMENTS:
            self.assertEqual(2, h.doc(name)["generation"], name)

    def test_a_note_changed_while_no_event_came_is_found_after_wake(self):
        h = self.start()
        h.first_docs()
        write(self.ws / "Zones" / "Work" / "Maple" / "Maple.md", project_hub("Work", "Maple", "maple"))
        h.send({"type": "wake"})
        h.doc("menu", timeout=5, pred=lambda b: "Maple" in self.names(b))

    def test_reread_names_the_documents_to_read_again(self):
        h = self.start()
        h.first_docs()
        h.send({"type": "reread", "documents": ["todo", "nonsense"]})
        self.assertEqual(2, h.doc("todo")["generation"])
        h.send({"type": "reread"})
        h.doc("check")
        gens = {(m["name"], m["generation"]) for m in h.messages if m["type"] == "doc"}
        self.assertIn(("todo", 3), gens)
        self.assertIn(("menu", 2), gens)
        self.assertNotIn(("menu", 3), gens)

    def test_a_burst_of_events_keeps_the_last_change_and_builds_fewer_times_than_there_are_files(self):
        h = self.start()
        h.first_docs()
        time.sleep(1.2)
        for i in range(40):
            write(self.ws / "Zones" / "Work" / ("Storm%02d" % i) / ("Storm%02d.md" % i), project_hub("Work", "Storm%02d" % i, ""))
            time.sleep(0.05)
        write(self.ws / "Zones" / "Work" / "Zlast" / "Zlast.md", project_hub("Work", "Zlast", ""))
        last = h.doc("menu", timeout=30, pred=lambda b: "Zlast" in self.names(b))
        self.assertIn("Zlast", self.names(last["body"]))
        time.sleep(1.5)
        menus = [m for m in h.messages if m.get("name") == "menu"]
        self.assertIn("Zlast", self.names(menus[-1]["body"]))                  # the last change is in the last document
        self.assertLess(len(menus) - 1, 41)                                      # not one build per file

    def test_no_two_build_passes_begin_less_than_a_second_apart(self):
        """The rule, at the loop itself: the pass times the helper keeps, with a burst of changes that outlasts several passes."""
        import os
        import threading
        read_end, write_end = os.pipe()
        drained = []
        threading.Thread(target=lambda: [drained.append(c) for c in iter(lambda: os.read(read_end, 1 << 20), b"")], daemon=True).start()
        helper = live.Helper(live.Emitter(fd=write_end), live.Clock(lc.NOW), self.watch)
        helper.read_input = lambda: None
        helper.lines.put(("line", json.dumps({"type": "hello", "protocol": 1, "workspace": str(self.ws), "jobs": str(self.jobs)}).encode()))
        runner = threading.Thread(target=helper.run, daemon=True)
        runner.start()
        try:
            end = time.monotonic() + 30
            while len(helper.pass_starts) < 1 and time.monotonic() < end:
                time.sleep(0.05)
            time.sleep(1.2)
            for i in range(60):
                write(self.ws / "Zones" / "Work" / ("Burst%02d" % i) / ("Burst%02d.md" % i), project_hub("Work", "Burst%02d" % i, ""))
                time.sleep(0.1)
            time.sleep(2.5)
        finally:
            helper.lines.put(("eof",))
            helper.events.put(("input",))
            runner.join(20)
            os.close(write_end)
        starts = list(helper.pass_starts)
        self.assertGreaterEqual(len(starts), 3)
        for a, b in zip(starts, starts[1:]):
            self.assertGreaterEqual(b - a, live.MIN_GAP - 0.001)
        self.assertLess(len(starts), 61)


class TestRereadFsEvents(Reread, Case):
    watch = None


class TestRereadPolling(Reread, Case):
    watch = "poll"


class TestWatchers(unittest.TestCase):
    def test_the_polling_watcher_sees_a_file_made_changed_and_removed(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            (root / "Zones").mkdir()
            w = live.PollWatcher([str(root / "Zones")], lambda p: None, lambda p: False)
            self.assertEqual([], w.poll_once())
            (root / "Zones" / "a.md").write_text("x")
            self.assertIn(str(root / "Zones" / "a.md"), w.poll_once())
            (root / "Zones" / "a.md").write_text("xy")
            self.assertIn(str(root / "Zones" / "a.md"), w.poll_once())
            (root / "Zones" / "a.md").unlink()
            self.assertIn(str(root / "Zones" / "a.md"), w.poll_once())

    def test_the_paths_left_out_of_the_watch(self):
        self.assertTrue(live.ignored(("System", "generated", "status.html")))
        self.assertFalse(live.ignored(live.CHECK_NAME))
        self.assertTrue(live.ignored(("Zones", "Work", ".git", "objects", "ab", "cd")))
        self.assertFalse(live.ignored(("Zones", "Work", ".git", "HEAD")))
        self.assertFalse(live.ignored(("Zones", "Work", "Todo.md")))

    def test_which_documents_a_path_concerns(self):
        with tempfile.TemporaryDirectory() as d:
            ws, jobs = Path(d).resolve() / "w", Path(d).resolve() / "jobs"
            c = live.Classifier(ws, jobs)
            notes = {"menu", "todo", "work", "sessions", "inbox", "waiting", "context", "tabs"}         # 0.95.0: the tab row too
            self.assertEqual(notes, c.kinds(str(ws / "Zones" / "Work" / "Todo.md")))
            self.assertEqual(notes, c.kinds(str(ws / "Wikis" / "Meetings" / "raw" / "inbox" / "a.txt")))
            self.assertEqual(notes | {"settings"}, c.kinds(str(ws / "System" / "garrick-checks.json")))      # 0.93.0: a path under System/ also builds Settings
            self.assertEqual({"check", "menu", "context", "tabs", "waiting", "settings", "work"}, c.kinds(str(ws / "System" / "generated" / "status.check.json")))     # the check's errors are a row (P6a)
            for name in ("status-later.json", "status-answers.json", "status-tidy.json", "nurture/2026-11-22.json"):      # what the Context queue is made of (0.92.0)
                self.assertEqual({"context"}, c.kinds(str(ws / "System" / "generated" / name)), name)
            self.assertEqual({"inbox", "waiting"}, c.kinds(str(ws / "System" / "generated" / "status-inbox.json")))
            self.assertEqual(set(), c.kinds(str(ws / "System" / "generated" / "status.html")))
            self.assertEqual({"jobs", "menu", "inbox", "waiting"}, c.kinds(str(jobs / "gr-a.log")))
            self.assertEqual({"jobs", "menu", "inbox", "waiting", "work"}, c.kinds(str(jobs / "effort.jsonl")))
            self.assertEqual(set(), c.kinds(str(ws / "README.md")))

    @unittest.skipUnless(sys.platform == "darwin", "file events through CoreServices are the Mac's")
    def test_the_file_events_watcher_reports_a_change_in_a_temporary_folder(self):
        import threading
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            seen, got = [], threading.Event()
            w = live.FSEventsWatcher([str(root)], lambda p: (seen.append(p), got.set()), lambda p: False)
            w.start()
            try:
                time.sleep(0.3)
                (root / "a.md").write_text("x")
                end = time.monotonic() + 6
                while time.monotonic() < end and not any(p.endswith("a.md") for p in seen):
                    got.wait(0.2)
                self.assertTrue(any(p.endswith("a.md") for p in seen), seen)
            finally:
                w.stop()


class TestNever(unittest.TestCase):
    def tree(self):
        return ast.parse(lc.LIVE.read_text(encoding="utf-8"))

    def test_it_imports_no_page_module_and_never_names_status_main(self):
        imported = set()
        for node in ast.walk(self.tree()):
            if isinstance(node, ast.Import):
                imported |= {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom):
                imported.add((node.module or "").split(".")[0])
        for bad in ("status", "page_action", "outbox", "socket", "socketserver", "http", "urllib", "ssl", "release", "check"):
            self.assertNotIn(bad, imported, bad)
        code = "\n".join(l for l in lc.LIVE.read_text(encoding="utf-8").splitlines() if not l.lstrip().startswith("#"))
        self.assertNotIn("status.main", code)
        self.assertNotIn("import status", code)

    def test_it_needs_nothing_but_the_standard_library(self):
        allowed = {"__future__", "collections", "ctypes", "datetime", "importlib", "inspect", "json", "os", "queue", "re", "secrets", "stat", "sys", "threading", "time", "unicodedata",
                   "traceback", "pathlib", "typing",
                   "hashlib", "types",      # the status extra's readers, loaded once by folder and handed on as one namespace (0.98.0, P7i)
                   "job"}      # the jobs extra's own lock rule (`job.holder`), loaded where the extra is installed, as the page loads it
        imported = set()
        for node in ast.walk(self.tree()):
            if isinstance(node, ast.Import):
                imported |= {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom):
                imported.add((node.module or "").split(".")[0])
        self.assertEqual(set(), imported - allowed)

    def test_it_reads_no_html_and_never_loads_the_page_builder(self):
        # 0.98.0, P7i: the rows of Waiting on you now are data (status_rows.row_said); the helper parses no HTML and loads the readers, never status.py.
        imported = set()
        for node in ast.walk(self.tree()):
            if isinstance(node, ast.Import):
                imported |= {a.name for a in node.names}
            elif isinstance(node, ast.ImportFrom):
                imported.add(node.module or "")
        self.assertFalse({"html", "html.parser"} & imported, imported)
        text = lc.LIVE.read_text(encoding="utf-8")
        code = text.split('"""', 2)[2]
        self.assertNotIn('"status.py"', code)
        self.assertNotIn("need_row", code)

    def test_the_protocol_tells_the_app_to_start_it_without_the_test_variables(self):
        text = lc.LIVE.read_text(encoding="utf-8")
        for name in ("GARRICK_LIVE_NOW", "GARRICK_LIVE_WATCH", "GARRICK_LIVE_SLOW_WRITE"):
            self.assertIn(name, text.split('"""', 2)[1])
        self.assertIn("holds none of these three", text.split('"""', 2)[1])

    def test_it_has_no_command_that_writes(self):
        names = {n.attr if isinstance(n, ast.Attribute) else n.id for n in ast.walk(self.tree()) if isinstance(n, (ast.Attribute, ast.Name))}
        for bad in ("write_text", "write_bytes", "mkdir", "makedirs", "unlink", "rename", "rmtree", "copyfile", "touch",
                    "mkstemp", "NamedTemporaryFile", "chmod"):
            self.assertNotIn(bad, names, bad)


if __name__ == "__main__":
    unittest.main()
