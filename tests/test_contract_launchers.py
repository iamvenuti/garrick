"""Which apps a row can be opened in, held as a contract (`System/tools/view_launchers.py`, 0.90.0, L1).

    cd tests && python3 -m unittest test_contract_launchers

    fields      each record has exactly the fields written below; one added or removed fails
    agreement   with fake app folders (never this Mac's), the reader's state, installed keys and reasons are the page's own
                (`status.launcher_state` and `status.launchers_installed`, given fake folders), and `ways()` is the choice the page's `Panel.opener` makes
    reads only  reading the folders writes nothing, opens no app, and the document is JSON
"""
from __future__ import annotations

import json
import plistlib
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

import fake_cmux  # noqa: E402
from test_status import REPO, status  # noqa: E402

TOOLS = REPO / "template" / "System" / "tools"
sys.path.insert(0, str(TOOLS))
import view  # noqa: E402
import view_launchers  # noqa: E402

FROZEN = {
    "launchers": ("api", "installed", "launchers"),
    "launcher": ("key", "label", "verb", "ok", "why", "new_session"),
    "ways": ("ways", "default", "main"),
}


def setUpModule():
    fake_cmux.start()


def tearDownModule():
    fake_cmux.stop()


def app(folder: Path, name: str, bundle=None, schemes=()):
    """A fake app: a folder named `<name>.app` with an Info.plist, or none when `bundle` is False."""
    root = folder / (name + ".app") / "Contents"
    root.mkdir(parents=True)
    if bundle is not False:
        info = {"CFBundleIdentifier": bundle} if bundle else {}
        if schemes:
            info["CFBundleURLTypes"] = [{"CFBundleURLSchemes": list(schemes)}]
        (root / "Info.plist").write_bytes(plistlib.dumps(info))


def imports_of(text: str) -> set:
    """The modules a source imports, by their top name, from its syntax tree."""
    import ast
    out = set()
    for n in ast.walk(ast.parse(text)):
        if isinstance(n, ast.Import):
            out |= {a.name.split(".")[0] for a in n.names}
        elif isinstance(n, ast.ImportFrom):
            out.add((n.module or "").split(".")[0])
    return out


class Case(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name).resolve()

    def folders(self, **have):
        """Folders of fake apps: each keyword is an app and what it has, one of the cases the page tells apart."""
        a, b = self.base / "A", self.base / "B"
        a.mkdir(exist_ok=True)
        b.mkdir(exist_ok=True)
        if have.get("cmux"):
            app(a, "cmux", "com.cmuxterm.app")
        if have.get("claude") == "ok":
            app(b, "Claude", "com.anthropic.claudefordesktop", ("claude",))
        elif have.get("claude") == "old":
            app(b, "Claude", "com.anthropic.claudefordesktop", ())
        elif have.get("claude") == "bare":
            app(b, "Claude", False)
        if have.get("codex") == "ok":
            app(a, "Codex", "com.openai.codex", ("codex",))
        elif have.get("codex") == "chatgpt":
            app(a, "ChatGPT", "com.openai.chat", ("chatgpt",))
        return [a, b]


MIXES = ({}, {"cmux": True}, {"claude": "ok"}, {"claude": "old"}, {"claude": "bare"}, {"codex": "ok"}, {"codex": "chatgpt"},
         {"cmux": True, "claude": "ok", "codex": "ok"}, {"cmux": True, "claude": "old", "codex": "chatgpt"})


class TestFields(Case):
    def test_the_module_names_the_fields_this_test_froze(self):
        self.assertEqual(FROZEN, view_launchers.FIELDS)

    def test_each_record_has_exactly_its_fields(self):
        doc = view_launchers.document(["finder", "cmux"], {"claude": view_launchers.NO_NEW_SESSION % "Claude"}, ["cmux"])
        self.assertEqual(set(FROZEN["launchers"]), set(doc))
        self.assertEqual(["finder"], doc["installed"])
        by = {r["key"]: r for r in doc["launchers"]}
        self.assertEqual(["finder", "cmux", "codex", "claude"], [r["key"] for r in doc["launchers"]])
        for r in doc["launchers"]:
            self.assertEqual(set(FROZEN["launcher"]), set(r))
        self.assertEqual((True, None), (by["finder"]["ok"], by["finder"]["why"]))
        self.assertEqual((False, view_launchers.LEFT_OUT), (by["cmux"]["ok"], by["cmux"]["why"]))        # it works, and the build left it out
        self.assertEqual(view_launchers.NOT_INSTALLED, by["codex"]["why"])
        self.assertEqual(view_launchers.NO_NEW_SESSION % "Claude", by["claude"]["why"])
        self.assertEqual((True, True), (by["codex"]["new_session"], by["claude"]["new_session"]))
        self.assertEqual("Reveal in Finder", by["finder"]["verb"])

    def test_ways_has_exactly_its_fields(self):
        w = view_launchers.ways(["finder", "cmux", "claude"], {}, "cmux")
        self.assertEqual(set(FROZEN["ways"]), set(w))

    def test_the_document_is_json(self):
        doc = view_launchers.document(["finder"])
        self.assertEqual(doc, json.loads(json.dumps(doc)))


class TestAgreement(Case):
    def test_the_state_is_the_pages_state_for_every_mix_of_fake_apps(self):
        n = 0
        for have in MIXES:
            folders = self.folders(**have)
            with mock.patch.object(status.sys, "platform", "darwin"):           # the page asks the Mac; the apps here are fake ones
                old = status.launcher_state(folders)
                kept = status.launchers_installed(folders)
            new = view_launchers.state(folders)
            self.assertEqual(old, new, have)
            self.assertEqual(kept, view_launchers.installed(new), have)
            n += 1
            for p in (self.base / "A", self.base / "B"):          # a fresh pair of folders for the next mix
                import shutil
                shutil.rmtree(p)
        self.assertEqual(len(MIXES), n)

    def test_a_mac_that_is_not_one_says_so_for_every_launcher(self):
        with mock.patch.object(status.sys, "platform", "linux"):
            old = status.launcher_state([])
        self.assertEqual(old, view_launchers.state([], mac=False))

    def test_the_document_names_the_pages_reasons(self):
        folders = self.folders(claude="old", codex="chatgpt")
        found = view_launchers.state(folders)
        doc = view_launchers.document(view_launchers.installed(found), found)
        with mock.patch.object(status.sys, "platform", "darwin"):
            old, kept = status.launcher_state(folders), status.launchers_installed(folders)
        self.assertEqual({k: v for k, v in old.items() if v}, {r["key"]: r["why"] for r in doc["launchers"] if r["why"]})
        self.assertEqual(list(kept), doc["installed"])


class TestWays(Case):
    """`Panel.opener`, as the page's script chooses: the note unless it is off, then the apps that are on and installed where the row has a
    folder and the host is the app; the default falls back to the first; the menu lists the apps, then the folder and the note."""

    def test_the_menu_lists_the_apps_then_the_folder_and_the_note(self):
        w = view_launchers.ways(["finder", "cmux", "codex", "claude"], {}, "claude")
        self.assertEqual({"ways": ["cmux", "claude", "codex", "finder", "note"], "default": "claude", "main": "Resume"}, w)

    def test_an_app_turned_off_or_not_installed_is_not_offered_and_a_default_that_is_gone_falls_back(self):
        self.assertEqual(["cmux", "finder", "note"], view_launchers.ways(["finder", "cmux", "claude"], {"claude": False}, "note")["ways"])
        self.assertEqual("note", view_launchers.ways(["finder"], {}, "cmux")["default"])
        self.assertEqual("finder", view_launchers.ways(["finder"], {"note": False}, "cmux")["default"])

    def test_a_row_without_a_folder_or_a_browser_offers_the_note_alone(self):
        self.assertEqual(["note"], view_launchers.ways(["finder", "cmux"], {}, "cmux", folder=False)["ways"])
        self.assertEqual(["note"], view_launchers.ways(["finder", "cmux"], {}, "cmux", host=False)["ways"])
        self.assertEqual(["note"], view_launchers.ways([], {"note": False}, "note")["ways"])


class TestReadsOnly(Case):
    def test_reading_the_folders_writes_nothing(self):
        folders = self.folders(cmux=True, claude="ok")
        before = sorted((str(p), p.stat().st_mtime_ns) for f in folders for p in f.rglob("*"))
        view_launchers.state(folders)
        self.assertEqual(before, sorted((str(p), p.stat().st_mtime_ns) for f in folders for p in f.rglob("*")))

    def test_view_reaches_the_reader_and_it_is_standard_library(self):
        self.assertEqual(FROZEN, view.launchers_reader().FIELDS)
        text = (TOOLS / "view_launchers.py").read_text(encoding="utf-8")
        imports = imports_of(text)
        self.assertEqual({"__future__", "plistlib", "sys", "pathlib", "typing"}, imports)
        for bad in (".write_text(", ".write_bytes(", "subprocess", "os.system", "webbrowser"):
            self.assertNotIn(bad, text, bad)


if __name__ == "__main__":
    unittest.main()
