"""The production-identity case of the native Todo tab (0.89.0, T1): a tick the app's own tab sends is recorded as the page's.

    cd tests && python3 -m unittest test_todo_identity

The series plan asks for this on a build with the production identity, in an isolated account or a virtual machine; neither is
made here. What is held instead: page_action.py is run with exactly the bytes a tick of the native tab sends (the same as the web
tab's, which tools/app_check.py records at the bridge) as the child of a stub executable placed where the installed app lives in a
fake home folder (<home>/Applications/Garrick.app/Contents/MacOS/Garrick, an Info.plist with the app's identifier and this
workspace), started directly: no LaunchServices, no `open`, nothing registered, no default written. It is recorded with the caller
`page`. The same bytes from a stub with a scratch build's identifier are a session's. Nothing here starts the installed app.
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


@unittest.skipUnless(sys.platform == "darwin" and shutil.which("xcrun"), "needs the Swift compiler")
class TestANativeTickIsThePages(base.ActionCase):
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

    def app(self, ident):
        home = Path(self._tmp.name).resolve() / "home"
        macos = home / "Applications" / "Garrick.app" / "Contents" / "MacOS"
        macos.mkdir(parents=True, exist_ok=True)
        shutil.copy2(self.tools / "stub", macos / "Garrick")
        with (macos.parent / "Info.plist").open("wb") as f:
            plistlib.dump({"CFBundleIdentifier": ident, "GarrickWorkspace": str(self.root)}, f)
        return home, macos / "Garrick"

    def tick(self, ident):
        home, exe = self.app(ident)
        key = self.key("Send the revised")
        # The bytes AppActions.flush sends for one ticked line: the same keys a web tick sends (the app's batch is the only sender).
        request = {"verb": "todo-done", "zone": "Work", "file": "Todo.md", "keys": [key], "op": "ab" * 8}
        env = dict(os.environ, HOME=str(home), GARRICK_JOBS_DIR=str(self.jobs))
        done = subprocess.run([str(exe), sys.executable, str(SCRIPT), "--workspace", str(self.root), "--via", "page"],
                              input=json.dumps(request), capture_output=True, text=True, env=env, timeout=120)
        return json.loads(done.stdout), (self.jobs / "page-actions.log").read_text(encoding="utf-8").splitlines()[-1]

    def test_the_apps_own_identity_records_the_tick_as_the_pages(self):
        out, line = self.tick(pa.APP_BUNDLE_ID)
        self.assertTrue(out["ok"], out)
        self.assertTrue(line.endswith("(page)"), line)
        self.assertIn("- [x] [[Pricing]]: Send the revised terms", (self.work / "Todo.md").read_text(encoding="utf-8"))

    def test_a_scratch_apps_identity_is_still_refused_as_the_page(self):
        out, line = self.tick(pa.APP_BUNDLE_ID + ".scratch")
        self.assertTrue(out["ok"], out)                      # a tick is no page-only verb: it is done, as a session's
        self.assertIn("(session; --via page did not come from the app)", line)


if __name__ == "__main__":
    unittest.main()
