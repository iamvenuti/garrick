"""The page gates that retired with the page (0.98.0, P7l), each named with what replaces it.

    cd tests && python3 -m unittest test_retired_gates

No build writes System/generated/status.html since 0.98.0, so the gates that read the built page retire. `retired_gates.json`
names each one: a whole test module or tool, a gate script outside the repository, and every test method that went with the
page's code (P7j), each with its replacement (the helper's documents against the last tag's, the app's `--drive` dumps against
the last tag's app, or the Settings window against the last tag's window) or the reason nothing replaces it. Held here:

    rows          every row names a replacement of a known kind, says why, and names only tests and tools that exist
    gone          a retired module or tool is not in the repository, and the shard map runs it nowhere
    named         a test module or tool that the last tag had and this tree has not has a row (read from the tag when the clone
                  has it, and from tests/shard-times.json, the modules CI last timed, whether or not it does)
    methods       each removed method is named under its module, and the module no longer defines it (the three of builder-0980's
                  fix round, marked `fix_round`, may still stand until that round is merged)
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
TABLE = HERE / "retired_gates.json"
KINDS = ("helper", "drive", "window", "none")
LAST_TAG = "v0.97.0"            # the release before the page retired
# Kept on purpose: `--via page` names a right, not the web view (the plan's P7l).
KEPT = ("tests/test_page_route.py",)

sys.path.insert(0, str(HERE))
import shard  # noqa: E402


def load() -> dict:
    return json.loads(TABLE.read_text(encoding="utf-8"))


def path_of(name: str):
    """The repository path a row names, or None for a gate script that was never in the repository."""
    first = name.split(" ", 1)[0]
    return first if re.match(r"^(tests|tools)/[\w./-]+$", first) else None


def mapped_modules() -> set:
    names = set(shard.FULL_ONLY)
    for mods in shard.TOUCH_MAP.values():
        names.update(mods)
    return names


class TheTable(unittest.TestCase):
    def setUp(self):
        self.table = load()

    def test_every_row_names_a_replacement_and_says_why(self):
        self.assertEqual(set(KINDS), set(self.table["replacements"]))
        for row in self.table["files"] + self.table["methods"]:
            name = row.get("name") or row.get("module")
            self.assertIn(row["replacement"], KINDS, name)
            self.assertGreater(len(row["why"]), 40, name)
            self.assertIn(row["by"], ("builder-0980", "callers-0980"), name)
            if row["replacement"] != "none":
                self.assertTrue(row["held_by"], "%s names no test or tool that holds its replacement" % name)
            for held in row["held_by"]:
                self.assertTrue((REPO / held).is_file(), "%s names %s, which is not in the repository" % (name, held))

    def test_a_retired_file_is_gone_and_runs_nowhere(self):
        mapped = mapped_modules()
        for row in self.table["files"]:
            rel = path_of(row["name"])
            if rel is None or "(" in row["name"]:
                continue                  # a gate script outside the repository, or a part of a file that stays
            self.assertFalse((REPO / rel).exists(), "%s is retired but still in the repository" % rel)
            self.assertNotIn(Path(rel).stem, mapped, "%s is retired but the shard map still runs it" % rel)
            self.assertNotIn(rel, KEPT)

    def test_the_route_test_stays(self):
        for rel in KEPT:
            self.assertTrue((REPO / rel).is_file(), rel)
            self.assertNotIn(rel, [path_of(r["name"]) for r in self.table["files"]])

    def test_each_removed_method_is_named_under_its_module_and_gone_from_it(self):
        """builder-0980's list names methods without their class, and a name can stand in two classes of one module: a name is
        gone when the module defines it fewer times than the last tag did (or than the list names it, for a method this release
        added), by as many times as the list names it."""
        retired = {path_of(r["name"]) for r in self.table["files"]}
        for group in self.table["methods"]:
            module = group["module"]
            self.assertTrue(group["methods"], module)
            for name in group["methods"]:
                self.assertTrue(name.startswith("test_"), (module, name))
            path = REPO / module
            if not path.exists():
                self.assertIn(module, retired, "%s is gone but has no row of its own" % module)
                continue
            then = subprocess.run(["git", "-C", str(REPO), "show", "%s:%s" % (LAST_TAG, module)], capture_output=True, text=True)
            if then.returncode != 0:
                continue                  # a clone with no tags (CI's shards): the counts cannot be read
            now = path.read_text(encoding="utf-8")
            if group.get("fix_round"):
                # builder-0980's fix round retires these; this branch may be read before that round is merged into it
                for name in group["methods"]:
                    self.assertLessEqual(len(re.findall(r"^\s*def %s\(" % re.escape(name), now, re.M)), 1, (module, name))
                continue
            for name in set(group["methods"]):
                pattern = re.compile(r"^\s*def %s\(" % re.escape(name), re.M)
                listed = group["methods"].count(name)
                before = max(len(pattern.findall(then.stdout)), listed)        # a method this release added and then removed counts too
                self.assertLessEqual(len(pattern.findall(now)), before - listed, "%s still defines %s" % (module, name))


class EveryRetiredModuleHasARow(unittest.TestCase):
    """A test module or tool that left the repository with the page has a row: a retired gate with no named replacement fails here."""

    def rows(self) -> set:
        return {path_of(r["name"]) for r in load()["files"]} - {None}

    def test_the_modules_ci_last_timed_that_are_gone_have_a_row(self):
        times = json.loads((HERE / "shard-times.json").read_text(encoding="utf-8"))
        names = times.get("modules", times) if isinstance(times, dict) else {}
        gone = sorted("tests/%s.py" % n for n in names if n.startswith("test_") and not (HERE / ("%s.py" % n)).exists())
        self.assertEqual([], [g for g in gone if g not in self.rows()])

    def test_the_modules_and_tools_the_last_tag_had_that_are_gone_have_a_row(self):
        listed = subprocess.run(["git", "-C", str(REPO), "ls-tree", "--name-only", LAST_TAG, "tests/", "tools/"],
                                capture_output=True, text=True)
        if listed.returncode != 0:
            self.skipTest("%s is not in this clone" % LAST_TAG)
        then = [p for p in listed.stdout.split() if re.match(r"^(tests/test_\w+\.py|tests/\w+\.json|tools/\w+\.py)$", p)]
        gone = sorted(p for p in then if not (REPO / p).exists())
        self.assertTrue(gone, "nothing of %s's tests or tools is gone: the tag is not the one before the page retired" % LAST_TAG)
        self.assertEqual([], [g for g in gone if g not in self.rows()])


if __name__ == "__main__":
    unittest.main()
