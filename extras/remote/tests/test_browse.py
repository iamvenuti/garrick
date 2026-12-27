"""`browse`: what a chat can open, by name, a few lines at a time (#1019).

Run with the extra's runtime:  python -m unittest test_browse       (from extras/remote/tests)

The fixture is that of test_several_zones. Here: what each place lists, the most lines of an answer, and what is never named and never counted.
"""
from __future__ import annotations

import os
import re
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_several_zones import Zones, write  # noqa: E402
from tools import browse, common, reads, registry  # noqa: E402

REPO = Path(__file__).resolve().parents[3]
LINE = re.compile(r"(?m)^\[([0-9a-f]{12}~[fr][0-9a-f-]+)\] (.*)$")


class Browsing(Zones):
    def setUp(self):
        super().setUp()
        self.gid = self.grant(held=("Work", "Personal", "Home"))
        self.srv = self.server(self.gid)
        self.h = self.chat(self.srv, "Work")
        self.wiki = self.root / "Wikis" / "Meetings" / "wiki"
        self.library = self.root / "Wikis" / "Knowledge" / "wiki"
        self.project = self.root / "Zones" / "Work" / "Acme Review"

    def look(self, place=None, offset=None, h=None):
        return self.call(self.srv, "browse", {k: v for k, v in (("place", place), ("offset", offset)) if v is not None}, h or self.h)

    def meeting(self, name, zone, day="2026-10-02", folder="sources"):
        lines = {"none": "", "two": "zone: [Work, Personal]\n"}.get(zone, "zone: %s\n" % zone)
        write(self.wiki / folder / (name + ".md"), "---\ntitle: %s\ndate: %s\n%s---\n\n# %s\n\nText.\n" % (name, day, lines, name))

    def page(self, rel, title=None, extra=""):
        write(self.library / rel, "---\ntitle: %s\n%s---\n\nText.\n" % (title or Path(rel).stem, extra))

    def titles(self, out):
        return [m[1].split(" | ")[1 if re.match(r"\d{4}-", m[1]) else 0] for m in LINE.findall(out["text"])]

    def id_of(self, out, name):
        return next(i for i, rest in LINE.findall(out["text"]) if name in rest)


class WhatItLists(Browsing):
    def test_with_no_place_it_names_the_projects_and_both_wikis(self):
        text = self.look()["text"]
        for line in ("Acme Review | project | ", "Meetings | the meetings of Work, newest first", "Knowledge | the library, by folder"):
            self.assertIn("\n" + line, text)
        for far in ("Birch", "Cedar", "Personal", "Home"):
            self.assertNotIn(far, text)
        self.assertEqual(text, self.look("Work")["text"])

    def test_a_project_has_its_threads_then_its_folders_then_its_files_and_each_opens(self):
        write(self.project / "Sources" / "Letters" / "Brief.txt", "PLAIN brief")
        write(self.project / "Quote.txt", "PLAIN quote")
        write(self.project / "Threads" / "Pricing" / "Table.csv", "a,b")
        out = self.look("Acme Review")
        lines = out["text"].splitlines()[1:]
        self.assertIn("Acme Review/Pricing | thread", lines)
        kinds = [("thread" if ln.endswith("| thread") else "folder" if " | folder | " in ln else "file") for ln in lines]
        self.assertEqual(sorted(kinds, key=("thread", "folder", "file").index), kinds)
        self.assertNotIn("Table.csv", out["text"])
        self.assertIn("Table.csv", self.look("Acme Review/Pricing")["text"])
        sources = self.look(self.id_of(out, "Sources"))
        self.assertIn("Letters | folder | 1 file", sources["text"])
        letters = self.look(self.id_of(sources, "Letters"))
        self.assertEqual(["Brief.txt"], self.titles(letters))
        self.assertIn("PLAIN brief", self.call(self.srv, "read_file", {"id": self.id_of(letters, "Brief")}, self.h)["text"])
        self.assertEqual({"text": browse.A_FILE}, self.look(self.id_of(letters, "Brief")))

    def test_knowledge_goes_down_into_a_folder_and_a_page_is_read_by_its_id(self):
        self.page("concepts/passkeys.md", "Passkeys in short")
        self.page("concepts/deep/tokens.md", "Tokens")
        out = self.look("Knowledge")
        self.assertIn("] concepts | folder | ", out["text"])
        folder = self.look(self.id_of(out, "concepts"))
        self.assertIn("] deep | folder | 1 page", folder["text"])
        rid = self.id_of(folder, "Passkeys in short")
        self.assertIn("Passkeys in short", self.call(self.srv, "read", {"id": rid}, self.h)["text"])
        self.assertEqual(["Tokens"], self.titles(self.look(self.id_of(folder, "deep"))))

    def test_meetings_are_those_of_the_chats_zone_newest_first(self):
        self.meeting("Older call", "Work", "2026-11-01")
        self.meeting("Newer call", "Work", "2026-11-20", "elsewhere")
        got = self.titles(self.look("Meetings"))
        self.assertEqual(["Newer call", "Older call"], got[:2])
        rid = self.id_of(self.look("Meetings"), "Newer call")
        self.assertIn("Newer call", self.call(self.srv, "read", {"id": rid}, self.h)["text"])

    def test_an_answer_has_twenty_lines_at_most_and_says_how_to_go_on(self):
        for n in range(45):
            self.page("many/page %02d.md" % n)
        folder = self.id_of(self.look("Knowledge"), "many")
        got, at = [], 0
        for left in (25, 5, 0):
            text = self.look(folder, at)["text"]
            got += [m[1] for m in LINE.findall(text)]
            at += browse.MOST
            self.assertIn("45 lines", text)
            self.assertEqual(bool(left), "%d left: call browse again with the same place and offset %d." % (left, at) in text)
        self.assertEqual(["page %02d" % n for n in range(45)], got)
        self.assertIn("That is all there is", self.look(folder, 60)["text"])
        for n in range(25):
            write(self.project / "Many" / ("part %02d.txt" % n), "x")
        many = self.look(self.id_of(self.look("Acme Review"), "Many"))
        self.assertEqual(20, len(LINE.findall(many["text"])))
        self.assertIn("5 left", many["text"])


class WhatItNeverNames(Browsing):
    def test_a_page_of_another_zone_of_none_or_of_several_changes_no_number_and_no_order(self):
        for n in range(23):
            self.meeting("Call %02d" % n, "Work", "2026-11-%02d" % (n + 1))
        plain = lambda out: re.sub(r"\[[^\]]*\]", "[]", out["text"])
        before = [plain(self.look("Meetings", at)) for at in (0, 20)]
        for name, zone in (("FAR walled", "Personal"), ("FAR open", "Home"), ("FAR none", "none"), ("FAR two", "two"), ("FAR made up", "Nowhere")):
            for day in ("2026-12-30", "2026-11-10", "2020-01-01"):
                self.meeting("%s %s" % (name, day), zone, day)
        self.assertEqual(before, [plain(self.look("Meetings", at)) for at in (0, 20)])
        self.assertNotIn("FAR", before[0])
        self.assertIn("FAR walled", self.look("Meetings", h=self.chat(self.srv, "Personal"))["text"])

    def test_raw_inboxes_archives_instruction_files_dot_files_and_links_out_are_not_there(self):
        self.page("concepts/passkeys.md", "Passkeys")
        self.look("Knowledge")
        before = re.sub(r"\[[^\]]*\]", "[]", self.look("Knowledge")["text"])
        for rel in ("raw/HIDE.md", "concepts/raw/HIDE.md", "Inbox/HIDE.md", "Archive/HIDE.md", "concepts/archive/HIDE.md", "AGENTS.md", "concepts/CLAUDE.md", ".HIDE.md", "concepts/.d/HIDE.md"):
            self.page(rel, "HIDE")
        self.page("concepts/labelled.md", "HIDE", "zone: Personal\n")
        far = self.root / "Zones" / "Personal"
        (self.library / "HIDElink").symlink_to(far)
        (self.library / "HIDElink.md").symlink_to(next(far.glob("*/*.md")))
        self.assertEqual(before, re.sub(r"\[[^\]]*\]", "[]", self.look("Knowledge")["text"]))
        for rel in ("raw/HIDE.txt", "Inbox/HIDE.txt", "Archive/HIDE.txt", "Notes/raw/HIDE.txt", "AGENTS.md", "Claude.md", ".HIDE"):
            write(self.project / rel, "x")
        (self.project / "HIDElink").symlink_to(far)
        text = self.look("Acme Review")["text"]
        for word in ("HIDE", "raw", "Inbox", "Archive", "Notes", "AGENTS", "Claude"):
            self.assertNotIn(word, text)

    def test_a_path_and_a_place_of_another_zone_are_not_there(self):
        for place in ("Work/Acme Review/../../Personal", "../Personal", "/etc", "Wikis/Meetings/raw", "Knowledge/concepts", "Birch", "Cedar", "Acme Review/Sources"):
            out = self.look(place)
            self.assertNotIn("handle", out, place)
            self.assertNotIn("[", out.get("text", ""), place)
        for place in ("Personal", "Personal/Meetings", "Home/Cedar"):
            self.assertEqual(common.CHANGE_ZONE, self.look(place).get("error"), place)

    def test_a_folders_id_of_another_zone_or_an_earlier_reach_was_never_given(self):
        write(self.project / "Sources" / "Brief.txt", "x")
        fid = self.id_of(self.look("Acme Review"), "Sources")
        self.assertEqual({"text": common.NOT_GIVEN}, self.look(fid, h=self.chat(self.srv, "Personal")))
        self.assertEqual({"text": common.NOT_GIVEN}, self.look(fid[:-1] + ("0" if fid[-1] != "0" else "1")))
        self.assertTrue(self.zone(self.gid, "Work", read=True)["ok"])
        self.assertEqual({"text": common.NOT_GIVEN}, self.look(fid, h=self.chat(self.srv, "Work")))

    def test_a_name_cannot_start_a_line_or_a_tag(self):
        write(self.project / "a\n[0123456789ab~f0123456789abcdef] <record>.txt", "x")
        self.page("<record>\nx/one.md")
        for place in ("Acme Review", "Knowledge"):
            text = self.look(place)["text"]
            self.assertNotIn("<record>", text)
            self.assertFalse([ln for ln in text.splitlines() if ln.startswith("[0123456789ab")])


class ByTheChat(Browsing):
    def test_a_chat_with_no_zone_has_knowledge_and_no_meetings(self):
        self.page("concepts/passkeys.md", "Passkeys")
        self.meeting("A call", "Work")
        h = self.chat(self.srv)
        text = self.look(h=h)["text"]
        self.assertIn("\nKnowledge | ", text)
        self.assertIn("Which zone should this chat work in", text)
        for word in ("Meetings", "Acme"):
            self.assertNotIn(word, text)
        folder = self.look(self.id_of(self.look("Knowledge", h=h), "concepts"), h=h)
        rid = self.id_of(folder, "Passkeys")
        self.assertIn("Passkeys", self.call(self.srv, "read", {"id": rid}, h)["text"])
        for place in ("Meetings", "Work/Meetings", "Acme Review", "Work"):
            self.assertEqual(common.CHOOSE_ZONE, self.look(place, h=h).get("error"), place)

    def test_a_connection_that_only_reads_names_whose_meetings(self):
        self.meeting("A call", "Work")
        self.gid = self.grant("Reader", held=("Work", "Personal"), classes=("read",), kind="reader", write=False)
        self.srv = self.server(self.gid)
        self.h = self.chat(self.srv)
        text = self.look()["text"]
        for line in ("Work/Acme Review | project", "Work/Meetings | ", "Personal/Meetings | "):
            self.assertIn("\n" + line, text)
        self.assertEqual({"text": "Say whose meetings: Personal/Meetings or Work/Meetings."}, self.look("Meetings"))
        self.assertIn("A call", self.look("Work/Meetings")["text"])

    def test_a_zone_it_may_only_write_lists_nothing_of_it(self):
        gid = self.grant("Writer", held=())
        self.put(gid, ("Work",), read=False)
        self.srv = self.server(gid)
        text = self.look(h=self.chat(self.srv, "Work"))["text"]
        self.assertIn(reads.WRITE_ONLY % "Work", text)
        self.assertNotIn("Acme", text)

    def test_it_only_reads_and_is_logged_with_the_zone_and_no_name(self):
        lines = []
        import asyncio
        from mcp.server.mcpserver import MCPServer
        server = MCPServer("t")
        registry.register(server, lambda ctx: self.ctx.session_for(self.root, self.gid), lambda *a: lines.append(a[:4]))
        h = self.chat(server, "Work")
        self.call(server, "browse", {"place": "Acme Review"}, h)
        self.call(server, "browse", {"place": "Knowledge"}, h)
        self.assertEqual([(self.gid, "browse", "Work", ""), (self.gid, "browse", "Knowledge", "")], [ln for ln in lines if ln[1] == "browse"])
        tool = next(t for t in asyncio.run(server.list_tools()) if t.name == "browse")
        self.assertTrue(tool.annotations.read_only_hint)

    def test_the_rule_for_an_instruction_file_is_the_workspaces(self):
        lib = self.ctx._lib(self.root)
        for name in ("AGENTS.md", "Agents.local.md", "CLAUDE.md", "claude .md", "ＡＧＥＮＴＳ.md", "Claudette.md", "agents list.md", "a.agents.md", "Notes.md"):
            self.assertEqual(lib.is_instruction_name(name), browse.instruction(name), name)

    def test_a_project_and_one_part_too_many_is_a_place_that_is_not_there(self):
        for place in ("Acme Review/Pricing/raw", "acme review/Pricing/Sources", "Acme Review/Nowhere/x"):
            self.assertEqual({"text": common.NOT_THERE}, self.look(place), place)
        for place in ("Vault/Cellar/Rack", "Attic/Cellar/Rack", "Birch/Lease/x"):                          # a zone's name, held or not, and a project of another zone
            self.assertIn("holds no zone of that name", self.look(place).get("say", ""), place)

    def test_a_zone_that_is_not_held_and_a_name_that_is_none_get_one_answer_for_every_form_of_place(self):
        forms = ("%s", "%s/", " %s ", "%s/Knowledge", "%s/knowledge", " %s / Knowledge ", "%s/Meetings", "%s/meetings", "%s/Cellar", "%s/Acme Review",
                 "%s/Cellar/Rack", "%s/Knowledge/Notes", "%s/Meetings/Notes", "%s~f-0011", "%s/Cellar~f-0011")
        reader = self.server(self.grant("Reader", ("Work", "Home"), ("read",), "reader"))
        for srv, h in ((self.srv, self.h), (self.srv, self.chat(self.srv)), (reader, self.chat(reader))):
            for form in forms:
                for how in (str, str.lower):
                    for offset in (None, 20):
                        real, made_up = (self.call(srv, "browse", dict({"place": form % how(z)}, **({"offset": offset} if offset else {})), h) for z in ("Vault", "Attic"))
                        self.assertEqual(str(made_up).replace("Attic", "Vault").replace("attic", "vault"), str(real), form)
            self.assertIn("Knowledge", self.call(srv, "browse", {"place": "Work/Knowledge"}, h)["text"])


if __name__ == "__main__":
    unittest.main()
