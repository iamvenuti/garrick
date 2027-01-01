"""The Context card's lower part as data (0.97.0, P7c): the context lines, *Kept by you* with its buttons and *Tidied for you* with its Undo
come in the helper's `context` document, equal to what the page's card draws for the same workspace, so the app draws them with no page.

    cd tests && python3 -m unittest test_context_lower

The page is still written in 0.97.0: each case builds it and reads its card back with a parser of its own, then compares the document's lists.
Invented names only: the zones are Work and Personal, the projects Acme and Birch.
"""

from __future__ import annotations

import html as htmllib
import json
import os
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

from fixtures import write  # noqa: E402
from test_context_card import NOW, RESUME, THREAD, CardCase, fq, status  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "template" / "System" / "tools"))
import view_context  # noqa: E402

import fake_cmux  # noqa: E402


def setUpModule():
    fake_cmux.start()


def tearDownModule():
    fake_cmux.stop()


def text(fragment: str) -> str:
    return " ".join(htmllib.unescape(re.sub(r"<[^>]+>", "", fragment)).split())


def page_lines(card: str) -> list:
    """The card's own sentences, read from its markup by class: Nothing needs you, the debt line, the kept check's age, the check's own words."""
    out = []
    card = re.sub(r'<li\b.*?</li>', "", card, flags=re.S)          # the rows of Kept by you and Tidied for you are lists of their own
    card = re.sub(r'<dialog.*?</dialog>', "", card, flags=re.S)
    for m in re.finditer(r'<(p|div) class="(?:hint nonee|hint ndebt|hint ckept|muted|clean)"[^>]*>(.*?)</\1>', card, re.S):
        t = text(m.group(2))
        if t and t not in out:
            out.append(t)
    return out


def page_kept(card: str) -> list:
    out = []
    for m in re.finditer(r'<details class="kept" data-scope="([^"]*)" data-n="\d+"><summary>(.*?)</summary>.*?<ul>(.*?)</ul></details>', card, re.S):
        name = re.search(r'<span class="muted kz">(.*?)</span>', m.group(2))
        rows = []
        for li in re.finditer(r'<li class="cxa-row"([^>]*)><div>(.*?)</div><div class="muted">(.*?)</div><button[^>]*>(.*?)</button></li>', m.group(3), re.S):
            attrs = dict(re.findall(r'data-([a-z]+)="([^"]*)"', li.group(1)))
            where = re.search(r'<small class="cxa-where">(.*?)</small>', li.group(2))
            rest = re.sub(r'<small class="cxa-where">.*?</small>', "", li.group(2))
            if "keep" in attrs:
                send = {"verb": "finding", "kind": htmllib.unescape(attrs["kind"]), "path": htmllib.unescape(attrs["path"]),
                        "answer": "unkeep" + ("-" + attrs["which"] if attrs.get("which") else "")}
                name_, sentence = "", text(rest)
            else:
                send = {"verb": "walls-unallow", "path": htmllib.unescape(attrs["path"]), "id": htmllib.unescape(attrs["id"])}
                name_, sentence = text(rest), ""
            rows.append({"where": text(where.group(1)) if where else "", "name": name_, "text": sentence, "note": text(li.group(3)),
                         "button": text(li.group(4)), "send": send})
        out.append({"scope": htmllib.unescape(m.group(1)), "name": text(name.group(1)) if name else "", "rows": rows})
    return out


def page_tidied(card: str) -> list:
    box = re.search(r'<details class="kept" id="tidied-for-you".*?<ul>(.*?)</ul></details>', card, re.S)
    if not box:
        return []
    out = []
    for li in re.finditer(r'<li class="cxa-row"([^>]*)><div>(.*?)</div><div class="muted">(.*?)</div><button[^>]*>(.*?)</button></li>', box.group(1), re.S):
        a = {k: htmllib.unescape(v) for k, v in re.findall(r'data-([a-z]+)="([^"]*)"', li.group(1))}
        out.append({"text": text(li.group(2)), "note": text(li.group(3)), "button": text(li.group(4)),
                    "send": {"verb": "finding", "kind": a["kind"], "path": a["path"], "answer": "undo-bounded", "commit": a["commit"], "repo": a["repo"]}})
    return out


def norm(rows):
    """None and "" alike: the page's attribute carries "None" for a missing commit, as the card has always drawn it."""
    return json.loads(json.dumps(rows).replace('"None"', "null"))


ALLOWED = [
    {"path": "Zones/Work/Acme/Acme.md", "id": "a1", "blob": "b1", "rule": "wording", "date": "2026-10-03", "by": "Sam", "state": "same", "href": ""},
    {"path": "Zones/Personal/Home.md", "id": "a2", "blob": "b2", "rule": "link", "date": "2026-10-04", "by": "Sam", "state": "changed", "href": ""},
]


class TheLowerPartIsThePagesOwn(CardCase):
    def doc(self):
        return fq.build_document(self.root, status, NOW, C=status.check(self.root))

    def card_of_page(self):
        with mock.patch.object(status, "allowed_data", lambda ws, link: list(ALLOWED)):
            return self.card(self.page())


    def test_the_reader_keeps_a_tidied_row(self):
        # 0.97.0 design gate: a Tidied for you row has no place and no name; the reader once checked it as a Kept by you row and dropped it.
        rel = "Zones/Work/Acme/Acme.md"
        row = {"text": "Acme.md was shortened.", "note": "Garrick did this on its own. Undo puts the page back as it was.", "button": "Undo",
               "send": {"verb": "finding", "kind": "note-long", "path": rel, "answer": "undo-bounded", "commit": "abc1234", "repo": "Zones/Work"}}
        body = {"api": 1, "today": "2026-11-05", "readable": True, "scopes": [], "left": [], "lines": [], "kept": [], "tidied": [row],
                "overrides": [], "wallgo": ""}
        read = view_context.normalise(body, "2026-11-05")
        self.assertEqual([row], read["tidied"])
        self.assertEqual([], view_context.normalise(dict(body, tidied=[dict(row, extra=1)]), "2026-11-05")["tidied"])     # still exact

    def test_the_reader_keeps_all_of_it_and_nothing_is_left_to_the_page(self):
        self.record([{"kind": "judgment", "check": "resume", "path": THREAD, "line": RESUME}])
        with mock.patch.object(status, "allowed_data", lambda ws, link: list(ALLOWED)):
            doc = self.doc()
        self.assertEqual([], doc["left"])
        self.assertEqual((), view_context.LEFT)
        read = view_context.normalise(json.loads(json.dumps(doc)), "2026-11-05")
        for name in ("lines", "kept", "kepthelp", "tidied", "overrides", "wallgo"):
            self.assertEqual(doc[name], read[name], name)

    def test_an_unreadable_queue_still_carries_the_lower_part(self):
        # no Nurture record and no wiki question: the queue cannot be read, and the card still lists what was kept
        for q in (self.meetings / "questions").glob("*.md"):
            q.unlink()
        self.knowledge_q.unlink()
        with mock.patch.object(status, "allowed_data", lambda ws, link: list(ALLOWED)):
            doc = self.doc()
        self.assertFalse(doc["readable"])
        self.assertEqual(2, len(doc["kept"]))


class ACheckThatLacksItsOtherFile(CardCase):
    """0.119.0: a kept result made without check_more.py lists few findings because most checks did not run, so the queue drops none for it."""
    PART = {"severity": "error", "check": "updates", "path": "System/tools/check_more.py", "message": "is missing, so the check stopped before most of its checks"}

    def paths(self, C):
        doc = fq.build_document(self.root, status, NOW, C=C)
        return doc["readable"], [q.get("path") for scope in doc["scopes"] for q in scope["questions"]]

    def test_a_recorded_finding_stays_and_the_missing_file_is_listed_once(self):
        mine = {"kind": "judgment", "check": "updates", "path": "System/rules.md", "line": "differs from what Garrick shipped"}
        short = {"findings": [self.PART], "errors": 1, "warnings": 0}
        for record in ([mine], [mine, {"kind": "judgment", "check": "updates", "path": self.PART["path"], "line": self.PART["message"]}], []):
            with self.subTest(recorded=len(record)):
                self.record(record)
                self.assertNotIn("System/rules.md", self.paths({"findings": [], "errors": 0, "warnings": 0})[1])      # a whole check that no longer lists it
                readable, paths = self.paths(short)
                self.assertTrue(readable)
                self.assertEqual(1 if record else 0, paths.count("System/rules.md"))
                self.assertEqual(1, paths.count(self.PART["path"]))
                tidy, said = [], lambda scope: (scope, "")
                history, _ = status.debt_history(self.root, NOW.date())
                status.finding_queues(self.root, history, short, NOW.date(), said, [], tidy)
                self.assertEqual([], tidy)                                  # Garrick tidies nothing on it


class AQuestionThatWaitsForTheCheck(CardCase):
    """#947: a question edited after the kept result adds one to its own place's count, and none of its words are in the document."""

    def doc(self):
        return view_context.normalise(json.loads(json.dumps(fq.build_document(self.root, status, NOW, C=self.C))), "2026-11-05")

    def setUp(self):
        super().setUp()
        self.C = status.check(self.root)
        later = self.C["at"] + 60 if isinstance(self.C.get("at"), (int, float)) else __import__("time").time() + 60
        self.C["at"] = later - 60
        self.later = later

    def touch(self, path, words):
        path.write_text(path.read_text().replace("**", "**%s " % words, 1), encoding="utf-8")
        os.utime(path, (self.later, self.later))

    def test_no_changed_question_no_line(self):
        self.assertEqual([], self.doc()["changed"])

    def test_each_place_has_its_own_number_and_no_word_of_the_question(self):
        meetings = sorted((self.meetings / "questions").glob("*.md"))
        self.touch(meetings[0], "ZEBRAWORD")
        self.touch(self.knowledge_q, "QUOKKAWORD")
        doc = self.doc()
        got = {r["scope"]: r["count"] for r in doc["changed"]}
        self.assertEqual(1, got.pop("Wikis/Knowledge"))
        self.assertEqual([1], list(got.values()))
        self.assertTrue(all(s.startswith("Zones/") for s in got))
        for word in ("ZEBRAWORD", "QUOKKAWORD"):
            self.assertNotIn(word, json.dumps(doc))
        self.assertNotIn(self.knowledge_q.name, json.dumps(doc))

    def test_a_failed_or_missing_check_result_says_nothing(self):
        self.touch(self.knowledge_q, "QUOKKAWORD")
        for C in (None, dict(self.C, failed=True), dict(self.C, pending=True)):
            self.C = C
            self.assertEqual([], fq.build_document(self.root, status, NOW, C=C).get("changed", []), C)


class AnOlderExtra(unittest.TestCase):
    def test_a_document_with_no_lower_part_reads_with_it_empty(self):          # mixed versions: a 0.96.0 extra under a 0.97.0 core
        old = {"api": 1, "today": "2026-11-05", "readable": True, "scopes": [], "left": ["context lines", "kept by you", "tidied for you"]}
        read = view_context.normalise(old, "2026-11-05")
        self.assertTrue(read["readable"])
        self.assertEqual(([], [], [], [], ""), (read["lines"], read["kept"], read["tidied"], read["overrides"], read["wallgo"]))

    def test_a_lower_part_of_the_wrong_shape_is_empty_and_the_queue_stands(self):
        bad = {"api": 1, "today": "2026-11-05", "readable": True, "scopes": [], "left": [], "lines": [3], "kept": [{"scope": 1}], "tidied": "x",
               "overrides": []}
        read = view_context.normalise(bad, "2026-11-05")
        self.assertTrue(read["readable"])
        self.assertEqual(([], [], []), (read["lines"], read["kept"], read["tidied"]))


if __name__ == "__main__":
    unittest.main()
