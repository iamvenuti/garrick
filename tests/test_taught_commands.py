"""The commands of the ordinary way run with no approval (#1041).

Open, wrap, checkpoint, file, brief and the inbox: every command that their skills teach has the form of a rule that the
installer writes for Claude Code, one command at a time. A rule matches the start of one plain command, so a `cd` in front, a
pipe or a here-document makes the assistant ask, on somebody's first day.
"""
import re
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
import install  # noqa: E402

SKILLS = REPO / "template" / "System" / "skills"
WAYS = {"open": "threads/reference/open.md", "wrap": "threads/reference/wrap.md", "checkpoint": "threads/reference/checkpoint.md",
        "file": "meetings/reference/file.md", "brief": "meetings/reference/prep.md", "inbox": "intake/reference/process.md",
        "a note to yourself": "intake/reference/note.md", "the actions": "todo/reference/distil.md"}
CORES = ("threads", "meetings", "intake", "todo")
# The three rules that 0.113.0 adds to those of claude_allow_rules (#1041), and no more.
ADDED = ("Bash(python3 System/tools/wrap.py:*)", "Bash(python3 System/tools/recover.py offer:*)", "Bash(python3 System/tools/recall.py related:*)")
# What these files name and still asks, or is never run by the assistant: each with why.
ASKS = {
    "python3 System/tools/recover.py save": "only on the user's yes to work nobody wrapped",
    "python3 System/tools/history.py apply": "the wrap tool runs it; the assistant never does",
    "python3 System/tools/wrap_lock.py end --abandon": "only after a wrap that was killed",
    "python3 System/tools/machine.py": "only where a deliverable goes to a shared folder",
}


def commands(text):
    """Each command a page gives: a line of a shell block, with the lines a backslash joins; and one named in the text."""
    out = []
    for block in re.findall(r"^ *```sh\n(.*?)^ *```", text, re.S | re.M):
        out += [" ".join(line.split()) for line in re.sub(r"\\\n\s*", "\\\\ ", block).split("\n") if line.strip()]
    prose = re.sub(r"^ *```.*?^ *```", "", text, flags=re.S | re.M)
    out += [" ".join(c.split()) for c in re.findall(r"`((?:python3|git|echo|printf|cat|cd)\s[^`]+)`", prose)]
    return [c for c in out if not re.match(r"git (add -A|status|commit|checkout --)$", c)]           # a word about git, no command


def plain(command):
    """The command with what stands for a name put in, and what is inside quotes left out."""
    named = command.replace("<Zone>", "Work").replace("<zone>", "Work")
    return named, re.sub(r"\"[^\"]*\"|'[^']*'", "Q", re.sub(r"<[A-Za-z][^<>]*>", "name", named))


def why_it_asks(command, rules):
    named, bare = plain(command)
    if re.search(r"[|;&`]|<<|\$\(|\\", bare) or bare.startswith("cd "):
        return "more than one plain command"
    if "<" in bare and not re.search(r"^python3 System/tools/(wrap\.py|scaffold\.py checkpoint) < \S*/\.wrap-\w+\.json$", bare):
        return "it reads a file that is no request file"
    if any(named == r or named.startswith(r + " ") for r in rules):
        return ""
    return "no rule starts it"


class TaughtCommands(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rules = [re.match(r"Bash\((.*):\*\)$", r).group(1) for r in list(install.claude_allow_rules(["Work"])) + list(ADDED)]

    def test_each_command_of_the_ordinary_way_has_the_form_of_a_rule(self):
        used = set()
        for way, path in WAYS.items():
            found = commands((SKILLS / path).read_text(encoding="utf-8"))
            for command in found:
                with self.subTest(way, command=command):
                    allowed = [k for k in ASKS if k in command]
                    used.update(allowed)
                    if not allowed:
                        self.assertEqual("", why_it_asks(command, self.rules))
        self.assertEqual(set(ASKS), used, "an exception that nothing names any more")

    def test_the_ways_teach_the_commands_the_first_day_needs(self):
        found = {way: "\n".join(commands((SKILLS / path).read_text(encoding="utf-8"))) for way, path in WAYS.items()}
        for way, needle in (("open", "scaffold.py checkpoint --read --zone Work"), ("open", "intake.py notes"), ("open", "recall.py related"),
                            ("open", "recover.py offer"), ("wrap", "wrap.py < Zones/Work/Acme/Threads/Pricing/.wrap-<eight random letters and digits>.json"),
                            ("checkpoint", "scaffold.py checkpoint < Zones/"), ("file", "ingest.py land"), ("file", 'git -C Wikis commit'),
                            ("brief", "git -C . commit"), ("inbox", "intake.py list")):
            self.assertIn(needle, found[way], way)

    def test_the_test_sees_the_forms_that_are_refused(self):
        for command in ("cd /w && python3 System/tools/check.py", "echo '{}' | python3 System/tools/scaffold.py checkpoint",
                        "python3 System/tools/wrap.py <<'EOF'", "git add -- System/context.md", "python3 System/tools/recover.py read --zone Work",
                        "python3 System/tools/check.py; ls", "python3 System/tools/wrap.py < notes.json", "python3 System/tools/recall.py build",
                        'git -C "Zones/<Zone>" push', "git -C Wikis add -- a \\ b"):
            self.assertNotEqual("", why_it_asks(command, self.rules), command)

    def test_each_skill_says_how_its_commands_are_run(self):
        for name in CORES:
            text = " ".join((SKILLS / name / "SKILL.md").read_text(encoding="utf-8").split())
            for needle in ("**One command at a time, as written, from the workspace root**", "no `cd`, `;`, `&&`, pipe or here-document, except where a reference gives one",
                           "Read files with your file tool, whole, never `cat` or `grep`."):
                self.assertIn(needle, text, name)


if __name__ == "__main__":
    unittest.main()
