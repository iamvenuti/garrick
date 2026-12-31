"""install.sh (#1065), run where it can reach nothing of this Mac. The first class proves the harness itself, on a
script that tries to get out; read install_sh_case.py before you run install.sh in any other way.

    python3 -m unittest test_install_sh
"""

from __future__ import annotations

import hashlib
import io
import re
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
import zipfile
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
                           ("GARRICK_INSTALL_APP", ""), ("GARRICK_NO_OUTSIDE", "0"), ("GARRICK_NO_OUTSIDE", ""), ("TMPDIR", "/tmp"),
                           ("TMPDIR", ""), ("PATH", "/usr/bin:/bin")):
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


# A stand-in for install.py: it says how it was started, and makes the workspace, a part of it, or nothing.
INSTALLER = textwrap.dedent("""\
    import os, sys, time
    from pathlib import Path
    home = Path.home()
    print("INSTALLER", sys.argv[1:], sys.stdin.isatty(), sys.stdout.isatty(), os.getcwd())
    how = (home.parent / "state" / "installer")
    how = how.read_text().strip() if how.exists() else "all"
    args = sys.argv[1:]
    root = Path(args[args.index("--target") + 1]) if "--target" in args else home / "Garrick"
    name = input("What is your name?\\n> ")
    print("NAME [%s]" % name)
    if how == "nothing":
        sys.exit("Nothing was written.")
    (root / "System").mkdir(parents=True)
    (root / "AGENTS.md").write_text("x")
    if how == "wait":
        print("WRITING", flush=True)
        try:
            time.sleep(60)
        except KeyboardInterrupt:
            print("Stopped.")
            sys.exit(1)
    if how == "part":
        sys.exit(3)
    (root / "System" / "garrick-version.json").write_text("{}")
    if how == "late":
        sys.exit("The workspace is installed, but the example could not be added.")
    print("DONE")
    """)


def small_zip(installer=INSTALLER):
    """The same bytes at every call: a date of its own, since the script's hash and the download come from two calls."""
    out, one = io.BytesIO(), zipfile.ZipInfo("garrick/install.py", (2026, 1, 1, 0, 0, 0))
    one.external_attr = 0o600 << 16
    with zipfile.ZipFile(out, "w") as z:
        z.writestr(one, installer)
    return out.getvalue()


def released(data):
    """install.sh as a release publishes it for the zip `data` (tools/release_script.py makes the real one)."""
    text = case.SCRIPT.read_text(encoding="utf-8")
    return text.replace("{{VERSION}}", "0.115.0").replace("{{SHA256}}", hashlib.sha256(data).hexdigest()).replace("{{MEGABYTES}}", "13")


class Pasted(Mac):
    """install.sh as a person runs it, with a stand-in zip."""

    def script(self):
        return released(small_zip())

    def mac(self, **kw):
        made = super().mac(**kw)
        made.download(small_zip())
        return made

    def go(self, *args, mac=None):
        """Start it and press Return at its question."""
        return (mac or self.case).start(*args).until("Control-C to stop. ").type("\n")

    def nothing_left(self, mac=None):
        self.assertEqual([], (mac or self.case).left())


class TestTheCopyThatRuns(Pasted):
    def test_it_differs_from_the_shipped_text_in_the_named_lines_only(self):
        shipped, copy = self.case.script.split("\n"), self.case.copy().split("\n")
        self.assertEqual(len(shipped), len(copy))
        changed = [a.strip().split("=")[0] for a, b in zip(shipped, copy) if a != b]
        self.assertEqual(sorted(case.SEAMS), sorted(changed))

    def test_no_named_line_reads_a_variable(self):
        for name, value in case.SEAMS.items():
            self.assertRegex(value, r"^(/[A-Za-z0-9/-]+|[0-9]+)$", name)

    def test_half_of_the_script_runs_nothing(self):
        text = self.case.copy().rstrip("\n")
        cuts = [m.start() for m in re.finditer("\n", text)][::7] + list(range(len(text) - 40, len(text)))
        for cut in cuts:
            r = self.case.pipe(text=text[:cut])
            self.assertNotIn("needs a Terminal window", r.stderr, "cut %d bytes before the end, it ran" % (len(text) - cut))
        self.assertEqual([], self.case.calls())
        self.nothing_left()


class TestAnInstall(Pasted):
    def test_the_tools_are_there(self):
        run = self.go("--target", str(self.case.home / "Elsewhere"), "--example")
        run.until("name?").type("Robin\n")
        self.assertEqual(0, run.end(), run.text)
        self.assertIn("INSTALLER ['--target', '%s', '--example'] True True %s" % (self.case.home / "Elsewhere", self.case.home), run.text)
        self.assertIn("workspace in ~/Elsewhere", run.text)
        self.assertIn("github.com/iamvenuti/garrick, about 13 MB, into", run.text)
        self.assertNotIn("Apple's", run.text)
        self.assertEqual(["xcode-select -p"], self.case.calls("xcode-select"))
        (call,) = self.case.calls("curl")
        self.assertTrue(call.endswith(" https://github.com/iamvenuti/garrick/releases/download/v0.115.0/garrick.zip"), call)
        self.assertIn("--proto =https --proto-redir =https", call)
        self.assertEqual([], [p for p in self.case.left() if p.startswith("temp")])

    def test_a_home_folder_with_a_space_an_apostrophe_or_a_dollar(self):
        for home in ("Robin Hale", "Robin's \"Mac\"", "a$HOME `b` *"):
            mac = self.mac(home=home)
            run = self.go(mac=mac)
            run.until("name?").type("Robin\n")
            self.assertEqual(0, run.end(), run.text)
            self.assertTrue((mac.home / "Garrick" / "System" / "garrick-version.json").is_file())
            self.assertIn("workspace in ~/Garrick and", run.text)
            self.assertEqual([], [p for p in mac.left() if p.startswith("temp")])

    def test_only_return_goes_on(self):
        for typed in ("n\n", "y\n", " \n", "\x04"):
            run = self.case.start().until("Control-C to stop. ").type(typed)
            self.assertEqual(1, run.end())
            self.assertIn("Stopped. Nothing was changed on this Mac.", run.text)
        self.assertEqual([], self.case.calls("curl"))
        self.nothing_left()

    def test_a_return_typed_too_early_answers_nothing(self):
        run = self.case.start().type("\n\n").until("Control-C to stop. ")
        time.sleep(1.5)
        self.assertEqual([], self.case.calls("curl"))
        run.interrupt()
        self.assertEqual(130, run.end())

    def test_returns_typed_during_the_download_do_not_answer_the_installer(self):
        (self.case.at / "curl-first").write_text("echo DOWNLOADING; /bin/sleep 1\n")
        run = self.go().until("DOWNLOADING").type("\n\n\n")
        run.until("name?").type("Robin\n")
        self.assertEqual(0, run.end())
        self.assertIn("NAME [Robin]", run.text)

    def test_the_name_before_the_options_may_be_left_out(self):
        argv = self.case.argv(["--target", str(self.case.home / "Elsewhere")])
        argv.remove("garrick")
        run = case.Terminal(argv, self.case.env, self.case.home)
        run.until("Control-C to stop. ").type("\n").until("name?").type("Robin\n")
        self.assertEqual(0, run.end())
        self.assertTrue((self.case.home / "Elsewhere" / "AGENTS.md").is_file())


class TestWhatStopsIt(Pasted):
    """Each stops before a question, a download or a call to Apple's installer."""

    def stopped(self, words, *args, mac=None):
        mac = mac or self.case
        before = mac.left()
        run = mac.start(*args)
        self.assertEqual(1, run.end(20), run.text)
        self.assertIn(words, run.text)
        self.assertNotIn("Control-C to stop", run.text)
        self.assertEqual([], mac.calls())
        self.assertEqual(before, mac.left())
        return run.text

    def workspace(self, at, stamp=True):
        (at / "System").mkdir(parents=True)
        (at / "AGENTS.md").write_text("x")
        if stamp:
            (at / "System" / "garrick-version.json").write_text("{}")

    def test_a_workspace_is_there(self):
        self.workspace(self.case.home / "Garrick")
        self.assertIn('ask your assistant to "update Garrick"', self.stopped("~/Garrick is already a Garrick workspace"))
        self.assertIn("already a Garrick workspace", self.case.pipe().stderr, "said first, with no terminal too")

    def test_a_workspace_is_at_the_target(self):
        self.workspace(self.case.home / "Else where")
        for args in (("--target", str(self.case.home / "Else where")), ("--target=~/Else where",), ("--targ", "Else where"),
                     ("--example", "--t", "~/Else where")):
            self.stopped("~/Else where is already a" if "Else where" != args[-1] else "Else where is already a", *args)

    def test_a_part_of_a_workspace_is_there(self):
        self.workspace(self.case.home / "Garrick", stamp=False)
        self.assertIn("If another install is running", self.stopped("holds part of a Garrick workspace"))

    def test_somebodys_own_folder_or_file_is_there(self):
        (self.case.home / "Garrick").mkdir()
        (self.case.home / "Garrick" / ".mine").write_text("x")
        self.assertIn("garrick --target ~/Garrick-workspace", self.stopped("is not an empty folder"))
        mac = self.mac()
        (mac.home / "Garrick").write_text("x")
        self.stopped("is not an empty folder", mac=mac)

    def test_an_empty_folder_does_not_stop_it(self):
        (self.case.home / "Garrick").mkdir()
        (self.case.home / "Garrick" / ".DS_Store").write_text("x")
        self.assertEqual(130, self.case.start().until("Control-C to stop. ").interrupt().end())

    def test_an_update_is_not_for_this_command(self):
        for words in (("--update", "~/Garrick"), ("--allowlist", "~/Garrick"), ("--target", "--update", "X"),
                      ("--t", "--update", "2026-01-01", "X", "--band"), ("--target", "--allowlist", "X"), ("--target=X", "--upd"),
                      ("--config", "--update", "X"), ("--example", "X", "--update")):
            self.stopped("only installs Garrick", *words)

    def test_no_terminal(self):
        text = self.case.copy()
        for r in (self.case.pipe("\n\n\n"),
                  subprocess.run(self.case.argv(text="x")[:4] + ["-s"], input=text, env=self.case.env, cwd=str(self.case.home),
                                 capture_output=True, text=True, timeout=60, start_new_session=True)):
            self.assertEqual(1, r.returncode)
            self.assertIn("needs a Terminal window", r.stderr)
            self.assertIn('  /bin/bash -c "$(curl -fsSL https://github.com/iamvenuti/garrick/releases/latest/download/install.sh)"\n', r.stderr)
        self.assertEqual([], self.case.calls())
        self.nothing_left()

    def test_the_repositorys_copy_names_no_release(self):
        self.stopped("releases/latest/download/install.sh", mac=self.mac(script=case.SCRIPT.read_text(encoding="utf-8")))

    def test_a_copy_whose_release_or_hash_has_not_the_form_of_one(self):
        """An empty hash would equal shasum's empty answer, if shasum ever gave one."""
        sha = hashlib.sha256(small_zip()).hexdigest()
        for old, new in ((sha, ""), (sha, sha[:-1]), (sha, sha + "0"), (sha, "g" + sha[1:]), ("version='0.115.0'", "version=''"),
                         ("version='0.115.0'", "version='0.115'"), ("version='0.115.0'", "version='0.115.0/../x'"),
                         ("version='0.115.0'", "version='latest'"),
                         ("megabytes='13'", "megabytes=''"), ("megabytes='13'", "megabytes='13 MB'"), ("megabytes='13'", "megabytes='{{MEGABYTES}}'")):
            self.assertIn(old, self.script())
            self.stopped("names no release", mac=self.mac(script=self.script().replace(old, new)))

    def test_root_and_another_system(self):
        for was, now, words in (("$(/usr/bin/id -u)", "0", "without sudo"), ("$(/usr/bin/uname -s)", "Linux", "this is not one")):
            script = self.script()
            self.assertEqual(1, script.count(was))
            self.stopped(words, mac=self.mac(script=script.replace(was, now)))


class TestApplesTools(Pasted):
    tools = False

    def test_they_are_missing_and_then_installed(self):
        run = self.case.start().until("ask Apple's installer").until("Control-C to stop. ")
        self.assertEqual(["xcode-select -p"], self.case.calls())
        run.type("\n").until("Command Line Tools.\n\n").until("note: install requested").until("\n.")
        self.assertEqual(["xcode-select --install"], [c for c in self.case.calls("xcode-select") if "-p" not in c])
        self.case.tools_come(("git",))                      # git alone, half way
        run.until(".").until(".")
        self.assertEqual([], self.case.calls("curl"))
        self.case.tools_come()
        run.until("tools are there.").until("name?").type("Robin\n")
        self.assertEqual(0, run.end(), run.text)
        self.assertNotIn("OPENED", self.case.log.read_text(), "git or python3 was called before the tools were there")

    def test_the_window_is_cancelled_and_the_wait_ends(self):
        self.case.waits["wait_seconds"] = 2
        run = self.go()
        self.assertEqual(1, run.end())
        self.assertIn("No window, or you closed it?", run.text)
        self.assertIn("ask the IT team", run.text)
        self.assertIn("run the same command again:\n  /bin/bash -c", run.text)
        self.assertNotIn("OPENED", self.case.log.read_text())
        self.assertEqual([], self.case.calls("curl"))
        self.nothing_left()

    def test_the_real_wait_is_thirty_minutes(self):
        self.assertEqual("1800", case.SEAMS["wait_seconds"])

    def test_control_c_during_the_wait(self):
        run = self.go().until("note: install requested").until("\n.")
        run.interrupt()
        self.assertEqual(130, run.end())
        self.assertIn("Garrick is not installed", run.text)
        self.nothing_left()

    def test_a_workspace_that_came_during_the_wait_is_left(self):
        run = self.go().until("this waits for it")
        (self.case.home / "Garrick" / "System").mkdir(parents=True)
        (self.case.home / "Garrick" / "AGENTS.md").write_text("mine")
        self.case.tools_come()
        self.assertEqual(1, run.end())
        self.assertIn("holds part of", run.text)
        self.assertEqual([], self.case.calls("curl"))

    def test_the_licence_of_xcode(self):
        self.case.tools_come()
        self.case.says("git", "You have not agreed to the Xcode license agreements.", 69)
        run = self.go()
        self.assertEqual(1, run.end())
        self.assertIn("  You have not agreed to the Xcode license agreements.\nIf that is about", run.text)
        self.assertEqual([], self.case.calls("curl"))
        self.nothing_left()

    def test_the_licence_of_an_xcode_that_came_during_the_wait(self):
        run = self.go().until("this waits for it")
        self.case.says("git", "You have not agreed to the Xcode license agreements.", 69)
        self.case.tools_come()
        self.assertEqual(1, run.end(20))
        self.assertIn("open Xcode once and agree to it", run.text)

    def test_an_old_python(self):
        self.case.tools_come()
        self.case.says("python3", "", 1)
        run = self.go()
        self.assertEqual(1, run.end())
        self.assertIn("Python 3.9 or later", run.text)
        self.nothing_left()

    def test_the_mac_looks_for_the_tools_where_they_are_not(self):
        self.case.tools_come()
        (self.case.at / "tools-are-at").write_text(str(self.case.folder / "gone"))
        run = self.case.start()
        self.assertEqual(1, run.end())
        self.assertIn("xcode-select --reset", run.text)
        self.nothing_left()


class TestTheDownload(Pasted):
    def fails(self, words, tries):
        run = self.go()
        self.assertEqual(1, run.end(), run.text)
        self.assertIn(words, run.text)
        self.assertNotIn("INSTALLER", run.text)
        self.assertEqual(tries, len(self.case.calls("curl")))
        self.nothing_left()

    def test_no_network(self):
        (self.case.at / "curl-code").write_text("6")
        self.fails("could not be downloaded (curl's error 6)", 3)

    def test_a_download_cut_in_the_middle(self):
        (self.case.at / "curl-first").write_text("head -c 50 '%s/download' > \"$out\"; exit 18\n" % self.case.at)
        self.fails("could not be downloaded (curl's error 18)", 3)

    def test_a_network_that_comes_back(self):
        (self.case.at / "curl-first").write_text("[ -f '%s/once' ] || { : > '%s/once'; exit 7; }\n" % (self.case.at, self.case.at))
        run = self.go().until("name?").type("Robin\n")
        self.assertEqual(0, run.end())

    def test_a_wrong_hash_and_a_short_file_that_curl_calls_whole(self):
        for data in (small_zip("print('OTHER')"), small_zip()[:-9], b""):
            self.case.log.write_text("")
            self.case.download(data)
            self.fails("not the file this command expects", 1)

    def test_a_full_disk(self):
        (self.case.at / "curl-code").write_text("23")
        self.fails("free space", 1)

    def test_no_temporary_folder(self):
        self.case.temp.chmod(0o500)
        self.addCleanup(self.case.temp.chmod, 0o700)
        self.fails("No temporary folder", 0)

    def test_control_c_and_a_closed_window_during_the_download(self):
        (self.case.at / "curl-first").write_text("echo HALF > \"$out\"; echo DOWNLOADING; exec /bin/sleep 30\n")
        run = self.go().until("DOWNLOADING")
        self.assertTrue([p for p in self.case.left() if p.endswith("garrick.zip")])
        run.interrupt()
        self.assertEqual(130, run.end(20))
        self.assertIn("the download was removed", run.text)
        self.nothing_left()
        run = self.go().until("DOWNLOADING")
        run.hang_up()
        self.assertEqual(129, run.end(20))
        self.nothing_left()


class TestAfterTheInstaller(Pasted):
    def run_it(self, how, *args):
        (self.case.at / "installer").write_text(how)
        run = self.go(*args).until("name?").type("Robin\n")
        return run

    def no_temporary_folder(self):
        self.assertEqual([], [p for p in self.case.left() if p.startswith("temp")])

    def test_its_exit_code_is_the_scripts_and_what_is_left_is_said(self):
        for how, code, words in (("nothing", 1, "Garrick is not installed in ~/Garrick"), ("part", 3, "~/Garrick holds part of"),):
            run = self.run_it(how)
            self.assertEqual(code, run.end())
            self.assertIn(words, run.text)
            self.no_temporary_folder()

    def test_a_workspace_whose_install_did_not_end_is_not_called_ready(self):
        """install.py writes the stamp before the root's first commit and the zones' commit checks."""
        run = self.run_it("late")
        self.assertEqual(1, run.end())
        self.assertIn("The install in ~/Garrick did not finish", run.text)
        self.assertIn("python3 System/tools/check.py --install-hooks", run.text)
        self.assertIn("move it to the Trash", run.text)
        self.assertNotIn("set up Garrick", run.text)

    def test_control_c_in_the_installer(self):
        run = self.run_it("wait").until("WRITING").interrupt()
        self.assertEqual(130, run.end(20))
        self.assertIn("holds part of", run.text)
        self.no_temporary_folder()

    def test_a_window_closed_on_the_installer(self):
        run = self.run_it("wait").until("WRITING").hang_up()
        self.assertEqual(129, run.end(20))
        self.no_temporary_folder()

    def test_run_twice_and_two_at_once(self):
        (self.case.at / "installer").write_text("wait")
        first = self.go().until("name?")
        second = self.go().until("name?")               # both asked before either wrote
        first.type("Robin\n").until("WRITING")
        third = self.case.start()
        self.assertEqual(1, third.end())
        self.assertIn("If another install is running, let it finish", third.text)
        second.type("Robin\n")
        self.assertEqual(1, second.end())                # the stand-in's mkdir, as install.py's check, refuses the folder
        self.assertIn("If another install is running, let it finish", second.text)
        self.assertEqual(1, len([p for p in self.case.left() if p.startswith("temp/garrick-install") and p.count("/") == 1]),
                         "the second removed its own folder and left the first's")
        first.interrupt()
        self.assertEqual(130, first.end())
        self.no_temporary_folder()


class TestTheSameWorkspace(Mac):
    """A workspace the command makes and one made from the ZIP, with the same answers, are the same, file by file. The zip is
    this commit's, made as a release makes it, and the script is the one tools/release_script.py makes for it."""

    # What holds the time of its own run, and so differs between any two installs: only its presence is compared.
    TIMED = re.compile(r"^System/generated/|/?\.git/(index|logs/.*|objects/.*|refs/heads/.*|info/refs|COMMIT_EDITMSG)$")

    def answers(self, run):
        run.until("What is your name?").type("Robin Hale\n").until("without asking each time?").type("\n")
        run.until("Go ahead?").type("\n")
        self.assertEqual(0, run.end(900), run.text)
        return run.text

    def files(self, root):
        out = {}
        for path in sorted(root.rglob("*")):
            rel = str(path.relative_to(root))
            if path.is_symlink():
                out[rel] = "-> " + str(path.readlink() if hasattr(path, "readlink") else __import__("os").readlink(str(path)))
            elif path.is_dir():
                if not re.search(r"(^|/)\.git/objects/", rel):
                    out[rel] = "folder %o" % (path.stat().st_mode & 0o777)
            elif re.search(r"(^|/)\.git/objects/", rel):
                continue
            elif self.TIMED.search(rel):
                out[rel] = "there"
            else:
                out[rel] = "%o %s" % (path.stat().st_mode & 0o777, hashlib.sha256(path.read_bytes()).hexdigest())
        return out

    def history(self, root):
        """What each repository holds, without the ids of commits, which hold the time."""
        def git(at, *args):
            return subprocess.run(["git", "-C", str(at), *args], capture_output=True, text=True, check=True).stdout
        return {str(at.parent.relative_to(root)): (git(at.parent, "log", "--format=%an %ae %s"), git(at.parent, "ls-files", "-s"),
                                                   git(at.parent, "status", "--porcelain"))
                for at in sorted(root.rglob(".git"))}

    def test_file_by_file(self):
        zpath = self.case.folder / "garrick.zip"
        subprocess.run(["git", "archive", "--format=zip", "--prefix=garrick/", "-o", str(zpath), "HEAD"], cwd=str(case.REPO), check=True)
        made = self.case.folder / "install.sh"
        subprocess.run([sys.executable, str(case.REPO / "tools" / "release_script.py"), "0.115.0", str(zpath), str(made)], check=True,
                       stdout=subprocess.DEVNULL)
        self.case.script = made.read_text(encoding="utf-8")
        self.case.download(zpath.read_bytes())
        said = self.answers(self.case.start().until("Control-C to stop. ").type("\n"))
        self.assertIn("Your workspace is ready at %s" % (self.case.home / "Garrick"), said)
        self.assertEqual(["home/Garrick"], [p for p in self.case.left() if p.count("/") == 1], "nothing else in either folder")
        self.assertEqual([], self.case.calls("open") + self.case.calls("launchctl") + self.case.calls("sudo"))
        for path in (self.case.home / "Garrick").rglob("*"):
            if path.is_file() and not path.is_symlink():
                self.assertNotIn(b"garrick-install.", path.read_bytes(), path)
        first = self.case.folder / "first"
        (self.case.home / "Garrick").rename(first)

        downloads = self.case.home / "Downloads"
        downloads.mkdir()
        subprocess.run(["/usr/bin/ditto", "-x", "-k", str(zpath), str(downloads)], check=True)     # as Finder unpacks it
        argv = self.case.argv(text='cd "$HOME/Downloads/garrick" && /usr/bin/python3 install.py')
        self.answers(case.Terminal(argv, self.case.env, self.case.home))
        second = self.case.home / "Garrick"
        one, two = self.files(first), self.files(second)
        self.assertGreater(len(one), 500)
        self.assertEqual({}, {k: (one.get(k), two.get(k)) for k in set(one) | set(two) if one.get(k) != two.get(k)})
        self.assertIn(".claude/settings.json", one)                    # the permission rules, compared as every file
        self.assertEqual(self.history(first), self.history(second))

        # What the script tells a person whose install stopped before the commit checks were in place: it puts them all back.
        hooks = [repo / ".git" / "hooks" / "pre-commit" for repo in (second / "Wikis", second / "Zones" / "Work", second / "Zones" / "Personal")]
        before = [h.read_bytes() for h in hooks]
        for hook in hooks:
            hook.unlink()
        r = subprocess.run(["/usr/bin/python3", "System/tools/check.py", "--install-hooks"], cwd=str(second), env=self.case.env,
                           capture_output=True, text=True)
        self.assertEqual((0, before), (r.returncode, [h.read_bytes() for h in hooks if h.is_file()]), r.stderr)


if __name__ == "__main__":
    unittest.main()
