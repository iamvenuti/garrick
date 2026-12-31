"""The wall docs stay short, say the same three sentences everywhere, and name no pair and no party wall.

    cd tests && python3 -m unittest test_docs_limits

A review that wants to add to a limited section has to raise the limit here, which is a decision.
"""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True

REPO = Path(__file__).resolve().parent.parent
DOCS = REPO / "docs"
THREE = re.compile(r"^> (Each zone is either .*)$", re.M)
BANNED = ("Walls table", "between two parties", "both ways", "not transitive",
          "walled from", "no wall between", "walled party", "walled parties", "label set", "who sees what", "zone party")
# Pages still to be rewritten by another branch of 0.63.0 (the status page's guide). Empty once they have.
SKIPPED = ()


def section(page: str, heading: str) -> str:
    """The text under an H2 heading, up to the next H2, subsections included."""
    text = (REPO / page).read_text(encoding="utf-8")
    m = re.search(r"^## " + re.escape(heading) + r"\s*$", text, re.M)
    assert m, "%s has no heading %r" % (page, heading)
    rest = text[m.end():]
    nxt = re.search(r"^## ", rest, re.M)
    return rest[:nxt.start()] if nxt else rest


class WallDocLimits(unittest.TestCase):
    def check_limit(self, page, heading, limit):
        words = len(section(page, heading).split())
        self.assertLess(words, limit, "%s, %s: %d words, limit %d" % (page, heading, words, limit))

    def test_principles_walled_use(self):
        self.check_limit("docs/principles.md", "One memory, walled use", 1500)

    def test_concepts_zones_and_walls(self):
        self.check_limit("docs/concepts.md", "Zones and walls", 600)

    def test_enforced_known_gaps(self):
        self.check_limit("docs/reference/wall-check.md", "The wall check's known gaps", 600)

    def test_what_a_wall_does_not_stop_is_said_where_it_is_promised(self):
        """#1067: a shorter page kept the promise and lost its limit. Each of these is a limit of the code."""
        for page, needles in {
                "docs/use/walls.md": ("It can't catch everything", "A search with Garrick (Recall, Ask)", "A night job with Claude",
                                      "Not opening another zone's files itself, unless *Keep zones apart when reading* is on"),
                "docs/reference/recall.md": ("A project of a zone", "A zone's top folder", "`CLAUDE_PROJECT_DIR`"),
                "docs/reference/remote-work.md": ("or a name from the context file, into one", "say yes to itself"),
                "docs/reference/remote-codex.md": ("One of another walled zone is refused",),
                "docs/reference/wall-check.md": ("A path in one that lands in another zone. Only the full check reports it",)}.items():
            text = (REPO / page).read_text(encoding="utf-8")
            for needle in needles:
                self.assertIn(needle, text, "%s: %s" % (page, needle))

    def test_three_sentences_identical(self):
        found = {}
        for page in ("docs/principles.md", "docs/concepts.md", "docs/context.md", "README.md"):
            hits = THREE.findall((REPO / page).read_text(encoding="utf-8"))
            self.assertEqual(1, len(hits), "%s must hold the three sentences once" % page)
            found[page] = hits[0]
        self.assertEqual(1, len(set(found.values())), "the three sentences differ between pages")
        self.assertEqual(3, len(re.findall(r"[.!?](?:\s|$)", found["README.md"].replace("**", ""))))

    def test_the_template_context_says_it_in_the_same_words(self):
        sentence = THREE.search((REPO / "README.md").read_text(encoding="utf-8")).group(1).replace("**", "")
        text = (REPO / "template/System/context.md").read_text(encoding="utf-8").replace("**", "")
        self.assertIn(sentence, text)

    def test_no_pair_or_party_wall_phrases(self):
        paths = sorted(DOCS.rglob("*.md")) + [REPO / "README.md"] + sorted((REPO / "template").rglob("*.md"))
        for path in paths:
            if path.relative_to(REPO).as_posix() in SKIPPED:
                continue
            text = path.read_text(encoding="utf-8")
            for phrase in BANNED:
                self.assertNotIn(phrase.lower(), text.lower(),
                                 "%s uses %r" % (path.relative_to(REPO), phrase))


if __name__ == "__main__":
    unittest.main()
