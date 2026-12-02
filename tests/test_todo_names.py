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


class TestTheFactsOfTheOldRows(Fixture):
    """What page gate checks 37 and 70 hold against v0.73.0's and v0.72.0's rows, held for T2's layout: the Flat list says the same lines in the
    same order with the same keys, dates and states as the rows drawn the old way (todo_row with no name column), whose markup the other
    places that draw a line still use. Only the name column and where the source stands differ."""

    FACTS = re.compile(r'<div class="trow([^"]*)"((?: data-[a-z]+="[^"]*")*)[^>]*>(.*?)</div></div>|<div class="trow([^"]*)"((?: data-[a-z]+="[^"]*")*)', re.S)

    def facts(self, tab):
        out = []
        for chunk in tab.split('<div class="trow')[1:]:
            attrs = dict(re.findall(r'data-([a-z]+)="([^"]*)"', chunk.split(">")[0]))
            classes = re.match(r'([^"]*)"', chunk).group(1).replace("named", "").split()
            date = re.search(r'class="tdate[^"]*"[^>]*>(.*?)</', chunk, re.S)
            text = re.search(r'<div class="ttext">(.*?)</div>', chunk, re.S)
            body = re.sub(r"<[^>]+>", "", text.group(1)) if text else ""
            body = re.sub(r"\s*·\s*.*$", "", body)                  # the source, wherever it stands
            body = re.sub(r"^[^:]*:\s*", "", body) if re.match(r"^[^:]{1,60}:\s", body) and "thr" in chunk[:chunk.find("ttext") if "ttext" in chunk else 0] + "thr" else body
            out.append((tuple(sorted(attrs.items())), tuple(sorted(c for c in classes if c)), re.sub(r"<[^>]+>", "", date.group(1)) if date else "", body.strip()))
        return out

    def test_the_flat_list_has_the_old_rows_facts(self):
        from unittest import mock
        _, new = self.tab()
        real = status.todo_row
        with mock.patch.object(status, "todo_row", lambda r, t, a, *args, **kw: real(r, t, a, *args, **dict(kw, named=False))):
            _, old = self.tab()
        a, b = self.facts(new), self.facts(old)
        self.assertGreater(len(a), 5)
        self.assertEqual([x[0] for x in b], [x[0] for x in a], "the lines, their keys and their order")
        self.assertEqual([x[1] for x in b], [x[1] for x in a], "late, undated, done and pending")
        self.assertEqual([x[2] for x in b], [x[2] for x in a], "the date chips")

    def test_a_solo_page_has_no_outbox_element_in_the_tab_and_the_rows_never_scroll_sideways(self):
        _, tab = self.tab()
        for word in ("waits for the server", "tqi", "held"):
            self.assertNotIn(word, tab)
        self.assertIsNone(re.search(r"<body[^>]*data-outbox-role", self.page()))            # the app's own flag for a machine with an outbox is absent on a solo page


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

    def test_the_todo_tab_has_no_sideways_scroll_at_1280_and_390(self):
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
            for width in (1280, 390):
                b.load(page.as_uri(), width=width)
                b.eval("localStorage.setItem('garrick-tab','todo')")
                b.load(page.as_uri(), width=width)
                self.assertEqual(False, b.eval("document.documentElement.scrollWidth>window.innerWidth"), width)

    def test_a_host_that_does_not_say_it_draws_the_tab_row_is_sent_nothing_about_tabs(self):
        """The page tells the app its tabs only where the app says it can draw them (window.GarrickTabs): any other host, and a gate's stub,
        gets no message from loading the page or from changing a tab."""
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
            stub = "window.webkit={messageHandlers:{garrick:{postMessage:function(m){(window.__sent=window.__sent||[]).push(m)}}}}"
            b.before(stub)
            b.load(page.as_uri())
            sent = json.loads(b.eval("JSON.stringify((window.__sent||[]).filter(function(m){return m.tabs||m.tab}))"))
            b.eval("document.querySelector('[data-tab=\"status\"]').click();document.querySelector('[data-tab=\"todo\"]').click()")
            more = json.loads(b.eval("JSON.stringify((window.__sent||[]).filter(function(m){return m.tabs||m.tab}))"))
            b.before(stub + ";window.GarrickTabs=true")
            b.load(page.as_uri())
            said = json.loads(b.eval("JSON.stringify((window.__sent||[]).filter(function(m){return m.tabs}))"))
        self.assertEqual([[], []], [sent, more])
        self.assertEqual(1, len(said), said)                     # and the app that says so gets the row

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
