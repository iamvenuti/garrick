"""The parts of page_action.py: sections that stand in files of their own beside it (its PARTS).

    python3 -m unittest discover -s tests -p test_page_parts.py

What the main file promises of them: one that is missing or does not load refuses its own actions, in a plain sentence, writes nothing and
stops no other action; each loaded copy of page_action.py has parts of its own; a name replaced in the main file is replaced for the
part; and a process that has page_action.py in memory never takes up a part of another version.
"""

from __future__ import annotations

import ast
import hashlib
import importlib.util
import json
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

import page_source  # noqa: E402
from fixtures import write  # noqa: E402
from test_extract import manifest  # noqa: E402
from test_page_action import ActionCase, git  # noqa: E402
from test_work_files import NOTE, Stored  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
STATUS = REPO / "extras" / "status"
# Each part's own actions, as the page sends them: every verb that act() gives to a function of that file.
ACTIONS = {
    "page_updates.py": [{"verb": "release-check"}, {"verb": "release-update"}, {"verb": "release-update", "held": "commit"},
                        {"verb": "band-update"}, {"verb": "hooks-refresh"}],
    "page_walls.py": [{"verb": "walls-look", "place": "Zones/Work"}, {"verb": "walls-look", "place": "Zones/Work", "path": "Zones/Work/Todo.md"},
                      {"verb": "walls-allow", "path": "Zones/Work/Todo.md", "id": "0123456789", "blob": "a" * 40},
                      {"verb": "walls-unallow", "path": "Zones/Work/Todo.md", "id": "0123456789"}],
    "page_files.py": [dict({"zone": "Work", "file": "Acme Review/Threads/Pricing/Pricing.md"}, **more) for more in (
        {"verb": "files", "do": "copy"}, {"verb": "files", "do": "refresh"}, {"verb": "files", "do": "move"}, {"verb": "files", "do": "undo"},
        {"verb": "files", "do": "delete-copy"}, {"verb": "files-stop"}, {"verb": "files-progress"}, {"verb": "work-file", "do": "finder"})],
}
OLD_RELEASES = "test_update.py"     # it runs page_action.py of 0.104.0, which was one file


def load(name, status=STATUS):
    spec = importlib.util.spec_from_file_location(name, str(Path(status) / "page_action.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def copy_status(to):
    """The extra's own Python files, as an install puts them in System/status."""
    to.mkdir(parents=True)
    for f in STATUS.glob("*.py"):
        shutil.copy2(f, to / f.name)
    return to


def every_file(root):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(root.rglob("*")) if p.is_file() and not p.is_symlink()}


class TestALinkToTheFile(unittest.TestCase):
    def test_page_action_loaded_through_a_link_finds_its_parts(self):
        with tempfile.TemporaryDirectory() as tmp:
            link = Path(tmp) / "page_action.py"
            link.symlink_to(STATUS / "page_action.py")
            module = load("page_action_linked", tmp)
        self.assertEqual([], [name for name, part in module._PARTS.items() if part is None])


class TestThePartsAsText(unittest.TestCase):
    def test_every_part_is_listed_and_is_there(self):
        self.assertEqual(sorted(ACTIONS), sorted(page_source.parts()))
        for name in page_source.parts():
            self.assertTrue((STATUS / name).is_file(), name)

    def test_a_part_never_imports_its_main_file(self):
        for name in page_source.parts():
            for node in ast.walk(ast.parse((STATUS / name).read_text(encoding="utf-8"))):
                names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module] if isinstance(node, ast.ImportFrom) else []
                self.assertNotIn("page_action", names, name)

    def test_every_name_a_part_reads_from_the_main_file_is_there(self):
        """`core.<name>` is looked up when the line runs, so a name that is not there would fail only then."""
        main = load("garrick_parts_names")
        for name in page_source.parts():
            tree = ast.parse((STATUS / name).read_text(encoding="utf-8"))
            read = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "core"}
            self.assertTrue(read, name)
            self.assertEqual([], sorted(k for k in read if k not in vars(main)), name)

    def test_a_part_reads_no_name_that_nobody_gives_it(self):
        """A name of the main file written without `core.` would fail only when its line runs."""
        import builtins
        import symtable
        for name in page_source.parts():
            text = (STATUS / name).read_text(encoding="utf-8")
            top = symtable.symtable(text, name, "exec")
            have = {s.get_name() for s in top.get_symbols() if s.is_assigned() or s.is_imported() or s.is_namespace()} | set(dir(builtins)) | {"core", "__file__"}
            todo, missing = [top], set()
            while todo:
                table = todo.pop()
                todo += table.get_children()
                missing |= {s.get_name() for s in table.get_symbols() if s.is_referenced() and (s.is_global() or table is top)} - have
            self.assertEqual(set(), missing, name)

    def test_no_test_replaces_a_name_where_its_part_does_not_read_it(self):
        """A moved function calls another of its part by its plain name. A test that replaces that one in the main file replaces the thin
        call there, or nothing at all, and then proves nothing: page_source.replace() is for it. A name that the main file reads too, for
        an action of its own, may be replaced there for a test of that action."""
        thin = {n for name in page_source.parts() for n in vars(load("garrick_parts_thin")._PARTS[name])}
        main = {n.id for d in ast.parse((STATUS / "page_action.py").read_text(encoding="utf-8")).body if getattr(d, "name", "") not in thin
                for n in ast.walk(d) if isinstance(n, ast.Name)}
        for name in page_source.parts():
            tree = ast.parse((STATUS / name).read_text(encoding="utf-8"))
            defined = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
            inside = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)} & defined - main
            self.assertTrue(inside & defined, name)
            wrong = re.compile(r"patch\.object\((?:self\.|cls\.)?(?:pa|page), [\"'](%s)[\"']" % "|".join(sorted(inside)))
            for test in sorted((REPO / "tests").glob("*.py")) + sorted((REPO / "extras" / "remote" / "tests").glob("*.py")):
                if test.name not in ("page_source.py", OLD_RELEASES):
                    self.assertEqual([], wrong.findall(test.read_text(encoding="utf-8")), test.name)


class TestAPartThatIsNotThere(ActionCase):
    def without(self, name, text=None):
        status = copy_status(self.root / "System" / "status")
        (status / name).unlink()
        if text is not None:
            (status / name).write_text(text, encoding="utf-8")
        return load("garrick_parts_without", status)

    def refuses(self, name, text=None):
        pa = self.without(name, text)
        before, log = every_file(self.root), git(self.work, "rev-parse", "HEAD")
        for req in ACTIONS[name]:
            with self.subTest(part=name, verb=req["verb"], do=req.get("do")):
                out, _, why = pa.perform(self.root, dict(req), via="page")
                self.assertEqual((False, out["say"]), (out["ok"], why))             # a refusal like any other, and no fault
                self.assertIn("System/status/%s is missing or does not load, so nothing was done" % name, out["say"])
                self.assertIn("ask your assistant to update Garrick again", out["say"])
        self.assertEqual(before, every_file(self.root))
        self.assertEqual(log, git(self.work, "rev-parse", "HEAD"))
        return pa

    def others_work(self, pa, name):
        """An action of the main file, then one of each other part, which gets as far as its own words."""
        out = pa.perform(self.root, {"verb": "todo-done", "zone": "Work", "file": "Todo.md", "key": self.key("Send the revised")}, via="page")[0]
        self.assertEqual("Done: Send the revised terms", out["say"])
        out = pa.perform(self.root, {"verb": "note-read", "path": "Zones/Work/Todo.md"}, via="page")[0]
        self.assertTrue(out["ok"], out)
        for other, reqs in ACTIONS.items():
            if other != name:
                out = pa.perform(self.root, dict(reqs[0]), via="page")[0]
                self.assertNotIn("does not load", out["say"], other)

    def test_a_missing_part_refuses_its_own_actions_and_no_other(self):
        for name in page_source.parts():
            with self.subTest(name):
                self.others_work(self.refuses(name), name)
                shutil.rmtree(self.root / "System" / "status")
                git(self.work, "reset", "-q", "--hard", "HEAD~1")

    def test_a_part_cut_short_is_as_one_that_is_missing(self):
        for name in page_source.parts():
            with self.subTest(name):
                self.refuses(name, "def half(:\n")
                shutil.rmtree(self.root / "System" / "status")


class TestWithoutTheFilesPart(Stored):
    """Continue, Stop using and Preview ask page_files.py's functions too, and only a work with a folder of files needs the part."""

    def setUp(self):
        super().setUp()
        status = copy_status(self.root / "System" / "status")
        (status / "page_files.py").unlink()
        self.pa = load("garrick_parts_no_files", status)

    def ask(self, **req):
        return self.pa.perform(self.root, req, via="page")[0]

    def test_a_work_with_a_folder_is_refused_and_nothing_is_written(self):
        # A moved work: stopping its use would first put its files back. Its folder on the drive is as this test left it.
        self.files_act("move")
        self.before = manifest(self.drive)
        head, before = self.git("rev-parse", "HEAD"), every_file(self.root)
        for verb in ("continue", "stop-using"):
            with self.subTest(verb):
                out = self.ask(verb=verb, zone="Work", file=NOTE)
                self.assertFalse(out["ok"])
                self.assertIn("System/status/page_files.py is missing or does not load, so nothing was done", out["say"])
        self.assertEqual((head, before), (self.git("rev-parse", "HEAD"), every_file(self.root)))
        self.assertEqual([], [c for c in self.calls() if "--resume" in json.dumps(c)])

    def test_any_other_work_goes_on(self):
        acme = "Acme Review/Threads/Pricing/Pricing.md"
        out = self.ask(verb="continue", zone="Work", file=acme)
        self.assertTrue(out["ok"], out)
        out = self.ask(verb="stop-using", zone="Work", file=acme)
        self.assertTrue(out["ok"], out)
        write(self.work / "Big.md", "x" * 500000)
        self.assertIn("is too large to preview here (500 KB)", self.ask(verb="note-read", path="Zones/Work/Big.md")["say"])
        self.assertTrue(self.ask(verb="note-open", path="Zones/Work/Todo.md")["ok"])
        self.assertEqual(1, len(self.opens()))


class TestTwoCopies(unittest.TestCase):
    """page_action.py runs under several names in one process, and a class or a cache of one copy is not the other's."""

    def setUp(self):
        self.one, self.two = load("garrick_page_action"), load("garrick_tidy_page_action")

    def test_each_copy_has_its_own_parts_and_none_is_a_module_others_can_import(self):
        for name in page_source.parts():
            a, b = self.one._PARTS[name], self.two._PARTS[name]
            self.assertIsNot(a, b)
            self.assertIs(a.core.Refused, self.one.Refused)
            self.assertIs(b.core.Refused, self.two.Refused)
            self.assertNotIn(a.__name__, sys.modules)
            self.assertNotIn(name[:-3], sys.modules)

    def test_a_refusal_of_one_is_not_caught_as_the_others(self):
        for pa, other in ((self.one, self.two), (self.two, self.one)):
            with self.assertRaises(pa.Refused) as caught:
                pa.release_update(Path("/nowhere"), "everything")
            self.assertNotIsInstance(caught.exception, other.Refused)

    def test_each_copy_keeps_its_own_work_files(self):
        """_WF, the one thing a part keeps between two actions."""
        self.assertFalse(hasattr(self.one, "_WF"))
        self.assertIsNone(self.one._PARTS["page_files.py"]._WF)
        kept = self.one.work_files_lib()
        self.assertIs(kept, self.one.work_files_lib())
        self.assertIsNone(self.two._PARTS["page_files.py"]._WF)
        self.assertIsNot(kept, self.two.work_files_lib())

    def test_a_name_replaced_or_set_in_one_reaches_its_own_part_alone(self):
        for name in page_source.parts():
            a, b = self.one._PARTS[name], self.two._PARTS[name]
            with mock.patch.object(self.one, "Refused", "replaced"):
                self.assertEqual("replaced", a.core.Refused)
                self.assertIs(self.two.Refused, b.core.Refused)
            a.core.SET_BY_A_PART = name
            self.assertEqual(name, self.one.SET_BY_A_PART)
            self.assertFalse(hasattr(self.two, "SET_BY_A_PART"))
            with self.assertRaises(AttributeError):
                a.core.no_such_name


class TestAnUpdateUnderARunningProcess(ActionCase):
    def test_a_copy_in_memory_keeps_the_parts_it_came_with(self):
        status = copy_status(self.root / "System" / "status")
        pa = load("garrick_parts_long_lived", status)
        for name in page_source.parts():
            (status / name).write_text("raise RuntimeError('a part of a later version')\n", encoding="utf-8")
        for name, reqs in ACTIONS.items():
            out = pa.perform(self.root, dict(reqs[0]), via="page")[0]
            self.assertNotRegex(out["say"], "does not load|later version", name)


if __name__ == "__main__":
    unittest.main()
