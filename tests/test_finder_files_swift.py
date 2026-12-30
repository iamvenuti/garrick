"""The Finder menu on files (#1055), the Swift half: GarrickShared.swift compiled alone and asked, on the names and the table of
cases of test_finder_files.py, which holds page_action.py to the same ones.

    python3 -m unittest test_finder_files_swift
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import unittest

sys.dont_write_bytecode = True

import test_finder_files as ff  # noqa: E402
from test_finder_files import ACME, APP, BAD, BIRCH, E_DECOMPOSED, GOOD, PRICING, TABLE, pa  # noqa: E402

SWIFT = shutil.which("swiftc") if sys.platform == "darwin" else None

# One request a line on stdin, as a JSON array; one JSON answer a line.
HARNESS = r"""
import Foundation
func answer(_ a: [String]) -> Any {
	let ws = a[1]
	switch a[0] {
	case "file": return GarrickLink.file(a[2], workspace: ws).map { [$0.folder.path, $0.file] } ?? NSNull()
	case "holds": return GarrickLink.holds(URL(fileURLWithPath: a[2], isDirectory: true), a[3], workspace: ws)
	case "selection": return GarrickLink.selection(Array(a[2...]), workspace: ws).map { [$0.folder.path] + $0.files }
	case "brief": return GarrickLink.brief(a[2])
	case "words": return GarrickLink.words(for: URL(fileURLWithPath: a[2], isDirectory: true), files: Array(a[3...]))
	case "link": return GarrickLink.url(app: "claude", folder: a[2], files: Array(a[3...]), token: "tok")?.absoluteString ?? NSNull()
	case "parse": return URL(string: a[2]).flatMap { GarrickLink.parse($0, token: "tok") }.map { [$0.app, $0.folder] + $0.files } ?? NSNull()
	case "session": return GarrickSession.make(key: a[1], folder: a[2], prompt: a[3])?.absoluteString ?? NSNull()
	default: return "?"
	}
}
while let line = readLine() {
	let a = try! JSONSerialization.jsonObject(with: Data(line.utf8)) as! [String]
	print(String(data: try! JSONSerialization.data(withJSONObject: [answer(a)]), encoding: .utf8)!)
}
"""


@unittest.skipUnless(SWIFT, "needs macOS with the Swift compiler")
class TestSwiftRules(ff.Workspace):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        (cls.tmp / "main.swift").write_text(HARNESS)
        cls.exe = cls.tmp / "harness"
        subprocess.run([SWIFT, "-Onone", "-o", str(cls.exe), str(cls.tmp / "main.swift"), str(APP / "GarrickShared.swift")], check=True, capture_output=True)

    def ask(self, *requests):
        done = subprocess.run([str(self.exe)], input="".join(json.dumps([str(x) for x in r]) + "\n" for r in requests), capture_output=True, text=True, check=True)
        return [json.loads(line)[0] for line in done.stdout.split("\n") if line]

    def test_the_table(self):
        got = self.ask(*[("holds", self.ws, self.ws / folder, file) for folder, file, _ in TABLE])
        self.assertEqual(len(TABLE), len(got))
        for (folder, file, taken), said in zip(TABLE, got):
            with self.subTest(folder=folder, file=file):
                self.assertEqual(taken, said)

    def test_the_words_are_page_actions_words(self):
        sets = [["Sources/" + n] for n in GOOD] + [["Sources/" + n for n in GOOD[i:i + 5]] for i in range(0, len(GOOD), 5)] + [['"\u0301x', "\\\"\u0301"]]
        got = self.ask(*[("words", "", self.ws / where, *files) for where in (PRICING, ACME) for files in sets])
        want = [pa.file_words(name, files, thread) for name, thread in (("Acme Corp, Pricing", True), ("Acme Corp", False)) for files in sets]
        self.assertEqual(want, got)
        self.assertEqual(['open Acme Corp, Pricing. I chose a file in it: "Sources/Offer.pdf"', "process the inbox"],
                         self.ask(("brief", "", pa.file_words("Acme Corp, Pricing", ["Sources/Offer.pdf"], True)), ("brief", "", "process the inbox")))
        self.assertEqual(["open Acme Corp, Pricing", "open Acme Corp"], self.ask(("words", "", self.ws / PRICING), ("words", "", self.ws / ACME)))

    def test_the_two_hold_the_same_limits_and_marks(self):
        swift = (APP / "GarrickShared.swift").read_text(encoding="utf-8")
        self.assertIn("static let most = %d\n" % pa.FILES_MOST, swift)
        self.assertIn("static let mostWords = %d\n" % pa.PROMPT_MAX, swift)
        for a, b in pa.UNSEEN:
            self.assertRegex(swift, r"0x0*%X\.\.\.0x0*%X\b" % (a, b))

    def test_a_clicked_file_finds_its_thread_or_its_project(self):
        cases = [(PRICING, "Sources/Offer.pdf"), (ACME, "Sources/Brief.pdf"), (ACME, "Threads/loose.txt"), (ACME, "Threads/No note/x.txt"),
                 (ACME, "Sources/Threads/X/deep.pdf"), (PRICING, "Pricing.md"), (PRICING, "Sources/Caf%s.pdf" % E_DECOMPOSED)]
        for (folder, file), got in zip(cases, self.ask(*[("file", self.ws, self.ws / folder / file) for folder, file in cases])):
            with self.subTest(file=file):
                self.assertEqual([str(self.ws / folder), file], got)

    def test_a_symlink_is_told_as_the_file_it_leads_to_and_only_within_one_thread(self):
        links = self.ws / PRICING / "Links"
        got = self.ask(*[("file", self.ws, links / n) for n in ("inside.pdf", "out.pdf", "other thread.pdf", "own project.pdf", "to hidden.pdf", "nothing.pdf")])
        self.assertEqual([str(self.ws / PRICING), "Sources/Offer.pdf"], got[0])
        self.assertEqual([None] * 5, got[1:])

    def test_a_file_outside_a_project_shows_no_menu(self):
        for rel in ("Zones/Work/Todo.md", "Zones/Work/Inbox/mail.eml", "Wikis/Meetings/Acme/raw/call.txt", "Wikis/Meetings/Acme/Acme.md", "System/rules.md",
                    "AGENTS.md", "Zones/Work/.shared/Acme/x.pdf", "Zones/Work/Acme Corp/.git/config", PRICING + "/pipe", PRICING + "/gone.pdf",
                    PRICING + "/Outside/secret.pdf", "../out/secret.pdf"):
            with self.subTest(rel=rel):
                self.assertEqual([None, []], self.ask(("file", self.ws, self.ws / rel), ("selection", self.ws, self.ws / rel)))
        for n in BAD:
            with self.subTest(name=n):
                self.assertEqual([[]], self.ask(("selection", self.ws, self.ws / PRICING / "Sources" / n)))

    def test_a_selection_of_files_and_folders(self):
        p = lambda rel: self.ws / rel
        offer, quoted = PRICING + "/Sources/Offer.pdf", PRICING + "/Sources/" + GOOD[1]
        pricing, acme, birch = str(p(PRICING)), str(p(ACME)), str(p(BIRCH))
        for given, want in (
                ([offer, quoted], [[pricing, "Sources/Offer.pdf", "Sources/" + GOOD[1]]]),                                  # one thread, once
                ([offer, BIRCH + "/Terms.pdf"], [[pricing, "Sources/Offer.pdf"], [birch, "Terms.pdf"]]),                     # each its own
                ([PRICING + "/Sources", offer], [[pricing, "Sources/Offer.pdf"]]),                                           # a folder and a file of one thread
                ([ACME, offer], [[acme], [pricing, "Sources/Offer.pdf"]]),
                ([offer, PRICING + "/Links/inside.pdf"], [[pricing, "Sources/Offer.pdf"]]),                                  # one file by two names
                ([PRICING + "/Sources/Report.pages"], [[pricing]]),                                                          # a package is a folder, as before
                ([offer, "Zones/Work/Todo.md"], []), ([offer, "Zones/Work/Inbox"], []), ([offer, PRICING + "/Links/out.pdf"], []),   # one bad item
                ([PRICING + "/Sources/" + n for n in GOOD[:5]], [[pricing] + ["Sources/" + n for n in GOOD[:5]]]),
                ([PRICING + "/Sources/" + n for n in GOOD[:6]], []), ([], [])):                                              # five at most
            with self.subTest(given=given):
                self.assertEqual([want], self.ask(("selection", self.ws, *map(p, given))))

    def test_a_file_swapped_after_the_first_check_is_refused_at_the_second(self):
        f = self.ws / PRICING / "Sources" / "Swap.pdf"
        ask = ("holds", self.ws, self.ws / PRICING, "Sources/Swap.pdf")
        for swap in (lambda: f.symlink_to(self.tmp / "out" / "secret.pdf"), lambda: f.symlink_to(self.ws / PRICING / "Pricing.md"), f.mkdir, lambda: None):
            f.write_text("x")
            self.assertEqual([True], self.ask(ask))
            f.unlink()
            swap()
            self.assertEqual([False], self.ask(ask))
            f.rmdir() if f.is_dir() and not f.is_symlink() else f.is_symlink() and f.unlink()

    def test_every_name_survives_the_link_and_none_makes_two(self):
        folder = str(self.ws / PRICING)
        sets = [["Sources/" + n] for n in GOOD + BAD] + [["Sources/" + n for n in GOOD[i:i + 5]] for i in range(0, len(GOOD), 5)] + [[]]
        links = self.ask(*[("link", "", folder, *files) for files in sets])
        for files, link, back in zip(sets, links, self.ask(*[("parse", "", link) for link in links])):
            with self.subTest(files=files):
                self.assertRegex(link, r"\Agarrick://open\?[A-Za-z0-9._~%&=,-]+\Z")
                self.assertEqual(max(0, len(files) - 1), link.count(","))
                self.assertEqual((1, "&files=" in link), (link.count("&t="), bool(files)))
                self.assertEqual(["claude", folder] + files, back)

    def test_an_old_link_and_a_bad_one(self):
        base = "garrick://open?app=claude&folder=%2Fw"
        good = {base + "&t=tok": [], base + "&files=a.pdf&t=tok": ["a.pdf"], base + "&t=tok&files=a.pdf,b.pdf": ["a.pdf", "b.pdf"],
                base + "&files=a%2Cb.pdf&t=tok": ["a,b.pdf"], base + "&%66iles=a.pdf&t=tok": ["a.pdf"]}
        bad = [base + "&files=a.pdf", base + "&files=a.pdf&t=nok", base + "&files=a.pdf&files=b.pdf&t=tok", base + "&files=a.pdf&%66iles=b.pdf&t=tok",
               base + "&files=&t=tok", base + "&files&t=tok", base + "&files=a,&t=tok", base + "&files=,&t=tok", base + "&files=a,,b&t=tok",
               base + "&files=a,b,c,d,e,f&t=tok", base + "&files=%FF.pdf&t=tok", base + "&files=" + "a" * 20000 + "&t=tok"]
        for link, back in zip(good, self.ask(*[("parse", "", x) for x in good])):
            with self.subTest(link=link):
                self.assertEqual(["claude", "/w"] + good[link], back)
        for link, back in zip(bad, self.ask(*[("parse", "", x) for x in bad])):
            with self.subTest(link=link[:90]):
                self.assertIsNone(back)

    def test_the_longest_paths_macos_holds_fit_in_a_link(self):
        long = ["\u65e5" * 341 for _ in range(5)]                     # 1,023 bytes each, every one written as three characters
        link = self.ask(("link", "", "/" + "\u65e5" * 341, *long))[0]
        self.assertGreater(len(link), 18000)
        self.assertEqual([["claude", "/" + "\u65e5" * 341] + long], self.ask(("parse", "", link)))

    def test_the_words_reach_the_claude_and_codex_links_whole(self):
        from urllib.parse import parse_qs, urlsplit
        files = [("Sources/%d " % i) + "\u00e9\"&#%?=`$ " * 27 + ".pdf" for i in range(5)]
        words = pa.file_words("Acme Corp, Pricing", files, True)
        self.assertLessEqual(len(words), pa.PROMPT_MAX)
        self.assertGreater(len(words), 1700)
        for key, q, f in (("claude", "q", "folder"), ("codex", "prompt", "path")):
            url = self.ask(("session", key, "/w/Acme & Co", words))[0]
            query = parse_qs(urlsplit(url).query, strict_parsing=True)
            self.assertEqual({q: [words], f: ["/w/Acme & Co"]}, query)


if __name__ == "__main__":
    unittest.main()
