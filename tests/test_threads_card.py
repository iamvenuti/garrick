"""The Threads card reads as three levels (#619), and the row card as a menu (#620).

    cd tests && python3 -m unittest test_threads_card

The page is built in a temporary folder and read as text; layout at 1280px and 390px is the page gate's, in a browser.
"""
import datetime as dt
import importlib.util
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

from fixtures import build_workspace  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "extras" / "status"))


def _load():
    spec = importlib.util.spec_from_file_location("garrick_status_threads_card", REPO / "extras" / "status" / "status.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


status = _load()


def rule(css, selector):
    """The declarations of the first rule whose selector is exactly `selector`."""
    m = re.search(r"(?:^|\})\s*" + re.escape(selector) + r"\{([^}]*)\}", css, re.M)
    return m.group(1) if m else None


import fake_cmux  # noqa: E402


def setUpModule():
    fake_cmux.start()          # the page asks cmux which sessions are open: it gets a fake, never an installed one


def tearDownModule():
    fake_cmux.stop()


HARNESS = r"""
const vm = require("vm");
const [panel, manage, card, hosted] = JSON.parse(process.argv[1]);
const added = [];
const ctx = { JSON, String, Array, Date, Math, setTimeout: () => 0, clearTimeout: () => 0,
  localStorage: { getItem: () => null, setItem: () => {} },
  document: { readyState: "complete", getElementById: (id) => id === "manage-data" ? { textContent: '{"zones":{},"acting":true}' } : null,
              addEventListener: () => {}, createElement: () => ({}), body: { dataset: { launchers: "claude,cmux,finder", cli: "1" }, appendChild: () => 0 } } };
ctx.window = hosted ? { webkit: { messageHandlers: { garrick: { postMessage: () => {} } } } } : {};
vm.createContext(ctx);
vm.runInContext(manage, ctx);
ctx.GarrickManage = ctx.window.GarrickManage;
vm.runInContext(panel + ";this.out=[Panel.card(" + JSON.stringify(card) + ",1), Panel.card(" + JSON.stringify(card) + ",0)]", ctx);
process.stdout.write(JSON.stringify(ctx.out));
"""

PROJECT = {"n": "Harbour", "kl": "project", "z": "Work", "p": "", "t": ["acme"], "d": 1, "s": 0, "h": 1, "hp": 0, "tn": 3, "pp": ["Work", "Harbour"],
           "mg": ["Work", "Harbour", "", [], [], ["Quay"], ["split"]], "dk": ["Work", "Harbour", ""], "live": "idle", "f": "/w/Harbour",
           "u": "file:///w/Harbour/Harbour.md", "w": "Harbour"}
THREAD = {"n": "Quay", "kl": "thread", "z": "Work", "p": "Harbour", "t": ["acme"], "d": 3, "s": 0, "r": 1, "rd": 3, "pa": ["Work", "Harbour/Threads/Quay/Quay.md"],
          "mg": ["Work", "Harbour", "Quay", [], [], [], []], "u": "file:///w/Quay.md", "w": "Quay"}


class RowCard(unittest.TestCase):
    """#620: header, Open in, a plain menu, Delete last."""

    def run_card(self, card, hosted=True):
        import json, shutil, subprocess
        if not shutil.which("node"):
            self.skipTest("Node is not installed")
        done = subprocess.run(["node", "-e", HARNESS, json.dumps([status.PANEL_JS, status.MANAGE_JS, card, hosted])],
                              capture_output=True, text=True, timeout=30)
        self.assertEqual(0, done.returncode, done.stderr)
        import html
        return [html.unescape(x) for x in json.loads(done.stdout)]

    def order(self, html, *needles):
        at = [html.index(n) for n in needles]
        self.assertEqual(sorted(at), at, needles)

    def test_a_project_reads_header_open_in_actions_then_delete(self):
        row, graph = self.run_card(PROJECT)
        self.order(row, 'class="phead"', 'class="pl pl1"', 'class="pl pl2"', 'class="gacts popen"', 'class="pmenu"', 'class="psep"', "Delete…")
        self.assertEqual(0, row[row.index('class="pmenu"'):].count('"verb":"park"'))               # no Park row in the menu (#633)
        self.order(row, "Open in", 'data-manage="new-thread"', 'data-manage="rename"', "Close session", 'class="psep"', 'data-manage="delete"')
        self.assertNotIn('data-manage="layout', row[row.index('class="pmenu"'):])               # the layout is a chip on line 1, not a menu row (#633)
        self.assertTrue(row.rstrip().endswith("Delete…</button></div>"))                      # Delete is the last row
        self.assertEqual(1, row.count('data-manage="delete"'))
        self.assertIn("project · Work", graph)                                               # the graph's panel keeps kind, zone and project
        self.assertNotIn("project · Work", row)

    def test_line_one_is_the_party_and_the_state_and_line_two_when_it_was_touched(self):
        row, _ = self.run_card(PROJECT)
        self.assertIn('<div class="pl pl1"><span class="chip">acme</span><button class="ctl pflip" type="button" data-act=', row)
        self.assertIn('>Active</button><button class="ctl" type="button" data-manage="layout-split"', row)
        self.assertNotIn("3 threads", row)                                                    # the row has the count (#633)
        self.assertIn('<div class="pl pl2">Touched yesterday</div>', row)
        self.assertIn('<span class="live idle"></span>Session open in cmux, idle', row)
        thread, _ = self.run_card(THREAD)
        self.assertIn('<div class="pl pl2">Touched 3 days ago · Resume point dated 3 days ago</div>', thread)
        self.assertNotIn("threads", thread.split('class="gacts')[0].split('pl1')[1])         # a thread has no count
        parked, _ = self.run_card(dict(THREAD, s=1))
        self.assertIn('class="ctl parked pflip"', parked)
        self.assertIn('>Parked</button>', parked)

    def test_no_action_has_a_border_and_the_chip_is_the_only_bordered_element(self):
        row, _ = self.run_card(PROJECT)
        menu = row[row.index('class="pmenu"'):]
        self.assertNotIn('class="act', menu)                                                 # plain rows
        self.assertEqual(menu.count("<button"), menu.count('class="pmi'))
        css = status.CSS
        self.assertIn("border:0", css[css.index(".pmi{"):][:200])
        self.assertEqual(1, row.count("chip"))
        self.assertIn("border-color:transparent", css[css.index(".popen .act{"):][:80])

    def test_a_project_shows_its_layout_as_a_chip_and_a_thread_shows_none(self):
        row, graph = self.run_card(PROJECT)
        line1 = row[row.index('class="pl pl1"'):row.index('class="pl pl2"')]
        self.assertIn('<button class="ctl" type="button" data-manage="layout-split"', line1)
        self.assertIn('title="Split Harbour into separate jobs…" aria-label="Split Harbour into separate jobs…"', line1)
        self.assertIn('One job</button>', line1)
        self.assertIn('data-manage="layout-split"', graph)                                   # the graph's panel is the same component
        sep, _ = self.run_card(dict(PROJECT, mg=["Work", "Harbour", "", [], [], ["Quay"], ["join"]], hp=1))
        self.assertIn('aria-label="Join Harbour into one job…"', sep)
        self.assertIn('Separate jobs</button>', sep)
        self.assertIn('aria-label="Wake Harbour"', sep)
        thread, _ = self.run_card(THREAD)
        self.assertNotIn("data-manage=\"layout", thread)
        self.assertEqual(1, line1.count("chip"))                                              # the party's label stays a span
        self.assertIn('<span class="chip">acme</span>', line1)
        self.assertIn('class="ctl"', line1)

    def test_the_chips_are_buttons_with_a_label_that_names_the_change(self):
        row, _ = self.run_card(PROJECT)
        line1 = row[row.index('class="pl pl1"'):row.index('class="pl pl2"')]
        for label in ("Park Harbour and its threads", "Split Harbour into separate jobs…"):
            self.assertIn('title="%s" aria-label="%s"' % (label, label), line1)
        self.assertEqual(2, line1.count("<button"))
        done, _ = self.run_card(dict(THREAD, fin=1, pa=None))
        self.assertIn('<span class="ctl done">Done</span>', done)
        self.assertNotIn("<button", done[done.index('class="pl pl1"'):done.index('class="pl pl2"')])

    def test_delete_is_critical_icon_included_and_set_apart(self):
        row, _ = self.run_card(PROJECT)
        self.assertIn('<button class="pmi del" type="button" data-manage="delete"', row)
        self.assertIn(".pmi.del,.pmi.del svg{color:var(--critical)}", status.CSS)
        self.assertIn('<div class="psep" role="separator"></div><button class="pmi del"', row)

    def test_every_verb_and_handler_is_kept(self):
        row, _ = self.run_card(PROJECT)
        for need in ('data-manage="new-thread"', 'data-manage="rename"', 'data-manage="layout-split"', 'data-manage="delete"', 'data-mg="',
                     '"verb":"close"' if False else 'data-act=', 'data-expect="none:/w/Harbour"', 'data-expect="parked:Work/Harbour/Harbour.md"'):
            self.assertIn(need, row)
        thread, _ = self.run_card(THREAD)
        self.assertIn('data-manage="move"', thread)
        self.assertNotIn('data-manage="layout', thread)               # a thread has no layout of its own (#632)
        self.assertNotIn('data-manage="new-thread"', thread)
        self.assertNotIn("Close session", self.run_card(dict(PROJECT, live=None, dk=None))[0])      # only with a session open

    def test_a_parked_with_its_project_thread_has_no_menu_of_its_own(self):
        row, _ = self.run_card(dict(THREAD, held=1, s=1, pa=None))
        self.assertNotIn("pmenu", row)

    def test_open_in_comes_first_and_the_default_is_a_dot_not_a_tint(self):
        row, _ = self.run_card(PROJECT)
        self.assertIn('<span class="plbl">Open in</span>', row)
        self.assertLess(row.index("Open in"), row.index('class="pmenu"'))
        css = status.CSS
        self.assertIn('.appicons .act[data-k][data-d]::after{content:"";position:absolute;left:50%;bottom:-3px;width:4px;height:4px', css)
        self.assertIn("background:var(--accent)", css[css.index("[data-d]::after"):][:200])
        self.assertNotIn("22%,transparent)}\n.appicons .act[data-k]:hover", css)
        self.assertIn("center/22px no-repeat", css[css.index(".appicons .act[data-k]{"):][:220])


    def test_a_browser_keeps_the_words(self):
        row, _ = self.run_card(THREAD, hosted=False)
        self.assertIn("Open</a>", row)
        self.assertIn('data-copy="park Quay"', row)


if __name__ == "__main__":
    unittest.main()
