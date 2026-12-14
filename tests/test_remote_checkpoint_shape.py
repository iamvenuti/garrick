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


class AsTheCore(unittest.TestCase):
    """R3 (L3): the 18 shapes the 0.94.0 review ran through both. Prepare refuses what the core refuses, a needed field that holds only a list
    marker and an `id` that is not an id included, and takes what the core takes. One difference is kept on purpose, the safe way: a date
    with a list marker in front is refused by prepare and taken by the core, so the assistant is asked for the plain date."""

    SHAPES = (
        {"kind": "decided", "said": "Acme chose the blue plan"},
        {"kind": "decided", "said": "x" * 401},
        {"kind": "decided", "said": "Acme chose it <!-- id: a1 -->"},
        {"kind": "made", "path": "a.md", "at": 5},
        {"kind": "next", "text": "- [ ]"},
        {"kind": "next", "text": ">"},
        {"kind": "incomplete", "text": "## "},
        {"kind": "considering", "text": "* ", "said": "- [x]"},
        {"kind": "considering", "text": "+ ", "said": "Birch & Co might sign"},
        {"kind": "action", "text": "send the deck", "date": "2026-12-18", "said": "- "},
        {"kind": "deadline", "date": "2026-12-18", "said": "> "},
        {"kind": "decided", "said": "Acme chose it", "id": "a1"},
        {"kind": "decided", "said": "Acme chose it", "id": "not an id"},
        {"kind": "decided", "said": "Acme chose it", "id": "1abc"},
        {"kind": "decided", "said": "Acme chose it", "id": "a" * 17},
        {"kind": "decided", "said": "Acme chose it", "id": 5},
        {"kind": "next", "text": "send the deck", "id": "- n2"},
        {"kind": "action", "text": "send the deck", "date": "- 2026-12-18", "said": "by Friday"},
    )
    SAFE_WAY = ({"kind": "action", "text": "send the deck", "date": "- 2026-12-18", "said": "by Friday"},)

    def test_eighteen_shapes_through_both(self):
        self.assertEqual(18, len(self.SHAPES))
        for item in self.SHAPES:
            refused = bool(shape.refusal([item]))
            if item in self.SAFE_WAY:
                self.assertEqual((True, False), (refused, core_refuses(item)), item)
                continue
            self.assertEqual(core_refuses(item), refused, item)

    def test_a_marker_alone_is_nothing_there(self):
        for value in ("- [ ]", ">", "- ", "> - [ ] ", "* [x] ", "+"):
            self.assertTrue(shape.refusal([{"kind": "next", "text": value}]), value)
            self.assertTrue(core_refuses({"kind": "next", "text": value}), value)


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
        self.assertEqual(core.ITEM_ID.pattern, shape.ITEM_ID.pattern)
        self.assertIn("%d characters" % shape.TEXT_MAX, shape.DESCRIPTION)

    def test_the_refusal_names_the_kind_and_the_field_and_none_of_the_words(self):
        marker = shape.refusal([{"kind": "next", "text": "- [ ]"}])
        self.assertIn("needs text", marker)
        bad_id = shape.refusal([{"kind": "decided", "said": "Acme chose it", "id": "Dana said so"}])
        self.assertIn("id", bad_id)
        self.assertNotIn("Dana", bad_id)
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
