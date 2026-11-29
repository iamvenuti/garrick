"""The page gate's list (`tests/page_gate_list.json`, 0.87.0, D1).

    cd tests && python3 -m unittest test_page_gate_list

The page gate is a set of scripts the release is judged by; they are not in the repository. The list says what each check of
the gate, and each other gate of its chain, asserts, so that a change that retires a part of the page can name the checks it
touches. Held here:

    rows        every row has an id, an assertion, a fixture, how its probe reaches the page, and whether it is browser only
    browser     a browser-only row says why, and names what replaces it: a test of the repository that holds the same fact, or
                that it retires with no replacement and why
    ids         every id is there once, and the page gate's ids run from 1a to 135 with the gaps the gate has
    held by     a check the list says another test holds names a test that exists (the module and the test are looked up, never run)
    clean room  no path of this Mac is in the list (tests/test_cleanroom.py holds the names)
"""
from __future__ import annotations

import importlib
import json
import re
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
LIST = HERE / "page_gate_list.json"
FIELDS = ("id", "gate", "assertion", "fixture", "probe", "browser_only", "browser_reason", "browser_part", "replacement", "held_by")
GATES = ("page", "chain")
REPLACEMENT_KINDS = ("app case", "contract test", "source test", "none")
# The ids the page gate can print: the wall suite's five, then 4 to 135; 88 was never given to a check, and 31 and 32 have letters.
SKIPPED = {"0", "88", "31", "32"}


def load() -> dict:
    return json.loads(LIST.read_text(encoding="utf-8"))


def resolve(name: str):
    """The test a dotted name points at, by import and attribute, without running it; None where it is not there."""
    parts = name.split(".")
    if len(parts) != 3:
        return None
    try:
        module = importlib.import_module(parts[0])
    except Exception:
        return None
    cls = getattr(module, parts[1], None)
    fn = getattr(cls, parts[2], None) if isinstance(cls, type) else None
    return fn if callable(fn) and issubclass(cls, unittest.TestCase) else None


class TestRows(unittest.TestCase):
    def setUp(self):
        self.doc = load()
        self.rows = self.doc["rows"]

    def test_the_list_is_one_document_with_rows(self):
        self.assertEqual(1, self.doc["version"])
        self.assertTrue(self.doc["about"])
        self.assertGreater(len(self.rows), 140)

    def test_every_row_has_its_fields_and_nothing_empty_that_must_say_something(self):
        for r in self.rows:
            self.assertEqual(set(FIELDS), set(r) - {"note"}, r["id"])
            self.assertIn(r["gate"], GATES, r["id"])
            for f in ("id", "assertion", "fixture", "probe"):
                self.assertIsInstance(r[f], str, (r["id"], f))
                self.assertTrue(r[f].strip(), (r["id"], f))
            self.assertIsInstance(r["browser_only"], bool, r["id"])

    def test_ids_are_unique(self):
        ids = [r["id"] for r in self.rows]
        self.assertEqual(sorted(set(ids)), sorted(ids))

    def test_the_page_gates_ids_are_all_there(self):
        have = {r["id"] for r in self.rows if r["gate"] == "page"}
        want = {"1a", "1b", "2", "2b", "3"} | {str(n) for n in range(4, 136)} - SKIPPED
        want |= {"5b", "31a", "31b", "31c", "31d", "31e", "32a", "32b", "32c", "32d", "74b"}
        self.assertEqual(want - have, set())
        self.assertEqual(have - want, set())

    def test_the_other_gates_of_the_chain_are_there(self):
        chain = {r["id"] for r in self.rows if r["gate"] == "chain"}
        for gate in ("concept", "page-same", "hooks-a", "hooks-b", "half-updated", "crash-app", "crash-remote", "app-cases",
                     "identical-files", "wall-diff", "decisions", "acceptance"):
            self.assertIn(gate, chain)


class TestBrowserOnly(unittest.TestCase):
    def setUp(self):
        self.rows = load()["rows"]

    def test_a_browser_only_row_says_why_and_what_replaces_it(self):
        only = [r for r in self.rows if r["browser_only"]]
        self.assertTrue(only)
        for r in only:
            self.assertTrue((r["browser_reason"] or "").strip(), r["id"])
            rep = r["replacement"]
            self.assertIsInstance(rep, dict, r["id"])
            self.assertIn(rep.get("kind"), REPLACEMENT_KINDS, r["id"])
            self.assertTrue((rep.get("why") or "").strip(), r["id"])
            if rep["kind"] == "none":
                self.assertIsNone(rep.get("held_by"), r["id"])
            else:
                self.assertTrue(rep.get("held_by"), r["id"])
                self.assertIsNotNone(resolve(rep["held_by"]), (r["id"], rep["held_by"]))

    def test_a_row_that_is_not_browser_only_carries_no_browser_fields(self):
        for r in self.rows:
            if not r["browser_only"]:
                self.assertIsNone(r["browser_reason"], r["id"])
                self.assertIsNone(r["replacement"], r["id"])
                self.assertIsNone(r["browser_part"], r["id"])

    def test_a_probe_with_no_host_on_a_host_independent_fact_says_what_becomes_of_it(self):
        for r in self.rows:
            if "no host" in r["probe"] and not r["browser_only"] and r["gate"] == "page":
                self.assertIn("host stub", r.get("note", ""), r["id"])

    def test_the_wall_questions_browser_row_is_one_of_them(self):
        by = {r["id"]: r for r in self.rows}
        self.assertTrue(by["1b"]["browser_only"])
        self.assertFalse(by["1a"]["browser_only"])


class TestHeldBy(unittest.TestCase):
    def test_every_test_the_list_names_exists(self):
        named = [(r["id"], r["held_by"]) for r in load()["rows"] if r["held_by"]]
        self.assertGreaterEqual(len(named), 4)
        for rid, name in named:
            self.assertIsNotNone(resolve(name), (rid, name))

    def test_the_lookup_refuses_what_is_not_a_test(self):
        self.assertIsNone(resolve("test_page_gate_list.TestHeldBy.test_nothing_of_that_name"))
        self.assertIsNone(resolve("test_page_gate_list.TestHeldBy"))
        self.assertIsNone(resolve("no_such_module_here.A.b"))
        self.assertIsNone(resolve("test_page_gate_list.load.x"))
        self.assertIsNotNone(resolve("test_page_gate_list.TestHeldBy.test_the_lookup_refuses_what_is_not_a_test"))


class TestCleanRoom(unittest.TestCase):
    def test_no_path_of_this_mac_is_in_the_list(self):
        text = LIST.read_text(encoding="utf-8")
        for bad in ("/Users/", "/private/", "CloudStorage", "/tmp/"):
            self.assertNotIn(bad, text)


if __name__ == "__main__":
    unittest.main()
