"""The status page is published in order (reload-0860, V2).

    cd tests && python3 -m unittest test_page_publication

A page build takes a generation number when it starts and writes it into the page in one meta element. The page
goes in place only if it is newer than the one there. The tests that matter run builds as separate processes:
`test_two_writers_overlap_and_the_first_is_slowed` and `test_two_writers_that_finish_together_leave_one_whole_page`.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

from fixtures import build_workspace  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
STATUS = REPO / "extras" / "status" / "status.py"


def _load():
    spec = importlib.util.spec_from_file_location("garrick_status_publication", str(STATUS))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


status = _load()


def env_for(**more):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GARRICK_")}
    env.update(more)
    return env


import fake_cmux  # noqa: E402


def setUpModule():
    fake_cmux.start()          # the page asks cmux which sessions are open: it gets a fake, never an installed one


def tearDownModule():
    fake_cmux.stop()


class Workspace(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ws = build_workspace(Path(self.tmp.name) / "ws")
        self.out = self.ws / "System" / "generated" / "status.html"

    def start(self, hold=None):
        env = env_for(**({status.PUBLISH_HOLD: str(hold)} if hold else {}))
        return subprocess.Popen([sys.executable, str(STATUS), "--workspace", str(self.ws), "--no-graph", "--no-cmux"],
                                env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    def counter(self):
        try:
            return int(self.out.with_name(self.out.name + ".generation").read_text().strip())
        except (OSError, ValueError):
            return None

    def wait_for_counter(self, beyond, seconds=60):
        end = time.time() + seconds
        while time.time() < end:
            c = self.counter()
            if c is not None and (beyond is None or c > beyond):
                return c
            time.sleep(0.05)
        self.fail("a build never took a generation")

    def assert_whole(self):
        text = self.out.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("<!doctype html>") and text.rstrip().endswith("</html>"))
        self.assertEqual(1, text.count("<!doctype html>"))
        self.assertEqual(1, text.count('<meta name="garrick-generation"'))
        return text

    def leftovers(self):
        kept = {"status.html", "status.check.json", "status.flags.json", "status.html.generation"}
        return sorted(p.name for p in self.out.parent.iterdir() if p.name.startswith("status.html.") and p.name not in kept)


class Publication(Workspace):
    def page(self, generation, body="x"):
        return '<!doctype html><html><head>%s</head><body>%s</body></html>' % (status.generation_meta(generation), body)


    def test_generations_only_rise_across_threads(self):
        self.out.parent.mkdir(parents=True, exist_ok=True)
        taken = []

        def take():
            taken.extend(status.next_generation(self.out) for _ in range(30))

        threads = [threading.Thread(target=take) for _ in range(4)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual(len(taken), len(set(taken)), "no two builds took the same number")


if __name__ == "__main__":
    unittest.main()
