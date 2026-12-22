"""#759: make-app.sh builds with an SDK the Mac's tools can compile.

A fake xcrun, swiftc and codesign stand in for the tools, with a fake tools folder of three SDKs, so no
case reads this Mac's SDK list. The default SDK fails with the SwiftUI macro error, the newest other one
fails with it too, the next one builds.

    cd tests && python3 -m unittest test_make_app_sdk
"""

import os
import plistlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "extras" / "status" / "app"
MACRO = "error: plugin for module 'SwiftUIMacros' not found"

XCRUN = """#!/bin/bash
case "$1" in
  --find) exit 0 ;;
  --show-sdk-path) echo "$FAKE_TOOLS/SDKs/MacOSX.sdk"; exit 0 ;;
  swiftc) shift; exec "$FAKE_TOOLS/swiftc" "$@" ;;
esac
exit 1
"""
# The behaviour of an SDK is the first line of the file of its name in $FAKE_TOOLS/behaviour: "ok", "macro" or "other".
SWIFTC = """#!/bin/bash
name="$(basename "${SDKROOT:-$FAKE_TOOLS/SDKs/MacOSX.sdk}")"
echo "$name" >> "$FAKE_TOOLS/tried"
how="$(head -n 1 "$FAKE_TOOLS/behaviour/$name")"
case "$how" in
  ok) out=""; prev=""; for a in "$@"; do [ "$prev" = -o ] && out="$a"; prev="$a"; done
      [ -z "$out" ] || { mkdir -p "$(dirname "$out")"; printf '#!/bin/sh\\n' > "$out"; chmod +x "$out"; }
      exit 0 ;;
  macro) echo "main.swift:1:1: %s" >&2; echo "last compiler line $name" >&2; exit 1 ;;
  *) echo "main.swift:3:1: error: expected declaration" >&2; exit 1 ;;
esac
""" % MACRO


@unittest.skipUnless(sys.platform == "darwin", "make-app.sh is for macOS")
class FakeTools(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.tools = self.tmp / "tools"
        sdks = self.tools / "SDKs"
        (self.tools / "behaviour").mkdir(parents=True)
        for name in ("MacOSX27.2.sdk", "MacOSX26.5.sdk", "MacOSX26.4.sdk", "MacOSX15.4.sdk"):
            (sdks / name).mkdir(parents=True)
        (sdks / "MacOSX.sdk").symlink_to("MacOSX27.2.sdk")
        (sdks / "MacOSX27.sdk").symlink_to("MacOSX27.2.sdk")
        self.behave(**{"MacOSX27.2.sdk": "macro", "MacOSX.sdk": "macro", "MacOSX26.5.sdk": "macro",
                       "MacOSX26.4.sdk": "ok", "MacOSX15.4.sdk": "ok"})
        for name, body in (("xcrun", XCRUN), ("swiftc", SWIFTC), ("codesign", "#!/bin/bash\nexit 0\n")):
            (self.tools / name).write_text(body)
            (self.tools / name).chmod(0o755)
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        for name in ("xcrun", "codesign"):
            (self.bin / name).symlink_to(self.tools / name)
        # A workspace of its own, and a home of its own.
        self.ws = self.tmp / "ws"
        (self.ws / "Zones").mkdir(parents=True)
        (self.ws / "System").mkdir()
        (self.ws / "System" / "rules.md").write_text("rules\n")
        self.home = self.tmp / "home"
        self.home.mkdir()

    def behave(self, **how):
        for name, what in how.items():
            (self.tools / "behaviour" / name).write_text(what + "\n")

    def tried(self):
        f = self.tools / "tried"
        return f.read_text().split() if f.exists() else []


@unittest.skipUnless(sys.platform == "darwin", "make-app.sh is for macOS")
class TheStampWhereTheFilesChangeMidBuild(FakeTools):
    """#933: the hash is read again after the compile. A file that changed in between leaves the app with no hash."""

    def build(self, change):
        app = self.ws / "System" / "status" / "app"
        shutil.copytree(APP, app)
        for name in ("status.py", "mark.py"):
            shutil.copy(APP.parent / name, app.parent / name)
        (self.ws / "System" / "tools").mkdir()
        shutil.copy(APP.parents[2] / "template" / "System" / "tools" / "app_hash.py", self.ws / "System" / "tools")
        self.behave(**{"MacOSX.sdk": "ok"})
        if change:                                  # the first compile writes to a source, as a sync landing then does
            fake = self.tools / "swiftc"
            fake.write_text(fake.read_text().replace("#!/bin/bash\n", '#!/bin/bash\necho "// later" >> "%s"\n' % (app / "AppNotice.swift"), 1))
        env = {k: v for k, v in os.environ.items() if k not in ("SDKROOT", "GARRICK_WORKSPACE", "GARRICK_SWIFT_CACHE")}
        env.update(PATH="%s:%s" % (self.bin, env["PATH"]), HOME=str(self.home), FAKE_TOOLS=str(self.tools))
        done = subprocess.run(["/bin/bash", str(app / "make-app.sh"), "--scratch", "--workspace", str(self.ws), "--dest", str(self.tmp / "dest")],
                              capture_output=True, text=True, env=env, timeout=300)
        self.assertEqual(0, done.returncode, done.stderr)
        info = plistlib.loads((self.tmp / "dest" / "Garrick.app" / "Contents" / "Info.plist").read_bytes())
        return info.get("GarrickAppHash"), done.stderr

    def test_left_alone_the_app_is_stamped(self):
        stamp, said = self.build(change=False)
        self.assertEqual(64, len(stamp or ""), said)
        self.assertNotIn("changed while it was built", said)

    def test_changed_mid_build_it_is_not(self):
        stamp, said = self.build(change=True)
        self.assertEqual("", stamp)
        self.assertIn("changed while it was built", said)


@unittest.skipUnless(sys.platform == "darwin", "make-app.sh is for macOS")
class FallbackSdk(FakeTools):
    def run_make(self, cwd=None, **env):
        e = {k: v for k, v in os.environ.items() if k not in ("SDKROOT", "GARRICK_WORKSPACE")}
        e.update(PATH="%s:%s" % (self.bin, e["PATH"]), HOME=str(self.home), FAKE_TOOLS=str(self.tools))
        e.update(env)
        return subprocess.run(["/bin/bash", str(APP / "make-app.sh"), "--scratch", "--workspace", str(self.ws),
                               "--dest", str(self.tmp / "dest")], capture_output=True, text=True, env=e, timeout=300, cwd=cwd)

    def test_the_third_sdk_is_used_and_named(self):
        done = self.run_make()
        self.assertEqual(0, done.returncode, done.stderr)
        # The default (MacOSX.sdk), then the newest other, then the next, which builds. The app is built once more
        # for the Finder extension, with the SDK that worked.
        self.assertEqual(["MacOSX.sdk", "MacOSX26.5.sdk", "MacOSX26.4.sdk", "MacOSX26.4.sdk"], self.tried())
        self.assertIn("make-app: built with the MacOSX26.4 SDK", done.stderr)
        self.assertNotIn(str(self.tools), done.stdout)

    def test_a_failure_that_is_not_the_macro_error_does_not_fall_back(self):
        self.behave(**{"MacOSX.sdk": "other"})
        done = self.run_make()
        self.assertNotEqual(0, done.returncode)
        self.assertEqual(["MacOSX.sdk"], self.tried())
        self.assertIn("the app did not build", done.stderr)
        self.assertNotIn("developer tools cannot build", done.stderr)

    def test_a_sdkroot_of_the_users_is_honoured_with_no_fallback(self):
        done = self.run_make(SDKROOT=str(self.tools / "SDKs" / "MacOSX27.2.sdk"))
        self.assertNotEqual(0, done.returncode)
        self.assertEqual(["MacOSX27.2.sdk"], self.tried())
        self.assertIn("developer tools cannot build", done.stderr)

    def test_a_sdkroot_of_the_users_that_builds_is_used(self):
        done = self.run_make(SDKROOT=str(self.tools / "SDKs" / "MacOSX15.4.sdk"))
        self.assertEqual(0, done.returncode, done.stderr)
        self.assertEqual(["MacOSX15.4.sdk", "MacOSX15.4.sdk"], self.tried())
        self.assertNotIn("built with the", done.stderr)

    def test_no_sdk_that_works_names_the_fault_in_plain_words_with_the_compiler_line_under_it(self):
        self.behave(**{"MacOSX26.4.sdk": "macro", "MacOSX15.4.sdk": "macro"})
        done = self.run_make()
        self.assertNotEqual(0, done.returncode)
        lines = done.stderr.strip().splitlines()
        plain = [i for i, l in enumerate(lines) if "developer tools cannot build the app's SwiftUI parts" in l]
        self.assertEqual(1, len(plain), done.stderr)
        self.assertIn("Install a matching Xcode or Command Line Tools", lines[plain[0]])
        self.assertEqual("last compiler line MacOSX.sdk", lines[-1])        # the default SDK's, not the last one tried
        self.assertEqual(["MacOSX.sdk", "MacOSX26.5.sdk", "MacOSX26.4.sdk", "MacOSX15.4.sdk"], self.tried())

    def test_a_link_in_the_sdks_folder_is_never_a_candidate(self):
        # MacOSX27.sdk is a link to the default and must not be tried; a link out of the folder neither.
        outside = self.tmp / "outside" / "MacOSX99.sdk"
        outside.mkdir(parents=True)
        (self.tools / "behaviour" / "MacOSX99.sdk").write_text("ok\n")
        (self.tools / "SDKs" / "MacOSX99.sdk").symlink_to(outside)
        (self.tools / "SDKs" / "MacOSXevil.sdk").mkdir()
        self.behave(**{"MacOSXevil.sdk": "ok", "MacOSX26.4.sdk": "macro", "MacOSX15.4.sdk": "macro", "MacOSX26.5.sdk": "macro"})
        done = self.run_make()
        self.assertNotEqual(0, done.returncode)
        self.assertEqual(["MacOSX.sdk", "MacOSX26.5.sdk", "MacOSX26.4.sdk", "MacOSX15.4.sdk"], self.tried())

    def test_no_python_of_the_build_reads_the_folder_it_starts_from(self):
        """X2: a re.py or secrets.py in the current folder never runs, since every python the script starts is isolated."""
        folder = self.tmp / "start"
        folder.mkdir()
        for name in ("re", "secrets", "plistlib", "importlib", "sys"):
            (folder / (name + ".py")).write_text("open(%r, 'w').write('ran')\nraise SystemExit(3)\n" % str(self.tmp / ("marker-" + name)))
        done = self.run_make(cwd=folder)
        self.assertEqual(0, done.returncode, done.stderr)
        self.assertEqual([], sorted(p.name for p in self.tmp.glob("marker-*")))

    def test_the_script_names_no_sdk_or_version(self):
        text = (APP / "make-app.sh").read_text(encoding="utf-8")
        self.assertNotIn("CommandLineTools", text)
        self.assertNotRegex(text, r"MacOSX\d")
        self.assertNotIn("eval ", text)


class UpdateMessage(unittest.TestCase):
    def test_a_failed_rebuild_keeps_the_plain_sentence_and_leaves_the_compiler_line_out(self):
        """#847: a stray compiler fragment ("196 | }") no longer ends the message."""
        sys.path.insert(0, str(ROOT))
        import update
        with tempfile.TemporaryDirectory() as t:
            stub = Path(t) / "stub.sh"
            stub.write_text("#!/bin/bash\n"
                            "echo \"make-app: This Mac's developer tools cannot build the app's SwiftUI parts. Install a matching "
                            "Xcode or Command Line Tools, then build again.\" >&2\n"
                            "echo '196 |  }' >&2\nexit 1\n")
            code, last = update.make_app(["/bin/bash", str(stub)])
        self.assertEqual(1, code)
        self.assertTrue(last.startswith("This Mac's developer tools cannot build"), last)
        self.assertTrue(last.endswith("then build again."), last)
        self.assertNotIn("196", last)


@unittest.skipUnless(sys.platform == "darwin", "make-app.sh is for macOS")
class UpdateRebuildThroughTheShim(FakeTools):
    """#847: Apple's /usr/bin/python3 sets SDKROOT to the unversioned default for its children. update.py's rebuild
    must not hand that to make-app.sh as the user's own choice, or the older-SDK fallback never runs."""

    def rebuild(self, **env):
        sys.path.insert(0, str(ROOT))
        import update
        saved = dict(os.environ)
        try:
            os.environ.pop("GARRICK_WORKSPACE", None)
            os.environ.update(PATH="%s:%s" % (self.bin, saved["PATH"]), HOME=str(self.home), FAKE_TOOLS=str(self.tools))
            os.environ.update(env)
            return update.make_app(["/bin/bash", str(APP / "make-app.sh"), "--scratch", "--workspace", str(self.ws),
                                    "--dest", str(self.tmp / "dest")])
        finally:
            os.environ.clear()
            os.environ.update(saved)

    def test_the_shims_default_sdkroot_does_not_stop_the_fallback(self):
        code, said = self.rebuild(SDKROOT=str(self.tools / "SDKs" / "MacOSX.sdk"))
        self.assertEqual(0, code, said)
        self.assertIn("MacOSX26.4.sdk", self.tried())
        self.assertIn("built with the MacOSX26.4 SDK", said)

    def test_a_versioned_sdkroot_of_the_users_is_still_theirs(self):
        code, said = self.rebuild(SDKROOT=str(self.tools / "SDKs" / "MacOSX27.2.sdk"))
        self.assertNotEqual(0, code)
        self.assertEqual(["MacOSX27.2.sdk"], self.tried())
        self.assertNotIn("196", said)

    def test_a_failing_newest_sdk_with_the_shims_default_ends_in_the_plain_sentence_only(self):
        self.behave(**{"MacOSX26.4.sdk": "macro", "MacOSX15.4.sdk": "macro"})
        code, said = self.rebuild(SDKROOT=str(self.tools / "SDKs" / "MacOSX.sdk"))
        self.assertEqual(1, code)
        self.assertTrue(said.endswith("then build again."), said)
        self.assertNotIn("last compiler line", said)


if __name__ == "__main__":
    unittest.main()
