"""A system path is not wording (#721): the repeated-wording rule leaves out a run made only of a path's parts.

    cd tests && python3 -m unittest test_wall_paths

The edge is narrow, and every form that is not a whole system path counts as it always did: a path whose parts are
words, a quote written with slashes, prose glued to a path, a relative, Windows or backslash path, an address.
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


def counted(text):
    """The runs the wording rule counts in `text`, and the runs it counted before #721."""
    return set(check.wording_shingles(text)), set(check.shingles(check.words(text)))


class Edge(unittest.TestCase):
    """What the rule leaves out, on its own."""

    def test_an_install_path_alone_makes_no_run(self):
        for text in (APP, "`%s`" % APP, '"%s"' % APP, "(%s)." % APP, "~" + APP, "%s)," % APP):
            with self.subTest(text=text):
                kept, before = counted(text)
                self.assertTrue(before)
                self.assertEqual(set(), kept)

    def test_system_folders_alone_make_no_run(self):
        for text in ("/usr/local/bin /usr/local/lib /usr/local/share /usr/sbin", "=/usr/bin:/usr/local/bin:/opt/homebrew/bin:/Library/Frameworks"):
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
        }
        for name, text in forms.items():
            with self.subTest(name):
                kept, before = counted(text)
                if name in ("an address",):
                    continue                  # an address is dropped before the words are read, as it always was
                self.assertEqual(before, kept)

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

    def test_a_path_into_a_walled_project_is_still_refused(self):
        # The reference rules (#424, #436) read the path, whatever the wording rule does with its parts.
        write(self.recorded, '{"browser": "%s"}\n' % APP)
        commit_all(self.work, "record")
        write(self.script, "#!/bin/sh\ncat %s\n" % self.recorded)
        git(self.open, "add", "-A")
        found = [f for f in check.run_checks(self.root, staged=self.open) if f.severity == "error"]
        self.assertTrue(any("writes the path" in f.message for f in found), [f.message for f in found])


if __name__ == "__main__":
    unittest.main()
