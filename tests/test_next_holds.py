"""Where a commitment could be lost, or the wrong next step shown (#1082): the cases a review of the first build found, each through the
tool that did it."""

import datetime as dt
import errno
import os
import subprocess
import sys
import threading
import unittest
from unittest import mock

import test_next_notes as notes
import test_next_rename as names
import test_next_review as review
import test_next_verbs as verbs
import test_next_wrap as wraps
import test_owners as own
import test_wrap_tool as base
from test_notes_process import answer
from test_owners import REPO, todo, write
from test_wrap_tool import commit_all
from test_page_action import git, pa, question, tl

import next_step as ns

PLAN = "[[Fence]]: Send the plan"


def failing_on(name):
    """os.replace that fails for the file called `name`, as a full disk does, and works for every other."""
    real = os.replace

    def replace(src, dst, *a, **k):
        if os.path.basename(str(dst)) == name and not failing_on.done:
            failing_on.done = True
            raise OSError(errno.ENOSPC, "No space left on device")
        return real(src, dst, *a, **k)
    failing_on.done = False
    return mock.patch("os.replace", replace)


class TestWrittenTogether(verbs.Marks):
    def ask(self, label="400 pallets"):
        q = self.thread.parent / "Needs you" / "261003 - floor.md"
        write(q, question())
        git(self.work, "add", "-A")
        git(self.work, "commit", "-qm", "q")
        self.files = [self.work / "Todo.md", self.thread, q]
        self.held = [p.read_bytes() for p in self.files], ns.read_ledger(self.work)
        return lambda: self.act(verb="answer", zone="Work", file=q.relative_to(self.work).as_posix(), label=label)

    def same(self):
        self.assertEqual(self.held, ([p.read_bytes() for p in self.files], ns.read_ledger(self.work)))
        self.assertEqual("", git(self.work, "status", "--porcelain").strip())

    def test_an_answer_that_cannot_write_a_file_changes_none(self):
        self.go("todo-next", "Send the revised")
        go = self.ask()
        for name in ("Todo.md", ns.LEDGER, "261003 - floor.md", "Pricing.md"):
            with failing_on(name), self.assertRaises(pa.Refused, msg=name):
                go()
            self.assertTrue(failing_on.done, name)
            self.same()

    def test_a_press_that_cannot_write_a_file_changes_none(self):
        self.ask()
        for name in ("Todo.md", ns.LEDGER, "Pricing.md"):
            with failing_on(name), self.assertRaises(pa.Refused, msg=name):
                self.go("todo-next", "Send the revised")
            self.assertTrue(failing_on.done, name)
            self.same()

    def test_an_answer_that_is_an_open_line_marks_it_and_a_tick_ends_the_step(self):
        self.list("- [ ] [[Pricing]]: Send Dana the price sheet at a 400-pallet floor 📅 2026-10-09", "- [ ] [[Pricing]]: Book the room #next")
        self.ask()()
        self.assertEqual([True, False], ["#next" in l for l in self.lines()])
        self.assertEqual("To-do: Send Dana the price sheet at a 400-pallet floor", self.row())
        self.go("todo-done", "Send Dana the price sheet")
        self.assertEqual("none", self.step()["kind"])

    def test_a_line_that_waits_or_stands_twice_is_not_marked_by_an_answer(self):
        said = "- [ ] [[Pricing]]: Send Dana the price sheet at a 400-pallet floor"
        for lines in ([said + " #waiting"], [said, said + " 📅 2026-10-09"]):
            self.list(*lines)
            self.ask()()
            self.assertEqual((lines, "plain"), (self.lines(), self.step()["kind"]))

    def test_a_key_dies_with_the_words(self):
        first = self.key("Book the room")
        self.go("todo-next", "Book the room")
        marked = self.key("Book the room")
        self.act(verb="todo-edit", zone="Work", file="Todo.md", key=first, text="Get legal approval before sending")
        for key in (first, marked):
            for verb in ("todo-done", "todo-next", "todo-not-next", "todo-date"):
                with self.assertRaises(pa.Refused, msg=verb) as got:
                    self.go(verb, "", key, **({"date": "2026-10-20"} if verb == "todo-date" else {}))
                self.assertIn("changed", str(got.exception))
        self.assertIn("- [ ] [[Pricing]]: Get legal approval before sending #next", self.lines())


class TestTheDay(own.Base):
    def test_a_line_opened_again_has_a_whole_period(self):
        """Seen 13 days ago, marked by hand, ticked, its mark taken off, then opened again."""
        day = own.TODAY
        self.list(PLAN)
        ns.write_ledger(self.zone, {ns.key("- [ ] " + PLAN): (day - dt.timedelta(days=13)).isoformat()})
        path = write(self.zone / "Todo.md", (self.zone / "Todo.md").read_text(encoding="utf-8").replace("- [ ] " + PLAN, "- [x] %s #next ✅ %s" % (PLAN, day)))
        lines = path.read_text(encoding="utf-8").split("\n")
        ns.record(self.zone, ns.take_off(lines, self.owners(), self.fence), day)
        write(path, "\n".join(lines))
        tl.undo(str(self.zone), "Todo.md", ns.key("- [ ] " + PLAN))
        for more, gone in ((1, 0), (13, 0), (15, 1)):
            self.assertEqual(gone, todo.expire(self.root, self.zone, day + dt.timedelta(days=more)), more)


class TestTheLock(review.Review):
    def test_next_waits_for_the_pages_lock_and_never_writes_over_a_save(self):
        self.list(PLAN)
        held = (self.zone / "Todo.md").read_bytes()
        with pa.zone_lock(self.zone), mock.patch.object(todo.steps_tool().zone_lock.__wrapped__, "__defaults__", (0.2, True)):
            with self.assertRaises(SystemExit) as got:
                todo.next_for(self.root, self.zone, "Fence", "Send the plan", own.TODAY)
        self.assertIn("still running", str(got.exception))
        real = todo.steps_tool().choose

        def meanwhile(*a):
            write(self.zone / "Todo.md", held.decode("utf-8").replace(PLAN, PLAN + "\n- [ ] [[Fence]]: Book the room"))
            return real(*a)
        with mock.patch.object(todo.steps_tool(), "choose", meanwhile), self.assertRaises(SystemExit) as got:
            todo.next_for(self.root, self.zone, "Fence", "Send the plan", own.TODAY)
        self.assertIn("nothing changed", str(got.exception))
        text = (self.zone / "Todo.md").read_text(encoding="utf-8")
        self.assertIn("Book the room", text)
        self.assertNotIn("#next", text)
        self.assertFalse((self.zone / ns.LEDGER).exists())

    def test_an_accepted_step_is_a_line_of_its_own_beside_one_that_holds_its_words(self):
        self.list("[[Fence]]: Do not send the plan until Friday")
        self.thread("Acme", "Fence", step="Send the plan")
        out = todo.next_for(self.root, self.zone, "Fence", "Send the plan", own.TODAY, add=True)
        self.assertTrue(out["added"])
        lines = [l for l in todo.read(self.zone) if l.startswith("- [ ]")]
        self.assertEqual(["- [ ] [[Fence]]: Do not send the plan until Friday", "- [ ] [[Fence]]: Send the plan #next"], lines)
        self.assertFalse(todo.next_for(self.root, self.zone, "Fence", "send the plan.", own.TODAY, add=True)["added"])

    def test_what_was_done_lately_is_named_with_its_day_and_never_added_again(self):
        day = dt.date.today()
        write(self.zone / "Todo.md", "# Work\n\n## Inbox\n\n## Done\n\n- [x] [[Fence]]: Ring the depot ✅ %s\n" % day)
        self.thread("Acme", "Fence", step="Ring the depot. Start: find the number")
        left = []
        self.assertEqual([], todo.review_rows(self.root, self.zone, left))
        self.assertEqual([("Ring the depot. Start: find the number", day.isoformat())], [(r["step"], r["why"]) for r in left])
        with self.assertRaises(SystemExit) as got:
            todo.next_for(self.root, self.zone, "Fence", "Ring the depot", day, add=True)
        self.assertIn("was not added again", str(got.exception))
        self.assertNotIn("- [ ]", (self.zone / "Todo.md").read_text(encoding="utf-8"))

    def test_the_review_shows_what_it_took_for_somebody_elses(self):
        self.thread("Acme", "Fence", step="Birch & Co: send them the offer")
        self.thread("Acme", "Gate", step="the assistant: draft the memo")
        r = self.cli("review")
        self.assertIn("Acme, Fence: Birch & Co: send them the offer [perhaps somebody else's]", r.stdout, r.stderr)
        self.assertNotIn("every next step is on the list", r.stdout)
        self.assertIn("Left out, as the assistant's: Acme, Gate: the assistant: draft the memo", r.stdout)

    def test_the_check_asks_once_for_a_zone_whose_only_row_was_taken_for_somebody_elses(self):
        ws = own.check.Workspace(self.root, {}, zones=[self.zone])
        self.thread("Acme", "Fence", step="the assistant: draft the memo")
        self.assertEqual([], own.check.next_review_findings(ws, self.zone))
        self.thread("Acme", "Fence", step="Birch & Co: send them the offer")
        self.assertIn("1 thread has a next action", own.check.next_review_findings(ws, self.zone)[0].message)
        self.assertEqual([("Birch & Co: send them the offer", "other")], [(r["step"], r["whose"]) for r in todo.review_rows(self.root, self.zone)])
        self.assertEqual(0, self.cli("review", "--result", "declined").returncode)
        self.assertEqual([], own.check.next_review_findings(ws, self.zone))

    def test_a_row_is_the_tools_only_in_the_spelling_that_they_write(self):
        for row, kind in (("Todo: pay the invoice", "plain"), ("TO-DO: call the bank", "plain"), ("to-do: ring", "plain"), ("To-do:ring", "plain"), ("To-do: ring", "none")):
            self.assertEqual(kind, ns.step(row, [])["kind"], row)
        self.assertEqual(["Ring the bank"], self.row("To-do: Ring the bank"), "an old workspace's own row of that form is reviewed")

    def test_the_mark_keeps_a_line_only_where_it_counts(self):
        day = own.TODAY
        self.project("Notes", zone=None)
        self.list("[[Fence]]: a #next", "[[Pricing]]: two threads #next", "[[Gone]]: no thread #next", "bare #next")
        text = (self.zone / "Todo.md").read_text(encoding="utf-8")
        ns.write_ledger(self.zone, {ns.key(l): (day - dt.timedelta(days=30)).isoformat() for l in text.split("\n") if l.startswith("- [ ]")})
        self.assertEqual(3, todo.expire(self.root, self.zone, day))
        self.assertIn("a #next", (self.zone / "Todo.md").read_text(encoding="utf-8"))
        self.assertNotIn("#next", "".join(p.read_text(encoding="utf-8") for p in (self.zone / "archive").glob("*.md")))
        self.list("[[Notes]]: x #next")
        ws = own.check.Workspace(self.root, {}, zones=[self.zone])
        said = own.check.todo_next_findings(ws, self.zone, (self.zone / "Todo.md").read_text(encoding="utf-8"), "Todo.md", own.check.todo_owners(ws, self.zone))
        self.assertIn("for work kept in System/", said[0].message)

    def test_the_row_of_a_line_that_was_ticked_is_not_reviewed(self):
        self.list(PLAN)
        path = self.zone / "Todo.md"
        write(path, path.read_text(encoding="utf-8").replace("- [ ] " + PLAN, "- [x] %s ✅ %s" % (PLAN, dt.date.today())))
        self.assertEqual([], self.row("To-do: Send the plan"))
        self.assertEqual(["Ring the depot"], self.row("To-do: Ring the depot"))


class TestAnOlderChatsWrap(wraps.NextCase):
    ROW = "To-do: Book the room"

    def after(self, *lines):
        self.list(*lines)
        got = self.go(self.ROW)
        self.assertEqual("saved", got["outcome"], got)
        self.assertEqual(self.ROW, self.row())
        shown = ns.step(self.row(), [l for l in self.lines() if ns.is_open(l) and ns.tagged(l) and "[[Pricing]]" in l])
        self.assertEqual(("none", ns.NOT_CHOSEN), (shown["kind"], shown["said"]))

    def test_it_never_brings_back_what_was_ticked_unmarked_or_moved(self):
        self.after("- [x] [[Pricing]]: Book the room #next ✅ 2026-11-20", "- [ ] [[Pricing]]: Send Dana the price sheet")
        self.after("- [ ] [[Pricing]]: Book the room")

    def test_a_mark_that_was_moved_since_stays_where_it_is(self):
        self.list("- [ ] [[Pricing]]: Book the room", "- [ ] [[Pricing]]: Send Dana the price sheet #next")
        got = self.go(self.ROW)
        self.assertEqual(("saved", [False, True]), (got["outcome"], ["#next" in l for l in self.lines()]), got)
        self.assertEqual(self.ROW, self.row())
        self.assertIn("Send Dana the price sheet is still the next step", " ".join(got["notes"]))

    def test_next_never_takes_a_line_that_says_the_opposite(self):
        self.list("- [ ] [[Pricing]]: Do not send the plan until Friday")
        self.untouched(self.go(None, "Send the plan"), "Do not send the plan until Friday")
        self.untouched(self.go(None, "Do not send the pl"), "Do not send the plan until Friday")

    def test_two_lines_that_say_the_same_are_never_guessed_between(self):
        self.list("- [ ] [[Pricing]]: Call Dana #a", "- [ ] [[Pricing]]: Call Dana #b")
        self.untouched(self.go(None, "Call Dana"), "2 open lines")


class TestAnotherSessionsSave(wraps.NextCase):
    """A save of the list between the wrap's reading and its writing: `times` of them, each a line more."""
    def saves(self, times):
        real, todo, left = ns.put_all, self.work / "Todo.md", [times]

        def put_all(files):
            if left[0]:
                left[0] -= 1
                todo.write_text(todo.read_text(encoding="utf-8").replace("## Inbox\n", "## Inbox\n\n- [ ] Dana: line %d of another session" % left[0], 1), encoding="utf-8")
            return real(files)
        return mock.patch.object(ns, "put_all", put_all)

    def test_the_wrap_reads_again_and_marks_once_more(self):
        with self.saves(1):
            got = self.go(None, "Book the room")
        self.assertEqual("saved", got["outcome"], got)
        self.assertIn("- [ ] [[Pricing]]: Book the room #next", self.lines())
        self.assertIn("- [ ] Dana: line 0 of another session", self.lines())

    def test_a_wrap_that_gives_up_leaves_the_other_sessions_lines(self):
        note = self.thread.read_bytes()
        with self.saves(9):
            got = self.go(None, "Book the room")
        self.assertEqual("conflict", got["outcome"], got)
        self.assertNotIn("Edited", got["say"])
        self.assertEqual(2, sum("of another session" in l for l in self.lines()))
        self.assertEqual(note, self.thread.read_bytes())

    def test_a_save_after_the_mark_stays_when_the_commit_fails(self):
        todo = self.work / "Todo.md"

        def other():
            todo.write_text(todo.read_text(encoding="utf-8") + "- [ ] Dana: added meanwhile\n", encoding="utf-8")
            raise OSError(errno.ENOSPC, "No space left on device")
        data = wraps.payload(next="Book the room")
        data["resume"]["rows"]["Next action"] = ""
        got = wraps.wrap.run(self.root, data, today=base.TODAY, before_commit=other)
        self.assertEqual(("failed", "Failed: a file could not be read or written: No space left on device. Still on the list, because it was saved meanwhile: "
                          "Book the room (marked as next)."), (got["outcome"], got["say"]))
        self.assertIn("- [ ] Dana: added meanwhile", self.lines())


class TestACommitThatIsLost(wraps.NextCase):
    """The app commits in the zone while the wrap does: git gives one of them the branch, and holds the index until that one is done."""
    ADDED = "[[Pricing]]: Ring the printer"

    def lost(self, other=lambda: None, **over):
        lock = self.work / ".git" / "index.lock"

        def run(repo, limit, *args):
            self.assertEqual("commit", args[0])
            other()
            lock.write_bytes(b"")
            timer = threading.Timer(0.6, lock.unlink)
            timer.start()
            self.addCleanup(timer.join)
            return 128, "fatal: cannot lock ref 'HEAD': is at 1 but expected 2"
        with mock.patch.object(wraps.wrap, "git_within", side_effect=run) as commit:
            got = self.go(None, "Book the room", todo={"add": [self.ADDED]}, **over)
        commit.assert_called_once()
        return got

    def staged(self):
        return git(self.work, "diff", "--cached", "--name-only").split()

    def press(self):
        """The app's tick, on the list as the wrap has just written it, in a commit of its own."""
        todo = self.work / "Todo.md"
        todo.write_text(todo.read_text(encoding="utf-8").replace("- [ ] Dana: ring her", "- [x] Dana: ring her ✅ 2026-11-22"), encoding="utf-8")
        git(self.work, "commit", "-q", "-m", "a press", "--", "Todo.md")

    def test_nothing_of_the_wrap_stays_staged_and_every_file_is_back(self):
        got = self.lost()
        self.assertEqual("failed", got["outcome"], got)
        self.assertEqual([], self.staged())
        self.assertEqual(self.held, {p: p.read_bytes() for p in self.held})
        self.assertNotIn("on the list", got["say"])

    def test_the_lines_that_the_app_committed_are_named(self):
        got = self.lost(self.press)
        self.assertEqual("failed", got["outcome"], got)
        self.assertEqual("", git(self.work, "status", "--porcelain").strip())
        self.assertIn("- [x] Dana: ring her ✅ 2026-11-22", self.lines())
        self.assertIn("Still on the list, because it was saved meanwhile: Book the room (marked as next); Ring the printer.", got["say"])

    def test_what_was_staged_before_the_wrap_stays_staged_as_it_was(self):
        write(self.thread, self.thread.read_text(encoding="utf-8") + "\nA line of the user's own.\n")
        git(self.work, "add", "-A")
        before = git(self.work, "ls-files", "-s")
        got = self.lost()
        self.assertEqual("failed", got["outcome"], got)
        self.assertEqual(before, git(self.work, "ls-files", "-s"))

    def test_a_done_line_is_on_the_list_or_in_the_archive_whatever_happens(self):
        self.list("- [ ] [[Pricing]]: Book the room", "- [ ] Dana: ring her")
        todo = self.work / "Todo.md"
        write(todo, todo.read_text(encoding="utf-8") + "\n- [x] [[Pricing]]: Paid the invoice ✅ 2026-11-20\n")
        commit_all(self.work, "a done line")
        self.lost(self.press)
        text = todo.read_text(encoding="utf-8") + "".join(p.read_text(encoding="utf-8") for p in (self.work / "archive").glob("*.md"))
        self.assertEqual(1, text.count("Paid the invoice"))


class TestASecondThreadOfTheName(names.TestTheListFollows):
    OLD = "[[Fence]]: Send the plan #next"
    FULL = "[[Acme/Threads/Fence/Fence|Fence]]: Send the plan #next"

    test_a_rename_to_a_name_that_another_thread_has_writes_the_link_in_full = None
    test_a_rename_finds_its_lines_though_a_paper_has_the_threads_name = None
    test_a_deletion_leaves_the_line_of_another_thread_that_names_it = None

    def test_a_new_thread_or_project_leaves_the_line_with_the_first(self):
        self.list(self.OLD, "[[Pricing]]: nobody can tell", "[[Acme]]: x")
        self.assertEqual([self.FULL, "[[Pricing]]: nobody can tell", "[[Acme]]: x"], self.run_tool("thread", "--project", "Birch", "--name", "Fence"))
        self.assertEqual(self.fence, self.owners().of_line("- [ ] " + self.FULL))
        self.list("[[Acme]]: x", self.OLD)
        self.assertEqual("[[Acme/Acme|Acme]]: x", self.run_tool("project", "--name", "Cedar", "--thread", "Acme")[0])

    def test_a_rename_to_the_name_does_too(self):
        self.thread("Birch", "Border")
        self.list(self.OLD, "[[Border]]: b")
        self.assertEqual([self.FULL, "[[Birch/Threads/Fence/Fence|Fence]]: b"], self.run_tool("rename", "--project", "Birch", "--thread", "Border", "--to", "Fence"))

    def test_a_rename_away_from_a_shared_name_gives_the_other_no_next_step(self):
        self.list("[[Pricing]]: Send the plan #next")
        self.assertEqual(["[[Pricing]]: Send the plan"], self.run_tool("rename", "--project", "Acme", "--thread", "Pricing", "--to", "Rates"))

    def test_a_rename_speaks_of_links_left_alone_only_where_there_are_some(self):
        for line, there in (("[[Birch/Threads/Pricing/Pricing|Pricing]]: b", False), ("[[Birch]]: see [[Pricing]]", True)):
            self.list(line)
            self.git("add", "-A")
            self.git("commit", "-q", "-m", "before")
            to, now = ("Rates", "Pricing") if not there else ("Tariff", "Pricing")
            r = subprocess.run([sys.executable, str(own.REPO / "template" / "System" / "tools" / "scaffold.py"), "--root", str(self.root), "rename", "--zone", "Work",
                                "--project", "Acme", "--thread", now, "--to", to], capture_output=True, text=True)
            self.assertEqual(0, r.returncode, r.stderr)
            self.assertEqual(there, "were left alone" in r.stdout, r.stdout)
            self.git("reset", "-q", "--hard", "HEAD~1")

    def test_a_deletion_names_the_lines_that_may_be_its_own_and_marks_none_for_the_other(self):
        self.list("[[Pricing]]: Send the plan #next")
        tool = [sys.executable, str(names.TOOLS / "scaffold.py"), "--root", str(self.root), "delete", "--zone", "Work", "--project", "Acme", "--thread", "Pricing"]
        said = subprocess.run(tool, capture_output=True, text=True).stdout
        self.assertIn("Send the plan", said)
        self.assertIn("Birch, Pricing", said)
        self.assertEqual(["[[Pricing]]: Send the plan"], self.run_tool("delete", "--project", "Acme", "--thread", "Pricing", "--confirm", "Pricing"))


class TestTheExecutorCommitsTheList(verbs.Marks):
    def test_the_full_links_go_in_the_commit_that_makes_the_thread(self):
        def made(ws, *args):
            if "--check" in args:
                return "Pricing will do as a thread in Other."
            if "--touched" in args:
                write(self.work / "Other" / "Threads" / "Pricing" / "Pricing.md", "x\n")
                todo_md = self.work / "Todo.md"
                write(todo_md, todo_md.read_text(encoding="utf-8").replace("[[Pricing]]", "[[Acme Review/Threads/Pricing/Pricing|Pricing]]"))
            return 'Created thread Pricing in Other.\nTouched: ["Other/Threads/Pricing", "Todo.md"]'
        write(self.work / "Other" / "Other.md", "x\n")
        git(self.work, "add", "-A")
        git(self.work, "commit", "-qm", "other")
        with mock.patch.object(pa, "scaffold", made):
            self.act(verb="new-thread", zone="Work", project="Other", name="Pricing")
        self.assertIn("Todo.md", git(self.work, "show", "--name-only", "--format="))
        self.assertEqual("", git(self.work, "status", "--porcelain").strip())


class TestANote(notes.TestANoteAndTheMark):
    test_the_step_is_plain_the_mark_goes_and_the_line_stays_in_one_commit = None
    test_a_note_that_ticks_the_marked_line_and_names_the_next_does_both = None
    test_a_note_that_leaves_the_step_leaves_the_mark = None

    def test_a_step_that_is_an_open_line_marks_it(self):
        write(self.work / "Todo.md", self.todo().replace(self.LINE, self.LINE + "\n" + self.LINE.replace("Send Dana the sheet #next", "Book the hall")))
        git(self.work, "commit", "-qam", "another line")
        self.run_pass(answer(**{"class": "decision", "changes": [{"kind": "next_action", "text": "Book the hall"}]}))
        self.assertIn("Book the hall #next", self.todo())
        self.assertNotIn("Send Dana the sheet #next", self.todo())
        self.assertIn("| Next action | To-do: Book the hall |", self.thread())

    def test_an_action_that_is_the_marked_line_is_not_added_again(self):
        self.run_pass(answer(**{"class": "decision", "changes": [{"kind": "waiting_on", "text": "nobody"}], "todo": ["Send Dana the sheet"]}))
        self.assertEqual(1, self.todo().count("Send Dana the sheet"))

    def test_a_list_that_cannot_be_written_leaves_everything_as_it_was(self):
        held = {p: p.read_bytes() for p in (self.work / "Todo.md", self.pricing / "Pricing.md")}
        with mock.patch.object(ns, "put_all", side_effect=OSError("full")), \
                mock.patch("intake._todo_module", side_effect=self.with_failing_put):
            self.run_pass(answer(**{"class": "decision", "changes": [{"kind": "next_action", "text": "Ring the depot"}], "todo": ["Book the hall"]}))
        self.assertEqual(held, {p: p.read_bytes() for p in held})

    def test_another_sessions_line_stays_when_the_note_cannot_be_filed(self):
        todo = self.work / "Todo.md"

        def saved_meanwhile(files):
            todo.write_text(self.todo() + "- [ ] Dana: added meanwhile\n", encoding="utf-8")
            raise ns.Edited("a file was saved meanwhile")
        thread = self.thread()
        with mock.patch("intake._todo_module", side_effect=lambda: self.with_failing_put(saved_meanwhile)):
            self.run_pass(answer(**{"class": "decision", "changes": [{"kind": "next_action", "text": "Ring the depot"}]}))
        self.assertIn("- [ ] Dana: added meanwhile", self.todo())
        self.assertEqual(thread, self.thread())

    def with_failing_put(self, effect=OSError("full")):
        mod = own.load(REPO / "template" / "System" / "skills" / "todo" / "todo.py", "garrick_todo_failing")
        mod.steps_tool().put_all = mock.Mock(side_effect=effect)
        return mod


if __name__ == "__main__":
    unittest.main()
