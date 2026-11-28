"""What a remote write carries of where it came from (#734).

A note's `via` says remote and names the connection. A Todo line, a wrap's Resume here block and a checkpoint item carry the
connection's name in their words. A connection that reaches a walled zone and writes outside it says so, and names itself. The same
acts at the Mac carry no mark. A connection that reaches a walled zone never writes to Knowledge, and the refusal names nothing behind
the wall. The effect is checked against the workspace's real page_action.py, run as a process of its own, in a fixture workspace.

Run with the extra's runtime:  python -m unittest test_marks     (from extras/remote/tests)
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import subprocess
import sys
import unittest

sys.dont_write_bytecode = True

import test_tools_wrap as wrapped  # noqa: E402
import test_tools_writes as base  # noqa: E402
import tools_support as support  # noqa: E402
from tools import common, marks, writes  # noqa: E402

PROJECT, THREAD = wrapped.PROJECT, wrapped.THREAD
TODAY = dt.date.today().isoformat()


class MarkCase(wrapped.WrapCase):
    def as_connection(self, name="Test phone", marks_=(), writable=("Work",)):
        """The same fixture, written to by a connection of this name; `marks_` makes it a connection that reaches a walled zone."""
        self.s = self.session(readable=("Work", "Knowledge", "docs"), writable=writable, name=name, marks=marks_)
        self.w = writes.Writes(self.s)

    def note(self, mark):
        found = [p for p in (self.work / PROJECT).rglob("*.md") if mark in p.read_text() and p.name != THREAD + ".md"]
        self.assertEqual(1, len(found), mark)
        return found[0]

    def mac(self, req):
        """The same act at the Mac: the page action as a session runs it."""
        got = subprocess.run([sys.executable, str(self.root / "System" / "status" / "page_action.py"), "--workspace", str(self.root),
                              "--via", "session"], input=json.dumps(req), capture_output=True, text=True, timeout=300,
                             env=dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull))
        return json.loads(got.stdout)


class TestARemoteNoteTodoLineAndWrapCarryTheMark(MarkCase):
    def test_a_note_says_remote_and_names_the_connection_in_its_via(self):
        self.as_connection("Test phone")
        op, out = self.go("note-add", project=PROJECT, thread=THREAD, text="Dana confirmed the price. NOTEVIA")
        self.assertEqual("saved", out["state"], out)
        text = self.note("NOTEVIA").read_text()
        front = text.split("---")[1]
        self.assertRegex(front, r"via: .*remote.*Test phone")
        self.assertNotRegex(front, r"via: ask")
        self.assertNotIn(marks.WRITTEN, text)             # an ordinary connection: the via is the mark, no line is added to the words

    def test_a_todo_line_ends_with_the_connections_name(self):
        self.as_connection("Test phone")
        op, out = self.go("todo-add", text="Call Dana about the pallets TODOMARK", target="%s/%s" % (PROJECT, THREAD))
        self.assertEqual("saved", out["state"], out)
        line = [l for l in (self.work / "Todo.md").read_text().splitlines() if "TODOMARK" in l][0]
        self.assertIn("TODOMARK (remote: Test phone)", line)

    def test_a_reworded_line_carries_it_too(self):
        self.as_connection("Test phone")
        self.assertEqual("saved", self.go("todo-edit", line="Invoice for September", text="Acme Corp: Invoice EDITMARK")[1]["state"])
        line = [l for l in (self.work / "Todo.md").read_text().splitlines() if "EDITMARK" in l][0]
        self.assertTrue(line.rstrip().endswith("(remote: Test phone)") or "(remote: Test phone)" in line, line)

    def test_a_wrap_writes_one_visible_line_in_the_block_with_the_name_and_the_date(self):
        self.as_connection("Test phone")
        op, out = self.do_wrap()
        self.assertEqual("saved", out["state"], out)
        text = (self.root / base.TH).read_text()
        block = text.split("### Resume here", 1)[1].split("\n### ", 1)[0].split("Sent the draft to Dana.")[0]      # the block, before the dated entry
        self.assertEqual(1, block.count(marks.WRITTEN))
        self.assertIn("%s Test phone on %s." % (marks.WRITTEN, TODAY), block)
        todo = (self.work / "Todo.md").read_text()
        self.assertIn("fill in the tier-two volume 📅 2026-12-02 (remote: Test phone)", todo)

    def test_a_checkpoint_item_carries_the_name(self):
        self.as_connection("Test phone")
        items = [{"id": "d1", "kind": "decided", "said": "Dana said the pallet price holds. CHECKMARK"}]
        self.assertEqual("saved", self.go("checkpoint", project=PROJECT, thread=THREAD, items=items)[1]["state"])
        line = [l for l in (self.root / base.TH).read_text().splitlines() if "CHECKMARK" in l][0]
        self.assertIn("(remote: Test phone)", line)

    def test_what_the_extra_changed_is_the_mark_and_nothing_else(self):
        """A twin of the workspace takes the marked words at the Mac: the two end in one tree."""
        import shutil
        from pathlib import Path
        self.as_connection("Test phone")
        twin = Path(self._tmp.name) / "twin"
        shutil.copytree(str(self.root), str(twin), ignore=shutil.ignore_patterns("__pycache__"), symlinks=True)
        o = marks.origin(self.s, "Work", self.root, TODAY)
        sent = marks.words("wrap", dict(project=PROJECT, thread=THREAD, **wrapped.words()), o)
        mac = self.mac_in(twin, {"verb": "wrap", "zone": "Work", "project": PROJECT, "thread": THREAD,
                                 "input": {k: sent[k] for k in ("resume", "entry", "message", "todo")}})
        self.assertTrue(mac["ok"], mac)
        op, out = self.do_wrap()
        self.assertEqual("saved", out["state"], out)
        tree = lambda zone: base.git(zone, "rev-parse", "HEAD^{tree}").strip()
        self.assertEqual(tree(twin / "Zones" / "Work"), tree(self.work))

    def mac_in(self, root, req):
        got = subprocess.run([sys.executable, str(root / "System" / "status" / "page_action.py"), "--workspace", str(root), "--via", "session"],
                             input=json.dumps(req), capture_output=True, text=True, timeout=300, env=dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull))
        return json.loads(got.stdout)


class TestTheSameActsAtTheMacCarryNoMark(MarkCase):
    def test_a_note_a_todo_line_and_a_wrap_at_the_mac_carry_none(self):
        done = self.mac({"verb": "note-add", "zone": "Work", "project": PROJECT, "thread": THREAD, "text": "Dana confirmed. MACNOTE"})
        self.assertTrue(done["ok"], done)
        text = self.note("MACNOTE").read_text()
        self.assertRegex(text, r'via: "?ask')
        self.assertNotIn("remote", text.lower())
        added = self.mac({"verb": "todo-add", "zone": "Work", "text": "Call Dana MACLINE", "target": "%s/%s" % (PROJECT, THREAD)})
        self.assertTrue(added["ok"], added)
        self.assertNotIn("remote", [l for l in (self.work / "Todo.md").read_text().splitlines() if "MACLINE" in l][0])
        wrapped_at_mac = self.mac({"verb": "wrap", "zone": "Work", "project": PROJECT, "thread": THREAD, "input": wrapped.words()})
        self.assertTrue(wrapped_at_mac["ok"], wrapped_at_mac)
        self.assertNotIn(marks.WRITTEN, (self.root / base.TH).read_text())
        self.assertNotIn("(remote", (self.work / "Todo.md").read_text())

    def test_a_name_in_the_environment_is_not_believed_for_a_note_made_at_the_mac(self):
        got = subprocess.run([sys.executable, str(self.root / "System" / "status" / "page_action.py"), "--workspace", str(self.root),
                              "--via", "session"], input=json.dumps({"verb": "note-add", "zone": "Work", "project": PROJECT, "thread": THREAD,
                                                                     "text": "Envnote. ENVNOTE"}),
                             capture_output=True, text=True, timeout=300,
                             env=dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GARRICK_REMOTE_CONNECTION="Someone", GARRICK_REMOTE_MARK="x"))
        self.assertTrue(json.loads(got.stdout)["ok"], got.stdout)
        self.assertNotIn("Someone", self.note("ENVNOTE").read_text())


class TestWhatElseAConnectionAuthorsCarriesTheMark(MarkCase):            # X9, X8, C1
    def test_a_retire_reason_carries_it(self):
        self.as_connection("Test phone")
        out = self.go("todo-retire", line="Invoice for September", reason="the order moved to Birch")[1]
        self.assertEqual("saved", out["state"], out)
        expired = list((self.work / "archive").glob("Todo-expired-*.md"))[0].read_text()
        self.assertIn("superseded by the order moved to Birch (remote: Test phone)", expired)

    def test_a_wraps_dated_entry_ends_with_the_line_as_the_block_does(self):
        self.as_connection("Test phone")
        self.assertEqual("saved", self.do_wrap()[1]["state"])
        text = (self.root / base.TH).read_text()
        self.assertEqual(2, text.count("%s Test phone on %s." % (marks.WRITTEN, TODAY)))
        entry = text.split("Sent the draft to Dana.", 1)[1]
        self.assertTrue(entry.lstrip().startswith("%s Test phone" % marks.WRITTEN), entry[:200])

    def test_a_record_with_no_origin_is_marked_as_written_by_an_assistant(self):
        from tools import run_op
        rec = {"id": "0123456789abcdef", "verb": "todo-add", "zone": "Work", "fields": {"text": "Call Dana OLDREC"}}
        argv, stdin = run_op.command(str(self.root), rec)
        self.assertEqual("Call Dana OLDREC (remote: An assistant)", json.loads(stdin)["text"])
        edit = {"id": "0123456789abcdef", "verb": "todo-edit", "zone": "Work", "fields": {"line": "Invoice", "text": "Invoice OLDEDIT"}}
        self.assertIn("--text=Invoice OLDEDIT (remote: An assistant)", run_op.command(str(self.root), edit)[0])

    def test_a_line_that_the_mark_would_make_too_long_is_refused_at_prepare_and_one_that_fits_is_saved(self):
        self.as_connection("Test phone", (("personal", "m1"),))                # the longest mark: a name of thirty characters and the walled words
        for verb, fields in (("todo-add", {"text": "x" * 1000}), ("todo-add", {"text": "x" * 921}),
                             ("todo-edit", {"line": "Invoice for September", "text": "y" * 1000})):
            self.assertEqual("not_prepared", self.w.prepare(verb, "Work", **fields)["error"], (verb, len(fields["text"])))
        self.as_connection("T" * 30, (("personal", "m1"),))
        op, out = self.go("todo-add", text="z" * 920)
        self.assertEqual("saved", out["state"], out)
        self.assertIn("z" * 920 + " (remote: " + "T" * 30 + ", reaches a walled zone)", (self.work / "Todo.md").read_text())


class TestTheHoldVariableIsBelievedForARemoteNoteOnly(MarkCase):          # X6, C5
    def note_with(self, via, mark):
        req = {"verb": "note-add", "zone": "Work", "project": PROJECT, "thread": THREAD, "text": "Dana confirmed. %s\nTodo: call Dana about %s\n" % (mark, mark)}
        got = subprocess.run([sys.executable, str(self.root / "System" / "status" / "page_action.py"), "--workspace", str(self.root), "--via", via],
                             input=json.dumps(req), capture_output=True, text=True, timeout=300,
                             env=dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GARRICK_REMOTE_HOLD_ACTIONS="1"))
        self.assertTrue(json.loads(got.stdout)["ok"], got.stdout)
        return (self.work / "Todo.md").read_text()

    def test_a_session_at_the_mac_that_has_it_set_keeps_the_notes_actions(self):
        self.assertIn("call Dana about HOLDSESSION", self.note_with("session", "HOLDSESSION"))

    def test_a_remote_note_that_has_it_set_leaves_them_in_the_note(self):
        self.assertNotIn("call Dana about HOLDREMOTE", self.note_with("remote", "HOLDREMOTE"))
        self.assertEqual(1, len([p for p in (self.work / PROJECT).rglob("*.md") if "HOLDREMOTE" in p.read_text()]))


class TestAWalledConnectionWritingIntoAnOpenZone(MarkCase):
    """The connection reaches a walled zone (its Session holds the marker of one, here "personal") and writes into Work, which is not that
    zone: so the write is one outside its wall, and says so."""

    WALL = (("personal", "m1"),)

    def setUp(self):
        super().setUp()
        self.as_connection("Garden phone", self.WALL)

    def test_a_note_carries_a_visible_line_that_names_the_connection(self):
        op, out = self.go("note-add", project=PROJECT, thread=THREAD, text="Dana confirmed the price. WALLNOTE")
        self.assertEqual("saved", out["state"], out)
        text = self.note("WALLNOTE").read_text()
        self.assertRegex(text.split("---")[1], r"via: .*remote.*Garden phone")
        body = text.split("---", 2)[2]
        self.assertIn("%s Garden phone on %s." % (marks.WRITTEN, TODAY), body)
        self.assertIn("also reaches a walled zone", body)

    def test_a_todo_line_says_it_too(self):
        self.go("todo-add", text="Call Dana WALLTODO")
        line = [l for l in (self.work / "Todo.md").read_text().splitlines() if "WALLTODO" in l][0]
        self.assertIn("(remote: Garden phone, reaches a walled zone)", line)

    def test_a_wrap_says_it_in_the_block(self):
        op, out = self.do_wrap()
        self.assertEqual("saved", out["state"], out)
        block = (self.root / base.TH).read_text().split("### Resume here", 1)[1]
        self.assertIn("%s Garden phone on %s. %s" % (marks.WRITTEN, TODAY, marks.WALLED_SAY), block)

    def test_a_write_into_its_own_walled_zone_carries_the_plain_mark_only(self):
        self.as_connection("Garden phone", (("work", "m1"),))
        self.go("todo-add", text="Call Dana OWNZONE")
        line = [l for l in (self.work / "Todo.md").read_text().splitlines() if "OWNZONE" in l][0]
        self.assertIn("(remote: Garden phone)", line)
        self.assertNotIn("walled", line)

    def test_the_record_of_the_operation_keeps_who_wrote_it_and_what_the_mark_says_of_the_wall(self):
        op, out = self.go("todo-add", text="Call Dana RECMARK")
        rec = self.w.store.read(op)
        self.assertEqual({"name": "Garden phone", "walled": True, "outside": True}, {k: rec["origin"][k] for k in ("name", "walled", "outside")})
        self.assertNotIn("personal", json.dumps(rec["origin"]).lower())          # the walled zone is not named in it


class TestAWalledConnectionNeverWritesToKnowledge(MarkCase):
    def test_every_write_to_knowledge_is_refused_and_names_nothing_behind_the_wall(self):
        self.as_connection("Garden phone", (("personal", "m1"),), writable=("Work", "Personal", "Knowledge"))
        for verb, fields in (("note-add", dict(project="Anything", text="x")), ("todo-add", dict(text="x")),
                             ("wrap", dict(project="Anything", thread="T", **wrapped.words()))):
            for zone in ("Knowledge", "knowledge", " Knowledge ", "docs"):
                out = self.w.prepare(verb, zone, **fields)
                self.assertEqual(common.NEW_REACH, out.get("error"), (verb, zone, out))
                self.assertEqual(common.WRITE_REACH_SAY, out["say"])
                for name in ("Personal", "Birch", "personal"):
                    self.assertNotIn(name, json.dumps(out))
        self.assertEqual([], list(self.w.store.all()))

    def test_an_operation_prepared_before_and_run_now_is_refused_too(self):
        self.as_connection("Garden phone", (("personal", "m1"),))
        rec = {"id": "0123456789abcdef", "grant": self.w.grant, "verb": "todo-add", "zone": "Knowledge", "state": "prepared",
               "fields": {"text": "x"}, "hash": "h", "created": 0, "workspace": str(self.root)}
        self.assertEqual("reach", self.w.refusal_before(rec))


class TestTheNameInAMark(MarkCase):
    def test_a_name_is_cleaned_to_letters_digits_and_a_few_marks_and_cut(self):
        self.assertEqual("Phone 2 of Jo", marks.clean_name("Phone\n2 [of] Jo\x00", self.root))
        self.assertEqual("An assistant", marks.clean_name("", self.root))
        self.assertLessEqual(len(marks.clean_name("x" * 200, self.root)), marks.NAME_MOST)
        self.assertNotRegex(marks.clean_name("a|b#c<d>`e`", self.root), r"[|#<>`]")

    def test_a_name_that_holds_a_zone_a_party_or_a_path_is_not_carried(self):
        for name in ("Personal phone", "personal", "Work laptop", "Acme Corp phone", "Birch & Co", "birch", "Personal/Birch Entry", "..\\Personal"):
            self.assertEqual("An assistant", marks.clean_name(name, self.root), name)

    def test_a_zone_or_party_name_inside_a_name_makes_it_fall_back_glued_or_not(self):                         # C3, N2
        for name in ("Personal assistant", "my Work phone", "Birch tablet", "birch", "Acme Corp", "The Personal/Birch Entry", "a~Work",
                     "Workphone", "MyPersonal", "Personal_notes", "Personal2", "AcmeBot", "Network", "Birchwood"):
            self.assertEqual("An assistant", marks.clean_name(name, self.root), name)
        for name in ("Maple phone", "Jo's tablet", "Phone 2"):
            self.assertEqual(name, marks.clean_name(name, self.root), name)

    def test_names_that_fall_back_do_not_read_alike(self):                                                    # N3
        import hashlib
        a = marks.origin(self.session(name="Work phone", grant_id="grant-a"), "Work", self.root)["name"]
        b = marks.origin(self.session(name="Work tablet", grant_id="grant-b"), "Work", self.root)["name"]
        c = marks.origin(self.session(name="", grant_id="grant-c"), "Work", self.root)["name"]
        self.assertEqual(3, len({a, b, c}))
        for got, gid in ((a, "grant-a"), (b, "grant-b")):
            self.assertEqual("An assistant " + hashlib.sha256(gid.encode()).hexdigest()[:4], got)
            self.assertNotIn(gid, got)                                                                       # never the grant id itself
        self.assertEqual("Maple phone", marks.origin(self.session(name="Maple phone"), "Work", self.root)["name"])
        self.assertEqual("An assistant", marks.unknown()["name"])

    def test_a_name_of_three_characters_is_only_a_word_and_a_digit_or_underscore_is_an_edge(self):            # N2
        real = marks.hidden_words
        marks.hidden_words = lambda ws: ["sdo"]
        try:
            for name in ("sdo phone", "SDO2", "sdo_notes", "my sdo", "2sdo"):
                self.assertEqual("An assistant", marks.clean_name(name, self.root), name)
            for name in ("Gesdo phone", "Sdoa tablet"):
                self.assertEqual(name, marks.clean_name(name, self.root), name)
        finally:
            marks.hidden_words = real

    def test_a_connection_named_after_a_walled_zone_leaves_no_trace_of_it_in_an_open_zone(self):
        self.as_connection("Personal Birch Entry", (("personal", "m1"),))
        self.go("note-add", project=PROJECT, thread=THREAD, text="Dana confirmed. NAMETRACE")
        self.go("todo-add", text="Call Dana NAMETODO")
        self.do_wrap()
        everything = self.note("NAMETRACE").read_text() + (self.work / "Todo.md").read_text() + (self.root / base.TH).read_text()
        self.assertNotIn("Birch Entry", everything)
        self.assertNotRegex(everything, r"(?i)remote: Personal")
        self.assertIn("An assistant", everything)


if __name__ == "__main__":
    unittest.main()
