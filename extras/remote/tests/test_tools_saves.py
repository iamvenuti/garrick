"""`save`: a small change, or a short list of them, in one call (#963).

Against the workspace's real page_action.py and scaffold.py and a real git repository, as test_tools_writes.py. The list is asked through the
SDK's own server object where the tool itself is what is tested, and through saves.Saves where the clock or a restart is.
"""

from __future__ import annotations

import asyncio
import contextvars
import hashlib
import json
import os
import re
import sys
import threading
import time
import unittest
import unittest.mock
import uuid
from pathlib import Path

sys.dont_write_bytecode = True

import tools_support as support  # noqa: E402
from mcp.server.mcpserver import MCPServer  # noqa: E402
from test_tools_writes import TH, WritesCase, git  # noqa: E402
from tools import common, register, registry, writes  # noqa: E402

try:
    from tools import saves
except ImportError:
    saves = None                                    # v0.105.0: each test then fails on its first line, that the tool is there

FOUR = [{"verb": "note-add", "project": "Acme Review", "thread": "Pricing", "text": "Dana confirmed the price. SAVEMARK"},
        {"verb": "todo-add", "text": "Send Dana the ADDMARK sheet", "date": "2026-12-28"},
        {"verb": "todo-date", "line": "Invoice for September", "date": "2026-12-30"},
        {"verb": "park", "project": "Acme Review", "thread": "Pricing"}]


class SavesCase(WritesCase):
    def setUp(self):
        super().setUp()
        self.server = MCPServer("garrick-test")
        self.names = register(self.server, lambda ctx: self.s)
        self.assertIn("save", self.names)
        self.addCleanup(self.quiet)
        self.handle = self.call("places")["handle"]

    def quiet(self):
        """No thread of a save outlives its test."""
        end = time.time() + 60
        while time.time() < end and any(t.name.startswith("Thread") and "drive" in t.name for t in threading.enumerate()):
            time.sleep(0.05)

    def call(self, name, **args):
        if name != "places":
            args.setdefault("handle", self.handle)
        if name == "save":
            args.setdefault("operation_id", uuid.uuid4().hex)
        got = asyncio.run(self.server.call_tool(name, args))
        return json.loads(got.content[0].text)

    def saved(self, changes, **more):
        """A save to its end, however long the machine takes."""
        got = self.call("save", zone="Work", changes=changes, **more)
        end = time.time() + 120
        while got.get("state") == "running" and time.time() < end:
            time.sleep(0.2)
            got = self.call("status", operation_id=got["operation_id"])
        return got

    def direct(self, w=None):
        return saves.Saves(w or self.w)

    def ended(self, name, w=None):
        end = time.time() + 120
        while time.time() < end:
            got = (w or self.w).status(name)
            if got.get("state") != "running":
                return got
            time.sleep(0.1)
        self.fail("the save did not end: %s" % got)

    def count(self, mark):
        return sum(p.read_text(errors="replace").count(mark) for p in self.work.rglob("*.md"))

    def tree(self):
        return {str(p.relative_to(self.root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(self.root.rglob("*"))
                if p.is_file() and ".git/" not in str(p) and ".recall.sqlite" not in p.name} | {"head": git(self.work, "rev-parse", "HEAD")}


    def as_first(self, again):
        """The answer to a repeat, checked for what makes it one, without that: what is left is the first answer."""
        self.assertIs(True, again.get("repeated"), again)
        words = re.search(r" This is the receipt of the earlier save with this id, made on \d{4}-\d\d-\d\d at \d\d:\d\d\. "
                          r"Nothing was saved again\. A new request needs a new id\.$", again["say"])
        self.assertTrue(words, again["say"])
        return dict({k: v for k, v in again.items() if k not in ("handle", "repeated")}, say=again["say"][:words.start()])


class TestALinkedNotesFolder(SavesCase):
    """A thread whose `Notes` leads somewhere else: the refusal names the thread, never a folder of this Mac (#1035's neighbour, C3)."""

    def refused(self, make):
        notes = self.work / "Acme Review" / "Threads" / "Pricing" / "Notes"
        make(notes)
        before = self.tree()
        got = self.saved([{"verb": "note-add", "project": "Acme Review", "thread": "Pricing", "text": "LINKMARK words"}])
        self.assertNotEqual("saved", got.get("state"), got)
        said = json.dumps(got)
        self.assertNotIn(str(self.root), said)
        self.assertNotIn(str(Path(self._tmp.name)), said)
        self.assertEqual(before, self.tree())
        return said

    def test_a_link_out_of_the_thread_names_the_thread(self):
        away = Path(self._tmp.name) / "away"
        away.mkdir()
        said = self.refused(lambda notes: notes.symlink_to(away))
        self.assertIn("Pricing", said)
        self.assertIn("Notes folder", said)
        self.assertEqual([], list(away.iterdir()))

    def test_a_link_to_nothing_and_a_file_in_its_place_name_no_folder(self):
        for make in (lambda notes: notes.symlink_to(Path(self._tmp.name) / "nothing"), lambda notes: notes.write_text("x")):
            self.refused(make)
            (self.work / "Acme Review" / "Threads" / "Pricing" / "Notes").unlink()


class TestOneCall(SavesCase):
    def test_a_note_is_saved_in_one_write_call_with_the_receipt_status_gives(self):
        got = self.saved(FOUR[:1])
        self.assertEqual(("saved", True), (got["state"], got["saved"]), got)
        self.assertEqual(1, self.count("SAVEMARK"))
        receipt = dict(got["receipts"][0])
        self.assertEqual(1, receipt.pop("change"))
        said = self.call("status", operation_id=receipt["operation_id"])
        said.pop("handle")
        self.assertEqual(said, receipt)
        self.assertEqual(got["say"], receipt["say"])
        self.assertEqual("", git(self.work, "status", "--porcelain").strip())

    def test_a_note_two_todos_and_a_park_are_one_call_and_four_receipts(self):
        before = self.commits()
        got = self.saved(FOUR)
        self.assertEqual("saved", got["state"], got)
        self.assertEqual([1, 2, 3, 4], [r["change"] for r in got["receipts"]])
        self.assertEqual([c["verb"] for c in FOUR], [r["verb"] for r in got["receipts"]])
        self.assertEqual({"saved"}, {r["state"] for r in got["receipts"]})
        self.assertEqual(4, self.commits() - before)
        self.assertIn("status: parked", (self.root / TH).read_text())
        self.assertIn("2026-12-30", (self.work / "Todo.md").read_text())
        self.assertEqual("", git(self.work, "status", "--porcelain").strip())
        for r in got["receipts"]:
            self.assertTrue(r["say"] and r["source"])

    def test_one_change_may_be_sent_without_a_list(self):
        self.assertEqual("saved", self.saved(FOUR[1])["state"])
        self.assertEqual(1, self.count("ADDMARK"))

    def test_the_words_carry_the_mark_of_the_connection_as_any_write_does(self):
        self.saved(FOUR[1])
        self.assertIn("(remote: Test phone)", (self.work / "Todo.md").read_text())

    def test_the_words_of_a_save_are_not_kept_when_it_has_ended(self):
        self.saved(FOUR)
        for p in Path(self.w.store.root).rglob("*.json"):
            self.assertNotIn("SAVEMARK", p.read_text(), p.name)


class TestTheCheck(SavesCase):
    def refused(self, changes, code="not_saved", **more):
        before = self.tree()
        got = self.call("save", zone=more.pop("zone", "Work"), changes=changes, **more)
        self.assertEqual(code, got.get("error"), got)
        self.assertEqual(before, self.tree())
        self.assertEqual([], list(self.w.store.all()))
        self.assertEqual([], list(self.direct().store.all()))
        return got

    def test_a_list_with_one_refused_change_saves_nothing_and_says_which_and_why(self):
        got = self.refused(FOUR[:2] + [{"verb": "todo-date", "line": "Invoice for September", "date": "Friday"}] + FOUR[3:])
        self.assertIn("Change 3 of 4 (todo-date)", got["say"])
        self.assertIn("YYYY-MM-DD", got["say"])
        self.assertIn("Nothing was saved", got["say"])
        self.assertEqual(3, got["change"])

    def test_the_verbs_that_need_prepare_are_refused_alone_and_in_a_list(self):
        for change in ({"verb": "rename", "project": "Acme Review", "to": "Acme Prices"},
                       {"verb": "move", "project": "Acme Review", "thread": "Pricing", "to": "Other"},
                       {"verb": "undo", "commit": "abcdef0"}, {"verb": "wrap", "project": "Acme Review"},
                       {"verb": "new-project", "name": "Gamma"}, {"verb": "new-thread", "project": "Acme Review", "name": "Delta"},
                       {"verb": "check-name", "kind": "project", "name": "Gamma"}):
            for changes in ([change], FOUR[:1] + [change]):
                got = self.refused(changes, code="use_prepare")
                self.assertIn("Use prepare", got["say"])
                self.assertIn(change["verb"], got["say"])

    def test_a_verb_no_remote_call_has_is_refused(self):
        self.refused([{"verb": "delete", "project": "Acme Review"}], code="not_available")
        self.refused([{"text": "x"}])

    def test_a_zone_outside_the_reach_is_refused_in_the_words_prepare_uses(self):
        for zone in ("Personal", "Nowhere"):
            mine = self.call("save", zone=zone, changes=FOUR[1])
            theirs = self.call("prepare", zone=zone, verb="todo-add", text="x")
            self.assertEqual(theirs, mine)

    def test_all_the_changes_are_in_one_zone(self):
        got = self.refused([FOUR[1], dict(FOUR[1], zone="Personal", text="x")])
        self.assertIn("in one zone", got["say"])
        self.assertEqual("saved", self.saved([dict(FOUR[1], zone="work")])["state"])

    def test_a_list_is_one_to_ten(self):
        many = [{"verb": "todo-add", "text": "Line %d" % n} for n in range(11)]
        for changes in ([], many):
            self.assertIn("at most 10", self.refused(changes)["say"])
        for changes in (["park"], "park", None, [[]]):
            self.assertIn("at most 10", self.direct().save("Work", changes, "a-list-01")["say"])
        self.assertEqual("saved", self.saved(many[:10])["state"])
        self.assertEqual(10, self.count("Line "))

    def test_uncommitted_changes_and_a_running_wrap_stop_it_before_anything_runs(self):
        todo = self.work / "Todo.md"
        kept = todo.read_text()
        todo.write_text(kept + "\nAn edit at the desk.\n")
        got = self.refused(FOUR)
        self.assertIn("Change 2 of 4", got["say"])                     # the note is a new file: the first change aimed at the list is the second
        self.assertIn("not saved to its history", got["say"])
        todo.write_text(kept)
        self.w.wrapping = None
        real, writes.Writes.wrapping = writes.Writes.wrapping, lambda self_, zone, rel, verb, fields: verb == "park"
        self.addCleanup(lambda: setattr(writes.Writes, "wrapping", real))
        self.assertIn("A wrap is running", self.refused(FOUR)["say"])

    def test_no_field_that_confirms_or_aims_is_taken(self):
        for field in ("confirm", "file", "key", "destination", "op", "operation_id", "memory"):
            got = self.call("save", zone="Work", changes=[dict(FOUR[1], **{field: "y"})])
            self.assertEqual("not_saved", got["error"], field)

    DAYS = ("2026-13-45", "2026-02-30", "2025-02-29", "0000-01-01")

    def test_a_date_that_is_no_day_is_refused_before_anything_runs(self):
        for day in self.DAYS:
            for change in ({"verb": "todo-add", "text": "x", "date": day}, {"verb": "todo-date", "line": "Invoice for September", "date": day}):
                got = self.refused(FOUR[:2] + [change])
                self.assertIn("Change 3 of 3", got["say"])
                self.assertIn("a day of the calendar", got["say"])
                made = self.call("prepare", zone="Work", **change)
                self.assertEqual("not_prepared", made.get("error"), made)
        self.assertEqual("saved", self.saved([{"verb": "todo-add", "text": "x", "date": "2028-02-29"}])["state"])

    LINES = (("todo-done", {}), ("todo-undo", {}), ("todo-date", {"date": "2026-12-30"}), ("todo-edit", {"text": "y"}), ("todo-retire", {"reason": "y"}))

    def test_a_line_that_is_not_there_or_not_one_is_refused_before_anything_runs(self):
        todo = self.work / "Todo.md"
        todo.write_text(todo.read_text().replace("## Inbox\n", "## Inbox\n\n- [ ] Count TWICEMARK one\n- [ ] Count TWICEMARK two\n", 1))
        self.assertIn("TWICEMARK", todo.read_text())
        git(self.work, "commit", "-qam", "two lines")
        for verb, more in self.LINES:
            for line, words in (("no such line anywhere", "line says that in Work"), ("count twicemark", "2 lines say that in Work")):
                if verb == "todo-undo" and words[0] == "2":
                    continue
                got = self.refused(FOUR[:2] + [dict(more, verb=verb, line=line)])
                self.assertIn("Change 3 of 3 (%s)" % verb, got["say"])
                self.assertIn(words, got["say"], verb)
                made = self.call("prepare", zone="Work", verb=verb, line=line, **more)
                self.assertEqual("not_prepared", made.get("error"), made)
                self.assertIn(words, made["say"])
        self.assertEqual([], [p.name for p in Path(self.w.store.root).glob("lines-*")])

    def test_a_copy_of_the_list_that_a_stopped_service_left_is_removed(self):
        self.saved(FOUR[1])
        left = Path(self.w.store.root) / "lines-old"
        left.mkdir()
        (left / "Todo.md").write_text("LEFTMARK")
        os.utime(str(left), (time.time() - 600,) * 2)
        self.assertEqual("prepared", self.call("prepare", zone="Work", verb="todo-done", line="Invoice for September")["state"])
        self.assertFalse(left.exists())

    def test_a_list_that_cannot_be_looked_at_is_a_refusal(self):
        (self.root / "System" / "status" / "page_action.py").write_text("raise SystemExit(3)\n")
        got = self.refused(FOUR[:3])
        self.assertIn("could not be read", got["say"])

    def test_a_connection_that_only_reads_cannot_save(self):
        self.s.kind = "reader"
        self.assertEqual("read_only", self.call("save", zone="Work", changes=FOUR[1])["error"])


class TestHalfway(SavesCase):
    LIST = [FOUR[1], {"verb": "todo-add", "text": FOUR[1]["text"]}, FOUR[3]]            # the second is the first again, which the list says when it runs

    def test_a_change_that_fails_stops_the_ones_after_it(self):
        got = self.saved(self.LIST, operation_id="halfway-01")
        self.assertEqual(("stopped", False), (got["state"], got["saved"]), got)
        self.assertEqual(["saved", "refused", "not_run"], [r["state"] for r in got["receipts"]])
        self.assertIn("1 of 3 changes were saved", got["say"])
        self.assertIn("Change 2 (todo-add) was not saved", got["say"])
        self.assertIn("already in the list", got["say"])
        self.assertIn("Not run: change 3", got["say"])
        self.assertNotIn("status: parked", (self.root / TH).read_text())

    def test_the_same_call_again_saves_nothing_twice_and_does_not_go_on(self):
        first = self.saved(self.LIST, operation_id="halfway-01")
        before = self.tree()
        again = self.call("save", zone="Work", changes=self.LIST, operation_id="halfway-01")
        self.assertEqual(self.as_first(again), {k: v for k, v in first.items() if k != "handle"})
        self.assertEqual(before, self.tree())

    def test_a_restart_halfway_ends_the_list_and_a_repeat_runs_nothing(self):
        """The service stops while the first change runs: its thread goes, and with it the lock. The worker lives on and saves its change."""
        gone = threading.Event()

        class Stopped(BaseException):
            pass
        real = saves.time

        class Clock:
            time = staticmethod(real.time)

            @staticmethod
            def sleep(seconds):
                gone.set()
                raise Stopped()                    # the thread ends where a kill would end it: while it waits for the first change
        saves.time = Clock
        self.addCleanup(lambda: setattr(saves, "time", real))
        real_settle = saves.Saves.settle
        saves.Saves.settle = lambda self_, rec, driven=None: rec if driven is False else real_settle(self_, rec, driven)     # a killed thread settles nothing
        self.addCleanup(lambda: setattr(saves.Saves, "settle", real_settle))
        hook, threading.excepthook = threading.excepthook, lambda args: None
        self.addCleanup(lambda: setattr(threading, "excepthook", hook))
        self.direct().save("Work", FOUR, "restart-01")
        self.assertTrue(gone.wait(30))
        saves.time = real
        fresh = writes.Writes(self.s)                                     # the service after its restart: nothing but the folder
        got = self.ended("restart-01", fresh)
        self.assertEqual(["saved", "not_run", "not_run", "not_run"], [r["state"] for r in got["receipts"]], got)
        self.assertEqual("stopped", got["state"])
        self.assertIn("The service stopped", got["say"])
        before = self.tree()
        again = saves.Saves(fresh).save("Work", FOUR, "restart-01")
        self.assertEqual(got, self.as_first(again))
        self.assertEqual(before, self.tree())
        self.assertEqual(1, self.count("SAVEMARK"))
        for p in Path(self.w.store.root).rglob("*.json"):
            self.assertNotIn("ADDMARK", p.read_text())

    def test_access_taken_away_between_two_changes_stops_the_list(self):
        asked = []

        def renew():
            asked.append(1)
            return self.s if len(asked) == 1 else None
        self.direct().save("Work", FOUR, "revoked-01", renew)
        got = self.ended("revoked-01")
        self.assertEqual(["saved", "not_run", "not_run", "not_run"], [r["state"] for r in got["receipts"]], got)

    def test_the_session_is_asked_for_again_with_the_calls_own_sign_in(self):
        who = contextvars.ContextVar("who", default="nobody")

        def session_for(ctx):
            if who.get() != "owner":
                raise PermissionError("Sign in again.")
            return self.s
        run = registry.Runner(session_for)
        token = who.set("owner")
        again = run.renew(None, self.handle)
        who.reset(token)
        got = []
        t = threading.Thread(target=lambda: got.append(again()))
        t.start(), t.join()
        self.assertIs(self.s, got[0])
        self.s.change_reach(writable=())                                   # the owner changes the reach at the Mac: the handle stops
        self.assertIsNone(again())


class TestTheId(SavesCase):
    def test_the_same_id_with_other_content_is_refused(self):
        self.saved(FOUR[1], operation_id="content-01")
        before = self.tree()
        got = self.call("save", zone="Work", changes=dict(FOUR[1], text="Other words"), operation_id="content-01")
        self.assertEqual("changed", got["error"])
        self.assertEqual(before, self.tree())

    def test_the_same_id_after_a_restart_gives_the_first_answer(self):
        first = self.saved(FOUR[:2], operation_id="restarted-1")
        again = saves.Saves(writes.Writes(self.s)).save("Work", FOUR[:2], "restarted-1")
        first.pop("handle")
        self.assertEqual({k: v for k, v in first.items() if k != "handle"}, self.as_first(again))
        self.assertEqual((1, 1), (self.count("SAVEMARK"), self.count("ADDMARK")))

    def test_two_calls_at_once_with_one_id_save_once(self):
        got, gate = [], threading.Barrier(6)

        def go():
            w = writes.Writes(self.s)
            gate.wait()
            got.append(saves.Saves(w).save("Work", FOUR, "at-once-01"))
        threads = [threading.Thread(target=go) for _ in range(6)]
        [t.start() for t in threads], [t.join() for t in threads]
        self.assertEqual({"at-once-01"}, {g.get("operation_id") for g in got}, got)
        self.assertEqual("saved", self.ended("at-once-01")["state"])
        self.assertEqual((1, 1), (self.count("SAVEMARK"), self.count("ADDMARK")))

    def test_a_save_needs_an_id_and_says_when_to_make_a_new_one(self):
        """An id the service made up would be lost with the answer, and a repeat would then be a new save."""
        tool = next(t for t in asyncio.run(self.server.list_tools()) if t.name == "save")
        self.assertIn("operation_id", tool.input_schema["required"])
        self.assertIn("Make a new one for each new request", tool.description)
        self.assertIn("send the same request with the same id again", tool.description)
        for none in (None, ""):
            self.assertEqual("not_saved", self.direct().save("Work", FOUR[1], none)["error"])
        self.assertEqual(0, self.count("ADDMARK"))

    def test_an_id_is_the_connections_own(self):
        self.saved(FOUR[1], operation_id="shared-001")
        other = writes.Writes(self.session(readable=("Work",), writable=("Work",), grant_id="grant-two"))
        self.assertEqual("not_found", other.status("shared-001")["error"])
        got = saves.Saves(other).save("Work", dict(FOUR[1], text="Another connection's line"), "shared-001")
        self.assertNotIn("error", got)
        self.assertEqual("saved", self.ended("shared-001", other)["state"])

    def test_an_id_of_another_form_is_refused(self):
        for bad in ("short", "../../../etc", "x" * 65, "with space 1"):
            self.assertEqual("not_saved", self.call("save", zone="Work", changes=FOUR[1], operation_id=bad)["error"], bad)

    def test_a_change_of_a_save_is_not_run_by_execute_nor_taken_by_a_prepare(self):
        """Between the moment its record is written and the moment it runs, no other call may start it."""
        w = self.w
        rec = dict(w.record("ab" * 8, "todo-add", "Work", {"text": "HELDMARK"}, writes.payload_hash("todo-add", "Work", {"text": "HELDMARK"})), save="cd" * 8)
        w.store.write("ab" * 8, rec)
        self.assertEqual("not_found", w.execute("ab" * 8)["error"])
        self.assertNotEqual("ab" * 8, w.prepare("todo-add", "Work", text="HELDMARK")["operation_id"])


    def test_a_new_request_under_an_old_id_is_told_that_nothing_was_saved_now(self):
        first = self.saved(FOUR[1], operation_id="same-id-01")
        self.assertNotIn("repeated", first)
        self.assertNotIn("earlier save", first["say"])
        self.assertEqual("saved", self.saved({"verb": "todo-retire", "line": "ADDMARK", "reason": "x"})["state"])
        again = self.saved(FOUR[1], operation_id="same-id-01")
        self.assertEqual({k: v for k, v in first.items() if k != "handle"}, self.as_first(again))
        self.assertNotIn("ADDMARK", (self.work / "Todo.md").read_text())
        tool = next(t for t in asyncio.run(self.server.list_tools()) if t.name == "save")
        self.assertIn("An answer with `repeated` is the receipt of the earlier save with that id: nothing was saved again, and a new request needs a new id.", tool.description)
        self.assertNotIn("repeated", self.call("status", operation_id="same-id-01"))

    def test_the_words_of_the_tools_carry_the_todo_skills_rule_for_a_line(self):
        rule = "A line is something only the user can do, or something a named person is waiting for."
        skill = Path(__file__).resolve().parents[3] / "template" / "System" / "skills" / "todo" / "reference" / "distil.md"
        self.assertIn(rule, " ".join(skill.read_text(encoding="utf-8").replace("**", "").split()))
        for tool in asyncio.run(self.server.list_tools()):
            if tool.name in ("save", "prepare"):
                self.assertIn(rule, tool.description, tool.name)


class TestTheLookForALine(SavesCase):
    def test_a_look_that_hangs_holds_no_other_prepare(self):
        began, go = threading.Event(), threading.Event()
        real = writes.Writes.lines_refused

        def slow(self_, zone, changes):
            if changes[0][0] == "todo-done":
                began.set()
                go.wait(30)
            return real(self_, zone, changes)
        out = {}
        with unittest.mock.patch.object(writes.Writes, "lines_refused", slow):
            hung = [threading.Thread(target=lambda n=n: out.update({n: writes.Writes(self.s).prepare("todo-done", "Work", line="Invoice for September")})) for n in (1, 2)]
            for t in hung:
                t.start()
            self.addCleanup(go.set)
            self.assertTrue(began.wait(20))
            other = threading.Thread(target=lambda: out.update(other=writes.Writes(self.s).prepare("todo-add", "Work", text="Another chat's line")), daemon=True)
            other.start()
            other.join(10)
            held = other.is_alive()
            go.set()
            for t in hung + [other]:
                t.join(60)
        self.assertFalse(held, "a prepare waited for another one's look at the list")
        self.assertEqual("prepared", out["other"].get("state"), out)
        self.assertEqual(out[1]["operation_id"], out[2]["operation_id"])                # and two of one request are still one operation

    def test_a_line_that_goes_between_the_look_and_the_run_is_refused_when_it_runs(self):
        made = self.call("prepare", zone="Work", verb="todo-done", line="Invoice for September")
        self.assertEqual("saved", self.saved({"verb": "todo-retire", "line": "Invoice for September", "reason": "x"})["state"])
        before = self.tree()
        self.call("execute", operation_id=made["operation_id"])
        got = self.ended(made["operation_id"])
        self.assertEqual("refused", got["state"], got)
        self.assertIn("no open line says that", got["say"])
        self.assertEqual(before, self.tree())


class TestChangesThatDependOnEachOther(SavesCase):
    def test_a_line_may_be_named_by_the_words_an_earlier_change_gave_it(self):
        got = self.saved([{"verb": "todo-edit", "line": "Invoice for September", "text": "Invoice for October"},
                          {"verb": "todo-date", "line": "Invoice for October", "date": "2026-12-29"}])
        self.assertEqual("saved", got["state"], got)
        self.assertRegex((self.work / "Todo.md").read_text(), r"Invoice for October.*2026-12-29")

    def test_a_note_and_then_a_park_of_its_thread(self):
        got = self.saved([FOUR[0], FOUR[3]])
        self.assertEqual("saved", got["state"], got)
        self.assertIn("status: parked", (self.root / TH).read_text())

    def test_a_checkpoint_and_a_park_of_its_thread_are_refused_at_the_check_and_a_wake_before_it_runs(self):
        check = {"verb": "checkpoint", "project": "Acme Review", "thread": "Pricing", "items": [{"kind": "decided", "said": "Dana chose CHECKMARK."}]}
        before = self.tree()
        for changes, words in (([check, dict(FOUR[3], project="acme review")], "waits there for the next wrap"), ([FOUR[3], check], "a parked thread takes none")):
            got = self.call("save", zone="Work", changes=changes)
            self.assertEqual("not_saved", got["error"])
            self.assertIn(words, got["say"])
            self.assertEqual(before, self.tree())
        self.assertEqual("saved", self.saved([FOUR[3]])["state"])
        got = self.saved([dict(FOUR[3], verb="wake"), check])
        self.assertEqual("saved", got["state"], got)
        self.assertEqual(1, self.count("CHECKMARK"))

    def test_the_same_change_twice_is_refused_at_the_check(self):
        got = self.call("save", zone="Work", changes=[FOUR[1], FOUR[3], FOUR[1]])
        self.assertIn("Change 3 of 3 (todo-add): it is the same as change 1", got["say"])
        self.assertEqual(0, self.count("ADDMARK"))


    def test_a_line_that_an_earlier_change_adds_ticks_or_takes_away(self):
        got = self.saved([{"verb": "note-add", "project": "Acme Review", "thread": "Pricing", "text": "We spoke.\n\n- [ ] Call the NOTEMARK carrier"},
                          {"verb": "todo-date", "line": "Call the NOTEMARK carrier", "date": "2026-12-29"},
                          {"verb": "todo-add", "text": "Weigh the NEWMARK box", "target": "Acme Review/Pricing"},
                          {"verb": "todo-done", "line": "Weigh the NEWMARK box"},
                          {"verb": "todo-undo", "line": "Weigh the NEWMARK box"},
                          {"verb": "todo-edit", "line": "Weigh the NEWMARK box", "text": "Weigh both NEWMARK boxes"},
                          {"verb": "todo-retire", "line": "both NEWMARK boxes", "reason": "the carrier weighs them"}])
        self.assertEqual("saved", got.get("state"), got)
        self.assertRegex((self.work / "Todo.md").read_text(), r"NOTEMARK carrier.*2026-12-29")
        before = self.tree()
        for first in ({"verb": "todo-done"}, {"verb": "todo-retire", "reason": "x"}, {"verb": "todo-edit", "text": "Another thing"}):
            got = self.call("save", zone="Work", changes=[dict(first, line="Invoice for September"),
                                                          {"verb": "todo-date", "line": "Invoice for September", "date": "2026-12-29"}])
            self.assertIn("Change 2 of 2 (todo-date): No open line says that in Work.", got.get("say", ""), first)
        got = self.call("save", zone="Work", changes=[{"verb": "todo-add", "text": "Invoice for September, a copy"},
                                                      {"verb": "todo-done", "line": "invoice for"}])
        self.assertIn("2 lines say that in Work", got.get("say", ""))
        self.assertEqual(before, self.tree())


class TestTheWait(SavesCase):
    def slow(self, seconds):
        """Every change takes this long to start: the page action is a stand-in that sleeps."""
        page = self.root / "System" / "status" / "page_action.py"
        page.write_text("import json, sys, time\ntime.sleep(%s)\nprint(json.dumps({'ok': True, 'say': 'Done.'}))\n" % seconds)

    def test_a_save_that_still_runs_after_the_wait_says_so_and_blocks_no_other_call(self):
        self.slow(4)
        real, registry.WAIT = registry.WAIT, 1.0
        self.addCleanup(lambda: setattr(registry, "WAIT", real))

        async def go():
            import anyio
            out = {}

            async def save():
                began = time.monotonic()
                got = await self.server.call_tool("save", {"zone": "Work", "changes": FOUR[1], "operation_id": "slow-0001", "handle": self.handle})
                out["save"], out["took"] = json.loads(got.content[0].text), time.monotonic() - began

            async def others():
                await anyio.sleep(0.2)
                began = time.monotonic()
                for _ in range(3):
                    await self.server.call_tool("check_name", {"zone": "Nowhere", "kind": "project", "name": "Gamma", "handle": self.handle})
                out["others"] = time.monotonic() - began
            limiter = anyio.to_thread.current_default_thread_limiter()
            limiter.total_tokens = 1                                         # one thread for everything: a wait that held it would hold the rest
            async with anyio.create_task_group() as group:
                group.start_soon(save)
                group.start_soon(others)
            return out
        out = asyncio.run(go())
        self.assertEqual("running", out["save"]["state"], out)
        self.assertIn("Ask for its status", out["save"]["say"])
        self.assertLess(out["took"], 3.5)
        self.assertLess(out["others"], 0.9)
        self.assertEqual("saved", self.ended("slow-0001")["state"])

    def test_execute_waits_for_the_end_too(self):
        made = self.call("prepare", verb="todo-add", zone="Work", text="WAITMARK")
        got = self.call("execute", operation_id=made["operation_id"])
        self.assertEqual("saved", got["state"], got)

    def test_the_wait_is_a_few_seconds(self):
        self.assertTrue(2 <= registry.WAIT <= 10)


if __name__ == "__main__":
    unittest.main()
