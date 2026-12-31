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

    def reader(self):
        holder = getattr(sys.modules.get("job"), "holder", None)        # the jobs extra's lock rule, as the page has it loaded
        return view.status_reader().verdict(self.ws, self.jobs, NOW, self.agents, holder, self.extra)

    def both(self, expect_on, why=None):
        """The reader's verdict on one case. Until 0.97.0 it was also held equal to the page's trouble flag; no page is built
        since 0.98.0, so the reader's answer is held alone (restored by fixc-0980, review M3)."""
        got = self.reader()
        self.assertEqual(expect_on, got["on"], got)
        if why is not None:
            self.assertEqual(why, got["why"])
        return got


class TestTheVerdictEqualsThePage(Fixture):
    def test_a_workspace_with_nothing_wrong_has_no_dot(self):
        self.plist("brief", StartCalendarInterval={"Hour": 6})
        self.beat("brief")
        self.keep({"errors": 0, "warnings": 2})
        self.both(False, [])

    def test_a_job_past_its_time_is_critical(self):
        self.plist("hourly", StartInterval=3600)
        self.beat("hourly", finished=stamp(10 * 3600))
        self.both(True, ["job-critical"])

    def test_a_job_whose_last_run_failed_is_critical(self):
        self.plist("brief", StartCalendarInterval={"Hour": 6})
        self.beat("brief", exit=4, reason="could not sign in")
        self.both(True, ["job-critical"])

    def test_a_quiet_exit_and_an_idle_job_are_not_critical(self):
        self.plist("brief", StartCalendarInterval={"Hour": 6}, EnvironmentVariables={"GARRICK_QUIET_EXITS": "5"})
        self.beat("brief", exit=5)
        self.beat("idler", idle=True, idle_days=9)
        self.both(False, [])

    def test_a_step_that_failed_in_a_run_under_way_is_critical(self):
        self.plist("nightly", StartInterval=7200)
        self.beat("nightly")
        lock = self.jobs / "nightly.lock"
        lock.mkdir()
        write(lock / "until", "%d %d %d\n" % (NOW.timestamp() + 600, os.getpid(), NOW.timestamp()))
        write(self.jobs / "nightly.steps.json", json.dumps([{"step": "a", "exit": 0}, {"step": "b", "exit": 2}]))
        self.both(True, ["job-critical"])

    def test_a_kept_check_with_errors_is_a_dot(self):
        self.keep({"errors": 3, "warnings": 0})
        self.both(True, ["check-errors"])

    def test_what_stands_in_contexts_closed_line_is_no_error_that_needs_the_user(self):
        """#970: a page of another form is an error of the check and no question; a wall error, and one nobody has words for, still count."""
        def err(check, message, path="Zones/Work/Acme/Threads/P/P.md", severity="error"):
            return {"check": check, "path": path, "message": message, "severity": severity}
        form = [err("threads", "no `### Resume here` block"), err("projects", "frontmatter `type` is 'x', should be project")]
        small = err("orphan", "links to nothing", severity="warning")
        rule = view.status_reader()
        self.keep({"errors": 2, "warnings": 1, "findings": form + [small]})
        self.both(False, [])
        for more in (err("walls", "links [[Garden]], in the Personal zone; zones never reference each other"), err("brand-new", "odd"), err("hooks", "no wall check")):
            with self.subTest(more=more):
                self.keep({"errors": 3, "warnings": 1, "findings": form + [small, more]})
                self.both(True, ["check-errors"])
                got = rule.yours(self.ws, rule.check_facts(self.ws, NOW))
                self.assertEqual((1, 0), (got["errors"], got["warnings"]))
        halt = err("threads", "the check stopped: KeyError")          # nobody knows what it would have found (#970)
        self.keep({"errors": 3, "warnings": 1, "findings": form + [small, halt]})
        self.both(True, ["check-errors"])
        self.assertEqual((1, 0), tuple(rule.yours(self.ws, rule.check_facts(self.ws, NOW))[k] for k in ("errors", "warnings")))
        self.keep({"errors": 2, "warnings": 1, "findings": form + [small]})
        now = dt.datetime.fromtimestamp(NOW.timestamp())
        said = lambda: [t for _, t, _ in status.attention(self.ws, now, rule.check_facts(self.ws, NOW), [], None, [], [], status.Links(self.ws))[0]]
        self.assertEqual([], [t for t in said() if t.startswith("The check found")])
        write(self.ws / "System" / "garrick-settings.json", json.dumps({"tidy": "ask"}))         # today's questions, and today's counts
        self.both(True, ["check-errors"])
        self.assertEqual(2, len([t for t in said() if t.startswith("The check found")]))

    def test_a_kept_check_that_failed_is_a_dot(self):
        self.keep({"failed": True, "errors": 0})
        # a kept result that records a check that did not run is no result at all: pending, which is no dot
        self.both(False, [])

    def test_no_kept_result_yet_is_no_dot(self):
        self.both(False, [])

    def test_a_result_from_the_future_or_of_another_workspace_is_no_result(self):
        self.keep({"errors": 3}, at=NOW.timestamp() + 3600)
        self.both(False, [])
        write(self.store, json.dumps({"workspace": "/elsewhere", "at": NOW.timestamp() - 5, "result": {"errors": 3}}))
        self.both(False, [])

    def test_a_kept_result_that_names_the_resolved_folder_is_this_workspaces_when_the_helper_was_given_a_link_to_it(self):
        link = self.base / "link-to-ws"
        link.symlink_to(self.ws)
        self.keep({"errors": 2})
        got = view.status_reader().verdict(link, self.jobs, NOW, self.agents)
        self.assertEqual({"on": True, "why": ["check-errors"]}, got)
        write(self.store, json.dumps({"workspace": str(self.base / "elsewhere"), "at": NOW.timestamp() - 5, "result": {"errors": 2}}))
        self.assertEqual({"on": False, "why": []}, view.status_reader().verdict(link, self.jobs, NOW, self.agents))

    def test_an_old_kept_result_still_counts(self):
        self.keep({"errors": 1}, at=NOW.timestamp() - 20 * 86400)
        self.both(True, ["check-errors"])

    def test_a_ledger_left_behind_with_no_jobs_extra_gives_no_dot(self):
        write(self.jobs / "ledger.jsonl", json.dumps({"ts": NOW.timestamp() - 600, "job": "x", "refused": True}) + "\n")
        self.both(False, [])

    def test_a_refusal_today_is_a_dot_and_one_of_two_days_ago_is_not(self):
        self.with_extra()
        write(self.jobs / "ledger.jsonl", json.dumps({"ts": NOW.timestamp() - 3 * 86400, "job": "x", "refused": True}) + "\n")
        self.both(False, [])
        write(self.jobs / "ledger.jsonl", json.dumps({"ts": NOW.timestamp() - 3 * 86400, "job": "x", "refused": True}) + "\nnot json\n"
              + json.dumps({"ts": NOW.timestamp() - 600, "job": "x", "refused": True}) + "\n")
        self.both(True, ["refused-today"])

    def test_every_reason_is_said_in_the_order_the_warning_names_them(self):
        self.with_extra()
        self.plist("hourly", StartInterval=3600)
        self.beat("hourly", finished=stamp(10 * 3600))
        self.keep({"errors": 1})
        write(self.jobs / "ledger.jsonl", json.dumps({"ts": NOW.timestamp() - 600, "job": "x", "refused": True}) + "\n")
        self.both(True, ["job-critical", "check-errors", "refused-today"])


class TestWhatTheTabCannotTell(Fixture):
    """#1074: the tab says "All good." only beside a `look` with no line, so each thing Garrick cannot tell has one."""

    def setUp(self):
        super().setUp()
        self.plist("gr-backup", StartCalendarInterval={"Hour": 6})
        self.beat("gr-backup")
        self.keep({"errors": 0, "warnings": 0})
        env = mock.patch.dict(os.environ, {"HOME": str(self.ws.parent / "home-of-look")})
        env.start()
        self.addCleanup(env.stop)

    def role(self, text):
        write(Path(os.environ["HOME"]) / ".config" / "garrick" / "machine.json", text)

    def look(self, model=None, now=NOW):
        model = {"repos": [], "wikis": []} if model is None else model
        return view.status_reader().document(self.ws, self.jobs, now, self.agents, model=model).get("look")

    def ids(self, **kw):
        return [x["id"] for x in (self.look(**kw) or {"lines": [{"id": "no look"}]})["lines"]]

    def test_a_healthy_workspace_has_no_line_and_the_time_is_the_looks_own(self):
        self.assertEqual({"at": NOW.isoformat(timespec="seconds"), "lines": []}, self.look())

    def test_a_laptop_copy_cannot_tell_how_the_jobs_went(self):
        self.role(json.dumps({"role": "roaming"}))
        self.assertEqual(["laptop"], self.ids())
        self.role(json.dumps({"role": "server"}))
        self.assertEqual([], self.ids())

    def test_a_record_or_a_schedule_that_does_not_read_is_said(self):
        write(self.jobs / "fetch.heartbeat.json", "{ not json")
        write(self.agents / "garrick.wrong.plist", "not a plist")
        write(self.agents / "com.example.other.plist", "not a plist")          # another program's
        self.assertEqual(["records"], self.ids())
        self.assertIn("2 jobs", self.look()["lines"][0]["text"])

    def test_a_part_that_was_not_read_is_said_and_an_empty_one_is_not(self):
        self.assertEqual(["repos", "wikis"], self.ids(model={}))
        self.assertEqual(["wikis"], self.ids(model={"repos": []}))

    def test_a_check_that_did_not_run_found_errors_or_is_old_is_said(self):
        self.store.unlink()
        self.assertEqual(["check"], self.ids())
        self.keep({"errors": 2, "warnings": 0})
        self.assertEqual(["check-errors"], self.ids())
        self.keep({"errors": 0, "warnings": 4}, at=NOW.timestamp() - 27 * 3600)
        self.assertEqual(["check-old"], self.ids())
        self.keep({"errors": 0, "warnings": 4}, at=NOW.timestamp() - 25 * 3600)
        self.assertEqual([], self.ids())
        (self.ws / "System" / "tools" / "check.py").unlink()
        self.assertEqual(["check"], self.ids())

    def test_a_wiki_whose_log_does_not_read_is_not_ok(self):
        rows = view.status_reader().wiki_rows({"wikis": [{"name": "Meetings", "when": None, "unread": True}, {"name": "Knowledge", "when": None, "unread": False}]})
        self.assertEqual([False, True], [r.get("ok") for r in rows])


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
        self.assertEqual({"check", "menu", "context", "tabs", "waiting", "settings", "work"}, c.kinds(str(self.store)))


if __name__ == "__main__":
    unittest.main()
