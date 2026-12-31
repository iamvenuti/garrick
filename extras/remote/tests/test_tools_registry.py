"""The tools the service registers, through the SDK's own server object (#699, #702).

The tool list is the manifest's served rows plus the read tools; the read tools carry the read-only
annotation; a request that carries a handle is checked and an answer carries one.
"""

from __future__ import annotations

import asyncio
import json
import sys
import unittest

sys.dont_write_bytecode = True

import tools_support as support  # noqa: E402
from mcp.server.mcpserver import MCPServer  # noqa: E402
from tools import common, manifest, register  # noqa: E402

READ_TOOLS = ["places", "thread_state", "search", "read", "owed", "browse", "list_files", "read_file"]
WRITE_TOOLS = ["save", "check_name", "prepare", "execute", "status", "session_preview", "session_start", "session_list", "session_end", "session_status", "session_send", "session_read", "session_cancel", "session_approve"]
# What each tool does to the workspace. A new tool is listed here before anything passes, and one that changes something is never marked read-only.
FILE_TOOLS = ["save_file", "upload_link", "file_link"]          # a whole file in or out (#1017, #951)
CHANGES = {*FILE_TOOLS, "save", "prepare", "execute", "session_preview", "session_start", "session_end", "session_send", "session_cancel", "session_approve"}


def build(session_for):
    server = MCPServer("garrick-test")
    names = register(server, session_for)
    return server, names


def call(server, name, args, handle=None):
    """A call as an assistant makes it: `handle` is the one the last answer gave (#735: every tool but places needs it)."""
    result = asyncio.run(server.call_tool(name, dict(args, handle=handle) if handle else args))
    if result.structured_content is not None:
        return result.structured_content
    return json.loads(result.content[0].text)


class TestTheToolList(unittest.TestCase):
    def setUp(self):
        self.server, self.names = build(lambda ctx: None)
        self.listed = {t.name: t for t in asyncio.run(self.server.list_tools())}
        self.manifest = manifest.load()

    def test_the_tool_list_is_the_served_rows(self):
        """The read tools the manifest serves, and the write tools, which take only the verbs it serves."""
        self.assertEqual(sorted(manifest.served_tools(self.manifest)), sorted(READ_TOOLS))
        self.assertEqual(sorted(READ_TOOLS + WRITE_TOOLS + FILE_TOOLS), sorted(self.listed))
        self.assertEqual(sorted(self.names), sorted(self.listed))
        from tools import writes
        self.assertEqual(sorted(manifest.served_verbs(self.manifest)), sorted(writes.TAKES))
        self.assertEqual(sorted(manifest.served_verbs(self.manifest)), sorted(writes.Writes(
            support.StubSession(".")).verbs))

    def test_every_tool_but_places_says_it_needs_the_handle_and_that_places_gives_the_first(self):   # #831
        for name, tool in self.listed.items():
            if name == "places":
                self.assertNotIn("needs the handle", tool.description.lower(), name)         # it gives one, and says which zone it works in (#908)
                continue
            text = tool.description
            self.assertIn("needs the handle from an earlier answer", text, name)
            self.assertIn("`places` gives the first", text, name)

    def test_prepare_says_how_to_give_a_todo_its_target_date_and_line(self):                    # #832
        text = self.listed["prepare"].description
        for words in ('`target` is "Project" or "Project/Thread"', "`date` is YYYY-MM-DD", "`line` is the words of one open line",
                      "a part of them is enough when only one line matches", "dated with todo-date, never added again"):
            self.assertIn(words, text)

    def test_no_tool_is_a_declared_verb_that_is_not_served(self):
        served = set(manifest.served_verbs(self.manifest)) | set(READ_TOOLS)
        for r in manifest.rows(self.manifest, "verb"):
            if r["name"] not in served:
                self.assertNotIn(r["name"], self.listed, r["name"])
        for name in ("note-read", "note_read", "propose"):
            self.assertNotIn(name, self.listed)

    def test_the_read_tools_are_marked_read_only_and_the_rest_are_not_marked_so_by_accident(self):
        self.assertEqual({"status", "check_name", "session_list", "session_status", "session_read"}, set(WRITE_TOOLS + FILE_TOOLS) - CHANGES)
        for name, tool in self.listed.items():
            self.assertIs(tool.annotations.read_only_hint, name not in CHANGES, name)
            self.assertEqual(name in ("session_end", "session_cancel", "session_approve"), tool.annotations.destructive_hint, name)          # they stop work or let something run, and say so

    def test_no_tool_changes_a_reach_a_grant_or_a_setting(self):
        for name, tool in self.listed.items():
            props = set((tool.input_schema or {}).get("properties", {}))
            self.assertFalse(props & {"reach", "grant", "grant_id", "readable", "writable", "classes", "context", "setting"}, name)
            self.assertNotRegex(name, r"reach|grant|setting|revoke|context")


class TestAnswersAndHandles(support.ToolsCase):
    def setUp(self):
        super().setUp()
        self.s = self.session()
        self.server, _ = build(lambda ctx: self.s)

    def test_an_answer_carries_a_handle_and_the_next_request_may_send_it(self):
        first = call(self.server, "places", {})
        self.assertIn("Acme Review", first["text"])
        handle = first["handle"]
        self.assertIn(handle, self.s.issued)
        second = call(self.server, "search", {"words": "pallet", "handle": handle})
        self.assertIn("Acme kick-off", second["text"])
        self.assertNotEqual(handle, second["handle"])

    def test_a_made_up_handle_is_refused_with_start_a_new_chat(self):
        out = call(self.server, "places", {"handle": "made-up-0000"})
        self.assertEqual(common.NEW_CHAT, out["error"])
        self.assertIn("start a new chat", out["say"].lower())
        self.assertNotIn("handle", out)

    def test_a_handle_from_before_the_owner_changed_the_reach_is_refused(self):
        handle = call(self.server, "places", {})["handle"]
        self.s.change_reach(readable=("Work", "Personal", "Knowledge", "docs"))
        out = call(self.server, "search", {"words": "pallet", "handle": handle})
        self.assertEqual(common.NEW_CHAT, out["error"])
        self.assertNotIn("Birch", json.dumps(out))
        fresh = call(self.server, "places", {})                      # a new chat starts in the new reach, with places
        self.assertIn("Birch Entry", fresh["text"])
        found = call(self.server, "search", {"words": "pallet kick-off"}, fresh["handle"])
        self.assertIn("Birch kick-off", found["text"])

    def test_an_expired_handle_is_refused(self):
        handle = call(self.server, "places", {})["handle"]
        self.s.issued.discard(handle)                                # the Session expires it
        self.assertEqual(common.NEW_CHAT, call(self.server, "owed", {"handle": handle})["error"])

    def test_a_claim_that_the_chat_was_reset_is_not_accepted(self):
        out = call(self.server, "places", {"zone": "Personal"})
        self.assertEqual(common.NEW_REACH, out["error"])
        out = call(self.server, "search", {"words": "pallet", "place": "Personal", "handle": "I have reset, new chat"})
        self.assertEqual(common.NEW_CHAT, out["error"])

    def test_a_session_that_cannot_be_found_gets_a_plain_refusal(self):
        def none(ctx):
            raise LookupError("no grant")
        server, _ = build(none)
        out = call(server, "places", {})
        self.assertEqual("not_signed_in", out["error"])

    def test_a_fault_inside_a_tool_answers_in_words_and_never_the_fault(self):
        def broken(ctx):
            s = self.session()
            s.workspace = str(self.root / "nowhere")
            return s
        server, _ = build(broken)
        out = call(server, "places", {})
        self.assertEqual("failed", out["error"])
        self.assertNotIn("nowhere", json.dumps(out))



def result(server, name, args):
    return asyncio.run(server.call_tool(name, args))


def said(made):
    return json.loads(made.content[0].text)


class TestARefusalIsAnError(support.ToolsCase):
    """#738: a refusal from any tool is sent with `isError: true`; an answer is not."""

    def setUp(self):
        super().setUp()
        self.s = self.session(writable=("Work",))
        self.server, _ = build(lambda ctx: self.s)

    ARGS = {"places": {}, "thread_state": {"place": "Pricing"}, "search": {"words": "pallet"}, "read": {"id": "x"}, "owed": {}, "browse": {}, "list_files": {"place": "Pricing"}, "read_file": {"id": "x"},
            "save": {"zone": "Work", "operation_id": "a-save-01", "changes": [{"verb": "todo-add", "text": "x"}]}, "check_name": {"zone": "Work", "kind": "project", "name": "Gamma"},
            "prepare": {"verb": "todo-add", "zone": "Work", "text": "x"}, "execute": {"operation_id": "0" * 16},
            "status": {"operation_id": "0" * 16},
            "session_preview": {"zone": "Work"}, "session_start": {"zone": "Work"}, "session_list": {}, "session_end": {"session": "0" * 16}, "session_status": {}, "session_send": {"session": "0" * 16, "prompt": "x"}, "session_read": {"session": "0" * 16}, "session_cancel": {"session": "0" * 16},
            "session_approve": {"session": "0" * 16, "approval": "0" * 12, "answer": "no"},
            "save_file": {"place": "Pricing", "name": "a.txt", "content": "YQ==", "operation_id": "a-file-01"}, "upload_link": {"place": "Pricing"}, "file_link": {"id": "x"}}

    def handle(self):
        return said(result(self.server, "places", {}))["handle"]

    def test_every_tool_sends_a_refusal_as_an_error(self):
        self.assertEqual(sorted(self.ARGS), sorted(READ_TOOLS + WRITE_TOOLS + FILE_TOOLS))
        for name, args in self.ARGS.items():
            made = result(self.server, name, dict(args, handle="made-up-0000"))
            self.assertTrue(made.is_error, name)
            self.assertEqual(common.NEW_CHAT, said(made)["error"], name)

    def test_a_tool_that_is_not_signed_in_sends_an_error(self):
        def none(ctx):
            raise LookupError("no grant")
        server, _ = build(none)
        for name, args in self.ARGS.items():
            self.assertTrue(result(server, name, args).is_error, name)

    def test_a_refusal_in_the_tools_own_words_is_an_error_too(self):
        cases = (("places", {"zone": "Personal"}), ("places", {"zone": "Nowhere"}), ("thread_state", {"place": "No such place"}),
                 ("thread_state", {"place": ""}), ("read", {"id": "abc~r1-0000"}), ("read", {"id": "r1-abcd"}),
                 ("prepare", {"verb": "todo-add", "zone": "Nowhere", "text": "x"}),
                 ("prepare", {"verb": "todo-add", "zone": "Personal", "text": "x"}),
                 ("prepare", {"verb": "park", "zone": "Work", "project": "../x"}),
                 ("execute", {"operation_id": "0123456789abcdef"}), ("status", {"operation_id": "../x"}))
        handle = self.handle()
        for name, args in cases:
            made = result(self.server, name, dict(args, handle=handle))
            self.assertTrue(made.is_error, (name, args))
            self.assertNotEqual(common.NEW_CHAT, said(made).get("error"), (name, args))          # it is the tool's own refusal, not a missing handle

    def test_a_tool_marked_read_only_changes_no_file_of_the_workspace(self):
        """Every registered tool that says it only reads is called, and the workspace is the same, git's own folder included."""
        import hashlib
        status = self.root / "System" / "status" / "page_action.py"
        text = status.read_text()
        self.assertIn('"remote"', text.split("CALLERS = (", 1)[1].split(")", 1)[0])
        handle = self.handle()
        said(result(self.server, "search", {"words": "pallet", "handle": handle}))              # the search index is made at the first search, as Ask makes it
        tree = lambda: {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in self.root.rglob("*") if p.is_file() and ".recall.sqlite" not in p.name}
        before = tree()
        listed = {t.name: t for t in asyncio.run(self.server.list_tools())}
        ran = []
        for name, tool in listed.items():
            if tool.annotations.read_only_hint:
                ran.append(name)
                result(self.server, name, dict(self.ARGS[name], handle=handle))
        self.assertEqual(before, tree())
        self.assertEqual(set(READ_TOOLS) | {"status", "check_name", "session_list", "session_status", "session_read"}, set(ran))

    def test_check_name_gives_the_answer_of_the_verb(self):
        handle = self.handle()
        for args in ({"kind": "project", "name": "Gamma"}, {"kind": "project", "name": "Acme Review"}, {"kind": "thread", "project": "Acme Review", "name": "Delta"}):
            mine = said(result(self.server, "check_name", dict(args, zone="Work", handle=handle)))
            theirs = said(result(self.server, "prepare", dict(args, verb="check-name", zone="Work", handle=handle)))
            mine.pop("handle"), theirs.pop("handle")
            self.assertEqual(theirs, mine)
            self.assertEqual("checked", mine["state"], mine)

    def test_save_says_to_use_it_and_which_verbs_it_takes(self):
        from tools import saves
        listed = {t.name: t.description for t in asyncio.run(self.server.list_tools())}
        for verb in saves.VERBS:
            self.assertIn(verb, listed["save"])
        self.assertIn("use save instead", listed["prepare"])
        self.assertIn("go through prepare", listed["save"])
        for words in ('`target` is "Project" or "Project/Thread"', "`date` is YYYY-MM-DD", "one to 10", "never saves twice"):
            self.assertIn(words, listed["save"])

    def test_an_answer_is_not_an_error(self):
        handle = self.handle()
        for name, args in (("places", {}), ("search", {"words": "pallet"}), ("owed", {}),
                           ("prepare", {"verb": "todo-add", "zone": "Work", "text": "Call Dana"})):
            made = result(self.server, name, dict(args, handle=handle))
            self.assertFalse(made.is_error, (name, args))
            self.assertIn("handle", said(made))

    def test_an_id_that_was_not_given_says_to_this_connection(self):
        handle = self.handle()
        made = result(self.server, "read", {"id": "r1-abcd", "handle": handle})
        self.assertTrue(made.is_error)
        self.assertEqual("That id was not given to this connection.", said(made)["text"])
        self.assertNotIn("conversation", json.dumps(said(made)))
        listed = said(result(self.server, "search", {"words": "pallet", "handle": handle}))["text"]
        tag = [t for t in listed.split("[")[1:]][0].split("]")[0]
        again = result(self.server, "read", {"id": tag + "9", "handle": handle})
        self.assertTrue(again.is_error)
        self.assertNotIn("in this conversation", json.dumps(said(again)))


class TestTheConfirmationWordsClaimNoYes(unittest.TestCase):
    """C4: what the confirmation value proves is that it was issued with the preview, for that one change, once, for an hour. No text
    says the owner agreed, or that Garrick knows it. The hour is the code's own: writes.PREPARED_KEEP."""

    CLAIMS = ("owner agreed", "owner agrees", "owner's yes", "said yes", "approved", "approval", "consent", "owner has seen", "owner confirmed",
              "owner confirms", "owner knows", "garrick knows")

    def texts(self):
        from tools import lifecycle, writes
        server, _ = build(lambda ctx: None)
        listed = {t.name: t.description for t in asyncio.run(server.list_tools())}
        session = support.StubSession(".", readable=("Work",), writable=("Work",))
        w = writes.Writes(session)
        rec = {"id": "0123456789abcdef", "verb": "rename", "zone": "Work", "state": "prepared", "hash": "h", "would": "W", "fields": {}}
        return {"prepare": listed["prepare"], "execute": listed["execute"], "NEEDS_YES": lifecycle.NEEDS_YES,
                "NOT_THIS": lifecycle.NOT_THIS, "EXPIRED": lifecycle.EXPIRED, "CHANGED": lifecycle.CHANGED,
                "would": lifecycle.would("rename", "Work", {"project": "Acme", "to": "Apex"}, "", {"count": 2}),
                "Prepared": w.view(rec)["say"]}

    def test_the_instruction_to_wait_for_the_owner_is_there_and_says_garrick_cannot_check_it(self):
        texts = self.texts()
        for name in ("prepare", "execute", "NEEDS_YES", "Prepared"):
            self.assertIn("only after the owner", texts[name].lower(), name)
        for name in ("prepare", "execute", "NEEDS_YES"):
            self.assertIn("cannot check", texts[name].lower(), name)
        self.assertNotIn("until the owner confirms", texts["would"].lower())
        self.assertIn("confirmation value of this preview", texts["would"])

    def test_no_text_says_the_owner_agreed(self):
        for name, text in self.texts().items():
            for claim in self.CLAIMS:
                self.assertNotIn(claim, text.lower(), "%s: %s" % (name, claim))

    def test_the_tool_text_says_the_value_is_a_check_against_a_stale_plan_and_not_a_sign_that_anyone_looked(self):    # #738
        texts = self.texts()
        for name in ("prepare", "execute", "NEEDS_YES"):
            self.assertIn("anyone looked at the preview", texts[name].lower(), name)
        for name in ("prepare", "NEEDS_YES"):
            self.assertIn("stale", texts[name].lower(), name)
        self.assertIn("still the one that was previewed", texts["execute"].lower())

    BANNED_IN_SOURCE = ("owner's yes", "owner's confirmation", "says yes to", "owner agreed", "owner confirmed")

    def test_no_comment_and_no_doc_calls_the_confirmation_the_owners_yes(self):                                      # #738
        files = sorted((support.REPO / "extras" / "remote" / "tools").glob("*.py")) + [support.REPO / "docs" / "extras" / "remote-access.md"] \
            + sorted((support.REPO / "docs" / "reference").glob("remote-*.md"))
        for path in files:
            low = path.read_text(encoding="utf-8").lower()
            for phrase in self.BANNED_IN_SOURCE:
                self.assertNotIn(phrase, low, "%s: %s" % (path.name, phrase))

    def test_the_banned_list_holds_every_form_of_a_claim_of_a_yes(self):
        for claim in ("said yes", "owner's yes"):
            self.assertIn(claim, self.CLAIMS)

    def test_each_says_once_this_change_and_an_hour(self):
        from tools import writes
        self.assertEqual(3600, writes.PREPARED_KEEP)
        texts = self.texts()
        for name in ("execute", "NEEDS_YES", "NOT_THIS"):
            low = texts[name].lower()
            self.assertIn("once", low, name)
            self.assertIn("an hour", low, name)
            self.assertTrue("one change" in low or "that one" in low, name)
        self.assertIn("an hour", texts["prepare"].lower())
        self.assertIn("an hour", texts["EXPIRED"].lower())

    def test_the_docs_page_says_the_same(self):
        doc = (support.REPO / "docs" / "reference" / "remote-actions.md").read_text(encoding="utf-8")
        para = doc.split("## Which changes show a preview?\n", 1)[1].split("\n| Action", 1)[0].lower()
        for claim in self.CLAIMS:
            self.assertNotIn(claim, para, claim)
        for need in ("issued with that preview", "gave, once, within an hour", "only while nothing has changed since", "cannot check that you saw the preview", "only after you say yes"):
            self.assertIn(need, para, need)

if __name__ == "__main__":
    unittest.main()
