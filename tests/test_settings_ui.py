"""Settings, as #621 draws it: *This machine*, the Read guard block in Walls, and one "?" on every setting row. Built from
a fictional workspace with a fake HOME and a fake jobs folder, so nothing here reads this Mac's role, assistants or log.

    cd tests && python3 -m unittest test_settings_ui
"""

from __future__ import annotations

import datetime as dt
import html as htmllib
import json
import os
import re
import shutil
import subprocess
import sys
import unittest
from html.parser import HTMLParser
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

from test_status import REPO, StatusCase, status  # noqa: E402

sys.path.insert(0, str(REPO / "extras" / "status"))
import settings_guard as sg  # noqa: E402
import settings_help as sh  # noqa: E402
import settings_readguard as rgs  # noqa: E402

# The texts of #621, word for word.
ISSUE = {
    "machine": "Most people use Garrick on one computer and can leave this as it is. Change it only if your workspace lives on a computer that stays on at home and a laptop keeps a copy of it. This setting stays on this computer, so the other computer keeps its own.",
    "solo": "Everything happens here: your sessions, the nightly jobs and your Todo lists.",
    "server": "This computer is always on and holds the real workspace. The nightly jobs run here, and it applies the ticks your laptop sends.",
    "roaming": "This computer keeps a copy that only receives. You can read everything, even with no network. A tick on a Todo list waits until the home server applies it. Nightly jobs do not run here.",
    "readguard": "Walls already stop your assistant from writing one zone's material into another. The read guard does the same for reading. In a session for one project, it stops the assistant from opening notes, meetings and mail that sit behind another wall.",
    "rg-mode": "Watch lets every read through and keeps a list of what it would have stopped. Start with it for a week and look at the list. When the list holds nothing you needed, choose On, and those reads are stopped.",
    "rg-cross": "Refuse stops every read across a wall, with no question. Ask me asks you each time, so you can allow one read for one session.",
    "rg-tools": "A mail or calendar search can return messages from every part of your life in one list. Before your assistant sees the list, Garrick removes what belongs behind another wall. These are the tools it checks. Add one when you connect a new mail or calendar service.",
    "rg-skip": "Tools that return nothing tied to a person or a company, such as a weather service. Garrick does not check them and does not warn you about them.",
    "rg-services": "A mail or calendar search can return messages from every zone. Garrick takes out what sits behind another wall before your assistant sees it.",
}
CODEX = "Codex cannot have its mail and calendar results checked. Only the instructions keep them apart."
FORBIDDEN = re.compile(r"\.json|\.py|--|#\d|\.md\b|System/|garrick-settings|read-guard|connector-tools|machine\.|python3|--role|\bhook\b", re.I)
WORDS_MAX = 62


class Rows(HTMLParser):
    """Walks Settings' markup: for each control, the nearest enclosing row, and whether that row holds a "?"; and each help text."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack, self.controls, self.helps, self.ids, self.targets = [], [], {}, [], []
        self.row_classes = set(sh.ROW_CLASSES)
        self._help = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        classes = set((a.get("class") or "").split())
        if a.get("id"):
            self.ids.append(a["id"])
        if tag == "button" and "qhelp" in classes:
            self.targets.append(a.get("aria-controls"))
            for frame in self.stack:
                if frame["row"]:
                    frame["help"] = True
        if tag in ("input", "select", "textarea"):
            row = next((f for f in reversed(self.stack) if f["row"]), None)
            self.controls.append((tag, a, row))
        elif tag == "button" and "qhelp" not in classes:
            row = next((f for f in reversed(self.stack) if f["row"]), None)
            if row is not None:                                   # a button that stands in a setting row: the row needs its own "?"
                self.controls.append((tag, a, row))
        if "sethelp" in classes:
            self._help = {"id": a.get("id"), "text": ""}
        if tag not in ("input", "br", "img", "hr", "meta", "link", "path", "circle", "rect"):
            self.stack.append({"tag": tag, "row": bool(classes & self.row_classes), "help": False, "attrs": a})

    def handle_endtag(self, tag):
        if tag in ("input", "br", "img", "hr", "meta", "link", "path", "circle", "rect"):
            return
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i]["tag"] == tag:
                if self._help is not None and "sethelp" in (self.stack[i]["attrs"].get("class") or ""):
                    self.helps[self._help["id"]] = self._help["text"]
                    self._help = None
                del self.stack[i:]
                break

    def handle_data(self, data):
        if self._help is not None:
            self._help["text"] += data


def parse(markup):
    p = Rows()
    p.feed(markup)
    return p


class SettingsCase(StatusCase):
    def setUp(self):
        super().setUp()
        base = Path(self._tmp.name).resolve()
        self.home = base / "empty-home"
        self.jobs = base / "jobs"
        env = mock.patch.dict(os.environ, {"GARRICK_JOBS_DIR": str(self.jobs), "HOME": str(self.home)}, clear=False)
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("GARRICK_HARNESS", None)
        self.guard_dir = base / "garrick-read-guard"
        # The tools and skills of a workspace the installer made: the settings read them (fade, notifications, the intake match).
        (self.root / "System" / "tools").symlink_to(REPO / "template" / "System" / "tools")
        (self.root / "System" / "skills").symlink_to(REPO / "template" / "System" / "skills")

    def role(self, role, **more):
        target = self.home / ".config" / "garrick" / "machine.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(dict(role=role, **more)))

    def settings_file(self, **keys):
        (self.root / "System" / "garrick-settings.json").write_text(json.dumps(keys))

    def assistants(self, registered=False):
        (self.home / ".claude").mkdir(exist_ok=True)
        (self.home / ".codex").mkdir(exist_ok=True)
        if registered:
            guard = sg.guard_module()
            guard.register(str(REPO / "extras" / "hooks" / "read_guard.py"), str(self.home))

    def log(self, *lines):
        self.guard_dir.mkdir(parents=True, exist_ok=True)
        with (self.guard_dir / "read-guard.log").open("w") as f:
            for zone, tool, decision, ago in lines:
                when = (dt.datetime.now() - dt.timedelta(hours=ago)).strftime("%Y-%m-%dT%H:%M:%S")
                f.write(json.dumps({"t": when, "tool": tool, "decision": decision, "zone": zone, "id": "a1b2c3d4e5f6"}) + "\n")

    def full(self):
        return status.settings(self.root, ("claude", "codex"), ("Work", "Personal"), {}, True, status.Links(self.root),
                               [("project", "Project", "Teal")], {})

    def section(self, markup, sid):
        """A section of Settings, or a part of one (#682), by its id, whole."""
        m = re.search(r'<(section|div|details) class="(?:setsec|setpart|setfold)[^"]*" id="%s"' % re.escape(sid), markup)
        self.assertIsNotNone(m, sid)
        return markup[m.start():sh.find_close(markup, m.start(), m.group(1))]


class TestThisMachine(SettingsCase):


    def test_the_dialog_refuses_a_laptop_copy_without_a_server_name_before_it_sends(self):
        self.assertIn("if(r==='roaming'&&!s){err.textContent='A laptop copy needs the name of the home server.'", sg.JS)
        self.assertLess(sg.JS.index("A laptop copy needs the name of the home server."), sg.JS.index("if(send(q))"))


class TestReadGuardBlock(SettingsCase):
    def block(self, **kw):
        return self.section(self.full(), "readguard-settings")        # a part of Walls since 0.80.0 (#682)


    def claude_only(self):
        """The guard is registered for Claude Code, and the Codex folder is there with nothing in it."""
        (self.home / ".claude").mkdir(exist_ok=True)
        sg.guard_module().register(str(REPO / "extras" / "hooks" / "read_guard.py"), str(self.home))
        (self.home / ".codex").mkdir(exist_ok=True)


    def test_the_markup_sends_only_the_pages_own_verb_with_the_four_choices(self):
        self.assertIn("{verb:'read-guard'}", sg.JS)
        self.assertIn("{verb:'machine-role',role:r}", sg.JS)
        self.assertIn("{verb:'connected-service',service:li.dataset.service,choice:i.value}", sg.JS)
        self.assertIn("{verb:'connected-service',service:v,choice:'check',add:true}", sg.JS)
        self.assertNotIn("mcp__", sg.JS)                                              # the page sends a name, never a pattern (#683)

    @unittest.skipUnless(shutil.which("node"), "Node is not installed")
    def test_the_script_parses(self):
        done = subprocess.run(["node", "-e", "new Function(process.argv[1])", sg.JS], capture_output=True, text=True, timeout=30)
        self.assertEqual(0, done.returncode, done.stderr)


class TestConnectedServices(SettingsCase):
    """Connected services by name (#683), drawn from a settings file and what the guard has seen."""

    def seen(self, *tools):
        self.guard_dir.mkdir(parents=True, exist_ok=True)
        (self.guard_dir / "tools-seen.json").write_text(json.dumps({t: "2026-11-20" for t in tools}))

    def block(self):
        return self.section(self.full(), "readguard-settings")

    def on(self, mode="warn", **keys):
        self.assistants(registered=True)
        self.settings_file(**dict({"read-guard": mode}, **keys))


    def test_no_pattern_and_no_tool_name_shows_anywhere_in_the_dialog(self):
        self.seen("mcp__claude_ai_Birch__find", "mcp__claude_ai_Gmail__search_threads")
        self.log(("Work", "mcp__claude_ai_Gmail__search_threads", "deny", 2))
        for mode in ("warn", "enforce"):
            with self.subTest(mode=mode):
                self.on(mode, **{"connector-tools": ["mcp__*Gmail*", "mcp__acme_mail__*"], "connector-tools-skip": ["mcp__*Weather*"]})
                markup = self.full()
                self.assertIn('data-service="Birch"', markup)
                if mode == "warn":
                    self.assertIn("Gmail, a mail or calendar result", markup)                  # the Show list names the service
                dialog = re.sub(r"<script\b.*?</script>|<style\b.*?</style>", "", markup, flags=re.S)
                self.assertNotIn("mcp__", dialog)
                self.assertNotIn("*", dialog)


class TestAnswers(SettingsCase):
    """Answers (#683): one choice for Ask and one for Telegram, in place of Model size and Effort."""

    def group(self, channel, markup=None):
        markup = markup or self.full()
        m = re.search(r'<span class="rgmode chanswers" id="ch-%s-answers".*?</span></label></span>' % channel, markup, re.S)
        self.assertIsNotNone(m, channel)
        return m.group(0)

    def checked(self, group):
        return re.findall(r'value="([a-z]+)" checked', group)


# #681: what a help text may not hold, the words the dialog never shows, and one term per thing.
FORBIDDEN_681 = ("launchd", "plist", "GARRICK_NOTIFY", "hooks", "frontmatter", "pinned: true", "published:", "date:", "garrick-flags.json",
                 "model calls", "end-to-end", "the cmux extra")
NOT_A_WORD_HERE = ("notice", "hotkey", "machine", "fade", "digest")
TEXT_RULE = re.compile(r"`|__|\.json|\b[A-Z]+_[A-Z_]+\b")
# A sentence #681 gives word for word that runs past a limit of its rule: the conditions and the Walls line.
GIVEN = ("Not set up yet. Ask your assistant to set up notifications.",
         "A walled zone keeps its material to itself. Material from an open zone may go anywhere.",
         "A working page is used in every answer. A dormant page is used only when a search reaches back. An archived page is used "
         "only when you ask for it.",
         "Walls stop your assistant from writing across zones. The read guard stops it from reading across zones. Start with Watch "
         "for a week, then choose On.")


def visible(markup):
    """The dialog's words as a reader meets them: no script, no attribute."""
    return htmllib.unescape(re.sub(r"<script.*?</script>|<[^>]+>", " ", markup, flags=re.S))


class TestOneShortHelpText(SettingsCase):
    """#681: one short help text per thing, and none where the label says it."""

    def setUp(self):
        super().setUp()
        self.assistants()
        self.markup = self.full()
        self.parsed = parse(self.markup)

    def texts(self, markup=None):
        return {k: htmllib.unescape(v) for k, v in (parse(markup).helps if markup else self.parsed.helps).items() if k and k.startswith("help-")}


    def cmux_rich(self):
        cmux = Path(self._tmp.name) / "cmuxlib.py"
        cmux.write_text("")
        with mock.patch.object(status, "CMUXLIB", cmux):
            return status.settings(self.root, ("claude", "codex", "cmux"), ("Work",), {}, True, status.Links(self.root), [("project", "Project", "Teal")], {})


