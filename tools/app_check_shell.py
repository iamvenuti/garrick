"""App cases of the app's data without the page (0.95.0, shell-0950, run 1): the tab row, the head, the menu's counts, the dialogs' data,
*Waiting on you now*, the Guide's window and Explore's refresh, each from the helper or `page_action.py` and not from the page.

tools/app_check.py attaches them: `attach(names)` hands this file its helpers and adds the cases to CASES. A case marked `no_page` starts the
scratch app on the fixture with its `status.html` taken away after the build (the run puts it back for the next case): the app loads no page,
so what it shows can only come from the helper. Each case reads what the app says it holds (the drive's answers) and what its window says to
the accessibility tree (the drive's `axtree`, the app reading its own tree through the AX API). No pointer and no key is posted: a case that would need one
is not here.
"""
import re

A = None          # tools/app_check.py, as the run loaded it


class _Names:
    """The names of tools/app_check.py, read as attributes whichever way the file was loaded."""

    def __init__(self, names):
        self._names = names

    def __getattr__(self, name):
        try:
            return self._names[name]
        except KeyError:
            raise AttributeError(name)


def attach(names):
    global A
    A = _Names(names)
    names["CASES"].extend((name, case) for name, case in CASES)


def no_page(case):
    """The case starts with no page: the run takes `status.html` away before the app starts."""
    case.no_page = True
    return case


def page_tabs(page: str):
    """The page's own tab row, as (id, words) in its order: what the app's row must show with no page."""
    row = page[page.index('<div class="tabs" role="tablist">'):]
    row = row[:row.index("</div>")]
    return [(m.group(1), re.sub(r"<[^>]+>.*?</[^>]+>|<[^>]+>", "", m.group(2)).strip())
            for m in re.finditer(r'data-tab="([a-z]+)">(.*?)</button>', row)]


def ax_labels(d):
    """What the window says to an assistive client: the label of each element, as the app reads its own tree through the AX API (the drive's `axtree`)."""
    return [e.get("label") or "" for e in d.ask("axtree").get("items", [])]


@no_page
def case_the_tab_row_turns_on_with_no_page(d, fx, base):
    """P1: on a workspace whose page was taken away after the build, the app draws every tab the page's row has, in its order and with its words, from
    the helper's `tabs` document, and chooses a tab with no page to answer. Fails on v0.94.0, whose row waits for the page's message."""
    want = page_tabs(base)
    assert [t for t, _ in want][:2] == ["overview", "todo"], want
    assert not fx.page.exists(), "the case needs a workspace with no page"
    d.wait(lambda: d.ask("todo").get("enabled"), 90, "the app to draw its tab row with no page")
    st = d.ask("todo")
    assert st["tabs"] == [t for t, _ in want], (st["tabs"], want)
    labels = ax_labels(d)
    for _, words in want:
        assert any(l == words or l.startswith(words) for l in labels), "no tab says %r to the accessibility tree: %r" % (words, labels[:40])
    d.ask("todoact", do="tab", tab="todo")
    st = d.ask("todo")
    assert st["selected"] == "todo" and st["paneShown"], st
    d.ask("todoact", do="tab", tab="overview")
    assert d.ask("todo")["selected"] == "overview"
    assert not fx.page.exists(), "a page was built during the case: what it shows proves nothing"


L4_ROW = ('<section class="wgroup" data-g="todo" id="zz-l4"><h3 class="wgh">To do <span class="wgn">1</span></h3>'
          '<div class="wrow wneed"><span class="wico warn"></span><span class="wname">Acme files not committed</span><span class="wwhat">Acme</span>'
          '<span class="wacts"><a class="act" href="#repos">See the changes</a></span></div></section>')


def case_an_overview_row_to_the_repositories_opens_status_at_that_card(d, fx, base):
    """L4 (0.94.0's review): a row of *Waiting on you now* whose link leads to the Repositories card opens the Status tab the app draws at that card, not at
    its top, and the page's own link is not pressed for it. Fails on v0.94.0, where the row presses the page's link and the app's Status shows its top."""
    import json
    d.wait(lambda: d.ask("worklist").get("needsDrawn"), 90, "the app to draw Waiting on you now")
    d.wait(lambda: d.ask("status").get("enabled"), 90, "the app to draw Status")
    d.ask("todoact", do="tab", tab="overview")
    d.js("document.getElementById('wneeds').insertAdjacentHTML('beforeend',%s);window.__nat=[];"
         "document.addEventListener('click',function(e){var b=e.target.closest('[data-nat]');if(b){window.__nat.push(b.textContent.trim());e.preventDefault();e.stopPropagation()}},true);0" % json.dumps(L4_ROW))
    d.wait(lambda: any("need: Acme files not committed" in l for l in d.ask("worklist", rows=True)["rows"]), 15, "the row in the app's list")
    d.ask("needsact", row="Acme files not committed", label="See the changes")
    d.wait(lambda: d.ask("todo")["selected"] == "status", 10, "the Status tab")
    d.wait(lambda: "repos" in d.ask("status").get("scrolledTo", []), 10, "the tab to scroll to the Repositories card")
    assert json.loads(d.js("JSON.stringify(window.__nat)")) == [], "the page's own link was pressed too"


CASES = [
    ("the tab row turns on with no page", case_the_tab_row_turns_on_with_no_page),
    ("an Overview row to the repositories opens Status at that card", case_an_overview_row_to_the_repositories_opens_status_at_that_card),
]
