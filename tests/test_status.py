"""The optional status page, extras/status/, against a fictional workspace.

    python3 -m unittest discover -s tests

The page must show names, parties, dates, counts, check findings and link
targets and never the body of a note, load nothing from the network, and write
nothing but itself.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import hashlib
import html as htmllib
import importlib.util
import io
import json
import os
import plistlib
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

import fixtures  # noqa: E402
from fixtures import build_workspace, meeting_page, project_hub, thread_note, write  # noqa: E402
import app_source

REPO = Path(__file__).resolve().parent.parent
STATUS = REPO / "extras" / "status" / "status.py"


def _load():
    spec = importlib.util.spec_from_file_location("garrick_status", STATUS)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


status = _load()


def stamp(t):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t))


def cards(html):
    """Every thread row's card, by thread name, as the page's script reads it."""
    out = {}
    for raw in re.findall(r'class="thread(?: sub)?"[^>]*data-card="([^"]*)"', html):     # a project's row is not a thread
        data = json.loads(htmllib.unescape(raw))
        out[(data["p"], data["n"])] = data
    return out


def thread_order(html, anchor='id="zone-work"'):
    """Row names in the order a zone lists them, live ones or its Parked fold:
    each project's row, then its threads."""
    start = html.index(anchor)
    block = html[start:html.index("</details>", start)]
    if anchor.startswith('id="zone-'):
        block = block.split('<details class="parked')[0]
    return [json.loads(htmllib.unescape(raw))["n"] for raw in re.findall(r'data-card="([^"]*)"', block)]


def luminance(hexa):
    def lin(c):
        c = int(c, 16) / 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    h = hexa.lstrip("#")
    return 0.2126 * lin(h[0:2]) + 0.7152 * lin(h[2:4]) + 0.0722 * lin(h[4:6])


def contrast(a, b):
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def trouble(html):
    """What the Needs attention list holds, as data (#443): [severity, the card or row it shows on, its line]."""
    m = re.search(r'id="trouble-data">(.*?)</script>', html, re.S)
    return json.loads(m.group(1)) if m else []


def attention_text(html):
    return "".join("%s<\n" % t[2] for t in trouble(html))


import fake_cmux  # noqa: E402


def setUpModule():
    fake_cmux.start()          # the page asks cmux which sessions are open: it gets a fake, never an installed one


def tearDownModule():
    fake_cmux.stop()


class StatusCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name).resolve()
        self.root = base / "Workspace"
        build_workspace(self.root)
        self.jobs = base / "jobs"
        self.jobs.mkdir()
        self.now = dt.datetime.now()
        # This machine's own LaunchAgents stay out: a test that wants plists writes them here.
        agents = mock.patch.object(status, "launch_agents", lambda: base / "LaunchAgents")
        agents.start()
        self.addCleanup(agents.stop)
        # So does its home: the settings that name a band are read from an empty one.
        (base / "empty-home").mkdir()
        home = mock.patch.dict(os.environ, {"HOME": str(base / "empty-home")})
        home.start()
        self.addCleanup(home.stop)

    def tearDown(self):
        self._tmp.cleanup()

    def page(self, **kw):
        return status.build(self.root, now=self.now, folder=self.jobs, **kw)


def graph_data(html):
    start = html.index('id="graph-data">') + len('id="graph-data">')
    return json.loads(html[start:html.index("</script>", start)])


class TestGraph(StatusCase):
    def node(self, data, name):
        return next(i for i, n in enumerate(data["nodes"]) if n["n"] == name)


    @unittest.skipUnless(shutil.which("node"), "Node is not installed")
    def test_the_preview_button_in_node(self):
        harness = r"""
        const vm = require("vm");
        const [js, hosted, flag, prefs] = JSON.parse(process.argv[1]);
        const ctx = { JSON, String, document: { addEventListener: () => {} } };
        ctx.window = hosted ? { webkit: { messageHandlers: { garrick: { postMessage: () => {} } } } } : {};
        if (flag) ctx.window.GarrickReadsNotes = true;
        if (prefs) ctx.window.GarrickPrefs = { launchers: () => prefs };
        vm.createContext(ctx);
        vm.runInContext(js + ";this.out=[window.GarrickNote.button('Wikis/Meetings/wiki/people/a & b.md','Dana \"D\" <W>'),"
                        + "window.GarrickNote.button('','Nothing'),window.GarrickNote.shown()]", ctx);
        process.stdout.write(JSON.stringify(ctx.out));
        """

        def button(hosted, flag, prefs=None):
            done = subprocess.run(["node", "-e", harness, json.dumps([status.NOTE_JS, hosted, flag, prefs])],
                                  capture_output=True, text=True, timeout=30)
            self.assertEqual(0, done.returncode, done.stderr)
            return json.loads(done.stdout)

        self.assertEqual(["", "", False], button(False, False))       # a browser
        self.assertEqual(["", "", False], button(False, True))
        self.assertEqual(["", "", False], button(True, False))        # an app built before Preview
        drawn = button(True, True)
        self.assertEqual(["", False], drawn[1:])
        # a magnifier (#219), not the word: Preview is its tooltip and its accessible name, and the glass is hidden from a screen reader
        self.assertRegex(drawn[0], r'^<button class="act nv-glass" type="button" data-note="Wikis/Meetings/wiki/people/a &amp; b\.md" '
                                   r'data-title="Dana &quot;D&quot; &lt;W&gt;" title="Preview" aria-label="Preview" aria-haspopup="dialog">'
                                   r'<svg viewBox="0 0 16 16" aria-hidden="true">.*</svg></button>$')
        self.assertNotIn(">Preview<", drawn[0])
        self.assertEqual(drawn, button(True, True, {"note": True}))         # a choice saved before Preview had one: offered
        self.assertEqual(drawn, button(True, True, {"preview": True}))
        # Settings › Opening a thread switches it off: no icon, and nothing opens the preview
        self.assertEqual(["", "", False], button(True, True, {"preview": False}))
        self.assertIn("if(!b||!able())return;", status.NOTE_JS)


class TestAllowedByYou(StatusCase):
    """Kept by you: the ledger of System/walls-allowed.json, read, shown on the Context card with Remove (#542, #582), and nothing more."""

    FILE = "Zones/Work/Acme Review/Threads/Pricing/Memo.md"

    def setUp(self):
        super().setUp()
        tools = self.root / "System" / "tools"
        tools.mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / "template" / "System" / "tools" / "garrick_lib.py", tools / "garrick_lib.py")
        write(self.root / self.FILE, "# Memo\n")

    def blob(self, rel):
        raw = (self.root / rel).read_bytes()
        return hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest()

    def ledger(self, *entries, version=1, commit=True):
        """The ledger on disk, and by default committed at the workspace root, which is the copy the page lists."""
        write(self.root / "System" / "walls-allowed.json", json.dumps({"version": version, "allowed": list(entries)}))
        if commit:
            if not (self.root / ".git").exists():
                fixtures.git_init(self.root)
            fixtures.commit_all(self.root, "ledger")

    def entry(self, **kw):
        row = {"path": self.FILE, "id": "3f9a1c2b7d", "blob": self.blob(self.FILE), "rule": "wording", "date": "2026-11-13", "by": "terminal"}
        row.update(kw)
        return row

    def section(self, html):
        start = html.index('<div id="kept-by-you">')
        return html[start:html.index("</div>", html.index("</ul></details>", start)) + 6]


    @unittest.skipUnless(shutil.which("node"), "Node is not installed")
    def test_remove_sends_walls_unallow_and_a_yes_takes_the_row_away(self):
        harness = r"""
        const vm = require("vm");
        const js = process.argv[1];
        const attrs = { "data-path": "Zones/Work/Acme Review/Memo.md", "data-id": "3f9a1c2b7d" };
        const group = { dataset: {}, querySelectorAll: s => [], querySelector: s => null, remove() {} };
        const row = { getAttribute: a => attrs[a], removed: false, remove() { this.removed = true; }, closest: s => s === ".kept" ? group : null };
        const button = { closest: s => s === ".cxa-row" ? row : null };
        const handlers = [];
        const cx = { querySelectorAll: s => s === ".cxa-row" ? [row] : [], addEventListener: (t, f) => handlers.push(f) };
        const sent = [], said = [];
        const window = { webkit: { messageHandlers: { garrick: { postMessage: m => sent.push(m) } } }, GarrickSay: s => said.push(s) };
        const ctx = { JSON, Object, window, GarrickSay: window.GarrickSay, document: { getElementById: id => id === "kept-by-you" ? cx : null } };
        vm.createContext(ctx);
        vm.runInContext(js, ctx);
        handlers.forEach(h => h({ target: { closest: s => s === "[data-unallow]" ? button : null } }));
        const refused = row.removed;
        window.GarrickActed({ verb: "walls-unallow", path: attrs["data-path"], id: attrs["data-id"] }, { ok: false, say: "No." });
        const afterRefusal = row.removed;
        window.GarrickActed({ verb: "walls-unallow", path: attrs["data-path"], id: attrs["data-id"] }, { ok: true });
        process.stdout.write(JSON.stringify({ sent, refused, afterRefusal, removed: row.removed }));
        """
        done = subprocess.run(["node", "-e", harness, status.questions_mod().CX_JS], capture_output=True, text=True, timeout=30)
        self.assertEqual(0, done.returncode, done.stderr)
        got = json.loads(done.stdout)
        self.assertEqual([{"act": {"verb": "walls-unallow", "path": "Zones/Work/Acme Review/Memo.md", "id": "3f9a1c2b7d"}}], got["sent"])
        self.assertFalse(got["refused"])                                               # nothing leaves the page before the answer
        self.assertFalse(got["afterRefusal"])                                          # a refusal keeps the row
        self.assertTrue(got["removed"])


class TestGuide(StatusCase):
    """#133: the Guide tab shows the docs the workspace was installed with,
    and every link on it stays on the page or opens on GitHub."""

    def setUp(self):
        super().setUp()
        spec = importlib.util.spec_from_file_location("garrick_install", REPO / "install.py")
        install = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(install)
        for rel in install.docs_files():                                       # as the installer ships them
            target = self.root / "System" / "garrick-docs" / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((REPO / "docs" / rel).read_bytes())

    def guide(self, html):
        start = html.index('<section class="tab" id="tab-guide"')
        return html[start:html.index("</section>", start)]

    def pages(self, html):
        start = html.index('<script type="text/html" id="guide-src">')
        return html[start:html.index("</script>", start)]


    def test_a_link_the_build_cannot_place_keeps_its_text(self):
        gd = status.guide_mod()
        docs = gd.Docs(self.root / "System" / "garrick-docs", "v1.0.0")
        self.assertEqual("#guide-concepts--wall", docs.resolve("extras/cmux.md", "../concepts.md#wall"))
        self.assertEqual("#guide-extras-cmux--a-sidebar", docs.resolve("extras/index.md", "#a-sidebar".join(("cmux.md", ""))))
        self.assertEqual("#guide-extras-index--x", docs.resolve("extras/index.md", "#x"))
        for bad in ("javascript:alert(1)", "file:///etc/passwd", "obsidian://open?vault=x", "/etc/passwd", "../../../x.md"):
            self.assertIsNone(docs.resolve("concepts.md", bad), bad)
        out = gd.inline("[x](javascript:alert(1)) and ![y](../../../secret.png)", lambda h: docs.resolve("concepts.md", h),
                        lambda s: docs.image("concepts.md", s))
        self.assertEqual("x and y", out)


def overview(html):
    start = html.index('id="tab-overview"')
    return html[start:html.index("</section>", start)]


def card_order(section):
    return re.findall(r'<details class="card" id="([a-z]+)"', section)


class TestCheckpointChip(StatusCase):
    """The checkpoint beside a resume point, read from the block's comment line
    and nothing else: a chip saying when the work was recorded, or that the
    block is out of date, and the order Recent gives the Threads card. No
    content of the block reaches the page, and the page gets no button for
    it: confirming a checkpoint is a wrap."""

    def setUp(self):
        super().setUp()
        # Whether a block is out of date is the workspace's own `resume_hash`
        # to answer, so the page reads a note the way the check does.
        tools = self.root / "System" / "tools"
        tools.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO / "template" / "System" / "tools" / "garrick_lib.py", tools / "garrick_lib.py")
        status._LIBS.clear()
        self.addCleanup(status._LIBS.clear)

    def note(self, project="Acme Review", thread="Pricing"):
        return self.root / "Zones" / "Work" / project / "Threads" / thread / (thread + ".md")

    def put(self, project="Acme Review", thread="Pricing", **kw):
        note = self.note(project, thread)
        note.write_text(fixtures.checkpoint(note.read_text(encoding="utf-8"), **kw), encoding="utf-8")
        return note

    def updated(self, project, thread, day):
        note = self.note(project, thread)
        note.write_text(note.read_text(encoding="utf-8").replace("updated: 2026-03-01", "updated: " + day),
                        encoding="utf-8")

    def touched(self, html, name):
        """What Recent on the Threads card sorts a row by: its data-r."""
        card = 'data-card="%s' % htmllib.escape('{"n":"%s"' % name, quote=True)
        threads = html[html.index('<details class="card" id="threads"'):]    # Your work draws the same card data above it
        tag = threads[threads.index(card):]
        return re.search(r' data-r="([^"]*)"', tag[:tag.index(">")]).group(1)


    def test_the_days_figure_stays_the_days_since_the_note_moved(self):
        self.put(at="2026-03-25T14:32:10+01:00")
        row = status.threads(self.root)["Work"]["rows"]
        pricing = next(r for r in row if r["thread"] == "Pricing")
        self.assertEqual(dt.date(2026, 3, 1), pricing["updated"])
        self.assertEqual(dt.date(2026, 3, 25), pricing["touched"])


class TestNoCatchUpButton(StatusCase):
    """#441: "catch me up" is a prompt, here, in a session or in Ask, and has no button, dialog, menu
    item or Obsidian command of its own."""


    def test_the_app_has_no_command_for_it(self):
        swift = app_source.read(REPO / "extras" / "status" / "app")
        self.assertNotRegex(swift, r"(?i)catch.?up")


class TestLaunchers(StatusCase):
    """Claude, Codex or cmux: offered for what is installed, chosen in Settings. Claude and Codex have one row each, a new
    session through the app's link (#652, #682)."""

    def app(self, folder, name, bundle=None, schemes=None):
        app = folder / (name + ".app")
        (app / "Contents").mkdir(parents=True)
        if bundle:
            info = {"CFBundleIdentifier": bundle}
            if schemes:                          # the link the app takes, as Claude's and Codex's own are
                info["CFBundleURLTypes"] = [{"CFBundleURLSchemes": list(schemes)}]
            with (app / "Contents" / "Info.plist").open("wb") as f:
                plistlib.dump(info, f)
        return app

    @unittest.skipUnless(sys.platform == "darwin", "the launchers are Mac apps")
    def test_known_by_bundle_id(self):
        apps = Path(self._tmp.name) / "Applications"
        self.app(apps, "ChatGPT", "com.openai.chat")                     # ChatGPT is not Codex
        self.app(apps, "Claude", "com.anthropic.claudefordesktop", ["claude"])
        self.app(apps, "cmux")                                           # no Info.plist: taken at its name
        self.assertEqual(("finder", "cmux", "claude"), status.launchers_installed([apps]))   # Finder: every Mac has it
        self.app(apps, "Codex", "com.openai.codex", ["codex"])
        self.assertEqual(("finder", "cmux", "codex", "claude"), status.launchers_installed([apps]))

    @unittest.skipUnless(sys.platform == "darwin", "the launchers are Mac apps")
    def test_a_launcher_that_cannot_work_is_not_offered(self):
        # Codex opens a new session through its link. An app too old to take it is never offered (#652, #682).
        apps = Path(self._tmp.name) / "Applications"
        self.app(apps, "Codex", "com.openai.codex")                      # installed, no link it takes
        self.assertEqual(("finder",), status.launchers_installed([apps]))
        self.assertEqual({"finder": None, "cmux": status.NOT_INSTALLED, "codex": status.NO_NEW_SESSION % "Codex",
                          "claude": status.NOT_INSTALLED}, status.launcher_state([apps]))
        shutil.rmtree(apps)
        self.app(apps, "Codex", "com.openai.codex", ["codex"])
        self.assertIsNone(status.launcher_state([apps])["codex"])


class TestPreviewFeatures(StatusCase):
    """The Todo list, the buttons that act and the menu bar, previews once and on with no flag now;
    the features still in preview stay off unless the workspace switches them on."""

    def todo(self):
        write(self.root / "Zones" / "Work" / "Todo.md",
              "# Work: open actions\n\n## Inbox\n\n- [ ] <action>\n- [ ] [[Pricing]]: Send the revised terms 📅 2000-01-03\n"
              "- [ ] Book the room · [src](https://example.com/mail) 📅 2999-01-01\n\n## Waiting on\n\n"
              "- [ ] [[Market Sizing]]: Numbers from Birch #waiting ⏳ 2999-02-01\n\n## Done\n\n- [x] Old one ✅ 2000-01-01\n")
        write(self.root / "Zones" / "Work" / "Acme Review" / "Threads" / "Pricing" / "Notes.md", "- [ ] Check the clause\n")


    def menu(self, html):
        m = re.search(r'<script type="application/json" id="menu-data">(.*?)</script>', html, re.S)
        return json.loads(m.group(1)) if m else None


    def test_a_project_without_threads_is_its_own_thread(self):
        write(self.root / "Zones" / "Work" / "Solo" / "Solo.md",
              "---\ntitle: Solo\ntype: project\nparty: acme\nstatus: dormant\nupdated: 2026-03-02\n---\n\n# Solo\n")
        write(self.root / "Zones" / "Work" / "Gone" / "Gone.md", "---\ntype: project\nstatus: closed\n---\n")
        T = status.threads(self.root)
        solo = [r for r in T["Work"]["parked"] if r["project"] == "Solo"]
        self.assertEqual(1, len(solo))                                   # dormant reads as parked
        self.assertEqual(("Solo", "Solo/Solo.md"), (solo[0]["thread"], solo[0]["rel"]))
        self.assertFalse([r for r in T["Work"]["rows"] + T["Work"]["parked"] if r["project"] == "Gone"])
        self.assertEqual(["Acme Review", "Birch Entry"], sorted({r["project"] for r in T["Work"]["rows"]}))   # projects with threads list those

    def test_garrick_and_the_workspace_read_lines_alike(self):
        tl = status.todo_lines()
        p = tl.parse("- [ ] [[Acme/Pricing|Pricing]]: Send it #waiting 🔺 ⏳ 2026-10-09")
        self.assertEqual(("Pricing", "Send it", "2026-10-09", True), (p["thread"], p["text"], p["scheduled"], p["waiting"]))


class TestJobs(StatusCase):
    def heartbeat(self, code=0):
        now = self.now.timestamp()
        (self.jobs / "brief.heartbeat.json").write_text(json.dumps(
            {"job": "brief", "finished": stamp(now - 60), "exit": code, "seconds": 30, "items": 2, "idle_days": 0}))


    def plists(self, **jobs):
        """A LaunchAgents folder holding one plist per job, each as given."""
        folder = self.jobs.parent / "LaunchAgents"
        folder.mkdir(exist_ok=True)
        for name, extra in jobs.items():
            body = {"Label": "garrick." + name, "ProgramArguments": ["/usr/bin/python3", "/w/System/jobs/job.py", name, "--", "true"]}
            body.update(extra)
            (folder / (name + ".plist")).write_bytes(plistlib.dumps(body))
        return mock.patch.object(status, "launch_agents", lambda: folder)

    def test_schedules_read_monthly_weekly_and_daily(self):
        with self.plists(monthly={"StartCalendarInterval": {"Day": 1, "Hour": 9, "Minute": 0}},
                         weekly={"StartCalendarInterval": [{"Weekday": 1, "Hour": 7}, {"Weekday": 4, "Hour": 7}]},
                         daily={"StartCalendarInterval": {"Hour": 23, "Minute": 30}}):
            got = status.launchd_jobs()
        self.assertEqual(("monthly day 1, 09:00", dt.timedelta(days=32)), (got["monthly"]["schedule"], got["monthly"]["late"]))
        self.assertEqual(("weekly Mon 07:00, Thu 07:00", dt.timedelta(days=8)), (got["weekly"]["schedule"], got["weekly"]["late"]))
        self.assertEqual(("daily 23:30", dt.timedelta(days=2)), (got["daily"]["schedule"], got["daily"]["late"]))


    def test_a_job_not_run_yet_shows_without_a_jobs_folder(self):
        with self.plists(sweep={"StartInterval": 900}):
            J = status.jobs(self.jobs.parent / "no-such-folder", self.now)
        self.assertEqual([("sweep", "not run yet", "every 15 min")], [(j["name"], j["status"], j["schedule"]) for j in J])


    def ledger(self, *entries):
        with (self.jobs / "ledger.jsonl").open("w", encoding="utf-8") as f:
            for e in entries:
                f.write(json.dumps(dict({"ts": self.now.timestamp() - 600}, **e)) + "\n")

    def attention(self, html):
        return attention_text(html)


    def card(self, html):
        start = html.index('id="jobs"')
        return html[start:html.index("</details>", start)]


    def test_the_log_tail_is_cut_and_starts_on_a_whole_line(self):
        log = self.jobs / "brief.log"
        log.write_text("x" * 70000 + "\nshort\n" + "y" * 400 + "\n")
        self.assertEqual(["short", "y" * 300], status.log_tail(log))            # the part line the read began in is dropped
        log.write_text("first\nsecond\n")
        self.assertEqual(["first", "second"], status.log_tail(log))             # read from the start: nothing dropped

    def test_an_about_that_is_not_text_is_not_shown(self):
        with self.plists(brief={"StartCalendarInterval": {"Hour": 7}, "EnvironmentVariables": {"GARRICK_ABOUT": 7}}):
            self.assertEqual("", status.launchd_jobs()["brief"]["about"])

    def test_every_shipped_plist_says_what_its_job_does(self):
        every = sorted(REPO.joinpath("extras").rglob("*.plist"))
        # 0.95.0 (R4, #848): remote access's start-up item, which Garrick.app carries and registers, is a plist too. It is the service's, not
        # a scheduled job's, and runs no job: test_remote_app_agent holds it. The jobs are the rest.
        agent = REPO / "extras" / "remote" / "agent" / "garrick.remote.plist"
        self.assertIn(agent, every)
        shipped = [p for p in every if p != agent]
        self.assertEqual(7, len(shipped))                       # the evening status build is the nightly's last step (#276)
        for plist in shipped:
            with self.subTest(plist.name):
                p = plistlib.loads(plist.read_bytes())
                self.assertTrue(status.garrick_job(p["Label"]))
                self.assertTrue(p["EnvironmentVariables"].get("GARRICK_ABOUT", "").strip())
    def test_the_page_knows_the_renames_the_jobs_extra_makes(self):
        agent = importlib.util.module_from_spec(spec := importlib.util.spec_from_file_location(
            "garrick_agent_names", REPO / "extras" / "jobs" / "agent.py"))
        spec.loader.exec_module(agent)
        self.assertEqual((agent.RENAMED, agent.RETIRED, agent.GARRICK_PREFIX),
                         (status.RENAMED_JOBS, status.RETIRED_JOBS, status.GARRICK_PREFIX))

    def old_runs(self, name, days=(2, 1)):
        """A job's heartbeat and log under `name`, from runs `days` ago."""
        runs = [(self.now - dt.timedelta(days=d)).replace(hour=5, minute=15, second=0, microsecond=0) for d in days]
        (self.jobs / (name + ".log")).write_text("".join("===== %s  %s  exit 0  (40s) =====\n\n" % (stamp(t.timestamp()), name)
                                                         for t in runs))
        (self.jobs / (name + ".heartbeat.json")).write_text(json.dumps(
            {"job": name, "finished": stamp(runs[-1].timestamp()), "exit": 0, "ok": True}))
        return runs


    def test_an_agent_job_that_exited_0_with_a_refusal_shows_look_not_fine(self):
        """#567: exit 0 and a reason in the heartbeat: a warning, with the reason as its words."""
        (self.jobs / "gr-todo-sweep.heartbeat.json").write_text(json.dumps({
            "job": "gr-todo-sweep", "finished": self.now.strftime("%Y-%m-%d %H:%M:%S"), "exit": 0, "ok": True, "quiet": False,
            "agent": True, "reason": "the assistant was refused Bash", "title": "Sweep", "seconds": 5}))
        (self.jobs / "gr-clean.heartbeat.json").write_text(json.dumps({
            "job": "gr-clean", "finished": self.now.strftime("%Y-%m-%d %H:%M:%S"), "exit": 0, "ok": True, "quiet": False,
            "agent": True, "reason": None, "title": "Clean", "seconds": 5}))
        rows = {j["name"]: (j["state"], j["status"]) for j in status.jobs(self.jobs, self.now)}
        self.assertEqual(("warning", "the assistant was refused Bash"), rows["gr-todo-sweep"])
        self.assertEqual(("good", "ok"), rows["gr-clean"])


    def test_a_renamed_jobs_calls_count_under_its_new_name(self):
        self.ledger({"job": "todo-sweep", "cost_usd": 0.5, "exit": 0}, {"job": "gr-todo-sweep", "cost_usd": 0.25, "exit": 0})
        sweep = {"ProgramArguments": ["/usr/bin/python3", "/w/System/jobs/job.py", "gr-todo-sweep", "--agent", "--", "true"],
                 "StartCalendarInterval": {"Hour": 5, "Minute": 45}}
        with self.plists(**{"gr-todo-sweep": sweep}):
            L = status.ledger(status.load_agent(self.root), self.jobs, self.now)
        self.assertEqual({"gr-todo-sweep": 1, "todo-sweep": 1}, {k: v["calls"] for k, v in L["by"].items()})   # not renamed
        sweep["EnvironmentVariables"] = {"GARRICK_RENAMED_FROM": "todo-sweep"}
        with self.plists(**{"gr-todo-sweep": sweep}):                            # renamed now: the calls from before move
            L = status.ledger(status.load_agent(self.root), self.jobs, self.now)
        self.assertEqual({"gr-todo-sweep": 2}, {k: v["calls"] for k, v in L["by"].items()})
        self.ledger({"job": "todo-sweep", "cost_usd": 0.5, "exit": 0, "ts": self.now.timestamp() + 60})
        with self.plists(**{"gr-todo-sweep": sweep}):                            # a call under the old name since: not Garrick's
            L = status.ledger(status.load_agent(self.root), self.jobs, self.now + dt.timedelta(minutes=5))
        self.assertEqual({"todo-sweep": 1}, {k: v["calls"] for k, v in L["by"].items()})

    def test_a_stopped_request_is_not_a_failed_call(self):
        """#294: a request ended with Ask's Stop is billed with exit 1, and
        the calls table counted it as failed."""
        self.ledger({"job": "ask", "cost_usd": 0.01, "exit": 1, "subtype": "stopped"},
                    {"job": "ask", "cost_usd": 0.01, "exit": 1, "subtype": "error_during_execution"},
                    {"job": "ask", "cost_usd": 0.01, "exit": 0, "subtype": "success"})
        with self.plists():
            L = status.ledger(status.load_agent(self.root), self.jobs, self.now)
        self.assertEqual((3, 1), (L["by"]["ask"]["calls"], L["by"]["ask"]["failed"]))

    def test_the_evening_builds_row_goes_by_the_nightlys_first_run(self):
        """#276: the jobs folder decides, not the .retired file, which the
        user may delete: status is hidden once the nightly is there and no
        status run has finished since the nightly's first."""
        self.old_runs("status", days=(2,))
        nightly = {"ProgramArguments": ["/usr/bin/python3", "/w/System/jobs/job.py", "gr-nightly", "--", "true"],
                   "StartCalendarInterval": {"Hour": 5, "Minute": 15}}
        stat = {"ProgramArguments": ["/usr/bin/python3", "/w/System/jobs/job.py", "status", "--", "true"],
                "StartCalendarInterval": {"Hour": 23, "Minute": 30}}
        with self.plists(status=stat):
            self.assertEqual(["status"], [j["name"] for j in status.jobs(self.jobs, self.now)])   # no nightly yet
        (self.jobs.parent / "LaunchAgents" / "status.plist").unlink()                           # unloaded; no .retired kept
        self.assertEqual(["status"], [j["name"] for j in status.jobs(self.jobs, self.now)])       # still no nightly
        self.old_runs("gr-nightly", days=(1,))
        with self.plists(**{"gr-nightly": nightly}):
            self.assertEqual(["gr-nightly"], [j["name"] for j in status.jobs(self.jobs, self.now)])
            t = self.now - dt.timedelta(hours=1)                                                 # a status run since: yours
            (self.jobs / "status.heartbeat.json").write_text(json.dumps({"job": "status", "finished": stamp(t.timestamp()),
                                                                         "exit": 1, "ok": False}))
            J = {j["name"]: j for j in status.jobs(self.jobs, self.now)}
        self.assertEqual(["gr-nightly", "status"], sorted(J))
        self.assertEqual("critical", J["status"]["state"])

    def test_a_job_of_yours_under_an_old_name_keeps_its_row(self):
        """#275: a backup of yours, run by cron or a hook, that fails after
        Garrick's backup was renamed does not hide behind gr-backup's row."""
        self.old_runs("backup", days=(3,))
        backup = {"ProgramArguments": ["/usr/bin/python3", "/w/System/jobs/job.py", "gr-backup", "--", "true"],
                  "StartCalendarInterval": {"Hour": 12, "Minute": 30}, "EnvironmentVariables": {"GARRICK_RENAMED_FROM": "backup"}}
        with self.plists(**{"gr-backup": backup}):
            renamed = (self.now - dt.timedelta(days=2)).timestamp()               # the plist renamed two days ago
            os.utime(self.jobs.parent / "LaunchAgents" / "gr-backup.plist", (renamed, renamed))
            J = {j["name"]: j for j in status.jobs(self.jobs, self.now)}
            self.assertEqual(["gr-backup"], list(J))                              # Garrick's, from before: folded
            t = self.now - dt.timedelta(minutes=10)                               # then a run of yours, failing
            (self.jobs / "backup.log").write_text((self.jobs / "backup.log").read_text()
                                                  + "===== %s  backup  exit 1  (2s) =====\n\n" % stamp(t.timestamp()))
            (self.jobs / "backup.heartbeat.json").write_text(json.dumps({"job": "backup", "finished": stamp(t.timestamp()),
                                                                         "exit": 1, "ok": False}))
            J = {j["name"]: j for j in status.jobs(self.jobs, self.now)}
        self.assertEqual(["backup", "gr-backup"], sorted(J))
        self.assertEqual("critical", J["backup"]["state"])
        self.assertEqual(1, len(J["gr-backup"]["runs"]))                          # only Garrick's run from before
        self.assertEqual("none", J["gr-backup"]["state"])

    def test_a_nightly_local_not_executable_is_amber(self):
        self.old_runs("gr-nightly", days=(1,))
        hb = json.loads((self.jobs / "gr-nightly.heartbeat.json").read_text())
        hb["steps"] = [{"step": "nurture", "exit": 0},
                       {"step": "nightly.local", "exit": 0, "skipped": "not executable (chmod +x /w/System/jobs/nightly.local)"}]
        (self.jobs / "gr-nightly.heartbeat.json").write_text(json.dumps(hb))
        row = status.jobs(self.jobs, self.now, {})[0]
        self.assertEqual(("warning", "nightly.local skipped: not executable (chmod +x /w/System/jobs/nightly.local)"),
                         (row["state"], row["status"]))


    def test_odd_plists_are_passed_over(self):
        folder = self.jobs.parent / "LaunchAgents"
        folder.mkdir()
        (folder / "list.plist").write_bytes(plistlib.dumps(["not", "a", "dict"]))
        (folder / "args.plist").write_bytes(plistlib.dumps({"ProgramArguments": "job.py brief"}))
        (folder / "broken.plist").write_text("<plist>")
        with mock.patch.object(status, "launch_agents", lambda: folder):
            self.assertEqual({}, status.launchd_jobs())


class TestChangedFiles(StatusCase):
    """The Repositories card counts changed files and says what they are. It
    never calls them commits, and it offers no way to commit them."""

    def test_reads_porcelain_one_entry_per_file(self):
        porcelain = "\0".join(["M  staged.md", " M edited.md", "MM both.md", "R  new name.md", "old name.md",
                               "?? notes/draft.md", "UU merge.md", " D gone.md", ""])
        self.assertEqual([("staged.md", ("staged",)), ("edited.md", ("unstaged",)), ("both.md", ("staged", "unstaged")),
                          ("new name.md", ("staged",)), ("notes/draft.md", ("untracked",)), ("merge.md", ("conflicted",)),
                          ("gone.md", ("unstaged",))], status.changed_files(porcelain))
        self.assertEqual([], status.changed_files(""))


    @unittest.skipUnless(shutil.which("git"), "needs git")
    def test_reading_a_repository_never_writes_its_index(self):
        """git status refreshes a stale index and writes it under index.lock,
        and a commit a session starts in that moment fails on the lock. The
        page only reads, so it never takes the lock (0.46.1)."""
        from fixtures import commit_all, git_init
        work = self.root / "Zones" / "Work"
        git_init(work)
        commit_all(work)
        hub = work / "Acme Review" / "Acme Review.md"
        later = hub.stat().st_mtime + 120
        os.utime(hub, (later, later))                    # the same bytes, a new time: the index is stale
        index = work / ".git" / "index"
        before = index.read_bytes()
        R = {r["name"]: r for r in status.repos(self.root)}
        self.assertEqual(0, R["Work"]["dirty"])
        self.assertEqual(before, index.read_bytes())
        self.assertFalse((work / ".git" / "index.lock").exists())

    def test_one_file_is_singular_and_a_clean_repository_says_so(self):
        self.assertEqual("1 changed file", status.say_files(1))
        self.assertEqual("12 changed files", status.say_files(12))
        self.assertEqual("", status.say_kinds([]))


class TestRebuildAndWorkspace(StatusCase):

    def run_main(self, *extra):
        return TestSelfContained.run_main(self, *extra)


    def test_a_mistyped_workspace_stops(self):
        wrong = Path(self._tmp.name).resolve() / "Workspce"
        with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as stop:
            status.main(["--workspace", str(wrong)])
        self.assertIn("is not a Garrick workspace", str(stop.exception.code))
        self.assertFalse(wrong.exists())
        bare = Path(self._tmp.name).resolve() / "Elsewhere"
        bare.mkdir()
        with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit):
            status.main(["--workspace", str(bare)])
        self.assertEqual([], list(bare.iterdir()))


class TestWhatThisMachineHas(StatusCase):
    """cmux and the other apps are optional: the page asks at every build and
    offers only what will work. Obsidian it never asks about (#318)."""

    def setUp(self):
        super().setUp()
        self.apps = Path(self._tmp.name).resolve() / "Applications"
        self.apps.mkdir()

    def install(self, name):
        (self.apps / (name + ".app")).mkdir()


    @unittest.skipUnless(shutil.which("node"), "Node is not installed")
    def test_copy_open_x_only_where_nothing_opens_it(self):
        # PANEL_JS run in Node, as a browser and as a host with the bridge (the
        # app, or Obsidian's tab), on a card with a folder and one without.
        harness = r"""
        const vm = require("vm");
        const [js, hosted, launchers, card] = JSON.parse(process.argv[1]);
        const store = {};
        const ctx = { JSON, String, Array, localStorage: { getItem: (k) => store[k] || null, setItem: (k, v) => { store[k] = v; } },
                      document: { getElementById: () => null, addEventListener: () => {}, body: { dataset: { launchers } } } };
        ctx.window = hosted ? { webkit: { messageHandlers: { garrick: { postMessage: () => {} } } } } : {};
        vm.createContext(ctx);
        vm.runInContext(js + ";this.out=Panel.acts(" + JSON.stringify(card) + ")", ctx);
        process.stdout.write(ctx.out);
        """
        import subprocess

        def acts(hosted, launchers, card):
            done = subprocess.run(["node", "-e", harness, json.dumps([status.PANEL_JS, hosted, launchers, card])],
                                  capture_output=True, text=True, timeout=30)
            self.assertEqual(0, done.returncode, done.stderr)
            return done.stdout

        card = {"n": "Pricing", "w": "Pricing", "u": "obsidian://open?file=Pricing", "f": "/ws/Zones/Work/Acme Review/Threads/Pricing"}
        self.assertIn("Copy “open Pricing”", acts(False, "finder,cmux", card))         # a browser can only copy
        hosted = acts(True, "finder,cmux", card)
        self.assertIn('data-launch="finder"', hosted)                                   # the app offers its launchers
        self.assertNotIn("Copy “open Pricing”", hosted)                                 # and no phrase to copy beside them
        self.assertIn("Copy “open Pricing”", acts(True, "", card))                      # no app offered: copying is all there is
        self.assertIn("Copy “open Pricing”", acts(True, "finder,cmux", dict(card, f=None)))   # nor a folder to open


class TestApp(unittest.TestCase):
    APP = REPO / "extras" / "status" / "app"

    def test_the_app_is_built_not_shipped(self):
        self.assertTrue(os.access(self.APP / "make-app.sh", os.X_OK))
        self.assertEqual({"GarrickFinder.swift", "make-app.sh", "sources.txt", *app_source.names()}, {p.name for p in self.APP.iterdir() if not p.name.startswith(".")})

    def test_the_app_changes_no_file(self):
        swift = app_source.read(self.APP)
        # It only looks, but for what it last filled its menu with, in the jobs folder, outside the workspace.
        # contentsOfDirectory lists the zones for the Ask window's selector (#317). Codex opens through its link since 0.80.0 (#682),
        # so the app no longer looks for its command-line launcher; isExecutableFile asks only whether the read helper's Python is there (P7d).
        self.assertEqual({"attributesOfItem", "fileExists", "createDirectory", "contentsOfDirectory", "isExecutableFile"},
                         set(re.findall(r"FileManager\.default\.(\w+)", swift)))
        self.assertEqual(["helper.noPython = !FileManager.default.isExecutableFile(atPath: python)"],
                         re.findall(r".*FileManager\.default\.isExecutableFile.*", swift.replace("\t", "")))
        self.assertEqual(["try? FileManager.default.createDirectory(at: jobsDir,"], re.findall(r"try\? FileManager\.default\.createDirectory\(at: \w+,", swift))
        # The kept documents (L4 of the 0.97.0 review): one file each, in the app's own folder under Application Support, never in the workspace
        self.assertEqual(["write(to: file,", "write(to: menuReport,"], sorted(re.findall(r"write\(to: \w+,", swift)))
        keep = swift[swift.index("func liveKeepWrite("):swift.index("func liveKeptRead(")]
        self.assertIn('let file = liveKeptFolder.appendingPathComponent(name + ".json")', keep)
        self.assertIn("try data.write(to: file, options: [.atomic])", keep)
        self.assertIn("withBundleIdentifier: cmuxBundle", swift)               # cmux through Launch Services, no socket
        self.assertIn("withBundleIdentifier: claudeBundle", swift)
        # Claude and Codex share one launcher since 0.80.0 (#682): each still found through Launch Services by its bundle id
        self.assertIn('let (bundle, label) = app == "claude" ? (claudeBundle, "Claude") : (codexBundle, "Codex")', swift)
        self.assertIn("NSWorkspace.shared.urlForApplication(withBundleIdentifier: bundle)", swift)
        self.assertIn("guard let folder = inWorkspace(path)", swift)          # only a folder of this workspace

    def test_the_menu_bar(self):
        swift = app_source.read(self.APP)
        self.assertIn("statusItem == nil }", swift)                           # with the icon, closing the window keeps the app
        self.assertIn("RegisterEventHotKey(", swift)                          # a hotkey without Accessibility permission
        dictation = app_source.read(self.APP, only="AppDictation.swift")        # the dictation file: the one place that presses a key
        self.assertEqual(swift.count("AXIsProcessTrusted"), dictation.count("AXIsProcessTrusted"))   # asked for only to press a dictation key
        self.assertIn("SMAppService.mainApp", swift)                          # open at login, as a login item
        self.assertIn("final class RowView: NSView", swift)                   # a row is clicked and opens a submenu
        self.assertIn("override func mouseUp(with event: NSEvent)", swift)
        self.assertIn("final class ActionBar: NSView", swift)                 # the actions on one line, as icons
        self.assertIn("guard menu === statusItem?.menu else { return }", swift)   # a submenu is never refilled with the menu
        self.assertIn("if !window.isVisible { showWindow() }", swift)          # never an app with nothing to click
        self.assertIn("NSColor.labelColor.setFill()", swift)                 # the mark in the menu bar's own colours
        self.assertIn("NSAppearance.currentDrawing()", swift)

    def test_the_ask_box_can_start_dictation(self):
        swift = app_source.read(self.APP)
        show = app_source.member(swift, "	@objc func showAsk(")
        self.assertIn("let opening = !(p.isVisible && p.isKeyWindow)", show)   # a second press never stops a tool that toggles
        self.assertLess(show.index("p.makeFirstResponder(askField)"), show.index("if opening { startDictation() }"))   # the field first
        start = swift[swift.index("	func startDictation()"):swift.index("	func setDictation(")]
        self.assertIn('if checking { return heard.append("dictation:" + mode.rawValue) }', start)   # --check presses nothing
        self.assertIn('NSApp.sendAction(Selector(("startDictation:")), to: NSApp, from: nil)', start)   # macOS Dictation needs no key
        self.assertIn("guard self?.askPanel?.isKeyWindow == true else { return }", start)   # the box gone, nothing is pressed
        fn = swift[swift.index("func tapFn()"):swift.index("func press(_ spec:")]
        for part in ("virtualKey: 63", "e.type = .flagsChanged", ".maskSecondaryFn", "e.post(tap: .cghidEventTap)", "now() + 0.08"):
            self.assertIn(part, fn)                                          # Fn as the probes on #35 found a tool hears it
        # A tool that pastes its transcript with ⌘V reaches the field only through Edit › Paste.
        self.assertIn('item("Paste", #selector(NSText.paste(_:)), "v")', swift[swift.index('sub("Edit", ['):])

    def test_the_panel(self):
        swift = app_source.read(self.APP)
        self.assertIn("enum PanelEdge: String { case left, right, top }", swift)
        self.assertIn("[.borderless, .nonactivatingPanel]", swift)             # it never brings the app forward
        self.assertIn(".canJoinAllSpaces, .fullScreenAuxiliary", swift)        # on every Space, beside full-screen apps
        self.assertIn("auxiliaryTopLeftArea", swift)                           # the notch, from the screen itself
        self.assertIn("addGlobalMonitorForEvents(matching: [.mouseMoved", swift)   # the pointer, which needs no permission
        self.assertNotIn("addGlobalMonitorForEvents(matching: [.keyDown", swift)   # keys from other apps would
        self.assertIn("asyncAfter(deadline: .now() + 0.25", swift)              # resting at the edge, not passing by
        self.assertIn("p.y >= v.maxY - v.height / 3", swift)                   # a side opens from its top third only
        self.assertNotIn("Find a thread, or ask Garrick", swift)              # the field only finds (#310)
        self.assertIn('TextField("Find a project or thread", text: $model.filter)', swift)
        self.assertNotIn("launch(app, workspace.path, phrase: text)", swift)    # no assistant opened with the words
        for gone in ("answersHere", "askVia", "model.answer", "submitAsk", "asking()", "var ask: ((String) -> Void)?"):
            self.assertNotIn(gone, swift)
        view = swift[swift.index("struct PanelView: View {"):]
        first = view[view.index("func first()"):]
        self.assertIn("guard !query.isEmpty else { return nil }", first[:first.index("\n\t}\n")])
        self.assertIn(".onSubmit {\n\t\t\t\t\t\tif let open = first() { model.perform(open) }\n\t\t\t\t\t}", view)
        self.assertIn("func takeAway()", swift)                                # neither icon nor panel: the window comes back
        self.assertIn("edgePanel == nil && statusItem == nil }", swift)

    def test_the_inbox_row_is_a_status_line_empty_and_a_button_otherwise(self):
        """#311: empty, "Inbox empty", with nothing to run, in the panel and the
        menu; waiting, "Process the Inbox · N waiting", a button that closes the
        panel and opens assistant()'s app; with no assistant on, it says so."""
        swift = app_source.read(self.APP)
        inbox = swift[swift.index("	func inbox() -> InboxRow? {"):]
        inbox = inbox[:inbox.index("\n	}\n")]
        self.assertIn('guard n > 0 else { return InboxRow(title: "Inbox empty", waiting: 0, places: "", act: nil, why: "") }', inbox)
        self.assertIn('+ " · \\(n) waiting"', inbox)
        self.assertIn("guard let app = assistant() else {", inbox)
        self.assertIn("act: nil,", inbox[inbox.index("guard let app = assistant() else {"):])     # none on: no action
        self.assertIn("Switch on Claude, Codex or cmux", inbox)
        line = swift[swift.index("struct PanelInboxLine: View {"):]
        line = line[:line.index("\n}\n")]
        self.assertIn("if let run = inbox.run {", line)
        self.assertIn("Button {", line)                                       # a button, not a tap gesture
        self.assertNotIn("onTapGesture", line)
        self.assertIn("perform(run)", line)                                   # model.perform: the panel closes, then it opens
        self.assertIn("NSCursor.pointingHand.push()", line)
        self.assertIn(".onDisappear { pointing(false) }", line)             # a row hidden under the pointer pops the hand
        self.assertIn("hover ? Color.primary.opacity(0.09) : .clear", line)
        self.assertIn("} else {\n\t\t\tline\n\t\t}", line)                   # empty: the line alone, no hover, no action
        self.assertIn(".foregroundColor(inbox.run == nil ? .secondary : .primary)", line)
        self.assertIn("PanelInboxLine(inbox: inbox, perform: model.perform)", swift)
        item = swift[swift.index("	func inboxItem() -> NSMenuItem? {"):]
        item = item[:item.index("\n	}\n")]
        self.assertIn("action: row.act == nil ? nil : #selector(processInbox(_:))", item)   # the menu's row alike
        self.assertIn("item.isEnabled = row.act != nil", item)
        opened = swift[swift.index("	func openInbox(_ act: [String: String]) {"):]
        opened = opened[:opened.index("\n	}\n")]
        self.assertIn("toast(", opened)                                       # a click that cannot launch says so
        self.assertIn("self.runInbox(act)", swift[swift.index("	func fillPanel("):])            # the panel runs the inbox in the background first (#634); openInbox is its fallback
        self.assertIn("runInbox(act)", swift[swift.index("	@objc func processInbox(_ sender: NSMenuItem) {"):])        # the menu row too (#634)

    def test_the_icon_menu_only_finds(self):
        """#310: the menu's field finds, takes the keys as the menu opens, and
        never asks; asking is the Ask window's alone."""
        swift = app_source.read(self.APP)
        self.assertIn("final class MenuField: NSView, NSSearchFieldDelegate", swift)   # a field at the top of the menu
        fill = swift[swift.index("	func fill(_ menu: NSMenu) {"):swift.index("	func fillRows(")]
        self.assertIn('MenuField("Find a project or thread")', fill)
        self.assertLess(fill.index("menu.addItem(field)"), fill.index('fillRows(menu, sharedState.query)'))   # first, above every row; with a Find started elsewhere, filled by it (S1)
        self.assertIn("box.changed = { [weak self, weak menu] text in\n\t\t\tsharedState.setQuery(text, from: \"menu\")\n\t\t\tif let self, let menu { self.fillRows(menu, text) }\n\t\t}", fill)     # typed here, kept by the one owner (S1)
        self.assertIn('let projects = found(zone["p"] as? [[String: Any]] ?? [], text, zone: zone["z"] as? String ?? "")', swift)   # it finds as the panel does
        opening = swift[swift.index("	func menuWillOpen(_ menu: NSMenu) {"):]
        opening = opening[:opening.index("\n	}\n")]
        self.assertIn("NSApp.activate()", opening)                                    # the keys reach only an active app
        self.assertIn("menuGaveBack = NSWorkspace.shared.frontmostApplication", opening)
        self.assertIn("box.window?.makeKey()", opening)
        self.assertIn("box.window?.makeFirstResponder(box.field)", opening)           # typing goes to it as the menu opens
        closing = swift[swift.index("	func menuDidClose(_ menu: NSMenu) {"):]
        closing = closing[:closing.index("\n	}\n")]
        self.assertIn("!self.menuActed", closing)                                    # given back only when nothing opened
        self.assertIn("back.activate()", closing)
        enter = swift[swift.index("	func enter(_ typed: String, closing menu: NSMenu?) {"):]
        enter = enter[:enter.index("\n	}\n")]
        self.assertIn("else { return }", enter[enter.index("guard let open"):])     # nothing found: nothing happens
        for gone in ("askFrom", "askItem", "askRow", "canAsk", "Ask Garrick first", "panel:ask", "menu:ask"):
            self.assertNotIn(gone, swift)
        self.assertEqual(1, swift.count("askGarrick(text"))                           # the Ask box's call, and only that
        self.assertIn("askGarrick(text, picked: picked, progress: { [weak self] said in self?.askProgress(said) }) { [weak self] reply, ranAway, out in",
                      swift)

    def test_the_ask_hotkey_is_a_setting(self):
        swift = app_source.read(self.APP)
        self.assertIn('let kAskHotkey = "askHotkey"', swift)
        self.assertIn('let askDefault: [String: Any] = ["code": "KeyG", "mods": ["cmd"], "label": "⌘G"]', swift)
        self.assertIn("if let set = defaults.dictionary(forKey: kAskHotkey) { return set[\"code\"] == nil ? nil : set }", swift)  # set, or none
        self.assertIn("return sameKey(defaults.dictionary(forKey: kHotkey), askDefault) ? nil : askDefault", swift)   # ⌘G gives way to the menu's
        self.assertIn("let wanted = askOn() && !checking && !recording ? askSpec() : nil", swift)   # with Ask on, not while recording
        self.assertIn("if register(wanted, 2, &askKey) == noErr", swift)
        self.assertIn("if which == 2 { return showAsk() }", swift)
        self.assertIn("askMenuItem?.keyEquivalent = key", swift)                      # File › Ask Garrick… shows what is set
        self.assertIn('let ask = item("Ask Garrick…", #selector(showAsk(_:)), "g")', swift)
        self.assertIn('if let key = request["askhotkey"] { setKey(kAskHotkey, "askhotkey", key as? [String: Any]) }', swift)
        self.assertIn('"askhotkey": askSpec()?["label"] as? String ?? ""', swift)
        self.assertNotIn("} else if askOn() { showAsk() }", swift)                     # the hotkey opens the menu, never the box instead

    def test_a_launch_you_make_shows_the_window(self):
        # Left with its window closed, the app starts out of sight only when
        # macOS opens it at login; opened from the Finder, the Dock or
        # Spotlight it shows the window, so one launch is always seen.
        swift = app_source.read(self.APP)
        self.assertIn("let outOfSight = startHidden && launchedAtLogin()", swift)
        self.assertIn("if !outOfSight { showWindow() }", swift)
        self.assertIn("event.paramDescriptor(forKeyword: AEKeyword(keyAEPropData))?.enumCodeValue == OSType(keyAELaunchedAsLogInItem)", swift)
        self.assertIn("if !hasVisibleWindows { showWindow() }", swift)          # and a second one, while it runs
        self.assertNotIn('print("saved menu: "', swift)                           # --check is retired with the page (0.97.0, decision 7)
        self.assertIn('print("--check is retired: Garrick.app has no page to check (0.97.0).', swift)

    def test_a_launch_goes_straight_to_the_window(self):
        # Made an accessory before it ran and a regular app again when the
        # window showed, a launch from the Finder showed the Dock icon, took it
        # away and brought it back. Regular from the start, only a login launch
        # left out of sight turns accessory.
        swift = app_source.read(self.APP)
        self.assertIn("app.setActivationPolicy(checking ? .prohibited : .regular)", swift)
        self.assertNotIn("startHidden ? .accessory", swift)
        launch = swift[swift.index("	func applicationDidFinishLaunching("):swift.index("	func applicationShouldTerminateAfterLastWindowClosed(")]
        self.assertEqual(1, launch.count("setActivationPolicy"))
        self.assertLess(launch.index("if outOfSight { NSApp.setActivationPolicy(.accessory) }"), launch.index("window = NSWindow("))   # first thing
        self.assertNotIn("WKWebView(", launch)                                  # the window holds no web view (0.97.0, P7b)

    def test_the_app_says_what_it_filled_its_menu_with(self):
        # For a menu that lists less than the page holds: each fill leaves
        # garrick-app-menu.json in the jobs folder, in counts and zone names.
        swift = app_source.read(self.APP)
        self.assertIn('ProcessInfo.processInfo.environment["GARRICK_JOBS_DIR"]', swift)     # agent.py's jobs folder
        self.assertIn('NSHomeDirectory() + "/Library/Logs/garrick-jobs"', swift)
        self.assertIn('let menuReport = jobsDir.appendingPathComponent("garrick-app-menu.json")', swift)
        rows = swift[swift.index("	func fillRows("):swift.index("	func header(")]
        self.assertIn('reportMenu("menu", query: text, rows: menu.items.filter { $0.view is RowView }.count)', rows)
        panel = app_source.member(swift, "	func fillPanel(")
        self.assertIn('reportMenu("panel", query: m.filter, rows: m.zones.reduce(0) { $0 + $1.rows.count })', panel)
        report = swift[swift.index("	func reportMenu("):swift.index("	// A row's actions, as its card offers them")]
        self.assertIn("guard !checking else { return }", report)                          # a check never writes over the app's
        for key in ('"style"', '"zones"', '"place"', '"shownZones"', '"query"', '"rows"', '"saved"'):
            self.assertIn(key, report)
        for key in ('"pagePost"', '"pageLoaded"', '"pageErrors"'):
            self.assertNotIn(key, report)                                                  # no page, nothing of a page to say (0.97.0)
        self.assertIn('"z": $0["z"] as? String ?? "?", "projects":', report)                # zone names and counts
        for name in ('["n"]', '["w"]', '["u"]', '["f"]'):
            self.assertNotIn(name, report)                                                 # never a project's or thread's name, link or folder
        self.assertIn(".count, \"rows\": rows", report.replace("\n", " ").replace("\t", ""))  # the query's length, not its words
        self.assertNotIn("menuHeard", swift)                                                # the page's menu posts went with the page (0.97.0, P7b)
        self.assertNotIn("pageLoaded = Date()", swift)
        listener = "window.webkit.messageHandlers.garrick.postMessage({pageError:"
        self.assertEqual(swift.count(listener), app_source.read(self.APP, only="AppExplore.swift").count(listener))   # the Explore window's page only
        self.assertNotIn('print("page errors: ', swift)

    def test_a_field_records_a_key_this_app_holds(self):
        # Carbon's hot keys are taken before any window sees the key, so while
        # a field in Settings records, the app lets go of both; one key never
        # serves both, and macOS's own refusals are said as such.
        swift = app_source.read(self.APP)
        self.assertIn('if let on = request["recording"] as? Bool, on != recording {', swift)
        self.assertIn("if !recording && !checking, let spec = defaults.dictionary(forKey: kHotkey)", swift)
        self.assertNotIn("a page loaded again has no field with the keys", swift)  # no page to load again (0.97.0): the window's close lets go
        self.assertIn("if recording { recording = false; applyHotKeys() }", swift)      # nor a closed window
        self.assertIn("if sameKey(spec, other) {", swift)
        self.assertIn("if status == OSStatus(eventHotKeyExistsErr) {", swift)
        self.assertIn("macOS does not let an app take", swift)
        self.assertIn("RegisterEventHotKey(", swift)

    def test_the_panel_starts_folded_and_remembers(self):
        swift = app_source.read(self.APP)
        self.assertNotIn("@State private var folded", swift)                          # not kept in the view, which forgets
        self.assertIn('let kPanelOpen = "panelUnfolded"', swift)
        self.assertIn("@Published var unfolded = Set(defaults.stringArray(forKey: kPanelOpen) ?? [])", swift)
        self.assertIn("defaults.set(unfolded.sorted(), forKey: kPanelOpen)", swift)
        self.assertIn("let shut = query.isEmpty && !model.unfolded.contains(r.id)", swift)   # folded unless unfolded
        self.assertIn("model.resized = { [weak self] in self?.relayout() }", swift)

    def test_trouble_is_the_red_dot_not_words(self):
        swift = app_source.read(self.APP)
        self.assertNotIn('Text("Something failed")', swift)
        self.assertIn('let troubleSaid = "Something on the Status tab failed"', swift)
        self.assertIn('.help(model.trouble ? troubleSaid : "Garrick")', swift)        # the panel's mark says it on hover
        self.assertIn("statusItem?.button?.toolTip = told", swift)                    # and the menu bar's, with the count of waiting sessions after it
        self.assertIn('let told = said + (waits == 0 ? "" : ", \\(waits) waiting on you")', swift)

    def test_a_rebuild_drops_the_obsidian_flags_an_older_app_kept(self):
        """#318: make-app.sh stores the flags the app rebuilds the page with,
        less --obsidian VAULT and --no-obsidian, which went in 0.51.0, so an
        update's rebuild with an app's old flags keeps the rest only."""
        import plistlib
        import subprocess
        script = (self.APP / "make-app.sh").read_text(encoding="utf-8")
        start = script.index("<<'PY'\n", script.index('"$STATUS" "$WORK"')) + len("<<'PY'\n")   # the writer, not the SDK picker before it
        writer = script[start:script.index("\nPY\n", start)]
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            (work / "Garrick.app" / "Contents").mkdir(parents=True)
            done = subprocess.run([sys.executable, "-", str(STATUS), str(work), "/ws", sys.executable, "token", "app.id", "ext.id", "/state",
                                   "--no-graph", "--obsidian", "My Vault", "--no-obsidian", "--obsidian=Other", "--no-cmux"],
                                  input=writer, capture_output=True, text=True, timeout=60)
            self.assertEqual(0, done.returncode, done.stderr)
            with (work / "Garrick.app" / "Contents" / "Info.plist").open("rb") as f:
                self.assertEqual(["--no-graph", "--no-cmux"], plistlib.load(f)["GarrickStatusArgs"])

    @unittest.skipUnless(sys.platform == "darwin" and shutil.which("xcrun"), "needs the Swift compiler")
    def test_the_app_compiles(self):
        import subprocess
        if subprocess.run(["xcrun", "--find", "swiftc"], capture_output=True).returncode:
            self.skipTest("no swiftc")
        with tempfile.TemporaryDirectory() as tmp:               # as make-app.sh builds it: main.swift beside the shared file
            shutil.copy(self.APP / "Garrick.swift", Path(tmp) / "main.swift")
            rest = [str(self.APP / n) for n in app_source.names() if n != "Garrick.swift"]
            done = subprocess.run(["xcrun", "swiftc", "-typecheck", str(Path(tmp) / "main.swift")] + rest,
                                  capture_output=True, text=True)
        self.assertEqual(0, done.returncode, done.stderr)


class TestLinksOpenAsChosen(StatusCase):
    """#318: every link the page builds is a file link, and the app opens it
    as the user chose: a hub or a thread's note as its row, anything else in
    macOS's own app, a folder in Finder. A link out of the workspace, or
    through a symlink, opens nothing, by the check Ask's cited records use."""

    SWIFT = REPO / "extras" / "status" / "app" / "Garrick.swift"

    def body(self, name):
        swift = app_source.read(self.SWIFT.parent)
        m = re.search(r"\n(\t)(?:@objc )?func %s\b[^\n]*\{\n(.*?)\n\1\}\n" % re.escape(name), swift, re.S)
        self.assertIsNotNone(m, name)
        return m.group(0)

    def test_a_hub_or_a_threads_note_carries_its_place(self):
        link = status.Links(self.root)
        work = self.root / "Zones" / "Work"
        self.assertEqual(str(work / "Acme Review"), link.place(work / "Acme Review" / "Acme Review.md"))
        self.assertEqual(str(work / "Acme Review/Threads/Pricing"), link.place(work / "Acme Review/Threads/Pricing/Pricing.md"))
        self.assertEqual(str(self.root / "System" / "Setup"), link.place(self.root / "System" / "Setup" / "Setup.md"))
        for other in (work / "Todo.md", work / "Acme Review" / "Notes.md", work / "Acme Review/Threads/Pricing/Rates.md",
                      work / "Inbox", self.root / "Wikis/Meetings/wiki/log.md", self.root / "System" / "rules.md",
                      Path(self._tmp.name).resolve() / "Elsewhere" / "Elsewhere.md"):
            self.assertIsNone(link.place(other), other)
        self.assertEqual('href="%s" data-place="%s"' % (htmllib.escape((work / "Birch Entry/Birch Entry.md").as_uri()),
                                                        htmllib.escape(str(work / "Birch Entry"))),
                         link.attrs(work / "Birch Entry/Birch Entry.md"))
        self.assertEqual('href="%s"' % htmllib.escape((work / "Todo.md").as_uri()), link.attrs(work / "Todo.md"))


    HANDLER = "/* Every link to a file goes to the host over its bridge (#318)"

    def handler(self):
        js = status.JS
        h = js[js.index(self.HANDLER):]
        return h[:h.index("},true);") + 8]


    def test_the_app_opens_a_link_as_chosen(self):
        swift = app_source.read(self.SWIFT.parent)
        # The window's lists hand a link to follow() (0.97.0, P7b): the Todo tab's and the Status tab's, as the page's links did
        self.assertIn("todo.open = { [weak app] url, place in app?.follow(url, place: place) }", swift)
        self.assertIn("self?.app?.follow(url) }", swift)
        self.assertNotIn("decidePolicyFor nav: WKNavigationAction", swift)
        follow = self.body("follow")
        self.assertLess(follow.index("if openJobLog(url) { return }"), follow.index("if url.isFileURL { return openLink(url, place: place) }"))
        self.assertIn('if ["http", "https"].contains(url.scheme?.lowercased() ?? "") { NSWorkspace.shared.open(url) }', follow)
        self.assertNotIn("obsidian", follow.lower())
        self.assertNotIn("a.href='file:///garrick-check'", swift)                  # --check is retired with the page
        opened = self.body("openLink")
        self.assertIn("guard let file = workspaceFile(url,", opened)                     # the one check, before anything opens
        self.assertIn("openAsRow([", opened)                                             # a note with its place: as its row
        self.assertIn("openChecked(file)", opened)                                       # anything else: macOS's own app, Finder for a folder
        self.assertLess(opened.index("workspaceFile("), opened.index("openAsRow(["))
        self.assertIn('case "note": return "Open the note"', self.body("label"))
        run = self.body("run")
        self.assertIn("let file = workspaceFile(url,", run)                              # the note's action too: nothing outside
        self.assertIn("return openChecked(file)", run)
        checked = self.body("openChecked")
        self.assertLess(checked.index("if runsSomething(file) {"), checked.index("return NSWorkspace.shared.open(file)"))
        self.assertIn("activateFileViewerSelecting([file])", checked)                    # shown, never run
        self.assertEqual(1, swift.count("NSWorkspace.shared.open(file)"))                 # the one place a workspace file opens
        self.assertNotIn("obsidian", swift.split("lazy var iconJSON", 1)[1].split("}()", 1)[0])

    def compile(self, name, source):
        import subprocess
        if subprocess.run(["xcrun", "--find", "swiftc"], capture_output=True).returncode:
            self.skipTest("no swiftc")
        harness = Path(self._tmp.name) / name
        harness.mkdir()
        (harness / "main.swift").write_text(source, encoding="utf-8")
        built = subprocess.run(["xcrun", "swiftc", "-o", str(harness / "check"), str(harness / "main.swift")],
                               capture_output=True, text=True)
        self.assertEqual(0, built.returncode, built.stderr)
        return harness / "check"

    @unittest.skipUnless(sys.platform == "darwin" and shutil.which("xcrun"), "needs the Swift compiler")
    def test_a_file_that_could_run_something_is_shown_in_finder_instead(self):
        """runsSomething() itself, on real files: an app or package, an alias,
        a web or file location, a script or anything executable."""
        import subprocess
        check = self.compile("runs", "import AppKit\nimport UniformTypeIdentifiers\n" + self.body("runsSomething").strip("\n").replace("\n\t", "\n")
                             + "\nlet d = URL(fileURLWithPath: CommandLine.arguments[1])\n"
                             "let target = d.appendingPathComponent(\"Proj.md\")\n"
                             "let mark = try! target.bookmarkData(options: .suitableForBookmarkFile, includingResourceValuesForKeys: nil, relativeTo: nil)\n"
                             "try! URL.writeBookmarkData(mark, to: d.appendingPathComponent(\"alias.md\"))\n"
                             "for n in CommandLine.arguments.dropFirst(2) { print(n + \" \" + (runsSomething(d.appendingPathComponent(n)) ? \"shown\" : \"opens\")) }\n")
        d = Path(self._tmp.name).resolve() / "kinds"
        flat = ("run.command", "x.fileloc", "y.webloc", "w.inetloc", "z.terminal", "s.sh", "b.jar", "c.scpt", "tool.py",
                "setup.pkg", "disk.dmg", "wifi.mobileconfig", "do.shortcut", "page.html", "page.htm", "page.xhtml",
                "saved.webarchive", "flat.workflow")
        for n in flat + ("Proj.md", "data.json", "deck.pptx", "rates.csv"):
            write(d / n, "x\n")
        (d / "Evil.app" / "Contents" / "MacOS").mkdir(parents=True)
        (d / "a.workflow" / "Contents").mkdir(parents=True)
        (d / "Many.mpkg" / "Contents").mkdir(parents=True)
        (d / "Folder").mkdir()
        write(d / "Notes.rtfd" / "TXT.rtf", "{\\rtf1 x}\n")                      # a document package opens as a document
        shown = list(flat) + ["Evil.app", "a.workflow", "Many.mpkg", "alias.md"]
        opens = ["Proj.md", "data.json", "deck.pptx", "rates.csv", "Folder", "Notes.rtfd"]
        done = subprocess.run([str(check), str(d)] + shown + opens, capture_output=True, text=True, timeout=60)
        self.assertEqual(0, done.returncode, done.stderr)
        self.assertEqual(["%s shown" % n for n in shown] + ["%s opens" % n for n in opens], done.stdout.splitlines())


    # Where `obsidian://` may stand in what Garrick ships (#318, #747): the code
    # that reads links, and the text that says what is read. Nothing writes one.
    OBSIDIAN_READERS = {
        "template/System/tools/check.py": "reads links: the wall check, and the warning about a live note",
        "template/System/tools/fade.py": "reads links, and points them at a page that faded",
        "template/System/tools/nurture.py": "reads the links check.py warns about, and writes each as a link to its file, on a yes",
        "update.py": "resolves a link when it sorts a finding, and rewrites the old ones once",
        "docs/enforced.md": "frozen: what the wall check reads",
        "docs/principles.md": "says what the wall check reads, as enforced.md does",
        "CHANGELOG.md": "history: what an earlier release did",
    }

    def test_nothing_garrick_ships_writes_an_obsidian_link(self):
        """#318's grep, over the whole tree (#747): every file the repository
        ships, extras/mods included, holds obsidian:// only where links are
        read, never where one is made. tests/ is the readers' own tests and the
        walls' forms."""
        found = set()
        skip = {".git", "node_modules", "__pycache__", "tests", ".claude"}
        for top in sorted(REPO.iterdir()):
            if top.name in skip or top.name.startswith("control-"):
                continue
            files = [top] if top.is_file() else [f for f in top.rglob("*") if f.is_file() and not skip & set(f.relative_to(REPO).parts)]
            for f in files:
                if f.name == "release-hashes.json":
                    continue                      # fingerprints, not text
                if b"obsidian://" in f.read_bytes():
                    found.add(f.relative_to(REPO).as_posix())
        self.assertEqual(set(), found - set(self.OBSIDIAN_READERS), "writes an obsidian:// link")
        self.assertIn("template/System/tools/check.py", found)       # the readers still read
        self.assertIn("template/System/tools/fade.py", found)
        self.assertFalse([f for f in found if f.startswith("extras/")])   # the band and the page write none

    @unittest.skipUnless(sys.platform == "darwin" and shutil.which("xcrun"), "needs the Swift compiler")
    def test_a_link_out_of_the_workspace_or_through_a_symlink_opens_nothing(self):
        """workspaceFile() itself, compiled on its own and run on real paths."""
        import subprocess
        if subprocess.run(["xcrun", "--find", "swiftc"], capture_output=True).returncode:
            self.skipTest("no swiftc")
        fn = self.body("workspaceFile").strip("\n").replace("\n\t", "\n")
        harness = Path(self._tmp.name) / "harness"
        harness.mkdir()
        (harness / "main.swift").write_text(
            "import Foundation\nlet workspace = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)\n"
            "func toast(_ s: String) { print(\"toast: \" + s) }\n" + fn + "\n"
            "for u in CommandLine.arguments.dropFirst(2) { print(workspaceFile(URL(string: u)!, said: \"refused\") == nil ? \"refused\" : \"opens\") }\n",
            encoding="utf-8")
        built = subprocess.run(["xcrun", "swiftc", "-o", str(harness / "check"), str(harness / "main.swift")],
                               capture_output=True, text=True)
        self.assertEqual(0, built.returncode, built.stderr)
        base = Path(self._tmp.name).resolve()
        outside = base / "Elsewhere"
        write(outside / "secret.md", "# Not the workspace's\n")
        pricing = self.root / "Zones/Work/Acme Review/Threads/Pricing"
        os.symlink(str(outside / "secret.md"), str(pricing / "Linked.md"))         # a note that is a link out
        os.symlink(str(outside), str(self.root / "Zones" / "Work" / ".shared"))      # a folder that is one
        os.symlink(str(pricing / "Pricing.md"), str(pricing / "Alias.md"))          # a link to a note inside: still a link
        os.symlink(str(self.root / "Zones/Work/Acme Review"), str(self.root / "Zones/Work/Shortcut"))   # a folder link inside
        cases = [
            ((pricing / "Pricing.md").as_uri(), "opens"),
            ((self.root / "Zones/Work/Inbox").as_uri(), "opens"),                    # a folder of the workspace
            ((pricing / "Linked.md").as_uri(), "refused"),
            ((pricing / "Alias.md").as_uri(), "refused"),
            ((self.root / "Zones/Work/.shared/secret.md").as_uri(), "refused"),      # through a symlinked folder, out
            ((self.root / "Zones/Work/Shortcut/Acme Review.md").as_uri(), "refused"),   # through one that stays inside: still through a link
            ((outside / "secret.md").as_uri(), "refused"),
            ((self.root / "Zones/Work/../../Elsewhere/secret.md").as_uri(), "refused"),
            ((self.root / "Zones/Work/Gone.md").as_uri(), "refused"),                 # not there any more
            (self.root.as_uri(), "refused"),                                          # the root itself is no file of it
            ("https://example.com/x.md", "refused"),
        ]
        done = subprocess.run([str(harness / "check"), str(self.root)] + [u for u, _ in cases], capture_output=True, text=True)
        self.assertEqual(0, done.returncode, done.stderr)
        said = [l for l in done.stdout.splitlines() if not l.startswith("toast: ")]
        self.assertEqual([want for _, want in cases], said, list(zip([u for u, _ in cases], said)))
        self.assertEqual(said.count("refused"), done.stdout.count("toast: refused"))      # every refusal says so


class TestDriftRows(StatusCase):
    """#323: a published file that drifted leads, from Needs attention, to its
    project's or thread's row, says which copy changed and when, and offers
    Show both, which the app answers only for the two copies drift.json names."""

    SWIFT = REPO / "extras" / "status" / "app" / "Garrick.swift"
    body = TestLinksOpenAsChosen.body

    def drift(self, *files):
        write(self.root / "System" / "generated" / "drift.json", json.dumps({"files": list(files)}))

    def rows(self, html):
        start = html.index('<div class="attn" id="notices">')
        return html[start:html.index("</details>", start)]


    def test_the_app_shows_only_the_two_copies_drift_json_names(self):
        reveal = self.body("revealBoth")
        self.assertIn("guard let (here, shared) = driftCopies(row)", reveal)
        self.assertIn("selectFile(copy.path, inFileViewerRootedAtPath:", reveal)    # Finder selects them; nothing is opened
        self.assertNotIn("NSWorkspace.shared.open", reveal)
        copies = self.body("driftCopies")
        self.assertIn('generated.appendingPathComponent("drift.json")', copies)
        self.assertIn('f["state"] as? String == "drifted"', copies)
        self.assertIn("workspaceFile(workspace.appendingPathComponent(here)", copies)    # the copy here, as any link
        self.assertIn('let share = root + "/Zones/" + zone + "/.shared/"', copies)       # the shared one only through .shared/
        self.assertIn("model.reveal = { [weak self] row in self?.app?.revealBoth(row) }", app_source.read(self.SWIFT.parent))   # the Status tab's button

    @unittest.skipUnless(sys.platform == "darwin" and shutil.which("xcrun"), "needs the Swift compiler")
    def test_show_both_refuses_anything_but_the_rows_two_copies(self):
        """driftCopies() and workspaceFile(), compiled on their own and run on real paths."""
        import subprocess
        if subprocess.run(["xcrun", "--find", "swiftc"], capture_output=True).returncode:
            self.skipTest("no swiftc")
        fns = "\n".join(self.body(n).strip("\n").replace("\n\t", "\n") for n in ("workspaceFile", "driftCopies"))
        harness = Path(self._tmp.name) / "harness"
        harness.mkdir()
        (harness / "main.swift").write_text(
            "import Foundation\nlet workspace = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)\n"
            "let generated = workspace.appendingPathComponent(\"System/generated\", isDirectory: true)\n"
            "func toast(_ s: String) { print(\"toast\") }\n" + fns + "\n"
            "for f in CommandLine.arguments.dropFirst(2) {\n"
            "  let row = [\"zone\": \"Work\", \"project\": \"Acme Review\", \"thread\": \"\", \"file\": f]\n"
            "  if let (a, b) = driftCopies(row) { print(a.path + \" | \" + b.path) } else { print(\"refused\") }\n}\n",
            encoding="utf-8")
        built = subprocess.run(["xcrun", "swiftc", "-o", str(harness / "check"), str(harness / "main.swift")], capture_output=True, text=True)
        self.assertEqual(0, built.returncode, built.stderr)
        cloud = Path(self._tmp.name).resolve() / "Cloud"
        write(cloud / "Acme" / "Business case.xlsx", "theirs")
        write(cloud / "Acme" / "Secret.xlsx", "theirs")
        (self.root / "Zones" / "Work" / ".shared").mkdir()
        os.symlink(str(cloud), str(self.root / "Zones" / "Work" / ".shared" / "team"))
        mine = self.root / "Zones/Work/Acme Review/Deliverables"
        write(mine / "Business case.xlsx", "ours")
        os.symlink(str(cloud / "Acme" / "Secret.xlsx"), str(mine / "Linked.xlsx"))
        row = lambda f, here, shared, state="drifted": {"zone": "Work", "project": "Acme Review", "file": f, "state": state,
                                                       "here": here, "shared": shared}
        D = "Zones/Work/Acme Review/Deliverables/"
        self.drift(row("good", D + "Business case.xlsx", "Zones/Work/.shared/team/Acme/Business case.xlsx"),
                   row("behind", D + "Business case.xlsx", "Zones/Work/.shared/team/Acme/Business case.xlsx", "behind"),
                   row("climbs", D + "Business case.xlsx", "Zones/Work/.shared/team/../../../Elsewhere/x.xlsx"),
                   row("not-shared", D + "Business case.xlsx", "Zones/Work/Acme Review/Deliverables/Business case.xlsx"),
                   row("absolute", D + "Business case.xlsx", str(cloud / "Acme" / "Business case.xlsx")),
                   row("other-zone", D + "Business case.xlsx", "Zones/Personal/.shared/team/Acme/Business case.xlsx"),
                   row("here-linked", D + "Linked.xlsx", "Zones/Work/.shared/team/Acme/Business case.xlsx"),
                   row("here-elsewhere", "Zones/Work/Birch Entry/Birch Entry.md", "Zones/Work/.shared/team/Acme/Business case.xlsx"),
                   row("gone", D + "Business case.xlsx", "Zones/Work/.shared/team/Acme/Gone.xlsx"))
        names = ["good", "behind", "climbs", "not-shared", "absolute", "other-zone", "here-linked", "here-elsewhere", "gone", "unlisted"]
        done = subprocess.run([str(harness / "check"), str(self.root)] + names, capture_output=True, text=True)
        self.assertEqual(0, done.returncode, done.stderr)
        said = [l for l in done.stdout.splitlines() if l != "toast"]
        here, shared = said[0].split(" | ")
        self.assertEqual(((mine / "Business case.xlsx").resolve(), self.root / "Zones/Work/.shared/team/Acme/Business case.xlsx"),
                         (Path(here).resolve(), Path("/private" + shared if shared.startswith("/var/") else shared)))   # the share as named
        self.assertEqual(["refused"] * 9, said[1:], list(zip(names, said)))
        self.assertEqual(9, done.stdout.splitlines().count("toast"))


class TestMemorySettings(StatusCase):
    """Settings › Manage older material (#108, #227): fade.py's settings drawn
    as they are, kinds and all: per wiki its switch, its kinds' months and one
    line of counts; the rest under one closed Advanced. A stand-in fade.py,
    since the real one is graded oblivion's and has its own tests."""

    def setUp(self):
        super().setUp()
        fixtures.write_fade_stub(self.root)

    def section(self, html=None):
        html = html or self.page()
        start = html.index('<section class="setsec apponly" id="memory-settings">')
        return html[start:html.index("</section>", start)]


    def form(self, sec, reach_ticked=None):
        """What MEMORY_JS sends from this markup when Settings closes, run in node with each kind's row as the page drew it."""
        node = shutil.which("node")
        if not node:
            self.skipTest("no node")
        kinds = []
        for part in sec.split('<div class="mkind" ')[1:]:
            m = re.match(r'data-mkind="([^"]+)" data-mwiki="([^"]+)" data-mtypes="([^"]*)" data-mdomains="([^"]*)">', part)
            body = part                                         # up to the next kind's row: its own fields come first
            kinds.append({"mkind": htmllib.unescape(m.group(1)), "mwiki": m.group(2), "mtypes": htmllib.unescape(m.group(3)),
                          "mdomains": htmllib.unescape(m.group(4)),
                          "d": re.search(r'data-mk="dormant"[^>]*value="(\d+)"', body).group(1),
                          "a": re.search(r'data-mk="archived"[^>]*value="(\d+)"', body).group(1),
                          "n": bool(re.search(r'data-mk="never" checked', body))})
        ticked = ('id="m-reach" checked' in sec) if reach_ticked is None else reach_ticked
        harness = r"""
const kinds=JSON.parse(process.argv[3]),ticked=process.argv[4]==='1';
const field=(o)=>Object.assign({value:'',checked:false,defaultValue:'',min:'1',max:'240',dataset:{},matches:()=>false,querySelector:()=>null,querySelectorAll:()=>[]},o||{});
const rows=kinds.map(k=>{const f={dormant:field({value:k.d}),archived:field({value:k.a}),never:field({checked:k.n})};
return field({dataset:k,querySelector:(q)=>f[(q.match(/data-mk="([a-z]+)"/)||[])[1]]||null})});
const els={'m-wake':field({checked:true}),'m-reach':field({checked:ticked}),'m-night':field({checked:true}),'m-min':field({value:'10',max:'1000'}),'m-prevsaid':field(),'m-prev':field()};
const sec={querySelector:(q)=>q==='#m-prev'?els['m-prev']:null,querySelectorAll:(q)=>q==='.mkind'?rows:[],addEventListener:()=>{}};
global.document={getElementById:(id)=>id==='memory-settings'?sec:els[id]||null};global.window={};
new Function(require('fs').readFileSync(process.argv[2],'utf8'))();
console.log(JSON.stringify(window.GarrickMemory.request()));
"""
        with tempfile.TemporaryDirectory() as tmp:
            script, js = Path(tmp) / "h.js", Path(tmp) / "m.js"
            script.write_text(harness, encoding="utf-8")
            js.write_text(status.MEMORY_JS, encoding="utf-8")
            out = subprocess.run([node, str(script), str(js), json.dumps(kinds), "1" if ticked else "0"], capture_output=True, text=True, timeout=60)
        self.assertEqual(0, out.returncode, out.stderr)
        return json.loads(out.stdout.strip().splitlines()[-1])


    @unittest.skipUnless(shutil.which("node"), "Node is not installed")
    def test_the_script_parses(self):
        done = subprocess.run(["node", "-e", "new Function(require('fs').readFileSync(0,'utf8'))"], input=status.MEMORY_JS,
                              capture_output=True, text=True, timeout=30)
        self.assertEqual(0, done.returncode, done.stderr)


class TestChecksSaysWhatNeedsYou(StatusCase):
    """#530, #541: the Checks card says which scopes need the user and for how long, with one word for the trend and the
    context debt in one line; there is no Findings view."""

    def setUp(self):
        super().setUp()
        shutil.copytree(REPO / "template" / "System" / "tools", self.root / "System" / "tools",
                        ignore=shutil.ignore_patterns("__pycache__"))
        status._NURTURE.clear()
        self.addCleanup(status._NURTURE.clear)
        self.folder = self.root / "System" / "generated" / "nurture"

    def record(self, back, standing, total=None):
        day = self.now.date() - dt.timedelta(days=back)
        scopes = {}
        for f in standing:
            scope = status.nurture_lib(self.root)[0].debt_scope(f["path"])
            scopes.setdefault(scope, {})
            scopes[scope][f["kind"]] = scopes[scope].get(f["kind"], 0) + 1
        total = len(standing) if total is None else total
        write(self.folder / ("%s.json" % day.isoformat()), json.dumps({"date": day.isoformat(), "standing": standing, "debt": {
            "total": total, "kinds": {}, "scopes": scopes, "whole": True, "threshold": 40}}))
        # the quick check lists what the record holds (the queue drops a finding the check no longer lists)
        listed = [{"check": f.get("check", ""), "severity": "warning", "path": f["path"], "message": "x"} for f in standing if f["kind"] != "wall"]
        (self.root / "System" / "tools" / "check.py").write_text("import json\nprint(json.dumps(%r))\n" % {
            "errors": 0, "warnings": len(listed), "findings": listed})

    def card(self, html):
        start = html.index('<details class="card" id="checks"')
        ends = [i for i in (html.find('<details class="card" id="', start + 1), html.find("</section>", start)) if i > 0]
        return html[start:min(ends)]

    def test_the_minutes_round_up_to_five(self):
        self.assertEqual(5, status.minutes_for(0, 1))
        self.assertEqual(15, status.minutes_for(2, 8))              # 12 minutes, rounded up
        self.assertEqual(10, status.minutes_for(0, 10))
        self.assertEqual(5, status.minutes_for(0, 5))
        self.assertEqual(10, status.minutes_for(3, 0))


    def history(self, totals, today=dt.date(2026, 11, 13)):
        """(day, debt) for each total, the last on `today`, one a day; None is a night with no record."""
        out = []
        for i, t in enumerate(totals):
            if t is not None:
                out.append((today - dt.timedelta(days=len(totals) - 1 - i), {"total": t}))
        return out


    def run_js(self, over, seen, works=True, go=""):
        node = shutil.which("node")
        if not node:
            self.skipTest("node is not installed")
        harness = r"""
const [js, over, seen, works, go] = JSON.parse(require('fs').readFileSync(0, 'utf8'));
const store = {}; if (seen) store['garrick-checks-seen'] = seen;
global.localStorage = {getItem: k => { if (!works) throw new Error('no'); return k in store ? store[k] : null },
  setItem: (k, v) => { if (!works) throw new Error('no'); store[k] = v }, removeItem: k => { if (!works) throw new Error('no'); delete store[k] }};
const note = {dataset: {over, go}, hidden: true, textContent: '', appendChild(a) { this.child = a }};
const listeners = {};
global.document = {getElementById: id => id === 'newover' ? note : null, createElement: () => ({attrs: {}, setAttribute(k, v) { this.attrs[k] = v }, set href(v) {}, textContent: ''}),
  addEventListener: (n, f) => { listeners[n] = f }};
new Function(js)();
console.log(JSON.stringify({hidden: note.hidden, text: note.child ? note.child.textContent : note.textContent, link: note.child ? note.child.attrs : null, stored: store['garrick-checks-seen'] || null}));
"""
        done = subprocess.run([node, "-e", harness], input=json.dumps([status.CHECKS_JS, json.dumps(over), seen, works, go]),
                              capture_output=True, text=True, timeout=30)
        self.assertEqual(0, done.returncode, done.stderr)
        return json.loads(done.stdout)


    def test_a_new_override_shows_once_and_the_page_remembers_the_visit(self):
        week = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=2))
        later = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=1)).isoformat()
        got = self.run_js([later], week.isoformat().replace("+00:00", "Z"))
        self.assertFalse(got["hidden"])
        self.assertRegex(got["text"], r"^1 wall override since \w+$")
        self.assertEqual(week.isoformat().replace("+00:00", "Z"), got["stored"])      # looking at it does not clear it
        got = self.run_js([], week.isoformat().replace("+00:00", "Z"))                # nothing new: nothing shown, the visit kept
        self.assertTrue(got["hidden"])
        self.assertNotEqual(week.isoformat().replace("+00:00", "Z"), got["stored"])
        got = self.run_js([later], None)                                              # a first visit shows nothing and remembers it
        self.assertTrue(got["hidden"])
        self.assertIsNotNone(got["stored"])
        got = self.run_js([later], week.isoformat(), works=False)                     # no browser storage: nothing shown
        self.assertTrue(got["hidden"])


if __name__ == "__main__":
    unittest.main()


class TestOneFrontend(unittest.TestCase):
    """#654: the Garrick App is the one frontend. With no host the page only stops its scripts; it draws no browser version."""

    FILES = ("status", "explore_page", "finding_queue", "questions_panel", "settings_guard", "settings_readguard", "settings_remote")
    STOPS = re.compile(r"if\((?:[^()]|\([^()]*\))*!host(?:[^()]|\([^()]*\))*\)\s*return\b|!!host&&")

    def sources(self):
        base = STATUS.parent
        return {f: (base / (f + ".py")).read_text(encoding="utf-8") for f in self.FILES}

    def test_every_no_host_test_only_stops_a_script(self):
        for name, text in self.sources().items():
            self.assertEqual(text.count("!host"), len(self.STOPS.findall(text)),
                             "%s: a !host that is not a stop or a !!host&& predicate" % name)
            self.assertNotRegex(text, r"if\(host\)[^;]*;\s*else", name)
            self.assertNotIn("navigator.clipboard", text, name)
            self.assertNotIn("else location.reload", text, name)

