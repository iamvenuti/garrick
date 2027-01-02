"""#1067: the long pages are short ones now, for people under Use Garrick and for a question under Reference.

    cd tests && python3 -m unittest test_reference

It reads docs/, the Guide's contents and the code that three lists are written from (tools/reference_lists.py).
"""

from __future__ import annotations

import importlib.util
import re
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
REPO = Path(__file__).resolve().parent.parent
DOCS = REPO / "docs"
LIMIT = 2500                                        # words of one page, tables and all, as `wc -w` counts them
# The five pages of 0.115.0 and the files that came of each. The five had 66,814 words together.
SUBJECTS = {
    "commands.md": ("install", "projects", "wrap", "published", "check", "check-settings", "nurture", "fading", "corrections", "recall"),
    "enforced.md": ("wall-check", "allow-once", "read-guard-rules"),
    "app/overview.md": ("app-cards", "app-buttons", "app-launchers", "app-window"),
    "extras/scheduled-jobs.md": ("jobs-nightly", "jobs-assistant", "jobs-own"),
    "extras/remote-access.md": ("remote-setup", "remote-reach", "remote-privacy", "remote-actions", "remote-notes", "remote-files", "remote-sessions",
                                "remote-work", "remote-codex"),
}
BEFORE = 66814
PEOPLE = {"commands.md": "use/say.md", "enforced.md": "use/walls.md", "app/overview.md": "use/overview.md", "extras/scheduled-jobs.md": "use/jobs.md",
          "extras/remote-access.md": "use/phone.md"}


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


GUIDE = load("garrick_guide_reference", REPO / "extras" / "status" / "guide.py")


def read(page):
    return (DOCS / page).read_text(encoding="utf-8")


def pages():
    return [p.relative_to(DOCS).as_posix() for p in sorted(DOCS.rglob("*.md")) if "decisions" not in p.relative_to(DOCS).parts]


class Short(unittest.TestCase):
    def test_no_page_of_the_five_subjects_is_over_its_limit(self):
        for page, parts in SUBJECTS.items():
            for one in (page,) + tuple("reference/%s.md" % p for p in parts):
                with self.subTest(one):
                    self.assertLessEqual(len(read(one).split()), LIMIT)

    def test_the_five_subjects_are_half_of_what_they_were_or_less(self):
        together = sum(len(read(one).split()) for page, parts in SUBJECTS.items() for one in (page,) + tuple("reference/%s.md" % p for p in parts))
        self.assertLessEqual(together, BEFORE // 2)

    def test_every_file_of_the_reference_folder_belongs_to_one_subject(self):
        self.assertEqual(sorted(p.stem for p in (DOCS / "reference").glob("*.md")), sorted(p for parts in SUBJECTS.values() for p in parts))

    def test_each_subject_has_a_page_for_people_that_leads_to_it(self):
        use = dict(GUIDE.contents(DOCS, GUIDE.doc_pages(DOCS)))
        listed = [p for title, names in dict(GUIDE.PARTS)["Use Garrick"] for p in use[title]]
        for page, short in PEOPLE.items():
            with self.subTest(short):
                self.assertIn(short, listed)
                self.assertIn("](../%s" % page, read(short))


class Index(unittest.TestCase):
    """docs/reference.md: one line for each Reference page, so an assistant finds the one that answers."""

    def test_it_names_every_reference_page_once_in_the_guides_order(self):
        order = dict(GUIDE.contents(DOCS, GUIDE.doc_pages(DOCS)))
        want = [p for title, _ in dict(GUIDE.PARTS)["Reference"] for p in order[title] if p != "reference.md"]
        self.assertEqual(want, re.findall(r"(?m)^- \[[^\]]+\]\(([^)#]+)\)", read("reference.md")))

    def test_each_line_says_what_the_page_answers(self):
        bare = [ln for ln in read("reference.md").split("\n") if re.match(r"- \[", ln) and not re.match(r"- \[[^\]]+\]\([^)]+\): \S.{8,}", ln)]
        self.assertEqual([], bare)

    def test_the_workspace_says_where_it_is_in_one_place(self):
        said = [ln for ln in (REPO / "template" / "AGENTS.md").read_text(encoding="utf-8").split("\n") if "reference.md" in ln]
        self.assertEqual(1, len(said))
        self.assertIn("System/garrick-docs/", said[0])


class Lists(unittest.TestCase):
    def test_each_list_the_code_holds_is_what_the_code_gives(self):
        lists = load("garrick_reference_lists", REPO / "tools" / "reference_lists.py")
        self.assertEqual([], [p.name for p in lists.stale()], "run python3 tools/reference_lists.py --write")

    def test_the_settings_page_names_every_setting_of_the_checks_file(self):
        sys.path.insert(0, str(REPO / "template" / "System" / "tools"))
        try:
            import check
        finally:
            sys.path.pop(0)
        text = read("reference/check-settings.md")
        self.assertEqual([], [k for k in check.SETTING_KINDS if "`%s`" % k not in text])


class Changelog(unittest.TestCase):
    """The newest releases are in CHANGELOG.md, which a workspace gets; the older ones, word for word, in a file it does not get."""

    def setUp(self):
        self.new = (REPO / "CHANGELOG.md").read_text(encoding="utf-8")
        self.old = (REPO / "CHANGELOG-older.md").read_text(encoding="utf-8")

    def releases(self, text):
        return re.findall(r"(?m)^## \[(\d+\.\d+\.\d+)\] - \d{4}-\d\d-\d\d$", text)

    def test_every_release_is_in_one_file_once_newest_first(self):
        new, old = self.releases(self.new), self.releases(self.old)
        self.assertGreaterEqual(len(new), 20)
        self.assertEqual("0.100.0", old[0])
        self.assertEqual("0.101.0", new[-1])
        both = [tuple(int(x) for x in v.split(".")) for v in new + old]
        self.assertEqual(sorted(set(both), reverse=True), both)

    def test_the_first_heading_is_the_one_a_release_fills_and_the_first_lines_lead_to_the_older_file(self):
        self.assertIn("\n## [Unreleased]\n", self.new.split("\n## [0.", 1)[0] + "\n")
        self.assertIn("(https://github.com/iamvenuti/garrick/blob/main/CHANGELOG-older.md)", self.new.split("\n## ", 1)[0])
        self.assertNotIn("[Unreleased]", self.old)

    def test_a_workspace_gets_the_newer_file_alone_and_the_update_skill_leads_to_the_older_one(self):
        for name in ("install.py", "update.py", "update_jobs.py", "update_walls.py"):
            self.assertNotIn("CHANGELOG-older", (REPO / name).read_text(encoding="utf-8"))
        skill = " ".join((REPO / "template" / "System" / "skills" / "update" / "SKILL.md").read_text(encoding="utf-8").split())
        self.assertIn("When the previous version is older than its oldest entry, say that the rest is at https://github.com/iamvenuti/garrick/blob/main/CHANGELOG-older.md", skill)


class Walls(unittest.TestCase):
    def test_no_page_says_a_wall_is_a_pair_of_tags(self):
        """Since the zones have the walls, no list of pairs makes one."""
        wrong = re.compile(r"\bwalls?\b[^.\n]{0,40}\b(?:is|are|as) (?:a |the )?pairs? of (?:tags|parties)|\bpairs? of (?:party )?tags\b[^.\n]{0,40}\bwall|\bwalls?\b between two (?:tags|parties)", re.I)
        for bad in ("A wall is a pair of tags.", "walls are pairs of parties", "each pair of tags is a wall"):
            self.assertRegex(bad, wrong)
        self.assertEqual([], ["%s: %s" % (p, m.group(0)) for p in pages() for m in wrong.finditer(read(p))])


if __name__ == "__main__":
    unittest.main()
