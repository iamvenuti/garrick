"""A skill split into one reference per request (#941): the core says which one to read, whole and before acting, and every
phrase the description names leads to a reference file that exists. A rule is written once (#1046): the wall rules of a request
stand in the reference that the request always loads, and what every request needs stands in the core. The threads skill was
split earlier (#512) in a shape of its own, with its wall check as a reference, and is not held here.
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


# The wall rules that a request loads with its reference, each by its first words. The core held a copy of them until 0.113.0.
RULES = {
    "intake/reference/note.md": (
        '- **A destination in two zones** is refused: a',
        "- **A note waiting in a zone's inbox** is",
    ),
    "intake/reference/process.md": (
        '6. **For project material, the project.** The candidates are',
        '- **Material that came by mail**: first the mail',
        '- **Material dropped as a file**: ```sh python3 System/skills/intake/intake.py',
        '- **A mail that is itself material**, only when',
        '**When a command refuses because of a wall, stop.**',
        '9. **Commit, one repository at a time.** Meetings and',
    ),
    "intake/reference/unattended.md": (
        '- **Write only where intake files things:** the inboxes,',
        '- **Never ask in the conversation.** An item you',
        '- **Something to read that names a party** is',
        '- **An item that is in the Meetings inbox',
    ),
    "meetings/reference/compact.md": (
        '4. **Then the rest, in batches**, of about fifty',
        "5. **Never touch** `raw/`, a page's `zone:` or `parties:`,",
    ),
    "meetings/reference/file.md": (
        '3. **The zone, never guessed.** The zone is what',
        '- Written: "Which zone is this?"',
        '- Spoken: "Which zone?" With two or three zones,',
        'Spoken: "Filed the call with Acme, 27 September. You',
        'A mail exchange is a conversation like any other,',
        '- `ask` empty: use the suggested parties as the',
        '- `ask` with a reason: ask in one line,',
        '- No match: "Which zone is the mail from',
        '- Webmail: "The mail from Pat is from a',
        '- Two walled zones: "Marta\'s mail copies both Acme',
        '- Wrong zone: "That\'s an Acme mail in the',
        '5. **File it.** ```sh python3 System/skills/intake/intake.py file-conversation --file "Zones/<Zone>/Inbox/<file>"',
        'Spoken: "Filed Dana\'s mail about the pallet forecast under',
    ),
    "meetings/reference/lint.md": (
        "5. **Open sections.** The script's list ends with every",
        '2. Read the index and a sample of the',
        '3. Write the report as `wiki/lint/<YYYY-MM-DD>.md`, a finding per',
        '4. **A finding only the user can settle**, such',
    ),
    "meetings/reference/prep.md": (
        '2. **Whose behalf this is for.** A wall is',
        '4. **Run the wall check**, exactly as the `threads`',
        '- A page missing `zone`: unfinished, leave it out,',
        '- A page whose `zone` is another walled zone',
        '- A `Todo.md` line of another walled zone, or',
        '- Nothing else backs this step up while the',
        '6. **If a wall held anything back, say so',
        "- Commit it in the zone's own repository, so",
        '7. **Save it only when asked**: on a yes',
        'A brief made for a project ends with one',
        'Nobody is asked for a tag, a thread name,',
        'And where material is in hand that names both,',
        '> These notes mention both, and they are in',
        '**Where that zone is open, or already holds somebody',      # #1073: a new party never joins another client on a plain yes
        "> Acme Corp isn't in your workspace yet, and Work already holds Birch.",
        '6. **On the yes, the two scripts, in this order.** Where the yes was for a zone',
        '5. **The same organisation in a second capacity: ask',
        '> Is this the same Acme Corp in another',
        'A yes writes the row in the other zone',
        '8. **Back to *Prep*, step 1.** The name now',
        'What this route never does: resolve two parties of',
        'Old pages fade out of working memory, by age,',
        '- **A page carrying `superseded:`** is never quoted as',
    ),
    "meetings/reference/questions.md": (
        '- **`zone` is that of the pages it comes',
        '1. List the files in `questions/` with `status: answered`.',
    ),
    "todo/reference/distil.md": (
        'lists what waits, each as its line and what',
        'A proposal the user declines is dropped the same',
    ),
    "todo/reference/followup.md": (
        '1. **Find the evidence, in code.** No model reads',
    ),
    "todo/reference/lines.md": (
        'A single line is not a sweep. Where `System/status/page_action.py`',
        "`todo-edit` keeps the line's thread, tags, sources and dates,",
        'It prints one sentence. A line that is not',
    ),
    "todo/reference/sweep.md": (
        '1. **Which zone.** The one named, or the one',
        '3. **Read what may hold actions**, in this zone',
        "8. **Commit**, in the zone's repository, `Todo.md` and `archive/`",
        'The nightly sweep sends it, not this skill (the',
    ),
}
# What the core says for every request of its skill.
CORE = {
    "intake": ("**Check the zone before anything goes into a project.**", "say only the sentence under *Zones and walls*", "Never guess which zone",
               "A transcript for two walled zones is a question"),
    "meetings": ("## A conversation that touches two walled zones", "**It never guesses the zone.**", "**It never decides a wall for the user.**"),
    "todo": ("**It never reads another zone's pages** for this zone's list",),
}
READ_IT = ("**whole, every time, before you act**. The wall rules of that request stand there, and nowhere else.")


def repeats(core, reference):
    """The paragraphs of eight words or more that stand in both."""
    held = set(paragraphs(core))
    return [p for p in paragraphs(reference) if p in held and len(p.split()) >= 8]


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

    def test_each_wall_rule_stands_in_the_file_its_request_loads(self):
        files = {"%s/reference/%s" % (name, r.name) for name, _, _, references in self.each() for r in references}
        self.assertEqual(files, set(RULES))
        for path, rules in RULES.items():
            text = paragraphs((SKILLS / path).read_text(encoding="utf-8"))
            for rule in rules:
                self.assertEqual(1, len([p for p in text if p.startswith(rule)]), "%s: %s" % (path, rule))
        for name, _, core, _ in self.each():
            for rule in CORE[name]:
                self.assertIn(rule, " ".join(core.split()), name)

    def test_a_wall_rule_added_to_a_reference_is_named_here(self):
        """So that a new one is seen by whoever moves the text next."""
        for path, rules in RULES.items():
            for p in paragraphs((SKILLS / path).read_text(encoding="utf-8")):
                if WALL.search(p):
                    self.assertTrue(p.startswith(rules), "%s: %s" % (path, p[:90]))

    def test_the_core_sends_every_request_to_its_reference_first(self):
        for name, _, core, references in self.each():
            self.assertIn(READ_IT, " ".join(core.split()), name)
            for reference in references:
                self.assertIn("Read `../SKILL.md` first", reference.read_text(encoding="utf-8"), reference.name)
        self.assertIn("read `reference/process.md` too", (SKILLS / "intake" / "SKILL.md").read_text(encoding="utf-8"))

    def test_no_rule_is_written_twice(self):
        for name, _, core, references in self.each():
            for reference in references:
                self.assertEqual([], repeats(core, reference.read_text(encoding="utf-8")), "%s/%s" % (name, reference.name))

    def test_the_check_sees_a_rule_that_stands_twice(self):
        rule = "- A page of another walled zone is left out entirely."
        self.assertEqual([rule], repeats("# Core\n\n%s\n" % rule, "## Steps\n\n%s\n" % rule))
        self.assertEqual([], repeats("# Core\n\nNothing here.\n", "## Steps\n\n%s\n" % rule))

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
