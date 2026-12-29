"""The read helper reaches a workspace, with no entry of its own in the installer or the updater (0.88.0).

    cd tests && python3 -m unittest test_live_packaging

The status extra is copied whole (`EXTRAS` in `install.py`) and updated whole (`update.extras_shipped`), so `extras/status/live.py`
needs no line in either: this test holds that, so a later change that lists the extra's files one by one cannot drop it.
"""
from __future__ import annotations

import importlib.util
import stat
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
import update  # noqa: E402
import os

os.environ.setdefault("GARRICK_INSTALL_APP", "off")   # no run from here builds the app (test_install_app.py)

spec = importlib.util.spec_from_file_location("garrick_install_for_live", str(REPO / "install.py"))
install = importlib.util.module_from_spec(spec)
spec.loader.exec_module(install)


class TestLiveShips(unittest.TestCase):
    def test_the_install_copies_the_status_extra_whole_so_the_helper_goes_with_it(self):
        place = {name: places for name, _, places in install.EXTRAS}["status"]
        self.assertIn(("extras/status", "System/status", ()), place)

    def test_an_update_puts_the_helper_where_the_install_does(self):
        shipped = update.extras_shipped(["status"])
        self.assertIn("System/status/live.py", shipped)
        data, mode = shipped["System/status/live.py"]
        self.assertEqual((REPO / "extras" / "status" / "live.py").read_bytes(), data)
        self.assertEqual("System/status/live.py", update.extra_place("extras/status/live.py"))

    def test_the_helper_sits_beside_the_page_so_it_finds_the_core_the_way_the_page_does(self):
        # extras/status/live.py looks in System/tools of the workspace, then ../tools beside the extra, then the clone's template.
        text = (REPO / "extras" / "status" / "live.py").read_text(encoding="utf-8")
        self.assertIn('ws / "System" / "tools"', text)
        self.assertIn('here.parent / "tools"', text)
        self.assertIn('"template" / "System" / "tools"', text)

    def test_the_helper_is_an_ordinary_file_not_a_program_the_system_runs_by_itself(self):
        mode = (REPO / "extras" / "status" / "live.py").stat().st_mode
        self.assertFalse(mode & stat.S_IXUSR)


if __name__ == "__main__":
    unittest.main()
