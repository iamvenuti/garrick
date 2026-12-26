"""An action that runs (#77): what the app's hosts hand a request and its reply.

    python3 -m unittest discover -s tests

Until 0.98.0 this module also ran the status page's WORK_JS in Node: a request running until its reply, the zone's buttons held, a
slow failure kept and ticks queued. That script went with the page (P7j); the app's own in-flight work is held by its cases
(tools/app_check_work.py) and tests/test_app_actions.py, and tests/retired_gates.json names what retired here.
"""

from __future__ import annotations

import sys
import unittest

sys.dont_write_bytecode = True

from test_status import REPO  # noqa: E402
import app_source

HERE = REPO / "extras" / "status"


class TestWorkHosts(unittest.TestCase):
    def test_the_app_says_it_can_answer_a_request_that_reads(self):
        swift = app_source.read(HERE / "app")
        self.assertIn("window.GarrickReads=true;", swift)
        self.assertIn("injectionTime: .atDocumentStart", swift)               # before the page's own scripts
        self.assertIn('["operations", "files-progress", "memory-preview", "note-read", "release-check", "release-update", "walls-look", "copy-look"].contains(request["verb"] as? String ?? "")', swift)  # no toast, no rebuild
        self.assertNotIn("window.GarrickReadsMemory=true;", swift)          # 0.97.0 (P7b): Settings › Memory is the app's own, no page reads for it
        self.assertIn("window.GarrickReadsNotes=true;", swift)                # Explore's Preview (#206)

    def test_a_note_opened_from_its_preview_toasts_and_rebuilds_nothing(self):
        # 0.97.0 (P7a, L5 of the review): no reply starts a build, so the rule of which reply rebuilds went with it
        swift = app_source.read(HERE / "app")
        self.assertNotIn("func rebuilds(", swift)
        self.assertNotIn("freshen(", swift)
        # 0.99.0 (C3): one of the many findings that one *Not now* put off says nothing of its own; every other reply toasts as before
        self.assertIn("if toasting && !quiet && !reading(request) {\n\t\t\tlet line = bandLine(said)", swift)
        self.assertIn("let quiet = nativeTodo?.context.model.quietly(request, said) ?? false ", swift)

    def test_the_app_hands_every_reply_to_the_page(self):
        swift = app_source.read(HERE / "app")
        act = swift[swift.index("	func act(_ request: [String: Any]) {"):swift.index("	func acted(")]
        self.assertIn('let reply = said ?? ["ok": false, "say": "That did not work."]\n\t\t\t\tself.acted(request, reply)', act)
        self.assertIn('acted(request, ["ok": false, "say": "Cannot run \\(python)"])', act)
        self.assertNotIn("asyncAfter", act)                                  # no limit of its own on page_action.py


if __name__ == "__main__":
    unittest.main()
