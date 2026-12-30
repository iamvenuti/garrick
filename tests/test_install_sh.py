"""install.sh (#1065), run where it can reach nothing of this Mac. The first class proves the harness itself, on a
script that tries to get out; read install_sh_case.py before you run install.sh in any other way.

    python3 -m unittest test_install_sh
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import install_sh_case as case  # noqa: E402

SEAM_LINES = "\n".join("  %s=%s" % kv for kv in case.SEAMS.items())
PROBE = "probe() {\n" + SEAM_LINES + "\n%s\n}\nprobe \"$@\"\n"


@unittest.skipUnless(sys.platform == "darwin", "install.sh is for a Mac")
class Mac(unittest.TestCase):
    home, tools = "home", True

    def setUp(self):
        self.real = case.Real.look()
        self.case = self.mac()
        self.addCleanup(self.untouched)

    def mac(self, **kw):
        folder = tempfile.mkdtemp(prefix="install-sh-")
        made = case.Case(folder, **dict({"home": self.home, "tools": self.tools, "script": self.script()}, **kw))
        self.addCleanup(made.remove)
        return made

    def script(self):
        return None

    def untouched(self):
        self.assertEqual(self.real, case.Real.look(), "a run changed this account's own files")
        self.assertFalse(case.Real.names("install-sh-"), "this account's assistant settings name a test's folder")


class TestARunIsKeptIn(Mac):
    """Before anything runs install.sh: a script that tries to leave cannot, and a missing stand-in stops the test."""

    def script(self):
        return PROBE % "  :"

    def probe(self, body):
        return self.case.pipe(text=case.with_stand_ins(PROBE % body, {}))

    def test_a_script_cannot_write_in_the_real_home_or_beside_the_apps(self):
        for folder in (case.ACCOUNT_HOME, case.ACCOUNT_HOME / "Library", case.ACCOUNT_HOME / "Applications", Path("/Applications")):
            target = folder / ("garrick-probe-%d" % id(self))
            r = self.probe("/usr/bin/touch '%s' && echo WROTE" % target)
            self.assertFalse(target.exists(), target)
            self.assertNotIn("WROTE", r.stdout)
        self.assertIn("WROTE", self.probe('/usr/bin/touch "$HOME/x" && echo WROTE').stdout, "its own home is not closed to it")

    def test_a_script_sees_its_own_home_and_nothing_of_this_session(self):
        r = self.probe('echo "HOME=$HOME"; /usr/bin/env')
        self.assertIn("HOME=%s\n" % self.case.home, r.stdout)
        names = {l.split("=")[0] for l in r.stdout.splitlines() if "=" in l}
        self.assertEqual(set(), names - set(self.case.env) - {"PWD", "SHLVL", "_", "OLDPWD", "__CF_USER_TEXT_ENCODING"})

    def test_the_real_programs_do_not_start_and_nothing_goes_out(self):
        for program in case.REAL_PROGRAMS:
            r = self.probe("%s --version && echo STARTED" % program)
            self.assertNotIn("STARTED", r.stdout, program)
            self.assertIn("not permitted", r.stderr, program)
        r = self.probe("exec 3<>/dev/tcp/127.0.0.1/9 && echo OUT")
        self.assertNotIn("OUT", r.stdout)
        self.assertIn("not permitted", r.stderr)

    def test_a_program_by_name_is_the_stand_in_and_is_written_down(self):
        self.probe("open -a Something; curl https://example.invalid; xcode-select --install")
        self.assertEqual(["open", "curl", "xcode-select"], [c.split(" ")[0] for c in self.case.calls()])

    def test_a_missing_stand_in_stops_the_test_before_the_script_starts(self):
        for name in ("curl", "xcode-select", "open", "shim-git", "shim-python3"):
            mac = self.mac()
            (mac.bin / name).unlink()
            with self.assertRaisesRegex(case.Unsafe, name.replace("shim-", "")):
                mac.pipe(text='/usr/bin/touch "$HOME/ran"')
            self.assertEqual([], mac.left())

    def test_the_real_home_an_open_app_switch_or_another_path_stops_it_too(self):
        for key, value in (("HOME", str(case.ACCOUNT_HOME)), ("HOME", str(case.ACCOUNT_HOME / "Documents")),
                           ("GARRICK_INSTALL_APP", ""), ("PATH", "/usr/bin:/bin")):
            mac = self.mac()
            mac.env[key] = value
            with self.assertRaises(case.Unsafe):
                mac.start()

    def test_a_line_that_is_not_there_once_stops_it(self):
        for text in (PROBE.replace("  curl=/usr/bin/curl\n", ""), PROBE + "\n  curl=/usr/bin/curl\n",
                     PROBE.replace("  python=/usr/bin/python3", "  python=${P:-/usr/bin/python3}")):
            with self.assertRaises(case.Unsafe):
                self.mac(script=text % "  :").pipe()

    def test_control_c_and_a_closed_window_reach_the_script(self):
        body = "trap 'echo CUT > \"$HOME/%s\"; exit 9' %s\necho READY; while :; do /bin/sleep 0.1; done"
        run = self.case.start(text=body % ("int", "INT"))
        run.until("READY").interrupt()
        self.assertEqual(9, run.end(20))
        run = self.case.start(text=body % ("hup", "HUP"))
        run.until("READY").hang_up()
        self.assertEqual(9, run.end(20))
        self.assertEqual(["home/hup", "home/int"], self.case.left())


if __name__ == "__main__":
    unittest.main()
