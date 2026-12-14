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


CASES = [
    ("the tab row turns on with no page", case_the_tab_row_turns_on_with_no_page),
]
