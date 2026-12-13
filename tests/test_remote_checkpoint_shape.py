"""Remote access (preview): prepare's check of a checkpoint item says what the core says (#833, N6 of the 0.93.1 confirmation).

    cd tests && python3 -m unittest test_remote_checkpoint_shape

Standard library only. The core's `checkpoint_shape` is run on the same items; where it refuses one, prepare's `refusal` says so too.
"""
from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
REPO = Path(__file__).resolve().parent.parent


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


shape = load("garrick_test_checkpoint_shape", REPO / "extras" / "remote" / "tools" / "checkpoint_shape.py")
sys.path.insert(0, str(REPO / "template" / "System" / "tools"))
core = load("garrick_test_scaffold_core", REPO / "template" / "System" / "tools" / "scaffold.py")


def core_refuses(item) -> bool:
    try:
        core.checkpoint_shape({"items": [item]})
    except core.CheckpointRefusal:
        return True
    return False


class TheWordsOfAField(unittest.TestCase):
    ITEMS = (
        {"kind": "decided", "said": "x" * 400},
        {"kind": "decided", "said": "x" * 401},
        {"kind": "decided", "said": "- " + "x" * 399},
        {"kind": "decided", "said": "- " + "x" * 401},
        {"kind": "decided", "said": "# " + "x" * 400},
        {"kind": "decided", "said": "x  \n  " + "y" * 396},
        {"kind": "decided", "said": "Acme chose it <!-- id: a1 -->"},
        {"kind": "decided", "said": "so --> then"},
        {"kind": "made", "path": "a.md", "at": 5},
        {"kind": "next", "text": ["a", "b"]},
        {"kind": "next", "text": "send the deck", "by": 7},
        {"kind": "action", "text": "send the deck", "date": "2026-12-18", "said": "by Friday"},
        {"kind": "incomplete", "text": "the long line " * 40},
        {"kind": "incomplete", "text": "short", "at": "today"},
        {"kind": "considering", "text": "one", "said": "y" * 401},
    )

    def test_prepare_refuses_each_item_the_core_refuses_for_its_words(self):
        for item in self.ITEMS:
            if core_refuses(item):
                self.assertTrue(shape.refusal([item]), item)
            else:
                self.assertEqual("", shape.refusal([item]), item)

    def test_the_constants_are_the_cores(self):
        self.assertEqual(core.CHECKPOINT_TEXT_MAX, shape.TEXT_MAX)
        self.assertEqual(core._LIST_RE.pattern, shape.LIST_MARK.pattern)
        self.assertIn("%d characters" % shape.TEXT_MAX, shape.DESCRIPTION)

    def test_the_refusal_names_the_kind_and_the_field_and_none_of_the_words(self):
        said = shape.refusal([{"kind": "decided", "said": "Dana said the price holds. " * 20}])
        self.assertIn("decided", said)
        self.assertIn("its said", said)
        self.assertIn("400 characters", said)
        self.assertNotIn("Dana", said)
        comment = shape.refusal([{"kind": "decided", "said": "Dana <!-- x -->"}])
        self.assertIn("HTML comment", comment)
        self.assertNotIn("Dana", comment)
        self.assertIn("must be text", shape.refusal([{"kind": "made", "path": "a.md", "at": 5}]))


if __name__ == "__main__":
    unittest.main()
