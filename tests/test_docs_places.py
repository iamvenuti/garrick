"""#1066: the front pages are short, docs/ has a front page that lists every page once, and no old address lost its text.

    cd tests && python3 -m unittest test_docs_places

It reads README.md, docs/, extras/status/guide.py for the Guide's contents, and every tracked text that opens a page: the app's
Swift, the tools, the skills, the examples and the extras.
"""

from __future__ import annotations

import importlib.util
import re
import subprocess
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_docs import words                                                          # noqa: E402

REPO = Path(__file__).resolve().parent.parent
DOCS = REPO / "docs"
README_LIMIT, START_LIMIT = 800, 4500
START = ("first-steps.md", "terminal-setup.md", "other-ways.md", "try-it-safely.md", "first-session.md")

# Every heading and anchor the pages that shrank, moved or went had in 0.114.0. An address somebody kept still leads to text.
KEPT = {
    "README.md": ("garrick", "why-garrick", "try-one-piece-of-work", "what-garrick-keeps-for-you", "your-project-knows-your-world-not-just-your-files",
                  "the-record-stays-usable", "walls-if-you-hold-confidences", "ask-from-your-phone", "before-you-use-it-at-work",
                  "core-and-extras", "status-and-documentation", "contributing", "licence"),
    "docs/other-ways.md": ("other-ways-in", "try-the-fictional-workspace", "start-small", "choose-how-you-work", "how-the-files-fit-together"),
    "docs/first-steps.md": ("desktop-first-steps", "1-choose-one-assistant", "2-prepare-git-and-python", "3-download-and-install-garrick",
                            "4-open-the-workspace-in-your-app", "using-claude", "using-codex-instead", "the-commands-it-asks-to-approve",
                            "5-do-one-useful-piece-of-work", "6-add-voice-or-another-convenience-later", "if-something-goes-wrong"),
    "docs/terminal-setup.md": ("terminal-setup", "prepare-the-mac", "try-the-demo-then-install-your-own", "add-tools-when-useful"),
    "docs/try-it-safely.md": ("try-it-safely", "install-into-a-new-folder", "nothing-in-your-home-config-is-written", "what-is-written-outside-the-folder",
                              "your-existing-setup-is-untouched", "your-existing-setup", "remove-it-by-deleting-the-folder", "remove-it", "one-honest-caveat"),
    "docs/first-session.md": ("your-first-day", "1-say-what-you-need-to-prepare", "2-give-it-one-conversation", "3-get-something-useful-back",
                              "4-save-where-you-stand", "5-open-a-fresh-chat-and-resume", "if-you-prefer-to-set-everything-up-first"),
    "docs/first-session-in-detail.md": ("your-first-session-in-detail", "the-four-steps", "the-five-steps", "1-say-what-you-need-to-prepare",
                                        "or-let-it-interview-you-first", "2-give-it-one-conversation", "3-get-something-useful-back", "4-save-where-you-stand",
                                        "5-open-a-fresh-chat-and-resume", "try-the-wall-with-fictional-data"),
    "docs/guided-session.md": ("guided-session", "before-the-call", "in-the-session", "what-gets-installed", "between-sessions", "the-follow-up"),
    "docs/example.md": ("the-example", "what-is-in-it", "add-it", "remove-it-and-bring-it-back", "another-example"),
    "docs/extras/every-extra.md": ("every-extra", "the-garrick-app", "scheduled-jobs", "desk-for-cmux", "the-zone-guard-and-the-other-hooks",
                                   "the-garrick-band", "mail-and-telegram", "remote-access-preview", "remote-access"),
    "docs/extras/index.md": ("extras",),
    # The five long pages of 0.115.0, cut in 0.116.0 (#1067): each old heading leads to its new page.
    "docs/commands.md": ("command-reference", "install", "what-you-get", "your-first-project",
                         "when-you-ask-for-work-with-somebody-new", "changing-one-job-or-separate-jobs-later",
                         "another-zone", "opening-and-wrapping", "also-understood", "what-a-project-published", "the-check",
                         "check-settings", "nurturing-the-context", "context-debt", "reviewing-the-context", "fading",
                         "correcting-a-value", "a-value-that-changed", "recall",
                         "recover-work-from-a-session-nobody-wrapped", "put-back-a-file-that-a-session-changed",
                         "the-two-memories"),
    "docs/enforced.md": ("what-is-enforced-and-what-is-asked", "the-table", "the-memory-index-budget", "the-read-guard",
                         "the-guard-hooks-check", "the-pages-own-route", "allow-once", "the-context-queues-button",
                         "a-template-from-before-garrick", "the-wall-checks-known-gaps"),
    "docs/app/overview.md": ("overview-in-detail", "what-it-shows", "the-overview", "the-five-first-steps",
                             "the-todo-tab", "the-guide", "thread-cards",
                             "what-each-launcher-does-and-what-it-tells-you", "a-new-session-in-claude-or-codex",
                             "what-it-shows-and-what-it-leaves-out", "a-mac-app", "process-the-inbox-in-the-background",
                             "waiting-on-you-now", "one-owner-for-what-the-surfaces-share",
                             "dialogs-that-change-a-project-or-a-thread", "when-something-fails",
                             "what-the-actions-keep", "what-the-buttons-do", "what-it-needs-costs-and-sends",
                             "what-you-lose-without-it"),
    "docs/extras/scheduled-jobs.md": ("extra-scheduled-jobs", "a-script-on-a-schedule",
                                      "backing-up-every-repository", "the-nightly-job", "what-the-night-tidies",
                                      "nurturing-the-context-each-night", "an-assistant-on-a-schedule",
                                      "set-it-up", "what-an-unattended-assistant-may-do", "what-it-spends",
                                      "write-your-own-job", "garricks-jobs-and-yours",
                                      "the-names-in-login-items", "notes-processed-hourly", "exit-codes",
                                      "being-told", "other-settings", "what-the-garrick-app-reads", "limits",
                                      "on-more-than-one-machine", "see-them-on-one-page",
                                      "what-it-needs-costs-and-sends", "what-you-lose-without-it"),
    "docs/extras/remote-access.md": ("extra-remote-access", "extra-remote-access-preview", "what-it-does-now",
                                     "a-to-do-or-a-note", "what-did-you-really-change", "correcting-a-note",
                                     "when-the-assistant-asks-you-first", "browsing-by-name",
                                     "the-two-wikis-in-remote-access", "the-files-of-a-thread-or-a-project",
                                     "whole-files", "making-renaming-moving-and-undoing", "wrapping-a-thread",
                                     "what-a-remote-write-carries", "reach", "what-leaves-the-mac",
                                     "what-garrick-cannot-enforce", "the-notice-before-a-walled-zone",
                                     "set-it-up", "names-of-connections", "start-a-claude-code-session",
                                     "what-a-session-is-doing", "give-a-session-work-from-the-chat",
                                     "what-waits-for-your-yes", "a-codex-session", "putting-a-file-back",
                                     "what-this-does-not-hold", "pause-revoke-and-turn-off",
                                     "when-the-mac-cannot-answer", "what-is-not-verified-yet", "known-limits",
                                     "what-is-not-in-this-release", "what-it-needs-costs-and-sends",
                                     "what-you-lose-without-it"),
}


def load_guide():
    spec = importlib.util.spec_from_file_location("garrick_guide_places", REPO / "extras" / "status" / "guide.py")
    guide = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(guide)
    return guide


GUIDE = load_guide()
MOVED = [p for p in GUIDE.POINTERS if p != "README.md"]                   # the pages that only say where their text went


def places(text):
    """{anchor: the first line of text at it}, for a page's headings, numbered as GitHub numbers a repeated one, and its <a id> marks."""
    out, seen, waiting, fenced = {}, {}, [], False
    for line in text.split("\n"):
        if line.startswith("```"):
            fenced = not fenced
        marks = [] if fenced else re.findall(r'<a id="([^"]+)"></a>', line)
        heading = None if fenced else re.match(r"#{1,6} (.+)$", line)
        if heading:
            slug = GUIDE.slug(heading.group(1).strip())
            n = seen[slug] = seen.get(slug, -1) + 1
            marks.append("%s-%d" % (slug, n) if n else slug)
        rest = "" if heading else re.sub(r"<a id=[^>]*></a>|<!--.*?-->", "", line).strip()
        waiting += marks
        if rest:
            out.update({mark: rest for mark in waiting})
            waiting = []
    return out


def opened():
    """(where, page, anchor) for each address of a docs page, with an anchor, in a tracked text that ships or opens a page."""
    listed = subprocess.run(["git", "-C", str(REPO), "ls-files", "-z"], capture_output=True, text=True)
    names = [n for n in listed.stdout.split("\0") if n] if listed.returncode == 0 else [p.relative_to(REPO).as_posix() for p in REPO.rglob("*") if p.is_file()]
    for name in names:
        if name.startswith(("tests/", "docs/decisions/")) or name in ("CHANGELOG.md", "CHANGELOG-older.md") or not name.endswith((".md", ".py", ".swift", ".js", ".html", ".json", ".sh")):
            continue
        path = REPO / name
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for m in re.finditer(r"(?:garrick-docs|(?:blob/[\w.-]+/|\.\./|(?<![\w/]))docs)/([\w./-]+\.md)#([\w-]+)", text):
            yield name, "docs/" + m.group(1), m.group(2)
        for m in re.finditer(r"\bguide-([a-z][a-z-]*?)--([\w-]+)", text):
            page = next((p for p in GUIDE.doc_pages(DOCS) if GUIDE.page_key(p) == m.group(1)), None)
            if page:
                yield name, "docs/" + page, m.group(2)


class Short(unittest.TestCase):
    """Words as a reader sees them: no picture, no alt text, no link target (test_docs.words)."""

    def test_the_readme_is_under_its_limit(self):
        self.assertLessEqual(words((REPO / "README.md").read_text(encoding="utf-8")), README_LIMIT)

    def test_the_five_start_pages_are_under_their_limit_together(self):
        self.assertLess(sum(words((DOCS / p).read_text(encoding="utf-8")) for p in START), START_LIMIT)

    def test_the_readme_comes_in_its_order_with_three_links_to_go_on(self):
        text = (REPO / "README.md").read_text(encoding="utf-8")
        self.assertEqual(["Why Garrick", "Try one piece of work", "What Garrick keeps for you", "Before you use it at work", "Status and documentation",
                          "Contributing", "Licence"], re.findall(r"(?m)^## (.+)$", text))
        self.assertLess(text.index("docs/assets/readme-resume.webp"), text.index("\n## Why Garrick\n"))
        links = re.findall(r"(?m)^- \[[^\]]+\]\(([^)]+)\)$", text.split("\n## Try one piece of work\n", 1)[1].split("\n## ", 1)[0])
        self.assertEqual(["docs/first-steps.md", "docs/first-session.md", "docs/README.md"], links)

    def test_a_page_that_moved_says_so_first_and_holds_links_alone(self):
        for page in MOVED:
            text = (DOCS / page).read_text(encoding="utf-8")
            with self.subTest(page):
                self.assertRegex(text.split("\n\n")[1], r"^This page (moved|is split by screen)[.:]? ")
                self.assertLess(words(text), 150 if page != "extras/status-page.md" else 1200)


class FrontPage(unittest.TestCase):
    """docs/README.md, which GitHub shows for the folder: the Guide's two parts, in its order, each page once."""

    def test_it_lists_every_page_of_the_guide_once_in_the_guides_order(self):
        text = (DOCS / "README.md").read_text(encoding="utf-8")
        order = dict(GUIDE.contents(DOCS, GUIDE.doc_pages(DOCS)))
        want = [(part, title, order[title]) for part, groups in GUIDE.PARTS for title, _ in groups]
        got, part, title = [], None, None
        for line in text.split("\n"):
            if line.startswith("# "):
                part = line[2:]
            elif line.startswith("## "):
                title = line[3:]
                got.append((part, title, []))
            else:
                link = re.match(r"- \[[^\]]+\]\(([^)]+)\)", line)
                if link and got:
                    got[-1][2].append(link.group(1))
        self.assertEqual(want, got)

    def test_the_guide_opens_it_and_does_not_list_it(self):
        listed = [p for _, names in GUIDE.contents(DOCS, GUIDE.doc_pages(DOCS)) for p in names]
        self.assertIn("README.md", GUIDE.POINTERS)
        self.assertNotIn("README.md", listed)


class OldAddresses(unittest.TestCase):
    def test_every_old_heading_still_leads_to_text(self):
        for page, anchors in KEPT.items():
            there = places((REPO / page).read_text(encoding="utf-8"))
            for anchor in anchors:
                with self.subTest(page=page, anchor=anchor):
                    self.assertIn(anchor, there)

    def test_the_guide_has_every_old_heading_too_and_shows_no_mark_as_text(self):
        """The Guide takes a mark on a line of its own, with an empty line after it: two together were drawn as text."""
        body = "".join(GUIDE.guide(DOCS))
        self.assertNotIn("&lt;a id=", body)
        ids = set(re.findall(r' id="([^"]+)"', body))
        for page, anchors in KEPT.items():
            for anchor in anchors[1:] if page != "README.md" else ():
                with self.subTest(page=page, anchor=anchor):
                    self.assertIn(GUIDE.page_id(page[len("docs/"):], anchor), ids)

    def test_a_heading_of_a_page_that_moved_opens_the_new_place_in_the_guide(self):
        docs = GUIDE.Docs(DOCS)
        for page in MOVED:
            for anchor in KEPT.get("docs/" + page, ())[1:]:
                if anchor in ("the-four-steps", "remote-access-preview"):         # a mark beside a heading: it opens the page, at that heading
                    continue
                with self.subTest(page=page, anchor=anchor):
                    to = docs.resolve("commands.md", "%s#%s" % (page, anchor))
                    if to.startswith("https://"):                                 # an extra whose page is not in docs/ opens on GitHub
                        self.assertIn("/extras/", to)
                        continue
                    self.assertNotIn(GUIDE.page_id(page) + "--", to)
                    key, _, place = to[1:].partition("--")
                    new = next(p for p in docs.pages if GUIDE.page_id(p) == key)
                    self.assertNotIn(new, GUIDE.POINTERS)
                    self.assertIn(place, places((DOCS / new).read_text(encoding="utf-8")))

    def test_every_place_the_app_a_tool_a_skill_or_a_page_opens_has_text(self):
        found = sorted(set(opened()))
        self.assertGreater(len(found), 8, "the walk found too few addresses to mean anything")
        self.assertTrue([1 for name, _, _ in found if name.endswith(".swift")], "none from the app")
        for name, page, anchor in found:
            with self.subTest(name=name, page=page, anchor=anchor):
                self.assertTrue((REPO / page).is_file(), "no such page")
                self.assertIn(anchor, places((REPO / page).read_text(encoding="utf-8")))

    def test_no_page_sends_a_reader_to_a_page_that_moved(self):
        found = []
        for path in [REPO / "README.md"] + sorted(DOCS.rglob("*.md")) + sorted((REPO / "template").rglob("*.md")) + sorted((REPO / "extras").rglob("*.md")):
            rel = path.relative_to(REPO).as_posix()
            if rel.startswith("docs/decisions/") or rel[5:] in MOVED:
                continue
            for page in MOVED:
                name = page.rpartition("/")[2]
                if re.search(r"(?:\]\(|garrick-docs/)[\w./-]*(?<![\w-])%s[#)`]" % re.escape(name), path.read_text(encoding="utf-8")):
                    found.append("%s: %s" % (rel, page))
        self.assertEqual([], found)


if __name__ == "__main__":
    unittest.main()
