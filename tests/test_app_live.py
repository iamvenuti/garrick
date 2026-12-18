"""The app's side of the read helper (extras/status/app/AppLive.swift, 0.88.0): what the Swift source says, and what its pure parts do.

    cd tests && python3 -m unittest test_app_live

The app starts live.py as a child, applies the documents it sends by the protocol's order rule, draws the menu and the panel from
the `menu` document, keeps its last documents, and leaves the page's rows as the source until a first document has come. The cases
that start the scratch app are in tools/app_check.py (the app cases), because they need a window; here is what needs none:

    source        the helper's environment is built from a list, the web tabs' page build is asked for by a change, the 30 minute
                  rule is gone, the retry is once a minute three times, nothing about the helper's documents is written anywhere but
                  the app's own defaults
    the rule      `liveAccepts` is compiled and held to live.accepts on every combination of identity and generation
    the menu      `liveMenuData` is compiled and held to the page's own mapping (view_menu.to_menu_data, plus the Process the Inbox row
                  the page adds), on a workspace with sessions, a desk, links that need percent-encoding and no launcher
    the choices   the three choices that the page's storage held are kept by the app, and a storage that was cleared never clears one

Where there is no Swift compiler the compiled cases are skipped.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True

import app_source  # noqa: E402
import live_case as lc  # noqa: E402
from test_status import status  # noqa: E402

sys.path.insert(0, str(lc.REPO / "template" / "System" / "tools"))
sys.path.insert(0, str(lc.LIVE.parent))
import live  # noqa: E402
import view_menu  # noqa: E402

APP = lc.REPO / "extras" / "status" / "app"
LIVE_SWIFT = (APP / "AppLive.swift").read_text(encoding="utf-8")
ALL = app_source.read(APP)


def between(text: str, start: str, end: str) -> str:
    i = text.index(start)
    return text[i:text.index(end, i)]


class TheSource(unittest.TestCase):
    def test_the_file_is_in_the_list_the_installer_and_the_updater_read(self):
        self.assertIn("AppLive.swift", app_source.names(APP))

    def test_the_helper_is_started_with_an_environment_built_from_a_list(self):
        self.assertIn("p.environment = liveEnvironment()", LIVE_SWIFT)
        names = re.search(r"let liveEnvironmentNames = \[(.*?)\]", LIVE_SWIFT).group(1)
        for test_variable in ("GARRICK_LIVE_NOW", "GARRICK_LIVE_WATCH", "GARRICK_LIVE_SLOW_WRITE"):
            self.assertNotIn(test_variable, names)
            self.assertNotIn(test_variable, LIVE_SWIFT.replace("GARRICK_LIVE_NOW, GARRICK_LIVE_WATCH, GARRICK_LIVE_SLOW_WRITE", ""))
        self.assertNotIn("p.environment = ProcessInfo", LIVE_SWIFT)
        self.assertNotIn("environment = ProcessInfo.processInfo.environment", LIVE_SWIFT)

    def test_the_hello_says_protocol_one_the_workspace_and_the_jobs_folder(self):
        self.assertIn('let liveProtocol = 1', LIVE_SWIFT)
        self.assertIn('liveSend(["type": "hello", "protocol": liveProtocol, "workspace": workspace.path, "jobs": jobsDir.path])', LIVE_SWIFT)
        self.assertIn("liveSendInputs()", between(LIVE_SWIFT, "func liveLaunch()", "func liveSend("))

    def test_the_app_never_sends_the_helper_a_write(self):
        sent = set(re.findall(r'liveSend\(\["type": "(\w+)"', LIVE_SWIFT)) | set(re.findall(r'"type": "(\w+)", "sessions"', LIVE_SWIFT))
        self.assertEqual({"hello", "reread", "wake", "inputs", "duties"}, sent | {"inputs"})

    def test_a_retry_is_once_a_minute_three_times_and_the_menu_may_start_it_sooner_but_not_twice_within_ten_seconds(self):
        self.assertIn("let liveRetryGap: TimeInterval = 60", LIVE_SWIFT)
        self.assertIn("let liveRetryTries = 3", LIVE_SWIFT)
        self.assertIn("let liveNudgeGap: TimeInterval = 10", LIVE_SWIFT)
        self.assertIn("guard helper.tries < liveRetryTries else { helper.waiting = true; return }", LIVE_SWIFT)
        self.assertIn("Date().timeIntervalSince(helper.lastStart) >= liveNudgeGap", LIVE_SWIFT)
        self.assertIn("liveNudge()", between(app_source.read(APP), "func menuOpened()", "func fill("))

    def test_the_tries_come_back_only_after_the_helper_stayed_up_five_minutes(self):
        self.assertIn("let liveStableFor: TimeInterval = 5 * 60", LIVE_SWIFT)
        doc = between(LIVE_SWIFT, 'case "doc":', 'case "error":')
        self.assertNotIn("helper.tries = 0", doc)                      # a document sent just before a death earns nothing
        ended = between(LIVE_SWIFT, "func liveEnded(", "func liveSchedule(")
        self.assertIn("Date().timeIntervalSince(helper.lastStart) >= liveStableFor { helper.tries = 0", ended)
        self.assertLess(ended.index("liveStableFor"), ended.index("liveSchedule()"))

    def test_the_first_document_with_no_kept_digest_is_no_change_and_asks_for_no_build(self):
        # 0.97.0 (P7a): the app builds no page, so a change made while it was closed asks for nothing; the first document is drawn as it comes
        doc = between(LIVE_SWIFT, 'case "doc":', 'case "error":')
        self.assertIn("let changed = helper.digests[name].map { $0 != digest } ?? false", doc)

    def test_a_line_from_the_helper_past_sixteen_mebibytes_is_dropped_and_never_held(self):
        self.assertIn("let liveMaxLine = 16 * 1024 * 1024", LIVE_SWIFT)
        take = between(LIVE_SWIFT, "func liveTake(", "func liveHandle(")
        self.assertIn("rest.firstIndex(of: 10)", take)                 # only the new chunk is searched
        self.assertNotIn("helper.pending.firstIndex", take)
        self.assertIn("helper.pending.count > liveMaxLine { helper.pending = Data(); helper.dropping = true }", take)
        self.assertIn("helper.pending.count + head.count > liveMaxLine", take)

    def test_a_fatal_error_ends_the_tries_and_sends_the_app_back_to_the_pages_rows(self):
        out = between(LIVE_SWIFT, 'case "error":', "default:")
        self.assertIn("helper.fatal = code", out)
        self.assertIn("helper.docs = [:]", out)
        self.assertIn("defaults.removeObject(forKey: kLiveDocs)", out)
        self.assertIn("for name in liveKept { liveKeepWrite(name, nil) }", between(out, "liveKeepQueue.async {", "showMenu("))          # L4: the files go too
        self.assertIn("defaults.removeObject(forKey: kLiveDigests)", between(out, "liveKeepQueue.async {", "showMenu("))       # A3: after any keep still queued
        self.assertIn("var usable: Bool { fatal == nil && docs[\"menu\"] != nil }", LIVE_SWIFT)
        self.assertIn("guard helper.usable, let doc = helper.docs[\"menu\"] else { return base }", LIVE_SWIFT)
        self.assertIn("if helper.fatal != nil { return }", between(LIVE_SWIFT, "func liveEnded(", "func liveSchedule("))

    def test_the_documents_are_applied_by_the_rule_and_a_new_hello_forgets_the_generations(self):
        self.assertIn("helper.held = [:]", between(LIVE_SWIFT, 'case "hello":', 'case "doc":'))
        doc = between(LIVE_SWIFT, 'case "doc":', 'case "error":')
        self.assertIn("liveAccepts(identity: helper.identity, held: helper.held, name: name", doc)
        self.assertIn("helper.held[name] = message[\"generation\"] as? Int ?? 0", doc)

    def test_a_late_callback_of_an_earlier_start_is_dropped_and_a_cut_short_line_is_too(self):
        self.assertIn("guard token == helper.token else { return }", between(LIVE_SWIFT, "func liveTake(", "func liveHandle("))
        self.assertIn("guard token == helper.token else { return }", between(LIVE_SWIFT, "func liveEnded(", "func liveSchedule("))
        self.assertIn("guard let end = rest.firstIndex(of: 10) else", LIVE_SWIFT)      # only whole lines: the rest waits, and a kill drops it
        self.assertIn("helper.pending = Data()", between(LIVE_SWIFT, "func liveEnded(", "func liveSchedule("))

    def test_what_it_keeps_is_in_the_apps_own_defaults_and_nothing_is_written_to_the_workspace(self):
        for line in re.findall(r".*(?:write\(|createFile|\.write\(to).*", LIVE_SWIFT):
            if "data.write(to: file, options: [.atomic])" in line:       # L4: the kept documents' own files, under the app's Application Support
                continue
            self.assertIn("input.write(contentsOf", line)          # the helper's pipe, which is no file
        folder = LIVE_SWIFT[LIVE_SWIFT.index("let liveKeptFolder = "):LIVE_SWIFT.index("let liveKeepQueue")]
        self.assertNotIn("workspace", folder)                      # never under the workspace
        self.assertNotIn("defaults.set(data, forKey: kLiveDocs)", LIVE_SWIFT)          # L4: one file per document, not one defaults value
        self.assertIn('kPlace = "menuPlace." + liveScope', LIVE_SWIFT)        # each key is this workspace's alone
        # 0.97.0 (P7d): every document is kept whole, each up to a size, so a cold start with no helper draws the last state
        self.assertIn('let liveKept = ["menu", "todo", "jobs", "check", "work", "launchers", "context", "settings", "status", "tabs", "waiting", "explore", "outbox"]', LIVE_SWIFT)
        self.assertIn("let liveKeptMost = 4 * 1024 * 1024", LIVE_SWIFT)
        self.assertIn("defaults.set(all, forKey: kLiveDigests)", LIVE_SWIFT)          # one name at a time, on the keep queue (A3, 0.98.0)

    def test_the_app_starts_no_page_build_at_all(self):
        # 0.97.0 (P7a, decision 4): no rebuild, no freshen, no build after a change, an action, a press or the hour; status.py is started by no Swift file
        self.assertNotIn("maxAge", ALL)
        self.assertNotIn("maxAge", "\n".join(p.read_text(encoding="utf-8") for p in (lc.REPO / "tools").glob("*.py")))
        for gone in ("func freshen(", "func rebuild(", "liveAskBuild", "rebuildWithoutHelperAfter", "liveBuildDelay", "askedNext", "againKept"):
            self.assertNotIn(gone, ALL, gone)
        self.assertNotIn('"status.py"', ALL)

    def test_a_change_to_the_outbox_asks_for_the_outbox_duty_once_a_burst_has_settled(self):
        # 0.97.0 (P7a): the build a change asked for applied a server's outbox; the helper's `outbox` document now asks for the duty itself
        self.assertIn("let liveOutboxDelay: TimeInterval = 2", LIVE_SWIFT)
        self.assertIn("if !names.subtracting(helper.outboxNames ?? []).isEmpty { liveAskOutbox() }", LIVE_SWIFT)       # L6: a new file only
        ask = between(LIVE_SWIFT, "func liveAskOutbox()", "\n\t}\n")
        self.assertIn("helper.outboxRun?.cancel()", ask)
        self.assertIn('only: ["outbox"]', ask)

    def test_the_menu_and_the_panel_say_when_the_rows_may_be_old_and_say_it_nowhere_else(self):
        self.assertIn('let liveOld = "Live view has stopped, so these rows may be old."', LIVE_SWIFT)
        menu = (APP / "AppMenu.swift").read_text(encoding="utf-8")
        self.assertIn("if helper.old {", menu)
        self.assertIn('m.old = helper.old ? liveOld : ""', (APP / "AppPanel.swift").read_text(encoding="utf-8"))
        said = [n for n in app_source.names(APP) if re.search(r'"[^"\n]*[Ll]ive view[^"\n]*"', (APP / n).read_text(encoding="utf-8"))]
        self.assertEqual(["AppLive.swift"], said)          # the name of the feature shows in one string

    def test_the_menu_reads_the_document_until_a_first_one_and_the_page_before(self):
        compose = between(LIVE_SWIFT, "func composeMenu()", "// What --drive says")
        self.assertIn("let base = savedMenu()", compose)             # 0.97.0: no page's menu message
        self.assertIn("guard helper.usable", compose)
        self.assertNotIn("pageHeard", compose)     # the page says there is no menu

    def test_the_choices_are_no_longer_read_from_a_page(self):
        # 0.97.0 (decision 3): the one-time reads of the page's storage are gone; the app's own copy of the choices is the one.
        self.assertNotIn("liveLearnPage", LIVE_SWIFT)
        self.assertNotIn("liveLearnPage", (APP / "AppMenu.swift").read_text(encoding="utf-8"))
        self.assertNotIn("garrick-graph-place", LIVE_SWIFT)

    def test_the_helper_starts_in_a_normal_launch_and_in_the_cases_and_never_in_a_plain_check(self):
        status_app = (APP / "StatusApp.swift").read_text(encoding="utf-8")
        self.assertIn("if driving { startDriving(); startLive(); return }", status_app)          # 0.97.0: no window loads a page
        self.assertIn("startLive()", status_app.split("menuState = savedMenu()")[1])

    def test_the_drive_commands_for_the_cases_exist_only_in_the_drive(self):
        drive = (APP / "AppDrive.swift").read_text(encoding="utf-8")
        for op in ("live", "livekill", "livefeed", "livewatch", "livewake", "liveopen"):
            self.assertIn('case "%s":' % op, drive)
        self.assertIn("let driving = CommandLine.arguments.contains(\"--drive\") && (info[\"CFBundleIdentifier\"] as? String ?? \"\").hasSuffix(\".scratch\")",
                      (APP / "Garrick.swift").read_text(encoding="utf-8"))


@unittest.skipUnless(sys.platform == "darwin" and shutil.which("xcrun"), "needs the Swift compiler")
class FindHasItemsWithNoPage(unittest.TestCase):
    """0.97.0: what Find looks through was the page's word alone (its `shared` message). With no page, the helper's `tabs` document says it:
    the names live.py's _manage lists, a project's spoken name with them, are handed to the shared Find when the document lands."""

    def test_the_tabs_document_sets_finds_items(self):
        body = LIVE_SWIFT[LIVE_SWIFT.index('if name == "tabs", let doc = helper.docs["tabs"] {'):]
        body = body[:body.index("\n\t\t}\n")]
        self.assertIn('sharedState.setItems(["items": names])', body)
        self.assertIn('(doc["manage"] as? [String: Any])?["names"]', body)

    def test_the_names_carry_the_projects_spoken_name(self):
        src = (lc.REPO / "extras" / "status" / "live.py").read_text(encoding="utf-8")
        self.assertIn('("n", "k", "p", "z", "s", "sp", "psp")', src)


class AnOlderHelperGetsTheDrawsItKnows(unittest.TestCase):
    """0.97.0 (P7f): the last release's helper refuses the whole `draws` list for the one name it does not know (`outbox`, P7a) and then
    builds only its defaults, with no tab row. The app sends the list again without the newer names, once a start."""

    def test_a_refused_draws_list_is_sent_again_without_the_newer_names(self):
        self.assertIn('let liveDrawsNewer: Set<String> = ["outbox"]', LIVE_SWIFT)
        self.assertIn('"draws": liveDraws.filter { !helper.olderDraws || !liveDrawsNewer.contains($0) }]', LIVE_SWIFT)
        on_error = LIVE_SWIFT[LIVE_SWIFT.index('message["code"] as? String == "bad-input", message["field"] as? String == "draws", !helper.olderDraws {'):]
        on_error = on_error[:on_error.index("}")]
        self.assertIn("helper.olderDraws = true", on_error)
        self.assertIn("liveSendInputs()", on_error)
        start = LIVE_SWIFT[LIVE_SWIFT.index('helper.lastInputs = ""\n'):]
        self.assertTrue(start.split("\n")[1].strip() == "helper.olderDraws = false", start[:200])

    def test_every_newer_name_is_drawn_and_the_last_release_did_not_know_it(self):
        import subprocess
        draws = re.search(r"let liveDraws = \[(.*?)\]", LIVE_SWIFT).group(1)
        names = re.findall(r'"([a-z]+)"', draws)
        self.assertIn("outbox", names)
        old = subprocess.run(["git", "-C", str(lc.REPO), "show", "v0.96.0:extras/status/live.py"], capture_output=True, text=True)
        if old.returncode:
            self.skipTest("v0.96.0 is not in this clone")
        known = re.search(r'^DOCUMENTS = \((.*?)\)', old.stdout, re.M).group(1) + re.search(r'^NAMED_ONLY = \((.*?)\)', old.stdout, re.M).group(1)
        self.assertEqual({"outbox"}, {n for n in names if '"%s"' % n not in known})


class TheListsOpenWorkAsSettingsSays(unittest.TestCase):
    """0.97.0: the default way and the launchers that are on reached the menu and the lists in the page's menu message. With no page, Settings'
    document says them: the menu is composed from it, the shared launch choices read it, and a new settings document draws the menu again."""

    def test_the_menu_and_the_lists_read_settings(self):
        compose = LIVE_SWIFT[LIVE_SWIFT.index("func composeMenu()"):LIVE_SWIFT.index("func settingsLaunch()")]
        self.assertIn("let chosen = settingsLaunch()", compose)
        self.assertIn('let way = chosen.def ?? defaults.string(forKey: kWay)\n\t\tif let way { out["def"] = way }', compose)
        # Settings' two choices (0.99.0): the document's own, else what the one default says of them
        self.assertIn('carried = carriedWays(way)', compose)
        self.assertIn('out["resumeIn"] = (settings["resume_in"] as? String) ?? carried.resumeIn', compose)
        self.assertIn('out["openWith"] = (settings["open_with"] as? String) ?? carried.openWith', compose)
        self.assertIn("let on = chosen.on ?? kept ?? [:]", compose)          # nothing saved: every app installed is on
        self.assertIn('out["launchers"] = installed.filter { on[$0] as? Bool != false }', compose)
        self.assertNotIn("if let on = chosen.on ?? kept {", compose)
        shared = (APP / "AppShared.swift").read_text(encoding="utf-8")
        self.assertIn("if let on = settingsLaunch().on ?? kept {", shared)
        body = LIVE_SWIFT[LIVE_SWIFT.index('if name == "settings", let doc = helper.docs["settings"] {'):]
        self.assertIn("showMenu(composeMenu())", body[:body.index("\n\t\t}\n")])

    def test_a_new_sessions_name_is_its_apps(self):
        fn = LIVE_SWIFT[LIVE_SWIFT.index("func settingsLaunch()"):]
        fn = fn[:fn.index("\n\t}\n")]
        self.assertIn('if def == "claude-new" { def = "claude" } else if def == "codex-new" { def = "codex" }', fn)
        self.assertIn("guard nativeSettings.model.readable else { return (nil, nil) }", fn)


class TheReviewsFixes(unittest.TestCase):
    """The 0.97.0 release review (M2, M3, L3, L6): what keeps the duties' cadence with no page build. Since 0.98.0 (A1) two app cases hold M2 and
    L3 by what the app does (tools/app_check_rests.py: four starts an hour, then waiting; a start that throws drops the tidy-ups)."""

    def fn(self, name):
        body = LIVE_SWIFT[LIVE_SWIFT.index("func %s(" % name):]
        return body[:body.index("\n\t}\n")]

    def test_the_hourly_tick_starts_a_helper_whose_tries_ran_out(self):          # M2
        app = (APP / "StatusApp.swift").read_text(encoding="utf-8")
        self.assertIn("withTimeInterval: 3600, repeats: true) { [weak self] _ in self?.liveHourly() }", app)
        hourly = self.fn("liveHourly")
        self.assertIn("if helper.running { return liveDuties(check: true) }", hourly)
        self.assertIn("guard helper.process == nil, helper.fatal == nil, !helper.missing, helper.started else { return }", hourly)
        self.assertLess(hourly.index("helper.tries = 0"), hourly.index("liveLaunch()"))

    def test_a_changed_todo_on_an_outbox_machine_asks_for_the_outbox_duty(self):          # M3
        applied = self.fn("liveApplied")
        self.assertIn('if name == "todo" && changed && nativeTodo?.outbox == true { liveAskOutbox() }', applied)

    def test_a_start_that_throws_drops_the_tidy_request(self):          # L3
        launch = self.fn("liveLaunch")
        failed = launch[launch.index("} catch {"):launch.index("return liveEnded(token: mine)")]
        self.assertIn("helper.tidyNext = false", failed)

    def test_only_a_new_request_file_asks_for_the_outbox_duty(self):          # L6
        applied = self.fn("liveApplied")
        self.assertNotIn('if name == "outbox" && changed { liveAskOutbox() }', applied)
        self.assertIn("if !names.subtracting(helper.outboxNames ?? []).isEmpty { liveAskOutbox() }", applied)


class TheKeptDocumentsAreFiles(unittest.TestCase):
    """L4 of the 0.97.0 review: each kept document in its own file under the app's Application Support, written off the main queue, whole or
    not at all, only when it changed; what the defaults held is read once and deleted."""

    def test_one_file_per_document_the_persons_alone(self):
        self.assertIn('.appendingPathComponent("Library/Application Support", isDirectory: true)', LIVE_SWIFT)
        self.assertIn('.appendingPathComponent("kept", isDirectory: true).appendingPathComponent(liveScope, isDirectory: true)', LIVE_SWIFT)
        self.assertIn('ProcessInfo.processInfo.environment["HOME"] ?? NSHomeDirectory()', LIVE_SWIFT)
        write = between(LIVE_SWIFT, "func liveKeepWrite(", "func liveKeptRead(")
        self.assertIn("try data.write(to: file, options: [.atomic])", write)
        self.assertIn("[.posixPermissions: 0o600]", write)
        self.assertIn("[.posixPermissions: 0o700]", write)
        self.assertIn("data.count <= liveKeptMost else {\n\t\ttry? fm.removeItem(at: file)", write)          # too large or unreadable: nothing kept
        self.assertIn("} catch {\n\t\ttry? fm.removeItem(at: file)", write)                                  # a write that failed keeps no part

    def test_only_the_document_that_changed_is_written_off_the_main_queue(self):
        doc = between(LIVE_SWIFT, 'case "doc":', 'case "duties":')
        self.assertIn("if changed || helper.keptDigests[name] != digest { liveKeep(name, body, digest) }", doc)
        keep = between(LIVE_SWIFT, "func liveKeep(", "func liveShowState(")
        self.assertIn("liveKeepQueue.async { liveKeepDigested(name, body, digest) }", keep)
        self.assertNotIn("for name in liveKept", keep)
        self.assertNotIn("kLiveDigests", keep)          # A3 (0.98.0): the digest goes to the defaults on the keep queue, after its file

    def test_what_the_defaults_held_is_read_once_and_deleted(self):
        start = between(LIVE_SWIFT, "func startLive()", "func liveLaunch()")
        self.assertIn("if let data = defaults.data(forKey: kLiveDocs) {", start)
        # A3 (0.98.0): the old value is deleted on the keep queue, after the files are written (the case: tools/app_check_rests.py)
        self.assertLess(start.index("liveKeepWrite(name, body)"), start.index("defaults.removeObject(forKey: kLiveDocs)"))

    def test_a_digest_goes_to_the_defaults_after_its_file(self):          # A3 (0.98.0)
        keep = between(LIVE_SWIFT, "func liveKeepDigested(", "func liveDigestKept(")
        self.assertLess(keep.index("liveDigestKept(name, nil)"), keep.index("liveKeepWrite(name, body)"))
        self.assertLess(keep.index("liveKeepWrite(name, body)"), keep.index("liveDigestKept(name, digest)"))


class Compiled(unittest.TestCase):
    """Pure parts of AppLive.swift, cut out of the file and compiled with a main of their own."""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls._tmp.name)
        cls.addClassCleanup(cls._tmp.cleanup)

    def build(self, name: str, parts: str, main: str) -> Path:
        src = self.dir / (name + ".swift")
        exe = self.dir / name
        src.write_text("import Foundation\nlet workspace = URL(fileURLWithPath: \"/w/Garrick Space\", isDirectory: true)\n"
                       "let jobsDir = URL(fileURLWithPath: \"/j\", isDirectory: true)\n"
                       + parts + "\n" + main, encoding="utf-8")
        done = subprocess.run(["xcrun", "swiftc", "-Onone", "-o", str(exe), str(src)], capture_output=True, text=True, timeout=300)
        self.assertEqual(0, done.returncode, done.stderr)
        return exe

    def function(self, header: str) -> str:
        """A top-level function of AppLive.swift, to its closing brace at the line's start."""
        i = LIVE_SWIFT.index(header)
        return LIVE_SWIFT[i:LIVE_SWIFT.index("\n}\n", i) + 3]

    def test_the_order_rule_is_the_helpers_on_every_combination(self):
        exe = self.build("accepts", self.function("func liveAccepts("), """
let table = (CommandLine.arguments[1]).split(separator: ";").map { $0.split(separator: ",", omittingEmptySubsequences: false).map(String.init) }
for row in table {
	let identity: String? = row[0] == "-" ? nil : row[0]
	let doc: String? = row[1] == "-" ? nil : row[1]
	let generation: Int? = row[2] == "-" ? nil : Int(row[2])
	let held: [String: Int] = row[3] == "-" ? [:] : ["menu": Int(row[3])!]
	print(liveAccepts(identity: identity, held: held, name: "menu", docIdentity: doc, generation: generation) ? "1" : "0")
}
""")
        cases = []
        for identity in ("a", None):
            for doc in ("a", "b", None):
                for generation in (None, 0, 1, 2, 5):
                    for held in (None, 0, 1, 2):
                        cases.append((identity, doc, generation, held))
        arg = ";".join(",".join("-" if v is None else str(v) for v in c) for c in cases)
        got = subprocess.run([str(exe), arg], capture_output=True, text=True, timeout=60).stdout.split()
        want = []
        for identity, doc, generation, held in cases:
            h = live.Held()
            if identity is not None:
                h.start(identity)
            if held:
                h.generations["menu"] = held
            message = {"type": "doc", "name": "menu", "identity": doc, "body": {}}
            if generation is not None:
                message["generation"] = generation
            want.append("1" if live.accepts(h, message) else "0")
        self.assertEqual(want, got)

    def test_a_folder_is_resolved_as_the_helper_resolves_it(self):
        exe = self.build("realpath", self.function("func liveRealPath("), """
for path in CommandLine.arguments.dropFirst() { print(liveRealPath(path)) }
""")
        import os
        with tempfile.TemporaryDirectory() as t:
            real = os.path.realpath(t)
            (Path(real) / "a b").mkdir()
            (Path(real) / "link").symlink_to(Path(real) / "a b")
            paths = ["/tmp", "/var", str(Path(t) / "a b"), str(Path(real) / "link"), real + "/not there"]
            got = subprocess.run([str(exe)] + paths, capture_output=True, text=True, timeout=60).stdout.splitlines()
            self.assertEqual([os.path.realpath(p) if os.path.exists(p) else p for p in paths], got)
        self.assertEqual("/private/tmp", got[0])        # which Foundation's resolvingSymlinksInPath would have said /tmp for

    def test_the_desks_rows_are_read_as_the_page_reads_them(self):
        """N1, N4 (0.90.0): a tab with no prompt yet is idle, a tab with no folder is left out, the workspace itself is `.`, and a folder
        outside the workspace is never kept."""
        scan = (APP / "AppScan.swift").read_text(encoding="utf-8")
        i = scan.index("func parseDeskSessions(")
        exe = self.build("desk", scan[i:scan.index("\n}\n", i) + 3], """
let root = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
let data = Data(CommandLine.arguments[2].utf8)
if let found = parseDeskSessions(data, workspace: root) {
	for (k, v) in found.sorted(by: { $0.key < $1.key }) { print(k + "=" + v) }
} else { print("nil") }
""")
        import os
        with tempfile.TemporaryDirectory() as t:
            ws = os.path.realpath(t)
            (Path(ws) / "Zones" / "Acme").mkdir(parents=True)
            (Path(ws) / "Zones" / "Birch").mkdir(parents=True)

            def run(rows):
                lines = subprocess.run([str(exe), ws, rows if isinstance(rows, str) else json.dumps(rows)], capture_output=True, text=True,
                                       timeout=60).stdout.split("\n")[:-1]
                # Foundation says /tmp where the system says /private/tmp: the folder is named by what is under the workspace
                return sorted(l.replace(ws, "W").replace(ws[len("/private"):] if ws.startswith("/private/") else ws, "W") for l in lines)

            rows = [{"folder": "Zones/Acme", "state": "empty"},                   # a tab with no prompt yet: idle, as the page reads it
                    {"folder": "Zones/Birch", "state": "working"}, {"folder": "Zones/Birch", "state": "idle"},
                    {"folder": ".", "state": "idle"},                              # the workspace itself
                    {"folder": "", "state": "working"},                            # no folder: left out, never the workspace
                    {"folder": "/etc", "state": "working"}, {"folder": "../elsewhere", "state": "working"},
                    {"folder": "Zones/Acme", "state": None}]
            self.assertEqual(sorted(["W=idle", "W/Zones/Acme=idle", "W/Zones/Birch=working"]), run(rows))
            self.assertEqual(["nil"], run("not json"))
            self.assertEqual([], run([]))

    def test_the_environment_holds_only_what_the_list_names(self):
        exe = self.build("env", between(LIVE_SWIFT, "let liveEnvironmentNames", "// The protocol's rule") , """
let out = liveEnvironment(["HOME": "/h", "PATH": "/p", "GARRICK_LIVE_NOW": "2000-01-01T00:00:00", "GARRICK_LIVE_WATCH": "poll",
                           "GARRICK_LIVE_SLOW_WRITE": "1", "GARRICK_JOBS_DIR": "/x", "SECRET": "s", "LANG": "C"])
print(out.keys.sorted().joined(separator: ","))
""")
        got = subprocess.run([str(exe)], capture_output=True, text=True, timeout=60).stdout.strip()
        self.assertEqual("HOME,LANG,PATH,PYTHONDONTWRITEBYTECODE,PYTHONUNBUFFERED", got)

    def test_the_menu_data_is_what_the_page_makes_from_the_same_document(self):
        import contract_fixtures as cf
        with tempfile.TemporaryDirectory() as t:
            root = cf.make(Path(t).resolve() / "ws")
            sessions = cf.sessions_for(root, **{"Zones/Work/Cedar/Threads/Fence": "working", "Zones/Work/Harbour": "idle"})
            for launchers, drive, open_ in ((("finder", "cmux"), True, sessions), ((), False, None), (("finder",), False, {})):
                doc = json.loads(json.dumps(view_menu.menu(root, sessions=open_, launchers=launchers, drive=drive,
                                                           warning={"on": True, "why": ["check-errors"]})))
                self.compare(doc, root)

    def test_a_link_that_needs_percent_encoding_is_encoded_as_the_page_encodes_it(self):
        doc = {"api": 1, "trouble": {"on": False, "why": []}, "launchers": {"installed": ["finder"], "folders": True, "drive": True},
               "intake": {"count": 3, "by": [["Work", 2], ["Meetings", 1]]},
               "zones": [{"zone": "Work", "linked": False, "projects": [
                   {"name": "Birch & Co", "say": "Birch", "own": False, "note": "Zones/Work/Birch & Co/Birch & Co.md",
                    "folder": "/w/Garrick Space/Zones/Work/Birch & Co", "session": "working", "desk": ["Work", "Birch & Co", ""],
                    "threads": [{"name": "Café #1", "say": "Café", "note": "Zones/Work/Birch & Co/Threads/Café #1/Café #1.md",
                                 "folder": "/w/Garrick Space/Zones/Work/Birch & Co/Threads/Café #1", "session": None,
                                 "desk": ["Work", "Birch & Co", "Café #1"]}]}]}]}
        self.compare(doc, Path("/w/Garrick Space"))

    def compare(self, doc: dict, root: Path):
        parts = (self.function("func liveFileLink(") + "\n" + self.function("func liveMenuData("))
        exe = self.build("menudata", parts, """
let data = FileManager.default.contents(atPath: CommandLine.arguments[1])!
let doc = try! JSONSerialization.jsonObject(with: data) as! [String: Any]
let out = liveMenuData(doc, questions: nil)
print(String(data: try! JSONSerialization.data(withJSONObject: out, options: [.sortedKeys]), encoding: .utf8)!)
""")
        file = self.dir / "doc.json"
        file.write_text(json.dumps(doc), encoding="utf-8")
        got = json.loads(subprocess.run([str(exe), str(file)], capture_output=True, text=True, timeout=60).stdout)
        link = status.Links(Path("/w/Garrick Space"))
        want = view_menu.to_menu_data(doc, lambda rel: link(Path("/w/Garrick Space") / rel))
        if doc["launchers"]["installed"]:
            want["intake"] = {"n": "Process the Inbox", "w": "process the inbox", "f": "/w/Garrick Space", "c": doc["intake"]["count"],
                              "b": [list(b) for b in doc["intake"]["by"]]}
        self.assertEqual(json.loads(json.dumps(want, sort_keys=True)), json.loads(json.dumps(got, sort_keys=True)))


if __name__ == "__main__":
    unittest.main()
