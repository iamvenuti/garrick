"""Explore's own page from a writer of its own (0.96.0, P6f): `explore.py`.

    cd tests && python3 -m unittest test_explore_writer

    same        the page explore.py draws on its own is the page a build of the status page draws for the same workspace and clock, byte for byte
    one path    status.py's main() writes Explore's page through explore.py's write(), with the page its build drew; with no graph it takes it away
    on its own  `explore.py --workspace WS` writes System/generated/explore.html, and only that; a last build told --no-graph leaves none
    stale       the read helper's `explore` document says `stale` once a note changed after the page was written, and not before; it never writes
"""
from __future__ import annotations

import datetime as dt
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.dont_write_bytecode = True

import fake_cmux  # noqa: E402
import live_case as lc  # noqa: E402

HERE = lc.LIVE.parent
sys.path.insert(0, str(HERE))
import live  # noqa: E402


def setUpModule():
    fake_cmux.start()          # the page asks cmux which sessions are open: it gets a fake, never an installed one


def tearDownModule():
    fake_cmux.stop()

NOW = dt.datetime(2026, 11, 22, 9, 0)


def load(name: str, key: str):
    import importlib.util
    spec = importlib.util.spec_from_file_location(key, str(HERE / name))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[key] = mod
    spec.loader.exec_module(mod)
    return mod


class Writer(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.ws, self.home, self.jobs = lc.workspace(Path(self._tmp.name))
        self._env = os.environ.get("GARRICK_CMUX")
        os.environ["GARRICK_CMUX"] = str(self.home / "no-cmux-here")      # the desk is judged the same in both, and never by this Mac's cmux
        self.addCleanup(self._put_env)
        for key in ("garrick_ew_status", "garrick_ew_explore", "garrick_explore_status"):
            sys.modules.pop(key, None)
        self.status = load("status.py", "garrick_ew_status")
        self.explore = load("explore.py", "garrick_ew_explore")
        self.gen = self.ws / "System" / "generated"
        self.gen.mkdir(parents=True, exist_ok=True)

    def _put_env(self):
        if self._env is None:
            os.environ.pop("GARRICK_CMUX", None)
        else:
            os.environ["GARRICK_CMUX"] = self._env

    def build(self) -> str:
        self.status.build(self.ws, now=NOW, folder=self.jobs, page_at=self.gen / "status.html", reuse_check=1, launchers=())
        return self.status.EXPLORE_BUILT.get("page")

    def test_the_writers_page_is_the_builds_own(self):
        built = self.build()
        self.assertTrue(built)
        mine = self.explore.page(self.ws, NOW, launchers=(), status=self.status)
        self.assertEqual(built, mine)

    def test_main_writes_through_the_writer_and_takes_the_page_away_with_no_graph(self):
        src = (HERE / "status.py").read_text(encoding="utf-8")
        tail = src[src.index("    explore = out.with_name(\"explore.html\")"):]
        tail = tail[:tail.index("    if not published:")]
        self.assertIn("explore_mod().write(ws, explore, EXPLORE_BUILT.get(\"page\"), put=write_page)", tail)
        self.assertNotIn("write_page(explore", tail)
        out = self.gen / "explore.html"
        self.explore.write(self.ws, out, "<!DOCTYPE html><p>Explore</p>", status=self.status)
        self.assertEqual("<!DOCTYPE html><p>Explore</p>", out.read_text(encoding="utf-8"))
        self.explore.write(self.ws, out, None, status=self.status)
        self.assertFalse(out.exists())

    def test_run_on_its_own_it_writes_explores_page_and_nothing_else(self):
        before = {p: p.stat().st_mtime_ns for p in self.ws.rglob("*") if p.is_file()}
        env = lc.env_for(self.home, self.jobs)
        done = subprocess.run([sys.executable, "-B", str(HERE / "explore.py"), "--workspace", str(self.ws)], env=env,
                              capture_output=True, text=True, timeout=120)
        self.assertEqual(0, done.returncode, done.stderr)
        page = self.gen / "explore.html"
        self.assertTrue(page.read_text(encoding="utf-8").startswith("<!doctype html>"))
        self.assertIn('id="graph-data"', page.read_text(encoding="utf-8"))
        after = {p: p.stat().st_mtime_ns for p in self.ws.rglob("*") if p.is_file()}
        self.assertEqual({page}, {p for p in after if before.get(p) != after[p]})

    def test_a_last_build_told_no_graph_leaves_none(self):
        (self.gen / "status.flags.json").write_text(json.dumps({"args": ["--no-graph"]}) + "\n", encoding="utf-8")
        page = self.gen / "explore.html"
        page.write_text("old", encoding="utf-8")
        self.assertIsNone(self.explore.page(self.ws, NOW, launchers=(), status=self.status))
        self.explore.write(self.ws, status=self.status)
        self.assertFalse(page.exists())


class Stale(unittest.TestCase):
    """The helper says Explore is stale once a note changed after its page; it never writes the page."""

    def test_the_helper_says_stale_after_a_note_changed(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws, home, jobs = lc.workspace(Path(tmp))
            gen = ws / "System" / "generated"
            gen.mkdir(parents=True, exist_ok=True)
            page = gen / "explore.html"
            page.write_text("<!DOCTYPE html>", encoding="utf-8")
            h = lc.Helper(ws, home, jobs)
            try:
                h.get(pred=lambda m: m["type"] == "hello")
                h.send({"type": "inputs", "draws": ["menu", "work", "explore"]})
                self.assertFalse(h.doc("explore", timeout=30)["body"]["stale"])
                note = sorted((ws / "Zones").rglob("*.md"))[0]
                note.write_text(note.read_text(encoding="utf-8") + "\nOne more line.\n", encoding="utf-8")
                doc = h.doc("explore", timeout=30, pred=lambda b: b["stale"])["body"]
                self.assertTrue(doc["page"] and doc["notes"] > doc["modified"], doc)
                self.assertEqual("<!DOCTYPE html>", page.read_text(encoding="utf-8"))       # the helper never writes it
                later = time.time_ns() + 2_000_000_000
                page.write_text("<!DOCTYPE html><p>again</p>", encoding="utf-8")
                os.utime(page, ns=(later, later))
                self.assertFalse(h.doc("explore", timeout=30, pred=lambda b: b["modified"] == later)["body"]["stale"])
            finally:
                h.stop()


if __name__ == "__main__":
    unittest.main()
