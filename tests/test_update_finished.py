"""An update that could not write its files says "The update did not finish." and exits with an error, and what reads that code does not
take it for a crash (0.120.0, U1). Each case runs on a fresh install of the example workspace.

    cd tests && python3 -m unittest test_update_finished
"""

import contextlib
import io
import json
import os
os.environ["GARRICK_NO_OUTSIDE"] = "1"   # no install or update started here reaches this Mac's home
os.environ["GARRICK_INSTALL_APP"] = "off"   # and none builds the app
import subprocess
import sys
from unittest import mock

sys.dont_write_bytecode = True

import test_update
from test_update import INSTALL, Case, tearDownModule, update  # noqa: F401  (tearDownModule: shared_install.py says why)

PATH = "System/tools/scaffold.py"


def setUpModule():
    test_update.setUpModule()


class Finished(Case):
    def run_update(self, *args):
        return subprocess.run([sys.executable, str(INSTALL), "--update", str(self.root), *args], capture_output=True, text=True, env=self.env,
                              stdin=subprocess.DEVNULL)

    def unwritable(self):
        """A file the update is to replace, in a folder it cannot write to."""
        self.as_if_older(PATH, "# older\n")
        folder = (self.root / PATH).parent
        os.chmod(folder, 0o555)
        self.addCleanup(os.chmod, folder, 0o755)

    def refused(self):
        self.as_if_older(PATH, "# older\n")
        hook = self.root / ".git/hooks/pre-commit"
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)

    def test_a_file_that_cannot_be_written_ends_in_an_error(self):
        self.unwritable()
        r = self.run_update("--apply")
        self.assertEqual("The update did not finish.", r.stdout.splitlines()[0])
        self.assertEqual(1, r.returncode, r.stdout + r.stderr)
        self.assertNotIn("Traceback", r.stderr)

    def test_a_refused_commit_ends_in_an_error_with_its_report_whole(self):
        self.refused()
        r = self.run_update("--apply", "--json")
        self.assertEqual(1, r.returncode, r.stdout + r.stderr)
        result = json.loads(r.stdout)                  # the app reads this whatever the code is
        self.assertFalse(result["short"]["finished"])
        self.assertEqual("The update did not finish.", result["short"]["line"])
        self.assertEqual("", r.stderr)

    def test_a_refusal_in_one_zone_alone_ends_in_an_error(self):
        """The version stamp goes in and one zone's commit does not."""
        self.as_if_older("Zones/Work/.gitignore", "# older\n")
        hook = self.root / "Zones/Work/.git/hooks/pre-commit"
        hook.write_text("#!/bin/sh\n# Garrick wall check\nexit 1\n")
        hook.chmod(0o755)
        r = self.run_update("--apply")
        self.assertEqual("The update did not finish.", r.stdout.splitlines()[0])
        self.assertEqual(1, r.returncode, r.stdout + r.stderr)

    def test_a_dry_run_is_no_error(self):
        self.refused()
        r = self.run_update()
        self.assertEqual(0, r.returncode, r.stdout + r.stderr)

    def test_a_new_file_that_waits_is_no_error(self):
        self.as_if_older(PATH, "# older\n", "# mine\n")
        r = self.run_update("--apply")
        self.assertEqual(0, r.returncode, r.stdout + r.stderr)
        self.assertIn("needs your choice", r.stdout)

    def test_a_no_of_the_persons_own_is_no_error(self):
        with mock.patch.object(update, "walls_step", return_value=(False, "Nothing was installed.", {})), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(0, update.main([str(self.root), "--apply"]))

    def test_the_apps_button_says_did_not_finish_and_not_that_it_crashed(self):
        """The app's button reads the report whatever the code is (page_updates.release_update)."""
        sys.path[:0] = [str(INSTALL.parent / "extras" / "status"), str(INSTALL.parent / "template" / "System" / "tools")]
        sys.path.insert(0, str(INSTALL.parent / "tests"))
        import page_action as pa
        import page_source
        self.refused()
        r = self.run_update("--apply", "--json")
        self.assertEqual(1, r.returncode)
        state = {"update": True, "tag": "v99.0.0", "running": "0.1.0", "latest": "99.0.0", "newer": True}

        def run(ws, *args, **kw):
            if "--apply" in args:
                return mock.Mock(returncode=r.returncode, stdout=r.stdout, stderr=r.stderr)
            return mock.Mock(returncode=0, stdout=json.dumps({"actions": {"split": []}, "uncommitted": []}), stderr="")
        with page_source.replace(pa, "release_state", return_value=state), page_source.replace(pa, "release_run", run):
            said = pa.release_update(self.root)
        self.assertEqual("The update did not finish.", said["release"]["line"])
        self.assertTrue(said["release"]["needs"])
        self.assertNotIn("crash", json.dumps(said).lower())

    def test_the_command_in_the_workspace_passes_the_code_on_and_says_no_crash(self):
        """release.py ends with the update's own code, and says nothing of its own over it."""
        sys.path.insert(0, str(INSTALL.parent / "template" / "System" / "tools"))
        import release
        done = mock.Mock(returncode=1)
        with mock.patch.object(release, "fetch", return_value=b""), mock.patch.object(release, "unpack", return_value=self.base), \
                mock.patch.object(release.subprocess, "run", return_value=done) as run, contextlib.redirect_stdout(io.StringIO()) as said, \
                contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(1, release.update(self.root, tag="v99.0.0", apply=True, as_json=True))
        self.assertTrue(run.called)
        self.assertNotIn("crash", (said.getvalue() + err.getvalue()).lower())


if __name__ == "__main__":
    import unittest
    unittest.main()
