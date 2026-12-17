"""The page's busy script (reload-0860, V1), and the app that no longer holds a page (0.97.0, P7b).

    cd tests && python3 -m unittest test_page_hold

The page still carries its script for a browser and the plugin: what it is and may do is read here. Garrick.app holds no web
view since 0.97.0, so there is no reload to hold: the hold, its subtitles and the generation check went with AppPage.swift.
"""

from __future__ import annotations

import datetime as dt
import importlib.util
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

from fixtures import build_workspace  # noqa: E402
import app_source

REPO = Path(__file__).resolve().parent.parent
STATUS = REPO / "extras" / "status" / "status.py"
SWIFT = app_source.read(REPO / "extras" / "status" / "app")


def _load():
    spec = importlib.util.spec_from_file_location("garrick_status_hold", str(STATUS))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


status = _load()
NOW = dt.datetime(2026, 11, 20, 9, 0, 0)


import fake_cmux  # noqa: E402


def setUpModule():
    fake_cmux.start()          # the page asks cmux which sessions are open: it gets a fake, never an installed one


def tearDownModule():
    fake_cmux.stop()


class TheAppHoldsNoPage(unittest.TestCase):
    """0.97.0 (P7b): the window loads no page, so nothing is held, no subtitle says a newer page waits, and no generation is read."""

    def test_the_hold_its_words_and_the_generation_check_are_gone(self):
        self.assertFalse((REPO / "extras" / "status" / "app" / "AppPage.swift").exists())
        for gone in ("A newer page is waiting", "pageWaitingHint", "func setBusy(", "func refusedWhileHeld(", "func pageGeneration(", "clearHold()",
                     "This page did not rebuild"):
            self.assertNotIn(gone, SWIFT)

    def test_a_busy_message_has_no_receiver_in_the_app(self):
        self.assertNotIn('body["busy"]', SWIFT)


if __name__ == "__main__":
    unittest.main()
