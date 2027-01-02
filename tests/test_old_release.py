"""An installed Garrick more than 30 days old, while nobody looks for newer ones, is said in Settings' About and on the Status tab, with the
day from the workspace's own changelog and no call to the network (0.120.0, A1, #1081).

    cd tests && python3 -m unittest test_old_release
"""

import datetime as dt
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

from fixtures import write  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "template" / "System" / "tools"))
import view_settings  # noqa: E402
import view_status  # noqa: E402

MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")


def said(day: dt.date) -> str:
    return "%d %s%s" % (day.day, MONTHS[day.month - 1], "" if day.year == dt.date.today().year else " %d" % day.year)


class OldRelease(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, str(self.root), True)
        shutil.copytree(REPO / "template" / "System" / "tools", self.root / "System" / "tools", ignore=shutil.ignore_patterns("__pycache__"))
        self.today = dt.date.today()

    def install(self, age, settings="{}", heading=None):
        day = self.today - dt.timedelta(days=age)
        write(self.root / "System" / "garrick-changelog.md",
              "# Changelog\n\n## [Unreleased]\n\n## [%s\n\n## [0.1.0] - 2020-01-01\n" % (heading or "0.5.0] - %s" % day.isoformat()))
        write(self.root / "System" / "garrick-settings.json", settings)
        return day

    def both(self):
        """What About's document and the Status tab's hold, with no call to the network."""
        with mock.patch("socket.socket.connect", side_effect=AssertionError("a call to the network")):
            about = view_settings.release(self.root).get("from")
            status = view_status.document(self.root, self.root / "jobs", dt.datetime.now(), self.root / "agents").get("from")
        self.assertEqual(about, status)
        return about

    def test_a_release_older_than_thirty_days_is_said_by_its_day(self):
        for age in (31, 400):
            with self.subTest(age):
                day = self.install(age)
                self.assertEqual(said(day), self.both())

    def test_thirty_days_or_fewer_is_not_said(self):
        for age in (0, 30):
            with self.subTest(age):
                self.install(age)
                self.assertEqual("", self.both())

    def test_with_the_notice_on_it_is_not_said(self):
        self.install(90, settings='{"release-notice": true}')
        self.assertEqual("", self.both())

    def test_a_changelog_or_a_date_that_does_not_read_says_nothing(self):
        for heading in ("0.5.0]", "0.5.0] - 2026-13-40", "0.5.0] - last spring"):
            with self.subTest(heading):
                self.install(90, heading=heading)
                self.assertEqual("", self.both())
        (self.root / "System" / "garrick-changelog.md").unlink()
        self.assertEqual("", self.both())


if __name__ == "__main__":
    unittest.main()
