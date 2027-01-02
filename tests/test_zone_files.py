"""The files of a zone that are in no project, as the wall check reads them: the set, the lines it names, the allowance
that holds while a crossing does not grow, and who is not refused.

    cd tests && python3 -m unittest test_zone_files

The verdict of every sign in every place is the wall diff's table (walls_forms.ZoneTable), run here against what each row
owes. Real commits through the real hook, in the zone fixture, with invented names only.
"""

from __future__ import annotations

import itertools
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

from fixtures import GIT_ENV, HAVE_GIT, commit_all, git, git_init, project_hub, thread_note, write  # noqa: E402
from zone_fixture import HOME_SAYS, PLAN, build  # noqa: E402

import check  # noqa: E402
import garrick_lib as lib  # noqa: E402
import walls_forms  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
TOOLS = REPO / "template" / "System" / "tools"
PLUMBER = "Ask the plumber whether the copper boiler valve leaks again before the autumn inspection visit."
ROOF = "The slate roof repair was quoted by three builders and the middle price was accepted in April."
SAME = "Renew the professional indemnity insurance policy before the end of March and file the certificate."


@unittest.skipUnless(HAVE_GIT, "git is not installed")
class Zone(unittest.TestCase):
    """A workspace whose zones and root are repositories, with the installed check and its hooks."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "Workspace"
        build(self.root)
        shutil.copytree(TOOLS, self.root / "System" / "tools", ignore=shutil.ignore_patterns("__pycache__"))
        for name in ("zone", "project", "thread"):
            shutil.rmtree(self.root / "System" / "templates" / name, ignore_errors=True)
            shutil.copytree(REPO / "template" / "System" / "templates" / name, self.root / "System" / "templates" / name)
        env = mock.patch.dict(os.environ, {k: v for k, v in GIT_ENV.items() if k.startswith("GIT_")})
        env.start()
        self.addCleanup(env.stop)
        self.zones = self.root / "Zones"
        self.work, self.home = self.zones / "Work", self.zones / "Home"
        (self.root / ".gitignore").write_text("Zones/\nWikis/\n", encoding="utf-8")
        for zone in ("Work", "Home", "Ventures", "Study"):
            (self.zones / zone / ".gitignore").write_text(lib.ignore_block(lib.garrick_ignores([zone])["Zones/%s/.gitignore" % zone]), encoding="utf-8")
            git_init(self.zones / zone)
            commit_all(self.zones / zone, "start")
        git_init(self.root)
        commit_all(self.root, "start")
        subprocess.run([sys.executable, str(self.root / "System/tools/check.py"), "--install-hooks"], capture_output=True, check=True)

    def add(self, path: Path, line: str) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text((path.read_text(encoding="utf-8") if path.exists() else "# Note\n") + "\n" + line + "\n", encoding="utf-8")
        return path

    def commit(self, zone: Path, *paths) -> str:
        """"" when the commit went in through the hook, else what the hook said."""
        git(zone, "add", "-A", *[str(p) for p in paths])
        got = subprocess.run(["git", "commit", "-qm", "x"], cwd=str(zone), capture_output=True, text=True)
        return "" if got.returncode == 0 else got.stdout + got.stderr

    def full(self, **kw):
        return [f for f in check.run_checks(self.root, walls_only=True, **kw) if f.check == "walls"]

    def refused(self):
        return sorted({f.path for f in self.full() if f.severity == "error"})

    def rel(self, path: Path) -> str:
        return path.relative_to(self.root).as_posix()

    def allow(self, path: Path, rule: str = "") -> None:
        """Every refusal the file has now, let through as the terminal command does."""
        found, _, _ = check.allow_files(self.root, self.rel(path))
        self.assertTrue(found)
        for f in found:
            if not rule or check.finding_rule(f) == rule:
                code, said = check.allow_page(self.root, self.rel(path), check.finding_id(f), "terminal")
                self.assertEqual(0, code, said)


class TestTable(unittest.TestCase):
    def test_every_row_has_the_verdict_it_owes(self):
        if not HAVE_GIT:
            self.skipTest("git is not installed")
        with tempfile.TemporaryDirectory() as tmp:
            table = walls_forms.ZoneTable(tools=check, root=Path(tmp).resolve() / "Workspace")
            rows = {k: v for k, v in table.rows().items() if k[0] in ("project-note", "todo", "ignored", "script")}
            self.assertGreater(len(rows), 200)
            for key, (at, text) in sorted(rows.items()):
                with self.subTest(row=key):
                    self.assertEqual(table.owed(key), table.verdict(at, text, key[2].split("/")[0]))


class TestSet(Zone):
    def test_one_set_for_the_full_check_the_commit_the_paths_and_allow(self):
        self.add(self.home / "Todo.md", PLUMBER)
        self.assertEqual("", self.commit(self.home))
        places = ["Todo.md", "AGENTS.md", "AGENTS.local.md", "Rota.md", "ROTA", "archive/Old/Note.md", ".claude/skills/rota/SKILL.md", "_kept/Seeds.md"]
        for at in places:
            with self.subTest(at=at):
                path = self.add(self.work / at, PLUMBER)
                where = self.rel(path)
                self.assertIn(where, self.refused())
                self.assertIn(where, {f.path for f in check.run_path_checks(self.root, [where]) if f.check == "walls"})
                self.assertTrue(check.allow_files(self.root, where)[0], "allow reads it on disk")
                git(self.work, "add", "-A")
                self.assertTrue(check.allow_files(self.root, where)[0], "allow reads it staged")
                self.assertIn("Commit refused", self.commit(self.work))
                git(self.work, "reset", "-q", "--hard")
                git(self.work, "clean", "-fdq")

    def test_a_large_note_put_away_is_read_by_the_full_check_as_by_the_commit(self):
        self.add(self.home / "Todo.md", PLUMBER)
        big = self.add(self.work / "archive" / "Big.md", "Crates and barrows, %s\n" % ("one two " * 300_000) + PLUMBER)
        self.assertGreater(big.stat().st_size, check.MAX_SCAN_BYTES)
        self.assertIn(self.rel(big), self.refused())

    def test_the_inbox_what_git_ignores_and_a_checkout_stay_out(self):
        self.add(self.home / "Todo.md", PLUMBER)
        self.add(self.work / "Inbox" / "Letter.md", PLUMBER)
        (self.work / ".gitignore").write_text("*.tmp.md\nInbox/*\n", encoding="utf-8")
        self.add(self.work / "draft.tmp.md", PLUMBER)
        checkout = self.work / "archive" / "garrick"
        for name in ("VERSION", "install.py", "template/x.md"):
            write(checkout / name, PLUMBER + "\n")
        self.assertEqual([], self.refused())
        self.assertEqual([], [f.path for f in check.run_path_checks(self.root, ["Zones/Work/draft.tmp.md"]) if f.check == "walls"])

    def test_a_name_in_another_unicode_form_is_the_same_file(self):
        name = "Caf\u00e9 rota.md"
        self.add(self.home / unicodedata.normalize("NFD", name), "The caf\u00e9 opens its terrace on the first warm Sunday after the market closes early.")
        self.add(self.work / "Todo.md", "The file is `Zones/Home/%s`." % unicodedata.normalize("NFC", name))
        self.assertIn("Commit refused", self.commit(self.work))
        self.assertIn("Zones/Work/Todo.md", self.refused())
        for form in ("NFC", "NFD"):
            with self.subTest(link=form):
                (self.work / "Todo.md").write_text("# List\n\nSee [[%s]].\n" % unicodedata.normalize(form, name[:-3]), encoding="utf-8")
                self.assertIn("links [[", self.commit(self.work))

    def test_a_link_on_disk_into_another_zone_is_one_finding_in_both_checks(self):
        self.add(self.home / "Fence.md", PLUMBER)
        link = self.work / "Fence.md"
        os.symlink("../Home/Fence.md", link)
        self.assertEqual(1, len([f for f in self.full() if f.path == "Zones/Work/Fence.md"]))
        git(self.work, "add", "-A")
        self.assertEqual(1, len([f for f in check.run_checks(self.root, staged=self.work) if f.path == "Zones/Work/Fence.md"]))

    def test_a_link_on_disk_in_a_project_is_refused_whatever_its_name_ends_with(self):
        self.add(self.home / "Roof and fence.md", PLUMBER)
        for name in ("Fence.md", "Fence"):
            with self.subTest(name=name):
                os.symlink("../../Home/Roof and fence.md", self.work / "Northwind" / name)
                self.assertIn("is a symbolic link into the Home zone", self.commit(self.work))
                (self.work / "Northwind" / name).unlink()

    def test_a_walled_zone_may_use_what_an_open_one_holds(self):
        self.add(self.zones / "Ventures" / "Todo.md", ROOF)
        self.add(self.work / "Todo.md", ROOF + "\n\nSee [[Zones/Ventures/Todo]].")
        self.assertEqual("", self.commit(self.work))
        self.assertNotIn("Zones/Work/Todo.md", self.refused())


class TestVouching(Zone):
    def test_a_copy_by_way_of_the_list_is_refused_where_it_ends(self):
        self.add(self.home / "Garden" / "Roof.md", ROOF)
        self.add(self.work / "Todo.md", ROOF)
        note = self.add(self.work / "Northwind" / "Notes.md", ROOF)
        git(self.work, "-c", "core.hooksPath=" + os.devnull, "commit", "-qm", "list", "--", "Todo.md")
        self.assertIn(self.rel(note), self.refused())
        self.assertIn("Commit refused", self.commit(self.work))

    def test_a_third_zones_list_does_not_make_a_sentence_common(self):
        self.add(self.home / "Garden" / "Roof.md", ROOF)
        note = self.add(self.work / "Northwind" / "Notes.md", ROOF)
        self.assertIn(self.rel(note), self.refused())
        self.add(self.zones / "Study" / "Todo.md", ROOF)
        self.assertIn(self.rel(note), self.refused())

    def test_a_file_an_open_zone_holds_byte_for_byte_is_open(self):
        text = "Shared wording of a note kept by two zones, held word for word in each of them today.\n"
        for zone in ("Home", "Ventures"):
            (self.zones / zone / "Kept.md").write_text(text, encoding="utf-8")
        (self.work / "Northwind" / "Kept.md").write_text(text, encoding="utf-8")
        self.assertEqual("", self.commit(self.work))
        self.assertNotIn("Zones/Work/Northwind/Kept.md", self.refused())
        (self.zones / "Ventures" / "Kept.md").write_text(text + "\nAnd a line.\n", encoding="utf-8")
        self.assertIn("Zones/Work/Northwind/Kept.md", self.refused())


class TestLines(Zone):
    def found(self, path: Path):
        return [f for f in self.full() if f.path == self.rel(path)]

    def test_each_kind_names_its_line_and_never_the_words(self):
        self.add(self.home / "Garden" / "Roof.md", ROOF)
        todo = self.work / "Todo.md"
        todo.write_text("# Work: open actions\n\n## Inbox\n\n- [ ] one\n- [ ] see [[Zones/Home/Garden/Garden]]\n- [ ] `Zones/Home/Garden/Threads/Beds/Plan.md`\n"
                        "- [ ] The slate roof repair was quoted by\n  three builders and the middle price was accepted in April.\n", encoding="utf-8")
        lines = {check.finding_rule(f): f.lines for f in self.found(todo)}
        self.assertEqual({"link": [6], "path": [7], "wording": [8]}, lines)
        said = self.commit(self.work)
        self.assertIn("Lines 6, 7 and 8.", said)
        self.assertNotIn("slate", said)
        shown = subprocess.run([sys.executable, str(self.root / "System/tools/check.py"), "--walls-only", "--json"], capture_output=True, text=True).stdout
        self.assertNotIn("slate", shown)
        self.assertEqual([6, 7, 8], sorted(n for f in json.loads(shown)["findings"] if f["path"] == "Zones/Work/Todo.md" for n in f["lines"]))

    def test_a_project_note_names_its_line_and_keeps_its_id(self):
        note = self.add(self.work / "Northwind" / "Notes.md", "x\n\n" + HOME_SAYS)
        f, = self.found(note)
        self.assertEqual([5], f.lines)
        self.assertEqual(lib.allow_finding_id(f.path, "wording", f.message), check.finding_id(f))
        self.assertIn(" Line 5. Take it out and commit again.", self.commit(self.work))

    def test_every_place_of_a_long_file_is_found_from_windows(self):
        probe = lambda part: {w for w in re.findall(r"\w+", part) if w.startswith("x")}
        rows = ["word"] * 500
        rows[7] = rows[199] = "x1"
        rows[300] = "x2"
        self.assertEqual([8, 301], check.lines_with("\n".join(rows), probe, {"x1", "x2"}))
        self.assertEqual([], check.lines_with("a\nb", probe, {"x1"}))

    def test_each_paragraph_and_item_of_a_passage_is_named(self):
        parts = (PLUMBER, ROOF, SAME)
        self.add(self.home / "Garden" / "Roof.md", "\n\n".join(parts))
        for sep, lines in (("\n\n", [3, 5, 7]), ("\n- ", [3, 4, 5])):
            with self.subTest(sep=sep):
                todo = self.work / "Todo.md"
                todo.write_text("# List\n\n" + sep.join(parts) + "\n", encoding="utf-8")
                self.assertEqual([lines], [f.lines for f in self.found(todo)])

    def test_a_pipe_at_the_top_of_a_zone_is_not_opened(self):
        os.mkfifo(self.work / "pipe")
        done = subprocess.run([sys.executable, str(self.root / "System/tools/check.py"), "--walls-only"], capture_output=True, text=True, timeout=60)
        self.assertEqual(0, done.returncode, done.stdout)
        self.assertIsNone(check.own_text(self.work / "pipe"))

    def test_the_digest_of_the_shipped_lines_is_of_those_lines(self):
        seen = set()
        for n in range(200):
            seen.add(check.fingerprint_of({"line %d" % n}))
        self.assertEqual(200, len(seen))

    def test_say_lines(self):
        self.assertEqual("", check.say_lines([]))
        self.assertEqual("Line 4", check.say_lines([4]))
        self.assertEqual("Lines 4 and 9", check.say_lines([9, 4]))
        self.assertEqual("Lines 1, 2, 3, 4, 5 and 3 more", check.say_lines(range(1, 9)))


class TestAllowance(Zone):
    def setUp(self):
        super().setUp()
        self.add(self.home / "Todo.md", "- [ ] " + SAME)
        self.assertEqual("", self.commit(self.home))
        self.todo = self.add(self.work / "Todo.md", "- [ ] " + SAME)
        self.assertIn("while it does not grow", self.commit(self.work))
        self.allow(self.todo)

    def test_it_holds_through_edits_elsewhere_and_ends_when_the_crossing_grows(self):
        self.assertEqual("", self.commit(self.work))
        self.add(self.todo, "- [ ] Call the printer about the proofs.")
        self.assertEqual("", self.commit(self.work))
        self.add(self.home / "Todo.md", "- [ ] " + PLUMBER)
        self.add(self.todo, "- [ ] " + PLUMBER)
        self.assertIn("Commit refused", self.commit(self.work), "more of the same source")

    def test_another_source_and_another_kind_are_refused(self):
        self.add(self.home / "Garden" / "Roof.md", ROOF)
        before = self.todo.read_text(encoding="utf-8")
        self.add(self.todo, ROOF)
        said = self.commit(self.work)
        self.assertIn("project Garden", said)
        self.assertNotIn("Zones/Home/Todo.md", said, "the allowed one is not told again")
        self.todo.write_text(before + "\nSee [[Zones/Home/Todo]].\n", encoding="utf-8")
        self.assertIn("links [[Zones/Home/Todo]]", self.commit(self.work))

    def test_another_file_of_the_same_project_is_another_source(self):
        first, second = self.home / "Garden" / "Roof.md", self.home / "Garden" / "Boiler.md"
        a = "- [ ] The slate roof repair was quoted by three builders and the middle price was accepted in April."
        b = "- [ ] Nine copper gutters were delivered by two drivers and the longest crate was returned in June."
        self.add(first, a)
        self.add(second, b)
        todo = self.work / "Todo.md"
        todo.write_text("# List\n\n%s\n" % a, encoding="utf-8")
        git(self.work, "add", "-A")
        self.allow(todo)
        self.assertEqual("", self.commit(self.work))
        self.assertLessEqual(len(check.runs(b)), len(check.runs(a)))
        todo.write_text("# List\n\n%s\n" % b, encoding="utf-8")
        self.assertIn("Commit refused", self.commit(self.work))

    def test_the_full_check_goes_on_showing_it_as_allowed(self):
        mine = [f for f in self.full() if f.path == "Zones/Work/Todo.md"]
        self.assertEqual([("warning", True)], [(f.severity, f.allowed) for f in mine])
        text = check.report_text(mine, self.root)
        self.assertIn("  allowed Zones/Work/Todo.md", text)
        self.assertIn("No problems found.", text)
        told = json.loads(check.report_json(mine, self.root))
        self.assertEqual((0, 0, [], 1), (told["errors"], told["warnings"], told["findings"], len(told["allowed"])))

    def test_a_line_the_user_finished_moves_to_the_archive(self):
        self.assertEqual("", self.commit(self.work))
        self.todo.write_text("# Work: open actions\n", encoding="utf-8")
        old = self.add(self.work / "archive" / "Todo-2026.md", "- [x] %s \u2705 2026-03-01" % SAME)
        self.assertEqual("", self.commit(self.work))
        self.assertNotIn(self.rel(old), self.refused())

    def test_a_ledger_entry_for_the_whole_file_still_holds(self):
        copy = self.work / "Plan.md"
        copy.write_bytes((self.home / "Garden/Threads/Beds/Plan.md").read_bytes())
        git(self.work, "add", "Plan.md")
        whole = next(f for f in check.run_checks(self.root, staged=self.work) if check.finding_rule(f) == "copy")
        blob = check.index_blobs(self.work)["plan.md"]
        lib.allow_add(self.root, whole.path, lib.allow_finding_id(whole.path, "copy", whole.message), blob, "copy", "terminal")
        lib.allow_commit(self.root, "ledger")
        self.assertEqual("", self.commit(self.work))
        self.assertNotIn(self.rel(copy), self.refused())
        self.add(copy, "More.")
        self.assertIn("Commit refused", self.commit(self.work))

    def test_a_project_notes_allowance_ends_at_its_next_change(self):
        note = self.add(self.work / "Northwind" / "Notes.md", SAME)
        self.allow(note)
        self.assertEqual("", self.commit(self.work))
        self.add(note, "More.")
        self.assertIn("Commit refused", self.commit(self.work))


class TestNothingNew(Zone):
    def put_away(self, name="Northwind"):
        (self.work / "archive").mkdir(exist_ok=True)
        os.rename(self.work / name, self.work / "archive" / name)
        hub = self.work / "archive" / name / (name + ".md")
        hub.write_text(hub.read_text(encoding="utf-8").replace("status: active", "status: done\nput_away: 2027-01-02"), encoding="utf-8")

    def test_a_project_put_away_with_an_allowed_note(self):
        note = self.add(self.work / "Northwind" / "Notes.md", HOME_SAYS)
        hub = self.add(self.work / "Northwind" / "Northwind.md", "See [[Zones/Home/Garden/Garden]].")
        self.allow(note)
        self.allow(hub)
        self.assertEqual("", self.commit(self.work))
        self.put_away()
        self.assertEqual("", self.commit(self.work))
        self.assertNotIn("Zones/Work/archive/Northwind/Notes.md", self.refused())

    def test_a_project_put_away_with_a_new_crossing_is_refused(self):
        self.put_away()
        self.add(self.work / "archive" / "Northwind" / "Northwind.md", HOME_SAYS)
        said = self.commit(self.work)
        self.assertIn("archive/Northwind/Northwind.md", said)
        self.assertIn("Commit refused", said)

    def test_what_a_project_received_stays_received_in_the_archive(self):
        self.add(self.work / "Northwind" / "Sources" / "Brief.md", ROOF)
        self.add(self.home / "Todo.md", ROOF)
        self.assertEqual("", self.commit(self.work))
        self.put_away()
        self.assertEqual("", self.commit(self.work))
        self.assertNotIn("Zones/Work/archive/Northwind/Sources/Brief.md", self.refused())

    def test_a_crossing_in_the_list_that_is_not_committed_does_not_reach_the_archive(self):
        self.add(self.home / "Todo.md", PLUMBER)
        self.add(self.work / "archive" / "Todo-2026.md", PLUMBER)
        self.add(self.work / "Todo.md", "- [ ] x")
        self.assertIn("Commit refused", self.commit(self.work))

    def test_a_thread_named_in_a_finished_line_is_the_zones_own(self):
        for zone, project in (("Work", "Northwind"), ("Home", "Garden")):      # a thread of one name in two zones, nearer the top in the other
            write(self.zones / zone / project / "Threads" / "Quotes" / "Quotes.md", thread_note(project, "Quotes"))
        self.add(self.work / "archive" / "Todo-2026.md", "- [x] [[Quotes]]: sent \u2705 2026-03-01")
        self.assertEqual("", self.commit(self.work))
        self.add(self.work / "archive" / "Todo-2026.md", "- [x] [[Beds]]: sent \u2705 2026-03-01")
        self.assertIn("Commit refused", self.commit(self.work), "a name that only the other zone holds")


    def crossing_in_the_list(self):
        """A line of the list that another zone holds, which the last commit has."""
        self.add(self.home / "Todo.md", PLUMBER + "\n\n" + ROOF)
        todo = self.add(self.work / "Todo.md", "- [ ] " + PLUMBER)
        git(self.work, "add", "-A")
        git(self.work, "-c", "core.hooksPath=" + os.devnull, "commit", "-qm", "fixture")
        todo.write_text("# Work: open actions\n", encoding="utf-8")
        return self.work / "archive" / "Todo-2026.md"

    def test_a_finished_line_moves_to_the_archive_and_no_other_with_it(self):
        old = self.crossing_in_the_list()
        self.add(old, "- [x] " + PLUMBER)
        self.add(old, "- [x] " + ROOF)
        self.assertIn("Commit refused", self.commit(self.work))
        old.write_text("# Done\n\n- [x] %s\n" % PLUMBER, encoding="utf-8")
        self.assertEqual("", self.commit(self.work))
        self.add(old, "- [x] Call the printer.")
        git(self.work, "add", "-A")
        amended = subprocess.run(["git", "commit", "-q", "--amend", "--no-edit"], cwd=str(self.work), capture_output=True, text=True)
        self.assertEqual(0, amended.returncode, amended.stderr)
        self.add(old, "- [x] " + ROOF)
        git(self.work, "add", "-A")
        amended = subprocess.run(["git", "commit", "-q", "--amend", "--no-edit"], cwd=str(self.work), capture_output=True, text=True)
        self.assertIn("Commit refused", amended.stdout + amended.stderr)

    def test_a_finished_line_does_not_move_into_another_file(self):
        self.crossing_in_the_list()
        self.add(self.work / "Rota.md", "- [x] " + PLUMBER)
        self.assertIn("Commit refused: Zones/Work/Rota.md", self.commit(self.work))

    def test_a_project_put_away_and_changed_in_one_commit(self):
        note = self.add(self.work / "Northwind" / "Notes.md", HOME_SAYS)
        self.allow(note)
        self.assertEqual("", self.commit(self.work))
        self.put_away()
        away = self.work / "archive" / "Northwind" / "Notes.md"
        self.add(away, "A last word of our own.")
        self.assertEqual("", self.commit(self.work))
        self.add(self.home / "Todo.md", ROOF)
        self.add(away, ROOF)
        self.assertIn("Commit refused", self.commit(self.work))

    def test_a_merge_is_read_as_the_commit_it_makes(self):
        self.add(self.home / "Todo.md", PLUMBER)
        git(self.work, "checkout", "-q", "-b", "side")
        self.add(self.work / "archive" / "Side.md", PLUMBER)
        git(self.work, "add", "-A")
        git(self.work, "-c", "core.hooksPath=" + os.devnull, "commit", "-qm", "side")
        git(self.work, "checkout", "-q", "-")
        self.add(self.work / "Rota.md", "Ours.")
        self.assertEqual("", self.commit(self.work))
        merged = subprocess.run(["git", "merge", "-q", "--no-ff", "-m", "merge", "side"], cwd=str(self.work), capture_output=True, text=True)
        self.assertIn("Commit refused", merged.stdout + merged.stderr)
        self.assertIn("archive/Side.md", merged.stdout + merged.stderr)


class TestAllowanceInTheArchive(Zone):
    """What an allowance for one place of a zone says of another place, under `archive/`."""
    LATER = ("Nine copper gutters were delivered by two drivers and the longest crate was returned in June.",
             "The warehouse lease renewal terms include a break clause after thirty months of steady rent.")

    def setUp(self):
        super().setUp()
        self.add(self.home / "Garden" / "Roof.md", "\n\n".join((ROOF, PLUMBER) + self.LATER))
        self.assertEqual("", self.commit(self.home))

    def whole_copy(self) -> Path:
        """A whole copy in a project, let through and committed."""
        copy = self.work / "Northwind" / "Threads" / "Pricing" / "Roof.md"
        copy.write_bytes((self.home / "Garden" / "Roof.md").read_bytes())
        git(self.work, "add", "-A")
        self.allow(copy)
        self.assertEqual("", self.commit(self.work))
        return copy

    def test_a_second_copy_under_the_archive_is_refused_while_the_first_stays(self):
        copy = self.whole_copy()
        for place in ("archive/Again.md", "archive/Northwind/Threads/Pricing/Roof.md", "archive/deep/Roof.md", "Top.md", "Northwind/Again.md"):
            with self.subTest(place):
                there = self.work / place
                there.parent.mkdir(parents=True, exist_ok=True)
                there.write_bytes(copy.read_bytes())
                self.assertIn("Commit refused: Zones/Work/" + place, self.commit(self.work))
                self.assertTrue(self.refused(), "the full check names one of the two")
                git(self.work, "reset", "-q")
                there.unlink()

    def test_a_copy_made_again_after_the_allowed_one_went_is_refused(self):
        copy = self.whole_copy()
        data = copy.read_bytes()
        copy.unlink()
        self.assertEqual("", self.commit(self.work))
        back = self.work / "archive" / "deep" / "Back.md"
        back.parent.mkdir(parents=True)
        back.write_bytes(data)
        self.assertIn("Commit refused: " + self.rel(back), self.commit(self.work))
        self.assertTrue(self.refused(), "the full check names one of the two")

    AWAY = "archive/Northwind/Threads/Pricing/Roof.md"

    def git_says(self, *args) -> str:
        """"" when git did it, hook and all, else what was said."""
        got = subprocess.run(["git", *args], cwd=str(self.work), capture_output=True, text=True)
        return "" if got.returncode == 0 else (got.stdout + got.stderr or "refused")

    def put_northwind_away(self) -> None:
        (self.work / "archive").mkdir(exist_ok=True)
        git(self.work, "mv", "Northwind", "archive/Northwind")

    def test_the_put_away_place_counts_only_for_what_the_last_commit_holds(self):
        copy = self.whole_copy()
        data = copy.read_bytes()
        copy.unlink()
        self.assertEqual("", self.commit(self.work))
        for place in (self.AWAY, self.AWAY.replace("Northwind", "northwind"), self.AWAY.replace("Roof", "ROOF")):
            with self.subTest(place):
                back = self.work / place
                back.parent.mkdir(parents=True, exist_ok=True)
                back.write_bytes(data)
                self.assertIn("Commit refused", self.commit(self.work))
                git(self.work, "reset", "-q")
                shutil.rmtree(self.work / "archive")

    def test_a_project_moved_by_git_and_then_amended(self):
        self.whole_copy()
        self.put_northwind_away()
        self.assertEqual("", self.git_says("commit", "-qm", "put away"))
        self.assertEqual("", self.git_says("commit", "-q", "--amend", "-m", "put away, in other words"))
        self.add(self.work / "archive" / "Northwind" / "Northwind.md", "A last word of our own.")
        git(self.work, "add", "-A")
        self.assertEqual("", self.git_says("commit", "-q", "--amend", "--no-edit"))
        (self.work / self.AWAY).chmod(0o755)          # the same bytes, staged again
        git(self.work, "add", "-A")
        self.assertEqual("", self.git_says("commit", "-q", "--amend", "--no-edit"))

    def test_a_project_put_away_on_a_branch_that_is_merged(self):
        self.whole_copy()
        git(self.work, "checkout", "-q", "-b", "side")
        self.put_northwind_away()
        self.assertEqual("", self.git_says("commit", "-qm", "put away"))
        git(self.work, "checkout", "-q", "-")
        self.add(self.work / "Rota.md", "Ours.")
        self.assertEqual("", self.commit(self.work))
        self.assertEqual("", self.git_says("merge", "-q", "--no-ff", "-m", "merge", "side"))

    def test_with_no_commit_to_ask_the_put_away_place_does_not_count(self):
        self.whole_copy()
        git(self.work, "checkout", "-q", "--orphan", "fresh")
        self.put_northwind_away()
        self.assertIn(self.AWAY, self.git_says("commit", "-qm", "first"))

    def test_a_name_with_an_accent_is_put_away_in_either_form(self):
        for n, form in enumerate(("NFC", "NFD") if sys.platform == "darwin" else ("NFC",)):     # one file on a Mac's disk alone
            with self.subTest(form):
                folder = self.work / "Northwind" / "Threads" / "Pricing"
                copy = folder / unicodedata.normalize(form, "Caff\u00e8 %d.md" % n)
                copy.write_bytes((self.home / "Garden" / "Roof.md").read_bytes())
                git(self.work, "add", "-A")
                self.allow(folder / unicodedata.normalize("NFC", copy.name))       # as the hook names it
                self.assertEqual("", self.commit(self.work))
                self.put_northwind_away()
                self.assertEqual("", self.git_says("commit", "-qm", "put away"))
                git(self.work, "mv", "archive/Northwind", "Northwind")
                self.git_says("commit", "-q", "--no-verify", "-m", "back, for the next form")

    def test_a_project_put_away_takes_its_allowance_with_it(self):
        self.whole_copy()
        (self.work / "archive").mkdir(exist_ok=True)
        os.rename(self.work / "Northwind", self.work / "archive" / "Northwind")
        self.assertEqual("", self.commit(self.work))
        self.assertNotIn("Zones/Work/archive/Northwind/Threads/Pricing/Roof.md", self.refused())

    def allowed_line(self) -> Path:
        todo = self.add(self.work / "Todo.md", "- [ ] " + ROOF)
        git(self.work, "add", "-A")
        self.allow(todo)
        self.assertEqual("", self.commit(self.work))
        return todo

    def test_another_sentence_of_the_same_file_is_refused_in_a_new_file(self):
        todo = self.allowed_line()
        for replaced in (False, True):
            if replaced:          # the same file, no more of the same source
                todo.write_text("# Work: open actions\n\n- [ ] %s\n" % self.LATER[1], encoding="utf-8")
                self.assertEqual("", self.commit(self.work))
            for place, text in (("archive/a1.md", PLUMBER), ("archive/a2.md", self.LATER[0]), ("archive/deep/a3.md", ROOF)):
                with self.subTest(place=place, replaced=replaced):
                    self.add(self.work / place, text)
                    self.assertIn("Commit refused", self.commit(self.work))
                    if text != ROOF:
                        self.assertIn("Zones/Work/" + place, self.refused())
                    git(self.work, "reset", "-q")
                    (self.work / place).unlink()

    def test_the_line_itself_moves_and_shows_as_allowed(self):
        todo = self.allowed_line()
        todo.write_text("# Work: open actions\n", encoding="utf-8")
        old = self.add(self.work / "archive" / "Todo-2026.md", "- [x] %s \u2705 2026-03-01" % ROOF)
        self.assertEqual("", self.commit(self.work))
        self.assertEqual([("warning", True)], [(f.severity, f.allowed) for f in self.full() if f.path == self.rel(old)])
        self.add(old, "- [x] Call the printer.")
        self.assertEqual("", self.commit(self.work))
        self.add(old, "- [x] " + PLUMBER)
        self.assertIn("Commit refused", self.commit(self.work))
        self.assertIn(self.rel(old), self.refused())

    def test_an_allowance_for_very_many_runs_keeps_their_number(self):
        f = check.Finding("error", "walls", "Zones/Work/Todo.md", "repeats wording from x", token="s", source="s", runs=3, files=["s"], held=frozenset((1, 2, 3)))
        self.assertRegex(check.allow_bound(f, ""), r"^runs:3:[0-9a-f]{8}:[0-9a-f]{8}(,[0-9a-f]{8}){2}$")
        with mock.patch.object(check, "RUNS_KEPT", 2):
            self.assertRegex(check.allow_bound(f, ""), r"^runs:3:[0-9a-f]{8}:$")


class TestMoreOfTheSame(Zone):
    """A file that holds two or three crossings at the last commit, and one more sentence, link or path of the same zone in this one:
    what is committed is compared with what was, each finding by itself, in any order."""
    KINDS = {"link": "See [[Zones/Home/Garden/Boiler]].", "path": "Kept at `Zones/Home/Garden/Rota.md` now.", "words": PLUMBER}
    MORE = {"words": ROOF, "link": "See [[Zones/Home/Garden/Roof]].", "path": "Kept at `Zones/Home/Garden/Roof.md` now."}
    ORDERS = [o for n in (2, 3) for o in itertools.permutations(("link", "path", "words"), n)]

    def setUp(self):
        super().setUp()
        for name, text in (("Boiler", PLUMBER), ("Rota", "Every second week."), ("Roof", ROOF)):
            self.add(self.home / "Garden" / (name + ".md"), text)
        self.assertEqual("", self.commit(self.home))
        self.start = {repo: git(repo, "rev-parse", "HEAD").strip() for repo in (self.work, self.root)}

    def again(self):
        for repo, head in self.start.items():
            git(repo, "reset", "-q", "--hard", head)
        git(self.work, "clean", "-qfd")

    def held(self, path: Path, order) -> Path:
        """`path` with those crossings, as the last commit has it."""
        self.add(path, "\n\n".join("- [x] " + self.KINDS[k] for k in order))
        git(self.work, "add", "-A")
        git(self.work, "-c", "core.hooksPath=" + os.devnull, "commit", "-qm", "fixture")
        return path

    def same_file(self, order):
        return self.held(self.work / "archive" / "old.md", order)

    def same_file_further_down(self, order):
        return self.held(self.work / "archive" / "Plan" / "Note.md", order)

    def moved_lines(self, order):
        todo = self.held(self.work / "Todo.md", order)
        now = self.work / "archive" / "Todo-2026.md"
        self.add(now, "\n\n".join("- [x] " + self.KINDS[k] for k in order))
        todo.write_text("# Work: open actions\n", encoding="utf-8")
        return now

    def put_away(self, order):
        self.held(self.work / "Northwind" / "Notes.md", order)
        (self.work / "archive").mkdir(exist_ok=True)
        os.rename(self.work / "Northwind", self.work / "archive" / "Northwind")
        return self.work / "archive" / "Northwind" / "Notes.md"

    def places(self):
        return (self.same_file, self.same_file_further_down, self.moved_lines, self.put_away)

    def test_words_of_another_file_are_refused_in_each_order(self):
        for place in self.places():
            for order in self.ORDERS:
                with self.subTest(place=place.__name__, order=order):
                    self.again()
                    self.add(place(order), self.MORE["words"])
                    said = self.commit(self.work)
                    self.assertIn("Commit refused", said)
                    self.assertIn("repeats wording", said)

    def test_a_link_or_a_path_to_another_file_is_refused(self):
        for place in self.places():
            for more in ("link", "path"):
                with self.subTest(place=place.__name__, more=more):
                    self.again()
                    self.add(place(("words", "path", "link")), self.MORE[more])
                    self.assertIn("Zones/Home/Garden/Roof", self.commit(self.work))

    def test_a_line_of_ones_own_is_committed(self):
        for place in self.places():
            with self.subTest(place=place.__name__):
                self.again()
                self.add(place(("link", "words", "path")), "Call the printer.")
                self.assertEqual("", self.commit(self.work))

    def test_with_an_allowance_in_place(self):
        origin = {"same_file": "archive/old.md", "same_file_further_down": "archive/Plan/Note.md", "moved_lines": "Todo.md", "put_away": "Northwind/Notes.md"}
        for place in self.places():
            for order in (("link", "words"), ("words", "link", "path")):
                for more in self.MORE:
                    with self.subTest(place=place.__name__, order=order, more=more):
                        self.again()
                        held = self.held
                        with mock.patch.object(self, "held", lambda path, o: (held(path, o), self.allow(self.work / origin[place.__name__]), path)[2]):
                            now = place(order)
                        self.add(now, self.MORE[more])
                        said = self.commit(self.work)
                        self.assertIn("Commit refused", said)
                        self.assertIn("repeats wording" if more == "words" else "Zones/Home/Garden/Roof", said)

    def test_reading_the_last_commit_leaves_what_is_committed(self):
        self.add(self.same_file(("words", "link")), ROOF)
        git(self.work, "add", "-A")
        kept = []
        real = check.brings_something

        def look(ws, top, findings):
            first = [(f.source, f.held) for f in findings]
            left = real(ws, top, findings)
            kept.append((first, [(f.source, f.held) for f in findings], [check.finding_rule(f) for f in left if f.path.endswith("old.md")]))
            return left
        with mock.patch.object(check, "brings_something", look):
            check.run_checks(self.root, staged=self.work)
        (first, then, left), = kept
        self.assertEqual(first, then)
        self.assertEqual(["wording"], left)

    def test_an_allowed_link_covers_that_file_and_no_other(self):
        todo = self.add(self.work / "Todo.md", self.KINDS["link"])
        git(self.work, "add", "-A")
        self.allow(todo)
        self.assertEqual("", self.commit(self.work))
        self.add(todo, "Again: [[Zones/Home/Garden/Boiler]].")
        self.assertEqual("", self.commit(self.work), "the same file, which brings nothing new")
        self.add(todo, self.MORE["link"])
        said = self.commit(self.work)
        self.assertIn("links [[Zones/Home/Garden/Roof]]", said)
        self.assertNotIn("Boiler", said)


class TestGarricksOwnText(Zone):
    def test_what_garrick_writes_into_every_zone_is_no_finding(self):
        template = self.root / "System" / "templates" / "zone"
        for zone in ("Work", "Home", "Study"):
            for name in ("Todo.md", "AGENTS.md"):
                (self.zones / zone / name).write_text((template / name).read_text(encoding="utf-8").replace("{" + "{ZONE}}", zone), encoding="utf-8")
            (self.zones / zone / "AGENTS.local.md").write_text("# %s zone\n\n%s\n" % (zone, lib.LOCAL_HEADER), encoding="utf-8")
        write(self.home / "Garden" / "Threads" / "Thread" / "Thread.md", thread_note("Garden", "Thread"))     # the only note the example could name
        self.assertEqual([], self.refused())
        self.assertEqual("", self.commit(self.work))
        # the text of an earlier release, in a list its owner has kept since
        old = ("One line per action: what, which thread it is for, and by when. An action that belongs to no thread names its party "
               "or person instead. Tick a line when it is done.")
        for zone in ("Work", "Home"):
            self.add(self.zones / zone / "Todo.md", old)
        self.assertEqual([], self.refused())

    def test_every_line_an_earlier_release_shipped_is_known(self):
        names = ("Todo.md", "AGENTS.md")
        tags = subprocess.run(["git", "tag", "--list", "v*"], cwd=str(REPO), capture_output=True, text=True).stdout.split()
        if not tags:
            self.skipTest("this clone has no tags")
        ws = check.discover(self.root, None)
        missed = set()
        for tag in tags:
            for name in names:
                got = subprocess.run(["git", "show", "%s:template/System/templates/zone/%s" % (tag, name)], cwd=str(REPO), capture_output=True, text=True)
                if got.returncode == 0:
                    left = check.without_shipped(ws, self.work, got.stdout.replace("{" + "{ZONE}}", "Work"))
                    missed |= {l for l in left.split("\n") if check.runs(l)}
        self.assertEqual(set(), missed)

    def test_a_line_of_ones_own_in_an_ignore_file_is_read(self):
        for zone in ("Work", "Home"):
            self.add(self.zones / zone / ".gitignore", "node_modules/\nbuild/\ndist/\n*.pyc\n.venv/\ncoverage/\n*.log\n.cache/")
        self.assertEqual([], self.refused(), "the same patterns are nobody's words")
        self.add(self.home / ".gitignore", "# " + PLUMBER)
        self.add(self.work / ".gitignore", "# " + PLUMBER)
        self.assertIn("Zones/Work/.gitignore", self.refused())

    def test_obsidians_own_settings_are_the_same_in_every_vault(self):
        kept = json.dumps({"enabled": ["file-explorer", "global-search", "switcher", "graph", "backlink", "canvas", "outgoing-link", "tag-pane"]}, indent=1)
        for zone, more in (("Work", ""), ("Home", "\n")):
            write(self.zones / zone / ".obsidian" / "core-plugins.json", kept + more)
        self.assertEqual([], self.refused())
        write(self.work / ".obsidian" / "Notes.md", PLUMBER + "\n")
        self.add(self.home / "Todo.md", PLUMBER)
        self.assertIn("Zones/Work/.obsidian/Notes.md", self.refused())


class TestHarnessPath(Zone):
    """A relative path that starts with a harness folder means the note's own side first."""
    PATH = ".claude/skills/pruning/SKILL.md"

    def setUp(self):
        super().setUp()
        write(self.home / "Garden" / self.PATH, "# Pruning\n")
        self.note = self.work / "Northwind" / "Threads" / "Pricing" / "Case.md"

    def says(self, text, home=None):
        self.note.write_text("# Case\n\n%s\n" % text, encoding="utf-8")
        with mock.patch.dict(os.environ, {"HOME": str(home or self.root / "nobody")}):
            return any(f.path == self.rel(self.note) for f in self.full())

    def test_only_another_walled_zone_holds_it(self):
        for text in ("See [[%s]]." % self.PATH, "See [[%s]]." % self.PATH[:-3], "See `%s`." % self.PATH, "See %s today." % self.PATH,
                     "See [it](%s)." % self.PATH):
            with self.subTest(text=text):
                self.assertTrue(self.says(text))

    def test_a_place_of_ones_own_holds_it(self):
        for base in (self.note.parent, self.work / "Northwind", self.work, self.root, self.zones / "Ventures" / "Orchard", self.work / "Harbour"):
            with self.subTest(base=base):
                write(base / self.PATH, "# Ours\n")
                self.assertFalse(self.says("See [[%s]] and `%s`." % (self.PATH, self.PATH)))
                (base / self.PATH).unlink()
        home = self.root.parent / "home"
        write(home / self.PATH, "# Mine\n")
        self.assertFalse(self.says("See [[%s]]." % self.PATH, home))
        write(self.root / "System" / "skills" / "pruning" / "SKILL.md", "# Installed\n")
        self.assertFalse(self.says("See [[%s]]." % self.PATH))

    def test_a_file_every_harness_folder_holds_names_nobodys(self):
        write(self.home / "Garden" / ".claude" / "settings.json", "{}\n")
        self.assertFalse(self.says("Set it in `.claude/settings.json`."))

    def test_the_folder_of_skills_names_nobodys(self):
        shipped = self.root / "System" / "skills"
        write(shipped / "rota" / "SKILL.md", "# Installed\n")
        text = "Skills are in `.claude/skills`, `.agents/skills`, `.claude`, .claude/skills/ and [[.claude/skills]]."
        ours = self.work / ".claude" / "skills"
        for place in (self.home, self.home / "Garden"):
            for folder in (".claude", ".agents"):
                link = place / folder / "skills"
                if link.is_dir():
                    shutil.rmtree(link)
                link.parent.mkdir(parents=True, exist_ok=True)
                link.symlink_to(shipped, target_is_directory=True)
        for name in ("the link there alone", "a folder here too"):
            with self.subTest(name):
                self.assertFalse(self.says(text))
                self.assertFalse(self.says("Read `.claude/skills/rota/SKILL.md` and `.claude/skills/rota`."))
            ours.mkdir(parents=True, exist_ok=True)
        for link in list(self.home.rglob("skills")):
            link.unlink()
        for name in ("a folder here alone", "in neither"):
            with self.subTest(name):
                self.assertFalse(self.says(text))
            if ours.is_dir():
                ours.rmdir()

    def test_a_link_to_one_installed_skill_is_nobodys_file(self):
        write(self.root / "System" / "skills" / "rota" / "SKILL.md", "# Installed\n")
        (self.home / ".claude" / "skills").mkdir(parents=True, exist_ok=True)
        (self.home / ".claude" / "skills" / "rota").symlink_to(self.root / "System" / "skills" / "rota", target_is_directory=True)
        (self.home / ".claude" / "skills" / "planting").symlink_to(self.home / "Garden", target_is_directory=True)
        self.assertFalse(self.says("Run `.claude/skills/rota` today."))
        self.assertTrue(self.says("Run `.claude/skills/planting` today."))      # a link to the zone's own material is the zone's
        for make in (lambda p: p.mkdir(parents=True), lambda p: p.symlink_to(self.work / "Northwind", target_is_directory=True)):
            here = self.work / ".claude" / "skills" / "planting"
            here.parent.mkdir(parents=True, exist_ok=True)
            make(here)
            self.assertFalse(self.says("Run `.claude/skills/planting` today."))
            here.rmdir() if not here.is_symlink() else here.unlink()

    def test_a_skill_only_another_zone_holds_is_refused_beside_an_installed_link(self):
        write(self.home / ".claude" / "skills" / "beds" / "SKILL.md", "# Beds\n")
        (self.home / ".agents").mkdir(exist_ok=True)
        (self.home / ".agents" / "skills").symlink_to(self.root / "System" / "skills", target_is_directory=True)
        (self.work / ".claude" / "skills").mkdir(parents=True, exist_ok=True)
        for path in (".claude/skills/beds/SKILL.md", self.PATH):
            with self.subTest(path):
                self.assertTrue(self.says("See `%s`." % path))

    OTHER_CASE = ("See [[.Claude/skills/pruning/SKILL.md]].", "See [[.CLAUDE/SKILLS/PRUNING/SKILL]].", "See [it](.CLAUDE/skills/pruning/SKILL.md).",
                  "See `.Claude/skills/pruning/SKILL.md`.", "See .CLAUDE/skills/pruning/SKILL.md today.")

    def test_the_folder_in_another_letter_case(self):
        for note in (self.note, self.work / "Rota.md"):
            self.note = note
            for text in self.OTHER_CASE:
                with self.subTest(note=note.name, text=text):
                    self.assertTrue(self.says(text))
        self.assertFalse(self.says("Skills are in `.Claude/Skills`; set it in `.CLAUDE/Settings.json`."))

    def test_ones_own_folder_in_another_letter_case(self):
        write(self.work / ".Claude" / "skills" / "pruning" / "SKILL.md", "# Ours\n")
        for text in self.OTHER_CASE + ("See `%s`." % self.PATH,):
            with self.subTest(text=text):
                self.assertFalse(self.says(text))

    def test_the_other_zones_folder_in_another_letter_case(self):
        shutil.rmtree(self.home / "Garden" / ".claude")
        write(self.home / "Garden" / ".Claude" / "skills" / "pruning" / "SKILL.md", "# Pruning\n")
        for text in self.OTHER_CASE + ("See `%s`." % self.PATH,):
            with self.subTest(text=text):
                self.assertTrue(self.says(text))


if __name__ == "__main__":
    unittest.main()
