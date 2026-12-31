"""The review of next steps that no list shows, once in each zone (#1082, N3), and the check's word about it."""

import json
import os
import subprocess
import sys
import unittest

import test_owners as own
from test_owners import Base, REPO, check, todo, write

import next_step as ns

TODO = REPO / "template" / "System" / "skills" / "todo" / "todo.py"

CONTEXT = """# Context

## Me

Jo Example. Independent advisor.

## Zones

| Zone | Holds | Walled |
|---|---|---|
| Work | Work | no |

## Parties

| Party | What it is | Zone | Tag |
|---|---|---|---|
| **Birch & Co** | A client | Work | `birch` |

## People

| Name | Who |
|---|---|
| Dana Whitlock | Buyer |
| Theo Marsh | Ops |
"""

LISTED = ("Ring the depot", "Send Dana the price sheet", "Read the draft. Then send it to Theo", "Call [[People/Dana|Dana]] about the volumes", "Jo: ring the depot",
          "you: ring the depot", "Jo Example: ring the depot", "To-do: Send the plan", "Budget: agree the ceiling with the board", "Ask Theo when he signs",
          "when the sheet is ready, send it", "when Dana replies, send the sheet", "after Theo signs, book it", "If Dana agrees, send the contract",
          "Once Theo signs, I file the order", "Wait for Dana, then pay the invoice by Friday", "Dana to confirm; then send the order",
          "Garrick: update to the new release", "Agent: ring the broker", "Todo: pay the invoice", "TO-DO: call the bank today", "Claude's draft needs a read", "Book the Birch & Co room")
NOT_LISTED = ("", "none", "None.", "not given", "Nothing", "<the single next thing>", "the assistant: draft the memo", "Assistant: draft the memo", "Claude: draft it",
              "Codex to run the tests", "the assistant drafts the memo", "Dana: send the volumes", "Dana Whitlock: send the volumes", "Birch & Co: sign", "when Dana replies",
              "after Theo signs", "waiting for Dana", "Theo sends the numbers", "[[People/Dana|Dana]]: send the volumes")


class Review(Base):
    def setUp(self):
        super().setUp()
        write(self.root / "System" / "context.md", CONTEXT)
        write(self.root / "System" / "skills" / "todo" / "todo.py", TODO.read_text(encoding="utf-8"))
        for tool in ("garrick_lib.py", "work.py", "view.py", "view_work.py", "next_step.py", "operations.py"):
            write(self.root / "System" / "tools" / tool, (REPO / "template" / "System" / "tools" / tool).read_text(encoding="utf-8"))
        for name in ("Pricing", "Fence"):
            self.thread("Acme", name, step="none")
        self.thread("Birch", "Pricing", step="none")
        self.list()

    def row(self, step):
        self.thread("Acme", "Fence", step=step)
        return [r["step"] for r in todo.review_rows(self.root, self.zone) if not r["whose"]]

    def cli(self, *args, **env):
        e = dict({k: v for k, v in os.environ.items() if k not in ("GARRICK_HEADLESS", "GARRICK_BACKGROUND")}, **env)
        return subprocess.run([sys.executable, str(TODO), *args, "--root", str(self.root), "--zone", "Work"], capture_output=True, text=True, env=e)

    def findings(self):
        ws = check.Workspace(self.root, {}, zones=[self.zone])
        return [f for f in check.next_review_findings(ws, self.zone)]


class TestWhichRows(Review):
    def test_a_step_of_the_users_is_listed(self):
        for step in LISTED:
            self.assertEqual([ns.TODO_ROW.sub("", step)], self.row(step), step)

    def test_no_step_and_another_persons_step_are_not(self):
        for step in NOT_LISTED:
            self.assertEqual([], self.row(step), step)

    def test_a_step_that_a_line_holds_is_not_and_one_in_other_words_is(self):
        self.list("[[Fence]]: Send Dana the [plan](a.md) 📅 2026-12-01")
        self.assertEqual([], self.row("Send Dana the plan"))
        self.assertEqual([], self.row("To-do: Send Dana the plan. Start: open it"))
        self.assertEqual(["Get the plan to Dana"], self.row("Get the plan to Dana"))
        self.assertEqual(["Send Dana the plan"], todo.review_rows(self.root, self.zone)[0]["lines"])

    def test_a_line_of_another_thread_of_the_name_does_not_hold_it(self):
        self.thread("Acme", "Pricing", step="Send the plan")
        self.list("[[Birch/Threads/Pricing/Pricing|Pricing]]: Send the plan")
        self.assertEqual(["Acme/Threads/Pricing/Pricing|Pricing"], [r["link"] for r in todo.review_rows(self.root, self.zone)])

    def test_parked_and_finished_work_is_left_alone(self):
        for status in ("done", "parked"):
            self.thread("Acme", "Fence", step="Ring the depot", status=status)
            self.assertEqual([], todo.review_rows(self.root, self.zone))


class TestTheReview(Review):
    def setUp(self):
        super().setUp()
        self.thread("Acme", "Fence", step="Ring the depot")
        self.settings = write(self.root / "System" / "garrick-settings.json", '{"resume-max-words": 300}\n')

    def files(self):
        return {p.relative_to(self.root).as_posix(): p.read_bytes() for p in self.root.rglob("*") if p.is_file() and "garrick-settings" not in p.name}

    def test_it_changes_nothing_and_the_check_says_it_until_there_is_a_result(self):
        before = self.files()
        self.assertEqual("Acme, Fence: Ring the depot\n", self.cli("review").stdout)
        self.assertEqual(before, self.files())
        for result in ("declined", "done"):
            self.settings.write_text('{"resume-max-words": 300}\n', encoding="utf-8")
            said = self.findings()
            self.assertEqual(1, len(said))
            self.assertIn('1 thread has a next action that no to-do list shows; say "review my next steps in Work"', said[0].message)
            self.assertEqual(0, self.cli("review", "--result", result).returncode)
            self.assertEqual({"resume-max-words": 300, "next-review": {"Work": result}}, json.loads(self.settings.read_text(encoding="utf-8")))
            self.assertEqual([], self.findings())
        self.assertEqual(before, self.files())

    def test_a_zone_with_no_such_row_is_never_asked(self):
        self.thread("Acme", "Fence", step="the assistant: draft the memo")
        self.assertEqual([], self.findings())

    def test_no_job_runs_it(self):
        for env in ({"GARRICK_HEADLESS": "1"}, {"GARRICK_BACKGROUND": "1"}):
            r = self.cli("review", "--result", "done", **env)
            self.assertEqual((1, True), (r.returncode, "never runs with nobody there" in r.stderr))
        self.assertNotIn("next-review", self.settings.read_text(encoding="utf-8"))
        for path in (REPO / "extras" / "jobs").glob("*.py"):
            self.assertNotIn('"review"', path.read_text(encoding="utf-8"), path.name)

    def test_settings_that_do_not_read_are_never_written_over(self):
        self.settings.write_text("{broken", encoding="utf-8")
        self.assertEqual(1, self.cli("review", "--result", "done").returncode)
        self.assertEqual("{broken", self.settings.read_text(encoding="utf-8"))

    def test_each_yes_is_a_line_that_is_marked(self):
        r = self.cli("next", "--thread", "Fence", "--text", "Ring the depot", "--start", "find the number")
        self.assertEqual("Next for Acme, Fence: Ring the depot.\n", r.stdout, r.stderr)
        self.assertIn("- [ ] [[Fence]]: Ring the depot #next\n", (self.zone / "Todo.md").read_text(encoding="utf-8"))
        self.assertEqual("To-do: Ring the depot. Start: find the number", ns.row_of(self.fence.read_text(encoding="utf-8")))
        self.assertEqual([], todo.review_rows(self.root, self.zone))
        self.assertEqual(0, self.cli("next", "--thread", "Fence", "--text", "Ring the depot").returncode)
        self.assertEqual(1, (self.zone / "Todo.md").read_text(encoding="utf-8").count("Ring the depot"))

    def test_next_refuses_what_it_cannot_place_and_writes_nothing(self):
        self.list("[[Fence]]: Dana sends it #waiting", "[[Fence]]: Send a", "[[Fence]]: Send b")
        before = self.files()
        for args in (("--thread", "Pricing", "--text", "x"), ("--thread", "Gone", "--text", "x"), ("--thread", "Fence", "--line", "Dana sends"), ("--thread", "Fence", "--line", "Send"),
                     ("--thread", "Fence", "--line", "nowhere"), ("--thread", "Fence"), ("--thread", "Fence", "--none", "--line", "Send a")):
            self.assertEqual(1, self.cli("next", *args).returncode, args)
        self.assertEqual(before, self.files())

    def test_finish_takes_the_mark_off_a_ticked_line_too(self):
        write(self.zone / "Todo.md", "# Work\n\n## Inbox\n\n- [ ] [[Fence]]: b #next\n\n## Done\n\n- [x] [[Fence]]: a #next ✅ 2026-11-22\n")
        note = self.fence.read_bytes()
        self.assertEqual(0, self.cli("next", "--thread", "Fence", "--none").returncode)
        self.assertNotIn("#next", (self.zone / "Todo.md").read_text(encoding="utf-8"))
        self.assertEqual((note, 2), (self.fence.read_bytes(), len(ns.moved_in(ns.read_ledger(self.zone)))))


class TestTheChecksWarnings(Review):
    def said(self, *lines):
        self.list(*lines)
        ws = check.Workspace(self.root, {}, zones=[self.zone])
        text = (self.zone / "Todo.md").read_text(encoding="utf-8")
        return [f.message for f in check.todo_next_findings(ws, self.zone, text, "Todo.md", check.todo_owners(ws, self.zone))]

    def test_a_mark_that_cannot_count_is_said(self):
        self.assertEqual([], self.said("[[Fence]]: a #next", "[[Acme/Threads/Pricing/Pricing|Pricing]]: b #next", "[[Fence]]: c #nextweek"))
        self.assertIn("[[Fence]] has more than one open action marked #next", self.said("[[Fence]]: a #next", "[[Fence]]: b #next")[0])
        self.assertIn("1 action is waited on and marked #next", self.said("[[Fence]]: a #waiting #next")[0])
        self.assertIn("1 action is marked #next and Garrick cannot tell the thread", self.said("[[Pricing]]: a #next")[0])


if __name__ == "__main__":
    unittest.main()
