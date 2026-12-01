"""The menu's reader, held as a contract (`System/tools/view_menu.py`, 0.87.0, D1).

    cd tests && python3 -m unittest test_contract_menu

What is held here:

    fields      each record of the document has exactly the fields written below; one added or removed fails
    agreement   on every fixture and on one frozen clock, the reader's document, mapped by `to_menu_data()`, is the page's own
                `menu_data()` byte for byte, for every mix of launchers, desk and open sessions; and the page's `menu-data`
                script, from a whole build, is the same
    warning     the Status tab's red dot and its reasons, case by case, against the rule the page has
    walls       a zone's rows come from its own notes; a zone that is a link has none; a session in a folder of another zone
                shows on no row of this one; a scoped build holds one zone's rows alone
    reads only  building the document writes nothing, and it is JSON

Nothing here reads this Mac: the workspaces are temporary and the sessions, the launchers and the jobs are given.
"""
from __future__ import annotations

import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

import contract_fixtures as cf  # noqa: E402
from test_status import REPO, status  # noqa: E402
from test_view_model import snapshot  # noqa: E402

TOOLS = REPO / "template" / "System" / "tools"
sys.path.insert(0, str(TOOLS))
import view  # noqa: E402
import view_menu  # noqa: E402

# The documents' fields, frozen here on purpose: the module's own FIELDS is held equal to this copy.
FROZEN = {
    "menu": ("api", "trouble", "launchers", "intake", "zones"),
    "warning": ("on", "why"),
    "launchers": ("installed", "folders", "drive"),
    "intake": ("count", "by"),
    "zone": ("zone", "linked", "projects"),
    "project": ("name", "say", "own", "note", "folder", "session", "desk", "threads"),
    "thread": ("name", "say", "note", "folder", "session", "desk"),
}
LAUNCH_MIXES = ((), ("finder",), ("finder", "cmux"), ("finder", "cmux", "claude"))


def dumps(value) -> str:
    return json.dumps(value, ensure_ascii=False)


import fake_cmux  # noqa: E402


def setUpModule():
    fake_cmux.start()          # the page asks cmux which sessions are open: it gets a fake, never an installed one


def tearDownModule():
    fake_cmux.stop()


class Case(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = cf.make(Path(self._tmp.name).resolve() / "w")

    def link(self):
        links = status.Links(self.root)
        return lambda rel: links(self.root / rel)

    def old(self, launchers=(), drive=False, trouble=False, sessions=None):
        T = status.threads(self.root)
        return status.menu_data(T, status.short_names(T), status.Links(self.root), bool(launchers), trouble, sessions, drive)

    def new(self, launchers=(), drive=False, trouble=False, sessions=None):
        warning = {"on": trouble, "why": ["job-critical"] if trouble else []}
        return view_menu.menu(self.root, sessions=sessions, launchers=launchers, drive=drive, warning=warning)


class TestFields(Case):
    def test_the_module_names_the_fields_this_test_froze(self):
        self.assertEqual(FROZEN, view_menu.FIELDS)

    def test_each_record_has_exactly_its_fields(self):
        doc = self.new(("finder", "cmux"), True, True, cf.sessions_for(self.root, **{"Zones/Work/Cedar": "working"}))
        self.assertEqual(set(FROZEN["menu"]), set(doc))
        self.assertEqual(set(FROZEN["warning"]), set(doc["trouble"]))
        self.assertEqual(set(FROZEN["launchers"]), set(doc["launchers"]))
        self.assertEqual(set(FROZEN["intake"]), set(doc["intake"]))
        seen = {"zone": 0, "project": 0, "thread": 0}
        for z in doc["zones"]:
            self.assertEqual(set(FROZEN["zone"]), set(z))
            seen["zone"] += 1
            for p in z["projects"]:
                self.assertEqual(set(FROZEN["project"]), set(p), p["name"])
                seen["project"] += 1
                for t in p["threads"]:
                    self.assertEqual(set(FROZEN["thread"]), set(t))
                    seen["thread"] += 1
        self.assertTrue(all(seen.values()), seen)

    def test_each_field_has_its_type(self):
        doc = self.new(("finder",))
        self.assertEqual(1, doc["api"])
        self.assertIsInstance(doc["trouble"]["on"], bool)
        self.assertIsInstance(doc["trouble"]["why"], list)
        self.assertEqual(["finder"], doc["launchers"]["installed"])
        self.assertIs(True, doc["launchers"]["folders"])
        self.assertIs(False, doc["launchers"]["drive"])
        self.assertIsInstance(doc["intake"]["count"], int)
        for place, n in doc["intake"]["by"]:
            self.assertIsInstance(place, str)
            self.assertGreater(n, 0)
        for z in doc["zones"]:
            self.assertIsInstance(z["zone"], str)
            self.assertIsInstance(z["linked"], bool)
            for p in z["projects"]:
                for e in [p] + p["threads"]:
                    self.assertIsInstance(e["name"], str)
                    self.assertIsInstance(e["say"], str)
                    self.assertTrue(e["note"].startswith("Zones/%s/" % z["zone"]), e["note"])
                    self.assertTrue(Path(e["folder"]).is_absolute())
                    self.assertIn(e["session"], (None, "idle", "working"))
                    self.assertEqual(z["zone"], e["desk"][0])
                self.assertIsInstance(p["own"], bool)
                self.assertEqual("", p["desk"][2])
                for t in p["threads"]:
                    self.assertEqual([z["zone"], p["name"], t["name"]], t["desk"])

    def test_a_project_that_is_its_own_thread_has_no_threads(self):
        doc = self.new()
        work = next(z for z in doc["zones"] if z["zone"] == "Work")
        own = {p["name"]: p for p in work["projects"]}
        self.assertTrue(own["Harbour"]["own"])
        self.assertEqual([], own["Harbour"]["threads"])
        self.assertFalse(own["Cedar"]["own"])
        self.assertEqual(["Fence", "Pricing"], [t["name"] for t in own["Cedar"]["threads"]])

    def test_the_name_to_say_follows_the_threads_skill(self):
        doc = self.new()
        said = {(z["zone"], p["name"], t["name"]): t["say"] for z in doc["zones"] for p in z["projects"] for t in p["threads"]}
        self.assertEqual("Home, Cedar, Fence", said[("Home", "Cedar", "Fence")])          # two projects of one name, in two zones
        self.assertEqual("Work, Cedar, Fence", said[("Work", "Cedar", "Fence")])
        self.assertEqual("Cedar, Pricing", said[("Work", "Cedar", "Pricing")])            # the same thread name in two projects
        self.assertEqual("Copy", said[("Garden", "Twin", "Copy")])                        # a name nothing else has
        work = next(z for z in doc["zones"] if z["zone"] == "Work")
        project_said = {p["name"]: p["say"] for p in work["projects"]}
        self.assertEqual("", project_said["Cedar"])                                       # a project name two zones share is not said alone
        self.assertEqual("Birch Entry", project_said["Birch Entry"])

    def test_the_document_is_json_and_writing_nothing(self):
        before = snapshot(self.root)
        doc = self.new(("finder", "cmux"), True, False, cf.sessions_for(self.root, **{"Zones/Home/Cedar": "idle"}))
        self.assertEqual(doc, json.loads(dumps(doc)))
        self.assertEqual(before, snapshot(self.root))


class TestAgreement(Case):
    def sessions(self):
        return [None, {}, cf.sessions_for(self.root, **{"Zones/Work/Cedar/Threads/Fence": "working"}),
                cf.sessions_for(self.root, **{"Zones/Work/Cedar": "idle", "Zones/Home/Cedar/Threads/Fence": "idle",
                                              "Zones/Work/Harbour": "working"}),
                cf.sessions_for(self.root, **{"Zones/Work/Cedar/Threads/Fence": "idle", "Zones/Work/Cedar/Threads/Pricing": "working"})]

    def test_the_menu_is_the_pages_menu_data_for_every_mix(self):
        n = 0
        for launchers in LAUNCH_MIXES:
            for drive in (False, True):
                for trouble in (False, True):
                    for sessions in self.sessions():
                        old = self.old(launchers, drive, trouble, sessions)
                        doc = self.new(launchers, drive, trouble, sessions)
                        self.assertEqual(dumps(old), dumps(view_menu.to_menu_data(doc, self.link())), (launchers, drive, trouble, sessions))
                        n += 1
        self.assertEqual(len(LAUNCH_MIXES) * 2 * 2 * 5, n)

    def test_a_session_below_a_project_shows_on_the_project_and_on_its_thread(self):
        doc = self.new(("finder",), False, False, cf.sessions_for(self.root, **{"Zones/Work/Cedar/Threads/Fence": "working"}))
        work = next(z for z in doc["zones"] if z["zone"] == "Work")
        cedar = next(p for p in work["projects"] if p["name"] == "Cedar")
        self.assertEqual("working", cedar["session"])
        self.assertEqual({"Fence": "working", "Pricing": None}, {t["name"]: t["session"] for t in cedar["threads"]})
        home = next(z for z in doc["zones"] if z["zone"] == "Home")
        self.assertTrue(all(p["session"] is None for p in home["projects"]))      # the same names in another zone: no session

    def test_the_whole_page_carries_the_same_menu_data(self):
        # A whole build, with the desk and cmux given, and one session open; the page's own script is what the host reads.
        folder = Path(self._tmp.name) / "jobs"
        folder.mkdir()
        open_ = cf.sessions_for(self.root, **{"Zones/Work/Cedar/Threads/Fence": "working"})
        launchers = ("finder", "cmux")
        with mock.patch.object(status, "launch_agents", lambda: Path(self._tmp.name) / "LaunchAgents"), \
                mock.patch.object(status, "sessions", lambda ws, lib=None: open_), \
                mock.patch.object(status, "desk_ready", lambda lib=None: True):
            html = status.build(self.root, folder=folder, now=cf.CLOCK, launchers=launchers)
        page = json.loads(re.search(r'<script type="application/json" id="menu-data">(.*?)</script>', html, re.S).group(1)
                          .replace("\\u003c", "<").replace("\\u003e", ">").replace("\\u0026", "&"))
        warning = {"on": page["trouble"], "why": ["job-critical"] if page["trouble"] else []}
        doc = view_menu.menu(self.root, sessions=open_, launchers=launchers, drive=True, warning=warning)
        mapped = view_menu.to_menu_data(doc, self.link())
        for extra in ("questions", "intake"):          # the page adds these after menu_data(): the counts of Context, the intake row
            page.pop(extra, None)
        self.assertEqual(dumps(page), dumps(mapped))

    def test_the_intake_row_is_the_pages_intake_row(self):
        folder = Path(self._tmp.name) / "jobs"
        folder.mkdir()
        with mock.patch.object(status, "launch_agents", lambda: Path(self._tmp.name) / "LaunchAgents"):
            html = status.build(self.root, folder=folder, now=cf.CLOCK, launchers=("finder", "cmux"))
        page = json.loads(re.search(r'<script type="application/json" id="menu-data">(.*?)</script>', html, re.S).group(1)
                          .replace("\\u003c", "<").replace("\\u003e", ">").replace("\\u0026", "&"))
        doc = view_menu.menu(self.root, launchers=("finder", "cmux"))
        self.assertEqual(page["intake"]["c"], doc["intake"]["count"])
        self.assertEqual(page["intake"]["b"], doc["intake"]["by"])


class TestWarning(unittest.TestCase):
    """The Status tab's red dot: the page's rule, case by case."""

    def old_rule(self, J, C, L):
        return any(j["state"] == "critical" for j in J) or bool(C and (C.get("errors") or (C.get("failed") and not C.get("pending")))) or bool(L and L["refused_today"])

    def test_every_case_agrees_with_the_page_rule_and_names_its_reasons(self):
        n = 0
        for J in ([], [{"state": "ok"}], [{"state": "warning"}, {"state": "critical"}]):
            for C in (None, {}, {"errors": 2}, {"failed": True}, {"failed": True, "pending": True}, {"errors": 0, "failed": False}):
                for L in (None, {"refused_today": 0}, {"refused_today": 3}):
                    got = view_menu.status_warning(J, C, L)
                    self.assertEqual(self.old_rule(J, C, L), got["on"], (J, C, L))
                    self.assertEqual(got["on"], bool(got["why"]))
                    self.assertEqual(sorted(got["why"], key=view_menu.WHY.index), got["why"])
                    n += 1
        self.assertEqual(54, n)

    def test_the_reasons(self):
        self.assertEqual({"on": False, "why": []}, view_menu.status_warning())
        self.assertEqual(["job-critical"], view_menu.status_warning([{"state": "critical"}])["why"])
        self.assertEqual(["check-errors"], view_menu.status_warning(check={"errors": 1})["why"])
        self.assertEqual(["check-failed"], view_menu.status_warning(check={"failed": True})["why"])
        self.assertEqual(["refused-today"], view_menu.status_warning(ledger={"refused_today": 1})["why"])
        self.assertEqual(list(view_menu.WHY), view_menu.status_warning([{"state": "critical"}], {"errors": 1, "failed": 1}, {"refused_today": 1})["why"])


class TestWalls(Case):
    def zone(self, doc, name):
        return next(z for z in doc["zones"] if z["zone"] == name)

    def test_a_zone_that_is_a_link_has_no_rows(self):
        doc = self.new()
        self.assertEqual({"zone": "Linked", "linked": True, "projects": []}, self.zone(doc, "Linked"))

    def test_a_zone_holds_the_rows_of_its_own_notes_alone(self):
        doc = self.new()
        for z in doc["zones"]:
            for p in z["projects"]:
                for e in [p] + p["threads"]:
                    self.assertTrue(e["note"].startswith("Zones/%s/" % z["zone"]), (z["zone"], e["note"]))
        # Garden has a thread folder that is a link to Home's Fence, a project that is a link to Home's Cedar and a hub that is
        # a link to Home's: none of them shows under Garden.
        shown = json.dumps(self.zone(doc, "Garden"))
        for leaked in ("Fence", "Borrowed", "Leak", "Maple", "Bark"):
            self.assertNotIn(leaked, shown)

    def test_a_session_in_another_zone_shows_on_no_row_of_this_one(self):
        doc = self.new(("finder",), False, False, cf.sessions_for(self.root, **{"Zones/Home/Cedar": "working"}))
        for name in ("Work", "Garden"):
            self.assertTrue(all(e["session"] is None for p in self.zone(doc, name)["projects"] for e in [p] + p["threads"]), name)
        self.assertEqual("working", next(p for p in self.zone(doc, "Home")["projects"] if p["name"] == "Cedar")["session"])

    def test_a_scoped_model_holds_one_zones_rows_and_no_wiki(self):
        scoped = view.build(self.root, scope=["Work"], only=("work", "inbox"))
        doc = view_menu.menu(self.root, model=scoped)
        self.assertEqual(["Work"], [z["zone"] for z in doc["zones"]])
        self.assertEqual([["Work", 1]], doc["intake"]["by"])
        self.assertNotIn("Home", json.dumps(doc["zones"]))

    def test_the_intake_counts_each_place_alone(self):
        doc = self.new()
        self.assertEqual([["Home", 2], ["Personal", 1], ["Work", 1], ["Meetings", 1]], doc["intake"]["by"])
        self.assertEqual(5, doc["intake"]["count"])


class TestLoading(unittest.TestCase):
    def test_view_reaches_the_reader(self):
        self.assertTrue(callable(view.menu_reader().menu))

    def test_the_reader_is_standard_library_and_starts_nothing(self):
        import ast
        tree = ast.parse((TOOLS / "view_menu.py").read_text(encoding="utf-8"))
        imported = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
        imported |= {n.module.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
        self.assertEqual({"__future__", "importlib", "os", "sys", "pathlib", "typing"}, imported)
        calls = {getattr(n.func, "attr", getattr(n.func, "id", "")) for n in ast.walk(tree) if isinstance(n, ast.Call)}
        for banned in ("open", "write_text", "write_bytes", "system", "popen", "Popen", "run", "mkdir", "unlink", "rename"):
            self.assertNotIn(banned, calls, banned)


if __name__ == "__main__":
    unittest.main()
