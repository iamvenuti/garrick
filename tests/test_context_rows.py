"""The Context tab with a finding of each kind Garrick tidies or holds back (a long note, a Resume here block, the history moves and a
fix that was held), through the document the app reads; and one finding that cannot be read does not take the list with it. Invented
names only.

    cd tests && python3 -m unittest test_context_rows
"""

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

import context_seeds as seeds  # noqa: E402
from fixtures import write  # noqa: E402
from test_finding_queue import QueueCase, fq, status  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "template" / "System" / "tools"))
import view_context  # noqa: E402

KINDS = fq.TIDY_KINDS + fq.HISTORY_KINDS + ("fix-failed",)


def standing(plain):
    it = seeds.plain_item(plain)
    return {"kind": it["kind"], "check": it["check"], "path": it["path"], "line": it["line"]}


class Rows(QueueCase):
    def setUp(self):
        super().setUp()
        write(self.root / "System" / "garrick-settings.json", "{}")          # `tidy` is `auto`, its default

    def doc(self, rows):
        self.record(rows)
        doc = fq.build_document(self.root, status, self.now)
        self.assertEqual(doc, view_context.normalise(doc, self.now.date().isoformat()))
        return doc

    def listed(self, doc):
        """The kind of each finding the document holds: a closed line's row is told by its key."""
        of = {fq.later_key(k, seeds.plain_item(k)["path"]): k for k in KINDS}
        return [of[r["key"]] for r in doc["small"]] + [q["kind"] for s in doc["scopes"] for q in s["questions"]]

    def test_each_kind_is_in_the_list(self):
        for plain in KINDS:
            with self.subTest(plain):
                doc = self.doc([standing(plain)])
                self.assertEqual("whole", doc["state"])
                self.assertEqual([plain], self.listed(doc))

    def broken(self, bad):
        queue = status.queue_mod()
        real = queue.question

        def question(item, *args, **kwargs):
            if item["path"] == bad:
                raise KeyError("a row that cannot be read")
            return real(item, *args, **kwargs)
        return mock.patch.object(queue, "question", question)

    def test_one_row_that_fails_is_left_out_and_said(self):
        bad, good = standing("fix-failed"), standing("attribution")
        with self.broken(bad["path"]):
            doc = self.doc([bad, good])
        self.assertEqual((["attribution"], True, "whole"), (self.listed(doc), doc["readable"], doc["state"]))
        self.assertEqual("Not read: 1 finding. Garrick could not read it, so it is not in this list.", doc["lines"][0])

    def test_with_only_the_closed_line_left_the_tab_never_says_nothing_needs_you(self):
        bad = standing("fix-failed")
        with self.broken(bad["path"]):
            doc = self.doc([bad, standing("resume-long")])
        self.assertEqual((["resume-long"], False, "partial"), (self.listed(doc), doc["readable"], doc["state"]))

    def test_with_no_row_left_the_tab_never_says_nothing_needs_you(self):
        bad = standing("fix-failed")
        with self.broken(bad["path"]):
            doc = self.doc([bad])
        self.assertEqual(([], False, "partial"), (self.listed(doc), doc["readable"], doc["state"]))
        self.assertIn("Not read: 1 finding. Garrick could not read it, so it is not in this list.", doc["lines"])


if __name__ == "__main__":
    unittest.main()
