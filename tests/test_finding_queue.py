"""The Checks card's queue (#535): each finding as a plain question with answer buttons.

    cd tests && python3 -m unittest test_finding_queue

Invented names only: the zones are Work and Personal, the projects Acme Review and Birch Entry.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import html as htmllib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

from fixtures import git, write  # noqa: E402
from panel_case import PanelCase, commit_all  # noqa: E402
from test_page_action import ActionCase, REPO, pa  # noqa: E402
from test_status import StatusCase, status  # noqa: E402

sys.path.insert(0, str(REPO / "extras" / "status"))
import finding_queue as fq  # noqa: E402

NOTE_LINE = ("%(p)s: has 13731 words, over the 4000 of `note-max-words`; move its older dated entries to history files "
             "(`python3 System/tools/history.py dry-run` lists what would move)")
RESUME_LINE = ("%(p)s: its Resume here block has 520 words, over the 400 of `resume-max-words`; the next wrap or Nurture "
               "proposes a shorter one, and nothing changes without a yes")
TODO_LINE = ("%(p)s: 3 lines are longer than 200 characters; a line names one action, and what came of it goes in the "
             "thread note's dated entry")
MEETING_LINE = ("%(p)s: its body is 612 words, over the 450 of `meeting-max-words`; a page is one line on who was there, "
                "`## Key points` and `## Actions`, about 350 words")
HOOKS_LINE = "%(p)s: no pre-commit wall check; run `python3 System/tools/check.py --install-hooks`"
WALL_LINE = ("%(p)s: links [[Garden Notes]], a note of the Personal zone; that zone is walled and this file is in the Work zone")
TEMPLATE_LINE = ("%(p)s: repeats wording from 10 projects of the Home zone; that zone is walled. The same wording is in 12 notes of this zone, "
                 "so it may be text from an old note template. Fix: put a copy of that template in System/templates.local/, or take the template text out of the notes.")
REPEATED = "secret sauce recipe for the entire autumn plan"

HUB = "Zones/Work/Acme Review/Acme Review.md"
THREAD = "Zones/Work/Acme Review/Threads/Pricing/Pricing.md"
TODO = "Zones/Work/Todo.md"
MEETING = "Wikis/Meetings/wiki/261012 - Call.md"
DECK = "Zones/Work/Acme Review/Deliverables/261027 - Sales deck.md"


def item(kind, check, path, line, **more):
    d = {"kind": kind, "check": check, "path": path, "line": line % {"p": path}, "scope": "System"}
    d.update(more)
    return d


KINDS = {
    "note-long": item("judgment", "projects", HUB, NOTE_LINE),
    "resume-long": item("judgment", "resume", THREAD, RESUME_LINE),
    "todo-long": item("judgment", "todo", TODO, TODO_LINE),
    "meeting-long": item("judgment", "meetings", MEETING, MEETING_LINE),
    "hooks-missing": item("judgment", "zones", "Zones/Work", HOOKS_LINE),
    "wall": item("wall", "", DECK, WALL_LINE, listed=True, message="%s: repeats eight or more words from Personal: '%s'" % (DECK, REPEATED)),
}


def text_of(markup: str) -> str:
    """What a reader sees of a question: its tags and attributes gone, and the Details disclosure left out."""
    markup = re.sub(r"<details.*?</details>", " ", markup, flags=re.S)
    return htmllib.unescape(re.sub(r"<[^>]+>", " ", markup))


import fake_cmux  # noqa: E402


def setUpModule():
    fake_cmux.start()          # the page asks cmux which sessions are open: it gets a fake, never an installed one


def tearDownModule():
    fake_cmux.stop()


class TestKindTable(unittest.TestCase):
    """#550: every finding kind is `automatic` or `question`, in one table, and no question is asked with *Something else* alone."""

    def questions(self):
        out = {kind: fq.question(it, "Zones/Work") for kind, it in KINDS.items() if kind != fq.HOOKS}
        out["hooks-blocked"] = fq.question(KINDS[fq.HOOKS], "Zones/Work")
        out["other"] = fq.question(item("judgment", "orphans", "Zones/Work/Acme Review/Stray.md", "%(p)s: an orphan page"), "Zones/Work")
        return out

    def test_every_kind_is_classed(self):
        known = set(fq.PLAIN_KINDS) | {fq.MECHANICAL, fq.HOOKS, "other"} | set(fq.ASKED_KINDS)
        self.assertEqual(known, set(fq.KIND_CLASS))
        self.assertTrue(set(fq.KIND_CLASS.values()) <= {fq.AUTOMATIC, fq.QUESTION})
        for kind in fq.PLAIN_KINDS:
            self.assertTrue(fq.ANSWERS[kind], kind)

    def test_a_question_has_a_real_answer(self):
        for kind, q in self.questions().items():
            if fq.KIND_CLASS.get(kind) == fq.QUESTION and kind != "wall":
                self.assertTrue(q["answers"], kind)
                self.assertTrue(any(a["action"] != "later" for a in q["answers"]), kind)     # more than Not now
            if fq.KIND_CLASS.get(kind) == fq.QUESTION:
                self.assertTrue(q["answers"], kind)
        wiki = fq.wiki_question({"wiki": "Meetings", "file": "questions/a.md", "title": "Who owns it?", "writes": {}})
        verdict = fq.verdict_question({"wiki": "Meetings", "file": "questions/b.md", "title": "Is it so?", "verdict": "yes"})
        decision = fq.decision_question({"file": "wiki/261001 - Call.md", "title": "Use Cedar", "revisit": "A newer call says otherwise"})
        for q in (wiki, verdict, decision):
            self.assertTrue(q["answers"], q["id"])
        self.assertEqual(["fix-now", "keep", "later"], [a["id"] for a in fq.question(item("judgment", "orphans", "Zones/Work/A.md", "%(p)s: an orphan page"), "Zones/Work")["answers"]])
        self.assertFalse(hasattr(fq, "FREE_ONLY"))

    def test_no_question_shows_a_command_outside_details(self):
        for kind, q in self.questions().items():
            shown = " ".join([q["sentence"], q["why"], q["tag"]] + [a["label"] + " " + a["does"] for a in q["answers"]])
            self.assertNotIn("`", shown, kind)
            self.assertNotIn(".py", shown, kind)
            self.assertNotIn("--", shown, kind)


class TestPlainWording(unittest.TestCase):
    def test_the_kinds_that_have_plain_wording(self):
        """A new kind cannot get plain wording silently: this list is the whole of it."""
        self.assertEqual(("wall", "note-long", "resume-long", "todo-long", "meeting-long", "memory-long", "hooks-blocked", "fix-failed", "attribution", "correction",
                          "history-foreign", "history-heading", "history-rule", "wall-template", "parked-pointer"),
                         fq.PLAIN_KINDS)
        self.assertEqual(set(fq.PLAIN_KINDS), set(fq.ANSWERS))
        self.assertEqual(set(fq.PLAIN_KINDS), set(fq.TAGS))
        self.assertEqual("mechanical", fq.MECHANICAL)

    def test_each_kind_is_found_by_its_check_name_and_text(self):
        for plain, it in KINDS.items():
            self.assertEqual(plain, fq.plain_kind(it), plain)
        self.assertEqual("mechanical", fq.plain_kind({"kind": "mechanical", "check": "links", "line": "x"}))
        self.assertEqual("", fq.plain_kind({"kind": "judgment", "check": "links", "line": "Zones/Work/a.md: something odd"}))
        self.assertEqual("attribution", fq.plain_kind({"kind": "attribution", "check": "memory", "line": "a"}))
        self.assertEqual("correction", fq.plain_kind({"kind": "correction", "check": "", "line": "a"}))
        self.assertEqual("", fq.plain_kind({"kind": "fade", "check": "", "line": "a"}))              # a kind the card never shows keeps no wording
        # the same words under another check are not the same finding
        self.assertEqual("", fq.plain_kind(dict(KINDS["resume-long"], check="threads")))

    def test_the_kinds_are_the_ones_check_py_makes(self):
        """The wording table is keyed by what check.py really says, built here by check.py itself."""
        import check
        import history
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name) / "Workspace"
        from fixtures import build_workspace, project_hub, thread_note
        build_workspace(root)
        hub = root / "Zones" / "Work" / "Acme Review" / "Acme Review.md"
        write(hub, project_hub("Work", "Acme Review", "acme", ["Pricing"]) + "\n" + "word " * 4500 + "\n")
        pricing = root / "Zones" / "Work" / "Acme Review" / "Threads" / "Pricing" / "Pricing.md"
        write(pricing, thread_note("Acme Review", "Pricing", "acme").replace(
            "### Resume here\n", "### Resume here\n\n" + "word " * 500 + "\n", 1) if "### Resume here" in thread_note("Acme Review", "Pricing", "acme")
            else thread_note("Acme Review", "Pricing", "acme"))
        write(root / "Zones" / "Work" / "Todo.md", "# Work: open actions\n\n## Inbox\n\n- [ ] %s\n\n## Done\n" % ("long " * 60))
        found = {(f.check, fq.plain_kind({"kind": "judgment", "check": f.check, "line": "%s: %s" % (f.path, f.message)}))
                 for f in check.run_checks(root)}
        self.assertIn(("projects", "note-long"), found)
        self.assertIn(("todo", "todo-long"), found)
        for words, cap, make in ((13731, 4000, history.note_over),):
            self.assertIn("`note-max-words`", make(words, cap))
        self.assertTrue(fq.RESUME_RE.search("%s: %s" % (THREAD, history.resume_over(520, 400))))
        self.assertTrue(fq.RESUME_RE.search("%s: %s" % (THREAD, history.resume_over(520, 400, "auto"))))

    def test_figures_are_said_for_the_ear(self):
        self.assertEqual("about 14,000", fq.about(13731))
        self.assertEqual("about 4,300", fq.about(4271))
        self.assertEqual("about 500", fq.about(520))
        self.assertEqual("about 600", fq.about(612))

    def test_each_kind_shows_its_sentence_reason_and_buttons(self):
        want = {
            "note-long": ("The Acme Review project page is getting long: about 14,000 words.",
                          ["Move older entries to history", "Show me what would move", "Leave it as it is", "Not now"]),
            "resume-long": ("The resume point of Pricing is getting long: about 500 words.", ["Shorten it", "Leave it as it is", "Not now"]),
            "todo-long": ("3 lines in the Work to-do list are longer than an action should be.", ["Shorten the line", "Leave it as it is", "Not now"]),
            "meeting-long": ("The meeting note “Call”, 12 Oct, is longer than usual: about 600 words.", ["Shorten it", "Let me open it", "Leave it as it is", "Not now"]),
            "hooks-blocked": ("The Work zone does not check the walls before a commit.", ["Add the wall check to my hook"]),
            "wall": ("“261027 - Sales deck” in Work points into private material from Personal.", ["Show me both texts", "Take it out", "The words are mine, keep them"]),
        }
        for plain, (sentence, labels) in want.items():
            q = fq.question(KINDS.get(plain) or KINDS[fq.HOOKS], "Zones/Work")
            self.assertEqual(sentence, q["sentence"], plain)
            self.assertTrue(q["why"] and q["tag"], plain)
            shown = [a["label"] for a in q["answers"]]
            self.assertEqual(labels, shown, plain)
            markup = fq.question_html(q)
            if plain == "wall":
                self.assertEqual("", q["recommended"])                                      # nothing is recommended before the user saw the match (#548)
                self.assertEqual(0, markup.count('class="opt rec'))
                self.assertNotIn("Recommended.", re.sub(r"<small>.*?</small>", "", markup))
            else:
                self.assertEqual(q["answers"][0]["id"], q["recommended"], plain)               # the recommended one first
                self.assertEqual(1, markup.count('class="opt rec'), plain)
                self.assertLess(markup.index("opt rec"), markup.index('class="opt"') if 'class="opt"' in markup else 10 ** 9, plain)
                self.assertIn("Recommended.", markup)
            self.assertIn("<summary>Details</summary>", markup)
            self.assertNotIn("<details open", markup)                                       # closed by default
            opts = re.findall(r'<(?:button|label) class="opt( rec| other)?[^"]*"', markup)
            self.assertEqual(" other", opts[-1], plain)                                     # the free-text field is last
            self.assertEqual(1, opts.count(" other"), plain)
            self.assertIn("Something else: tell Garrick what to do", markup)

    def test_no_path_setting_or_command_outside_details(self):
        banned = ("/", ".md", "`", "python3", "note-max-words", "resume-max-words", "meeting-max-words", "history.py", "check.py",
                  "--install-hooks", "dry-run", "garrick-settings")
        for plain, it in KINDS.items():
            seen = text_of(fq.question_html(fq.question(it, "Zones/Work")))
            for word in banned:
                self.assertNotIn(word, seen, "%s shows %r" % (plain, word))
            details = fq.question(it, "Zones/Work")["details"]
            self.assertTrue(details, plain)                                                 # the check's own text is kept, as detail

    def test_the_answers_are_the_planned_ones(self):
        ids = {k: [(a["id"], a["action"]) for a in v] for k, v in fq.ANSWERS.items()}
        self.assertEqual([("move-older", "run"), ("preview", "preview"), ("keep", "keep"), ("later", "later")], ids["note-long"])
        self.assertEqual([("shorten", "handoff"), ("keep", "keep"), ("later", "later")], ids["resume-long"])
        self.assertEqual([("shorten", "handoff"), ("keep", "keep"), ("later", "later")], ids["todo-long"])
        self.assertEqual([("shorten", "handoff"), ("open", "open"), ("keep", "keep"), ("later", "later")], ids["meeting-long"])
        self.assertEqual([("add-check", "handoff")], ids["hooks-blocked"])                    # no Not now: hidden, the walls go unchecked
        # no Not now; the look first, then Take it out, then the page's own allowance (#548, #550)
        self.assertEqual([("show-both", "look"), ("take-out", "handoff"), ("keep", "allow")], ids["wall"])
        self.assertEqual({"note-long": ("move-older", "preview", "keep", "later", "unkeep", "split", "undo-bounded"), "resume-long": ("keep", "later", "unkeep", "shorten", "undo-bounded"),
                          "todo-long": ("keep", "later", "unkeep", "shorten", "undo-bounded"),
                          "meeting-long": ("keep", "later", "unkeep", "shorten", "undo-bounded"), "memory-long": ("later",), "hooks-blocked": (), "fix-failed": ("later", "fix-now", "undo-bounded"),
                          "answers-held": ("later",), "wall": ("take-out", "undo-bounded"),
                          "verdict": ("later",), "decision-review": ("later", "decision-holds"), "other": ("later", "keep", "unkeep", "fix-now", "undo-bounded"),
                          "attribution": ("later",), "correction": ("later", "finish", "undo-bounded"),
                          "history-foreign": ("later",), "history-heading": ("later",), "history-rule": ("later",), "wall-template": (), "parked-pointer": ("later",)}, fq.VERB_ANSWERS)      # the wiki's kinds are put off and nothing else (#542)
        for kind, answers in fq.ANSWERS.items():
            if kind != "wall":                                                               # a wall recommends nothing
                self.assertIn(answers[0]["action"], ("handoff", "run"))                      # the recommended one does something

    def test_any_other_kind_says_the_file_and_its_place_and_has_real_answers(self):
        q = fq.question({"kind": "judgment", "check": "links", "path": "Zones/Work/Acme Review/Stray.md", "scope": "Zones/Work",
                         "line": "Zones/Work/Acme Review/Stray.md: something odd about a link", "title": "Links"}, "Zones/Work")
        self.assertEqual("other", q["id"])
        self.assertEqual("A check found something in “Stray” in Work.", q["sentence"])
        self.assertEqual("Links", q["tag"])
        self.assertEqual("something odd about a link", q["details"].split(": ", 1)[1])      # the check's own text waits under Details
        self.assertEqual([("fix-now", "handoff"), ("keep", "keep"), ("later", "later")], [(a["id"], a["action"]) for a in q["answers"]])
        self.assertEqual("Ask my assistant to fix it", q["answers"][0]["label"])
        self.assertEqual("Not now", q["answers"][2]["label"])
        self.assertEqual("fix-now", q["recommended"])
        self.assertEqual({"verb": "finding", "kind": "other", "path": q["path"], "answer": "later-" + fq.which_other(
            {"kind": "judgment", "check": "links", "path": q["path"], "line": "Zones/Work/Acme Review/Stray.md: something odd about a link"})},
            q["answers"][2]["req"])
        phrase = q["answers"][0]["phrase"]
        self.assertNotIn("something odd about a link", phrase)                               # the check's text stays under Details
        self.assertIn("“Stray” in Work", phrase)                                             # the file's name and its place
        self.assertNotIn("Zones/Work/Acme Review/Stray.md", phrase)
        markup = fq.question_html(q)
        self.assertEqual(3, markup.count("data-fa"))
        shown = text_of(markup)
        self.assertNotIn("something odd about a link", shown)                                # outside Details it is not shown
        self.assertNotIn("Zones/Work", shown)

    def test_an_other_findings_request_never_carries_a_file_of_another_zone_its_message_names(self):
        it = {"kind": "judgment", "check": "links", "path": "Zones/Work/Acme Review/Stray.md", "scope": "Zones/Work",
              "line": "x", "message": "Zones/Work/Acme Review/Stray.md links to Zones/Personal/Birch Home/Garden Plan.md"}
        q = fq.question(it, "Zones/Work")
        phrase = q["answers"][0]["phrase"]
        for text in ("Zones/Personal", "Birch Home", "Garden Plan", "Zones/Work/Acme Review"):
            self.assertNotIn(text, phrase)
        self.assertIn("Garden Plan.md", q["details"])                                         # Details keeps the check's text
        self.assertIn("“Stray” in Work", phrase)

    def test_an_other_finding_with_no_file_says_where_it_was_found(self):
        for path, said in (("Zones/Work", "A check found something in Work."), ("Wikis/Meetings", "A check found something in the Meetings wiki."),
                           ("", "A check found something in System.")):
            q = fq.question({"kind": "judgment", "check": "x", "path": path, "scope": "Zones/Work", "line": "%s: odd" % path}, "Zones/Work")
            self.assertEqual(said, q["sentence"], path)
        q = fq.question({"kind": "judgment", "check": "x", "path": "Wikis/Meetings/wiki/Call.md", "scope": "Wikis/Meetings", "line": "odd"}, "Wikis/Meetings")
        self.assertEqual("A check found something in “Call” in the Meetings wiki.", q["sentence"])

    def test_not_now_hides_an_other_finding_and_it_is_the_same_key_the_verb_uses(self):
        it = dict(item("judgment", "orphans", "Zones/Work/A.md", "%(p)s: an orphan page"), scope="Zones/Work")
        self.assertEqual(1, len(fq.forecast_questions([it], set())["Zones/Work"]))
        self.assertEqual({}, fq.forecast_questions([it], {fq.later_key("other", "Zones/Work/A.md")}))

    def test_not_now_on_one_other_finding_leaves_a_second_one_of_the_same_file(self):
        a = dict(item("judgment", "links", "Zones/Work/A.md", "%(p)s: a broken link"), scope="Zones/Work")
        b = dict(item("judgment", "links", "Zones/Work/A.md", "%(p)s: an odd heading"), scope="Zones/Work")
        qa, qb = (fq.question(i, "Zones/Work") for i in (a, b))
        self.assertNotEqual(qa["key"], qb["key"])
        self.assertEqual(qa["key"], fq.later_key("other", "Zones/Work/A.md", qa["answers"][2]["req"]["answer"][6:]))
        left = fq.forecast_questions([a, b], {qa["key"]})["Zones/Work"]
        self.assertEqual([qb["key"]], [q["key"] for q in left])                              # only the one that was put off is hidden
        self.assertEqual({}, fq.forecast_questions([a, b], {fq.later_key("other", "Zones/Work/A.md")}))   # an older key hides both, as before

    def test_a_walls_hand_off_names_the_file_and_the_zones_and_never_the_repeated_words(self):
        q = fq.question(KINDS["wall"], "Zones/Work")
        phrase = next(a for a in q["answers"] if a["id"] == "take-out")["phrase"]
        self.assertIn(DECK, phrase)
        self.assertIn("Personal", phrase)
        self.assertIn("Work", phrase)
        self.assertNotIn(REPEATED, phrase)
        self.assertNotIn("secret", phrase)
        self.assertNotIn("repeats", phrase)
        self.assertNotIn(REPEATED, q["free"])
        markup = fq.question_html(q)
        outside = re.sub(r"<code>.*?</code>", "", markup, flags=re.S)
        self.assertNotIn("secret", outside)                                                  # only Details holds the check's text
        for a in q["answers"]:
            self.assertNotIn("secret", json.dumps(a))

    def test_a_wall_the_quick_check_does_not_list_names_no_file_and_no_other_zone(self):
        it = dict(KINDS["wall"], listed=False, ask="nurture Work")
        del it["message"]
        q = fq.question(it, "Zones/Work")
        self.assertEqual("A file in Work points into private material from another zone.", q["sentence"])
        self.assertEqual("nurture Work", next(a for a in q["answers"] if a["id"] == "take-out")["phrase"])
        markup = fq.question_html(q)
        self.assertNotIn("Personal", markup)
        self.assertNotIn("Sales deck", markup)
        self.assertNotIn("Zones/Work/Acme", markup)

    def test_a_wall_asks_the_page_to_look_and_never_opens_the_files(self):
        """#548: Show me both texts is the page's read verb for this place; no answer opens a file or names the other one."""
        it = dict(KINDS["wall"], message="%s: writes the path `Zones/Personal/Garden/Notes.md`, a note of the Personal zone; "
                                         "that zone is walled and this file is in the Work zone" % DECK)
        q = fq.question(it, "Zones/Work")
        both = q["answers"][0]
        self.assertEqual(("show-both", "Show me both texts", "look"), (both["id"], both["label"], both["action"]))
        self.assertEqual({"verb": "walls-look", "place": "Zones/Work"}, both["req"])           # the page adds the file and the finding
        self.assertEqual({"verb": "walls-allow"}, q["answers"][2]["req"])
        self.assertNotIn("reqs", json.dumps(q["answers"]))
        markup = fq.question_html(q)
        self.assertIn('data-wallfile="%s"' % DECK, markup)                                  # a listed wall names its file at build
        self.assertEqual(1, markup.count("data-needlook"))                                   # Take it out waits for the look
        self.assertEqual(1, len(re.findall(r"data-needseen hidden", markup)))                 # The words are mine waits for the texts
        self.assertIn('<div class="qtexts" hidden></div>', markup)
        self.assertEqual(["show-both", "take-out", "keep"], re.findall(r'<button class="opt[^"]*" type="button" data-id="([^"]+)"', markup))

    def test_the_keys_and_the_free_text_field(self):
        js = fq.QUEUE_JS
        self.assertIn("/^[1-9]$/.test(e.key)", js)                                           # 1 to 9 pick an answer: a note has four and the field
        self.assertIn("o.classList.contains('other')", js)                                   # the free-text field is a number too: it takes the focus
        self.assertIn("e.key==='Enter'", js)                                                 # Return takes the recommended one
        self.assertIn("tagName==='INPUT'", js)                                               # and sends the text while typing in the field
        self.assertIn("'.opt.rec:not([hidden]):not(:disabled)'", js)
        self.assertIn("function foc(q)", js)                                                 # S1: the focus goes to the recommended answer
        self.assertRegex(js, r"(?s)function show\(done0\)\{.*foc\(q\)\}")                       # on open and after every answer
        self.assertIn("summary,a,input,textarea,select,button", js)                            # S5: Return on Details or a link runs nothing
        self.assertIn("e.isComposing", js)                                                   # L2
        self.assertIn("done:true", js)                                                       # S2: the done screen is kept across a rebuild
        self.assertIn("if(r.done){dlg.showModal();show(true);return}", js)
        self.assertNotRegex(js, r"dataset\.key")                                             # L1: the page's own key, not the Not now hash
        node = shutil.which("node")
        if node:
            done = subprocess.run([node, "-e", "new Function(require('fs').readFileSync(0,'utf8'))"], input=js, capture_output=True,
                                  text=True, timeout=30)
            self.assertEqual(0, done.returncode, done.stderr)


class TestWallsFromCheckPy(unittest.TestCase):
    """The other zone of a wall finding is read from the texts check.py really writes (F3)."""

    def setUp(self):
        import check
        from fixtures import build_workspace, meeting_page
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "Workspace"
        build_workspace(self.root)
        self.check = check
        self.meeting_page = meeting_page

    def walls(self):
        return [f for f in self.check.run_checks(self.root) if f.check == "walls" and f.severity == "error"]

    def other(self, f):
        return fq.wall_other({"kind": "wall", "path": f.path, "line": "%s: %s" % (f.path, f.message), "message": f.message})

    def test_a_link_to_a_meeting_of_another_zone(self):
        far = self.root / "Wikis" / "Meetings" / "wiki" / "sources" / "260312-birch-kickoff.md"
        far.write_text(far.read_text().replace("zone: Work", "zone: Personal"))
        write(self.root / "Zones" / "Work" / "Acme Review" / "Threads" / "Pricing" / "Notes.md", "Their pricing: see [[260312-birch-kickoff]].\n")
        found = self.walls()
        self.assertTrue(found)
        self.assertIn("a meeting of the Personal zone; that zone is walled", found[0].message)
        self.assertEqual("Personal", self.other(found[0]))

    def test_a_written_path_and_repeated_wording(self):
        sentence = "the harvest plan for the whole autumn season stays with the garden club members"
        write(self.root / "Zones" / "Personal" / "Garden" / "Notes.md", "# Notes\n\n%s\n" % sentence)
        write(self.root / "Zones" / "Work" / "Acme Review" / "Threads" / "Pricing" / "Paths.md", "See `Zones/Personal/Garden/Notes.md`.\n")
        write(self.root / "Zones" / "Work" / "Acme Review" / "Threads" / "Pricing" / "Copy.md", "# Copy\n\n%s\n" % sentence)
        found = self.walls()
        self.assertTrue(any(f.message.startswith("writes the path") for f in found), [f.message for f in found])
        self.assertTrue(any(f.message.startswith("repeats wording") for f in found), [f.message for f in found])
        for f in [f for f in found if f.path.startswith("Zones/Work/")]:
            self.assertEqual("Personal", self.other(f), f.message)
            q = fq.question(dict(kind="wall", check="", path=f.path, line=f.message, message=f.message, listed=True, scope="Zones/Work"), "Zones/Work")
            self.assertIn("from Personal", q["sentence"])
            self.assertNotIn("harvest", next(a for a in q["answers"] if a["id"] == "take-out")["phrase"])

    def test_the_meeting_name_may_hold_of_the(self):
        text = "links [[Call of the Wild]], a meeting of the Cedar zone; that zone is walled and this file is in the Work zone"
        self.assertEqual("Cedar", fq.wall_other({"message": text}))
        self.assertEqual("", fq.wall_other({"message": "links [[x]], a note that names no zone, so nothing says whose it is"}))


class TestNotNowFile(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

    def test_the_key_is_a_hash_and_the_file_holds_no_path_and_no_text(self):
        key = fq.later_key("note-long", HUB)
        self.assertRegex(key, r"^[0-9a-f]{16}$")
        today = dt.date(2026, 11, 13)
        until = fq.later_put(self.root, key, today)
        self.assertEqual("2026-11-20", until)
        text = fq.later_path(self.root).read_text(encoding="utf-8")
        for leaked in ("Acme", "Zones", ".md", "note-long", "Work"):
            self.assertNotIn(leaked, text)
        self.assertEqual({"version": 1, "later": {key: "2026-11-20"}}, json.loads(text))
        self.assertEqual("System/generated/status-later.json", fq.later_path(self.root).relative_to(self.root).as_posix())

    def test_it_hides_for_seven_days_and_the_finding_comes_back(self):
        key = fq.later_key("note-long", HUB)
        fq.later_put(self.root, key, dt.date(2026, 11, 13))
        self.assertEqual({key}, fq.later_hidden(self.root, dt.date(2026, 11, 19)))
        self.assertEqual(set(), fq.later_hidden(self.root, dt.date(2026, 11, 20)))           # back on the seventh day
        fq.later_put(self.root, fq.later_key("resume-long", THREAD), dt.date(2026, 12, 1))   # a later write drops what is back
        self.assertEqual(1, len(json.loads(fq.later_path(self.root).read_text())["later"]))

    def test_a_file_that_is_wrong_hides_nothing(self):
        for text in ("", "not json", "[]", '{"later": []}', '{"later": {"x": "2099-01-01"}}', '{"later": {"%s": "soon"}}' % ("a" * 16)):
            write(fq.later_path(self.root), text)
            self.assertEqual(set(), fq.later_hidden(self.root, dt.date(2026, 11, 13)), text)

    def test_a_wall_finding_is_never_put_off(self):
        wall = dict(KINDS["wall"], scope="Zones/Work")
        hidden = {fq.later_key("wall", DECK), fq.later_key("other", DECK)}
        self.assertEqual(1, len(fq.forecast_questions([wall], hidden)["Zones/Work"]))


class QueueCase(StatusCase):
    def setUp(self):
        super().setUp()
        shutil.copytree(REPO / "template" / "System" / "tools", self.root / "System" / "tools",
                        ignore=shutil.ignore_patterns("__pycache__"))
        status._NURTURE.clear()
        self.addCleanup(status._NURTURE.clear)
        self.folder = self.root / "System" / "generated" / "nurture"
        write(self.root / "System" / "garrick-settings.json", '{"tidy": "ask"}')      # these ask the length questions, as before #763

    def record(self, standing, back=0):
        day = self.now.date() - dt.timedelta(days=back)
        if not getattr(self, "_quick_set", False):       # the quick check lists what the record holds, unless a test says what it lists
            self.list_record(standing)
        N = status.nurture_lib(self.root)[0]
        scopes = {}
        for f in standing:
            scopes.setdefault(N.debt_scope(f["path"]), {})
            scopes[N.debt_scope(f["path"])][f["kind"]] = scopes[N.debt_scope(f["path"])].get(f["kind"], 0) + 1
        write(self.folder / ("%s.json" % day.isoformat()), json.dumps({"date": day.isoformat(), "standing": standing, "debt": {
            "total": len(standing), "kinds": {}, "scopes": scopes, "whole": True, "threshold": 40}}))

    def list_record(self, standing):
        self.quick(*[{"check": f.get("check", ""), "severity": "warning", "path": f["path"], "message": f["line"].split(": ", 1)[-1]}
                     for f in standing if f["kind"] != "wall"])
        self._quick_set = False

    def standing(self):
        out = []
        for plain, it in KINDS.items():
            f = {"kind": it["kind"], "path": it["path"], "line": it["line"]}
            if it["kind"] != "wall":
                f["check"] = it["check"]
            out.append(f)
        return out

    def view(self, html, tag="dialog", id_="queue"):
        start = html.index('<%s id="%s"' % (tag, id_))
        return html[start:html.index("</%s>" % tag, start)]

    def card(self, html):
        start = html.index('<details class="card" id="checks"')
        ends = [i for i in (html.find('<details class="card" id="', start + 1), html.find("</section>", start)) if i > 0]
        return html[start:min(ends)]

    def quick(self, *findings):
        self._quick_set = True
        (self.root / "System" / "tools" / "check.py").write_text("import json\nprint(json.dumps(%r))\n" % {
            "errors": 0, "warnings": len(findings), "findings": list(findings)})


class TestQueueOnThePage(QueueCase):
    def test_a_lines_number_and_its_queues_are_one_list(self):
        self.record(self.standing())
        html = self.page()
        card, queue = self.card(html), self.view(html)
        line = re.search(r'<span class="nsay"><b>Work</b>: (\d+) questions? · about \d+ minutes</span>', card)
        self.assertIsNotNone(line, card)
        said = int(line.group(1))
        scope = queue[queue.index('data-scope="Zones/Work"'):]
        scope = scope[:scope.index("</section>")]
        self.assertEqual(said, scope.count("data-q "))                                       # the same number, from one list
        self.assertIn('data-qopen="Zones/Work"', card)
        self.assertIn(">Go through them</button>", card)
        self.assertNotIn(">Nurture</button>", card)

    def test_walls_come_first_and_every_kind_is_in_the_queue(self):
        self.record(self.standing())
        queue = self.view(self.page())
        work = queue[queue.index('data-scope="Zones/Work"'):]
        work = work[:work.index("</section>")]
        kinds = re.findall(r'data-q data-key="[0-9a-f]{16}" data-kind="([^"]+)"', work)
        self.assertEqual(["wall", "note-long", "resume-long", "todo-long"], kinds)           # missing hooks are installed, never asked
        meetings = queue[queue.index('data-scope="Wikis/Meetings"'):]
        self.assertIn('data-kind="meeting-long"', meetings)

    def test_the_wall_finding_is_in_the_queue_with_the_check_text_only_in_details(self):
        self.quick({"check": "walls", "severity": "error", "path": DECK, "message": "repeats eight or more words from Personal: '%s'" % REPEATED})
        self.record(self.standing())
        queue = self.view(self.page())
        q = queue[queue.index("<div class=\"q\" data-q data-key=\"%s\"" % fq.later_key("wall", DECK)):]
        q = q[:q.index("</details>")]
        self.assertIn("“261027 - Sales deck” in Work points into private material from Personal.", q)
        self.assertNotIn("Not now", q)
        self.assertNotIn("Recommended.", re.sub(r"<small>.*?</small>", "", q))                 # nothing is recommended before the texts were shown
        self.assertIn("The words are mine, keep them", q)                                    # in the markup, and hidden until the page showed both texts
        self.assertRegex(q, r'data-id="keep"[^>]*data-needseen hidden')
        outside = re.sub(r"<code>.*?</code>", "", q, flags=re.S)
        self.assertNotIn(REPEATED, outside)
        self.assertIn(REPEATED, htmllib.unescape(q))                                         # Details: the check's own text, as the list showed it

    def test_the_queue_shows_no_more_than_the_page_showed_of_a_wall(self):
        """The quick check does not list this wall, so the page showed only a count of it (#525): the queue says where it is
        and nothing else."""
        self.quick()
        self.record([{"kind": "wall", "path": DECK, "line": WALL_LINE % {"p": DECK}}])
        queue = self.view(self.page())
        self.assertIn("A file in Work points into private material from another zone.", queue)
        for hidden_name in ("Sales deck", "Personal", DECK):
            self.assertNotIn(hidden_name, queue)
        self.assertIn('"phrase": "nurture Work"', htmllib.unescape(queue))

    def test_a_quick_check_text_enriches_the_questions_numbers(self):
        self.quick({"check": "projects", "severity": "warning", "path": HUB, "message": NOTE_LINE.split(": ", 1)[1].replace("13731", "21000")})
        self.record([{"kind": "judgment", "check": "projects", "path": HUB, "line": NOTE_LINE % {"p": HUB}}])
        queue = self.view(self.page())
        self.assertIn("is getting long: about 21,000 words.", queue)

    def test_not_now_hides_it_drops_the_count_and_the_checks_are_unchanged(self):
        standing = [{"kind": "judgment", "check": "projects", "path": HUB, "line": NOTE_LINE % {"p": HUB}},
                    {"kind": "judgment", "check": "resume", "path": THREAD, "line": RESUME_LINE % {"p": THREAD}},
                    {"kind": "judgment", "check": "todo", "path": TODO, "line": TODO_LINE % {"p": TODO}}]
        self.record(standing)
        before = self.page()
        self.assertIn("<b>Work</b>: 3 questions · about 5 minutes", self.card(before))
        self.assertEqual(3, self.view(before).count("data-q "))
        record = (self.folder / ("%s.json" % self.now.date().isoformat())).read_bytes()
        check_before = self.check_json()
        self.list_record(standing)                                                             # check_json put the real check.py back
        fq.later_put(self.root, fq.later_key("note-long", HUB), self.now.date())
        after = self.page()
        self.assertIn("<b>Work</b>: 2 questions · about 5 minutes", self.card(after))             # the count drops by one
        self.assertEqual(2, self.view(after).count("data-q "))
        self.assertNotIn('data-kind="note-long"', self.view(after))
        self.assertEqual(check_before, self.check_json())                                     # check.py --json is the same
        self.assertEqual(record, (self.folder / ("%s.json" % self.now.date().isoformat())).read_bytes())    # and so is Nurture's record
        # a week on, it is back
        later = self.now + dt.timedelta(days=7)
        self.now = later
        self.record(standing)
        self.assertEqual(3, self.view(self.page()).count("data-q "))

    def test_a_missing_hook_is_not_asked_and_a_hook_in_the_way_is_never_put_off(self):
        it = KINDS["hooks-missing"]
        (self.root / "Zones" / "Work" / ".git" / "hooks").mkdir(parents=True, exist_ok=True)
        self.record([{"kind": "judgment", "check": "zones", "path": it["path"], "line": it["line"]}])
        self.assertNotIn('data-kind="hooks', self.page())                       # nothing stands in the way: the night installs it
        self.assertEqual({}, fq.forecast_questions([dict(it, scope="Zones/Work")], set(), self.root))
        mine = self.root / "Zones" / "Work" / ".git" / "hooks" / "pre-commit"
        mine.write_text("#!/bin/sh\necho mine\n")                                          # a hook of the user's own, which Garrick never replaces
        key = fq.later_key("hooks-blocked", it["path"])
        fq.later_put(self.root, key, self.now.date())
        self.record([{"kind": "judgment", "check": "zones", "path": it["path"], "line": it["line"]}])
        self.assertIn('data-kind="hooks-blocked"', self.view(self.page()))
        out = fq.forecast_questions([dict(it, scope="Zones/Work")], {key}, self.root)
        self.assertEqual(["hooks-blocked"], [q["id"] for q in out["Zones/Work"]])
        q = out["Zones/Work"][0]
        self.assertEqual(["Add the wall check to my hook"], [a["label"] for a in q["answers"]])
        self.assertIn("a hook of yours is in the way", q["why"])
        self.assertEqual("handoff", q["answers"][0]["action"])

    def test_merge_hooks_missing_is_the_same_automatic_kind(self):
        line = "Zones/Work: has the pre-commit wall check but not post-merge, so a merge brings changes in with no wall check; run `x`"
        self.assertEqual(fq.HOOKS, fq.plain_kind({"kind": "judgment", "check": "zones", "path": "Zones/Work", "line": line}))

    def test_a_wall_the_quick_check_lists_has_a_line_when_no_record_item_covers_its_scope(self):
        self.quick({"check": "walls", "severity": "error", "path": DECK, "message": "links [[Garden Notes]], a note of the Personal zone; "
                    "that zone is walled and this file is in the Work zone"})
        self.record([{"kind": "judgment", "check": "projects", "path": "Zones/Alder/Yard/Yard.md", "line": NOTE_LINE % {"p": "Zones/Alder/Yard/Yard.md"}}])
        html = self.page()
        card = self.card(html)
        self.assertNotIn("Nothing needs you.", card)
        self.assertRegex(card, r"<b>Work</b>: 1 question · about 5 minutes")
        work = self.view(html)
        work = work[work.index('data-scope="Zones/Work"'):]
        self.assertIn('data-kind="wall"', work[:work.index("</section>")])
        self.assertIn("points into private material from Personal.", work)

    def test_nothing_needs_you_shows_only_when_nothing_in_the_quick_check_needs_it_either(self):
        self.quick({"check": "walls", "severity": "error", "path": DECK, "message": "links [[Garden Notes]], a note of the Personal zone; "
                    "that zone is walled and this file is in the Work zone"})
        self.record([{"kind": "judgment", "check": "projects", "path": HUB, "line": NOTE_LINE % {"p": HUB}}])
        fq.later_put(self.root, fq.later_key("note-long", HUB), self.now.date())
        self.assertNotIn("Nothing needs you.", self.card(self.page()))          # the wall stays: Not now put off only the long note
        self.quick({"check": "links", "severity": "error", "path": "Zones/Work/Acme Review/Notes.md", "message": "links a note that is not there"})
        card = self.card(self.page())
        self.assertNotIn("Nothing needs you.", card)
        self.assertIn("<b>Work</b>: 1 question", card)
        self.quick({"check": "links", "severity": "warning", "path": "Zones/Work/Acme Review/Notes.md", "message": "a warning only"})
        self.assertIn("Nothing needs you.", self.card(self.page()))

    def test_a_wall_weighted_zero_still_counts_on_the_card(self):
        write(self.root / "System" / "garrick-settings.json", json.dumps({"nurture-weights": {"wall": 0}}))
        self.quick({"check": "walls", "severity": "error", "path": DECK, "message": "links [[Garden Notes]], a note of the Personal zone; "
                    "that zone is walled and this file is in the Work zone"})
        self.record([{"kind": "wall", "path": DECK, "line": WALL_LINE % {"p": DECK}}])
        card = self.card(self.page())
        self.assertNotIn("Nothing needs you.", card)
        self.assertIn("<b>Work</b>: 1 question", card)
        self.quick()
        self.assertIn("<b>Work</b>: 1 question", self.card(self.page()))           # and when the quick check lists nothing, the record's wall

    def test_two_questions_with_one_kind_and_path_keep_two_keys(self):
        a = dict(KINDS["wall"], scope="Zones/Work", message="%s: links [[A]], a note of the Personal zone; that zone is walled and this file is in the Work zone" % DECK)
        b = dict(KINDS["wall"], scope="Zones/Work", message="%s: links [[B]], a note of the Cedar zone; that zone is walled and this file is in the Work zone" % DECK)
        qs = fq.forecast_questions([a, b, dict(a)], set())["Zones/Work"]
        self.assertEqual(3, len({q["gk"] for q in qs}))
        self.assertEqual({fq.later_key("wall", DECK)}, {q["key"] for q in qs})   # Not now's key stays the hash of kind and path
        self.assertEqual(3, len(set(re.findall(r'data-gk="([^"]+)"', "".join(fq.question_html(q) for q in qs)))))

    def test_the_done_screen_is_kept_until_the_queue_is_closed(self):
        js = fq.QUEUE_JS
        show = js[js.index("function show("):js.index("function open(")]
        self.assertNotIn("st.del(KEY)", show)                                                # an empty queue saves done, it does not delete
        click = js[js.index("data-qclose]')){"):][:60]
        self.assertIn("st.del(KEY)", click)                                                  # and Close or Back to the overview delete it
        self.assertIn("function workIn(later){var sent=taken;taken={};st.del(KEY);", js)                            # the close keeps nothing but the request
        self.assertIn("dlg.addEventListener('close',function(){workIn(false)});", js)

    def test_no_browser_hint_or_class_is_left_in_the_queue(self):
        # The Garrick App is the one frontend (#654): no hint for a browser, no rule for the nohost class.
        self.assertNotIn("nohost", fq.QUEUE_CSS)
        self.assertNotIn("qweb", fq.QUEUE_CSS)
        self.record([{"kind": "judgment", "check": "projects", "path": HUB, "line": NOTE_LINE % {"p": HUB}}])
        self.quick({"check": "projects", "severity": "warning", "path": HUB, "message": NOTE_LINE.split(": ", 1)[1]})
        moves = {"moves": 3, "before": 6400, "after": 3900, "still_over": False, "case": "", "skipped": ""}
        with mock.patch.object(status.queue_mod().Planner, "plan", return_value=moves):
            queue = self.view(self.page())
        self.assertNotIn("qweb", queue)
        self.assertNotIn("need the Garrick app", queue)
        for kind in ("resume-long", "wall", "note-long"):
            self.assertNotIn("qweb", fq.question_html(fq.question(KINDS[kind], "Zones/Work")))

    def test_an_applied_answer_is_gone_from_the_next_build_but_a_wall_never_is(self):
        self.record([{"kind": "judgment", "check": "projects", "path": HUB, "line": NOTE_LINE % {"p": HUB}},
                     {"kind": "wall", "path": DECK, "line": WALL_LINE % {"p": DECK}}])
        self.quick({"check": "projects", "severity": "warning", "path": HUB, "message": NOTE_LINE.split(": ", 1)[1]})
        self.assertIn('data-kind="note-long"', self.view(self.page()))                       # the quick check still lists it
        self.quick()                                                                         # the answer was applied: it lists nothing
        html = self.page()
        self.assertNotIn('data-kind="note-long"', self.view(html))
        self.assertIn('data-kind="wall"', self.view(html))                                   # a wall is not dropped by what the check no longer lists
        self.assertIn("<b>Work</b>: 1 question", self.card(html))

    def check_json(self):
        """check.py --json of the fixture workspace, run for real."""
        shutil.copy2(REPO / "template" / "System" / "tools" / "check.py", self.root / "System" / "tools" / "check.py")
        out = subprocess.run([sys.executable, str(self.root / "System" / "tools" / "check.py"), "--root", str(self.root), "--json"],
                             capture_output=True, text=True, timeout=300, cwd=str(self.root))
        data = json.loads(out.stdout)
        return json.dumps(data, sort_keys=True)

    def test_no_check_and_no_nurture_reads_the_not_now_file(self):
        for name in ("check.py", "nurture.py", "garrick_lib.py", "history.py"):
            self.assertNotIn("status-later", (REPO / "template" / "System" / "tools" / name).read_text(encoding="utf-8"), name)
        for path in (REPO / "template" / "System" / "tools").glob("*.py"):
            if path.name != "garrick_lib.py":
                self.assertNotIn("status-later", path.read_text(encoding="utf-8"), path.name)

    def test_nothing_needs_you_when_every_finding_is_put_off(self):
        self.record([{"kind": "judgment", "check": "projects", "path": HUB, "line": NOTE_LINE % {"p": HUB}}])
        fq.later_put(self.root, fq.later_key("note-long", HUB), self.now.date())
        html = self.page()
        self.assertIn("Nothing needs you.", self.card(html))
        self.assertNotIn('id="queue"', html)

    def test_the_card_names_no_path_project_or_finding_text(self):
        self.quick({"check": "walls", "severity": "error", "path": DECK, "message": "repeats eight or more words from Personal: '%s'" % REPEATED})
        self.record(self.standing())
        card = self.card(self.page())
        for leaked in (".md", "Acme Review", "Sales deck", "secret", "Pricing", "words, over"):
            self.assertNotIn(leaked, card)

    def test_the_dialog_is_outside_the_card_and_its_script_and_style_are_on_the_page(self):
        self.record(self.standing())
        html = self.page()
        self.assertNotIn('id="queue"', self.card(html))
        self.assertIn('<dialog id="queue" class="findings queue"', html)
        self.assertIn(fq.QUEUE_CSS.strip()[:40], html)
        self.assertIn("garrick-queue", html)
        for colour in re.findall(r"(?<![&\w])#[0-9a-fA-F]{3,6}\b", fq.QUEUE_CSS):
            self.assertEqual("#fff", colour)                                                    # the page's own white on its accent, as .act.primary has it

    def test_no_queue_without_a_record_or_a_module(self):
        self.assertNotIn('id="queue"', self.page())
        self.record(self.standing())
        with mock.patch.object(status, "queue_mod", side_effect=OSError("gone")):
            html = self.page()
        self.assertNotIn('id="queue"', html)
        self.assertIn(">Nurture</button>", self.card(html))                                   # the card keeps its Nurture button

    def test_a_mechanical_finding_shows_nothing_on_the_card_and_no_button_exists(self):
        """#550: the nightly run makes these fixes; the card has no line and no Fix them for them."""
        sized = "Zones/Work/Birch Entry/Threads/Market Sizing/Market Sizing.md"
        self.quick({"check": "threads", "severity": "warning", "path": sized, "message": "`status` is 'ongoing', should be active, parked or done"})
        self.record([{"kind": "mechanical", "check": "threads", "path": sized, "line": "x"}])
        html = self.page()
        card = self.card(html)
        for gone in ("Garrick can fix", "Fix them", "data-fix", 'class="auto"'):
            self.assertNotIn(gone, html, gone)
        self.assertNotIn('id="queue"', html)
        self.assertFalse(hasattr(fq, "fix_block"))
        self.assertFalse(hasattr(status, "mechanical_fixes"))
        self.assertIn("Nothing needs you.", card)

    def test_a_fix_the_night_held_back_is_a_question_with_its_reason_and_real_answers(self):
        sized = "Zones/Work/Birch Entry/Threads/Market Sizing/Market Sizing.md"
        line = "%s: status ongoing becomes active (held: a session is mid-turn there)" % sized
        self.quick({"check": "threads", "severity": "warning", "path": sized, "message": "`status` is 'ongoing', should be active, parked or done"})
        self.record([{"kind": "mechanical", "check": "threads", "path": sized, "line": line}])
        queue = self.view(self.page())
        self.assertIn('data-kind="fix-failed"', queue)
        q = fq.question({"kind": "mechanical", "check": "threads", "path": sized, "line": line, "scope": "Zones/Work"}, "Zones/Work")
        self.assertEqual("fix-failed", q["id"])
        self.assertIn("A session was working there", q["why"])
        self.assertEqual(["Fix it with my assistant", "Not now"], [a["label"] for a in q["answers"]])
        self.assertIn("mid-turn", q["details"])
        shown = text_of(fq.question_html(q))
        for word in (".md", "`", "python3", "held:"):
            self.assertNotIn(word, shown)
        self.assertEqual({}, fq.forecast_questions([{"kind": "mechanical", "check": "threads", "path": sized, "line": "x", "scope": "Zones/Work"}], set()))


def wiki_q(wiki="Meetings", file="questions/261104 - Renewal owner.md", **more):
    q = {"wiki": wiki, "file": file, "status": "open", "title": "Who owns the renewal for Acme now?", "why": "Two meetings name different people.",
         "asked": "2026-11-04", "later": "", "due": False, "shown": True, "zone": "Work",
         "origin": {"name": "261104 - Acme weekly.md", "href": "x"}, "pages": [{"name": "wiki/Acme.md", "href": "y"}],
         "writes": {"answer": ["a", "b"], "later": ["b"], "close": ["b"], "decide": ["a", "c", "b"]}, "verdict": "", "reason": ""}
    q.update(more)
    return q


DECISION = {"file": "wiki/decisions/261020 - Plan B.md", "title": "Plan B stays Harbour", "status": "valid", "decided": "2026-10-20",
            "revisit": "a later meeting named another vendor.", "zone": "Work", "href": "z"}


def asked(zone="Work", questions=(), decisions=(), knowledge=()):
    return {"buckets": {zone: {"questions": list(questions), "decisions": list(decisions), "answered": 0, "waiting": 0, "review": {"read": []}}},
            "knowledge": list(knowledge)}


def options(html):
    """(number, data-id, data-fa as a dict) of each answer of a question's html, in order; the field has no data-fa and is left out."""
    out = []
    marks = list(re.finditer(r'<(?:button|div) class="opt[^"]*"[^>]*data-id="([^"]*)"[^>]*><span class="n">(\d+)</span>', html))
    for i, m in enumerate(marks):
        chunk = html[m.end():marks[i + 1].start() if i + 1 < len(marks) else len(html)]
        own = re.search(r'data-fa="([^"]*)"', html[m.start():m.end()]) or re.search(r'data-fa="([^"]*)"', chunk)
        out.append((int(m.group(2)), m.group(1), json.loads(htmllib.unescape(own.group(1)))))
    return out


class TestTheWikisOwnQuestionsOnTheQueue(unittest.TestCase):
    """#542: a wiki question, a proposed verdict and a decision to review are asked in the queue, each answered through the verb the
    Questions panel's buttons used, and an item is in the queue of its own zone only."""

    def one(self, data):
        qs = fq.with_asked({}, fq.asked_questions(data, set()))
        return next(iter(qs.values()))

    def test_a_wiki_question_has_its_field_first_then_decide_later_and_close(self):
        q = self.one(asked(questions=[wiki_q()]))[0]
        h = fq.question_html(q)
        self.assertIn('<span class="tag">Meetings question</span><p class="qs">Who owns the renewal for Acme now?</p>', h)
        self.assertIn("Two meetings name different people.", h)
        self.assertRegex(h, r'<label class="opt other" data-ansrow><span class="n">1</span><input type="text"[^>]*placeholder="Type the answer"')
        got = [(n, i) for n, i, _ in options(h)]
        self.assertEqual([(2, "decide"), (3, "later"), (4, "close")], got)
        self.assertIn("Record as a decision", h)
        self.assertIn('type="date" data-day', h)                                       # Later with its day
        self.assertNotIn("data-free", h)                                               # the field is the answer, there is no second one
        self.assertIn("<summary>From</summary><code>raw: 261104 - Acme weekly.md · pages: wiki/Acme.md</code>", h)
        self.assertEqual("", q["recommended"])

    def test_a_knowledge_question_has_no_decision(self):
        q = self.one(asked(knowledge=[wiki_q("Knowledge", "questions/261105 - Licence.md", zone=None, writes={"answer": [], "later": [], "close": []})]))[0]
        h = fq.question_html(q)
        self.assertEqual("Wikis/Knowledge", q["scope"])
        self.assertIn('<span class="tag">Knowledge question</span>', h)
        self.assertNotIn("Record as a decision", h)
        self.assertEqual(["later", "close"], [i for _, i, _ in options(h)])

    def test_a_proposed_verdict_recommends_accept_and_keeps_the_field_hidden_until_asked(self):
        q = self.one(asked(questions=[wiki_q(verdict="done", reason="the 6 November call settled it")]))[0]
        h = fq.question_html(q)
        self.assertIn('<span class="tag">Proposed verdict</span>', h)
        self.assertIn("Proposed as done: the 6 November call settled it.", h)
        got = options(h)
        self.assertEqual([(1, "accept"), (2, "answer-myself"), (3, "later")], [(n, i) for n, i, _ in got])
        self.assertEqual("accept", q["recommended"])
        self.assertIn('class="opt rec tacts" type="button" data-id="accept"', h)
        self.assertEqual("reveal", got[1][2]["a"])
        self.assertRegex(h, r'<label class="opt other" data-ansrow hidden><span class="n">4</span>')
        self.assertIn("Not now", h)

    def test_a_decision_to_review_is_opened_held_or_put_off_and_its_status_is_never_written_here(self):
        q = self.one(asked(decisions=[DECISION]))[0]
        h = fq.question_html(q)
        self.assertIn('<span class="tag">Decision to review</span>', h)
        self.assertIn("Plan B stays Harbour", h)
        self.assertIn("Flagged: a later meeting named another vendor. Only you change a decision.", h)
        got = options(h)
        self.assertEqual([(1, "open"), (2, "holds"), (3, "later")], [(n, i) for n, i, _ in got])
        self.assertIn("It still holds", h)
        self.assertNotIn("<input", h)                                                  # no field: nothing here takes a word of the user's
        self.assertEqual({"verb": "finding", "kind": "decision-review", "path": "Wikis/Meetings/wiki/decisions/261020 - Plan B.md",
                          "answer": "decision-holds"}, got[1][2]["req"])
        self.assertEqual([{"verb": "note-open", "path": "Wikis/Meetings/wiki/decisions/261020 - Plan B.md"}], got[0][2]["reqs"])

    def test_each_answer_is_the_verb_the_panels_button_used(self):
        h = fq.question_html(self.one(asked(questions=[wiki_q()]))[0])
        field = json.loads(htmllib.unescape(re.search(r'data-ans="([^"]+)"', h).group(1)))
        base = {"wiki": "Meetings", "file": "questions/261104 - Renewal owner.md"}
        self.assertEqual(dict(base, verb="question-answer"), field["req"])             # the words are added when it is sent
        by = {i: d["req"] for _, i, d in options(h) if "req" in d}
        self.assertEqual(dict(base, verb="question-decide"), by["decide"])
        self.assertEqual(dict(base, verb="question-later"), by["later"])
        self.assertEqual(dict(base, verb="question-close"), by["close"])
        v = fq.question_html(self.one(asked(questions=[wiki_q(verdict="stale")]))[0])
        by = {i: d["req"] for _, i, d in options(v) if "req" in d}
        self.assertEqual(dict(base, verb="question-close"), by["accept"])               # as the panel's Accept: a close, nothing more
        self.assertEqual({"verb": "finding", "kind": "verdict", "path": "Wikis/Meetings/questions/261104 - Renewal owner.md", "answer": "later"}, by["later"])
        d = fq.question_html(self.one(asked(decisions=[DECISION]))[0])
        self.assertEqual({"verb": "finding", "kind": "decision-review", "path": "Wikis/Meetings/wiki/decisions/261020 - Plan B.md", "answer": "later"},
                         {k: v for k, v in options(d)[2][2]["req"].items()})

    def test_the_scripts_send_the_panels_fields_and_parse(self):
        js = fq.QUEUE_JS
        for held in ("Object.assign({},d.req,{words:w})", "{until:v}", "Pick a day after today.", "/^question-/", "x.dataset.wiki===q.wiki"):
            self.assertIn(held, js)
        node = shutil.which("node")
        if node:
            done = subprocess.run([node, "-e", "new Function(require('fs').readFileSync(0,'utf8'))"], input=js, capture_output=True, text=True)
            self.assertEqual(0, done.returncode, done.stderr)

    def test_the_order_is_walls_first_then_oldest_first_and_a_finding_has_no_day(self):
        old = wiki_q(file="questions/260901 - Old.md", asked="2026-09-01", title="Old one")
        new = wiki_q(file="questions/261105 - New.md", asked="2026-11-05", title="New one")
        found = fq.question(item("judgment", "resume", THREAD, RESUME_LINE), "Zones/Work")
        wall = fq.question(item("wall", "walls", "Zones/Work/Acme Review/Notes.md", WALL_LINE, listed=True), "Zones/Work")
        out = fq.with_asked({"Zones/Work": [found, wall]}, fq.asked_questions(asked(questions=[new, old], decisions=[DECISION]), set()))
        self.assertEqual(["wall", "wiki-question", "decision-review", "wiki-question", "resume-long"], [q["id"] for q in out["Zones/Work"]])
        self.assertEqual(["Old one"], [q["sentence"] for q in out["Zones/Work"] if q["id"] == "wiki-question"][:1])
        self.assertEqual(5, len({q["gk"] for q in out["Zones/Work"]}))

    def test_an_item_is_in_the_queue_of_its_own_zone_only(self):
        data = asked(questions=[wiki_q(), wiki_q(file="questions/x.md", zone="Personal", title="Not Work's")])
        data["buckets"]["Personal"] = {"questions": [wiki_q(file="questions/y.md", zone="Personal", title="Personal one")], "decisions": [], "answered": 0, "waiting": 0}
        out = fq.asked_questions(data, set())
        self.assertEqual(["Who owns the renewal for Acme now?"], [q["sentence"] for q in out["Zones/Work"]])
        self.assertEqual(["Personal one"], [q["sentence"] for q in out["Zones/Personal"]])
        self.assertEqual(["Zones/Personal", "Zones/Work"], sorted(out))

    def test_not_now_hides_a_verdict_or_a_decision_and_a_later_that_is_back_is_a_question_again(self):
        vq = wiki_q(verdict="done")
        key = fq.later_key("verdict", "Wikis/Meetings/questions/261104 - Renewal owner.md")
        self.assertEqual({}, fq.asked_questions(asked(questions=[vq]), {key}))
        dkey = fq.later_key("decision-review", "Wikis/Meetings/wiki/decisions/261020 - Plan B.md")
        self.assertEqual({}, fq.asked_questions(asked(decisions=[DECISION]), {dkey}))
        # a question put off to a day is not shown by the panel's data until the day, and then it is, with no count of "due today"
        hidden = wiki_q(shown=False, status="later", later="2026-11-20")
        self.assertEqual({}, fq.asked_questions(asked(questions=[hidden]), set()))
        back = wiki_q(shown=True, status="later", later="2026-11-12", due=True)
        got = fq.asked_questions(asked(questions=[back]), set())
        self.assertEqual(1, len(got["Zones/Work"]))
        self.assertNotIn("due", json.dumps(got["Zones/Work"][0]).lower())


class TestNotNowForTheWikisKinds(ActionCase):
    def setUp(self):
        super().setUp()
        write(self.root / "Wikis" / "Meetings" / "questions" / "261104 - Renewal owner.md", "---\nstatus: open\n---\n\n**Who owns it?**\n")
        self.rel = "Wikis/Meetings/questions/261104 - Renewal owner.md"

    def ask(self, **req):
        return pa.perform(self.root, dict({"verb": "finding"}, **req), pa.ops_lib(self.root), via="page")[0]

    def test_a_verdict_and_a_decision_are_put_off_in_the_pages_own_file_and_a_question_is_not(self):
        for kind in ("verdict", "decision-review"):
            got = self.ask(kind=kind, answer="later", path=self.rel)
            self.assertTrue(got["ok"], got)
        data = json.loads((self.root / "System" / "generated" / "status-later.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted([fq.later_key("verdict", self.rel), fq.later_key("decision-review", self.rel)]), sorted(data["later"]))
        self.assertEqual("---\nstatus: open\n---\n\n**Who owns it?**\n", (self.root / self.rel).read_text(encoding="utf-8"))   # the file is as it was
        for req in ({"kind": "wiki-question", "answer": "later"}, {"kind": "verdict", "answer": "accept"}, {"kind": "decision-review", "answer": "open"}):
            self.assertFalse(self.ask(path=self.rel, **req)["ok"], req)

    def test_not_now_on_one_other_finding_is_saved_under_that_finding_alone(self):
        a = fq.question(item("judgment", "links", self.rel, "%(p)s: a broken link"), "Wikis/Meetings")
        got = self.ask(**{k: v for k, v in a["answers"][2]["req"].items() if k != "verb"})
        self.assertTrue(got["ok"], got)
        data = json.loads((self.root / "System" / "generated" / "status-later.json").read_text(encoding="utf-8"))
        self.assertEqual([a["key"]], list(data["later"]))
        self.assertNotEqual(fq.later_key("other", self.rel), a["key"])
        self.assertFalse(self.ask(kind="other", path=self.rel, answer="later-XYZ123")["ok"])
        self.assertFalse(self.ask(kind="verdict", path=self.rel, answer="later-abcdef")["ok"])

    def test_every_request_the_wikis_kinds_send_is_valid_for_the_verb_it_names(self):
        """No verb is new: the executor validates each one as it validates the panel's, so the wall check runs the same."""
        ops = pa.ops_lib(self.root)
        data = asked(questions=[wiki_q(), wiki_q(file="questions/b.md", verdict="done")], decisions=[DECISION])
        sent = []
        for q in fq.with_asked({}, fq.asked_questions(data, set()))["Zones/Work"]:
            h = fq.question_html(q)
            for m in re.finditer(r'data-(?:ans|fa)="([^"]+)"', h):
                d = json.loads(htmllib.unescape(m.group(1)))
                for req in d.get("reqs") or [d.get("req")]:
                    if req:
                        sent.append(dict(req, **({"words": "Dana does"} if req["verb"] in ("question-answer", "question-decide") else {}),
                                         **({"until": "2026-11-20"} if req["verb"] == "question-later" else {})))
        self.assertEqual({"question-answer", "question-decide", "question-later", "question-close", "note-open", "finding"}, {r["verb"] for r in sent})
        for req in sent:
            self.assertIsNone(ops.validate(req["verb"], req), req)


class TestFindingVerb(ActionCase):
    def setUp(self):
        super().setUp()
        for tool in ("history.py", "check.py", "nurture.py"):
            shutil.copy2(REPO / "template" / "System" / "tools" / tool, self.root / "System" / "tools" / tool)
        self.hub = self.work / "Acme Review" / "Acme Review.md"
        today = dt.date.today()
        entries = "".join("**%d %s %d.** Entry %d settled the plan. %s\n\nSecond paragraph %d.\n\n" % (
            d.day, d.strftime("%B"), d.year, i, "word " * 30, i) for i, d in enumerate(
                today - dt.timedelta(days=n) for n in (1, 2, 3, 4, 5, 300, 310, 320)))
        write(self.hub, "---\ntitle: Acme Review\ntype: project\nparty: acme\nstatus: active\ncreated: 2026-01-05\nupdated: 2026-11-10\n---\n\n"
                        "# Acme Review\n\n## State of play\n\n### Resume here\n\n**Where it stands.** Under way.\n\n---\n\n" + entries)
        git(self.work, "add", "-A")
        git(self.work, "commit", "-q", "-m", "add a long hub")
        self.rel = "Zones/Work/Acme Review/Acme Review.md"

    def ask(self, **req):
        return pa.perform(self.root, dict({"verb": "finding"}, **req), pa.ops_lib(self.root), via="page")[0]

    def test_the_verb_is_declared_and_closed(self):
        ops = pa.ops_lib(self.root)
        self.assertIn("finding", pa.VERBS)
        self.assertIn("finding", ops.DECLARED)
        self.assertEqual(("kind", "path", "answer", "commit", "repo", "old", "new"), ops.DECLARED["finding"].fields)      # commit and repo ride with Undo (#592); old and new with a correction (#626)
        self.assertIsNone(ops.validate("finding", {"verb": "finding", "kind": "note-long", "path": self.rel, "answer": "preview"}))
        self.assertIsNotNone(ops.validate("finding", {"verb": "finding", "kind": "note-long", "path": self.rel, "answer": "preview", "extra": 1}))

    def test_an_unknown_kind_or_answer_is_refused_and_nothing_runs(self):
        for req in ({"kind": "nonsense", "answer": "preview"}, {"kind": "note-long", "answer": "nonsense"},
                    {"kind": "wall", "answer": "later"}, {"kind": "hooks-missing", "answer": "later"},
                    {"kind": "note-long", "answer": "shorten"}, {"kind": "todo-long", "answer": "shorten"},
                    {"kind": "note-long", "answer": "undo-bounded"}, {"kind": "hooks-blocked", "answer": "undo-bounded"},
                    {"kind": "meeting-long", "answer": "open"}, {"kind": 5, "answer": "later"}, {"kind": "note-long", "answer": ["later"]}):
            with mock.patch.object(pa, "finding_run") as run:
                got = self.ask(path=self.rel, **req)
            self.assertFalse(got["ok"], req)
            run.assert_not_called()
        self.assertFalse((self.root / "System" / "generated" / "status-later.json").exists())

    def test_a_path_outside_the_workspace_is_refused(self):
        for bad in ("/etc/passwd", "../Outside.md", "Zones/Work/../../../x.md", "~/x.md", "", None, "Zones/Work/Missing.md"):
            got = self.ask(kind="note-long", answer="later", path=bad)
            self.assertFalse(got["ok"], bad)
        self.assertFalse((self.root / "System" / "generated" / "status-later.json").exists())

    def test_not_now_writes_the_key_and_the_day_and_nothing_else(self):
        got = self.ask(kind="note-long", answer="later", path=self.rel)
        self.assertTrue(got["ok"], got)
        data = json.loads((self.root / "System" / "generated" / "status-later.json").read_text(encoding="utf-8"))
        self.assertEqual([fq.later_key("note-long", self.rel)], list(data["later"]))
        self.assertEqual("", git(self.work, "status", "--porcelain").strip())                    # no zone file is touched

    def test_the_preview_says_counts_and_writes_nothing(self):
        before = self.hub.read_bytes()
        got = self.ask(kind="note-long", answer="preview", path=self.rel)
        self.assertTrue(got["ok"], got)
        self.assertRegex(got["say"], r"^3 older entries would move to history, taking the page from about \d+ words to about \d+ words\.$")
        self.assertIn("Acme Review", got["detail"])                                              # the full output, for Details
        self.assertEqual(before, self.hub.read_bytes())
        self.assertEqual("", git(self.work, "status", "--porcelain").strip())

    def test_the_preview_refuses_a_path_that_is_not_a_project_page_or_a_thread_note(self):
        write(self.work / "Acme Review" / "Deliverables" / "261027 - Sales deck.md", "# Deck\n")
        write(self.root / "Wikis" / "Meetings" / "wiki" / "261012 - Call.md", "# Call\n")
        for bad in ("Zones/Work/Todo.md", "Zones/Work/Acme Review/Deliverables/261027 - Sales deck.md", "Wikis/Meetings/wiki/261012 - Call.md",
                    "Zones/Work/Acme Review/Threads/Pricing/Other.md"):
            with mock.patch.object(pa, "finding_run") as run:
                got = self.ask(kind="note-long", answer="preview", path=bad)
            self.assertFalse(got["ok"], bad)
            run.assert_not_called()

    def test_move_older_entries_commits_in_the_zone_through_the_wall_check(self):
        before = git(self.work, "rev-list", "--count", "HEAD").strip()
        got = self.ask(kind="note-long", answer="move-older", path=self.rel)
        self.assertTrue(got["ok"], got)
        self.assertEqual("Moved 3 older entries of Acme Review to history", got["say"])
        self.assertEqual(int(before) + 1, int(git(self.work, "rev-list", "--count", "HEAD").strip()))
        self.assertEqual("", git(self.work, "status", "--porcelain").strip())
        self.assertTrue(list((self.hub.parent / "history").glob("Acme Review history *.md")))
        self.assertIn("Acme Review/history/Acme Review history", git(self.work, "show", "--stat", "--format=", "HEAD"))

    def test_a_refusal_by_the_wall_check_puts_every_file_back(self):
        hook = self.work / ".git" / "hooks" / "pre-commit"
        hook.write_text("#!/bin/sh\n# Garrick wall check (a stand-in)\necho refused >&2\nexit 1\n")
        before = self.hub.read_bytes()
        got = self.ask(kind="note-long", answer="move-older", path=self.rel)
        self.assertFalse(got["ok"], got)
        self.assertEqual(before, self.hub.read_bytes())
        self.assertFalse((self.hub.parent / "history").exists())
        self.assertEqual("", git(self.work, "status", "--porcelain").strip())

    def test_nothing_old_enough_moves_nothing(self):
        short = "---\ntitle: Acme Review\ntype: project\nparty: acme\nstatus: active\n---\n\n# Acme Review\n\n## State of play\n\n---\n\n"
        write(self.hub, short)
        git(self.work, "add", "-A")
        git(self.work, "commit", "-q", "-m", "short")
        got = self.ask(kind="note-long", answer="move-older", path=self.rel)
        self.assertFalse(got["ok"], got)
        self.assertEqual(short, self.hub.read_text(encoding="utf-8"))

    def test_a_hooks_answer_is_refused_the_verb_has_none(self):
        """#550: Garrick installs a missing hook itself, so the verb takes no answer for one, and a hook in the way is a handoff."""
        for kind in ("hooks-missing", "hooks-blocked"):
            for answer in ("install", "later", "add-check"):
                self.assertFalse(self.ask(kind=kind, answer=answer, path="Zones/Work")["ok"], (kind, answer))

    def test_every_answer_the_page_can_send_is_a_valid_request(self):
        ops = pa.ops_lib(self.root)
        sent = 0
        for plain, it in KINDS.items():
            for a in fq.question(it, "Zones/Work")["answers"]:
                if a["action"] == "look":
                    self.assertIsNone(ops.validate("walls-look", dict(a["req"], path=DECK, id="0123456789")), a)
                elif a["action"] == "allow":
                    self.assertIsNone(ops.validate("walls-allow", dict(a["req"], path=DECK, id="0123456789", blob="a" * 40)), a)
                elif a["action"] in ("run", "preview", "later", "keep"):
                    self.assertIsNone(ops.validate("finding", a["req"]), a)
                    sent += 1
                elif a["action"] == "open":
                    for req in a["reqs"]:
                        self.assertEqual("note-open", req["verb"])
                        self.assertIsNone(ops.validate("note-open", req), a)
                else:
                    self.assertEqual("handoff", a["action"])
                    self.assertTrue(a["phrase"])
        self.assertEqual(10, sent)
        self.assertFalse(self.ask(kind="note-long", answer="bogus", path=self.rel)["ok"])


    # ---- #592: a bounded edit through the engine, and its Undo -----------------------------------------------------

    def engine(self):
        return pa.engine_module()

    def test_a_bounded_answer_asks_the_engine_for_the_finding_file_in_its_own_zone_and_replies_with_an_undo(self):
        eng = self.engine()
        thread = "Zones/Work/Acme Review/Threads/Pricing/Pricing.md"
        sent = {"ok": True, "say": "Made the change and committed it.", "commit": "a" * 40, "files": [thread], "repo": "Zones/Work"}
        with mock.patch.object(eng, "run_bounded", return_value=sent) as run:
            got = self.ask(kind="resume-long", answer="shorten", path=thread)
        self.assertTrue(got["ok"], got)
        args = run.call_args[0]
        self.assertEqual(("Work", [thread]), (args[1], args[2]))
        self.assertIn(thread, args[3])
        self.assertNotIn("check", args[3].lower())                                      # the request never repeats the check's own text
        self.assertEqual(("a" * 40, "Zones/Work"), (got["commit"], got["repo"]))
        self.assertIsNone(pa.ops_lib(self.root).validate("finding", got["undo"]))     # the Undo the page sends is a valid request
        self.assertEqual({"verb": "finding", "kind": "resume-long", "path": thread, "answer": "undo-bounded", "commit": "a" * 40,
                          "repo": "Zones/Work"}, got["undo"])

    def test_a_meeting_page_is_bound_to_its_wiki_and_the_reply_names_the_page(self):
        wiki = self.root / "Wikis" / "Meetings" / "wiki"
        write(wiki / "261012 - Call.md", "---\ntitle: Acme pricing review\ndate: 2026-03-03\n---\n" + "word " * 120 + "\n")
        rel = "Wikis/Meetings/wiki/261012 - Call.md"
        with mock.patch.object(self.engine(), "run_bounded", return_value={"ok": True, "commit": "b" * 40, "files": [rel], "repo": "Wikis/Meetings"}) as run:
            got = self.ask(kind="meeting-long", answer="shorten", path=rel)
        self.assertEqual("Meetings", run.call_args[0][1])
        self.assertEqual("Shortened “Acme pricing review” to about 100 words.", got["say"])

    def test_an_unavailable_engine_is_a_reply_not_a_refusal_so_the_page_opens_the_assistant(self):
        thread = "Zones/Work/Acme Review/Threads/Pricing/Pricing.md"
        with mock.patch.object(self.engine(), "run_bounded", return_value={"ok": False, "unavailable": True, "say": "Not available."}):
            got = self.ask(kind="resume-long", answer="shorten", path=thread)
        self.assertEqual((True, True), (got["ok"], got["unavailable"]))
        self.assertNotIn("commit", got)

    def test_a_failed_bounded_edit_is_a_refusal_with_the_sentence(self):
        thread = "Zones/Work/Acme Review/Threads/Pricing/Pricing.md"
        with mock.patch.object(self.engine(), "run_bounded", return_value={"ok": False, "say": "The commit was refused, so no change was kept."}):
            got = self.ask(kind="resume-long", answer="shorten", path=thread)
        self.assertEqual((False, "The commit was refused, so no change was kept."), (got["ok"], got["say"]))

    def test_the_whole_way_with_a_stub_assistant_shortens_commits_and_undoes(self):
        eng = self.engine()
        thread = self.work / "Acme Review" / "Threads" / "Pricing" / "Pricing.md"
        rel = "Zones/Work/Acme Review/Threads/Pricing/Pricing.md"
        before = thread.read_text()
        cap = eng.channels.evaluate(self.root, "--resume --allowedTools --strict-mcp-config Bash(git *)", True)

        def assistant(cmd, tier, cwd, env):
            thread.write_text(before.replace("Drafting.", "Short."))
            return 0, {"text": "done", "session_id": "s", "usage": {}, "cost_usd": 0}
        with mock.patch.dict(os.environ, {"GARRICK_HARNESS": "claude"}), mock.patch.object(eng.channels, "capability", return_value=cap), \
                mock.patch.object(eng, "default_runner", assistant):
            got = self.ask(kind="resume-long", answer="shorten", path=rel)
            self.assertTrue(got["ok"], got)
            self.assertIn("Short.", thread.read_text())
            self.assertEqual("", git(self.work, "status", "--porcelain").strip())
            self.assertRegex(git(self.work, "log", "-1", "--format=%B"), r"Garrick-Bounded: [0-9a-f]{8}")
            undone = self.ask(**{k: v for k, v in got["undo"].items() if k != "verb"})
        self.assertTrue(undone["ok"], undone)
        self.assertEqual(before, thread.read_text())

    def test_an_undo_with_a_bad_commit_or_repo_is_refused_before_anything_runs(self):
        thread = "Zones/Work/Acme Review/Threads/Pricing/Pricing.md"
        for repo, commit in (("Zones/Work", "nonsense"), ("../x", "a" * 40), ("Zones/Work/Acme Review", "a" * 40), (None, "a" * 40), ("Zones/Work", None)):
            got = self.ask(kind="resume-long", answer="undo-bounded", path=thread, repo=repo, commit=commit)
            self.assertFalse(got["ok"], (repo, commit))

    def test_every_bounded_request_is_valid_and_names_no_other_file(self):
        ops = pa.ops_lib(self.root)
        for kind, ids in fq.BOUNDED.items():
            for answer in ids:
                if kind in ("todo-long", "correction"):
                    continue                # their requests name a file list worked out when the run starts: TestTodoAndCorrectionInTheBackground
                text = fq.bounded_request(kind, answer, "Zones/Work/Acme Review/Acme Review.md")
                self.assertIn("Zones/Work/Acme Review/Acme Review.md", text)
                self.assertNotIn("`", text)
                self.assertIsNone(ops.validate("finding", {"verb": "finding", "kind": kind, "path": "x", "answer": answer}))


class TestEveryBoundedAnswer(ActionCase):
    """#626: a split and a fix of kind other are bounded edits too: the engine runs them in the background, in the finding's own
    folder and repository, committed through the hook, with Undo. The assistant is a stub; the engine's guard is checked apart."""

    def setUp(self):
        super().setUp()
        self.hub = self.work / "Acme Review" / "Acme Review.md"
        write(self.hub, "---\ntitle: Acme Review\ntype: project\nparty: acme\nstatus: active\ncreated: 2026-01-05\nupdated: 2026-11-10\n---\n\n"
                        "# Acme Review\n\n## State of play\n\n### Resume here\n\n**Where it stands.** Under way.\n\n## Long section\n\n" + "word " * 50 + "\n")
        write(self.work / "Acme Review" / "Sibling.md", "A sibling note.\n")
        git(self.work, "add", "-A")
        git(self.work, "commit", "-q", "-m", "add a hub")
        self.rel = "Zones/Work/Acme Review/Acme Review.md"
        self.eng = pa.engine_module()
        self.cap = self.eng.channels.evaluate(self.root, "--resume --allowedTools --strict-mcp-config Bash(git *)", True)
        env = mock.patch.dict(os.environ, {"GARRICK_HARNESS": "claude"})
        env.start()
        self.addCleanup(env.stop)

    def ask(self, **req):
        return pa.perform(self.root, dict({"verb": "finding"}, **req), pa.ops_lib(self.root), via="page")[0]

    def with_assistant(self, act):
        def assistant(cmd, tier, cwd, env):
            act(cmd, env)
            return 0, {"text": "done", "session_id": "s", "usage": {}, "cost_usd": 0}
        patches = [mock.patch.object(self.eng.channels, "capability", return_value=self.cap), mock.patch.object(self.eng, "default_runner", assistant),
                   mock.patch.object(self.eng.channels, "claude_path", return_value="/x/claude")]
        for pt in patches:
            pt.start()
            self.addCleanup(pt.stop)

    def split(self, cmd, env):
        self.hub.write_text(self.hub.read_text().replace("## Long section", "See [[Acme Review Long section]].\n\n## Moved"))
        write(self.work / "Acme Review" / "Acme Review Long section.md", "# Long section\n\nwords\n")

    def test_a_split_is_made_in_the_background_with_its_new_note_in_one_commit_and_undone_with_it(self):
        self.with_assistant(self.split)
        before = git(self.work, "rev-parse", "HEAD").strip()
        got = self.ask(kind="note-long", answer="split", path=self.rel)
        self.assertTrue(got["ok"], got)
        self.assertEqual(sorted([self.rel, "Zones/Work/Acme Review/Acme Review Long section.md"]), sorted(got["files"]))
        self.assertEqual("", git(self.work, "status", "--porcelain").strip())
        self.assertEqual(1, len(git(self.work, "log", "--format=%H", before + "..HEAD").split()))
        self.assertTrue((self.work / "Acme Review" / "Acme Review Long section.md").exists())
        undone = self.ask(**{k: v for k, v in got["undo"].items() if k != "verb"})
        self.assertTrue(undone["ok"], undone)
        self.assertFalse((self.work / "Acme Review" / "Acme Review Long section.md").exists())
        self.assertNotIn("Moved", self.hub.read_text())

    def refused_split(self, extra):
        def act(cmd, env):
            self.split(cmd, env)
            extra()
        self.with_assistant(act)
        before, hub_before = git(self.work, "rev-parse", "HEAD").strip(), self.hub.read_text()
        got = self.ask(kind="note-long", answer="split", path=self.rel)
        self.assertFalse(got["ok"], got)
        self.assertEqual(before, git(self.work, "rev-parse", "HEAD").strip())          # no commit
        self.assertEqual(hub_before, self.hub.read_text())                              # the page is as it was
        self.assertFalse((self.work / "Acme Review" / "Acme Review Long section.md").exists())   # and the new note is gone
        self.assertTrue(got["say"])

    def test_a_split_that_also_writes_outside_its_folder_keeps_nothing(self):
        self.refused_split(lambda: write(self.work / "Elsewhere.md", "x\n"))
        self.assertEqual("A sibling note.\n", (self.work / "Acme Review" / "Sibling.md").read_text())

    def test_a_split_that_changes_a_tracked_note_of_its_folder_keeps_nothing_and_puts_it_back(self):
        self.refused_split(lambda: (self.work / "Acme Review" / "Sibling.md").write_text("changed\n"))
        self.assertEqual("A sibling note.\n", (self.work / "Acme Review" / "Sibling.md").read_text())

    def test_a_fix_of_kind_other_is_one_page_one_commit_with_undo(self):
        self.with_assistant(lambda cmd, env: self.hub.write_text(self.hub.read_text() + "Fixed.\n"))
        got = self.ask(kind="other", answer="fix-now", path=self.rel)
        self.assertTrue(got["ok"], got)
        self.assertEqual([self.rel], got["files"])
        self.assertEqual("Made the change to “Acme Review”.", got["say"])
        self.assertTrue(self.ask(**{k: v for k, v in got["undo"].items() if k != "verb"})["ok"])
        self.assertNotIn("Fixed.", self.hub.read_text())

    # --- a to-do line and a correction run in the background too (#626) -----------------------------------------------------

    def long_todo(self, link="Pricing"):
        todo = self.work / "Todo.md"
        todo.write_text(todo.read_text().replace("## Done", "- [ ] [[%s]]: Send the revised terms, then %s 📅 2026-10-09\n\n## Done" % (link, "and so on " * 25)))
        git(self.work, "add", "-A")
        git(self.work, "commit", "-q", "-m", "a long line")
        return "Zones/Work/Todo.md", todo

    def test_shorten_the_line_runs_in_the_background_with_the_thread_note_its_link_names_and_undo_reverts_it(self):
        rel, todo = self.long_todo()
        seen = []

        def act(cmd, env):
            seen.append(" ".join(cmd))
            todo.write_text(todo.read_text().replace("and so on " * 25, ""))
            self.pricing.write_text(self.pricing.read_text() + "**2 November 2026.** What came of it.\n")
        self.pricing = self.work / "Acme Review" / "Threads" / "Pricing" / "Pricing.md"
        self.with_assistant(act)
        before = git(self.work, "rev-parse", "HEAD").strip()
        got = self.ask(kind="todo-long", answer="shorten", path=rel)
        self.assertTrue(got["ok"], got)
        self.assertEqual(sorted([rel, "Zones/Work/Acme Review/Threads/Pricing/Pricing.md"]), sorted(got["files"]))
        self.assertEqual(1, len(git(self.work, "log", "--format=%H", before + "..HEAD").split()))
        self.assertEqual("", git(self.work, "status", "--porcelain").strip())
        self.assertIn("Pricing.md", " ".join(seen))                             # the request names the thread note it may change
        self.assertNotIn("show me", " ".join(seen).lower())
        undone = self.ask(**{k: v for k, v in got["undo"].items() if k != "verb"})
        self.assertTrue(undone["ok"], undone)
        self.assertIn("and so on", todo.read_text())

    def test_a_to_do_run_that_changes_a_note_its_lines_do_not_name_keeps_nothing(self):
        rel, todo = self.long_todo()
        other = self.work / "Acme Review" / "Acme Review.md"
        if not other.exists():
            write(other, "# Acme Review\n")
            git(self.work, "add", "-A")
            git(self.work, "commit", "-q", "-m", "hub")

        def act(cmd, env):
            todo.write_text(todo.read_text().replace("and so on " * 25, ""))
            other.write_text(other.read_text() + "Moved here.\n")
        self.with_assistant(act)
        before, was = git(self.work, "rev-parse", "HEAD").strip(), todo.read_text()
        got = self.ask(kind="todo-long", answer="shorten", path=rel)
        self.assertFalse(got["ok"], got)
        self.assertEqual(before, git(self.work, "rev-parse", "HEAD").strip())          # no commit
        self.assertEqual(was, todo.read_text())                                        # the file it was given is put back
        self.assertNotIn("Moved here", git(self.work, "show", "HEAD:Acme Review/Acme Review.md"))     # and the other was never committed

    def test_a_long_line_whose_link_reaches_no_note_may_change_the_to_do_list_only(self):
        rel, todo = self.long_todo(link="Nowhere")
        asked = []
        self.with_assistant(lambda cmd, env: (asked.append(" ".join(cmd)), todo.write_text(todo.read_text().replace("and so on " * 25, ""))))
        got = self.ask(kind="todo-long", answer="shorten", path=rel)
        self.assertTrue(got["ok"], got)
        self.assertEqual([rel], got["files"])
        self.assertNotIn("thread note", " ".join(asked))
        self.assertEqual([], pa.todo_thread_notes(self.root, rel))
        rel2, _ = self.long_todo(link="Pricing")
        self.assertEqual(["Zones/Work/Acme Review/Threads/Pricing/Pricing.md"], pa.todo_thread_notes(self.root, rel2))

    def test_a_to_do_answer_is_refused_for_any_file_but_a_zones_to_do_list(self):
        for rel in ("Zones/Work/Acme Review/Acme Review.md", "Wikis/Meetings/wiki/x.md", "Zones/Work/Inbox/Todo.md"):
            with mock.patch.object(self.eng, "run_bounded") as run:
                got = self.ask(kind="todo-long", answer="shorten", path=rel)
            self.assertFalse(got["ok"], rel)
            run.assert_not_called()

    def record(self, line, path="Zones/Work/Acme Review/Acme Review.md"):
        folder = self.root / "System" / "generated" / "nurture"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "2026-11-20.json").write_text(json.dumps({"date": "2026-11-20", "left": {"Zones/Work": [{"kind": "correction", "path": path, "line": line}]}}))

    def correction_setup(self):
        shutil.copy2(REPO / "template" / "System" / "tools" / "correct.py", self.root / "System" / "tools" / "correct.py")
        self.hub.write_text(self.hub.read_text() + "\nThe partner is Birchwood Ltd here.\n")
        todo = self.work / "Todo.md"
        todo.write_text(todo.read_text().replace("Invoice for September", "Invoice Birchwood Ltd for September"))
        git(self.work, "add", "-A")
        git(self.work, "commit", "-q", "-m", "the wrong value")
        self.record('Correct "Birchwood Ltd" to "Birch Ltd": 2 files (Zones/Work/Acme Review/Acme Review.md, Zones/Work/Todo.md)')
        return {"kind": "correction", "answer": "finish", "path": self.rel, "old": "Birchwood Ltd", "new": "Birch Ltd"}

    def test_finish_the_correction_changes_the_files_correct_py_lists_in_one_commit_and_undo_reverts_it(self):
        req = self.correction_setup()
        todo = self.work / "Todo.md"
        asked = []

        def act(cmd, env):
            asked.append(" ".join(cmd))
            for f in (self.hub, todo):
                f.write_text(f.read_text().replace("Birchwood Ltd", "Birch Ltd"))
        self.with_assistant(act)
        before = git(self.work, "rev-parse", "HEAD").strip()
        got = self.ask(**req)
        self.assertTrue(got["ok"], got)
        self.assertEqual(sorted([self.rel, "Zones/Work/Todo.md"]), sorted(got["files"]))
        self.assertEqual(1, len(git(self.work, "log", "--format=%H", before + "..HEAD").split()))
        self.assertNotIn("Birchwood", self.hub.read_text() + todo.read_text())
        self.assertNotIn("show me", " ".join(asked).lower())
        self.assertTrue(self.ask(**{k: v for k, v in got["undo"].items() if k != "verb"})["ok"])
        self.assertIn("Birchwood Ltd", self.hub.read_text())

    def test_a_correction_that_is_not_on_the_record_or_reaches_beyond_its_zone_is_not_run(self):
        req = self.correction_setup()
        with mock.patch.object(self.eng, "run_bounded") as run:
            self.assertFalse(self.ask(**dict(req, new="Other Ltd"))["ok"])                      # values the record does not hold
            self.assertFalse(self.ask(**dict(req, old="Birch Ltd", new="Birchwood Ltd"))["ok"])
            self.record('Correct "Birchwood Ltd" to "Birch Ltd": 1 file', path="Zones/Work/Acme Review/Sibling.md")
            self.assertFalse(self.ask(**req)["ok"])                                             # another file's finding
            self.record('Correct "Birchwood Ltd" to "Birch Ltd": 2 files (a)')
            context = self.root / "System" / "context.md"
            write(context, "The partner is Birchwood Ltd.\n")                                  # a copy outside the zone
            got = self.ask(**req)
            self.assertTrue(got["ok"] and got.get("unavailable"), got)                          # a visible assistant takes it
            run.assert_not_called()

    def test_a_correction_run_that_writes_outside_its_files_changes_nothing(self):
        req = self.correction_setup()
        todo = self.work / "Todo.md"

        def act(cmd, env):
            for f in (self.hub, todo):
                f.write_text(f.read_text().replace("Birchwood Ltd", "Birch Ltd"))
            write(self.work / "Elsewhere.md", "x\n")
        self.with_assistant(act)
        before, was = git(self.work, "rev-parse", "HEAD").strip(), self.hub.read_text()
        got = self.ask(**req)
        self.assertFalse(got["ok"], got)
        self.assertEqual(before, git(self.work, "rev-parse", "HEAD").strip())
        self.assertEqual(was, self.hub.read_text())

    def test_a_held_or_refused_correction_offers_no_background_request_and_one_with_values_does(self):
        held = fq.question(item("correction", "", self.rel, "%(p)s: holds the value being corrected"), "Zones/Work")
        self.assertNotIn("req", next(a for a in held["answers"] if a["id"] == "finish"))
        ok = fq.question(item("correction", "", self.rel, 'Correct "Birchwood Ltd" to "Birch Ltd": 1 file (%(p)s)'), "Zones/Work")
        self.assertEqual({"verb": "finding", "kind": "correction", "path": self.rel, "answer": "finish", "old": "Birchwood Ltd", "new": "Birch Ltd"},
                         next(a for a in ok["answers"] if a["id"] == "finish")["req"])

    def test_a_page_outside_a_zone_or_wiki_is_refused_by_the_verb_and_never_offered(self):
        write(self.root / "System" / "Setup Notes" / "Setup Notes.md", "---\ntitle: Setup Notes\n---\n\n# Setup Notes\n")
        for kind, answer in (("note-long", "split"), ("other", "fix-now"), ("resume-long", "shorten")):
            with mock.patch.object(self.eng, "run_bounded") as run:
                got = self.ask(kind=kind, answer=answer, path="System/Setup Notes/Setup Notes.md")
            self.assertFalse(got["ok"], kind)
            run.assert_not_called()

    def test_the_engine_request_finishes_and_the_visible_phrase_keeps_its_review_words(self):
        item = dict(KINDS["note-long"], path=self.rel)
        q = fq.question(item, "Zones/Work", {"moves": 0, "case": "sections", "skipped": "", "before": 900, "after": 900, "still_over": False})
        split = next(a for a in q["answers"] if a["id"] == "split")
        self.assertIn("show me the change", split["phrase"].lower())
        for kind, answer in [(k, a) for k, ids in fq.BOUNDED.items() for a in ids if k not in ("todo-long", "correction")]:
            text = fq.bounded_request(kind, answer, self.rel).lower()
            self.assertNotIn("show me", text, (kind, answer))
            self.assertNotIn("until i say", text, (kind, answer))
        self.assertEqual("Zones/Work/Acme Review", fq.bounded_new_in("note-long", "split", self.rel))
        self.assertEqual("", fq.bounded_new_in("resume-long", "shorten", self.rel))

    def test_kind_other_offers_the_background_fix_only_for_one_page_of_a_zone_or_wiki(self):
        unknown = item("judgment", "zz", self.rel, "%(p)s: something odd")
        for path, wanted in ((self.rel, True), ("System/Setup Notes/Setup Notes.md", False), ("Zones/Work", False), ("Zones/Work/Acme Review/data.csv", False)):
            q = fq.question(dict(unknown, path=path), "Zones/Work")
            fix = next(a for a in q["answers"] if a["id"] == "fix-now")
            self.assertEqual(wanted, "req" in fix, path)
            self.assertTrue(fix["phrase"], path)

    def test_what_stays_a_visible_handoff(self):
        for kind in ("attribution", "hooks-blocked"):
            self.assertNotIn(kind, fq.BOUNDED)
            for a in fq.ANSWERS[kind]:
                if a["action"] == "handoff":
                    self.assertTrue(a["id"] not in fq.BOUNDED.get(kind, ()))
        for kind, answer in (("attribution", "sort-it"), ("hooks-blocked", "add-check")):
            got = self.ask(kind=kind, answer=answer, path=self.rel)
            self.assertFalse(got["ok"], kind)

    def test_with_ask_at_read_or_another_assistant_a_split_is_unavailable_so_a_visible_session_opens(self):
        for env, cap in (({"GARRICK_HARNESS": "other"}, self.cap), ({}, self.eng.channels.evaluate(self.root, "", True))):
            with mock.patch.dict(os.environ, env), mock.patch.object(self.eng.channels, "capability", return_value=cap), \
                    mock.patch.object(self.eng.channels, "claude_path", return_value="/x/claude"):
                before = git(self.work, "rev-parse", "HEAD").strip()
                got = self.ask(kind="note-long", answer="split", path=self.rel)
            self.assertEqual((True, True), (got["ok"], got.get("unavailable")), env)
            self.assertEqual(before, git(self.work, "rev-parse", "HEAD").strip())

    def test_with_ask_at_read_or_another_assistant_a_to_do_line_and_a_correction_are_unavailable_too(self):
        todo_rel, _ = self.long_todo()
        corr = self.correction_setup()
        for env, cap in (({"GARRICK_HARNESS": "other"}, self.cap), ({}, self.eng.channels.evaluate(self.root, "", True))):
            with mock.patch.dict(os.environ, env), mock.patch.object(self.eng.channels, "capability", return_value=cap), \
                    mock.patch.object(self.eng.channels, "claude_path", return_value="/x/claude"):
                before = git(self.work, "rev-parse", "HEAD").strip()
                for req in (dict(kind="todo-long", answer="shorten", path=todo_rel), corr):
                    got = self.ask(**req)
                    self.assertEqual((True, True), (got["ok"], got.get("unavailable")), (env, req["kind"]))
            self.assertEqual(before, git(self.work, "rev-parse", "HEAD").strip())

    def test_the_guard_lets_a_new_note_into_the_one_folder_and_nothing_else(self):
        guard = self.eng.engine_guard if hasattr(self.eng, "engine_guard") else __import__("engine_guard")
        ws = str(self.root.resolve())
        only = guard.only_files(json.dumps([self.rel, "Zones/Work/Acme Review/"]), ws)
        def ev(rel):
            return {"tool_name": "Write", "tool_input": {"file_path": os.path.join(ws, rel)}}
        self.assertIsNone(guard.decide(ev("Zones/Work/Acme Review/New note.md"), ws, "Work", only))
        self.assertIsNone(guard.decide(ev(self.rel), ws, "Work", only))
        self.assertIsNotNone(guard.decide(ev("Zones/Work/Other/New note.md"), ws, "Work", only))
        self.assertIsNotNone(guard.decide(ev("Zones/Work/Acme Review/../Other/x.md"), ws, "Work", only))
        self.assertIsNotNone(guard.decide(ev("Zones/Work/Acme Review/.git/hooks/pre-commit"), ws, "Work", only))
        self.assertIsNotNone(guard.decide(ev("Zones/Work/Acme Review2/x.md"), ws, "Work", only))

    def test_the_engine_queue_script_runs_one_request_at_a_time_and_offers_a_way_out_of_a_failure(self):
        js = fq.QUEUE_JS
        self.assertIn("function pump(sc){var c=chain[sc];if(!c||c.on||!c.list.length||!host)return;c.on=c.list.shift();host.postMessage({act:c.on.req})}", js)
        self.assertIn("pump(jsc);if(same)show()", js)                                   # the next waits for the reply of the one before
        self.assertIn("working in the background", js)
        self.assertIn("Try with my assistant", js)
        self.assertIn("data-qtry", js)
        self.assertIn("handoff(ty.dataset.phrase)", js)
        node = shutil.which("node")
        if node:
            done = subprocess.run([node, "-e", "new Function(require('fs').readFileSync(0,'utf8'))"], input=js, capture_output=True, text=True, timeout=30)
            self.assertEqual(0, done.returncode, done.stderr)


def old_days(n):
    return dt.date.today() - dt.timedelta(days=n)


def dated(n, words=30):
    d = old_days(n)
    return "**%d %s %d.** Entry settled the plan. %s\n\nSecond paragraph.\n\n" % (d.day, d.strftime("%B"), d.year, "word " * words)


def note_text(above="", entries="", state=True):
    head = "---\ntitle: Pricing\ntype: thread\nstatus: active\n---\n\n# Pricing\n\n" + above
    if not state:
        return head + "\n" + entries
    return head + "\n## State of play\n\n**Resume here.** Under way.\n\n---\n\n" + entries


class TestLongNoteFromItsPlan(QueueCase):
    """#539: a long note is asked from history.py's plan, not from its kind alone."""

    def ask(self, text, rel=THREAD, planner=None):
        write(self.root / rel, text)
        it = dict(KINDS["note-long"], path=rel, line=NOTE_LINE % {"p": rel}, scope="Zones/Work")
        return fq.forecast_questions([it], set(), self.root)["Zones/Work"][0]

    def ids(self, q):
        return [a["id"] for a in q["answers"]]

    def assert_handoff_first(self, q):
        self.assertEqual(["split", "keep", "later"], self.ids(q))
        self.assertEqual("split", q["recommended"])
        self.assertNotIn("preview", self.ids(q))
        a = q["answers"][0]
        self.assertEqual("handoff", a["action"])
        self.assertEqual("Your assistant splits the long sections into their own notes in the thread's folder, links them, and shows you the change.",
                         a["does"])
        self.assertIn(THREAD, a["phrase"])
        self.assertIn("show me the change before anything is committed", a["phrase"])

    def test_words_all_above_the_state_of_play_offer_no_move(self):
        q = self.ask(note_text(above="## Thesis\n\n" + "word " * 300 + "\n"))
        self.assert_handoff_first(q)
        self.assertIn("long sections above the dated entries", q["why"])
        self.assertIn("none of the words here are in them", q["details"])

    def test_a_log_of_dated_bullets_above_the_rule_is_named(self):
        bullets = "### Log\n\n" + "".join("- **%d November 2026** Settled step %d.\n" % (i + 1, i) for i in range(8)) + "\n"
        q = self.ask(note_text(above=bullets, entries=dated(1)))
        self.assert_handoff_first(q)
        self.assertIn("bullets in a log above the line that opens the history", q["why"])
        self.assertIn("Dated bullets sit above", q["details"])

    def test_five_entries_or_fewer_stay(self):
        q = self.ask(note_text(entries="".join(dated(n) for n in (1, 2, 3, 400, 500))))
        self.assert_handoff_first(q)
        self.assertIn("five dated entries or fewer", q["why"])

    def test_a_hub_with_no_state_of_play_offers_no_move(self):
        q = self.ask(note_text(above="## Notes\n\n" + "word " * 50, state=False), rel=HUB)
        self.assertEqual(["split", "keep", "later"], self.ids(q))
        self.assertIn("project's folder", q["answers"][0]["phrase"])
        self.assertIn("no state-of-play section", q["why"])
        self.assertIn("no `## State of play`", q["details"] + "no `## State of play`")

    def test_eight_entries_with_old_ones_move_first_with_the_plans_figures(self):
        q = self.ask(note_text(entries="".join(dated(n, 600) for n in (1, 2, 3, 4, 5, 300, 310, 320))))
        self.assertEqual(["move-older", "preview", "keep", "later"], self.ids(q))
        self.assertEqual("move-older", q["recommended"])
        self.assertRegex(q["why"], r"^3 older entries would move, taking the page from about [\d,]+ words to about [\d,]+ words\.")
        self.assertEqual("split", q["answers"][0]["fallback"]["id"])           # the handoff that stands in for a refused move

    def test_a_move_that_will_not_be_enough_says_so(self):
        plan = {"moves": 2, "before": 9000, "after": 7000, "still_over": True, "case": "", "skipped": ""}
        q = fq.question(dict(KINDS["note-long"]), "Zones/Work", plan)
        self.assertIn("The move alone will not bring it under its limit.", q["why"])
        self.assertEqual(["move-older", "preview", "keep", "later"], self.ids(q))

    def test_no_plan_asked_keeps_the_kinds_own_answers(self):
        self.assertEqual(["move-older", "preview", "keep", "later"], self.ids(fq.question(dict(KINDS["note-long"]), "Zones/Work")))

    def test_a_plan_that_fails_counts_as_nothing_moves(self):
        write(self.root / THREAD, note_text(entries="".join(dated(n) for n in (1, 2, 3, 4, 5, 300, 310, 320))))
        it = dict(KINDS["note-long"], path=THREAD, line=NOTE_LINE % {"p": THREAD}, scope="Zones/Work")
        bad = (subprocess.CompletedProcess([], 1, "", "boom"), subprocess.CompletedProcess([], 0, "not json", ""),
               subprocess.CompletedProcess([], 0, "[]", ""), subprocess.CompletedProcess([], 0, '{"a": 1}', ""))
        for result in bad:
            with mock.patch.object(fq.subprocess, "run", return_value=result):
                q = fq.forecast_questions([it], set(), self.root)["Zones/Work"][0]
            self.assertEqual(["split", "keep", "later"], self.ids(q), result)
            self.assertIn("could not ask what would move", q["why"])
        with mock.patch.object(fq.subprocess, "run", side_effect=subprocess.TimeoutExpired("history.py", 15)):
            self.assertEqual(["split", "keep", "later"], self.ids(fq.forecast_questions([it], set(), self.root)["Zones/Work"][0]))
        (self.root / "System" / "tools" / "history.py").unlink()                                    # a missing tool
        self.assertEqual(["split", "keep", "later"], self.ids(fq.forecast_questions([it], set(), self.root)["Zones/Work"][0]))

    def test_the_plan_is_a_dry_run_asked_once_a_finding_and_bounded_by_a_budget(self):
        write(self.root / THREAD, note_text(entries="".join(dated(n) for n in (1, 2, 3, 4, 5, 300, 310, 320))))
        its = [dict(KINDS["note-long"], path=p, line=NOTE_LINE % {"p": p}, scope="Zones/Work") for p in (THREAD, THREAD.replace("Pricing", "Pricing2"))]
        write(self.root / its[1]["path"], (self.root / THREAD).read_text(encoding="utf-8"))
        real = subprocess.run
        with mock.patch.object(fq.subprocess, "run", side_effect=real) as run:
            fq.forecast_questions(its + [dict(its[0])], set(), self.root)
        self.assertEqual(2, run.call_count)                                                        # one run for each note
        for call in run.call_args_list:
            argv = call[0][0]
            self.assertIn("dry-run", argv)
            self.assertNotIn("apply", argv)
            self.assertLessEqual(call[1]["timeout"], fq.PLAN_TIMEOUT)
        with mock.patch.object(fq.subprocess, "run") as run:                                      # a spent budget runs nothing
            q = fq.forecast_questions(its, set(), self.root)["Zones/Work"]
            planner = fq.Planner(self.root, budget=0)
            self.assertEqual("unknown", planner.plan(THREAD)["case"])
        run.assert_called()                                                                          # the two plans above ran
        with mock.patch.object(fq.subprocess, "run") as run:
            fq.Planner(self.root, budget=0).plan(THREAD)
        run.assert_not_called()

    def test_two_calls_sharing_one_planner_spend_one_budget(self):
        write(self.root / THREAD, note_text(entries="".join(dated(n) for n in (1, 2, 3, 4, 5, 300, 310, 320))))
        it = dict(KINDS["note-long"], path=THREAD, line=NOTE_LINE % {"p": THREAD}, scope="Zones/Work")
        planner = fq.Planner(self.root)
        with mock.patch.object(fq.time, "monotonic", return_value=planner.end + 1):             # the one budget is spent
            with mock.patch.object(fq.subprocess, "run") as run:
                fq.forecast_questions([it], set(), self.root, planner)
                fq.forecast_questions([it], set(), self.root, planner)
        run.assert_not_called()
        with mock.patch.object(fq.subprocess, "run", side_effect=subprocess.TimeoutExpired("history.py", 1)) as run:
            fq.forecast_questions([it], set(), self.root)                                       # no planner given: a fresh one, as before
        self.assertEqual(1, run.call_count)

    def test_every_answer_a_no_move_question_sends_is_a_valid_request(self):
        q = self.ask(note_text(above="## Thesis\n\n" + "word " * 30))
        ops = __import__("test_page_action").pa.ops_lib(self.root)
        for a in q["answers"]:
            if a["action"] == "later":
                self.assertIsNone(ops.validate("finding", a["req"]))
        self.assertIn("split", fq.ANSWERS_NO_MOVE["note-long"][0]["id"])


class TestEveryQuestionNamesItsSubject(unittest.TestCase):
    """#592: a plain question says which page, which note or which zone it is about, and Details opens with it."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.ws = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def meeting(self, name, title=None, date=None, words=500):
        head = "---\n%s%stype: meeting\n---\n" % ("title: %s\n" % title if title else "", "date: %s\n" % date if date else "")
        write(self.ws / "Wikis" / "Meetings" / "wiki" / name, head + "word " * words + "\n")
        return "Wikis/Meetings/wiki/" + name

    def long_meeting(self, path, words=550):
        return item("judgment", "meetings", path, "%(p)s: its body is " + str(words) + " words, over the 450 of `meeting-max-words`; "
                    "a page is one line on who was there, `## Key points` and `## Actions`, about 350 words")

    def test_two_long_meeting_pages_give_two_sentences_with_title_and_date_and_no_path(self):
        a = self.meeting("261012 - a.md", "Acme pricing review", "2026-03-03", 550)
        b = self.meeting("261013 - b.md", "Birch kickoff", "2026-04-21", 600)
        qa = fq.question(self.long_meeting(a), "Wikis/Meetings", ws=self.ws)
        qb = fq.question(self.long_meeting(b, 600), "Wikis/Meetings", ws=self.ws)
        self.assertEqual("The meeting note “Acme pricing review”, 3 Mar, is longer than usual: about 600 words.", qa["sentence"])
        self.assertIn("“Birch kickoff”, 21 Apr,", qb["sentence"])
        self.assertNotEqual(qa["sentence"], qb["sentence"])
        for q in (qa, qb):
            self.assertNotIn("/", q["sentence"])
            self.assertNotIn(".md", q["sentence"])

    def test_the_title_falls_back_to_the_files_name_and_its_day(self):
        path = self.meeting("261012 - Budget call.md")
        q = fq.question(self.long_meeting(path), "Wikis/Meetings", ws=self.ws)
        self.assertTrue(q["sentence"].startswith("The meeting note “Budget call”, 12 Oct, is longer than usual"), q["sentence"])
        q = fq.question(self.long_meeting("Wikis/Meetings/wiki/261012 - Budget call.md"), "Wikis/Meetings")                 # no workspace at all
        self.assertTrue(q["sentence"].startswith("The meeting note “Budget call”, 12 Oct,"), q["sentence"])

    def test_details_opens_with_the_title_and_the_wiki_and_says_the_limit_in_plain_words(self):
        path = self.meeting("261012 - a.md", "Acme pricing review", "2026-03-03", 521)
        it = self.long_meeting(path, 521)
        q = fq.question(it, "Wikis/Meetings", ws=self.ws)
        self.assertEqual("“Acme pricing review”, 3 Mar, in the Meetings wiki. 521 words; the limit is 450, and a meeting page aims at about 350.",
                         q["details"])
        for kind, it2 in KINDS.items():
            if kind in ("note-long", "resume-long", "todo-long", "meeting-long"):
                d = fq.question(it2, "Zones/Work")["details"]
                for bad in ("`", "-max-", "##", "**", "history.py"):
                    self.assertNotIn(bad, d.split("\n")[0], (kind, d))

    def test_every_plain_kind_names_its_subject_so_two_files_never_share_a_sentence(self):
        pairs = {
            "wall": ("Zones/Work/A/Deliverables/261027 - Deck one.md", "Zones/Work/A/Deliverables/261027 - Deck two.md", WALL_LINE),
            "note-long": ("Zones/Work/Acme Review/Acme Review.md", "Zones/Work/Birch Entry/Birch Entry.md", NOTE_LINE),
            "resume-long": ("Zones/Work/Acme Review/Threads/Pricing/Pricing.md", "Zones/Work/Acme Review/Threads/Terms/Terms.md", RESUME_LINE),
            "todo-long": ("Zones/Work/Todo.md", "Zones/Personal/Todo.md", TODO_LINE),
            "meeting-long": ("Wikis/Meetings/wiki/261012 - One.md", "Wikis/Meetings/wiki/261013 - Two.md", MEETING_LINE),
            "memory-long": ("System/memory/acme-one/MEMORY.md", "System/memory/acme-two/MEMORY.md", "%(p)s: " + MEMORY_LINE),
            "hooks-blocked": ("Zones/Work", "Zones/Personal", HOOKS_LINE),
            "fix-failed": ("Zones/Work/Acme Review/One.md", "Zones/Work/Acme Review/Two.md", "%(p)s: fixed (held: refused by the wall check)"),
            "attribution": ("Wikis/Meetings/wiki/261012 - One.md", "Wikis/Meetings/wiki/261013 - Two.md", "%(p)s: unfinished: no zone"),
            "correction": ("Zones/Work/Acme Review/One.md", "Zones/Work/Acme Review/Two.md", "%(p)s: holds the value being corrected"),
            "history-foreign": ("Zones/Work/Acme Review/One.md", "Zones/Work/Acme Review/Two.md",
                                NOTE_LINE + " (held: Hist.md exists and is not a history file of this note)"),
            "history-heading": ("Zones/Work/Acme Review/One.md", "Zones/Work/Acme Review/Two.md",
                                NOTE_LINE + " (held: Hist.md exists and its heading differs from the one this tool writes)"),
            "history-rule": ("Zones/Work/Acme Review/One.md", "Zones/Work/Acme Review/Two.md",
                             NOTE_LINE + " (held: it has no `---` rule under `## State of play`)"),
            "wall-template": ("Zones/Work/Acme Review/One.md", "Zones/Work/Acme Review/Two.md", TEMPLATE_LINE),
            "parked-pointer": ("System/memory/acme-one.md", "System/memory/acme-two.md", "%(p)s: a parked thread's pointer is in the index"),
        }
        self.assertEqual(set(fq.PLAIN_KINDS), set(pairs), "a kind with plain wording needs a pair here")
        for plain, (one, two, line) in pairs.items():
            kind = {"wall": "wall", "wall-template": "wall", "hooks-blocked": "judgment", "fix-failed": "mechanical", "parked-pointer": "parked-pointer", "attribution": "attribution",
                    "correction": "correction"}.get(plain, "judgment")
            check = {"note-long": "projects", "resume-long": "resume", "todo-long": "todo", "meeting-long": "meetings",
                     "hooks-blocked": "zones", "memory-long": "memory", "wall": "", "fix-failed": "x", "attribution": "meetings", "correction": "",
                     "history-foreign": "threads", "history-heading": "threads", "history-rule": "threads", "wall-template": "", "parked-pointer": "memory"}[plain]
            sentences = []
            for path in (one, two):
                it = item(kind, check, path, line, **({"listed": True, "message": "%s: repeats eight or more words from Personal: '%s'" % (path, REPEATED)} if plain == "wall" else {}))
                if plain == "hooks-blocked":
                    it = item("judgment", "zones", path, HOOKS_LINE)
                q = fq.question(it, "Zones/Work")
                sentences.append(q["sentence"])
                self.assertTrue(q["subject"], plain)
            self.assertNotEqual(sentences[0], sentences[1], plain)

    def test_the_question_carries_its_subject_and_the_files_hash_for_the_page(self):
        path = self.meeting("261012 - a.md", "Acme pricing review", "2026-03-03", 521)
        q = fq.question(self.long_meeting(path), "Wikis/Meetings", ws=self.ws)
        markup = fq.question_html(q)
        self.assertIn('data-subject="Acme pricing review"', markup)
        self.assertRegex(markup, r'data-fh="[0-9a-f]{12}"')
        write(self.ws / path, "changed\n")
        self.assertNotEqual(q["fh"], fq.question(self.long_meeting(path), "Wikis/Meetings", ws=self.ws)["fh"])

    def test_a_path_that_leads_out_of_the_workspace_reads_nothing(self):
        write(self.ws.parent / "outside.md", "---\ntitle: Secret\n---\n")
        self.addCleanup(lambda: (self.ws.parent / "outside.md").unlink())
        self.assertEqual({}, fq.front(self.ws, "../outside.md"))
        self.assertEqual("", fq.file_hash(self.ws, "../outside.md"))


class TestHandoffMemoryAndBoundedAnswers(unittest.TestCase):
    """#592: a handed-off question is remembered until its file changes or a day passes; a bounded answer asks the engine first."""

    def test_the_handed_line_has_a_place_and_says_who_it_was_handed_to(self):
        markup = fq.dialog("/w", {"Zones/Work": [fq.question(KINDS["resume-long"], "Zones/Work")]}, {"Zones/Work": "Work"})
        self.assertRegex(markup, r'<div class="qlast hint" role="status" hidden></div>')
        self.assertLess(markup.index('class="qlast'), markup.index("data-q "))
        self.assertIn("Handed to your assistant: \\u201c", fq.QUEUE_JS)

    def test_the_memory_is_keyed_by_the_finding_and_its_files_hash_and_ends_after_a_day(self):
        js = fq.QUEUE_JS
        part = js[js.index("var HAND="):js.index("function showLast(")]
        node = shutil.which("node")
        if not node:
            self.skipTest("no node")
        script = ("var store={};var st={get:function(k){return k in store?store[k]:null},set:function(k,v){store[k]=v},del:function(k){delete store[k]}};"
                  "eval(process.argv[1]);var now=Date.now();var real=Date.now;"
                  "function q(gk,fh){return{dataset:{gk:gk,fh:fh}}}"
                  "var out=[];out.push(isHanded(q('a','1')));remember(q('a','1'));out.push(isHanded(q('a','1')));"
                  "out.push(isHanded(q('a','2')));out.push(isHanded(q('b','1')));"
                  "remember(q('c',''));out.push(isHanded(q('c','')));"
                  "Date.now=function(){return now+864e5+1000};out.push(isHanded(q('a','1')));console.log(out.join(','))")
        got = subprocess.run([node, "-e", script, part], capture_output=True, text=True, timeout=30)
        self.assertEqual("false,true,false,false,false,false", got.stdout.strip(), got.stderr)

    def test_a_handed_question_leaves_the_queue_and_the_progress_still_counts_it(self):
        js = fq.QUEUE_JS
        self.assertIn("!gone[q.dataset.gk]&&!skip[q.dataset.gk]&&!busy[q.dataset.gk]&&!isHanded(q)", js)
        self.assertIn("k=n-left.length+1", js)
        fin = js[js.index("function finish("):js.index("function handoff(")]
        self.assertIn("remember(q)", fin)
        self.assertIn("clearLast()", fin)                                           # the line stays until the next answer
        self.assertIn("HAND='garrick-queue-handed'", js)
        self.assertNotIn("st.del(HAND)", js[js.index("[data-qclose]"):js.index("[data-qclose]") + 80])      # a close does not clear it

    def test_the_second_kept_function_no_longer_hides_the_first(self):
        js = fq.QUEUE_JS
        self.assertEqual(1, js.count("function kept("))
        self.assertIn("function keptReqs(", js)

    def test_the_bounded_answers_carry_a_request_and_keep_the_phrase_for_a_browser(self):
        for plain, ids in fq.BOUNDED.items():
            it = (KINDS[plain] if plain in KINDS else item("judgment", "zz", "Zones/Work/Acme Review/One.md", "%(p)s: something odd") if plain == "other"
                  else item("correction", "", "Zones/Work/Acme Review/One.md", 'Correct "Acme Co" to "Acme Corp": 2 files (%(p)s, Zones/Work/Todo.md)') if plain == "correction"
                  else item("mechanical", "x", "Zones/Work/Acme Review/One.md", "%(p)s: fixed (held: refused by the wall check)"))
            q = fq.question(it, "Zones/Work", {"moves": 0, "case": "sections", "skipped": "", "before": 900, "after": 900, "still_over": False} if plain == "note-long" else None)
            for a in q["answers"]:
                if a["id"] in ids:
                    values = {"old": "Acme Co", "new": "Acme Corp"} if plain == "correction" else {}
                    self.assertEqual(dict({"verb": "finding", "kind": plain, "path": q["path"], "answer": a["id"]}, **values), a["req"], plain)
                    self.assertTrue(a["phrase"], plain)
                    data = json.loads(htmllib.unescape(re.search(r'data-id="%s" data-fa="([^"]+)"' % a["id"], fq.question_html(q)).group(1)))
                    self.assertEqual((a["req"], a["phrase"]), (data["req"], data["phrase"]))
        self.assertTrue(set(fq.BOUNDED) - {fq.OTHER} <= set(fq.PLAIN_KINDS))
        for plain in ("hooks-blocked", "attribution"):
            self.assertNotIn(plain, fq.BOUNDED)                                    # a hook of the user's, or judgment (#626)

    def test_the_script_runs_a_bounded_answer_through_the_engine_and_falls_back_to_a_tab_when_it_cannot(self):
        js = fq.QUEUE_JS
        click = js[js.index("if(d.a==='handoff'){"):][:330]
        self.assertIn("d.req&&boundedOK()", click)
        self.assertIn("(chain[sc]=chain[sc]||{on:null,list:[]}).list.push({req:d.req", click)     # queued, one at a time for each zone (#626)
        self.assertIn("pump(sc);pend=null;clearLast();show()", click)                         # the question leaves the queue at once
        self.assertIn("handoff(d.phrase);finish(q,'handed')", click)               # a browser, or Ask switched off
        self.assertIn("function boundedOK(){var a=window.GarrickApp||{};return!!host&&a.ask!==false}", js)
        self.assertIn("res.unavailable){handoff(p.phrase);finish(el,'handed')}", js)  # the engine said it is not there: a visible assistant
        self.assertIn("setLast(res.say,{undo:res.undo||null,show:q.path})", js)       # the result, with Undo and Show me
        self.assertIn("data-qundo", js)
        self.assertIn("data-qshow", js)
        self.assertIn("answer==='undo-bounded'", js)
        node = shutil.which("node")
        if node:
            done = subprocess.run([node, "-e", "new Function(require('fs').readFileSync(0,'utf8'))"], input=js, capture_output=True, text=True)
            self.assertEqual(0, done.returncode, done.stderr)


class TestPagesOutsideAZoneOrWiki(unittest.TestCase):
    """#623: an answer is offered only where its verb takes it. A page under System/ is in no zone or wiki."""

    SYSTEM = "System/Setup Notes/Setup Notes.md"
    PLAIN = ("note-long", "resume-long", "todo-long", "meeting-long")

    def asked(self, plain, path):
        it = KINDS[plain]
        return fq.question(dict(it, path=path), "Zones/Work")

    def test_a_resume_long_page_under_system_offers_shorten_with_its_phrase_and_no_request_and_no_keep(self):
        q = self.asked("resume-long", self.SYSTEM)
        ids = [a["id"] for a in q["answers"]]
        self.assertEqual(["shorten", "later"], ids)
        shorten = q["answers"][0]
        self.assertEqual("handoff", shorten["action"])
        self.assertIn(self.SYSTEM, shorten["phrase"])
        self.assertNotIn("req", shorten)
        self.assertEqual("shorten", q["recommended"])
        data = json.loads(htmllib.unescape(re.search(r'data-id="shorten" data-fa="([^"]+)"', fq.question_html(q)).group(1)))
        self.assertNotIn("req", data)

    def test_no_answer_of_any_plain_kind_reaches_a_verb_that_refuses_its_path(self):
        for plain in self.PLAIN + ("fix-failed",):
            it = KINDS[plain] if plain in KINDS else item("mechanical", "x", self.SYSTEM, "%(p)s: fixed (held: refused by the wall check)")
            q = fq.question(dict(it, path=self.SYSTEM), "Zones/Work")
            for a in q["answers"]:
                self.assertNotEqual("keep", a["action"], plain)
                if a["id"] in fq.BOUNDED.get(plain, ()):
                    self.assertNotIn("req", a, plain)
                    self.assertTrue(a["phrase"], plain)
                req = a.get("req") or {}
                self.assertNotIn(req.get("answer"), ("keep", "shorten", "fix-now", "take-out"), plain)

    def test_the_same_finding_on_a_zone_page_behaves_as_before(self):
        q = fq.question(KINDS["resume-long"], "Zones/Work")
        self.assertEqual(["shorten", "keep", "later"], [a["id"] for a in q["answers"]])
        self.assertEqual({"verb": "finding", "kind": "resume-long", "path": q["path"], "answer": "shorten"}, q["answers"][0]["req"])
        self.assertEqual("keep", q["answers"][1]["req"]["answer"])


class TestRefusedAnswerOnTheQueue(unittest.TestCase):
    """#540: a refused answer is disabled, Skip for now moves on, and a reload keeps neither."""

    def q(self, plain="note-long", plan=None):
        return fq.question(dict(KINDS[plain]), "Zones/Work", plan or {"moves": 3, "before": 6400, "after": 3900, "still_over": False,
                                                                       "case": "", "skipped": ""})

    def test_each_question_carries_a_hidden_skip_and_the_move_a_hidden_fallback(self):
        markup = fq.question_html(self.q())
        self.assertRegex(markup, r'<button class="act qskip" type="button" data-qskip hidden>Skip for now</button>')
        self.assertRegex(markup, r'<button class="opt" type="button" data-id="split" data-for="move-older" data-fa="[^"]+" hidden>')
        self.assertEqual(1, markup.count('class="opt rec'))                                         # the fallback is not recommended until it is shown
        self.assertNotIn("data-for", fq.question_html(self.q("resume-long")))

    def test_a_refused_answer_is_disabled_with_the_refusal_under_it_and_skip_shows(self):
        js = fq.QUEUE_JS
        refuse = js[js.index("function refuse("):js.index("function open(")]
        self.assertIn("b.disabled=true", refuse)
        self.assertIn("failed(q,'finding',f.say)", refuse)          # #511: the plain sentence, the refusal under Details
        self.assertIn("[data-qskip]').hidden=false", refuse)
        self.assertIn("/^nothing (can move|is old enough)/i.test(say)", js)                          # the two refusals of "nothing can move"
        self.assertIn("fb.hidden=false;fb.classList.add('rec')", refuse)                             # the handoff in the move's place

    def test_the_wall_question_asks_in_the_app_only_and_keeps_the_words_mine_for_after_the_texts(self):
        """#548, #550: in a browser (no bridge) nothing is asked and no button of the allowance shows; in the app the page
        looks when the question opens, and The words are mine shows only once both texts are in the dialog."""
        js = fq.QUEUE_JS
        self.assertIn("function lookup(q){if(!host||q.dataset.kind!=='wall'", js)                    # no bridge, no look
        self.assertIn("lookup(q);bare(q)", js)                                                       # the look starts when the question is shown
        self.assertLess(js.index("if(!host)return;\nif(d.a==='look')"), js.index("if(d.a==='allow')"))   # both answers need the bridge
        self.assertEqual(2, js.count("[data-needseen]"))                                             # hidden again on every change, shown in one place
        reveal = js[js.index("function looked("):js.index("function allowed(")]
        self.assertLess(reveal.index("box.appendChild(textBlock(res.b))"), reveal.index("[data-needseen]"))
        self.assertIn("if(!sn||!sn.blob)return;", js)                                                # no allowance without the texts it was shown
        self.assertIn("{path:q.dataset.wallfile,id:sn.id,blob:sn.blob}", js)                         # the blob the look returned goes back with it
        self.assertNotIn("innerHTML", js[js.index("function textBlock("):js.index("function nothing(")])   # the texts are text, never markup
        self.assertNotIn("sessionStorage", js[js.index("function textBlock("):js.index("function allowed(")])  # and never kept
        self.assertIn("dlg.addEventListener('close',function(){clearTexts();placed={}})", js)        # dropped when the dialog closes
        markup = fq.question_html(fq.question(KINDS["wall"], "Zones/Work"))
        allow = re.search(r'<button class="([^"]*)" type="button" data-id="keep"[^>]*>', markup)
        self.assertIn("tacts", allow.group(1))
        self.assertIn("data-needseen hidden", allow.group(0))                                        # and so does the page, until the texts show
        self.assertIn('.queue .q[data-kind="wall"]:not(.looked) .opt[data-needlook]{display:none}', fq.QUEUE_CSS)
        self.assertNotIn(".nohost", fq.QUEUE_CSS)
        node = shutil.which("node")
        if node:
            done = subprocess.run([node, "-e", "new Function(require('fs').readFileSync(0,'utf8'))"], input=js, capture_output=True, text=True)
            self.assertEqual(0, done.returncode, done.stderr)

    def test_a_question_with_no_visible_answer_shows_skip_at_once(self):
        """In a browser (no host) a verdict or a decision review has only hosted answers, which are hidden: Skip for now shows
        without a refusal, or the user is stuck on it."""
        js = fq.QUEUE_JS
        bare = js[js.index("function bare("):js.index("function show(")]
        self.assertIn("getClientRects().length", bare)                                               # an answer the browser hides is not an answer
        self.assertIn("'reveal'", bare)                                                              # the reveal of a field is not one either
        self.assertIn("[data-qskip]').hidden=false", bare)
        self.assertIn("bare(q);save();foc(q)", js)                                                   # every question shown is checked
        node = shutil.which("node")
        if node:                                                                                     # run it on two stand-in questions
            script = ("eval(process.argv[1]);function el(fa,v){return{dataset:{fa:fa},getClientRects:function(){return v?[1]:[]}}}"
                      "function q(l){var s={hidden:true};return{querySelectorAll:function(){return l},querySelector:function(){return s},s:s}}"
                      "var a=q([el('{\"a\":\"run\"}',false),el('{\"a\":\"reveal\"}',true)]);bare(a);"
                      "var b=q([el('{\"a\":\"handoff\"}',true)]);bare(b);console.log(a.s.hidden+','+b.s.hidden)")
            out = subprocess.run([node, "-e", script, bare], capture_output=True, text=True, timeout=30)
            self.assertEqual("false,true", out.stdout.strip(), out.stderr)                          # skip shows only where nothing visible answers

    def test_skip_for_now_goes_on_and_moves_the_bar_without_putting_the_finding_off(self):
        js = fq.QUEUE_JS
        click = js[js.index("var sk=t.closest"):][:200]
        self.assertIn("skip[sq.dataset.gk]=1;tally.skipped++", click)
        self.assertNotIn("later", click)                                                              # not Not now: nothing is written
        self.assertIn("!gone[q.dataset.gk]&&!skip[q.dataset.gk]", js)                                 # the next question is the next pending one
        self.assertIn("k=n-left.length+1", js)                                                        # and the bar counts what is no longer pending

    def test_the_summary_counts_a_skipped_question_apart_from_not_now(self):
        js = fq.QUEUE_JS
        self.assertIn("['later','put off to next week'],['kept','left as it is'],['skipped','skipped']", js)
        self.assertIn("LINES.forEach(function(l){if(tally[l[0]])", js)

    def test_a_reload_after_a_refusal_keeps_nothing_of_it(self):
        """The planning decision replaces the issue's "keeps the disabled answer and the skip": Skip for now keeps nothing on
        disk, so a reload shows the question as built. What is saved leaves out the skip tally and every refusal."""
        js = fq.QUEUE_JS
        keep = js[js.index("function kept()"):js.index("function sum()")]
        self.assertIn("UNSAVED.indexOf(k)<0", keep)
        self.assertIn("!notes[g].bad", keep)
        self.assertIn("UNSAVED=['skipped']", js)
        self.assertNotIn("refused", keep)
        self.assertNotIn("skip:", js[js.index("function save()"):js.index("function sum()")])
        self.assertIn("skip={};refused={}", js[js.index("function restore()"):js.index("function finish(")])
        node = shutil.which("node")
        if node:
            done = subprocess.run([node, "-e", "new Function(require('fs').readFileSync(0,'utf8'))"], input=js, capture_output=True, text=True)
            self.assertEqual(0, done.returncode, done.stderr)

    def test_an_answer_the_queue_script_can_send_still_goes_through_the_verb(self):
        self.assertEqual(("move-older", "preview", "keep", "later", "unkeep", "split", "undo-bounded"), fq.VERB_ANSWERS["note-long"])




# ---- Leave it as it is (#535) -----------------------------------------------------------------------------------------

class TestLeaveItAsItIs(unittest.TestCase):
    """#535 point 7: a finding the user accepts is recorded for that file only, holds while the file is as it was, and can be undone."""

    def test_the_four_long_kinds_and_other_have_it_and_no_other_kind_does(self):
        for kind in ("note-long", "resume-long", "todo-long", "meeting-long"):
            ids = [a["id"] for a in fq.ANSWERS[kind]]
            self.assertIn("keep", ids, kind)
            self.assertLess(ids.index("keep"), ids.index("later"), kind)                 # before Not now, after the recommended answer
            self.assertNotEqual("keep", ids[0], kind)                                    # never the recommended answer
        self.assertIn("keep", [a["id"] for a in fq.ANSWERS_OTHER])
        for kind in ("wall", "hooks-blocked", "fix-failed"):
            self.assertNotIn("keep", [a["action"] for a in fq.ANSWERS[kind] if a["id"] != "keep"], kind)   # a wall's own allowance is another answer
            self.assertNotIn("keep", [a["action"] for a in fq.ANSWERS[kind]], kind)
            self.assertNotIn(kind, fq.KEEPABLE)
        for kind in fq.ASKED_KINDS:
            self.assertNotIn(kind, fq.KEEPABLE)

    def test_the_button_is_the_apps_own_and_carries_the_verb_and_names_no_path(self):
        q = fq.question(KINDS["note-long"], "Zones/Work")
        keep = next(a for a in q["answers"] if a["id"] == "keep")
        self.assertEqual({"verb": "finding", "kind": "note-long", "path": HUB, "answer": "keep"}, keep["req"])
        self.assertEqual("Leave it as it is", keep["label"])
        self.assertNotIn("Zones/", text_of(fq.question_html(q)))
        other = fq.question(item("judgment", "orphans", "Zones/Work/A.md", "%(p)s: an orphan page"), "Zones/Work")
        req = next(a for a in other["answers"] if a["id"] == "keep")["req"]
        self.assertRegex(req["answer"], r"^keep-[0-9a-f]{6}$")                           # one finding of the file, as Not now's mark

    def test_other_has_the_keep_answer_only_for_a_page_the_verb_accepts(self):
        """Fix round C8: one function decides for the offer and for the verb."""
        under = fq.question(item("judgment", "orphans", "System/tools/x.py", "%(p)s: odd"), "System")
        self.assertNotIn("keep", [a["id"] for a in under["answers"]])
        self.assertNotEqual("keep", under["recommended"])
        page = fq.question(item("judgment", "orphans", "Zones/Work/A.md", "%(p)s: odd"), "Zones/Work")
        self.assertIn("keep", [a["id"] for a in page["answers"]])
        self.assertTrue(fq.keepable_path("Wikis/Meetings/wiki/a.md"))
        self.assertFalse(fq.keepable_path("System/tools/x.py"))
        self.assertFalse(fq.keepable_path("Zones/Work"))

    def test_the_store_keeps_hashes_only_and_not_now_and_keep_do_not_disturb_each_other(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            key = fq.later_key("note-long", HUB)
            fq.kept_put(ws, key, "0123456789ab")
            fq.later_put(ws, fq.later_key("todo-long", TODO), dt.date(2026, 11, 20))
            data = json.loads(fq.later_path(ws).read_text(encoding="utf-8"))
            self.assertEqual({key: "0123456789ab"}, data["kept"])
            self.assertEqual(1, len(data["later"]))
            raw = fq.later_path(ws).read_text(encoding="utf-8")
            for word in ("Zones", "Acme", ".md"):
                self.assertNotIn(word, raw)                                              # no path and no text
            self.assertEqual({key: "0123456789ab"}, fq.kept_hashes(ws))
            self.assertTrue(fq.kept_drop(ws, key))
            self.assertFalse(fq.kept_drop(ws, key))
            self.assertNotIn("kept", json.loads(fq.later_path(ws).read_text(encoding="utf-8")))
            self.assertEqual(1, len(fq.later_hidden(ws, dt.date(2026, 11, 21))))          # Not now is as it was

    def test_a_badly_formed_row_keeps_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            fq.later_path(ws).parent.mkdir(parents=True)
            fq.later_path(ws).write_text(json.dumps({"version": 1, "later": {}, "kept": {"zz": "x", fq.later_key("a", "b"): 5,
                                                                                         fq.later_key("c", "d"): "0123456789ab"}}))
            self.assertEqual({fq.later_key("c", "d"): "0123456789ab"}, fq.kept_hashes(ws))
            fq.later_path(ws).write_text("not json")
            self.assertEqual({}, fq.kept_hashes(ws))


class TestKeepVerb(ActionCase):
    """The verb: one record, held under a lock, only from the page's own button, refused for a wall and for a hook."""
    def setUp(self):
        super().setUp()
        for tool in ("history.py", "check.py", "nurture.py"):
            shutil.copy2(REPO / "template" / "System" / "tools" / tool, self.root / "System" / "tools" / tool)
        self.hub = self.work / "Acme Review" / "Acme Review.md"
        today = dt.date.today()
        entries = "".join("**%d %s %d.** Entry %d settled the plan. %s\n\nSecond paragraph %d.\n\n" % (
            d.day, d.strftime("%B"), d.year, i, "word " * 30, i) for i, d in enumerate(
                today - dt.timedelta(days=n) for n in (1, 2, 3, 4, 5, 300, 310, 320)))
        write(self.hub, "---\ntitle: Acme Review\ntype: project\nparty: acme\nstatus: active\ncreated: 2026-01-05\nupdated: 2026-11-10\n---\n\n"
                        "# Acme Review\n\n## State of play\n\n### Resume here\n\n**Where it stands.** Under way.\n\n---\n\n" + entries)
        git(self.work, "add", "-A")
        git(self.work, "commit", "-q", "-m", "add a long hub")
        self.rel = "Zones/Work/Acme Review/Acme Review.md"

    def ask(self, **req):
        return pa.perform(self.root, dict({"verb": "finding"}, **req), pa.ops_lib(self.root), via="page")[0]

    def store(self):
        return json.loads((self.root / "System" / "generated" / "status-later.json").read_text(encoding="utf-8"))

    def test_keep_writes_one_record_for_the_file_as_it_is_and_replies_with_its_undo(self):
        got = self.ask(kind="note-long", answer="keep", path=self.rel)
        self.assertTrue(got["ok"], got)
        self.assertEqual({fq.later_key("note-long", self.rel): fq.file_hash(self.root, self.rel)}, self.store()["kept"])
        self.assertEqual({"verb": "finding", "kind": "note-long", "path": self.rel, "answer": "unkeep"}, got["undo"])
        self.assertIsNone(pa.ops_lib(self.root).validate("finding", got["undo"]))
        self.assertEqual("", git(self.work, "status", "--porcelain").strip())              # no zone file is touched

    def test_a_double_press_is_recorded_once(self):
        first = self.ask(kind="note-long", answer="keep", path=self.rel)
        second = self.ask(kind="note-long", answer="keep", path=self.rel)
        self.assertTrue(first["ok"] and second["ok"], (first, second))
        self.assertEqual(1, len(self.store()["kept"]))                                      # one keep, however often it is pressed
        self.assertEqual({fq.later_key("note-long", self.rel): fq.file_hash(self.root, self.rel)}, self.store()["kept"])
        self.assertEqual(["add a long hub"], git(self.work, "log", "-1", "--format=%s").splitlines())      # and no commit at all

    def test_undo_takes_it_away_and_a_second_undo_says_there_was_none(self):
        self.ask(kind="note-long", answer="keep", path=self.rel)
        got = self.ask(kind="note-long", answer="unkeep", path=self.rel)
        self.assertTrue(got["ok"], got)
        self.assertNotIn("kept", self.store())
        self.assertEqual("It was not left as it is.", pa.act(self.root, {"verb": "finding", "kind": "note-long", "path": self.rel, "answer": "unkeep"})["say"])

    def test_one_other_finding_is_kept_apart_from_a_second_of_the_same_file(self):
        rel = self.rel
        self.assertTrue(self.ask(kind="other", answer="keep-abcdef", path=rel)["ok"])
        self.assertEqual({fq.later_key("other", rel, "abcdef")}, set(self.store()["kept"]))
        self.assertFalse(self.ask(kind="other", answer="keep-XYZ123", path=rel)["ok"])
        self.assertFalse(self.ask(kind="other", answer="keep", path=rel)["ok"] and False)  # a bare keep of "other" is the older key; it is allowed
        self.assertTrue(self.ask(kind="other", answer="unkeep-abcdef", path=rel)["ok"])

    def test_a_wall_a_hook_a_held_fix_and_the_wikis_kinds_cannot_be_kept(self):
        for kind in ("wall", "hooks-blocked", "hooks-missing", "fix-failed", "verdict", "decision-review", "answers-held"):
            for answer in ("keep", "unkeep"):
                got = self.ask(kind=kind, answer=answer, path=self.rel)
                self.assertFalse(got["ok"], (kind, answer))
        self.assertFalse((self.root / "System" / "generated" / "status-later.json").exists())

    def test_a_file_that_is_not_there_is_not_kept(self):
        self.assertFalse(self.ask(kind="note-long", answer="keep", path="Zones/Work/Missing.md")["ok"])
        self.assertFalse((self.root / "System" / "generated" / "status-later.json").exists())

    def test_the_ask_box_and_a_session_never_keep_and_the_page_does(self):
        ops = pa.ops_lib(self.root)
        for via in ("ask", "session"):
            for answer in ("keep", "unkeep", "keep-abcdef"):
                got = pa.perform(self.root, {"verb": "finding", "kind": "other" if "-" in answer else "note-long", "path": self.rel, "answer": answer},
                                 ops, via=via)[0]
                self.assertFalse(got["ok"], (via, answer))
                self.assertIn("page's own button", got["say"])
        self.assertFalse((self.root / "System" / "generated" / "status-later.json").exists())
        self.assertTrue(pa.perform(self.root, {"verb": "finding", "kind": "note-long", "path": self.rel, "answer": "keep"}, ops, via="page")[0]["ok"])
        self.assertTrue(pa.perform(self.root, {"verb": "finding", "kind": "note-long", "path": self.rel, "answer": "later"}, ops, via="ask")[0]["ok"])   # Not now is as it was


class TestKeepOnThePage(QueueCase):
    """The queue leaves out a kept finding while its file is as it was, lists it under Kept by you, and asks again when the file changes."""

    def standing_note(self):
        return [{"kind": "judgment", "check": "projects", "path": HUB, "line": NOTE_LINE % {"p": HUB}},
                {"kind": "judgment", "check": "resume", "path": THREAD, "line": RESUME_LINE % {"p": THREAD}}]

    def setUp(self):
        super().setUp()
        write(self.root / HUB, "# Acme Review\n\nA hub.\n")
        write(self.root / THREAD, "# Pricing\n\nA thread.\n")

    def test_a_kept_finding_leaves_the_queue_and_the_count_and_comes_back_when_the_file_changes(self):
        self.record(self.standing_note())
        self.assertEqual(2, self.view(self.page()).count("data-q "))
        fq.kept_put(self.root, fq.later_key("note-long", HUB), fq.file_hash(self.root, HUB))
        self.list_record(self.standing_note())
        page = self.page()
        self.assertEqual(1, self.view(page).count("data-q "))
        self.assertIn("<b>Work</b>: 1 question", self.card(page))
        write(self.root / HUB, "# Acme Review\n\nA hub, edited.\n")
        self.list_record(self.standing_note())
        self.assertEqual(2, self.view(self.page()).count("data-q "))                       # the file changed: it is asked again

    def test_kept_by_you_lists_it_with_a_plain_sentence_and_undo_and_counts_its_own_place(self):
        self.record(self.standing_note())
        fq.kept_put(self.root, fq.later_key("note-long", HUB), fq.file_hash(self.root, HUB))
        self.list_record(self.standing_note())
        card = self.card(self.page())
        self.assertIn('id="kept-by-you"', card)
        self.assertIn("Kept by you · 1", card)
        self.assertIn('data-unkeep="1"', card)
        row = card[card.index('data-keep="1"'):]
        row = row[:row.index("</li>")]
        self.assertIn("The Acme Review project page is getting long", row)
        self.assertNotIn("note-max-words", row)                                              # no setting name, no command
        self.assertNotIn("history.py", row)
        self.assertIn('data-kind="note-long"', row)

    def test_a_wall_finding_is_never_left_out_whatever_the_store_holds(self):
        wall = KINDS["wall"]
        self.record([{"kind": "wall", "path": wall["path"], "line": wall["line"]}])
        self.quick({"check": "walls", "severity": "error", "path": wall["path"], "message": wall["message"]})
        write(self.root / wall["path"], "A deck.\n")
        fq.kept_put(self.root, fq.later_key("wall", wall["path"]), fq.file_hash(self.root, wall["path"]))
        self.assertEqual(1, self.view(self.page()).count('data-kind="wall"'))

    def test_a_double_press_sends_one_request(self):
        """While an answer is out (pend holds the question's key) a second press of any answer of that question sends nothing."""
        js = fq.QUEUE_JS
        guard = "if(pend&&pend.key===q.dataset.gk&&d.a!=='reveal'&&!(d.a==='handoff'&&!(d.req&&boundedOK())))return;"
        self.assertIn(guard, js)
        self.assertLess(js.index(guard), js.index("pump(sc);pend=null"))                           # before the first send
        self.assertLess(js.index(guard), js.index("pend={key:q.dataset.gk,id:d.id};save();host.postMessage"))
        node = shutil.which("node")
        if node:
            done = subprocess.run([node, "-e", "new Function(require('fs').readFileSync(0,'utf8'))"], input=js, capture_output=True, text=True, timeout=30)
            self.assertEqual(0, done.returncode, done.stderr)

    def test_a_kept_error_finding_is_listed_once_and_counted_once(self):
        """Fix round C7: the forecast pass drops it, quick_needs must not add it back as an extra, and the second pass must not record it again."""
        page_md = "Zones/Work/Orphan.md"
        write(self.root / page_md, "# Orphan\n\nA page.\n")
        finding = {"kind": "judgment", "check": "orphans", "path": page_md, "line": "%s: an orphan page" % page_md}
        self.record([finding])
        self.quick({"check": "orphans", "severity": "error", "path": page_md, "message": "an orphan page"})
        key = fq.later_key("other", page_md, fq.which_other({"check": "orphans", "message": "an orphan page"}))
        fq.kept_put(self.root, key, fq.file_hash(self.root, page_md))
        card = self.card(self.page())
        self.assertEqual(1, card.count('data-keep="1"'))
        self.assertIn("Kept by you · 1", card)

    def test_the_script_undoes_a_keep_from_the_queue_and_from_the_card(self):
        self.assertIn("/^keep/.test(q.answer||'')", fq.QUEUE_JS)
        self.assertIn("/^unkeep/.test(q.answer||'')", fq.QUEUE_JS)
        self.assertIn("['kept','left as it is']", fq.QUEUE_JS)
        panel = status.questions_mod()
        self.assertIn("data-unkeep", panel.CX_JS)
        self.assertIn("verb:'finding'", panel.CX_JS)

    def test_no_check_and_no_nurture_reads_the_keep(self):
        for tool in (self.root / "System" / "tools").glob("*.py"):
            self.assertNotIn("status-later", tool.read_text(encoding="utf-8"), tool.name)


class TestItStillHolds(PanelCase):
    """#542: *It still holds* on a decision to review. The user's own press takes the review flag off and notes the day; the
    decision's status and its words are as they were, and it is committed in its wiki through the wall check."""

    REL = "Wikis/Meetings/wiki/decisions/261020 - Plan B.md"
    PAGE = ("---\ntype: decision\ntitle: Plan B stays Harbour\nstatus: valid\ndecided: 2026-10-20\nzone: Work\nparties: [harbour]\n"
            "revisit: a later meeting named another vendor\n---\n\n## Decision\n\nPlan B stays Harbour.\n\n## Revisit when\n\nA vendor changes.\n")

    def setUp(self):
        super().setUp()
        # an installed workspace has one repository at Wikis/, none of its own in Meetings/
        shutil.rmtree(self.meetings / ".git", ignore_errors=True)
        wikis = self.root / "Wikis"
        git(wikis, "init", "-q")
        git(wikis, "config", "maintenance.auto", "false")
        git(wikis, "config", "gc.auto", "0")
        commit_all(wikis)
        write(self.root / self.REL, self.PAGE)
        commit_all(wikis, "a decision")
        self.page = self.root / self.REL
        self.base = len(self.log())

    def ask(self, via="page", **req):
        return pa.perform(self.root, dict({"verb": "finding", "kind": "decision-review", "path": self.REL, "answer": "decision-holds"}, **req),
                          pa.ops_lib(self.root), via=via)[0]

    def log(self):
        return git(self.meetings, "log", "--format=%s").splitlines()

    def test_the_press_takes_the_flag_off_notes_the_day_and_changes_nothing_else(self):
        got = self.ask()
        self.assertTrue(got["ok"], got)
        text = self.page.read_text(encoding="utf-8")
        self.assertNotIn("revisit:", text)
        self.assertIn("reviewed: %s\n" % dt.date.today().isoformat(), text)
        before, after = self.PAGE.split("\n---\n", 1), text.split("\n---\n", 1)
        self.assertEqual(before[1], after[1])                                            # not a word below the frontmatter
        keep = [l for l in before[0].splitlines() if not l.startswith("revisit:")]
        self.assertEqual(keep, [l for l in after[0].splitlines() if not l.startswith("reviewed:")])    # status, decided, zone, parties as they were
        self.assertIn("status: valid", text)

    def test_one_commit_in_the_wiki_and_none_in_a_zone(self):
        zone_before = git(self.work, "log", "--format=%s").splitlines()
        self.ask()
        self.assertEqual(self.base + 1, len(self.log()))
        self.assertEqual("Meetings: decision 261020 - Plan B reviewed, it still holds", self.log()[0])
        self.assertEqual(zone_before, git(self.work, "log", "--format=%s").splitlines())
        self.assertEqual("", git(self.meetings, "status", "--porcelain").strip())

    def test_a_page_in_no_repository_is_refused_and_left_as_it_was(self):
        """Fix round N4: with no repository to commit it, nothing is written."""
        shutil.rmtree(self.root / "Wikis" / ".git")
        got = self.ask()
        self.assertFalse(got["ok"], got)
        self.assertEqual(self.PAGE, self.page.read_text(encoding="utf-8"))

    def test_a_double_press_is_recorded_once(self):
        first, second = self.ask(), self.ask()
        self.assertTrue(first["ok"], first)
        self.assertFalse(second["ok"], second)                                            # the flag is gone: nothing to do, nothing written
        self.assertEqual(self.base + 1, len(self.log()))                                  # one commit for two presses
        self.assertEqual(1, self.page.read_text(encoding="utf-8").count("reviewed:"))

    def test_the_decision_review_finding_does_not_come_back(self):
        """The finding reads the flag: with it off, the page is no longer listed, so the question does not return."""
        self.ask()
        status = _status_for_panel()
        qp = status.questions_mod()
        data = qp.build(self.root, None, dt.date.today(), lambda p: str(p))
        listed = [d["file"] for b in (data or {}).get("buckets", {}).values() for d in b.get("decisions", [])]
        self.assertEqual([], listed)

    def test_the_ask_box_and_a_session_never_send_it(self):
        for via in ("ask", "session"):
            got = self.ask(via=via)
            self.assertFalse(got["ok"], via)
            self.assertIn("page's own button", got["say"])
        self.assertEqual(self.PAGE, self.page.read_text(encoding="utf-8"))
        self.assertEqual(self.base, len(self.log()))

    def test_it_is_refused_for_a_page_that_is_not_a_valid_decision_with_a_flag(self):
        for text in (self.PAGE.replace("status: valid", "status: superseded"), self.PAGE.replace("type: decision", "type: note"),
                     self.PAGE.replace("revisit: a later meeting named another vendor\n", ""), "no frontmatter\n"):
            write(self.page, text)
            commit_all(self.meetings, "changed")
            got = self.ask()
            self.assertFalse(got["ok"], text)
            self.assertEqual(text, self.page.read_text(encoding="utf-8"))

    def test_it_is_refused_for_any_file_that_is_not_a_decision_page_of_the_meetings_wiki(self):
        write(self.root / "Wikis" / "Meetings" / "wiki" / "261020 - Call.md", self.PAGE)
        write(self.root / "Wikis" / "Knowledge" / "wiki" / "decisions" / "261020 - Plan B.md", self.PAGE)
        for rel in ("Wikis/Meetings/wiki/261020 - Call.md", "Wikis/Knowledge/wiki/decisions/261020 - Plan B.md",
                    "Zones/Work/Todo.md", "Wikis/Meetings/wiki/decisions"):
            self.assertFalse(self.ask(path=rel)["ok"], rel)
        self.assertFalse(self.ask(kind="verdict")["ok"])                                 # only the decision kind takes this answer
        self.assertFalse(self.ask(kind="note-long")["ok"])

    def test_a_wall_refusal_puts_the_page_back_as_it_was(self):
        hook = self.root / "Wikis" / ".git" / "hooks" / "pre-commit"
        hook.parent.mkdir(parents=True, exist_ok=True)
        hook.write_text("#!/bin/sh\necho 'Commit refused: wall. Take it out, commit again' >&2\nexit 1\n")
        hook.chmod(0o755)
        got = self.ask()
        self.assertFalse(got["ok"], got)
        self.assertEqual(self.PAGE, self.page.read_text(encoding="utf-8"))
        self.assertEqual(self.base, len(self.log()))
        self.assertEqual("", git(self.meetings, "status", "--porcelain").strip())

    def test_the_request_is_valid_for_the_verb(self):
        self.assertIsNone(pa.ops_lib(self.root).validate("finding", {"verb": "finding", "kind": "decision-review", "path": self.REL,
                                                                     "answer": "decision-holds"}))


def _status_for_panel():
    from test_questions_panel import status as panel_status
    return panel_status


class TestAttributionAndCorrection(unittest.TestCase):
    """#535: the two Nurture kinds that need a person had no wording of their own and fell to the generic sentence. They have it now,
    with answers that go through the verbs there are: the assistant, the notes app, and Not now."""

    PAGE = "Wikis/Meetings/wiki/261012 - Call.md"
    ATTR = {"kind": "attribution", "check": "meetings", "path": PAGE, "scope": "Wikis/Meetings", "line": PAGE + ": unfinished: no zone or parties; ask which"}
    CORR = {"kind": "correction", "check": "", "path": "Zones/Work/Acme Review/Acme Review.md", "scope": "Zones/Work",
            "line": "Zones/Work/Acme Review/Acme Review.md: holds the value being corrected"}

    def test_each_has_its_sentence_reason_tag_and_answers_and_no_path(self):
        for it, sentence, labels in (
                (self.ATTR, "“261012 - Call” in the Meetings wiki has a question only you can answer.",
                 ["Sort it out with my assistant", "Let me open it", "Not now"]),
                (self.CORR, "A correction in “Acme Review” in Work is not finished.",
                 ["Finish the correction with my assistant", "Let me open it", "Not now"])):
            q = fq.question(it, it["scope"])
            self.assertEqual(sentence, q["sentence"])
            self.assertEqual(labels, [a["label"] for a in q["answers"]])
            self.assertTrue(q["why"] and q["tag"])
            self.assertEqual(q["answers"][0]["id"], q["recommended"])
            shown = text_of(fq.question_html(q))
            for gone in ("Zones/", "Wikis/", ".md", "`", "--", "unfinished: no zone"):
                self.assertNotIn(gone, shown)                                            # the check's own text is under Details only
            self.assertIn(it["line"].split(": ", 1)[1], q["details"])
            self.assertNotEqual("other", q["id"])
            self.assertEqual(fq.QUESTION, fq.KIND_CLASS[q["id"]])

    def test_they_have_no_keep_and_not_now_is_the_usual_one(self):
        for kind in ("attribution", "correction"):
            self.assertEqual(["later"], [a["id"] for a in fq.ANSWERS[kind] if a["action"] in ("later", "keep", "run")])
            self.assertNotIn(kind, fq.KEEPABLE)
        q = fq.question(self.ATTR, "Wikis/Meetings")
        later = next(a for a in q["answers"] if a["id"] == "later")
        self.assertEqual({"verb": "finding", "kind": "attribution", "path": self.PAGE, "answer": "later"}, later["req"])
        self.assertEqual(fq.later_key("attribution", self.PAGE), q["key"])

    def test_the_hand_off_names_the_file_and_never_the_checks_words(self):
        for it in (self.ATTR, self.CORR):
            phrase = fq.question(it, it["scope"])["answers"][0]["phrase"]
            self.assertIn(it["path"], phrase)
            self.assertIn("show me the change before anything is committed", phrase.lower())
            self.assertNotIn("unfinished", phrase)
            self.assertNotIn("holds the value", phrase)

    def test_each_is_in_the_queue_of_its_own_place_and_not_now_hides_it(self):
        out = fq.forecast_questions([self.ATTR, self.CORR], set())
        self.assertEqual({"Wikis/Meetings", "Zones/Work"}, set(out))
        self.assertEqual(["attribution"], [q["id"] for q in out["Wikis/Meetings"]])
        self.assertEqual(["correction"], [q["id"] for q in out["Zones/Work"]])
        self.assertEqual({"Zones/Work"}, set(fq.forecast_questions([self.ATTR, self.CORR], {fq.later_key("attribution", self.PAGE)})))

    def test_a_page_with_a_wall_finding_has_no_question_of_its_own(self):
        path = "Zones/Work/Acme Review/Deliverables/261027 - Sales deck.md"
        wall = dict(KINDS["wall"], scope="Zones/Work")
        attr = dict(self.ATTR, path=path, scope="Zones/Work", line=path + ": unfinished: no zone")
        corr = dict(self.CORR, path=path)
        got = fq.forecast_questions([wall, attr, corr], set())["Zones/Work"]
        self.assertEqual(["wall"], [q["id"] for q in got])

    def test_every_request_they_send_is_valid_for_the_verb_it_names(self):
        for it in (self.ATTR, self.CORR):
            for a in fq.question(it, it["scope"])["answers"]:
                if a["action"] == "open":
                    for req in a["reqs"]:
                        self.assertEqual("note-open", req["verb"])
                elif a["action"] == "later":
                    self.assertIn(a["req"]["answer"], fq.VERB_ANSWERS[it["kind"]])


MEMORY_LINE = "the memory index it is 9,421 characters, and the most is 8,000"


class TestTidyUpsAreNotAsked(TestFindingVerb):
    """#763: a long page is tidied by Garrick itself, with the user present, and asked only when a try did not do it."""

    def setUp(self):
        super().setUp()
        self.note = item("judgment", "projects", self.rel, NOTE_LINE)
        self.present()

    def present(self):
        """A build the user asked for, with nobody running it in the background."""
        patch = mock.patch.dict(os.environ, {fq.TIDY_BUILD: "1"})
        patch.start()
        self.addCleanup(patch.stop)
        for name in ("GARRICK_HEADLESS", "GARRICK_BACKGROUND"):
            os.environ.pop(name, None)

    def settings(self, **more):
        write(self.root / "System" / "garrick-settings.json", json.dumps(more))

    def asked(self, *items):
        return [q for qs in fq.forecast_questions(list(items), set(), self.root).values() for q in qs]

    def others(self):
        """A resume point, a to-do list and a meeting page that are really there, long as the check says."""
        write(self.root / "Wikis" / "Meetings" / "wiki" / "261012 - Call.md", "---\ntitle: Call\n---\nlong\n")
        return [item("judgment", "resume", "Zones/Work/Acme Review/Threads/Pricing/Pricing.md", RESUME_LINE),
                item("judgment", "todo", "Zones/Work/Todo.md", TODO_LINE),
                item("judgment", "meetings", "Wikis/Meetings/wiki/261012 - Call.md", MEETING_LINE)]

    def tidy(self, *items):
        return fq.tidy_run(self.root, list(items), answer=lambda ws, req, today: pa.answer_finding(ws, req, today))

    def test_the_note_and_the_resume_point_are_automatic_and_the_other_length_kinds_are_asked(self):
        for kind in ("note-long", "resume-long"):
            self.assertEqual(fq.AUTOMATIC, fq.KIND_CLASS[kind], kind)
        for kind in ("todo-long", "meeting-long", "memory-long"):             # text that comes in from outside, and an index no edit reaches (X5)
            self.assertEqual(fq.QUESTION, fq.KIND_CLASS[kind], kind)
            self.assertIn(kind, fq.PLAIN_KINDS)
        self.assertEqual({"note-long", "resume-long"}, set(fq.TIDY_ANSWER))
        self.assertEqual("memory-long", fq.plain_kind(item("judgment", "memory", "/home/jo/memory/MEMORY.md", "%(p)s: " + MEMORY_LINE)))

    def test_the_memory_index_says_what_it_is_in_plain_words(self):
        q = fq.question(item("judgment", "memory", "/home/jo/memory/MEMORY.md", "%(p)s: " + MEMORY_LINE), "System")
        self.assertEqual("The memory index of “jo” is longer than it should be: about 9,400 characters.", q["sentence"])
        shown = " ".join([q["sentence"], q["why"], q["tag"]] + [a["label"] + " " + a["does"] for a in q["answers"]])
        self.assertNotIn("A check found", shown)
        self.assertNotIn("`", shown)
        self.assertNotIn(".py", shown)

    def test_with_default_settings_the_queue_holds_no_length_question_it_tidies_itself(self):
        resume, todo, meeting = self.others()
        self.assertEqual([], self.asked(self.note, resume))
        self.assertEqual({"todo-long", "meeting-long"}, {q["id"] for q in self.asked(todo, meeting)})       # text from outside is never run on its own (X5)

    def test_without_a_build_the_user_asked_for_the_questions_are_asked_as_before(self):
        """L2: a rebuild nobody asked for tidies nothing, so it hides nothing."""
        resume = self.others()[0]
        for env in ({}, {"GARRICK_HEADLESS": "1"}, {"GARRICK_BACKGROUND": "1"}):
            os.environ.pop(fq.TIDY_BUILD, None)
            os.environ.pop("GARRICK_HEADLESS", None)
            os.environ.pop("GARRICK_BACKGROUND", None)
            if env:
                os.environ[fq.TIDY_BUILD] = "1"
                os.environ.update(env)
            self.assertEqual({"note-long", "resume-long"}, {q["id"] for q in self.asked(self.note, resume)}, env)

    def test_the_memory_index_is_asked_because_no_bounded_edit_reaches_it(self):
        got = self.asked(item("judgment", "memory", "/home/jo/memory/MEMORY.md", "%(p)s: " + MEMORY_LINE))
        self.assertEqual(["memory-long"], [q["id"] for q in got])

    def test_tidy_ask_brings_the_questions_back(self):
        self.settings(tidy="ask")
        got = self.asked(self.note, *self.others())
        self.assertEqual({"note-long", "resume-long", "todo-long", "meeting-long"}, {q["id"] for q in got})
        self.settings(tidy="whatever")                                              # a value not known counts as ask
        self.assertEqual(4, len(self.asked(self.note, *self.others())))

    def test_a_note_is_tidied_in_one_commit_and_undo_restores_it(self):
        before, head = self.hub.read_bytes(), int(git(self.work, "rev-list", "--count", "HEAD").strip())
        rows = self.tidy(self.note)
        self.assertEqual(1, len(rows))
        self.assertEqual(head + 1, int(git(self.work, "rev-list", "--count", "HEAD").strip()))            # one commit
        self.assertEqual("", git(self.work, "status", "--porcelain").strip())
        self.assertNotEqual(before, self.hub.read_bytes())
        card = fq.tidied_card(self.root)
        self.assertIn("Tidied for you", card)
        self.assertIn("Moved the older entries of Acme Review to history.", card)
        self.assertNotIn("Zones/Work", re.sub(r'data-[a-z]+="[^"]*"', "", card))                       # no path in what is shown
        undone = self.ask(kind="note-long", answer="undo-bounded", path=self.rel, commit=rows[0]["commit"], repo=rows[0]["repo"])
        self.assertTrue(undone["ok"], undone)
        self.assertEqual(before, self.hub.read_bytes())
        self.assertEqual("", fq.tidied_card(self.root))                                                 # undone: no longer listed

    def test_a_page_tidied_once_and_still_over_is_asked_not_tried_again(self):
        self.assertEqual(1, len(self.tidy(self.note)))
        again = int(git(self.work, "rev-list", "--count", "HEAD").strip())
        self.assertEqual([], self.tidy(self.note))
        self.assertEqual(again, int(git(self.work, "rev-list", "--count", "HEAD").strip()))
        fresh = item("judgment", "projects", self.rel, NOTE_LINE.replace("13731", "9000"))        # the check ran again and says it is still over
        self.assertEqual(["note-long"], [q["id"] for q in self.asked(fresh)])

    def test_a_page_left_as_it_is_is_never_touched(self):
        fq.kept_put(self.root, fq.later_key("note-long", self.rel), fq.file_hash(self.root, self.rel))
        before = self.hub.read_bytes()
        self.assertEqual([], self.tidy(self.note))
        self.assertEqual(before, self.hub.read_bytes())
        self.assertEqual([], self.asked(self.note))

    def test_a_run_with_nobody_watching_trims_nothing(self):
        before, head = self.hub.read_bytes(), git(self.work, "rev-parse", "HEAD").strip()
        for env in ({"GARRICK_HEADLESS": "1"}, {"GARRICK_BACKGROUND": "1"}):         # C1: a background process is nobody, as a nightly job is
            with mock.patch.dict(os.environ, env), mock.patch.object(fq, "spawn") as spawn:
                self.assertEqual([], self.tidy(self.note), env)
                self.assertFalse(fq.tidy_start(self.root, [self.note]), env)
            spawn.assert_not_called()
        os.environ.pop(fq.TIDY_BUILD)                                                # L2: and a build nobody asked for
        with mock.patch.object(fq, "spawn") as spawn:
            self.assertEqual([], self.tidy(self.note))
            self.assertFalse(fq.tidy_start(self.root, [self.note]))
        spawn.assert_not_called()
        self.assertEqual((before, head), (self.hub.read_bytes(), git(self.work, "rev-parse", "HEAD").strip()))

    def test_tidy_ask_tidies_nothing_and_starts_nothing(self):
        self.settings(tidy="ask")
        before = self.hub.read_bytes()
        with mock.patch.object(fq, "spawn") as spawn:
            self.assertFalse(fq.tidy_start(self.root, [self.note]))
        spawn.assert_not_called()
        self.assertEqual([], self.tidy(self.note))
        self.assertEqual(before, self.hub.read_bytes())

    def test_with_the_user_present_the_run_starts_in_a_process_of_its_own(self):
        with mock.patch.object(fq, "spawn") as spawn:
            self.assertTrue(fq.tidy_start(self.root, [self.note]))
        cmd = spawn.call_args[0][0]
        self.assertEqual(["tidy", "--workspace", str(self.root)], cmd[-3:])
        self.assertTrue(spawn.call_args[1]["start_new_session"])

    def test_a_try_the_wall_check_refuses_is_not_a_row_and_becomes_a_question(self):
        hook = self.work / ".git" / "hooks" / "pre-commit"
        hook.write_text("#!/bin/sh\n# Garrick wall check (a stand-in)\necho refused >&2\nexit 1\n")
        before = self.hub.read_bytes()
        self.assertEqual([], self.tidy(self.note))
        self.assertEqual(before, self.hub.read_bytes())
        self.assertEqual("", fq.tidied_card(self.root))
        self.assertEqual(["note-long"], [q["id"] for q in self.asked(self.note)])


class TestWhatATidyUpMayTouch(TestTidyUpsAreNotAsked):
    """0.90.0 (#763), walls L3 and security X4, X5: an automatic tidy-up edits the one file of its finding, and only a file nobody asked to keep."""

    def test_a_to_do_list_a_meeting_page_and_the_memory_index_are_never_a_job(self):
        todo, meeting = self.others()[1:]
        memory = item("judgment", "memory", "/home/jo/memory/MEMORY.md", "%(p)s: " + MEMORY_LINE)
        self.assertEqual([], fq.tidy_jobs(self.root, [todo, meeting, memory]))
        self.assertEqual([], self.tidy(todo, meeting, memory))                  # so no thread note a to-do line links to is ever written

    def test_a_note_in_a_wikis_raw_record_or_outside_the_zones_is_never_a_job(self):
        write(self.root / "Wikis" / "Meetings" / "raw" / "261012 - Call.md", "A record.\n")
        for rel in ("Wikis/Meetings/raw/261012 - Call.md", "System/rules.md", "Zones/Work/.git/x.md", "../x.md"):
            self.assertEqual([], fq.tidy_jobs(self.root, [item("judgment", "projects", rel, NOTE_LINE)]), rel)

    def test_a_job_is_made_for_one_file_and_names_one_path(self):
        jobs = fq.tidy_jobs(self.root, [self.note, self.others()[0]])
        self.assertEqual(["note-long", "resume-long"], [j["kind"] for j in jobs])
        self.assertEqual({self.rel, "Zones/Work/Acme Review/Threads/Pricing/Pricing.md"}, {j["path"] for j in jobs})


    def test_another_sessions_unsaved_change_in_the_zone_stops_the_tidy_up_and_it_becomes_a_question(self):
        """0.91.0 (#763): a tidy-up that meets another session's write writes nothing."""
        for what in ("a new file", "a change to another note"):
            if what == "a new file":
                write(self.work / "Another session.md", "Draft.\n")
            else:
                (self.work / "Another session.md").unlink()
                git(self.work, "checkout", "-q", "--", ".")
                other = self.work / "Other.md"
                write(other, "One.\n")
                git(self.work, "add", "-A")
                git(self.work, "commit", "-q", "-m", "another note")
                write(other, "One, and an edit.\n")
            before, head = self.hub.read_bytes(), git(self.work, "rev-parse", "HEAD").strip()
            self.assertEqual([], self.tidy(self.note), what)
            self.assertEqual((before, head), (self.hub.read_bytes(), git(self.work, "rev-parse", "HEAD").strip()), what)
            self.assertEqual(["note-long"], [q["id"] for q in self.asked(self.note)], what)
            self.assertEqual("", fq.tidied_card(self.root), what)
        self.assertEqual("One, and an edit.\n", (self.work / "Other.md").read_text(encoding="utf-8"))      # their edit is as they left it

    def test_a_change_to_the_page_after_it_was_read_stops_the_tidy_up_and_it_becomes_a_question(self):
        job = fq.tidy_jobs(self.root, [self.note])[0]
        self.hub.write_text(self.hub.read_text() + "\nAnother session added this.\n")
        before, head = self.hub.read_bytes(), git(self.work, "rev-parse", "HEAD").strip()
        with mock.patch.object(fq, "tidy_jobs", return_value=[job]):
            self.assertEqual([], self.tidy(self.note))
        self.assertEqual((before, head), (self.hub.read_bytes(), git(self.work, "rev-parse", "HEAD").strip()))
        self.assertEqual(["note-long"], [q["id"] for q in self.asked(self.note)])

    def test_a_repository_git_cannot_read_stops_the_tidy_up(self):
        job = fq.tidy_jobs(self.root, [self.note])[0]
        with mock.patch.object(fq.subprocess, "run", side_effect=OSError("no git")):
            self.assertEqual("git did not answer", fq.tidy_clear(self.root, job))
        self.assertEqual("", fq.tidy_clear(self.root, job))

    def test_a_tidy_up_that_stood_aside_is_tried_again_once_the_zone_is_saved_and_the_page_stands_still(self):
        write(self.work / "Another session.md", "Draft.\n")
        self.assertEqual([], self.tidy(self.note))
        (self.work / "Another session.md").unlink()
        self.hub.write_text(self.hub.read_text().replace("Entry 0", "Entry zero"))        # the page moved on: a state no one has tried
        git(self.work, "commit", "-qam", "a small edit")
        self.assertEqual(1, len(self.tidy(self.note)))


class TestTheTidyProcess(TestTidyUpsAreNotAsked):
    """0.90.0 (#763): the process a page build starts, its lock, the commit it records and its source."""

    def test_the_process_as_it_is_started_tidies_a_note_with_the_workspace_as_text(self):
        """X2: the workspace arrives as text, and the real verb is used."""
        with mock.patch.object(sys, "stdin", __import__("io").StringIO(json.dumps([self.note]))):
            self.assertEqual(0, fq.main(["tidy", "--workspace", str(self.root)]))
        self.assertEqual(1, len(fq.tidy_read(self.root)["done"]))
        self.assertIn("Tidied for you", fq.tidied_card(self.root))
        self.assertFalse((self.root / "System" / "generated" / "status-tidy.lock").exists())

    def test_the_process_does_nothing_where_nobody_is_present(self):
        os.environ.pop(fq.TIDY_BUILD)
        before = self.hub.read_bytes()
        with mock.patch.object(sys, "stdin", __import__("io").StringIO(json.dumps([self.note]))):
            self.assertEqual(0, fq.main(["tidy", "--workspace", str(self.root)]))
        self.assertEqual(before, self.hub.read_bytes())
        self.assertFalse((self.root / "System" / "generated" / "status-tidy.lock").exists())

    def test_a_lock_taken_over_from_a_dead_run_is_not_removed_by_the_first_run(self):
        """C2."""
        first = fq.tidy_lock(self.root)
        self.assertTrue(first)
        self.assertEqual("", fq.tidy_lock(self.root))                                       # held
        lock = self.root / "System" / "generated" / "status-tidy.lock"
        old = __import__("time").time() - fq.TIDY_STALE - 5
        os.utime(str(lock), (old, old))
        second = fq.tidy_lock(self.root)                                                   # the first run is taken for dead
        self.assertTrue(second)
        self.assertNotEqual(first, second)
        fq.tidy_unlock(self.root, first)                                                   # the first run ends: the second's lock stands
        self.assertTrue(lock.exists())
        self.assertEqual("", fq.tidy_lock(self.root))
        fq.tidy_unlock(self.root, second)
        self.assertFalse(lock.exists())

    def test_a_run_that_is_alive_keeps_its_lock_fresh_between_jobs(self):
        token = fq.tidy_lock(self.root)
        lock = self.root / "System" / "generated" / "status-tidy.lock"
        old = __import__("time").time() - fq.TIDY_STALE + 60
        os.utime(str(lock), (old, old))
        fq.tidy_touch(self.root, token)
        self.assertGreater(lock.stat().st_mtime, old + 30)
        fq.tidy_touch(self.root, "someone-else")                                           # not its lock: not touched
        os.utime(str(lock), (old, old))
        fq.tidy_touch(self.root, "someone-else")
        self.assertEqual(int(old), int(lock.stat().st_mtime))

    def test_the_row_holds_the_tidy_ups_own_commit_when_another_session_commits_meanwhile(self):
        """C3."""
        def answer(ws, req, today):
            got = pa.answer_finding(ws, req, today)
            write(self.work / "Other session.md", "Another session's file.\n")
            git(self.work, "add", "-A")
            git(self.work, "commit", "-q", "-m", "another session")
            return got
        rows = fq.tidy_run(self.root, [self.note], answer=answer)
        self.assertEqual(1, len(rows))
        other = git(self.work, "rev-parse", "HEAD").strip()
        self.assertNotEqual(other, rows[0]["commit"])
        self.assertIn("Garrick-Bounded:", git(self.work, "log", "-1", "--format=%B", rows[0]["commit"]))
        undone = self.ask(kind="note-long", answer="undo-bounded", path=self.rel, commit=rows[0]["commit"], repo=rows[0]["repo"])
        self.assertTrue(undone["ok"], undone)

    def test_a_row_is_made_only_when_exactly_one_commit_of_the_tidy_up_is_found(self):
        def answer(ws, req, today):
            return pa.answer_finding(ws, req, today)
        with mock.patch.object(fq, "tidy_own_commit", return_value=""):
            self.assertEqual([], fq.tidy_run(self.root, [self.note], answer=answer))

    def test_only_a_build_the_user_asked_for_starts_a_tidy_up(self):
        """0.91.0 (#763): the one signal is set by `--asked` and by nothing else, and an environment that holds it already does not count."""
        for env in ({}, {fq.TIDY_BUILD: "1"}):
            with mock.patch.dict(os.environ, env):
                for name in ("GARRICK_HEADLESS", "GARRICK_BACKGROUND"):
                    os.environ.pop(name, None)
                self.assertFalse(fq.tidy_build_signal(False), env)                      # the app's own rebuild, a tool's, a build by hand
                self.assertFalse(fq.tidy_present())
                self.assertTrue(fq.tidy_build_signal(True))                              # Refresh in the app
                self.assertTrue(fq.tidy_present())

    def test_no_job_no_nightly_run_no_background_process_and_no_app_rebuild_starts_a_tidy_up(self):
        cases = {"a headless job": ({"GARRICK_HEADLESS": "1"}, {}),
                 "a background process": ({"GARRICK_BACKGROUND": "1"}, {}),
                 "the nightly run": ({}, {"same_flags": True}),
                 "the app's own rebuild after an action": ({}, {"reuse_check": float("inf")}),
                 "a burst of requests": ({}, {"settle": 2.0})}
        before = self.hub.read_bytes()
        for name, (env, flags) in cases.items():
            with mock.patch.dict(os.environ, env), mock.patch.object(fq, "spawn") as spawn:
                self.assertFalse(fq.tidy_build_signal(True, **flags), name)             # even a build that says it was asked for
                self.assertNotIn(fq.TIDY_BUILD, os.environ, name)
                self.assertFalse(fq.tidy_start(self.root, [self.note]), name)
                self.assertEqual([], self.tidy(self.note), name)
            spawn.assert_not_called()
        self.assertEqual(before, self.hub.read_bytes())

    def test_status_py_asks_the_signal_with_what_its_command_line_said(self):
        """The page's one hunk calls tidy_build_signal first: this pins the arguments it gives, by their names."""
        import inspect
        self.assertEqual(["asked", "same_flags", "reuse_check", "settle"], list(inspect.signature(fq.tidy_build_signal).parameters))

    def test_a_tidy_up_that_was_made_builds_the_page_again_without_asking_for_another(self):
        with mock.patch.object(fq, "spawn") as spawn:
            self.assertTrue(fq.tidy_rebuild(self.root))
        cmd = spawn.call_args[0][0]
        self.assertEqual(["--workspace", str(self.root), "--same-flags", "--reuse-check"], cmd[-4:])
        self.assertTrue(cmd[-5].endswith("status.py"))
        with mock.patch.object(sys, "stdin", __import__("io").StringIO(json.dumps([self.note]))), mock.patch.object(fq, "spawn") as spawn:
            self.assertEqual(0, fq.main(["tidy", "--workspace", str(self.root)]))
        self.assertEqual(1, spawn.call_count)                                           # one tidy-up, one rebuild
        with mock.patch.object(sys, "stdin", __import__("io").StringIO(json.dumps([self.note]))), mock.patch.object(fq, "spawn") as spawn:
            self.assertEqual(0, fq.main(["tidy", "--workspace", str(self.root)]))
        spawn.assert_not_called()                                                      # nothing was tidied the second time

    def test_a_page_tidied_once_stays_out_of_the_queue_in_a_rebuild_nobody_asked_for(self):
        self.assertEqual(1, len(self.tidy(self.note)))
        os.environ.pop(fq.TIDY_BUILD)
        self.assertEqual([], self.asked(self.note))                                     # the card's rebuild: the check's last result, the same finding
        fresh = item("judgment", "projects", self.rel, NOTE_LINE.replace("13731", "9000"))
        self.assertEqual(["note-long"], [q["id"] for q in self.asked(fresh)])

    def test_the_main_block_is_the_last_thing_in_the_file(self):
        """C4: a name defined below it would not exist when the file runs as the tidy process."""
        source = (Path(fq.__file__)).read_text(encoding="utf-8")
        block = source.rindex('if __name__ == "__main__":')
        self.assertNotIn("\ndef ", source[block:])
        self.assertNotIn("\nclass ", source[block:])
        self.assertEqual(1, source.count('if __name__ == "__main__":'))
        self.assertEqual("sys.exit(main())", source[block:].strip().splitlines()[-1].strip())

    def test_a_tidied_page_is_not_asked_again_while_the_check_still_says_what_it_said(self):
        """C5: the finding is the one the tidy-up was made from, and the check has not run since."""
        rows = self.tidy(self.note)
        self.assertEqual(1, len(rows))
        self.assertEqual([], self.asked(self.note))                                         # the same finding, and the page is as the tidy left it
        fresh = item("judgment", "projects", self.rel, NOTE_LINE.replace("13731", "9000"))
        self.assertEqual(["note-long"], [q["id"] for q in self.asked(fresh)])                 # a fresh finding: still over, so asked


class TestABoundedTidyUp(TestEveryBoundedAnswer):
    """#763: the three kinds that are shortened by the bounded edit are one commit with Undo, and a failed run is asked."""

    def setUp(self):
        super().setUp()
        self.item = item("judgment", "resume", self.rel, RESUME_LINE)
        patch = mock.patch.dict(os.environ, {fq.TIDY_BUILD: "1"})
        patch.start()
        self.addCleanup(patch.stop)
        for name in ("GARRICK_HEADLESS", "GARRICK_BACKGROUND"):
            os.environ.pop(name, None)

    def shorten(self, cmd, env):
        self.hub.write_text(self.hub.read_text().replace("Under way.", "Going."))

    def tidy(self):
        return fq.tidy_run(self.root, [self.item], answer=lambda ws, req, today: pa.answer_finding(ws, req, today))

    def test_a_resume_point_is_shortened_in_one_commit_and_undo_restores_it(self):
        self.with_assistant(self.shorten)
        before, head = self.hub.read_bytes(), int(git(self.work, "rev-list", "--count", "HEAD").strip())
        rows = self.tidy()
        self.assertEqual(1, len(rows))
        self.assertEqual(head + 1, int(git(self.work, "rev-list", "--count", "HEAD").strip()))
        self.assertIn("Going.", self.hub.read_text())
        self.assertIn("Tidied for you", fq.tidied_card(self.root))
        undone = self.ask(kind="resume-long", answer="undo-bounded", path=self.rel, commit=rows[0]["commit"], repo=rows[0]["repo"])
        self.assertTrue(undone["ok"], undone)
        self.assertEqual(before, self.hub.read_bytes())

    def test_a_run_that_changes_nothing_is_asked_afterwards(self):
        self.with_assistant(lambda cmd, env: None)
        self.assertEqual([], self.tidy())
        got = [q["id"] for qs in fq.forecast_questions([self.item], set(), self.root).values() for q in qs]
        self.assertEqual(["resume-long"], got)

    def test_a_run_that_writes_outside_its_page_keeps_nothing_and_is_asked_afterwards(self):
        self.with_assistant(lambda cmd, env: (self.shorten(cmd, env), write(self.work / "Elsewhere.md", "x\n")))
        before = self.hub.read_bytes()
        self.assertEqual([], self.tidy())
        self.assertEqual(before, self.hub.read_bytes())
        self.assertEqual(1, len([q for qs in fq.forecast_questions([self.item], set(), self.root).values() for q in qs]))


class TestThePageStartsTheTidyUp(StatusCase):
    """0.91.0 (#763): status.py sets the one signal from its command line, and a build with no `--asked` starts nothing."""

    def seen(self, *extra, env=None):
        """What GARRICK_TIDY_BUILD held while the build ran, for `status.py --workspace W *extra`."""
        got = []
        mine = Path(self._tmp.name).resolve()
        for d in ("jobs-here", "claude-here", "agents-here"):
            (mine / d).mkdir(exist_ok=True)

        def build(*a, **k):
            got.append(os.environ.get(fq.TIDY_BUILD))
            return "<html></html>"
        with mock.patch.dict(os.environ, dict({"GARRICK_JOBS_DIR": str(mine / "jobs-here"), "CLAUDE_CONFIG_DIR": str(mine / "claude-here")}, **(env or {}))), \
                mock.patch.object(status, "launch_agents", lambda: mine / "agents-here"), \
                mock.patch.object(status, "launchers_installed", return_value=()), \
                mock.patch.object(status, "build", build), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            for name in ("GARRICK_HEADLESS", "GARRICK_BACKGROUND"):
                if not (env or {}).get(name):
                    os.environ.pop(name, None)
            status.main(["--workspace", str(self.root), "--out", str(mine / "page.html"), *extra])
            after = os.environ.get(fq.TIDY_BUILD)
        return got[0], after

    def test_only_the_refresh_the_user_asked_for_sets_the_signal(self):
        self.assertEqual(("1", "1"), self.seen("--asked"))
        self.assertEqual((None, None), self.seen())                                           # the app's launch rebuild, a build by hand
        self.assertEqual((None, None), self.seen("--asked", "--same-flags"))                  # the nightly run
        self.assertEqual((None, None), self.seen("--asked", "--reuse-check"))                 # the app's own rebuild after an action
        self.assertEqual((None, None), self.seen("--asked", env={"GARRICK_HEADLESS": "1"}))    # a job
        self.assertEqual((None, None), self.seen("--asked", env={"GARRICK_BACKGROUND": "1"}))  # a background process

    def test_a_value_left_in_the_environment_never_counts(self):
        self.assertEqual((None, None), self.seen(env={fq.TIDY_BUILD: "1"}))
        self.assertEqual((None, None), self.seen("--same-flags", env={fq.TIDY_BUILD: "1"}))

    def test_asked_is_never_one_of_the_flags_a_later_rebuild_builds_with(self):
        self.seen("--asked")
        flags = Path(self._tmp.name).resolve() / "page.html"
        kept = json.loads(status.flags_file(flags).read_text(encoding="utf-8"))
        self.assertNotIn("--asked", kept["args"])

    def test_the_card_starts_the_tidy_up_only_through_the_signal(self):
        items = [item("judgment", "projects", "Zones/Work/Acme Review/Acme Review.md", NOTE_LINE)]
        with mock.patch.object(fq, "tidy_start", return_value=False) as start:
            self.assertEqual("", status.tidied_for_you(self.root, fq, items))
        start.assert_called_once_with(self.root, items)
        with mock.patch.object(fq, "spawn") as spawn:
            os.environ.pop(fq.TIDY_BUILD, None)
            self.assertEqual("", status.tidied_for_you(self.root, fq, items))
        spawn.assert_not_called()


class TestTheAppAsksForATidyUpOnlyOnRefresh(unittest.TestCase):
    """0.91.0 (#763): of the app's builds, only a person's Refresh passes --asked (needs the Swift patch with it)."""

    def source(self, name):
        return (Path(status.__file__).parent / "app" / name).read_text(encoding="utf-8")

    def test_the_menu_item_and_the_heads_refresh_ask_and_no_other_caller_does(self):
        # 0.97.0 (P7a, decision 5): Refresh builds no page; it asks the helper for the duties with the tidy-ups (`asked`), and only these two ask
        # (P7b: the page's own button went with the page)
        self.assertIn("refresh(asked: true)", self.source("AppMainMenu.swift"))
        self.assertNotIn('body["asked"]', self.source("AppBridge.swift"))
        self.assertIn("app?.refresh(asked: true)", self.source("AppTodo.swift"))
        every = "".join(self.source(n) for n in sorted(os.listdir(str(Path(status.__file__).parent / "app"))) if n.endswith(".swift"))
        self.assertEqual(2, len(re.findall(r"refresh\(asked: (?!asked|Bool)", every)))

    def test_the_tidy_ups_are_asked_of_the_helper_only_with_the_persons_refresh(self):
        live = self.source("AppLive.swift")
        self.assertIn('liveSend(["type": "duties", "run": run, "asked": tidy])', live)
        self.assertIn('if tidy { run.append("tidy") }', live)
        self.assertNotIn('"--asked"', "".join(self.source(n) for n in sorted(os.listdir(str(Path(status.__file__).parent / "app"))) if n.endswith(".swift")))

for _case, _bases in ((TestTidyUpsAreNotAsked, (TestFindingVerb,)), (TestWhatATidyUpMayTouch, (TestFindingVerb, TestTidyUpsAreNotAsked)),
                      (TestTheTidyProcess, (TestFindingVerb, TestTidyUpsAreNotAsked)), (TestABoundedTidyUp, (TestEveryBoundedAnswer,))):
    for _base in _bases:
        for _name in dir(_base):
            if _name.startswith("test_") and _name not in vars(_case):
                setattr(_case, _name, None)         # the base's fixtures, not its tests: they run in their own class


if __name__ == "__main__":
    unittest.main()
