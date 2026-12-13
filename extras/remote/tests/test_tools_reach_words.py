"""The machine code and the spoken sentence for a request outside the reach are context.py's: the tools keep one copy, and this fails when they differ.
It skips only while extras/remote/context.py is not in the tree."""
from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
EXTRA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EXTRA))

from tools import common  # noqa: E402


@unittest.skipUnless((EXTRA / "context.py").is_file(), "extras/remote/context.py is not in this tree")
class ReachWords(unittest.TestCase):
    def constant(self, name):
        text = (EXTRA / "context.py").read_text(encoding="utf-8")
        return re.search(r'(?m)^%s = "([^"]*)"' % name, text).group(1)

    def test_the_code_and_the_sentence_are_contexts(self):
        self.assertEqual(self.constant("NEW_CONTEXT_REQUIRED"), common.NEW_REACH)
        self.assertEqual(self.constant("NEW_CONTEXT_SAY"), common.REACH_SAY)
        self.assertEqual(common.REACH_SAY, common.WRITE_REACH_SAY)

    def test_the_handle_words_are_contexts(self):
        self.assertEqual(self.constant("HANDLE_WORDS"), common.NEW_CHAT_SAY)

    def test_the_words_of_a_connection_that_only_reads_are_contexts(self):                  # #735
        self.assertEqual(self.constant("READ_ONLY_SAY"), common.READ_ONLY_SAY)
        text = (EXTRA / "context.py").read_text(encoding="utf-8")
        tools = re.search(r'(?m)^WRITE_TOOLS = \(([^)]*)\)', text).group(1)
        self.assertEqual(tuple(re.findall(r'"([a-z_]+)"', tools)), common.WRITE_TOOLS)

    def test_a_call_with_no_handle_is_told_to_call_places_first_in_the_same_chat(self):  # #831
        self.assertEqual("Call places first, in this chat, then send the handle it gives.", common.NO_HANDLE_SAY)
        self.assertNotIn("new chat", common.NO_HANDLE_SAY.lower())
        self.assertEqual("call_places_first", common.NO_HANDLE)                    # the code says what the sentence says (M2)
        self.assertNotEqual(common.NEW_CHAT, common.NO_HANDLE)

    def test_a_stale_or_foreign_handle_still_says_to_start_a_new_chat(self):                  # #735, kept by #831
        self.assertIn("Start a new chat", common.NEW_CHAT_SAY)

    def test_the_docs_say_the_same_sentence_for_the_missing_handle(self):                     # #831
        docs = (EXTRA.parent.parent / "docs" / "extras" / "remote-access.md").read_text(encoding="utf-8")
        self.assertIn('"%s"' % common.NO_HANDLE_SAY, docs)
        self.assertNotIn("This chat has no handle from this connection", docs)


if __name__ == "__main__":
    unittest.main()
