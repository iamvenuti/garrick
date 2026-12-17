"""The readers out of the page builder (0.98.0, P7i).

    cd tests && python3 -m unittest test_status_readers

Until 0.98.0 the read helper (`live.py`), Explore's writer (`explore.py`) and the app's build (`make-app.sh`, for the icon) loaded the whole
page builder, `status.py`, to call its readers, and the helper drew each row of *Waiting on you now* with the page's `need_row` and read the
HTML back. Held here:

    no page HTML     the row builders, and every reader the helper, Explore's writer and the icon use, are defined in modules with no page
                     markup in them (`status_reads.py`, `status_rows.py`; Explore's own page in `explore_page.py`, the mark in `mark.py`)
    never loaded     live.py, explore.py and make-app.sh's icon step name no `status.py` to load
    a broken page    with a `status.py` that cannot even be loaded, the helper still builds every document whole (the rows of Waiting on you
                     now among them) and Explore's writer still draws its page
    kept facts       five rules v0.97.0 held in test_status_look against the page builder, held again against the reader that has
                     each now (M3 of the 0.98.0 review): `commit_row` offers *Commit them* for one zone's repository only; `needs_you`
                     keeps each zone's late actions that zone's own and puts what failed first and the warnings last; `job_title`;
                     `step_reason`; the Guide shows a zone command only behind *Details*
"""
from __future__ import annotations

import ast
import importlib.util
import json
import re
import shutil
import sys
import tempfile
import time
import unittest
import datetime as dt
from unittest import mock
from pathlib import Path

sys.dont_write_bytecode = True

import fake_cmux  # noqa: E402
import live_case as lc  # noqa: E402

EXTRA = lc.REPO / "extras" / "status"
NOW = dt.datetime(2026, 11, 22, 9, 0)
# The row builders P7i names, and the rest of what the helper, Explore's writer and the icon read.
ROW_BUILDERS = ("attention", "attn_need", "late_need", "followup_entries", "followup_need", "followup_said", "job_need", "commit_row",
                "needs_you", "question_needs", "question_need")
READERS = ("desk_ready", "machine_role", "machine_said", "outbox_mod", "Links", "view_model", "todo_lists", "threads", "load_agent",
           "launchd_jobs", "jobs", "ledger", "inboxes", "repos", "questions_data", "questions_mod", "add_projects", "manage_data",
           "workspace_context", "view_reader", "explained", "nurture_fix", "drifted", "plain_title", "check_file", "check", "kept_said",
           "finding_queues", "queue_mod", "thread_actions", "sessions", "graph_styles", "zone_styles", "shared_launchers", "launchers_installed",
           "flags_file", "stored_words", "write_page")
MARKUP = re.compile(r"<(div|span|button|section|details|summary|svg|ul|li|label|select|input|dialog|h[1-6]|p|a)[\s>]")


def setUpModule():
    fake_cmux.start()


def tearDownModule():
    fake_cmux.stop()


def code_of(path: Path) -> str:
    """A module's code with its docstrings taken out: what it runs, not what it says."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if isinstance(body, list) and body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
                and isinstance(body[0].value.value, str):
            body[0] = ast.Pass()
    return ast.unparse(tree)


READER_FILES = ("status_reads.py", "status_rows.py", "context_lines.py", "explore_page.py", "mark.py", "status.py")


def definer(name: str) -> Path:
    """The file of the status extra that defines `name` at its top level: a reader module, else the page builder (status.py, last: it runs
    the others in its own namespace)."""
    for path in (EXTRA / n for n in READER_FILES):
        if not path.is_file():
            continue
        for node in ast.parse(path.read_text(encoding="utf-8")).body:
            names = [node.name] if isinstance(node, (ast.FunctionDef, ast.ClassDef)) else \
                [x.id for t in getattr(node, "targets", []) for x in ast.walk(t) if isinstance(x, ast.Name)]
            if name in names:
                return path
    raise AssertionError("nothing in the status extra defines %s" % name)


class TestNoPageHtml(unittest.TestCase):
    def test_the_row_builders_and_the_readers_live_where_no_page_is_drawn(self):
        for name in ROW_BUILDERS + READERS:
            path = definer(name)
            self.assertNotEqual("status.py", path.name, "%s is still the page builder's" % name)
            found = MARKUP.search(code_of(path))
            self.assertIsNone(found, "%s is defined in %s, which draws page markup: %r" % (name, path.name, found and found.group(0)))

    def test_explore_and_the_mark_are_drawn_in_modules_of_their_own(self):
        self.assertEqual("explore_page.py", definer("explore_page").name)
        self.assertEqual("explore_page.py", definer("graph_cards").name)
        self.assertEqual("mark.py", definer("app_icon").name)

    def test_the_zone_icons_a_reader_accepts_are_the_ones_explore_draws(self):
        reads = ast.literal_eval(re.search(r"^ZONE_ICON_NAMES = (\(.*\))$", (EXTRA / "status_reads.py").read_text(encoding="utf-8"), re.M).group(1))
        src = (EXTRA / "explore_page.py").read_text(encoding="utf-8")
        drawn = re.findall(r'^    "(\w+)": ', src[src.index("ZONE_ICONS = {"):src.index("}\n", src.index("ZONE_ICONS = {"))], re.M)
        self.assertEqual(sorted(drawn), sorted(reads))


class TestNeverLoaded(unittest.TestCase):
    def test_the_helper_explores_writer_and_the_icon_load_no_page_builder(self):
        for name in ("live.py", "explore.py"):
            code = code_of(EXTRA / name)
            self.assertNotIn("'status.py'", code, name)
            self.assertNotIn('"status.py"', code, name)
        script = (EXTRA / "app" / "make-app.sh").read_text(encoding="utf-8")
        at = script.index("app_icon()")
        icon = script[script.rindex("<<'PY'", 0, at):script.index("\nPY\n", at)]
        self.assertIn("mark.py", icon)
        self.assertNotIn('spec_from_file_location("status", status)', icon)


class TestWithABrokenPage(unittest.TestCase):
    """The extra copied whole into a workspace, its status.py replaced by one that raises when loaded."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.ws, self.home, self.jobs = lc.workspace(Path(self._tmp.name))
        here = self.ws / "System" / "status"
        if here.exists():
            shutil.rmtree(here)
        shutil.copytree(EXTRA, here, ignore=shutil.ignore_patterns("__pycache__", "app"))
        (here / "status.py").write_text('raise ImportError("the page builder was loaded")\n', encoding="utf-8")
        stamp = NOW.strftime("%Y-%m-%d %H:%M:%S")
        (self.jobs / "gr-brief.heartbeat.json").write_text(json.dumps({"job": "gr-brief", "exit": 1, "finished": stamp}), encoding="utf-8")
        gen = self.ws / "System" / "generated"
        gen.mkdir(parents=True, exist_ok=True)
        (gen / "status.check.json").write_text(json.dumps({"workspace": str(self.ws), "at": time.mktime(NOW.timetuple()) - 600,
                                                           "result": {"errors": 1, "warnings": 0, "findings": []}}), encoding="utf-8")
        self.here = here
        self.addCleanup(self.forget)

    def forget(self):
        root = str(Path(self._tmp.name).resolve())
        for key, mod in list(sys.modules.items()):
            where = getattr(mod, "__file__", None) or ""
            if where and str(Path(where).resolve()).startswith(root):
                sys.modules.pop(key, None)

    def load(self, name: str):
        spec = importlib.util.spec_from_file_location("readers_test_%s_%d" % (name, id(self)), str(self.here / (name + ".py")))
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod
        spec.loader.exec_module(mod)
        return mod

    def test_the_helper_builds_every_document_whole(self):
        live = self.load("live")
        b = live.Builder(self.ws, self.jobs, live.Readers(self.ws), live.Inputs(), live.Clock(NOW.isoformat()))
        waiting = b.build("waiting")
        self.assertIn("all", waiting, "the rows of Waiting on you now were left to the page")
        self.assertEqual([], waiting["left"])
        kinds = {n["kind"] for n in waiting["all"]}
        self.assertTrue({"job", "errors"} <= kinds, kinds)
        tabs = b.build("tabs")
        self.assertTrue(all("b" in t for t in tabs["tabs"]), tabs["tabs"])
        self.assertTrue(b.build("status")["readable"])
        self.assertIn("readable", b.build("context"))
        self.assertIn("api", b.build("settings"))
        self.assertTrue(b.drive() in (True, False))

    def test_explores_writer_draws_its_page(self):
        explore = self.load("explore")
        drawn = explore.page(self.ws, now=NOW, launchers=())
        self.assertTrue(drawn and drawn.lstrip().lower().startswith("<!doctype html>"), (drawn or "")[:80])


def beside(name: str):
    """A module of the status extra, loaded on its own under a name of this test's."""
    spec = importlib.util.spec_from_file_location("kept_facts_%s" % name, str(EXTRA / (name + ".py")))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


TODAY = dt.date(2026, 11, 9)


def todo_row(text, when=None, late=False):
    return {"text": text, "when": when, "late": late, "waiting": False, "alpha": text, "file": "Todo.md"}


def zone(name, rows):
    return {"zone": name, "groups": [("Inbox", rows)], "late": sum(1 for r in rows if r["late"]), "open": len(rows),
            "undated": sum(1 for r in rows if r["when"] is None)}


class KeptFacts(unittest.TestCase):
    """The five facts that are not about the page, on the readers that hold them since 0.98.0 (status_rows.py, status_reads.py,
    guide.py). Each assertion fails if its rule is broken."""

    @classmethod
    def setUpClass(cls):
        cls.rows = beside("status_rows")
        cls.reads = beside("status_reads")
        cls.guide = beside("guide")

    def test_commit_row_is_for_one_zone_only(self):
        rows, ws, now = self.rows, Path("/w"), dt.datetime(2026, 11, 14, 9, 0)
        base = {"name": "Work", "folder": ws / "Zones" / "Work", "dirty": 1, "changes": [("a.md", ("unstaged",))],
                "since": now - dt.timedelta(days=3)}
        with mock.patch.object(rows, "bounded_ready", return_value=True):
            buttons = rows.commit_row(ws, base, now)["buttons"]
            self.assertEqual([("commit", "Commit them", "Work", ["Zones/Work/a.md"])],
                             [(b["do"], b["label"], b["zone"], b["files"]) for b in buttons])
            others = {"the workspace's": dict(base, name="Workspace", folder=ws),
                      "the wikis'": dict(base, name="Wikis", folder=ws / "Wikis"),
                      "one wiki's": dict(base, name="Meetings", folder=ws / "Wikis" / "Meetings"),
                      "a conflicted file": dict(base, changes=[("a.md", ("conflicted",))]),
                      "too many files": dict(base, changes=[("f%d.md" % i, ("unstaged",)) for i in range(rows.COMMIT_MOST + 1)],
                                             dirty=rows.COMMIT_MOST + 1)}
            for why, other in others.items():
                with self.subTest(why):
                    self.assertEqual({}, rows.commit_row(ws, other, now))
        with mock.patch.object(rows, "bounded_ready", return_value=False):
            self.assertEqual({}, rows.commit_row(ws, base, now), "Commit them with no bounded commit")

    def test_each_zones_late_actions_stay_that_zones_own(self):
        lists = [zone("Work", [todo_row("a", dt.date(2026, 11, 2), True)]),
                 zone("Home", [todo_row("b", dt.date(2026, 11, 3), True), todo_row("c", dt.date(2026, 11, 4), True)])]
        items = self.rows.needs_you([], lists, TODAY)
        self.assertEqual([("Work", "1 late action"), ("Home", "2 late actions")], [(i["zone"], i["text"]) for i in items])
        self.assertEqual(["Work", "Home"], [i["tz"] for i in items])

    def test_what_failed_comes_before_late_actions_and_warnings_after(self):
        attn = [("warning", "w", "#jobs"), ("critical", "c", "#checks")]
        items = self.rows.needs_you(attn, [zone("Work", [todo_row("a", dt.date(2026, 11, 2), True)])], TODAY)
        self.assertEqual(["c", "1 late action", "w"], [i["text"] for i in items])

    def test_a_job_title_is_the_name_without_gr_and_hyphens(self):
        self.assertEqual("Nightly", self.reads.job_title("gr-nightly", {}))
        self.assertEqual("App update", self.reads.job_title("app-update", {}))
        self.assertEqual("Updates", self.reads.job_title("app-update", {}, {"GARRICK_JOB_TITLE": "Updates"}))
        self.assertEqual("Backup", self.reads.job_title("gr-backup", {"title": " Backup "}))

    def test_a_failed_step_of_a_run_under_way_is_named(self):
        self.assertEqual("Recall timed out", self.reads.step_reason([{"step": "recall", "exit": 124}]))
        self.assertEqual("Effort failed", self.reads.step_reason([{"step": "effort", "exit": 1}, {"step": "recall", "exit": 124}]))
        self.assertEqual("", self.reads.step_reason([{"step": "effort", "exit": 0}]))
        self.assertEqual("", self.reads.step_reason(None))

    def test_the_guide_shows_a_zone_command_only_behind_details(self):
        text = "# Zones\n\nChange a flag:\n\n```\npython3 System/tools/scaffold.py zone --name Garden --walled\n```\n\nList them:\n\n```\nls Zones\n```\n"
        html = self.guide.Renderer().render(text)
        shown = re.sub(r"<details class=\"gd-cmd\">.*?</details>", "", html, flags=re.S)
        self.assertNotIn("scaffold.py", shown)
        self.assertIn('<details class="gd-cmd"><summary>Details</summary><pre><code>python3 System/tools/scaffold.py zone', html)
        self.assertIn("<pre><code>ls Zones</code></pre>", shown)                      # any other block stays as it was


if __name__ == "__main__":
    unittest.main()
