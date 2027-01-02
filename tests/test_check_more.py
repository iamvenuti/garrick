"""check_more.py, the checks that are not the wall check: check.py loads it for a full check, and never for a commit (S3, 0.119.0).

    cd tests && python3 -m unittest test_check_more
"""

from __future__ import annotations
import sys
sys.dont_write_bytecode = True  # keep the repo free of __pycache__

import ast
import importlib.util
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fixtures import GIT_ENV, HAVE_GIT, commit_all, git  # noqa: E402  (puts System/tools on the path)
from walls_fixture import build  # noqa: E402

TOOLS = Path(__file__).resolve().parents[1] / "template" / "System" / "tools"
PART = "System/tools/check_more.py"
NOTE = "Zones/Work/Northwind/Threads/Pricing/crossing.md"
CROSSING = "See [[Zones/Personal/Garden/Threads/Beds/Plan]].\n"        # a note of another walled zone


def load(name, path=TOOLS / "check.py"):
    """check.py under a name of its own, as page_action.py, nurture.py and update.py each load it."""
    spec = importlib.util.spec_from_file_location(name, str(path))
    module = importlib.util.module_from_spec(spec)
    with mock.patch.dict(sys.modules, {name: module}), mock.patch.object(sys, "path", list(sys.path)):
        spec.loader.exec_module(module)
    return module


class Workspace(unittest.TestCase):
    """A workspace with its own copy of the tools, and one staged note that crosses a wall."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "Workspace"
        build(self.root)
        self.tools = self.root / "System" / "tools"
        self.tools.mkdir(parents=True, exist_ok=True)
        for f in TOOLS.glob("*.py"):
            shutil.copy(f, self.tools / f.name)
        self.part, self.opened = self.tools / "check_more.py", self.root.parent / "opened"
        env = mock.patch.dict(os.environ, GIT_ENV)
        env.start()
        self.addCleanup(env.stop)
        self.work = self.root / "Zones" / "Work"
        shutil.rmtree(self.work / ".git", ignore_errors=True)
        git(self.work, "init", "-q")
        commit_all(self.work, "start")
        (self.root / NOTE).write_text(CROSSING, encoding="utf-8")
        git(self.work, "add", "-A")

    def run_check(self, *args, cwd=None):
        done = subprocess.run([sys.executable, str(self.tools / "check.py"), "--root", str(self.root), *args], cwd=str(cwd or self.work),
                              capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=300)
        return done.returncode, done.stdout, done.stderr

    def clear(self):
        if self.part.is_dir() and not self.part.is_symlink():
            self.part.rmdir()
        elif os.path.lexists(self.part):
            self.part.unlink()

    def states(self):
        """Each thing that may stand where check_more.py should, by name: (name, what puts it there)."""
        mark = "open(%r, 'a').write('opened')\n" % str(self.opened)
        return {
            "removed": lambda: None,
            "fails when it is loaded": lambda: self.part.write_text(mark + "raise RuntimeError('broken')\n", encoding="utf-8"),
            "does not parse": lambda: self.part.write_text("def (:\n", encoding="utf-8"),
            "ends the program": lambda: self.part.write_text(mark + "raise SystemExit(0)\n", encoding="utf-8"),
            "a folder": self.part.mkdir,
            "a dangling link": lambda: self.part.symlink_to(self.root.parent / "nowhere.py"),
            "unreadable": lambda: (self.part.write_text(mark, encoding="utf-8"), self.part.chmod(0)),
            "turns the walls off": lambda: self.part.write_text(
                mark + "vars(core)['check_walls'] = vars(core)['check_walls_staged'] = lambda *a: []\n", encoding="utf-8"),
        }


@unittest.skipUnless(HAVE_GIT, "git is not installed")
class TheWallCheckNeverOpensIt(Workspace):
    COMMANDS = (("--staged", "--walls-only"), ("--staged", "--walls-only", "--json"), ("--staged", "--verbose"), ("--staged", "--ear"),
                ("--walls-only",), ("--walls-only", "--json"), ("--paths", NOTE), ("--json", "--paths", NOTE, "System/rules.md"),
                ("--changed", "HEAD"), ("allow", NOTE), ("--walls-cases",), ("--version",), ("--refusals",))

    def answers(self):
        out = {}
        for args in self.COMMANDS:
            if args[0] == "allow":       # from a terminal only, so through the function that the page calls too
                code = "import sys; sys.path.insert(0, %r); import check; print(check.allow_page(%r, %r, None, 'page'))" % (
                    str(self.tools), str(self.root), NOTE)
                done = subprocess.run([sys.executable, "-B", "-c", code], cwd=str(self.work), capture_output=True, text=True, timeout=300)
                out[args] = (done.returncode, done.stdout, done.stderr)
            else:
                shutil.rmtree(self.root / "System" / "generated" / "walls", ignore_errors=True)
                out[args] = self.run_check(*args)
        return out

    def test_the_answers_are_the_same_whatever_stands_in_its_place(self):
        want = self.answers()
        self.assertEqual(1, want[("--staged", "--walls-only")][0])
        self.assertIn("Commit refused: %s" % NOTE, want[("--staged", "--walls-only")][2])
        self.assertIn("link", want[("allow", NOTE)][1])
        for name, put in self.states().items():
            self.clear()
            put()
            with self.subTest(part=name):
                got = self.answers()
                for args in self.COMMANDS:
                    self.assertEqual(want[args], got[args], args)
                self.assertFalse(self.opened.exists(), "check_more.py was opened")

    def test_the_commit_hook_refuses_and_passes_as_before(self):
        from garrick_lib import install_wall_hook
        install_wall_hook(self.work)
        commit = lambda: subprocess.run(["git", "-C", str(self.work), "commit", "-qm", "x"], capture_output=True, text=True, timeout=300)
        for name, put in self.states().items():
            self.clear()
            put()
            with self.subTest(part=name):
                refused = commit()
                self.assertNotEqual(0, refused.returncode)
                self.assertIn("Commit refused: %s" % NOTE, refused.stderr)
        (self.root / NOTE).write_text("Nothing of another zone.\n", encoding="utf-8")
        git(self.work, "add", "-A")
        passed = commit()
        self.assertEqual(0, passed.returncode, passed.stderr)
        self.assertFalse(self.opened.exists(), "check_more.py was opened")


@unittest.skipUnless(HAVE_GIT, "git is not installed")
class AFullCheckWithoutIt(Workspace):
    def test_it_says_so_once_and_the_walls_are_checked(self):
        code, out, _ = self.run_check("--json")
        walls = [f for f in json.loads(out)["findings"] if f["check"] == "walls"]
        self.assertEqual(1, code)
        self.assertTrue(walls)
        states = self.states()
        states.pop("turns the walls off")           # it loads: what an edit of a tool can do in a full check, an edit of check.py can too
        states["unreadable"] = states["unreadable"] if os.geteuid() else states["removed"]
        for name, put in states.items():
            self.clear()
            put()
            with self.subTest(part=name):
                code, out, err = self.run_check("--json")
                self.assertEqual((1, ""), (code, err))
                found = json.loads(out)["findings"]
                said = [f for f in found if f["path"] == PART]
                self.assertEqual(1, len(said), said)
                self.assertEqual(("error", "updates"), (said[0]["severity"], said[0]["check"]))
                self.assertIn("the check stopped", said[0]["message"])       # the words by which finding_queue.walls_again() settles nothing
                self.assertEqual(walls, [f for f in found if f["check"] == "walls"])
                self.assertEqual(said, [f for f in found if "the check stopped" in f["message"]])

    def test_a_clean_workspace_is_not_called_clean(self):
        (self.root / NOTE).unlink()
        self.part.unlink()
        for args, words in (((), "stopped before most of its checks"), (("--quick",), "stopped before most of its checks"), (("--ear",), "Most checks did not run")):
            with self.subTest(args=args):
                code, out, _ = self.run_check(*args)
                self.assertEqual(1, code)
                self.assertIn(words, out)


@unittest.skipUnless(HAVE_GIT, "git is not installed")
class TwoChecksNoOtherTestHolds(Workspace):
    def test_a_zone_whose_hooks_are_elsewhere_and_a_person_page_of_another_type(self):
        git(self.work, "config", "core.hooksPath", str(self.root.parent / "other hooks"))
        page = self.root / "Wikis" / "Meetings" / "wiki" / "people" / "jo-finch.md"
        page.parent.mkdir(parents=True, exist_ok=True)
        page.write_text("---\ntype: meeting\ntitle: Jo Finch\n---\n", encoding="utf-8")
        found = json.loads(self.run_check("--json")[1])["findings"]
        self.assertEqual([("Zones/Work", "warning")], [(f["path"], f["severity"]) for f in found if f["check"] == "hooks" and "core.hooksPath" in f["message"]])
        self.assertEqual([("Wikis/Meetings/wiki/people/jo-finch.md", "warning", "`type` is 'meeting', should be person")],
                         [(f["path"], f["severity"], f["message"]) for f in found if f["check"] == "people"])


class TwoCopies(unittest.TestCase):
    def setUp(self):
        self.a, self.b = load("check_copy_a"), load("check_copy_b")

    def test_each_copy_has_a_part_of_its_own(self):
        a, b = self.a._more(), self.b._more()
        self.assertIsNot(a, b)
        self.assertIs(a, self.a._more())
        self.assertNotIn(a.__name__, sys.modules)
        for name in ("Finding", "Workspace", "_BLOBS"):
            self.assertIs(getattr(a.core, name), getattr(self.a, name))
            self.assertIs(getattr(b.core, name), getattr(self.b, name))
            self.assertIsNot(getattr(a.core, name), getattr(b.core, name))

    def test_neither_sees_the_others_caches(self):
        self.a._more().core._BLOBS["x"] = {"y": 1}          # as raw_changes() and the walls fill it
        self.assertEqual({"y": 1}, self.a._BLOBS["x"])
        self.assertNotIn("x", self.b._BLOBS)
        self.assertNotIn("x", self.b._more().core._BLOBS)

    def test_a_name_replaced_in_one_reaches_its_part_and_no_other(self):
        with mock.patch.object(self.a, "read_text", lambda path: "here"):
            self.assertEqual("here", self.a._more().core.read_text("x"))
            self.assertIsNone(self.b._more().core.read_text(Path("/nowhere/x.md")))


class TheLineBetweenThem(unittest.TestCase):
    """The two sources: what runs at a commit names nothing of the part, and the part names only what check.py has."""

    @classmethod
    def setUpClass(cls):
        cls.main = ast.parse((TOOLS / "check.py").read_text(encoding="utf-8"))
        cls.part = ast.parse((TOOLS / "check_more.py").read_text(encoding="utf-8"))
        cls.check = load("check_line")

    def reached(self, start, stop=()):
        uses = {}
        for node in self.main.body:
            names = [node.name] if isinstance(node, (ast.FunctionDef, ast.ClassDef)) else [
                t.id for t in getattr(node, "targets", [getattr(node, "target", None)]) if isinstance(t, ast.Name)]
            for name in names:
                uses.setdefault(name, set()).update(n.id for n in ast.walk(node) if isinstance(n, ast.Name))
        seen, todo = set(), list(start)
        while todo:
            name = todo.pop()
            if name in uses and name not in seen:
                seen.add(name)
                todo += [] if name in stop else uses[name]
        return seen

    def test_only_the_list_of_all_checks_leads_to_the_part(self):
        self.assertIn("_more", self.reached(["main"]))
        self.assertFalse({"_more", "_run_more"} & self.reached(["main", "allow_page", "check_walls", "check_walls_staged", "run_path_checks"], stop=("ALL_CHECKS",)))

    def test_the_part_reads_only_names_that_check_py_has(self):
        names = {n.attr for n in ast.walk(self.part) if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "core"}
        self.assertGreater(len(names), 100)
        self.assertEqual([], sorted(n for n in names if not hasattr(self.check, n)))

    def test_the_part_never_loads_check_py(self):
        named = lambda n: [a.name for a in n.names] + [getattr(n, "module", "")]
        for n in ast.walk(self.part):
            if isinstance(n, (ast.Import, ast.ImportFrom)):
                self.assertNotIn("check", named(n))
        for n in self.part.body:
            if isinstance(n, (ast.Import, ast.ImportFrom)):
                self.assertNotIn("garrick_lib", named(n))           # core has its names: the copy that check.py uses

    def test_the_part_cannot_set_a_name_of_check_py(self):
        core = self.check._more().core
        with self.assertRaises(AttributeError):
            core.decide = None
        with self.assertRaises(AttributeError):
            del core.check_walls
        self.assertTrue(callable(self.check.check_walls))

    def test_every_thin_call_finds_its_check(self):
        part = self.check._more()
        for node in self.main.body:
            if isinstance(node, ast.FunctionDef) and {"_more", "_run_more"} & {n.id for n in ast.walk(node) if isinstance(n, ast.Name)} and not node.name.startswith("_"):
                with self.subTest(name=node.name):
                    self.assertIn(node.name, ast.unparse(node.body[-1]) if hasattr(ast, "unparse") else ast.dump(node.body[-1]))
                    self.assertTrue(callable(getattr(part, node.name)))


if __name__ == "__main__":
    unittest.main()
