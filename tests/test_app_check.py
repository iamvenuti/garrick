"""The app cases (tools/app_check.py) and the switch they drive the app by: what can be held without a window.

The cases themselves open a web view and run from the command line on a Mac:

    python3 tools/app_check.py

Here: that the tool starts only a scratch build, that it never names the installed app, that the app's test switch
is shut in any other build, and that it opens no port and asks for no permission.

    cd tests && python3 -m unittest test_app_check
"""

import importlib.util
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import app_source

ROOT = Path(__file__).resolve().parent.parent
TOOL = ROOT / "tools" / "app_check.py"
COMPARE = ROOT / "tools" / "app_compare.py"
SWIFT = app_source.read(ROOT / "extras" / "status" / "app")
APP_FILES = [n for n in app_source.names() if n != "GarrickShared.swift"]    # the app's own concerns, which hold the switch
MAKE_APP = (ROOT / "extras" / "status" / "app" / "make-app.sh").read_text(encoding="utf-8")


def load(path=TOOL, name="app_check"):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def bundle(folder: Path, ident: str) -> Path:
    app = folder / "Garrick.app"
    (app / "Contents").mkdir(parents=True)
    with open(app / "Contents" / "Info.plist", "wb") as f:
        plistlib.dump({"CFBundleIdentifier": ident}, f)
    return app


class OnlyAScratchAppIsStarted(unittest.TestCase):
    def setUp(self):
        self.mod = load()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_an_app_without_the_scratch_identity_is_refused(self):
        for ident in ("local.garrick.status", "local.garrick.status.finder", "com.example.other", ""):
            with self.subTest(ident=ident):
                app = bundle(Path(self.tmp.name) / (ident or "none"), ident)
                with self.assertRaises(self.mod.Cannot) as caught:
                    self.mod.refuse_unless_scratch(app)
                self.assertIn("not a scratch build", str(caught.exception))

    def test_a_scratch_app_and_nothing_else_is_accepted(self):
        app = bundle(Path(self.tmp.name), "local.garrick.status.scratch")
        self.mod.refuse_unless_scratch(app)

    def test_a_folder_that_is_no_app_is_refused(self):
        with self.assertRaises(self.mod.Cannot):
            self.mod.refuse_unless_scratch(Path(self.tmp.name) / "nothing")

    def test_the_drive_will_not_start_an_app_that_is_not_scratch(self):
        app = bundle(Path(self.tmp.name), "local.garrick.status")
        with self.assertRaises(self.mod.Cannot):
            self.mod.Drive(app, None, Path(self.tmp.name) / "log")
        self.assertFalse((Path(self.tmp.name) / "log").exists(), "nothing was started")

    def test_the_tool_never_names_the_installed_app(self):
        text = TOOL.read_text(encoding="utf-8")
        for named in ("~/Applications", "/Applications", "Library/Application Support", "Library/Preferences",
                      'local.garrick.status"', "open -a", "osascript", "launchctl", "lsregister"):
            self.assertNotIn(named, text)
        # It builds with --scratch and starts the binary inside that build, never through Launch Services.
        self.assertIn('"--scratch"', text)
        self.assertNotIn("NSWorkspace", text)

    def test_the_tool_opens_no_port_and_asks_for_no_permission(self):
        text = TOOL.read_text(encoding="utf-8")
        for named in ("socket", "http.server", "tccutil", "Accessibility", "AppleEvent", "screencapture"):
            self.assertNotIn(named, text)

    def test_the_tool_runs_only_on_a_mac(self):
        self.assertIn('sys.platform != "darwin"', TOOL.read_text(encoding="utf-8"))

    def test_the_cases_the_plan_names_are_there(self):
        names = [n for n, _ in self.mod.CASES]
        for want in ("edit survives a build", "it survives a loss of focus", "one click sends one request",
                     "an older build that finishes last loses"):
            self.assertIn(want, names)


class TheTestSwitchIsShutInEveryOtherBuild(unittest.TestCase):
    def test_the_switch_needs_the_argument_and_the_scratch_identity(self):
        m = re.search(r'^let driving = (.+)$', SWIFT, re.M)
        self.assertIsNotNone(m)
        line = m.group(1)
        self.assertIn('CommandLine.arguments.contains("--drive")', line)
        self.assertIn('hasSuffix(".scratch")', line)
        self.assertIn('info["CFBundleIdentifier"]', line)

    def test_the_comment_beside_it_says_so(self):
        i = SWIFT.index("let driving =")
        note = SWIFT[max(0, i - 900):i]
        self.assertIn("scratch identity", note)
        self.assertIn("does nothing at all", note)

    def test_the_only_ways_in_are_behind_the_switch(self):
        # Every place the app listens or records for a case is under `driving`.
        for use in ("startDriving()", "driveSay(", "bridgeLog.append"):
            for m in re.finditer(re.escape(use), SWIFT):
                start = SWIFT.rfind("\n", 0, m.start())
                line = SWIFT[start + 1:SWIFT.find("\n", m.start())]
                if line.lstrip().startswith(("func ", "//")):
                    continue
                self.assertTrue("driving" in line or "driveSay" in line or "startDriving" in line, line)

    def test_a_normal_build_gets_the_regular_policy_and_no_listener(self):
        self.assertIn('app.setActivationPolicy(checking ? .prohibited : .regular)', SWIFT)     # as it was
        start = SWIFT[SWIFT.index("func startDriving()"):]
        self.assertIn("NSApp.setActivationPolicy(.accessory)", start[:200])                     # a driven app: no Dock icon
        self.assertNotIn("NWListener", SWIFT)
        self.assertNotIn("socket(", SWIFT)

    def test_make_app_gives_a_normal_build_an_identity_with_no_scratch_suffix(self):
        self.assertIn('APP_ID="local.garrick.status"', MAKE_APP)
        self.assertRegex(MAKE_APP, r'if \[ "\$SCRATCH" = 1 \]; then APP_ID="\$APP_ID\.scratch"')

    def test_the_switch_adds_nothing_to_the_launcher(self):
        # No launcher, plist key or login item passes --drive.
        for path in (ROOT / "extras" / "status").rglob("*"):
            if path.suffix in (".py", ".sh", ".swift", ".plist") and path.name not in APP_FILES:
                self.assertNotIn("--drive", path.read_text(encoding="utf-8", errors="ignore"), str(path))


class TheShotsReachTheWaitingScreen(unittest.TestCase):
    """--shots holds the page with a draft, as the cases do, and not with the search box, which holds nothing now."""

    def test_the_shots_type_into_the_draft_field(self):
        mod = load()
        import inspect
        body = inspect.getsource(mod.take_shots)
        self.assertIn("d.js(ADD_DRAFT)", body)
        self.assertNotIn("d.js(TYPE)", body)
        self.assertIn("waiting-%d-%s.png", body)                    # four pictures: two widths, light and dark
        self.assertIn("for width in (390, 1280)", body)


@unittest.skipUnless(sys.platform == "darwin" and shutil.which("xcrun"), "needs the Swift compiler")
class AClockSetBackDoesNotPassOverNewPages(unittest.TestCase):
    """F1 (b): the generation the window keeps of the page on show is read by the same rule as one a page carries.
    The rule itself is compiled and run; the app case (tools/app_check.py, 'a clock set back') holds it in the window."""

    @classmethod
    def setUpClass(cls):
        page = app_source.read(ROOT / "extras" / "status" / "app", only="AppPage.swift")
        start = page.index("func generationInRange(")
        rule = page[start:page.index("\n}\n", start) + 3]
        cls.tmp = Path(tempfile.mkdtemp())
        (cls.tmp / "main.swift").write_text(
            "import Foundation\n" + rule + "\n"
            "let now = Date(timeIntervalSince1970: 1_800_000_000)\n"
            "for a in CommandLine.arguments.dropFirst() { print(generationInRange(Int64(a)!, now: now).map { String($0) } ?? \"nil\") }\n",
            encoding="utf-8")
        built = subprocess.run(["xcrun", "swiftc", "-o", str(cls.tmp / "run"), str(cls.tmp / "main.swift")], capture_output=True, text=True)
        assert built.returncode == 0, built.stderr

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def rule(self, *numbers):
        done = subprocess.run([str(self.tmp / "run")] + [str(n) for n in numbers], capture_output=True, text=True)
        return done.stdout.split()

    def test_a_generation_more_than_a_day_past_the_clock_is_unreadable(self):
        ns = 10 ** 9
        now = 1_800_000_000 * ns
        self.assertEqual(["nil", "nil"], self.rule(now + 86400 * ns + 10 ** 6, now + 3 * 86400 * ns))

    def test_a_generation_within_the_day_is_read_as_it_is(self):
        ns = 10 ** 9
        now = 1_800_000_000 * ns
        self.assertEqual([str(now - 5), str(now + 3600 * ns), str(now + 86400 * ns)], self.rule(now - 5, now + 3600 * ns, now + 86400 * ns))

    def test_the_window_reads_the_one_it_keeps_by_that_rule(self):
        page = app_source.read(ROOT / "extras" / "status" / "app", only="AppPage.swift")
        self.assertIn("shownGeneration.flatMap({ generationInRange($0) })", page)
        self.assertIn("return generationInRange(number)", page)


class TheCasesNeverTakeTheKeys(unittest.TestCase):
    """F1 (c): the cases send keys only to the scratch app's own web view. They never bring the app forward or make its
    window the one that has the keys, so a Mac in use is left as it is. The real check is `app_check.py --front`."""

    DRIVE = app_source.read(ROOT / "extras" / "status" / "app", only="AppDrive.swift")

    def op(self, name):
        start = self.DRIVE.index('case "%s":' % name)
        return self.DRIVE[start:self.DRIVE.index("\t\tcase ", start + 10)]

    def test_the_focus_step_gives_the_web_view_the_keys_inside_the_app_only(self):
        focus = self.op("focus")
        self.assertIn("window.makeFirstResponder(web)", focus)
        for forbidden in ("NSApp.activate", "makeKeyAndOrderFront", "orderFront", "ignoringOtherApps"):
            self.assertNotIn(forbidden, focus)

    def test_no_step_of_the_drive_takes_the_front(self):
        code = "\n".join(l.split("//")[0] for l in self.DRIVE.splitlines())
        self.assertNotIn("NSApp.activate", code)
        self.assertNotIn("makeKeyAndOrderFront", code)
        self.assertNotIn("NSApp.unhide(nil)", code)
        self.assertIn("unhideWithoutActivation", self.op("back"))

    def test_the_search_case_does_not_ask_the_window_for_the_keys(self):
        mod = load()
        import inspect
        body = inspect.getsource(mod.case_a_search_typed_and_cleared_or_left_does_not_hold_the_page)
        self.assertNotIn('document.hasFocus()")', body)
        self.assertIn("HAS_KEYS", body)
        self.assertIn("NO_KEYS", body)

    def test_a_run_with_another_app_in_front_is_offered_and_checks_it(self):
        mod = load()
        self.assertIn("--front", inspect_source(mod.main))
        self.assertIn("applicationDidResignActive", mod.FRONT_SWIFT)
        self.assertIn(".accessory", mod.FRONT_SWIFT)                    # no Dock icon, and nothing of a user's

    @unittest.skipUnless(sys.platform == "darwin" and shutil.which("xcrun"), "needs the Swift compiler")
    def test_the_stand_in_app_compiles(self):
        mod = load()
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "front.swift").write_text(mod.FRONT_SWIFT, encoding="utf-8")
            done = subprocess.run(["xcrun", "swiftc", "-typecheck", str(Path(tmp) / "front.swift")], capture_output=True, text=True)
        self.assertEqual(0, done.returncode, done.stderr)

    def test_there_are_forty_eight_cases(self):
        # 16 at 0.86.0, the clock set back, the smallest width, the snapshot, eleven for the read helper, six for what is in flight, twelve for the app's own Todo tab, five for what the surfaces share and Explore's view, two for the fix round, three for the app's own lists, one for the search in the Threads list, eight for the dialogs the app draws (rename's three, the mixed one, the shared two and the layout one), one for the Overview as one surface and four for the lists off (0.90.1), three for the columns, the graph card's title and its scrolling (0.91.1), five for Your work and the Threads rows (0.91.1: the fold, the todo chip, the hover card, Park in More), four for the buttons of Waiting on you now, the page's one-job button (0.91.2), three for the Threaded Todo view (0.91.2: one list with no box, twelve actions in a tall window, the fold kept), three for the Threads card (0.92.0: the lone project, the zone headings, the first paint), nine for the Context queue the app draws (0.92.0: the places, the answers in the page's order, each answer's request, the wall's gates, closing, a refusal, a bounded edit, the page's own queue hidden, the helper's document), and seven for the Context queue's fix round (0.92.0: the page's open queue closed, the done screen, looks forgotten, numbers, keys, undo once, the logs), and one for the queue's keys with real key events, and one for a late tab from the page (0.92.0), and one for the queue's keys when the pane is hidden (0.92.1: Settings over an open queue), and one for the queue's keys when the pane is hidden or the day picker has the keyboard, two for the closing request with no assistant and one unreadable document, and one for a look forgotten when the kept check result changes (0.92.1), and twelve for the Settings the app draws (0.93.0: ⌘, and the page's dialog, the eight sections, the app's own choices, a typed field kept when the window closes, the role refusal), and four for the held words (0.93.0: a queue that gives way on two unreadable documents, on the wait and when the helper stops shows them, and they are kept through a quit) Seven more for the 0.93.0 fix round (update held, remote own address, Settings taken over, saves one at a time, window read on open, opening work shortcuts, helper stops with words held). One for the request the helper gets for the page build's three duties (0.93.1). Nine for 0.93.1's status-0931 (five for Status drawn by the app, four for the Settings leftovers). Nine for look-0940 (0.94.0: three for the flat Todo list, six for Status as the page draws it). One for remote-0940 (0.94.0: the remote access text in a region that groups digits). One for the fix round (0.94.0). shell-0950 (0.95.0, tools/app_check_shell.py): one for the tab row with no page, one for an Overview row to the repositories (L4), five for P2 (the head, the menu's Context row, the dialogs, the test for names alike, Ask's layout and the graph controls), one for P3 (Waiting on you now from the helper), one for P5 (Explore from the helper), one for P4 (the Guide in a window). Four for remote-0950 (0.95.0: Remote access spaced, and Release notes with the links, the help buttons and the Ask box's Escape pressed). Two for the 0.95.0 fix round (Reset view stays reset after the next page load, M2; the graph's following carried over once, M4). shell-0960 (0.96.0): one for P6c (the desk and the sessions from the helper), three for P6e (the tab the app's own, Settings never the page's, the one-time reads).
        self.assertEqual(227, len(load().CASES))     # and one for the 0.96.0 fix round (M4: Commit them keeps the page's Undo), and two for its second (N1: two zones that say the same; L9: the Todo badge with a page). shell-0970 (0.97.0, tools/app_check_nopage.py): three for P7a (no build, the outbox applied, Explore written with a page), two for P7d (the pane with no helper, the kept documents marked old), five for P7c (Kept by you, Try again, Commit them, a drifted file's link, a dialog with no data)


class TheFixtureIsBuiltAgainWhenItsNotesChange(unittest.TestCase):
    """K1: a case that leaves a note changed makes the next case start from a page built again; a build that fails is no pass."""

    def test_the_notes_are_read_by_file_and_content(self):
        import types
        mod = load()
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            (ws / "Zones" / "Cedar").mkdir(parents=True)
            (ws / "Wikis").mkdir()
            note = ws / "Zones" / "Cedar" / "Maple.md"
            note.write_text("one", encoding="utf-8")
            fx = types.SimpleNamespace(ws=ws)
            before = mod.notes_of(fx)
            self.assertEqual(before, mod.notes_of(fx))
            note.write_text("two", encoding="utf-8")
            self.assertNotEqual(before, mod.notes_of(fx))
            note.write_text("one", encoding="utf-8")
            (ws / "Wikis" / "Harbour.md").write_text("new", encoding="utf-8")
            self.assertNotEqual(before, mod.notes_of(fx))

    def test_a_page_not_built_again_makes_the_case_unrunnable(self):
        text = inspect_source(load().main)
        self.assertIn("now = notes_of(fx)", text)
        self.assertIn("raise Cannot(\"the fixture's notes changed in an earlier case and its page was not built again\")", text)


def inspect_source(fn):
    import inspect
    return inspect.getsource(fn)


class TheComparisonOfTwoBuilds(unittest.TestCase):
    """tools/app_compare.py: two outputs of --check are the same byte for byte or the first differing line is named.
    The builds themselves need a compiler and are run by the gate (python3 tools/app_compare.py WORKSPACE ...)."""

    def setUp(self):
        self.mod = load(COMPARE, "app_compare")

    OUT = "{title:'Garrick',host:true,stored:null}\nsaved menu: none\nmenu: 3 projects, 5 threads in 1 zone(s), under its field\nheard: []\npage errors: 0\n"

    def test_the_same_output_has_no_difference(self):
        self.assertIsNone(self.mod.first_difference(self.OUT, self.OUT))

    def test_the_first_differing_line_is_named(self):
        new = self.OUT.replace("3 projects", "2 projects").replace("heard: []", "heard: [x]")
        n, old_line, new_line = self.mod.first_difference(self.OUT, new)
        self.assertEqual(3, n)
        self.assertEqual("menu: 3 projects, 5 threads in 1 zone(s), under its field", old_line)
        self.assertEqual("menu: 2 projects, 5 threads in 1 zone(s), under its field", new_line)
        self.assertIn("line 3", self.mod.describe("/ws", (n, old_line, new_line)))

    def test_a_missing_line_is_a_difference(self):
        n, old_line, new_line = self.mod.first_difference(self.OUT, self.OUT.replace("page errors: 0\n", ""))
        self.assertEqual(5, n)
        self.assertEqual("page errors: 0", old_line)

    def test_a_trailing_space_is_a_difference(self):
        self.assertIsNotNone(self.mod.first_difference(self.OUT, self.OUT.replace("saved menu: none", "saved menu: none ")))

    def test_nothing_is_normalised(self):
        # A time or a path in the output would be a difference, not something the comparison hides.
        self.assertIsNotNone(self.mod.first_difference("stored:null\n", "stored:1700000000000\n"))
        source = COMPARE.read_text(encoding="utf-8")
        self.assertNotIn("re.sub", source)
        self.assertNotIn(".replace(", source.split("def first_difference")[1].split("def describe")[0])

    def test_a_run_that_found_a_key_stored_is_not_a_sample(self):
        self.assertTrue(self.mod.stored_nothing('{"title":"Garrick","stored":null,"cmux":15}\nsaved menu: none\n'))
        self.assertFalse(self.mod.stored_nothing('{"title":"Garrick","stored":"1795892860313","cmux":15}\nsaved menu: none\n'))
        self.assertFalse(self.mod.stored_nothing('saved menu: none\n{"stored":null}\n'))       # the first line only

    def test_a_build_that_is_not_scratch_is_never_started(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = bundle(Path(tmp), "local.garrick.status")
            with self.assertRaises(self.mod.Cannot):
                self.mod.refuse_unless_scratch(app)
            self.mod.refuse_unless_scratch(bundle(Path(tmp) / "s", "local.garrick.status.scratch"))

    def test_it_starts_no_installed_app_and_no_browser(self):
        source = COMPARE.read_text(encoding="utf-8")
        for word in ("open -a", "Applications", "Chrome", "Safari", "launchctl", "http://", "https://"):
            self.assertNotIn(word, source)


if __name__ == "__main__":
    unittest.main()
