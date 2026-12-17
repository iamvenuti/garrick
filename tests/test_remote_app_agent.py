"""Remote access (preview): the launch agent registered by Garrick.app, so that Login Items names Garrick and not python3 (R4, #848).

    cd tests && python3 -m unittest test_remote_app_agent

A fake Garrick.app stands in for the installed one: its `--remote-agent` answers come from a fake Service Management, and a fake launchd answers
launchctl. Nothing here calls the real launchctl, `sfltool`, Service Management or the installed app. The Swift half (AppRemoteAgent.swift) is
compiled with a fake service and run, where a Swift compiler is installed; the hand check on a Mac is the release's.
"""
from __future__ import annotations

import json
import os
import plistlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.dont_write_bytecode = True
REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "extras" / "remote" / "tests"))

from remote_fixture import RemoteCase, mod  # noqa: E402

AGENT = REPO / "extras" / "remote" / "agent"
APP_SWIFT = REPO / "extras" / "status" / "app" / "AppRemoteAgent.swift"


class FakeMac:
    """launchctl and Garrick.app's `--remote-agent`, as one runner. `answer` is what the app's Service Management does with a register."""

    def __init__(self, answer="ok", state="not_registered", takes=True, says=None):
        self.calls = []
        self.answer = answer
        self.state = state
        self.takes = takes                 # False: register answers ok, and no job is loaded (seen on 0.95.0 after Resume)
        self.says = says                   # with takes False, the state the app reports after its register
        self.loaded = None                 # the plist path a job was bootstrapped from, or "app"
        self.running = True                # False: the job is loaded and its service exited
        self.unregister_why = None         # L1: the app's refusal of an unregister, such as macOS 12's "unavailable"
        self.late = 0                      # L1: how many `print`s after a register still find no job (launchd loads it a moment later)

    def __call__(self, argv, **kw):
        self.calls.append(tuple(argv))
        if argv[1] == "--remote-agent":
            verb = argv[2]
            if verb == "register":
                if self.answer != "ok":
                    return SimpleNamespace(returncode=1, stdout=json.dumps({"ok": False, "why": self.answer}) + "\n", stderr="")
                if not self.takes:
                    self.state = self.says or self.state
                elif self.state != "enabled":              # registered already is left as it is, as the app does
                    self.state = "enabled"
                    if self.late:
                        self.pending = "app"
                    else:
                        self.loaded = "app"
            elif verb == "unregister":
                if self.unregister_why:
                    return SimpleNamespace(returncode=1, stdout=json.dumps({"ok": False, "why": self.unregister_why}) + "\n", stderr="")
                self.state = "not_registered"
                if self.loaded == "app":
                    self.loaded = None
            return SimpleNamespace(returncode=0, stdout=json.dumps({"ok": True, "state": self.state}) + "\n", stderr="")
        verb = argv[1]
        if verb == "print":
            if getattr(self, "pending", None):
                if self.late:
                    self.late -= 1
                else:
                    self.loaded, self.pending = self.pending, None
            if self.loaded is None:
                return SimpleNamespace(returncode=113, stdout="", stderr="")
            return SimpleNamespace(returncode=0, stdout="gui/501/garrick.remote = {\n\tstate = %s\n\tpath = %s\n}\n" % ("running" if self.running else "not running", self.loaded), stderr="")
        if verb == "bootout":
            self.loaded = None
        if verb == "bootstrap":
            self.loaded = argv[3]
        if verb in ("bootstrap", "kickstart"):
            self.running = True
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    def app_verbs(self):
        return [c[2] for c in self.calls if len(c) > 2 and c[1] == "--remote-agent"]

    def launchctl_verbs(self):
        return [c[1] for c in self.calls if c[1] != "--remote-agent"]


class Case(RemoteCase):
    def setUp(self):
        super().setUp()
        self.la = mod("launchagent")
        real = self.la.pause
        self.la.pause = lambda seconds: None
        self.addCleanup(lambda: setattr(self.la, "pause", real))
        self.logs = self.state.home() / "logs"
        self.app = Path(self._tmp.name) / "Applications" / "Garrick.app"
        keep = os.environ.get("GARRICK_REMOTE_APP")
        self.addCleanup(lambda: os.environ.__setitem__("GARRICK_REMOTE_APP", keep) if keep is not None else os.environ.pop("GARRICK_REMOTE_APP", None))
        os.environ["GARRICK_REMOTE_APP"] = str(self.app)

    def make_app(self, carries=True):
        """A Garrick.app as make-app.sh lays it out: its executable, and, when it carries the agent, the agent's plist and program."""
        (self.app / "Contents" / "MacOS").mkdir(parents=True, exist_ok=True)
        (self.app / "Contents" / "MacOS" / "Garrick").write_text("#!/bin/sh\nexit 9\n")
        if carries:
            (self.app / "Contents" / "Library" / "LaunchAgents").mkdir(parents=True, exist_ok=True)
            shutil.copy(str(AGENT / "garrick.remote.plist"), str(self.app / "Contents" / "Library" / "LaunchAgents" / "garrick.remote.plist"))
            (self.app / "Contents" / "Resources").mkdir(parents=True, exist_ok=True)
            shutil.copy(str(AGENT / "garrick-remote"), str(self.app / "Contents" / "Resources" / "garrick-remote"))

    def install(self, fake, restart=False):
        return self.la.install(self.ws, Path("/x/python3"), Path("/x/service.py"), self.logs, runner=fake, restart=restart)


class ARegisterThatDoesNotTake(Case):
    """0.95.0: Pause, then Resume, left no job and no file. The app's way counts only when the job is then loaded."""

    def check_falls_back(self, fake):
        self.make_app()
        self.la.plist_path().parent.mkdir(parents=True, exist_ok=True)
        self.la.plist_path().write_bytes(b"old")
        fake.loaded = str(self.la.plist_path())
        self.assertEqual({"ok": True}, self.install(fake, restart=True))
        self.assertTrue(self.la.plist_path().is_file())
        self.assertEqual(str(self.la.plist_path()), fake.loaded)                  # a job runs, from the start-up file
        self.assertEqual("file", self.la.how(self.logs).get("how"))
        self.assertIn("unregister", fake.app_verbs())                           # the app's registration is taken back first

    def test_a_register_that_reports_not_found_falls_back_to_the_file(self):
        self.check_falls_back(FakeMac(takes=False, says="not_found"))

    def test_a_register_that_reports_enabled_with_no_job_loaded_falls_back_to_the_file(self):
        self.check_falls_back(FakeMac(takes=False, says="enabled"))

    def test_the_app_says_not_found_after_a_register_that_did_not_take(self):
        text = APP_SWIFT.read_text(encoding="utf-8")
        i = text.index('case "register":'); j = text.index('case "unregister":')
        self.assertIn('if service.state != "enabled" { return ["ok": false, "why": "not_found"] }', text[i:j])


class TheLowPointsOfL1(Case):
    """L1 (0.95.0's L2, carried into 0.96.0): what the review found still standing around the app's way."""

    def test_a_registration_waiting_for_approval_is_taken_back(self):
        # The app answers `approval`: the start-up file's job runs, and the registration that waits is taken back, so that approving it later
        # in System Settings never starts a second job under the label.
        self.make_app()
        fake = FakeMac(answer="approval")
        self.assertEqual({"ok": True}, self.install(fake, restart=True))
        self.assertEqual(["register", "unregister"], fake.app_verbs())
        self.assertEqual(str(self.la.plist_path()), fake.loaded)

    def test_turn_off_on_a_mac_with_no_service_management_is_no_failure(self):
        # macOS 12 answers `unavailable` to an unregister: there is nothing of the app's way to take back, so Turn off is whole.
        self.make_app()
        fake = FakeMac(answer="unavailable")
        self.install(fake, restart=True)
        fake.unregister_why = "unavailable"
        self.assertTrue(self.la.remove(runner=fake, log_dir=self.logs))
        self.assertFalse(self.la.plist_path().exists())

    def test_a_job_launchd_loads_a_moment_after_the_register_counts(self):
        # launchd may load the job a moment after the register answers: the app's way is kept, not taken back for the file's.
        self.make_app()
        fake = FakeMac()
        fake.late = 2
        self.assertEqual({"ok": True}, self.install(fake, restart=True))
        self.assertEqual(["register"], fake.app_verbs())
        self.assertEqual("app", fake.loaded)
        self.assertEqual({"how": "app"}, self.la.how(self.logs))
        self.assertFalse(self.la.plist_path().exists())


class APathTheProgramRefuses(Case):
    """N4: the agent's program exits, running nothing, for a workspace path with `..` or `.` in it and for a `service.py` that is a link
    or is not there. The app's way is then not taken, so the start-up file's way runs the service."""

    def check_file_way(self, workspace):
        self.make_app()
        fake = FakeMac()
        got = self.la.install(workspace, Path("/x/python3"), Path("/x/service.py"), self.logs, runner=fake, restart=True)
        self.assertEqual({"ok": True}, got)
        self.assertNotIn("register", fake.app_verbs())
        self.assertEqual(str(self.la.plist_path()), fake.loaded)
        self.assertEqual({"how": "file", "why": "failed"}, self.la.how(self.logs))

    def test_a_path_with_dot_dot_uses_the_file(self):
        (self.ws.parent / "other").mkdir()
        self.check_file_way(Path(str(self.ws.parent / "other" / ".." / self.ws.name)))

    def test_the_same_three_tests_as_the_program(self):
        # pathlib drops a "." of its own, so this one is held on the text the agent's file would get, as the program reads it.
        for refused in ("relative/ws", "/a/../ws", "/a/./ws", "/a/..", "/a/.", "/a/b\n/c"):
            self.assertTrue(self.la.agent_refuses(refused), refused)
        self.assertFalse(self.la.agent_refuses(str(self.ws)))

    def test_a_linked_service_uses_the_file(self):
        ws = Path(self._tmp.name) / "linked"
        (ws / "System" / "remote").mkdir(parents=True)
        os.symlink(str(self.ws / "System" / "remote" / "service.py"), str(ws / "System" / "remote" / "service.py"))
        self.check_file_way(ws)

    def test_no_service_uses_the_file(self):
        ws = Path(self._tmp.name) / "bare"
        (ws / "System").mkdir(parents=True)
        self.check_file_way(ws)

    def test_the_workspace_the_fixture_installs_still_takes_the_apps_way(self):
        self.make_app()
        fake = FakeMac()
        self.assertEqual({"ok": True}, self.install(fake, restart=True))
        self.assertEqual({"how": "app"}, self.la.how(self.logs))


class TheAppRegisters(Case):
    def test_an_app_that_carries_the_agent_registers_it_and_no_file_is_written(self):
        self.make_app()
        fake = FakeMac()
        self.assertEqual({"ok": True}, self.install(fake))
        self.assertEqual(["register"], fake.app_verbs())
        self.assertFalse(self.la.plist_path().exists())
        self.assertNotIn("bootstrap", fake.launchctl_verbs())
        self.assertEqual(str(self.ws) + "\n", (self.state.home() / self.la.WORKSPACE_FILE).read_text())
        self.assertEqual(0o600, (self.state.home() / self.la.WORKSPACE_FILE).stat().st_mode & 0o777)
        self.assertEqual({"how": "app"}, self.la.how(self.logs))
        self.assertTrue(self.la.written())

    def test_the_file_of_the_older_way_is_unloaded_and_removed_first(self):
        self.make_app()
        fake = FakeMac()
        self.la.plist_path().parent.mkdir(parents=True, exist_ok=True)
        self.la.plist_path().write_bytes(b"old")
        fake.loaded = str(self.la.plist_path())
        self.assertEqual({"ok": True}, self.install(fake))
        self.assertFalse(self.la.plist_path().exists())
        verbs = [c[1] if c[1] != "--remote-agent" else "register" for c in fake.calls]
        self.assertLess(verbs.index("bootout"), verbs.index("register"))         # one job holds the label
        self.assertEqual("app", fake.loaded)

    def test_a_restart_starts_the_registered_service_again_and_a_recheck_does_not(self):
        self.make_app()
        fake = FakeMac()
        self.install(fake)
        self.install(fake)
        self.assertNotIn("kickstart", fake.launchctl_verbs())
        self.install(fake, restart=True)
        self.assertEqual(1, fake.launchctl_verbs().count("kickstart"))
        fake.running = False                                                # registered, and its service exited cleanly
        self.install(fake)
        self.assertEqual(2, fake.launchctl_verbs().count("kickstart"))

    def test_turn_off_unregisters_and_forgets_the_workspace(self):
        self.make_app()
        fake = FakeMac()
        self.install(fake)
        self.assertTrue(self.la.remove(runner=fake, log_dir=self.logs))
        self.assertEqual(["register", "unregister"], fake.app_verbs())
        self.assertFalse((self.state.home() / self.la.WORKSPACE_FILE).exists())
        self.assertEqual({}, self.la.how(self.logs))
        self.assertFalse(self.la.written())


class TheFileWayStays(Case):
    def test_a_refused_registration_writes_the_file_as_before_and_keeps_why(self):
        self.make_app()
        for why in ("signature", "denied", "approval", "not_found", "unavailable", "failed"):
            fake = FakeMac(answer=why)
            self.assertEqual({"ok": True}, self.install(fake, restart=True), why)
            self.assertTrue(self.la.plist_path().is_file(), why)
            self.assertEqual(str(self.la.plist_path()), fake.loaded, why)
            self.assertEqual({"how": "file", "why": why}, self.la.how(self.logs))

    def test_after_a_refusal_a_recheck_leaves_the_running_service_alone(self):
        # M1: Check the address again (no restart) never stops a running service, also where the app refused to register it.
        self.make_app()
        fake = FakeMac(answer="signature")
        self.assertEqual({"ok": True}, self.install(fake, restart=True))
        self.assertEqual(str(self.la.plist_path()), fake.loaded)
        fake.calls.clear()
        self.assertEqual({"ok": True}, self.install(fake))
        self.assertNotIn("bootout", fake.launchctl_verbs())
        self.assertNotIn("bootstrap", fake.launchctl_verbs())
        self.assertEqual([], fake.app_verbs())                     # the app is asked only on a real start
        self.assertEqual(str(self.la.plist_path()), fake.loaded)
        self.assertEqual({"how": "file", "why": "signature"}, self.la.how(self.logs))
        fake.calls.clear()
        self.install(fake, restart=True)                            # a real start asks the app again
        self.assertEqual(["register"], fake.app_verbs())

    def test_a_reason_that_is_not_on_the_list_is_failed(self):
        self.make_app()
        fake = FakeMac(answer="The operation couldn't be completed. /Users/dana")
        self.install(fake)
        self.assertEqual({"how": "file", "why": "failed"}, self.la.how(self.logs))
        self.assertNotIn("dana", (self.state.home() / self.la.HOW_FILE).read_text())

    def test_an_app_that_does_not_carry_the_agent_is_never_asked(self):
        self.make_app(carries=False)
        fake = FakeMac()
        self.install(fake)
        self.assertEqual([], fake.app_verbs())                     # an older app would open its window, not answer
        # L1: the app is there and does not carry the agent (remote access added after it was built): not_found, never "not in the folder".
        self.assertEqual({"how": "file", "why": "not_found"}, self.la.how(self.logs))

    def test_with_no_app_at_all_the_reason_is_no_app(self):
        fake = FakeMac()
        self.install(fake, restart=True)
        self.assertEqual([], fake.app_verbs())
        self.assertEqual({"how": "file", "why": "no_app"}, self.la.how(self.logs))

    def test_with_no_app_named_only_the_home_folders_applications_is_looked_in(self):
        os.environ.pop("GARRICK_REMOTE_APP")
        self.assertIsNone(self.la.app_bundle())                    # the fake home has none; /Applications is never read
        self.app = self.home / "Applications" / "Garrick.app"
        self.make_app()
        self.assertEqual(self.app, self.la.app_bundle())

    def test_an_app_that_cannot_be_run_or_says_nothing_is_failed(self):
        self.make_app()

        def broken(argv, **kw):
            if argv[1] == "--remote-agent":
                raise OSError("Exec format error")
            return SimpleNamespace(returncode=0, stdout="", stderr="")
        self.install(broken)
        self.assertEqual({"how": "file", "why": "failed"}, self.la.how(self.logs))
        self.assertEqual({"ok": False, "why": "failed"}, self.la._ask_app(lambda a, **k: SimpleNamespace(returncode=0, stdout="", stderr=""), self.app, "register"))


class SettingsSaysWhy(Case):
    def test_the_service_step_says_why_in_one_sentence_and_nothing_when_the_app_registered(self):
        st = self.state
        self.make_app()
        real = self.la.running
        self.la.running = lambda runner=None: True
        self.addCleanup(lambda: setattr(self.la, "running", real))
        for why, sentence in st.NAMED_PYTHON.items():
            self.la._note_how(self.logs, {"how": "file", "why": why})
            step = st._service_step({"status": "on"}, None)
            self.assertEqual(sentence, step.get("note"), why)
            self.assertNotIn(". ", sentence)                                                     # one sentence
            self.assertTrue(sentence.startswith("Login Items lists it as python3") and sentence.endswith("."), sentence)
        self.la._note_how(self.logs, {"how": "app"})
        self.assertNotIn("note", st._service_step({"status": "on"}, None))
        self.assertEqual(set(self.la.APP_REASONS), set(st.NAMED_PYTHON))


class TheAgentTheAppCarries(unittest.TestCase):
    def test_the_plist_runs_the_program_in_the_bundle_with_the_label_of_the_file_way(self):
        data = plistlib.loads((AGENT / "garrick.remote.plist").read_bytes())
        self.assertEqual("garrick.remote", data["Label"])
        self.assertEqual("Contents/Resources/garrick-remote", data["BundleProgram"])
        self.assertEqual({"SuccessfulExit": False}, data["KeepAlive"])
        self.assertTrue(data["RunAtLoad"])
        self.assertNotIn("AssociatedBundleIdentifiers", data)

    def test_the_program_runs_only_the_runtime_on_the_named_workspaces_service(self):
        home = Path(tempfile.mkdtemp(prefix="garrick-agent-"))
        self.addCleanup(shutil.rmtree, str(home), True)
        state = home / "Library" / "Application Support" / "Garrick" / "remote"
        ws = home / "Acme workspace"
        (ws / "System" / "remote").mkdir(parents=True)
        (ws / "System" / "remote" / "service.py").write_text("")
        env = {"HOME": str(home), "PATH": "/usr/bin:/bin"}
        run = lambda: subprocess.run(["/bin/sh", str(AGENT / "garrick-remote")], env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(0, run().returncode)                          # nothing named: a clean exit, so launchd does not start it again
        state.mkdir(parents=True)
        (state / "agent-workspace").write_text(str(ws) + "\n")
        self.assertEqual(0, run().returncode)                          # no runtime yet: the same
        py = state / "runtime" / "python" / "bin" / "python3"
        py.parent.mkdir(parents=True)
        py.write_text("#!/bin/sh\necho \"$@\" > \"%s\"\n" % (home / "ran"))
        py.chmod(0o755)
        self.assertEqual(0, run().returncode)
        self.assertEqual("%s --workspace %s" % (ws / "System" / "remote" / "service.py", ws), (home / "ran").read_text().strip())
        self.assertTrue((state / "logs").is_dir())
        # L1: the named workspace is taken only as an absolute path with no `..` in it, whose service.py is a file and not a link.
        (home / "Acme workspace" / "System" / "remote").mkdir(parents=True, exist_ok=True)
        (home / "elsewhere").mkdir()
        (home / "elsewhere" / "service.py").write_text("")
        for named in ("Acme workspace", str(home / "x" / ".." / "Acme workspace"), "-c"):
            with self.subTest(named=named):
                (home / "ran").unlink(missing_ok=True)
                (state / "agent-workspace").write_text(named + "\n")
                self.assertEqual(0, subprocess.run(["/bin/sh", str(AGENT / "garrick-remote")], env=env, capture_output=True, text=True,
                                                   timeout=30, cwd=str(home)).returncode)
                self.assertFalse((home / "ran").exists(), named)
        svc = ws / "System" / "remote" / "service.py"
        svc.unlink()
        svc.symlink_to(home / "elsewhere" / "service.py")
        (state / "agent-workspace").write_text(str(ws) + "\n")
        (home / "ran").unlink(missing_ok=True)
        self.assertEqual(0, run().returncode)
        self.assertFalse((home / "ran").exists(), "a service.py that is a link")


@unittest.skipUnless(shutil.which("xcrun") and sys.platform == "darwin", "no Swift compiler here")
class TheAppsAnswer(unittest.TestCase):
    """AppRemoteAgent.swift with a fake Service Management: each answer, and a reason only ever from the fixed list."""

    MAIN = r'''
import Foundation
struct Fake: RemoteAgentService {
    let start: String
    let code: Int
    let after: String
    final class Box { var s = "" }
    let box = Box()
    init(_ start: String, _ code: Int, _ after: String) { self.start = start; self.code = code; self.after = after; box.s = start }
    var state: String { box.s }
    func register() throws { if code != 0 { throw NSError(domain: "SMAppServiceErrorDomain", code: code, userInfo: [NSLocalizedDescriptionKey: "Dana's secret"]) }; box.s = after }
    func unregister() throws { if code != 0 { throw NSError(domain: "SMAppServiceErrorDomain", code: code) }; box.s = "not_registered" }
}
let a = CommandLine.arguments
exit(RemoteAgent.main([a[1]], Fake(a[2], Int(a[3])!, a[4])))
'''

    @classmethod
    def setUpClass(cls):
        cls.dir = Path(tempfile.mkdtemp(prefix="garrick-agent-swift-"))
        (cls.dir / "main.swift").write_text(cls.MAIN)
        env = dict(os.environ)
        sdk = "/Library/Developer/CommandLineTools/SDKs/MacOSX26.5.sdk"
        if "SDKROOT" not in env and Path(sdk).is_dir():
            env["SDKROOT"] = sdk
        done = subprocess.run(["xcrun", "swiftc", "-Onone", "-o", str(cls.dir / "agent"), str(cls.dir / "main.swift"), str(APP_SWIFT)],
                              capture_output=True, text=True, env=env, timeout=600)
        if done.returncode != 0:
            raise AssertionError(done.stderr[-2000:])

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(str(cls.dir), True)

    def ask(self, verb, start="not_registered", code=0, after="enabled"):
        r = subprocess.run([str(self.dir / "agent"), verb, start, str(code), after], capture_output=True, text=True, timeout=30)
        return r.returncode, json.loads(r.stdout.strip().splitlines()[-1])

    def test_each_answer(self):
        self.assertEqual((0, {"ok": True, "state": "enabled"}), self.ask("register"))
        self.assertEqual((0, {"ok": True, "state": "enabled"}), self.ask("register", start="enabled"))
        self.assertEqual((1, {"ok": False, "why": "approval"}), self.ask("register", after="requires_approval"))
        self.assertEqual((1, {"ok": False, "why": "not_found"}), self.ask("register", after="not_found"))    # 0.95.0, after Resume
        self.assertEqual((0, {"ok": True, "state": "not_registered"}), self.ask("unregister", start="enabled"))
        self.assertEqual((0, {"ok": True, "state": "not_registered"}), self.ask("unregister"))
        self.assertEqual((0, {"ok": True, "state": "not_registered"}), self.ask("status"))
        self.assertEqual((1, {"ok": False, "why": "failed"}), self.ask("anything"))

    def test_a_refusal_is_a_word_by_its_code_and_never_the_systems_message(self):
        # SMErrors.h: 3 invalid signature, 4 authorization, 5 tool not valid, 6 job not found, 7 service unavailable, 8 plist not found,
        # 10 invalid plist, 11 denied by the user, 2 internal; 12 already registered is registered.
        for code, why in ((3, "signature"), (4, "denied"), (11, "denied"), (5, "not_found"), (8, "not_found"), (10, "not_found"), (7, "unavailable"), (2, "failed"), (99, "failed")):
            rc, said = self.ask("register", code=code)
            self.assertEqual((1, {"ok": False, "why": why}), (rc, said), code)
        self.assertEqual((1, {"ok": False, "why": "not_found"}), self.ask("register", code=12))   # registered already, and not enabled
        rc, said = self.ask("register", code=3)
        self.assertNotIn("Dana", json.dumps(said))
        self.assertEqual(set(mod("launchagent").APP_REASONS) - {"no_app"},
                         set(__import__("re").findall(r'"([a-z_]+)"', APP_SWIFT.read_text().split("static let reasons = [")[1].split("]")[0])))


class TheTwoCutPatches(unittest.TestCase):
    """M5: the two patches the release cut took in. Without the first, `Garrick --remote-agent register` starts the whole app, which never
    answers; without the second, no app carries the agent and the app is never asked. Either way every other test stays green."""

    MAKE_APP = REPO / "extras" / "status" / "app" / "make-app.sh"

    def test_the_app_answers_remote_agent_before_anything_of_it_starts(self):
        src = (REPO / "extras" / "status" / "app" / "Garrick.swift").read_text()
        line = 'if CommandLine.arguments.count > 2, CommandLine.arguments[1] == "--remote-agent" { exit(RemoteAgent.main('
        self.assertIn(line, src)
        top = [l for l in src[:src.index(line)].splitlines() if l.strip() and not l.lstrip().startswith(("//", "import "))]
        self.assertEqual([], top)                                   # the first statement of the app, before `let info`
        self.assertLess(src.index(line), src.index("\nlet info"))

    def block(self):
        src = self.MAKE_APP.read_text()
        self.assertIn('AGENT_SRC="$HERE/../../remote/agent"', src, "make-app.sh no longer carries the agent")
        start = src.index('AGENT_SRC="$HERE/../../remote/agent"')
        end = src.index("\nfi\n", start) + 4
        return src, start, src[start:end]

    def test_make_app_copies_the_agent_before_it_signs(self):
        src, start, _ = self.block()
        self.assertLess(start, src.index('sign "$WORK/$NAME" "$APP_ID"'))
        self.assertLess(src.index('BUNDLE="$WORK/$NAME/Contents"'), start)

    @unittest.skipUnless(shutil.which("bash"), "bash")
    def test_an_installed_build_carries_both_files_and_a_scratch_build_neither(self):
        _, _, block = self.block()
        for scratch, carries in (("0", True), ("1", False)):
            with tempfile.TemporaryDirectory() as tmp:
                bundle = Path(tmp) / "Garrick.app" / "Contents"
                (bundle / "Resources").mkdir(parents=True)
                env = dict(os.environ, HERE=str(REPO / "extras" / "status" / "app"), BUNDLE=str(bundle), SCRATCH=scratch)
                done = subprocess.run(["/bin/bash", "-euo", "pipefail", "-c", block], env=env, capture_output=True, text=True, timeout=30)
                self.assertEqual(0, done.returncode, done.stderr)
                plist = bundle / "Library" / "LaunchAgents" / "garrick.remote.plist"
                program = bundle / "Resources" / "garrick-remote"
                self.assertEqual(carries, plist.is_file(), scratch)
                self.assertEqual(carries, program.is_file(), scratch)
                if carries:
                    self.assertEqual((AGENT / "garrick.remote.plist").read_bytes(), plist.read_bytes())
                    self.assertTrue(os.access(str(program), os.X_OK))

if __name__ == "__main__":
    unittest.main()
