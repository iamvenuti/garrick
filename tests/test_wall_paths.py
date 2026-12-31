"""A system path is not wording (#721): the repeated-wording rule leaves out a run made only of a path's parts.

    cd tests && python3 -m unittest test_wall_paths

The edge is narrow, and every form that is not a whole system path counts as it always did: a path whose parts are
words, a quote written with slashes, prose glued to a path, a relative, Windows or backslash path, an address.
A run of words may cross paths only when it names at most one bundle (0.89.1): a walled sentence written as several
bundle paths in a row is wording. Each refused form below was refused by v0.89.0 and stays so.
The reference rules read paths as before (#424, #436); this file holds only the wording rule.

Invented parties only: Acme Corp (`acme`, zone Work, walled) and Cedar Ltd (`cedar`, zone Ventures, open).
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

from fixtures import HAVE_GIT, commit_all, git, write  # noqa: E402
from zone_fixture import build  # noqa: E402

import check  # noqa: E402

APP = "/Applications/Birch Viewer.app/Contents/MacOS/Birch Viewer"
QUOTE = "the floor price for birch is ten percent below list"      # eleven words, seven of them content words


# Two walled sentences that hold `app` and system-folder words (0.88.0's X1). Written as bundle paths in a row, the
# words of the paths are the words of the sentence.
ROW2 = "applications floor price app applications cedar renewal app"
ROW3 = ROW2 + " applications final list app"
ROW4 = ROW3 + " applications birch viewer app"
ROWMAC = ("applications floor price app contents macos floor price "
          "applications cedar renewal app contents macos cedar renewal")
BUNDLES = {
    "two": ROW2,
    "three": ROW3,
    "four": ROW4,
}
PATHS = {
    "two": "/Applications/Floor Price.app /Applications/Cedar Renewal.app",
    "three": "/Applications/Floor Price.app /Applications/Cedar Renewal.app /Applications/Final List.app",
    "four": "/Applications/Floor Price.app /Applications/Cedar Renewal.app /Applications/Final List.app "
            "/Applications/Birch Viewer.app",
}
MAC = ("/Applications/Floor Price.app/Contents/MacOS/Floor Price "
       "/Applications/Cedar Renewal.app/Contents/MacOS/Cedar Renewal")
NESTED = "/Applications/Floor Price.app/Cedar Renewal.app/Contents/Final List.app"
NESTED_WORDS = "applications floor price app cedar renewal app contents final list app"


def counted(text):
    """The runs the wording rule counts in `text`, and the runs it counted before #721."""
    before = set(check.shingles(check.words(text)))
    after = set(check.wording_shingles(text)) if hasattr(check, "wording_shingles") else before
    return after, before


class Edge(unittest.TestCase):
    """What the rule leaves out, on its own."""

    def test_an_install_path_alone_makes_no_run(self):
        for text in (APP, "`%s`" % APP, '"%s"' % APP, "(%s)." % APP, "~" + APP, "%s)," % APP):
            with self.subTest(text=text):
                kept, before = counted(text)
                self.assertTrue(before)
                self.assertEqual(set(), kept)

    def test_system_folders_alone_make_no_run(self):
        for text in ("/usr/local/opt/homebrew/Cellar/lib/share/bin", "=/usr/local/opt/homebrew/Cellar/lib/share/bin:"):
            with self.subTest(text=text):
                kept, before = counted(text)
                self.assertTrue(before)
                self.assertEqual(set(), kept)

    def test_forms_that_are_not_a_whole_system_path_count_as_before(self):
        forms = {
            "words as the parts of a path": "/Users/jo/the-floor-price-for-birch-is-ten-percent-below-list",
            "a quote with slashes": "acme/pricing/floor/is/ten/percent/below/list/today",
            "a quote with slashes and a system folder": "acme/Library/floor/is/ten/percent/below/list/today",
            "a quote in the folders of a path": "/Library/%s" % QUOTE.replace(" ", "/"),
            "a quote after a system folder": "/usr/local/bin/%s" % QUOTE.replace(" ", "/"),
            "a quote with a home folder": "~/%s" % QUOTE.replace(" ", "/"),
            "a relative path": "Applications/Birch Viewer.app/Contents/MacOS/Birch Viewer",
            "prose glued to a path": "floor/Applications/Birch Viewer.app/Contents/MacOS/Birch Viewer",
            "a path with a user's name": "/Users/jo/Applications/Birch Viewer.app/Contents/MacOS/Birch Viewer",
            "a binary of another name": "/Applications/Birch Viewer.app/Contents/MacOS/Birch Helper",
            "a longer name than three words": "/Applications/the floor price for birch.app/Contents/MacOS/the floor price for birch",
            "a name in another case": "/applications/Birch Viewer.app/Contents/MacOS/Birch Viewer",
            "a folder that goes on": "/Applications/Birch Viewer.app/Contents/MacOS/Birch Viewer/extra/more",
            "a backslash path": "\\Applications\\Birch Viewer.app\\Contents\\MacOS\\Birch Viewer",
            "a Windows path": "C:\\Program Files\\Birch Viewer\\Birch Viewer.exe and the rest",
            "an address": "file:///Applications/Birch Viewer.app/Contents/MacOS/Birch Viewer now",
            "an accent after the path": "/usr/local/bin\u0301x is where the floor price for birch is kept",
            "a slash in prose": "the floor price for birch is ten percent below list/ceiling or so",
            "a url": "https://acme.example/the-floor-price-for-birch-is-ten-percent-below-list",
            "a Windows path with words": "C:\\Users\\jo\\the floor price for birch is ten percent below list",
            "prose glued to a path in a sentence": "see the floor price for birch is ten percent below list/Applications/Birch Viewer.app",
        }
        for name, text in forms.items():
            with self.subTest(name):
                kept, before = counted(text)
                if name in ("an address",):
                    continue                  # an address is dropped before the words are read, as it always was
                self.assertEqual(before, kept)

    def test_a_quote_written_as_one_bundle_name_counts_as_before(self):
        # 0.87.0's X1: one word of a bundle name is one token of words(), so a hyphen or an underscore ends it.
        dashed, scored = QUOTE.replace(" ", "-"), QUOTE.replace(" ", "_")
        forms = {
            "hyphens": "/%s.app" % dashed,
            "underscores": "/%s.app" % scored,
            "hyphens under Applications": "/Applications/%s.app" % dashed,
            "underscores under Applications": "/Applications/%s.app" % scored,
            "hyphens with the binary": "/Applications/%s.app/Contents/MacOS/%s" % (dashed, dashed),
            "underscores with the binary": "/Applications/%s.app/Contents/MacOS/%s" % (scored, scored),
            "a home folder": "~/%s.app" % dashed,
            "a home folder, underscores": "~/%s.app" % scored,
            "in a sentence": "open /Applications/%s.app now" % dashed,
            "in a list": "x=/%s.app" % dashed,
            "in backticks": "See `/%s.app` for the terms." % dashed,
            "three words of hyphens": "/the-floor-price for birch-is-ten percent below-list.app",
        }
        quote = set(check.shingles(check.words(QUOTE)))
        for name, text in forms.items():
            with self.subTest(name):
                kept, before = counted(text)
                self.assertTrue(quote & before, "the form holds the quote")
                self.assertEqual(before & quote, kept & quote, "no run of the quote is left out")

    def test_bundle_paths_in_a_row_count_as_before(self):
        # 0.88.0's X1: one run that crosses two bundles is a sentence, not a path, even when every word of it comes
        # from a path made of `app` and system-folder words.
        forms = {
            "two in a row": PATHS["two"],
            "three in a row": PATHS["three"],
            "four in a row": PATHS["four"],
            "in a home folder": "~/Applications/Floor Price.app ~/Applications/Cedar Renewal.app",
            "in a sentence": "open %s now" % PATHS["two"],
            "in a list item": "- %s" % PATHS["two"],
            "in code spans": "`/Applications/Floor Price.app` `/Applications/Cedar Renewal.app`",
            "with commas": "/Applications/Floor Price.app,/Applications/Cedar Renewal.app",
            "bundles inside bundles": NESTED,
        }
        for name, text in forms.items():
            with self.subTest(name):
                kept, before = counted(text)
                self.assertTrue(before)
                self.assertEqual(before, kept, "a run across two bundles is wording")

    def test_two_bundles_hold_the_sentence_they_spell(self):
        for key, sentence in BUNDLES.items():
            with self.subTest(key):
                kept, _ = counted(PATHS[key])
                self.assertTrue(set(check.shingles(check.words(sentence))) <= kept)

    def test_two_install_paths_in_a_row_lose_only_the_run_of_each(self):
        # Each path alone is eight words and goes; every run that crosses from one to the other is wording.
        kept, before = counted(MAC)
        runs = list(check.shingles(check.words(ROWMAC)))
        self.assertEqual(9, len(runs))
        self.assertEqual(set(runs[1:8]), kept)
        self.assertEqual(set(runs[1:8]) | {runs[0], runs[8]}, before)

    def test_two_identical_install_paths_lose_only_the_run_of_each(self):
        text = APP + " " + APP
        kept, before = counted(text)
        runs = list(check.shingles(check.words(text)))
        self.assertEqual(9, len(runs))
        self.assertEqual(set(runs[1:8]), kept)

    def test_one_install_path_makes_no_run_at_one_two_or_three_words(self):
        for name in ("Birch", "Birch Viewer", "Birch Viewer Pro"):
            for text in ("/Applications/%s.app/Contents/MacOS/%s" % (name, name), "~/Applications/%s.app/Contents/MacOS/%s" % (name, name),
                         "/Applications/%s.app" % name, "/usr/local/opt/homebrew/Cellar/lib/share/bin"):
                with self.subTest(text=text):
                    kept, _ = counted(text)
                    self.assertEqual(set(), kept)

    def test_one_path_inside_a_line_of_code_makes_no_run_of_its_own(self):
        for text in ('exec "%s" --headless' % APP, 'subprocess.run(["%s", "--x"])' % APP, "BROWSER='%s'" % APP):
            with self.subTest(text=text):
                kept, before = counted(text)
                self.assertTrue(before - kept, "the run of the path alone goes")
                self.assertTrue(kept <= before)

    def test_a_path_inside_a_sentence_leaves_the_words_either_side_counted(self):
        text = "The %s sits at %s and %s." % (QUOTE, APP, QUOTE)
        kept, before = counted(text)
        words = check.words(QUOTE)
        self.assertTrue(set(check.shingles(words)) <= kept)
        self.assertTrue(kept)
        self.assertTrue(kept <= before)

    def test_a_run_that_takes_in_one_word_beside_the_path_still_counts(self):
        # The edge is a whole run inside paths: one word of prose in it is wording, as it was.
        # One word of prose and seven of the path: the run holds a word that is not a path part.
        kept, before = counted("held at %s" % APP)
        self.assertEqual(2, len(kept))
        self.assertEqual(1, len(before - kept))       # only the run inside the path goes


@unittest.skipUnless(HAVE_GIT, "git is not installed")
class Commit(unittest.TestCase):
    """The issue's two cases, through the staged-commit check on a fixture workspace."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name).resolve() / "Workspace"
        build(self.root)
        env = mock.patch.dict(os.environ, {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"})
        env.start()
        self.addCleanup(env.stop)
        self.work = self.root / "Zones" / "Work"
        self.open = self.root / "Zones" / "Ventures"
        self.recorded = self.work / "Harbour" / "Sources" / "recorded.json"
        self.script = self.open / "Orchard" / "Deliverables" / "build.sh"
        for zone in (self.work, self.open):
            git(zone, "init", "-q")

    def refused(self, json_text, script_text):
        for old in (self.script, self.open / "Orchard" / "Deliverables" / "note.md"):
            if old.exists():
                old.unlink()
        write(self.recorded, json_text)
        commit_all(self.work, "record")
        write(self.script, script_text)
        git(self.open, "add", "-A")
        found = check.run_checks(self.root, staged=self.open)
        return [f for f in found if f.severity == "error" and "repeats wording" in f.message]

    def test_two_files_that_share_only_an_install_path_commit(self):
        found = self.refused('{"binary": "%s"}\n' % APP, '#!/bin/sh\nBROWSER="%s"\n"$BROWSER" --headless\n' % APP)
        self.assertEqual([], found)

    def test_the_same_two_files_that_also_share_eight_content_words_are_refused(self):
        found = self.refused('{"browser": "%s", "note": "%s"}\n' % (APP, QUOTE),
                             '#!/bin/sh\nBROWSER="%s"\n# %s\n' % (APP, QUOTE))
        self.assertEqual(1, len(found))

    def test_a_quote_written_as_the_parts_of_a_path_is_refused(self):
        found = self.refused('{"note": "%s"}\n' % QUOTE, '#!/bin/sh\ncd /Users/jo/%s\n' % QUOTE.replace(" ", "-"))
        self.assertEqual(1, len(found), "the parts of a path that are words are wording")
        found = self.refused('{"note": "%s"}\n' % QUOTE, '#!/bin/sh\ncd /usr/local/%s\n' % QUOTE.replace(" ", "/"))
        self.assertEqual(1, len(found))

    def test_a_quote_written_as_a_bundle_name_is_refused(self):
        dashed, scored = QUOTE.replace(" ", "-"), QUOTE.replace(" ", "_")
        scripts = {
            "hyphens": "open /Applications/%s.app\n" % dashed,
            "underscores": "open /%s.app\n" % scored,
            "hyphens with the binary": 'BROWSER="/Applications/%s.app/Contents/MacOS/%s"\n' % (dashed, dashed),
            "a home folder": "open ~/%s.app\n" % dashed,
            "in a sentence": "# open /Applications/%s.app now\n" % dashed,
        }
        for name, body in scripts.items():
            with self.subTest(name):
                found = self.refused('{"note": "%s"}\n' % QUOTE, "#!/bin/sh\n" + body)
                self.assertEqual(1, len(found))
        with self.subTest("a Markdown note"):
            write(self.recorded, '{"note": "%s"}\n' % QUOTE)
            commit_all(self.work, "record")
            write(self.open / "Orchard" / "Deliverables" / "note.md", "# Note\n\nSee `/%s.app` for the terms.\n" % dashed)
            git(self.open, "add", "-A")
            found = [f for f in check.run_checks(self.root, staged=self.open)
                     if f.severity == "error" and "repeats wording" in f.message]
            self.assertTrue(found)

    def test_bundle_paths_in_a_row_are_refused(self):
        # 0.88.0's X1 (S1 to S3): a walled sentence that holds `app` and system-folder words, written as bundle paths.
        for key in ("two", "three", "four"):
            for form, body in {
                "plain": PATHS[key],
                "in a home folder": PATHS[key].replace("/Applications", "~/Applications"),
                "in a sentence": "# open %s now" % PATHS[key],
                "in a variable": 'APPS="%s"' % PATHS[key],
            }.items():
                with self.subTest(key + " " + form):
                    found = self.refused('{"note": "%s"}\n' % BUNDLES[key], "#!/bin/sh\n%s\n" % body)
                    self.assertEqual(1, len(found))
        with self.subTest("separated by Contents and MacOS"):
            found = self.refused('{"note": "%s"}\n' % ROWMAC, "#!/bin/sh\nopen %s\n" % MAC)
            self.assertEqual(1, len(found))
        with self.subTest("bundles inside bundles"):
            found = self.refused('{"note": "%s"}\n' % NESTED_WORDS, "#!/bin/sh\nopen %s\n" % NESTED)
            self.assertEqual(1, len(found))
        for form, body in {"a list item": "- %s\n" % PATHS["three"],
                           "a code span": "See `/Applications/Floor Price.app` `/Applications/Cedar Renewal.app` "
                                          "`/Applications/Final List.app` for the terms.\n"}.items():
            with self.subTest("a Markdown note, " + form):
                self.refused('{"note": "%s"}\n' % ROW3, "")
                write(self.open / "Orchard" / "Deliverables" / "note.md", "# Note\n\n" + body)
                git(self.open, "add", "-A")
                found = [f for f in check.run_checks(self.root, staged=self.open)
                         if f.severity == "error" and "repeats wording" in f.message]
                self.assertTrue(found)

    def test_a_system_folder_word_between_slashes_in_prose_is_refused(self):
        # 0.85.0's L1 and C6.
        said = "the library contents usr bin of the floor price for birch is ten percent below list"
        scripts = {
            "words of folders in prose": "# the Library/Contents/usr bin of the floor price for birch is ten percent below list\n",
            "with a first slash": "# the /Library/Contents/usr bin of the floor price for birch is ten percent below list\n",
            "a folder in the middle": "cd /usr/library/bin of the floor price for birch is ten percent below list\n",
        }
        for name, body in scripts.items():
            with self.subTest(name):
                found = self.refused('{"note": "%s"}\n' % said, "#!/bin/sh\n" + body)
                self.assertEqual(1, len(found))
        walled = "the floor price library usr bin for birch is ten percent below list"
        for name, body in {
            "as middle parts of a path": "cd /the/floor/price/Library/usr/bin/for/birch/is/ten/percent/below/list\n",
            "as middle parts, with a first folder": "cd /usr/the/floor/price/Library/usr/bin/for/birch/is/ten/percent/below/list\n",
        }.items():
            with self.subTest(name):
                found = self.refused('{"note": "%s"}\n' % walled, "#!/bin/sh\n" + body)
                self.assertEqual(1, len(found))

    def test_a_bundle_name_that_is_a_walled_phrase_is_refused(self):
        found = self.refused('{"note": "%s"}\n' % QUOTE,
                             "#!/bin/sh\nopen \"/Applications/%s.app\"\n" % QUOTE)
        self.assertEqual(1, len(found), "more than three words is no bundle")
        found = self.refused('{"note": "%s"}\n' % QUOTE,
                             '#!/bin/sh\nBROWSER="/Applications/%s.app/Contents/MacOS/%s"\n' % (QUOTE, QUOTE))
        self.assertEqual(1, len(found))

    def test_one_install_path_is_allowed_at_one_two_and_three_words(self):
        for name in ("Birch", "Birch Viewer", "Birch Viewer Pro"):
            for where in ("/Applications", "~/Applications"):
                path = "%s/%s.app/Contents/MacOS/%s" % (where, name, name)
                with self.subTest(path):
                    found = self.refused('{"binary": "%s"}\n' % path, '#!/bin/sh\nBROWSER="%s"\n"$BROWSER" --headless\n' % path)
                    self.assertEqual([], found)

    def test_system_folder_paths_are_allowed(self):
        path = "/usr/local/opt/homebrew/Cellar/lib/share/bin"
        found = self.refused('{"dirs": "%s"}\n' % path, '#!/bin/sh\nexport PATH="%s"\n' % path)
        self.assertEqual([], found)

    def test_a_list_of_system_paths_is_refused(self):
        # Several paths are several tokens: a run across them is wording, however each part is spelled (0.89.1 fix).
        for name, paths in {
            "colon-joined": "/usr/local/bin:/usr/local/lib:/opt/homebrew/bin:/usr/local/share:/Library/Frameworks",
            "space-joined": "/usr/local/bin /usr/local/lib /opt/homebrew/bin /usr/local/share",
        }.items():
            with self.subTest(name):
                found = self.refused('{"dirs": "%s"}\n' % paths, '#!/bin/sh\nexport PATH="%s"\n' % paths)
                self.assertEqual(1, len(found))

    def test_a_run_across_paths_that_name_one_bundle_or_none_is_refused(self):
        # X2: the bundle's name is not what makes a path one path. Each row is made of two or three paths' parts.
        rows = {
            "a bundle and a list of folders": (
                "acme pays birch private share system resources local",
                "/Acme pays Birch.app/Contents/MacOS/Acme pays Birch /private/share/System/Resources/local"),
            "one bundle three times": (
                "floor price app floor price app floor price app",
                "/Floor Price.app /Floor Price.app /Floor Price.app"),
            "one bundle with its binary and again": (
                "floor price app contents macos floor price floor price app",
                "/Floor Price.app/Contents/MacOS/Floor Price /Floor Price.app"),
            "two identical install paths": (
                "contents macos floor price applications floor price app contents",
                "/Applications/Floor Price.app/Contents/MacOS/Floor Price /Applications/Floor Price.app/Contents/MacOS/Floor Price"),
        }
        for name, (walled, staged) in rows.items():
            with self.subTest(name):
                found = self.refused('{"note": "%s"}\n' % walled, "#!/bin/sh\nopen %s\n" % staged)
                self.assertEqual(1, len(found))

    def test_an_install_path_inside_code_is_allowed(self):
        found = self.refused('{"binary": "%s"}\n' % APP,
                             'import subprocess\nsubprocess.run(["%s", "--headless"], check=True)\n' % APP)
        self.assertEqual([], found)

    def test_a_path_into_a_walled_project_is_still_refused(self):
        # The reference rules (#424, #436) read the path, whatever the wording rule does with its parts.
        write(self.recorded, '{"browser": "%s"}\n' % APP)
        commit_all(self.work, "record")
        write(self.script, "#!/bin/sh\ncat %s\n" % self.recorded)
        git(self.open, "add", "-A")
        found = [f for f in check.run_checks(self.root, staged=self.open) if f.severity == "error"]
        self.assertTrue(any("writes the path" in f.message for f in found), [f.message for f in found])


class Docs(unittest.TestCase):
    def test_the_check_page_says_what_the_rule_does(self):
        # docs/reference/check.md: an install path no longer holds a file back; the rest is passed with `check.py allow`.
        page = " ".join((Path(__file__).resolve().parent.parent / "docs" / "reference" / "check.md").read_text(encoding="utf-8").split())
        self.assertIn("install path that a walled zone also holds", page)
        self.assertIn("Anything else the check holds back is passed with `check.py allow`, from a terminal.", page)
        kept, _ = counted(APP)
        self.assertEqual(set(), kept, "the page says an install path no longer holds a file back")


if __name__ == "__main__":
    unittest.main()
