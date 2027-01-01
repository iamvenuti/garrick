"""Your own work (#182): a folder the user already keeps, read and never written.

    python3 -m unittest discover -s tests -p test_your_work.py

Add your own work looks through a folder (discover.py), a yes makes Garrick's
record of a piece of work, Start with this one writes a first look from its
files, Continue asks the suggested request, and Stop using this puts the
record away. Every action is followed by a comparison of the folder with what
it was before: each file's checksum, size and modification time, and every
folder. The Claude Code CLI is never run: a stand-in writes down how it was
called and answers as the CLI does.
"""

from __future__ import annotations

import datetime as dt
import fcntl
import json
import os
os.environ["GARRICK_NO_OUTSIDE"] = "1"   # no install or update started here reaches this Mac's home (H1)
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

import fixtures  # noqa: E402
from fixtures import CONTEXT, build_workspace, write  # noqa: E402
from test_extract import docx, manifest, pptx, xlsx  # noqa: E402

REPO = Path(__file__).resolve().parent.parent


def _load(name, path):
    import importlib.util
    spec = importlib.util.spec_from_file_location(name, str(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


HERE = REPO / "extras" / "status"
status = _load("garrick_status_your_work", HERE / "status.py")
pa = _load("garrick_page_action_your_work", HERE / "page_action.py")
Y = pa.your_work()
H = pa.handoff()

LOOK = {"what": "The 2027 product catalogue, printed and online, 64 pages.",
        "who": "Hana Royle (layout), Owen Tarrant (prices)",
        "last": "Yesterday the page plan went to 64 pages, after the proof review call on 14 October.",
        "open": "The printer needs the page count by Friday. The price pages wait on Owen.",
        "next": "Confirm 64 pages to the printer by Friday",
        "source": "the proof review call on 14 October",
        "waiting": "nobody", "deadline": "Friday, to hold the press date",
        "request": "Draft an email to the printer confirming 64 pages for the 2027 catalogue."}

MOCK_CLAUDE = r'''#!/usr/bin/env python3
"""A stand-in for the Claude Code CLI: writes down each call, answers as the CLI does."""
import json, os, sys
log = os.environ["MOCK_LOG"]
args = sys.argv[1:]
with open(log, "a") as f:
    f.write(json.dumps({"args": args, "cwd": os.getcwd(), "tty": os.isatty(0) and os.isatty(1)}) + "\n")
n = len(open(log).read().splitlines())
if "--desktop" in args:
    if not (os.isatty(0) and os.isatty(1)):
        print("Error: claude --desktop can't run non-interactively"); sys.exit(1)
    print("Opening in Claude desktop"); sys.exit(0)
if "-p" in args:
    brief = args[args.index("--append-system-prompt") + 1] if "--append-system-prompt" in args else ""
    if brief.startswith("You are making Garrick's first record"):
        result = os.environ.get("MOCK_LOOK_SAYS") or "Here it is:\n```json\n" + os.environ["MOCK_LOOK"] + "\n```"
    else:
        result = "It stands at the draft."
    print(json.dumps({"type": "result", "is_error": False, "session_id": "%08d-0000-4000-8000-000000000000" % n,
                      "result": result}))
    sys.exit(0)
sys.exit(2)
'''

ONE_PARTY = CONTEXT.replace("| Birch & Co | Client. Market-entry advice; competes with Acme | Work | `birch` | yes | "
                            "birchco.example, mail.birchco.example |\n", "")


def old(path: Path, days: float) -> None:
    t = time.time() - days * 86400
    os.utime(str(path), (t, t))


def drive(base: Path) -> Path:
    """A folder the user keeps their work in, outside the workspace: three pieces of work and some odds and ends."""
    root = base / "Shared Drive"
    files = {
        "Marketing/Catalogue 2027/Catalogue 2027 page plan.xlsx": (xlsx(), 1),
        "Marketing/Catalogue 2027/Cover options.pptx": (pptx(), 3),
        "Marketing/Catalogue 2027/Proof review call notes.docx": (docx("Cut eight pages"), 4),
        "Marketing/Catalogue 2027/Printer quote.pdf": (b"%PDF-1.4 a quote\n", 9),
        "Marketing/Catalogue 2027/Proofs/Proof 1.pdf": (b"%PDF-1.4 proof\n", 5),
        "Marketing/Website refresh/Site map.docx": (docx("Home, chairs, desks"), 6),
        "Marketing/Website refresh/Page copy home.docx": (docx("Welcome"), 7),
        "Marketing/Website refresh/Search terms.xlsx": (xlsx(), 8),
        "Launches/Lounge seating launch/Launch plan.xlsx": (xlsx(), 2),
        "Launches/Lounge seating launch/Press release.docx": (docx("Lounge"), 5),
        "Archive/Old catalogue/Catalogue 2025.pdf": (b"%PDF-1.4 old\n", 300),
        "Holiday rota.xlsx": (xlsx(), 10),
    }
    for rel, (data, days) in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        old(p, days)
    return root


import fake_cmux  # noqa: E402


def setUpModule():
    fake_cmux.start()          # the page asks cmux which sessions are open: it gets a fake, never an installed one


def tearDownModule():
    fake_cmux.stop()


class Case(unittest.TestCase):
    """A workspace with one place for work (Work, for Acme Corp), its tools
    as Garrick ships them, a real repository in the Work zone and in the
    workspace's own folder, and a drive of the user's beside it."""

    context = ONE_PARTY
    personal = False

    def setUp(self):
        self.today = dt.date.today()        # the day this test runs on, given to every action it takes (#212)
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name).resolve()
        self.base = base
        self.root = base / "Workspace"
        self.jobs = base / "jobs"
        self.jobs.mkdir()
        build_workspace(self.root)
        if not self.personal:                               # a zone with no party is a place a yes asks about
            shutil.rmtree(self.root / "Zones" / "Personal")
        (self.root / "System" / "context.md").write_text(self.context, encoding="utf-8")
        tools = self.root / "System" / "tools"
        tools.mkdir(parents=True, exist_ok=True)
        for f in (REPO / "template" / "System" / "tools").glob("*.py"):
            shutil.copy2(f, tools / f.name)
        shutil.copytree(REPO / "template" / "System" / "templates", self.root / "System" / "templates")
        self.work = self.root / "Zones" / "Work"
        repos = [self.work, self.root] + ([self.root / "Zones" / "Personal"] if self.personal else [])
        for repo in repos:
            shutil.rmtree(repo / ".git", ignore_errors=True)
            for args in (("init", "-q"), ("config", "user.name", "Sam Rivera"), ("config", "user.email", "sam@example.com"),
                         ("config", "commit.gpgsign", "false"),
                         ("config", "maintenance.auto", "false"), ("config", "gc.auto", "0")):
                subprocess.run(["git", "-C", str(repo)] + list(args), check=True, capture_output=True)
            fixtures.stand_in_hook(repo)
        write(self.root / ".gitignore", "Zones/\nWikis/\nSystem/generated/\n")
        (self.root / "System" / "garrick-settings.json").write_text(json.dumps({"home": "simple"}), encoding="utf-8")
        for repo in repos:
            subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True, capture_output=True)
            subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "start"], check=True, capture_output=True)
        self.drive = drive(base)
        self.before = manifest(self.drive)
        self.cli = base / "bin" / "claude"
        write(self.cli, MOCK_CLAUDE)
        self.cli.chmod(0o755)
        self.log = base / "calls.jsonl"
        env = mock.patch.dict(os.environ, {"GARRICK_JOBS_DIR": str(self.jobs), "GARRICK_CLAUDE": str(self.cli),
                                           "MOCK_LOG": str(self.log), "MOCK_LOOK": json.dumps(LOOK),
                                           "GARRICK_MANAGED_PLACES": str(base / "no-managed.plist")})
        env.start()
        self.addCleanup(env.stop)
        agents = mock.patch.object(status, "launch_agents", lambda: base / "LaunchAgents")
        agents.start()
        self.addCleanup(agents.stop)

    def tearDown(self):
        self.assertEqual(self.before, manifest(self.drive), "the user's folder changed")
        self._tmp.cleanup()

    def act(self, today=None, **req):
        return pa.act(self.root, req, today=today or self.today)

    def git(self, *args, repo=None):
        return subprocess.run(["git", "-C", str(repo or self.work)] + list(args), check=True, capture_output=True,
                              text=True).stdout

    def calls(self):
        try:
            return [json.loads(l) for l in self.log.read_text().splitlines()]
        except FileNotFoundError:
            return []

    def scan(self):
        out = pa.tool_json(self.root, "discover.py", "scan", str(self.drive))     # the page has no verb for it (#503)
        entry = Y.discovery(self.root)["folders"][os.path.realpath(str(self.drive))]
        return out, {p["name"]: p for p in entry["top"] + entry["more"]}

    def add(self, name="Catalogue 2027", **more):
        _, props = self.scan()
        return self.act(verb="suggestion", id=props[name]["id"], answer="yes", **more)

    def note(self, name="Catalogue 2027"):
        return self.work / name / "Threads" / name / (name + ".md")

    def page(self):
        return status.build(self.root, folder=self.jobs)


class TestAddYourOwnWork(Case):
    def test_a_folder_is_looked_through_and_its_work_proposed(self):
        out, props = self.scan()
        self.assertEqual(os.path.realpath(str(self.drive)), os.path.realpath(out["folder"]))
        self.assertEqual({"Catalogue 2027", "Lounge seating launch", "Website refresh"}, set(props))
        self.assertTrue((self.root / "System" / "generated" / "discovery.json").is_file())

    def test_the_whole_mac_and_the_home_folder_are_refused(self):
        home = self.base / "home"
        home.mkdir()
        with mock.patch.dict(os.environ, {"HOME": str(home)}):
            with self.assertRaisesRegex(pa.Refused, "Pick the folder your work is in"):
                pa.tool_json(self.root, "discover.py", "scan", str(home))
        for folder in ("/",):
            with self.assertRaisesRegex(pa.Refused, "Pick the folder your work is in"):
                pa.tool_json(self.root, "discover.py", "scan", folder)
        self.assertNotIn("discover", pa.VERBS)       # no verb reaches the scan from the page (#503)

    def test_a_yes_makes_a_project_with_one_thread_committed_by_name(self):
        draft = self.work / "Acme Review" / "Threads" / "Pricing" / "Pricing.md"
        draft.write_text(draft.read_text() + "\nAn edit another session has not committed.\n")
        said = self.add()
        self.assertEqual("Garrick will keep track of Catalogue 2027. Shared Drive is as it was", said)
        hub = self.work / "Catalogue 2027" / "Catalogue 2027.md"
        self.assertTrue(self.note().is_file())
        fm = hub.read_text().split("---")[1]
        self.assertIn("party: acme", fm)
        real = os.path.realpath(str(self.drive / "Marketing" / "Catalogue 2027"))
        self.assertIn("folder: %s" % json.dumps(Y.folder_value(real)), fm)
        self.assertRegex(fm, r"discovered: [0-9a-f]{8}")
        changed = set(filter(None, self.git("show", "--name-only", "--format=", "HEAD").splitlines()))
        self.assertTrue(changed and all(p.startswith("Catalogue 2027/") for p in changed), changed)
        self.assertEqual(" M \"Acme Review/Threads/Pricing/Pricing.md\"\n", self.git("status", "--porcelain"))
        _, props = self.scan()
        self.assertNotIn("Catalogue 2027", props)                          # answered: not proposed again

    def test_rename_counts_as_a_yes_under_the_new_name(self):
        _, props = self.scan()
        self.act(verb="suggestion", id=props["Website refresh"]["id"], answer="rename", name="New website")
        self.assertTrue((self.work / "New website" / "New website.md").is_file())

    def test_not_a_piece_of_work_is_kept_and_makes_nothing(self):
        _, props = self.scan()
        head = self.git("rev-parse", "HEAD")
        said = self.act(verb="suggestion", id=props["Website refresh"]["id"], answer="not")
        self.assertIn("won't be suggested again", said)
        self.assertEqual(head, self.git("rev-parse", "HEAD"))
        _, again = self.scan()                                             # a restart: a new scan, a new process
        self.assertNotIn("Website refresh", again)
        self.assertIn("Lounge seating launch", again)                      # unanswered: still there for next time

    def test_a_suggestion_answered_already_is_refused(self):
        _, props = self.scan()
        self.act(verb="suggestion", id=props["Website refresh"]["id"], answer="not")
        with self.assertRaisesRegex(pa.Refused, "not waiting any more"):
            self.act(verb="suggestion", id=props["Website refresh"]["id"], answer="yes")


class TestSeveralPlaces(Case):
    context = CONTEXT                                       # Work holds Acme Corp and Birch & Co
    personal = True                                         # and Personal has no one yet

    def test_a_yes_asks_which_in_one_line_then_goes_there(self):
        _, props = self.scan()
        pid = props["Catalogue 2027"]["id"]
        with self.assertRaises(pa.Refused) as said:
            self.act(verb="suggestion", id=pid, answer="yes")
        self.assertEqual("Which part of your workspace is this work for: Personal, Work (Acme Corp) or "
                         "Work (Birch & Co)?", str(said.exception))
        self.assertFalse((self.work / "Catalogue 2027").exists())
        self.act(verb="suggestion", id=pid, answer="yes", zone="Work", party="birch")
        self.assertIn("party: birch", (self.work / "Catalogue 2027" / "Catalogue 2027.md").read_text())

class TestStartWithThisOne(Case):
    def start(self):
        self.add()
        return self.act(verb="start", zone="Work", file="Catalogue 2027/Threads/Catalogue 2027/Catalogue 2027.md")

    def test_the_first_look_is_written_from_the_files_and_committed_by_name(self):
        out = self.start()
        self.assertIn("Garrick has a first look at Catalogue 2027", out["say"])
        note = self.note().read_text()
        self.assertIn("first-look: %s" % self.today.isoformat(), note)
        self.assertIn("| Next action | Confirm 64 pages to the printer by Friday |", note)
        self.assertIn("First look, made by Garrick from the files in Catalogue 2027; check it before you rely on it.", note)
        self.assertIn("Involved: Hana Royle (layout), Owen Tarrant (prices).", note)
        self.assertNotIn("<", note.split("## State of play")[1])            # no template placeholder left
        hub = (self.work / "Catalogue 2027" / "Catalogue 2027.md").read_text()
        self.assertIn("\nThe 2027 product catalogue, printed and online, 64 pages.\n", hub)
        q = next((self.note().parent / "Needs you").glob("*.md"))
        text = q.read_text()
        self.assertIn("**Catalogue 2027: is this your next step?**", text)
        self.assertIn("- [That's right] Confirm 64 pages to the printer by Friday", text)
        self.assertIn('own: "Change it"', text)
        self.assertIn("From: Proof review call on 14 October", text)
        changed = set(filter(None, self.git("show", "--name-only", "--format=", "HEAD").splitlines()))
        self.assertEqual({"Catalogue 2027/Catalogue 2027.md", "Catalogue 2027/Threads/Catalogue 2027/Catalogue 2027.md",
                          q.relative_to(self.work).as_posix()}, changed)
        self.assertEqual("", self.git("status", "--porcelain"))

    def test_the_call_reads_the_folder_and_the_extracts_and_writes_nothing(self):
        self.start()
        (call,) = self.calls()
        args = call["args"]
        real = os.path.realpath(str(self.drive / "Marketing" / "Catalogue 2027"))
        dirs = [args[i + 1] for i, a in enumerate(args) if a == "--add-dir"]
        self.assertEqual(real, dirs[0])
        self.assertTrue(dirs[1].startswith(str(self.root / "System" / "generated" / "extracts")))
        self.assertTrue(any(p.name.endswith(".xlsx.txt") for p in Path(dirs[1]).rglob("*")))
        self.assertIn("--disallowedTools=Bash,Edit,Write,MultiEdit,NotebookEdit", args)
        self.assertEqual(Y.FIRST_LOOK_BRIEF, args[args.index("--append-system-prompt") + 1])
        self.assertIn(real, args[args.index("-p") + 1])

    def test_a_zone_that_is_busy_after_the_look_has_the_rule_file_as_it_was(self):
        """#1089: the refusal says that nothing was changed, and the rule was written before Claude read the folder."""
        self.add()
        settings = self.work / "Catalogue 2027" / ".claude" / "settings.json"
        real = pa.handoff().prime
        for before in (None, b'{"model": "x"}\n'):
            if before is None:
                settings.unlink()
            else:
                settings.write_bytes(before)
            self.git("commit", "-qam" if before is None else "-qm", "the settings as they were", *([] if before is None else ["--allow-empty"]))
            seen = []
            with open(pa.jobs_dir() / "page-action-Work.lock", "a") as f:
                def prime(*a, **kw):
                    seen.append(settings.read_bytes())
                    fcntl.flock(f, fcntl.LOCK_EX)
                    return real(*a, **kw)
                with mock.patch.object(pa.handoff(), "prime", prime), mock.patch.object(pa, "LOCK_WAIT", 0.2), \
                        self.assertRaisesRegex(pa.Refused, "another action in Work is still running"):
                    self.act(verb="start", zone="Work", file="Catalogue 2027/Threads/Catalogue 2027/Catalogue 2027.md")
            self.assertIn(b"Edit(", seen[0])
            self.assertEqual(before, settings.read_bytes() if settings.exists() else None)

    def test_edit_is_denied_in_the_settings_of_the_folder_the_session_starts_in(self):
        """Claude Code reads a project's settings only from the session's own
        folder, so the rule sits there, in the project, committed with it;
        Edit alone, since Claude Code matches no Write rule; and the same rule
        goes with --settings on the call. The workspace's own settings are
        left alone."""
        self.add()
        project = self.work / "Catalogue 2027"
        settings = project / ".claude" / "settings.json"
        real = os.path.realpath(str(self.drive / "Marketing" / "Catalogue 2027"))
        rule = "Edit(/%s/**)" % real
        self.assertEqual({"permissions": {"deny": [rule]}}, json.loads(settings.read_text()))   # from the yes on
        self.assertIn("Catalogue 2027/.claude/settings.json",
                      self.git("show", "--name-only", "--format=", "HEAD").splitlines())
        self.act(verb="start", zone="Work", file="Catalogue 2027/Threads/Catalogue 2027/Catalogue 2027.md")
        (call,) = self.calls()
        self.assertEqual(str(project.resolve()), str(Path(call["cwd"]).resolve()))       # where the session starts
        self.assertEqual({"permissions": {"deny": [rule]}}, json.loads(call["args"][call["args"].index("--settings") + 1]))
        self.assertFalse(any(r.startswith("Write(") for r in json.loads(settings.read_text())["permissions"]["deny"]))
        self.assertFalse((self.root / ".claude" / "settings.json").exists())
        self.assertEqual("", self.git("status", "--porcelain"))
        pa.act(self.root, {"verb": "continue", "zone": "Work",
                           "file": "Catalogue 2027/Threads/Catalogue 2027/Catalogue 2027.md"})
        prime = [c for c in self.calls() if "-p" in c["args"]][-1]
        self.assertEqual(str(project.resolve()), str(Path(prime["cwd"]).resolve()))
        self.assertIn("--settings", prime["args"])

    def test_a_rule_taken_out_is_put_back_and_committed_before_claude_opens(self):
        self.add()
        settings = self.work / "Catalogue 2027" / ".claude" / "settings.json"
        settings.write_text(json.dumps({"permissions": {"allow": ["Read"]}}))
        self.git("commit", "-q", "-am", "a rule taken out by hand")
        pa.act(self.root, {"verb": "continue", "zone": "Work",
                           "file": "Catalogue 2027/Threads/Catalogue 2027/Catalogue 2027.md"})
        kept = json.loads(settings.read_text())["permissions"]
        self.assertEqual(["Read"], kept["allow"])                                       # what was there stays
        self.assertEqual(1, len(kept["deny"]))
        self.assertEqual("", self.git("status", "--porcelain"))

    def test_an_answer_that_is_not_a_first_look_writes_nothing(self):
        self.add()
        head = self.git("rev-parse", "HEAD")
        with mock.patch.dict(os.environ, {"MOCK_LOOK_SAYS": "I could not read the files."}):
            with self.assertRaisesRegex(pa.Refused, "did not come back in a shape Garrick can use, so nothing was written"):
                self.act(verb="start", zone="Work", file="Catalogue 2027/Threads/Catalogue 2027/Catalogue 2027.md")
        self.assertEqual(head, self.git("rev-parse", "HEAD"))
        self.assertEqual("", self.git("status", "--porcelain"))

    def test_a_first_look_the_wall_check_refuses_leaves_nothing_behind(self):
        import check
        self.add()
        head = self.git("rev-parse", "HEAD")
        hook = self.base / "hooks" / "pre-commit"
        line = check.report_staged([check.Finding(check.ERROR, "walls", "Catalogue 2027/Catalogue 2027.md",
                                                  "names Birch & Co (`birch`); birch is walled and this project does not name it")])
        write(hook, "#!/bin/sh\n# Garrick wall check (a stand-in)\ncat >&2 <<'EOF'\n%s\nEOF\nexit 1\n" % line).chmod(0o755)
        self.git("config", "core.hooksPath", str(hook.parent))
        with self.assertRaises(pa.Refused) as said:
            self.act(verb="start", zone="Work", file="Catalogue 2027/Threads/Catalogue 2027/Catalogue 2027.md")
        self.assertEqual(pa.wall_refusal(self.root), str(said.exception))
        self.assertEqual(head, self.git("rev-parse", "HEAD"))
        self.assertEqual("", self.git("status", "--porcelain"))
        self.assertFalse((self.note().parent / "Needs you").exists())

    def test_the_check_finds_nothing_wrong_with_what_was_written(self):
        self.start()
        r = subprocess.run([sys.executable, str(self.root / "System" / "tools" / "check.py"), "--root", str(self.root),
                            "--json"], capture_output=True, text=True)
        found = [f for f in json.loads(r.stdout)["findings"] if "Catalogue 2027" in f["path"]]
        self.assertEqual([], found)

    def test_a_second_start_is_refused(self):
        self.start()
        with self.assertRaisesRegex(pa.Refused, "already has its first look"):
            self.act(verb="start", zone="Work", file="Catalogue 2027/Threads/Catalogue 2027/Catalogue 2027.md")


class TestTheNextStep(Case):
    def setUp(self):
        super().setUp()
        self.add()
        self.act(verb="start", zone="Work", file="Catalogue 2027/Threads/Catalogue 2027/Catalogue 2027.md")
        self.q = next((self.note().parent / "Needs you").glob("*.md")).relative_to(self.work).as_posix()
        self.key = "Work/Catalogue 2027/Threads/Catalogue 2027/Catalogue 2027.md"

    def suggested(self):
        return pa.act(self.root, {"verb": "continue", "zone": "Work", "suggested": True,
                                  "file": "Catalogue 2027/Threads/Catalogue 2027/Catalogue 2027.md"})

    def test_thats_right_keeps_the_next_step_and_continue_asks_the_request(self):
        said = self.act(verb="answer", zone="Work", file=self.q, label="That's right")
        self.assertIn("Continue in Claude starts on it", said)
        self.assertIn("| Next action | Confirm 64 pages to the printer by Friday |", self.note().read_text())
        self.assertEqual("Opened Catalogue 2027 in Claude, with your request already asked", self.suggested())
        prime = [c for c in self.calls() if "-p" in c["args"]][-1]["args"]
        extracts = self.root / "System" / "generated" / "extracts"
        self.assertEqual(LOOK["request"], prime[prime.index("-p") + 1])               # no path in what the user sees
        brief = prime[prime.index("--append-system-prompt") + 1]
        self.assertTrue(brief.startswith(H.REQUEST_BRIEF + " Its Word, PowerPoint and Excel files are read as text from "
                                         + str(extracts)), brief)
        dirs = [prime[i + 1] for i, a in enumerate(prime) if a == "--add-dir"]
        self.assertTrue(dirs[1].startswith(str(extracts)))
        real = os.path.realpath(str(self.drive / "Marketing" / "Catalogue 2027"))
        self.assertEqual(real, prime[prime.index("--add-dir") + 1])
        self.assertIn("--disallowedTools=Bash,Edit,Write,MultiEdit,NotebookEdit", prime)
        self.assertTrue(Y.first_looks(self.root)[self.key]["used"])
        with self.assertRaisesRegex(pa.Refused, "no suggested request waiting"):
            self.suggested()

    def test_change_it_puts_the_users_words_in_and_the_request_follows(self):
        with self.assertRaisesRegex(pa.Refused, "say what the next step is"):
            self.act(verb="answer", zone="Work", file=self.q, label="Change it")
        self.act(verb="answer", zone="Work", file=self.q, label="Change it", text="Ask Owen for the 2027 prices")
        self.assertIn("| Next action | Ask Owen for the 2027 prices |", self.note().read_text())
        self.assertEqual("Help me with the next step on Catalogue 2027: Ask Owen for the 2027 prices",
                         Y.first_looks(self.root)[self.key]["request"])

    def test_words_are_refused_on_an_answer_that_takes_none(self):
        with self.assertRaisesRegex(pa.Refused, "only Change it takes words"):
            self.act(verb="answer", zone="Work", file=self.q, label="That's right", text="something else")

    def test_a_plain_continue_reads_the_folder_too(self):
        pa.act(self.root, {"verb": "continue", "zone": "Work",
                           "file": "Catalogue 2027/Threads/Catalogue 2027/Catalogue 2027.md"})
        prime = [c for c in self.calls() if "-p" in c["args"]][-1]["args"]
        self.assertEqual("Where am I on Catalogue 2027?", prime[prime.index("-p") + 1])   # no path in what the user sees
        brief = prime[prime.index("--append-system-prompt") + 1]
        self.assertTrue(brief.startswith(H.CONTINUE_BRIEF + " Its Word, PowerPoint and Excel files are read as text from "
                                         "%s" % (self.root / "System" / "generated" / "extracts")), brief)
        self.assertTrue(Path(brief.rsplit(" from ", 1)[1].rsplit(", one", 1)[0]).is_dir())
        self.assertIn(brief.rsplit(" from ", 1)[1].rsplit(", one", 1)[0],
                      [prime[i + 1] for i, a in enumerate(prime) if a == "--add-dir"])
        for said in ("Resume here", "Next action, Waiting on or Deadline", "placeholder", "not given",
                     "never draft the record", "came through blank"):
            self.assertIn(said, brief)
        self.assertIn("--add-dir", prime)


class TestStopUsingThis(Case):
    def test_work_with_changes_not_saved_is_refused(self):
        self.add()
        self.note().write_text(self.note().read_text() + "\nA line not committed.\n")
        with self.assertRaisesRegex(pa.Refused, "has changes not saved yet"):
            self.act(verb="stop-using", zone="Work", file="Catalogue 2027/Threads/Catalogue 2027/Catalogue 2027.md")
        self.assertTrue(self.note().is_file())

    def test_each_day_written_is_the_day_given_either_side_of_midnight(self):
        """#212: a run that crossed midnight wrote one day and expected another.
        Given a day, the record carries that day, whatever the clock says."""
        eve, day, next_day = dt.date(2026, 12, 31), dt.date(2027, 1, 1), dt.date(2027, 1, 2)
        note = "Catalogue 2027/Threads/Catalogue 2027/Catalogue 2027.md"
        self.add(today=eve)
        self.act(verb="start", zone="Work", file=note, today=eve)
        self.assertIn("first-look: 2026-12-31", self.note().read_text())
        self.act(verb="stop-using", zone="Work", file=note, today=day)
        away = self.work / "archive" / "Catalogue 2027"
        self.assertIn("put-away: 2027-01-01", (away / "Catalogue 2027.md").read_text())
        self.assertIn("first-look: 2026-12-31", (away / "Threads" / "Catalogue 2027" / "Catalogue 2027.md").read_text())
        self.assertEqual("2027-01-01", Y.put_away(self.root)[0]["since"])
        self.act(verb="bring-back", zone="Work", project="Catalogue 2027", today=day)
        self.act(verb="stop-using", zone="Work", file=note, today=next_day)
        self.assertEqual("2027-01-02", Y.put_away(self.root)[0]["since"])


class TestAFirstWorkspace(unittest.TestCase):
    """The workspace examples/example-work/build.py makes: the Example zone
    with its party, and the user's own Work zone with none yet, as before any
    interview. A yes asks whose work it is instead of refusing, makes that
    party in Work, committed on its own in the workspace's repository, and
    goes on in the same request."""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.made = Path(cls._tmp.name).resolve() / "built"
        r = subprocess.run([sys.executable, str(REPO / "examples" / "example-work" / "build.py"), "--target", str(cls.made)],
                           capture_output=True, text=True, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
        assert r.returncode == 0, r.stderr + r.stdout

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def setUp(self):
        self._here = tempfile.TemporaryDirectory()
        base = Path(self._here.name).resolve()
        self.root = base / "Workspace"
        shutil.copytree(self.made, self.root, symlinks=True)
        self.drive = drive(base)
        self.before = manifest(self.drive)
        env = mock.patch.dict(os.environ, {"GARRICK_JOBS_DIR": str(base / "jobs"), "GIT_AUTHOR_NAME": "Sam Rivera",
                                           "GIT_AUTHOR_EMAIL": "sam@example.com", "GIT_COMMITTER_NAME": "Sam Rivera",
                                           "GIT_COMMITTER_EMAIL": "sam@example.com"})
        env.start()
        self.addCleanup(env.stop)
        self.work = self.root / "Zones" / "Work"

    def tearDown(self):
        self.assertEqual(self.before, manifest(self.drive), "the user's folder changed")
        self._here.cleanup()

    def git(self, repo, *args):
        return subprocess.run(["git", "-C", str(repo)] + list(args), check=True, capture_output=True, text=True).stdout

    def props(self):
        pa.tool_json(self.root, "discover.py", "scan", str(self.drive))
        entry = Y.discovery(self.root)["folders"][os.path.realpath(str(self.drive))]
        return {p["name"]: p for p in entry["top"] + entry["more"]}

    def test_yes_asks_whose_work_it_is_then_makes_the_party_and_the_work(self):
        pid = self.props()["Catalogue 2027"]["id"]
        root_head = self.git(self.root, "rev-parse", "HEAD")
        with self.assertRaises(pa.Refused) as said:
            pa.act(self.root, {"verb": "suggestion", "id": pid, "answer": "yes"})
        self.assertEqual(Y.OWNER_ASK, str(said.exception))
        for jargon in ("part", "zone", "party"):
            self.assertNotRegex(str(said.exception), r"\b%s\b" % jargon)
        self.assertEqual(root_head, self.git(self.root, "rev-parse", "HEAD"))          # nothing made yet
        said = pa.act(self.root, {"verb": "suggestion", "id": pid, "answer": "yes", "owner": "Harbourline Studio"})
        self.assertEqual("Garrick will keep track of Catalogue 2027. Shared Drive is as it was", said)
        ctx = (self.root / "System" / "context.md").read_text()
        self.assertRegex(ctx, r"\| Harbourline Studio \| [^|]+ \| Work \| `harbourline` \|")
        self.assertEqual(["System/context.md"], self.git(self.root, "show", "--name-only", "--format=", "HEAD").split())
        self.assertEqual("", self.git(self.root, "status", "--porcelain"))
        self.assertIn("party: harbourline", (self.work / "Catalogue 2027" / "Catalogue 2027.md").read_text())
        self.assertEqual("", self.git(self.work, "status", "--porcelain"))
        # the next yes goes straight through, to the party now there
        pa.act(self.root, {"verb": "suggestion", "id": self.props()["Lounge seating launch"]["id"], "answer": "yes"})
        self.assertIn("party: harbourline", (self.work / "Lounge seating launch" / "Lounge seating launch.md").read_text())

    def test_no_place_at_all_refuses_in_plain_words(self):
        pid = self.props()["Catalogue 2027"]["id"]
        shutil.rmtree(self.work)
        with self.assertRaises(pa.Refused) as said:
            pa.act(self.root, {"verb": "suggestion", "id": pid, "answer": "yes", "owner": "Harbourline Studio"})
        self.assertEqual(Y.NOWHERE, str(said.exception))
        for jargon in ("part", "zone", "party"):
            self.assertNotRegex(str(said.exception), r"\b%s\b" % jargon)
