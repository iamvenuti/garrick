"""The Context tab asks only for judgment (#970): a workspace with a finding of every kind asks the wall, whose-is-it and which-is-right
questions, and the rest stands in one closed line, with a reason each, in no count. Invented names only."""

import datetime as dt
import json
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

from fixtures import write  # noqa: E402
from test_finding_queue import KINDS, QueueCase, fq, status  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "template" / "System" / "tools"))
import finding_kinds as FK  # noqa: E402
import nurture  # noqa: E402
import view_context  # noqa: E402

ONE = "Zones/Work/Acme Review/One.md"
FORM = [("links", ONE, "no `parent:`, a link to its thread note or hub"),
        ("links", "Zones/Work/Acme Review/Two.md", "links [[acme]], a name both wikis hold, so Obsidian picks one; name the wiki, [[Meetings/...]] or [[Knowledge/...]]"),
        ("resume", "Zones/Work/Acme Review/Threads/Pricing/Pricing.md", "Resume here names `draft.md`, which is not there"),
        ("orphan", "Wikis/Meetings/wiki/entities/birch.md", "links to no other page, and no page links to it"),
        ("names", "Zones/Work/Acme Review/Acme Review.md", "projects \"Acme\" and \"Akme\" sound alike"),
        ("brand-new", "Zones/Work/Todo.md", "is odd")]
JUDGMENT = [("links", "Zones/Work/Acme Review/Across.md", "links [[Plan]], in the Personal zone; zones never reference each other unless asked"),
            ("conflict", "Zones/Work/Acme Review/Deliverables/published.md", "Quote.xlsx: conflict"),
            ("meetings", "Wikis/Meetings/wiki/261012-call.md", "names more than one zone, so no zone may use it; keep one")]
COUNTED = {"wall", "attribution", "correction", "hooks-blocked", "wall-template", "other"}


def standing(check, path, message, kind="judgment"):
    return {"kind": kind, "check": check, "path": path, "line": "%s: %s" % (path, message)}


class ClosedLine(QueueCase):
    def setUp(self):
        super().setUp()
        write(self.root / "System" / "garrick-settings.json", "{}")          # `tidy` is `auto`, its default
        write(self.root / ONE, "# One\n")

    def all(self):
        return self.standing() + [standing(*f) for f in FORM + JUDGMENT] + [
            standing("meetings", "Wikis/Meetings/wiki/261013-call.md", "Which zone does 261013-call belong to?", kind="attribution"),
            standing("correction", "Zones/Work/Acme Review/Four.md", "Correct \"Birchwood Ltd\" to \"Birch Ltd\"", kind="correction")]

    def doc(self, rows=None, tidy=None):
        if tidy:
            write(self.root / "System" / "garrick-settings.json", json.dumps({"tidy": tidy}))
        self.record(self.all() if rows is None else rows)
        doc = fq.build_document(self.root, status, self.now)
        self.assertEqual(doc, view_context.normalise(doc, self.now.date().isoformat()))          # the reader keeps every word of it
        return doc

    def asked(self, doc):
        return [q for s in doc["scopes"] for q in s["questions"]]


class TestTheTabAsksForJudgment(ClosedLine):
    def test_one_finding_of_each_kind_asks_only_the_judgments(self):
        doc = self.doc()
        got = self.asked(doc)
        self.assertEqual(set(), {q["kind"] for q in got} - COUNTED)
        self.assertEqual({"wall", "attribution", "correction"}, {q["kind"] for q in got} & {"wall", "attribution", "correction"})
        self.assertEqual({p for _, p, _ in JUDGMENT}, {q["path"] for q in got if q["kind"] == "other"})
        for q in got:
            self.assertNotIn("plain wording", q["sentence"] + q["why"])
            self.assertNotIn("A check found something", q["sentence"])

    def test_the_rest_is_the_closed_line_with_what_where_and_why_not(self):
        doc = self.doc()
        said = {r["text"]: r["note"] for r in doc["small"]}
        self.assertEqual("Garrick could not tell which one it is.", said["\u201cOne\u201d in Work does not say which thread or project it belongs to."])
        self.assertEqual(len(doc["small"]), len({r["key"] for r in doc["small"]}))
        self.assertTrue(any("to-do list, and a check found something in it" in t for t in said), said)      # a check nobody wrote words for
        for r in doc["small"]:
            self.assertTrue(r["note"].endswith("."), r)
            self.assertNotRegex(r["text"] + r["note"], r"`|\.py|Zones/|Wikis/|plain wording\b.*yet\. Your")
            self.assertRegex(r["text"], r"Work|wiki|workspace|index|pointer|to-do|longer|resume|page|note")
        for path in ("Zones/Work/Acme Review/Two.md",):
            self.assertTrue(any("Two" in t for t in said))
        self.assertGreaterEqual(len(doc["small"]), len(FORM))

    def test_no_finding_is_lost_between_the_two(self):
        rows = [standing(*f) for f in FORM + JUDGMENT]
        doc = self.doc(rows)
        self.assertEqual(len(rows), len(self.asked(doc)) + len(doc["small"]))

    def test_a_wall_or_a_question_of_whose_it_is_is_never_in_the_closed_line(self):
        rows = [standing("walls", "Zones/Work/Acme Review/W%d.md" % n, "points across a wall", kind=k) for n, k in enumerate(("wall", "attribution", "wall-new", "judgment"))]
        doc = self.doc(rows)
        self.assertEqual([], doc["small"])
        self.assertEqual(4, len(self.asked(doc)))

    def test_nothing_of_form_is_in_a_group_or_a_count_and_a_crossing_is_asked_on_its_own(self):
        rows = [standing("links", "Zones/Work/Acme Review/N%d.md" % n, "no `parent:`, a link to its thread note or hub") for n in range(9)]
        rows += [standing("links", "Zones/Work/Acme Review/X%d.md" % n, "links [[P]], in the Personal zone; zones never reference each other unless asked") for n in range(6)]
        doc = self.doc(rows)
        self.assertEqual((9, 6), (len(doc["small"]), len(self.asked(doc))))
        self.assertEqual([[]], [s["groups"] for s in doc["scopes"]])

    def test_only_form_left_is_nothing_needs_you_with_the_line_below(self):
        doc = self.doc([standing(*f) for f in FORM])
        self.assertEqual((True, "whole", []), (doc["readable"], doc["state"], doc["scopes"]))
        self.assertEqual(len(FORM), len(doc["small"]))
        self.assertNotIn("tidy", " ".join(doc["lines"]).lower())

    def test_each_row_offers_what_the_question_offered_and_no_not_now(self):
        doc = self.doc([standing(*FORM[0])])
        (row,) = doc["small"]
        self.assertEqual(["fix-now", "keep", "open"], [a["id"] for a in row["answers"]])
        by = {a["id"]: a["send"] for a in row["answers"]}
        self.assertEqual([{"verb": "note-open", "path": ONE}], by["open"]["reqs"])
        self.assertEqual("finding", by["keep"]["req"]["verb"])
        self.assertTrue(by["fix-now"]["phrase"])

    def test_a_row_the_user_left_as_it_is_leaves_the_line(self):
        doc = self.doc([standing(*FORM[0])])
        answer = next(a for a in doc["small"][0]["answers"] if a["id"] == "keep")["send"]["req"]["answer"]
        fq.kept_put(self.root, fq.later_key("other", ONE, answer.split("-", 1)[1]), fq.file_hash(self.root, ONE))
        again = self.doc([standing(*FORM[0])])
        self.assertEqual([], again["small"])
        self.assertEqual(1, len(again["kept"]))


class TestWithTidyOnAsk(ClosedLine):
    def test_every_question_is_asked_as_before_and_the_line_holds_only_what_nobody_wrote_words_for(self):
        doc = self.doc(tidy="ask")
        rows = [r for r in self.all() if r["kind"] != "mechanical" or "(held:" in r["line"]]
        self.assertEqual(1, len(doc["small"]))
        self.assertGreaterEqual(len(self.asked(doc)) + 2, len(rows))
        self.assertIn(ONE, {q["path"] for q in self.asked(doc)})
        self.assertIn("meeting-long", {q["kind"] for q in self.asked(doc)})
        for q in self.asked(doc):
            self.assertNotIn("no plain wording", q["why"])


class TestOldAndNewTogether(ClosedLine):
    def test_a_document_of_an_older_extra_has_no_line_and_stands(self):
        doc = self.doc()
        del doc["small"]
        got = view_context.normalise(doc, "2026-11-22")
        self.assertTrue(got["readable"])
        self.assertEqual([], got["small"])

    def test_a_row_of_the_wrong_shape_is_left_out_and_the_others_stand(self):
        doc = self.doc([standing(*f) for f in FORM])
        doc["small"][0] = {"text": "x"}
        doc["small"][1]["note"] = ""
        got = view_context.normalise(doc, "2026-11-22")
        self.assertTrue(got["readable"])
        self.assertEqual(doc["small"][2:], got["small"])

    def test_beside_a_core_with_no_table_every_finding_is_asked_as_before(self):
        with mock.patch.object(status.queue_mod(), "kinds_table", return_value=None), mock.patch.object(fq, "kinds_table", return_value=None):
            doc = self.doc([standing(*f) for f in FORM])
        self.assertEqual((len(FORM), []), (len(self.asked(doc)), doc["small"]))


class TestTheMorningLine(ClosedLine):
    def items(self):
        return [nurture.Item("check", "links", ONE, FORM[0][2], kind="judgment"), nurture.Item("check", "names", ONE, "x", kind="judgment"),
                nurture.Item("check", "walls", ONE, "", kind="wall"), nurture.Item("check", "links", ONE, JUDGMENT[0][2], kind="judgment")]

    def test_it_waits_for_the_judgments_only_and_with_ask_for_all(self):
        done, ctx = {"fixed": []}, nurture.Ctx(self.root)
        self.assertEqual({"wall": 1, "judgment": 1}, nurture.waiting(done, self.items(), ctx))
        write(self.root / "System" / "garrick-settings.json", '{"tidy": "ask"}')
        self.assertEqual({"wall": 1, "judgment": 3}, nurture.waiting(done, self.items(), ctx))


del QueueCase
if __name__ == "__main__":
    unittest.main()
