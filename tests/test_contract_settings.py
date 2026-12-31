"""The settings document, held as a contract against the page's own dialog (`System/tools/view_settings.py`, 0.93.0, S1).

    cd tests && python3 -m unittest test_contract_settings

What is held here:

    sections    each of the eight sections of the dialog (Opening work, Ask, Notifications, Older pages, Walls, Remote access, Look, About)
                is seeded with values of its own, and the document holds each value the dialog shows for it. The dialog is the page's
                markup (`status.settings()`); the document is `view_settings.read()`, the one the helper sends
    the helper  `live.py` sends the document only when the app names `settings` in `draws`, builds it again for a change under `System/`
                and for no change in a note, and what it sends is the core's document
    the reader  a part that cannot be read leaves its field empty and the rest of the document intact; reading writes nothing

A test here reads nothing of this Mac: HOME, the jobs folder and the remote state folder are in a temporary folder, and the launchd agents
the notice rows read are a plist in a fake folder.
"""
from __future__ import annotations

import html as htmllib
import json
import os
import plistlib
import re
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "extras" / "remote" / "tests"))

import live_case as lc  # noqa: E402
from remote_fixture import EXTRA  # noqa: E402
from test_settings_ui import SettingsCase  # noqa: E402
from test_status import REPO, status  # noqa: E402
from test_view_model import snapshot  # noqa: E402

TOOLS = REPO / "template" / "System" / "tools"
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(REPO / "extras" / "status"))
import channels  # noqa: E402
import view  # noqa: E402
import view_settings  # noqa: E402

EXTRAS = REPO / "extras" / "status"
SECTIONS = ("launcher-settings", "ask-settings", "notify-settings", "memory-settings", "walls-settings", "remote-settings", "look-settings",
            "about-settings")


# ---- the page's dialog, read back from its markup ------------------------------------------------------------------------------

class Dialog:
    """What a person sees in the dialog's markup: a control's value, whether it is on, which option is chosen."""

    def __init__(self, markup: str):
        self.markup = markup

    def section(self, sid: str) -> str:
        m = re.search(r'<section class="setsec[^"]*" id="%s".*?</section>' % re.escape(sid), self.markup, re.S)
        assert m, "the dialog has no section %s" % sid
        return m.group(0)

    def tag(self, tag: str, **attrs) -> str:
        """The first opening tag of this kind that carries every attribute given (`True` means the attribute alone)."""
        for m in re.finditer(r"<%s\b[^>]*>" % tag, self.markup):
            t = m.group(0)
            if all((re.search(r'\b%s\b' % re.escape(k), t) if v is True else re.search(r'\b%s="%s"' % (re.escape(k), re.escape(str(v))), t))
                   for k, v in attrs.items()):
                return t
        raise AssertionError("no <%s %s> in the dialog" % (tag, attrs))

    def on(self, **attrs) -> bool:
        return bool(re.search(r"\bchecked\b", self.tag("input", **attrs)))

    def value(self, **attrs) -> str:
        return htmllib.unescape(re.search(r'\bvalue="([^"]*)"', self.tag("input", **attrs)).group(1))

    def chosen(self, select_id: str) -> str:
        body = re.search(r'<select[^>]*\bid="%s"[^>]*>(.*?)</select>' % re.escape(select_id), self.markup, re.S).group(1)
        return re.search(r'<option value="([^"]*)" selected', body).group(1)

    def radio(self, name: str) -> str:
        for m in re.finditer(r'<input type="radio" name="%s" value="([^"]*)"([^>]*)>' % re.escape(name), self.markup):
            if re.search(r"\bchecked\b", m.group(2)):
                return m.group(1)
        raise AssertionError("no radio of %s is chosen" % name)

    def attr(self, tag_id: str, name: str) -> str:
        t = re.search(r'<[a-z0-9]+\b[^>]*\bid="%s"[^>]*>' % re.escape(tag_id), self.markup).group(0)
        return htmllib.unescape(re.search(r'\b%s="([^"]*)"' % re.escape(name), t).group(1))

    def text(self, sid: str) -> str:
        return htmllib.unescape(re.sub(r"<[^>]+>", " ", self.section(sid)))


class Seeded(SettingsCase):
    """A workspace with every section of Settings set to a value of its own, a fake HOME and a fake jobs folder."""

    def setUp(self):
        super().setUp()
        base = Path(self._tmp.name).resolve()
        self.base = base
        os.environ["GARRICK_REMOTE_HOME"] = str(base / "remote-state")
        self.addCleanup(os.environ.pop, "GARRICK_REMOTE_HOME", None)
        os.environ["GARRICK_REMOTE_LAUNCHCTL"] = str(base / "no-launchctl-here")         # a test never reaches this Mac's own launchd
        self.addCleanup(os.environ.pop, "GARRICK_REMOTE_LAUNCHCTL", None)
        self.agents = base / "LaunchAgents"
        agents = mock.patch.object(status, "launch_agents", return_value=self.agents)
        agents.start()
        self.addCleanup(agents.stop)
        for name in list(sys.modules):
            if name.startswith("garrick_remote_") or name == "garrick_settings_remote_state":
                del sys.modules[name]
        cmux = base / "cmuxlib.py"
        cmux.write_text("")
        patch = mock.patch.object(status, "CMUXLIB", cmux)
        patch.start()
        self.addCleanup(patch.stop)
        (self.root / "System" / "context.md").write_text(
            "# Context\n\n## Zones\n\n| Zone | Holds | Walled |\n|---|---|---|\n| Work | Client work | yes |\n| Personal | Home | no |\n", encoding="utf-8")

    def seed(self, role="server"):
        """Each of the eight sections, with values that are not the defaults."""
        (self.root / "System" / "remote").symlink_to(EXTRA)                                       # Remote access
        import remote_fixture
        state = remote_fixture.mod("state")
        state.set_address("https://home.example.test", "own")
        state.set_status("on")
        self.role(role, name="mini" if role == "server" else "laptop", **({"server": "mini"} if role == "roaming" else {}))
        self.assistants(registered=True)
        self.settings_file(**{
            "launchers": {"cmux": False, "finder": True}, "default": "claude",                    # Opening work
            "zones": {"Work": {"color": "Teal", "icon": "briefcase"}, "Personal": {"color": "Rose"}},      # Look
            "graph": {"project": "Indigo"}, "graph-place": "window",
            "channels": {"ask": {"tier": "sonnet", "effort": "medium", "autonomy": "full"},        # Ask
                         "telegram": {"tier": "haiku", "effort": "low", "autonomy": "read"}},
            "notifications": {"tell": {"finished": False, "release": False}, "after": 7, "quiet": {"on": False, "from": "21:30", "to": "06:45"},
                              "morning": "all"},                                               # Notifications
            "memory": {"wikis": {"Knowledge": False}, "kinds": {"meetings": {"dormant": 9, "archived": 30}}, "pins": {"todo": False},
                       "wake": False, "reach": "working", "nightly": {"on": False, "min": 25}},   # Older pages
            "read-guard": "enforce", "read-guard-cross-zone": "deny", "connector-tools": ["mcp__*Mail*"],     # Walls
            "connector-tools-skip": ["mcp__weather__*"],
            "release-notice": True, "release-notice-every": 7, "usage-counts": False})            # About
        (self.root / "System" / "garrick-flags.json").write_text(json.dumps({"effort": True}))
        (self.root / "System" / "desk.json").write_text(json.dumps({"agent": "codex"}))
        self.agents.mkdir(exist_ok=True)
        (self.agents / "todo.plist").write_bytes(plistlib.dumps({
            "Label": "home.todo", "ProgramArguments": ["/usr/bin/python3", "/x/job.py", "gr-todo-sweep"],
            "EnvironmentVariables": {"GARRICK_NOTIFY_CMD": "say"}}))
        return self

    def doc(self, **kw):
        return view_settings.read(self.root, EXTRAS, jobs=status.launchd_jobs(), **kw)

    def dialog(self) -> Dialog:
        out = status.settings(self.root, ("claude", "codex", "cmux"), ("Work", "Personal"), status.zone_styles(self.root), True, status.Links(self.root),
                              [("project", "Project", "Teal")], status.graph_styles(self.root))
        return Dialog(out)


class TestEachSectionIsInTheDocument(Seeded):
    """The values the dialog shows, section by section, are the document's."""


    def test_a_saved_list_of_launchers_and_the_old_two_row_form_read_as_the_page_reads_them(self):
        self.seed()
        self.settings_file(launchers=["note", "claude-new"], default="claude-new")
        shared, doc = status.shared_launchers(self.root), self.doc()
        self.assertEqual(shared["launchers"], [k for k in status.LAUNCH_KEYS if k in doc["launchers"]])
        self.assertEqual(shared["default"], doc["default"])
        self.assertEqual("claude", doc["default"])


    def test_each_part_is_asked_for_by_name_and_only_that_part_is_read(self):
        self.seed()
        self.assertEqual({"api", "launchers", "default", "resume_in", "open_with", "zones", "graph", "graph_place", "tidy"}, set(self.doc(only=("choices",))))
        self.assertEqual({"api", "desk_agent"}, set(self.doc(only=("desk",))))
        self.assertEqual(set(view_settings.PARTS), {"desk", "flags", "release", "usage", "walls", "notifications", "channels", "memory", "guard",
                                                    "machine", "remote", "choices", "values"})


    def test_one_saved_default_of_before_reads_as_resume_in_or_open_with_and_nothing_is_written(self):
        # 0.99.0 (#899): the five choices one key could hold, the two 0.79.0 names of an app's second row, and a file with both keys
        self.seed()
        for saved, want in (({"default": "cmux"}, ("cmux", None)), ({"default": "claude"}, ("claude", None)), ({"default": "codex"}, ("codex", None)),
                            ({"default": "finder"}, (None, "finder")), ({"default": "note"}, (None, "note")), ({}, (None, None)),
                            ({"default": "claude-new"}, ("claude", None)),
                            ({"default": "cmux", "open-with": "finder"}, ("cmux", "finder")), ({"default": "finder", "open-with": "note"}, (None, "note")),
                            ({"default": "claude", "open-with": "sideways"}, ("claude", None)), ({"default": 7, "open-with": ["note"]}, (None, None))):
            with self.subTest(saved):
                self.settings_file(launchers={"note": True, "finder": True, "cmux": True, "codex": True, "claude": True}, **saved)
                before = snapshot(self.root)
                doc = self.doc(only=("choices",))
                self.assertEqual(want, (doc["resume_in"], doc["open_with"]))
                self.assertEqual(before, snapshot(self.root))

    def test_a_choice_of_a_wrong_shape_is_dropped_and_the_rest_stays(self):
        self.settings_file(zones={"Work": "Teal", "Personal": {"color": 3, "icon": "star"}}, graph={"project": 4, "thread": "Navy"},
                           launchers="all", default=7, **{"graph-place": "sideways"})
        doc = self.doc()
        self.assertEqual({"Personal": {"icon": "star"}}, doc["zones"])
        self.assertEqual({"thread": "Navy"}, doc["graph"])
        self.assertEqual((None, None, "overview"), (doc["launchers"], doc["default"], doc["graph_place"]))

    def test_it_writes_nothing(self):
        self.seed()
        before = snapshot(self.root)
        remote_before = snapshot(self.base / "remote-state") if (self.base / "remote-state").exists() else None
        json.dumps(self.doc())
        self.assertEqual(before, snapshot(self.root))
        if remote_before is not None:
            self.assertEqual(remote_before, snapshot(self.base / "remote-state"))

    def test_a_part_that_cannot_be_read_leaves_its_field_empty_and_the_rest_whole(self):
        self.seed()
        (self.root / "System" / "garrick-settings.json").write_text("[1, 2")
        doc = self.doc()
        self.assertEqual((None, None, {}, {}, "overview"), (doc["launchers"], doc["default"], doc["zones"], doc["graph"], doc["graph_place"]))
        self.assertEqual("codex", doc["desk_agent"])
        self.assertEqual("roaming" if False else "server", doc["machine"]["role"])
        self.assertTrue(doc["remote"]["installed"])


# ---- the helper -----------------------------------------------------------------------------------------------------------------

class TestTheHelperSendsIt(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.ws, self.home, self.jobs = lc.workspace(Path(self._tmp.name))
        self.helpers = []
        self.addCleanup(lambda: [h.stop() for h in self.helpers])

    def start(self) -> lc.Helper:
        h = lc.Helper(self.ws, self.home, self.jobs)
        self.helpers.append(h)
        return h

    def docs_in(self, h, seconds=2.5):
        got = []
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            try:
                m = h.get(0.4, lambda m: m.get("type") == "doc")
            except AssertionError:
                continue
            got.append((m["name"], m["generation"]))
        return got

    def test_it_is_built_only_for_an_app_that_names_it(self):
        h = self.start()
        first = h.first_docs()
        self.assertNotIn("settings", first)
        h.send({"type": "reread"})
        h.send({"type": "wake"})
        self.assertNotIn("settings", [n for n, g in self.docs_in(h)])
        h.send({"type": "inputs", "draws": ["menu", "todo", "context"]})
        h.send({"type": "reread"})
        self.assertNotIn("settings", [n for n, g in self.docs_in(h)])
        h.send({"type": "inputs", "draws": ["menu", "todo", "settings"]})
        got = h.doc("settings")
        self.assertEqual((1, 1), (got["generation"], got["body"]["api"]))
        self.assertEqual({"api", "desk_agent", "launchers", "default", "resume_in", "open_with", "zones", "graph", "graph_place", "tidy", "flags", "release", "usage_counts", "values",
                          "walls", "notifications", "channels", "memory", "machine", "read_guard", "remote", "extras"}, set(got["body"]))      # G3: the extras rows
        h.send({"type": "inputs", "draws": ["menu", "todo", "settings"]})
        self.assertEqual([], self.docs_in(h), "the same list again built a document")
        h.send({"type": "reread", "documents": ["settings"]})
        self.assertEqual([("settings", 2)], self.docs_in(h))

    def test_what_it_sends_is_the_cores_document(self):
        h = self.start()
        h.first_docs()
        h.send({"type": "inputs", "draws": ["settings"]})
        got = h.doc("settings")["body"]
        expected = json.loads(json.dumps(view_settings.read(self.ws, EXTRAS, jobs={}), default=str))
        # the helper's HOME is its own; the role is read from it, as the page reads it from its own
        self.assertEqual(expected["walls"], got["walls"])
        self.assertEqual(expected["flags"], got["flags"])
        self.assertEqual(expected["release"]["notice_every"], got["release"]["notice_every"])

    def test_a_change_under_system_builds_it_again_and_a_note_does_not(self):
        h = self.start()
        h.first_docs()
        h.send({"type": "inputs", "draws": ["settings"]})
        h.doc("settings")
        self.docs_in(h)
        (self.ws / "System" / "garrick-settings.json").write_text(json.dumps({"usage-counts": False}))
        h.send({"type": "reread", "documents": ["settings"]})
        got = h.doc("settings")
        self.assertFalse(got["body"]["usage_counts"])

    def test_the_watch_names_settings_for_a_path_under_system_and_never_for_a_note(self):
        sys.path.insert(0, str(EXTRAS))
        import live
        with tempfile.TemporaryDirectory() as d:
            ws, jobs = Path(d).resolve() / "w", Path(d).resolve() / "jobs"
            c = live.Classifier(ws, jobs)
            self.assertIn("settings", c.kinds(str(ws / "System" / "garrick-settings.json")))
            self.assertIn("settings", c.kinds(str(ws / "System" / "desk.json")))
            self.assertNotIn("settings", c.kinds(str(ws / "Zones" / "Work" / "Todo.md")))
            self.assertNotIn("settings", c.kinds(str(ws / "Wikis" / "Meetings" / "raw" / "inbox" / "a.txt")))
            self.assertEqual({"check", "menu", "context", "tabs", "waiting", "settings", "work"}, c.kinds(str(ws / "System" / "generated" / "status.check.json")))
            self.assertEqual(set(), c.kinds(str(ws / "System" / "generated" / "status.html")))
            self.assertIn("settings", live.NAMED_ONLY)
            self.assertIn("settings", live.ALL)


if __name__ == "__main__":
    unittest.main()
