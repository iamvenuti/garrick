"""Unit tests for garrick_lib."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fixtures import CONTEXT, GIT_ENV, HAVE_GIT, write

import garrick_lib as lib  # noqa: E402  (fixtures puts the tools folder on sys.path)


class TestFrontmatter(unittest.TestCase):
    def parse(self, text):
        return lib.parse_frontmatter_text(text)

    def test_scalars_quotes_and_comments(self):
        fm = self.parse(
            "---\n"
            "title: Acme kick-off\n"
            "zone: Work   # the zone\n"
            "project: \"[[Acme Review]]\"\n"
            "quoted: 'it''s # not a comment'\n"
            "empty:\n"
            "---\n# Body\n"
        )
        self.assertEqual("Acme kick-off", fm["title"])
        self.assertEqual("Work", fm["zone"])
        self.assertEqual("[[Acme Review]]", fm["project"])
        self.assertEqual("it's # not a comment", fm["quoted"])
        self.assertIsNone(fm["empty"])

    def test_inline_list(self):
        fm = self.parse("---\nparties: [acme, birch]      # tags\npeople: [\"[[wiki/people/a, b]]\", 'c']\n---\n")
        self.assertEqual(["acme", "birch"], fm["parties"])
        self.assertEqual(["[[wiki/people/a, b]]", "c"], fm["people"])

    def test_block_list(self):
        fm = self.parse("---\nparties:\n  - acme\n  - \"birch\"\nzone: Work\n---\n")
        self.assertEqual(["acme", "birch"], fm["parties"])
        self.assertEqual("Work", fm["zone"])

    def test_unquoted_wikilink_is_a_scalar(self):
        self.assertEqual("[[Acme Review]]", self.parse("---\nproject: [[Acme Review]]\n---\n")["project"])

    def test_no_frontmatter(self):
        self.assertEqual({}, self.parse("# Just a note\n"))
        self.assertEqual({}, self.parse("---\ntitle: never closed\n"))

    def test_from_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = write(Path(tmp) / "a.md", "﻿---\ntype: project\n---\n")
            self.assertEqual({"type": "project"}, lib.parse_frontmatter(p))
            self.assertEqual({}, lib.parse_frontmatter(Path(tmp) / "missing.md"))

    def test_memory_origin_top_level_then_metadata(self):
        top = "---\nsource: user\ncreated: 2026-10-17\n---\n"
        self.assertEqual({"source": "user", "created": "2026-10-17"}, lib.memory_origin(top))
        nested = ("---\nname: a\nmetadata:\n    node_type: memory\n    source:\n      - inbound:raw/a.eml\n"
                  "      - user\n    created: 2026-10-16\ntype: project\n---\nbody\n")
        self.assertEqual({"source": ["inbound:raw/a.eml", "user"], "created": "2026-10-16"}, lib.memory_origin(nested))
        mixed = "---\nsource: user\nmetadata:\n  source: inbound:raw/a.eml\n  created: 2026-10-16\n---\n"
        self.assertEqual({"source": "user", "created": "2026-10-16"}, lib.memory_origin(mixed))
        self.assertEqual({"source": None, "created": None}, lib.memory_origin("# no frontmatter\n"))
        # The rest of the frontmatter is parsed as before: nested keys stay out.
        self.assertNotIn("source", lib.parse_frontmatter_text(nested))


class TestPathSafe(unittest.TestCase):
    """What can be stored as a folder: strict, and about storage alone."""

    def test_safe(self):
        for name in ("Work", "Acme Review", "Birch & Co", "Q4 Planning", "ISO 27001", "U.S. Expansion",
                     "Acme.Review", "pricing_v2", "2026", "x" * lib.NAME_LIMIT):
            self.assertEqual((True, ""), lib.is_path_safe(name), name)

    def test_unsafe(self):
        cases = {
            "": "empty",
            "   ": "empty",
            " Acme": "space",
            "Acme ": "space",
            "_project": "underscore",
            ".hidden": "hides the folder",
            "..": "hides the folder",
            "U.S.": "ends with a full stop",
            "Acme/Birch": "'/'",
            "Acme\\Birch": "'\\'",
            "Acme: Review": "':'",
            "Why?": "'?'",
            "Acme\tReview": "cannot be in a folder name",
            "NUL": "reserves",
            "com1.md": "reserves",
            "x" * (lib.NAME_LIMIT + 1): "longer than",
        }
        for name, reason in cases.items():
            ok, why = lib.is_path_safe(name)
            self.assertFalse(ok, name)
            self.assertIn(reason, why, name)


class TestDisplayName(unittest.TestCase):
    """What may stand as a name: ordinary business names, and no more."""

    def test_names(self):
        for name in ("Work", "Acme Review", "Birch & Co", "O'Neill Pricing", "Go-to-market", "Café Opening",
                     "Harbour Summit 2027", "Summit 2026 Booth", "Q4 Planning", "ISO 27001",
                     "2026-03 Review", "Acme 26", "Plan 20261", "U.S. Expansion", "U.S.A Entry"):
            self.assertEqual((True, ""), lib.is_display_name(name), name)

    def test_not_names(self):
        cases = {
            "pricing_v2": "underscore",
            "Acme.Review": "full stop belongs inside an acronym",
            "Acme, Pricing": "','",
            "Acme (new)": "'('",
            "Acme  Review": "double space",
            "2026": "no letters",
            "&": "no letters",
            "Acme/Birch": "'/'",
        }
        for name, reason in cases.items():
            ok, why = lib.is_display_name(name)
            self.assertFalse(ok, name)
            self.assertIn(reason, why, name)


class TestServiceName(unittest.TestCase):
    """A connected service's plain name, from a tool name or a pattern for one (#683)."""

    def test_from_a_tool_name(self):
        for tool, name in (("mcp__claude_ai_Gmail__search_threads", "Gmail"), ("mcp__claude_ai_Weather__forecast", "Weather"),
                           ("mcp__claude_ai_Google_Calendar__list_events", "Google Calendar"), ("mcp__acme_mail__search", "acme mail"),
                           ("mcp__birch__list", "birch")):
            self.assertEqual(name, lib.service_name(tool), tool)

    def test_from_a_pattern_written_by_hand(self):
        for pattern, name in (("mcp__*Gmail*", "Gmail"), ("mcp__*Mail*", "Mail"), ("mcp__weather__*", "weather"),
                              ("mcp__claude_ai_Outlook__*", "Outlook"), ("mcp__*Google_Calendar*", "Google Calendar"),
                              ("mcp__fake?mail__*", "fakemail"), ("mcp__Google_Chat__*", "Google Chat"),
                              ("mcp__claude_ai_Google_Chat__*", "Google Chat")):
            self.assertEqual(name, lib.service_name(pattern), pattern)

    def test_nothing_left_is_empty(self):
        for pattern in ("mcp__*", "*", "", "mcp__claude_ai_*"):
            self.assertEqual("", lib.service_name(pattern), pattern)


class TestSayable(unittest.TestCase):
    """Whether the writing says how the name is said, or it needs a `spoken` form."""

    def test_says_itself(self):
        for name in ("Work", "Acme Review", "Birch & Co", "Go-to-market", "Harbour Summit 2027",
                     "Summit 2026 Booth"):
            self.assertEqual((True, ""), lib.is_sayable(name), name)

    def test_needs_a_spoken_form(self):
        for name, reason in {"Q4 Planning": "digit that is not a year", "ISO 27001": "digit that is not a year",
                             "Acme 26": "digit that is not a year",
                             "U.S. Expansion": "said letter by letter"}.items():
            ok, why = lib.is_sayable(name)
            self.assertFalse(ok, name)
            self.assertIn(reason, why, name)

    def test_what_is_not_a_name_is_not_sayable_either(self):
        self.assertFalse(lib.is_sayable("pricing_v2")[0])


class TestSpokenResolution(unittest.TestCase):
    """What a heard name can resolve to, and when two siblings are one sound."""

    def test_forms(self):
        self.assertEqual(["Q4 Planning"], lib.spoken_forms("Q4 Planning"))
        self.assertEqual(["Q4 Planning", "fourth quarter planning"],
                         lib.spoken_forms("Q4 Planning", "fourth quarter planning"))
        self.assertEqual(["Pricing"], lib.spoken_forms("Pricing", "  pricing "))

    def test_the_form_in_a_note(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "Q4 Planning"
            write(folder / "Q4 Planning.md", "---\ntitle: Q4 Planning\nspoken: fourth quarter planning\n---\n")
            self.assertEqual("fourth quarter planning", lib.spoken_of(folder))
            self.assertEqual("", lib.spoken_of(Path(tmp) / "Pricing"))

    def test_a_clash_through_a_spoken_form(self):
        self.assertIsNone(lib.spoken_clash("Q4 Planning", "Q3 Planning"))
        self.assertEqual(("fourth quarter planning", "Fourth Quarter Planning"),
                         lib.spoken_clash("Q4 Planning", "Fourth Quarter Planning", "fourth quarter planning"))

    def test_a_digit_is_heard_as_its_word(self):
        self.assertEqual("qfourplanning", lib.normalise_name("Q4 Planning"))
        self.assertFalse(lib.sounds_alike("Q4 Planning", "Q3 Planning"))
        self.assertFalse(lib.sounds_alike("Launch 2026", "Launch 2027"))
        self.assertTrue(lib.sounds_alike("Q4 Planning", "Q Four Planning"))


class TestSoundsAlike(unittest.TestCase):
    def test_alike(self):
        for a, b in [
            ("Pricing", "pricing"),
            ("Birch & Co", "Birch and Co"),
            ("Blue Bird", "Bluebird"),
            ("Pricing", "Prizing"),
            ("Acme", "Akme"),
            ("Philips", "Fillips"),
            ("Contract", "Contracts"),
            ("Knight", "Night"),
        ]:
            self.assertTrue(lib.sounds_alike(a, b), (a, b))

    def test_distinct(self):
        for a, b in [
            ("Pricing", "Procurement"),
            ("Operations", "Opportunities"),
            ("Work", "Personal"),
            ("Supply Review", "Market Entry"),
            ("Tax", "Tip"),
            ("Acme Review", "Birch Entry"),
        ]:
            self.assertFalse(lib.sounds_alike(a, b), (a, b))

    def test_one_edit_counts_only_from_four_letters(self):
        self.assertEqual(1, lib.edit_distance("tax", "tab"))
        self.assertFalse(lib.sounds_alike("Tax", "Tab"))
        self.assertTrue(lib.sounds_alike("Tabs", "Taps"))


class TestTagFor(unittest.TestCase):
    """The tag offered for a party. One algorithm, here, for the installer's
    question and for `scaffold.py party`, so a workspace can never hold a tag
    its own installer would have refused. Nobody is ever asked for one."""

    def test_the_plain_answer_is_the_first_word(self):
        self.assertEqual("acme", lib.tag_for("Acme Corp"))
        self.assertEqual("birch", lib.tag_for("Birch & Co"))
        self.assertEqual("cafe", lib.tag_for("Cafe\u0301 Birch"))        # accents dropped, not transliterated away
        self.assertEqual("olark", lib.tag_for("O'Lark Partners"))

    def test_a_collision_widens_with_the_next_word(self):
        self.assertEqual("acme-corp", lib.tag_for("Acme Corp", {"acme"}))
        self.assertEqual("acme-corp-ltd", lib.tag_for("Acme Corp Ltd", {"acme", "acme-corp"}))
        # The installer holds its tags as {tag: name}; its keys are the taken ones.
        self.assertEqual("acme-corp", lib.tag_for("Acme Corp", {"acme": "Acme Ltd"}))

    def test_then_the_zone_is_folded_in(self):
        """One organisation in two capacities: the zone is what tells them apart,
        and the wider tag is what a wall between the two is written in."""
        self.assertEqual("acme-consulting", lib.tag_for("Acme Corp", {"acme", "acme-corp"}, "Consulting"))
        self.assertEqual("cobalt-work", lib.tag_for("Cobalt", {"cobalt"}, "Work"))
        self.assertEqual("cobalt", lib.tag_for("Cobalt", (), "Work"))     # no collision, no zone in the tag

    def test_then_a_number(self):
        """The last resort, where the name has no more words and the zone is taken too."""
        self.assertEqual("cobalt-2", lib.tag_for("Cobalt", {"cobalt"}))
        self.assertEqual("cobalt-2", lib.tag_for("Cobalt", {"cobalt", "cobalt-work"}, "Work"))
        self.assertEqual("cobalt-3", lib.tag_for("Cobalt", {"cobalt", "cobalt-2"}))

    def test_nothing_to_offer_is_said_as_nothing(self):
        """A name no tag can come from: the caller asks rather than inventing one."""
        for name in ("4Birch", "4Birch Holdings", "12 Cobalt Lanes", "!!!", "", None):
            self.assertEqual("", lib.tag_for(name), name)
        self.assertEqual("", lib.tag_for("Cobalt", {"cobalt"} | {"cobalt-%d" % n for n in range(2, 10)}))
        self.assertEqual("", lib.tag_for("A" * 40))                        # longer than a tag may be

    def test_every_answer_is_one_the_rule_accepts(self):
        taken = set()
        for name in ("Acme Corp", "Birch & Co", "O'Lark Partners", "Dune-Cedar Group", "Zoe\u0308 & U\u0308nal",
                     "Acme Corp", "Acme Corp", "Acme Corp"):
            tag = lib.tag_for(name, taken, "Work")
            self.assertRegex(tag, lib.TAG_RE, name)
            self.assertNotIn(tag, taken, name)
            taken.add(tag)
        self.assertIn("one lowercase word", lib.TAG_RULE)


class TestContext(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        write(self.root / "System" / "rules.md", "# Rules\n")
        write(self.root / "System" / "context.md", CONTEXT)
        self.ctx = lib.load_context(self.root)

    def tearDown(self):
        self._tmp.cleanup()

    def test_parties(self):
        self.assertEqual({"acme", "birch"}, set(self.ctx["parties"]))
        self.assertEqual({"party": "Birch & Co", "what": "Client. Market-entry advice; competes with Acme", "zone": "Work",
                          "domains": ["birchco.example", "mail.birchco.example"], "walled": True, "flag": "yes"},
                         self.ctx["parties"]["birch"])
        self.assertEqual(["acmecorp.example"], self.ctx["parties"]["acme"]["domains"])

    def test_flags(self):
        self.assertTrue(self.ctx["pending"])                 # no Walled column on the Zones table: derived
        self.assertEqual({"Work": True, "Personal": True}, self.ctx["zone_walled"])
        self.assertTrue(lib.walled(self.ctx, "Work"))
        self.assertTrue(lib.walled(self.ctx, "Ghost"))        # a zone the table lacks is walled
        self.assertNotIn("walls", self.ctx)

    def test_people_and_aliases(self):
        self.assertEqual({"name": "Theo Marsh", "party": "birch", "role": "Managing partner"}, self.ctx["people"][1])
        self.assertEqual("Birch & Co", self.ctx["aliases"]["birchen co"])
        self.assertEqual("Birch & Co", self.ctx["aliases"]["birch and co"])
        self.assertEqual("Dana Whitlock", self.ctx["aliases"]["dana whitlaw"])

    def test_zones(self):
        self.assertEqual(["Work", "Personal"], list(self.ctx["zones"]))

    def test_missing_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx = lib.load_context(tmp)
        self.assertEqual({}, ctx["parties"])
        self.assertEqual({}, ctx["zone_walled"])


class TestWorkspaceRoot(unittest.TestCase):
    def test_walks_up(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            write(root / "System" / "rules.md", "# Rules\n")
            deep = root / "Zones" / "Work" / "Acme Review"
            deep.mkdir(parents=True)
            note = write(deep / "Acme Review.md", "x")
            self.assertEqual(root, lib.workspace_root(deep))
            self.assertEqual(root, lib.workspace_root(note))
            self.assertEqual(root, lib.workspace_root(root))

    def test_none_found(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileNotFoundError):
                lib.workspace_root(tmp)


class TestRepositories(unittest.TestCase):
    """The pieces the installer and scaffold.py both use to make a zone."""

    def test_skill_links_point_at_the_one_skills_folder(self):
        root = Path("/ws")
        self.assertEqual([(root / "Zones/Work/.claude/skills", "../../../System/skills"),
                          (root / "Zones/Work/.agents/skills", "../../../System/skills")],
                         lib.skill_links(root, root / "Zones" / "Work"))
        self.assertEqual((root / ".agents/skills", "../System/skills"), lib.skill_links(root, root)[1])

    def test_table_row(self):
        self.assertEqual("| Garden | House \\| garden, all on one line |",
                         lib.table_row(["Garden", "House | garden,\nall on one line"]))

    @unittest.skipUnless(HAVE_GIT, "git is not installed")
    def test_init_repo(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, GIT_ENV):
            repo = Path(tmp).resolve()
            write(repo / "Todo.md", "# Garden: open actions\n")
            lib.init_repo(repo, "Garrick: Garden created", {"user.name": "Jo Example", "user.email": lib.LOCAL_EMAIL})
            self.assertEqual("main", lib.git(["rev-parse", "--abbrev-ref", "HEAD"], repo))
            self.assertEqual("Garrick: Garden created", lib.git(["log", "--format=%s"], repo))
            self.assertEqual("garrick@localhost", lib.git(["config", "--local", "user.email"], repo))
            self.assertEqual("", lib.hooks_path(repo))
            lib.git(["config", "core.hooksPath", "/elsewhere"], repo)
            self.assertEqual("/elsewhere", lib.hooks_path(repo))
            empty = repo / "Empty"
            empty.mkdir()
            with self.assertRaises(lib.GitError) as caught:  # nothing to commit
                lib.init_repo(empty, "First")
            self.assertIn("git commit -q -m First failed in", str(caught.exception))


class TestVersion(unittest.TestCase):
    def test_said_in_one_sentence(self):
        self.assertEqual("Garrick 3f9c2ab of 4 October 2026, installed from a download.",
                         lib.say_version({"commit": "3f9c2ab", "date": "2026-10-04", "from": "download"}))
        self.assertEqual("Garrick 3f9c2ab of 4 October 2026, installed from a clone with changes not committed.",
                         lib.say_version({"commit": "3f9c2ab", "date": "2026-10-04", "from": "clone", "modified": True}))
        for stamp in ({}, {"commit": "unknown", "from": "copy"}):
            self.assertIn("version unknown", lib.say_version(stamp))

    def test_read_from_the_workspace(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual({}, lib.read_version(tmp))
            write(Path(tmp) / "System" / "garrick-version.json", '{"commit": "3f9c2ab"}')
            self.assertEqual({"commit": "3f9c2ab"}, lib.read_version(tmp))
            write(Path(tmp) / "System" / "garrick-version.json", "not json")
            self.assertEqual({}, lib.read_version(tmp))

    def fake_band(self, tmp, commit="3b61b83", date="2026-10-01", version=None):
        """A home with settings that name a band, and the Garrick it came in."""
        home, garrick = Path(tmp) / "home", Path(tmp) / "older"
        band = garrick / "extras" / "mods" / "garrick-band"
        band.mkdir(parents=True)
        write(home / ".claude" / "settings.json", json.dumps({"env": {"CLAUDE_CODE_PLUGIN_DIRS": str(band)}}))
        write(garrick / "VERSION", version if version is not None else "# Which Garrick\ncommit: %s\ndate: %s\n" % (commit, date))
        root = Path(tmp) / "ws"
        write(root / "System" / "garrick-version.json", '{"commit": "c16b738a", "date": "2026-11-10"}')
        return home, root, band

    def test_a_band_from_another_commit_is_said_to_be_stale(self):
        with tempfile.TemporaryDirectory() as tmp:
            home, root, band = self.fake_band(tmp)
            self.assertEqual(["The Garrick band that your settings name (%s) is from 3b61b83 of 2026-10-01; the workspace runs "
                              "c16b738a of 2026-11-10. Run `python3 update.py` from the newer Garrick, or see Updating." % band],
                             lib.stale_bands(root, home))

    def test_a_band_that_is_current_or_cannot_be_read_says_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            home, root, band = self.fake_band(tmp, commit="c16b738")           # a prefix of the stamp's commit
            self.assertEqual([], lib.stale_bands(root, home))
        for version in ("commit: $Format:%h$\n", "date: 2026-10-01\n", ""):  # a clone, no commit, nothing
            with tempfile.TemporaryDirectory() as tmp:
                home, root, band = self.fake_band(tmp, version=version)
                self.assertEqual([], lib.stale_bands(root, home))
        with tempfile.TemporaryDirectory() as tmp:
            home, root, band = self.fake_band(tmp, date="2026-11-12")           # the newer one
            self.assertEqual([], lib.stale_bands(root, home))
        with tempfile.TemporaryDirectory() as tmp:
            home, root, band = self.fake_band(tmp)
            (band.parent.parent.parent / "VERSION").unlink()
            self.assertEqual([], lib.stale_bands(root, home))
            (root / "System" / "garrick-version.json").write_text("{", encoding="utf-8")
            self.assertEqual([], lib.stale_bands(root, home))
            self.assertEqual([], lib.stale_bands(root, Path(tmp) / "nowhere"))
            write(home / ".claude" / "settings.json", "not json")
            self.assertEqual([], lib.stale_bands(root, home))

    def test_fingerprints_leave_out_answers_the_stamp_links_and_git(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for rel in ("AGENTS.md", "System/rules.md", "System/context.md", "System/garrick-version.json", "Zones/Work/.git/config"):
                write(root / rel, rel)
            os.symlink("System", root / "link")
            found = lib.fingerprints(root, [p for p in root.rglob("*")] + [Path("/elsewhere/file")])
            self.assertEqual(["AGENTS.md", "System/rules.md"], list(found))
            self.assertEqual(lib.fingerprint(root / "AGENTS.md"), found["AGENTS.md"])

    def test_link_on_the_way(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "base"
            write(base / "real" / "file.md", "x")
            os.symlink("real", base / "linked")
            os.symlink("real/file.md", base / "real" / "leaf.md")
            self.assertIsNone(lib.link_on_the_way(base, base / "real" / "file.md"))
            self.assertIsNone(lib.link_on_the_way(base, base / "real" / "not-yet.md"))
            self.assertEqual(base / "linked", lib.link_on_the_way(base, base / "linked" / "file.md"))
            self.assertEqual(base / "real" / "leaf.md", lib.link_on_the_way(base, base / "real" / "leaf.md"))
            outside = Path(tmp) / "elsewhere.md"
            self.assertEqual(outside, lib.link_on_the_way(base, outside))
            climbing = base / "real" / ".." / ".." / "elsewhere.md"
            self.assertEqual(climbing, lib.link_on_the_way(base, climbing))
            # The base itself may be a link: only what lies below it counts.
            os.symlink(str(base), Path(tmp) / "alias")
            self.assertIsNone(lib.link_on_the_way(Path(tmp) / "alias", Path(tmp) / "alias" / "real" / "file.md"))

    def test_changes_are_counted_and_said(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for rel in ("a.md", "b.md", "c.md"):
                write(root / rel, rel)
            stamp = {"commit": "3f9c2ab", "files": lib.fingerprints(root, root.iterdir())}
            self.assertEqual((3, 0, 0), lib.installed_changes(root, stamp))
            self.assertEqual("All 3 files Garrick wrote are as it wrote them.", lib.say_changes(root, stamp))
            write(root / "a.md", "mine now")
            (root / "b.md").unlink()
            self.assertEqual((3, 1, 1), lib.installed_changes(root, stamp))
            self.assertEqual("Of the 3 files Garrick wrote, 1 changed and 1 gone since.", lib.say_changes(root, stamp))
            self.assertEqual("", lib.say_changes(root, {"commit": "3f9c2ab"}))      # installed before the list existed

    def test_new_files_join_only_a_stamp_that_keeps_a_list(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write(root / "Zones/Advisory/AGENTS.md", "zone")
            write(root / "System" / "garrick-version.json", '{"commit": "3f9c2ab"}')
            self.assertFalse(lib.record_written(root, [root / "Zones/Advisory/AGENTS.md"]))
            self.assertEqual({"commit": "3f9c2ab"}, lib.read_version(root))
            write(root / "System" / "garrick-version.json", '{"commit": "3f9c2ab", "files": {"AGENTS.md": "x"}}')
            self.assertTrue(lib.record_written(root, [root / "Zones/Advisory/AGENTS.md"]))
            self.assertEqual(["AGENTS.md", "Zones/Advisory/AGENTS.md"], list(lib.read_version(root)["files"]))


class TestLanding(unittest.TestCase):
    """landing and the writers built on it: a file lands in the folder checked
    for it, or nowhere. A link that stays inside that folder is fine."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "ws"
        self.home = self.root / "Zones" / "Work" / "Acme"
        self.other = self.root / "Zones" / "Work" / "Birch"
        write(self.home / "Archive" / "Sources" / "keep.md", "x")
        write(self.other / "Sources" / "keep.md", "x")

    def tearDown(self):
        self._tmp.cleanup()

    def birch(self):
        return sorted(p.name for p in (self.other / "Sources").iterdir())

    def test_a_link_inside_home_is_followed(self):
        os.symlink("Archive/Sources", str(self.home / "Sources"))
        dest = self.home / "Sources" / "new.md"
        self.assertEqual((self.home / "Archive" / "Sources").resolve() / "new.md",
                         lib.landing(self.root, self.home, dest))
        self.assertEqual(dest, lib.write_new(self.root, self.home, dest, b"hello"))
        self.assertEqual("hello", (self.home / "Archive" / "Sources" / "new.md").read_text())

    def test_a_link_out_of_home_is_refused_even_inside_the_workspace(self):
        os.symlink(str(self.other / "Sources"), str(self.home / "Sources"))
        with self.assertRaises(lib.OffCourse) as caught:
            lib.write_new(self.root, self.home, self.home / "Sources" / "new.md", b"x")
        self.assertEqual(self.home / "Sources", caught.exception.link)
        self.assertEqual(["keep.md"], self.birch())

    def test_a_home_outside_the_workspace_is_refused(self):
        outside = Path(self._tmp.name) / "outside"
        outside.mkdir()
        away = self.root / "Zones" / "Work" / "Away"
        os.symlink(str(outside), str(away))
        with self.assertRaises(lib.OffCourse) as caught:
            lib.write_new(self.root, away, away / "x.md", b"x")
        self.assertEqual(away, caught.exception.link)
        self.assertEqual([], list(outside.iterdir()))

    def test_a_link_at_the_file_and_a_climb_are_refused(self):
        leaf = self.home / "leaf.md"
        os.symlink("Archive/Sources/keep.md", str(leaf))
        for path in (leaf, self.home / ".." / "Birch" / "x.md", self.other / "x.md"):
            with self.subTest(path=path), self.assertRaises(lib.OffCourse):
                lib.landing(self.root, self.home, path)

    def test_a_link_put_at_the_file_since_the_check(self):
        dest = self.home / "Sources" / "new.md"
        planted = self.other / "Sources" / "planted.md"
        checked = lib.landing

        def plant(*args):
            out = checked(*args)
            out.parent.mkdir(parents=True, exist_ok=True)
            os.symlink(str(planted), str(dest))
            return out
        with mock.patch.object(lib, "landing", plant), self.assertRaises(FileExistsError) as caught:
            lib.write_new(self.root, self.home, dest, b"x")
        self.assertEqual(str(dest), caught.exception.filename)
        self.assertFalse(planted.exists())
        dest.unlink()
        with mock.patch.object(lib, "landing", plant):     # write_over replaces the link, never follows it
            lib.write_over(self.root, self.home, dest, b"over")
        self.assertFalse(dest.is_symlink())
        self.assertEqual("over", dest.read_text())
        self.assertFalse(planted.exists())
        self.assertEqual(["new.md"], sorted(p.name for p in dest.parent.iterdir()))  # no temporary file left

    def test_a_folder_swapped_for_a_link_since_the_check(self):
        folder = self.home / "Archive" / "Sources"
        checked = lib.landing

        def swap(*args):
            out = checked(*args)
            shutil.rmtree(str(folder))
            os.symlink(str(self.other / "Sources"), str(folder))
            return out
        with mock.patch.object(lib, "landing", swap), self.assertRaises(lib.OffCourse):
            lib.write_new(self.root, self.home, folder / "new.md", b"x")
        self.assertEqual(["keep.md"], self.birch())

    def test_move_new_keeps_bytes_and_times_and_never_reads_a_link(self):
        inbox = self.root / "Zones" / "Work" / "Inbox"
        src = write(inbox / "a.csv", "1,2\n")
        os.utime(str(src), (1_000_000_000, 1_000_000_000))
        dest = self.home / "Sources" / "a.csv"
        lib.move_new(self.root, self.home, src, dest)
        self.assertFalse(src.exists())
        self.assertEqual("1,2\n", dest.read_text())
        self.assertEqual(1_000_000_000, int(dest.stat().st_mtime))
        link = inbox / "b.csv"
        os.symlink(str(self.other / "Sources" / "keep.md"), str(link))
        with self.assertRaises(OSError):
            lib.move_new(self.root, self.home, link, self.home / "Sources" / "b.csv")
        self.assertTrue(link.is_symlink())
        self.assertFalse((self.home / "Sources" / "b.csv").exists())
        again = write(inbox / "a.csv", "new\n")
        with self.assertRaises(FileExistsError):
            lib.move_new(self.root, self.home, again, dest)
        self.assertTrue(again.exists())
        self.assertEqual("1,2\n", dest.read_text())


class TestKeptChoices(unittest.TestCase):
    """The choices a user makes once and keeps -- each zone's colour and icon,
    and how a thread opens -- live in System/garrick-settings.json, committed
    with the workspace, and are read and written here and nowhere else (#81).
    Up to 0.24.0 they sat in System/generated/status-settings.json, which is
    never committed; migrate_shared_settings() copies them across without
    replacing a newer choice."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "ws"
        write(self.root / "System" / "rules.md", "# Rules\n")
        self.addCleanup(self._tmp.cleanup)

    def was(self, data, when=None):
        """What an older Garrick saved, written before or after the settings file."""
        write(self.root / "System" / "generated" / "status-settings.json", json.dumps(data))
        if when is not None:
            os.utime(str(self.root / "System" / "generated" / "status-settings.json"), (when, when))

    def settings(self):
        return json.loads((self.root / "System" / "garrick-settings.json").read_text(encoding="utf-8"))

    def stamp(self):
        return (self.root / "System" / "garrick-settings.json").stat().st_mtime

    def test_saved_and_read_back_with_the_rest_of_the_file_kept(self):
        write(self.root / "System" / "garrick-settings.json", json.dumps({"release-repository": "birch-co/garrick"}))
        lib.save_preferences(self.root, {"zones": {"Work": {"color": "Teal", "icon": "briefcase"}}})
        lib.save_preferences(self.root, {"launchers": {"note": True, "cmux": False}, "default": "note"})
        self.assertEqual({"zones": {"Work": {"color": "Teal", "icon": "briefcase"}},
                          "launchers": {"note": True, "cmux": False}, "default": "note"},
                         lib.preferences(self.root))
        self.assertEqual("birch-co/garrick", self.settings()["release-repository"])      # a setting of its own is left alone
        self.assertEqual("birch-co/garrick", lib.release_repository(self.root))

    def test_nothing_saved_is_no_choice_and_an_unknown_key_is_refused(self):
        self.assertEqual({}, lib.preferences(self.root))
        write(self.root / "System" / "garrick-settings.json", "not json")
        self.assertEqual({}, lib.preferences(self.root))
        with self.assertRaises(ValueError):
            lib.save_preferences(self.root, {"theme": "dark"})      # what a window remembers stays in the window

    def test_an_older_garricks_choices_are_copied_once(self):
        self.was({"zones": {"Work": {"color": "Teal"}}, "launchers": {"note": True}, "default": "note"})
        self.assertEqual({"zones": {"Work": {"color": "Teal"}}, "launchers": {"note": True}, "default": "note"},
                         lib.preferences(self.root))                # read before the migration, so nothing is lost
        self.assertEqual(["launchers", "zones"], lib.migrate_shared_settings(self.root))
        self.assertEqual({"zones": {"Work": {"color": "Teal"}}, "launchers": {"note": True}, "default": "note"},
                         self.settings())
        stamp = (self.root / "System" / "garrick-settings.json").stat().st_mtime
        self.assertEqual([], lib.migrate_shared_settings(self.root))   # run again: nothing to copy, nothing written
        self.assertEqual(stamp, (self.root / "System" / "garrick-settings.json").stat().st_mtime)

    def test_the_newer_choice_wins_either_way_round(self):
        lib.save_preferences(self.root, {"zones": {"Work": {"color": "Rose"}, "Personal": {"icon": "house"}},
                                         "launchers": {"note": True, "cmux": True}, "default": "cmux"})
        self.was({"zones": {"Work": {"color": "Teal"}, "Books": {"color": "Olive"}},
                  "launchers": {"note": True}, "default": "note"}, when=self.stamp() - 60)
        # Saved here last, so Work and the launchers stand; only Books, which
        # this file has never held, comes across.
        self.assertEqual(["zones"], lib.migrate_shared_settings(self.root))
        self.assertEqual({"Work": {"color": "Rose"}, "Personal": {"icon": "house"}, "Books": {"color": "Olive"}},
                         self.settings()["zones"])
        self.assertEqual(({"note": True, "cmux": True}, "cmux"),
                         (self.settings()["launchers"], self.settings()["default"]))
        self.assertEqual([], lib.migrate_shared_settings(self.root))
        # The other way round: saved there last, so that is the newer choice,
        # and a zone only this file holds is still kept.
        self.was({"zones": {"Work": {"color": "Teal"}}, "launchers": {"note": True}, "default": "note"},
                 when=self.stamp() + 60)
        self.assertEqual({"Work": {"color": "Teal"}, "Personal": {"icon": "house"}, "Books": {"color": "Olive"}},
                         lib.preferences(self.root)["zones"])
        self.assertEqual(["launchers", "zones"], lib.migrate_shared_settings(self.root))
        self.assertEqual(({"Work": {"color": "Teal"}, "Personal": {"icon": "house"}, "Books": {"color": "Olive"}}, "note"),
                         (self.settings()["zones"], self.settings()["default"]))
        self.assertEqual([], lib.migrate_shared_settings(self.root))   # the same choice again is not a change

    def test_nothing_to_copy_from_and_nothing_that_reads(self):
        self.assertEqual([], lib.migrate_shared_settings(self.root))
        write(self.root / "System" / "generated" / "status-settings.json", "{")
        self.assertEqual(([], {}), (lib.migrate_shared_settings(self.root), lib.preferences(self.root)))
        self.was(["Work"])
        self.assertEqual([], lib.migrate_shared_settings(self.root))
        self.assertFalse((self.root / "System" / "garrick-settings.json").exists())


if __name__ == "__main__":
    unittest.main()


class TestMailModulesLoadLate(unittest.TestCase):
    """The `email` modules load in the mail functions only (#942): every hook and tool that loads the library and reads
    no mail is spared them. The mail functions answer as before."""

    TOOLS = Path(__file__).resolve().parent.parent / "template" / "System" / "tools"
    MAIL = (b"From: Dana Whitlock <dana@acme.example>\r\nTo: jo@home.example\r\nSubject: Pallets\r\n"
            b"Date: Tue, 10 Mar 2026 09:00:00 +0100\r\n\r\nThe pallets ship Friday.\r\n")

    def probe(self, code):
        done = subprocess.run([sys.executable, "-I", "-c", "import sys; sys.path.insert(0, %r); import garrick_lib\n%s"
                               % (str(self.TOOLS), code)], capture_output=True, text=True, timeout=60)
        self.assertEqual(0, done.returncode, done.stderr)
        return done.stdout.split()

    def test_importing_the_library_loads_no_email_module(self):
        loaded = self.probe("print(' '.join(m for m in sys.modules if m == 'email' or m.startswith('email.')) or '-')")
        self.assertEqual(["-"], loaded)

    def test_the_mail_functions_load_them_and_answer_as_before(self):
        mail = lib.parse_mail_bytes(self.MAIL)
        self.assertEqual("2026-03-10", mail["date"])
        self.assertEqual("Pallets", mail["subject"])
        self.assertEqual("dana@acme.example", mail["from"][0][1])
        self.assertEqual("2026-03-10", lib.mail_date("Tue, 10 Mar 2026 09:00:00 +0100"))
        self.assertNotIn(b"jo@home.example", lib.strip_recipients(self.MAIL))
        self.assertEqual(["acme"], lib.stamped_parties(lib.stamp_parties(self.MAIL, ["acme"])))
        self.assertEqual([], lib.mail_attachments(self.MAIL))
        self.assertEqual(["2026-03-10", "Pallets"], self.probe(
            "m = garrick_lib.parse_mail_bytes(%r); print(m['date'], m['subject'])" % self.MAIL))
