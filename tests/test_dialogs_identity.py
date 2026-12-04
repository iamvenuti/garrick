"""The production-identity case of the dialogs the app draws (0.90.0, D1): a request a native dialog sends is recorded as the page's.

    cd tests && python3 -m unittest test_dialogs_identity

These dialogs were the page's alone before: page_action.py acts on their verbs for the page, and it believes a declared `page` only from
the app's own identity. The series plan asks for this on a build with the production identity, in an isolated account or a virtual
machine; neither is made here. What is held instead: page_action.py is run with exactly the bytes a native dialog sends (the same as the
web dialog's, which tools/app_check.py compares at the bridge) as the child of a stub executable placed where the installed app lives in
a fake home folder (<home>/Applications/Garrick.app/Contents/MacOS/Garrick, an Info.plist with the app's identifier and this workspace),
started directly: no LaunchServices, no `open`, nothing registered, no default written. It is recorded with the caller `page`. The same
bytes from a stub with a scratch build's identifier are a session's. Nothing here starts the installed app.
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

sys.dont_write_bytecode = True

import test_page_action as base  # noqa: E402

pa = base.pa
SCRIPT = base.SCRIPT

STUB = """import Foundation
// Starts page_action.py as its child, with the request on its standard input, and prints what it says.
let a = CommandLine.arguments
let p = Process()
p.executableURL = URL(fileURLWithPath: a[1])
p.arguments = Array(a[2...])
let pipe = Pipe(), out = Pipe()
p.standardInput = pipe
p.standardOutput = out
try! p.run()
pipe.fileHandleForWriting.write(FileHandle.standardInput.readDataToEndOfFile())
pipe.fileHandleForWriting.closeFile()
let data = out.fileHandleForReading.readDataToEndOfFile()
p.waitUntilExit()
FileHandle.standardOutput.write(data)
"""


# What each dialog sends on its confirm: the bytes the page's own dialog sends (status.py's MANAGE_JS), with the operation id the owner
# of what is in flight adds. One entry for each dialog that is native, each with the line of the work it changes.
REQUESTS = {
    "rename": {"verb": "rename", "zone": "Work", "project": "Acme Review", "thread": "Pricing", "to": "Pricing Two"},
    "new-project": {"verb": "new-project", "zone": "Work", "name": "Zeta"},
    "move": {"verb": "move", "zone": "Work", "project": "Acme Review", "thread": "Pricing Two", "to": "Zeta"},
    "new-thread": {"verb": "new-thread", "zone": "Work", "project": "Acme Review", "name": "Fresh"},
    "delete": {"verb": "delete", "zone": "Work", "project": "Acme Review", "thread": "Fresh", "confirm": "Fresh"},
    "layout-look": {"verb": "layout", "zone": "Work", "project": "Acme Review", "heading": True, "check": True, "plan": True},
    # the commit is the zone's last, which the delete above made: a function is called with the test, to name it
    "undo": lambda test: {"verb": "undo", "zone": "Work", "commit": base.git(test.work, "rev-parse", "HEAD").strip()},
    "park": {"verb": "park", "zone": "Work", "project": "Acme Review", "thread": "Fresh"},
    "new-project-party": {"verb": "new-project-party", "zone": "Work", "name": "Gamma", "new_party": "Gamma Works", "party_what": "A made-up customer"},
    "layout": {"verb": "layout", "zone": "Work", "project": "Acme Review", "heading": True},
}


@unittest.skipUnless(sys.platform == "darwin" and shutil.which("xcrun"), "needs the Swift compiler")
class TestANativeDialogIsThePages(base.ActionCase):
    @classmethod
    def setUpClass(cls):
        cls.tools = Path(tempfile.mkdtemp())
        (cls.tools / "stub.swift").write_text(STUB, encoding="utf-8")
        done = subprocess.run(["xcrun", "swiftc", "-Onone", "-o", str(cls.tools / "stub"), str(cls.tools / "stub.swift")],
                              capture_output=True, text=True, timeout=300)
        if done.returncode:
            raise AssertionError(done.stderr[-1500:])

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tools, ignore_errors=True)

    def setUp(self):
        super().setUp()
        # The scaffold verbs (a new project, a new thread) read the shipped templates, as an installed workspace has them.
        shutil.copytree(base.REPO / "template" / "System" / "templates", self.root / "System" / "templates", dirs_exist_ok=True)
        base.git(self.work, "add", "-A")
        base.git(self.work, "commit", "-q", "-m", "templates", "--allow-empty")
        # A new party is added to the context file at the workspace's top folder, which is a repository of its own, committed on its own.
        shutil.copy2(base.REPO / "template" / "System" / "context.md", self.root / "System" / "context.md")
        base.git(self.root, "init", "-q")
        base.git(self.root, "config", "user.name", "Sam Rivera")
        base.git(self.root, "config", "user.email", "sam@example.com")
        (self.root / ".gitignore").write_text("Zones/\nWikis/\n", encoding="utf-8")
        base.git(self.root, "add", "System/context.md", ".gitignore")
        base.git(self.root, "commit", "-q", "-m", "context")

    def app(self, ident):
        home = Path(self._tmp.name).resolve() / "home"
        macos = home / "Applications" / "Garrick.app" / "Contents" / "MacOS"
        macos.mkdir(parents=True, exist_ok=True)
        shutil.copy2(self.tools / "stub", macos / "Garrick")
        with (macos.parent / "Info.plist").open("wb") as f:
            plistlib.dump({"CFBundleIdentifier": ident, "GarrickWorkspace": str(self.root)}, f)
        return home, macos / "Garrick"

    def send(self, request, ident):
        home, exe = self.app(ident)
        env = dict(os.environ, HOME=str(home), GARRICK_JOBS_DIR=str(self.jobs))
        done = subprocess.run([str(exe), sys.executable, str(SCRIPT), "--workspace", str(self.root), "--via", "page"],
                              input=json.dumps(dict(request, op=("%016x" % abs(hash(json.dumps(request, sort_keys=True)))) [:16])), capture_output=True, text=True, env=env, timeout=120)
        return json.loads(done.stdout), (self.jobs / "page-actions.log").read_text(encoding="utf-8").splitlines()[-1]

    def test_the_apps_own_identity_records_each_dialogs_request_as_the_pages(self):
        for name, request in REQUESTS.items():
            with self.subTest(name):
                request = request(self) if callable(request) else request
                out, line = self.send(request, pa.APP_BUNDLE_ID)
                self.assertTrue(out["ok"], out)
                self.assertTrue(line.endswith("(page)"), line)

    def test_a_scratch_apps_identity_is_not_the_page(self):
        for name, request in REQUESTS.items():
            with self.subTest(name):
                request = request(self) if callable(request) else request
                out, line = self.send(request, pa.APP_BUNDLE_ID + ".scratch")
                self.assertIn("(session; --via page did not come from the app)", line)


if __name__ == "__main__":
    unittest.main()
