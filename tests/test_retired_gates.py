"""The page gates that retired with the page (0.98.0, P7l), each named with what replaces it.

    cd tests && python3 -m unittest test_retired_gates

No build writes System/generated/status.html since 0.98.0, so the gates that read the built page retire. `retired_gates.json`
names each one: a whole test module or tool, a gate script outside the repository, and every test method that went with the
page's code (P7j), each with its replacement (the helper's documents against the last tag's, the app's `--drive` dumps against
the last tag's app, or the Settings window against the last tag's window) or the reason nothing replaces it. Held here:

    rows          every row names a replacement of a kind the table defines, says why in words of its own (no two groups of
                  methods share a reason), and names only tests and tools that exist; only `none` and `untested` may name none
    gone          a retired module or tool is not in the repository, and the shard map runs it nowhere
    named         a test module or tool that the last tag had and this tree has not has a row (read from the tag when the clone
                  has it, and from tests/shard-times.json, the modules CI last timed, whether or not it does)
    methods       each method a group names is gone from its module
    listed        every test method the last tag had and this tree lacks, module by module, is named in a group (review M3: a
                  row that is missing is found, not only a row that is wrong); read from the tag, so a clone with no tags skips it
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import unittest
from collections import Counter
from pathlib import Path

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
TABLE = HERE / "retired_gates.json"
KINDS = ("helper", "drive", "window", "test", "none", "untested")     # the kinds the table must define; it may define no other
EMPTY_KINDS = ("none", "untested")                                   # the only kinds whose rows may name no test or tool
BY = ("builder-0980", "callers-0980", "fixa-0980", "fixb-0980", "fixc-0980", "fixe-0980")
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
        kinds = self.table["replacements"]
        self.assertEqual(set(KINDS), set(kinds))
        for kind, said in kinds.items():
            self.assertGreater(len(said), 40, kind)
        for row in self.table["files"] + self.table["methods"]:
            name = row.get("name") or row.get("module")
            self.assertIn(row["replacement"], kinds, "%s names a kind the table does not define" % name)
            self.assertGreater(len(row["why"]), 40, name)
            self.assertIn(row["by"], BY, name)
            if row["replacement"] not in EMPTY_KINDS:
                self.assertTrue(row["held_by"], "%s names no test or tool that holds its replacement" % name)
            for held in row["held_by"]:
                self.assertRegex(held, r"^(tests|tools)/[\w./-]+$", "%s: %s is not a test or a tool" % (name, held))
                self.assertTrue((REPO / held).is_file(), "%s names %s, which is not in the repository" % (name, held))

    def test_each_group_of_methods_says_its_own_reason(self):
        seen = {}
        for group in self.table["methods"]:
            self.assertNotIn(group["why"], seen, "%s shares its reason with %s" % (group["module"], seen.get(group["why"])))
            seen[group["why"]] = group["module"]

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
            for name in set(group["methods"]):
                pattern = re.compile(r"^\s*def %s\(" % re.escape(name), re.M)
                listed = group["methods"].count(name)
                before = max(len(pattern.findall(then.stdout)), listed)        # a method this release added and then removed counts too
                self.assertLessEqual(len(pattern.findall(now)), before - listed, "%s still defines %s" % (module, name))


def methods_of(text: str) -> Counter:
    return Counter(re.findall(r"^\s*def (test_\w+)\(", text, re.M))


class EveryRemovedMethodIsListed(unittest.TestCase):
    """Review M3: the table must find a removed method it does not name, not only hold the ones it names."""

    def test_every_method_the_last_tag_had_and_this_tree_lacks_is_named(self):
        listed = subprocess.run(["git", "-C", str(REPO), "ls-tree", "--name-only", LAST_TAG, "tests/"], capture_output=True, text=True)
        if listed.returncode != 0:
            self.skipTest("%s is not in this clone" % LAST_TAG)
        named = {}
        for group in load()["methods"]:
            named.setdefault(group["module"], Counter()).update(group["methods"])
        missing = []
        for module in (p for p in listed.stdout.split() if re.match(r"^tests/test_\w+\.py$", p)):
            then = subprocess.run(["git", "-C", str(REPO), "show", "%s:%s" % (LAST_TAG, module)], capture_output=True, text=True)
            before = methods_of(then.stdout)
            now = methods_of((REPO / module).read_text(encoding="utf-8")) if (REPO / module).is_file() else Counter()
            for name, count in before.items():
                gone = count - now.get(name, 0)
                if gone > named.get(module, Counter()).get(name, 0):
                    missing.append("%s %s" % (module, name))
        self.assertEqual([], missing, "%d removed test methods are in no row of %s" % (len(missing), TABLE.name))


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
