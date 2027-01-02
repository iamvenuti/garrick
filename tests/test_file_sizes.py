"""The longest shipped files may not grow without a decision (0.119.0).

An assistant reads a file to change it, so a long one costs at every change. Each shipped code file of more than LONG lines stands in LIMITS
with the most lines it may have: its size after 0.119.0, up to the next hundred, so that a repair still fits. A test that fails here asks for
one of two things: move a section into a file of its own, as `page_action.py`, `check.py` and `update.py` do it, or raise the number in the
same commit and say there why the file has to grow.
"""

import subprocess
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
CODE = (".py", ".swift", ".js", ".sh")
NOT_SHIPPED = ("tests/", "tools/", "examples/", "presentation/", "docs/", ".github/")
LONG = 2000
LIMITS = {
    "extras/status/page_action.py": 7800,
    "template/System/tools/check.py": 5600,     # 0.120.0: the files of a zone that are in no project; the commit hook needs this code without check_more.py
    "template/System/tools/garrick_lib.py": 4900,
    "update.py": 4500,            # 0.120.0: what an open merge or a file changed by hand asks of a commit stands beside the commits it guards
    "template/System/tools/check_more.py": 4200,
    "template/System/tools/nurture.py": 3200,
    "extras/status/ask.py": 3100,
    "template/System/tools/scaffold.py": 3100,
    "template/System/tools/recall.py": 2500,
    "extras/status/finding_queue.py": 2400,
    "extras/status/app/AppSettingsViews.swift": 2400,
    "extras/status/status_reads.py": 2300,
    "template/System/tools/recover.py": 2300,
    "template/System/tools/fade.py": 2100,
}


def shipped():
    """{path: lines} of each code file that a user gets: in the download, and no test."""
    names = subprocess.run(["git", "ls-files", "-z"], cwd=str(REPO), capture_output=True, text=True, check=True).stdout.split("\0")
    return {n: len((REPO / n).read_bytes().splitlines()) for n in names
            if n.endswith(CODE) and not n.startswith(NOT_SHIPPED) and "/tests/" not in n and (REPO / n).is_file()}


class TestFileSizes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sizes = shipped()

    def test_no_long_file_grows_past_its_limit(self):
        for name, most in LIMITS.items():
            with self.subTest(name):
                self.assertIn(name, self.sizes, "it is gone: take its row out")
                self.assertLessEqual(self.sizes[name], most, "%s has %d lines and may have %d" % (name, self.sizes[name], most))

    def test_no_other_file_becomes_a_long_one(self):
        self.assertEqual({}, {n: s for n, s in self.sizes.items() if s > LONG and n not in LIMITS})

    def test_a_file_that_became_shorter_gets_a_lower_limit(self):
        """A limit far above the file would let it grow back unseen."""
        for name, most in LIMITS.items():
            with self.subTest(name):
                self.assertGreater(self.sizes.get(name, 0), most - 500, "lower the limit of %s, or take its row out below %d lines" % (name, LONG))


if __name__ == "__main__":
    unittest.main()
