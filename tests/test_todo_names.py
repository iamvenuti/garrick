"""Each Todo line names its work as Your work does (#756): a name column with the thread in bold and `Zone / Project` in grey
under it; a project line has the project in bold and the zone alone under it; the action text starts at one place on every
row; the source of a line is on its meta line.

    cd tests && python3 -m unittest test_todo_names
"""

from __future__ import annotations

import datetime as dt
import html as htmllib
import json
import os
import re
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True

from fixtures import project_hub, thread_note, write  # noqa: E402
from test_status import StatusCase, status  # noqa: E402
from test_status_more import without_threaded  # noqa: E402

TOOLS = Path(__file__).resolve().parent.parent / "tools"
LONG = "A thread with a rather long name"


class Fixture(StatusCase):
    def setUp(self):
        super().setUp()
        self.now = dt.datetime(2026, 3, 11, 9, 0)
        work = self.root / "Zones" / "Work"
        write(work / "Birch Co" / "Birch Co.md", project_hub("Work", "Birch Co", "birch", threads=(LONG,)))
        write(work / "Birch Co" / "Threads" / LONG / (LONG + ".md"), thread_note("Birch Co", LONG, "birch"))
        write(work / "Todo.md",
              "# Work: open actions\n\n## Inbox\n\n- [ ] [[Pricing]]: Send the revised terms 📅 2026-03-09\n"
              "- [ ] [[Birch Co]]: Plan the quarter\n- [ ] [[%s]]: Check the figures · [Birch kick-off](../../Wikis/Meetings/wiki/sources/260312-birch-kickoff.md)\n"
              "- [ ] Book the room\n- [ ] [[Nothing here]]: Chase it\n- [ ] ⚠️ thread?: Which thread is this\n\n## Done\n\n- [x] Sent the brief ✅ 2026-03-11\n" % LONG)

    def tab(self):
        html = self.page()
        start = html.index('id="todolist"')
        text = html[start:html.index("</section>", start)]
        return html, without_threaded(text).split("<dialog")[0]                          # the flat view

    def row(self, tab, text):
        found = [c for c in tab.split('<div class="trow')[1:] if text in c]
        self.assertEqual(1, len(found), text)
        return '<div class="trow' + found[0]



class TestTodoNames(Fixture):
    def test_a_thread_line_names_the_thread_in_bold_and_its_place_under_it(self):
        _, tab = self.tab()
        row = self.row(tab, "Send the revised terms")
        self.assertRegex(row, r'<div class="tplace"><a class="thr" href="[^"]*" data-place="[^"]*">Pricing</a><small class="tzone">Work / Acme Review</small></div>')
        self.assertNotIn('class="ttext"><a class="thr"', row)             # the name no longer runs into the text
        self.assertRegex(row, r'<div class="ttext">Send the revised terms</div>')

    def test_a_project_line_names_the_project_and_the_zone_alone_under_it(self):
        _, tab = self.tab()
        row = self.row(tab, "Plan the quarter")
        self.assertRegex(row, r'<div class="tplace"><a class="thr"[^>]*>Birch Co</a><small class="tzone">Work</small></div>')

    def test_a_line_with_no_place_keeps_an_empty_name_cell_and_an_unsure_one_says_thread(self):
        _, tab = self.tab()
        self.assertIn('<div class="tplace"></div><div class="tmain"><div class="ttext">Book the room</div>', tab)
        row = self.row(tab, "Which thread is this")
        self.assertRegex(row, r'<div class="tplace"><span class="thr unsure">thread\?</span></div>')
        row = self.row(tab, "Chase it")                                 # a name that is no thread: its words, and the zone
        self.assertRegex(row, r'<div class="tplace"><span class="thr">Nothing here</span><small class="tzone">Work</small></div>')

    def test_the_bold_name_is_the_link_it_was(self):
        """The same link and place as the line had before: the page's one handler opens it, following Settings › Opening work."""
        _, tab = self.tab()
        row = self.row(tab, "Send the revised terms")
        link = re.search(r'<a class="thr" (href="[^"]*" data-place="[^"]*")>Pricing</a>', row).group(1)
        old = re.search(r'<a class="thr" (href="[^"]*" data-place="[^"]*")>', status.todo_row(self.sample(link), dt.date(2026, 3, 11), True))
        self.assertEqual(link, old.group(1))

    def sample(self, link):
        return {"when": None, "waiting": False, "label": "Pricing", "unsure": False, "link": link, "file": "Todo.md", "priority": None,
                "also": [], "done": False, "text": "x", "zone": "Work", "key": "k", "section": "Inbox", "field": "", "alpha": "x",
                "late": False, "project": "Acme Review", "tname": "Pricing"}

    def test_the_source_is_on_the_meta_line_not_in_the_action(self):
        _, tab = self.tab()
        row = self.row(tab, "Check the figures")
        self.assertRegex(row, r'<div class="ttext">Check the figures</div><div class="tmeta"><span class="tsrc">· Birch kick-off</span></div>')
        self.assertNotIn("obsidian:", row)

    def test_done_today_is_drawn_the_same_way(self):
        self.assertIn(".trow.named", status.TODO_CSS)
        _, tab = self.tab()
        rows = re.findall(r'<div class="trow[ "][^>]*>', tab)
        self.assertGreaterEqual(len(rows), 7)
        self.assertTrue(all(" named" in r for r in rows), rows)
        done = tab[tab.index("Done today"):]
        self.assertRegex(done, r'<div class="trow done[^"]* named"')

    def test_the_narrow_window_puts_the_name_above_the_text(self):
        narrow = status.TODO_CSS[status.TODO_CSS.index("@media (max-width:820px)"):]
        self.assertIn(".trow.named .tplace,.trow.named .tmain,.trow.named .tdate{grid-column:2}", narrow)

    def test_the_pending_row_has_the_name_cell_too(self):
        self.assertIn('<div class="tplace">', status.TODO_JS)


class TestTodoNamesLayout(Fixture):
    """In a headless shell: the action text of every row starts at one x, in the page's widths."""

    def test_the_action_text_starts_at_one_place_on_every_row(self):
        sys.path.insert(0, str(TOOLS))
        import first_paint
        import render
        try:
            render.find_browser()
        except render.NoBrowser:
            self.skipTest("no headless shell")
        page = Path(self._tmp.name) / "page.html"
        page.write_text(self.page(), encoding="utf-8")
        with first_paint.Browser() as b:
            for width in (840, 1280):
                b.load(page.as_uri(), width=width)
                b.eval("localStorage.setItem('garrick-tab','todo')")
                b.load(page.as_uri(), width=width)
                xs = json.loads(b.eval("JSON.stringify([].map.call(document.querySelectorAll('.tflat .trow.named .tmain'),function(e){return Math.round(e.getBoundingClientRect().left)}))"))
                self.assertGreaterEqual(len(xs), 4, xs)
                self.assertEqual(1, len(set(xs)), (width, xs))

    def test_a_click_on_the_bold_name_opens_the_note_it_opened_before(self):
        """With a recorded stand-in for the app's bridge: the click hands the page's one handler the thread's note and its place."""
        sys.path.insert(0, str(TOOLS))
        import first_paint
        import render
        try:
            render.find_browser()
        except render.NoBrowser:
            self.skipTest("no headless shell")
        page = Path(self._tmp.name) / "page.html"
        page.write_text(self.page(), encoding="utf-8")
        with first_paint.Browser() as b:
            b.before("window.webkit={messageHandlers:{garrick:{postMessage:function(m){(window.__sent=window.__sent||[]).push(m)}}}}")
            b.load(page.as_uri())
            b.eval("localStorage.setItem('garrick-tab','todo')")
            b.load(page.as_uri())
            sent = json.loads(b.eval("""(function(){window.__sent=[];var a=[].filter.call(document.querySelectorAll('.tflat .trow.named .tplace a.thr'),function(x){return x.textContent==='Pricing'})[0];
                a.click();return JSON.stringify({sent:window.__sent.filter(function(m){return m.open}),href:a.href,place:a.dataset.place})})()"""))
        self.assertEqual([{"open": sent["href"], "place": sent["place"]}], sent["sent"])
        self.assertTrue(sent["href"].endswith("/Acme%20Review/Threads/Pricing/Pricing.md"), sent)
        self.assertTrue(sent["place"].endswith("/Acme Review/Threads/Pricing"), sent)


if __name__ == "__main__":
    unittest.main()
