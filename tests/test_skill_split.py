"""A skill split into one reference per request (#941): the core keeps every wall rule its references hold, and every
phrase the description names leads to a reference file that exists. A session may open the core and never a reference,
so a rule that decides what crosses a wall may not live only there. The threads skill was split earlier (#512) in a shape
of its own, with its wall check as a reference, and is not held here.
"""
import re
import unittest
from pathlib import Path

SKILLS = Path(__file__).resolve().parent.parent / "template" / "System" / "skills"
SPLIT = ("intake", "meetings", "todo")

# What makes a paragraph a wall rule.
WALL = re.compile(r"\bwall(s|ed)?\b|--no-verify|\bguess\w*\s+(a|the|which)\s+zone|only\s+if\s+it\s+sits\s+in\s+this\s+zone|in\s+this\s+zone\s+only|never\s+two\s+in\s+one\s+pass|only\s+the\s+zones|another\s+zone|inside\s+this\s+zone"
                  r"|never\s+copied\s+into|several\s+parties|one\s+party\s+at\s+a\s+time|unfiltered\s+record|page's\s+`zone:`|destination\s+in\s+two\s+zones|only\s+in\s+that\s+zone|no\s+zone\s+may",
                  re.I)
ITEM = re.compile(r"^\s*(?:[-*]|\d+\.)\s+")


def paragraphs(text):
    """Each paragraph, list item and fenced block, with its white space folded."""
    out, cur, fence = [], [], False
    for line in text.split("\n") + [""]:
        if line.strip().startswith("```"):
            fence = not fence
        if not fence and (not line.strip() or line.startswith("#") or ITEM.match(line)):
            if cur:
                out.append(" ".join(" ".join(cur).split()))
            cur = []
            if not line.strip() or line.startswith("#"):
                continue
        cur.append(line)
    return out


def missing_walls(core, reference):
    folded = " ".join(core.split())
    return [p for p in paragraphs(reference) if WALL.search(p) and p not in folded]


def phrases(core):
    description = " ".join(core.split("---", 2)[1].split())
    used = description.split("when the user says", 1)[1].split("Also use", 1)[0]
    return [" ".join(p.split()) for p in re.findall(r'"([^"]+)"', used)]


def routes(core):
    """{request cell: reference path} from the table under *Which reference to read*."""
    table = core.split("\n## Which reference to read\n", 1)[1].split("\n## ", 1)[0]
    return dict(re.findall(r"^\| (.+?) \| `(reference/[\w-]+\.md)` \|$", table, re.M))


class SplitSkillTest(unittest.TestCase):
    def each(self):
        for name in SPLIT:
            folder = SKILLS / name
            yield name, folder, (folder / "SKILL.md").read_text(encoding="utf-8"), sorted((folder / "reference").glob("*.md"))

    def test_no_wall_rule_lives_only_in_a_reference(self):
        for name, _, core, references in self.each():
            self.assertTrue(references, name)
            for reference in references:
                self.assertEqual([], missing_walls(core, reference.read_text(encoding="utf-8")), "%s/%s" % (name, reference.name))

    def test_the_check_sees_a_wall_rule_the_core_does_not_hold(self):
        rule = "- A page of another walled zone is left out."
        self.assertEqual([rule], missing_walls("# Core\n\nNothing here.\n", "## Steps\n\n%s\n" % rule))
        self.assertEqual([], missing_walls("# Core\n\n%s\n" % rule, "## Steps\n\n%s\n" % rule))

    def test_every_spoken_phrase_leads_to_a_reference_file(self):
        for name, folder, core, references in self.each():
            table, said = routes(core), phrases(core)
            self.assertTrue(said, name)
            for phrase in said:
                found = [path for cell, path in table.items() if '"%s"' % phrase in cell]
                self.assertEqual(1, len(found), "%s: %r leads to %s" % (name, phrase, found or "no reference"))
                self.assertTrue((folder / found[0]).is_file(), found[0])
            self.assertEqual(sorted("reference/" + r.name for r in references), sorted(set(table.values())), name)

    def test_a_split_skill_is_held_here(self):
        split = sorted(p.parent.name for p in SKILLS.glob("*/reference") if p.parent.name != "threads")
        self.assertEqual(sorted(SPLIT), split)


if __name__ == "__main__":
    unittest.main()
