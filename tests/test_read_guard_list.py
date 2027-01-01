"""The read guard in Settings, for a business user (#674): one heading, three choices each with its consequence, a list that names
what would have been stopped, Across a wall only under On, and the connected services by name in a closed fold of their own (#683).

    cd tests && python3 -m unittest test_read_guard_list

Part one runs the hook on a fictional workspace (three zones: Work and Personal walled, Ventures open) and reads what a logged
line records: the session's project, the file's path from the workspace and its zone, or the connector for a mail result, and
never a file's or a message's content. Part two draws the list from lines, those and the ones 0.78.0 wrote.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import sys
import types
import unittest
from html.parser import HTMLParser
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

from read_guard_case import REPO, GuardCase  # noqa: E402

sys.path.insert(0, str(REPO / "extras" / "status"))
import settings_guard as sg  # noqa: E402
import settings_readguard as rgs  # noqa: E402

NOW = dt.datetime(2026, 11, 23, 16, 0, 0)
STATE = {"registered": True, "mode": "warn", "cross": "deny", "tools": ["mcp__*Gmail*"], "skip": [], "problem": "", "would": {}, "unreadable": False}


def button(name, key):
    return '<button class="qhelp" type="button" aria-controls="help-%s">?</button>' % key


def text(name, key):
    return '<p class="hint sethelp" id="help-%s" hidden>%s</p>' % (name, key)


def line(minutes, tool="Read", decision="deny", zone="Work", **more):
    when = (NOW - dt.timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%S")
    return dict({"t": when, "tool": tool, "decision": decision, "zone": zone, "id": "a1b2c3d4e5f6"}, when=dt.datetime.strptime(when, "%Y-%m-%dT%H:%M:%S"),
                **more)


def would(lines):
    return sg.would_have_stopped(sorted(lines, key=lambda i: i["when"], reverse=True))


OPEN = {"walled": {"Work": False, "Personal": False, "Ventures": False}}          # every zone open: the list may name any file


def block(lines=(), mode="warn", shown=OPEN, **kw):
    state = dict(STATE, mode=mode, would={z: [dict(i, when=i["when"].isoformat()) for i in items] for z, items in would(list(lines)).items()}, **kw)
    return rgs.guard_block(sg, state, False, button, text, "solo", **({"shown": shown} if shown is not None else {}))


class Tags(HTMLParser):
    def __init__(self, markup):
        super().__init__(convert_charrefs=True)
        self.out, self.stack = [], []
        self.feed(markup)

    def handle_starttag(self, tag, attrs):
        self.out.append((tag, dict(attrs), list(self.stack)))
        if tag not in ("input", "br", "img", "meta", "link"):
            self.stack.append((tag, dict(attrs)))

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break


def visible_text(markup):
    """The words a reader sees: what is not hidden, not in a closed fold."""
    markup = markup.replace('id="readguard-settings" hidden', 'id="readguard-settings"')      # the section opens once the app answers

    class Words(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.hide, self.words, self.stack = 0, [], []

        def handle_starttag(self, tag, attrs):
            a = dict(attrs)
            closed = tag == "details" and "open" not in a
            if tag not in ("input", "br", "img", "meta", "link"):
                self.stack.append(("hidden" in a or closed))
                self.hide += 1 if ("hidden" in a or closed) else 0

        def handle_endtag(self, tag):
            if self.stack:
                if self.stack.pop():
                    self.hide -= 1

        def handle_data(self, data):
            if not self.hide and data.strip():
                self.words.append(data.strip())
    w = Words()
    w.feed(markup)
    return " ".join(w.words)


class TestWhatALineRecords(GuardCase):
    """The hook's log: when, the tool, the decision and the session's zone as before, and now the project, the file and its zone."""

    def setUp(self):
        super().setUp()
        self.settings(**{"read-guard": "warn"})
        self.start(self.acme)

    def test_a_read_of_another_zones_file_records_the_project_the_file_and_its_zone(self):
        for _ in range(3):
            self.read(self.birch / "Notes" / "secret.md")
        lines = self.log_lines()
        self.assertEqual(3, len(lines))
        first = lines[0]
        self.assertEqual("Work", first["zone"])
        self.assertEqual("Acme", first["project"])
        self.assertEqual("Zones/Personal/Birch/Notes/secret.md", first["file"])
        self.assertEqual("Personal", first["file_zone"])
        self.assertEqual("Zones", first["part"])
        self.assertEqual("deny", first["decision"])
        self.assertEqual(1, len({l["session"] for l in lines}))             # one session, so the list can fold them
        self.assertEqual(3, len({l["t"] + str(i) for i, l in enumerate(lines)}))

    def test_a_file_in_system_or_in_a_wiki_says_which_part(self):
        self.read(self.root / "System" / "notes.md")
        self.read(self.root / "Wikis" / "Meetings" / "wiki" / "birch-pricing.md")
        out = {l["file"]: l for l in self.log_lines()}
        self.assertEqual("System", out["System/notes.md"]["part"])
        meeting = out["Wikis/Meetings/wiki/birch-pricing.md"]
        self.assertEqual("Wikis", meeting["part"])
        self.assertEqual("Personal", meeting["file_zone"])

    def test_a_file_outside_the_workspace_is_logged_as_outside_and_never_with_its_path(self):
        outside = self.root.parent / "elsewhere" / "private-notes.md"
        outside.parent.mkdir()
        outside.write_text("x")
        self.call("Bash", {"command": "cat %s %s" % (outside, self.birch / "Notes" / "secret.md")})
        text = self.log_text()
        self.assertNotIn("private-notes", text)
        self.assertNotIn(str(outside.parent), text)
        self.assertNotIn(str(self.root), text)                            # never an absolute path of this computer
        self.assertIn('"file": "Zones/Personal/Birch/Notes/secret.md"', text)

    def test_a_line_never_holds_what_a_file_says(self):
        (self.birch / "Notes" / "secret.md").write_text("The renewal floor is a private figure.")
        self.read(self.birch / "Notes" / "secret.md")
        self.assertNotIn("private figure", self.log_text())


class TestWhatAMailLineRecords(GuardCase):
    def test_a_held_back_mail_result_names_the_tool_the_source_and_the_zone_and_nothing_of_the_message(self):
        self.settings(**{"read-guard": "warn", "connector-tools": ["mcp__fakemail__*"]})
        self.start(self.acme)
        threads = [{"id": "t2", "from": "Theo <theo@birch.example>", "to": ["jo@home.example"], "subject": "Birch pricing", "snippet": "The floor is 40"}]
        self.run_hook({"session_id": "c1", "hook_event_name": "PostToolUse", "tool_name": "mcp__fakemail__search", "cwd": str(self.acme),
                       "tool_input": {}, "tool_response": [{"type": "text", "text": json.dumps({"threads": threads})}]}, project_dir=self.acme)
        mail = [l for l in self.log_lines() if l["tool"] == "mcp__fakemail__search"]
        self.assertTrue(mail)
        self.assertEqual("fakemail", mail[0]["source"])
        self.assertEqual("Personal", mail[0]["held_zone"])
        self.assertEqual("Acme", mail[0]["project"])
        for word in ("Theo", "birch.example", "Birch pricing", "The floor"):
            self.assertNotIn(word, self.log_text())


class TestAMailTextIsNeverAFile(GuardCase):
    def test_an_unparsed_result_that_is_a_workspace_path_is_logged_as_no_file(self):
        self.settings(**{"read-guard": "warn", "connector-tools": ["mcp__fakemail__*"]})
        self.start(self.acme)
        path = str(self.birch / "Notes" / "secret.md")
        self.run_hook({"session_id": "c1", "hook_event_name": "PostToolUse", "tool_name": "mcp__fakemail__search", "cwd": str(self.acme),
                       "tool_input": {}, "tool_response": [{"type": "text", "text": path}]}, project_dir=self.acme)
        lines = [l for l in self.log_lines() if l["tool"] == "mcp__fakemail__search"]
        self.assertTrue(lines)
        for l in lines:
            self.assertNotIn("file", l)
            self.assertNotIn("outside", l)
        self.assertNotIn("secret.md", self.log_text())


class TestTheTimeoutCount(GuardCase):
    """How many calls of the last 7 days the guard gave up on because it was slow (#919): `timed_out` in the helper's state,
    always there, 0 when none. Settings draws its line only above 0."""

    def state_now(self, now):
        lib = types.SimpleNamespace(read_guard_dir=lambda: self.state)       # the rest is missing, and read_state() says so quietly
        with mock.patch.object(sg, "guard_module", return_value=None):
            return sg.read_state(self.root, lib, home=self.home, now=now)

    def test_a_late_call_is_counted_and_a_decision_is_not(self):
        self.settings(**{"read-guard": "warn"})
        self.read(self.birch / "Notes" / "secret.md")                         # on time: a decision, not counted
        self.assertEqual(0, self.state_now(dt.datetime.now())["timed_out"])
        self.slow_lib("decide")
        self.read(self.birch / "Notes" / "secret.md")
        self.assertEqual(["deny", "timed out"], [l["decision"] for l in self.log_lines()])
        self.assertEqual(1, self.state_now(dt.datetime.now())["timed_out"])

    def test_only_the_last_seven_days_count(self):
        put_lines = [line(60 * 24 * 8, decision="timed out"), line(60 * 24 * 6, decision="timed out"), line(5, decision="timed out"),
                     line(5, decision="deny"), line(5, decision="error")]
        self.state.mkdir(parents=True, exist_ok=True)
        (self.state / "read-guard.log").write_text("".join(json.dumps({k: v for k, v in l.items() if k != "when"}) + "\n" for l in put_lines))
        state = self.state_now(NOW)
        self.assertEqual(2, state["timed_out"])
        self.assertEqual(["Work"], list(state["would"]))                        # the list is as before: a timeout is no stop
        self.assertEqual(1, len(state["would"]["Work"]))

    def test_with_no_log_the_count_is_there_and_0(self):
        self.assertEqual(0, self.state_now(NOW)["timed_out"])
        self.assertEqual(0, sg.timed_out([]))


class TestATrial(GuardCase):
    """What the app shows of a trial (#1084): `trial` in the helper's state, words and all."""
    NOTHING = "In the last 7 days it would have stopped nothing."

    def state_of(self, mode="warn", now=NOW, **lib):
        lib = types.SimpleNamespace(**dict(dict(read_guard_dir=lambda: self.state, read_guard_mode=lambda ws: mode, settings_readable=lambda ws: True,
                                                service_name=lambda t: "Gmail" if "Gmail" in t else ""), **lib))
        guard = types.SimpleNamespace(check_lines=lambda home: (["is registered"], True))
        with mock.patch.object(sg, "guard_module", return_value=guard), mock.patch.object(sg, "installed_harness", return_value=True):
            return sg.read_state(self.root, lib, home=self.home, now=now)

    def log(self, lines, extra="", name="read-guard.log"):
        self.state.mkdir(parents=True, exist_ok=True)
        (self.state / name).write_text("".join(json.dumps({k: v for k, v in l.items() if k != "when"}) + "\n" for l in lines) + extra, encoding="utf-8")

    def test_one_line_for_each_zone_and_a_list_of_when_tool_and_what_would_happen(self):
        self.log([line(300, session="s1", file="Zones/Personal/Money/Birch loan.md", file_zone="Personal", project="Acme"),
                  line(200, session="s1", file="Zones/Personal/Money/Birch loan.md", file_zone="Personal", project="Acme"),
                  line(100, tool="Grep", decision="confirm", session="s1", file="Zones/Personal/Dana.md", file_zone="Personal"),
                  line(50, tool="mcp__claude_ai_Gmail__search", zone="Ventures", session="s2", source="claude_ai_Gmail", held_zone="Personal"),
                  line(40, decision="allow", session="s2", file="Zones/Work/x.md")])
        got = self.state_of().get("trial")
        self.assertIsNotNone(got)
        self.assertEqual(["In the last 7 days it would have stopped 1 mail or calendar result across 1 session in Ventures.",
                          "In the last 7 days it would have stopped 1 file and asked you about 1 more, across 1 session in Work."], got["lines"])
        self.assertIs(got["unread"], False)
        self.assertEqual([{"zone": "Ventures", "rows": [{"when": "2026-11-23T15:10:00", "zone": "Ventures", "what": "Gmail, would be stopped"}]},
                          {"zone": "Work", "rows": [{"when": "2026-11-23T14:20:00", "zone": "Work", "what": "Grep, would ask you first"},
                                                    {"when": "2026-11-23T12:40:00", "zone": "Work", "what": "Read, would be stopped"}]}], got["zones"])
        for name in ("Birch", "Dana", "Personal", "Acme", "mcp__", "claude_ai"):
            self.assertNotIn(name, json.dumps(got))

    def test_the_sentence_says_what_the_list_says_for_every_mix(self):
        def reads(files, asked, mails, asked_mails):
            out, n = [], 0
            for count, decision, mail in ((files, "deny", 0), (asked, "confirm", 0), (mails, "deny", 1), (asked_mails, "confirm", 1)):
                for _ in range(count):
                    n += 1
                    out.append(line(n, decision=decision, session="s1", **({"tool": "mcp__claude_ai_Gmail__t%d" % n, "held_zone": "Personal"} if mail else {"file": "Zones/Personal/%d.md" % n})))
            return out
        for mix, said in (((2, 0, 0, 0), "stopped 2 files across"), ((0, 1, 0, 0), "asked you about 1 file, across"), ((1, 1, 0, 0), "stopped 1 file and asked you about 1 more, across"),
                          ((0, 0, 1, 2), "stopped 1 mail or calendar result and asked you about 2 more, across"), ((0, 0, 0, 1), "asked you about 1 mail or calendar result, across"),
                          ((2, 0, 0, 1), "stopped 2 files and asked you about 1 mail or calendar result, across"),
                          ((1, 2, 1, 0), "stopped 1 file and 1 mail or calendar result, and asked you about 2 more files, across"),
                          ((1, 1, 0, 1), "stopped 1 file and asked you about 1 more file and 1 mail or calendar result, across"), ((1, 0, 2, 0), "stopped 1 file and 2 mail or calendar results across")):
            with self.subTest(mix):
                self.log(reads(*mix))
                got = self.state_of()["trial"]
                self.assertEqual(["In the last 7 days it would have %s 1 session in Work." % said], got["lines"])
                rows = [r["what"] for r in got["zones"][0]["rows"]]
                self.assertEqual((mix[0] + mix[2], mix[1] + mix[3]), (sum("would be stopped" in r for r in rows), sum("would ask you first" in r for r in rows)))

    def test_one_file_met_both_ways_counts_once_as_its_row_says(self):
        self.log([line(50, session="s1", file="Zones/Personal/Dana.md"), line(5, decision="confirm", session="s1", file="Zones/Personal/Dana.md")])
        got = self.state_of()["trial"]
        self.assertEqual((["In the last 7 days it would have asked you about 1 file, across 1 session in Work."], ["Read, would ask you first"]), (got["lines"], [r["what"] for r in got["zones"][0]["rows"]]))

    def test_the_older_block_of_the_same_file_says_it_too(self):
        would = lambda *kinds: {"Work": [line(n + 1, decision=k) for n, k in enumerate(kinds)]}
        for kinds, said in ((("deny", "deny"), "stopped 2 reads"), (("confirm",), "asked you about 1 read"), (("deny", "confirm"), "stopped 1 read and asked you about 1 more")):
            self.assertEqual(["In the last 7 days it would have %s in Work sessions." % said], sg.would_lines(would(*kinds)))
        self.assertEqual(["In the last 7 days it would have stopped no reads."], sg.would_lines({}))

    def test_a_service_with_no_name_is_a_connected_service(self):
        self.log([line(5, tool="mcp__acme_box__find", session="s1")])
        self.assertEqual("a connected service, would be stopped", (self.state_of().get("trial") or {"zones": [{"rows": [{"what": ""}]}]})["zones"][0]["rows"][0]["what"])

    def test_a_trial_that_met_no_wall_says_nothing_was_stopped(self):
        for lines in (None, [], [line(5, decision="allow")], [line(60 * 24 * 8)]):
            if lines is not None:
                self.log(lines)
            self.assertEqual({"lines": [self.NOTHING], "unread": False, "zones": []}, self.state_of().get("trial"))

    def test_a_log_that_cannot_be_read_never_says_nothing(self):
        cannot = {"lines": ["Garrick cannot read what the trial found."], "unread": True, "zones": []}
        self.log([line(5, decision="allow")], extra='{"t": "2026-11')
        self.assertEqual(cannot, self.state_of().get("trial"))
        (self.state / "read-guard.log").write_bytes(b"\xff\xfe\x00")
        self.assertEqual(cannot, self.state_of().get("trial"))
        self.log([line(5)])
        (self.state / "read-guard.log").chmod(0)
        self.assertEqual(cannot, self.state_of().get("trial"))
        (self.state / "read-guard.log").unlink()
        (self.state / "read-guard.log").mkdir()
        self.assertEqual(cannot, self.state_of().get("trial"))

    def test_a_fault_in_the_words_of_the_trial_never_takes_the_guard_away(self):
        cannot = {"lines": ["Garrick cannot read what the trial found."], "unread": True, "zones": []}
        self.log([line(5, session="s1", file={"a": 1})])
        state = self.state_of()
        self.assertEqual(("warn", cannot), (state["mode"], state["trial"]))

    def test_a_fault_before_the_words_is_no_nothing(self):
        def broken(tool):
            raise ValueError(tool)
        self.log([line(5, session="s1", file="Zones/Personal/Dana.md"), line(6, tool="mcp__birch_drive__read", session="s1")])
        with mock.patch.object(sg, "would_have_stopped", side_effect=ValueError("x")):
            self.assertEqual({"lines": ["Garrick cannot read what the trial found."], "unread": True, "zones": []}, self.state_of()["trial"])
        self.assertIn("There may be more: Garrick cannot read all of what the trial found.", self.state_of(service_name=broken)["trial"]["lines"])

    def test_a_connectors_own_tool_name_is_never_shown_with_a_file_or_without(self):
        self.log([line(5, tool="mcp__birch_drive__read", decision="confirm", session="s1", file="Zones/Personal/Dana.md"),
                  line(9, tool="mcp__claude_ai_Gmail__open", session="s1", file="Zones/Personal/Theo.md", file_zone="Personal")])
        got = self.state_of()["trial"]
        self.assertEqual(["a connected service, would ask you first", "Gmail, would be stopped"], [r["what"] for r in got["zones"][0]["rows"]])
        self.assertNotIn("birch", json.dumps(got))

    def test_a_log_read_in_part_shows_what_it_holds_and_that_there_may_be_more(self):
        self.log([line(5, session="s1", file="Zones/Personal/Dana.md")])
        self.log([], extra="not a line\n", name="read-guard.log.1")
        got = self.state_of().get("trial")
        self.assertIsNotNone(got)
        self.assertEqual(["In the last 7 days it would have stopped 1 file across 1 session in Work.",
                          "There may be more: Garrick cannot read all of what the trial found."], got["lines"])
        self.assertTrue(got["unread"] and got["zones"])

    def test_under_off_and_on_the_state_is_as_it_was(self):
        self.log([line(5, session="s1", file="Zones/Personal/Dana.md", kind="wall")])
        self.assertEqual("enforce", self.state_of("enforce")["mode"])
        self.assertNotIn("trial", self.state_of("enforce"))
        with mock.patch.object(sg, "guard_module", return_value=None):
            state = sg.read_state(self.root, types.SimpleNamespace(read_guard_dir=lambda: self.state, read_guard_mode=lambda ws: "off"), home=self.home, now=NOW)
        self.assertEqual("off", state["mode"])
        self.assertNotIn("trial", state)

    def test_the_document_of_settings_carries_it(self):
        sys.path.insert(0, str(REPO / "template" / "System" / "tools"))
        self.addCleanup(sys.path.remove, str(REPO / "template" / "System" / "tools"))
        import view_settings
        self.log([line(5, session="s1", file="Zones/Personal/Dana.md")])
        state = self.state_of()
        fake = types.SimpleNamespace(read_state=lambda root, lib: state, guard_block=None)
        with mock.patch.object(view_settings, "_extra", side_effect=lambda extras, name, need=(): fake if name == "settings_guard" else None):
            got = view_settings.guard(self.root, REPO / "extras" / "status")
        self.assertEqual(state["trial"], json.loads(json.dumps(got))["state"]["trial"])


class TestTheList(unittest.TestCase):
    def test_a_line_from_0780_for_a_connector_counts_as_a_result_not_a_file(self):
        markup = block([line(5, tool="mcp__fakemail__search")])
        said = " ".join(re.sub(r"<[^>]+>", " ", markup).split())
        self.assertIn("1 mail or calendar result", said)
        self.assertNotIn("1 file", said)

    def test_three_reads_of_one_file_in_one_session_fold_into_one_line_with_a_count(self):
        reads = [line(m, project="Acme", session="s1", file="Zones/Personal/Birch/Notes/secret.md", file_zone="Personal", part="Zones")
                 for m in (5, 30, 90)]
        markup = block(reads)
        items = re.findall(r"<li class=\"rgread\".*?</li>", markup, re.S)
        self.assertEqual(1, len(items))
        said = visible_text(items[0]) if False else re.sub(r"<[^>]+>", " ", items[0])
        said = " ".join(said.split())
        for part in ("23 Nov 15:55", "Acme", "Zones/Personal/Birch/Notes/secret.md", "Personal", "3 times"):
            self.assertIn(part, said)
        self.assertIn("1 file across 1 session in Work", re.sub(r"<[^>]+>", "", markup))        # files and sessions, never reads

    def test_two_sessions_and_two_files_are_counted_as_such(self):
        markup = block([line(5, session="s1", project="Acme", file="Zones/Personal/Birch/Notes/a.md", file_zone="Personal", part="Zones"),
                        line(6, session="s2", project="Acme", file="Zones/Personal/Birch/Notes/a.md", file_zone="Personal", part="Zones"),
                        line(7, session="s2", project="Acme", file="Zones/Personal/Birch/Notes/b.md", file_zone="Personal", part="Zones")])
        self.assertIn("3 files across 2 sessions in Work", re.sub(r"<[^>]+>", "", markup))

    def test_a_mail_line_shows_the_tool_and_the_zone_held_back_and_nothing_else(self):
        markup = block([line(5, tool="mcp__claude_ai_Acmemail__search", service="Acmemail", session="s1", project="Acme", held_zone="Personal")])
        item = re.search(r"<li class=\"rgread\".*?</li>", markup, re.S).group(0)
        said = " ".join(re.sub(r"<[^>]+>", " ", item).split())
        self.assertIn("Acmemail, a mail or calendar result", said)                   # the service by its plain name (#683)
        self.assertNotIn("mcp__", said)
        self.assertIn("Personal", said)
        markup = block([line(5, tool="mcp__claude_ai_Acmemail__search", session="s1", project="Acme", held_zone="Personal")])
        self.assertNotIn("mcp__", markup)                                             # a line with no name says "a connected service"

    def test_a_line_written_by_0780_still_shows_with_not_recorded_in_place_of_the_file(self):
        markup = block([line(5, tool="Bash")])
        item = re.search(r"<li class=\"rgread\".*?</li>", markup, re.S).group(0)
        said = " ".join(re.sub(r"<[^>]+>", " ", item).split())
        self.assertIn("not recorded", said)
        self.assertIn("23 Nov 15:55", said)

    def test_a_file_outside_the_workspace_says_so(self):
        markup = block([line(5, session="s1", project="Acme", outside=True)])
        self.assertIn("outside the workspace", re.sub(r"<[^>]+>", "", markup))

    def test_a_file_in_system_or_a_wiki_says_which_part(self):
        markup = block([line(5, session="s1", project="Acme", file="System/notes.md", part="System"),
                        line(6, session="s1", project="Acme", file="Wikis/Meetings/wiki/x.md", part="Wikis", file_zone="Personal")])
        said = re.sub(r"<[^>]+>", " ", markup)
        self.assertIn("System/notes.md", said)
        self.assertIn("System", said)
        self.assertIn("Wikis/Meetings/wiki/x.md", said)

    def test_the_list_never_holds_a_file_s_contents(self):
        self.assertNotIn("content", block([line(5, session="s1", project="Acme", file="Zones/Personal/a.md", file_zone="Personal", part="Zones")]).lower().replace("contents", "x"))


class TestTheWallsOfTheList(unittest.TestCase):
    """The page can be read from any session, so the list fails closed (#674 review W1, W2): a file is named, with its project, only when
    it is in an open zone, in System/ or in Wikis/Knowledge. Two walled zones and one open."""

    LINES = [line(5, session="s1", project="Acme", file="Zones/Personal/Birch/Notes/secret.md", file_zone="Personal", part="Zones"),
             line(6, session="s1", project="Acme", file="Zones/Ventures/Cedar/Cedar.md", file_zone="Ventures", part="Zones"),
             line(7, session="s1", project="Acme", file="Zones/Work/Acme/Acme.md", file_zone="Work", part="Zones"),
             line(8, session="s1", project="Acme", file="System/notes.md", part="System"),
             line(9, session="s1", project="Acme", file="Wikis/Knowledge/wiki/standard.md", part="Wikis"),
             line(10, session="s1", project="Acme", file="Zones/Mystery/x.md", part="Zones"),
             line(11, session="s1", project="Acme", file="Zones/Unknown/y.md", file_zone="Unknown", part="Zones")]
    WALLED = {"Work": True, "Personal": True, "Ventures": False}

    def drawn(self):
        import html
        return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", block(self.LINES, shown={"walled": self.WALLED}))).split())

    def test_a_walled_zones_file_is_not_named_nor_its_zone_nor_the_project(self):
        said = self.drawn()
        for hidden in ("secret.md", "Acme.md", "Birch", "Zones/Mystery", "Zones/Unknown", "Unknown"):
            self.assertNotIn(hidden, said)
        self.assertEqual(4, said.count("a file behind another zone's wall"))        # two walled, one with no zone, one unknown

    def test_an_open_zone_system_and_the_knowledge_wiki_are_named(self):
        said = self.drawn()
        for shown in ("Zones/Ventures/Cedar/Cedar.md", "System/notes.md", "Wikis/Knowledge/wiki/standard.md"):
            self.assertIn(shown, said)

    def test_with_no_flags_known_nothing_of_a_zone_is_named(self):
        said = " ".join(re.sub(r"<[^>]+>", " ", block(self.LINES, shown={})).split())
        self.assertNotIn("Cedar.md", said)
        self.assertIn("System/notes.md", said)

    def test_a_mail_line_names_the_held_zone_only_when_it_is_open(self):
        for zone, named in (("Personal", False), ("Ventures", True)):
            markup = block([line(5, tool="mcp__fakemail__search", session="s1", source="fakemail", held_zone=zone)], shown={"walled": self.WALLED})
            self.assertEqual(named, ("held back from %s" % zone) in markup, zone)


class TestTheSection(unittest.TestCase):
    def test_it_names_the_guard_once_with_one_question_mark(self):
        markup = block([])
        shown = visible_text(markup)
        self.assertEqual(1, shown.count("Read guard"))
        tags = Tags(markup.replace('id="readguard-settings" hidden', 'id="readguard-settings"'))
        visible_buttons = [t for t in tags.out if t[0] == "button" and "qhelp" in (t[1].get("class") or "")
                           and not any("hidden" in a or (tg == "details") for tg, a in t[2])]
        self.assertEqual(1, len(visible_buttons))

    def test_one_sentence_says_what_it_protects(self):
        self.assertIn("The assistant does not read what sits behind the wall of another zone.", visible_text(block([])))      # #681

    def test_three_choices_each_with_its_consequence(self):
        markup = block([], mode="off")
        for value, name, said in (("off", "Off", "Nothing is checked when the assistant reads."),
                                  ("warn", "Watch", "Nothing is stopped. For a week, you see what would have been."),
                                  ("enforce", "On", "Reads behind another wall are stopped.")):
            self.assertRegex(markup, r'<input type="radio" name="rg-mode" value="%s"' % value)
            self.assertIn("<b>%s</b>" % name, markup)
            self.assertIn(said, markup)
        self.assertRegex(markup, r'<input type="radio" name="rg-mode" value="off" checked>')
        self.assertNotIn("Watch only", markup)

    def test_how_it_is_installed_is_behind_the_question_mark(self):
        markup = block([])
        self.assertIn(rgs.HELP_TEXT, re.search(r'id="help-readguard".*?</p>', markup, re.S).group(0))        # #681's text, behind the "?"
        self.assertNotIn(rgs.HELP_TEXT, visible_text(markup))

    def test_across_a_wall_is_on_the_page_only_under_on_with_a_line_for_each_choice(self):
        for mode, shown in (("off", False), ("warn", False), ("enforce", True)):
            markup = block([], mode=mode)
            self.assertEqual(shown, 'data-rg="cross"' in markup, mode)                # not drawn at all under Off and Watch (#683)
            self.assertEqual(shown, "Across a wall" in markup, mode)
            self.assertNotIn("Once you choose On", markup)
        on = block([], mode="enforce")
        self.assertIn("<b>Refuse</b><small>Every read across a wall is stopped.</small>", on)
        self.assertIn("<b>Ask me</b><small>You decide each time, for one session.</small>", on)
        self.assertRegex(on, r'name="rg-cross" value="deny" checked')

    def test_the_connected_services_are_in_a_closed_fold_named_for_them_under_watch_and_on(self):
        services = [{"name": "Gmail", "choice": "check", "patterns": ["mcp__*Gmail*"], "unmatched": False},
                    {"name": "Weather", "choice": "", "patterns": [], "unmatched": True}]
        for mode in ("warn", "enforce"):
            markup = block([], mode=mode, services=services)
            fold = re.search(r'<details class="rgadv rgsvcs"(?P<open>[^>]*)>(?P<body>.*?)</details>', markup, re.S)
            self.assertIsNotNone(fold, mode)
            self.assertNotIn(" open", fold.group("open"))
            self.assertIn('<span id="rg-services-name">Connected services (1 not decided)</span>', fold.group("body"))
            self.assertNotIn("Advanced", markup)
            self.assertNotRegex(markup, r"mcp__|\*")                                 # no pattern, no tool name, anywhere
        self.assertNotIn("rg-services", block([], mode="off", services=services))   # not on the page under Off
        self.assertNotIn("not decided", block([], mode="warn", services=services[:1]))

    def test_codex_keeps_its_one_line_in_place_of_the_services(self):
        state = dict(STATE, services=[{"name": "Gmail", "choice": "check", "patterns": ["mcp__*Gmail*"], "unmatched": False}])
        markup = rgs.guard_block(sg, state, True, button, text, "solo", OPEN)
        self.assertIn(sg.CODEX_LINE, markup)
        self.assertNotIn("rg-services", markup)


if __name__ == "__main__":
    unittest.main()

