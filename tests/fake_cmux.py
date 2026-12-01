"""A fake cmux for the tests that build the status page.

The page asks cmux which sessions are open (`cmux sessions list`) whenever a cmux is on the PATH or in its app folder, so
a test that builds the page on a Mac with cmux installed would ask the real one. `use(case)` puts a script named `cmux`
first on the PATH, names it in GARRICK_CMUX, and has it record every call it gets; it answers `sessions list` with no
sessions and anything else with an empty answer. Nothing here starts or reads an installed cmux.

    import fake_cmux

    def setUpModule():                  # a whole module that builds the page
        fake_cmux.start()

    def tearDownModule():
        fake_cmux.stop()

    # or, for one test case:  self.cmux = fake_cmux.use(self)   (self.cmux.calls() are the calls the fake got)
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

SCRIPT = """#!%s
import json, os, sys
with open(os.environ["FAKE_CMUX_LOG"], "a", encoding="utf-8") as f:
    f.write(json.dumps({"argv": sys.argv[1:]}) + "\\n")
print(json.dumps({"sessions": []} if sys.argv[1:3] == ["sessions", "list"] else {}))
"""


class FakeCmux:
    def __init__(self, folder: Path):
        self.folder = folder
        self.log = folder / "calls.jsonl"
        self.path = folder / "bin" / "cmux"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(SCRIPT % sys.executable, encoding="utf-8")
        self.path.chmod(0o755)

    def env(self) -> dict:
        return {"PATH": str(self.path.parent) + os.pathsep + os.environ.get("PATH", ""),
                "GARRICK_CMUX": str(self.path), "FAKE_CMUX_LOG": str(self.log)}

    def calls(self) -> list:
        if not self.log.is_file():
            return []
        return [json.loads(line)["argv"] for line in self.log.read_text(encoding="utf-8").splitlines()]


def use(case: unittest.TestCase, home: bool = False) -> FakeCmux:
    """A fake cmux for the test case, undone when it ends. With home=True the HOME is a temporary folder too."""
    tmp = tempfile.TemporaryDirectory()
    case.addCleanup(tmp.cleanup)
    fake = FakeCmux(Path(tmp.name).resolve() / "fake-cmux")
    env = fake.env()
    if home:
        (Path(tmp.name) / "home").mkdir()
        env["HOME"] = str(Path(tmp.name).resolve() / "home")
    patcher = mock.patch.dict(os.environ, env)
    patcher.start()
    case.addCleanup(patcher.stop)
    return fake


_RUNNING: list = []


def start(home: bool = False) -> FakeCmux:
    """A fake cmux for a whole test module: call it in setUpModule, and stop() in tearDownModule."""
    tmp = tempfile.TemporaryDirectory()
    fake = FakeCmux(Path(tmp.name).resolve() / "fake-cmux")
    env = fake.env()
    if home:
        (Path(tmp.name) / "home").mkdir()
        env["HOME"] = str(Path(tmp.name).resolve() / "home")
    patcher = mock.patch.dict(os.environ, env)
    patcher.start()
    _RUNNING.append((patcher, tmp))
    return fake


def stop() -> None:
    patcher, tmp = _RUNNING.pop()
    patcher.stop()
    tmp.cleanup()
