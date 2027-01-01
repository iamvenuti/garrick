"""A wrap and a press in the app in one zone take turns (#1089): no press is lost, no file of the app is in a wrap's commit, and no
wrap, whatever becomes of it, blocks the zone.

    cd tests && python3 -m unittest test_wrap_app_lock
    GARRICK_LOCK_ROUNDS=50 python3 -m unittest test_wrap_app_lock.Forced          # the long form of the forced test
    GARRICK_OLD_TREE=<a copy of v0.117.0> python3 -m unittest test_wrap_app_lock.Mixed

A wrap and a press are processes of their own here, as they are on a Mac. `DRIVE` runs either of them with a barrier at one point, so
that the two meet there: whoever reaches it says so in a file and waits for the other, for a moment only.
"""

from __future__ import annotations

import fcntl
import json
import os
import random
import re
import shutil
import signal
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

import test_wrap_tool as base
from test_wrap_tool import HAVE_GIT, commit_all, git, note_text, payload, write

REPO = Path(__file__).resolve().parent.parent
REL = "Zones/Work/Northwind/Threads/Pricing/Pricing.md"
OTHER = "Northwind/Threads/Terms/Terms.md"
LINES = ["- [ ] [[Terms]]: press %d" % i for i in range(1, 7)]
CROSSING = "See [[260311-home-call]]."               # a Meetings page of another walled zone: the hook refuses it

DRIVE = r'''
import importlib.util, json, os, sys, time
what, root, flags = sys.argv[1], sys.argv[2], dict(a.split("=", 1) for a in sys.argv[3:])
box = flags.get("box", "")
def meet(mine, theirs, most):
    open(os.path.join(box, mine), "w").close()
    until = time.time() + most
    while not os.path.exists(os.path.join(box, theirs)) and time.time() < until:
        time.sleep(0.01)
def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec); sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod
most = float(flags.get("most", "1"))
if what == "wrap":
    sys.path.insert(0, os.path.join(root, "System", "tools"))
    import wrap
    for name in ("COMMIT_LIMIT", "ZONE_WAIT", "RUN_LIMIT"):
        if name in flags: setattr(wrap, name, float(flags[name]))
    at = flags.get("at")
    if at == "read":                                 # the list is read, and not written yet
        real, calls = wrap.todo_ticks_after, []
        def ticks(*a):
            calls.append(1)
            if len(calls) == 2: meet("wrap", "press", most)
            return real(*a)
        wrap.todo_ticks_after = ticks
    elif at == "commit":                             # its files are staged, and it has looked that no other file is
        real = wrap.commit_trailers
        def trailers():
            meet("wrap", "press", most)
            return real()
        wrap.commit_trailers = trailers
    elif at == "written":                            # every file is written, nothing is staged
        real = wrap.changed_among
        def changed(*a):
            got = real(*a)
            meet("wrap", "press", most)
            return got
        wrap.changed_among = changed
    elif at == "history":                            # the mover has written the note and the history, and has not looked at them
        real = wrap.hist.verify
        def verify(*a):
            meet("wrap", "press", most)
            return real(*a)
        wrap.hist.verify = verify
    sys.exit(wrap.main(["--root", root, "--json", "--today", "2026-11-22"]))
pa = load("page_action", os.path.join(root, "System", "status", "page_action.py"))
if "LOCK_WAIT" in flags: pa.LOCK_WAIT = float(flags["LOCK_WAIT"])
if flags.get("at") == "staged":                      # the press has staged its file, and not committed it
    real = pa.git_once
    def once(zone, *args, **kw):
        if args[:1] == ("commit",): meet("press", "wrapped", most)
        return real(zone, *args, **kw)
    pa.git_once = once
req = json.loads(sys.stdin.read())
out = pa.with_plain(pa.perform(pa.Path(root).resolve(), req, pa.ops_lib(pa.Path(root)), via="session")[0], req, pa.ops_lib(pa.Path(root)))
print(json.dumps(out))
'''

HOOK = r'''#!/bin/sh
# Garrick wall check (test: one commit is held, as long as the file `hold` says, or refused)
if mv "%(box)s/hold" "%(box)s/holding" 2>/dev/null; then
  touch "%(box)s/in-hook"; for i in $(seq 1 "$(cat "%(box)s/holding")"); do [ -e "%(box)s/go" ] && break; sleep 0.1; done
  if [ -e "%(box)s/refuse" ]; then rm "%(box)s/refuse"; echo "the test refuses this commit" >&2; exit 1; fi
fi
exec sh "%(real)s" "$@"
'''


@unittest.skipUnless(HAVE_GIT, "git is not installed")
class Case(base.Base):
    tree = REPO                    # where the workspace's tools come from
    page_tree = REPO               # and its page_action.py

    def setUp(self):
        super().setUp()
        self.jobs = self.base / "jobs"
        env = mock.patch.dict(os.environ, {"GARRICK_JOBS_DIR": str(self.jobs)})
        env.start()
        self.addCleanup(env.stop)
        tools = self.root / "System" / "tools"
        for src in (self.tree / "template" / "System" / "tools").glob("*.py"):
            shutil.copy2(src, tools / src.name)
        status = self.root / "System" / "status"
        status.mkdir()
        for src in (self.page_tree / "extras" / "status").glob("*.py"):
            shutil.copy2(src, status / src.name)
        write(self.root / "System" / "rules.md", "# Rules\n")
        write(self.work / OTHER, note_text("Northwind", "Terms", "acme"))
        self.todo = self.work / "Todo.md"
        write(self.todo, "# Work: open actions\n\n## Inbox\n\n- [ ] [[Pricing]]: wrap's own\n%s\n\n## Waiting on\n\n## Done\n" % "\n".join(LINES))
        write(self.work / ".git" / "info" / "exclude", ".todo-seen.json\n")          # as every zone's .gitignore leaves it out
        commit_all(self.work, "two threads and a list")
        self.start = self.head()
        self.box = self.base / "box"
        self.box.mkdir()
        self.running = []
        self.addCleanup(self.stop_all)

    @staticmethod
    def there(pid):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        return True

    def stop_all(self):
        for p in self.running:
            if p.poll() is None:
                p.kill()
            p.communicate()

    def slow_hook(self, seconds=3.0, refuse=False):
        """The next commit's hook is held until `go()`, `seconds` at most; `in-hook` says it is there."""
        hook = self.work / ".git" / "hooks" / "pre-commit"
        real = self.base / "real-hook"
        if not real.exists():
            shutil.copy2(hook, real)
            hook.write_text(HOOK % {"box": self.box, "real": real})
            hook.chmod(0o755)
        for name in ("in-hook", "go", "holding", "refuse"):
            (self.box / name).unlink(missing_ok=True)
        if refuse:
            (self.box / "refuse").touch()
        (self.box / "hold").write_text(str(int(seconds * 10)))

    def go(self):
        (self.box / "go").touch()

    def drive(self, what, data, **flags):
        p = subprocess.Popen([sys.executable, "-B", "-c", DRIVE, what, str(self.root), "box=%s" % self.box] + ["%s=%s" % f for f in flags.items()],
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=dict(os.environ),
                             preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL))        # a shell's background job has it ignored
        p.stdin.write(json.dumps(data))
        p.stdin.close()
        p.stdin = None
        self.running.append(p)
        return p

    def answer(self, p, most=60):
        out, err = p.communicate(timeout=most)
        try:
            return json.loads(out)
        except ValueError:
            self.fail("no answer: %r %r" % (out, err))

    def wrap(self, data=None, **flags):
        return self.drive("wrap", data or payload(todo={"tick": ["wrap's own"]}), **flags)

    def key(self, line):
        import next_step
        return next_step.key(line)

    def tick(self, n, **flags):
        return self.drive("press", {"verb": "todo-done", "zone": "Work", "file": "Todo.md", "key": self.key(LINES[n - 1])}, **flags)

    def until(self, name, most=30):
        end = time.time() + most
        while not (self.box / name).exists():
            self.assertLess(time.time(), end, "%s did not come" % name)
            time.sleep(0.01)

    def show(self, rel, ref="HEAD"):
        return git(self.work, "show", "%s:%s" % (ref, rel))

    def ticked(self, n):
        return ["- [x] [[Terms]]: press %d " % n in t for t in (self.show("Todo.md"), self.show("Todo.md", ""), self.todo.read_text(encoding="utf-8"))]

    def wrapped(self):
        """Whether the wrap's words are in HEAD, in the index and on disk."""
        rel = self.thread.relative_to(self.work).as_posix()
        return ["Sent the draft." in t for t in (self.show(rel), self.show(rel, ""), self.thread.read_text(encoding="utf-8"))]

    def commits(self):
        """{message: files} of each commit since the start."""
        out = {}
        for sha in git(self.work, "rev-list", "%s..HEAD" % self.start).split():
            out[git(self.work, "log", "-1", "--format=%s", sha).strip()] = set(git(self.work, "show", "--name-only", "--format=", sha).split("\n")) - {""}
        return out

    def free(self):
        """The zone is nobody's: its lock can be had, no wrap's lock is there, and git's own is gone."""
        with open(self.jobs / "page-action-Work.lock", "a") as f:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        self.assertEqual([], self.generated(".lock"))
        self.assertFalse((self.work / ".git" / "index.lock").exists())


class Forced(Case):
    """The two faults of #1089, each at the point where it happened, then both by chance."""

    def test_a_press_while_a_wrap_has_read_the_list_is_not_lost(self):
        w = self.wrap(payload(entry=CROSSING, todo={"tick": ["wrap's own"]}), at="read")     # one that fails, and puts the list back
        self.until("wrap")
        p = self.tick(1)
        said = self.answer(p)
        (self.box / "press").touch()
        got = self.answer(w)
        self.assertNotEqual("saved", got["outcome"])
        self.assertTrue(said["ok"], said)
        self.assertEqual([True] * 3, self.ticked(1), "the app said it was saved: %s" % said["say"])
        self.assertTrue(self.clean())

    def test_a_note_the_app_has_staged_is_not_in_the_wraps_commit(self):
        w = self.wrap(at="commit")
        self.until("wrap")
        p = self.drive("press", {"verb": "park", "zone": "Work", "project": "Northwind", "thread": "Terms"}, at="staged")
        got = self.answer(w)
        (self.box / "wrapped").touch()
        said = self.answer(p)
        self.assertEqual("saved", got["outcome"], got)
        self.assertNotIn(OTHER, self.commits()[payload()["message"]])
        parked = "status: parked" in (self.work / OTHER).read_text(encoding="utf-8")
        self.assertEqual(said["ok"], parked, said)
        self.assertEqual(said["ok"], "status: parked" in self.show(OTHER), said)
        self.assertTrue(self.clean())

    def test_rounds_of_presses_during_wraps(self):
        """Each round: a wrap, sometimes one the hook refuses, and a press, met at a point drawn by lot. What was said is what the repository holds."""
        rounds = int(os.environ.get("GARRICK_LOCK_ROUNDS", "4"))
        seed = int(os.environ.get("GARRICK_LOCK_SEED", "1089"))
        lot = random.Random(seed)
        import next_step as ns
        counts = {}
        for n in range(rounds):
            for f in self.box.iterdir():
                f.unlink()
            refused = lot.random() < 0.4
            entry = "Round %d.%s" % (n, " " + CROSSING if refused else "")
            line = "- [ ] [[Terms]]: round %d" % n
            write(self.todo, self.todo.read_text(encoding="utf-8").replace("## Inbox\n\n", "## Inbox\n\n- [ ] [[Pricing]]: wrap %d\n%s\n" % (n, line), 1))
            commit_all(self.work, "a new line")
            before = self.head()
            kind = lot.choice(("todo-done", "todo-next", "todo-date", "turn", "pricing"))
            turned = "status: parked" in (self.work / OTHER).read_text(encoding="utf-8")
            if kind == "todo-next" and turned:
                kind = "turn"                                   # a parked thread takes the mark too, but this keeps the two apart
            key = ns.key(line)
            req = {"todo-done": {"verb": "todo-done", "file": "Todo.md", "key": key},
                   "todo-next": {"verb": "todo-next", "file": "Todo.md", "key": key},
                   "todo-date": {"verb": "todo-date", "file": "Todo.md", "key": key, "date": "2026-12-09"},
                   "pricing": {"verb": "todo-next", "file": "Todo.md", "key": ns.key("- [ ] [[Pricing]]: wrap %d" % n)},
                   "turn": {"verb": "wake" if turned else "park", "project": "Northwind", "thread": "Terms"}}[kind]
            at = lot.choice(("read", "commit", "written", "none"))
            w = self.wrap(payload(entry=entry, message="wrap %d" % n, todo={"add": ["[[Pricing]]: after %d" % n]}), at=at, most=0.5)
            if at == "none":
                time.sleep(lot.random() * 0.7)
            else:
                self.until("wrap")
            p = self.drive("press", dict(req, zone="Work"), **({"at": "staged", "most": 0.3} if lot.random() < 0.5 else {}))
            time.sleep(lot.random() * 0.4)
            (self.box / "press").touch()
            got, said = self.answer(w), self.answer(p)
            (self.box / "wrapped").touch()
            where = "round %d of seed %d, %s at %s: the wrap said %r, the app %r" % (n, seed, kind, at, got["say"], said["say"])
            note = self.thread.relative_to(self.work).as_posix()
            wants = [("- [x] [[Terms]]: round %d " % n, "Todo.md"), ("- [ ] [[Terms]]: round %d #next" % n, "Todo.md"),
                     ("round %d 📅 2026-12-09" % n, "Todo.md"), ("status: " + ("active" if turned else "parked"), OTHER), ("wrap %d #next" % n, "Todo.md")]
            mine, rel = wants[("todo-done", "todo-next", "todo-date", "turn", "pricing").index(kind)]
            for ref in ("HEAD", ""):
                self.assertEqual(got["outcome"] == "saved", "Round %d." % n in self.show(note, ref), where)
                if not (kind == "pricing" and got["outcome"] == "saved"):          # a wrap after the press takes that mark off, as its own words say
                    self.assertEqual(said["ok"], mine in self.show(rel, ref), where)
            made = git(self.work, "log", "--format=%H %s", "%s..HEAD" % before).strip().split("\n") if self.head() != before else []
            self.assertEqual((got["outcome"] == "saved") + bool(said["ok"]), len(made), where)
            for row in made:
                sha, _, subject = row.partition(" ")
                files = set(git(self.work, "show", "--name-only", "--format=", sha).split("\n")) - {""}
                if subject == "wrap %d" % n:
                    self.assertEqual(set(got["files"]), files, where)
                    self.assertNotIn(OTHER, files, where)
                    self.assertFalse(said["ok"] and kind != "pricing" and mine in self.show(rel, sha) and mine not in self.show(rel, sha + "^"), where)
            self.assertTrue(self.clean(), where + git(self.work, "status", "--porcelain"))
            self.free()
            counts[(got["outcome"], bool(said["ok"]))] = counts.get((got["outcome"], bool(said["ok"])), 0) + 1
        if rounds > 10:
            print("\n%d rounds, seed %d: %s" % (rounds, seed, counts))


class Turns(Case):
    """A wrap from the command line and from the page's verb, with a press during it: both end, one after the other."""

    def page_wrap(self):
        data = payload(todo={"tick": ["wrap's own"]})
        words = {k: data[k] for k in ("resume", "entry", "message", "todo")}
        return self.drive("press", {"verb": "wrap", "zone": "Work", "project": "Northwind", "thread": "Pricing", "input": words})

    def both(self, w):
        self.until("in-hook")
        p = self.tick(1)
        time.sleep(0.8)
        self.assertIsNone(p.poll(), "the press waits for the wrap")
        self.go()
        got, said = self.answer(w), self.answer(p)
        self.assertTrue(said["ok"], said)
        self.assertEqual([True] * 3, self.ticked(1))
        self.assertEqual([True] * 3, self.wrapped())
        files = self.commits()
        self.assertEqual({"Northwind/Threads/Pricing/Pricing.md", "Todo.md"}, files[payload()["message"]])
        self.assertEqual(2, len(files))
        self.assertTrue(self.clean())
        self.free()
        return got

    def test_a_wrap_of_a_session_or_a_job(self):
        self.slow_hook(10)
        self.assertEqual("saved", self.both(self.wrap())["outcome"])

    def test_a_wrap_from_the_page(self):
        self.slow_hook(10)
        began = time.time()
        self.assertTrue(self.both(self.page_wrap())["ok"])
        self.assertLess(time.time() - began, 30)

    def test_a_press_that_gives_up_says_that_a_wrap_runs_and_changes_nothing(self):
        self.slow_hook(20)
        w = self.wrap()
        self.until("in-hook")
        said = self.answer(self.tick(1, LOCK_WAIT=0.3))
        self.assertFalse(said["ok"])
        self.assertEqual("Not done. A wrap is running in Work, and nothing was changed; try again in a moment.", said["say"])
        self.assertEqual({"code": "busy", "say": "A wrap is running in Work, and nothing was changed.", "next": "Try again",
                          "band": "A wrap is running in Work, and nothing was changed. Try again in a moment."}, said["plain"])
        self.go()
        self.assertEqual("saved", self.answer(w)["outcome"])
        self.assertEqual([False] * 3, self.ticked(1))
        self.assertTrue(self.answer(self.tick(1))["ok"], "the same press, once the wrap has ended")
        self.assertEqual([True] * 3, self.ticked(1))

    def test_a_note_that_another_program_empties_is_not_committed_empty(self):
        """With nothing to move to history, no empty text is the wrap's own."""
        real = base.wrap.hist.apply

        def emptied(*a):
            self.thread.write_bytes(b"")
            return real(*a)
        with mock.patch.object(base.wrap.hist, "apply", emptied):
            self.assertEqual("conflict", self.run_wrap()["outcome"])
        self.assertEqual(b"", self.thread.read_bytes())
        self.assertEqual([], list(self.commits()))

    def test_a_hook_that_refuses_gives_the_zone_back(self):
        self.slow_hook(10, refuse=True)
        w = self.wrap()
        self.until("in-hook")
        p = self.tick(1)
        time.sleep(0.5)
        self.go()
        self.assertEqual("refused", self.answer(w)["outcome"])
        self.assertTrue(self.answer(p)["ok"])
        self.assertEqual([True] * 3, self.ticked(1))
        self.assertEqual([False] * 3, self.wrapped())
        self.assertTrue(self.clean())
        self.free()

    def test_a_hook_that_hangs_is_stopped_and_the_files_are_back(self):
        self.slow_hook(600)
        w = self.wrap(COMMIT_LIMIT=1)
        self.until("in-hook")
        p = self.tick(1)
        got = self.answer(w, 20)
        self.assertEqual("failed", got["outcome"])
        self.assertIn("still running", got["say"])
        self.assertTrue(self.answer(p)["ok"])
        self.assertEqual([False] * 3, self.wrapped())
        self.assertTrue(self.clean())
        self.free()

    def test_a_child_of_the_hook_that_does_not_hear_term_is_ended_too(self):
        hook = self.work / ".git" / "hooks" / "pre-commit"
        write(hook, "#!/bin/sh\n# Garrick wall check (test)\ntrap '' TERM\necho $$ > '%s/in-hook'\nfor i in $(seq 1 300); do sleep 0.1; done\n" % self.box)
        hook.chmod(0o755)
        self.assertEqual("failed", self.answer(self.wrap(COMMIT_LIMIT=1), 20)["outcome"])
        pid, end = int((self.box / "in-hook").read_text()), time.time() + 5
        while self.there(pid) and time.time() < end:
            time.sleep(0.05)
        self.assertFalse(self.there(pid), "the hook runs on")
        self.assertTrue(self.clean())
        self.free()

    def test_a_group_whose_number_another_process_has_by_now_is_left_alone(self):
        p = subprocess.Popen(["true"], start_new_session=True)
        p.wait()
        with mock.patch.object(base.wrap.os, "getpgid", return_value=p.pid), mock.patch.object(base.wrap.os, "killpg") as kill:
            base.wrap.end_group(p)
        kill.assert_not_called()

    def test_the_whole_run_has_a_limit(self):
        w = self.wrap(at="read", most=60, RUN_LIMIT=1.5)
        got = self.answer(w, 20)
        self.assertEqual("failed", got["outcome"])
        self.assertIn("took longer", got["say"])
        self.assertTrue(self.clean())
        self.free()

    def test_two_wraps_of_two_threads_are_both_saved(self):
        self.slow_hook(10)
        one = self.wrap()
        self.until("in-hook")
        two = self.wrap(payload(thread="Terms", message="Terms wrapped"))
        time.sleep(0.5)
        self.assertIsNone(two.poll())
        self.go()
        self.assertEqual(["saved", "saved"], [self.answer(one)["outcome"], self.answer(two)["outcome"]])
        self.assertEqual({payload()["message"], "Terms wrapped"}, set(self.commits()))
        self.assertTrue(self.clean())

    def test_two_wraps_of_one_thread_save_one(self):
        self.slow_hook(10)
        one = self.wrap()
        self.until("in-hook")
        got = self.answer(self.wrap(payload(message="again")))
        self.assertIn("already running", got["say"])
        self.go()
        self.assertEqual("saved", self.answer(one)["outcome"])
        self.assertEqual(1, len(self.commits()))

    def test_another_zone_does_not_wait(self):
        self.slow_hook(20)
        w = self.wrap()
        self.until("in-hook")
        got = self.answer(self.wrap(payload("Ventures", entry="Planted two rows.", message="Drafts wrapped", resume=dict(
            payload()["resume"], stands="The trees are in the ground.", rows=dict.fromkeys(base.wrap.ROWS, "none")))), 20)
        self.assertEqual("saved", got["outcome"], got)
        self.assertIsNone(w.poll())
        self.go()
        self.assertEqual("saved", self.answer(w)["outcome"])

    def test_an_edit_of_the_note_during_the_wall_check_is_kept_when_the_wrap_fails(self):
        """An editor takes no lock. What it saved stays, and so do the older entries this wrap moved out of the note."""
        old = "".join("**%d March 2025.** An old entry %d.\n\n" % (d, d) for d in range(2, 9))
        write(self.thread, self.thread.read_text(encoding="utf-8") + "\n" + old)
        commit_all(self.work, "old entries")
        self.slow_hook(20, refuse=True)
        w = self.wrap()
        self.until("in-hook")
        write(self.thread, self.thread.read_text(encoding="utf-8") + "\nBy hand.\n")
        self.go()
        got = self.answer(w)
        self.assertEqual("refused", got["outcome"])
        self.assertIn("The note was edited meanwhile, so it was left as it is, with this wrap's entry in it", got["say"])
        text = self.thread.read_text(encoding="utf-8")
        self.assertIn("By hand.", text)
        kept = text + "".join(p.read_text(encoding="utf-8") for p in (self.thread.parent / "history").glob("*.md"))
        for d in range(2, 9):
            self.assertIn("An old entry %d." % d, kept)
        self.assertIn("- [ ] [[Pricing]]: wrap's own", self.todo.read_text(encoding="utf-8"), "the list goes back")
        self.free()


class Mover(Case):
    """A wrap that ends while the history mover runs. Its files go back, byte for byte; an edit of the note saved meanwhile stays."""

    def setUp(self):
        super().setUp()
        old = "".join("**%d March 2025.** An old entry %d.\n\n" % (d, d) for d in range(2, 9))
        write(self.thread, self.thread.read_text(encoding="utf-8") + "\n" + old)
        commit_all(self.work, "old entries")
        self.before = self.thread.read_bytes()

    def back(self):
        self.assertEqual(self.before, self.thread.read_bytes())
        self.assertFalse((self.thread.parent / "history").exists())
        self.assertTrue(self.clean(), git(self.work, "status", "--porcelain", "-uall"))
        self.assertEqual([], self.generated(".lock"))

    def kept(self, entry):
        text = self.thread.read_text(encoding="utf-8")
        self.assertIn("By hand.", text)
        self.assertEqual(entry, "Sent the draft." in text)
        everything = text + "".join(p.read_text(encoding="utf-8") for p in (self.thread.parent / "history").glob("*.md"))
        for d in range(2, 9):
            self.assertIn("An old entry %d." % d, everything)
        self.assertEqual([], self.generated(".lock"))

    def by_hand(self):
        write(self.thread, self.thread.read_text(encoding="utf-8") + "\nBy hand.\n")

    def test_a_signal_in_the_mover_puts_the_note_and_the_history_back(self):
        for sig in (signal.SIGTERM, signal.SIGINT):
            with self.subTest(sig):
                (self.box / "wrap").unlink(missing_ok=True)
                w = self.wrap(at="history", most=30)
                self.until("wrap")
                self.assertTrue(list((self.thread.parent / "history").glob("*.md")), "it is in the middle of the move")
                w.send_signal(sig)
                w.communicate(timeout=20)
                self.back()
                self.free()

    def test_the_limit_in_the_mover_says_nothing_of_an_edit(self):
        got = self.answer(self.wrap(at="history", most=60, RUN_LIMIT=2), 20)
        self.assertEqual("failed", got["outcome"])
        self.assertNotIn("edited", got["say"])
        self.back()

    def test_a_stop_at_each_write_of_the_mover(self):
        real = base.wrap.hist.os.replace
        for after in (False, True):
            for stop_at in (1, 2):                           # the history file, then the note
                calls = []

                def replace(src, dst):
                    if str(src).endswith(".tmp-history"):
                        calls.append(dst)
                        if len(calls) == stop_at:
                            if after:
                                real(src, dst)
                            raise SystemExit(143)
                    return real(src, dst)
                with self.subTest(after=after, stop_at=stop_at):
                    with mock.patch.object(base.wrap.hist.os, "replace", replace), self.assertRaises(SystemExit):
                        self.run_wrap()
                    self.assertEqual(stop_at, len(calls))
                    self.back()

    def test_an_edit_while_the_mover_looks_at_its_work_stays(self):
        real = base.wrap.hist.verify
        for stop in (True, False):
            with self.subTest(stop=stop):
                git(self.work, "checkout", "-q", "--", ".")
                shutil.rmtree(self.thread.parent / "history", ignore_errors=True)

                def verify(*a):
                    said = real(*a)
                    self.by_hand()
                    if stop:
                        raise SystemExit(143)
                    return said
                with mock.patch.object(base.wrap.hist, "verify", verify):
                    if stop:
                        self.assertRaises(SystemExit, self.run_wrap)
                    else:
                        got = self.run_wrap()
                        self.assertEqual("conflict", got["outcome"])
                        self.assertIn("The note was edited meanwhile, so it was left as it is", got["say"])
                self.kept(True)

    def test_an_edit_just_before_the_mover_reads_the_note_stays(self):
        real = base.wrap.hist.plan
        calls = []

        def plan(*a):
            calls.append(a)
            if len(calls) == 2:                              # the wrap's own look at what will move is the first
                self.by_hand()
            return real(*a)
        with mock.patch.object(base.wrap.hist, "plan", plan):
            self.assertEqual("conflict", self.run_wrap()["outcome"])
        self.kept(True)

    def test_an_edit_just_before_the_wrap_writes_the_note_stays(self):
        real = base.wrap.gl.write_if_unchanged

        def late(*a):
            self.by_hand()
            return real(*a)
        with mock.patch.object(base.wrap.gl, "write_if_unchanged", late):
            self.assertEqual("conflict", self.run_wrap()["outcome"])
        self.kept(False)


class Stopped(Case):
    """A wrap that is stopped leaves the zone to the next: with TERM and INT the files are back, with KILL they stand and git status shows them."""

    def stop(self, sig, **flags):
        w = self.wrap(**flags)
        self.until("in-hook" if (self.box / "hold").exists() or "at" not in flags else "wrap")
        w.send_signal(sig)
        w.communicate(timeout=20)
        return w

    def after(self, back, n=1):
        """Press `n`, a new one each time: the same one twice within two minutes is answered with the first one's save."""
        said = self.answer(self.tick(n), 20)
        self.assertTrue(said["ok"], said)
        self.assertEqual([True] * 3, self.ticked(n))
        if back:
            self.assertEqual([False] * 3, self.wrapped())
            self.assertTrue(self.clean(), git(self.work, "status", "--porcelain"))
            self.free()

    def test_after_its_first_write(self):
        for n, sig in enumerate((signal.SIGTERM, signal.SIGINT, signal.SIGHUP)):
            with self.subTest(sig):
                git(self.work, "reset", "-q", "--hard", self.start)
                (self.box / "wrap").unlink(missing_ok=True)
                self.stop(sig, at="written", most=30)
                self.after(True, n + 1)

    def test_in_its_commit(self):
        for n, sig in enumerate((signal.SIGTERM, signal.SIGINT)):
            with self.subTest(sig):
                git(self.work, "reset", "-q", "--hard", self.start)
                self.slow_hook(600)
                self.stop(sig)
                self.after(True, n + 1)

    def test_killed_after_its_first_write(self):
        self.stop(signal.SIGKILL, at="written", most=30)
        self.after(False)
        self.assertIn("Sent the draft.", self.thread.read_text(encoding="utf-8"), "its words stand, for git status to show")
        self.assertEqual(" M Northwind/Threads/Pricing/Pricing.md", git(self.work, "status", "--porcelain").rstrip())

    def test_killed_in_its_commit(self):
        """git outlives the wrap and ends its commit: the press waits for git's own lock, or is refused and changes nothing."""
        self.slow_hook(1)
        self.stop(signal.SIGKILL)
        end = time.time() + 20
        while (self.work / ".git" / "index.lock").exists() and time.time() < end:
            time.sleep(0.05)
        self.after(False)

    def test_after_its_commit_it_stays_saved(self):
        """git has made the commit, and a hook that comes after it hangs: what is stopped there is saved, and nothing is put back."""
        hook = self.work / ".git" / "hooks" / "post-commit"
        write(hook, '#!/bin/sh\n[ -e "%s/in-hook" ] && exit 0\ntouch "%s/in-hook"\nexec sleep 60\n' % (self.box, self.box))
        hook.chmod(0o755)
        for n, flags in enumerate(({}, {"COMMIT_LIMIT": 2})):
            with self.subTest(flags):
                (self.box / "in-hook").unlink(missing_ok=True)
                git(self.work, "reset", "-q", "--hard", self.start)
                w = self.wrap(**flags)
                self.until("in-hook")
                if flags:
                    self.assertEqual("saved", self.answer(w, 30)["outcome"])
                else:
                    w.send_signal(signal.SIGTERM)
                    w.communicate(timeout=20)
                self.assertEqual([True] * 3, self.wrapped())
                self.assertTrue(self.clean(), git(self.work, "status", "--porcelain"))
                self.free()
                self.assertTrue(self.answer(self.tick(n + 1), 20)["ok"])

    def test_while_it_waits(self):
        with open(self.lock_file(), "a") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            base.wl.start(self.root, REL)                       # the band's, which the wrap is to give back
            for sig in (signal.SIGTERM, signal.SIGINT):
                base.wl.start(self.root, REL)
                w = self.wrap(payload(lock="held"))
                time.sleep(1)
                self.assertIsNone(w.poll())
                w.send_signal(sig)
                w.communicate(timeout=10)
                self.assertEqual([], self.generated(".lock"))
            self.assertTrue(self.clean())
        self.after(True)

    def lock_file(self):
        self.jobs.mkdir(exist_ok=True)
        return self.jobs / "page-action-Work.lock"


class Waits(Stopped):
    """Another holder of the zone: an action, or a job such as tidy.py or engine.py, which take page_action.py's lock by its name."""
    test_after_its_first_write = test_in_its_commit = test_killed_after_its_first_write = test_killed_in_its_commit = test_while_it_waits = None
    test_after_its_commit_it_stays_saved = None

    def holding(self):
        f = open(self.lock_file(), "a")
        self.addCleanup(f.close)
        fcntl.flock(f, fcntl.LOCK_EX)
        return f

    def test_it_gives_up_with_nothing_written_and_gives_back_the_bands_lock(self):
        f = self.holding()
        base.wl.start(self.root, REL)
        got = self.run_wrap(payload(lock="held"), wait=0.2)
        self.assertEqual("failed", got["outcome"])
        self.assertEqual("Failed: another action in Work is still running, and nothing was written. Wait until it has ended, then run the wrap again.", got["say"])
        self.assertEqual([], self.generated(".lock"))
        self.assertTrue(self.clean())
        base.wl.start(self.root, "Zones/Work/" + OTHER)
        self.assertIn("another action in Work is still", self.run_wrap(wait=0.1)["say"], "a session that writes its words has not the zone")
        base.wl.has_turn(self.root, "Zones/Work/" + OTHER)
        self.assertIn("a wrap is running in Work, and", self.run_wrap(wait=0.1)["say"])
        f.close()
        self.assertEqual("saved", self.run_wrap()["outcome"])

    def test_a_wrap_that_was_killed_is_not_said_to_run(self):
        w = self.wrap(at="written", most=30)
        self.until("wrap")
        w.kill()
        w.communicate()
        self.assertEqual(1, len(self.generated(".lock")), "its lock is there still")
        f = self.holding()
        said = self.answer(self.tick(1, LOCK_WAIT=0.2))
        self.assertEqual("Another action in Work is still running, so nothing was changed.", said["plain"]["say"])
        self.assertIn("another action in Work", self.run_wrap(payload(thread="Terms"), wait=0.1)["say"])
        f.close()

    def test_a_lock_the_band_took_says_that_a_wrap_runs_once_it_does(self):
        base.wl.start(self.root, REL)
        path = self.root / "System" / "generated" / self.generated(".lock")[0]
        before = json.loads(path.read_text(encoding="utf-8"))
        w = self.wrap(payload(lock="held"), at="written", most=30)
        self.until("wrap")
        self.assertEqual(dict(before, pid=w.pid), json.loads(path.read_text(encoding="utf-8")))
        self.assertTrue(base.wl.running(path))
        self.assertFalse(base.wl.start(self.root, REL))
        self.assertIn("A wrap is running in Work", self.answer(self.tick(1, LOCK_WAIT=0.2))["say"])
        (self.box / "press").touch()
        self.assertEqual("saved", self.answer(w)["outcome"])
        self.free()

    def test_a_process_id_that_is_none(self):
        for pid in (None, 0, -1, True, "7", 10 ** 30):
            self.assertFalse(base.wl.alive(pid), pid)
        base.wl.has_turn(self.root, REL)
        self.assertEqual([], self.generated(".lock"), "no lock, and none is made")

    def test_a_name_that_leads_to_no_note_is_refused_before_the_wait(self):
        write(self.work / OTHER, "---\ntype: thread\n---\n\n# Terms\n\nNo block.\n")
        commit_all(self.work, "a note with no block")
        self.holding()
        base.wl.start(self.root, "Zones/Work/" + OTHER)
        began = time.time()
        got = self.run_wrap(payload(thread="Terms", lock="held"), wait=20)
        self.assertIn("no Resume here block was found", got["say"])
        self.assertLess(time.time() - began, 10)
        self.assertEqual([], self.generated(".lock"))

    def test_a_note_that_changed_during_the_wait_is_a_conflict(self):
        f = self.holding()
        w = self.wrap()
        time.sleep(1)
        write(self.thread, self.thread.read_text(encoding="utf-8") + "\nA later line.\n")
        commit_all(self.work, "theirs")
        f.close()
        got = self.answer(w)
        self.assertEqual("conflict", got["outcome"], got)
        self.assertIn("waited for its turn", got["say"])
        self.assertTrue(self.clean())
        self.free()

    def test_a_line_added_during_the_wait_is_kept(self):
        f = self.holding()
        w = self.wrap()
        time.sleep(1)
        write(self.todo, self.todo.read_text(encoding="utf-8").replace("## Inbox\n\n", "## Inbox\n\n- [ ] [[Terms]]: a late one\n"))
        commit_all(self.work, "theirs")
        f.close()
        self.assertEqual("saved", self.answer(w)["outcome"])
        self.assertIn("a late one", self.show("Todo.md"))

    def test_a_lock_that_can_only_be_read_is_the_same_lock(self):
        f = self.holding()
        os.chmod(self.lock_file(), 0o400)
        os.chmod(self.jobs, 0o500)
        self.addCleanup(os.chmod, self.jobs, 0o700)
        self.assertIn("another action", self.run_wrap(wait=0.2)["say"])
        f.close()
        got = self.run_wrap()
        self.assertEqual(("saved", []), (got["outcome"], got["notes"]))

    def test_with_no_folder_for_the_lock_the_wrap_is_saved_as_before_and_says_so(self):
        write(self.base / "a-file", "")
        with mock.patch.dict(os.environ, {"GARRICK_JOBS_DIR": str(self.base / "a-file" / "jobs")}):
            got = self.run_wrap()
        self.assertEqual("saved", got["outcome"], got)
        self.assertIn("folder for locks", " ".join(got["notes"]))

    def test_with_no_lock_at_all_the_apps_staged_note_stays_out_of_the_commit(self):
        """The second wall behind the lock: the commit names its files."""
        write(self.base / "a-file", "")
        real = base.wrap.commit_trailers

        def staged():
            write(self.work / OTHER, note_text("Northwind", "Terms", "acme", "parked"))
            git(self.work, "add", "--", OTHER)
            return real()
        with mock.patch.dict(os.environ, {"GARRICK_JOBS_DIR": str(self.base / "a-file" / "jobs")}), mock.patch.object(base.wrap, "commit_trailers", staged):
            got = self.run_wrap()
        self.assertEqual("saved", got["outcome"], got)
        self.assertEqual({"Northwind/Threads/Pricing/Pricing.md"}, self.commits()[payload()["message"]])
        self.assertEqual(OTHER, git(self.work, "diff", "--cached", "--name-only").strip())

    def test_a_wrap_in_the_middle_of_a_merge_is_committed_as_before(self):
        git(self.work, "checkout", "-q", "-b", "side")
        write(self.work / "Side.md", "# side\n")
        commit_all(self.work, "side")
        git(self.work, "checkout", "-q", "-")
        write(self.work / "Main.md", "# main\n")
        commit_all(self.work, "main")
        git(self.work, "merge", "-q", "-s", "ours", "--no-commit", "side")
        self.assertEqual("saved", self.run_wrap()["outcome"])

    def test_a_request_of_a_laptop_waits_for_the_next_run_and_is_done_once(self):
        """A busy zone holds no request of the outbox back for good: it stays where it is, and is applied once."""
        import importlib.util
        spec = importlib.util.spec_from_file_location("page_action", self.root / "System" / "status" / "page_action.py")
        pa = importlib.util.module_from_spec(spec)
        with mock.patch.dict(sys.modules, {"page_action": pa}):
            spec.loader.exec_module(pa)
            box = pa.outbox_lib()
            rid = box.make(self.work, {"verb": "todo-done", "zone": "Work", "file": "Todo.md", "key": self.key(LINES[0])}, "press 1", "laptop")
            there = self.work / "Inbox" / ".outbox" / (rid + ".json")
            f = self.holding()
            base.wl.start(self.root, REL)
            pa.LOCK_WAIT = 0.2
            for _ in range(2):
                self.assertEqual({"applied": 0, "held": 0, "skipped": 0, "retry": 1}, box.replay(self.root))
                self.assertTrue(there.exists())
            base.wl.end(self.root, REL, abandon=True)
            f.close()
            self.assertEqual(1, box.replay(self.root)["applied"])
            self.assertEqual({"applied": 0, "held": 0, "skipped": 0}, box.replay(self.root))
        self.assertFalse(there.exists())
        self.assertEqual(1, len(self.commits()))
        self.assertEqual([True] * 3, self.ticked(1))


OLD = os.environ.get("GARRICK_OLD_TREE", "")


class HalfUpdated(Waits):
    """An update that stopped between two files: one tool here is the older one. The older ones are made from these by taking out what this
    version added; GARRICK_OLD_TREE, where it is set, gives the real ones too."""
    for _name in [n for n in dir(Waits) if n.startswith("test_")]:
        locals()[_name] = None
    del _name

    def older(self, name):
        path = self.root / "System" / "tools" / name
        new = path.read_text(encoding="utf-8")
        olds = [re.sub(r"(?m)^def (open_lock|zone_lock|has_turn|busy_words)\(", r"def not_yet_\1(", new)]
        if OLD:
            olds.append((Path(OLD) / "template" / "System" / "tools" / name).read_text(encoding="utf-8"))
        for text in olds:
            write(path, text)
            yield
        write(path, new)

    def test_the_wrap_says_which_tool_is_older_and_writes_nothing(self):
        for name in ("next_step.py", "wrap_lock.py"):
            for n, _ in enumerate(self.older(name)):
                for lock in ("take", "held"):
                    with self.subTest(name, n=n, lock=lock):
                        if lock == "held":
                            base.wl.start(self.root, REL)
                        got = self.answer(self.wrap(payload(lock=lock)))
                        self.assertEqual("failed", got["outcome"])
                        self.assertIn("System/tools/%s is the older one" % name, got["say"])
                        self.assertEqual([], self.generated(".lock"))
                        self.assertTrue(self.clean())

    def test_the_app_beside_each_older_tool(self):
        f = None
        for i, name in enumerate(("next_step.py", "wrap_lock.py")):
            for n, _ in enumerate(self.older(name)):
                with self.subTest(name, n=n):
                    f = self.holding()
                    self.assertIn("nother action in Work is still running", self.answer(self.tick(2 * i + n + 1, LOCK_WAIT=0.2))["say"])
                    f.close()
                    self.assertTrue(self.answer(self.tick(2 * i + n + 1))["ok"])
        self.free()


@unittest.skipUnless(OLD, "GARRICK_OLD_TREE names no older Garrick")
class Mixed(Turns):
    """The new wrap with an older app. The older app says "another action", and waits for the same lock."""
    page_tree = Path(OLD or ".")
    test_a_press_that_gives_up_says_that_a_wrap_runs_and_changes_nothing = None


@unittest.skipUnless(OLD, "GARRICK_OLD_TREE names no older Garrick")
class MixedOldWrap(Case):
    """An older wrap with the new app: as it was before, and the zone is not blocked."""
    tree = Path(OLD or ".")

    def test_neither_blocks_the_zone(self):
        w = self.wrap(at="written", most=3)
        self.until("wrap")
        said = self.answer(self.tick(1), 20)
        (self.box / "press").touch()
        got = self.answer(w, 20)
        self.assertTrue(said["ok"], said)
        self.assertEqual("conflict", got["outcome"])
        self.assertTrue(self.answer(self.tick(2), 20)["ok"])
        again = self.answer(self.wrap(payload()), 20)           # without its tick, which the older wrap's list still has
        self.assertEqual("saved", again["outcome"], again)
        with open(self.jobs / "page-action-Work.lock", "a") as f:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            busy = self.answer(self.tick(3, LOCK_WAIT=0.2), 20)
        self.assertIn("nother action in Work is still running", busy["say"])


if __name__ == "__main__":
    unittest.main()
