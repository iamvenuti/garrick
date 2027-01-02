"""Settings drawn by the app (0.93.0, S3, S4): the page's side and the app's source, held where no Mac is needed.

    cd tests && python3 -m unittest test_settings_native

The cases that run the app (tools/app_check_settings.py) need a Mac and are run by tools/app_check.py. Held here:

    the page     an app that draws Settings hides the page's dialog from the first paint, and the page's dialog is in the page, whole, for an app that does not;
                 a link of the page that asks for Settings tells the app which section
    the cases    every case is registered once, and each drive command a case sends is one the app answers
    the app      the helper is asked for the `settings` document; a control sends through the one owner of what is in flight and never straight to the script;
                 every file of the window is in sources.txt
    the docs     the page of the status docs says what the app draws
"""
from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True

import fake_cmux  # noqa: E402
from test_status import StatusCase, status  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
APP = REPO / "extras" / "status" / "app"
sys.path.insert(0, str(REPO / "tools"))


def setUpModule():
    fake_cmux.start()


def tearDownModule():
    fake_cmux.stop()


class TestTheCases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import app_check_settings as cases
        cls.cases = cases

    def test_the_cases_are_registered(self):
        self.assertEqual(55, len(self.cases.CASES))                    # 0.120.0 (A1): one; 0.117.0 (#1083, #1084): two; 0.116.0 (#1070): two, Walls; 0.113.0 (#1042): three, Ask that cannot run; voice-01100 (#1014): three; context-01070 (#970): one; away-01060 (#966, #952): two; update-01050 (#955): three, and one for R1 of the review; remote-0950 (R1, R5): four cases of its own block; 0.97.0 (P7e): less the page's dialog; extras-0980 (G3): one; remote-0990 (R1, R2): two; app-0990 (T5): one; remote-01000 (#908): one; app-01020 (#921): one; app-01020 (L2): one; app-01040 (#946): one; app-01040 (K3): one
        self.assertEqual(len({n for n, _ in self.cases.CASES}), len(self.cases.CASES))

    def test_every_section_has_a_case(self):
        names = " ".join(n for n, _ in self.cases.CASES)
        for word in ("Opening work", "Ask", "Notifications", "Older pages", "Walls", "Remote access", "Look", "About", "role change refused", "⌘,", "typed in",
                     "its own domain", "Update now", "address of its own", "one at a time", "reads the document when it opens"):      # "page's dialog is open" retired (P7e)
            self.assertIn(word, names)

    def test_each_drive_command_a_case_sends_is_answered_by_the_app(self):
        src = (REPO / "tools" / "app_check_settings.py").read_text(encoding="utf-8")
        drive = (APP / "AppDriveSettings.swift").read_text(encoding="utf-8")
        for op in set(re.findall(r'd\.ask\("(settings[a-z]*)"', src)):
            self.assertIn('case "%s"' % op, drive, op)
        for do in set(re.findall(r'do="([a-z]+)"', src)):
            if do in ("open", "close", "section", "size", "key", "type", "set", "fold"):
                self.assertIn('case "%s"' % do, drive, do)

    def test_each_control_a_case_sets_through_is_one_the_window_draws(self):
        """A menu or a field a case sets is set through the control itself (the pop-up button or the text field with that identifier), so it must be one the views draw by that
        id; the drive never calls the model's own method for it."""
        src = (REPO / "tools" / "app_check_settings.py").read_text(encoding="utf-8")
        views = (APP / "AppSettingsViews.swift").read_text(encoding="utf-8")
        drive = (APP / "AppDriveSettings.swift").read_text(encoding="utf-8")
        self.assertNotIn("settingsSet", drive)
        self.assertNotIn("m.setDesk", drive)
        for call, name in re.findall(r'\b(pick|typed)\(d, "([a-z0-9-]+)"', src):
            ident = name
            drawn = ('id: "%s"' % ident) in views or ('id: "ch-\\(c)-%s"' % ident.split("-")[-1]) in views or any(
                ('id: "%s' % pre) in views for pre in ("mem-\\(kind)-", "zone-color-", "zone-icon-", "graph-color-", "ch-\\(c)-", "mem-wiki-", "mem-pin-", "remote-name-")
                if ident.startswith(pre.split("\\")[0]))
            self.assertTrue(drawn, "%s(%s)" % (call, ident))

    def test_each_fold_a_case_presses_is_one_the_window_draws_with_a_control_of_its_own(self):
        """M6: a fold is opened by a press on its own button (`set-fold-<id>`), never set through the model."""
        src = (REPO / "tools" / "app_check_settings.py").read_text(encoding="utf-8")
        views = (APP / "AppSettingsViews.swift").read_text(encoding="utf-8")
        drive = (APP / "AppDriveSettings.swift").read_text(encoding="utf-8")
        self.assertNotIn('do="fold"', src)
        self.assertIn('.accessibilityIdentifier("set-fold-" + id)', views)
        for name in re.findall(r'\bfold\(d, "([a-z0-9-]+)"', src):
            self.assertTrue(('Fold(m, "%s"' % name) in views or ('Fold(m, "%s-" + ' % name.rsplit("-", 1)[0]) in views, name)      # reach-g1 is drawn as "reach-" + the grant's id
        self.assertIn('case "becomekey"', drive)

    def test_a_case_that_presses_does_not_set_the_model(self):
        """M6: `settingsact set` goes through the accessibility tree or the control's own action."""
        drive = (APP / "AppDriveSettings.swift").read_text(encoding="utf-8")
        self.assertIn("pop.selectItem(withTitle: title)", drive)
        self.assertIn("NSApp.sendAction(action, to: pop.target, from: pop)", drive)
        self.assertIn("editor.insertText(typed", drive)


class TestTheApp(unittest.TestCase):
    def read(self, name):
        return (APP / name).read_text(encoding="utf-8")

    def test_the_window_files_are_in_sources(self):
        sources = self.read("sources.txt").split()
        for name in ("AppSettings.swift", "AppSettingsViews.swift", "AppDriveSettings.swift"):
            self.assertIn(name, sources)

    def test_the_helper_is_asked_for_the_settings_document(self):
        live = self.read("AppLive.swift")
        self.assertRegex(live, r'let liveDraws = \[[^\]]*"context", "settings", "status"')
        self.assertIn('nativeSettings.document(doc)', live)

    def test_a_control_sends_through_the_one_owner_of_what_is_in_flight(self):
        model = self.read("AppSettings.swift")
        self.assertIn("workActions.act(request", model)
        for name in ("AppSettings.swift", "AppSettingsViews.swift"):
            text = self.read(name)
            self.assertNotIn("page_action", re.sub(r"//.*", "", text), name)
            self.assertNotIn("Process(", text, name)

    def test_a_refusal_that_left_saves_waiting_asks_for_the_document_once_the_queue_is_empty(self):          # L9
        text = (APP / "AppSettings.swift").read_text(encoding="utf-8")
        settle = text.split("func settle(", 1)[1].split("func abandon()", 1)[0]
        self.assertIn("if !waiting.isEmpty { rereadAtIdle = true }", settle)
        self.assertIn("if rereadAtIdle { rereadAtIdle = false; idle() }", settle)
        self.assertIn("model.idle = { [weak self] in self?.reread() }", text)

    def test_a_request_with_no_reply_is_given_up_after_the_slowest_commit_and_the_next_leaves(self):
        """N1: a save the helper never answers must not stop every later one. The limit is past the helper's commit timeout, and giving up sends the next waiting request or shows the latest document."""
        sys.path.insert(0, str(REPO / "extras" / "status"))
        import page_action
        model = self.read("AppSettings.swift")
        limit = float(re.search(r"static let flightLimit: TimeInterval = (\d+)", model).group(1))
        self.assertGreater(limit, page_action.BEFORE_CLOCK["COMMIT_TIMEOUT"])
        body = re.search(r"func unstick\(\) \{(.*?)\n\t\}", model, re.S).group(1)
        self.assertIn("fly(waiting.removeFirst())", body)
        self.assertIn("doc = l", body)
        enqueue = re.search(r"func enqueue\(.*?\n\t\}", model, re.S).group(0)
        self.assertIn("unstick()", enqueue)
        self.assertNotIn("flying = nil", enqueue)
        self.assertRegex(model, r"model\.unstick\(\); if model\.busy")

    def test_the_extras_help_says_where_working_comes_from_for_every_row(self):
        # N3 (0.98.0 confirmation): the Mac app, cmux and a job's plist say Working from files on this Mac, with no check kept; the help said only the check
        rows = self.read("AppSettings.swift").split("struct ExtrasRows", 1)[1].split("ForEach(", 1)[0]
        self.assertIn("Working is what the files on this Mac and the last check show.", rows)
        self.assertNotIn("Working is what the last check found", rows)

    def test_the_scratch_app_never_registers_a_login_item(self):
        prefs = self.read("AppPreferences.swift")
        self.assertIn('request["login"] as? Bool, driving', prefs)


class TestNoLeftovers(unittest.TestCase):
    def test_no_backup_file_is_in_the_repository(self):
        """L7: a `.bak` left by an edit (tests/test_app_snapshot.py.bak was one) would go out in garrick.zip."""
        found = []
        for root, dirs, files in __import__("os").walk(REPO):
            dirs[:] = [d for d in dirs if d not in (".git", "node_modules", "__pycache__")]
            found += [str(Path(root, f).relative_to(REPO)) for f in files if f.endswith((".bak", ".orig", ".rej"))]
        self.assertEqual([], found)


class TestTheDocs(unittest.TestCase):
    def test_the_page_says_the_app_draws_settings(self):
        text = (REPO / "docs" / "app" / "settings.md").read_text(encoding="utf-8")
        self.assertIn("Settings window", text)


if __name__ == "__main__":
    unittest.main()


# The design fixes of 0.93.1 (#842, #844 and the design gate): what an app case cannot measure, held in the source. Each pin is (file, text it holds); `missing_in(ref)` below reads the same list
# against an older tree, to show each pin fails there.
DESIGN_PINS = [
    # 0.104.0, the design notes of 0.103.0: an unreadable settings file's box is grey, and the new-chat advice has one phrasing
    ("AppSettingsViews.swift", "greyed: m.relatedUnreadable"),
    ("AppSettingsViews.swift", "greyed && disabled ? Color.gray.opacity(0.35)"),
    ("AppSettingsViews.swift", '"A zone is off until you turn it on here, open or walled."'),
    # remote access: the pill above the button, and the button's words never cut
    ("AppSettingsViews.swift", 'SRow("remote-missing", "Remote access", hint: "Not installed. Your assistant can add it.", tall: true) {\n\t\t\t\t\tVStack(alignment: .leading, spacing: 6)'),
    ("AppSettingsViews.swift", 'Act(id: "remote-add", title: "Ask my assistant to add it", whole: true)'),
    ("AppSettingsViews.swift", ".lineLimit(whole ? 1 : nil).fixedSize(horizontal: whole, vertical: false)"),
    # walls: Walled in the light theme's dark green and the dark theme's light green (--good)
    ("AppSettingsViews.swift", "foregroundColor(walled ? PageMeasure.walled : PageMeasure.muted)"),
    ("AppSettingsViews.swift", "a.bestMatch(from: [.aqua, .darkAqua]) == .darkAqua ? NSColor(red: 0.435, green: 0.812, blue: 0.541, alpha: 1)"),
    # opening work: the ring of a disabled radio in the muted ink, the disabled pop-up's choice in the muted ink
    ("AppSettingsViews.swift", "on ? Color.accentColor : disabled ? PageMeasure.muted : Color(NSColor.tertiaryLabelColor)"),
    ("AppSettingsViews.swift", "item.attributedTitle = disabled && item === p.selectedItem"),
    # the small ones
    ("AppSettingsViews.swift", ".padding(.horizontal, SettingsMeasure.sectionX).padding(.vertical, 8).frame(maxWidth: .infinity, alignment: .leading)\n\t\t\t\t\t.accessibilityIdentifier(\"set-foot\")"),
    ("AppSettingsViews.swift", 'Act(id: "mem-full-" + w, title: "Full list")'),
    ("AppSettingsViews.swift", 'Act(id: "mem-review", title: n == 1 ? "Review it" : "Review them", whole: true)'),
    ("AppSettingsViews.swift", 'Text("Tell me when").font(PageMeasure.font(PageMeasure.meta, .semibold)).foregroundColor(.primary)'),
    ("AppSettingsViews.swift", "symbol: look?.symbol, slot: true)"),
    ("AppSettingsViews.swift", "image.isTemplate = !coloured"),
    ("AppTodo.swift", 'accessibilityIdentifier("todo-group-" + name)'),
    # K2: an empty shortcut field says the same in the Ask section as elsewhere, and the field has one ring of its own
    ("AppSettingsViews.swift", 'name: "Ask box shortcut", current: { m.appStr("askhotkey") }, recording:'),
    ("AppSettingsViews.swift", "f.focusRingType = .none"),
]


class TestTheDesignFixes(unittest.TestCase):
    def test_each_design_pin_is_in_the_source(self):
        text = {}
        for name, pin in DESIGN_PINS:
            text.setdefault(name, (APP / name).read_text(encoding="utf-8"))
            self.assertIn(pin, text[name], "%s no longer holds: %s" % (name, pin[:80]))


def missing_in(ref: str) -> list:
    """The pins an older tree (a tag or a commit) does not hold: all of them are expected to be missing from the tree before the work."""
    import subprocess
    out = []
    cache = {}
    for name, pin in DESIGN_PINS:
        if name not in cache:
            cache[name] = subprocess.run(["git", "show", "%s:extras/status/app/%s" % (ref, name)], cwd=REPO, capture_output=True, text=True).stdout
        if pin not in cache[name]:
            out.append(pin[:70])
    return out


# #849: the remote access section's three text faults, held in the source; `missing_in(ref)` style as above.
REMOTE_TEXT_PINS = [
    ("AppSettingsViews.swift", '"Your address must lead to the service on this computer. Your assistant can say how to set that up."'),
    ("AppSettingsViews.swift", '.accessibilityIdentifier("set-remote-step-note-" + key)'),
    ("AppSettingsViews.swift", 'Text(note).font(PageMeasure.font(PageMeasure.meta)).foregroundColor(done || key == "service" ? StInk.critical : PageMeasure.soft).fixedSize(horizontal: false, vertical: true)'),
]


class TestTheRemoteText(unittest.TestCase):
    def test_each_pin_is_in_the_source_and_the_old_wording_is_not(self):
        text = (APP / "AppSettingsViews.swift").read_text(encoding="utf-8")
        for name, pin in REMOTE_TEXT_PINS:
            self.assertIn(pin, text, pin[:80])
        self.assertNotIn('v["port"]', text)                             # no port on the page (#1072), so none is grouped by the region
        self.assertNotIn('on port \\((v["port"]', text)                 # a number in a Text takes the region's grouping
        self.assertNotIn('(s["note"] as? String).map { " " + $0 }', text)    # the note was joined to its step with a space

    def test_the_remote_case_is_registered_once(self):
        import app_check_settings as cases
        names = [n for n, _ in cases.CASES if "update note, the port and the no-sign-in message" in n]
        self.assertEqual(1, len(names))
