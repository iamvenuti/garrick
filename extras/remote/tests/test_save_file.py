"""save_file: one whole file out of a chat into a thread or a project, and the one way in that it shares with the upload page (#1017).

    <runtime python> -m unittest test_save_file        (from extras/remote/tests)

The refusals come first. Each save runs the real process (file_save.py) over a real git repository with the workspace's own page action. Invented
names only.
"""
from __future__ import annotations

import asyncio
import base64
import errno
import hashlib
import io
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock
import uuid
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_tools_files as listing  # noqa: E402
from fixtures import stand_in_hook  # noqa: E402
from remote_fixture import REPO, mod  # noqa: E402
from test_several_zones import git  # noqa: E402

sys.path.insert(0, str(REPO / "tests"))
try:
    from test_remote_file_check import package, png  # noqa: E402
    from tools import file_check, file_links, file_reach, file_save, files_in, made, marks, run_op, writes  # noqa: E402
except ImportError:                 # a Garrick before #1017: each test says so in setUp
    files_in = None

PLACE = "Work/Acme Review/Pricing"
WALL_HOOK = "echo 'Commit refused: Quote.xlsx names Birch, which is Personal. Take it out, then commit again.' >&2\nexit 1\n"


class Way(listing.Files):
    """A chat in Work of a connection with files turned on, and what stands in Work's own folder."""

    def setUp(self):
        super().setUp()
        self.assertIn("save_file", [t.name for t in asyncio.run(self.srv.list_tools())], "a chat cannot save a file")
        mod("state").set_status("on")
        self.assertTrue(mod("switches").put(self.gid, "files", True))
        self.work = self.root / "Zones" / "Work"
        self.deliverables = self.work / "Acme Review" / "Deliverables"
        shutil.rmtree(str(self.deliverables), ignore_errors=True)            # the fixture's project has one: a test that wants it makes it
        git(self.work, "add", "-A")
        git(self.work, "commit", "-q", "--allow-empty", "-m", "ready")
        self.book = package()
        self.before = self.head()

    def head(self):
        return git(self.work, "rev-parse", "HEAD").strip()

    def give(self, name="Quote.xlsx", data=None, op=None, place=PLACE, h=None, **more):
        data = self.book if data is None else data
        return self.call(self.srv, "save_file", dict(more, place=place, name=name, content=base64.b64encode(data).decode(), operation_id=op or uuid.uuid4().hex), h or self.h)

    def end(self, out):
        return self.finished(self.srv, out["operation_id"], self.h) if out.get("state") == "running" else out

    def done(self, *args, **kw):
        out = self.end(self.give(*args, **kw))
        self.assertTrue(out.get("saved"), out)
        return out

    def nothing(self, out, say=None, code=None):
        """Refused, in these words, with no file, no commit and nothing staged."""
        out = self.end(out)
        self.assertFalse(out.get("saved"), out)
        if say:
            self.assertIn(say, out["say"])
        if code:
            self.assertEqual(code, out.get("error") or out.get("state"), out)
        self.assertEqual(self.before, self.head(), "a commit was made")
        self.assertEqual("", git(self.work, "status", "--porcelain", "--ignored=no"), "something was left behind")
        self.assertEqual([], [str(p) for p in self.work.rglob(".garrick-*")])
        self.wait_for(lambda: not self.standing(), "the bytes were kept: %s" % self.standing())
        return out

    def standing(self):
        folder = Path(os.environ["GARRICK_REMOTE_HOME"]) / "incoming"
        return [str(p) for p in folder.rglob("*")] if folder.is_dir() else []

    def wait_for(self, what, say, seconds=20):
        end = time.time() + seconds
        while not what():
            self.assertLess(time.time(), end, say)
            time.sleep(0.05)


class WhoMay(Way):
    def test_not_with_the_switch_off(self):
        mod("switches").put(self.gid, "files", False)
        self.nothing(self.give(), file_reach.OFF)

    def test_the_switch_is_off_until_the_owner_turns_it_on(self):
        other = self.grant("Another")
        srv = self.server(other)
        out = self.call(srv, "save_file", {"place": PLACE, "name": "Quote.xlsx", "content": "YQ==", "operation_id": "a" * 12}, self.chat(srv, "Work"))
        self.nothing(out, file_reach.OFF)

    def test_not_without_the_zone_s_write(self):
        self.put(self.gid, ("Work",), write=False)
        self.h = self.chat(self.srv, "Work")
        self.nothing(self.give())

    def test_not_for_a_connection_that_only_reads(self):
        for n, kw in enumerate(({"classes": ("read",)}, {"classes": ("read",), "kind": "reader"})):
            gid = self.grant("Reads %d" % n, **kw)
            mod("switches").put(gid, "files", True)
            srv = self.server(gid)
            out = self.call(srv, "save_file", {"place": PLACE, "name": "Quote.xlsx", "content": "YQ==", "operation_id": "a" * 12}, self.chat(srv, None if kw.get("kind") else "Work"))
            self.nothing(out)

    def test_not_in_another_walled_zone(self):
        self.assertTrue((self.root / "Zones" / "Personal" / "Birch Entry" / "Threads" / "Market Sizing").is_dir(), "the place is not there: this proves nothing")
        for place in ("Personal/Birch Entry/Market Sizing", "Birch Entry/Market Sizing", "Market Sizing"):
            out = self.nothing(self.give(place=place))
            self.assertEqual("", git(self.root / "Zones" / "Personal", "status", "--porcelain"))
            for word in ("Birch", "Market", "Personal"):
                self.assertNotIn(word, out["say"] if "say" in out else out["text"], place)

    def test_what_the_owner_turns_off_while_a_save_waits_counts(self):
        pa, _ = file_save.load(self.root)
        for off in ("switch", "zone", "revoke", "pause"):
            with self.subTest(off):
                with pa.zone_lock(self.work):
                    out = self.give()
                    self.assertEqual("running", out["state"], out)
                    if off == "switch":
                        mod("switches").put(self.gid, "files", False)
                    elif off == "zone":
                        self.put(self.gid, ("Work",), write=False)
                    elif off == "pause":
                        mod("state").set_status("paused")
                    else:
                        self.store.revoke(self.gid)
                store = writes.Store()
                self.wait_for(lambda: store.read(out["operation_id"])["state"] != "running", "it did not end")
                self.assertEqual(file_save.DENIED, store.read(out["operation_id"])["receipt"]["say"])
                self.assertEqual((self.before, ""), (self.head(), git(self.work, "status", "--porcelain")))
                mod("state").set_status("on")
                self.gid = self.grant("Again " + off)
                mod("switches").put(self.gid, "files", True)
                self.srv = self.server(self.gid)
                self.h = self.chat(self.srv, "Work")


class WhereAndWhatName(Way):
    def test_the_place_is_a_name_and_never_a_path(self):
        for place in ("Work", "Work/Acme Review/None", "../Work/Acme Review", "/etc", "Work/Acme Review/Threads/Pricing/../../..", str(self.thread), ""):
            with self.subTest(place):
                self.nothing(self.give(place=place))

    def test_a_name_that_is_not_a_file_s(self):
        for name in ("../Quote.xlsx", "a/Quote.xlsx", "a\\Quote.xlsx", "/etc/Quote.xlsx", "Quote.xlsx\0.txt", "", " ", ".xlsx", "Quote", "Quote.sh", "Quote.xlsm", ".hidden", "x" * 2000 + ".txt"):
            with self.subTest(name[:30]):
                self.nothing(self.give(name))

    def test_never_an_instruction_file(self):
        for name in ("AGENTS.txt", "claude.txt", "\uff23LAUDE.txt", "Claude.local.txt", "SKILL.txt", "gemini.txt"):
            with self.subTest(name):
                self.nothing(self.give(name, b"words"), "Nothing was saved")

    def test_a_name_is_cleaned(self):
        for given, name in (("Quote: \"May\"?.xlsx", "Quote May.xlsx"), (" ..Quote .xlsx", "Quote.xlsx"), ("Caffe\u0300.xlsx", "Caff\u00e8.xlsx"),
                            ("Qu\u202eote\r\n2.xlsx", "Quote 2.xlsx"), ("~$Quote3.xlsx", "Quote3.xlsx")):
            with self.subTest(given):
                self.assertEqual(name, self.done(given)["file"])

    def test_a_file_that_is_there_is_never_replaced(self):
        first = self.put_file("Quote.xlsx", b"the owner's own")
        self.assertEqual("Quote-v2.xlsx", self.done()["file"])
        self.assertEqual("Quote-v3.xlsx", self.done("quote.XLSX".replace("quote", "Quote"))["file"].replace(".XLSX", ".xlsx"))
        self.assertEqual("Quote-v4.xlsx", self.done("Quote-v2.xlsx")["file"])
        self.assertEqual(b"the owner's own", first.read_bytes())

    def test_a_name_that_only_a_link_or_the_history_has_counts_as_taken(self):
        os.symlink("/etc/hosts", str(self.thread / "Quote.xlsx"))
        gone = self.put_file("Offer.xlsx", b"kept in the history")
        git(self.work, "add", "Acme Review/Threads/Pricing/Offer.xlsx")
        git(self.work, "commit", "-q", "-m", "an offer")
        gone.unlink()
        self.assertEqual("Quote-v2.xlsx", self.done()["file"])
        self.assertEqual("Offer-v2.xlsx", self.done("Offer.xlsx")["file"])
        self.assertTrue((self.thread / "Quote.xlsx").is_symlink())

    def test_deliverables_where_there_are_some(self):
        self.assertEqual(PLACE.replace("/", " / ").replace("Work / ", ""), self.done()["place"])
        self.deliverables.mkdir()
        out = self.done()
        self.assertEqual("Acme Review / Deliverables", out["place"])
        self.assertTrue((self.deliverables / "Quote.xlsx").is_file())
        (self.thread / "Deliverables").mkdir()
        self.assertEqual("Acme Review / Pricing / Deliverables", self.done()["place"])

    def test_a_deliverables_that_leads_out_is_not_followed(self):
        with tempfile.TemporaryDirectory() as out:
            os.symlink(out, str(self.thread / "Deliverables"))
            self.assertEqual("Acme Review / Pricing", self.done()["place"])
            self.assertEqual([], os.listdir(out))


class WhatIsInIt(Way):
    def test_what_the_check_refuses_is_not_saved(self):
        for name, data, say in (("Quote.xlsx", package(parts={"xl/vbaProject.bin": b"x"}), file_check.MACRO), ("Quote.xlsx", png(), "but the content is"), ("a.txt", b"a\0b", file_check.NOT_UTF8)):
            with self.subTest(say):
                self.nothing(self.give(name, data), say + " Nothing was saved." if say.endswith(".") else say)
        self.assertEqual([], [r for r in writes.Store().all() if r.get("verb") == "save-file"])

    def test_the_check_has_a_limit_on_time(self):
        from tools import files
        with unittest.mock.patch.object(files, "WAIT", 0.0), unittest.mock.patch.object(files, "LOOK", 0.001):
            self.nothing(self.give())

    def test_a_pdf_has_one_plain_refusal(self):
        self.assertEqual(file_check.PDF, file_reach.PDF)
        for name, data in (("Plan.pdf", b"%PDF-1.7\n%%EOF\n"), ("Plan.PDF", b"words"), ("Note.txt", b"%PDF-1.7\n%%EOF\n"), ("Quote.xlsx", b"%PDF-1.7\n%%EOF\n")):
            out = self.nothing(self.give(name, data))
            self.assertEqual(file_reach.PDF + " Nothing was saved.", out["say"], name)
        told = {t.name: t.description for t in asyncio.run(self.srv.list_tools())}
        self.assertIn("not a PDF", told["save_file"])
        self.assertIn("no PDF", told["upload_link"])
        self.assertNotIn("PDF", next(r["detail"] for r in mod("switches").ROWS if r["key"] == "files"))

    def test_a_file_that_is_too_large_or_not_base64(self):
        self.nothing(self.give("a.txt", b"a" * (files_in.INLINE + 1)), files_in.TOO_BIG)
        for content in ("", "no base64!", "YQ", "a" * 300000):
            out = self.call(self.srv, "save_file", {"place": PLACE, "name": "a.txt", "content": content, "operation_id": uuid.uuid4().hex}, self.h)
            self.nothing(out)

    def test_the_largest_one_fits_in_a_request(self):
        given = dict(place="x" * 400, name="x" * 200, content=base64.b64encode(b"a" * files_in.INLINE).decode(), operation_id="a" * 64, handle="h" * 400)
        whole = json.dumps(given) + "x" * 200                       # and what the protocol puts around it
        self.assertLess(len(whole), mod("limits").BODY_KB * 1024)

    def test_a_formula_in_a_csv_is_said(self):
        self.assertIn(file_check.FORMULAS, self.done("List.csv", b"a,=1+1\n")["say"])

    def test_the_endings_are_the_check_s(self):
        self.assertEqual(set(file_check.KINDS), set(file_reach.ENDINGS))


class NothingIsLeft(Way):
    def test_the_wall_refuses_in_its_own_sentence(self):
        stand_in_hook(self.work, WALL_HOOK)
        pa, _ = file_save.load(self.root)
        out = self.nothing(self.give())
        self.assertIn(out["say"], (pa.wall_refusal(self.root), run_op.WALL_SAYS))
        self.assertIn("A wall holds some material back", out["say"])

    def test_the_real_wall_check_reads_a_text_and_lets_an_ordinary_file_through(self):
        _, lib = file_save.load(self.root)
        hook = self.work / ".git" / "hooks" / "pre-commit"
        hook.write_text(lib.wall_hook_texts()["pre-commit"])
        hook.chmod(0o755)
        for name, text in (("Notes.txt", "See `Zones/Personal/Birch Entry/Birch Entry.md` for the terms.\n"), ("Notes.csv", "a,[[Birch Entry/Birch Entry]]\n")):
            with self.subTest(name):
                out = self.nothing(self.give(name, text.encode()), "A wall holds some material back")
                self.assertNotIn("Birch", json.dumps(out))
        self.assertEqual("Quote.xlsx", self.done()["file"])

    def test_a_hook_that_refuses_for_another_reason(self):
        stand_in_hook(self.work, "echo 'the secret words of a hook' >&2\nexit 1\n")
        self.assertNotIn("secret words", self.nothing(self.give(), file_save.NOT_TAKEN)["say"])

    def test_a_zone_with_no_wall_check(self):
        (self.work / ".git" / "hooks" / "pre-commit").unlink()
        self.nothing(self.give(), file_save.NO_CHECK)

    def test_a_folder_git_leaves_out(self):
        (self.work / ".git" / "info").mkdir(exist_ok=True)
        (self.work / ".git" / "info" / "exclude").write_text("*.xlsx\n")
        self.nothing(self.give(), file_save.LEFT_OUT)
        self.assertEqual([], list(self.thread.glob("*.xlsx")))

    def test_a_zone_in_the_middle_of_a_merge(self):
        for name in ("MERGE_HEAD", "CHERRY_PICK_HEAD", "rebase-merge"):
            with self.subTest(name):
                path = self.work / ".git" / name
                path.mkdir() if name == "rebase-merge" else path.write_text(self.before + "\n")
                self.nothing(self.give(), file_save.BUSY_ZONE)
                path.rmdir() if name == "rebase-merge" else path.unlink()

    def direct(self, op="0123456789abcdef", **over):
        """The save in this process, so that a disk can be made to fail."""
        way = files_in.Coming(self.ctx.session_for(self.root, self.gid).at(self.h))
        path = files_in.standing(op)
        path.write_bytes(self.book)
        about = {"place": ["Acme Review", "Threads", "Pricing"], "name": "Quote.xlsx", "sha256": hashlib.sha256(self.book).hexdigest(), "size": len(self.book), "note": ""}
        rec = way.begin(op, "Work", "0" * 64, about)
        return dict(about, do="save", state=str(way.store.root.parent), op=op, workspace=str(self.root), zone="Work", path=str(path), grant=self.gid,
                    short=rec["grant"], classes=["read", "write"], handle=self.h, origin=rec["origin"], hash=rec["hash"], **over)

    def run_here(self, ask):
        fake = unittest.mock.Mock(buffer=io.BytesIO(json.dumps(ask).encode()))
        with unittest.mock.patch.object(sys, "stdin", fake), unittest.mock.patch.object(sys, "path", list(sys.path)):
            file_save.main()
        return writes.Store().read(ask["op"])

    def test_a_full_disk(self):
        ask = self.direct()
        with unittest.mock.patch.object(file_save.os, "fsync", side_effect=OSError(errno.ENOSPC, "no space")):
            rec = self.run_here(ask)
        self.assertEqual(file_save.FULL, rec["receipt"]["say"])
        self.assertEqual((self.before, ""), (self.head(), git(self.work, "status", "--porcelain")))

    def test_bytes_that_changed_on_the_way(self):
        ask = self.direct()
        Path(ask["path"]).write_bytes(self.book + b"x")
        self.assertEqual(file_save.CHANGED, self.run_here(ask)["receipt"]["say"])
        self.assertEqual("", git(self.work, "status", "--porcelain"))

    def test_a_save_that_was_killed_is_taken_away_again(self):
        stand_in_hook(self.work, "sleep 60\n")
        out = self.give()
        self.assertEqual("running", out["state"])
        store = writes.Store()
        self.wait_for(lambda: (self.thread / "Quote.xlsx").exists(), "the file is not there yet")
        time.sleep(0.5)
        pids = [int(line.split()[0]) for line in subprocess.run(["ps", "-axo", "pid=,ppid=,command="], capture_output=True, text=True).stdout.splitlines()
                if "file_save.py" in line and line.split()[1] == str(os.getpid())]
        self.assertEqual(1, len(pids), pids)
        os.killpg(pids[0], signal.SIGKILL)
        lock = self.work / ".git" / "index.lock"
        if lock.exists():
            lock.unlink()
        self.wait_for(lambda: store.read(out["operation_id"])["state"] != "running", "it was not settled", 60)
        self.assertEqual(file_save.STOPPED, store.read(out["operation_id"])["receipt"]["say"])
        self.nothing(out)

    def test_a_save_that_was_killed_after_its_commit_is_saved(self):
        ask = self.direct()
        with unittest.mock.patch.object(file_save.Save, "saved", side_effect=RuntimeError("killed")):
            self.assertEqual("running", self.run_here(ask)["state"])
        self.assertNotEqual(self.before, self.head())
        store = writes.Store()
        files_in.settle(store, store.read(ask["op"]))
        rec = store.read(ask["op"])
        self.assertEqual(("saved", "Quote.xlsx", self.head()), (rec["state"], rec["receipt"]["file"], rec["receipt"]["commit"]))
        self.assertEqual(self.book, (self.thread / "Quote.xlsx").read_bytes())


class ASave(Way):
    def test_the_file_is_there_byte_for_byte_in_one_commit_of_its_own(self):
        other = self.put_file("Draft.md", b"the owner's own draft\n")
        git(self.work, "add", "Acme Review/Threads/Pricing/Draft.md")
        out = self.done()
        self.assertEqual(self.book, (self.thread / "Quote.xlsx").read_bytes())
        self.assertEqual((hashlib.sha256(self.book).hexdigest(), len(self.book), "Quote.xlsx"), (out["sha256"], out["size"], out["file"]))
        self.assertIn(out["sha256"], out["say"])
        self.assertEqual(self.before, git(self.work, "rev-parse", "HEAD^").strip())
        self.assertEqual("Acme Review/Threads/Pricing/Quote.xlsx", git(self.work, "show", "--name-only", "--format=", "HEAD").strip())
        self.assertEqual("A  \"Acme Review/Threads/Pricing/Draft.md\"", git(self.work, "status", "--porcelain").strip(), "what the owner staged was touched")
        self.assertTrue(other.is_file())
        self.wait_for(lambda: not self.standing(), "the bytes were kept")

    def test_the_service_never_holds_the_page_action(self):
        sys.modules.pop("garrick_page_action", None)
        self.done()
        self.assertNotIn("garrick_page_action", sys.modules)

    def test_who_wrote_it_is_in_the_receipt_the_commit_and_the_record(self):
        out = self.done()
        rec = writes.Store().read(out["operation_id"])
        words = git(self.work, "log", "-1", "--format=%B")
        self.assertIn("Written remotely", words)
        self.assertIn("Garrick-Op: " + out["operation_id"], words)
        self.assertIn("Written remotely", self.call(self.srv, "status", {"operation_id": out["operation_id"]}, self.h)["say"])
        entry = made.entries(Path(os.environ["GARRICK_REMOTE_HOME"]), rec["grant"])[-1]
        self.assertEqual(("Work", "Acme Review/Threads/Pricing/Quote.xlsx", self.head()), (entry["zone"], entry["file"], entry["commit"]))
        self.assertIn("Quote.xlsx", self.list()["text"])

    def test_a_saved_file_and_a_refused_one_are_in_the_list_of_changes(self):
        self.done()
        (self.work / ".git" / "MERGE_HEAD").write_text(self.head() + "\n")
        self.assertFalse(self.end(self.give("Second.xlsx")).get("saved"))
        text = self.call(self.srv, "status", {}, self.h)["text"]
        where = " | a file | %s | " % PLACE.split("/", 1)[1]
        self.assertRegex(text, re.escape(where) + "saved")
        self.assertRegex(text, re.escape(where) + "not saved")

    def test_a_connection_that_reaches_a_walled_zone_says_what_was_not_read(self):
        unread = "The wall check did not read inside this file, and this connection also reaches a walled zone. Look at it at the Mac."
        note = "This connection also reaches a walled zone. Check it at the Mac."
        real = marks.origin
        with unittest.mock.patch.object(marks, "origin", lambda *a: dict(real(*a), outside=False)):
            self.assertNotIn("walled zone", self.done()["say"])
        with unittest.mock.patch.object(marks, "origin", lambda *a: dict(real(*a), outside=True)):
            for name, data, says, never in (("Second.xlsx", None, unread, note), ("List.csv", b"a,b\n", note, unread), ("Note.txt", b"words\n", note, unread)):
                with self.subTest(name):
                    said = self.done(name, data)["say"]
                    self.assertIn(says, said)
                    self.assertNotIn(never, said)
                    self.assertIn(says, " ".join(git(self.work, "log", "-1", "--format=%B").split()))

    def test_the_chat_and_the_owner_are_told_what_the_wall_check_does_not_read(self):
        told = {t.name: t.description for t in asyncio.run(self.srv.list_tools())}["save_file"]
        self.assertIn("does not read inside any other kind", told)
        detail = next(r["detail"] for r in mod("switches").ROWS if r["key"] == "files")
        self.assertIn("the wall check does not read inside an Excel, Word or PowerPoint file, or a picture.", detail)
        self.assertLessEqual(detail.count(". ") + 1, 2)

    def test_the_same_request_again_is_the_same_file(self):
        op = uuid.uuid4().hex
        first, again = self.done(op=op), self.give(op=op)
        self.assertEqual((first["operation_id"], first["file"], True), (again["operation_id"], again["file"], again.get("repeated")))
        self.assertEqual(1, len(list(self.thread.glob("*.xlsx"))))
        self.assertEqual("changed", self.give(op=op, data=package("xlsx", {"xl/a.xml": "<a/>"})).get("error"))
        self.assertEqual("changed", self.give("Other.xlsx", op=op).get("error"))
        self.assertEqual(1, len(list(self.thread.glob("*.xlsx"))))

    def test_twice_at_once_is_one_file(self):
        op, outs = uuid.uuid4().hex, []
        way = lambda: files_in.Coming(self.ctx.session_for(self.root, self.gid).at(self.h))
        ts = [threading.Thread(target=lambda: outs.append(way().save(PLACE, "Quote.xlsx", base64.b64encode(self.book).decode(), op, self.h))) for _ in range(4)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(1, len({o["operation_id"] for o in outs}), outs)
        self.end(outs[0])
        self.assertEqual(["Quote.xlsx"], [p.name for p in self.thread.glob("*.xlsx")])
        self.assertEqual(self.before, git(self.work, "rev-parse", "HEAD^").strip())

    def test_the_content_is_in_no_record(self):
        mark = b"THECONTENTMARK of the file\n"
        out = self.done("a.txt", mark)
        state = Path(os.environ["GARRICK_REMOTE_HOME"])
        self.wait_for(lambda: not self.standing(), "the bytes were kept")
        for path in state.rglob("*"):
            if path.is_file():
                self.assertNotIn(b"THECONTENTMARK", path.read_bytes(), path)
                self.assertNotIn(base64.b64encode(mark)[:20], path.read_bytes(), path)
        self.assertTrue(out["saved"])

    def test_a_file_like_this_opens_no_door_to_change_it(self):
        self.done("a.txt", b"words")
        entry = made.entries(Path(os.environ["GARRICK_REMOTE_HOME"]), writes.Store().read(self.done("b.txt", b"words")["operation_id"])["grant"])[-1]
        self.assertEqual("file", entry["created"])


if __name__ == "__main__":
    unittest.main()
