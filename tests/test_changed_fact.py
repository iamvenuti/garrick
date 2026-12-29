"""`correct.py --changed`: a value that was right until a day, and is another since (daily-01110, D2, #760).

    cd tests && python3 -m unittest test_changed_fact
"""

from __future__ import annotations

import datetime
import io
import json
import sys
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.dont_write_bytecode = True

import test_memory_canary as canary  # noqa: E402  (its fixture: a workspace with real repositories, invented parties)
import check  # noqa: E402
import correct  # noqa: E402
import finding_kinds  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OLD, NEW, DAY, TODAY = "14 Mill Lane", "3 Birch Street", "2026-11-10", "2026-11-20"
FRONT = "---\ntitle: %s\ntype: %s\ndate: %s\nzone: Work\nparties: [acme]\nraw: \"[[raw/%s]]\"\n---\n\n# %s\n\nAcme sits at 14 Mill Lane.\n"
git, write = canary.git, canary.write


class Changing(canary.CorrectCase):
    """Acme moved from 14 Mill Lane to 3 Birch Street on 10 November 2026."""

    def setUp(self):
        super().setUp()
        root = self.root
        self.hub = self.work / "Acme Review" / "Acme Review.md"
        self.note = self.work / "Acme Review" / "Threads" / "Pricing" / "Pricing.md"
        self.home = "Zones/Work/Acme Review/Acme Review.md"
        self.put(self.hub, self.text(self.hub).rstrip("\n") + "\n\nThe office is at 14 Mill Lane.\n")
        self.put(self.note, self.text(self.note).rstrip("\n") + "\n\nMeet at 14 Mill Lane.\n\n---\n\n"
                 "**12 November 2026.** Parcel sent to 14 Mill Lane.\n\n"
                 "**10 November 2026.** Keys of 14 Mill Lane handed back.\n\n"
                 "**2 November 2026.** Visit planned at 14 Mill Lane.\n\nStill to 14 Mill Lane that week.\n")
        write(self.note.parent / "history" / "Pricing history 2026-Q3.md", "---\ntype: history\n---\n\n**1 August 2026.** Met at 14 Mill Lane.\n")
        todo = self.work / "Todo.md"
        self.put(todo, self.text(todo).replace("## Inbox\n", "## Inbox\n\n- [ ] [[Pricing]]: post the sheet to 14 Mill Lane 📅 2026-11-30\n"
                                                    "- [ ] [[Pricing]]: ring the bell at 14 Mill Lane\n", 1)
                 + "\n- [x] [[Pricing]]: post the form to 14 Mill Lane ✅ 2026-11-02\n")
        write(self.memory / "acme.md", "---\nsource: user\ncreated: 2026-10-14\n---\nAcme's office: 14 Mill Lane.\n")
        for slug, day in (("261014-before", "2026-10-14"), ("261110-onday", "2026-11-10"), ("261115-after", "2026-11-15")):
            write(self.meetings / "raw" / (slug + ".md"), "Dana: we are at 14 Mill Lane.\n")
            write(self.meetings / "wiki" / "sources" / (slug + ".md"), FRONT % (slug, "meeting", day, slug, slug))
        write(self.meetings / "wiki" / "sources" / "undated.md", "---\ntitle: Undated\ntype: note\n---\n\nAcme sits at 14 Mill Lane.\n")
        for repo in (self.work, root / "Wikis"):
            git(repo, "add", "-A")
            git(repo, "-c", "commit.gpgsign=false", "commit", "-q", "--no-verify", "-m", "the office")

    text = staticmethod(lambda p: p.read_text(encoding="utf-8"))
    put = staticmethod(lambda p, t: p.write_text(t, encoding="utf-8"))

    def page(self, slug):
        return self.text(self.meetings / "wiki" / "sources" / (slug + ".md"))

    def plan(self, **k):
        k = {"date": DAY, "home": self.home, "today": TODAY, **k}
        return correct.plan_change(self.root, k.pop("old", OLD), k.pop("new", NEW), **k)

    def do(self, **k):
        plan = self.plan(**k)
        return plan, correct.apply_change(self.root, plan)

    def run_it(self, *more, old=OLD, new=NEW):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = correct.main(["--root", str(self.root), "--changed", "--old", old, "--new", new, "--today", TODAY] + list(more))
        return code, out.getvalue(), err.getvalue()

    def state(self):
        return {p: p.read_bytes() for p in self.everything()}

    # ---- the home

    def test_with_no_home_the_notes_that_could_be_it_are_listed_and_nothing_changes(self):
        was = self.state()
        code, out, _ = self.run_it("--date", DAY)
        self.assertEqual(0, code)
        self.assertIn("Nothing was changed: no home was named.", out)
        self.assertIn(self.home, out)
        self.assertIn("Pricing/Pricing.md", out)
        self.assertNotIn("Todo.md", out)                 # a list is never a home
        self.assertIn("Garrick does not choose the home, also when there is only one", out)
        code, _, err = self.run_it("--date", DAY, "--apply")
        self.assertEqual(1, code)
        self.assertIn("Nothing was changed", err)
        self.assertEqual(was, self.state())

    def test_one_candidate_is_not_taken_for_the_home_either(self):
        self.put(self.note, self.text(self.note).replace(OLD, "the yard"))
        was = self.state()
        plan = self.plan(home=None)
        self.assertEqual([self.hub], [h.path for h in plan.candidates])
        with self.assertRaises(ValueError):
            correct.apply_change(self.root, plan)
        self.assertEqual(was, self.state())

    def test_a_home_that_does_not_hold_the_value_or_cannot_be_one_changes_nothing(self):
        self.put(self.hub, self.text(self.hub).replace("The office is at " + OLD, "The office"))
        was = self.state()
        for home in (self.home, "Zones/Work/Todo.md", "Zones/Work/Nowhere/Nowhere.md", "Wikis/Meetings/wiki/sources/261115-after.md"):
            with self.subTest(home):
                code, _, err = self.run_it("--date", DAY, "--home", home, "--apply")
                self.assertEqual(1, code)
                self.assertIn("is not a hub, a thread note, or a file of System that holds", err)
        self.assertEqual(was, self.state())

    def test_a_note_that_has_it_only_in_an_old_entry_is_no_home(self):
        self.put(self.hub, self.text(self.hub).replace("The office is at 14 Mill Lane.", "**2 November 2026.** Met at 14 Mill Lane."))
        self.assertIsNone(self.plan().home)

    # ---- what a change does

    def test_the_preview_writes_nothing_and_says_all_of_it(self):
        was = self.state()
        code, out, _ = self.run_it("--date", DAY, "--home", self.home)
        self.assertEqual((0, was), (code, self.state()))
        self.assertIn("- 3 Birch Street since 2026-11-10; 14 Mill Lane until then", out)
        for title in ("Would change to", "Records, left as they are:", "For you to decide, not changed:"):
            self.assertIn(title, out)
        code, out, _ = self.run_it("--date", DAY, "--home", self.home, "--json")
        said = json.loads(out)
        self.assertEqual((self.home, DAY), (said["home"], said["date"]))
        self.assertEqual({"changes", "records", "asks"}, {k for k in said if k in ("changes", "records", "asks")})

    def test_live_files_get_the_new_value_and_records_stay(self):
        plan, done = self.do()
        self.assertEqual([], done.refused)
        self.assertIn("The office is at 3 Birch Street.\n\n## Changed facts\n\n- 3 Birch Street since 2026-11-10; 14 Mill Lane until then\n",
                      self.text(self.hub))
        note = self.text(self.note)
        self.assertIn("Meet at 3 Birch Street.", note)
        self.assertIn("**12 November 2026.** Parcel sent to 14 Mill Lane.", note)
        self.assertIn("**10 November 2026.** Keys of 14 Mill Lane", note)
        self.assertIn("**2 November 2026.** Visit planned at 14 Mill Lane.\n\nStill to 14 Mill Lane that week.", note)
        self.assertNotIn("until then", note)
        todo = self.text(self.work / "Todo.md")
        self.assertIn("post the sheet to 14 Mill Lane 📅 2026-11-30", todo)      # its line holds a date, so the owner decides
        self.assertIn("ring the bell at 3 Birch Street", todo)
        self.assertIn("post the form to 14 Mill Lane ✅ 2026-11-02", todo)
        self.assertEqual("---\nsource: user\ncreated: 2026-10-14\n---\nAcme's office: 3 Birch Street.\n", self.text(self.memory / "acme.md"))
        self.assertIn(OLD, self.text(self.note.parent / "history" / "Pricing history 2026-Q3.md"))
        asked = sorted((p.name, w) for _, p, _, _, w in plan.asks)
        self.assertEqual([("261110-onday.md", "a page from that day itself"), ("Pricing.md", "a line that holds a date"),
                          ("Pricing.md", "an entry from that day itself"), ("Todo.md", "a line that holds a date"),
                          ("undated.md", "a page with no date that can be read")], asked)

    def test_pages_by_their_day(self):
        before = {s: self.page(s) for s in ("261014-before", "261110-onday", "undated")}
        raws = {p: p.read_bytes() for p in (self.meetings / "raw").glob("*.*")}
        _, done = self.do()
        self.assertEqual(before, {s: self.page(s) for s in before})      # the bytes of a record: no mark, no change
        self.assertEqual(raws, {p: p.read_bytes() for p in raws})
        after = self.page("261115-after")
        self.assertIn("Acme sits at 3 Birch Street.", after)
        self.assertIn("corrected: ", after)
        self.assertEqual(["Wikis/Meetings/wiki/sources/261115-after.md"], done.corrected)
        self.assertEqual([], done.superseded)

    def test_a_later_page_that_rests_on_a_record_from_before_is_fixed_and_not_marked(self):
        p = self.meetings / "wiki" / "sources" / "261115-after.md"
        self.put(p, self.text(p).replace("raw/261115-after", "raw/261014-before"))
        self.do()
        self.assertIn("Acme sits at 3 Birch Street.", self.text(p))
        self.assertNotIn("corrected:", self.text(p))

    def test_a_second_run_alters_nothing_and_a_later_day_does_not_move_the_date(self):
        self.do()
        was, heads = self.state(), [git(r, "rev-parse", "HEAD") for r in (self.root, self.work, self.root / "Wikis")]
        for more in (("--date", DAY), ()):
            code, out, _ = self.run_it("--home", self.home, "--apply", *more)
            self.assertEqual(0, code)
            self.assertIn("already made", out)
        self.assertEqual(was, self.state())
        self.assertEqual([getattr(h, "stdout", h) for h in heads],
                         [getattr(h, "stdout", h) for h in (git(r, "rev-parse", "HEAD") for r in (self.root, self.work, self.root / "Wikis"))])

    def test_the_next_change_replaces_the_line_and_there_and_back_works(self):
        self.do()
        _, done = self.do(old=NEW, new="9 Oak Road", date="2026-11-18")
        self.assertEqual([], done.refused)
        hub = self.text(self.hub)
        self.assertIn("The office is at 9 Oak Road.", hub)
        self.assertIn("- 9 Oak Road since 2026-11-18; 3 Birch Street until then\n", hub)
        self.assertEqual((1, 0), (hub.count("until then"), hub.count(OLD)))
        self.do(old="9 Oak Road", new=NEW, date="2026-11-19")
        self.assertIn("- 3 Birch Street since 2026-11-19; 9 Oak Road until then\n", self.text(self.hub))
        with self.assertRaisesRegex(ValueError, "only since 2026-11-19"):
            self.plan(old=NEW, new="1 Elm Row", date="2026-11-01")

    def test_the_line_of_another_fact_stays_and_the_new_one_goes_under_it(self):
        self.put(self.hub, self.text(self.hub) + "\n## Changed facts\n\n- Dana since 2026-01-05; Theo until then\n\n## References\n\nNone.\n")
        self.do()
        self.assertIn("- Dana since 2026-01-05; Theo until then\n- 3 Birch Street since 2026-11-10; 14 Mill Lane until then\n\n## References\n",
                      self.text(self.hub))

    def test_each_repository_has_its_commit_and_a_refusal_puts_that_one_back(self):
        plan = self.plan()
        note, todo = self.text(self.note), self.text(self.work / "Todo.md")
        done = correct.apply_change(self.root, plan, verify=lambda repo, paths: "no" if repo.name == "Work" else "")
        self.assertEqual(["Zones/Work"], [r for r, _ in done.refused])
        self.assertEqual(["Wikis"], [r for r, _ in done.commits])
        self.assertEqual((note, todo), (self.text(self.note), self.text(self.work / "Todo.md")))
        self.assertNotIn("until then", self.text(self.hub))
        _, done = self.do()                              # the same change again finishes it
        self.assertEqual([], done.refused)
        self.assertIn("until then", self.text(self.hub))
        said = git(self.work, "log", "-1", "--format=%s")
        self.assertIn('Change "14 Mill Lane" to "3 Birch Street", since 2026-11-10', getattr(said, "stdout", said))

    def test_a_copy_in_another_zone_is_changed_in_its_own_commit(self):
        todo = self.root / "Zones" / "Personal" / "Todo.md"
        self.put(todo, self.text(todo) + "\n- [ ] Walk past 14 Mill Lane\n")
        _, done = self.do()
        self.assertIn("Zones/Personal", [r for r, _ in done.commits])
        self.assertIn("Walk past 3 Birch Street", self.text(todo))

    # ---- values and days

    def test_values_inside_each_other(self):
        self.do(new="14 Mill Lane, floor 2")
        hub = self.text(self.hub)
        self.assertIn("The office is at 14 Mill Lane, floor 2.", hub)
        self.assertIn("- 14 Mill Lane, floor 2 since 2026-11-10; 14 Mill Lane until then\n", hub)
        was = self.state()
        self.do(new="14 Mill Lane, floor 2")
        self.assertEqual(was, self.state())
        self.do(old="14 Mill Lane, floor 2", new=OLD, date="2026-11-15")
        self.assertIn("The office is at 14 Mill Lane.", self.text(self.hub))
        self.assertIn("- 14 Mill Lane since 2026-11-15; 14 Mill Lane, floor 2 until then\n", self.text(self.hub))

    def test_a_value_that_is_part_of_a_longer_word_is_not_it(self):
        self.put(self.hub, self.text(self.hub) + "\nThe 14 Mill Laneway plan.\n")
        self.do()
        self.assertIn("The 14 Mill Laneway plan.", self.text(self.hub))

    def test_a_semicolon_is_kept_and_a_line_break_is_refused(self):
        self.do(new="3 Birch Street; rear door")
        self.assertIn("- 3 Birch Street; rear door since 2026-11-10; 14 Mill Lane until then\n", self.text(self.hub))
        self.do(old="3 Birch Street; rear door", new="9 Oak Road", date="2026-11-12")
        self.assertIn("- 9 Oak Road since 2026-11-12; 3 Birch Street; rear door until then\n", self.text(self.hub))
        was = self.state()
        for bad in ("3 Birch\nStreet", "3 Birch\u2028Street", "x since 2026-01-01; y", OLD, " ", "9 Oak Road"):
            with self.subTest(bad), self.assertRaises(ValueError):
                self.plan(old="9 Oak Road", new=bad, date="2026-11-14") if bad != OLD else self.plan(old=OLD, new=OLD)
        self.assertEqual(was, self.state())

    def test_a_day_to_come_and_a_day_that_is_none(self):
        was = self.state()
        code, _, err = self.run_it("--date", "2026-11-21", "--home", self.home, "--apply")
        self.assertEqual(1, code)
        self.assertIn('Until then "14 Mill Lane" is right', err)
        self.assertEqual(1, self.run_it("--date", "March", "--home", self.home, "--apply")[0])
        self.assertEqual(was, self.state())

    def test_with_no_date_it_is_today(self):
        self.assertEqual(TODAY, self.plan(date=None).day.isoformat())

    def test_a_file_written_by_another_session_meanwhile_stops_it(self):
        plan = self.plan()
        self.put(self.note, self.text(self.note) + "\nA line of another session.\n")
        was = self.state()
        with self.assertRaisesRegex(ValueError, "another session"):
            correct.apply_change(self.root, plan)
        self.assertEqual(was, self.state())

    def test_a_correction_takes_neither_option(self):
        for more in (["--home", self.home], ["--date", DAY]):
            with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
                correct.main(["--root", str(self.root), "--old", OLD, "--new", NEW] + more)

    # ---- what may tell of an earlier day

    FORMS = ["## Call with Dana, 2 November 2026\n\nUnder a heading with the date at its end: 14 Mill Lane.", "2 November: no year, 14 Mill Lane.",
             "- 2 Nov: no year in a list, 14 Mill Lane", "- 2/11/26 14 Mill Lane", "On 2 November 2026 we met at 14 Mill Lane.",
             "> 2 November 2026. Dana: \"we are at 14 Mill Lane\"", "- Dana (2026-11-02): write to 14 Mill Lane",
             "| Dana | 2026-11-02 | date in the second cell, 14 Mill Lane |", "- [x] sent to 14 Mill Lane (done 2 November 2026)",
             "- [x] ticked with no day, 14 Mill Lane", "*2 November 2026* in italics: 14 Mill Lane", "2026-11-02T09:30 with a time: 14 Mill Lane",
             "20261102 no dashes: 14 Mill Lane", "Week of 2 November 2026: 14 Mill Lane", "Q4 2026: 14 Mill Lane", "2025: last year, 14 Mill Lane",
             "Yesterday (2 November 2026) at 14 Mill Lane", "1. 2026-11-02 numbered: 14 Mill Lane", "- 2026-11-02\n  - under a dated item: 14 Mill Lane",
             "**2 November 2026.** Bold entry.\n\nSecond paragraph of it: 14 Mill Lane.\n\n### A smaller heading inside\n\nStill that entry? 14 Mill Lane (third).",
             # and beyond the review's own
             "> Dana: \"we are at 14 Mill Lane\"", "Week 45: 14 Mill Lane", "Nov 2nd, 14 Mill Lane", "The 2nd of November, 14 Mill Lane", "See 261102 - Offer, 14 Mill Lane",
             "### November 2026\n\nSaid under a month: 14 Mill Lane."]

    def test_no_form_of_an_earlier_day_is_rewritten(self):
        was = self.text(self.note)
        for form in self.FORMS:
            with self.subTest(form):
                self.put(self.note, was + "\n## Log\n\n" + form + "\n")
                first = was.count("\n") + 1
                plan = self.plan()
                self.assertEqual([], [t for _, p, n, t, _ in plan.changes if p == self.note and n > first])
                self.assertEqual(form.count(OLD), len([1 for _, p, n, _, _ in plan.records + plan.asks if p == self.note and n > first]))
        for form in ("Dana is at 14 Mill Lane.", "- the door code of 14 Mill Lane is 4471", "| Office | 14 Mill Lane |", "### Contact\n\n14 Mill Lane, floor 2."):
            with self.subTest(form):
                self.put(self.note, was + "\n## Log\n\n" + form + "\n")
                self.assertEqual(1, len([1 for _, p, n, _, _ in self.plan().changes if p == self.note and n > first]))

    def test_the_value_itself_is_no_date_of_its_line(self):
        self.put(self.hub, self.text(self.hub).replace(OLD, "Budget 2026"))
        self.assertEqual(self.hub, self.plan(old="Budget 2026", new="Budget 2027").home)

    def test_the_preview_says_what_it_does_not_look_at(self):
        self.assertIn("Not looked at: working notes, and what is in Sources, Deliverables and the inboxes.", self.run_it("--date", DAY, "--home", self.home)[1])

    def test_a_today_still_to_come_is_refused_and_a_correction_takes_it_as_before(self):
        ahead = (datetime.date.today() + datetime.timedelta(days=2)).isoformat()
        with self.assertRaisesRegex(ValueError, "cannot be today"):
            self.plan(date=None, today=ahead)
        with redirect_stdout(io.StringIO()):
            self.assertEqual(0, correct.main(["--root", str(self.root), "--old", OLD, "--new", NEW, "--today", ahead]))

    def test_the_heading_is_found_however_a_hand_wrote_it_and_never_doubled(self):
        good = self.text(self.hub)
        for head in ("## Changed Facts", "### Changed facts", "## Changed facts:", "# CHANGED FACTS #"):
            with self.subTest(head):
                self.put(self.hub, good + "\n%s\n\n- Dana since 2026-01-05; Theo until then\n" % head)
                text = self.plan().edits[self.hub][1]
                self.assertEqual(1, text.lower().count("changed facts"))
                self.assertIn("- Dana since 2026-01-05; Theo until then\n- 3 Birch Street since 2026-11-10; 14 Mill Lane until then\n", text)
                self.assertEqual({good.count("\n") + 4: "date"}, correct.broken_facts(good + "\n%s\n\n- Dana; Theo until then\n" % head))

    def test_a_correction_of_a_part_of_the_earlier_value_leaves_that_value(self):
        self.do(old=OLD, new="3 Birch Street, floor 2")
        self.do(old="3 Birch Street, floor 2", new="3 Birch Street", date="2026-11-15")
        correct.apply(self.root, "3 Birch Street", "5 Elm Row", today=TODAY, commit=False, rebuild=False)
        self.assertIn("- 5 Elm Row since 2026-11-15; 3 Birch Street, floor 2 until then\n", self.text(self.hub))

    # ---- the check

    def test_the_same_value_twice_gives_a_warning(self):
        self.do()
        correct.apply(self.root, OLD, NEW, today=TODAY, commit=False, rebuild=False)
        self.assertIn("- 3 Birch Street since 2026-11-10; 3 Birch Street until then", self.text(self.hub))
        self.assertEqual(["gives the same value twice"], [f.message.split(", ")[2] for f in self.warnings()])

    def warnings(self):
        return [f for f in check.run_checks(self.root) if f.check == "changed"]

    def test_the_check_warns_for_a_line_that_lost_its_date_and_for_nothing_else(self):
        self.do()
        self.assertEqual([], self.warnings())
        good = self.text(self.hub)
        self.put(self.hub, good + "\nThe rate is 40 since May; it was 30 until then.\n- open since June; closed until then\n"
                 .replace("- open", "\n## Notes\n\n- open"))
        self.assertEqual([], self.warnings())
        for bad in ("- 3 Birch Street; 14 Mill Lane until then", "- 3 Birch Street since 2026-13-45; 14 Mill Lane until then",
                    "- 3 Birch Street since spring; 14 Mill Lane until then"):
            with self.subTest(bad):
                self.put(self.hub, good.replace("- 3 Birch Street since 2026-11-10; 14 Mill Lane until then", bad))
                found = self.warnings()
                self.assertEqual([(self.home, check.WARNING)], [(f.path, f.severity) for f in found])
                self.assertIn("no date that reads between them", found[0].message)
                self.assertEqual([], [f for f in check.run_checks(self.root, walls_only=True) if f.check == "changed"])
                self.assertEqual([], [f for f in check.run_checks(self.root, staged=self.work) if f.check == "changed"])
        self.assertIn("changed", finding_kinds.TABLE)


class Entries(unittest.TestCase):
    """Which lines of a note stand in a dated entry, and which day a text opens with."""

    def test_openings(self):
        d = datetime.date
        for text, want in (("2026-11-10: x", (d(2026, 11, 10),) * 2), ("**10 November 2026.** x", (d(2026, 11, 10),) * 2),
                           ("Mon 10 Nov 2026", (d(2026, 11, 10),) * 2), ("November 10, 2026", (d(2026, 11, 10),) * 2),
                           ("10-12 November 2026", (d(2026, 11, 10), d(2026, 11, 12))), ("November 2026", (d(2026, 11, 1), d(2026, 11, 30))),
                           ("2026-12", (d(2026, 12, 1), d(2026, 12, 31))), ("10/11/2026", correct.UNREAD), ("31 February 2026", correct.UNREAD),
                           ("2026-02-31", correct.UNREAD), ("Mill Lane, 10 November 2026", None), ("14 Mill Lane", None), ("", None)):
            with self.subTest(text):
                self.assertEqual(want, correct.opening(text))

    def days(self, text):
        return [None if d is None else d if d == correct.UNREAD else d[0].day for d in correct.dated_lines(text)]

    def test_where_an_entry_ends(self):
        for text, want in (
                ("---\ncreated: 2026-01-01\n---\nlive", [None] * 4),
                ("## 3 May 2026\nin\n### sub\nin\n## Next\nlive", [3, 3, 3, 3, None, None]),
                ("**3 May 2026.** a\n\nin\n\n**4 May 2026.** b\n\n## Next\nlive", [3, 3, 3, 3, 4, 4, None, None]),
                ("## State of play\n\n---\n\n**3 May 2026.** a\n\n### sub\nin\n\n## Next\nlive", [None] * 4 + [3] * 5 + [None] * 2),
                ("2026-05-03 a\nin\n\nlive", [3, 3, None, None]),
                ("- 2026-05-03: a\n  in\n- live", [3, 3, None]),
                ("| 2026-05-03 | a |\n| Acme | 2026-05-03 |", [3, None]),
                ("- [x] a ✅ 2026-05-03\n- [x] b\n- [ ] c 📅 2026-05-03", [3, correct.UNREAD, None]),
                ("```\n2026-05-03 a\n```\nlive", [None] * 4)):
            with self.subTest(text):
                self.assertEqual(want, self.days(text))


class LongLines(unittest.TestCase):
    def test_a_line_of_a_megabyte_is_read_in_one_pass(self):
        for name, words in (("since", "- ; " + "since " * 170000), ("dates", "- a" + " since 2026-01-01; b" * 52000), ("then", "- ;" + " until then" * 95000 + " x"),
                            ("spaces", "- ;" + " " * 1000000 + "x"), ("dots", "- ; until then" + ". " * 500000 + "x")):
            with self.subTest(name):
                self.assertGreater(len(words), 990000)
                began = time.monotonic()
                correct.broken_facts("## Changed facts\n\n" + words + "\n")
                self.assertLess(time.monotonic() - began, 1.0)
                began = time.monotonic()
                correct.told_then(words, OLD), correct.dated_lines(words)
                self.assertLess(time.monotonic() - began, 3.0)


class Shipped(unittest.TestCase):
    def test_nothing_that_ships_gives_the_warning(self):
        read = 0
        for folder in ("template", "examples", "docs"):
            for p in (ROOT / folder).rglob("*.md"):
                read += 1
                self.assertEqual({}, correct.broken_facts(p.read_text(encoding="utf-8")), str(p))
        self.assertGreater(read, 100)


if __name__ == "__main__":
    unittest.main()
