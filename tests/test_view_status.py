"""The one rule for which scheduled job is late or failed, and for the Status warning (`view_status.py`, #650).

    cd tests && python3 -m unittest test_view_status

Until 0.88.0 the page judged each job as it drew the Scheduled jobs card, and the app's menu took the red dot from the page.
The page and the helper now call one reader. These cases hold it: the reader's verdict equals the page's on a late job, a
critical exit, a failed step in a run under way, a kept check that found errors, a kept check that failed, an old kept result, a
refusal today, and on a workspace with none of them; and the helper's `jobs` and `menu` documents carry it. Nothing here reads
this Mac: the home, the jobs folder and the launch agents folder are temporary ones.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

import fake_cmux  # noqa: E402
from test_view_rest import NOW, TOOLS, Workspace, stamp, write  # noqa: E402
from test_status import status  # noqa: E402

sys.path.insert(0, str(TOOLS))
import view  # noqa: E402

EXTRA = Path(__file__).resolve().parent.parent / "extras" / "status"


def setUpModule():
    fake_cmux.start()


def tearDownModule():
    fake_cmux.stop()


class Fixture(Workspace):
    """A workspace, a jobs folder and a launch agents folder, and the two ways to ask whether the Status tab has its dot."""

    def setUp(self):
        super().setUp()
        self.store = self.ws / "System" / "generated" / "status.check.json"
        self.page_at = self.ws / "System" / "generated" / "status.html"
        write(self.ws / "System" / "tools" / "check.py", "# stub\n")
        self.extra = False
        self.patch = mock.patch.object(status, "load_agent", return_value=None)     # no jobs extra: the lock's own record decides
        self.patch.start()
        self.addCleanup(lambda: self.patch.stop())

    def with_extra(self):
        """The jobs extra installed: the page loads its agent module, and the verdict is told so."""
        sys.path.insert(0, str(EXTRA.parent / "jobs"))
        import agent
        self.patch.stop()
        self.patch = mock.patch.object(status, "load_agent", return_value=agent)
        self.patch.start()
        self.extra = True

    def keep(self, result, at=None):
        write(self.store, json.dumps({"workspace": str(self.ws), "at": (at if at is not None else NOW.timestamp() - 600), "result": result}))

    def page(self):
        """The page's own answer: the trouble flag of the menu's data, as the build wrote it."""
        text = status.build(self.ws, now=NOW, folder=self.jobs, page_at=self.page_at, reuse_check=float("inf"), launchers=("finder",))
        raw = text.split('id="menu-data">', 1)[1].split("</script>", 1)[0]
        return bool(json.loads(raw)["trouble"])

    def reader(self):
        holder = getattr(sys.modules.get("job"), "holder", None)        # the jobs extra's lock rule, as the page has it loaded
        return view.status_reader().verdict(self.ws, self.jobs, NOW, self.agents, holder, self.extra)

    def both(self, expect_on, why=None):
        seen = self.page()
        got = self.reader()
        self.assertEqual(expect_on, got["on"], got)
        self.assertEqual(expect_on, seen, "the page and the reader disagree")
        if why is not None:
            self.assertEqual(why, got["why"])
        return got


class TestTheVerdictEqualsThePage(Fixture):


    def test_a_kept_result_that_names_the_resolved_folder_is_this_workspaces_when_the_helper_was_given_a_link_to_it(self):
        link = self.base / "link-to-ws"
        link.symlink_to(self.ws)
        self.keep({"errors": 2})
        got = view.status_reader().verdict(link, self.jobs, NOW, self.agents)
        self.assertEqual({"on": True, "why": ["check-errors"]}, got)
        write(self.store, json.dumps({"workspace": str(self.base / "elsewhere"), "at": NOW.timestamp() - 5, "result": {"errors": 2}}))
        self.assertEqual({"on": False, "why": []}, view.status_reader().verdict(link, self.jobs, NOW, self.agents))


class TestTheRuleIsViewMenus(Fixture):
    def test_the_menus_own_rule_gives_the_same_answer_for_the_same_rows(self):
        menu = view.menu_reader()
        rule = view.status_reader()
        rows = [{"state": "critical"}, {"state": "good"}]
        for check, refused in (({"errors": 1}, 0), ({"failed": True, "pending": True}, 0), (None, 2), ({}, 0)):
            self.assertEqual(menu.status_warning(rows, check, {"refused_today": [1] * refused}), rule.warning(rows, check, refused))
            self.assertEqual(menu.status_warning([], check, {"refused_today": [1] * refused}), rule.warning([], check, refused))

    def test_the_judged_rows_are_the_pages_rows(self):
        self.rich()
        sched = status.launchd_jobs(self.agents)
        rows = status.jobs(self.jobs, NOW, sched)
        judged = view.status_reader().judged(self.jobs, NOW, {n: dict(e, plist=str(e["plist"])) for n, e in sched.items()})
        self.assertEqual({j["name"]: (j["state"], j["status"]) for j in rows}, {j["name"]: (j["state"], j["status"]) for j in judged})

    def test_the_schedule_in_words_is_the_pages(self):
        rule = view.status_reader()
        for timing in ({"StartInterval": 600}, {"StartInterval": 0}, {"StartCalendarInterval": [{"Hour": 6}, {"Weekday": 1, "Hour": 3}]},
                       {"StartCalendarInterval": {"Day": 3, "Hour": 4, "Month": 2}}, {}):
            self.assertEqual(rule.schedule(timing), status.when(timing))


class TestTheReaderIsHonest(Fixture):
    def test_it_writes_nothing(self):
        self.rich()
        before = {p: (p.stat().st_mtime_ns) for p in list(self.jobs.rglob("*")) + list(self.agents.rglob("*")) if p.is_file()}
        self.reader()
        after = {p: (p.stat().st_mtime_ns) for p in list(self.jobs.rglob("*")) + list(self.agents.rglob("*")) if p.is_file()}
        self.assertEqual(before, after)
        self.assertEqual([], [p for p in self.jobs.rglob("*") if p.suffix == ".pyc"])

    def test_folders_that_are_not_there_give_no_dot(self):
        got = view.status_reader().verdict(self.ws, self.base / "none", NOW, self.base / "nowhere")
        self.assertEqual({"on": False, "why": []}, got)

    def test_the_module_opens_no_socket_and_starts_no_process(self):
        text = (TOOLS / "view_status.py").read_text(encoding="utf-8")
        for word in ("import subprocess", "import socket", "import urllib", "os.system(", "Popen("):
            self.assertNotIn(word, text)


class TestTheHelperSendsIt(Fixture):
    """The helper's documents carry the verdict: the menu's `trouble` and the `warning` of the `jobs` document."""

    def builder(self, warning=None):
        sys.path.insert(0, str(EXTRA))
        import live
        # view.py's siblings are loaded once per process, by key. A helper serves one workspace, but this process has run others:
        # one whose folder is gone may have loaded view_menu first. Until 0.98.0 the page build loaded it from the clone first.
        for key, mod in list(sys.modules.items()):
            if key.startswith("garrick_view_") and not Path(getattr(mod, "__file__", "") or "/").is_file():
                sys.modules.pop(key)
        readers = live.Readers(self.ws)
        inputs = live.Inputs()
        inputs.update({"warning": warning})
        return live.Builder(self.ws, self.jobs, readers, inputs, live.Clock("2026-11-20T10:00:00"))

    def test_the_menu_and_the_jobs_document_say_what_the_rule_says(self):
        self.plist("hourly", StartInterval=3600)
        self.beat("hourly", finished=stamp(10 * 3600))
        b = self.builder()
        self.assertEqual({"on": True, "why": ["job-critical"]}, b.build("jobs")["warning"])
        self.assertEqual({"on": True, "why": ["job-critical"]}, b.build("menu")["trouble"])

    def test_what_the_app_passes_is_not_the_verdict(self):
        b = self.builder({"on": True, "why": ["refused-today"]})
        self.assertEqual({"on": False, "why": []}, b.build("menu")["trouble"])

    def test_the_helper_reads_the_ledger_only_where_the_jobs_extra_is(self):
        write(self.jobs / "ledger.jsonl", json.dumps({"ts": NOW.timestamp() - 600, "job": "x", "refused": True}) + "\n")
        b = self.builder()
        b.ws = self.ws                       # a workspace with no System/jobs; the extra beside the status folder is the repository's
        found = b.extra()
        self.assertEqual(found, b.build("jobs")["warning"]["on"])
        (self.ws / "System" / "jobs").mkdir(parents=True, exist_ok=True)
        write(self.ws / "System" / "jobs" / "agent.py", "# x\n")
        self.assertTrue(b.extra())
        self.assertTrue(b.build("jobs")["warning"]["on"])

    def test_the_helper_loads_the_jobs_extras_lock_rule_as_the_page_does(self):
        b = self.builder()
        self.assertTrue(callable(b.holder()))

    def test_the_apps_own_note_of_what_it_drew_is_not_a_change_in_the_jobs(self):
        b = self.builder()
        write(self.jobs / "garrick-app-menu.json", "{}")
        write(self.jobs / "gr-brief.log", "x")
        self.assertEqual(["gr-brief.log"], [f[0] for f in b.build("jobs")["files"]])

    def test_a_change_in_the_jobs_folder_or_the_check_marks_the_menu(self):
        sys.path.insert(0, str(EXTRA))
        import live
        c = live.Classifier(self.ws, self.jobs)
        self.assertEqual({"jobs", "menu", "inbox", "waiting"}, c.kinds(str(self.jobs / "x.heartbeat.json")))
        self.assertEqual({"check", "menu", "context", "tabs", "waiting", "settings"}, c.kinds(str(self.store)))


if __name__ == "__main__":
    unittest.main()
