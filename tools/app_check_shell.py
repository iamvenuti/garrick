"""App cases of the app's data without the page (0.95.0, shell-0950, run 1): the tab row, the head, the menu's counts, the dialogs' data,
*Waiting on you now*, the Guide's window and Explore's refresh, each from the helper or `page_action.py` and not from the page.

tools/app_check.py attaches them: `attach(names)` hands this file its helpers and adds the cases to CASES. A case marked `no_page` starts the
scratch app on the fixture with its `status.html` taken away after the build (the run puts it back for the next case): the app loads no page,
so what it shows can only come from the helper. Each case reads what the app says it holds (the drive's answers) and what its window says to
the accessibility tree (the drive's `axtree`, the app reading its own tree through the AX API). No pointer and no key is posted: a case that would need one
is not here.
"""
import json
import os
import plistlib
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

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
    """The case starts with no page: the run takes `status.html` away before the app starts. It ends by checking that no page was built during
    it (L10): a page that appeared could have given the answer the case reads, so the case would prove nothing."""
    import functools

    @functools.wraps(case)
    def checked(d, fx, base):
        result = case(d, fx, base)
        assert not fx.page.exists(), "a page was built during the case: what it shows proves nothing"
        return result
    checked.no_page = True
    checked.checks_no_page = True
    return checked


def helper_tabs(fx):
    """The helper's own tab row for the fixture, as (id, words) in its order: what the app's row must show with no page. Read from the helper's
    `tabs` document, built apart from the app (N1 of the 0.98.0 confirmation: until then it was read from a page, which no build writes now)."""
    return [(t["t"], t["l"]) for t in helper_manage(fx, "tabs")]


def helper_manage(fx, part="manage"):
    """A part of the helper's `tabs` document for the fixture: `manage` (each zone's projects, headings and parties, what the page's
    manage data held until 0.98.0) or `tabs` (the row)."""
    return A.helper_docs(fx, "tabs")["tabs"][part]


def ax_labels(d):
    """What the window says to an assistive client: the label of each element, as the app reads its own tree through the AX API (the drive's `axtree`)."""
    return [e.get("label") or "" for e in d.ask("axtree").get("items", [])]


@no_page
def case_the_tab_row_turns_on_with_no_page(d, fx, base):
    """P1: on a workspace whose page was taken away after the build, the app draws every tab the page's row has, in its order and with its words, from
    the helper's `tabs` document, and chooses a tab with no page to answer. Fails on v0.94.0, whose row waits for the page's message."""
    want = helper_tabs(fx)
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


L4_HELPER_ROW = {"kind": "", "group": "todo", "level": "warn", "text": "Acme files not committed", "zone": "Acme", "late": "", "nz": "", "parts": [],
                 "buttons": [{"label": "See the changes", "alt": False, "nav": True, "href": "#repos"}]}



def case_an_overview_row_to_the_repositories_opens_status_at_that_card(d, fx, base):
    """L4 (0.94.0's review): a row of *Waiting on you now* whose link leads to the Repositories card opens the Status tab the app draws at that card, not at
    its top. The tab's scroll position is read, not only that the scroll was asked for. Fails on v0.94.0, where the row presses the page's link and the
    app's Status shows its top. (Until 0.97.0 the row was also put on the page's card, and the page's link held unpressed; there is no page now, P7e.)"""
    import json
    d.wait(lambda: d.ask("worklist").get("needsDrawn"), 90, "the app to draw Waiting on you now")
    d.wait(lambda: d.ask("status").get("enabled"), 90, "the app to draw Status")
    d.ask("todoact", do="tab", tab="overview")
    # P6a: the list is whole from the helper; the row is added to its document as the helper sends one
    d.wait(lambda: d.ask("worklist").get("needsWhole"), 60, "the helper's whole list")
    d.ask("waitingfeed", addrow=L4_HELPER_ROW)
    d.wait(lambda: any("need: Acme files not committed" in l for l in d.ask("worklist", rows=True)["rows"]), 15, "the row in the app's list")
    d.ask("size", width=1280, height=420, dark=False)            # a window short enough that the Status tab must scroll to reach the card
    try:
        d.ask("needsact", row="Acme files not committed", label="See the changes")
        d.wait(lambda: d.ask("todo")["selected"] == "status", 10, "the Status tab")
        d.wait(lambda: "repos" in d.ask("status").get("scrolledTo", []), 10, "the tab to scroll to the Repositories card")

        def at_card():
            sc = d.ask("status").get("scroll") or {}
            top, y, most = (sc.get("tops") or {}).get("repos"), sc.get("y"), sc.get("most")
            return None not in (top, y, most) and most > 2 and top > 2 and y > 2 and abs(y - min(top, most)) <= 2
        # The weak case of the review: `scrolledTo` is written right after the call; the position is what shows the tab moved.
        try:
            d.wait(at_card, 10, "the tab's scroll position to be at the Repositories card")
        except AssertionError:
            raise AssertionError("the tab is not scrolled to the Repositories card: %r" % (d.ask("status").get("scroll"),))
    finally:
        d.ask("size", width=1280, height=800, dark=False)


SCRATCH = "local.garrick.status.scratch"


def scratch_key(key):
    """A key of the scratch app's own settings, as `defaults` reads it, or None."""
    import subprocess
    out = subprocess.run(["defaults", "read", SCRATCH, key], capture_output=True, text=True)
    return out.stdout.strip() if out.returncode == 0 else None


def tabs_on(d):
    d.wait(lambda: d.ask("todo").get("enabled"), 90, "the app to draw its tab row with no page")


@no_page
def case_the_head_says_the_helpers_time_and_role_and_the_theme_is_the_apps_with_no_page(d, fx, base):
    """P2: with no page, the head says when the helper last read what the window shows and this machine's role (none, on one computer), and a theme
    chosen in the head is kept in the app's own settings and said back. Fails on P1 alone, whose head waits for a page to say its time."""
    subprocess.run(["defaults", "delete", SCRATCH, "headTheme"], capture_output=True)
    tabs_on(d)
    d.wait(lambda: A.head_of(d)["built"] is not None, 30, "the head to say when the window's data was read, with no page")
    assert A.head_of(d)["role"] == "", A.head_of(d)
    try:
        for t in ("dark", "light", "auto"):
            d.ask("headact", do="theme", theme=t)
            d.wait(lambda: A.head_of(d)["theme"] == t, 5, "the head's theme " + t)
            assert scratch_key("headTheme") == t, "the app did not keep the theme %s: %s" % (t, scratch_key("headTheme"))
    finally:
        subprocess.run(["defaults", "delete", SCRATCH, "headTheme"], capture_output=True)


@no_page
def case_the_menus_context_row_comes_from_the_helper_with_no_page(d, fx, base):
    """P2: with no page, the menu and the panel have their Context row, from the counts in the helper's `tabs` document, and the row opens the
    window's Context tab from the app's own tab row. Fails on P1 alone, where only a page's message gives the row its counts."""
    tabs_on(d)
    d.wait(lambda: any(l.startswith("  context: Context") for l in d.ask("rows")["rows"]), 30, "the Context row with no page")
    d.ask("shellquestions")
    d.wait(lambda: d.ask("todo")["selected"] == "questions", 10, "the Context tab, chosen by the menu's row")


def fixture_threads(fx):
    """(zone, project, thread) for each live thread of the fixture, read from its notes' frontmatter: what Rename can open on."""
    out = []
    for note in sorted((fx.ws / "Zones").glob("*/*/Threads/*/*.md")):
        zone, project, thread = note.parts[-5], note.parts[-4], note.parts[-2]
        if note.stem != thread:
            continue
        head = note.read_text(encoding="utf-8", errors="replace").split("\n---", 1)[0]
        if re.search(r"^status:\s*(parked|done)\s*$", head, re.M):
            continue
        out.append((zone, project, thread))
    return out


@no_page
def case_the_dialogs_read_the_helpers_data_with_no_page(d, fx, base):
    """P2: with no page, New project opens with every zone, a name close to a project already there is warned about, and Rename opens on a
    thread's own data: each answered from the helper's `tabs` document, not from the page's functions. New project and New thread, asked with no
    zone, open on the zone in view, not the first (M3). Fails on P1 alone, where the dialog asks a page that is not there and opens nothing; the
    zone in view fails on c1042bd1, where it is always the first zone."""
    import json
    tabs_on(d)
    page_data = helper_manage(fx)
    zones = list(page_data["zones"])
    zone = next(z for z in zones if page_data["zones"][z]["projects"])
    project = page_data["zones"][zone]["projects"][0]
    st = d.ask("dialog", do="open", kind="new-project", zone=zone)
    try:
        assert st["open"] and st.get("kind") == "new-project", st
        assert st["zones"] == zones, st
        typed = project[:-1] + ("x" if project[-1] != "x" else "y")
        d.ask("dialog", do="set", field="name", value=typed, typed=True)
        d.wait(lambda: d.ask("dialog", do="state").get("dup", "").startswith("Already there: " + project), 5, "the warning for a name close to " + project)
        assert "GarrickManageAlike" in d.ask("dialog", do="state")["asked"]
    finally:
        d.ask("dialog", do="cancel")
    # M3: the zone in view, not the first.
    assert len(zones) > 1, "the case needs two zones: %r" % zones
    reading = zones[-1]
    was = d.ask("shellplace", zone=reading)["was"]
    try:
        for kind in ("new-project", "new-thread"):
            st = d.ask("dialog", do="open", kind=kind, zone="")
            try:
                assert st["open"] and st.get("kind") == kind, st
                assert st.get("place") == reading, "%s opened on %r, not on the zone in view %r" % (kind, st.get("place"), reading)
            finally:
                d.ask("dialog", do="cancel")
    finally:
        d.ask("shellplace", zone=was or "")
    # Rename on a thread's own data, answered by the helper.
    threads = fixture_threads(fx)
    assert threads, "the fixture has no live thread"
    opened = None
    for z, p, t in threads[:6]:
        st = d.ask("dialog", do="open", kind="rename", zone=z, project=p, thread=t)
        if st.get("open"):
            opened = (z, p, t, st)
            break
    assert opened, "Rename opened on none of %r" % threads[:6]
    z, p, t, st = opened
    try:
        assert st.get("kind") == "rename" and st.get("card") == [z, p, t], st
        assert "GarrickManageRead" in st["asked"], st["asked"]
        assert st.get("place") == z, st
    finally:
        d.ask("dialog", do="cancel")


@no_page
def case_asks_layout_and_the_graph_controls_need_no_page(d, fx, base):
    """P2: with no page, a change of layout chosen under an Ask reply opens the app's own layout dialog, and Settings' two graph controls act on the
    app's own setting and views: The graph follows the zone you read is kept in the app's settings, and Reset view puts the app's views back. Fails
    on P1 alone, where both press a page that is not there."""
    import json
    import subprocess
    import app_check_settings as S
    tabs_on(d)
    page_data = helper_manage(fx)
    zone = next(z for z in page_data["zones"] if page_data["zones"][z]["projects"])
    project = page_data["zones"][zone]["projects"][0]
    d.ask("shellask", change={"zone": zone, "project": project, "join": True})
    try:
        d.wait(lambda: d.ask("dialog", do="state").get("kind") == "layout", 10, "the app's own layout dialog, with no page")
    finally:
        d.ask("dialog", do="cancel")
    S.need_screen()
    subprocess.run(["defaults", "delete", SCRATCH, "graphFollows"], capture_output=True)
    try:
        S.feed(d, S.seed(fx))
        d.ask("settingsact", do="open", text="reset-view")               # a row of More choices: the link opens it
        d.wait(lambda: S.state(d).get("follows") is True, 10, "the graph to follow the zone, as built")
        S.press(d, "set-graph-follow")
        d.wait(lambda: S.state(d).get("follows") is False, 5, "the box to turn off")
        assert scratch_key("graphFollows") == "0", scratch_key("graphFollows")
        S.press(d, "set-reset-view")
        d.wait(lambda: S.state(d).get("resets") == 1, 5, "Reset view")
        assert S.state(d)["follows"] is True and scratch_key("graphFollows") is None, "Reset view did not put the graph's following back"
        assert S.sent(d) == [], "the two controls sent a request"
    finally:
        subprocess.run(["defaults", "delete", SCRATCH, "graphFollows"], capture_output=True)
        subprocess.run(["defaults", "delete", SCRATCH, "graphFollowsRead"], capture_output=True)
        S.clean(d)


WAITING_DOC = {"api": 1, "rows": [{"id": "s7", "name": "Pricing", "what": "an answer", "since": "2026-11-22T08:55:00Z", "waited": "3 min", "where": "cmux",
                                   "go": True, "place": ""}],
               "needs": [{"kind": "inbox", "level": "warning", "group": "todo", "zone": "Work", "text": "3 items waiting in the inboxes",
                          "late": "Work: 3 filed", "act": "start", "button": "Process the Inbox"}],
               "left": [], "lead": "Two things need you.", "count": 2}


@no_page
def case_waiting_on_you_now_reads_the_helpers_document_with_no_page(d, fx, base):
    """P3: with no page, *Waiting on you now* says the helper's `waiting` document: its lead sentence, the inboxes' row with its button and a waiting
    session with Go to it. Process the Inbox goes through the app's own request, not a page's button. Fails on P2, where the card is read from a page
    alone and with no page there is none. What it reads as acted is written only once the app has handed the request on (the weak case of
    0.95.0's review: it was written at the press)."""
    tabs_on(d)
    d.wait(lambda: d.ask("worklist").get("needsDrawn"), 90, "the app to draw Waiting on you now with no page")
    first = d.ask("worklist", rows=True)["rows"]
    assert any(l.startswith("waiting: ") and len(l) > len("waiting: ") for l in first), first
    d.ask("waitingfeed", doc=WAITING_DOC)
    lines = d.ask("worklist", rows=True)["rows"]
    want = ["waiting: Two things need you.", "  group: To do | 1", "    need: 3 items waiting in the inboxes | Work | Work: 3 filed | Process the Inbox",
            "  session: Pricing | an answer | Go to it"]
    assert [l for l in lines if l.startswith(("waiting:", "  group:", "    need:", "  session:"))] == want, lines
    # `acted` is what the app handed on (page_action.py started; a session the last minute named found), never what was pressed.
    assert d.ask("waitingfeed", doc=WAITING_DOC)["acted"] == [], "something was handed on before a press"
    d.ask("needsact", row="3 items waiting", label="Process the Inbox")
    assert d.ask("waitingfeed", doc=WAITING_DOC)["acted"] == ["inbox-run"], "Process the Inbox did not go through the app's request"
    d.ask("needsact", row="Pricing", label="Go to it")
    assert d.ask("waitingfeed", doc=WAITING_DOC)["acted"] == ["inbox-run"], "Go to it went on for a session the last minute did not name"
    d.ask("sharedwaiting", rows=[{"id": "s7", "where": "cmux", "state": "waiting", "name": "Pricing"}])
    try:
        d.ask("needsact", row="Pricing", label="Go to it")
        assert d.ask("waitingfeed", doc=WAITING_DOC)["acted"] == ["inbox-run", "go s7"], "Go to it did not go through the app"
    finally:
        d.ask("sharedwaiting", rows=[])



@no_page
def case_explore_follows_its_own_page_from_the_helper_with_no_page(d, fx, base):
    """P5: with no status page, the Overview's graph card is made from Explore's own page as soon as the helper says the page is there, and a build
    that writes Explore's page again reloads the card, with no status page loading. Fails on P3, where only the status page's load makes or reloads
    the card."""
    import os
    explore = fx.page.parent / "explore.html"
    assert explore.exists(), "the fixture has no Explore page"
    tabs_on(d)
    assert d.ask("overview")["graphPlace"] == "overview", d.ask("overview")
    d.wait(lambda: d.ask("overview")["graphLoads"] >= 1, 30, "the graph card, with no status page")
    before = d.ask("overview")["graphLoads"]
    later = explore.stat().st_mtime_ns + 5_000_000_000
    explore.write_text(explore.read_text(encoding="utf-8") + "\n<!-- written again -->\n", encoding="utf-8")
    os.utime(explore, ns=(later, later))
    d.wait(lambda: d.ask("overview")["graphLoads"] > before, 30, "the graph card to take Explore's new page")
    time.sleep(3)
    assert d.ask("overview")["graphLoads"] == before + 1, "%d loads of the graph card for one new page (L5)" % (d.ask("overview")["graphLoads"] - before)



def guide_pages(fx):
    """The ids of the Guide's pages as the status page's tab holds them, drawn by guide.py itself for the fixture's docs."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("shell_guide", str(fx.ws / "System" / "status" / "guide.py"))
    gd = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gd)
    _, held = gd.guide(fx.ws.joinpath(*gd.DOCS), gd._ref(fx.ws) if hasattr(gd, "_ref") else "main")
    return re.findall(r'<article class="gd-page" id="([^"]+)"', held)


@no_page
def case_every_page_of_the_guide_opens_from_its_contents(d, fx, base):
    """Each page in the Guide's contents is clicked, and it and no other is then in view. Back returns to the page before, at the place the
    reader left; Forward goes on; a heading's link opens its page at the heading; the search finds a word that is in the text only.
    Fails on v0.102.0, where a click in the Guide's own window opened no page but the first."""
    d.ask("guideact", do="open")
    d.wait(lambda: d.ask("guide").get("ready"), 60, "the Guide's window to load its page")

    def js(code):
        got = d.ask("guideact", do="js", js=code)
        assert not got.get("error"), got
        return got["result"]
    shown = "[].filter.call(document.querySelectorAll('.gd-page'),function(p){return !p.hidden}).map(function(p){return p.id}).join()"
    ids = json.loads(js("JSON.stringify([].map.call(document.querySelectorAll('.gd-it'),function(l){return l.dataset.p}))"))
    assert len(ids) > 20, ids
    stuck = [i for i in ids if js("(function(){document.querySelector('.gd-it[data-p=\"%s\"]>a').click();return %s})()" % (i, shown)) != i]
    assert not stuck, "these pages did not open: %s" % stuck
    js("window.scrollTo({top:300,behavior:'instant'})")
    left = js("window.scrollY")
    head = js("(function(){var a=document.querySelector('.gd-it[data-p=\"%s\"] .gd-hs a');a.click();return a.getAttribute('href').slice(1)})()" % ids[1])
    assert js(shown) == ids[1], js(shown)
    top = js("document.getElementById('%s').getBoundingClientRect().top" % head)
    high = js("window.innerHeight")
    assert -2 <= top < high, "the heading is not in view: %s of %s" % (top, high)
    js("document.querySelector('.gd-back').click()")
    assert js(shown) == ids[-1] and abs(js("window.scrollY") - left) < 2, "Back did not return to the place left"
    js("document.querySelector('.gd-fwd').click()")
    assert js(shown) == ids[1], "Forward did not go on"
    # In a window too narrow for two columns the contents stand above the page: a click must bring the page into view, not the contents' top.
    js("(function(){var g=document.querySelector('.gd');g.style.gridTemplateColumns='1fr';document.querySelector('.gd-side').style.cssText='position:static;max-height:none'})()")
    js("document.querySelector('.gd-it[data-p=\"%s\"]>a').click()" % ids[2])
    top = js("document.getElementById('%s').getBoundingClientRect().top" % ids[2])
    assert -2 <= top < high / 2, "in one column the page opened out of view: %s of %s" % (top, high)
    js("(function(){var q=document.querySelector('.gd-q');q.value='zzqx no such words';q.dispatchEvent(new Event('input'))})()")
    assert js("document.querySelector('.gd-none').hidden") is False, "a search with no match says nothing"
    # A word of the Guide's text that is in no title and no heading.
    word = js("(function(){var t=[].map.call(document.querySelectorAll('.gd-toc a'),function(a){return a.textContent}).join(' ').toLowerCase();"
              "var p=[].map.call(document.querySelectorAll('.gd-page p'),function(e){return e.textContent}).join(' ').toLowerCase().match(/[a-z]{7,}/g)||[];return p.filter(function(w){return t.indexOf(w)<0})[0]||''})()")
    assert word, "no word to search for"
    js("(function(){var q=document.querySelector('.gd-q');q.value='%s';q.dispatchEvent(new Event('input'))})()" % word)
    assert js("document.querySelector('.gd-none').hidden") is True, "the search did not read the text: %s" % word


def case_the_guide_opens_in_a_window_of_its_own_with_no_page(d, fx, base):
    """P4: with no page, the Guide tab opens the Guide in a window of its own, written by guide.py to a page of its own, and the tab in view stays.
    The window holds every page the status page's tab holds, and nothing more; a link out of the Guide is handed to the app, never followed in
    the window. Fails on P5, where the Guide is only the page's tab and with no page there is none."""
    import json
    want = guide_pages(fx)
    assert want, "the fixture has no Guide pages"
    tabs_on(d)
    d.ask("todoact", do="tab", tab="overview")
    d.ask("todoact", do="tab", tab="guide")
    d.wait(lambda: d.ask("guide").get("ready"), 60, "the Guide's window to load its page")
    st = d.ask("guide")
    assert st["url"] == "guide.html" and st["writes"] == 1 and st["failed"] == 0, st
    assert d.ask("todo")["selected"] == "overview", "the Guide tab took the window's tab"
    got = d.ask("guideact", do="js", js="JSON.stringify([].map.call(document.querySelectorAll('#guide .gd-page'),function(p){return p.id}))")["result"]
    assert json.loads(got) == want, (json.loads(got)[:5], want[:5])
    said = d.ask("guideact", do="js", js="(function(){var a=document.querySelector('#guide a[href^=\"https://\"]');if(!a)return '';a.click();return a.href})()")["result"]
    assert said, "the Guide has no link out"
    d.wait(lambda: said in d.ask("guide")["opened"], 10, "the link to be handed to the app")
    assert d.ask("guide")["url"] == "guide.html", "the window followed a link out"


# ---- 0.96.0, shell-0960: the page's last uses into the helper

def fixture_cmux(d, fx):
    """The fixture with the cmux extra's library, and a helper started after it was put there (the app reads it at a start)."""
    import shutil
    import time
    cmux = fx.ws / "System" / "cmux"
    if (cmux / "cmuxlib.py").is_file():
        return cmux / "cmuxlib.py"
    cmux.mkdir(exist_ok=True)
    shutil.copy(A.ROOT / "extras" / "cmux" / "cmuxlib.py", cmux / "cmuxlib.py")
    before = A.live(d)["identity"]
    time.sleep(11)                     # the menu starts a helper again no sooner than ten seconds after the last start
    d.ask("livekill")
    d.wait(lambda: not A.live(d)["running"], 5, "the helper to end")
    d.ask("liveopen")
    d.wait(lambda: A.live(d)["running"] and A.live(d)["identity"] != before, 30, "a new helper, which sees the cmux library")
    return cmux / "cmuxlib.py"


@no_page
def case_the_desk_and_the_sessions_come_from_the_helper_with_no_page(d, fx, base):
    """P6c: the app no longer sends whether the desk can act (the page's `DK`, read from its menu message): the helper judges it by the page's own
    rule and the menu document carries it, which is what the app's desk controls read. The sessions the app sends are only what the desk lists, or
    the app's own minute watch before that, never rows of a page. Fails on v0.95.0, whose inputs carry the page's `drive`."""
    import importlib.util
    import json
    A.wait_helper(d)
    lib = fixture_cmux(d, fx)
    A.wait_helper(d)
    spec = importlib.util.spec_from_file_location("case_cmuxlib", str(lib))
    cmuxlib = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cmuxlib)
    want = bool(cmuxlib.installed())                   # the page's rule, in this run's own environment, which the app and its helper inherit
    d.wait(lambda: A.live(d)["inputs"], 30, "the app's inputs")
    sent = json.loads(A.live(d)["inputs"])
    assert "drive" not in sent, "the app still sends the desk's state: %r" % sent
    d.wait(lambda: A.live(d)["deskReady"] is want, 30, "the desk's controls to follow the helper's judgment (%r)" % want)
    folder = str(fx.ws / "Zones")
    d.ask("deskstatus", json=json.dumps([{"session_id": "x1", "agent": "claude", "tab": "t", "state": "working", "folder": folder, "note": None}]))
    real = lambda: {os.path.realpath(k): v for k, v in (json.loads(A.live(d)["inputs"]).get("sessions") or {}).items()}      # the app's own resolving may drop /private
    d.wait(lambda: real() == {os.path.realpath(folder): "working"}, 10, "the desk's list as the sessions")
    d.ask("deskstatus", json="")
    d.wait(lambda: json.loads(A.live(d)["inputs"]).get("sessions") == {}, 10, "no sessions when the desk's read gave nothing, and no page's rows")


def forget(*keys):
    import subprocess
    for key in keys:
        subprocess.run(["defaults", "delete", SCRATCH, key], capture_output=True)


def seed_waiting(fx):
    """Each kind of row the fixture can be given at once, written into it: a job that failed, the check's errors (its kept result), a late action and a
    Waiting on line whose chase day has come (a follow-up), in a zone's Todo.md, and a question in a project's Needs you folder. Returns what to put back."""
    import datetime as dt
    import json
    import subprocess
    import time
    today = dt.date.today()
    zone = next(z for z in sorted((fx.ws / "Zones").iterdir()) if (z / "Todo.md").is_file())
    project = next(p for p in sorted(zone.iterdir()) if p.is_dir() and (p / (p.name + ".md")).is_file())
    todo = zone / "Todo.md"
    check = fx.ws / "System" / "generated" / "status.check.json"
    kept = {todo: todo.read_text(encoding="utf-8"), check: check.read_text(encoding="utf-8") if check.is_file() else None}
    # The zone's repository as it was: an answer pressed in a case writes into the zone and may commit there, and what was left made later
    # cases in the run fail on "changes not committed" (logs final-1, p7e-run11). unseed_waiting puts the repository back to this.
    head = subprocess.run(["git", "-C", str(zone), "rev-parse", "HEAD"], capture_output=True, text=True, env=fx.env).stdout.strip()
    if head:
        kept[("repo", str(zone), head)] = fx.env
    late = (today - dt.timedelta(days=5)).isoformat()
    chase = (today - dt.timedelta(days=2)).isoformat()
    todo.write_text(kept[todo].rstrip("\n") + "\n- [ ] Pay the Birch & Co invoice \U0001f4c5 %s\n- [ ] Chase Birch & Co for the signed copy \U0001f4c5 %s #waiting \u23f3 %s\n"
                    % (late, (today + dt.timedelta(days=9)).isoformat(), chase), encoding="utf-8")
    # The question sits in a thread whose note has a Resume here block, where an answer is written: in a project with none, page_action.py
    # refuses it ("has no Resume here block"), and a case that reads the reply's ok would fail on the seed, not on the app.
    held = next((n.parent for n in sorted(zone.glob("*/Threads/*/*.md")) if n.stem == n.parent.name
                 and "Resume here" in n.read_text(encoding="utf-8")), project)
    q = held / "Needs you" / "case-question.md"
    q.parent.mkdir(exist_ok=True)
    q.write_text("---\nstatus: open\nasked: %s\n---\n\n**Which supplier first?**\n\n- [Acme] Use Acme\n- [Birch] Use Birch\n" % late, encoding="utf-8")
    jobs = fx.home / "jobs"
    jobs.mkdir(exist_ok=True)
    beat = jobs / "gr-brief.heartbeat.json"
    beat.write_text(json.dumps({"job": "gr-brief", "exit": 1, "finished": time.strftime("%Y-%m-%d %H:%M:%S")}), encoding="utf-8")
    finding = {"severity": "error", "path": "%s/Todo.md" % zone.relative_to(fx.ws).as_posix(), "message": "A broken link", "rule": "links"}
    check.write_text(json.dumps({"workspace": str(fx.ws), "at": time.time() - 600, "result": {"errors": 1, "warnings": 0, "findings": [finding]}}), encoding="utf-8")
    return zone.name, kept, [q, beat]


def unseed_waiting(kept, made):
    import subprocess
    for path, text in kept.items():
        if isinstance(path, tuple):          # the zone's repository, back to its HEAD before the seed, with no change left in it (a fixture)
            _, repo, head = path
            subprocess.run(["git", "-C", repo, "reset", "-q", "--hard", head], capture_output=True, env=text)
            continue
        if text is None:
            path.unlink(missing_ok=True)
        else:
            path.write_text(text, encoding="utf-8")
    for path in made:
        path.unlink(missing_ok=True)


@no_page
def case_waiting_on_you_now_is_whole_from_the_helper_with_no_page(d, fx, base):
    """P6a: with no page, *Waiting on you now* has every row the page's card has, from the helper's `waiting` document built by the page's own code: a
    job that failed and the check's errors under Broken, a zone's late actions and follow-ups, a question, the inboxes' row once (L4). One button of
    each kind is pressed: a question's answer and a follow-up's Tick it reach page_action.py (its reply is read, not a flag written at the press), Open
    the list opens the app's Todo tab and See the errors the checks. Fails on v0.95.0, whose document leaves all but the sessions and the inboxes'
    row to the page."""
    zone, kept, made = seed_waiting(fx)
    try:
        tabs_on(d)
        d.ask("shellplace", zone=zone)                 # the zone in view: its rows show, as the page's W7 rule shows them
        rows = lambda: d.ask("worklist", rows=True)["rows"]
        need = lambda words: [l for l in rows() if l.startswith("    need: ") and words in l]
        try:
            d.wait(lambda: d.ask("worklist").get("needsWhole") and need("Which supplier first?") and need(" failed") and need("error"), 90,
                   "every kind of row from the helper, with no page")
        except AssertionError as e:
            raise AssertionError("%s; whole: %r; the rows: %r" % (e, d.ask("worklist").get("needsWhole"), [l for l in rows() if "need:" in l or "group:" in l]))
        lines = rows()
        assert [l for l in lines if l.startswith("  group: ")][0].startswith("  group: Broken"), lines
        for words in ("late action", "follow-up", "Which supplier first?", " failed", "The check found 1 error"):
            assert need(words), "no row says %r: %r" % (words, lines)
        assert len(need("waiting in the inboxes")) <= 1, "the inboxes' row twice (L4): %r" % lines
        press = lambda row, label: d.ask("needsact", row=row, label=label)
        started = time.time()
        said = press("Which supplier first?", "Acme")
        assert said.get("ok"), "the answer's button: %r in %r" % (said, need("Which supplier first?"))
        got = d.event(lambda m: m.get("acted") == "answer", 60, after=started)
        assert got is not None, "the answer did not reach page_action.py: %r" % d.ask("worklist").get("needsActed")
        assert got.get("ok"), "page_action.py refused the answer: %r" % got
        said = press("follow-up", "Tick it")
        assert said.get("ok"), "Tick it: %r in %r" % (said, rows())
        got = d.event(lambda m: m.get("acted") == "todo-done", 60, after=started)
        assert got is not None, "Tick it did not reach page_action.py"
        assert got.get("ok"), "page_action.py refused Tick it: %r" % got
        assert d.ask("worklist")["needsActed"][:2] == ["answer", "todo-done"], d.ask("worklist")["needsActed"]
        said = press("late action", "Open the list")
        assert said.get("ok"), "Open the list: %r in %r" % (said, need("late action"))
        d.wait(lambda: d.ask("todo")["selected"] == "todo", 10, "Open the list to open the app's Todo tab")
        d.ask("todoact", do="tab", tab="overview")
        said = press("The check found 1 error", "See the errors")
        assert said.get("ok"), "See the errors: %r in %r" % (said, need("The check found 1 error"))
        d.wait(lambda: d.ask("todo")["selected"] in ("questions", "status"), 10, "See the errors to open the checks")
        d.ask("todoact", do="tab", tab="overview")
    finally:
        unseed_waiting(kept, made)
        d.ask("shellplace", zone="")


case_waiting_on_you_now_is_whole_from_the_helper_with_no_page.live = True        # the requests reach page_action.py (--worklive)



def late_in(d, zone):
    """The late actions of `zone`, as the helper's todo document the app holds counts them."""
    doc = d.ask("todo", doc=True).get("doc") or {}
    return next((int(z.get("late") or 0) for z in doc.get("zones", []) if z.get("zone") == zone), 0)


def badge_follows_the_zone(d, zones):
    """Each zone picked in the Todo list, in turn: the tab row's badge is that zone's late count at once (L9), before the helper says anything."""
    for z in zones:
        d.ask("todoact", do="zone", zone=z)
        state = d.ask("todo")
        assert state["zone"] == z, "the Todo list is on %r, not %r" % (state["zone"], z)
        assert int(state["badge"]) == late_in(d, z), "on %s the badge is %r and %s has %d late" % (z, state["badge"], z, late_in(d, z))


def case_the_todo_badge_is_the_zone_in_views_with_a_page_loaded(d, fx, base):
    """L9, with a page: picking a zone in the Todo list makes the tab row's badge that zone's late count at once, as with no page (the case
    below): the two give the same count for the zone in view. A late action is seeded in the first zone, so two zones differ. Fails on a3d8c739,
    whose choose(zone:) leaves the badge on the last zone's count until the helper's next todo document."""
    zone, kept, made = seed_waiting(fx)
    try:
        tabs_on(d)
        d.wait(lambda: late_in(d, zone) >= 1, 60, "the helper's todo document to count the seeded late action")
        others = [z for z in ("Work", "Personal") if z != zone and late_in(d, z) != late_in(d, zone)]
        assert others, "no zone with a late count other than %s's" % zone
        badge_follows_the_zone(d, [zone, others[0], zone])
    finally:
        unseed_waiting(kept, made)


@no_page
def case_each_tabs_badge_comes_from_the_helper_with_no_page(d, fx, base):
    """P6b: with no page, the tab row's badges are the helper's: Status counts the failed job and the check's errors, critical, and the words are
    the page's. Fails on v0.95.0, whose `tabs` document carries no badge and leaves them to a page."""
    zone, kept, made = seed_waiting(fx)
    try:
        tabs_on(d)
        d.wait(lambda: d.ask("todo").get("helperMarks"), 60, "the helper's tabs document to say each tab's badge")
        d.wait(lambda: (d.ask("todo")["marks"].get("status") or {}).get("b"), 60, "a badge on Status, with no page")
        st = d.ask("todo")["marks"]["status"]
        assert st["c"] is True and st["w"].endswith(("thing needs attention", "things need attention")), st
        assert int(st["b"]) >= 1, st
        assert not d.ask("todo")["marks"]["overview"]["b"], "the Overview carries no badge"
        # The counts follow the seed, not any number: one more failed job is one more on Status, and one more late action in the zone the Todo
        # list opens on (Work) one more on Todo (the review's weak case).
        import datetime as dt
        import json
        d.ask("todoact", do="zone", zone="Work")       # L9: the badge the row draws is the late count of the zone the app's Todo list shows
        d.wait(lambda: d.ask("todo")["zone"] == "Work", 30, "the Todo list on Work")
        n, late = int(st["b"]), int((d.ask("todo")["marks"].get("todo") or {}).get("b") or 0)
        drawn = int(d.ask("todo")["badge"])
        # At once, not at the helper's next todo document: an earlier case may have left the list on another zone (gate 8's order).
        assert drawn == late_in(d, "Work"), "the badge the row draws is %d, and Work has %d late" % (drawn, late_in(d, "Work"))
        beat = fx.home / "jobs" / "gr-digest.heartbeat.json"
        beat.write_text(json.dumps({"job": "gr-digest", "exit": 1, "finished": time.strftime("%Y-%m-%d %H:%M:%S")}), encoding="utf-8")
        made.append(beat)
        work = fx.ws / "Zones" / "Work" / "Todo.md"
        kept.setdefault(work, work.read_text(encoding="utf-8"))
        work.write_text(kept[work].rstrip("\n") + "\n- [ ] Send Acme the revised plan \U0001f4c5 %s\n" % (dt.date.today() - dt.timedelta(days=3)).isoformat(),
                        encoding="utf-8")
        d.wait(lambda: (d.ask("todo")["marks"].get("status") or {}).get("b") == str(n + 1), 60, "Status's badge to count the second failed job")
        d.wait(lambda: (d.ask("todo")["marks"].get("todo") or {}).get("b") == str(late + 1), 60, "Todo's badge to count the new late action in Work")
        d.wait(lambda: int(d.ask("todo")["badge"]) == drawn + 1, 60, "the badge the row draws to count it, for the zone in view")
    finally:
        unseed_waiting(kept, made)


@no_page
def case_a_stale_explore_is_written_by_its_own_writer_with_no_page(d, fx, base):
    """P6f: with no page and so no build, a note added makes the helper say Explore's page is stale; the app has explore.py write it, and the graph
    card takes the new page, which holds the note. The helper writes nothing. Fails on v0.95.0, where only a build writes Explore's page."""
    explore = fx.page.parent / "explore.html"
    kept = explore.read_bytes()
    zone = next(z for z in sorted((fx.ws / "Zones").iterdir()) if (z / "Todo.md").is_file())
    project = next(p for p in sorted(zone.iterdir()) if p.is_dir() and (p / (p.name + ".md")).is_file())
    note = project / "Birch and Co supply notes.md"
    try:
        tabs_on(d)
        d.wait(lambda: d.ask("overview")["graphLoads"] >= 1, 30, "the graph card, with no status page")
        before, writes = d.ask("overview")["graphLoads"], A.live(d).get("exploreWrites", 0)
        assert "Birch and Co supply notes" not in explore.read_text(encoding="utf-8")
        note.write_text("---\nupdated: 2026-11-20\n---\n\n# Birch and Co supply notes\n\nThe posts come from Birch & Co.\n", encoding="utf-8")
        d.wait(lambda: A.live(d).get("exploreWrites", 0) > writes, 60, "the app to have explore.py write Explore's page")
        d.wait(lambda: "Birch and Co supply notes" in explore.read_text(encoding="utf-8"), 60, "Explore's page to hold the new note")
        d.wait(lambda: d.ask("overview")["graphLoads"] > before, 30, "the graph card to take the new page")
        assert A.live(d).get("exploreWriteFailed") == 0, A.live(d)
        assert not fx.page.exists(), "a page was built"
    finally:
        note.unlink(missing_ok=True)
        explore.write_bytes(kept)


@no_page
def case_a_stale_explore_waits_until_explore_is_next_seen(d, fx, base):
    """#938: with Explore closed (the Status tab in view, and no Explore window), notes that change start no explore.py; going back to the
    Overview, where the graph's card is, starts it once, and so does opening Explore's window. Fails on v0.106.0, which runs it at each change."""
    explore = fx.page.parent / "explore.html"
    kept = explore.read_bytes()
    zone = next(z for z in sorted((fx.ws / "Zones").iterdir()) if (z / "Todo.md").is_file())
    project = next(p for p in sorted(zone.iterdir()) if p.is_dir() and (p / (p.name + ".md")).is_file())
    notes = [project / ("Birch and Co %s notes.md" % n) for n in ("gate", "fence", "shed")]
    writes = lambda: A.live(d).get("exploreWrites", 0)
    told = lambda: (A.live(d).get("held") or {}).get("explore", 0)

    def change(note):
        was = told()
        note.write_text("---\nupdated: 2026-12-10\n---\n\n# %s\n\nThe posts come from Birch & Co.\n" % note.stem, encoding="utf-8")
        d.wait(lambda: told() > was, 60, "the helper to say Explore's page is older than a note")

    def written(note, before, how):
        d.wait(lambda: writes() > before, 30, "the app to have explore.py write the page once %s" % how)
        d.wait(lambda: note.stem in explore.read_text(encoding="utf-8"), 60, "Explore's page to hold the note")
        time.sleep(3)
        assert writes() == before + 1, "%d runs of explore.py for one look at Explore (%s)" % (writes() - before, how)
        assert A.live(d).get("exploreWriteFailed") == 0, A.live(d)
    try:
        tabs_on(d)
        d.wait(lambda: d.ask("overview")["graphLoads"] >= 1, 30, "the graph card")
        d.ask("todoact", do="tab", tab="status")
        time.sleep(3)
        before = writes()
        for note in notes[:2]:
            change(note)
            time.sleep(2)
        assert writes() == before, "explore.py ran %d times with Explore closed" % (writes() - before)
        assert notes[0].stem not in explore.read_text(encoding="utf-8")
        d.ask("todoact", do="tab", tab="overview")
        written(notes[1], before, "the Overview shows the card again")
        assert notes[0].stem in explore.read_text(encoding="utf-8")
        d.ask("todoact", do="tab", tab="status")
        before = writes()
        change(notes[2])
        time.sleep(2)
        assert writes() == before, "explore.py ran with Explore closed again"
        assert d.ask("exploreopen").get("ok")
        written(notes[2], before, "Explore's window is open")
    finally:
        d.ask("exploreclose")
        d.ask("todoact", do="tab", tab="overview")
        for note in notes:
            note.unlink(missing_ok=True)
        time.sleep(3)
        explore.write_bytes(kept)


@no_page
def case_an_outbox_machines_todo_is_the_apps_with_no_page(d, fx, base):
    """P6d: on a roaming machine (a machine.json in the fake home) with no page, the Todo tab is the app's: it says the request the server held,
    in the page's words, shows the line as it was on Show me the line, and Drop it sends the page's own outbox-drop through the app's one owner of
    what is in flight, read as page_action.py's reply. Fails on v0.95.0, which hands an outbox machine's Todo to the page, and with no page there
    is none."""
    import json
    zone = next(z for z in sorted((fx.ws / "Zones").iterdir()) if (z / "Todo.md").is_file())
    cfg = fx.home / ".config" / "garrick"
    made = [p for p in (fx.home / ".config", cfg) if not p.exists()]
    cfg.mkdir(parents=True, exist_ok=True)
    machine = cfg / "machine.json"
    box = zone / "Inbox" / ".outbox"
    made += [p for p in (zone / "Inbox", box) if not p.exists()]
    held_id = "3c4d5e6f7a8b9c0d"
    held = box / (held_id + ".held.json")
    try:
        machine.write_text(json.dumps({"role": "roaming", "name": "Birch laptop", "server": "birch-server"}), encoding="utf-8")
        box.mkdir(parents=True, exist_ok=True)
        held.write_text(json.dumps({"id": held_id, "made": "2026-11-22T08:01:00", "machine": "Birch laptop", "line": "- [ ] Send the Birch & Co quote",
                                    "held": "the line is not as it was", "request": {"verb": "todo-done", "zone": zone.name, "key": "gone"}}), encoding="utf-8")
        d.wait(lambda: d.ask("todo").get("outbox") and d.ask("todo").get("outboxRead") and d.ask("todo").get("enabled"), 90,
               "the app to draw an outbox machine's Todo, with no page")
        d.ask("todoact", do="zone", zone=zone.name)
        rows = lambda: d.ask("todo", rows=True)["rows"]
        d.wait(lambda: [l for l in rows() if l.startswith("  held: ")], 30, "the held request in the zone's list")
        line = [l for l in rows() if l.startswith("  held: ")][0]
        assert "A line ticked on Birch laptop was not changed on the server, because the line is not as it was. Nothing was applied." in line, line
        assert "Send the Birch & Co quote" in line and "Show me the line, Drop it" in line, line
        d.ask("todoact", do="heldshow", held=held_id)
        assert held_id in d.ask("todo")["heldOpen"], d.ask("todo")
        started = time.time()
        d.ask("todoact", do="helddrop", held=held_id)
        assert d.ask("todo")["heldSent"] == [held_id], d.ask("todo")["heldSent"]
        # The reply's ok is not read here: outbox-drop is one of page_action.py's page-only verbs, which it takes only from an app in an
        # Applications folder (page_route), and the scratch app is never one. The request reaching page_action.py is what this case holds.
        assert d.event(lambda m: m.get("acted") == "outbox-drop", 60, after=started) is not None, "Drop it did not reach page_action.py"
        assert d.ask("todo")["enabled"], "the app gave the Todo tab back"
    finally:
        held.unlink(missing_ok=True)
        machine.unlink(missing_ok=True)
        for p in reversed(made):
            try:
                p.rmdir()
            except OSError:
                pass


case_an_outbox_machines_todo_is_the_apps_with_no_page.live = True        # Drop it reaches page_action.py (--worklive)


def case_commit_them_commits_its_own_zone_when_two_zones_say_the_same(d, fx, base):
    """N1 (0.96.0 second fix round): two zones whose repositories each have one file not committed say the same words. With the second zone in
    view, *Commit them* on the app's row commits the second zone's
    repository, read in the fixture's git, and the commit's *Undo* shows on that row only. The scratch app is in no Applications folder, so the
    fixture's page_action.py is changed for the case to take the app's bridge as the page's (page_route), and put back after. Fails on a3d8c739,
    whose row matches the page's by its words alone and presses the first zone's button: the first zone's file is committed."""
    import subprocess
    zones = [fx.ws / "Zones" / z for z in ("Work", "Personal")]
    notes = [z / "Case commit note.md" for z in zones]
    git = lambda z, *a: subprocess.run(["git", "-C", str(z), *a], capture_output=True, text=True, env=fx.env)
    heads = [git(z, "rev-parse", "HEAD").stdout.strip() for z in zones]
    script = fx.ws / "System" / "status" / "page_action.py"
    original = script.read_text(encoding="utf-8")
    marker = "def page_route(ws: Path) -> bool:\n"
    assert marker in original, "page_action.py has no page_route to stand in for"
    try:
        future = "from __future__ import annotations\n"
        # Each request, and the reply, kept beside the fixture (or where GARRICK_CASE_REQUESTS says), so a refusal can be read after the run.
        log = ("import io, sys\nif __name__ == '__main__':\n    _raw = sys.stdin.read()\n    _log = %r\n    open(_log, 'a').write(_raw + '\\n')\n"
               "    sys.stdin = io.StringIO(_raw)\n    _out = sys.stdout\n\n    class _Tee:\n        def write(self, s):\n            open(_log, 'a').write(s)\n"
               "            return _out.write(s)\n\n        def flush(self):\n            _out.flush()\n    sys.stdout = _Tee()\n"
               % os.environ.get("GARRICK_CASE_REQUESTS", str(fx.base / "case-requests.log")))
        script.write_text(original.replace(future, future + log, 1)
                          .replace(marker, marker + "    return True        # the case's stand-in: the scratch app counts as the page's\n", 1), encoding="utf-8")
        two_days = time.time() - 2 * 86400                  # older than a day is raised; younger than thirty days offers Commit them
        for n in notes:
            # Each zone's own words: the same file in two walled zones is a copy across the wall, which the commit's wall check refuses.
            n.write_text("# Case commit note\n\nA note of the %s zone, kept for the case.\n" % n.parent.name, encoding="utf-8")
            os.utime(n, (two_days, two_days))
        d.ask("shellplace", zone="Personal")
        tabs_on(d)
        words = "1 file not committed"
        rows = lambda: d.ask("worklist", rows=True)["rows"]
        mine = lambda: [l for l in rows() if l.startswith("    need: " + words)]
        try:
            d.wait(lambda: d.ask("worklist").get("needsWhole") and any("Commit them" in l.split(" | ")[-1] for l in mine()), 90,
                   "the second zone's row with Commit them, from the helper")
        except AssertionError as e:
            raise AssertionError("%s; whole: %r; the app's rows: %r" % (e, d.ask("worklist").get("needsWhole"), [l for l in rows() if "need:" in l]))
        assert len(mine()) == 1 and " | Personal | " in mine()[0], "the app's rows: %r" % rows()
        started = time.time()
        said = d.ask("needsact", row=words, label="Commit them")
        assert said.get("ok"), "Commit them: %r in %r" % (said, rows())
        got = d.event(lambda m: m.get("acted") == "commit-files", 60, after=started)
        assert got is not None, "the commit did not reach page_action.py"
        if not got.get("ok"):
            time.sleep(3)
            raise AssertionError("page_action.py refused the commit: %r; the app's rows: %r" % (got, rows()))
        moved = lambda z, h: git(z, "rev-parse", "HEAD").stdout.strip() != h
        assert moved(zones[1], heads[1]), "the second zone's repository has no new commit"
        assert not moved(zones[0], heads[0]), "the first zone's repository was committed: Commit them pressed the other zone's button"

        def undo_rows():
            lines, out, at = rows(), [], None
            for l in lines:
                if l.startswith("    need: "):
                    at = l
                elif at and l.startswith("      ") and "Undo" in l:
                    out.append(at)
            return out
        d.wait(lambda: undo_rows(), 30, "the commit's Undo on the row, in the app's list")
        assert len(set(undo_rows())) == 1 and " | Personal | " in undo_rows()[0], "Undo shows on: %r" % undo_rows()
    finally:
        script.write_text(original, encoding="utf-8")
        for z, h, n in zip(zones, heads, notes):
            if git(z, "rev-parse", "HEAD").stdout.strip() != h:
                git(z, "reset", "-q", "--mixed", h)
            n.unlink(missing_ok=True)
        d.ask("shellplace", zone="")


case_commit_them_commits_its_own_zone_when_two_zones_say_the_same.live = True        # the commit reaches page_action.py (--worklive)


def guide_js(d):
    def js(code):
        got = d.ask("guideact", do="js", js=code)
        assert not got.get("error"), got
        return got["result"]
    return js


def open_guide_fresh(d):
    """The Guide's window, on its first page, whatever an earlier case left it on."""
    d.ask("guideact", do="open")
    d.wait(lambda: d.ask("guide").get("ready"), 60, "the Guide's window to load its page")
    js = guide_js(d)
    loads = d.ask("guide")["loads"]
    js("GarrickGuide.go('guide-using-the-app');0")          # the page the window remembers is one of Use Garrick's
    d.ask("guideact", do="open")
    d.wait(lambda: d.ask("guide")["loads"] > loads and d.ask("guide").get("ready"), 60, "the Guide's page to load again")
    return js


GUIDE_SHOWN = "[].filter.call(document.querySelectorAll('.gd-page'),function(p){return !p.hidden}).map(function(p){return p.id}).join()"


@no_page
def case_the_guide_opens_in_two_parts_with_reference_folded(d, fx, base):
    """#957: Use Garrick is open and comes first, Reference is folded, and opening a page of Reference unfolds it. Fails on v0.104.0,
    whose contents are five open groups."""
    js = open_guide_fresh(d)
    assert js("[].map.call(document.querySelectorAll('.gd-part>h2,.gd-adv>summary'),function(h){return h.textContent}).join()") == "Use Garrick,Reference"
    assert js("document.querySelector('.gd-adv').open") is False, "Reference is not folded"
    assert js("document.querySelector('.gd-adv .gd-it>a').checkVisibility()") is False, "a page of Reference shows while it is folded"
    assert js("document.querySelector('.gd-it>a').checkVisibility()") is True, "Use Garrick is not open"
    js("document.querySelector('.gd-adv>summary').click();0")
    assert js("document.querySelector('.gd-adv').open") is True
    js("document.querySelector('.gd-adv>summary').click();0")
    js("GarrickGuide.go('guide-commands');0")
    assert js(GUIDE_SHOWN) == "guide-commands" and js("document.querySelector('.gd-adv').open") is True, "the page in view is folded away"


@no_page
def case_a_search_of_the_guide_covers_both_parts_and_lists_use_garrick_first(d, fx, base):
    """#957: a search opens Reference, its results come after Use Garrick's, and clearing it folds Reference again. Fails on v0.104.0, which
    has no parts."""
    js = open_guide_fresh(d)
    search = "(function(){var q=document.querySelector('.gd-q');q.value='%s';q.dispatchEvent(new Event('input'))})()"
    js(search % "walls")
    assert js("document.querySelector('.gd-adv').open") is True, "a search did not open Reference"
    seen = "[].filter.call(document.querySelectorAll('.gd-it'),function(l){return l.checkVisibility()}).map(function(l){return l.closest('.gd-adv')?1:0}).join('')"
    got = js(seen)
    assert "0" in got and "1" in got, "the search did not find pages in both parts: %s" % got
    assert got == "".join(sorted(got)), "an Reference page is listed above a Use Garrick page: %s" % got
    js(search % "")
    assert js("document.querySelector('.gd-adv').open") is False, "Reference stayed open after the search was cleared"


@no_page
def case_a_link_to_a_pointer_page_opens_it_in_the_guides_window(d, fx, base):
    """#957: a page that only says where its text went has no line in the contents, and a link to it opens it in the window. Fails on
    v0.104.0, where the link opened the first page."""
    js = open_guide_fresh(d)
    js("(function(){var a=document.createElement('a');a.href='#guide-getting-started';a.id='probe';a.textContent='probe';"
       "[].filter.call(document.querySelectorAll('.gd-page'),function(p){return !p.hidden})[0].appendChild(a);a.click()})()")
    assert js(GUIDE_SHOWN) == "guide-getting-started", "the pointer page did not open: %s" % js(GUIDE_SHOWN)
    assert not d.ask("guide")["opened"], "the link was handed to the app: %s" % d.ask("guide")["opened"]


# ---- Start here (#959): the five first steps, on new workspaces of their own.

def start_here(d):
    """What the app says of the card: whether it shows, the steps as it holds them, and what it asked to keep."""
    o = d.ask("overview")
    return "start" in o["visible"], o["steps"], o["recorded"]


def card_is_laid_out(d):
    """The design gate's F1 and F2: *Copy* stands beside the words and *Guide* at the card's far edge, and the card is no more than 20 points
    taller than the 245 it was."""
    frames = lambda: {f["ident"]: f for f in d.ask("overview").get("frames", [])}
    d.wait(lambda: {"overview-card-start", "start-copy-4", "start-guide-5"} <= set(frames()), 20, "the card's frames")
    got = frames()
    card = got["overview-card-start"]
    for n in (1, 2, 3, 4):
        copy, guide = got["start-copy-%d" % n], got["start-guide-%d" % n]
        assert copy["left"] + copy["width"] < card["left"] + card["width"] * 3 / 4, "Copy %d is not beside its words: %s in %s" % (n, copy, card)
        assert guide["left"] + guide["width"] > card["left"] + card["width"] - 30, "Guide %d is not at the far edge: %s in %s" % (n, guide, card)
    line = got["start-setup"]["height"] + 8 if "start-setup" in got else 0          # *Set up Garrick* above the steps, while it is not done (#1065)
    assert line <= 90 and card["height"] - line <= 330, "the card grew: %s, its first line %s" % (card, line)


def steps_become(d, what, **want):
    d.wait(lambda: all((start_here(d)[1] or {}).get(k) is v for k, v in want.items()), 60, what)


def forget_steps(d):
    """At the case's end, the scratch app's note of which workspace's card began new goes."""
    d.undo = getattr(d, "undo", []) + [lambda: subprocess.run(["defaults", "delete", SCRATCH, "steps.new"], capture_output=True)]


def new_thread(fx):
    """A project and its first thread, as the assistant's one question makes them; the thread note."""
    out = subprocess.run([sys.executable, str(fx.ws / "System" / "tools" / "scaffold.py"), "--root", str(fx.ws), "project", "--zone", "Work",
                          "--name", "Supplier Review", "--thread", "Next Call"], capture_output=True, text=True, env=fx.env, cwd=str(fx.ws))
    assert out.returncode == 0, out.stdout + out.stderr
    return fx.ws / "Zones" / "Work" / "Supplier Review" / "Threads" / "Next Call" / "Next Call.md"


def wrap_note(note):
    text = note.read_text(encoding="utf-8")
    line = next(l for l in text.splitlines() if l.startswith("| Next action |"))
    note.write_text(text.replace(line, "| Next action | Send Dana the price sheet |"), encoding="utf-8")


def keep_steps(fx, **kept):
    """The record as page_action.py writes it: a scratch app's own request is refused (PAGE_ONLY), so the case writes it."""
    path = fx.ws / "System" / "generated" / "first-steps.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(kept), encoding="utf-8")


@no_page
def case_start_here_ticks_each_step_and_goes_when_all_four_are_done(d, fx, base):
    """#959: the card on a new workspace, each step ticking from what the workspace holds; it stays through the wrap, *Resume* is asked to
    be kept, and the card then goes and stays gone. Fails on v0.104.0, whose card holds no steps and goes with the first project."""
    forget_steps(d)
    d.wait(lambda: d.ask("overview").get("steps") is not None, 60, "the steps from the helper")
    shown, s, recorded = start_here(d)
    assert shown and recorded == [], (shown, recorded)
    assert [s[k] for k in ("project", "meeting", "briefed", "wrapped", "resumed", "closed")] == [False] * 6, s
    card_is_laid_out(d)
    d.ask("overviewact", do="copy", step=4)
    assert d.ask("overview")["copied"] == 1
    d.ask("overviewact", do="guide", step=4)
    d.wait(lambda: d.ask("guide").get("ready"), 60, "the Guide's window")
    assert d.ask("overview")["guided"] == ["guide-first-session--4-save-where-you-stand"]
    note = new_thread(fx)
    steps_become(d, "the first tick", project=True)
    assert start_here(d)[0], "the card went with the first project"
    page = fx.ws / "Wikis" / "Meetings" / "wiki" / "sources" / "261005 - Call with Acme.md"
    page.parent.mkdir(parents=True, exist_ok=True)
    page.write_text("---\ntype: meeting\nzone: Work\n---\n\n# Call with Acme\n", encoding="utf-8")
    steps_become(d, "the second tick", meeting=True, briefed=False)
    brief = fx.ws / "Zones" / "Work" / "Supplier Review" / "Deliverables" / "261005 - Brief for the supplier call.md"
    brief.parent.mkdir(parents=True, exist_ok=True)
    brief.write_text("[[Meetings/wiki/sources/261005 - Call with Acme|Call with Acme]]\n\nAsk for the quote.\n", encoding="utf-8")
    steps_become(d, "the brief's tick", briefed=True)
    keep_steps(fx)
    (fx.ws / "System" / "generated" / "first-steps.json").write_text("not json", encoding="utf-8")
    d.wait(lambda: start_here(d)[1].get("closed") is None, 60, "a record that cannot be read")
    assert start_here(d)[0] and start_here(d)[1].get("resumed") is None, "a record that cannot be read ticked a step or closed the card"
    (fx.ws / "System" / "generated" / "first-steps.json").unlink()
    wrap_note(note)
    steps_become(d, "the fourth tick", wrapped=True, resumed=False)
    assert start_here(d)[0], "the wrap closed the card before Resume was pressed"
    d.ask("rowact", do="press", zone="Work", project="Supplier Review", thread="Next Call", which="resume")
    d.wait(lambda: start_here(d)[2] == ["resumed"], 20, "Resume to be asked to be kept")
    keep_steps(fx, resumed=True)
    steps_become(d, "the fifth tick", resumed=True)
    assert not start_here(d)[0], "the card stayed with all five done"
    d.wait(lambda: not d.ask("overview")["stepsNew"], 10, "the note of a new workspace to go")


@no_page
def case_closing_start_here_is_kept_in_the_workspace(d, fx, base):
    """#959: the card's cross asks for it to be kept, puts no button in Hidden cards, and the card stays gone in the next launch. Fails on
    v0.104.0, whose cross hides the card in the app's own settings."""
    forget_steps(d)
    d.wait(lambda: d.ask("overview").get("steps") is not None, 60, "the steps from the helper")
    assert start_here(d)[0]
    d.ask("overviewact", do="hide", card="start")
    shown, s, recorded = start_here(d)
    assert not shown and recorded == ["closed"], (shown, recorded)
    assert "start" not in d.ask("overview")["hidden"]
    keep_steps(fx, closed=True)
    steps_become(d, "the record of the close", closed=True)
    d.wait(lambda: d.ask("settings").get("readable"), 60, "Settings' document")
    d.ask("settingsact", do="open", text="start-back")
    pressed = lambda: d.ask("settingspress", ident="set-start-back").get("pressed") == 0      # Settings' own button, through accessibility
    d.wait(pressed, 30, "Settings' line that brings the card back")
    d.ask("settingsact", do="close")
    shown, s, recorded = start_here(d)
    assert shown and recorded == ["closed", "back"], (shown, recorded)
    d.ask("overviewact", do="hide", card="start")
    assert not start_here(d)[0]
    d.close()
    d2 = A.Drive(d.app, fx, fx.base / "app-closed-again.log", live=True)
    try:
        d2.wait(lambda: (d2.ask("overview").get("steps") or {}).get("closed") is True, 60, "the record, read at a new launch")
        assert not start_here(d2)[0], "the closed card came back"
    finally:
        d2.close()


@no_page
def case_a_workspace_with_a_wrapped_piece_of_work_never_shows_start_here(d, fx, base):
    """#959: a workspace that already has a resume point of its own shows no card, before the meeting and the Resume that would finish it."""
    forget_steps(d)
    d.wait(lambda: d.ask("overview").get("steps") is not None, 60, "the steps from the helper")
    d.close()
    wrap_note(new_thread(fx))
    subprocess.run(["defaults", "delete", SCRATCH, "steps.new"], capture_output=True)      # as an app first opened on this workspace has none
    d2 = A.Drive(d.app, fx, fx.base / "app-established.log", live=True)
    try:
        d2.wait(lambda: (d2.ask("overview").get("steps") or {}).get("wrapped") is True, 60, "the wrapped piece of work")
        shown, s, recorded = start_here(d2)
        assert not shown and not d2.ask("overview")["stepsNew"] and recorded == [], (shown, s, recorded)
    finally:
        d2.close()


RECORD = "# How I work here\n\nChecked 5 October 2026 by the setup skill. Say \"check my setup\" after installing or removing a tool.\n\n- **Assistant**: Claude, in its desktop app.\n"
SETUP_APPS = {"claude": ("Claude", "com.anthropic.claudefordesktop"), "codex": ("ChatGPT", "com.openai.codex")}


def frames(d):
    return {f["ident"]: f for f in d.ask("overview").get("frames", [])}


def setup_card(d, setup=False):
    d.wait(lambda: d.ask("overview").get("steps") is not None and d.ask("overview").get("setup") is setup, 60, "the setup line's value to be %s" % setup)
    return d.ask("overview")


def with_apps(d, fx, *keys):
    """Stand-ins of the assistant apps, in a folder of the case's own: this Mac's are never looked at."""
    apps = Path(fx.base) / "setup-apps"
    shutil.rmtree(apps, ignore_errors=True)
    apps.mkdir(parents=True)
    for k in keys:
        info = apps / (SETUP_APPS[k][0] + ".app") / "Contents"
        info.mkdir(parents=True)
        with (info / "Info.plist").open("wb") as f:
            plistlib.dump({"CFBundleIdentifier": SETUP_APPS[k][1], "CFBundleURLTypes": [{"CFBundleURLSchemes": [k]}]}, f)
    d.ask("launcherfolders", folders=[str(apps)])
    d.wait(lambda: d.ask("overview")["setupWays"] == [k for k in SETUP_APPS if k in keys], 20, "a button for each of %s (now %s)" % (list(keys), d.ask("overview")["setupWays"]))


def setup_shot(d, name):
    """The window with the card, at the least width and at 1280, light and dark, only where a run asks for pictures (GARRICK_S1_SHOTS)."""
    to = os.environ.get("GARRICK_S1_SHOTS")
    if not to:
        return
    Path(to).mkdir(parents=True, exist_ok=True)
    for width in (A.WIDTH_LEAST, 1280):
        for dark in (False, True):
            d.ask("size", width=width, height=900, dark=dark)
            time.sleep(1)
            assert d.ask("snapshot", path=str(Path(to) / ("%s-%d-%s.png" % (name, width, "dark" if dark else "light")))).get("ok"), "no picture of the window"


@no_page
def case_the_setup_line_stands_above_the_steps_until_it_is_done(d, fx, base):
    """#1065: on a new workspace *Set up Garrick* stands above the five steps and is the one line marked as next; a record that cannot be read says
    nothing; an empty one is none; the setup skill's record takes the line away and leaves the five steps as they were. Fails on v0.114.0, which has no line."""
    forget_steps(d)
    record = fx.ws / "System" / "setup.md"
    d.wait(lambda: d.ask("overview").get("steps") is not None, 60, "the steps from the helper")
    assert d.ask("overview").get("setup", "no line") is False, "no line for a workspace that is not set up"
    d.wait(lambda: {"start-setup", "start-step-1"} <= set(frames(d)), 20, "the line's frame")
    got = frames(d)
    assert got["start-setup"]["top"] + got["start-setup"]["height"] <= got["start-step-1"]["top"], got
    assert d.ask("overview")["next"] == "setup"
    before = start_here(d)
    try:
        record.write_text(" \n", encoding="utf-8")
        time.sleep(3)
        assert setup_card(d, False)["next"] == "setup", "an empty file counted as the record"
        record.write_text(RECORD, encoding="utf-8")
        record.chmod(0)
        setup_card(d, None)
        assert d.ask("overview")["next"] == "1" and "start-setup" not in frames(d), "a record that cannot be read drew the line"
        record.chmod(0o644)
        setup_card(d, True)
        d.wait(lambda: "start-setup" not in frames(d) and "start-step-1" in frames(d), 20, "the line to go")
        assert d.ask("overview")["next"] == "1" and start_here(d) == before, (start_here(d), before)
        setup_shot(d, "set-up")
    finally:
        if record.exists():
            record.chmod(0o644)
            record.unlink()


@no_page
def case_the_setup_line_offers_the_assistant_apps_this_mac_has(d, fx, base):
    """#1065: a button for Claude, for Codex, for both, or for none, and Copy always; with none, where to get one; with one switched off in Settings, which."""
    forget_steps(d)
    setup_card(d)
    try:
        for keys in (("claude",), ("codex",), ("claude", "codex"), ()):
            with_apps(d, fx, *keys)
            want = {"start-setup-copy"} | {"start-setup-" + k for k in keys} | (set() if keys else {"start-get-claude", "start-get-codex"})
            offered = {"start-setup-copy", "start-setup-claude", "start-setup-codex", "start-get-claude", "start-get-codex"}
            d.wait(lambda: offered & set(frames(d)) == want, 20, "%s to be drawn (now %s)" % (sorted(want), sorted(offered & set(frames(d)))))
            line = d.ask("overview")["setupLine"]
            assert line.startswith("Opens a new session in this workspace" if keys else "You need Claude\u2019s desktop app, or Codex in the ChatGPT desktop app."), line
            setup_shot(d, "-".join(("apps",) + (keys or ("none",))))
        d.ask("overviewact", do="setupget", way="claude")
        assert d.ask("overview")["sessions"][-1] == "session:get https://claude.com/download"
        with_apps(d, fx, "claude")
        A.set_launch(d, on={"note": True, "preview": True, "finder": True, "cmux": True, "codex": True, "claude": False})
        d.wait(lambda: d.ask("overview")["setupWays"] == [], 20, "Claude switched off in Settings")
        got = d.ask("overview")
        assert got["setupLine"].startswith("Claude is switched off in Settings, under Opening work.") and got["setupGets"] == [], got["setupLine"]
        d.ask("overviewact", do="setupcopy")
        got = d.ask("overview")
        assert got["copied"] == 1 and got["setupLine"].startswith("The clipboard now holds \u201cSet up Garrick\u201d. Paste it into a new session in "), got["setupLine"]
    finally:
        A.put_back_launch(d)
        d.ask("launcherfolders", folders=None)


@no_page
def case_the_setup_lines_button_sends_the_case_alone_and_a_link_that_fails_leaves_the_words(d, fx, base):
    """#1065: the button sends the key and the case, no folder and no words. The link the core made is opened; one the app does not take, one to another app
    and a refusal each leave the words on the clipboard and say so in the line. The opener, the app and the clipboard are a recorder."""
    forget_steps(d)
    setup_card(d)
    request = {"verb": "session-url", "key": "claude", "do": "setup"}
    good = {"ok": True, "url": "claude://code/new?folder=%2FWs&q=Set%20up%20Garrick", "prompt": "Set up Garrick", "app": "Claude", "say": "Opening",
            "fallback": "Claude did not open a new session. Opened Claude instead; the clipboard now holds \u201cSet up Garrick\u201d. Paste it into a new session in ~/Ws."}
    d.bridge(clear=True)
    d.ask("overviewact", do="setup", way="claude")
    assert [m["act"] for m in d.bridge() if "act" in m] == [request], d.bridge()

    def after(said, taken=True):
        n = len(d.ask("overview")["sessions"])
        d.ask("overviewact", do="linktaken", on=taken)
        d.ask("reply", request=request, said=said)
        o = d.ask("overview")
        return o["sessions"][n:], o["setupLine"]
    did, line = after(good)
    assert did == ["session:open " + good["url"]] and line.startswith("Opened a new session in Claude with \u201cSet up Garrick\u201d typed in."), (did, line)
    did, line = after(good, taken=False)
    assert did == ["session:open " + good["url"], "session:copy Set up Garrick", "session:app Claude"] and line == good["fallback"], (did, line)
    setup_shot(d, "link-not-taken")
    for bad in (dict(good, url="codex://threads/new?path=%2FWs&prompt=x"), {"ok": False, "say": "session-url takes no do field"}):
        copied = d.ask("overview")["copied"]
        did, line = after(bad)
        assert did == [] and d.ask("overview")["copied"] == copied + 1 and "The clipboard now holds \u201cSet up Garrick\u201d." in line, (did, line)


@no_page
def case_an_older_core_leaves_start_here_as_it_was(d, fx, base):
    """#1065: a core whose view.py says nothing of the setup: no line, the five steps, and the first of them next."""
    forget_steps(d)
    setup_card(d)
    view = fx.ws / "System" / "tools" / "view.py"
    original = view.read_text(encoding="utf-8")
    try:
        assert original.count("def set_up(root)") == 1
        view.write_text(original.replace("def set_up(root)", "def not_there(root)"), encoding="utf-8")
        old = A.live(d)["identity"]
        time.sleep(11)                       # a helper that ended sooner than this counts as a crash, and waits
        d.ask("livekill")
        d.wait(lambda: not A.live(d)["running"], 5, "the helper to end")
        d.ask("liveopen")
        d.wait(lambda: A.live(d)["running"] and A.live(d)["identity"] != old, 30, "a new helper, on the older core")
        setup_card(d, None)
        o = d.ask("overview")
        assert "start" in o["visible"] and o["next"] == "1" and "start-setup" not in frames(d), o
        setup_shot(d, "older-core")
    finally:
        view.write_text(original, encoding="utf-8")


SETUP_CASES = [
    ("Start here, set up: the line stands above the steps until it is done", case_the_setup_line_stands_above_the_steps_until_it_is_done),
    ("Start here, set up: a button for each assistant app this Mac has", case_the_setup_line_offers_the_assistant_apps_this_mac_has),
    ("Start here, set up: the button sends the case alone, and a link that fails leaves the words",
     case_the_setup_lines_button_sends_the_case_alone_and_a_link_that_fails_leaves_the_words),
    ("Start here, set up: an older core leaves the card as it was", case_an_older_core_leaves_start_here_as_it_was),
]
for _n, (_name, _case) in enumerate(SETUP_CASES):
    _case.seed, _case.live = "new-setup%d" % _n, True
case_start_here_ticks_each_step_and_goes_when_all_four_are_done.seed = "new-walk"
case_closing_start_here_is_kept_in_the_workspace.seed = "new-close"
case_a_workspace_with_a_wrapped_piece_of_work_never_shows_start_here.seed = "new-established"
for _case in (case_start_here_ticks_each_step_and_goes_when_all_four_are_done, case_closing_start_here_is_kept_in_the_workspace,
              case_a_workspace_with_a_wrapped_piece_of_work_never_shows_start_here):
    _case.live = True


CASES = SETUP_CASES + [
    ("Start here ticks each step and goes when all four are done", case_start_here_ticks_each_step_and_goes_when_all_four_are_done),
    ("closing Start here is kept in the workspace", case_closing_start_here_is_kept_in_the_workspace),
    ("a workspace with a wrapped piece of work never shows Start here", case_a_workspace_with_a_wrapped_piece_of_work_never_shows_start_here),
    ("the tab row turns on with no page", case_the_tab_row_turns_on_with_no_page),
    ("an Overview row to the repositories opens Status at that card", case_an_overview_row_to_the_repositories_opens_status_at_that_card),
    ("the head says the helper's time and role and the theme is the app's, with no page", case_the_head_says_the_helpers_time_and_role_and_the_theme_is_the_apps_with_no_page),
    ("the menu's Context row comes from the helper, with no page", case_the_menus_context_row_comes_from_the_helper_with_no_page),
    ("the dialogs read the helper's data, with no page", case_the_dialogs_read_the_helpers_data_with_no_page),
    ("Ask's layout and the graph controls need no page", case_asks_layout_and_the_graph_controls_need_no_page),
    ("Waiting on you now reads the helper's document, with no page", case_waiting_on_you_now_reads_the_helpers_document_with_no_page),
    ("Explore follows its own page from the helper, with no page", case_explore_follows_its_own_page_from_the_helper_with_no_page),
    ("the Guide opens in a window of its own, with no page", case_the_guide_opens_in_a_window_of_its_own_with_no_page),
    ("every page of the Guide opens from its contents", case_every_page_of_the_guide_opens_from_its_contents),
    ("the Guide opens in two parts, with Reference folded", case_the_guide_opens_in_two_parts_with_reference_folded),
    ("a search of the Guide covers both parts and lists Use Garrick first", case_a_search_of_the_guide_covers_both_parts_and_lists_use_garrick_first),
    ("a link to a pointer page opens it in the Guide's window", case_a_link_to_a_pointer_page_opens_it_in_the_guides_window),
    ("the desk and the sessions come from the helper, with no page", case_the_desk_and_the_sessions_come_from_the_helper_with_no_page),
    ("Waiting on you now is whole from the helper, with no page", case_waiting_on_you_now_is_whole_from_the_helper_with_no_page),
    ("each tab's badge comes from the helper, with no page", case_each_tabs_badge_comes_from_the_helper_with_no_page),
    ("the Todo badge is the zone in view's, with a page loaded", case_the_todo_badge_is_the_zone_in_views_with_a_page_loaded),
    ("a stale Explore is written by its own writer, with no page", case_a_stale_explore_is_written_by_its_own_writer_with_no_page),
    ("a stale Explore waits until Explore is next seen", case_a_stale_explore_waits_until_explore_is_next_seen),
    ("an outbox machine's Todo is the app's, with no page", case_an_outbox_machines_todo_is_the_apps_with_no_page),
    ("Commit them commits its own zone when two zones say the same", case_commit_them_commits_its_own_zone_when_two_zones_say_the_same),
]
