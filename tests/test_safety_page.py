"""docs/try-it-safely.md says what the installer changes outside the workspace (#958).

    cd tests && python3 -m unittest test_safety_page

The page is held to install.outside_parts(): every part it turns on has a row in the page's table that names its off switch.
A part added to outside_parts() with no words on the page fails here. Nothing is installed; install.py is only read.
"""

from __future__ import annotations

import ast
import importlib.util
import re
import tempfile
import sys
import unittest
from pathlib import Path
import os

os.environ.setdefault("GARRICK_INSTALL_APP", "off")   # no run from here builds the app (test_install_app.py)

sys.dont_write_bytecode = True

REPO = Path(__file__).resolve().parent.parent
SOURCE = (REPO / "install.py").read_text(encoding="utf-8")
PAGE = REPO / "docs" / "try-it-safely.md"


def installer():
    spec = importlib.util.spec_from_file_location("garrick_install_safety", REPO / "install.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def turned_on(source):
    """(parts, turners): the parts outside_parts() reads a marker for, and the functions it turns one on with."""
    fn = next(n for n in ast.parse(source).body if isinstance(n, ast.FunctionDef) and n.name == "outside_parts")
    calls = [n for n in ast.walk(fn) if isinstance(n, ast.Call)]
    parts = [n.args[0].value for n in calls if isinstance(n.func, ast.Attribute) and n.func.attr == "get"
             and getattr(n.func.value, "id", "") == "markers"]
    turners = [n.func.id for n in calls if isinstance(n.func, ast.Name) and n.func.id.endswith("_on")]
    return parts, turners


def rows(page):
    """The rows of the table under *What is written outside the folder*."""
    section = page.split("## What is written outside the folder", 1)
    if len(section) < 2:
        return []
    return [l for l in section[1].split("\n## ", 1)[0].splitlines() if l.startswith("|") and not l.startswith("|---")][1:]


def unsaid(source, page):
    """What of outside_parts() the page does not say."""
    parts, turners = turned_on(source)
    out = []
    if len(turners) != len(parts):
        out.append("outside_parts() turns on %s but reads a switch for %s" % (turners, parts))
    for part in parts:
        if not any('"%s": false' % part in row for row in rows(page)):
            out.append("no row in the table for the part %r" % part)
    if len(rows(page)) != len(parts):
        out.append("the table has %d rows for %d parts" % (len(rows(page)), len(parts)))
    return out


class SafetyPage(unittest.TestCase):
    def setUp(self):
        self.page = PAGE.read_text(encoding="utf-8")

    def test_every_part_the_installer_turns_on_is_on_the_page(self):
        self.assertEqual([], unsaid(SOURCE, self.page))

    def test_a_new_part_with_no_words_on_the_page_fails(self):
        grown = SOURCE.replace('    return said\n\n\n# ----------------------------------------------------------------'
                               '----------- the status page',
                               '    if markers.get("dock", True):\n        said += dock_on(source)\n    return said\n\n\n'
                               '# --------------------------------------------------------------------------- the status page')
        self.assertNotEqual(SOURCE, grown, "the place to add a part was not found in install.py")
        self.assertIn("no row in the table for the part 'dock'", unsaid(grown, self.page))

    def test_the_page_names_every_place_the_installer_writes(self):
        install = installer()
        for place in ("/".join(install.KEPT_RELEASE[:-1]), "/".join(install.CLAUDE_SETTINGS_FILE),
                      "/".join(install.SIDEBAR_LINK), "/".join(install.CMUX_JSON)):
            self.assertIn("~/" + place, self.page)
        self.assertIn(".garrick-backup-", self.page)
        self.assertIn("%s=1 python3 install.py" % install.NO_OUTSIDE, self.page)

    def test_the_page_no_longer_says_that_nothing_outside_is_written(self):
        flat = re.sub(r"\s+", " ", self.page)
        for claim in ("The installer writes only inside the target folder", "changes none of it",
                      "leaves no trace anywhere else"):
            self.assertNotIn(claim, flat)

    def test_the_page_names_each_backup_as_the_installer_writes_it(self):
        install = installer()
        for target in (install.CLAUDE_SETTINGS_FILE[-1], install.CMUX_JSON[-1]):
            with tempfile.TemporaryDirectory() as tmp:
                there = Path(tmp) / target
                there.write_text("{}", encoding="utf-8")
                made = install.backup(there).name
            self.assertIn("`%s`" % re.sub(r"\d{8}-\d{6}$", "<date and time>", made), self.page)

    def test_the_page_never_says_the_installer_changes_nothing_outside_the_folder(self):
        self.assertNotIn("it changes nothing outside that folder", re.sub(r"\s+", " ", self.page))

    def test_no_page_says_the_installer_builds_the_app(self):
        for path in sorted((REPO / "docs").rglob("*.md")) + sorted((REPO / "extras").glob("*/extra.json")):
            text = path.read_text(encoding="utf-8")
            self.assertNotRegex(text, r"built by the installer|and builds (it once|the app)\b", path.relative_to(REPO).as_posix())


if __name__ == "__main__":
    unittest.main()
