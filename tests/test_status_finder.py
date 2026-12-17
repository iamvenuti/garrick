"""Garrick.app's Finder right-click menu (#346) and the signature that keeps its
Accessibility grant (#361): extras/status/app/.

The link rules live in GarrickShared.swift, which the app and the extension both
compile, so a test compiles that file alone and asks it. The build is tested into
a scratch folder with make-app.sh --scratch, with stubs for tccutil and pluginkit
on the PATH: no test reads or changes this Mac's installed app, its permissions
or its extension election.

    python3 -m unittest test_status_finder
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import os
import plistlib
import pwd
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path
from urllib.parse import quote

import app_source

sys.dont_write_bytecode = True

REPO = Path(__file__).resolve().parent.parent
APP = REPO / "extras" / "status" / "app"
SWIFT = shutil.which("swiftc") if sys.platform == "darwin" else None

HARNESS = r"""
import Foundation
let a = CommandLine.arguments
switch a[1] {
case "openable": print(GarrickLink.openable(a[3], workspace: a[2])?.path ?? "nil")
case "parse":
    if let r = GarrickLink.parse(URL(string: a[3])!, token: a[2]) { print(r.app + "|" + r.folder) } else { print("nil") }
case "url": print(GarrickLink.url(app: a[2], folder: a[3], token: a[4])?.absoluteString ?? "nil")
case "phrase": print(GarrickLink.phrase(for: URL(fileURLWithPath: a[2], isDirectory: true)))
case "same": print(GarrickLink.sameToken(a[2], a[3]))
case "target": print(GarrickLink.target(a[3], workspace: a[2])?.path ?? "nil")
case "targets": print(GarrickLink.targets(Array(a[3...]), workspace: a[2], most: 5).map { $0.path }.joined(separator: "|"))
case "title": print(GarrickLink.title(opener: a[2], targets: a[3...].map { URL(fileURLWithPath: $0, isDirectory: true) }))
default: print("?")
}
"""


@unittest.skipUnless(SWIFT, "needs macOS with the Swift compiler")
class TestLinkRules(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp()).resolve()
        (cls.tmp / "main.swift").write_text(HARNESS)
        cls.exe = cls.tmp / "harness"
        subprocess.run([SWIFT, "-Onone", "-o", str(cls.exe), str(cls.tmp / "main.swift"), str(APP / "GarrickShared.swift")],
                       check=True, capture_output=True)
        ws = cls.ws = cls.tmp / "ws"
        mk = lambda rel, note=None: ((ws / rel).mkdir(parents=True, exist_ok=True),
                                     note and (ws / rel / (note + ".md")).write_text("---\n---\n"))
        mk("Zones/Work/Acme Corp", "Acme Corp")
        mk("Zones/Work/Acme Corp/Threads/Pricing", "Pricing")
        mk("Zones/Work/Acme Corp/Threads/Pricing/Sources")
        mk("Zones/Work/Acme Corp/Threads/Pricing/Drafts/old/deep")
        mk("Zones/Work/Acme Corp/Sources/Threads/X", "X")     # Sources/Threads/X is no thread: it opens the project
        mk("Zones/Work/Acme Corp/Deliverables/2026")
        mk("Zones/Work/Acme Corp/.hidden/in")
        mk("Zones/Work/Acme Corp/Sources/Bad\nName")
        mk("Zones/Work/Inbox/sub")
        mk("Zones/Work/Empty/sub")
        mk("Zones/Work/Acme Corp/Sources")
        mk("Zones/Work/Acme Corp/Deliverables")
        mk("Zones/Work/Inbox", "Inbox")                       # a note by the folder's name does not make it a project
        mk("Zones/Work/Birch & Co", "Birch & Co")
        mk("Zones/Work/Sources/Threads/X", "X")                # a thread under a folder that is not a project
        mk("Zones/Work/Sources", "Sources")
        mk("Zones/Work/Inbox/Threads/X", "X")
        mk("Zones/Work/NoHub/Threads/X", "X")                  # a project folder without its hub note
        mk("Zones/Work/DirHub/DirHub.md/Threads/X", "X")       # a hub that is a folder
        mk("Zones/Work/DirHub/Threads/X", "X")
        mk("Zones/Work/DirNote/DirNote.md")                    # a note that is a folder
        mk("Zones/Work/Acme Corp/Threads/Dir/Dir.md")
        mk("Zones/Work/Bad\nName", "Bad\nName")               # a name with a newline would become prompt text
        mk("Zones/Work/Acme Corp/Threads/Tab\tX", "Tab\tX")
        mk("Zones/Work/Sep\u2028Name", "Sep\u2028Name")
        mk("Zones/Work/Empty")                                # no hub note
        mk("Zones/Work/Acme Corp/Threads/NoNote")             # no thread note
        mk("Zones/Work/.shared/Acme Corp", "Acme Corp")
        mk("Wikis/Meetings", "Meetings")
        mk("Wikis/Meetings/x", "x")
        mk("Elsewhere/Jo", "Jo")                              # in the workspace, outside Zones/
        (cls.tmp / "out" / "Theo").mkdir(parents=True)        # outside the workspace
        (cls.tmp / "out" / "Theo" / "Theo.md").write_text("x")
        (ws / "Zones" / "Work" / "Leak").symlink_to(cls.tmp / "out" / "Theo")
        (ws / "Zones" / "Work" / "Alias").symlink_to(ws / "Zones" / "Work" / "Acme Corp")
        (ws / "Zones" / "Work" / "Acme Corp" / "Threads" / "Back").symlink_to(ws / "Elsewhere" / "Jo")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def run_h(self, *args):
        return subprocess.run([str(self.exe), *args], capture_output=True, text=True, check=True).stdout.strip()

    def openable(self, rel):
        path = rel if rel.startswith("/") else str(self.ws / rel)
        return self.run_h("openable", str(self.ws), path)

    def test_a_project_and_a_thread_are_accepted(self):
        self.assertEqual(str(self.ws / "Zones/Work/Acme Corp"), self.openable("Zones/Work/Acme Corp"))
        self.assertEqual(str(self.ws / "Zones/Work/Birch & Co"), self.openable("Zones/Work/Birch & Co"))
        self.assertEqual(str(self.ws / "Zones/Work/Acme Corp/Threads/Pricing"), self.openable("Zones/Work/Acme Corp/Threads/Pricing/"))

    def test_everything_else_is_refused(self):
        for rel in ("Zones/Work/Acme Corp/Sources", "Zones/Work/Acme Corp/Deliverables", "Zones/Work/Acme Corp/Threads",
                    "Zones/Work/Acme Corp/Threads/Pricing/Sources", "Zones/Work/Inbox", "Zones/Work", "Zones", ".",
                    "Wikis/Meetings", "Wikis/Meetings/x", "Elsewhere/Jo", "Zones/Work/Empty",
                    "Zones/Work/Acme Corp/Threads/NoNote", "Zones/Work/Nothing", "Zones/Work/.shared/Acme Corp",
                    "Zones/Work/Acme Corp/Acme Corp.md"):
            self.assertEqual("nil", self.openable(rel), rel)
        self.assertEqual("nil", self.run_h("openable", str(self.ws), ""))

    def test_a_thread_needs_a_real_project_and_real_notes(self):
        for rel in ("Zones/Work/Sources/Threads/X", "Zones/Work/Inbox/Threads/X", "Zones/Work/NoHub/Threads/X",
                    "Zones/Work/DirHub/Threads/X", "Zones/Work/DirNote", "Zones/Work/Acme Corp/Threads/Dir"):
            self.assertEqual("nil", self.openable(rel), rel)

    def test_a_name_with_a_control_character_is_refused(self):
        for rel in ("Zones/Work/Bad\nName", "Zones/Work/Acme Corp/Threads/Tab\tX", "Zones/Work/Sep\u2028Name"):
            self.assertEqual("nil", self.openable(rel), repr(rel))

    def test_a_folder_outside_the_workspace_is_refused(self):
        self.assertEqual("nil", self.openable(str(self.tmp / "out" / "Theo")))
        self.assertEqual("nil", self.openable("/tmp"))

    def test_a_symlink_out_of_the_workspace_is_refused(self):
        self.assertEqual("nil", self.openable("Zones/Work/Leak"))
        self.assertEqual("nil", self.openable("Zones/Work/Acme Corp/Threads/Back"))

    def test_a_symlink_inside_resolves_to_what_it_names(self):
        self.assertEqual(str(self.ws / "Zones/Work/Acme Corp"), self.openable("Zones/Work/Alias"))

    def test_dot_dot_cannot_climb_out(self):
        self.assertEqual("nil", self.openable("Zones/Work/Acme Corp/../../../Elsewhere/Jo"))
        self.assertEqual("nil", self.openable("Zones/Work/Acme Corp/Threads/Pricing/../../Sources"))
        self.assertEqual("nil", self.openable(str(self.ws / "Zones" / ".." / ".." / "out" / "Theo")))
        self.assertEqual(str(self.ws / "Zones/Work/Acme Corp"), self.openable("Zones/Work/Acme Corp/Sources/.."))

    def test_the_workspace_may_itself_be_reached_through_a_symlink(self):
        link = self.tmp / "link"
        link.symlink_to(self.ws)
        self.assertEqual(str(self.ws / "Zones/Work/Acme Corp"),
                         self.run_h("openable", str(link), str(link / "Zones/Work/Acme Corp")))

    def test_the_link_without_the_token_says_nothing(self):
        good = self.run_h("url", "cmux", str(self.ws / "Zones/Work/Acme Corp"), "abc123")
        self.assertEqual("cmux|" + str(self.ws / "Zones/Work/Acme Corp"), self.run_h("parse", "abc123", good))
        self.assertEqual("nil", self.run_h("parse", "abc124", good))                              # wrong token
        self.assertEqual("nil", self.run_h("parse", "abc12", good))
        self.assertEqual("nil", self.run_h("parse", "abc1234", good))
        self.assertEqual("nil", self.run_h("parse", "", "garrick://open?app=cmux&folder=%2Ftmp&t="))
        self.assertEqual("nil", self.run_h("parse", "abc123", "garrick://open?app=cmux&folder=%2Ftmp"))  # no token
        self.assertEqual("nil", self.run_h("parse", "abc123", "garrick://open?app=cmux&folder=%2Ftmp&t=abc123&t=abc123"))
        self.assertEqual("nil", self.run_h("parse", "abc123", "garrick://open?app=finder&folder=%2Ftmp&t=abc123"))
        self.assertEqual("nil", self.run_h("parse", "abc123", "garrick://run?app=cmux&folder=%2Ftmp&t=abc123"))
        self.assertEqual("nil", self.run_h("parse", "abc123", "other://open?app=cmux&folder=%2Ftmp&t=abc123"))

    def test_a_path_with_an_ampersand_a_plus_and_a_space_survives_the_link(self):
        folder = "/w/Zones/Work/Birch & Co+Theo/Threads/Jo's one"
        link = self.run_h("url", "claude", folder, "tok")
        self.assertNotIn(" ", link)
        self.assertEqual(1, link.count("&t="))
        self.assertEqual("claude|" + folder, self.run_h("parse", "tok", link))

    def test_the_phrase_names_the_project_of_a_thread(self):
        self.assertEqual("open Acme Corp, Pricing", self.run_h("phrase", str(self.ws / "Zones/Work/Acme Corp/Threads/Pricing")))
        self.assertEqual("open Acme Corp", self.run_h("phrase", str(self.ws / "Zones/Work/Acme Corp")))
        self.assertEqual("open Birch & Co", self.run_h("phrase", str(self.ws / "Zones/Work/Birch & Co")))

    def target(self, rel):
        path = rel if rel.startswith("/") else str(self.ws / rel)
        return self.run_h("target", str(self.ws), path)

    def test_a_folder_inside_a_thread_opens_the_thread(self):
        """#861: walk up from the folder to the first thread or project, by the one rule openable() holds."""
        pricing = str(self.ws / "Zones/Work/Acme Corp/Threads/Pricing")
        for rel in ("Zones/Work/Acme Corp/Threads/Pricing", "Zones/Work/Acme Corp/Threads/Pricing/Sources",
                    "Zones/Work/Acme Corp/Threads/Pricing/Drafts/old/deep"):
            self.assertEqual(pricing, self.target(rel), rel)

    def test_a_folder_in_a_project_but_in_no_thread_opens_the_project(self):
        acme = str(self.ws / "Zones/Work/Acme Corp")
        for rel in ("Zones/Work/Acme Corp", "Zones/Work/Acme Corp/Sources", "Zones/Work/Acme Corp/Deliverables/2026",
                    "Zones/Work/Acme Corp/Threads", "Zones/Work/Acme Corp/Sources/Threads/X",
                    "Zones/Work/Acme Corp/Threads/NoNote", "Zones/Work/Acme Corp/Threads/Dir"):
            self.assertEqual(acme, self.target(rel), rel)

    def test_outside_projects_the_walk_finds_nothing(self):
        for rel in ("Zones/Work", "Zones", ".", "Zones/Work/Inbox", "Zones/Work/Inbox/sub", "Zones/Work/Empty/sub",
                    "Zones/Work/Sources/Threads/X", "Zones/Work/.shared/Acme Corp", "Wikis/Meetings/x", "Elsewhere/Jo",
                    "Zones/Work/Leak", "Zones/Work/Acme Corp/Threads/Back", "Zones/Work/Acme Corp/Acme Corp.md"):
            self.assertEqual("nil", self.target(rel), rel)
        self.assertEqual("nil", self.target(str(self.tmp / "out" / "Theo")))
        self.assertEqual("nil", self.run_h("target", str(self.ws), ""))

    def test_a_hidden_folder_or_a_bad_name_on_the_way_is_refused(self):
        for rel in ("Zones/Work/Acme Corp/.hidden", "Zones/Work/Acme Corp/.hidden/in", "Zones/Work/Acme Corp/Sources/Bad\nName"):
            self.assertEqual("nil", self.target(rel), repr(rel))

    def test_a_symlink_or_dot_dot_is_walked_from_where_it_leads(self):
        self.assertEqual(str(self.ws / "Zones/Work/Acme Corp"), self.target("Zones/Work/Alias"))
        self.assertEqual("nil", self.target("Zones/Work/Acme Corp/Sources/../../../../Elsewhere/Jo"))

    def test_several_folders_each_resolved_a_target_once_five_at_most(self):
        ws = self.ws
        p = lambda rel: str(ws / rel)
        got = self.run_h("targets", str(ws), p("Zones/Work/Acme Corp/Threads/Pricing/Sources"), p("Zones/Work/Acme Corp/Sources"),
                         p("Zones/Work/Acme Corp/Threads/Pricing"), p("Zones/Work/Birch & Co"))
        self.assertEqual([p("Zones/Work/Acme Corp/Threads/Pricing"), p("Zones/Work/Acme Corp"), p("Zones/Work/Birch & Co")], got.split("|"))
        self.assertEqual("", self.run_h("targets", str(ws), p("Zones/Work/Acme Corp"), p("Zones/Work/Inbox")))   # one outside: none
        six = [p("Zones/Work/Acme Corp/Sources")] * 6
        self.assertEqual("", self.run_h("targets", str(ws), *six))                                             # more than five: none
        self.assertEqual(p("Zones/Work/Acme Corp"), self.run_h("targets", str(ws), *six[:5]))

    def test_the_item_names_its_target(self):
        pricing = str(self.ws / "Zones/Work/Acme Corp/Threads/Pricing")
        self.assertEqual("Open Pricing in Claude", self.run_h("title", "claude", pricing))
        self.assertEqual("Open Acme Corp in cmux", self.run_h("title", "cmux", str(self.ws / "Zones/Work/Acme Corp")))
        self.assertEqual("Open Pricing in Codex", self.run_h("title", "codex", pricing))
        self.assertEqual("Open in Claude", self.run_h("title", "claude", pricing, str(self.ws / "Zones/Work/Birch & Co")))   # several: no one name

    def test_tokens_compare_whole(self):
        self.assertEqual("true", self.run_h("same", "abc", "abc"))
        self.assertEqual("false", self.run_h("same", "abc", "abd"))
        self.assertEqual("false", self.run_h("same", "", ""))

# S2 (0.97.0): every make-app.sh build in this module shares one build cache, so the first build is a real compile
# and the others copy its two binaries; every later step (Info.plist, token, signing, the Finder steps) runs each time.
_CACHE_SAVED = None


def setUpModule():
    global _CACHE_SAVED
    _CACHE_SAVED = os.environ.get("GARRICK_SWIFT_CACHE")
    os.environ["GARRICK_SWIFT_CACHE"] = tempfile.mkdtemp(prefix="garrick-swift-cache-")


def tearDownModule():
    shutil.rmtree(os.environ.pop("GARRICK_SWIFT_CACHE"), ignore_errors=True)
    if _CACHE_SAVED is not None:
        os.environ["GARRICK_SWIFT_CACHE"] = _CACHE_SAVED


def build_app(dest, home, extra_env=None, *flags):
    """make-app.sh into a scratch folder, in a home of its own, with tccutil, pluginkit and lsregister
    stubs that only write down that they were called. Returns the log of those calls."""
    home = Path(home)
    stubs = home / "stubs"
    stubs.mkdir(exist_ok=True)
    log = home / "calls.log"
    for name in ("tccutil", "pluginkit"):
        stub = stubs / name
        stub.write_text('#!/bin/sh\necho "%s $*" >> "%s"\n[ "$1" = "-m" ] && [ -n "$STUB_ENABLED" ] && echo "+    local.garrick.status.finder(1.0)"\n[ "$1" = "-m" ] && [ -n "$STUB_ELECTION" ] && echo "$STUB_ELECTION    local.garrick.status.finder(1.0)"\nexit 0\n' % (name, log))
        stub.chmod(0o755)
    ws = home / "ws"
    (ws / "Zones").mkdir(parents=True, exist_ok=True)
    (ws / "System").mkdir(exist_ok=True)
    (ws / "System" / "rules.md").write_text("x")
    env = dict(os.environ, HOME=str(home), PATH=str(stubs) + os.pathsep + os.environ["PATH"], GARRICK_SWIFT_OPT="-Onone",
               GARRICK_LSREGISTER=str(stubs / "lsregister"), GARRICK_WORKSPACE=str(ws))
    (stubs / "lsregister").write_text('#!/bin/sh\necho "lsregister $*" >> "%s"\n' % log)
    (stubs / "lsregister").chmod(0o755)
    env.update(extra_env or {})
    done = subprocess.run(["bash", str(APP / "make-app.sh"), "--dest", str(dest), *flags], env=env, capture_output=True, text=True, timeout=600)
    return done, (log.read_text() if log.exists() else "")


def plist(path):
    with open(path, "rb") as f:
        return plistlib.load(f)


@unittest.skipUnless(SWIFT, "needs macOS with the Swift compiler")
class TestScratchBuild(unittest.TestCase):
    """make-app.sh --scratch builds the app and its Finder extension into a folder and
    touches nothing else: not the installed app, the permissions, the extension list or Launch Services."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp()).resolve()
        cls.dest = cls.tmp / "out"
        cls.done, cls.calls = build_app(cls.dest, cls.tmp, None, "--scratch")
        cls.app = cls.dest / "Garrick.app"
        cls.appex = cls.app / "Contents" / "PlugIns" / "GarrickFinder.appex"

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_it_built(self):
        self.assertEqual(0, self.done.returncode, self.done.stderr)
        self.assertEqual(str(self.app), self.done.stdout.strip())
        self.assertTrue(self.appex.is_dir())

    def test_the_app_and_the_extension_verify(self):
        done = subprocess.run(["codesign", "--verify", "--deep", "--strict", str(self.app)], capture_output=True, text=True)
        self.assertEqual(0, done.returncode, done.stderr)

    def test_each_is_signed_with_a_requirement_that_does_not_change(self):
        def requirement(path):
            done = subprocess.run(["codesign", "-d", "-r-", str(path)], capture_output=True, text=True)
            return re.search(r"designated => (.*)", done.stdout + done.stderr).group(1)
        self.assertEqual('identifier "local.garrick.status.scratch"', requirement(self.app))     # not the installed app's
        self.assertEqual('identifier "local.garrick.status.finder.scratch"', requirement(self.appex))

    def test_the_extension_carries_the_app_icon_for_its_menu_item(self):
        icon = self.appex / "Contents" / "Resources" / "AppIcon.icns"
        self.assertEqual((self.app / "Contents" / "Resources" / "AppIcon.icns").read_bytes(), icon.read_bytes())
        self.assertIn('Bundle.main.image(forResource: "AppIcon")', (APP / "GarrickFinder.swift").read_text())

    def test_the_extension_has_the_sandbox_and_nothing_else(self):
        out = subprocess.run(["codesign", "-d", "--entitlements", "-", "--xml", str(self.appex)], capture_output=True).stdout
        self.assertEqual({"com.apple.security.app-sandbox": True}, plistlib.loads(out[out.index(b"<?xml"):]))

    def test_the_app_registers_the_link_and_both_hold_the_same_token(self):
        app, ext = plist(self.app / "Contents" / "Info.plist"), plist(self.appex / "Contents" / "Info.plist")
        self.assertEqual([{"CFBundleURLName": "Garrick link", "CFBundleURLSchemes": ["garrick"]}], app["CFBundleURLTypes"])
        self.assertRegex(app["GarrickLinkToken"], r"^[0-9a-f]{32}$")
        self.assertEqual(app["GarrickLinkToken"], ext["GarrickLinkToken"])
        self.assertEqual(app["GarrickFinderState"], ext["GarrickFinderState"])
        self.assertEqual(str(self.dest / ".finder-state"), app["GarrickFinderState"])    # a scratch build keeps its own
        self.assertEqual(app["GarrickWorkspace"], ext["GarrickWorkspace"])
        self.assertEqual({"NSExtensionPointIdentifier": "com.apple.FinderSync", "NSExtensionPrincipalClass": "GarrickFinder.GarrickFinder"},
                         ext["NSExtension"])
        self.assertEqual("XPC!", ext["CFBundlePackageType"])
        self.assertEqual("local.garrick.status.scratch", app["CFBundleIdentifier"])      # its own defaults, beside the installed app
        self.assertEqual("local.garrick.status.finder.scratch", app["GarrickFinderId"])
        self.assertEqual("local.garrick.status.finder.scratch", ext["CFBundleIdentifier"])

    def test_every_build_has_a_token_of_its_own(self):
        other = self.tmp / "again"
        done, _ = build_app(other, self.tmp, None, "--scratch")
        self.assertEqual(0, done.returncode, done.stderr)
        self.assertNotEqual(plist(self.app / "Contents" / "Info.plist")["GarrickLinkToken"],
                            plist(other / "Garrick.app" / "Contents" / "Info.plist")["GarrickLinkToken"])

    def test_nothing_outside_the_folder_was_touched(self):
        self.assertEqual("", self.calls)                                  # no tccutil, no pluginkit, no lsregister
        self.assertFalse((self.tmp / "Library" / "Application Support" / "Garrick").exists())


@unittest.skipUnless(SWIFT, "needs macOS with the Swift compiler")
class TestInstallBuild(unittest.TestCase):
    """A build that is not --scratch is an install: it makes the extension known to macOS, switches it
    off and on only for a user who had it on, and resets Accessibility once, only when it replaces an
    app signed the old way. All of it against stubs in a home of its own."""

    def test_the_install_steps(self):
        with tempfile.TemporaryDirectory() as t:
            tmp = Path(t).resolve()
            dest, log = tmp / "Applications", tmp / "calls.log"
            appex = dest / "Garrick.app" / "Contents" / "PlugIns" / "GarrickFinder.appex"

            done, calls = build_app(dest, tmp)                    # first build: nothing there, the extension is switched on (#860)
            self.assertEqual(0, done.returncode, done.stderr)
            self.assertEqual(["pluginkit -m -i local.garrick.status.finder", "lsregister -f %s" % (dest / "Garrick.app"),
                              "pluginkit -a %s" % appex, "pluginkit -e use -i local.garrick.status.finder"], calls.splitlines())

            log.unlink()
            done, calls = build_app(dest, tmp, {"STUB_ENABLED": "1"})      # the user had it on: off and on again
            self.assertEqual(0, done.returncode, done.stderr)
            self.assertEqual(["pluginkit -m -i local.garrick.status.finder", "lsregister -f %s" % (dest / "Garrick.app"),
                              "pluginkit -a %s" % appex, "pluginkit -e ignore -i local.garrick.status.finder",
                              "pluginkit -e use -i local.garrick.status.finder"], calls.splitlines())     # same requirement: no tccutil

            subprocess.run(["codesign", "--force", "--sign", "-", str(dest / "Garrick.app")], check=True, capture_output=True)
            log.unlink()
            done, calls = build_app(dest, tmp)                    # an app signed the old way is replaced
            self.assertEqual(0, done.returncode, done.stderr)
            self.assertEqual(["tccutil reset Accessibility local.garrick.status"], [c for c in calls.splitlines() if c.startswith("tccutil")])
            self.assertEqual(["pluginkit -e use -i local.garrick.status.finder"], [c for c in calls.splitlines() if "-e " in c])
            self.assertIn("Accessibility was reset", done.stderr)

    def test_turned_off_stays_off(self):
        """#860, decision 3: "finder": false in System/garrick-settings.json is the one way to say off. Such a build, and one
        whose settings file does not read, registers the extension and switches nothing on. One the user switched on in
        System Settings all the same is switched off and on, as v0.95.0 did, so Finder runs the new copy."""
        with tempfile.TemporaryDirectory() as t:
            tmp = Path(t).resolve()
            dest, log = tmp / "Applications", tmp / "calls.log"
            appex = dest / "Garrick.app" / "Contents" / "PlugIns" / "GarrickFinder.appex"
            settings = tmp / "ws" / "System" / "garrick-settings.json"
            settings.parent.mkdir(parents=True)
            for text, enabled in (('{"finder": false, "zones": {}}', ""), ("{not json", ""), ('["finder"]', "")):
                with self.subTest(text=text, enabled=enabled):
                    settings.write_text(text)
                    if log.exists():
                        log.unlink()
                    done, calls = build_app(dest, tmp, {"STUB_ENABLED": enabled} if enabled else None)
                    self.assertEqual(0, done.returncode, done.stderr)
                    self.assertEqual(["pluginkit -m -i local.garrick.status.finder", "lsregister -f %s" % (dest / "Garrick.app"),
                                      "pluginkit -a %s" % appex], calls.splitlines())
                    self.assertEqual(text, settings.read_text())          # the build writes nothing in the workspace
            settings.write_text('{"finder": false}')
            log.unlink()
            done, calls = build_app(dest, tmp, {"STUB_ENABLED": "1"})
            self.assertEqual(["pluginkit -e ignore -i local.garrick.status.finder", "pluginkit -e use -i local.garrick.status.finder"],
                             [c for c in calls.splitlines() if "-e " in c])
            settings.write_text('{"finder": true}')
            log.unlink()
            done, calls = build_app(dest, tmp)
            self.assertEqual(["pluginkit -e use -i local.garrick.status.finder"], [c for c in calls.splitlines() if "-e " in c])


    def test_switched_off_in_system_settings_stays_off(self):
        """M2: an extension the person switched off under Login Items & Extensions answers a `-` election. That is an off as
        good as "finder": false: the build registers the extension and switches nothing on, with no marker at all."""
        with tempfile.TemporaryDirectory() as t:
            tmp = Path(t).resolve()
            dest = tmp / "Applications"
            appex = dest / "Garrick.app" / "Contents" / "PlugIns" / "GarrickFinder.appex"
            done, calls = build_app(dest, tmp, {"STUB_ELECTION": "-"})
            self.assertEqual(0, done.returncode, done.stderr)
            self.assertEqual(["pluginkit -m -i local.garrick.status.finder", "lsregister -f %s" % (dest / "Garrick.app"),
                              "pluginkit -a %s" % appex], calls.splitlines())

class TestByFolder(unittest.TestCase):
    """page_action.by_folder, which the desk's open goes through, holds the same rule as the Finder menu."""

    def setUp(self):
        spec = importlib.util.spec_from_file_location("page_action_finder", REPO / "extras" / "status" / "page_action.py")
        self.pa = importlib.util.module_from_spec(spec)
        sys.modules["page_action_finder"] = self.pa
        spec.loader.exec_module(self.pa)
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        z = self.tmp / "Zones" / "Work"
        def mk(rel, note=None):
            (z / rel).mkdir(parents=True)
            if note:
                (z / rel / (note + ".md")).write_text("x")
        mk("Acme Corp", "Acme Corp")
        mk("Acme Corp/Threads/Pricing", "Pricing")
        mk("Sources/Threads/X", "X")
        mk("Inbox/Threads/X", "X")
        mk("NoHub/Threads/X", "X")
        mk("Bad\nName", "Bad\nName")
        mk("Acme Corp/Threads/Tab\tX", "Tab\tX")
        mk("Acme Corp/Threads/NoNote")
        mk("Acme Corp/Threads/DirNote/DirNote.md")

    def folder(self, rel):
        req = {"verb": "open", "folder": str(self.tmp / "Zones" / "Work" / rel)}
        return req, self.pa.by_folder(self.tmp, req)

    def test_a_project_and_a_thread_are_accepted(self):
        req, prompt = self.folder("Acme Corp")
        self.assertEqual((None, "Acme Corp"), (prompt, req["project"]))
        req, prompt = self.folder("Acme Corp/Threads/Pricing")
        self.assertEqual((None, "Pricing"), (prompt, req["thread"]))

    def test_a_thread_of_no_project_a_missing_note_or_a_control_character_is_refused(self):
        for rel in ("Sources/Threads/X", "Inbox/Threads/X", "NoHub/Threads/X", "Bad\nName", "Acme Corp/Threads/Tab\tX",
                    "Acme Corp/Threads/NoNote", "Acme Corp/Threads/DirNote", "Acme Corp/Sources", "Acme Corp/Threads"):
            with self.subTest(rel=rel), self.assertRaises(self.pa.Refused):
                self.folder(rel)


@unittest.skipUnless(SWIFT, "needs macOS with the Swift compiler")
class TestCustomDest(unittest.TestCase):
    """A build into a folder that is not an Applications folder must not act on macOS's lists, which are by identifier."""

    def test_no_reset_and_no_extension_steps(self):
        with tempfile.TemporaryDirectory() as t:
            tmp = Path(t).resolve()
            dest = tmp / "Elsewhere"
            done, calls = build_app(dest, tmp, {"STUB_ENABLED": "1"})
            self.assertEqual(0, done.returncode, done.stderr)
            self.assertEqual(["lsregister -f %s" % (dest / "Garrick.app")], calls.splitlines())
            self.assertIn("is not an Applications folder, so the Accessibility reset and the Finder extension steps are skipped", done.stderr)
            subprocess.run(["codesign", "--force", "--sign", "-", str(dest / "Garrick.app")], check=True, capture_output=True)
            (tmp / "calls.log").unlink()
            done, calls = build_app(dest, tmp, {"STUB_ENABLED": "1"})      # an app signed the old way, replaced here
            self.assertEqual(0, done.returncode, done.stderr)
            self.assertEqual(["lsregister -f %s" % (dest / "Garrick.app")], calls.splitlines())

    def test_the_quit_check_matches_the_start_of_a_command_line(self):
        script = (APP / "make-app.sh").read_text(encoding="utf-8")
        self.assertIn("index($0, p) == 1", script)
        self.assertNotIn("grep -qF \"$DEST", script)


@unittest.skipUnless(SWIFT, "needs macOS with the Swift compiler")
class TestExtensionSignature(unittest.TestCase):
    def test_an_extension_that_does_not_sign_is_not_shipped(self):
        with tempfile.TemporaryDirectory() as t:
            tmp = Path(t).resolve()
            stubs = tmp / "stubs"
            stubs.mkdir()
            (stubs / "codesign").write_text('#!/bin/sh\ncase "$*" in *--entitlements*) exit 1;; esac\nexec /usr/bin/codesign "$@"\n')
            (stubs / "codesign").chmod(0o755)
            done, calls = build_app(tmp / "out", tmp, {"PATH": str(stubs) + os.pathsep + os.environ["PATH"]}, "--scratch")
            self.assertEqual(0, done.returncode, done.stderr)
            self.assertIn("the app has no Finder menu: its signature failed", done.stderr)
            self.assertFalse((tmp / "out" / "Garrick.app" / "Contents" / "PlugIns").exists())
            ok = subprocess.run(["codesign", "--verify", "--deep", "--strict", str(tmp / "out" / "Garrick.app")], capture_output=True)
            self.assertEqual(0, ok.returncode)


@unittest.skipUnless(sys.platform == "darwin" and shutil.which("bash"), "make-app.sh is for macOS")
class TestNoCompiler(unittest.TestCase):
    """#654: the app is the one frontend, so a Mac that cannot build it has no front door. make-app.sh stops at once,
    builds nothing, and its last line says what to install, with no browser named."""

    def test_the_last_line_says_what_to_install(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            stubs = home / "stubs"
            stubs.mkdir()
            xcrun = stubs / "xcrun"                           # the one program that finds a compiler: here none is found
            xcrun.write_text("#!/bin/sh\nexit 1\n")
            xcrun.chmod(0o755)
            ws = home / "ws"
            (ws / "Zones").mkdir(parents=True)
            (ws / "System").mkdir()
            (ws / "System" / "rules.md").write_text("x")
            dest = home / "apps"
            env = dict(os.environ, HOME=str(home), PATH=str(stubs) + os.pathsep + "/usr/bin" + os.pathsep + "/bin",
                       GARRICK_WORKSPACE=str(ws))
            done = subprocess.run(["bash", str(APP / "make-app.sh"), "--dest", str(dest)], env=env,
                                  capture_output=True, text=True, timeout=60)
        self.assertEqual(1, done.returncode)
        last = done.stderr.strip().splitlines()[-1]
        for needle in ("no Swift compiler", "Apple's command line tools", "xcode-select --install"):
            self.assertIn(needle, last)
        for gone in ("browser", "status.html", "Safari", "Chrome"):
            self.assertNotIn(gone, done.stdout + done.stderr)
        self.assertFalse(dest.exists())                       # nothing was built


XCRUN_KEY = """#!/bin/sh
case "$1" in
  --find) exit 0 ;;
  --show-sdk-path) echo "$FAKE_SDK" ;;
  --show-sdk-version) echo "$FAKE_SDK_VERSION" ;;
  --show-sdk-build-version) echo "$FAKE_SDK_BUILD" ;;
  swiftc) [ "$2" = --version ] && echo "$FAKE_SWIFTC_VERSION" ;;
esac
"""


@unittest.skipUnless(sys.platform == "darwin" and shutil.which("bash"), "make-app.sh is for macOS")
class TestBuildCacheKey(unittest.TestCase):
    """S2 (0.97.0): the build cache's key changes with every input that changes the binaries. A key that missed one
    would hand back an old binary. A copy of the app's folder is changed, with a fake xcrun, so no case reads this
    Mac's compiler or SDK, and the repository's files are never touched."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.app = self.tmp / "status" / "app"
        shutil.copytree(APP, self.app)
        (self.tmp / "status" / "status.py").write_text("")
        stubs = self.tmp / "stubs"
        stubs.mkdir()
        (stubs / "xcrun").write_text(XCRUN_KEY)
        (stubs / "xcrun").chmod(0o755)
        (stubs / "sw_vers").write_text('#!/bin/sh\n[ "$1" = -buildVersion ] && echo "$FAKE_OS_BUILD"\n')
        (stubs / "sw_vers").chmod(0o755)
        ws = self.tmp / "ws"
        (ws / "Zones").mkdir(parents=True)
        (ws / "System").mkdir()
        (ws / "System" / "rules.md").write_text("x")
        self.env = {k: v for k, v in os.environ.items() if k not in ("SDKROOT", "GARRICK_SWIFT_OPT", "GARRICK_SWIFT_CACHE")}
        self.env.update(HOME=str(self.tmp), PATH=str(stubs) + os.pathsep + os.environ["PATH"], GARRICK_WORKSPACE=str(ws),
                        FAKE_SDK="/Library/Fake/SDKs/MacOSX26.5.sdk", FAKE_SWIFTC_VERSION="Apple Swift version 6.2 (swiftlang-6.2.0.1)",
                        FAKE_SDK_VERSION="26.5", FAKE_SDK_BUILD="25F70", FAKE_OS_BUILD="27C5042")

    def key(self, **env):
        done = subprocess.run(["bash", str(self.app / "make-app.sh"), "--cache-key", "--dest", str(self.tmp / "out")],
                              env=dict(self.env, **env), capture_output=True, text=True, timeout=60)
        self.assertEqual(0, done.returncode, done.stderr)
        key = done.stdout.strip()
        self.assertRegex(key, r"^[0-9a-f]{64}$")
        self.assertFalse((self.tmp / "out").exists())          # the key alone builds nothing
        return key

    def test_the_same_inputs_give_the_same_key(self):
        self.assertEqual(self.key(), self.key())

    def test_a_changed_source_file_changes_the_key(self):
        before = self.key()
        names = [n.strip() for n in (self.app / "sources.txt").read_text(encoding="utf-8").splitlines() if n.strip()]
        for name in (names[-1], "Garrick.swift", "GarrickShared.swift", "GarrickFinder.swift"):
            with self.subTest(name=name):
                f = self.app / name
                text = f.read_text(encoding="utf-8")
                f.write_text(text + "\n// changed\n", encoding="utf-8")
                self.assertNotEqual(before, self.key())
                f.write_text(text, encoding="utf-8")
                self.assertEqual(before, self.key())

    def test_a_changed_flag_sdk_or_compiler_changes_the_key(self):
        before = self.key()
        self.assertNotEqual(before, self.key(GARRICK_SWIFT_OPT="-Onone"))
        self.assertNotEqual(self.key(GARRICK_SWIFT_OPT="-Onone"), self.key(GARRICK_SWIFT_OPT="-Osize"))
        self.assertNotEqual(before, self.key(FAKE_SWIFTC_VERSION="Apple Swift version 6.3 (swiftlang-6.3.0.1)"))
        self.assertNotEqual(before, self.key(FAKE_SDK="/Library/Fake/SDKs/MacOSX27.2.sdk"))
        self.assertNotEqual(before, self.key(SDKROOT="/Library/Fake/SDKs/MacOSX26.5.sdk"))

    def test_an_sdk_behind_the_same_link_or_another_macos_changes_the_key(self):
        # L4: the default SDK path is a link (MacOSX.sdk), which a tools update points elsewhere; and the host's
        # macOS is in the binary. The SDK's version and build, and macOS's build, are in the key.
        before = self.key()
        self.assertNotEqual(before, self.key(FAKE_SDK_VERSION="27.3"))
        self.assertNotEqual(before, self.key(FAKE_SDK_BUILD="26A101"))
        self.assertNotEqual(before, self.key(FAKE_OS_BUILD="27D10"))

    def test_a_change_to_the_script_or_the_list_changes_the_key(self):
        before = self.key()
        script = self.app / "make-app.sh"
        script.write_text(script.read_text(encoding="utf-8") + "\n# changed\n", encoding="utf-8")
        self.assertNotEqual(before, self.key())

    def test_the_app_cases_pass_the_same_folder_only_when_asked(self):
        sys.path.insert(0, str(REPO / "tools"))
        self.addCleanup(sys.path.remove, str(REPO / "tools"))
        spec = importlib.util.spec_from_file_location("app_check_cache_t", REPO / "tools" / "app_check.py")
        app_check = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(app_check)
        with unittest.mock.patch.dict(os.environ, {}, clear=False), contextlib.redirect_stdout(io.StringIO()):
            os.environ.pop("GARRICK_SWIFT_CACHE", None)
            self.assertEqual(0, app_check.main(["--list"]))
            self.assertNotIn("GARRICK_SWIFT_CACHE", os.environ)              # off by default
            self.assertEqual(0, app_check.main(["--swift-cache", str(self.tmp / "cache"), "--list"]))
            self.assertEqual(str(self.tmp / "cache"), os.environ["GARRICK_SWIFT_CACHE"])

    def check(self, *flags, **env):
        done = subprocess.run(["bash", str(self.app / "make-app.sh"), "--cache-check", "--dest", str(self.tmp / "out"), *flags],
                              env=dict(self.env, **env), capture_output=True, text=True, timeout=60)
        self.assertEqual(0, done.returncode, done.stderr)
        self.assertFalse((self.tmp / "out").exists())
        return done.stdout.strip()

    def test_only_a_scratch_build_or_a_home_of_its_own_takes_the_cache(self):
        # L5: the script is shipped. A build into the account's own home that is not --scratch is a real install,
        # and never takes a binary from a cache, whatever the environment holds.
        cache = str(self.tmp / "cache")
        own = pwd.getpwuid(os.getuid()).pw_dir
        self.assertEqual("off", self.check())
        self.assertEqual("use", self.check(GARRICK_SWIFT_CACHE=cache))                       # a home of its own
        self.assertEqual("use", self.check("--scratch", GARRICK_SWIFT_CACHE=cache, HOME=own))
        self.assertEqual("ignore", self.check(GARRICK_SWIFT_CACHE=cache, HOME=own))
        self.assertEqual("ignore", self.check(GARRICK_SWIFT_CACHE=cache, HOME=own + "/"))

    def test_no_install_or_update_sets_the_cache(self):
        for name in ("install.py", "update.py"):
            self.assertNotIn("GARRICK_SWIFT_CACHE", (REPO / name).read_text(encoding="utf-8"), name)


@unittest.skipUnless(SWIFT, "needs macOS with the Swift compiler")
class TestBuildCacheHit(unittest.TestCase):
    """S2 (0.97.0): a build with the key in the cache copies the binaries and still does every later step: its own
    token, its own Info.plist, a valid signature on the app and the extension."""

    def test_a_hit_is_a_whole_app_with_a_token_of_its_own(self):
        with tempfile.TemporaryDirectory() as t:
            tmp = Path(t).resolve()
            cache = tmp / "cache"
            first, _ = build_app(tmp / "one", tmp, {"GARRICK_SWIFT_CACHE": str(cache)}, "--scratch")
            self.assertEqual(0, first.returncode, first.stderr)
            if "because the newest one cannot build the app's SwiftUI parts" in first.stderr:
                self.assertFalse(cache.exists())            # a fallback build is never stored (make-app.sh)
                self.skipTest("this Mac's newest SDK cannot build SwiftUI (#759), so nothing is stored to hit")
            stored = [p for p in cache.iterdir() if not p.name.startswith(".")]
            self.assertEqual(1, len(stored))
            self.assertEqual(["Garrick", "GarrickFinder"], sorted(p.name for p in stored[0].iterdir()))
            (stored[0] / "marker").write_text("")
            second, _ = build_app(tmp / "two", tmp, {"GARRICK_SWIFT_CACHE": str(cache)}, "--scratch")
            self.assertEqual(0, second.returncode, second.stderr)
            self.assertNotIn("from the build cache", first.stderr)
            self.assertIn("make-app: the app's binaries are from the build cache %s" % stored[0], second.stderr)    # L5: a hit says so
            self.assertEqual([stored[0]], [p for p in cache.iterdir() if not p.name.startswith(".")])
            apps = [tmp / d / "Garrick.app" for d in ("one", "two")]
            for app in apps:
                ok = subprocess.run(["codesign", "--verify", "--deep", "--strict", str(app)], capture_output=True, text=True)
                self.assertEqual(0, ok.returncode, ok.stderr)
                self.assertTrue((app / "Contents" / "PlugIns" / "GarrickFinder.appex").is_dir())
            tokens = [plist(a / "Contents" / "Info.plist")["GarrickLinkToken"] for a in apps]
            self.assertNotEqual(tokens[0], tokens[1])


class TestUpdateSaysWhatHappened(unittest.TestCase):
    def test_the_place_comes_from_stdout_and_a_notice_follows_as_a_sentence(self):
        sys.path.insert(0, str(REPO))
        self.addCleanup(sys.path.remove, str(REPO))
        import update
        with tempfile.TemporaryDirectory() as t:
            stub = Path(t) / "make-app.sh"
            stub.write_text('#!/bin/sh\necho "make-app: Accessibility was reset for Garrick once; allow it again when macOS asks." >&2\necho /Applications/Garrick.app\n')
            stub.chmod(0o755)
            code, said = update.make_app([str(stub)])
            self.assertEqual(0, code)
            self.assertEqual("/Applications/Garrick.app. Accessibility was reset for Garrick once; allow it again when macOS asks", said)
            self.assertEqual("Rebuilt Garrick.app: %s." % said, update.say_make_app([str(stub)]))
            stub.write_text('#!/bin/sh\necho /Applications/Garrick.app\n')
            self.assertEqual((0, "/Applications/Garrick.app"), update.make_app([str(stub)]))
            stub.write_text('#!/bin/sh\necho "make-app: no Swift compiler" >&2\nexit 1\n')
            self.assertEqual((1, "make-app: no Swift compiler"), update.make_app([str(stub)]))


class TestExtensionMenuSource(unittest.TestCase):
    """Finder copies the extension's menu into its own process, keeping an item's
    title, action and tag but not its representedObject, so the opener a click
    names has to travel in the tag."""

    @classmethod
    def setUpClass(cls):
        cls.swift = (APP / "GarrickFinder.swift").read_text(encoding="utf-8")

    def test_the_opener_travels_in_the_tag_and_never_in_represented_object(self):
        code = "\n".join(l.split("//")[0] for l in self.swift.splitlines())
        self.assertNotIn("representedObject", code)
        self.assertIn("item.tag = (GarrickLink.openers.firstIndex(of: k) ?? -1) + 1", code)
        self.assertIn("let i = sender.tag - 1", code)
        self.assertIn("GarrickLink.openers.indices.contains(i)", code)


class TestHandlerSource(unittest.TestCase):
    """What Garrick.swift does with a link that parsed, read from its source."""

    @classmethod
    def setUpClass(cls):
        cls.swift = app_source.read(APP)
        cls.handler = cls.swift[cls.swift.index("func handleLink("):cls.swift.index("func applicationDidFinishLaunching")]

    def test_the_token_comes_first_and_a_refusal_before_it_is_silent(self):
        h = self.handler
        self.assertLess(h.index("GarrickLink.parse(url, token: linkToken)"), h.index("toast("))
        self.assertRegex(h, r"guard !checking, let link = GarrickLink\.parse\(url, token: linkToken\) else \{ return \}")

    def test_the_folder_the_opener_and_the_install_are_checked_before_launch(self):
        h = self.handler
        order = [h.index(x) for x in ("GarrickLink.openable(link.folder, workspace: workspace.path)", "launcherOn(link.app)",
                                      "openerInstalled(link.app)", "guard let now = GarrickLink.openable(link.folder, workspace: workspace.path)",
                                      "launch(link.app, now.path")]
        self.assertEqual(sorted(order), order)

    def test_the_link_opens_by_the_phrase_with_the_project(self):
        self.assertIn("phrase: GarrickLink.phrase(for: now))", self.handler)
        self.assertNotIn("lastPathComponent", self.handler)

    def test_the_handler_is_the_apple_event_for_a_url(self):
        self.assertIn("forEventClass: AEEventClass(kInternetEventClass), andEventID: AEEventID(kAEGetURL)", self.swift)
        self.assertIn('info["GarrickLinkToken"] as? String ?? ""', self.swift)   # no token: every link refused

    def test_the_only_files_the_app_writes_for_finder_are_empty_markers_in_its_state_folder(self):
        """test_status's 'the app changes no file' reads FileManager.default.x; the markers go through `fm`, so they are held here."""
        body = self.swift[self.swift.index("func syncFinderOpeners()"):self.swift.index("\n}\n", self.swift.index("func syncFinderOpeners()"))]
        self.assertEqual(["fm.createFile(atPath: file, contents: Data())"], re.findall(r"fm\.createFile\([^\n]*\)", body))
        self.assertEqual(1, body.count("removeItem("))
        self.assertIn("try? fm.removeItem(atPath: file)", body)
        self.assertIn('dir.appendingPathComponent(k).path', body)
        self.assertIn('for k in ["cmux", "claude", "codex"]', body)

    def test_settings_says_whether_the_extension_is_on_and_opens_the_pane(self):
        status = (REPO / "extras" / "status" / "status.py").read_text(encoding="utf-8")
        self.assertIn('id="menu-finder"', status)
        self.assertIn("Open Login Items &amp; Extensions", status)
        self.assertIn("tell(e,{finder:'settings'})", status)
        self.assertIn('"finder": finderStatus', self.swift)
        self.assertIn("x-apple.systempreferences:com.apple.LoginItems-Settings.extension", self.swift)
        self.assertIn('request["finder"] as? String == "settings"', self.swift)
        self.assertIn('arguments = ["-m", "-i", finderId]', self.swift)       # read, never set: the app never enables it

    def test_the_toast_names_the_earlier_build(self):
        self.assertIn("The permission may belong to an earlier build of Garrick. In System Settings", self.swift)
        self.assertIn("remove Garrick with the minus button, then allow it again", self.swift)

    def test_the_comparison_is_constant_time(self):
        shared = (APP / "GarrickShared.swift").read_text(encoding="utf-8")
        self.assertIn("diff |= x[i] ^ y[i]", shared)
        self.assertNotRegex(shared, r"token\s*==|==\s*token|given\s*==")



class TestTheMainWindowHasNoPage(unittest.TestCase):
    """0.97.0 (P7b): the main window holds no web view. Only Explore's and the Guide's own views (AppExplore.swift, AppGuide.swift) and the
    drive's probes of them (AppDrive*.swift) name WKWebView; anywhere else a script is run only in an Explore view (`$0.web`, `view.web`)."""

    OWN = re.compile(r"^(AppExplore|AppGuide|AppDrive[A-Za-z]*)\.swift$")

    @classmethod
    def setUpClass(cls):
        cls.names = [n for n in (APP / "sources.txt").read_text(encoding="utf-8").split() if n.endswith(".swift")]
        cls.text = {n: (APP / n).read_text(encoding="utf-8") for n in cls.names if (APP / n).is_file()}

    def test_the_page_files_are_gone_from_the_build_and_the_folder(self):
        for name in ("AppPage.swift", "AppWebView.swift"):
            self.assertNotIn(name, self.names)
            self.assertFalse((APP / name).exists(), name)

    def test_no_file_but_explore_the_guide_and_their_probes_names_a_web_view(self):
        named = sorted(n for n, t in self.text.items() if "WKWebView" in t and not self.OWN.match(n))
        self.assertEqual(named, [])

    def test_a_script_runs_only_in_an_explore_view_outside_their_files(self):
        bad = []
        for n, t in self.text.items():
            if self.OWN.match(n):
                continue
            for m in re.finditer(r"([\w$?.]*)\.evaluateJavaScript\(", t):
                if m.group(1) not in ("$0.web", "view.web"):
                    bad.append("%s: %s" % (n, m.group(0)))
        self.assertEqual(bad, [])

    def test_the_app_is_no_delegate_of_a_web_view_and_keeps_none(self):
        app = self.text["StatusApp.swift"]
        decl = app[app.index("final class StatusApp"):app.index("{", app.index("final class StatusApp"))]
        for proto in ("WKNavigationDelegate", "WKUIDelegate", "WKScriptMessageHandler"):
            self.assertNotIn(proto, decl)
        self.assertNotRegex(app, r"\bvar web\b")
        self.assertNotIn("userContentController", "".join(t for n, t in self.text.items() if not self.OWN.match(n)))

    def test_the_view_menu_has_one_refresh_and_no_page_items(self):
        menu = self.text["AppMainMenu.swift"]
        self.assertIn('item("Refresh", #selector(refreshAll(_:)), "r")', menu)
        for gone in ('"Open in Browser"', '"Reload"', '"Rebuild"', '"Actual Size"', '"Zoom In"', '"Zoom Out"'):
            self.assertNotIn(gone, menu)

    def test_the_window_keeps_its_least_width(self):
        self.assertIn("let windowWidthLeast: CGFloat = 840", self.text["StatusApp.swift"])
        self.assertIn("window.contentMinSize = NSSize(width: windowWidthLeast, height: 0)", self.text["StatusApp.swift"])


if __name__ == "__main__":
    unittest.main()
