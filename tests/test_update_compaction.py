"""#932: an update offers the hook after a compaction where Garrick's hooks are in place, and never adds it."""

from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_update as tu  # noqa: E402
from test_update import tearDownModule  # noqa: E402,F401  M1: checks and removes the shared master on Python 3.9 too

TOOL = "System/tools/notifications.py"
WORDS = "A new hook asks for a checkpoint after Claude Code compacts"


class TestTheOfferAfterACompaction(tu.Case):
    def settings(self, events, extra=()):
        path = Path(self.env["HOME"]) / ".claude" / "settings.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        command = "python3 %s hook" % (self.root.resolve() / TOOL)
        table = {e: [{"hooks": [{"type": "command", "command": command}]}] for e in events}
        for event, entry in extra:
            table.setdefault(event, []).append(entry)
        path.write_text(json.dumps({"hooks": table}))
        return path

    def update(self, *args):
        return subprocess.run([sys.executable, str(tu.INSTALL), "--update", str(self.root), *args], capture_output=True, text=True,
                              env=self.env, stdin=subprocess.DEVNULL).stdout

    OLD = ("UserPromptSubmit", "Notification", "Stop")

    def test_offered_with_the_update_that_brings_it_and_nothing_is_written(self):
        path = self.settings(self.OLD)
        before = path.read_bytes()
        self.as_if_older(TOOL, "# older\n")
        self.assertIn(WORDS, self.update())                                          # the plan
        said = self.update("--apply", "--details")
        short, full = said.split("\nDetails:\n")
        self.assertIn("- " + WORDS, short)
        self.assertIn(WORDS, full)
        self.assertEqual(before, path.read_bytes())

    def test_said_by_the_update_that_brings_it_and_by_no_later_one(self):
        self.settings(self.OLD)
        self.as_if_older(TOOL, "# older\n")
        self.update("--apply")
        self.as_if_older("System/tools/scaffold.py", "# older\n")
        self.assertNotIn(WORDS, self.update())
        self.assertNotIn(WORDS, self.update("--apply", "--details"))
        self.as_if_older(TOOL, "AFTER_COMPACTION is known here\n")                  # a later release's change to the same file
        self.assertNotIn(WORDS, self.update("--apply", "--details"))

    def test_not_offered_without_the_hooks_or_with_it_in_place(self):
        self.as_if_older(TOOL, "# older\n")
        mine = ("SessionStart", {"matcher": "compact", "hooks": [{"type": "command", "command": "echo mine"}]})
        for events, extra in (((), ()), ((), (mine,)), (self.OLD + ("SessionStart",), ()), (("Stop",), ())):
            with self.subTest(events=events, extra=bool(extra)):
                self.settings(events, extra)
                self.assertNotIn(WORDS, self.update())
        self.settings(self.OLD, (mine,))                                            # a SessionStart of the user's own is not ours
        self.assertIn(WORDS, self.update())


if __name__ == "__main__":
    unittest.main()
