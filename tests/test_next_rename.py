"""A rename and a deletion change only the list's lines that belong to the work they are asked for (#1082, R1)."""

import shutil
import subprocess
import sys
import unittest

from test_owners import Base, REPO, work, write

TOOLS = REPO / "template" / "System" / "tools"


class TestTheListFollows(Base):
    def setUp(self):
        super().setUp()
        shutil.copytree(TOOLS.parent / "templates", self.root / "System" / "templates")
        for args in (("init", "-q"), ("config", "user.name", "Sam Rivera"), ("config", "user.email", "sam@example.com"), ("config", "maintenance.auto", "false")):
            self.git(*args)
        hook = write(self.zone / ".git" / "hooks" / "pre-commit", "#!/bin/sh\n# Garrick wall check (a stand-in)\n")
        hook.chmod(0o755)

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.zone), *args], check=True, capture_output=True, text=True).stdout

    def run_tool(self, verb, *args):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "before")
        r = subprocess.run([sys.executable, str(TOOLS / "scaffold.py"), "--root", str(self.root), verb, "--zone", "Work", *args], capture_output=True, text=True)
        self.assertEqual(0, r.returncode, r.stderr + r.stdout)
        return [l[6:] for l in (self.zone / "Todo.md").read_text(encoding="utf-8").split("\n") if l.startswith("- [")]

    def test_a_rename_to_a_name_that_another_thread_has_writes_the_link_in_full(self):
        self.list("[[Fence]]: Send the plan #next", "[[Birch/Threads/Pricing/Pricing|Pricing]]: b")
        lines = self.run_tool("rename", "--project", "Acme", "--thread", "Fence", "--to", "Hedge")
        self.assertEqual("[[Hedge]]: Send the plan #next", lines[0])
        self.thread("Birch", "Border")
        lines = self.run_tool("rename", "--project", "Acme", "--thread", "Hedge", "--to", "Border")
        self.assertEqual("[[Acme/Threads/Border/Border|Border]]: Send the plan #next", lines[0])
        self.assertEqual(self.zone / "Acme" / "Threads" / "Border" / "Border.md", self.owners().of_line("- [ ] " + lines[0]))

    def test_a_rename_finds_its_lines_though_a_paper_has_the_threads_name(self):
        write(self.zone / "Acme" / "Sources" / "Fence.md", "# A paper\n")
        self.list("[[Fence]]: Send the plan")
        self.assertEqual(["[[Hedge]]: Send the plan"], self.run_tool("rename", "--project", "Acme", "--thread", "Fence", "--to", "Hedge"))

    def test_a_deletion_leaves_the_line_of_another_thread_that_names_it(self):
        self.list("[[Fence]]: a", "[[Acme]]: tell Dana that [[Fence]] is off", "[[Acme/Threads/Fence/Fence|Fence]]: c")
        self.assertEqual(["[[Acme]]: tell Dana that [[Fence]] is off"], self.run_tool("delete", "--project", "Acme", "--thread", "Fence", "--confirm", "Fence"))


if __name__ == "__main__":
    unittest.main()
