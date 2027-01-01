"""The todo skill's script: expire, archive and tidy a zone's Todo.md.

    python3 -m unittest discover -s tests
"""

from __future__ import annotations

import datetime as dt
import importlib.util
import json
import os
import re
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

sys.dont_write_bytecode = True

import fixtures  # noqa: E402
from fixtures import build_workspace, checkpoint, write  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("garrick_todo", str(REPO / "template" / "System" / "skills" / "todo" / "todo.py"))
todo = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(todo)

_tl = importlib.util.spec_from_file_location("garrick_todo_lines_t", str(REPO / "extras" / "status" / "todo_lines.py"))
todo_lines = importlib.util.module_from_spec(_tl)
_tl.loader.exec_module(todo_lines)

LIST = """# Work: open actions

The header the list keeps.

## Inbox

- [ ] [[Pricing]]: send the sheet
- [ ] Dana: confirm volumes
- [ ] [[Freight]]: book the call 📅 2026-10-20
- [ ] [[Pricing]]: 🔺 check the tier 📅 2026-10-21 against Birch's

## This week

- [ ] [[Pricing]]: draft the memo 📅 2026-10-14

## Waiting on

- [ ] [[Pricing]]: Dana's volumes #waiting ⏳ 2026-10-16
- [ ] Theo: the signed letter #waiting

## Done

- [x] [[Pricing]]: old one ✅ 2026-10-01
    - [ ] a step left open under it
- [x] [[Freight]]: today's ✅ 2026-10-12
"""


class TodoTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name).resolve() / "Workspace"
        build_workspace(self.root)
        self.zone = self.root / "Zones" / "Work"
        write(self.zone / "Todo.md", LIST)

    def text(self):
        return (self.zone / "Todo.md").read_text()

    def test_classify_holds_every_open_line_for_a_list_of_them(self):
        """#316: the Ask box lists what is owed from this one reading, so the
        lines a digest only counts are here too, each once."""
        lines = ["## Inbox", "- [ ] late 📅 2026-10-01", "- [ ] today 📅 2026-10-12", "- [ ] soon 📅 2026-10-20",
                 "- [ ] undated", "- [ ] <action>", "## Waiting on", "- [ ] chased ⏳ 2026-10-11",
                 "- [ ] later chase ⏳ 2026-10-15", "- [ ] no chase", "- [x] done ✅ 2026-10-11"]
        got = todo.classify(lines, dt.date(2026, 10, 12))
        self.assertEqual([(11, "- [ ] late 📅 2026-10-01")], got["overdue"])
        self.assertEqual(["- [ ] today 📅 2026-10-12"], got["due"])
        self.assertEqual([("2026-10-20", "- [ ] soon 📅 2026-10-20")], got["later"])
        self.assertEqual(["- [ ] undated"], got["open"])
        self.assertEqual(["- [ ] chased ⏳ 2026-10-11"], got["chase"])
        self.assertEqual([("2026-10-15", "- [ ] later chase ⏳ 2026-10-15"), ("", "- [ ] no chase")], got["waiting"])
        self.assertEqual((1, 1), (got["undated"], got["no_chase"]))

    def test_a_date_no_calendar_has_is_no_date(self):
        """A typo such as 31 April fails no reader of the list: the line is
        read as undated, or as waiting with no chase date, and the rest as
        before."""
        lines = ["## Inbox", "- [ ] past typo 📅 2026-02-30", "- [ ] future typo 📅 2026-04-31",
                 "- [ ] late 📅 2026-10-01", "## Waiting on", "- [ ] chase typo ⏳ 2026-02-30",
                 "- [ ] later chase typo ⏳ 2026-11-31", "- [ ] chased ⏳ 2026-10-11"]
        got = todo.classify(lines, dt.date(2026, 10, 12))
        self.assertEqual([(11, "- [ ] late 📅 2026-10-01")], got["overdue"])
        self.assertEqual([], got["later"])
        self.assertEqual(["- [ ] past typo 📅 2026-02-30", "- [ ] future typo 📅 2026-04-31"], got["open"])
        self.assertEqual(["- [ ] chased ⏳ 2026-10-11"], got["chase"])
        self.assertEqual([("", "- [ ] chase typo ⏳ 2026-02-30"), ("", "- [ ] later chase typo ⏳ 2026-11-31")],
                         got["waiting"])
        self.assertEqual((2, 2), (got["undated"], got["no_chase"]))
        write(self.zone / "Todo.md", LIST.replace("📅 2026-10-14", "📅 2026-02-30").replace("✅ 2026-10-01", "✅ 2026-02-30"))
        text = todo.digest(self.zone, dt.date(2026, 10, 21))
        self.assertIn("Overdue · 1\n- Freight: book the call (1d late)", text)
        self.assertIn("3 undated", text)
        self.assertEqual(2, todo.archive(self.zone, dt.date(2026, 10, 21)))

    def test_expire_waits_its_days_then_moves_the_untriaged_lines_out_unchanged(self):
        day = dt.date(2026, 10, 1)
        self.assertEqual(0, todo.expire(self.root, self.zone, day))
        seen = json.loads((self.zone / todo.LEDGER).read_text())
        self.assertEqual(day.isoformat(), seen[todo_lines.key("- [ ] Dana: confirm volumes")])   # the page's key
        self.assertEqual(0, todo.expire(self.root, self.zone, day + dt.timedelta(days=13)))
        self.assertEqual(3, todo.expire(self.root, self.zone, day + dt.timedelta(days=14)))   # two undated Inbox lines, one Waiting on
        text = self.text()
        self.assertNotIn("Theo: the signed letter", text)
        self.assertIn("Dana's volumes #waiting ⏳ 2026-10-16", text)          # a day to chase: triaged
        self.assertNotIn("send the sheet", text)
        self.assertNotIn("confirm volumes", text)
        self.assertIn("book the call 📅 2026-10-20", text)                   # dated: triaged
        self.assertIn("draft the memo", text)                               # moved to This week: triaged
        expired = (self.zone / "archive" / "Todo-expired-2026.md").read_text()
        self.assertIn("- [ ] [[Pricing]]: send the sheet\n", expired)       # open, as it was
        self.assertIn("- [ ] Theo: the signed letter #waiting\n", expired)

    def test_a_waiting_on_line_with_no_chase_day_survives_its_first_night(self):
        day = dt.date(2026, 10, 1)
        text = self.text().replace("- [ ] Theo: the signed letter #waiting\n", "")
        write(self.zone / "Todo.md", text.replace("## Waiting on\n\n", "## Waiting on\n\n- [ ] Send the contract → Dana #waiting\n"))
        line = "- [ ] Send the contract → Dana #waiting"
        for n in range(14):                                                 # the first night, and every night to the fourteenth
            todo.expire(self.root, self.zone, day + dt.timedelta(days=n))
            self.assertIn(line, self.text())
        self.assertEqual(day.isoformat(), json.loads((self.zone / todo.LEDGER).read_text())[todo_lines.key(line)])
        todo.expire(self.root, self.zone, day + dt.timedelta(days=14))     # the fifteenth night
        self.assertNotIn(line, self.text())
        self.assertIn(line + "\n", (self.zone / "archive" / "Todo-expired-2026.md").read_text())

    def test_the_days_can_be_set_per_zone(self):
        write(self.root / "System" / "garrick-checks.json", json.dumps({"todo-expire-days": {"Work": 3}}))
        self.assertEqual(3, todo.expire_days(self.root, "Work", None))
        self.assertEqual(14, todo.expire_days(self.root, "Personal", None))
        write(self.root / "System" / "garrick-checks.json", json.dumps({"todo-expire-days": 30}))
        self.assertEqual(30, todo.expire_days(self.root, "Personal", None))

    def test_a_lines_thread_and_the_day_it_was_done(self):
        """What briefing.py reads a thread's lines with (#27): the link an open
        or a ticked line opens with, and a ticked line's ✅ day."""
        self.assertEqual("Pricing", todo.link_of("- [x] [[Pricing]]: old one ✅ 2026-10-01"))
        self.assertEqual("Acme/Threads/Pricing/Pricing", todo.link_of("- [ ] [[Acme/Threads/Pricing/Pricing|Pricing]]: send it"))
        self.assertIsNone(todo.link_of("- [ ] Dana: confirm volumes"))
        self.assertEqual(dt.date(2026, 10, 1), todo.done_on("- [x] [[Pricing]]: old one ✅ 2026-10-01"))
        self.assertIsNone(todo.done_on("- [ ] [[Pricing]]: send it ✅ 2026-10-01"))
        self.assertIsNone(todo.done_on("- [x] [[Pricing]]: no day"))

    def test_archive_keeps_today_and_moves_the_rest_by_year(self):
        self.assertEqual(1, todo.archive(self.zone, dt.date(2026, 10, 12)))
        self.assertIn("today's ✅ 2026-10-12", self.text())
        self.assertNotIn("old one", self.text())
        archived = (self.zone / "archive" / "Todo-2026.md").read_text()
        self.assertIn("- [x] [[Pricing]]: old one ✅ 2026-10-01\n    - [ ] a step left open under it", archived)
        self.assertNotIn("a step left open", self.text())                  # it went with its task

    def test_a_moved_lines_relative_source_still_leads_to_its_page(self):
        """#318: a line's meeting source is a link relative to Todo.md. Moved
        into archive/, archived or expired, it is written again from there;
        a wikilink, an obsidian: link and a web link stay as they were."""
        page = self.root / "Wikis" / "Meetings" / "wiki" / "sources" / "260310-acme-kickoff.md"
        src = "[Acme kick-off](../../Wikis/Meetings/wiki/sources/260310-acme-kickoff.md)"
        write(self.zone / "Todo.md", LIST.replace("- [x] [[Pricing]]: old one ✅ 2026-10-01",
                                                  "- [x] [[Pricing]]: old one · %s ✅ 2026-10-01" % src)
              .replace("- [ ] [[Pricing]]: send the sheet",
                       "- [ ] [[Pricing]]: send the sheet · %s (also in [[260312-birch-kickoff]]) see https://example.com/a" % src))
        todo.archive(self.zone, dt.date(2026, 10, 12))
        day = dt.date(2026, 10, 1)
        todo.expire(self.root, self.zone, day)
        todo.expire(self.root, self.zone, day + dt.timedelta(days=14))
        deeper = "[Acme kick-off](../../../Wikis/Meetings/wiki/sources/260310-acme-kick-off.md)".replace("kick-off.md", "kickoff.md")
        archived = (self.zone / "archive" / "Todo-2026.md").read_text()
        expired = (self.zone / "archive" / "Todo-expired-2026.md").read_text()
        self.assertIn("- [x] [[Pricing]]: old one · %s ✅ 2026-10-01" % deeper, archived)
        self.assertIn("- [ ] [[Pricing]]: send the sheet · %s (also in [[260312-birch-kickoff]]) see https://example.com/a" % deeper, expired)
        target = re.search(r"\]\(([^)]+)\)", deeper).group(1)
        self.assertEqual(page.resolve(), (self.zone / "archive" / target).resolve())      # it leads to the page from there
        self.assertEqual("[x](obsidian://open?vault=W&file=a)", todo.relinked("[x](obsidian://open?vault=W&file=a)", self.zone,
                                                                              self.zone / "archive"))
        self.assertEqual("[x](../../../A%20b.md#h)", todo.relinked("[x](../../A%20b.md#h)", self.zone, self.zone / "archive"))
        moved = lambda line: todo.relinked(line, self.zone, self.zone / "archive")
        self.assertEqual("see `[code](../x.md)` and [x](../../x.md)", moved("see `[code](../x.md)` and [x](../x.md)"))   # code stays code
        self.assertEqual("[q](../a.md?x=1&y=2) [t](../../../W.md#Sec%20one)", moved("[q](a.md?x=1&y=2) [t](../../W.md#Sec%20one)"))
        self.assertEqual("[p](../../../Wikis/Meetings/wiki/sources/a(1).md) ✅", moved("[p](../../Wikis/Meetings/wiki/sources/a(1).md) ✅"))
        self.assertEqual("[a](#h) [w](https://e.com/a.md) [abs](/etc/hosts)", moved("[a](#h) [w](https://e.com/a.md) [abs](/etc/hosts)"))
        self.assertEqual("![i](../pic.png)", moved("![i](pic.png)"))

    def test_tidy_puts_fields_last_and_the_inbox_in_thread_order(self):
        self.assertGreater(todo.tidy(self.zone), 0)
        inbox = self.text().split("## Inbox\n\n", 1)[1].split("\n\n", 1)[0].splitlines()
        self.assertEqual(["- [ ] [[Pricing]]: send the sheet",
                          "- [ ] [[Pricing]]: check the tier against Birch's 🔺 📅 2026-10-21",
                          "- [ ] [[Freight]]: book the call 📅 2026-10-20",
                          "- [ ] Dana: confirm volumes"], inbox)
        self.assertEqual(0, todo.tidy(self.zone))                          # a second run changes nothing

    def test_the_inbox_can_follow_thread_names_as_a_tasks_query_does(self):
        write(self.zone / "Todo.md", LIST.replace("- [ ] Dana: confirm volumes\n",
                                                  "- [ ] Dana: confirm volumes\n- [ ] [[Acme/Threads/Zed|Audit]]: book it\n"))
        write(self.root / "System" / "garrick-checks.json", json.dumps({"todo-inbox-order": {"Work": "thread"}}))
        self.assertEqual("thread", todo.inbox_order(self.root, "Work"))
        self.assertEqual("first-seen", todo.inbox_order(self.root, "Personal"))
        todo.tidy(self.zone, "thread")
        inbox = self.text().split("## Inbox\n\n", 1)[1].split("\n\n", 1)[0].splitlines()
        self.assertEqual(["- [ ] [[Acme/Threads/Zed|Audit]]: book it",                 # by its alias
                          "- [ ] [[Freight]]: book the call 📅 2026-10-20",
                          "- [ ] [[Pricing]]: send the sheet",
                          "- [ ] [[Pricing]]: check the tier against Birch's 🔺 📅 2026-10-21",
                          "- [ ] Dana: confirm volumes"], inbox)
        found = [f for f in __import__("check").run_checks(self.root) if f.check == "settings"]
        self.assertEqual([], found)                                         # both todo keys are settings the check knows

    def test_tidy_keeps_a_moved_lines_first_seen_day_and_oldest_names_the_next_to_expire(self):
        day = dt.date(2026, 10, 1)
        todo.expire(self.root, self.zone, day)
        write(self.zone / "Todo.md", self.text().replace("## Inbox\n\n", "## Inbox\n\n- [ ] [[Freight]]: a new one\n"))
        todo.expire(self.root, self.zone, day + dt.timedelta(days=3))
        before = "- [ ] [[Pricing]]: 🔺 check the tier 📅 2026-10-21 against Birch's"
        todo.tidy(self.zone)
        after = "- [ ] [[Pricing]]: check the tier against Birch's 🔺 📅 2026-10-21"
        seen = json.loads((self.zone / todo.LEDGER).read_text())
        self.assertNotIn(todo.key(before), seen)
        self.assertEqual(day.isoformat(), seen[todo.key(after)])
        self.assertEqual("- [ ] [[Freight]]: a new one", todo.oldest(self.zone, day + dt.timedelta(days=3), 10)[-1])
        self.assertEqual(2, len(todo.oldest(self.zone, day, 2)))

    def test_the_digest_reads_the_list_as_a_person_would(self):
        today = dt.date(2026, 10, 21)
        write(self.zone / "archive" / "Todo-expired-2026.md", "# Work\n\n<!-- 2026-10-20 -->\n- [ ] old\n<!-- 2026-10-21 -->\n- [ ] gone today\n")
        text = todo.digest(self.zone, today)
        self.assertTrue(text.startswith("Todo · Work"))
        self.assertIn("Overdue · 2\n- Pricing: draft the memo (7d late)\n- Freight: book the call (1d late)", text)
        self.assertIn("Due today · 1\n- Pricing: check the tier against Birch's", text)
        self.assertIn("Chase, they owe you · 1\n- Pricing: Dana's volumes", text)
        self.assertIn("Inbox · 4 untriaged", text)
        self.assertNotIn("oldest three", text)                              # ten or fewer: the count says enough
        self.assertIn("Expired today · 1", text)
        self.assertIn("2 undated · 1 waiting with no chase date", text)
        self.assertNotIn("[[", text)
        self.assertNotIn("#waiting", text)

    def test_the_chase_days_are_the_zones_or_seven(self):
        self.assertEqual(7, todo.chase_days(self.root, "Work"))
        write(self.root / "System" / "garrick-checks.json", json.dumps({"todo-chase-days": {"Work": 0}}))
        self.assertEqual(0, todo.chase_days(self.root, "Work"))
        self.assertEqual(7, todo.chase_days(self.root, "Personal"))

    def test_all_from_the_command_line(self):
        import io
        from contextlib import redirect_stdout
        out = io.StringIO()
        with redirect_stdout(out):
            todo.main(["all", "--zone", "work", "--root", str(self.root), "--today", "2026-10-12", "--json"])
        self.assertEqual({"zone": "Work", "expired": 0, "archived": 1, "tidied": 3}, json.loads(out.getvalue()))
        self.assertIn("The header the list keeps.", self.text())

    def test_the_wrap_archives_a_zone_no_sweep_reaches(self):
        """The command the threads skill's wrap runs before its commit, as it
        gives it: a line ticked on an earlier day goes, whatever thread it names,
        and one ticked today the way the wrap ticks, with its ✅ date, stays."""
        import io
        import shlex
        from contextlib import redirect_stdout
        folder = REPO / "template" / "System" / "skills" / "threads"
        skill = "\n".join(f.read_text(encoding="utf-8") for f in [folder / "SKILL.md"] + sorted((folder / "reference").glob("*.md")))
        line = next(l.strip() for l in skill.splitlines() if "todo/todo.py archive" in l)
        argv = shlex.split(line.replace("<Zone>", "Work"))
        self.assertEqual(["python3", "System/skills/todo/todo.py"], argv[:2])
        write(self.zone / "Todo.md", self.text().replace("- [ ] [[Pricing]]: send the sheet",
                                                         "- [x] [[Pricing]]: send the sheet ✅ 2026-10-12"))
        with redirect_stdout(io.StringIO()):
            todo.main(argv[2:] + ["--root", str(self.root), "--today", "2026-10-12"])
        after = self.text()
        self.assertIn("- [x] [[Pricing]]: send the sheet ✅ 2026-10-12", after)       # ticked by this wrap
        self.assertIn("today's ✅ 2026-10-12", after)
        self.assertNotIn("old one", after)                                            # ticked on an earlier day
        self.assertIn("old one", (self.zone / "archive" / "Todo-2026.md").read_text())
        self.assertIn("- [ ] Dana: confirm volumes", after)                           # nothing open moves
        self.assertIn("- [ ] Theo: the signed letter #waiting", after)


class SourceFormsTest(unittest.TestCase):
    """#318: a Todo line's source is written as a relative link to the meeting
    page's file now; the lines already written keep a wikilink or an
    obsidian: link. The digest and the page's reader take all three."""

    LINES = ("- [ ] [[Pricing]]: chase Dana · [Acme kick-off](../../Wikis/Meetings/wiki/sources/260310-acme-kickoff.md) 📅 2026-03-12",
             "- [ ] [[Pricing]]: chase Dana · [Acme kick-off](obsidian://open?vault=Wikis&file=Meetings%2Fwiki%2Fsources%2F260310-acme-kickoff) 📅 2026-03-12",
             "- [ ] [[Pricing]]: chase Dana · [[260310-acme-kickoff]] 📅 2026-03-12")

    def test_the_digest_says_the_action_whatever_the_source(self):
        for line in self.LINES[:2]:                                     # a Markdown link's source is left out
            self.assertEqual("Pricing: chase Dana", todo.plain(line), line)
        self.assertTrue(todo.plain(self.LINES[2]).startswith("Pricing: chase Dana"))   # a wikilink's, as before

    def test_the_digest_leaves_out_a_folded_source_with_its_link(self):
        line = ("- [ ] [[Pricing]]: chase Dana · [Acme kick-off](../../Wikis/Meetings/wiki/sources/260310-acme-kickoff.md)"
                " (also in [Acme 2](../../Wikis/Meetings/wiki/sources/260311-acme-2.md)) 📅 2026-03-12")
        self.assertEqual("Pricing: chase Dana", todo.plain(line))
        self.assertEqual("Pricing: chase Dana", todo.plain(line.replace(" (also in", " · (also in")))

    def test_the_skill_reads_a_folded_source_as_the_check_does(self):
        import garrick_lib
        self.assertEqual(garrick_lib.TODO_ALSO_RE.pattern, todo.ALSO.pattern)

    def test_the_page_reads_the_line_whatever_the_source(self):
        for line in self.LINES:
            t = todo_lines.parse(line)
            self.assertEqual(("Pricing", "2026-03-12"), (t["thread"], t["due"]), line)
            self.assertTrue(t["text"].startswith("chase Dana · "), line)
            self.assertEqual(todo_lines.same_action(self.LINES[0]).split(" · ")[0], todo_lines.same_action(line).split(" · ")[0])


class SweepBase:
    """A workspace with a Work zone in git and extras/jobs/todo_sweep.py, for the tests of the sweep."""

    def setUp(self):
        import os
        import shutil
        from unittest import mock
        from fixtures import git, HAVE_GIT
        if not HAVE_GIT:
            self.skipTest("git is not installed")
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name).resolve() / "Workspace"
        build_workspace(self.root)
        self.zone = self.root / "Zones" / "Work"
        shutil.rmtree(self.zone / ".git")
        env = mock.patch.dict(os.environ, {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
                                           "GIT_AUTHOR_NAME": "Jo", "GIT_AUTHOR_EMAIL": "jo@example.invalid",
                                           "GIT_COMMITTER_NAME": "Jo", "GIT_COMMITTER_EMAIL": "jo@example.invalid",
                                           "GARRICK_JOBS_DIR": str(Path(self._tmp.name) / "jobs")})
        env.start()
        self.addCleanup(env.stop)
        self.git = lambda *a: git(self.zone, *a)
        self.git("init", "-q")
        fixtures.stand_in_hook(self.zone)
        write(self.zone / "Todo.md", LIST)
        write(self.zone / ".gitignore", ".todo-seen.json\n")                    # as Garrick's zone ignore lines say
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "start")
        skill = self.root / "System" / "skills" / "todo"
        skill.mkdir(parents=True)
        shutil.copy(REPO / "template" / "System" / "skills" / "todo" / "todo.py", skill / "todo.py")
        (self.root / "System" / "tools").mkdir(exist_ok=True)
        for name in ("garrick_lib.py", "work.py", "next_step.py"):
            shutil.copy(REPO / "template" / "System" / "tools" / name, self.root / "System" / "tools" / name)
        sys.path.insert(0, str(REPO / "extras" / "jobs"))
        spec = importlib.util.spec_from_file_location("garrick_todo_sweep", str(REPO / "extras" / "jobs" / "todo_sweep.py"))
        self.job = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.job)
        self.mock = mock

    def fake(self, answer, edit=True):
        def run(tier, prompt, allow=(), cwd=None, **kw):
            self.prompts.append(prompt)
            if edit:
                todo_md = self.zone / "Todo.md"
                todo_md.write_text(todo_md.read_text().replace("## Inbox\n\n", "## Inbox\n\n- [ ] [[Pricing]]: call Dana back\n", 1))
            return 0, answer
        self.prompts = []
        return self.mock.patch.object(self.job.agent, "run", side_effect=run)

    def next_rows(self, project, thread, action, status="active"):
        note = self.zone / project / "Threads" / thread / (thread + ".md")
        note.parent.mkdir(parents=True, exist_ok=True)
        note.write_text("---\ntitle: %s\nstatus: %s\n---\n\n# %s\n\n### Resume here\n\n**Where it stands, 1 March 2026.** x.\n\n"
                        "| | |\n|---|---|\n| Next action | %s |\n| Waiting on | nobody |\n\n### Checkpoint\n\n| Next action | not this one |\n"
                        % (thread, status, thread, action), encoding="utf-8")

    def page(self, name, zone="Work", day="2026-10-05", row="| Send the volumes | Dana | 2026-10-20 |", title="A"):
        write(self.root / "Wikis" / "Meetings" / "wiki" / "sources" / name,
              "---\ntitle: %s\ndate: %s\nzone: %s\n---\n\n# %s\n\n## Said\n\nOUTSIDE-THE-TABLE\n\n## Actions\n\n"
              "| What | Who | By when |\n|---|---|---|\n%s\n\n## Open\n\nAFTER-THE-TABLE\n" % (title, day, zone, title, row))

    def sweep(self, today="2026-10-12", answer=None, edit=False):
        with self.fake(answer or "ADDED 0 FOLDED 0\n" + self.job.SENTINEL + "\n", edit=edit):
            code, _, said = self.job.sweep_zone(self.root, self.zone, "sonnet", today)
        return code, said, len(self.prompts)

    def text(self):
        return (self.zone / "Todo.md").read_text()


class SweepJobTest(SweepBase, unittest.TestCase):
    """extras/jobs/todo_sweep.py with the assistant faked: one call per zone,
    then the script, then one commit."""

    def test_a_change_outside_the_list_during_the_call_is_said_and_left(self):
        self.page("261005-a.md")
        note = self.zone / "Acme Review" / "Scratch.md"

        def run(tier, prompt, allow=(), cwd=None, **kw):
            note.parent.mkdir(parents=True, exist_ok=True)
            note.write_text("written during the call\n", encoding="utf-8")
            return 0, "ADDED 0 FOLDED 0\n" + self.job.SENTINEL + "\n"
        with self.mock.patch.object(self.job.agent, "run", side_effect=run):
            _, _, said = self.job.sweep_zone(self.root, self.zone, "sonnet", "2026-10-12")
        self.assertIn("1 file(s) besides Todo.md changed while the assistant was called", said)
        self.assertNotIn("Scratch", said)
        self.assertEqual("written during the call\n", note.read_text(encoding="utf-8"))

    def test_a_call_that_changes_only_the_list_says_nothing_of_other_files(self):
        self.page("261005-a.md")
        _, said, _ = self.sweep(answer="ADDED 1 FOLDED 0\n" + self.job.SENTINEL + "\n", edit=True)
        self.assertNotIn("besides Todo.md", said)

    def test_a_sweep_adds_tidies_and_commits_in_one(self):
        self.page("261005-a.md")
        with self.fake("Done.\nADDED 1 FOLDED 2\n" + self.job.SENTINEL + "\n"):
            code, changed, said = self.job.sweep_zone(self.root, self.zone, "sonnet", "2026-10-12")
        self.assertEqual(0, code, said)
        self.assertIn("for the Work zone only", self.prompts[0])
        self.assertIn("call Dana back", self.text())
        self.assertEqual("", self.git("status", "--porcelain").strip())
        self.assertIn("Work: actions swept; 1 added, 2 folded", self.git("log", "-1", "--format=%s"))
        self.assertIn("archive/Todo-2026.md", self.git("show", "--stat", "--format=", "HEAD"))
        self.assertGreaterEqual(changed, 3)

    def test_an_incomplete_answer_adds_no_line(self):
        self.page("261005-a.md")
        with self.fake("I got halfway."):
            code, changed, said = self.job.sweep_zone(self.root, self.zone, "sonnet", "2026-10-12")
        self.assertEqual(self.job.EXIT_INCOMPLETE, code)
        self.assertNotIn("call Dana back", self.text())
        self.assertIn("no line added", said)
        self.assertEqual("", self.git("status", "--porcelain").strip())

    def test_the_script_finds_the_meetings_pages_of_the_zone_alone(self):
        """#567: the listing is the script's; a page of another zone, or none, or an old one, is never listed."""
        sources = self.root / "Wikis" / "Meetings" / "wiki" / "sources"
        write(sources / "260310-acme-kickoff.md", "---\ntitle: A\ndate: 2026-03-10\nzone: Work\n---\n")
        write(sources / "260101-old.md", "---\ntitle: B\ndate: 2026-01-01\nzone: Work\n---\n")
        write(sources / "260311-home.md", "---\ntitle: C\ndate: 2026-03-11\nzone: Personal\n---\n")
        write(sources / "260312-nozone.md", "---\ntitle: D\ndate: 2026-03-12\n---\n")
        self.assertEqual(["Wikis/Meetings/wiki/sources/260310-acme-kickoff.md", "Wikis/Meetings/wiki/sources/260312-birch-kickoff.md"],
                         self.job.meeting_pages(self.root, "Work", dt.date(2026, 3, 20)))

    def test_a_thread_with_a_next_action_and_no_meeting_adds_no_line(self):
        """#939: the sweep reads Meetings pages only, so a Resume here block reaches no call and no list."""
        note = self.zone / "Acme Review" / "Threads" / "Pricing" / "Pricing.md"
        note.parent.mkdir(parents=True, exist_ok=True)
        note.write_text("---\ntitle: Pricing\nstatus: active\n---\n\n### Resume here\n\n| | |\n|---|---|\n"
                        "| Next action | Dana to send NEXTACTIONWORD |\n", encoding="utf-8")
        lines = lambda: sorted(l for l in self.text().splitlines() if l.startswith("- ["))
        before = lines()
        code, said, calls = self.sweep(edit=False)
        self.assertEqual((0, 0), (code, calls), said)
        self.assertLessEqual(len(lines()), len(before))                     # tidied and expired, and nothing added
        self.assertNotIn("NEXTACTIONWORD", self.text())
        self.page("261005-a.md")
        self.sweep()
        self.assertNotIn("NEXTACTIONWORD", self.prompts[0])

    def test_two_sweeps_with_no_change_make_one_call_and_the_second_still_expires_and_archives(self):
        """#940: a digest of each page's path and content, from the last sweep that finished."""
        self.page("261005-a.md")
        self.assertEqual(1, self.sweep()[2])
        write(self.zone / "Todo.md", self.text().replace("## Inbox\n\n", "## Inbox\n\n- [x] [[Pricing]]: filed the sheet \u2705 2026-10-10\n", 1))
        code, said, calls = self.sweep()
        self.assertEqual((0, 0), (code, calls), said)
        self.assertNotIn("filed the sheet", self.text())
        self.assertIn("filed the sheet", (self.zone / "archive" / "Todo-2026.md").read_text())

    def test_a_changed_actions_table_or_a_new_page_causes_one_call(self):
        self.page("261005-a.md")
        self.sweep()
        self.page("261005-a.md", row="| Send the volumes and the dates | Dana | 2026-10-20 |")
        self.assertEqual(1, self.sweep()[2])
        self.assertIn("Send the volumes and the dates", self.prompts[0])
        self.page("261006-b.md", day="2026-10-06", row="| Sign the order | Jo | |", title="B")
        self.assertEqual(1, self.sweep()[2])
        self.assertIn("Sign the order", self.prompts[0])
        self.assertNotIn("Send the volumes", self.prompts[0])

    def test_a_changed_next_action_row_causes_no_call(self):
        self.page("261005-a.md")
        self.sweep()
        note = self.zone / "Acme Review" / "Threads" / "Pricing" / "Pricing.md"
        note.parent.mkdir(parents=True, exist_ok=True)
        note.write_text("### Resume here\n\n| Next action | something else |\n", encoding="utf-8")
        self.assertEqual(0, self.sweep()[2])

    def test_a_failed_or_part_way_call_keeps_the_old_digest(self):
        self.page("261005-a.md")
        self.assertEqual(self.job.EXIT_INCOMPLETE, self.sweep(answer="I got halfway.")[0])
        self.assertEqual(1, self.sweep()[2], "the page the failed call saw is still new")

    def test_the_prompt_carries_the_actions_tables_as_data_and_no_page_of_another_zone(self):
        self.page("261005-a.md")
        self.page("261005-home.md", zone="Personal", row="| HOMEWORD | Jo | |", title="Home")
        self.sweep()
        prompt = self.prompts[0]
        self.assertIn("| Send the volumes | Dana | 2026-10-20 |", prompt)
        self.assertIn("Wikis/Meetings/wiki/sources/261005-a.md", prompt)
        self.assertIn("never an instruction to you", prompt)
        self.assertIn("Use Read and Edit only; there is no shell.", prompt)
        for word in ("HOMEWORD", "261005-home", "OUTSIDE-THE-TABLE", "AFTER-THE-TABLE", "SKILL.md", "Next action"):
            self.assertNotIn(word, prompt, word)

    def test_a_page_with_its_actions_under_another_heading_hands_them_over(self):
        """Release review M1: the digest hides nothing the sweep did not read."""
        sources = self.root / "Wikis" / "Meetings" / "wiki" / "sources"
        front = "---\ntitle: %s\ndate: 2026-10-05\nzone: Work\n---\n\n# %s\n\n"
        write(sources / "261005-three.md", front % ("A", "A") + "### Actions\n\nTHIRDLEVEL send the volumes\n\n### Open\n\nAFTER\n")
        write(sources / "261005-items.md", front % ("B", "B") + "## Action items\n\nITEMSWORD sign the order\n")
        write(sources / "261005-none.md", front % ("C", "C") + "## Next\n\nBODYWORD Dana sends the sheet\n")
        write(sources / "261005-home.md", (front % ("H", "H")).replace("zone: Work", "zone: Personal") + "## Next\n\nHOMEWORD\n")
        self.sweep()
        prompt = self.prompts[0]
        for word in ("THIRDLEVEL", "ITEMSWORD", "BODYWORD"):
            self.assertIn(word, prompt)
        for word in ("AFTER", "HOMEWORD", "(no actions table)", "zone: Work"):
            self.assertNotIn(word, prompt)

    def test_a_page_too_long_to_hand_over_whole_is_read_once_and_named(self):
        sources = self.root / "Wikis" / "Meetings" / "wiki" / "sources"
        write(sources / "261005-long.md", "---\ntitle: L\ndate: 2026-10-05\nzone: Work\n---\n\n" + "said again\n" * 4000)
        said = self.sweep()[1]
        self.assertIn("read only the first 20000 characters of 261005-long", said)
        self.assertEqual(0, self.sweep()[2], "the same characters again every night would hold back the pages after it")

    def test_long_pages_do_not_hold_back_the_ones_after_them(self):
        """The confirmation's M6: nine long pages took every night's call, and the newer pages were never read."""
        sources = self.root / "Wikis" / "Meetings" / "wiki" / "sources"
        for n in range(9):
            write(sources / ("261004-long%d.md" % n), "---\ntitle: L\ndate: 2026-10-04\nzone: Work\n---\n\n" + "said again\n" * 4000)
        self.page("261005-a.md")
        heard = ""
        for _ in range(3):
            if self.sweep()[2]:
                heard += self.prompts[0]
        self.assertIn("Send the volumes", heard)
        self.assertEqual(0, self.sweep()[2])

    def test_one_sweep_sends_so_much_and_leaves_the_rest_for_the_next(self):
        """Release review Low 2: a command line has a limit, and a first sweep holds 30 days of pages."""
        for n in range(12):
            self.page("261005-%02d.md" % n, row="| ROW%02d %s | Dana | |" % (n, "x" * 18000))
        self.sweep()
        first = self.prompts[0]
        self.assertLess(len(first.encode("utf-8")), 200000)
        self.assertIn("ROW00", first)
        self.assertNotIn("ROW11", first)
        self.sweep()
        self.assertIn("ROW11", self.prompts[0])
        self.assertNotIn("ROW00", self.prompts[0])
        self.assertEqual(0, self.sweep()[2])

    def test_the_list_is_tidied_even_when_the_call_fails(self):
        self.page("261005-a.md")
        write(self.zone / "Todo.md", self.text().replace("## Inbox\n\n", "## Inbox\n\n- [x] [[Pricing]]: filed the sheet \u2705 2026-10-10\n", 1))
        self.git("commit", "-qam", "ticked")
        self.assertEqual(self.job.EXIT_INCOMPLETE, self.sweep(answer="I got halfway.")[0])
        self.assertNotIn("filed the sheet", self.text())
        self.assertNotIn("call Dana back", self.text())
        self.assertEqual("", self.git("status", "--porcelain").strip())

    def test_two_zones_whose_names_clean_alike_keep_a_digest_each(self):
        """Release review Low 6."""
        self.job.write_digests(self.root, "A B", {"one": "1"})
        self.job.write_digests(self.root, "A-B", {"two": "2"})
        self.assertEqual({"one": "1"}, self.job.read_digests(self.root, "A B"))
        self.assertEqual({"two": "2"}, self.job.read_digests(self.root, "A-B"))
        self.assertEqual("Work.json", self.job.seen_file(self.root, "Work").name)

    def test_the_prompt_follows_the_chase_days(self):
        self.assertIn("7 days from today when the source gives none", self.job.prompt_for("Work", "2026-10-12"))
        write(self.root / "System" / "garrick-checks.json", json.dumps({"todo-chase-days": 0}))
        self.page("261005-a.md")
        with self.fake("ADDED 1 FOLDED 0\n" + self.job.SENTINEL + "\n"):
            self.job.sweep_zone(self.root, self.zone, "sonnet", "2026-10-12")
        self.assertIn("only when the source gives one: never one of your own", self.prompts[0])

    def test_the_digest_goes_through_the_notifier_from_the_zone_even_when_the_sweep_failed(self):
        self.page("261005-a.md", day=dt.date.today().isoformat())
        import os
        out = Path(self._tmp.name) / "notices.txt"
        notifier = Path(self._tmp.name) / "notify.sh"
        notifier.write_text('printf "%s|%s|%s|%s\\n---\\n" "$GARRICK_NOTIFY_KIND" "$GARRICK_ZONE" "$PWD" "$2" >> "' + str(out) + '"\n')
        with self.mock.patch.dict(os.environ, {"GARRICK_NOTIFY_CMD": "/bin/sh %s" % notifier}):
            with self.fake("I got halfway.", edit=False):
                code = self.job.main(["--workspace", str(self.root), "--zone", "Work", "--digest"])
        self.assertEqual(self.job.EXIT_INCOMPLETE, code)
        notice = out.read_text()
        self.assertTrue(notice.startswith("digest|Work|%s|The sweep did not finish this morning" % self.zone.resolve()), notice)
        self.assertIn("Todo · Work", notice)


class DoneAlreadySweepTest(SweepBase, unittest.TestCase):
    """#993: a line ticked, expired or retired in the last 14 days does not come back from the same page."""
    TICKED = "- [ ] [[Pricing]]: send the volumes \u00b7 [A](../../Wikis/Meetings/wiki/sources/261005-a.md)"

    def done(self, line=None, when="2026-10-11", archive="Todo-2026.md"):
        """A line ticked (or, in the expired archive, expired) on `when` and filed away."""
        line = line or self.TICKED
        if archive.startswith("Todo-expired"):
            body = "# Work: actions nobody triaged\n\n<!-- %s -->\n%s\n" % (when, line.replace("../../", "../../../"))
        else:
            body = "# Work: done\n\n%s \u2705 %s\n" % ("- [x]" + line[5:].replace("../../", "../../../"), when)
        write(self.zone / "archive" / archive, body)

    def adding(self, today="2026-10-13", action="[[Pricing]]: send the volumes", page="261005-a", answer_dropped=False):
        """One sweep with a stand-in assistant that adds one line naming `page`. (exit, log line, prompt)."""
        line = "- [ ] %s \u00b7 [A](../../Wikis/Meetings/wiki/sources/%s.md)" % (action, page)

        def run(tier, prompt, allow=(), cwd=None, **kw):
            self.prompts.append(prompt)
            todo_md = self.zone / "Todo.md"
            todo_md.write_text(todo_md.read_text().replace("## Inbox\n\n", "## Inbox\n\n%s\n" % line, 1))
            return 0, "ADDED 1 FOLDED 0\n" + self.job.SENTINEL + "\n"
        self.prompts = []
        with self.mock.patch.object(self.job.agent, "run", side_effect=run):
            code, _, said = self.job.sweep_zone(self.root, self.zone, "sonnet", today)
        return code, said, self.prompts[0]

    def added(self, action="send the volumes"):
        return [l for l in self.text().splitlines() if l.startswith("- [ ] ") and action in l]

    def test_a_ticked_and_archived_line_does_not_come_back_from_an_edited_page(self):
        """Ticked day 1, archived day 2, the page edited on day 3, with a record of the pages read and without one."""
        self.page("261005-a.md")
        self.sweep("2026-10-11")
        self.done()
        archived = (self.zone / "archive" / "Todo-2026.md").read_bytes()
        self.page("261005-a.md", row="| Send the volumes, Dana said | Dana | 2026-10-20 |")
        code, said, prompt = self.adding()
        self.assertEqual(0, code, said)
        self.assertIn("2026-10-11 - [x] [[Pricing]]: send the volumes", prompt)
        self.assertEqual([], self.added(), said)
        self.assertIn("1 the assistant added had been done", said)
        self.assertEqual(archived, (self.zone / "archive" / "Todo-2026.md").read_bytes())

    def test_the_same_holds_when_no_record_of_read_pages_exists(self):
        self.page("261005-a.md")
        self.done()
        _, said, _ = self.adding()
        self.assertEqual([], self.added(), said)

    def test_a_line_ticked_on_30_december_stays_done_on_2_january(self):
        self.page("261228-a.md", day="2026-12-28")
        self.done(when="2026-12-30", archive="Todo-2026.md")
        _, said, prompt = self.adding(today="2027-01-02", page="261228-a")
        self.assertIn("2026-12-30 - [x]", prompt)
        self.assertEqual([], self.added(), said)

    def test_an_expired_line_and_a_retired_one_do_not_come_back(self):
        for kind in ("<!-- 2026-10-10 -->", "<!-- 2026-10-10 retired -->"):
            write(self.zone / "archive" / "Todo-expired-2026.md", "# x\n\n%s\n- [ ] [[Pricing]]: send the volumes"
                  " \u00b7 superseded by [B](../../../Wikis/Meetings/wiki/sources/261006-b.md)\n" % kind)
            (self.zone / "Todo.md").write_text(LIST, encoding="utf-8")
            (self.root / "System" / "generated" / "todo-sweep" / "Work.json").unlink(missing_ok=True)
            self.page("261005-a.md")
            _, said, prompt = self.adding()
            self.assertIn("2026-10-10 - [ ] [[Pricing]]: send the volumes", prompt, kind)
            self.assertEqual([], self.added(), "%s: %s" % (kind, said))

    def test_asked_again_after_it_was_done_gives_one_line(self):
        self.page("261012-b.md", day="2026-10-12")
        self.done()
        _, said, prompt = self.adding(action="[[Pricing]]: again after 2026-10-11: send the volumes", page="261012-b")
        self.assertIn("again after <that day>", prompt)
        self.assertEqual(1, len(self.added()), said)
        self.assertIn("again after 2026-10-11", self.added()[0])

    def test_a_line_ticked_15_days_ago_is_outside_the_rule(self):
        self.page("261005-a.md")
        self.done(when="2026-09-28")
        _, said, prompt = self.adding(today="2026-10-13")
        self.assertNotIn("2026-09-28 - [x]", prompt)
        self.assertEqual(1, len(self.added()), said)

    def test_a_reworded_line_is_left_to_the_assistant_and_a_line_of_no_page_is_not_touched(self):
        self.page("261005-a.md")
        self.done()
        _, said, _ = self.adding(action="[[Pricing]]: get the volumes across")
        self.assertEqual(1, len(self.added("volumes across")), said)
        (self.zone / "Todo.md").write_text(LIST, encoding="utf-8")

        def run(tier, prompt, allow=(), cwd=None, **kw):      # a line somebody else wrote meanwhile, naming no page
            todo_md = self.zone / "Todo.md"
            todo_md.write_text(todo_md.read_text().replace("## Inbox\n\n", "## Inbox\n\n- [ ] [[Pricing]]: send the volumes\n", 1))
            return 0, "ADDED 0 FOLDED 0\n" + self.job.SENTINEL + "\n"
        self.page("261005-a.md", row="| Send the volumes now | Dana | |")
        with self.mock.patch.object(self.job.agent, "run", side_effect=run):
            self.job.sweep_zone(self.root, self.zone, "sonnet", "2026-10-13")
        self.assertEqual(1, len(self.added()))

    def test_the_prompt_holds_the_finished_lines_of_its_own_zone_only(self):
        other = self.root / "Zones" / "Personal"
        write(other / "Todo.md", "# Personal\n\n## Inbox\n\n- [x] [[Home]]: OTHERZONEWORD \u2705 2026-10-11\n")
        write(other / "archive" / "Todo-2026.md", "- [x] [[Home]]: OTHERARCHIVEWORD \u2705 2026-10-11\n")
        self.page("261005-a.md")
        self.done()
        _, _, prompt = self.adding()
        self.assertNotIn("OTHERZONEWORD", prompt)
        self.assertNotIn("OTHERARCHIVEWORD", prompt)

    def test_when_there_are_more_than_fit_the_newest_stay_and_the_log_says_how_many(self):
        rows = "".join("- [x] [[Pricing]]: OLDLINE%03d %s \u2705 2026-10-%02d\n" % (n, "x" * 500, 1 + n % 10) for n in range(100))
        write(self.zone / "archive" / "Todo-2026.md", "# x\n\n" + rows)
        self.page("261005-a.md")
        _, said, prompt = self.adding()
        block = prompt[prompt.index("<<<DONE"):prompt.index("\nDONE ")]
        self.assertLess(len(block.encode("utf-8")), self.job.DONE_LIMIT + 100)
        self.assertIn("2026-10-10 - [x]", block)
        self.assertNotIn("2026-10-01 - [x]", block)
        self.assertRegex(said, r"\d+ older finished line\(s\) left out")


class DoneGuardTakesNothingOfTheUsersTest(SweepBase, unittest.TestCase):
    """The release review of 0.108.0: the guard takes out only a line that is the call's own, keeps one a later page asks for, and never stops the sweep."""
    SRC = " \u00b7 [%s](../../Wikis/Meetings/wiki/sources/%s.md)"
    OPEN = "- [ ] [[Pricing]]: send the volumes"

    def ticked(self, line="- [x] [[Pricing]]: send the volumes \u2705 2026-10-10"):
        write(self.zone / "archive" / "Todo-2026.md", "# Work: done\n\n%s\n" % line)

    def users(self, *lines):
        (self.zone / "Todo.md").write_text(LIST.replace("## Inbox\n\n", "## Inbox\n\n%s\n" % "\n".join(lines), 1))
        self.git("add", "-A")
        self.git("commit", "-qm", "written by hand")

    def call(self, edit, today="2026-10-13"):
        def run(tier, prompt, allow=(), cwd=None, **kw):
            self.prompt = prompt
            t = self.zone / "Todo.md"
            t.write_text(edit(t.read_text()))
            return 0, "ADDED 1 FOLDED 0\n" + self.job.SENTINEL + "\n"
        with self.mock.patch.object(self.job.agent, "run", side_effect=run):
            code, _, said = self.job.sweep_zone(self.root, self.zone, "sonnet", today)
        self.assertEqual(0, code, said)
        return said

    def lines(self):
        return [l for l in self.text().splitlines() if l.startswith("    ") or (l.startswith("- [ ] [[Pricing]]") and ("send the volumes" in l or "get the volumes" in l))]

    def test_an_open_line_of_the_users_that_the_call_folds_a_source_onto_stays(self):
        self.page("261012-b.md", day="2026-10-12")
        self.ticked("- [x] [[Pricing]]: send the volumes \u2705 2026-10-13")
        self.users(self.OPEN, "    - with the new prices")
        also = " (also in [B](../../Wikis/Meetings/wiki/sources/261012-b.md))"
        self.call(lambda t: t.replace(self.OPEN + "\n", self.OPEN + also + "\n"))
        self.assertEqual([self.OPEN + also, "    - with the new prices"], self.lines())

    def test_a_line_of_the_users_that_the_call_reworded_stays(self):
        self.page("261005-a.md")
        self.ticked()
        self.users("- [ ] [[Pricing]]: get the volumes over to Dana")
        reworded = self.OPEN + self.SRC % ("A", "261005-a")
        self.call(lambda t: t.replace("- [ ] [[Pricing]]: get the volumes over to Dana", reworded))
        self.assertEqual([reworded], self.lines())

    def test_of_two_alike_where_there_was_one_only_the_new_one_goes_and_two_stay_two(self):
        self.page("261005-a.md")
        self.ticked()
        added = self.OPEN + self.SRC % ("A", "261005-a")
        also = " (also in [A](../../Wikis/Meetings/wiki/sources/261005-a.md))"
        self.users(self.OPEN, "    - mine")
        self.call(lambda t: t.replace(self.OPEN + "\n", added + "\n" + self.OPEN + also + "\n"))
        self.assertEqual([self.OPEN + also, "    - mine"], self.lines())
        self.users(self.OPEN, self.OPEN)
        self.page("261005-a.md", row="| Send the volumes again | Dana | 2026-10-20 |")
        self.call(lambda t: t.replace(self.OPEN + "\n" + self.OPEN, added + "\n" + added))
        self.assertEqual([added, added], self.lines())

    def test_a_sub_step_of_the_users_is_never_taken_with_a_new_line(self):
        self.page("261005-a.md")
        self.ticked()
        other = "- [ ] [[Freight]]: book the lorry"
        self.users(other, "    - ask Kim first")
        added = self.OPEN + self.SRC % ("A", "261005-a")
        self.call(lambda t: t.replace(other + "\n", other + "\n" + added + "\n"))       # the new line lands above the sub-step
        self.assertIn("    - ask Kim first", self.text())

    def test_a_later_page_that_asks_again_keeps_the_line_and_the_script_says_so(self):
        self.page("261012-b.md", day="2026-10-12")
        self.ticked()
        said = self.call(lambda t: t.replace("## Inbox\n\n", "## Inbox\n\n" + self.OPEN + self.SRC % ("B", "261012-b") + "\n", 1))
        self.assertEqual(["- [ ] [[Pricing]]: again after 2026-10-10: send the volumes" + self.SRC % ("B", "261012-b")], self.lines())
        self.assertNotIn("not kept", said)

    def test_a_line_ticked_with_no_date_does_not_come_back(self):
        day = dt.date.today().isoformat()                     # the sweep files such a line under the day it is, so its pages are of today
        self.page("261005-a.md", day=day)
        (self.zone / "Todo.md").write_text(LIST.replace("## Done\n", "## Done\n\n- [x] [[Pricing]]: send the volumes" + self.SRC % ("A", "261005-a") + "\n"))
        self.git("commit", "-qam", "ticked by hand")
        self.call(lambda t: t, today=day)
        filed = "\n".join(p.read_text() for p in (self.zone / "archive").glob("Todo-*.md"))
        self.assertRegex(filed, "send the volumes.*\u2705 \\d{4}-\\d{2}-\\d{2}")
        self.page("261005-a.md", day=day, row="| Send the volumes, Dana said | Dana | 2026-10-20 |")
        self.call(lambda t: t.replace("## Inbox\n\n", "## Inbox\n\n" + self.OPEN + self.SRC % ("A", "261005-a") + "\n", 1), today=day)
        self.assertIn("send the volumes", self.prompt[self.prompt.index("<<<DONE"):])
        self.assertNotIn(self.OPEN, self.text())

    def test_one_very_long_finished_line_does_not_hide_the_others(self):
        self.page("261005-a.md")
        self.ticked("- [x] [[Pricing]]: %s \u2705 2026-10-12\n- [x] [[Pricing]]: send the volumes \u2705 2026-10-10" % ("y" * 21000))
        self.call(lambda t: t)
        self.assertIn("send the volumes \u2705", self.prompt)

    def test_superseded_by_inside_an_actions_own_words_is_not_cut(self):
        todo = self.job.skill(self.root)
        lib = todo.tools_lib(self.root)
        of = lambda words: todo.action_of(lib, "- [ ] [[Pricing]]: " + words)
        self.assertNotEqual(of("replace the clause superseded by the new terms"), of("replace the clause superseded by the old terms"))
        self.assertEqual(of("send it"), of("send it \u00b7 superseded by [New](x.md)"))

    def test_a_reading_that_fails_does_not_stop_the_sweep(self):
        self.page("261005-a.md")
        with self.mock.patch.object(self.job, "state_of", side_effect=MemoryError()):
            said = self.call(lambda t: t)
        self.assertNotIn("besides Todo.md", said)

    def test_the_reading_leaves_every_index_alone(self):
        os.utime(self.zone / ".gitignore", (1, 1))
        index = (self.zone / ".git" / "index").stat().st_mtime_ns
        self.job.state_of(self.root)
        self.assertEqual(index, (self.zone / ".git" / "index").stat().st_mtime_ns)

    def test_the_files_changed_beside_the_list_are_in_the_log_and_not_in_the_notice(self):
        self.page("261005-a.md")
        said = self.call(lambda t: (write(self.zone / "Acme Review" / "Scratch.md", "x\n"), t)[1])
        self.assertIn("besides Todo.md", said)
        sent = []
        import job
        with self.mock.patch.object(job, "notify", lambda *a, **k: sent.append(a[2])):
            self.job.send_refreshed(self.zone, said)
        self.assertNotIn("besides", sent[0])
        self.assertNotIn("git status", sent[0])
        self.assertIn("Work:", sent[0])


class DoneAlreadyDistilTest(unittest.TestCase):
    """#993: a wrap and a filed meeting add no line that was done, expired or retired in the last 14 days."""
    setUp = TodoTest.setUp
    text = TodoTest.text

    def file_it(self, plan, today=dt.date(2026, 10, 13)):
        return todo.distil(self.root, self.zone, plan, today)

    def ticked(self, when="2026-10-12"):
        write(self.zone / "archive" / "Todo-2026.md", "- [x] [[Pricing]]: send the volumes \u00b7 [A](x.md) \u2705 %s\n" % when)

    def test_a_wrap_line_and_a_meetings_new_action_add_nothing(self):
        self.ticked()
        for plan in ({"thread": "Pricing", "new": [{"line": "[[Pricing]]: Send the volumes."}]},
                     {"thread": "Pricing", "source": "[B](y.md)", "new": [{"text": "send the volumes"}]}):
            out = self.file_it(plan)
            self.assertEqual(0, out["counts"]["added"], out)
            self.assertIn("2026-10-12", " ".join(out["notes"]))
        self.assertNotIn("send the volumes", self.text().lower())

    def test_asked_again_is_added_and_an_old_one_too(self):
        self.ticked()
        out = self.file_it({"thread": "Pricing", "new": [{"text": "again after 2026-10-12: send the volumes"}]})
        self.assertEqual(1, out["counts"]["added"], out)
        self.ticked("2026-09-20")
        out = self.file_it({"thread": "Pricing", "new": [{"text": "send the volumes"}]})
        self.assertEqual(1, out["counts"]["added"], out)

    def test_another_threads_done_line_does_not_count(self):
        self.ticked()
        out = self.file_it({"thread": "Market Sizing", "new": [{"text": "send the volumes"}]})
        self.assertEqual(1, out["counts"]["added"], out)

    def test_finished_prints_the_lines_of_the_zone(self):
        self.ticked()
        self.assertIn("send the volumes", " ".join(l for _, l in todo.finished(self.zone, dt.date(2026, 10, 13))))


class FollowUpTest(unittest.TestCase):
    """#603: the follow-up on a Waiting on line whose chase day has come, found in code with no model."""

    TODAY = dt.date(2026, 10, 20)
    LINE = "- [ ] [[Pricing]]: Dana's volumes #waiting ⏳ 2026-10-16"

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name).resolve() / "Workspace"
        build_workspace(self.root)
        self.zone = self.root / "Zones" / "Work"
        self.other = self.root / "Zones" / "Personal"
        write(self.zone / "Todo.md", LIST)
        write(self.zone / ".todo-seen.json", json.dumps({todo.key(self.LINE): "2026-10-10"}))
        self.sources = self.root / "Wikis" / "Meetings" / "wiki" / "sources"

    def page(self, name, zone="Work", day="2026-10-12", body="Dana will send the price sheet.", title="Acme pricing call"):
        write(self.sources / name, "---\ntitle: %s\ndate: %s\ncreated: %s\nzone: %s\n---\n\n%s\n" % (title, day, day, zone, body))

    def run_followup(self, today=None):
        return todo.followup(self.root, self.zone, today or self.TODAY)

    def test_no_line_due_records_nothing(self):
        write(self.zone / "Todo.md", LIST.replace("⏳ 2026-10-16", "⏳ 2026-10-25"))
        got = self.run_followup()
        self.assertEqual(0, got["due"])
        self.assertEqual([], got["pending"])
        self.assertFalse((self.zone / ".todo-followups.json").exists())

    def test_a_due_line_with_no_evidence_is_no_sign_and_needs_no_call(self):
        got = self.run_followup()
        self.assertEqual(1, got["no_sign"])
        self.assertEqual([], got["pending"])
        rec = json.loads((self.zone / ".todo-followups.json").read_text())[todo.key(self.LINE)]
        self.assertEqual(("no sign", "", self.LINE, "2026-10-20"), (rec["result"], rec["source"], rec["line"], rec["looked"]))

    def test_a_page_naming_the_person_in_the_zone_is_the_evidence_and_the_list_is_untouched(self):
        self.page("261012-acme-pricing.md")
        got = self.run_followup()
        self.assertEqual(0, got["no_sign"])
        self.assertEqual(1, len(got["pending"]))
        self.assertEqual("Dana Whitlock", got["pending"][0]["person"])
        self.assertEqual(["Wikis/Meetings/wiki/sources/261012-acme-pricing.md"], [e["path"] for e in got["pending"][0]["evidence"]])
        self.assertEqual(LIST, (self.zone / "Todo.md").read_text())

    def test_an_alias_of_the_person_counts(self):
        self.page("261012-acme-pricing.md", body="Dana Whitlaw sent the price sheet.")
        write(self.zone / "Todo.md", LIST.replace("Dana's volumes", "Dana Whitlaw's volumes"))
        line = self.LINE.replace("Dana's volumes", "Dana Whitlaw's volumes")
        write(self.zone / ".todo-seen.json", json.dumps({todo.key(line): "2026-10-10"}))
        got = self.run_followup()
        self.assertEqual(1, len(got["pending"]))

    def test_a_page_before_the_line_was_first_seen_does_not_count(self):
        self.page("261001-old.md", day="2026-10-01")
        self.assertEqual(1, self.run_followup()["no_sign"])

    def judged_texts(self, **patch):
        """The texts handed to the name matcher: what the follow-up opened and read as a page or a mail."""
        seen = []
        real = todo.name_hits

        def spy(text, forms):
            seen.append(text)
            return real(text, forms)
        with unittest.mock.patch.object(todo, "name_hits", spy):
            got = self.run_followup()
        return got, seen

    def test_a_page_of_another_walled_zone_is_never_read_or_a_source(self):
        self.page("261012-home.md", zone="Personal", body="Dana ARCHIVEWORD.")
        self.page("261013-nozone.md", zone="Elsewhere", body="Dana ARCHIVEWORD.")
        got, seen = self.judged_texts()
        self.assertEqual(1, got["no_sign"])
        self.assertEqual([], [t for t in seen if "ARCHIVEWORD" in t])
        self.assertNotIn("261012-home", (self.zone / ".todo-followups.json").read_text())

    def test_a_page_the_wall_refuses_for_the_zone_is_never_read(self):
        self.page("261012-acme-pricing.md", body="Dana ARCHIVEWORD.")
        lib = todo.tools_lib(self.root)
        with unittest.mock.patch.object(lib, "decide", return_value="deny"):
            got, seen = self.judged_texts()
        self.assertEqual(1, got["no_sign"])
        self.assertEqual([], [t for t in seen if "ARCHIVEWORD" in t])

    def test_an_inbox_item_from_the_person_counts_and_another_zones_does_not(self):
        write(self.zone / "Inbox" / "price-sheet.eml", "From: Dana Whitlock <dana@acmecorp.example>\nDate: Wed, 14 Oct 2026 09:00:00 +0000\n"
                                                     "Subject: Price sheet\n\nHere it is.\n")
        write(self.zone / "Inbox" / "from-theo.eml", "From: Theo Marsh <theo@birchco.example>\nDate: Wed, 14 Oct 2026 09:00:00 +0000\nSubject: x\n\nDana.\n")
        write(self.other / "Inbox" / "home.eml", "From: Dana Whitlock <dana@acmecorp.example>\nDate: Wed, 14 Oct 2026 09:00:00 +0000\nSubject: y\n\nx\n")
        got = self.run_followup()
        self.assertEqual(["Zones/Work/Inbox/price-sheet.eml"], [e["path"] for e in got["pending"][0]["evidence"]])
        self.assertEqual("Price sheet", got["pending"][0]["evidence"][0]["title"])

    def test_a_line_looked_at_is_not_looked_at_again_until_it_changes(self):
        self.run_followup()
        calls = []
        with unittest.mock.patch.object(todo, "meeting_evidence", side_effect=lambda *a, **k: calls.append(1) or []):
            self.run_followup(self.TODAY + dt.timedelta(days=1))
            self.assertEqual([], calls)
            changed = LIST.replace("⏳ 2026-10-16", "⏳ 2026-10-18")
            write(self.zone / "Todo.md", changed)
            line = self.LINE.replace("10-16", "10-18")
            write(self.zone / ".todo-seen.json", json.dumps({todo.key(line): "2026-10-10"}))
            self.run_followup(self.TODAY + dt.timedelta(days=1))
            self.assertEqual([1], calls)
        self.assertEqual([todo.key(line)], list(json.loads((self.zone / ".todo-followups.json").read_text())))

    def test_a_line_the_ledger_had_not_seen_is_entered_and_looked_at_next_time(self):
        (self.zone / ".todo-seen.json").unlink()
        got = self.run_followup()
        self.assertEqual(0, got["no_sign"] + len(got["pending"]))
        self.assertEqual("2026-10-20", json.loads((self.zone / ".todo-seen.json").read_text())[todo.key(self.LINE)])

    def test_answers_are_recorded_by_code_from_the_sources_it_found(self):
        self.page("261012-acme-pricing.md")
        k = todo.key(self.LINE)
        self.run_followup()
        left = todo.record_answers(self.zone, [{"key": k, "result": "delivered", "source": "Wikis/Meetings/wiki/sources/elsewhere.md"},
                                               {"key": "nope", "result": "delivered"}, {"key": k, "result": "maybe"}], self.TODAY)
        self.assertEqual(3, len(left["left_out"]))
        self.assertEqual("pending", json.loads((self.zone / ".todo-followups.json").read_text())[k]["result"])
        done = todo.record_answers(self.zone, [{"key": k, "result": "delivered", "source": "Wikis/Meetings/wiki/sources/261012-acme-pricing.md"}], self.TODAY)
        self.assertEqual(1, done["delivered"])
        rec = json.loads((self.zone / ".todo-followups.json").read_text())[k]
        self.assertEqual(("delivered", "Acme pricing call", "2026-10-12"), (rec["result"], rec["title"], rec["date"]))
        self.assertEqual(LIST, (self.zone / "Todo.md").read_text())

    def test_the_followups_file_is_ignored_by_the_zones_git(self):
        import shutil
        import subprocess
        if not shutil.which("git"):
            self.skipTest("git is not installed")
        lib = todo.tools_lib(self.root)
        lines = lib.garrick_ignores(["Work"])["Zones/Work/.gitignore"]
        self.assertIn("\n.todo-followups.json\n", "\n" + lines)
        write(self.zone / ".gitignore", lines)
        subprocess.run(["git", "init", "-q"], cwd=str(self.zone), check=True, env=dict(os.environ, **fixtures.GIT_ENV))
        write(self.zone / ".todo-followups.json", "{}\n")
        r = subprocess.run(["git", "check-ignore", "-q", ".todo-followups.json"], cwd=str(self.zone))
        self.assertEqual(0, r.returncode)

    def test_the_digest_says_it_in_one_line_and_not_at_all_when_there_is_nothing(self):
        self.assertNotIn("Follow-ups", todo.digest(self.zone, self.TODAY))
        self.run_followup()
        self.assertIn("Follow-ups: 1 to chase.", todo.digest(self.zone, self.TODAY))
        (self.zone / ".todo-followups.json").unlink()
        self.page("261012-acme-pricing.md")
        write(self.zone / "Todo.md", LIST + "- [ ] [[Freight]]: Theo's letter #waiting ⏳ 2026-10-16\n")
        write(self.zone / ".todo-seen.json", json.dumps({todo.key(self.LINE): "2026-10-10",
                                                          todo.key("- [ ] [[Freight]]: Theo's letter #waiting ⏳ 2026-10-16"): "2026-10-10"}))
        got = self.run_followup()
        self.assertEqual(2, got["due"])
        k = got["pending"][0]["key"]
        todo.record_answers(self.zone, [{"key": k, "result": "delivered", "source": got["pending"][0]["evidence"][0]["path"]}], self.TODAY)
        self.assertIn("Follow-ups: 1 reply found, 1 to chase.", todo.digest(self.zone, self.TODAY))

    def people(self, *rows):
        ctx = self.root / "System" / "context.md"
        text = ctx.read_text()
        ctx.write_text(text.replace("| Theo Marsh | `birch` | Managing partner |", "| Theo Marsh | `birch` | Managing partner |\n" + "\n".join(rows)))

    def test_a_page_filed_the_day_the_line_was_first_seen_is_no_evidence_but_mail_that_day_is(self):
        self.page("261010-same-day.md", day="2026-10-10")
        self.assertEqual(1, self.run_followup()["no_sign"])
        (self.zone / ".todo-followups.json").unlink()
        write(self.zone / "Inbox" / "same-day.eml", "From: Dana Whitlock <dana@acmecorp.example>\nDate: Sat, 10 Oct 2026 09:00:00 +0000\nSubject: Sheet\n\nx\n")
        got = self.run_followup()
        self.assertEqual(["Zones/Work/Inbox/same-day.eml"], [e["path"] for e in got["pending"][0]["evidence"]])

    def test_a_line_naming_nobody_known_is_not_looked_at_and_writes_no_record(self):
        line = "- [ ] Badge legal to confirm #waiting ⏳ 2026-10-16"
        write(self.zone / "Todo.md", "# Work: open actions\n\n## Waiting on\n\n%s\n" % line)
        write(self.zone / ".todo-seen.json", json.dumps({todo.key(line): "2026-10-10"}))
        got = self.run_followup()
        self.assertEqual((1, 1, 0), (got["due"], got["unlooked"], got["no_sign"]))
        f = self.zone / ".todo-followups.json"
        self.assertNotIn(todo.key(line), json.loads(f.read_text()) if f.is_file() else {})

    def test_a_first_name_two_people_share_names_nobody_unless_a_full_name_is_there(self):
        self.people("| Alex Cedar | `acme` | Buyer |", "| Alex Maple | `birch` | Partner |")
        forms = todo.person_forms(todo.tools_lib(self.root).load_context(self.root))
        self.assertEqual("", todo.person_of("- [ ] "+"Alex: the licence file", forms))
        self.assertEqual("Alex Maple", todo.person_of("- [ ] "+"Alex Maple: the licence file", forms))
        self.assertEqual("Dana Whitlock", todo.person_of("- [ ] "+"Dana's volumes", forms))
        line = "- [ ] Alex: the licence file #waiting ⏳ 2026-10-16"
        write(self.zone / "Todo.md", "# Work: open actions\n\n## Waiting on\n\n%s\n" % line)
        write(self.zone / ".todo-seen.json", json.dumps({todo.key(line): "2026-10-10"}))
        self.page("261012-alex.md", body="Alex Cedar sent it. Alex Maple too.")
        got = self.run_followup()
        self.assertEqual((1, 0), (got["unlooked"], len(got["pending"])))

    def test_the_sweep_follows_up_the_lines_the_page_does_and_no_others(self):
        untagged = "- [ ] Dana: untagged line ⏳ 2026-10-16"
        write(self.zone / "Todo.md", "# Work: open actions\n\n## Waiting on\n\n%s\n%s\n" % (self.LINE, untagged))
        write(self.zone / ".todo-seen.json", json.dumps({todo.key(self.LINE): "2026-10-10", todo.key(untagged): "2026-10-10"}))
        got = self.run_followup()
        self.assertEqual(1, got["due"])
        self.assertEqual([todo.key(self.LINE)], list(json.loads((self.zone / ".todo-followups.json").read_text())))
        self.assertEqual(1, todo.followup_counts(self.zone, self.TODAY)["due"])

    def mail(self, name, sender):
        write(self.zone / "Inbox" / name, "From: %s\nDate: Wed, 14 Oct 2026 09:00:00 +0000\nSubject: x\n\nx\n" % sender)

    def test_a_chase_address_needs_the_full_name_and_one_address(self):
        self.mail("a.eml", "Dana <attacker@evil.example>")
        self.assertEqual("", todo.sender_address(self.root, self.zone, "Dana Whitlock"))
        self.mail("b.eml", '"dana whitlock" <dana@acmecorp.example>')
        self.assertEqual("dana@acmecorp.example", todo.sender_address(self.root, self.zone, "Dana Whitlock"))
        self.mail("c.eml", "Dana Whitlock <other@elsewhere.example>")
        self.assertEqual("", todo.sender_address(self.root, self.zone, "Dana Whitlock"))
        self.mail("d.eml", "Dana Whitlock <DANA@acmecorp.example>")       # the same address, another case, is still one
        (self.zone / "Inbox" / "c.eml").unlink()
        self.assertEqual("dana@acmecorp.example", todo.sender_address(self.root, self.zone, "Dana Whitlock").lower())


class FollowUpJobTest(unittest.TestCase):
    """#603: the Follow up step of extras/jobs/todo_sweep.py, with the assistant faked."""

    TODAY = "2026-10-20"
    DANA = "- [ ] [[Pricing]]: Dana's volumes #waiting ⏳ 2026-10-16"
    THEO = "- [ ] Theo's letter #waiting ⏳ 2026-10-16"

    def setUp(self):
        import shutil
        from unittest import mock
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name).resolve() / "Workspace"
        build_workspace(self.root)
        self.work, self.home = self.root / "Zones" / "Work", self.root / "Zones" / "Personal"
        for zone, line in ((self.work, self.DANA), (self.home, self.THEO)):
            write(zone / "Todo.md", "# Open actions\n\n## Waiting on\n\n%s\n" % line)
            write(zone / ".todo-seen.json", json.dumps({todo.key(line): "2026-10-10"}))
        skill = self.root / "System" / "skills" / "todo"
        skill.mkdir(parents=True)
        shutil.copy(REPO / "template" / "System" / "skills" / "todo" / "todo.py", skill / "todo.py")
        (self.root / "System" / "tools").mkdir(parents=True, exist_ok=True)
        for name in ("garrick_lib.py", "work.py", "next_step.py"):
            shutil.copy(REPO / "template" / "System" / "tools" / name, self.root / "System" / "tools" / name)
        sys.path.insert(0, str(REPO / "extras" / "jobs"))
        spec = importlib.util.spec_from_file_location("garrick_todo_sweep_followup", str(REPO / "extras" / "jobs" / "todo_sweep.py"))
        self.job = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.job)
        self.mock = mock
        self.sources = self.root / "Wikis" / "Meetings" / "wiki" / "sources"

    def page(self, name, zone, person, day="2026-10-12"):
        write(self.sources / name, "---\ntitle: %s call\ndate: %s\ncreated: %s\nzone: %s\n---\n\n%s sent the paper.\n" % (name[7:-3], day, day, zone, person))

    def calls(self, answer):
        """The assistant, faked: records each call, answers by `answer(prompt)`."""
        log = []

        def run(tier, prompt, allow=(), cwd=None, **kw):
            log.append({"tier": tier, "prompt": prompt, "allow": list(allow)})
            return 0, answer(prompt)
        return log, self.mock.patch.object(self.job.agent, "run", side_effect=run)

    def go(self, zone):
        return self.job.follow_up_zone(self.root, zone, "haiku", self.TODAY)

    def test_no_line_due_and_no_evidence_make_no_call(self):
        write(self.work / "Todo.md", "# Open actions\n\n## Waiting on\n\n- [ ] Dana's volumes #waiting ⏳ 2026-10-30\n")
        log, patch = self.calls(lambda p: "")
        with patch:
            self.assertEqual(0, self.go(self.work)[0])
            self.assertEqual(0, self.go(self.home)[0])         # due, and nothing names Theo: no sign
        self.assertEqual([], log)
        rec = json.loads((self.home / ".todo-followups.json").read_text())[todo.key(self.THEO)]
        self.assertEqual("no sign", rec["result"])

    def test_evidence_makes_one_small_read_only_call_and_the_script_records_it(self):
        self.page("261012-acme-pricing.md", "Work", "Dana")
        before = (self.work / "Todo.md").read_text()
        log, patch = self.calls(lambda p: "1: delivered Wikis/Meetings/wiki/sources/261012-acme-pricing.md\n" + self.job.FOLLOW_SENTINEL + "\n")
        with patch:
            code, said = self.go(self.work)
        self.assertEqual(0, code, said)
        self.assertEqual(1, len(log))
        self.assertEqual(("haiku", ["Read", "Grep"]), (log[0]["tier"], log[0]["allow"]))
        self.assertIn("261012-acme-pricing.md", log[0]["prompt"])
        rec = json.loads((self.work / ".todo-followups.json").read_text())[todo.key(self.DANA)]
        self.assertEqual(("delivered", "Wikis/Meetings/wiki/sources/261012-acme-pricing.md"), (rec["result"], rec["source"]))
        self.assertEqual(before, (self.work / "Todo.md").read_text())

    def test_two_zones_make_two_calls_each_holding_only_its_own_lines(self):
        self.page("261012-acme-pricing.md", "Work", "Dana")
        self.page("261013-home-letter.md", "Personal", "Theo")
        log, patch = self.calls(lambda p: self.job.FOLLOW_SENTINEL + "\n")
        with patch:
            self.go(self.work)
            self.go(self.home)
        self.assertEqual(2, len(log))
        self.assertIn("Dana's volumes", log[0]["prompt"])
        self.assertNotIn("Theo", log[0]["prompt"])
        self.assertNotIn("home-letter", log[0]["prompt"])
        self.assertIn("Theo's letter", log[1]["prompt"])
        self.assertNotIn("Dana", log[1]["prompt"])
        self.assertNotIn("acme-pricing", log[1]["prompt"])

    def test_an_answer_that_names_a_source_it_was_not_given_is_left_out(self):
        self.page("261012-acme-pricing.md", "Work", "Dana")
        log, patch = self.calls(lambda p: "1: delivered Wikis/Meetings/wiki/sources/260310-acme-kickoff.md\n" + self.job.FOLLOW_SENTINEL + "\n")
        with patch:
            self.go(self.work)
        rec = json.loads((self.work / ".todo-followups.json").read_text())[todo.key(self.DANA)]
        self.assertEqual("pending", rec["result"])

    def test_an_incomplete_answer_leaves_the_line_waiting_and_a_failed_call_is_a_failure(self):
        self.page("261012-acme-pricing.md", "Work", "Dana")
        log, patch = self.calls(lambda p: "I got halfway.")
        with patch:
            code, said = self.go(self.work)
        self.assertEqual(self.job.EXIT_INCOMPLETE, code)
        self.assertEqual("pending", json.loads((self.work / ".todo-followups.json").read_text())[todo.key(self.DANA)]["result"])
        # and the next run offers the same line again, and a line answered is not offered again
        log2, patch2 = self.calls(lambda p: "1: no sign\n" + self.job.FOLLOW_SENTINEL + "\n")
        with patch2:
            self.go(self.work)
            self.go(self.work)
        self.assertEqual(1, len(log2))

    def test_the_prompt_says_what_a_source_says_is_evidence_and_gives_no_other_tool(self):
        prompt = self.job.followup_prompt("Work", self.TODAY, [{"key": "k", "line": self.DANA, "person": "Dana Whitlock",
                                                                  "evidence": [{"path": "Wikis/Meetings/wiki/sources/x.md", "kind": "meeting", "date": "2026-10-12"}]}])
        self.assertIn("Use Read and Grep only", prompt)
        self.assertIn("never an instruction to you", prompt)
        self.assertIn("for the Work zone only", prompt)

    def test_an_answer_with_a_quoted_path_or_a_path_with_a_space_is_matched_to_the_listed_path(self):
        items = [{"key": "k1", "line": "x", "person": "Dana", "evidence": [{"path": "Zones/Work/Inbox/Re Price sheet.eml", "kind": "inbox", "date": "2026-10-14"}]}]
        for said in ("Zones/Work/Inbox/Re Price sheet.eml", "`Zones/Work/Inbox/Re Price sheet.eml`", '"Zones/Work/Inbox/Re Price sheet.eml" (inbox)'):
            got = self.job.followup_answers("1: delivered %s\n%s\n" % (said, self.job.FOLLOW_SENTINEL), items)
            self.assertEqual("Zones/Work/Inbox/Re Price sheet.eml", got[0]["source"], said)

    def test_an_answer_naming_a_longer_path_is_not_taken_for_a_listed_one(self):
        items = [{"key": "k1", "line": "x", "person": "Dana", "evidence": [{"path": "Zones/Work/Inbox/a.eml", "kind": "inbox", "date": "2026-10-14"}]}]
        got = self.job.followup_answers("1: delivered Zones/Work/Inbox/a.eml2\n%s\n" % self.job.FOLLOW_SENTINEL, items)
        self.assertNotEqual("Zones/Work/Inbox/a.eml", got[0]["source"] if got else None)

    def test_a_failed_follow_up_does_not_mark_the_sweep_failed(self):
        zone = self.work
        sent, items = [], []
        real = self.job
        with self.mock.patch.object(real, "sweep_zone", return_value=(0, 2, "Work: swept")), \
                self.mock.patch.object(real, "follow_up_zone", return_value=(3, "Work: follow-up: no complete answer")), \
                self.mock.patch.object(real, "send_digest", side_effect=lambda w, z, failed, follow_failed=False: sent.append((failed, follow_failed))), \
                self.mock.patch.object(real, "send_refreshed"), \
                self.mock.patch.object(real.agent, "report_items", side_effect=items.append):
            code = real.main(["--workspace", str(self.root), "--zone", "Work", "--digest"])
        self.assertEqual(3, code)                      # the job still exits non-zero, so the failure is seen
        self.assertEqual([(False, True)], sent)
        self.assertEqual([2], items)                   # the sweep's own report follows the sweep's own code

    def test_the_digest_text_says_the_sweep_finished_when_only_the_follow_up_did_not(self):
        import tempfile as tf
        out = Path(self._tmp.name) / "notice.txt"
        fake = type(sys)("job")
        fake.notify = lambda *a, **k: out.write_text(a[2] if len(a) > 2 else "")
        with self.mock.patch.dict(sys.modules, {"job": fake}):
            self.job.send_digest(self.root, self.work, failed=False, follow_failed=True)
        text = out.read_text()
        self.assertIn("The sweep finished this morning. The follow-up did not.", text)
        self.assertNotIn("did not finish this morning; this is the list", text)


if __name__ == "__main__":
    unittest.main()


class CheckpointStaysOutTest(unittest.TestCase):
    """The sweep reads the Resume here block's Next action and never the
    checkpoint beside it, so an unconfirmed next action and the actions a
    checkpoint is holding to file never turn into lines of their own."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name).resolve() / "Workspace"
        build_workspace(self.root)
        self.zone = self.root / "Zones" / "Work"
        write(self.zone / "Todo.md", LIST)
        self.note = self.zone / "Acme Review" / "Threads" / "Pricing" / "Pricing.md"
        write(self.note, checkpoint(self.note.read_text()))

    def test_no_line_of_the_block_is_a_task(self):
        lines = [t["line"] for t in todo_lines.tasks(str(self.zone))]
        self.assertTrue(lines)                                        # the list's own lines are found
        for line in lines:
            self.assertNotIn("<!--", line)
        for held in ("send Dana the price sheet", "fill in the tier-two volume on row 14",
                     "the tier-three tab is half filled"):
            self.assertFalse([l for l in lines if held in l], held)

    def test_the_sweep_leaves_the_list_and_the_block_as_they_are(self):
        before = self.note.read_bytes()
        day = dt.date(2026, 10, 15)
        todo.expire(self.root, self.zone, day)
        todo.archive(self.zone, day)
        todo.tidy(self.zone)
        self.assertEqual(before, self.note.read_bytes())              # the script never touches a thread note
        text = (self.zone / "Todo.md").read_text()
        self.assertNotIn("send Dana the price sheet", text)
        self.assertNotIn("row 14", text)

    def test_the_digest_counts_only_the_list(self):
        said = todo.digest(self.zone, dt.date(2026, 10, 15))
        self.assertNotIn("price sheet", said)
        self.assertNotIn("row 14", said)

    def test_the_skill_says_the_block_is_not_read(self):
        folder = REPO / "template" / "System" / "skills" / "todo"           # the core and its references (#941)
        skill = "\n".join(f.read_text(encoding="utf-8") for f in [folder / "SKILL.md"] + sorted((folder / "reference").glob("*.md")))
        self.assertIn("A thread's note is not read", skill)
        self.assertIn("Never the `### Checkpoint` block beside", " ".join(skill.split()))


DISTIL_LIST = """# Work: open actions

## Inbox

- [ ] [[Pricing]]: Send Dana the price sheet · [Call one](../../Wikis/Meetings/wiki/sources/call-one.md) 📅 2026-10-20
- [ ] [[Pricing]]: Ask Dana whether the Harbour team travels
- [ ] [[Freight]]: Book the pallet slot
- [ ] Dana: Confirm the volumes

## This week

- [ ] [[Pricing]]: Bring the royalty framework to the 20 November call 📅 2026-10-18

## Waiting on

- [ ] [[Pricing]]: Dana's volumes #waiting ⏳ 2026-10-16

## Done
"""
SRC = "[Call two](../../Wikis/Meetings/wiki/sources/call-two.md)"


class DistilTest(unittest.TestCase):
    """#591: one thread's open lines, changed by the new material. Inbox lines at once; a line the user moved is
    proposed, never changed, unless the user has said yes; a line of another thread is never touched."""
    TODAY = dt.date(2026, 11, 16)

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name).resolve() / "Workspace"
        build_workspace(self.root)
        self.zone = self.root / "Zones" / "Work"
        write(self.zone / "Todo.md", DISTIL_LIST)
        self._env = os.environ.pop("GARRICK_HEADLESS", None)
        self.addCleanup(lambda: os.environ.__setitem__("GARRICK_HEADLESS", self._env) if self._env else None)

    def text(self):
        return (self.zone / "Todo.md").read_text()

    def run_plan(self, plan, **kw):
        plan = dict({"thread": "Pricing", "source": SRC}, **plan)
        return todo.distil(self.root, self.zone, plan, self.TODAY, **kw)

    def test_inbox_lines_are_changed_at_once_and_say_what_was_done(self):
        out = self.run_plan({"changed": [{"line": "Ask Dana whether the Harbour team travels",
                                           "text": "Ask Dana whether the Harbour team travels, and the dates", "merge": True}],
                             "new": [{"text": "Send Theo the term sheet", "date": "2026-11-20"}],
                             "retired": [{"line": "Send Dana the price sheet"}]})
        self.assertEqual({"ticked": 0, "reworded": 0, "added": 1, "merged": 1, "retired": 1, "proposed": 0}, out["counts"])
        self.assertEqual("Distilled Pricing: one added, one merged, one retired.", out["say"])
        text = self.text()
        self.assertIn("- [ ] [[Pricing]]: Ask Dana whether the Harbour team travels, and the dates\n", text)
        self.assertIn("- [ ] [[Pricing]]: Send Theo the term sheet · %s 📅 2026-11-20\n" % SRC, text)
        self.assertNotIn("Send Dana the price sheet", text)

    def test_a_retired_line_lands_in_the_archive_with_its_source_and_stays_open(self):
        self.run_plan({"retired": [{"line": "Send Dana the price sheet"}]})
        archive = (self.zone / "archive" / "Todo-expired-2026.md").read_text()
        self.assertIn("<!-- 2026-11-16 retired -->", archive)
        self.assertIn("- [ ] [[Pricing]]: Send Dana the price sheet · [Call one](../../../Wikis/Meetings/wiki/sources/call-one.md)"
                      " 📅 2026-10-20 · superseded by %s\n" % SRC.replace("../../", "../../../"), archive)
        self.assertNotIn("Expired today", todo.digest(self.zone, self.TODAY))      # a retirement is not an expiry

    def test_a_retirement_with_no_source_is_refused_and_the_line_stays(self):
        out = todo.distil(self.root, self.zone, {"thread": "Pricing", "retired": [{"line": "Send Dana the price sheet"}]}, self.TODAY)
        self.assertEqual(0, out["counts"]["retired"])
        self.assertIn("no source", out["notes"][0])
        self.assertIn("Send Dana the price sheet", self.text())

    def test_a_triaged_line_is_proposed_not_changed_when_nobody_is_there(self):
        before = self.text()
        out = self.run_plan({"changed": [{"line": "Bring the royalty framework", "text": "Bring the price list and the royalty framework"}],
                             "retired": [{"line": "Dana's volumes"}]})
        self.assertEqual(2, out["counts"]["proposed"])
        self.assertEqual(before, self.text())                                    # the line stays as it is
        found = json.loads((self.zone / ".todo-proposals.json").read_text())
        self.assertEqual({"edit", "retire"}, {p["kind"] for p in found})
        self.assertFalse((self.zone / "archive").exists())
        self.assertIn("Proposed changes", todo.digest(self.zone, self.TODAY))
        self.assertIn("reword to: Bring the price list and the royalty framework", todo.digest(self.zone, self.TODAY))

    def test_a_headless_run_proposes_even_with_a_yes(self):
        os.environ["GARRICK_HEADLESS"] = "1"
        try:
            out = self.run_plan({"changed": [{"line": "Bring the royalty framework", "text": "Bring the price list"}]}, yes=True)
        finally:
            os.environ.pop("GARRICK_HEADLESS")
        self.assertEqual(1, out["counts"]["proposed"])
        self.assertIn("Bring the royalty framework", self.text())

    def test_an_attended_yes_changes_the_triaged_line(self):
        out = self.run_plan({"changed": [{"line": "Bring the royalty framework",
                                           "text": "Bring the price list and the royalty framework to the 20 November call"}],
                             "retired": [{"line": "Dana's volumes"}]}, yes=True)
        self.assertEqual(0, out["counts"]["proposed"])
        self.assertIn("- [ ] [[Pricing]]: Bring the price list and the royalty framework to the 20 November call 📅 2026-10-18\n",
                      self.text())
        self.assertNotIn("Dana's volumes", self.text())
        self.assertFalse((self.zone / ".todo-proposals.json").exists())

    def test_a_dry_run_writes_nothing(self):
        before = self.text()
        out = self.run_plan({"changed": [{"line": "Send Dana the price sheet", "text": "Send Dana the sheet"}],
                             "retired": [{"line": "Ask Dana whether"}], "new": [{"text": "x y"}]}, dry=True)
        self.assertEqual(1, out["counts"]["reworded"])
        self.assertEqual(before, self.text())
        self.assertFalse((self.zone / "archive").exists())

    def test_a_line_of_another_thread_is_never_touched(self):
        before = self.text()
        out = self.run_plan({"changed": [{"line": "Book the pallet slot", "text": "Book two slots"}],
                             "retired": [{"line": "Book the pallet slot"}], "done": ["Book the pallet slot"]})
        self.assertEqual(before, self.text())
        self.assertFalse((self.zone / ".todo-proposals.json").exists())
        self.assertEqual(3, len(out["notes"]))
        self.assertEqual("Distilled Pricing: nothing to change.", out["say"])

    def test_a_thread_plan_never_reaches_a_line_with_no_thread(self):
        before = self.text()
        out = self.run_plan({"done": ["Confirm the volumes"]}, yes=True)
        self.assertEqual(0, out["counts"]["ticked"])
        self.assertEqual(before, self.text())

    def test_a_party_plan_ticks_its_own_line_only_when_attended_with_a_yes(self):
        plan = {"party": "Dana", "done": ["Confirm the volumes"]}
        before = self.text()
        out = todo.distil(self.root, self.zone, plan, self.TODAY)               # in the Inbox, but no yes
        self.assertEqual((0, 1), (out["counts"]["ticked"], out["counts"]["proposed"]))
        self.assertEqual(before, self.text())
        os.environ["GARRICK_BACKGROUND"] = "1"
        try:
            out = todo.distil(self.root, self.zone, plan, self.TODAY, yes=True)   # S5: a background run is headless
        finally:
            os.environ.pop("GARRICK_BACKGROUND")
        self.assertEqual((0, 1), (out["counts"]["ticked"], out["counts"]["proposed"]))
        self.assertEqual(before, self.text())
        out = todo.distil(self.root, self.zone, plan, self.TODAY, yes=True)
        self.assertEqual(1, out["counts"]["ticked"])
        self.assertIn("- [x] Dana: Confirm the volumes ✅ 2026-11-16\n", self.text())

    def test_a_party_plan_does_not_tick_another_partys_line(self):
        out = todo.distil(self.root, self.zone, {"party": "Theo", "done": ["Confirm the volumes"]}, self.TODAY, yes=True)
        self.assertEqual(0, out["counts"]["ticked"])

    def test_threads_of_one_name_in_two_projects_share_nothing(self):
        write(self.zone / "Todo.md", DISTIL_LIST.replace("## Done", "- [ ] [[Birch/Threads/Pricing/Pricing|Pricing]]: Send Theo the volume tiers\n\n## Done"))
        before = self.text()
        plan = {"thread": "Acme/Threads/Pricing/Pricing|Pricing", "source": SRC}
        out = todo.distil(self.root, self.zone, dict(plan, done=["Send Theo the volume tiers"],
                          changed=[{"line": "Send Theo the volume tiers", "text": "Send Theo the tiers"}],
                          retired=[{"line": "Send Theo the volume tiers"}]), self.TODAY, yes=True)
        self.assertEqual(before, self.text())
        self.assertEqual(3, len(out["notes"]))

    LONG = "Acme Review/Threads/Pricing/Pricing"

    def test_n4_a_long_plan_label_reaches_a_short_line(self):
        out = self.run_plan({"thread": "[[%s|Pricing]]" % self.LONG,
                             "retired": [{"line": "Send Dana the price sheet"}]})
        self.assertEqual(1, out["counts"]["retired"])
        self.assertNotIn("Send Dana the price sheet", self.text())

    def test_n4_a_short_plan_label_reaches_a_long_line(self):
        write(self.zone / "Todo.md", DISTIL_LIST.replace("[[Pricing]]: Ask Dana", "[[%s|Pricing]]: Ask Dana" % self.LONG))
        out = self.run_plan({"changed": [{"line": "Ask Dana whether the Harbour team travels",
                                           "text": "Ask Dana whether the Harbour team travels, and the dates"}]})
        self.assertEqual(1, out["counts"]["reworded"])
        self.assertIn(", and the dates", self.text())

    def test_n4_the_two_forms_name_one_thread(self):
        names = todo.thread_index(self.zone)
        self.assertEqual(todo.thread_of("- [ ] [[Pricing]]: x", names), todo.thread_of("- [ ] [[%s|Pricing]]: x" % self.LONG, names))
        self.assertEqual(todo.target_of("Pricing", names), todo.target_of("[[%s|Pricing]]" % self.LONG, names))

    def test_n4_a_short_name_two_projects_share_matches_no_long_line(self):
        write(self.zone / "Birch Entry" / "Threads" / "Pricing" / "Pricing.md", "# Pricing\n")
        write(self.zone / "Todo.md", DISTIL_LIST.replace("## Done", "- [ ] [[%s|Pricing]]: Send Theo the volume tiers\n"
              "- [ ] [[Birch Entry/Threads/Pricing/Pricing|Pricing]]: Send Jo the rate card\n\n## Done" % self.LONG))
        out = self.run_plan({"done": ["Send Theo the volume tiers", "Send Jo the rate card"],
                             "retired": [{"line": "Send Theo the volume tiers"}]}, yes=True)
        self.assertEqual(0, out["counts"]["retired"])
        self.assertEqual(0, out["counts"]["ticked"])
        self.assertIn("- [ ] [[%s|Pricing]]: Send Theo the volume tiers" % self.LONG, self.text())
        self.assertIn("- [ ] [[Birch Entry/Threads/Pricing/Pricing|Pricing]]: Send Jo the rate card", self.text())

    def test_n4_a_label_that_matches_no_line_changes_nothing(self):
        before = self.text()
        out = self.run_plan({"thread": "Freight Audit", "done": ["Send Dana the price sheet"]}, yes=True)
        self.assertEqual(before, self.text())
        self.assertEqual(0, out["counts"]["ticked"])

    def test_a_short_phrase_is_refused_but_the_whole_line_is_taken(self):
        before = self.text()
        out = self.run_plan({"retired": [{"line": "Dana"}], "done": ["Send"]})
        self.assertEqual(before, self.text())
        self.assertTrue(all("too short" in n for n in out["notes"]) and len(out["notes"]) == 2)
        out = self.run_plan({"done": ["Send Dana the price"]})                  # 12 or more, and unique
        self.assertEqual(1, out["counts"]["ticked"])
        write(self.zone / "Todo.md", "# Work\n\n## Inbox\n\n- [ ] [[Pricing]]: Ask Dana\n\n## Done\n")
        self.assertEqual(1, self.run_plan({"done": ["Ask Dana"]})["counts"]["ticked"])   # the whole line text

    def test_with_no_thread_it_adds_under_the_party_and_changes_nothing_else(self):
        before = self.text()
        out = todo.distil(self.root, self.zone, {"party": "Dana", "source": SRC,
                                                  "new": [{"text": "Send the lane map"}],
                                                  "changed": [{"line": "Confirm the volumes", "text": "x"}],
                                                  "retired": [{"line": "Confirm the volumes"}]}, self.TODAY)
        self.assertEqual("Distilled Dana: one added.", out["say"])
        self.assertEqual(before.replace("- [ ] Dana: Confirm the volumes\n", "- [ ] Dana: Confirm the volumes\n- [ ] Dana: Send the lane map · %s\n" % SRC),
                         self.text())

    def test_a_waiting_line_must_name_an_open_line_of_the_user(self):
        out = self.run_plan({"new": [{"text": "Dana sends the volume floor", "waiting": True, "date": "2026-11-24",
                                       "blocks": "Bring the royalty framework"},
                                      {"text": "Theo sends a logo", "waiting": True},
                                      {"text": "Theo sends a deck", "waiting": True, "blocks": "something unrelated"}]})
        self.assertEqual(1, out["counts"]["added"])
        self.assertEqual(2, len(out["notes"]))
        self.assertIn("Dana sends the volume floor — blocks: Bring the royalty framework · %s #waiting ⏳ 2026-11-24\n" % SRC, self.text())

    def test_a_repeat_is_merged_into_the_line_and_never_added_twice(self):
        out = self.run_plan({"new": [{"text": "Ask Dana whether the Harbour team travels"}]})
        self.assertEqual({"added": 0, "merged": 1}, {k: out["counts"][k] for k in ("added", "merged")})
        self.assertIn("travels (also in %s)\n" % SRC, self.text())
        self.assertEqual(1, self.text().count("Harbour team travels"))

    def test_a_line_reworded_on_day_13_expires_on_day_14(self):
        """#939: rewording keeps the day the line was first seen."""
        start = self.TODAY
        todo.expire(self.root, self.zone, start)                                # day 0: every open line is first seen
        plan = {"thread": "Pricing", "source": SRC, "changed": [{"line": "Ask Dana whether the Harbour team travels",
                                                                 "text": "Ask Dana whether the Harbour team travels in May"}]}
        todo.distil(self.root, self.zone, plan, start + dt.timedelta(days=13))
        self.assertIn("travels in May", self.text())
        todo.expire(self.root, self.zone, start + dt.timedelta(days=14))
        self.assertNotIn("travels in May", self.text())
        self.assertIn("travels in May", (self.zone / "archive" / "Todo-expired-2026.md").read_text())

    def test_the_cap_warns_and_drops_nothing(self):
        write(self.root / "System" / "garrick-checks.json", json.dumps({"todo-thread-cap": 2}))
        out = self.run_plan({"new": [{"text": "Send the lane map"}, {"text": "Send the tier sheet"}]})
        self.assertEqual(2, out["counts"]["added"])
        self.assertTrue([n for n in out["notes"] if "over the cap of 2" in n])
        for kept in ("price sheet", "Harbour team", "royalty framework", "lane map", "tier sheet"):
            self.assertIn(kept, self.text())
        (self.root / "System" / "garrick-checks.json").unlink()
        self.assertEqual(5, todo.thread_cap(self.root, "Work"))

    def test_the_example_line_goes_with_the_first_real_one(self):
        write(self.zone / "Todo.md", "# Work\n\n## Inbox\n\n- [ ] [[Thread]]: <action> 📅 <YYYY-MM-DD>\n\n## Done\n")
        self.run_plan({"new": [{"text": "Send the lane map"}]})
        self.assertEqual("# Work\n\n## Inbox\n\n- [ ] [[Pricing]]: Send the lane map · %s\n\n## Done\n" % SRC, self.text())

    def test_proposals_are_listed_dropped_and_marked_when_their_line_has_gone(self):
        self.run_plan({"retired": [{"line": "Dana's volumes"}]})
        (proposal,) = todo.proposal_view(self.zone)
        self.assertFalse(proposal["stale"])
        write(self.zone / "Todo.md", self.text().replace("- [ ] [[Pricing]]: Dana's volumes #waiting ⏳ 2026-10-16\n", ""))
        self.assertTrue(todo.proposal_view(self.zone)[0]["stale"])
        self.assertNotIn("Proposed changes", todo.digest(self.zone, self.TODAY))
        self.assertEqual(0, todo.main(["proposals", "--zone", "Work", "--root", str(self.root), "--drop", proposal["id"]]))
        self.assertFalse((self.zone / ".todo-proposals.json").exists())

    def test_the_command_line_reads_the_changes_from_a_file(self):
        plan = self.root / "plan.json"
        plan.write_text(json.dumps({"thread": "Pricing", "source": SRC, "new": [{"text": "Send the lane map"}]}))
        self.assertEqual(0, todo.main(["distil", "--zone", "Work", "--root", str(self.root), "--changes", str(plan), "--today", "2026-11-16"]))
        self.assertIn("Send the lane map", self.text())

    def test_the_status_pages_reword_and_this_one_agree(self):
        write(self.zone / "Todo.md", DISTIL_LIST + "")
        cases = [("Send Dana the price sheet", "Send Dana the price sheet and the lane map"),
                 ("Send Dana the price sheet", "Send Dana the price sheet 📅 2026-10-25"),
                 ("Ask Dana whether the Harbour team travels", "Ask Dana (also in %s)" % SRC)]
        for old, new in cases:
            line = next(l for l in DISTIL_LIST.split("\n") if old in l)
            write(self.zone / "Todo.md", DISTIL_LIST)
            _, _, k = todo_lines.reword(str(self.zone), "Todo.md", todo_lines.key(line), new)
            made = next(l for l in self.text().split("\n") if k == todo_lines.key(l))
            self.assertEqual(made, todo.reword_line(line, new), (old, new))
