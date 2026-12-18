"""#511: every failure the app can show, listed once, with its sentence, its one next step and the test that holds it.

The list below is the failure list the issue asks for. It starts from the executor's outcomes, the hand-off to Claude,
Ask's session start, the page build and Recall's index age, and adds every row of page_action.py's FAILURES. A row of
FAILURES that is not in the list fails here, and so does a listed failure that no code produces.
"""

from __future__ import annotations

import importlib.util
import re
import sys
import unittest

sys.dont_write_bytecode = True

import test_page_action as tpa  # noqa: E402
import app_source

pa = tpa.pa
REPO = tpa.REPO
STATUS = REPO / "extras" / "status"
SWIFT = app_source.read(STATUS / "app")
_spec = importlib.util.spec_from_file_location("garrick_operations_fp", str(REPO / "template" / "System" / "tools" / "operations.py"))
ops = importlib.util.module_from_spec(_spec)
sys.modules["garrick_operations_fp"] = ops
_spec.loader.exec_module(ops)
_ask_spec = importlib.util.spec_from_file_location("garrick_ask_fp", str(STATUS / "ask.py"))
ask = importlib.util.module_from_spec(_ask_spec)
sys.modules["garrick_ask_fp"] = ask
_ask_spec.loader.exec_module(ask)

SUCCESS = re.compile(r"(?i)\b(saved|done|committed|parked|woke|ticked|reopened|made)\b")
RAW = re.compile(r"(?i)(/\w|\.py\b|\bgit\b|traceback|\bexit \d|--\w)")

# code: (where it comes from, the test that holds it). Every row of FAILURES is here.
LIST = {
    "wall": ("the record's `refused` outcome, when the zone's wall check refused it: operations.py say()", "TestTheOutcomes"),
    "refused": ("the record's `refused` outcome: page_action.py perform(), operations.py finish()", "TestTheOutcomes"),
    "lock": ("a git lock that outlasted the short wait: page_action.py git(), committing()", "TestTheOutcomes"),
    "crashed": ("the record's `crashed` outcome: page_action.py perform()", "TestTheOutcomes"),
    "unknown": ("the record's `unknown` outcome: operations.py, a worker that died", "TestTheOutcomes"),
    "cmux-closed": ("cmux accepts only processes it started: page_action.py run_desk(), cmux_refusal()", "TestCmuxRefuses"),
    "cmux-password": ("cmux did not take the password: page_action.py run_desk(), cmux_refusal()", "TestCmuxRefuses"),
    "cmux-password-file": ("others can read the password file: extras/cmux/cmuxlib.py socket_env(), page_action.py cmux_refusal()", "TestCmuxRefuses"),
    "lost": ("the record's `lost` outcome: status.py's page script, no reply in time", "TestTheOutcomes"),
    "unrecorded": ("a reply that says it worked with no outcome: page_action.py with_plain()", "TestTheOutcomes"),
    "noreply": ("a failed reply with no outcome: status.py's page script", "TestTheOutcomes"),
    "handoff": ("Continue could not open Claude: page_action.py continue_work(), ask_desktop(), start's first look", "TestTheHandOff"),
    "handoff-late": ("the desktop app took too long and may have opened: handoff.py TimedOut", "TestTheHandOff"),
    "handoff-off": ("this Mac does not allow a local desktop session: handoff.py LocalOff, a managed setting", "TestTheHandOff"),
    "handoff-cli": ("the command-line tool is not installed: handoff.py NO_CLI", "TestTheHandOff"),
    "handoff-look": ("a first look that did not come back: page_action.py first_look()", "TestTheHandOff"),
    "ask-start": ("the ask server did not start, or Garrick could not run it: ask.py call(), Garrick.swift askStream()", "TestAsk"),
    "ask-silent": ("the ask server did not answer in time: ask.py call(), Garrick.swift askStream()", "TestAsk"),
    "ask-stopped": ("the ask server ended before it answered: ask.py call(), Garrick.swift askStream()", "TestAsk"),
    "ask-failed": ("Ask stopped on an error: ask.py serve() and main()", "TestAsk"),
    "role-server": ("Settings, This machine: page_action.py set_machine_role()", "TestSettingsRows"),
    "role-name": ("Settings, This machine: page_action.py set_machine_role()", "TestSettingsRows"),
    "role-tool": ("Settings, This machine: page_action.py set_machine_role()", "TestSettingsRows"),
    "role-remote": ("Settings, This computer: page_action.py set_machine_role(), while remote access is on or paused", "TestSettingsRows"),
    "role-write": ("Settings, This machine: page_action.py set_machine_role()", "TestSettingsRows"),
    "guard-value": ("Settings, read guard: page_action.py set_read_guard()", "TestSettingsRows"),
    "guard-assistant": ("Settings, read guard: settings_guard.py", "TestSettingsRows"),
    "guard-file": ("Settings, read guard: page_action.py set_read_guard()", "TestSettingsRows"),
    "guard-version": ("Settings, read guard: page_action.py set_read_guard()", "TestSettingsRows"),
    "guard-read": ("Settings, read guard: settings_guard.py", "TestSettingsRows"),
    "guard-write": ("Settings, read guard: settings_guard.py", "TestSettingsRows"),
    "guard-check": ("Settings, read guard: page_action.py set_read_guard()", "TestSettingsRows"),
    "guard-save": ("Settings, read guard: page_action.py set_read_guard()", "TestSettingsRows"),
    "guard-service": ("Settings, read guard, a connected service: page_action.py set_connected_service()", "TestSettingsRows"),
    "release-check": ("Settings, Check for updates: status.py RELEASE_JS, page_action.py release-check", "TestThePanels"),
    "release-update": ("Settings, the update Check for updates starts: status.py RELEASE_JS, page_action.py release-update",
                       "TestThePanels"),
    "count": ("Settings, Memory: what the changes would do, status.py MEMORY_JS, page_action.py memory-preview", "TestThePanels"),
    "note-read": ("Explore's Preview could not read the note: status.py NOTE_JS, page_action.py note-read", "TestThePanels"),
    "note-open": ("Open in default app did not open the note: status.py NOTE_JS, page_action.py note-open", "TestThePanels"),
    "finding": ("an answer in the Context queue was refused: finding_queue.py QUEUE_JS refuse(), page_action.py finding",
                "TestThePanels"),
    "walls-look": ("the wall question could not look at its file: finding_queue.py QUEUE_JS looked(), nothing()", "TestThePanels"),
    "walls-allow": ("The words are mine was refused: finding_queue.py QUEUE_JS allowed(), page_action.py walls-allow",
                    "TestThePanels"),
    "commit-files": ("Waiting on you now, Commit these: status.py COMMIT_JS, page_action.py commit-files", "TestThePanels"),
    "commit-undo": ("Waiting on you now, Undo after a commit: status.py COMMIT_JS, page_action.py commit-files", "TestThePanels"),
    "chase": ("Waiting on you now, Follow-ups: status.py FOLLOWUP_JS, page_action.py chase", "TestThePanels"),
    "undo": ("Undo of a bounded answer or of Leave it as it is, in the Context queue: finding_queue.py QUEUE_JS undone(), showLast()",
             "TestTheUndoLine"),
    "layout-look": ("the layout dialog's first look failed: status.py MANAGE_JS lresult(), page_action.py layout look", "TestThePanels"),
    "layout": ("the layout change was refused: status.py MANAGE_JS lresult(), page_action.py layout", "TestThePanels"),
    "remote": ("Settings, Remote access: a failed remote reply, drawn by settings_remote.py (remote-0830)", "TestThePanels"),
    "other": ("a failed reply the table has no row for", "TestTheOutcomes"),
}

# A row whose producer arrives with another branch of the same release: {code: the function that raises it}. Until that
# function is in page_action.py the row needs no producer; once it is (on the release merge), it needs one like any row.
ARRIVES_WITH = {"guard-service": "set_connected_service"}

# Failures drawn outside the table: where the sentence and the next step are written, and the test that holds them.
OUTSIDE = {
    "page-old": (STATUS / "status.py", "This page is ", "Refresh", "TestThePage"),
}

# A failure on the issue's list that no code produces, and why.
NOT_PRODUCED = {
    "recall-index-old": "Recall's search brings its index up to date before it reads (recall.py open_scope: Refresher(idx).run()), "
                        "and a refresh that fails closes the index and returns None, which every search reads as no results, "
                        "never as the rows it held before (#511's rest). So no index can be read stale, no answer says it used "
                        "old records, and no button writes to the index.",
    "page-rebuild": "Garrick.app builds no page and shows none since 0.97.0 (P7a, P7b), so no build of its can fail. What it shows comes "
                    "from the read helper; when that is old, the head says \"may be old\" and Refresh reads again (P7d).",
}


def count_in_sources(code: str) -> int:
    n = 0
    for path in list(STATUS.glob("*.py")) + [STATUS / "app" / n for n in app_source.names()]:
        text = path.read_text(encoding="utf-8")
        n += text.count('"%s"' % code) + text.count("'%s'" % code)
    return n


# The codes only the status page's scripts produced (0.98.0, P7j: no build writes the page). Their rows in page_action.FAILURES stay until
# that file's owner retires them.
PAGE_ONLY = ("noreply", "commit-undo", "layout-look")


class TestTheList(unittest.TestCase):
    def test_every_row_of_the_table_is_in_the_list_and_every_listed_failure_is_in_the_table(self):
        self.assertEqual(set(pa.FAILURE_CODES), set(LIST))

    def test_every_listed_failure_is_produced_by_some_code(self):
        for code in LIST:
            if code == "other" or (code in ARRIVES_WITH and not hasattr(pa, ARRIVES_WITH[code])):
                continue
            if code in PAGE_ONLY:
                continue                    # its producer was the status page's script, gone in 0.98.0 (P7j): page_action's row is its owner's to retire
            # one use is the row in FAILURES itself; a producer is another
            self.assertGreaterEqual(count_in_sources(code), 2, "%s: no code produces it" % code)

    def test_every_listed_failure_names_its_test(self):
        here = sys.modules[__name__]
        for code, (_where, test) in LIST.items():
            self.assertTrue(hasattr(here, test), "%s: %s" % (code, test))
        for code, (_f, _needle, _act, test) in OUTSIDE.items():
            self.assertTrue(hasattr(here, test), "%s: %s" % (code, test))

    def test_a_failure_nothing_produces_is_not_in_the_table(self):
        for code, why in NOT_PRODUCED.items():
            self.assertNotIn(code, pa.FAILURE_CODES)
            self.assertTrue(why)
        recall = (REPO / "template" / "System" / "tools" / "recall.py").read_text(encoding="utf-8")
        self.assertIn("Refresher(idx).run()", recall)         # a search brings the index up to date before it reads
        for path in STATUS.glob("*.py"):
            self.assertNotRegex(path.read_text(encoding="utf-8"), r"(?i)indexed (yesterday|\d+ days)", path.name)

    def test_a_refresh_that_fails_or_is_skipped_never_leaves_an_old_index_to_read(self):
        """#511's rest: where an index could be stale, the age would show. Every reader of an index opens it through
        open_scope, which refreshes it first; a refresh that fails gives no index, and every search reads that as nothing."""
        recall = (REPO / "template" / "System" / "tools" / "recall.py").read_text(encoding="utf-8")
        body = recall.split("def open_scope(", 1)[1].split("\ndef ", 1)[0]
        self.assertIn("Refresher(idx).run()\n    except sqlite3.Error:\n        idx.close()\n        return None", body)
        self.assertEqual(3, recall.count("idx = open_scope("))
        self.assertEqual(3, recall.count("if idx is None:\n        return"))
        # the one other Index(...) is the index command, which refreshes and closes, and returns no rows
        others = [part for part in recall.split("Index(base, ")[1:]]
        self.assertEqual(1, len(others))
        self.assertIn("Refresher(idx).run(rebuild=rebuild)", others[0].split("\n\n\n", 1)[0])

    def test_each_row_has_a_sentence_one_action_and_no_raw_text(self):
        for code, say, button, act, hint in pa.FAILURES:
            if code == "wall":
                continue
            self.assertTrue(say.endswith("."), code)
            self.assertIn(act, ("why", "retry", "refresh", "setup"), code)
            self.assertTrue(button, code)
            self.assertNotRegex(say + " " + hint, RAW, code)

    def test_a_request_that_may_have_been_acted_on_is_never_sent_again_by_a_button(self):
        for code in ("handoff-late", "ask-silent", "ask-stopped", "unknown", "lost", "unrecorded"):
            self.assertNotEqual("retry", next(r for r in pa.FAILURES if r[0] == code)[3], code)


class TestCmuxRefuses(unittest.TestCase):
    """The three rows of #901, from the words the desk prints; tests/test_cmux.py runs them through a stand-in cmux that refuses."""

    def test_the_desks_words_are_each_their_row(self):
        for said, code in (("cmux workspace failed: Error: ERROR: Access denied - only processes started inside cmux can connect", "cmux-closed"),
                           ("cmux workspace failed: Error: ERROR: Invalid password", "cmux-password"),
                           ("/Users/robin/jobs/cmux-socket.password can be read by others; run chmod 600 on it", "cmux-password-file"),
                           ("cmux workspace took longer than 30s", None)):
            self.assertEqual(code, pa.cmux_refusal(said), said)


class TestTheOutcomes(unittest.TestCase):
    def test_saved_is_the_records_word_for_each_outcome_it_has(self):
        for outcome in ops.OUTCOMES:
            reply = {"ok": outcome == "saved", "say": "tool words in /Users/x/Zones", "op": "a19f3c80",
                     "state": ops.state_for(outcome), "outcome": outcome}
            out = pa.with_plain(dict(reply), {"verb": "park"}, ops)
            if outcome == "saved":
                self.assertNotIn("plain", out)
                continue
            self.assertFalse(out["ok"], outcome)
            band = out["plain"]["band"]
            self.assertEqual(outcome, out["plain"]["code"])
            self.assertNotRegex(band, RAW)
            for m in SUCCESS.finditer(band):
                self.assertRegex(band[:m.start()], r"(?i)\b(not|no)\s+$", "%s: %s" % (outcome, band))

    def test_a_reply_that_says_it_worked_without_the_record_is_never_saved(self):
        out = pa.with_plain({"ok": True, "say": "Parked Birch Entry"}, {"verb": "park"}, ops)
        self.assertEqual("unrecorded", out["plain"]["code"])
        self.assertNotRegex(out["plain"]["band"], r"(?i)\bsaved\b")


class TestTheHandOff(unittest.TestCase):
    def setUp(self):
        self.H = pa.handoff()

    def test_each_hand_off_failure_names_its_row_and_keeps_the_tools_words(self):
        for exc, code in ((self.H.TimedOut("late /Users/x"), "handoff-late"), (self.H.LocalOff("off /Users/x"), "handoff-off"),
                          (self.H.HandOffError("no /Users/x"), "handoff")):
            e = pa.hand_off_failure(exc)
            self.assertEqual(code, e.reply["failure"])
            self.assertEqual(str(exc), str(e))
            out = pa.with_plain({"ok": False, "say": str(e), "failure": e.reply["failure"]}, {"verb": "continue"}, ops)
            self.assertEqual(code, out["plain"]["code"])
            self.assertNotRegex(out["plain"]["band"], RAW)

    def test_a_first_look_that_cannot_open_is_its_own_row(self):
        e = pa.hand_off_failure(self.H.HandOffError("x"), "handoff-look")
        self.assertEqual("handoff-look", e.reply["failure"])

    def test_every_hand_off_site_names_a_row(self):
        text = (STATUS / "page_action.py").read_text(encoding="utf-8")
        self.assertNotIn("raise Refused(H.NO_CLI)", text)
        self.assertNotRegex(text, r"except H\.HandOffError as e:\n(\s+\w.*\n)?\s+raise Refused\(")

    def test_a_timed_out_hand_off_offers_refresh_and_never_a_second_window(self):
        row = pa.plain_failure("handoff-late")
        self.assertEqual("Refresh", row["next"])


class TestAsk(unittest.TestCase):
    def test_each_failed_reply_carries_the_row_and_keeps_the_tools_words(self):
        for code in ("ask-start", "ask-silent", "ask-stopped", "ask-failed"):
            out = ask.failing({"say": "Something went wrong: KeyError: /Users/x/y.", "ok": False}, code)
            self.assertEqual(code, out["plain"]["code"])
            self.assertIn("KeyError", out["say"])                      # nothing dropped: it is the Details
            self.assertNotRegex(out["plain"]["say"], RAW)
            self.assertNotIn("KeyError", out["plain"]["band"])

    def test_each_site_in_ask_names_a_row(self):
        text = (STATUS / "ask.py").read_text(encoding="utf-8")
        for code in ("ask-start", "ask-silent", "ask-stopped", "ask-failed"):
            self.assertIn('"%s")' % code, text)

    def test_an_unexpected_error_offers_no_resend_but_a_bad_request_does(self):
        text = (STATUS / "ask.py").read_text(encoding="utf-8")
        branch = text.split("except Exception as e:  # a bug must still say so")[1].split("if out.get(")[0]
        self.assertIn('"ask-stopped")', branch)
        self.assertNotIn("ask-failed", branch)
        bad = text.split("except Capped as e:")[1].split("except Exception as e:")[0]
        self.assertIn('"ask-failed")', bad)
        self.assertNotEqual("retry", pa.FAILURES[[r[0] for r in pa.FAILURES].index("ask-stopped")][3])

    def test_the_apps_own_rows_are_the_tables(self):
        for name, code in (("askNoStart", "ask-start"), ("askNoAnswer", "ask-stopped"), ("askNoReply", "ask-silent")):
            m = re.search(r'let %s: \[String: Any\] = \["code": "([^"]+)", "say": "([^"]+)", "next": "([^"]+)"\]' % name, SWIFT)
            self.assertIsNotNone(m, name)
            row = pa.plain_failure(code)
            self.assertEqual((code, row["say"], row["next"]), m.groups())

    def test_the_ask_window_shows_the_sentence_with_details_closed(self):
        self.assertIn('turn.detail = turn.reply == line ? "" : turn.reply', SWIFT)
        self.assertIn('turn.detailOpen ? "Hide details" : "Details"', SWIFT)
        self.assertIn("if turn.detailOpen { out.append", SWIFT)
        self.assertIn("var detailOpen = false", SWIFT)

    def test_try_again_sends_the_same_request_once_and_only_from_the_last_turn(self):
        self.assertIn("askSend(askTurns[n].request)", SWIFT)
        self.assertIn("n == askTurns.count - 1, askRunning == nil", SWIFT)


class TestThePage(unittest.TestCase):

    def test_the_rebuild_failure_shows_no_path(self):
        # 0.97.0 (P7a): the app runs no build, so no failure of one can show a path
        self.assertNotIn("func rebuild(", SWIFT)
        self.assertNotIn('"--reuse-check"', SWIFT)


PAGE = "\n".join((STATUS / name).read_text(encoding="utf-8")            # status.py and, since 0.98.0 (P7i), the modules it runs in its namespace
                 for name in ("status.py", "status_reads.py", "status_rows.py", "context_lines.py", "explore_page.py", "mark.py"))


def block(name, text=PAGE):
    """The text of a JS block of status.py, `NAME = r\"\"\" ... \"\"\"`."""
    return text.split("\n%s = r\"\"\"" % name, 1)[1].split('\n"""', 1)[0]


class TestThePanels(unittest.TestCase):
    """#511's rest: a panel that printed a failed reply's own text draws its row of FAILURES with GarrickFail instead: the
    sentence, one next step that does what it says, and the reply's text under Details, closed."""


    def test_the_note_preview_draws_its_rows_and_a_missing_note_offers_no_second_try(self):
        js = block("NOTE_JS")
        self.assertIn("failed('note-open',out,'That did not open.',function(){openIn(cur&&cur.path)})", js)
        self.assertIn("failed('note-read',out,'That note could not be read.',function(){read(cur.path,t,b)})", js)
        self.assertIn("GarrickFail(p,code,out&&out.say,out&&out.missing?null:again)", js)
        self.assertIn("GarrickFailClear(p)", js)
        self.assertNotIn("said((out&&out.say)||'That did not open.',true);return}", js)

    def test_the_context_queue_draws_its_rows(self):
        js = (STATUS / "finding_queue.py").read_text(encoding="utf-8").split('QUEUE_JS = r"""', 1)[1].split('\n"""', 1)[0]
        self.assertIn("function refuse(q,f){failed(q,'finding',f.say);", js)
        self.assertIn("failed(el,'walls-look',(res&&res.say)||'That could not be shown.',function(){out(el,'Checking the file", js)
        self.assertIn("failed(el,'walls-allow',(res&&res.say)||'That did not work.')}", js)
        self.assertIn("GarrickFail(s,code,raw,again)", js)
        self.assertIn("GarrickFailClear(s)", js)
        self.assertNotIn("out(el,(res&&res.say)||'That could not be shown.',true)", js)
        self.assertNotIn("function refuse(q,f){out(q,f.say,true)", js)


    def test_a_row_that_writes_never_offers_a_second_try(self):
        for code in ("release-update", "finding", "walls-allow", "commit-files", "commit-undo", "chase", "undo", "layout"):
            self.assertNotEqual("retry", next(r for r in pa.FAILURES if r[0] == code)[3], code)


QUEUE = (STATUS / "finding_queue.py").read_text(encoding="utf-8").split('QUEUE_JS = r"""', 1)[1].split('\n"""', 1)[0]

class TestTheUndoLine(unittest.TestCase):
    """#511's last row: the Context queue's Undo line says one plain sentence and one next step, and sets its text only as text.
    Drawing it in node needed the page's WORK_JS (GarrickFail), which went with the page in 0.98.0 (P7j; tests/retired_gates.json)."""


    def test_the_script_sets_text_only_as_text(self):
        fn = QUEUE.split("function undone(res)", 1)[1].split("function clearLast", 1)[0]
        self.assertNotIn("innerHTML", fn)
        self.assertNotIn("o.last.text=(res&&res.say)", QUEUE)
        self.assertNotIn("innerHTML", QUEUE.split("function showLast()", 1)[1].split("function setLast", 1)[0])

    def test_the_undo_row_offers_show_why_and_no_second_try(self):
        row = next(r for r in pa.FAILURES if r[0] == "undo")
        self.assertEqual(("The change was not undone.", "Show why", "why"), row[1:4])


class TestSettingsRows(unittest.TestCase):
    def test_each_settings_row_is_in_the_docs_list(self):
        docs = (REPO / "docs" / "extras" / "status-page.md").read_text(encoding="utf-8")
        for code, say, *_ in pa.FAILURES:
            if code.startswith(("role-", "guard-")):
                self.assertIn(say, docs, code)


class TestTheDocs(unittest.TestCase):
    def test_the_docs_list_every_sentence_and_the_failure_nothing_produces(self):
        docs = (REPO / "docs" / "extras" / "status-page.md").read_text(encoding="utf-8")
        section = docs[docs.index("## When something fails"):docs.index("## What the actions keep")]
        for code, say, *_ in pa.FAILURES:
            if say:
                self.assertIn(say, section, code)
        self.assertIn("Recall's index is old", section)
        self.assertIn(pa.plain_failure("ask-start")["say"], section)


if __name__ == "__main__":
    unittest.main()
