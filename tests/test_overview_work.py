"""The Overview's opening list of work (#503): each live piece of work with its next action, who it waits on
and Continue, on the full page, from the data and the `continue` action the page already has.

    cd tests && python3 -m unittest test_overview_work
"""

from __future__ import annotations

import datetime as dt
import html as htmllib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "extras" / "status"))
import status  # noqa: E402
from fixtures import build_workspace, project_hub, write  # noqa: E402


def thread(project, name, party="acme", next_="Send Dana the price sheet", waiting="nobody"):
    return textwrap.dedent("""\
        ---
        title: {name}
        type: thread
        project: "[[{project}]]"
        party: {party}
        status: active
        created: 2026-03-01
        updated: 2026-03-02
        ---

        # {name}

        ## State of play

        ### Resume here

        **Where it stands, 2 March 2026.** In hand.

        | | |
        |---|---|
        | Live artifact | none |
        | Next action | {next_} |
        | Keep in mind | nothing |
        | Waiting on | {waiting} |
        | Deadline | none |
        """).format(project=project, name=name, party=party, next_=next_, waiting=waiting)


import fake_cmux  # noqa: E402


def setUpModule():
    fake_cmux.start()          # the page asks cmux which sessions are open: it gets a fake, never an installed one


def tearDownModule():
    fake_cmux.stop()


class OverviewWork(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name).resolve()
        self.root = base / "Workspace"
        self.jobs = base / "jobs"
        self.jobs.mkdir()
        build_workspace(self.root)
        self.work = self.root / "Zones" / "Work"
        write(self.work / "Acme Review" / "Threads" / "Pricing" / "Pricing.md", thread("Acme Review", "Pricing"))
        write(self.work / "Birch Entry" / "Birch Entry.md", project_hub("Work", "Birch Entry", "birch", ["Market Sizing", "Interviews"]))
        write(self.work / "Birch Entry" / "Threads" / "Market Sizing" / "Market Sizing.md",
              thread("Birch Entry", "Market Sizing", "birch", "Theo to send the volumes", waiting="Theo Marsh: the volumes"))
        write(self.work / "Birch Entry" / "Threads" / "Interviews" / "Interviews.md",
              thread("Birch Entry", "Interviews", "birch", "Write up the interviews"))
        agents = mock.patch.object(status, "launch_agents", lambda: base / "LaunchAgents")
        agents.start()
        self.addCleanup(agents.stop)
        self.addCleanup(self._tmp.cleanup)

    def page(self):
        return status.build(self.root, folder=self.jobs, now=dt.datetime(2026, 3, 3, 9, 0))

    def card(self, html):
        start = html.index('<details class="card" id="your-work"')
        return html[start:html.index("</details>", start)]

    def rows(self, html):
        out = []
        for m in re.finditer(r'<div class="yrow" data-w="[^"]*" role="row">(.*?)</div>(?=<div class="yrow"|</div>$|</div>\s*$)', self.card(html), re.S):
            out.append(htmllib.unescape(re.sub(r"<[^>]+>", " ", m.group(1))).split())
        return out


    def todo(self, zone, *lines):
        write(self.root / "Zones" / zone / "Todo.md", "# %s: open actions\n\n## Inbox\n\n" % zone
              + "".join("- [ ] %s\n" % l for l in lines) + "\n## Done\n")

    def threads_pop(self, html, pop_id):
        start = html.index('<div class="tpop" id="%s"' % pop_id)
        ends = [html.find(m, start + 1) for m in ('<div class="tpop"', '<div class="thread', '<div class="yrow"', "</details>")]
        return html[start:min(e for e in ends if e > 0)]


    def card_threads(self, html):
        start = html.index('<details class="card" id="threads"')
        return html[start:html.index("</section>", start)]


class YourWorkWords(unittest.TestCase):
    """The Your work card in plain words (#559)."""

    TODAY = dt.date(2026, 3, 3)

    def w(self, name="Pricing", **kw):
        base = {"id": "pw-%s" % name.lower(), "name": name, "zone": "Work", "project": "Acme Review", "thread": name, "example": False,
                "row": {}, "actions": [], "waiting": None, "mine": False, "ask": "", "next": "Send it", "moved": self.TODAY}
        base.update(kw)
        return base

    def card(self, rows):
        return status.work_list_card(rows, self.TODAY)


OPENER = textwrap.dedent("""
    const vm = require("vm");
    const [js, launchers, installed, def, card, host] = JSON.parse(process.argv[1]);
    const store = { "garrick-launchers": JSON.stringify(launchers), "garrick-default": def };
    const ctx = { JSON, String, Object, Array,
      document: { getElementById: () => null, body: { dataset: { launchers: installed.join(","), cli: "1" } }, addEventListener() {} },
      localStorage: { getItem: (k) => (k in store ? store[k] : null), setItem: (k, v) => { store[k] = v; } } };
    ctx.window = ctx;
    if (host) ctx.webkit = { messageHandlers: { garrick: { postMessage() {} } } };
    vm.createContext(ctx);
    vm.runInContext(js + "; this.out = Panel.opener(" + JSON.stringify(card) + ");", ctx);
    process.stdout.write(ctx.out);
""")
CARD = {"n": "Pricing", "kl": "thread", "z": "Work", "p": "Acme Review", "w": "Pricing", "u": "file:///x/Pricing.md",
        "f": "/x/Acme Review/Threads/Pricing", "oc": ["Work", "Acme Review/Threads/Pricing/Pricing.md"], "dk": ["Work", "Acme Review", "Pricing"]}


@unittest.skipUnless(shutil.which("node"), "Node is not installed")
class TestTheWayToOpen(unittest.TestCase):
    """#523: a Your work row opens as the Threads card does: the main button runs Settings' Default, a list offers the
    other ways that are on and installed."""

    def opener(self, default, on, installed=("finder", "cmux", "codex", "claude"), host=True, note=True):
        chosen = {k: True for k in on}
        chosen.update({k: False for k in ("finder", "cmux", "codex", "claude") if k not in on})
        chosen["note"] = note
        done = subprocess.run(["node", "-e", OPENER, json.dumps([status.PANEL_JS, chosen, list(installed), default, CARD, host])],
                              capture_output=True, text=True, timeout=30)
        self.assertEqual(0, done.returncode, done.stderr)
        return done.stdout

    def kinds(self, html):
        return re.findall(r' data-way="([a-z]+)"', html)

    def menu(self, html):
        return html.split('<div class="ymenu"')[1] if '<div class="ymenu"' in html else ""

    def test_the_main_button_is_one_text_button_and_the_menu_lists_every_way_that_is_on_and_installed(self):
        for default in ("cmux", "finder", "codex"):
            html = self.opener(default, ("finder", "cmux", "codex", "claude"))
            main = html.split("<details")[0]
            self.assertIn(">Resume</", main, default)
            self.assertNotIn("data-k=", html)                                # no app tile, no app icon
            self.assertEqual({"note", "finder", "cmux", "codex", "claude"}, set(self.kinds(self.menu(html))), default)

    def test_every_menu_row_has_a_label_and_a_16px_icon_and_the_default_is_ticked(self):
        html = self.opener("cmux", ("finder", "cmux", "codex", "claude"))
        rows = re.findall(r'<(?:button|a) role="menuitem" class="act ymi"[^>]*>(.*?)</(?:button|a)>', self.menu(html), re.S)
        self.assertEqual(5, len(rows))
        labels = [re.sub(r"<[^>]+>", "", r).strip() for r in rows]
        self.assertEqual(["Resume in cmux", "Resume in Claude", "Resume in Codex", "Open folder", "Open the note"], labels)
        for r in rows:
            self.assertIn('width="16" height="16"', r)
        self.assertEqual(1, self.menu(html).count('class="ytick"'))
        self.assertIn("ytick", rows[0])                                       # cmux is the default
        self.assertIn('<hr class="ydiv" role="separator">', html)
        self.assertEqual(5, html.count('role="menuitem"'))

    def test_with_codex_turned_off_or_not_installed_the_menu_does_not_offer_it(self):
        html = self.opener("cmux", ("finder", "cmux", "claude"))
        self.assertNotIn("Resume in Codex", html)
        html = self.opener("cmux", ("finder", "cmux", "codex", "claude"), installed=("finder", "cmux", "claude"))
        self.assertNotIn("Resume in Codex", html)

    def test_with_the_default_claude_the_request_is_a_new_session(self):
        # #682: Claude's one row opens a new session through its link; the command-line route (Continue) left the cards
        html = self.opener("claude", ("finder", "cmux", "claude"))
        main = html.split("<details")[0]
        act = json.loads(htmllib.unescape(re.search(r'data-act="([^"]+)"', main).group(1)))
        self.assertEqual({"verb": "session-url", "key": "claude", "folder": "/x/Acme Review/Threads/Pricing"}, act)
        self.assertIn(">Resume<", main)

    def test_the_cmux_button_is_the_desks(self):
        main = self.opener("cmux", ("cmux", "claude")).split("<details")[0]
        act = json.loads(htmllib.unescape(re.search(r'data-act="([^"]+)"', main).group(1)))
        self.assertEqual({"verb": "open", "zone": "Work", "project": "Acme Review", "thread": "Pricing"}, act)

    def test_one_way_on_is_one_plain_button(self):
        html = self.opener("claude", ("claude",), note=False)
        self.assertNotIn("<details", html)
        self.assertIn(">Resume<", html)
        html = self.opener("note", (), note=True)
        self.assertNotIn("<details", html)
        self.assertIn('href="file:///x/Pricing.md"', html)
        self.assertIn(">Resume<", html)

    def test_a_default_that_is_off_falls_back_to_the_first_way_on(self):
        html = self.opener("codex", ("finder", "claude"))
        main = html.split("<details")[0]
        self.assertIn('href="file:///x/Pricing.md"', main)                    # the note is first
        self.assertNotIn("Resume in Codex", html)

    def test_enter_resumes_and_alt_down_opens_the_menu(self):
        js = status.YOURWORK_JS
        self.assertIn("e.altKey&&e.key==='ArrowDown'", js)
        self.assertNotIn("<details", js.split("keydown")[0].split("function draw")[0] or "")


if __name__ == "__main__":
    unittest.main()
