"""tools/release_script.py, which makes the install.sh a release publishes (#1065), and what the text of install.sh must
hold. Nothing here runs install.sh: test_install_sh.py does, on a Mac.

    python3 -m unittest test_release_script
"""

from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import io
import os
import re
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.dont_write_bytecode = True
REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / "install.sh"


def load():
    spec = importlib.util.spec_from_file_location("release_script", REPO / "tools" / "release_script.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


tool = load()


class Fill(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.text = SCRIPT.read_text(encoding="utf-8")

    def zip(self, script=None, version="commit: 0123abc\n", size=10_000_000, extra=(), drop=()):
        path = self.tmp / "garrick.zip"
        files = {"garrick/install.sh": self.text if script is None else script, "garrick/VERSION": version, "garrick/install.py": ""}
        files.update({n: "" for n in extra})
        with zipfile.ZipFile(path, "w") as z:
            for name, data in files.items():
                if name not in drop:
                    z.writestr(name, data)
            z.writestr("garrick/filler", os.urandom(size))
        return path

    def run_tool(self, *args):
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            return tool.main([str(a) for a in args]), err.getvalue()

    def test_only_the_three_lines_change_and_they_are_the_zips(self):
        z, out = self.zip(), self.tmp / "install.sh"
        self.assertEqual((0, ""), self.run_tool("0.115.0", z, out))
        before, after = self.text.split("\n"), out.read_text(encoding="utf-8").split("\n")
        self.assertEqual(len(before), len(after))
        self.assertEqual(["  version='0.115.0'", "  sha256='%s'" % hashlib.sha256(z.read_bytes()).hexdigest(), "  megabytes='10'"],
                         [b for a, b in zip(before, after) if a != b])
        self.assertEqual((0, ""), self.run_tool("0.115.0", z, out, "--check"))

    def test_the_size_it_names_is_the_zips_whatever_that_is(self):
        """The README's recording makes the zip larger at the last moment: the release must not stop on a number in the script."""
        for size, said in ((12_400_000, "12"), (15_700_000, "16"), (1_000, "1")):
            z, out = self.zip(size=size), self.tmp / ("install-%s.sh" % said)
            self.assertEqual((0, ""), self.run_tool("0.115.0", z, out))
            text = out.read_text(encoding="utf-8")
            self.assertIn("\n  megabytes='%s'\n" % said, text)
            out.write_text(text.replace("megabytes='%s'" % said, "megabytes='99'"))
            self.assertEqual(1, self.run_tool("0.115.0", z, out, "--check")[0])
        self.assertNotRegex(self.text, r"[0-9]+ MB", "the size stands nowhere by hand")

    def test_it_refuses_a_placeholder_that_is_not_there_exactly_once(self):
        for word in ("{{VERSION}}", "{{SHA256}}", "{{MEGABYTES}}"):
            for script in (self.text.replace(word, "x"), self.text + "# " + word + "\n", self.text.replace("'%s'" % word, '"%s"' % word)):
                code, said = self.run_tool("0.115.0", self.zip(script), self.tmp / "out")
                self.assertEqual(1, code)
                self.assertIn(word, said)
        self.assertEqual(1, self.run_tool("0.115.0", self.zip(self.text + "# {{OTHER}}\n"), self.tmp / "out")[0])
        self.assertFalse((self.tmp / "out").exists())

    def test_it_refuses_what_is_no_release(self):
        for version, kw in (("v0.115.0", {}), ("0.115", {}), ("0.115.0", {"version": "commit: $Format:%h$\n"}),
                            ("0.115.0", {"extra": ("elsewhere/x",)}), ("0.115.0", {"extra": ("garrick/../x",)}),
                            ("0.115.0", {"drop": ("garrick/install.py",)}), ("0.115.0", {"drop": ("garrick/install.sh",)}),
                            ("0.115.0", {"script": self.text + "if\n"})):
            self.assertEqual(1, self.run_tool(version, self.zip(**kw), self.tmp / "out")[0], (version, kw.keys()))
        self.assertFalse((self.tmp / "out").exists())

    def test_it_never_writes_over_a_file_and_the_check_sees_another_script(self):
        z, out = self.zip(), self.tmp / "install.sh"
        out.write_text("mine")
        self.assertEqual(1, self.run_tool("0.115.0", z, out)[0])
        self.assertEqual("mine", out.read_text())
        self.assertEqual(1, self.run_tool("0.115.0", z, out, "--check")[0])


class Text(unittest.TestCase):
    """What a reader of install.sh is told, held against its text."""

    def setUp(self):
        self.text = SCRIPT.read_text(encoding="utf-8")
        self.code = "\n".join(l for l in self.text.split("\n") if not l.lstrip().startswith("#"))

    def test_one_function_and_one_call_on_the_last_line(self):
        self.assertTrue(self.code.lstrip().startswith("garrick_install() {\n"))
        self.assertTrue(self.text.endswith('\n}\n\n{ garrick_install "$@"; }\n'))
        self.assertEqual([], [l for l in self.code.split("\n") if l and not l.startswith((" ", "garrick_install() {", "}", "{ garrick_install"))])

    def test_every_program_is_named_by_its_full_path(self):
        self.assertEqual([], re.findall(r"(?m)^\s*(?:curl|git|python3?|unzip|rm|sleep|mktemp|shasum|open|xcode-select) ", self.code))

    def test_no_sudo_no_profile_no_homebrew_no_eval(self):
        for word in (r"\bbrew\b", r"\.zshrc|\.bash_profile|\.zprofile|\.profile", r"\beval\b", r"\bsource\b", r"--insecure| -k ", "http://"):
            self.assertIsNone(re.search(word, self.code), word)
        for line in self.code.split("\n"):
            if "sudo" in line:
                self.assertRegex(line, r"""['"].*sudo""", "sudo stands only in words that are printed")
                self.assertNotRegex(line, r"^\s*sudo|[;&|(]\s*sudo")

    def test_the_download_names_one_address_which_no_variable_of_the_session_changes(self):
        self.assertEqual(["https://github.com/iamvenuti/garrick/releases"], re.findall(r"releases=(\S+)", self.code))
        self.assertEqual({"HOME", "TMPDIR"}, set(re.findall(r"\$\{?([A-Z][A-Z_0-9]*)", self.code)))

    def test_only_the_harness_runs_it(self):
        """A run outside install_sh_case.py would reach this Mac: Apple's installer, the real home, the app."""
        known = {"tests/install_sh_case.py", "tests/test_install_sh.py", "tests/acceptance/run.py",      # through the harness
                 "tests/test_release_script.py", "tools/release_script.py", "tests/shard.py", "tests/test_outside_parts.py", "tests/test_docs.py"}      # read or name it only
        found = {p.relative_to(REPO).as_posix() for top in ("tests", "tools", "examples", ".github", "template", "extras")
                 for p in (REPO / top).rglob("*") if p.suffix in (".py", ".sh", ".yml", ".yaml", ".swift") and p.is_file()
                 and re.search(r"(?<![\w-])install\.sh\b", p.read_text(encoding="utf-8", errors="replace"))}
        self.assertEqual(set(), found - known)
        for name in ("tests/test_install_sh.py", "tests/acceptance/run.py"):
            text = (REPO / name).read_text(encoding="utf-8")
            self.assertIn("import install_sh_case as case", text)

    def test_line_endings_stay(self):
        r = subprocess.run(["git", "check-attr", "eol", "install.sh"], cwd=str(REPO), capture_output=True, text=True)
        self.assertIn("eol: lf", r.stdout)
        self.assertNotIn(b"\r", SCRIPT.read_bytes())


if __name__ == "__main__":
    unittest.main()
