"""Which sessions are open on which row, held as a contract (`System/tools/view_sessions.py`, 0.90.0, L1).

    cd tests && python3 -m unittest test_contract_sessions

    fields      the document has exactly the fields written below; one added or removed fails
    agreement   on every fixture and for every mix of open sessions, the reader's marks are the page's own: a thread's row by its note's
                folder, a project's row by its hub's folder (`status.session_in`), and `open` is what `status.sessions()` hands the page
    walls       a session in a folder of another zone shows on no row of this one
    reads only  building the document writes nothing, starts no process and is JSON
"""
from __future__ import annotations

import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True

import contract_fixtures as cf  # noqa: E402
import fake_cmux  # noqa: E402
from test_status import REPO, status  # noqa: E402
from test_view_model import snapshot  # noqa: E402

TOOLS = REPO / "template" / "System" / "tools"
sys.path.insert(0, str(TOOLS))
import view  # noqa: E402
import view_sessions  # noqa: E402

FROZEN = {"sessions": ("api", "cmux", "desk", "open", "rows")}


def setUpModule():
    fake_cmux.start()


def tearDownModule():
    fake_cmux.stop()


def imports_of(text: str) -> set:
    """The modules a source imports, by their top name, from its syntax tree."""
    import ast
    out = set()
    for n in ast.walk(ast.parse(text)):
        if isinstance(n, ast.Import):
            out |= {a.name.split(".")[0] for a in n.names}
        elif isinstance(n, ast.ImportFrom):
            out.add((n.module or "").split(".")[0])
    return out


class Case(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = cf.make(Path(self._tmp.name).resolve() / "w")

    def mixes(self):
        r = self.root
        return [None, {}, cf.sessions_for(r, **{"Zones/Work/Cedar": "idle"}),
                cf.sessions_for(r, **{"Zones/Work/Cedar/Threads/Fence": "working"}),
                cf.sessions_for(r, **{"Zones/Work/Cedar/Threads/Fence": "idle", "Zones/Work/Cedar/Threads/Pricing": "working"}),
                cf.sessions_for(r, **{"Zones/Home/Cedar": "idle", "Zones/Work/Harbour": "working"}),
                cf.sessions_for(r, **{"Zones/Work": "working"}), {"/nowhere/else": "idle"}]


class TestFields(Case):
    def test_the_module_names_the_fields_this_test_froze(self):
        self.assertEqual(FROZEN, view_sessions.FIELDS)

    def test_the_document_has_exactly_its_fields_and_types(self):
        doc = view_sessions.document(self.root, self.mixes()[3], True)
        self.assertEqual(set(FROZEN["sessions"]), set(doc))
        self.assertEqual((1, True, True), (doc["api"], doc["cmux"], doc["desk"]))
        self.assertEqual([[str(Path(self.root, "Zones/Work/Cedar/Threads/Fence").resolve()), "working"]], doc["open"])
        self.assertTrue(all(v in ("idle", "working") for v in doc["rows"].values()))

    def test_no_cmux_extra_is_none_and_no_sessions_is_empty(self):
        none = view_sessions.document(self.root, None, False)
        self.assertEqual((False, [], {}), (none["cmux"], none["open"], none["rows"]))
        empty = view_sessions.document(self.root, {}, False)
        self.assertEqual((True, [], {}), (empty["cmux"], empty["open"], empty["rows"]))

    def test_a_session_outside_the_workspace_is_not_in_open(self):
        found = {str(self.root / "Zones/Work/Cedar"): "idle", "/nowhere/else": "working"}
        doc = view_sessions.document(self.root, found, False)
        self.assertEqual([[str((self.root / "Zones/Work/Cedar").resolve()), "idle"]], doc["open"])

    def test_a_state_that_is_neither_idle_nor_working_is_dropped_as_the_page_dropped_it(self):
        found = {str(self.root / "a"): "sleeping", str(self.root / "b"): "idle"}
        self.assertEqual({str((self.root / "b").resolve()): "idle"}, view_sessions.normalise(found))

    def test_the_document_is_json_and_writing_nothing(self):
        before = snapshot(self.root)
        doc = view_sessions.document(self.root, self.mixes()[4], True)
        self.assertEqual(doc, json.loads(json.dumps(doc)))
        self.assertEqual(before, snapshot(self.root))


class TestAgreement(Case):
    def test_every_row_the_page_marks_is_marked_and_no_other(self):
        T = status.threads(self.root)
        n = 0
        for open_ in self.mixes():
            doc = view_sessions.document(self.root, open_, False)
            S = None if open_ is None else {k: v for k, v in open_.items() if v in ("idle", "working")}
            want = {}
            for zone, data in T.items():
                for r in data["rows"] + data["parked"]:
                    place = "/".join((zone, r["project"], "" if r["note"] == r["hub"] else r["thread"])).rstrip("/")
                    here = status.session_in(S, r["note"].parent)
                    if here:
                        want[place] = here
                    if r["hub"]:
                        there = status.session_in(S, r["hub"].parent)
                        if there:
                            want["%s/%s" % (zone, r["project"])] = "working" if "working" in (there, want.get("%s/%s" % (zone, r["project"]))) else "idle"
            self.assertEqual(want, doc["rows"], open_)
            n += 1
        self.assertEqual(len(self.mixes()), n)

    def test_the_menu_marks_the_same_rows(self):
        import view_menu
        for open_ in self.mixes():
            menu = view_menu.menu(self.root, sessions=open_, launchers=("finder",), drive=False)
            doc = view_sessions.document(self.root, open_, False)
            for z in menu["zones"]:
                for p in z["projects"]:
                    for e, place in [(p, "%s/%s" % (z["zone"], p["name"]))] + [(t, "%s/%s/%s" % (z["zone"], p["name"], t["name"])) for t in p["threads"]]:
                        if e["session"] and not (p["own"] and e is not p):
                            self.assertEqual(e["session"], doc["rows"].get(place), (place, open_))
                        elif not e["session"]:
                            self.assertNotIn(place, doc["rows"], (place, open_))


class TestWalls(Case):
    def test_a_session_in_another_zone_shows_on_no_row_of_this_one(self):
        doc = view_sessions.document(self.root, cf.sessions_for(self.root, **{"Zones/Home/Cedar/Threads/Fence": "working"}), False)
        self.assertTrue(doc["rows"])
        self.assertTrue(all(k.startswith("Home/") for k in doc["rows"]), doc["rows"])


class TestLoading(unittest.TestCase):
    def test_view_reaches_the_reader(self):
        self.assertEqual(FROZEN, view.sessions_reader().FIELDS)

    def test_the_reader_is_standard_library_and_starts_nothing(self):
        text = (TOOLS / "view_sessions.py").read_text(encoding="utf-8")
        imports = imports_of(text)
        self.assertEqual({"__future__", "importlib", "os", "sys", "pathlib", "typing"}, imports)
        for bad in (".write_text(", ".write_bytes(", "open(", "os.system", "subprocess"):
            self.assertNotIn(bad, text, bad)


if __name__ == "__main__":
    unittest.main()
