"""The request file (#1041): the wrap and the checkpoint take their words from a file, and the tool removes it.

    cd tests && python3 -m unittest test_request_file

The assistant writes `.wrap-<eight random letters and digits>.json` beside the note and runs one command with `<`. Each command here runs in a shell of
its own, as an assistant runs it. The workspaces are the ones of the wrap's, the recovery's and the read guard's own tests.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

import read_guard_case  # noqa: E402
import test_recover  # noqa: E402
import test_wrap_tool  # noqa: E402
from fixtures import away_from_any_workspace, HAVE_GIT, commit_all, git, write  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
TOOLS = REPO / "template" / "System" / "tools"
sys.path.insert(0, str(TOOLS))
import wrap_lock as wl  # noqa: E402
setUpModule = away_from_any_workspace

payload = test_wrap_tool.payload
NAME = ".wrap-k7q2m9xd.json"


class Files(test_wrap_tool.Base):
    def setUp(self):
        super().setUp()
        for name in ("scaffold.py", "operations.py"):
            shutil.copy2(TOOLS / name, self.root / "System" / "tools" / name)
        (self.root / "System" / "templates").mkdir(parents=True, exist_ok=True)
        self.folder = self.thread.parent

    def put(self, data, folder=None, name=NAME, age=0):
        path = (folder or self.folder) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
        if age:
            os.utime(path, (time.time() - age, time.time() - age))
        return path

    def shell(self, path, tool="wrap.py --today 2026-11-22", cwd=None):
        """The command as the skill gives it: `../` before both paths, from the folder the session is in."""
        up = "../" * len(Path(cwd or self.root).relative_to(self.root).parts)
        given = os.path.relpath(path, self.root) if self.root in path.parents else str(path)
        line = "%s %sSystem/tools/%s < %s" % (shlex.quote(sys.executable), up, tool, shlex.quote(up + given if not os.path.isabs(given) else given))
        return subprocess.run(["/bin/bash", "-c", line], cwd=str(cwd or self.root), capture_output=True, text=True, env=dict(os.environ))

    def changed(self):
        return git(self.work, "status", "--porcelain", "--untracked-files=all").strip()


@unittest.skipUnless(HAVE_GIT, "git is not installed")
class Wrap(Files):
    def test_it_saves_from_each_folder_a_session_opens_in_and_leaves_no_file(self):
        for n, cwd in enumerate((self.root, self.work, self.work / "Northwind", self.folder)):
            with self.subTest(str(cwd)):
                path = self.put(payload(entry="Call number %d." % n), name=".wrap-qm7x2k%02d.json" % n)
                done = self.shell(path, cwd=cwd)
                self.assertEqual((0, "Saved: Northwind, Pricing is wrapped."), (done.returncode, done.stdout.splitlines()[0]), done.stderr)
                self.assertFalse(path.exists())
                self.assertIn("Call number %d." % n, self.thread.read_text(encoding="utf-8"))
                self.assertEqual("", self.changed())

    def test_a_here_document_gives_the_same_note_and_the_same_answer(self):
        start = self.head()
        got = {}
        for how in ("file", "pipe"):
            if how == "file":
                done = self.shell(self.put(payload()))
            else:
                line = "%s System/tools/wrap.py --today 2026-11-22 <<'EOF'\n%s\nEOF" % (shlex.quote(sys.executable), json.dumps(payload()))
                done = subprocess.run(["/bin/bash", "-c", line], cwd=str(self.root), capture_output=True, text=True, env=dict(os.environ))
            got[how] = (done.returncode, done.stdout, git(self.work, "rev-parse", "HEAD^{tree}"))
            git(self.work, "reset", "-q", "--hard", start)
        self.assertEqual(got["pipe"], got["file"])

    def test_a_wrap_with_a_next_step_is_known_as_a_wraps_request(self):
        """#1082: `next` is one of a request's keys, so its file is read, marks the line, and is removed like any other."""
        write(self.work / "Todo.md", "# Work\n\n## Inbox\n\n- [ ] [[Pricing]]: Book the room\n\n## Waiting on\n\n## Done\n")
        commit_all(self.work, "a line")
        data = payload(next="Book the room")
        data["resume"]["rows"]["Next action"] = ""
        self.assertTrue(wl.is_request(data))
        path = self.put(data)
        self.shell(path)
        self.assertFalse(path.exists())
        self.assertIn("- [ ] [[Pricing]]: Book the room #next", (self.work / "Todo.md").read_text(encoding="utf-8"))

    def test_the_file_goes_whatever_the_outcome(self):
        rows = {"refused": payload(entry="See [[260311-home-call]]."), "a missing key": {"zone": "Work"}, "not JSON": "{", "not an object": "[]",
                "not text": None}
        for what, data in rows.items():
            with self.subTest(what):
                path = self.put(data if data is not None else "")
                if data is None:
                    path.write_bytes(b"\xff\xfe{")
                before = self.thread.read_bytes()
                done = self.shell(path)
                self.assertEqual(1, done.returncode)
                self.assertRegex(done.stdout, r"\A(Refused|Failed): ")
                self.assertFalse(path.exists())
                self.assertEqual((before, ""), (self.thread.read_bytes(), self.changed()))

    def test_an_old_file_is_never_saved_and_lets_the_bands_lock_go(self):
        rel = self.thread.relative_to(self.root).as_posix()
        for age in (wl.MAX_AGE + 5, -wl.MAX_AGE - 5):
            with self.subTest(age):
                self.assertTrue(wl.start(self.root, rel))
                path = self.put(payload(lock="held"), age=age)
                done = self.shell(path)
                self.assertEqual(1, done.returncode)
                self.assertIn("more than ten minutes old", done.stdout)
                self.assertFalse(path.exists())
                self.assertEqual((1, []), (self.count(), self.generated(".lock")))

    def test_a_file_in_the_folder_of_other_work_is_refused(self):
        """A session that takes up another's file, or writes its own in the wrong place, saves nothing."""
        write(self.work / "Northwind" / "Threads" / "Freight" / "Freight.md", test_wrap_tool.note_text("Northwind", "Freight", "acme"))
        commit_all(self.work, "freight")
        rows = ((self.work / "Northwind" / "Threads" / "Freight", payload()), (self.root / "Zones" / "Home" / "Garden" / "Threads" / "Beds", payload()),
                (self.folder, payload(thread="")))
        for folder, data in rows:
            with self.subTest(str(folder.relative_to(self.root))):
                path = self.put(data, folder)
                done = self.shell(path)
                self.assertEqual(1, done.returncode)
                self.assertIn("in the folder of other work", done.stdout)
                self.assertFalse(path.exists())
                self.assertEqual((2, ""), (self.count(), self.changed()))

    def test_a_projects_folder_holds_the_request_for_its_hub(self):
        hub = self.work / "Northwind" / "Northwind.md"
        write(hub, test_wrap_tool.note_text("Northwind", "Northwind", "acme").replace("type: thread", "type: project"))
        shutil.rmtree(self.folder.parent)
        commit_all(self.work, "one job")
        data = payload()
        del data["thread"]
        path = self.put(data, hub.parent)
        done = self.shell(path)
        self.assertEqual(0, done.returncode, done.stdout)
        self.assertFalse(path.exists())

    def test_two_sessions_at_once_each_save_their_own_words(self):
        write(self.work / "Northwind" / "Threads" / "Freight" / "Freight.md", test_wrap_tool.note_text("Northwind", "Freight", "acme"))
        commit_all(self.work, "freight")
        one = self.put(payload(entry="Words of the first."), name=".wrap-one1k7q2.json")
        two = self.put(payload(thread="Freight", entry="Words of the second."), self.folder.parent / "Freight", ".wrap-two2m9xd.json")
        same = self.put(payload(entry="Words of a third, on the same thread."), name=".wrap-thr3v5bn.json")
        self.assertEqual(0, self.shell(one).returncode)
        self.assertTrue(two.exists() and same.exists())                 # a newer file of a live session stays
        self.assertEqual(0, self.shell(two).returncode)
        text, other = self.thread.read_text(encoding="utf-8"), (two.parent / "Freight.md").read_text(encoding="utf-8")
        self.assertIn("Words of the first.", text)
        self.assertNotIn("the second", text)
        self.assertIn("Words of the second.", other)
        self.assertNotIn("the first", other)

    def test_a_second_try_needs_a_new_file(self):
        path = self.put(payload(entry="See [[260311-home-call]]."))
        self.assertEqual(1, self.shell(path).returncode)
        again = self.shell(path)
        self.assertEqual((1, ""), (again.returncode, again.stdout))     # the shell finds no file: the tool never starts
        self.assertEqual(0, self.shell(self.put(payload(), name=".wrap-9k2dw4ht.json")).returncode)

    def test_a_wrap_takes_away_an_old_leftover_and_nothing_else(self):
        old = self.put(payload(), name=".wrap-old1k7q2.json", age=wl.MAX_AGE + 5)
        keep = [self.put("{}", name=n, age=wl.MAX_AGE + 5) for n in (".wrap-.json", ".wrap-a b.json", "wrap-old1k7q2.json", ".wrap-old1k7q2.txt")]
        self.assertEqual(0, self.shell(self.put(payload())).returncode)
        self.assertFalse(old.exists())
        self.assertTrue(all(p.exists() for p in keep))

    def test_any_other_file_is_read_as_before_and_never_removed(self):
        target = self.put(payload(), self.folder, "words.json")
        link = self.folder / NAME                                       # the open file is the one it leads to
        link.symlink_to(target)
        for path in (self.put(payload(), self.root / "System" / "generated", "wrap-next.json"), self.put(payload(), self.folder, "wrap.json"), link):
            with self.subTest(str(path)):
                done = self.shell(path)
                self.assertEqual(0, done.returncode, done.stdout + done.stderr)
                self.assertTrue(path.exists() and target.exists())

    def test_a_request_file_anywhere_else_is_refused_and_removed_in_the_workspace(self):
        """Beside the note it has its zone's walls; in System/generated/ every zone's sessions could read it."""
        outside = self.base / "elsewhere" / "Zones" / "Work" / "Northwind" / "Threads" / "Pricing"
        write(outside / "Pricing.md", "# another workspace\n")
        rows = ((self.root / "System" / "generated", False), (self.root, False), (self.work, False), (self.folder / "Deliverables", False),
                (self.folder.parent, False), (outside, True))
        for folder, stays in rows:
            for tool in ("wrap.py --today 2026-11-22", "scaffold.py checkpoint"):
                with self.subTest(str(folder), tool=tool):
                    path = self.put(payload(), folder)
                    done = self.shell(path, tool)
                    self.assertEqual(1, done.returncode, done.stdout)
                    self.assertIn("not in the folder of a thread's or a project's note", done.stdout)
                    self.assertEqual((stays, 1), (path.exists(), self.count()))
                    if stays:
                        path.unlink()

    def test_one_in_a_wrong_place_is_never_claimed(self):
        """A call killed after a claim would leave the words where nothing sweeps them."""
        path = self.put(payload(), self.root / "System" / "generated")
        with open(path) as given, mock.patch.object(wl, "claim", side_effect=AssertionError("claimed")):
            self.assertEqual(("", None, wl.PLACE_REQUEST), wl.take_request(self.root, given))
        self.assertFalse(path.exists())

    def test_one_in_a_wrong_place_stays_when_it_may_be_the_users(self):
        """Refused all the same. A file git tracks, and one whose keys are not a request's, are not the tool's to remove."""
        sources = self.work / "Northwind" / "Sources"
        kept = self.put(payload(), sources, ".wrap-kept5m8w.json")
        git(self.work, "add", "-f", "--", str(kept.relative_to(self.work)))
        git(self.work, "commit", "-qm", "kept")
        head = self.head()
        for path in (kept, self.put({"theme": "dark"}, sources, ".wrap-settings.json"), self.put("[1]", sources, ".wrap-t3v5g9lz.json"),
                     self.put('{"zone": "Work", "pro', sources, ".wrap-w2f6h8zp.json")):
            for tool in ("wrap.py --today 2026-11-22", "scaffold.py checkpoint"):
                with self.subTest(path.name, tool=tool):
                    done = self.shell(path, tool)
                    self.assertEqual((1, True, head), (done.returncode, path.exists(), self.head()), done.stdout)
                    self.assertIn("not in the folder of a thread's or a project's note", done.stdout)

    def test_a_name_that_two_sessions_could_choose_is_refused(self):
        """The one that the skill's first draft printed, a short one, few different characters, a series."""
        for word in ("7f3a", "k7q2m9x", "random", "aaaaaaaa", "ab12ab12", "12345678", "87654321", "abcdefgh", "a1b2c3d4", "A1B2C3D4E5", "xxxxxxxx"):
            with self.subTest(word):
                path = self.put(payload(), name=".wrap-%s.json" % word)
                done = self.shell(path)
                self.assertEqual((1, 1), (done.returncode, self.count()))
                self.assertIn("another session could choose", done.stdout)
                self.assertFalse(path.exists())
        for word in ("k7q2m9xd", "Zr84nqLw", "9k2dw4ht0c"):
            self.assertFalse(wl.weak_name(".wrap-%s.json" % word), word)

    def test_a_file_with_a_second_name_is_never_removed(self):
        """The system says which of its names is open, not always the one given: it is refused, or read as any other file."""
        path, other = self.put(payload()), self.folder / "second name.json"
        os.link(path, other)
        self.shell(path)
        self.assertTrue(path.exists() and other.exists())

    def test_two_calls_at_once_with_one_file_save_it_once(self):
        """Both have it open before either reads: the shell opened it for each."""
        for tool in ("wrap.py --today 2026-11-22",):
            path = self.put(payload(entry="Saved a single time."))
            command = [sys.executable, "-B"] + str(self.root / "System" / "tools" / tool).split(" ")
            with open(path) as one, open(path) as two:
                runs = [subprocess.Popen(command, stdin=f, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, cwd=str(self.root), env=dict(os.environ))
                        for f in (one, two)]
                said = [r.communicate(timeout=60)[0] for r in runs]
            self.assertEqual([0, 1], sorted(r.returncode for r in runs), said)
            self.assertEqual((2, 1), (self.count(), self.thread.read_text(encoding="utf-8").count("Saved a single time.")))
            self.assertEqual([], [p.name for p in self.folder.glob(".wrap-*.json")])

    def test_a_call_that_opened_the_file_before_another_took_it_saves_nothing(self):
        path = self.put(payload())
        with open(path) as late:
            self.assertEqual(0, self.shell(path).returncode)
            text, folder, why = wl.take_request(self.root, late)
        self.assertTrue(why or not text, (text, why))

    def test_a_newer_file_under_the_name_stays_for_its_own_call(self):
        path = self.put(payload(entry="The first."))
        with open(path) as opened:
            path.unlink()
            self.put(payload(entry="The newer one."))
            text, folder, why = wl.take_request(self.root, opened)
        self.assertTrue(why or not text, (text, why))
        self.assertIn("The newer one.", path.read_text(encoding="utf-8"))
        self.assertEqual([path.name], [p.name for p in self.folder.glob(".wrap-*.json")])

    def test_the_input_option_takes_a_request_file_by_the_same_rules(self):
        def give(path):
            return subprocess.run([sys.executable, "-B", str(self.root / "System" / "tools" / "wrap.py"), "--input", str(path)], capture_output=True, text=True, env=dict(os.environ))
        old = self.put(payload(), age=wl.MAX_AGE + 5)
        done = give(old)
        self.assertIn("more than ten minutes old", done.stdout)
        path = self.put(payload())
        self.assertEqual(0, give(path).returncode)
        self.assertFalse(old.exists() or path.exists())
        plain = self.put(payload(entry="Another."), name="wrap.json")
        self.assertEqual(0, give(plain).returncode)
        self.assertTrue(plain.exists())

    def test_a_call_with_a_wrong_option_leaves_no_file(self):
        for tool in ("wrap.py --nothing", "scaffold.py checkpoint --nothing", "scaffold.py checkpoint --zone Work",
                     "scaffold.py checkpoint --read --zone Work --project Northwind --thread Pricing"):
            with self.subTest(tool):
                path = self.put(payload())
                self.shell(path, tool)
                self.assertFalse(path.exists())
                self.assertEqual((1, ""), (self.count(), self.changed()))

    def test_a_zone_that_is_a_link_is_no_zone_and_keeps_no_words(self):
        """A wrap never saved there. The request file goes, as in any refused call."""
        away = self.base / "away"
        shutil.move(str(self.work), str(away))
        self.work.symlink_to(away)
        path = self.put(payload())
        done = self.shell(path)
        self.assertEqual((1, False), (done.returncode, path.exists()), done.stdout)
        self.assertIn("not in this workspace", done.stdout)


@unittest.skipUnless(HAVE_GIT, "git is not installed")
class Rename(Files):
    """A request file that no call read does not stand in the way of the thread's next move (the review's M1)."""

    def run_it(self, *argv):
        return subprocess.run([sys.executable, "-B", "System/tools/scaffold.py", *argv], cwd=str(self.root), capture_output=True, text=True, env=dict(os.environ))

    def test_an_old_one_goes_and_a_young_one_has_its_own_sentence(self):
        names = ("--zone", "Work", "--project", "Northwind", "--thread", "Pricing")
        verbs = (("rename", *names, "--to", "Tariff"), ("delete", *names, "--confirm", "Pricing"))
        start = self.head()
        for verb in verbs:
            with self.subTest(verb[0]):
                young = self.put(payload())
                done = self.run_it(*verb)
                said = done.stdout + done.stderr
                self.assertEqual((1, True), (done.returncode, young.exists()), said)
                self.assertIn("A wrap or a checkpoint is being written in Pricing.", said)
                self.assertNotIn("Commit it", said)
                young.unlink()
                old = self.put(payload(), age=wl.MAX_AGE + 5)
                done = self.run_it(*verb)
                self.assertEqual(0, done.returncode, done.stdout + done.stderr)
                self.assertFalse(old.exists() or (self.folder.parent / "Tariff" / NAME).exists())
                self.assertNotIn(".wrap-", git(self.work, "log", "--name-only", "--format="))
                git(self.work, "reset", "-q", "--hard", start)
                git(self.work, "clean", "-qfd")

    def test_one_in_the_history_moves_along(self):
        kept = self.put(payload(), name=".wrap-kept5m8w.json", age=wl.MAX_AGE + 5)
        git(self.work, "add", "-f", "--", str(kept.relative_to(self.work)))
        git(self.work, "commit", "-qm", "kept")
        self.put(payload(), age=wl.MAX_AGE + 5)
        done = self.run_it("rename", "--zone", "Work", "--project", "Northwind", "--thread", "Pricing", "--to", "Tariff")
        self.assertEqual(0, done.returncode, done.stdout + done.stderr)
        self.assertEqual([kept.name], [p.name for p in (self.folder.parent / "Tariff").glob(".wrap-*")])

    def test_one_whose_words_do_not_read_is_named_and_stays(self):
        path = self.put('{"zone": "Work", "ent', age=wl.MAX_AGE + 5)
        done = self.run_it("rename", "--zone", "Work", "--project", "Northwind", "--thread", "Pricing", "--to", "Tariff")
        said = done.stdout + done.stderr
        self.assertEqual((1, True), (done.returncode, path.exists()), said)
        self.assertIn(NAME, said)
        self.assertIn("they do not read", said)
        self.assertNotIn("Commit it", said)

    def test_the_users_own_file_with_such_a_name_is_never_removed(self):
        path = self.put({"theme": "dark"}, name=".wrap-settings.json", age=wl.MAX_AGE + 5)
        done = self.run_it("delete", "--zone", "Work", "--project", "Northwind", "--thread", "Pricing", "--confirm", "Pricing")
        self.assertEqual((1, True), (done.returncode, path.exists()), done.stdout + done.stderr)

    def test_what_the_app_and_the_band_show_of_one(self):
        """The app's list of files not committed names it like any other new file; the band reads the lock and the last wrap alone."""
        import view
        self.put("{}")
        work = next(r for r in view.repo_records(self.root) if r["name"] == "Work")
        self.assertEqual([["Northwind/Threads/Pricing/" + NAME, ["untracked"]]], work["changes"])
        self.assertEqual(([], []), (self.generated(".lock"), self.generated(".done")))

    def test_a_file_of_the_users_own_still_refuses(self):
        self.put("mine", name="notes.txt")
        done = self.run_it("rename", "--zone", "Work", "--project", "Northwind", "--thread", "Pricing", "--to", "Tariff")
        self.assertIn("Commit it or move it out", done.stdout + done.stderr)

    def test_no_add_of_a_folder_takes_one(self):
        text = (TOOLS / "scaffold.py").read_text(encoding="utf-8")
        adds = [l for l in text.split("\n") if '["add", "-A"' in l]
        self.assertEqual((3, 3), (len(adds), len([l for l in adds if "+ NO_REQUESTS," in l])))
        self.put("{}")
        import scaffold
        git(self.work, "add", "-A", "--", "Northwind", *scaffold.NO_REQUESTS)
        self.assertEqual("", git(self.work, "diff", "--cached", "--name-only").strip())


@unittest.skipUnless(HAVE_GIT, "git is not installed")
class Checkpoint(Files):
    def ask(self, **more):
        return dict({"verb": "checkpoint", "zone": "Work", "project": "Northwind", "thread": "Pricing"}, **more)

    def send(self, data, **kw):
        path = self.put(data, **kw)
        done = self.shell(path, "scaffold.py checkpoint")
        self.assertFalse(path.exists(), done.stdout + done.stderr)
        return done.returncode, json.loads(done.stdout)

    def test_it_writes_from_the_file_and_removes_it(self):
        code, now = self.send(self.ask(read=True))
        self.assertEqual(0, code)
        code, got = self.send(self.ask(base=now["base"], items=[{"kind": "next", "text": "fill in row 14", "by": "user"}]))
        self.assertEqual((0, True), (code, got["wrote"]), got)
        self.assertIn("fill in row 14", self.thread.read_text(encoding="utf-8"))

    def test_an_old_file_and_one_of_other_work_are_refused(self):
        before = self.thread.read_bytes()
        code, got = self.send(self.ask(items=[]), age=wl.MAX_AGE + 5)
        self.assertEqual((1, "request"), (code, got["refused"]))
        self.assertIn("more than ten minutes old", got["say"])
        code, got = self.send(self.ask(), folder=self.root / "Zones" / "Home" / "Garden" / "Threads" / "Beds")
        self.assertEqual((1, "request"), (code, got["refused"]))
        self.assertIn("in the folder of other work", got["say"])
        self.assertEqual(before, self.thread.read_bytes())

    def test_opening_a_thread_takes_away_an_old_leftover(self):
        old, new = self.put(payload(), age=wl.MAX_AGE + 5), self.put("{}", name=".wrap-live8k3p.json")
        done = subprocess.run([sys.executable, "-B", "System/tools/scaffold.py", "checkpoint"], input=json.dumps(self.ask(read=True)), cwd=str(self.root),
                              capture_output=True, text=True, env=dict(os.environ))
        self.assertEqual(0, done.returncode, done.stdout + done.stderr)
        self.assertEqual((False, True), (old.exists(), new.exists()))

    def test_an_open_removes_only_what_is_surely_a_request(self):
        """One row for each condition: all must hold, or the file stays."""
        old = wl.MAX_AGE + 5
        good = dict(age=old)
        rows = [("a request", ".wrap-m4x9t2bq.json", payload(), good, True), ("a checkpoint's", ".wrap-n5y8r3cv.json", self.ask(items=[]), good, True),
                ("one a killed call had taken", ".wrap-p6z7s4dw-taken-4242.json", payload(), good, True),
                ("the user's own", ".wrap-settings.json", {"theme": "dark"}, good, False),
                ("a request with a key of its own", ".wrap-r2w6j8hk.json", dict(payload(), colour="red"), good, False),
                ("a list", ".wrap-t3v5g9lz.json", [1, 2], good, False), ("a name the tool refuses", ".wrap-7f3a.json", payload(), good, False),
                ("a name with a hyphen", ".wrap-keep-me.json", payload(), good, False), ("a young one", ".wrap-u8c4f6xn.json", payload(), {}, False),
                ("an empty one", ".wrap-v9d5g7ym.json", "", good, False), ("half of one", ".wrap-w2f6h8zp.json", '{"zone": "Work", "pro', good, False),
                ("one git tracks", ".wrap-x3g7j9aq.json", payload(), good, False), ("one with two links", ".wrap-y4h8k2br.json", payload(), good, False)]
        paths = {}
        for what, name, data, kw, _ in rows:
            paths[what] = self.put(data, name=name, **kw)
        git(self.work, "add", "-f", "--", str(paths["one git tracks"].relative_to(self.work)))
        os.link(paths["one with two links"], self.folder / "other.json")
        target = self.put(payload(), self.folder, "words.json", age=old)
        link = self.folder / ".wrap-z5j9m3cs.json"
        link.symlink_to(target)
        done = subprocess.run([sys.executable, "-B", "System/tools/scaffold.py", "checkpoint", "--read", "--zone", "Work", "--project", "Northwind",
                               "--thread", "Pricing"], cwd=str(self.root), capture_output=True, text=True, env=dict(os.environ), stdin=subprocess.DEVNULL)
        self.assertEqual(0, done.returncode, done.stdout + done.stderr)
        for what, _, _, _, goes in rows:
            with self.subTest(what):
                self.assertEqual(goes, not paths[what].exists())
        self.assertTrue(link.is_symlink() and target.exists())
        got = json.loads(done.stdout)
        self.assertEqual([".wrap-v9d5g7ym.json", ".wrap-w2f6h8zp.json"], got["left"])
        self.assertIn(".wrap-v9d5g7ym.json and .wrap-w2f6h8zp.json beside the note", got["say"])

    def test_a_file_stays_where_git_does_not_answer(self):
        path = self.put(payload(), age=wl.MAX_AGE + 5)
        with mock.patch.object(wl.subprocess, "run", side_effect=OSError):
            wl.sweep_requests(self.folder)
        self.assertTrue(path.exists())

    def test_the_keys_are_those_of_the_two_requests(self):
        import operations
        import wrap
        self.assertEqual(set(wrap.ALLOWED) | set(operations.DECLARED["checkpoint"].fields) | {"verb"}, set(wl.REQUEST_KEYS))


CONTEXT = """# Context

## Zones

| Zone | Holds | Walled |
|---|---|---|
| Work | the job | %s |
| Home | the house | yes |
| Ventures | own ventures | no |

## Parties

| Party | What it is | Zone | Tag | Domains |
|---|---|---|---|---|
| **Acme Corp** | a client | Work | `acme` | |
| **Jo** | family | Home | `jo` | |
| **Cedar** | a venture | Ventures | `cedar` | |
"""


@unittest.skipUnless(HAVE_GIT, "git is not installed")
class FromAnotherZone(Files):
    """A session in a walled zone writes in that zone alone, by whatever form its words come (the release review's M1)."""

    def setUp(self):
        super().setUp()
        self.zones = self.root / "Zones"
        self.flag("yes")

    def flag(self, work):
        (self.root / "System" / "context.md").write_text(CONTEXT % work, encoding="utf-8")

    def state(self, zone):
        z = self.zones / zone
        return self.head(zone), git(z, "status", "--porcelain", "--untracked-files=all"), self.generated(".lock"), self.generated(".done")

    def go(self, cwd, zone="Home", form="pipe", extra=(), root=None, tool="wrap.py", data=None):
        """One call from `cwd`, with the words in the form named."""
        root = root or self.root
        words = json.dumps(data or payload(zone, entry="Words from %s, by %s." % (Path(cwd).name, form)))
        command = [sys.executable, "-B", str(root / "System" / "tools" / tool), *extra]
        plain = Path(cwd) / "req.json"
        kw = dict(cwd=str(cwd), capture_output=True, text=True, env=dict(os.environ))
        if form == "pipe":
            return subprocess.run(command, input=words, **kw)
        if form == "here":
            line = " ".join(shlex.quote(c) for c in command) + " <<'EOF'\n" + words + "\nEOF"
            return subprocess.run(["/bin/bash", "-c", line], **kw)
        project, thread, _ = test_wrap_tool.CASES[zone]
        path = self.put(words, self.zones / zone / project / "Threads" / thread) if form == "request" else plain
        path.write_text(words, encoding="utf-8")
        self.addCleanup(lambda: path.exists() and path.unlink())
        try:
            if form == "input":
                return subprocess.run(command + ["--input", str(path)], stdin=subprocess.DEVNULL, **kw)
            with open(path) as given:
                return subprocess.run(command, stdin=given, **kw)
        finally:
            plain.exists() and plain.unlink()

    def refused(self, done, before, zone="Home", names=("Work", "Home")):
        self.assertEqual(1, done.returncode, done.stdout + done.stderr)
        self.assertEqual(before, self.state(zone))
        for name in names:
            self.assertIn(name, done.stdout)
        for word in ("Garden", "Beds", "Northwind", "Ventures", "Words from"):
            self.assertNotIn(word, done.stdout)
        self.assertEqual("", done.stderr)

    def test_each_form_of_input_is_refused_at_each_depth(self):
        before = self.state("Home")
        for cwd in (self.work, self.work / "Northwind", self.folder):
            for form in ("pipe", "here", "input", "file", "request"):
                with self.subTest(cwd.name, form=form):
                    done = self.go(cwd, form=form)
                    self.refused(done, before)
                    self.assertIn("from the workspace's own folder or from a session in Home", done.stdout)

    def test_a_checkpoint_is_refused_too_and_a_read_is_not(self):
        before = self.state("Home")
        ask = {"verb": "checkpoint", "zone": "Home", "project": "Garden", "thread": "Beds"}
        got = json.loads(self.go(self.folder, tool="scaffold.py", extra=("checkpoint",), data=dict(ask, read=True)).stdout)
        self.assertTrue(got["ok"], got)
        done = self.go(self.folder, tool="scaffold.py", extra=("checkpoint",),
                       data=dict(ask, base=got["base"], items=[{"kind": "next", "text": "carry this over", "by": "user"}]))
        self.assertEqual(1, done.returncode, done.stdout)
        self.assertIn("a walled zone", json.loads(done.stdout)["say"])
        self.assertEqual(before, self.state("Home"))

    def test_from_the_root_from_system_and_from_an_open_zone_nothing_changes(self):
        for cwd in (self.root, self.root / "System", self.root / "System" / "tools", self.zones, self.zones / "Ventures" / "Orchard"):
            with self.subTest(str(cwd)):
                done = self.go(cwd)
                self.assertEqual(0, done.returncode, done.stdout + done.stderr)
        self.flag("no")
        self.assertEqual(0, self.go(self.work).returncode)

    def test_its_own_zone_goes_in_any_spelling(self):
        done = self.go(self.folder, zone="Work")
        self.assertEqual((0, 2), (done.returncode, self.count()), done.stdout)
        for name in ("Work", "work", "WORK"):
            self.assertEqual("", self.in_folder(self.folder, self.root, name))

    def test_a_flag_that_cannot_be_read_is_walled(self):
        context = self.root / "System" / "context.md"
        for what in ("gone", "no row", "odd word"):
            with self.subTest(what):
                self.flag("maybe")
                if what == "gone":
                    context.unlink()
                elif what == "no row":
                    context.write_text((CONTEXT % "no").replace("| Work | the job | no |\n", ""), encoding="utf-8")
                before = self.state("Home")
                self.refused(self.go(self.work), before)

    def test_a_link_dots_and_another_case_do_not_hide_the_folder(self):
        before = self.state("Home")
        link = self.root / "System" / "shortcut"
        link.symlink_to(self.folder)
        rows = [link, self.zones / "Home" / ".." / "Work", self.root / "System" / ".." / "Zones" / "Work" / "Northwind"]
        if (self.root / "zones" / "WORK").is_dir():
            rows.append(self.root / "zones" / "WORK")
        for cwd in rows:
            with self.subTest(str(cwd)):
                self.refused(self.go(cwd), before)

    def test_another_root_is_no_way_round(self):
        """The same workspace by a link, and a second one that a session in the first names with --root."""
        before = self.state("Home")
        alias = self.base / "Alias"
        alias.symlink_to(self.root)
        self.refused(self.go(self.work, extra=("--root", str(alias))), before)
        other = self.base / "Second"
        shutil.copytree(str(self.root), str(other), symlinks=True)
        head = git(other / "Zones" / "Home", "rev-parse", "HEAD")
        for tool in (self.root, other):
            done = self.go(self.work, extra=("--root", str(other)), root=tool)
            self.assertEqual((1, head), (done.returncode, git(other / "Zones" / "Home", "rev-parse", "HEAD")), done.stdout)
            self.assertIn("in the folder of Work, a walled zone", done.stdout)
        work = git(other / "Zones" / "Work", "rev-parse", "HEAD")
        done = self.go(self.work, zone="Work", extra=("--root", str(other)))
        self.assertEqual((1, work), (done.returncode, git(other / "Zones" / "Work", "rev-parse", "HEAD")), done.stdout)
        self.assertIn("Work of another workspace", done.stdout)

    def test_a_workspace_inside_a_walled_zone_works_on_its_own(self):
        inner = self.work / "Northwind" / "Practice"
        inner.mkdir()
        shutil.copytree(str(self.root / "System"), str(inner / "System"))
        shutil.copytree(str(self.zones / "Home"), str(inner / "Zones" / "Home"))
        self.assertEqual("", self.in_folder(inner, inner, "Home"))
        self.assertIn("a walled zone", self.in_folder(inner, self.root, "Home"))

    def in_folder(self, cwd, root, zone):
        was = os.getcwd()
        os.chdir(cwd)
        try:
            return wl.crossing(root, zone)
        finally:
            os.chdir(was)

    def test_a_lock_on_the_other_zones_note_is_not_released(self):
        self.assertTrue(wl.start(self.root, "Zones/Home/Garden/Threads/Beds/Beds.md"))
        before = self.state("Home")
        self.refused(self.go(self.work, data=dict(payload("Home"), lock="held")), before)


class Recovery(test_recover.Case):
    """A session that wrote its words to the request file is offered after a crash, and says nothing once it is wrapped."""

    def test_it_is_offered_until_it_is_wrapped(self):
        for host in test_recover.HOSTS:
            for tool in ("wrap.py", "scaffold.py checkpoint"):
                for cwd, line in ((self.root, 'python3 System/tools/%s < "Zones/Work/Acme Review/Threads/Pricing/%s"'),
                                  (self.project, 'python3 ../../../System/tools/%s < "../../../Zones/Work/Acme Review/Threads/Pricing/%s"'),
                                  (self.thread, "python3 ../../../../../System/tools/%s < %s")):
                    with self.subTest(host.host, tool=tool, cwd=cwd.name):
                        self.clear()
                        s = self.session(host, cwd=cwd).user("Tier two at 40").write(self.thread / NAME, "{}").run(line % (tool, NAME))
                        s.write(self.thread / "sheet.md").save(self.home)
                        self.assertOffers(s, line)
                        rel = self.note.relative_to(self.root).as_posix()
                        test_recover.wrap_lock.end(self.root, rel, now=self.now - test_recover.HOUR)
                        self.assertSilent(line)
                        test_recover.wrap_lock.done_path(self.root, rel).unlink()


class Walls(read_guard_case.GuardCase):
    def test_no_session_of_another_zone_reads_the_file(self):
        self.settings(**{"read-guard": "enforce"})
        path = read_guard_case.put(self.root / "Zones/Work/Acme/Threads/Kickoff" / NAME, "{}")
        for home, want in ((self.birch, "deny"), (self.cedar, "deny"), (self.acme, None)):
            for reply in (self.read(path, home), self.call("Bash", {"command": "cat '%s'" % path}, home)):
                with self.subTest(home.name):
                    self.assertEqual(want, self.decision(reply)[0] if reply else None)


class Words(unittest.TestCase):
    """No page teaches a command on the installer's allow list with its text inside the command, over several lines."""

    def test_no_here_document_for_a_command_on_the_allow_list(self):
        pages = [p for top in ("template", "extras", "docs") for p in (REPO / top).rglob("*.md")]
        self.assertGreater(len(pages), 100)
        for page in pages:
            found = re.findall(r"python3 [^\n]*System/(?:tools|skills)/[^\n]*<<", page.read_text(encoding="utf-8"))
            self.assertEqual([], found, str(page.relative_to(REPO)))

    def test_no_shipped_file_prints_a_name_that_the_tool_takes(self):
        """An example's name is the one that two sessions would both use."""
        found = 0
        for top in ("template", "extras", "docs"):
            for page in (REPO / top).rglob("*"):
                if page.is_file() and page.suffix in (".md", ".py", ".json", ".swift", ".html", ".sh", ".tsx", ".ts"):
                    for name in re.findall(r"\.wrap-[^\s`'\"/]{1,64}?\.json", page.read_text(encoding="utf-8", errors="replace")):
                        found += 1
                        self.assertTrue(wl.weak_name(name), "%s: %s" % (page.relative_to(REPO), name))
        self.assertGreater(found, 5)

    def test_the_skill_gives_the_form_and_the_place(self):
        texts = [p.read_text(encoding="utf-8") for p in sorted((REPO / "template/System/skills/threads").rglob("*.md"))]
        text = " ".join(" ".join(texts).split())
        for needle in ("python3 System/tools/wrap.py < Zones/Work/Acme/Threads/Pricing/.wrap-<eight random letters and digits>.json",
                       "python3 System/tools/scaffold.py checkpoint < Zones/Work/Acme/Threads/Pricing/.wrap-<eight random letters and digits>.json",
                       "eight, not fewer, made up by you, new for each call", "If a file has that name, make up another",
                       "in the folder of the note it is about", "Put nothing before `python3`: no `cd`, no variable",
                       "a second call needs a new file with a new name", "never read, use, commit or remove it"):
            self.assertIn(needle, text)


if __name__ == "__main__":
    unittest.main()
