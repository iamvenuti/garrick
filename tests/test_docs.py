"""The commands the documentation gives, checked against each other and the installer.

    python3 -m unittest discover -s tests

Someone following the docs runs their commands one after another: clone Garrick,
build the demo, install from a config, install their own. Each has to land in a
folder of its own. A Mac's disk ignores capitals, so ~/garrick and ~/Garrick are
one folder, and folders here are compared without regard to case.
"""

from __future__ import annotations

import importlib.util
import re
import shutil
import sys
import tempfile
import unittest
import urllib.parse
from pathlib import Path
import os

os.environ.setdefault("GARRICK_INSTALL_APP", "off")   # no run from here builds the app (test_install_app.py)

sys.dont_write_bytecode = True

REPO = Path(__file__).resolve().parent.parent
DEFAULT_TARGET = re.search(r'^DEFAULT_TARGET = "([^"]+)"', (REPO / "install.py").read_text(encoding="utf-8"),
                           re.M).group(1)
CLONE = re.compile(r"git clone (\S+)(?:[ \t]+([^\s`<]+))?")


def installer():
    """install.py as a module: the commands it allows are documented, not guessed."""
    spec = importlib.util.spec_from_file_location("garrick_install", REPO / "install.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
TARGET = re.compile(r"--target[ \t]+([^\s`<)]+)")
CONFIG = re.compile(r"--config[ \t]+([^\s`<)]+)")


def documents():
    """Every page a reader might copy a command from. The changelog is history, not instructions."""
    for path in sorted(REPO.rglob("*")):
        rel = path.relative_to(REPO)
        if (path.suffix in (".md", ".yml", ".html") and ".git" not in rel.parts and rel.name not in ("CHANGELOG.md", "CHANGELOG-older.md")
                and path.is_file()):
            yield rel.as_posix(), path.read_text(encoding="utf-8")


def clones():
    """(page, folder, the next `cd` after it) for every `git clone` in the docs."""
    for page, text in documents():
        for m in CLONE.finditer(text):
            cd = re.search(r"^\s*cd[ \t]+(\S+)", text[m.end():], re.M)
            yield page, m.group(2), cd.group(1) if cd else None


def example_targets():
    """(page, command, folder) for every documented build or install into a folder under ~/."""
    for page, text in documents():
        for line in text.splitlines():
            for m in TARGET.finditer(line):
                before = line[:m.start()]
                script = "build.py" if "build.py" in before else "install.py" if "install.py" in before else None
                if script is None or not m.group(1).startswith("~/"):
                    continue
                config = CONFIG.search(before)
                yield page, script + (" --config " + config.group(1) if config else ""), m.group(1).rstrip(".,;:")


LATEST = re.compile(r"https://github\.com/iamvenuti/garrick/releases/latest/download/([^\s)`]+)")
DOWNLOAD_FOLDER = re.compile(r"~/Downloads/([A-Za-z0-9._-]+)")
# The one line a person pastes (#1065). Options for install.py go after it, after the word `garrick`.
COMMAND = '/bin/bash -c "$(curl -fsSL https://github.com/iamvenuti/garrick/releases/latest/download/install.sh)"'
BEGINNER = ("docs/first-steps.md", "docs/terminal-setup.md", "docs/other-ways.md", "docs/reference/install.md", "docs/try-it-safely.md",
            "docs/first-session.md", "docs/updating.md")


def release_archive():
    """AGENTS.md's `git archive` step: (what it archives, the folder it unpacks into, the asset name)."""
    text = (REPO / "AGENTS.md").read_text(encoding="utf-8")
    line = next((l for l in text.splitlines() if l.startswith("git archive")), "")
    prefix = re.search(r"--prefix=([^\s/]+)/", line)
    asset = re.search(r"-o[ \t]+(\S+)", line)
    return (line.split()[-1] if line else None,
            prefix.group(1) if prefix else None,
            asset.group(1).rsplit("/", 1)[-1] if asset else None)


class DocCommandsTest(unittest.TestCase):
    def test_the_docs_give_commands(self):
        self.assertTrue(list(clones()))
        self.assertTrue(list(example_targets()))

    def test_a_clone_names_its_own_folder_and_goes_into_it(self):
        workspaces = {DEFAULT_TARGET.lower()} | {t.lower() for _, _, t in example_targets()}
        for page, folder, cd in clones():
            # Without a folder, git names the clone garrick: on a Mac, the installer's default ~/Garrick.
            self.assertIsNotNone(folder, f"{page}: git clone without a folder")
            self.assertNotIn(folder.lower(), workspaces, f"{page}: the clone goes where a workspace goes")
            self.assertEqual(cd, folder, f"{page}: the commands after the clone do not run inside it")

    def test_each_example_folder_belongs_to_one_command(self):
        used = {}
        for page, command, folder in example_targets():
            self.assertNotEqual(folder.lower(), DEFAULT_TARGET.lower(),
                                f"{page}: {command} installs an example over your own workspace")
            used.setdefault(folder.lower(), set()).add(command)
        shared = {folder: sorted(commands) for folder, commands in used.items() if len(commands) > 1}
        self.assertEqual(shared, {}, "one folder, two different commands: the second stops with 'not empty'")


class NurtureActionsTest(unittest.TestCase):
    def test_every_nurture_action_the_docs_name_is_one_nurture_has(self):
        source = (REPO / "template" / "System" / "tools" / "nurture.py").read_text(encoding="utf-8")
        choices = re.search(r"choices=\(([^)]*)\)", source[source.index("def main"):]).group(1)
        actions = set(re.findall(r'"([a-z-]+)"', choices))
        self.assertIn("fix", actions)
        for path in sorted((REPO / "docs").rglob("*.md")):
            for word in re.findall(r"nurture\.py ([a-z][a-z-]*)", path.read_text(encoding="utf-8")):
                self.assertIn(word, actions, "%s names nurture.py %s" % (path.relative_to(REPO), word))


class FirstStepsTest(unittest.TestCase):
    """What a newcomer reads in docs/ stays true of the product it describes."""

    def test_one_name_for_claudes_code_tab(self):
        for page, text in documents():
            if page.startswith("docs/"):
                self.assertNotRegex(text, r"\bCode (mode|view|icon)\b", f"{page}: call it the Code tab")

    def approvals(self):
        """(the table and what stands around it, what the installer's question allows): docs/approvals.md, a page of its own (#1065)."""
        text = (REPO / "docs" / "approvals.md").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# The commands it asks to approve\n"))
        table, account = text.split("\n## What the installer's question allows\n", 1)
        self.assertNotIn("\n## ", table + account)
        return table, account

    def test_the_commands_to_approve_are_garricks_own(self):
        table, _ = self.approvals()
        scripts = re.findall(r"`python3 (System/\S+\.py)`", table)
        self.assertGreaterEqual(len(scripts), 4)
        for script in scripts:
            self.assertTrue((REPO / "template" / script).is_file(), f"approvals.md names {script}, which is not shipped")

    def test_the_table_names_every_tool_the_installer_allows(self):
        table, _ = self.approvals()
        named = re.findall(r"`python3 (System/\S+\.py)`", table)
        for tool in installer().ALLOWED_TOOLS:
            self.assertIn(tool, named, "the installer allows %s, which approvals.md does not name" % tool)

    def test_the_account_says_what_it_refused_to_allow(self):
        _, account = self.approvals()
        self.assertIn("The installer's permission question offers", account)
        for word in installer().REFUSED_GIT:
            self.assertIn("`%s`" % word, account, word)
        for needle in ("git -C Zones/Work", "take it back", "release.py"):
            self.assertIn(needle, account, needle)

    def test_the_git_commands_to_approve_are_named_by_what_they_do(self):
        # A folder after `git -C` says where a command works, not what it does:
        # the table names the subcommands, and every one the skills run is among them.
        table, _ = self.approvals()
        row = next(line for line in table.splitlines() if line.startswith("| `git -C"))
        named = set(re.findall(r"`(\w+)`", row.split("|")[1]))
        self.assertEqual({"status", "diff", "log", "add", "commit"}, named)
        for word in ("push", "--force"):
            self.assertIn("`%s`" % word, table)
        skills = REPO / "template" / "System" / "skills"
        for path in skills.rglob("SKILL.md"):
            for sub in re.findall(r"git -C (?:\"[^\"]+\"|\S+) (\w+)", path.read_text(encoding="utf-8")):
                self.assertIn(sub, named, f"{path.relative_to(REPO)} runs git {sub}, which approvals.md does not name")


def words(text):
    """The words a reader sees, as tests/test_using_the_app.py counts them: no picture, no alt text, no link target, no anchor."""
    text = re.sub(r"<picture>.*?</picture>|<img [^>]*>|<a id=[^>]*></a>|<!--.*?-->", "", text, flags=re.S)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    return len(re.findall(r"[A-Za-z0-9'\u2019]+", re.sub(r"\]\([^)]*\)", "]", text)))


class DesktopFirstStepsTest(unittest.TestCase):
    """#1065: four steps, one command, and what the person has to choose."""

    def setUp(self):
        self.text = (REPO / "docs" / "first-steps.md").read_text(encoding="utf-8")
        self.steps, self.wrong = self.text.split("\n## If something goes wrong\n", 1)

    def test_it_has_four_steps_one_command_block_and_under_1000_words(self):
        self.assertEqual(["1", "2", "3", "4"], re.findall(r"(?m)^## (\d)\. ", self.steps))
        self.assertEqual([COMMAND], re.findall(r"(?ms)^```sh\n(.*?)\n```$", self.text))
        self.assertEqual(2, self.text.count("```"))
        self.assertLess(words(self.text), 1000)

    def test_what_the_person_chooses_stays_in_the_steps_for_both_assistants(self):
        one, three = (self.steps.split("\n## %d. " % n, 1)[1].split("\n## ", 1)[0] for n in (1, 3))
        for switch in ("Help improve Claude", "Improve the model for everyone", "full environments"):
            self.assertIn(switch, one)
        for said in ("**Accept edits**", "asks before it runs commands outside it", "Allow bypass permissions mode", "`CLAUDE.md`"):
            self.assertIn(said, three)

    def test_opening_the_folder_by_hand_is_whole_under_if_something_goes_wrong(self):
        self.assertNotIn("![", self.steps)
        for said in ("### Open the folder by hand", "#### Using Claude\n", "#### Using Codex instead\n", "assets/desktop-code-tab.png",
                     "assets/codex-app-project.png", "**Local**", "**This computer**", "**Create project**"):
            self.assertIn(said, self.wrong)

    def test_the_pages_that_speak_of_a_yes_lead_to_the_table(self):
        for page in ("first-steps.md", "terminal-setup.md", "reference/install.md", "enforced.md"):
            self.assertIn("](%sapprovals.md)" % ("../" * page.count("/")), (REPO / "docs" / page).read_text(encoding="utf-8"), page)
        after = self.text.split('<a id="the-commands-it-asks-to-approve"></a>', 1)[1]      # the table's old place leads there too
        self.assertIn("](approvals.md)", after.strip().split("\n", 1)[0])


class TheCommandTest(unittest.TestCase):
    """The command stands in the docs byte for byte (#1065), and its check of the download is described as what it is."""

    def test_every_page_gives_the_same_line(self):
        found = {}
        for page, text in documents():
            for line in text.splitlines():
                if "/install.sh)" in line:
                    found.setdefault(page, []).append(line)
        for page in ("docs/first-steps.md", "docs/terminal-setup.md", "docs/reference/install.md"):
            self.assertIn(page, found)
        for page, lines in found.items():
            for line in lines:
                self.assertRegex(line, r"^" + re.escape(COMMAND) + r"( garrick --.*)?$", page)

    def test_the_zip_can_be_checked_and_no_page_claims_more_than_that(self):
        text = (REPO / "docs" / "terminal-setup.md").read_text(encoding="utf-8")
        self.assertIn("shasum -a 256 garrick.zip", text)
        for page in ("first-steps.md", "terminal-setup.md"):
            self.assertRegex((REPO / "docs" / page).read_text(encoding="utf-8"), r"somebody (takes|took) over", page)


class ReadmeTopTest(unittest.TestCase):
    """#1062: what a reader meets first, before the picture and after it. It holds with the still picture of the Overview, and with
    the recording that takes its place (examples/demo/readme-animation.md)."""

    def setUp(self):
        self.text = (REPO / "README.md").read_text(encoding="utf-8")
        self.top, self.rest = self.text.split("\n## Why Garrick\n", 1)

    def test_a_picture_with_words_for_who_cannot_see_it_stands_between_the_opening_and_why(self):
        after = self.top.split("install it on your Mac](docs/first-steps.md).", 1)[1].strip()
        block = re.fullmatch(r"!\[([^\]]{150,})\]\((docs/assets/[^)\s]+)\)|<picture>.*<img [^>]*alt=\"([^\"]{150,})\"[^>]*></picture>(?:\n\n.+)?", after, re.S)
        self.assertIsNotNone(block, "no picture with an alt text that tells what it shows")
        for name in re.findall(r"docs/assets/[\w./-]+", after):
            self.assertTrue((REPO / name).is_file(), name)
            self.assertLess((REPO / name).stat().st_size, 3 * 1024 * 1024, name)
        if "<picture>" in after:                                     # an animation: who asked for less motion gets a still, light and dark
            still = re.findall(r'<source media="[^"]*prefers-reduced-motion: reduce[^"]*" srcset="([^"]+)"', after)
            self.assertEqual(2, len(still))
            self.assertLess(after.index("prefers-reduced-motion"), after.index(".webp") if ".webp" in after else after.index(".gif"),
                            "a browser takes the first source that fits, so the stills come first")

    def test_it_says_what_the_install_takes_and_holds_no_command(self):
        section = self.rest.split("\n## Try one piece of work\n", 1)[1].split("\n## ", 1)[0]
        self.assertIn("Allow about 30 minutes, longer if downloads are slow. You paste one command in Terminal, and you need either Claude's "
                      "desktop app, on a plan with Claude Code access, or Codex in the ChatGPT desktop app.", section)
        self.assertNotIn("```", self.text)

    def test_the_badges_for_people_who_change_garrick_are_with_its_status(self):
        for badge in ("badge/licence-", "badge/platform-"):
            self.assertIn(badge, self.top)
        status = self.rest.split("\n## Status and documentation\n", 1)[1].split("\n## ", 1)[0]
        for badge in ("tests.yml/badge.svg", "badge/python-"):
            self.assertNotIn(badge, self.top)
            self.assertIn(badge, status)


class LatestReleaseTest(unittest.TestCase):
    """A beginner downloads the newest release, never the default branch. One link and one
    folder serve every release, so the asset the docs name has to be the one the release
    procedure builds, under the name it builds it under."""

    def test_the_procedure_builds_a_fixed_name_archive_from_the_tag(self):
        tree, prefix, asset = release_archive()
        self.assertIsNotNone(asset, "AGENTS.md has no `git archive` step that writes a file")
        self.assertTrue(asset.endswith(".zip"), asset)
        self.assertIsNotNone(prefix, "the archive needs --prefix, or it unpacks into the folder you ran it in")
        self.assertNotIn(tree, ("HEAD", "main"), "the archive comes from the tag, so VERSION names the release")
        # The stamp a workspace carries is git's substitution, which only a tag's archive makes.
        self.assertRegex((REPO / ".gitattributes").read_text(encoding="utf-8"),
                         r"(?m)^VERSION\b.*\bexport-subst\b")
        self.assertIn("$Format:%h$", (REPO / "VERSION").read_text(encoding="utf-8"))

    def test_the_docs_download_the_asset_the_release_carries(self):
        asset = release_archive()[2]
        named = {name for _, text in documents() for name in LATEST.findall(text)}
        # The release carries two files (#1065): the ZIP, and the script the one command runs.
        self.assertEqual({asset, "install.sh"}, named, "a page downloads an asset the release procedure does not build")
        self.assertEqual({"install.sh"}, set(LATEST.findall((REPO / "docs" / "first-steps.md").read_text(encoding="utf-8"))),
                         "first-steps.md does not send a beginner to the latest release")
        self.assertIn(asset, LATEST.findall((REPO / "docs" / "terminal-setup.md").read_text(encoding="utf-8")),
                      "terminal-setup.md does not give the ZIP")

    def test_no_page_names_a_version_in_a_download(self):
        for page, text in documents():
            self.assertFalse("/releases/download/" in text,
                             f"{page}: a download link that names one release goes stale at the next")

    def test_no_beginner_page_sends_anyone_to_the_default_branch(self):
        for page in BEGINNER:
            text = (REPO / page).read_text(encoding="utf-8")
            for needle in ("garrick-main", "Download ZIP", "archive/refs/heads/", "/archive/main"):
                self.assertFalse(needle in text, f"{page}: {needle} is the default branch, not a release")

    def test_every_download_folder_is_the_one_the_archive_unpacks_into(self):
        prefix = release_archive()[1]
        found = [(page, folder) for page, text in documents() for folder in DOWNLOAD_FOLDER.findall(text)]
        self.assertTrue(found, "no page says where the download lands")
        for page, folder in found:
            self.assertEqual(prefix, folder, f"{page}: the archive unpacks into {prefix}, not {folder}")
        # ~/garrick and ~/Garrick are one folder on a Mac, so the download stays out of Downloads only.
        self.assertNotEqual(("~/Downloads/" + prefix).lower(), DEFAULT_TARGET.lower(),
                            "the download would land on the workspace")


DISCUSSIONS = "https://github.com/iamvenuti/garrick/discussions"
FORMS = REPO / ".github" / "ISSUE_TEMPLATE"
WORDS = {n: w for n, w in enumerate(
    "no one two three four five six seven eight nine ten eleven twelve".split())}


class HarnessTableTest(unittest.TestCase):
    """What has been tested in each assistant is a record of runs made on a version,
    so it goes stale on its own. The one number on the page that is not a record is
    how many skills ship: it is read off the folder here, so the page cannot keep
    claiming an older count."""

    def setUp(self):
        self.text = (REPO / "docs" / "harnesses.md").read_text(encoding="utf-8")
        self.skills = sorted(p.name for p in (REPO / "template" / "System" / "skills").iterdir()
                             if p.is_dir() and not p.name.startswith("."))

    def test_the_page_says_how_many_skills_ship_now(self):
        self.assertTrue(self.skills)
        word = WORDS[len(self.skills)]
        self.assertIn("%s skills ship now" % word.capitalize(), self.text,
                      "%d skills ship; the page claims another count" % len(self.skills))
        row = [l for l in self.text.splitlines() if l.startswith("| Finds the skills |")]
        self.assertEqual(1, len(row), row)
        self.assertEqual(2, row[0].count("%s ship now" % word), row[0])

    def test_no_row_claims_a_count_that_has_moved_on(self):
        """A row that named the count it had not been rechecked with was the way this
        went stale: the count belongs to the sentence that reads it off the folder."""
        for stale in ("rechecked with five", "rechecked with four", "all four skills", "all five skills"):
            self.assertNotIn(stale, self.text, stale)


class FeedbackTest(unittest.TestCase):
    """Someone invited to try Garrick has a place to ask and to say how it went, and
    every way in points there. Bug reports work for desktop app users too."""

    def test_the_issue_chooser_offers_discussions_first(self):
        urls = re.findall(r"^\s*url:\s*(\S+)", (FORMS / "config.yml").read_text(encoding="utf-8"), re.M)
        self.assertEqual(urls[0], DISCUSSIONS)

    def test_ideas_have_a_way_in(self):
        """Blank issues are off and no form fits a proposed change, so the chooser
        and CONTRIBUTING.md both send ideas to the Ideas category."""
        ideas = f"{DISCUSSIONS}/categories/ideas"
        urls = re.findall(r"^\s*url:\s*(\S+)", (FORMS / "config.yml").read_text(encoding="utf-8"), re.M)
        self.assertIn(ideas, urls)
        self.assertIn(f"]({ideas})", (REPO / "CONTRIBUTING.md").read_text(encoding="utf-8"))

    def test_readme_and_contributing_point_there(self):
        readme = (REPO / "README.md").read_text(encoding="utf-8")
        self.assertIn(f"]({DISCUSSIONS})", readme.split("\n## Contributing\n", 1)[1].split("\n## ", 1)[0])
        contributing = (REPO / "CONTRIBUTING.md").read_text(encoding="utf-8")
        self.assertIn(f"]({DISCUSSIONS})", contributing.split("\n## ", 1)[0])  # in its opening

    def test_the_bug_form_takes_a_desktop_app_version(self):
        versions = (FORMS / "bug.yml").read_text(encoding="utf-8").split("id: versions", 1)[1]
        self.assertIn("About window", versions)
        self.assertIn("required: true", versions)


if __name__ == "__main__":
    unittest.main()


def guide_module():
    """extras/status/guide.py, whose renderer draws the docs in the Garrick App's Guide tab."""
    spec = importlib.util.spec_from_file_location("garrick_guide", REPO / "extras" / "status" / "guide.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


GUIDE = guide_module()


def anchors(path: Path) -> set:
    """The heading anchors a Markdown page has, made as GitHub and the Guide make them."""
    seen = {}

    def anchor(level, text):
        s = GUIDE.slug(text)
        k = seen.get(s, 0)
        seen[s] = k + 1
        return s if not k else "%s-%d" % (s, k)
    r = GUIDE.Renderer(anchor=anchor)
    text = path.read_text(encoding="utf-8")
    r.render(text)
    # A heading's old name, kept on a line of its own: GitHub and the Guide follow a link to it.
    return {hid for _, hid, _ in r.headings} | set(re.findall(r'(?m)^<a id="([a-z0-9-]+)"></a>$', text))


def links(text: str):
    """(line, target) for every link and image in a page, leaving out code."""
    fenced = False
    for n, line in enumerate(text.splitlines(), 1):
        if GUIDE.FENCE.match(line):
            fenced = not fenced
            continue
        if fenced:
            continue
        bare = GUIDE.CODE.sub("", line)
        for m in GUIDE.IMAGE.finditer(bare):
            yield n, m.group(2)
        for m in GUIDE.LINK.finditer(GUIDE.IMAGE.sub("", bare)):
            yield n, m.group(2)


def broken_links(page: Path, root: Path = REPO) -> list:
    """Each relative link or anchor in `page` that leads nowhere in the repository."""
    found, cache = [], {}

    def heads(path):
        if path not in cache:
            cache[path] = anchors(path)
        return cache[path]
    for n, target in links(page.read_text(encoding="utf-8")):
        if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", target):
            continue                                         # https:, mailto: and the like
        path, _, fragment = target.partition("#")
        dest = (page.parent / urllib.parse.unquote(path)).resolve() if path else page
        where = "%s:%d: %s" % (page.relative_to(root).as_posix(), n, target)
        if root.resolve() not in dest.parents and dest != root.resolve():
            found.append(where + " leaves the repository")
        elif not dest.exists():
            found.append(where + " leads to no file")
        elif fragment and dest.suffix == ".md" and fragment not in heads(dest):
            found.append(where + " names no heading there")
    return found


class LinkTest(unittest.TestCase):
    """#133: every relative link in docs/ and the README resolves, anchors included,
    since the Guide turns each into an anchor on the page and a broken one goes nowhere."""

    def test_every_link_and_anchor_resolves(self):
        pages = sorted((REPO / "docs").rglob("*.md")) + [REPO / "README.md"]
        self.assertGreater(len(pages), 20)
        problems = [p for page in pages for p in broken_links(page)]
        self.assertEqual([], problems)

    def test_a_broken_link_or_anchor_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / "docs").mkdir()
            (root / "docs" / "a.md").write_text("# A\n\n## Here\n\nSee [b](b.md) and [here](#here).\n")
            page = root / "docs" / "b.md"
            page.write_text("# B\n\n[gone](missing.md), [nowhere](a.md#there), [here](#nope), [fine](a.md#here), "
                            "[out](../../outside.md) and `[code](not-a-link.md)`.\n")
            found = broken_links(page, root)
        self.assertEqual(4, len(found), found)
        self.assertTrue(any("missing.md leads to no file" in f for f in found))
        self.assertTrue(any("a.md#there names no heading" in f for f in found))
        self.assertTrue(any("#nope names no heading" in f for f in found))
        self.assertTrue(any("leaves the repository" in f for f in found))


def current_pages():
    """The README and every page under docs/: what a reader is taught from. The changelog is history."""
    pages = [REPO / "README.md"] + sorted((REPO / "docs").rglob("*.md")) + sorted((REPO / "docs").rglob("*.html"))
    return [(p.relative_to(REPO).as_posix(), p.read_text(encoding="utf-8")) for p in pages]


# The status page's page is the app branch's file in 0.65.0: its two lines that name these phrases go in that
# branch's change (the release notes list them), and this entry goes when they are gone.
APP_BRANCH_PAGES = set()

QUIET_COMMANDS = re.compile(
    r"""["“”']back["“”']|["“”']back to\b|where was I\b|what['’]s next|what is next|catch me up""", re.I)


class QuietCommandsTest(unittest.TestCase):
    """#514: "back", "where was I", "what's next" and "catch me up" keep working, and no page teaches them
    but the commands reference, which lists them under *Also understood*, one line each."""

    def test_no_page_teaches_them_but_the_commands_reference(self):
        found = []
        for page, text in current_pages():
            if page == "docs/reference/wrap.md" or page in APP_BRANCH_PAGES:
                continue
            for m in QUIET_COMMANDS.finditer(text):
                found.append("%s: %s" % (page, m.group(0)))
        self.assertEqual([], found)

    def test_the_commands_reference_lists_each_once_under_also_understood(self):
        text = (REPO / "docs" / "reference" / "wrap.md").read_text(encoding="utf-8")
        self.assertEqual(1, text.count("\n### Also understood\n"))
        block = text.split("\n### Also understood\n", 1)[1].split("\n## ", 1)[0]
        bullets = [line for line in block.splitlines() if line.startswith("- ")]
        self.assertEqual(3, len(bullets), bullets)
        for line, phrase in zip(bullets, ('"Back"', '"What\'s next"', '"Catch me up"')):
            self.assertIn(phrase, line)
            self.assertNotIn("catch me up on", line.lower())             # no example
        self.assertIn("the thread whose note was written most recently and is not finished or parked", block)

    def test_the_skill_and_the_tools_still_answer_to_them(self):
        skill = (REPO / "template" / "System" / "skills" / "threads" / "SKILL.md").read_text(encoding="utf-8")
        head = " ".join(skill.split("---", 2)[1].split())
        for phrase in ('"back"', '"where was I"', '"what\'s next"', '"catch me up"'):
            self.assertIn(phrase, head, phrase)
        for tool in ("next_up.py", "briefing.py"):
            self.assertTrue((REPO / "template" / "System" / "tools" / tool).is_file(), tool)
        architecture = (REPO / "docs" / "architecture.md").read_text(encoding="utf-8")
        self.assertIn("`briefing.py`", architecture)                      # the tools are named, without the commands
        self.assertIn("`next_up.py`", architecture)


class MovedTextTest(unittest.TestCase):
    """#957: text moved off a long page leaves its old heading with one line that says where it went, so an old link still
    leads to it."""

    INTERNALS = ("The Garrick App's actions", "The view model", "What the App reads on this Mac", "The read helper",
                 "What the App counts", "How an action is recorded and settled")

    def left_behind(self, page, headings, target):
        text = (REPO / "docs" / page).read_text(encoding="utf-8")
        self.assertTrue((REPO / "docs" / target).is_file(), "%s: the text it gave up is not at docs/%s" % (page, target))
        moved = (REPO / "docs" / target).read_text(encoding="utf-8")
        for heading in headings:
            found = re.search(r"(?m)^#+ %s\n\n(.+)\n(?=\n|\Z)" % re.escape(heading), text)
            self.assertIsNotNone(found, "%s: %s has no line under it" % (page, heading))
            line = found.group(1)
            self.assertIn("](%s#" % target, line, "%s: %s does not say where its text went" % (page, heading))
            self.assertRegex(moved, r"(?m)^#+ %s$" % re.escape(heading), "%s does not hold %s" % (target, heading))

    def test_the_architecture_page_keeps_its_old_headings_and_leads_to_their_text(self):
        self.left_behind("architecture.md", self.INTERNALS, "decisions/internals/architecture.md")

    def test_the_apps_page_keeps_when_something_fails_and_leads_to_its_page(self):
        text = (REPO / "docs" / "extras" / "status-page.md").read_text(encoding="utf-8")
        line = re.search(r"(?m)^## When something fails\n\n(.+)\n(?=\n|\Z)", text)
        self.assertIsNotNone(line, "no line under the old heading")
        self.assertIn("](../when-something-fails.md)", line.group(1))
        self.assertTrue((REPO / "docs" / "when-something-fails.md").is_file())


OTHER_APP = re.compile("obsidian", re.I)              # also `.obsidian` and `obsidian://`
# The reference pages say exactly what the wall check, Fade, a rename or an update reads: a link that opens Obsidian, or what a vault holds.
READS_LINKS = {"docs/reference/wall-check.md", "docs/principles.md", "docs/reference/fading.md", "docs/reference/nurture.md",
               "docs/updating.md"}
READ = re.compile(r"\blinks?\b|\bvault|\bplugin\b|\baddress\b", re.I)
# What a skill has to know to leave an open vault and the user's old links alone, word for word, and the one phrase of the setup
# skill that is a public name (tests/public_surface.json), so a user who says it is still answered.
KEPT = {
    "template/System/skills/setup/SKILL.md": ('"I\'ve installed Obsidian" (or cmux, or another assistant)',),
    "template/System/skills/meetings/reference/file.md": (
        "Never an `obsidian:` link.",
        "A line written earlier with a `[[<slug>]]` or an `obsidian:` source keeps it; every reader takes all three:"),
    "template/System/skills/todo/reference/sweep.md": (
        "never an `obsidian:` link; one written before as `[[<slug>]]` or `obsidian:` stays as it is.",),
    "template/System/skills/nurture/SKILL.md": (
        "an `obsidian:` link, in a live note, written as a relative link to the one file it leads to, on a yes",),
    "template/System/skills/update/SKILL.md": (
        "removes the retired Obsidian plugin where it is unchanged", "remove the retired Obsidian plugin"),
}


def taught():
    """Every text and picture source that introduces, teaches or shows Garrick. The changelog and docs/decisions/ are history."""
    for top in ("README.md", "CONTRIBUTING.md", "SECURITY.md", ".github", "docs", "examples", "extras", "presentation", "template"):
        top = REPO / top
        for path in sorted(top.rglob("*")) if top.is_dir() else [top]:
            rel = path.relative_to(REPO).as_posix()
            if (path.suffix in (".md", ".html", ".svg", ".srt", ".yml", ".txt") and path.is_file()
                    and not rel.startswith("docs/decisions/") and "node_modules" not in path.parts):
                yield rel, path.read_text(encoding="utf-8")


def names_another_app(rel, text):
    """The lines of one text that name Obsidian where they may not."""
    if rel in READS_LINKS:
        return [line for line in text.splitlines() if OTHER_APP.search(line) and not READ.search(line)]
    if rel in KEPT:
        text = " ".join(text.split())
        for phrase in KEPT[rel]:
            text = text.replace(phrase, "")
        return [m.group(0) for m in re.finditer(r".{0,60}obsidian.{0,60}", text, re.I)]
    return [line for line in text.splitlines() if OTHER_APP.search(line)]


class NoOtherAppTest(unittest.TestCase):
    """#1063: Garrick is not an add-on to Obsidian. The code still reads a vault's settings and links; no page presents it."""

    def test_no_page_example_template_or_picture_names_it(self):
        texts = dict(taught())
        for rel in ("README.md", "docs/map.md", "docs/assets/adoption-ladder.html", "examples/demo/content/Zones/Work/Todo.md",
                    "template/System/templates/zone/Todo.md", "extras/mods/README.md"):
            self.assertIn(rel, texts)
        found = ["%s: %s" % (rel, line.strip()[:120]) for rel, text in texts.items() for line in names_another_app(rel, text)]
        self.assertEqual([], found)

    def test_each_exception_is_still_needed(self):
        for rel, phrases in KEPT.items():
            text = " ".join((REPO / rel).read_text(encoding="utf-8").split())
            for phrase in phrases:
                self.assertIn(phrase, text, rel)
        for rel in READS_LINKS:
            self.assertRegex((REPO / rel).read_text(encoding="utf-8"), OTHER_APP, rel)

    def test_the_test_sees_a_name_in_any_form(self):
        for line in ("Browse in Obsidian.", "a `.obsidian/` folder", "obsidian://open?file=x"):
            self.assertEqual([line], names_another_app("docs/map.md", line))
            self.assertTrue(names_another_app("template/System/skills/setup/SKILL.md", line))
        self.assertEqual(["Obsidian is nice."], names_another_app("docs/reference/fading.md", "Obsidian is nice."))

    def test_its_page_is_gone_and_the_guide_leaves_out_the_copy_an_update_keeps(self):
        self.assertEqual([], [p.name for p in (REPO / "docs").rglob("*") if OTHER_APP.search(p.name)])
        with tempfile.TemporaryDirectory() as tmp:
            docs = Path(tmp) / "docs"
            shutil.copytree(REPO / "docs", docs)
            (docs / "extras" / "obsidian.md").write_text("# Extra: Obsidian\n\nAn older page.\n", encoding="utf-8")
            self.assertNotIn("extras/obsidian.md", [p for _, names in GUIDE.contents(docs, GUIDE.doc_pages(docs)) for p in names])
            self.assertNotIn("An older page.", "".join(GUIDE.guide(docs)))


# Instructions of an older Garrick that a current page must not give (the changelog keeps them as history).
RETIRED = (
    "pairs of parties",
    "party tag and mark both as walled",
    "its own party tag",
    "walls between the parties",
    "whether a wall belongs between it and any existing party",
    "ask whether it is walled",
    "brings every tab back",
    "brings the tabs back",
    "desk start",
    "four tabs",
    "The wall is between parties",
)


class RetiredWallModelsTest(unittest.TestCase):
    """A zone is walled or open; a party tag is an index; work that must stay apart goes in separate walled
    zones. No current page asks a reader for a party wall, a pair of walls or a restored set of tabs."""

    def test_no_current_page_gives_a_retired_instruction(self):
        found = []
        for page, text in current_pages():
            flat = " ".join(text.split())
            for phrase in RETIRED:
                if phrase in flat and page not in APP_BRANCH_PAGES:
                    found.append("%s: %s" % (page, phrase))
        skills = REPO / "template" / "System" / "skills" / "threads"
        for f in [skills / "SKILL.md"] + sorted((skills / "reference").glob("*.md")):
            flat = " ".join(f.read_text(encoding="utf-8").split())
            for phrase in RETIRED:
                if phrase in flat:
                    found.append("%s: %s" % (f.relative_to(REPO).as_posix(), phrase))
        self.assertEqual([], found)

    def test_no_shipped_page_names_a_walls_table_or_asks_for_a_wall_between_parties(self):
        """#643: walls are a flag on each zone since 0.63.0. No table of walls is in `System/context.md`, and no shipped page
        under docs/ or template/ lists one, or asks for the pairs of parties that are to stay apart."""
        found = []
        pages = sorted((REPO / "docs").rglob("*.md")) + sorted((REPO / "template").rglob("*.md"))
        for f in pages:
            flat = " ".join(f.read_text(encoding="utf-8").split())
            for phrase in ("Walls table", "Parties, Walls", "pair whose information must stay apart"):
                if phrase in flat:
                    found.append("%s: %s" % (f.relative_to(REPO).as_posix(), phrase))
        self.assertEqual([], found)

    def test_the_read_guard_page_names_the_entry_points_that_call_decide_and_those_that_call_may_flow(self):
        text = " ".join((REPO / "docs" / "reference" / "read-guard-rules.md").read_text(encoding="utf-8").split())
        self.assertNotIn("the same `decide()` as every other enforcement point", text)
        self.assertIn("The commit hook (`check.py`), Recall and Nurture call `may_flow()` directly", text)
        # and the code says the same: check.py, recall.py and nurture.py call may_flow(); the read guard and the todo skill call decide()
        for rel, call in (("template/System/tools/check.py", "may_flow("), ("template/System/tools/recall.py", "may_flow("),
                          ("template/System/tools/nurture.py", "may_flow("), ("extras/hooks/read_guard.py", "lib.decide("),
                          ("template/System/skills/todo/todo.py", "lib.decide(")):
            self.assertIn(call, (REPO / rel).read_text(encoding="utf-8"), rel)

    def test_the_readme_puts_separate_work_in_separate_walled_zones(self):
        text = " ".join((REPO / "README.md").read_text(encoding="utf-8").split())
        self.assertIn("put each in its own walled zone", text)

    def test_the_architecture_page_names_the_full_pages_tabs_as_the_app_draws_them(self):
        """The tabs, in order, as the read helper's `tabs` document names them for the app (no page is built since 0.98.0)."""
        text = (REPO / "docs" / "architecture.md").read_text(encoding="utf-8")
        block = text.split("**the full page**", 1)[1].split("\n\n", 2)[1]
        named = re.findall(r"^- \*\*(\w+)\*\*", block, re.M)
        self.assertEqual(["Overview", "Todo", "Status", "Context", "Guide"], named)
        live = (REPO / "extras" / "status" / "live.py").read_text(encoding="utf-8")
        line = live[live.index('tabs = [{"t": "overview"'):]
        line = line[:line.index("\n", line.index("\n") + 1)]
        self.assertEqual(named, re.findall(r'"l": "(\w+)"', line))


class WrapAsACommandTest(unittest.TestCase):
    """The wrap is one command that does the steps (#645): no page under docs/ describes it as steps the assistant runs by
    hand, and the pages that describe it say who carries the steps out."""

    BY_HAND = (
        re.compile(r"(?i)\bthe wrap runs `?python3 System/tools/history\.py"),
        re.compile(r"(?i)before it commits it runs `?todo\.py archive"),
        re.compile(r"(?i)\bwrap\b[^.]{0,80}\bruns? `?(python3 )?(System/tools/)?wrap_lock\.py"),
        re.compile(r"(?i)\bwrap\b[^.]{0,80}\bstages? [^.]{0,40}by name only"),
        re.compile(r"(?i)\bsteps? (1|one) to (12|13|twelve|thirteen)\b"),
        re.compile(r"(?i)\bthe assistant (takes|releases) the (wrap )?lock\b"),
    )

    def test_no_page_under_docs_describes_the_wrap_as_steps_the_assistant_runs_by_hand(self):
        found = []
        for page, text in documents():
            if not page.startswith("docs/"):
                continue
            flat = " ".join(re.sub(r"<[^>]+>", " ", text).split())
            for rule in self.BY_HAND:
                hit = rule.search(flat)
                if hit:
                    found.append("%s: %s" % (page, hit.group(0)))
        self.assertEqual([], found)

    def test_the_commands_page_and_concepts_say_one_command_carries_the_steps(self):
        for page in ("docs/reference/wrap.md", "docs/concepts.md"):
            flat = " ".join((REPO / page).read_text(encoding="utf-8").split())
            self.assertIn("System/tools/wrap.py", flat, page)
        commands = " ".join((REPO / "docs" / "reference" / "wrap.md").read_text(encoding="utf-8").split())
        self.assertIn("The steps did not change; only who carries them out.", commands)
        for word in ("*saved*", "*refused*", "*conflict*", "*failed*"):
            self.assertIn(word, commands)


class WrapWordsAfterReviewTest(unittest.TestCase):
    """The wording the release review asked for (#645)."""

    def test_the_todo_skill_names_the_wraps_commit_step_as_the_skill_numbers_it(self):
        folder = REPO / "template" / "System" / "skills" / "todo"           # the core and its references (#941)
        todo = "\n".join(f.read_text(encoding="utf-8") for f in [folder / "SKILL.md"] + sorted((folder / "reference").glob("*.md")))
        wrap = (REPO / "template" / "System" / "skills" / "threads" / "reference" / "wrap.md").read_text(encoding="utf-8")
        steps = re.findall(r"(?m)^(\d+)\. \*\*", wrap.split("**What you decide, in order.**", 1)[1].split("**The receipt**", 1)[0])
        self.assertEqual(str(len(steps)), steps[-1])
        self.assertIn("Make the one call**", wrap.split("%s. **" % steps[-1], 1)[1][:40])
        self.assertNotIn("the wrap's step 12", " ".join(todo.split()))
        self.assertIn("the wrap's step %s" % steps[-1], " ".join(todo.split()))

    def test_resume_trim_auto_is_described_as_the_assistant_writing_the_shorter_block_before_the_call(self):
        flat = " ".join((REPO / "docs" / "reference" / "wrap.md").read_text(encoding="utf-8").split())
        self.assertIn("With `auto` your assistant writes the shorter block, 75% of the limit (300 words at 400), before it makes the call", flat)
        self.assertNotIn("with `auto` it trims the block", flat)
        self.assertNotIn("in the commit message", flat.split("`resume-trim`", 1)[1][:700])

    def test_the_band_readme_starts_every_sentence_with_a_capital(self):
        text = (REPO / "extras" / "mods" / "README.md").read_text(encoding="utf-8")
        self.assertNotRegex(text, r"counts as gone\. [a-z]")
        self.assertNotRegex(text, r"(?<!e\.g)(?<!i\.e)\. [a-z][a-z]+ (wrap tool|\(`System)")

    def test_a_project_in_system_is_said_not_to_be_wrapped_by_the_tool(self):
        flat = " ".join((REPO / "docs" / "reference" / "wrap.md").read_text(encoding="utf-8").split())
        self.assertIn("A project that lives in `System/` is not wrapped by the command", flat)
        self.assertIn("move it into a zone", flat)
