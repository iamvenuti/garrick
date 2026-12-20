"""The app cases (tools/app_check.py) and the switch they drive the app by: what can be held without a window.

The cases themselves open a web view and run from the command line on a Mac:

    python3 tools/app_check.py

Here: that the tool starts only a scratch build, that it never names the installed app, that the app's test switch
is shut in any other build, and that it opens no port and asks for no permission.

    cd tests && python3 -m unittest test_app_check
"""

import importlib.util
import os
import plistlib
import re
import shutil
import signal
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

    def test_the_cases_the_plan_named_are_retired_with_their_reason(self):
        # 0.97.0 (P7e): the hold's cases went with the page; each is in the table of retired cases, with its reason
        retired = {r[0]: r for r in load(ROOT / "tools" / "app_check_retired.py", "app_check_retired").RETIRED}
        for want in ("edit survives a build", "it survives a loss of focus", "an older build that finishes last loses"):
            self.assertIn(want, retired)
            self.assertIn("AppPage.swift", retired[want][2])

    def test_the_no_build_case_starts_with_a_page_in_place(self):
        # Gate finding 2 of the 0.97.0 gates: v0.96.0's driven app decides at launch whether it builds, so the case passed there with no page
        src = (ROOT / "tools" / "app_check_nopage.py").read_text(encoding="utf-8")
        fn = src[src.index("def case_the_app_runs_no_build_after_a_press_a_refresh_and_a_saved_action"):]
        fn = fn[:fn.index("\n\n\n")]
        self.assertLess(fn.index("d.close()"), fn.index("fx.build_page()"))
        self.assertLess(fn.index("fx.build_page()"), fn.index('d = again(d, fx, "with-page")'))
        self.assertLess(fn.index("fx.build_page()"), fn.index("fx.old_page()"))           # no build writes a page since 0.98.0: the case puts one
        self.assertLess(fn.index("fx.old_page()"), fn.index('d = again(d, fx, "with-page")'))
        self.assertLess(fn.index('d = again(d, fx, "with-page")'), fn.index("tabs_on(d)"))
        self.assertIn("fx.page.unlink(missing_ok=True)", fn[fn.index("finally:"):])


class NoReferencePage(unittest.TestCase):
    """M1 of the 0.98.0 review: the run read a page status.py no longer writes (`Fixture.build_page` returned status.html's text, and the
    run's start called it for every run that was not seeds only), so no case that needs the app could start. Now the fixture runs status.py
    for its duties and Explore's page and reads nothing back, and the cases read the helper's documents."""

    def test_the_fixtures_run_of_status_py_reads_no_page(self):
        A = load()
        with tempfile.TemporaryDirectory() as tmp:
            fx = A.Fixture(Path(tmp))
            status = fx.ws / "System" / "status" / "status.py"
            status.parent.mkdir(parents=True)
            ran = Path(tmp) / "ran"
            status.write_text("open(%r, 'w').write('ran')\n" % str(ran), encoding="utf-8")      # writes no page, as 0.98.0's does
            fx.build_page()
            self.assertTrue(ran.is_file())
            self.assertFalse(fx.page.exists())
            fx.old_page()
            self.assertTrue(fx.page.read_text(encoding="utf-8").lower().startswith("<!doctype html>"))

    def test_no_case_and_no_run_start_reads_a_reference_page(self):
        for path in sorted((ROOT / "tools").glob("app_check*.py")):
            code = path.read_text(encoding="utf-8")
            with self.subTest(path.name):
                for gone in ("REFERENCE", "builder_data(", "page_menu_reference(", "words_are_the_pages(", "page.read_text(", "= fx.build_page()",
                             "page_tabs(", "manage-data"):
                    self.assertNotIn(gone, code)
                self.assertNotIn('"status" / "status.py").read_text', code)

    def test_an_error_in_one_case_fails_that_case_and_the_run_goes_on(self):
        # N1 of the 0.98.0 confirmation: a ValueError in one case ended the whole run, and the cases after it never started
        code = (ROOT / "tools" / "app_check.py").read_text(encoding="utf-8")
        loop = code[code.index("case(d, use_fx, original)"):]
        loop = loop[:loop.index("finally:")]
        self.assertIn("except AssertionError as e:", loop)
        self.assertIn("except Cannot as e:", loop)
        self.assertRegex(loop, r"except Exception:[^\n]*\n\s+failed \+= 1\n")
        self.assertIn("traceback.print_exc(", loop[loop.index("except Exception:"):])

    def test_the_no_build_reasons_name_where_the_build_was(self):
        # Gate finding 4 of the 0.97.0 gates: liveAskBuild() was only in AppLive.swift, and rebuild() in AppPage.swift, never AppActions.swift
        mod = load(ROOT / "tools" / "app_check_retired.py", "app_check_retired")
        for reason in (mod.NO_BUILD, mod.GENERATION):
            self.assertNotIn("AppActions.swift", reason)
            self.assertIn("liveAskBuild() in AppLive.swift" if reason is mod.NO_BUILD else "liveAskBuild() went from AppLive.swift", reason)
            self.assertIn("rebuild() ", reason)
            self.assertIn("AppPage.swift", reason)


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


class TheModesThatDroveThePageAreRetired(unittest.TestCase):
    """0.97.0 (P7e): --shots held the page with a draft; --mixed, --mixed-shared, --mixed-dialogs, --fail-first and --fail-first-settings
    drove the page in the app's window. Each now says it is retired and runs nothing; mixed versions run with --app-from."""

    def test_each_says_it_is_retired_and_names_what_to_use(self):
        main = inspect_source(load().main)
        for flag in ("--shots", "--mixed", "--mixed-shared", "--mixed-dialogs", "--fail-first", "--fail-first-settings"):
            self.assertIn('("%s", args.' % flag, main)
        self.assertIn("is retired: Garrick.app holds no page since 0.97.0. Use --app-from REF or --fail-first-on REF.", main)
        self.assertFalse(hasattr(load(), "take_shots"))


@unittest.skipUnless(sys.platform == "darwin" and shutil.which("xcrun"), "needs the Swift compiler")
class AClockSetBackDoesNotPassOverNewPages(unittest.TestCase):
    """F1 (b) read the generation of the page on show. 0.97.0 (P7b): the window shows no page, so it keeps no generation and the rule
    went with AppPage.swift; the helper's documents carry their own generation, which live.py counts up and never reads from a clock."""

    def test_the_rule_went_with_the_page(self):
        app = app_source.read(ROOT / "extras" / "status" / "app")
        self.assertNotIn("func generationInRange(", app)
        self.assertNotIn("shownGeneration", app)


class TheCasesNeverTakeTheKeys(unittest.TestCase):
    """F1 (c): the cases send keys only to the scratch app's own web view. They never bring the app forward or make its
    window the one that has the keys, so a Mac in use is left as it is. The real check is `app_check.py --front`."""

    DRIVE = app_source.read(ROOT / "extras" / "status" / "app", only="AppDrive.swift")

    def op(self, name):
        start = self.DRIVE.index('case "%s":' % name)
        return self.DRIVE[start:self.DRIVE.index("\t\tcase ", start + 10)]

    def test_the_focus_step_gives_the_window_the_keys_inside_the_app_only(self):
        focus = self.op("focus")
        self.assertIn("window.makeKey()", focus)
        self.assertNotIn("web", focus)          # 0.97.0 (P7b): the window holds no web view
        for forbidden in ("NSApp.activate", "makeKeyAndOrderFront", "orderFront", "ignoringOtherApps"):
            self.assertNotIn(forbidden, focus)

    def test_no_step_of_the_drive_takes_the_front(self):
        code = "\n".join(l.split("//")[0] for l in self.DRIVE.splitlines())
        self.assertNotIn("NSApp.activate", code)
        self.assertNotIn("makeKeyAndOrderFront", code)
        self.assertNotIn("NSApp.unhide(nil)", code)
        self.assertIn("unhideWithoutActivation", self.op("back"))

    def test_the_search_case_that_asked_the_page_for_the_keys_is_retired(self):
        retired = [r[0] for r in load(ROOT / "tools" / "app_check_retired.py", "app_check_retired").RETIRED]
        self.assertIn("a search typed and cleared or left does not hold the page", retired)
        self.assertFalse(hasattr(load(), "case_a_search_typed_and_cleared_or_left_does_not_hold_the_page"))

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
        self.assertEqual(230 - TAKEN_OUT + len(ADDED), len(load().CASES))     # P7e (0.97.0) takes out the cases tools/app_check_retired.py names; and one for the 0.96.0 fix round (M4: Commit them keeps the page's Undo), and two for its second (N1: two zones that say the same; L9: the Todo badge with a page). shell-0970 (0.97.0, tools/app_check_nopage.py): three for P7a (no build, the outbox applied, Explore written with a page), two for P7d (the pane with no helper, the kept documents marked old), five for P7c (Kept by you, Try again, Commit them, a drifted file's link, a dialog with no data), two for P7b (a broken page never read, the least width), one for P7h (L2: Settings names the log)


_RETIRED = load(ROOT / "tools" / "app_check_retired.py", "app_check_retired")
RETIRED, MOVED, ADDED, PAGE_CASES = _RETIRED.RETIRED, _RETIRED.MOVED, _RETIRED.ADDED, _RETIRED.PAGE_CASES
TAKEN_OUT = len([r for r in RETIRED if r[1] != r[0]])      # a case rewritten in place keeps its name and is not taken out


class NoCaseRetiresUnnamed(unittest.TestCase):
    """0.97.0 (P7e, decision 2): every case taken out of CASES is in tools/app_check_retired.py, with its replacement or its reason."""

    def test_the_cases_before_p7e_are_the_cases_now_and_the_ones_taken_out(self):
        self.assertEqual(230 + len(ADDED), len(load().CASES) + TAKEN_OUT)

    def test_every_case_that_read_the_page_is_retired_moved_or_kept_with_the_page_taken_out(self):
        names = [n for n, _ in load().CASES]
        retired, moved = {r[0] for r in RETIRED}, dict(MOVED)
        self.assertGreaterEqual(len(PAGE_CASES), 96)
        for old in PAGE_CASES:
            with self.subTest(old):
                self.assertTrue(old in retired or moved.get(old) in names or old in names, old)
        for old, new in MOVED:
            self.assertNotIn(old, names)
            self.assertIn(new, names)
        for new in ADDED:
            self.assertIn(new, names)

    def test_no_case_reads_a_count_the_app_does_not_send(self):
        # L1 of the 0.97.0 review: the window's state has no `loads` since the page went; a case that read it with a default of 0 held a constant
        for f in sorted((ROOT / "tools").glob("app_check*.py")):
            self.assertNotIn('ask("state").get("loads", 0)', f.read_text(encoding="utf-8"), f.name)

    def test_no_case_reads_the_page(self):
        # the drive's js answers "no page" (0.97.0): a case that asked it for the window's page would fail, so none does
        for f in sorted((ROOT / "tools").glob("app_check*.py")):
            src = f.read_text(encoding="utf-8")
            src = src.replace("self.loads()", "")      # the Drive waits for an older app (--app-from) to load a page a case put in place
            for bad in ("d.js(", "d2.js(", ".loads()", "fx.put(", "webShown", "localStorage"):
                with self.subTest(f.name, bad=bad):
                    self.assertNotIn(bad, src)

    def test_each_row_is_an_old_name_a_replacement_in_cases_or_a_reason_that_names_the_code(self):
        names = [n for n, _ in load().CASES]
        olds = [r[0] for r in RETIRED]
        self.assertEqual(len(olds), len(set(olds)), "a case is named twice")
        for old, replacement, reason in RETIRED:
            self.assertTrue(reason.strip(), old)
            if replacement is None:
                self.assertNotIn(old, names, old)
                self.assertRegex(reason, r"\w+\.(swift|py)\b", "%s: the reason names no code" % old)
            else:
                self.assertIn(replacement, names, "%s: its replacement %r is not a case" % (old, replacement))
                if replacement != old:
                    self.assertNotIn(old, names, old)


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

    def test_every_case_starts_with_no_page(self):
        # 0.97.0 (P7e): the fixture keeps no status.html, so there is no page to build again; a case that put one there leaves none for the next
        mod = load()
        self.assertIn("self.page.unlink(missing_ok=True)", inspect_source(mod.Fixture.install))
        main = inspect_source(mod.main)
        self.assertIn("use_fx.page.unlink(missing_ok=True)", main)
        self.assertNotIn("fx.put(original)", main)
        self.assertNotIn("page=", inspect_source(mod.Drive.__init__).split(")")[0])


def inspect_source(fn):
    import inspect
    return inspect.getsource(fn)


class TheMixedVersionsRunThroughAppFrom(unittest.TestCase):
    """0.97.0 (P7f): three mixed-version states, each a case run by the existing --app-from harness, with no new tool."""

    def test_the_three_states_are_cases(self):
        cases = dict(load().CASES)
        old_app = cases["P7f: the last release's app with this tree's helper and page_action"]
        updated = cases["P7f: an update from the last release with the app rebuild left for later"]
        old_helper = cases["P7f: this app with the last release's helper draws without the new parts"]
        self.assertEqual(("overview", True), (old_app.seed, old_app.app_from))
        self.assertEqual(("updated-v0.100.0", True), (updated.seed, updated.app_from))
        self.assertFalse(getattr(old_helper, "app_from", False))
        self.assertIsNone(getattr(old_helper, "seed", None))

    def test_an_older_apps_case_runs_only_under_app_from_and_the_seed_is_a_release_updated_by_this_tree(self):
        src = (ROOT / "tools" / "app_check.py").read_text(encoding="utf-8")
        self.assertIn('if getattr(case, "app_from", False) and not args.app_from:', src)
        self.assertIn('if name.startswith("updated-"):', src)
        self.assertIn('str(ROOT / "update.py"), str(self.ws), "--apply", "--yes"]', src)
        self.assertIn("app_compare.archive_tree(ref, self.base / \"release-tree\", path=\".\")", src)

    def test_the_old_helper_is_the_last_releases_files_and_they_are_put_back(self):
        src = (ROOT / "tools" / "app_check_nopage.py").read_text(encoding="utf-8")
        self.assertIn('LAST_TAG = "v0.100.0"', src)
        self.assertIn('"System/status/status.py"', src[src.index("HELPER_FILES = "):].split("\n")[0])      # the last release's helper loads its status.py
        fn = src[src.index("def case_this_app_with_the_last_releases_helper_draws_without_the_new_parts"):]
        fn = fn[:fn.index("\n\n\n")]
        self.assertIn("for rel, text in kept.items():", fn[fn.index("finally:"):])


class TheComparisonOfTwoBuilds(unittest.TestCase):
    """tools/app_compare.py: the four --drive dumps of two builds are the same, or the first differing line is named. --check went with the
    page (0.97.0, decision 7). The builds themselves need a compiler and are run by the gate (python3 tools/app_compare.py WORKSPACE ...)."""

    def setUp(self):
        self.mod = load(COMPARE, "app_compare")

    OUT = "## rows\nmenu: Acme\n  item: Harbour deal\n## axtree\n{\"label\": \"Todo\", \"role\": \"AXRadioButton\"}\n"

    def test_the_status_dump_is_asked_on_the_status_tab(self):
        # Gate finding 1 of the 0.97.0 gates: asked from the Overview, statusax had no items and the app said it was not trusted
        src = COMPARE.read_text(encoding="utf-8")
        fn = src[src.index("def dumps("):src.index("def main(")]
        loop = fn[fn.index("for name in DUMPS:"):]
        self.assertLess(loop.index('d.ask("todoact", do="tab", tab="status")'), loop.index("lines += as_lines(name, d.ask(name))"))
        self.assertIn('if name == "statusax":', loop)

    def test_the_same_output_has_no_difference(self):
        self.assertIsNone(self.mod.first_difference(self.OUT, self.OUT))

    def test_the_first_differing_line_is_named(self):
        new = self.OUT.replace("Harbour deal", "Birch renewal")
        n, old_line, new_line = self.mod.first_difference(self.OUT, new)
        self.assertEqual(3, n)
        self.assertEqual("  item: Harbour deal", old_line)
        self.assertIn("line 3", self.mod.describe("/ws", (n, old_line, new_line)))

    def test_a_missing_line_and_a_trailing_space_are_differences(self):
        self.assertEqual(5, self.mod.first_difference(self.OUT, self.OUT.rsplit("{", 1)[0])[0])
        self.assertIsNotNone(self.mod.first_difference(self.OUT, self.OUT.replace("menu: Acme", "menu: Acme ")))

    def test_it_reads_the_four_dumps_and_no_check(self):
        source = COMPARE.read_text(encoding="utf-8")
        self.assertEqual(("rows", "axtree", "statusax", "settingsax"), self.mod.DUMPS)
        self.assertIn("app_check.Drive(", source)
        self.assertNotIn('"--check"]', source)
        self.assertNotIn("stored_nothing", source)

    def test_each_dump_is_lines_and_only_the_workspace_and_home_are_written_as_names(self):
        lines = self.mod.as_lines("statusax", {"items": [{"role": "AXButton", "label": "Run now", "ident": "st-run"}]})
        self.assertEqual(["## statusax", '{"ident": "st-run", "label": "Run now", "role": "AXButton"}'], lines)
        self.assertEqual(["## rows", "a", "b"], self.mod.as_lines("rows", {"rows": ["a", "b"]}))
        with self.assertRaises(self.mod.Cannot):
            self.mod.as_lines("axtree", {"items": [], "trusted": False})
        said = self.mod.written_as("/private/var/x/ws/Notes and /var/x/home/y at 10:02", Path("/private/var/x/ws"), Path("/private/var/x/home"))
        self.assertEqual("<ws>/Notes and <home>/y at 10:02", said)

    def test_it_compares_with_the_last_tag_unless_told(self):
        source = COMPARE.read_text(encoding="utf-8")
        self.assertIn('"describe", "--tags", "--abbrev=0"', source)
        self.assertIn("args.against or last_tag()", source)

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


STOPPED = """
import importlib.util, sys, tempfile, time
from pathlib import Path
tool, name = Path(sys.argv[1]), sys.argv[2]
sys.path.insert(0, str(tool.parent))
spec = importlib.util.spec_from_file_location("the_tool", tool); mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
def left(*a, **k):                      # a build that is under way when the stop comes
    folder = next(Path(tempfile.gettempdir()).glob("garrick-*")) / "app" / "Garrick.app"
    folder.mkdir(parents=True); print("built", flush=True); time.sleep(60)
if name == "app_check": mod.Fixture = left; args = []
elif name == "app_compare": mod.archive_tree = left; args = ["--against", "v0", "."]
elif name == "app_snapshot": mod.app_compare.archive_tree = left; args = ["--app-from", "v0", "."]
else: mod.Run.go = left; args = []
sys.exit(mod.main(args))
"""


@unittest.skipUnless(sys.platform == "darwin", "the tools run on a Mac")
class AStoppedRunLeavesNoTestBuildBehind(unittest.TestCase):
    """0.100.0 (D1): macOS lists every Garrick.app it finds, so a run that is stopped takes its temporary folder with it."""
    TOOLS = {"app_check": TOOL, "app_compare": COMPARE, "app_snapshot": ROOT / "tools" / "app_snapshot.py", "acceptance": ROOT / "tests" / "acceptance" / "run.py"}

    def stop(self, name, sig):
        with tempfile.TemporaryDirectory() as tmp:
            child = subprocess.Popen([sys.executable, "-B", "-c", STOPPED, str(self.TOOLS[name]), name], cwd=str(ROOT), stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE, text=True, env=dict(os.environ, TMPDIR=tmp))
            try:
                self.assertEqual("built", child.stdout.readline().strip(), "the stand-in build never started")
                self.assertEqual(1, len(list(Path(tmp).glob("garrick-*/app/Garrick.app"))))
                child.send_signal(sig)
                child.communicate(timeout=30)
            finally:
                if child.poll() is None:
                    child.kill()
                    child.communicate()
            return child.returncode, sorted(p.name for p in Path(tmp).glob("garrick-*"))

    def test_a_stop_takes_the_test_build_with_it(self):
        for name in self.TOOLS:
            for sig in (signal.SIGTERM, signal.SIGHUP):
                with self.subTest(tool=name, signal=sig.name):
                    code, left = self.stop(name, sig)
                    self.assertEqual([], left)
                    self.assertEqual(128 + sig, code)

    def test_a_hang_up_the_caller_ignores_stays_ignored(self):
        mod, was = load(), signal.getsignal(signal.SIGHUP)
        term = signal.getsignal(signal.SIGTERM)
        try:
            signal.signal(signal.SIGHUP, signal.SIG_IGN)
            mod.stopped_ends_cleanly()
            self.assertEqual(signal.SIG_IGN, signal.getsignal(signal.SIGHUP))
        finally:
            signal.signal(signal.SIGHUP, was)
            signal.signal(signal.SIGTERM, term)


if __name__ == "__main__":
    unittest.main()
