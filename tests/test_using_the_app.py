"""The part of the Guide for a person (#710): short pages, in the App's own words, with the detail one link away.

    cd tests && python3 -m unittest test_using_the_app

It reads extras/status/guide.py for the contents, the pages under *Use Garrick*, extras/status/ (for the App's own words) and a fixture
install's System/garrick-docs/, built by the installer into a temporary home.
"""

from __future__ import annotations

import importlib.util
import re
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

REPO = Path(__file__).resolve().parent.parent
DOCS = REPO / "docs"
PAGE_LIMIT, PART_LIMIT, SENTENCE_LIMIT = 300, 4000, 30         # words. A page that needs more belongs in *Reference*


def load_guide():
    spec = importlib.util.spec_from_file_location("garrick_guide", REPO / "extras" / "status" / "guide.py")
    guide = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(guide)
    return guide


GUIDE = load_guide()
# Why Garrick is the approved positioning text, word for word, so the limits on length are not its to meet (#1045).
APPROVED = "why-garrick.md"
USE = [name + ".md" for part, groups in GUIDE.PARTS if part == GUIDE.USE for _, names in groups for name in names]
USE.remove(APPROVED)


def text_of(page):
    return (DOCS / page).read_text(encoding="utf-8")


def seen(page):
    """The page as a reader sees it: no link targets, no picture, no anchors."""
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text_of(page))
    text = re.sub(r"<a id=[^>]*></a>", "", text)
    return re.sub(r"\]\([^)]*\)", "]", text)


def words(text):
    return len(re.findall(r"[A-Za-z0-9'’]+", text))


class TheWhyPage(unittest.TestCase):
    def test_it_is_first_in_the_guide_and_says_what_the_readme_says(self):
        first = next(names for part, groups in GUIDE.PARTS if part == GUIDE.USE for _, names in groups)[0]
        self.assertEqual(APPROVED, first + ".md")
        page, readme = text_of(APPROVED), (REPO / "README.md").read_text(encoding="utf-8")
        why = readme.split("\n## Why Garrick\n", 1)[1].split("\n## ", 1)[0].strip()
        self.assertIn(why, page)
        headline = "**Leave any piece of work. Come back to the next action.**"
        for text in (page, readme):
            self.assertIn(headline, text)
        self.assertIn("\n## What Garrick keeps for you\n", page)
        self.assertIn("\n## What Garrick keeps for you\n", readme)


class ThePagesForAPerson(unittest.TestCase):
    def test_each_page_is_short_and_so_is_the_part(self):
        self.assertGreater(len(USE), 15)
        for page in USE:
            with self.subTest(page):
                self.assertLessEqual(words(seen(page)), PAGE_LIMIT)
        self.assertLessEqual(sum(words(seen(page)) for page in USE), PART_LIMIT)

    def test_no_sentence_is_long(self):
        for page in USE:
            for sentence in re.split(r"(?<=[.?!:])\s+|\n+|\|", seen(page)):
                self.assertLessEqual(words(sentence), SENTENCE_LIMIT, "%s: %s" % (page, sentence))

    def test_they_name_no_file_command_or_issue_number(self):
        for page in USE:
            text = seen(page)
            with self.subTest(page):
                self.assertNotIn("`", text)
                self.assertEqual([], re.findall(r"\b[\w-]+\.(?:md|py|json|html|sh|plist|jsonl|swift)\b", text))
                self.assertEqual([], re.findall(r"#\d+", text))
                self.assertNotIn("python3", text)
                self.assertEqual([], re.findall(r"[\w~.-]+/[\w~./-]+", text))

    def test_each_word_in_italics_is_the_apps_own(self):
        source = "".join(p.read_text(encoding="utf-8") for p in sorted((REPO / "extras" / "status").rglob("*")) if p.suffix in (".py", ".swift"))
        docs = "".join(p.read_text(encoding="utf-8") for p in sorted((DOCS / "app").glob("*.md")) + sorted((DOCS / "reference").glob("app-*.md")))
        for page in USE:
            for word in re.findall(r"(?<!\*)\*([^*\n]+)\*(?!\*)", seen(page).replace("***", "*")):
                with self.subTest(page=page, word=word):
                    self.assertTrue(word in source or word in docs, word)

    def test_no_dash_is_used_as_punctuation(self):
        for page in USE:
            self.assertNotRegex(seen(page), r"[ \t][-\u2013\u2014][ \t]|[\u2013\u2014]", page)

    def test_each_screen_leads_to_its_detail(self):
        for page in USE:
            if page.startswith("use/") and (DOCS / "app" / page[4:]).is_file():
                self.assertIn("](../app/%s)" % page[4:], text_of(page))

    def test_the_guide_of_a_fresh_install_opens_on_it(self):
        import test_install
        box = test_install.Sandbox()
        try:
            root, result = box.install("ws")
            self.assertEqual(0, result.returncode, result.stderr)
            docs = root / "System" / "garrick-docs"
            self.assertTrue((docs / "using-the-app.md").is_file())
            self.assertTrue((docs / "architecture" / "solution.png").is_file())        # the map's picture
            html = "".join(GUIDE.guide(docs))
            first = re.search(r'<article class="gd-page" id="([^"]+)"', html).group(1)
            self.assertEqual(GUIDE.page_id(APPROVED), first)
            toc = re.findall(r'<li class="gd-it" data-p="([^"]+)"', html)
            self.assertEqual([GUIDE.page_id(p) for p in [APPROVED] + USE], toc[:len(USE) + 1])
        finally:
            box.close()


if __name__ == "__main__":
    unittest.main()
