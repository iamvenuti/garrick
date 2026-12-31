"""No build writes the status page (0.98.0, P7j).

    cd tests && python3 -m unittest test_status_no_page

The Mac app draws every card from the read helper's documents (0.97.0), so the page `status.py` built is gone. Held here:

    no page        a run of `status.py --workspace W` leaves no System/generated/status.html, no `.settle` file and no `.generation`
    the flags      `--no-graph` and `--no-cmux` are kept in System/generated/status.flags.json, as a build without `--same-flags` kept
                   them until 0.97.0; `--same-flags` (the nightly job, the tools) and explore.py with no flag (the app's write)
                   read them there, so no later run brings the graph back; explore.py given the app's own flags keeps them too
    the entry      it runs the three duties (the check's kept result is written) and Explore's writer (explore.html is written), and
                   exits 0 with one line, so the installer, the nightly job and an update that run it still work
    the command    garrick_lib.status_command, unchanged, gives a command the entry runs: its flags (`--same-flags`, `--settle`)
                   are taken and change nothing
    kept names     `mixed_papers`, which check.py's comment names, is still reachable on status.py; the entry draws no page markup

The update's removal of the old page is held in test_update (TestRetiredPage).
"""
from __future__ import annotations

import ast
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True

import live_case as lc  # noqa: E402

EXTRA = lc.REPO / "extras" / "status"
TOOLS = lc.REPO / "template" / "System" / "tools"
GONE = ("status.html", "status.html.settle", "status.html.generation")


def code_of(path: Path) -> str:
    """A module's code with its docstrings taken out."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if isinstance(body, list) and body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
                and isinstance(body[0].value.value, str):
            body[0] = ast.Pass()
    return ast.unparse(tree)


class Entry(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.ws, self.home, self.jobs = lc.workspace(Path(self._tmp.name))
        here = self.ws / "System" / "status"
        if here.exists():
            shutil.rmtree(here)
        shutil.copytree(EXTRA, here, ignore=shutil.ignore_patterns("__pycache__", "app"))
        self.gen = self.ws / "System" / "generated"
        self.env = lc.env_for(self.home, self.jobs)

    def run_it(self, cmd):
        done = subprocess.run(cmd, env=self.env, cwd=str(self.ws), capture_output=True, text=True, timeout=300, stdin=subprocess.DEVNULL)
        self.assertEqual(0, done.returncode, done.stderr[-2000:])
        return done

    def assert_no_page(self):
        for name in GONE:
            self.assertFalse((self.gen / name).exists(), "a run of status.py wrote System/generated/%s" % name)

    def test_a_run_writes_no_page_and_does_the_duties_and_explores_page(self):
        done = self.run_it([sys.executable, "-B", str(self.ws / "System" / "status" / "status.py"), "--workspace", str(self.ws)])
        self.assert_no_page()
        self.assertTrue((self.gen / "explore.html").read_text(encoding="utf-8").lower().startswith("<!doctype html>"))
        self.assertTrue((self.gen / "status.check.json").is_file(), "the check duty did not run")
        self.assertEqual(1, len(done.stdout.strip().splitlines()), done.stdout)

    def test_the_command_garrick_lib_gives_still_runs_and_writes_no_page(self):
        spec = importlib.util.spec_from_file_location("garrick_lib_no_page", str(TOOLS / "garrick_lib.py"))
        lib = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(lib)
        for settle in (None, 0.2):
            cmd = lib.status_command(self.ws, settle=settle)
            self.assertIsNotNone(cmd)
            self.assertIn("--same-flags", cmd)
            self.assertIn("--reuse-check", cmd)          # the command it made for v0.97.0's builder, unchanged
            self.run_it(cmd)
            self.assert_no_page()

    def test_a_flag_an_older_app_or_job_passes_is_taken(self):
        for flags in (["--no-cmux", "--out", str(self.gen / "status.html")], ["--reuse-check", "300"], ["--asked"], ["--no-graph"]):
            self.run_it([sys.executable, "-B", str(self.ws / "System" / "status" / "status.py"), "--workspace", str(self.ws)] + flags)
            self.assert_no_page()
        self.assertFalse((self.gen / "explore.html").exists(), "--no-graph: Explore's page was written")


    def status(self, *flags):
        return self.run_it([sys.executable, "-B", str(self.ws / "System" / "status" / "status.py"), "--workspace", str(self.ws)]
                           + list(flags))

    def explore(self, *flags):
        return self.run_it([sys.executable, "-B", str(self.ws / "System" / "status" / "explore.py"), "--workspace", str(self.ws)]
                           + list(flags))

    def stored(self):
        return json.loads((self.gen / "status.flags.json").read_text(encoding="utf-8"))["args"]

    def test_no_graph_by_hand_is_kept_and_no_later_run_draws_the_graph(self):
        self.status("--no-graph")
        self.assertEqual(["--no-graph"], self.stored())
        page = self.gen / "explore.html"
        self.explore()                                        # the app's write, with no flags of its own
        self.assertFalse(page.exists(), "explore.py drew the graph a person turned off")
        self.status("--same-flags")                           # the nightly job and the tools
        self.assertFalse(page.exists(), "the nightly run drew the graph a person turned off")
        self.assertEqual(["--no-graph"], self.stored())
        self.status()                                         # a run by hand with no flag is a choice too: the graph again
        self.assertEqual([], self.stored())
        self.assertTrue(page.is_file())

    def test_the_apps_own_flags_are_kept_for_the_runs_that_follow(self):
        self.explore("--no-graph", "--no-cmux")              # an app built with make-app.sh -- --no-graph --no-cmux
        self.assertFalse((self.gen / "explore.html").exists())
        self.assertEqual(["--no-graph", "--no-cmux"], self.stored())
        self.status("--same-flags")
        self.assertFalse((self.gen / "explore.html").exists(), "the nightly run drew the graph the app was built without")


class KeptNames(unittest.TestCase):
    def test_mixed_papers_is_reachable_and_the_entry_draws_no_page(self):
        spec = importlib.util.spec_from_file_location("garrick_status_no_page", str(EXTRA / "status.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        self.assertTrue(callable(getattr(mod, "mixed_papers", None)))
        code = code_of(EXTRA / "status.py")
        self.assertNotIn("def build(", code)
        self.assertIsNone(re.search(r"<(html|body|style|script|div|section)[\s>]", code))
        for flag in ("publish_page", "next_generation", "hold_page"):
            self.assertNotIn(flag, code)


# What no page about the App says since 0.98.0: no page is built. Held against every page the App's text was split into (#957).
APP_PAGE_GONE = ("on a page built with the graph", "The queue is built when the page is built",
                 "rebuilds the page, which then draws the chosen colours",
                 # L7's rest (0.98.0 confirmation)
                 "The page is built into", "run as the page is built", "A rebuilt page",
                 "when the page is built again", "which rebuilds the page")


class NoPageBuildWords(unittest.TestCase):
    """L7 of the 0.98.0 review: the files a person opens to build the app, the status page's docs and the queue's own docstring
    no longer describe a page build."""

    GONE = {"extras/status/app/Garrick.swift": ("still writes status.html",),
            "extras/status/app/make-app.sh": ("rebuilds the page with them",),
            **{"docs/app/%s.md" % n: APP_PAGE_GONE for n in ("overview", "todo", "context", "status", "ask", "explore", "settings", "menu-bar", "setup", "actions")},
            "docs/decisions/internals/app.md": APP_PAGE_GONE,
            "docs/extras/status-page.md": APP_PAGE_GONE,
            "docs/extras/scheduled-jobs.md": ("`System/status/status.py`, the status extra's duties", "records effort and rebuilds the page"),
            "docs/reference/jobs-nightly.md": ("`System/status/status.py`, the status extra's duties", "records effort and rebuilds the page"),
            **{"docs/reference/app-%s.md" % n: APP_PAGE_GONE for n in ("cards", "buttons", "launchers", "window")},
            "extras/status/finding_queue.py": ("status.py calls it first",)}

    def test_no_file_says_a_page_is_built(self):
        for rel, phrases in self.GONE.items():
            text = " ".join((lc.REPO / rel).read_text(encoding="utf-8").split())
            for phrase in phrases:
                with self.subTest(rel, phrase=phrase):
                    self.assertNotIn(phrase, text)


if __name__ == "__main__":
    unittest.main()
