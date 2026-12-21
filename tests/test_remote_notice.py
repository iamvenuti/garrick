"""Remote access (preview): the notice before a walled zone is turned on is one text, in Settings and in the docs (#698, #703).

    cd tests && python3 -m unittest test_remote_notice

`extras/remote/notice.md` is the text Settings shows, `{zone}` the one placeholder. `docs/extras/remote-access.md` carries the same words
between `<!-- notice -->` and `<!-- /notice -->`. This test skips only while that docs page is absent; the release gate checks that it ran.
"""
from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True

REPO = Path(__file__).resolve().parent.parent
NOTICE = REPO / "extras" / "remote" / "notice.md"
DOCS = REPO / "docs" / "extras" / "remote-access.md"

TEXT = ("Turning on {zone} lets a connected assistant see what this zone holds. What it reads leaves this Mac. It goes through your address. "
        "A relay does not read it by design, but it controls the name of the address, so what protects it is the relay's conduct and the public "
        "certificate logs. A server of your own that forwards it can read it. Then it goes to the assistant's provider, where "
        "it becomes part of the chat. It stays in the chat history after you revoke access. Another connector in the same chat, such as mail, "
        "can carry it further. Two connectors switched on in one chat can also carry material between their zones, and Garrick cannot see it. "
        "The commit check does not see a chat.")

SECOND_TEXT = ("Start a new chat for each zone. A chat remembers what it read before a change of zone. "
               "Turning on {zone} gives this connection one more walled zone. Chats already open on this connection are refused at their next "
               "request, and the assistant is told: \"Start a new chat.\" It can still carry on inside the same chat, which remembers what it read, so close those chats yourself. "
               "A chat must now name a zone to reach any walled zone. "
               "Each chat works in one walled zone at a time. This helps against honest mistakes. It is not a barrier. "
               "You can ask the assistant to switch zones. It can also switch without being asked. ") + TEXT[TEXT.index("What it reads leaves"):]
SECOND = (NOTICE.parent / "notice-second.md")
READER = (NOTICE.parent / "notice-reader.md")


def squash(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


class Notice(unittest.TestCase):
    def test_the_notice_is_the_fixed_text_with_one_placeholder(self):
        text = squash(NOTICE.read_text(encoding="utf-8"))
        self.assertEqual(text, TEXT)
        self.assertEqual(text.count("{zone}"), 1)
        self.assertEqual(len(re.findall(r"\{[^}]*\}", text)), 1)

    def test_the_docs_carry_the_same_words(self):
        if not DOCS.is_file():
            self.skipTest("docs/extras/remote-access.md is not in this branch yet")
        page = DOCS.read_text(encoding="utf-8")
        block = re.search(r"<!-- notice -->(.*?)<!-- /notice -->", page, re.S)
        self.assertIsNotNone(block, "the docs page has no notice block")
        shown = squash(re.sub(r"^>\s?", "", block.group(1), flags=re.M))
        self.assertEqual(shown, squash(NOTICE.read_text(encoding="utf-8")))


class ReaderNotice(unittest.TestCase):
    """A16: the notice for a connection that only reads is its own text, with one placeholder, and the docs carry the same words."""

    def test_it_is_one_text_with_one_placeholder_that_says_what_is_different(self):
        text = squash(READER.read_text(encoding="utf-8"))
        self.assertEqual(text.count("{zone}"), 1)
        self.assertEqual(len(re.findall(r"\{[^}]*\}", text)), 1)
        for must in ("This connection reads every zone you give it", "more than one walled zone", "It never writes", "leaves this Mac",
                     "Two connectors switched on in one chat can also carry material between their zones, and Garrick cannot see it"):
            self.assertIn(must, text)
        ordinary = squash(NOTICE.read_text(encoding="utf-8"))
        self.assertIn("Two connectors switched on in one chat can also carry material between their zones, and Garrick cannot see it", ordinary)

    def test_the_docs_carry_the_same_words(self):
        page = DOCS.read_text(encoding="utf-8")
        block = re.search(r"<!-- notice-reader -->(.*?)<!-- /notice-reader -->", page, re.S)
        self.assertIsNotNone(block, "the docs page has no notice block for a connection that only reads")
        shown = squash(re.sub(r"^>\s?", "", block.group(1), flags=re.M))
        self.assertEqual(shown, squash(READER.read_text(encoding="utf-8")))


class SecondNotice(unittest.TestCase):
    """#908: the notice before one more walled zone is turned on for a connection that writes."""

    def test_it_says_what_a_chat_remembers_and_advises_a_new_chat_for_each_zone(self):
        self.assertTrue(SECOND.is_file(), "a second walled zone has no notice of its own")
        notice = SECOND.read_text(encoding="utf-8").strip()
        self.assertEqual(squash(notice), SECOND_TEXT)
        self.assertGreaterEqual(len(notice.split("\n\n")), 4)
        self.assertEqual(2, notice.lower().count("start a new chat"), "the advice once, and the server's own words once")      # 0.103.0 (P1, L10)
        self.assertNotIn("handle", notice.lower())                                                      # a word the page uses nowhere else

    def test_the_docs_carry_the_same_words(self):
        page = DOCS.read_text(encoding="utf-8")
        block = re.search(r"<!-- notice-second -->(.*?)<!-- /notice-second -->", page, re.S)
        self.assertIsNotNone(block, "the docs page has no notice block for a second walled zone")
        self.assertEqual(squash(re.sub(r"^>\s?", "", block.group(1), flags=re.M)), SECOND_TEXT)


class NobodyIsSentToASecondConnection(unittest.TestCase):
    """#908: Claude refuses a second connector with the same address, so no words may tell the owner to make one to reach another zone."""
    GONE = ("another connection for the second zone", "keeps the one walled zone", "one connection reaches one walled zone", "keeps its walled zone for its whole life",
            "revoke this connection in settings, and sign in again", "its sign-in returns to")

    def test_the_docs_the_notices_and_settings_say_nothing_of_the_kind(self):
        places = [DOCS, REPO / "extras" / "status" / "settings_remote.py", REPO / "extras" / "status" / "app" / "AppSettingsViews.swift"]
        places += sorted(NOTICE.parent.glob("*.md")) + sorted(NOTICE.parent.glob("*.py")) + sorted((NOTICE.parent / "tools").glob("*.py"))
        for path in places:
            text = squash(path.read_text(encoding="utf-8")).lower()
            for words in self.GONE:
                self.assertNotIn(words, text, path.name)

    def test_the_words_for_several_zones_promise_no_more_than_help_against_mistakes(self):
        page = squash(DOCS.read_text(encoding="utf-8"))
        for text in (SECOND_TEXT, page):
            self.assertIn("This helps against honest mistakes. It is not a barrier", text)


if __name__ == "__main__":
    unittest.main()
