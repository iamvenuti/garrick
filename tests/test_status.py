"""The optional status page, extras/status/, against a fictional workspace.

    python3 -m unittest discover -s tests

The page must show names, parties, dates, counts, check findings and link
targets and never the body of a note, load nothing from the network, and write
nothing but itself.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import hashlib
import html as htmllib
import importlib.util
import io
import json
import os
import plistlib
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

import fixtures  # noqa: E402
from fixtures import build_workspace, meeting_page, project_hub, thread_note, write  # noqa: E402
import app_source

REPO = Path(__file__).resolve().parent.parent
STATUS = REPO / "extras" / "status" / "status.py"


def _load():
    spec = importlib.util.spec_from_file_location("garrick_status", STATUS)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


status = _load()


def stamp(t):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t))


def cards(html):
    """Every thread row's card, by thread name, as the page's script reads it."""
    out = {}
    for raw in re.findall(r'class="thread(?: sub)?"[^>]*data-card="([^"]*)"', html):     # a project's row is not a thread
        data = json.loads(htmllib.unescape(raw))
        out[(data["p"], data["n"])] = data
    return out


def thread_order(html, anchor='id="zone-work"'):
    """Row names in the order a zone lists them, live ones or its Parked fold:
    each project's row, then its threads."""
    start = html.index(anchor)
    block = html[start:html.index("</details>", start)]
    if anchor.startswith('id="zone-'):
        block = block.split('<details class="parked')[0]
    return [json.loads(htmllib.unescape(raw))["n"] for raw in re.findall(r'data-card="([^"]*)"', block)]


def luminance(hexa):
    def lin(c):
        c = int(c, 16) / 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    h = hexa.lstrip("#")
    return 0.2126 * lin(h[0:2]) + 0.7152 * lin(h[2:4]) + 0.0722 * lin(h[4:6])


def contrast(a, b):
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def trouble(html):
    """What the Needs attention list holds, as data (#443): [severity, the card or row it shows on, its line]."""
    m = re.search(r'id="trouble-data">(.*?)</script>', html, re.S)
    return json.loads(m.group(1)) if m else []


def attention_text(html):
    return "".join("%s<\n" % t[2] for t in trouble(html))


import fake_cmux  # noqa: E402


def setUpModule():
    fake_cmux.start()          # the page asks cmux which sessions are open: it gets a fake, never an installed one


def tearDownModule():
    fake_cmux.stop()


class StatusCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name).resolve()
        self.root = base / "Workspace"
        build_workspace(self.root)
        self.jobs = base / "jobs"
        self.jobs.mkdir()
        self.now = dt.datetime.now()
        # This machine's own LaunchAgents stay out: a test that wants plists writes them here.
        agents = mock.patch.object(status, "launch_agents", lambda: base / "LaunchAgents")
        agents.start()
        self.addCleanup(agents.stop)
        # So does its home: the settings that name a band are read from an empty one.
        (base / "empty-home").mkdir()
        home = mock.patch.dict(os.environ, {"HOME": str(base / "empty-home")})
        home.start()
        self.addCleanup(home.stop)

    def tearDown(self):
        self._tmp.cleanup()

    def page(self, **kw):
        return status.build(self.root, now=self.now, folder=self.jobs, **kw)


class TestMetadataOnly(StatusCase):
    def test_names_parties_and_dates(self):
        html = self.page()
        for text in ("Work", "Personal", "Acme Review", "Pricing", "Market Sizing"):
            self.assertIn(text, html)
        self.assertEqual(["acme"], cards(html)[("Acme Review", "Pricing")]["t"])       # the parties are in the card

    def test_never_note_content(self):
        note = self.root / "Zones" / "Work" / "Acme Review" / "Threads" / "Pricing" / "Pricing.md"
        note.write_text(thread_note("Acme Review", "Pricing", "acme", "The renewal floor is a private figure."))
        html = self.page()
        self.assertNotIn("private figure", html)
        self.assertNotIn("Drafting", html)          # the Where it stands line
        self.assertNotIn("Draws on", html)          # the words around a link
        bare = self.page(show_graph=False)
        self.assertNotIn("private figure", bare)
        self.assertNotIn("260310-acme-kickoff", bare)  # without the graph, not even a link's target
        self.assertNotIn("graph-data", bare)

    def test_done_threads_are_counted_not_listed(self):
        note = self.root / "Zones" / "Work" / "Birch Entry" / "Threads" / "Market Sizing" / "Market Sizing.md"
        note.write_text(thread_note("Birch Entry", "Market Sizing", "birch", status="done"))
        html = self.page()
        self.assertNotIn(">Market Sizing<", html)
        self.assertIn("1 done", html)


def graph_data(html):
    start = html.index('id="graph-data">') + len('id="graph-data">')
    return json.loads(html[start:html.index("</script>", start)])


class TestGraph(StatusCase):
    def node(self, data, name):
        return next(i for i, n in enumerate(data["nodes"]) if n["n"] == name)

    def test_a_link_becomes_a_line(self):
        data = graph_data(self.page())
        pricing, kickoff = self.node(data, "Pricing"), self.node(data, "Acme kick-off")
        self.assertIn([min(pricing, kickoff), max(pricing, kickoff)], data["edges"])

    def test_links_resolve_by_path_suffix_and_name(self):
        write(self.root / "Zones" / "Work" / "Birch Entry" / "Threads" / "Market Sizing" / "Market Sizing.md",
              thread_note("Birch Entry", "Market Sizing", "birch", "See [[Meetings/wiki/sources/260312-birch-kickoff|the kick-off]]."))
        data = graph_data(self.page())
        a, b = self.node(data, "Market Sizing"), self.node(data, "Birch kick-off")
        self.assertIn([min(a, b), max(a, b)], data["edges"])

    def test_a_link_by_its_ending_takes_the_shortest_path_and_the_first_walked(self):
        """#260 looks endings up in an index; what a link resolves to stays as
        it was: the shortest path that ends in it after a slash, the first
        walked among paths as long, and else the shortest note of its name."""
        work = self.root / "Zones" / "Work"
        for place in (work / "Acme Review" / "Notes", work / "Birch Entry" / "Notes",
                      work / "Birch Entry" / "Threads" / "Market Sizing" / "Notes", self.root / "Wikis" / "Knowledge" / "wiki"):
            write(place / "Rates.md", "# Rates\n")
        links = {"one": "Rates", "two": "Notes/Rates", "three": "Market Sizing/Notes/Rates", "four": "otes/Rates",
                 "five": "Birch Entry/Notes/Rates"}
        for name, target in links.items():
            write(work / "Acme Review" / "Threads" / "Pricing" / ("Links %s.md" % name), "[[%s]]\n" % target)
        data = graph_data(self.page())
        at = {(n["z"], n["m"]): i for i, n in enumerate(data["nodes"])}
        linked = {}
        for a, b in data["edges"]:
            for x, y in ((a, b), (b, a)):
                linked.setdefault(x, set()).add(y)
        hits = {name: {data["nodes"][j]["z"] + ":" + data["nodes"][j]["m"]
                       for j in linked.get(at[("Work", "Acme Review/Threads/Pricing/Links %s" % name)], ())} for name in links}
        self.assertEqual({"Knowledge:Rates"}, hits["one"])                                   # the shortest path of all
        self.assertEqual({"Work:Acme Review/Notes/Rates"}, hits["two"])                      # as long as Birch's: walked first
        self.assertEqual({"Work:Birch Entry/Threads/Market Sizing/Notes/Rates"}, hits["three"])
        self.assertEqual({"Knowledge:Rates"}, hits["four"])                                  # not after a slash: by name
        self.assertEqual({"Work:Birch Entry/Notes/Rates"}, hits["five"])

    @mock.patch.object(status, "desk_ready", return_value=False)      # the desk's keys depend on cmux; tested with a fake one in test_status_more
    def test_names_and_kinds_only(self, _desk):
        html = self.page()
        data = graph_data(html)
        kinds = dict((i, k) for i, k in data["kinds"])
        by_name = {n["n"]: kinds[n["k"]] for n in data["nodes"]}
        self.assertEqual("project", by_name["Acme Review"])
        self.assertEqual("thread", by_name["Pricing"])
        self.assertEqual("meeting", by_name["Acme kick-off"])
        self.assertEqual({"n", "k", "z", "p", "t", "d", "s", "c", "h", "w", "u", "m", "hp", "pa", "pp", "oc", "pl"}, set().union(*(n.keys() for n in data["nodes"])))
        self.assertEqual(["Work", "Acme Review/Threads/Pricing/Pricing.md"], data["nodes"][self.node(data, "Pricing")]["oc"])   # what Open in Claude continues (#180)
        self.assertNotIn("Decisions.", html)

    def test_mail_pages_have_a_kind_of_their_own(self):
        write(self.root / "Wikis" / "Meetings" / "wiki" / "sources" / "260314-acme-forecast.md",
              meeting_page("Work", "[acme]", "Pallet forecast").replace("type: meeting", "type: email"))
        html = self.page()
        data = graph_data(html)
        kinds = dict((i, k) for i, k in data["kinds"])
        self.assertEqual("mail", kinds[data["nodes"][self.node(data, "Pallet forecast")]["k"]])
        self.assertEqual("meeting", kinds[data["nodes"][self.node(data, "Acme kick-off")]["k"]])
        colour = dict((label, c) for (_, label, c) in status.KINDS)["mail"].lower()
        rings = re.findall(r"--(?:warning|critical):(#[0-9a-f]{6})", status.CSS)
        self.assertNotIn(colour, set(rings) | {status.BRAND.lower()})          # not amber, red or the brand blue
        self.assertEqual(len(status.KINDS), len({c.lower() for _, _, c in status.KINDS}))   # and no other kind's
        self.assertIn('<i style="background:%s"></i>Mail</button>' % dict((label, c) for (_, label, c) in status.KINDS)["mail"], html)

    def test_inboxes_raw_and_catalogues_stay_out(self):
        write(self.root / "Zones" / "Work" / "Inbox" / "Note.md", "# A dropped note\n")
        names = {n["n"] for n in graph_data(self.page())["nodes"]}
        self.assertNotIn("A dropped note", names)
        self.assertNotIn("Note", names)
        self.assertNotIn("index", names)
        self.assertNotIn("260310-acme-kickoff.txt", names)

    def test_projects_and_threads_named_like_skipped_folders_stay(self):
        work = self.root / "Zones" / "Work"
        write(work / "Archive" / "Archive.md", project_hub("Work", "Archive", "acme"))
        write(work / "Archive" / "Threads" / "raw" / "raw.md", thread_note("Archive", "raw", "acme"))
        write(work / "Archive" / "Threads" / "Generated" / "Generated.md", thread_note("Archive", "Generated", "acme"))
        write(work / "Acme Review" / "Deliverables" / "archive" / "Old memo.md", "# Old memo\n")
        write(work / "Acme Review" / "Threads" / "Pricing" / "Archive" / "Pricing v1.md", "# Pricing v1\n")
        names = {n["n"] for n in graph_data(self.page())["nodes"]}
        self.assertTrue({"Archive", "raw", "Generated"} <= names)
        self.assertFalse({"Old memo", "Pricing v1"} & names)        # an archive folder below them still stays out

    def test_a_link_in_a_table_keeps_its_line(self):
        write(self.root / "Zones" / "Work" / "Birch Entry" / "Threads" / "Market Sizing" / "Market Sizing.md",
              thread_note("Birch Entry", "Market Sizing", "birch",
                          "| Source | Use |\n|---|---|\n| [[260312-birch-kickoff\\|the kick-off]] | sizing |"))
        data = graph_data(self.page())
        a, b = self.node(data, "Market Sizing"), self.node(data, "Birch kick-off")
        self.assertIn([min(a, b), max(a, b)], data["edges"])

    def test_threads_carry_the_phrase_to_say(self):
        data = graph_data(self.page())
        self.assertEqual("Pricing", data["nodes"][self.node(data, "Pricing")]["w"])

    def test_todo_and_instructions_stay_out(self):
        data = graph_data(self.page())
        names = {n["n"] for n in data["nodes"]}
        self.assertFalse({"Todo", "AGENTS"} & names)
        self.assertNotIn("open actions", [label for _, label in data["kinds"]])

    def test_the_legend_is_the_filter(self):
        html = self.page()
        data = graph_data(html)
        self.assertEqual(sorted({n["k"] for n in data["nodes"]}), [i for i, _ in data["kinds"]])
        legend = html[html.index('class="legend glegend"'):]
        legend = legend[:legend.index("</div>")]
        # every kind a toggle, named as a filter reads (#250)
        self.assertEqual([str(i) for i, _ in data["kinds"]], re.findall(r'<button type="button" data-k="(\d+)" aria-pressed="true">', legend))
        self.assertIn("></i>Threads</button>", legend)
        self.assertIn("></i>Other notes</button>", legend)
        self.assertIn("Next action late</span>", legend)                   # states, not kinds: no toggle
        self.assertIn("Parked</button>", legend)
        self.assertNotIn("data-m=", html)                                   # the two view buttons are gone
        self.assertNotIn("gseg", html)
        js = status.GRAPH_JS
        self.assertIn("s.hidden=!have[k];s.setAttribute('aria-pressed',ks[k]?'true':'false')", js)   # every kind the place has
        self.assertIn("if(ks[k])delete ks[k];else ks[k]=1;keep();redo()", js)
        self.assertIn("st.set('garrick-graph-kinds-'+zsel,", js)            # kept for each place
        self.assertNotIn("mode='all'", js)

    def test_parked_threads_and_their_notes_are_marked(self):
        sizing = self.root / "Zones" / "Work" / "Birch Entry" / "Threads" / "Market Sizing"
        write(sizing / "Market Sizing.md", thread_note("Birch Entry", "Market Sizing", "birch", status="parked"))
        write(sizing / "Interviews.md", "# Interviews\n")
        data = graph_data(self.page())
        held = {n["n"] for n in data["nodes"] if n["s"]}
        # Birch Entry has no live thread left, so the project is parked with it.
        self.assertEqual({"Market Sizing", "Interviews", "Birch Entry"}, held)
        self.assertNotIn("Acme Review", held)

    def test_parked_toggle(self):
        html = self.page()
        self.assertNotIn('id="gpark"', html)                           # Hide parked is gone (0.91.0, E3)
        self.assertIn('<button type="button" id="gparked" aria-pressed="false" aria-label="Parked notes, hidden.', html)
        self.assertIn("garrick-graph-parked-for", status.GRAPH_JS)
        self.assertIn("(parked||!n.s)", status.GRAPH_JS)              # hidden unless asked for
        self.assertIn("if(m.s&&!parked){parked=true", status.GRAPH_JS)  # following a link to one shows them
        # Reset view clears every garrick- key but the theme, the toggle among them.
        self.assertIn("k.indexOf('garrick-')===0&&k!=='garrick-status-theme'", status.LAYOUT_JS)

    def test_projects_carry_their_phrase(self):
        data = graph_data(self.page())
        self.assertEqual("Acme Review", data["nodes"][self.node(data, "Acme Review")]["w"])
        write(self.root / "Zones" / "Personal" / "House" / "Threads" / "Acme Review" / "Acme Review.md",
              thread_note("House", "Acme Review", ""))
        write(self.root / "Zones" / "Personal" / "House" / "House.md", project_hub("Personal", "House", ""))
        data = graph_data(self.page())
        hub = next(n for n in data["nodes"] if n["n"] == "Acme Review" and n["h"])
        self.assertEqual("", hub["w"])          # "open Acme Review" would reach the thread, so no phrase

    def test_titles_cannot_close_the_data(self):
        note = self.root / "Zones" / "Work" / "Acme Review" / "Threads" / "Pricing" / "Pricing.md"
        note.write_text(thread_note("Acme Review", "Pricing").replace("title: Pricing", "title: <!--<script>&</script>"))
        html = self.page()
        self.assertNotIn("<!--", html)
        self.assertEqual(34, html.count("</script>"))         # (S1: the script that draws what the app's one owner says; #762: the saved tab's script in the head, static; reload-0860: the busy script, static, with no data in it; #682: Settings' table of old anchors; #674: the read guard section's mode script; #651: the count of which cards are opened; #503: the Needs you answers' script; #621: Settings' role choices, and its read guard and machine script; remote access (preview): Settings' Remote access script, static, with no data in it that could close the tag) the Waiting on you now card's script, the Follow-ups row's buttons (#603), the Context card's script, the graph's data, the menu's data, the state the page waits for, the dialogs' data, what the search box looks through, the zone icons Settings offers, the page's, the dialogs', the search box's, the running actions', the notifications', the trouble list's, Memory's, Channels', About Garrick's check for updates, the menu's, the Checks card's, the Guide's, Preview's, the graph's
        self.assertEqual(html.count("<script"), html.count("</script>"))
        self.assertIn("<!--<script>&</script>", {n["n"] for n in graph_data(html)["nodes"]})
        self.assertTrue(html.rstrip().endswith("</script></body></html>"))

    def test_a_place_at_a_time_work_first(self):
        write(self.root / "Zones" / "Personal" / "House" / "House.md", project_hub("Personal", "House", ""))
        html = self.page()
        bar = html[html.index('<select class="gzsel" aria-label="Place">'):html.index("</select>")]
        places = re.findall(r'<option value="([^"]*)"', bar)                      # a drop-down, not a row of buttons
        self.assertEqual("Work", places[0])
        self.assertNotIn("*", places)                                             # no All (#250)
        self.assertIn("Meetings", places)                                         # a wiki is a place too
        groups = re.findall(r'<optgroup label="([^"]+)">(.*?)</optgroup>', bar)
        self.assertEqual(["Zones", "Wikis"], [g for g, _ in groups])             # zones, then wikis, each under its heading
        self.assertEqual(["Work", "Personal"], re.findall(r'value="([^"]*)"', groups[0][1]))
        self.assertEqual({"Meetings", "Knowledge"}, set(re.findall(r'value="([^"]*)"', groups[1][1])))
        self.assertIn("n.z===zsel}", status.GRAPH_JS)
        self.assertNotIn("'*'", status.GRAPH_JS)
        graph = html[html.index('id="graph"'):html.index("</details>", html.index('id="graph"'))]
        self.assertLess(graph.index("glegend"), graph.index('id="gsum"'))          # the summary sits under the legend
        self.assertIn("<h2>Explore</h2>", graph)                                   # the graph sits behind Explore
        self.assertIn('<h2>Explore</h2><span class="meta"></span>', graph)            # folded, it has nothing to report

    def test_the_graph_fills_its_card(self):
        js = status.GRAPH_JS
        self.assertNotIn("Math.min(W,H)", js)                       # no circle scaled into the shorter side
        self.assertIn("function spots(", js)                        # each place has a spot along the card
        self.assertIn("A[p]=asp>=1?[x,0]:[0,x]", js)                # a row when a few places fit across it
        self.assertIn("k*asp+(asp-1)*rm", js)                       # else an ellipse in the card's proportions
        # One scale for both directions, fitted to the box the notes fill, and centred.
        self.assertIn("k=Math.min((W-l-r)/Math.max(1,b[1]-b[0]),(H-t-u)/Math.max(1,b[3]-b[2]),2.2)", js)
        self.assertIn("theta=SWAY*Math.sin(phase)", js)             # it sways, so a wide fit holds while it moves
        self.assertNotIn("Math.random", js)                         # seeded, so the same notes lie the same way

    def test_the_graph_has_one_flat_view_and_no_library(self):
        # #509: no 3D button; a window left in 3D opens flat and its stored value is dropped.
        js = status.GRAPH_JS
        self.assertIn("localStorage.removeItem('garrick-graph-3d')", js)
        for lib in ("three.js", "THREE.", "https://", "http://", "import("):
            self.assertNotIn(lib, js)
        self.assertIn('<button id="gspin"></button><button id="gfit">Fit</button>', self.page())

    def test_names_do_not_cover_each_other(self):
        js = status.GRAPH_JS
        # Placed in order: the note in focus, its links, projects, hubs, then every other note drawn, at any zoom (#252).
        self.assertIn("want.push([n===f?0:f&&near[n.i]||M&&M[n.i]?1:n.h?2:n.c&&(!op||op.indexOf(n.k)>=0)?3:4,n])", js)   # a match found as its links are (#250)
        self.assertIn("want.sort(function(a,b){return a[0]-b[0]||b[1].deg-a[1].deg||a[1].i-b[1].i})", js)   # then the most linked
        self.assertIn("if(free(b,n.i)){got=tries[i];box=[q[0],q[1],b]}", js)        # level with the dot, right then left, and left out where both are taken (0.91.0, E4)
        self.assertIn("if(got<0&&(n===f||few&&M[n.i])){got=0", js)       # the focus and a few matches are never left out; a project is, where it collides
        self.assertIn("return out.reverse()", js)                     # the most wanted is drawn last, on top

    def test_large_workspaces_stay_quick(self):
        # Measured in headless Chrome on a generated workspace of 2,000 notes with
        # Everything chosen: the first frame came after 4.9 s with every pair
        # compared, and after 0.6 s with this. Small graphs keep the exact sum.
        js = status.GRAPH_JS
        self.assertIn("var BIG=400;", js)
        self.assertIn("if(V.length>BIG){var t=tree();V.forEach(function(n){shove(t,n,S)})}", js)
        self.assertIn("if(!inside&&q.s*q.s<.81*d2)", js)              # a far group pushes as one, from its centre
        self.assertIn("for(var i=0;i<(V.length>BIG?160:400);i++)tick();", js)
        self.assertIn("function tick(){step()}", js)

    def test_a_still_graph_stops_drawing(self):
        # Measured in headless Chrome on the demo with rotation paused: no frame
        # drawn in two quiet seconds once the graph settled, where it drew 120.
        js = status.GRAPH_JS
        self.assertIn("if(moving)requestAnimationFrame(frame);else running=false", js)
        for wakes in ("setPointerCapture(e.pointerId);wake()", "if(down||h.n!==hover)wake()", "scale*=k;wake()",
                      "function close(){sel=null;pop.hidden=true;wake()}", "auto=true;theta=phase=0;wake()"):
            self.assertIn(wakes, js)
        self.assertIn("new MutationObserver(recolor)", js)            # a still graph follows the theme switch

    def test_no_field_the_layout_writes(self):
        layout = {"x", "y", "vx", "vy", "ax", "ay", "zz", "vz", "r", "i", "adj", "deg", "lp", "lw"}
        for n in graph_data(self.page())["nodes"]:
            self.assertEqual(set(), layout & set(n))

    def test_every_note_carries_its_path_for_preview(self):
        # Preview (#206) reads a node's note by its path from the workspace: the place's folder, in `pr`
        # once, and the note's path from it without `.md`, in `m`, so the page grows by little.
        data = graph_data(self.page())
        self.assertEqual({"Work": "Zones/Work", "Personal": "Zones/Personal", "Meetings": "Wikis/Meetings/wiki",
                          "Knowledge": "Wikis/Knowledge/wiki"}, data["pr"])
        self.assertEqual("Acme Review/Threads/Pricing/Pricing", data["nodes"][self.node(data, "Pricing")]["m"])
        self.assertEqual("sources/260310-acme-kickoff", data["nodes"][self.node(data, "Acme kick-off")]["m"])
        for n in data["nodes"]:
            self.assertTrue((self.root / (data["pr"][n["z"]] + "/" + n["m"] + ".md")).is_file(), n)
        self.assertIn("function notePath(n){return n.m!=null&&G.pr&&G.pr[n.z]?G.pr[n.z]+'/'+n.m+'.md':''}", status.GRAPH_JS)

    def test_preview_sits_in_its_own_script_beside_the_graph(self):
        html = self.page()
        self.assertIn("<script>%s</script><script>%s</script>" % (status.NOTE_JS, status.GRAPH_JS + status.FOLLOW_JS), html)
        self.assertIn(status.NOTE_CSS, html)
        bare = self.page(show_graph=False)
        self.assertNotIn(status.NOTE_JS, bare)
        self.assertNotIn("dialog.nview", bare)

    def test_preview_only_where_the_host_reads_a_note(self):
        # A browser cannot read a file, nor can an app built before #206: neither is offered Preview.
        js = status.NOTE_JS
        self.assertIn("function able(){var P=window.GarrickPrefs;return!!host&&!!window.GarrickReadsNotes&&!(P&&P.launchers().preview===false)}", js)
        self.assertIn("return path&&able()?'<button class=\"act nv-glass\" type=\"button\" data-note=\"'", js)
        self.assertIn("if(!b||!able())return;", js)
        self.assertIn("host.postMessage({act:{verb:'note-read',path:path}})", js)
        self.assertIn("host.postMessage({act:{verb:'note-open',path:path}})", js)
        # the card is drawn again for each node selected, a linked one included, so Preview reads the note in it
        self.assertIn("Panel.card(o,0,window.GarrickNote?GarrickNote.button(notePath(n),n.N||n.n):'')", status.GRAPH_JS)
        self.assertIn("if(b){var m=N[+b.dataset.i];", status.GRAPH_JS)
        self.assertIn("select(m,true)}});", status.GRAPH_JS)

    @unittest.skipUnless(shutil.which("node"), "Node is not installed")
    def test_the_preview_button_in_node(self):
        harness = r"""
        const vm = require("vm");
        const [js, hosted, flag, prefs] = JSON.parse(process.argv[1]);
        const ctx = { JSON, String, document: { addEventListener: () => {} } };
        ctx.window = hosted ? { webkit: { messageHandlers: { garrick: { postMessage: () => {} } } } } : {};
        if (flag) ctx.window.GarrickReadsNotes = true;
        if (prefs) ctx.window.GarrickPrefs = { launchers: () => prefs };
        vm.createContext(ctx);
        vm.runInContext(js + ";this.out=[window.GarrickNote.button('Wikis/Meetings/wiki/people/a & b.md','Dana \"D\" <W>'),"
                        + "window.GarrickNote.button('','Nothing'),window.GarrickNote.shown()]", ctx);
        process.stdout.write(JSON.stringify(ctx.out));
        """

        def button(hosted, flag, prefs=None):
            done = subprocess.run(["node", "-e", harness, json.dumps([status.NOTE_JS, hosted, flag, prefs])],
                                  capture_output=True, text=True, timeout=30)
            self.assertEqual(0, done.returncode, done.stderr)
            return json.loads(done.stdout)

        self.assertEqual(["", "", False], button(False, False))       # a browser
        self.assertEqual(["", "", False], button(False, True))
        self.assertEqual(["", "", False], button(True, False))        # an app built before Preview
        drawn = button(True, True)
        self.assertEqual(["", False], drawn[1:])
        # a magnifier (#219), not the word: Preview is its tooltip and its accessible name, and the glass is hidden from a screen reader
        self.assertRegex(drawn[0], r'^<button class="act nv-glass" type="button" data-note="Wikis/Meetings/wiki/people/a &amp; b\.md" '
                                   r'data-title="Dana &quot;D&quot; &lt;W&gt;" title="Preview" aria-label="Preview" aria-haspopup="dialog">'
                                   r'<svg viewBox="0 0 16 16" aria-hidden="true">.*</svg></button>$')
        self.assertNotIn(">Preview<", drawn[0])
        self.assertEqual(drawn, button(True, True, {"note": True}))         # a choice saved before Preview had one: offered
        self.assertEqual(drawn, button(True, True, {"preview": True}))
        # Settings › Opening a thread switches it off: no icon, and nothing opens the preview
        self.assertEqual(["", "", False], button(True, True, {"preview": False}))
        self.assertIn("if(!b||!able())return;", status.NOTE_JS)

    def test_the_preview_closes_and_leaves_the_graph_as_it_was(self):
        js, graph = status.NOTE_JS, status.GRAPH_JS
        # a modal dialog, named by its title, the keyboard moved into it and handed back to Preview after
        for part in ("dlg.setAttribute('role','dialog');dlg.setAttribute('aria-modal','true');dlg.setAttribute('aria-labelledby','nview-h')",
                     '<h3 id="nview-h"></h3>', "dlg.showModal();el('.nv-body').focus();", "if(b)b.focus({preventScroll:true})",
                     'data-nv="open">Open in default app</button>', 'data-nv="close">Close</button>'):
            self.assertIn(part, js)
        # Close, a click that starts and ends outside the panel, and Escape, which the card underneath never hears
        self.assertIn("if(b){if(b.dataset.nv==='open')openIn(cur&&cur.path);else shut();return}", js)
        self.assertIn("if(e.target===dlg&&down===dlg)shut()", js)
        self.assertIn("if(e.key==='Escape'){e.preventDefault();e.stopPropagation();shut()}", js)
        self.assertIn("if(e.key==='Escape'&&sel&&!(window.GarrickNote&&GarrickNote.shown()))close()", graph)
        # closing it touches nothing of the graph's: no selection, place, zoom or panel
        shut = js[js.index("function shut(){"):js.index("function heard(")]
        for state in ("sel=", "px", "py", "scale", "theta", "pop.", "pop=", "select(", "GarrickGraph"):
            self.assertNotIn(state, shut)
        # loading, a refusal in the host's words, and no Open for a note that is not there
        self.assertIn("said('Reading the note…')", js)
        self.assertIn("if(out&&out.missing)el('[data-nv=\"open\"]').hidden=true;", js)
        self.assertIn("failed('note-read',out,'That note could not be read.',function(){read(cur.path,t,b)})", js)   # #511
        self.assertIn("if(!cur||!dlg.open||q.path!==cur.path)return;", js)     # a reply for a note no longer shown
        self.assertIn("if(q&&(q.verb==='note-read'||q.verb==='note-open')){heard(q,out);return}", js)
        self.assertIn("if(prev)return prev(q,out)};", js)
        css = status.NOTE_CSS
        for part in ("background:var(--surface)", "color:var(--ink)", ".nv-body>:not(.gd-table){max-width:70ch}", "overflow:auto"):
            self.assertIn(part, css)
        self.assertNotRegex(css, r"#[0-9a-fA-F]{3,6}\b")                    # the page's own colours, light or dark


class TestTabs(StatusCase):
    """Overview for where the work stands, Status for the machinery behind it."""

    def section(self, html, name):
        start = html.index('id="tab-%s"' % name)
        return html[start:html.index("</section>", start)]

    def job(self, code):
        now = self.now.timestamp()
        (self.jobs / "brief.heartbeat.json").write_text(json.dumps(
            {"job": "brief", "finished": stamp(now - 60), "exit": code, "seconds": 30, "items": 2, "idle_days": 0}))
        (self.jobs / "brief.log").write_text("===== %s  brief  exit %d  (30s) =====\n\n" % (stamp(now - 60), code))

    def test_the_default_split(self):
        self.job(0)
        html = self.page()
        self.assertIn('data-tab="overview">Overview</button><button type="button" role="tab" data-tab="todo">Todo', html)    # no badge on the Overview (#560)
        self.assertRegex(html, r'</button><button type="button" role="tab" data-tab="status">Status(?:<span class="n (?:crit|warn)"|</button>)')
        overview, machinery = self.section(html, "overview"), self.section(html, "status")
        for card_id in ("graph", "threads"):
            self.assertIn('id="%s"' % card_id, overview, card_id)
        self.assertNotIn('id="todo"', html)                                     # no Todo card (#594)
        self.assertNotIn('id="inboxes"', html)                                  # no Inboxes card (#593)
        for card_id in ("jobs", "repos", "wikis"):
            self.assertIn('id="%s"' % card_id, machinery, card_id)
        self.assertIn('id="checks"', self.section(html, "questions") if 'id="tab-questions"' in html else machinery)   # under the findings (#443)
        self.assertNotIn('class="top"', overview)                               # the overview is the work alone
        self.assertNotIn('class="top"', machinery)                              # no figures row on Status (#595)
        self.assertTrue(machinery.startswith('id="tab-status" hidden><div class="onlybar">'))
        self.assertIn('id="tab-status" hidden', html)

    def test_a_card_moves_between_tabs_and_reset_puts_it_back(self):
        html = self.page()
        self.assertGreaterEqual(html.count('class="totab"'), 4)
        self.assertIn('title="Move to…"', html)
        self.assertIn("'#'+pick.dataset.to+' [data-slot$=\"left\"]'", status.LAYOUT_JS)    # Move to… offers every tab with slots (#443)
        for name in ("todo", "context", "status"):
            self.assertIn('data-slot="%s-left"' % name, html)
            self.assertIn('data-slot="%s-right"' % name, html)
        self.assertIn("{v:2,c:c,", status.LAYOUT_JS)                         # a layout saved by the old page is not replayed

    def test_a_tab_carries_a_dot_for_trouble_on_its_own_cards(self):
        self.job(4)
        html = self.page()
        self.assertNotIn('id="attention"', html)
        self.assertIn(["critical", "jobs"], [t[:2] for t in trouble(html)])
        self.assertIn("function sev(c)", status.LAYOUT_JS)                     # worst first, a hidden card still counts
        self.assertIn("sev(c)", status.LAYOUT_JS)                              # and the hidden-cards list shows it
        self.assertIn('<span class="n crit" id="tabn-status"', html)           # the tab says it with one number (#560), not a dot with a word

    def test_checks_sits_in_the_context_tab_under_the_findings(self):
        html = self.page()
        if 'id="tab-questions"' in html:
            self.assertIn('id="checks"', self.section(html, "questions"))
            self.assertNotIn('id="checks"', self.section(html, "status"))

    def test_the_status_tab_has_no_figures_row(self):
        # #595: the hero and the tiles repeated the Overview's sentence and the cards under them; the badge and each card's own trouble stay
        self.job(0)
        html = self.page()
        machinery = self.section(html, "status")
        self.assertEqual([], re.findall(r'<a class="(?:hero|tile) go"', html))
        self.assertNotIn('id="summary"', html)
        self.assertNotIn('class="top"', machinery)
        self.assertNotIn("things need attention</div>", html)
        self.assertIn("if(!a.closest('nav')){e.preventDefault();", status.JS)      # a link to a card still opens it, folded or not

    def test_each_card_is_named_by_its_title(self):
        # #233: Waiting to be filed, Check and Open actions named other things than the cards they open.
        html = self.page()
        self.assertNotIn("<h2>Inboxes</h2>", html)                          # #593
        self.assertNotIn("<h2>Todo</h2>", html)                             # #594
        self.assertIn("<h2>Context</h2>", html)
        self.assertIn('data-tab="todo">Todo<', html)
        for gone in ("Waiting to be filed", "Open actions", '<div class="lbl">Check</div>'):
            self.assertNotIn(gone, html)

    def test_one_pinned_row_and_no_sidebar(self):
        html = self.page()
        self.assertNotIn("<aside", html)                                      # the tabs move, the cards are in view
        self.assertNotIn('class="overall', html)                              # the Status tab's own figures say it
        bar = html[html.index('<header class="bar">'):html.index("</header>")]
        for piece in ('class="mark"', "<h1>", 'id="age"', 'class="tabs" role="tablist"', 'id="rebuild"', 'id="open-settings"',
                      'class="seg theme"'):
            self.assertIn(piece, bar, piece)
        self.assertIn("header.bar{position:sticky;top:0", status.BAR_CSS)
        for t in ("auto", "light", "dark"):                                  # icons, each named
            self.assertRegex(bar, r'<button type="button" data-t="%s" title="[^"]+" aria-label="Theme: [^"]+"><svg' % t)
        self.assertIn('id="open-settings" aria-label="Settings" title="Settings">', bar)   # a name, not a description (#236)
        self.assertRegex(bar, r'<p title="Built \w{3} \d{2} \w{3}, \d{2}:\d{2}">Built <span id="age">just now</span></p>')
        self.assertEqual(["Built "], re.findall(r">(Built[^<]*)<", bar))            # one timestamp shown, the date and time on hover
        dialog = html[html.index('<dialog id="settings"'):html.index("</dialog>", html.index('<dialog id="settings"'))]
        self.assertIn('<div class="hiddencards" id="hidden-cards" hidden></div>', dialog)   # hidden cards are listed in Settings
        self.assertIn("'<p class=\"hint\">Hidden cards</p>", status.LAYOUT_JS)
        self.assertIn("var u=e.target.closest('.unhide')", status.LAYOUT_JS)       # and shown again from there
        self.assertIn("Bring it back from Settings", status.LAYOUT_JS)
        self.assertIn("document.body.dataset.tab=n", status.JS)

    def test_a_failure_marks_the_status_tab(self):
        self.job(0)
        self.assertEqual([], [t for t in trouble(self.page()) if t[1] == "jobs"])
        self.job(4)
        html = self.page()
        self.assertIn(["critical", "jobs"], [t[:2] for t in trouble(html)])      # the dot is drawn on the tab that holds the card (LAYOUT_JS)


class TestContextTab(StatusCase):
    """The Context tab (#482): one view, Findings, and Allowed by you under it. No Show switch, no Parties or Who
    sees what view, no party flag to flip; the zone flags are read in the Guide."""

    def setUp(self):
        super().setUp()
        tools = self.root / "System" / "tools"
        tools.mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / "template" / "System" / "tools" / "garrick_lib.py", tools / "garrick_lib.py")

    def fake_check(self, *findings):
        errors = sum(1 for f in findings if f["severity"] == "error")
        (self.root / "System" / "tools" / "check.py").write_text("import json\nprint(json.dumps(%r))\n" % {
            "errors": errors, "warnings": len(findings) - errors, "findings": list(findings)})

    def test_context_is_one_tab_with_no_view_switch(self):
        html = self.page()
        self.assertEqual(["overview", "todo", "status", "questions", "guide"], re.findall(r'role="tab" data-tab="([a-z]+)"', html))
        for gone in ("cx-switch", "cx-parties", "cx-who", "data-cx-view", "pp-zone", "cxw-pick", "Who sees what", "data-flip"):
            self.assertNotIn(gone, html, gone)
        self.assertIn('data-tab="questions">Context<span class="n warn" id="qp-tab-n" hidden></span></button>', html)

    def test_the_walls_card_and_its_verbs_are_gone(self):
        html = self.page()
        for gone in ("walls-card", "walls-study", "walls-migrate"):
            self.assertNotIn(gone, html, gone)
            for f in (REPO / "extras" / "status").glob("*.py"):
                self.assertNotIn(gone, f.read_text(encoding="utf-8"), (f.name, gone))

    def test_a_wall_finding_has_no_parties_link(self):
        self.fake_check({"check": "walls", "severity": "error", "path": "Zones/Work/Acme Review/Memo.md", "message": "links a file of zone Personal"})
        self.assertNotIn("cxgo", self.page())

    def walls(self, html=None):
        html = html or self.page()
        start = html.index('<section class="setsec" id="walls-settings">')
        return html[start:html.index("</section>", start)]

    def test_the_guide_holds_no_walls_block_and_no_command(self):
        html = self.page()
        guide = html[html.index('id="tab-guide"'):html.index("</section>", html.index('id="tab-guide"'))]
        for gone in ("scaffold.py", "--open", "--walled", "guide-zones", "gd-zones"):
            self.assertNotIn(gone, guide, gone)
        self.assertFalse(hasattr(status, "zone_flags"))
        self.assertNotIn("guide-zones", html)

    def test_settings_lists_every_zone_with_its_state_and_holds_no_code(self):
        walls = self.walls()
        self.assertEqual(["Personal", "Work"], re.findall(r'<li class="launcher-row srow wallrow" data-zone="(\w+)">', walls))
        self.assertEqual(["Walled", "Walled"], re.findall(r'<span class="st \w+">(\w+)</span>', walls))
        self.assertNotIn("<code", walls)
        self.assertNotIn("scaffold.py", walls)

    def test_change_hands_a_request_to_the_assistant_and_runs_nothing_itself(self):
        def tree():
            return {str(p): p.read_bytes() for p in self.root.rglob("*") if p.is_file() and ".git" not in p.parts}
        before = tree()
        html = self.page()
        walls = self.walls(html)
        buttons = re.findall(r'<button class="act sm wchange" type="button" data-request="([^"]*)" data-folder="([^"]*)"', walls)
        self.assertEqual([("Make Personal open", str(self.root)), ("Make Work open", str(self.root))], buttons)
        self.assertNotIn("data-act", walls)                              # no verb of the page's: nothing here writes or runs
        self.assertIn("button[data-request]", html)                      # the existing hand-off, which Process the Inbox uses, takes it
        self.assertEqual(before, tree())                                 # and no file in the workspace changed

    def test_a_zone_that_is_open_says_so_and_offers_to_wall_it(self):
        text = (self.root / "System" / "context.md").read_text(encoding="utf-8")
        write(self.root / "System" / "context.md", text.replace("| Zone | Holds | Party | New parties |\n|---|---|---|---|\n| Work | Client work | | walled |\n| Personal | Everything else | | walled |",
                                                              "| Zone | Holds | Walled |\n|---|---|---|\n| Work | Client work | no |\n| Personal | Everything else | yes |")
              .replace("| Party | What it is | Zone | Tag | Walled | Domains |\n|---|---|---|---|---|---|", "| Party | What it is | Zone | Tag | Domains |\n|---|---|---|---|---|")
              .replace("| yes | acmecorp.example |", "| acmecorp.example |").replace("| yes | birchco.example", "| birchco.example"))
        walls = self.walls()
        self.assertRegex(walls, r'data-zone="Work"><div class="slab"><b>Work</b></div><div class="sctl"><span class="st idle">Open</span>')
        self.assertIn('data-request="Make Work walled"', walls)
        self.assertRegex(walls, r'data-zone="Personal"><div class="slab"><b>Personal</b></div><div class="sctl"><span class="st good">Walled</span>')
        self.assertNotIn("until the update to zone walls is accepted", walls)

    def test_settings_holds_the_walls_rows_and_no_allowed_by_you(self):
        html = status.settings(self.root, (), ("Work", "Personal"))
        self.assertIn('id="walls-settings"', html)
        self.assertNotIn("Allowed by you", html)                                       # it lives on the Context card (#582)
        self.assertNotIn('id="allowed-settings"', html)
        self.assertIn('<a href="#walls-settings" data-setgo="walls-settings">', html)

    def test_the_pending_update_note_is_in_settings(self):
        # the fixture's Zones table has no Walled column: the flags are derived, and Settings says so (#650: read by view_settings.py)
        self.assertIn("These flags are read from your Parties and Zones tables until the update to zone walls is accepted.", status.walls_settings(self.root))


class TestAllowedByYou(StatusCase):
    """Kept by you: the ledger of System/walls-allowed.json, read, shown on the Context card with Remove (#542, #582), and nothing more."""

    FILE = "Zones/Work/Acme Review/Threads/Pricing/Memo.md"

    def setUp(self):
        super().setUp()
        tools = self.root / "System" / "tools"
        tools.mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / "template" / "System" / "tools" / "garrick_lib.py", tools / "garrick_lib.py")
        write(self.root / self.FILE, "# Memo\n")

    def blob(self, rel):
        raw = (self.root / rel).read_bytes()
        return hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest()

    def ledger(self, *entries, version=1, commit=True):
        """The ledger on disk, and by default committed at the workspace root, which is the copy the page lists."""
        write(self.root / "System" / "walls-allowed.json", json.dumps({"version": version, "allowed": list(entries)}))
        if commit:
            if not (self.root / ".git").exists():
                fixtures.git_init(self.root)
            fixtures.commit_all(self.root, "ledger")

    def entry(self, **kw):
        row = {"path": self.FILE, "id": "3f9a1c2b7d", "blob": self.blob(self.FILE), "rule": "wording", "date": "2026-11-13", "by": "terminal"}
        row.update(kw)
        return row

    def section(self, html):
        start = html.index('<div id="kept-by-you">')
        return html[start:html.index("</div>", html.index("</ul></details>", start)) + 6]

    def test_each_allowance_shows_its_file_where_it_sits_a_plain_line_and_remove(self):
        self.ledger(self.entry())
        html = self.page()
        self.assertNotIn("Allowed by you", html)                                       # not in Settings (#582)
        self.assertNotIn('id="allowed-settings"', html)
        dialog = html[html.index('<dialog id="settings"'):html.index("</dialog>", html.index('<dialog id="settings"'))]
        self.assertNotIn("kept-by-you", dialog)
        self.assertGreater(html.index('id="kept-by-you"'), html.index('id="checks"'))     # on the Context card
        box = self.section(html)
        self.assertRegex(box, r'<details class="kept" data-scope="Zones/Work" data-n="1">')        # collapsed: no open attribute
        self.assertNotIn(" open", box[:box.index(">", box.index("<details"))])
        self.assertIn("Kept by you \u00b7 1", box)
        self.assertRegex(box, r'<small class="cxa-where">Work \u00b7 Acme Review \u00b7 Pricing</small><a [^>]*>Memo\.md</a>')   # a link that opens the file
        self.assertIn("Words also found in another zone \u00b7 you kept them on 13 November", box)
        self.assertIn('data-id="3f9a1c2b7d" data-path="%s"' % self.FILE, box)
        self.assertRegex(box, r'data-unallow="1" title="Flag these words again at the next commit\.">Remove</button>')
        self.assertNotIn("no longer allows", box)

    def test_no_row_shows_a_zones_path_the_word_terminal_a_check_kind_or_the_kept_words(self):
        self.ledger(self.entry(), self.entry(rule="link", id="bbbbbbbbbb", by="page"))
        box = self.section(self.page())
        text = re.sub(r"<[^>]+>", " ", box)
        self.assertNotIn("Zones/", text)
        self.assertNotIn("terminal", text.replace("From the command line", ""))
        for said in ("by page", "by terminal", "allowed 2026", "2026-11-13"):
            self.assertNotIn(said, text)
        self.assertNotRegex(text, r"\b(wording|link|name|path|unlabelled|copy) \u00b7")        # a check's kind, as the ledger names it
        self.assertIn("A link to another zone \u00b7 you kept it on 13 November", text)

    def test_the_help_names_both_ways_to_add_one_and_that_editing_ends_it(self):
        self.ledger(self.entry())
        box = self.section(self.page())
        self.assertIn("The words are mine, keep them", box)
        self.assertIn("Editing the file ends it.", box)
        self.assertIn("<code>python3 System/tools/check.py allow</code>", box[box.index('<details class="kdet">'):])   # the command: in Details only
        self.assertNotIn("check.py", box[:box.index('<details class="kdet">')])

    def test_only_a_place_s_own_rows_are_counted_in_its_line(self):
        other = "Zones/Personal/Home/Threads/Solar/Plan.md"
        write(self.root / other, "# Plan\n")
        self.ledger(self.entry(), self.entry(path=other, id="cccccccccc", blob=self.blob(other)),
                    self.entry(path="Zones/Work/Acme Review/Threads/Pricing/Other.md", id="dddddddddd"))
        # the third entry names a file that does not exist: still Work's, and never counted with Personal's
        box = self.section(self.page())
        self.assertIn('data-scope="Zones/Work" data-n="2"', box)
        self.assertIn('data-scope="Zones/Personal" data-n="1"', box)
        self.assertIn("Kept by you \u00b7 2", box)
        self.assertIn("Kept by you \u00b7 1", box)
        self.assertNotIn("Kept by you \u00b7 3", box)
        work = box[box.index('data-scope="Zones/Work"'):box.index('data-scope="Zones/Personal"')]
        self.assertNotIn("Plan.md", work)
        self.assertIn("k.hidden=!(z==='*'||k.dataset.scope===z)", status.CONTEXT_JS)      # the card's Zone menu shows one place's line

    def test_a_kept_file_with_no_zone_shows_under_all_places_only(self):
        loose = "Notes/Loose.md"
        write(self.root / loose, "# Loose\n")
        self.ledger(self.entry(path=loose, id="eeeeeeeeee", blob=self.blob(loose)))
        box = self.section(self.page())
        self.assertIn('data-scope="" data-n="1"', box)                                     # a place of its own, with no scope
        self.assertIn("k.hidden=!(z==='*'||k.dataset.scope===z)", status.CONTEXT_JS)       # so a chosen zone never matches it
        self.assertIn("never under a chosen zone", Path(status.__file__).with_name("questions_panel.py").read_text(encoding="utf-8"))

    def test_only_the_committed_ledger_is_listed(self):
        self.ledger(self.entry(), commit=True)
        self.assertIn('id="kept-by-you"', self.page())
        self.ledger(self.entry(), self.entry(path="Zones/Work/Acme Review/Threads/Pricing/Other.md", id="bbbbbbbbbb"), commit=False)   # on disk only
        box = self.section(self.page())
        self.assertIn("Memo.md", box)
        self.assertNotIn("Other.md", box)                                             # the hook does not honour it, so it is not listed
        fixtures.commit_all(self.root, "more")
        self.assertIn("Other.md", self.section(self.page()))
        (self.root / "System" / "walls-allowed.json").unlink()                      # deleted on disk, still committed: still honoured
        self.assertIn("Memo.md", self.section(self.page()))

    def test_a_ledger_never_committed_or_no_repository_lists_nothing(self):
        self.ledger(self.entry(), commit=False)                                       # no repository at all
        self.assertNotIn('id="kept-by-you"', self.page())
        fixtures.git_init(self.root)
        fixtures.commit_all(self.root, "start")                                       # the ledger is committed here, then deleted and committed again
        (self.root / "System" / "walls-allowed.json").unlink()
        fixtures.commit_all(self.root, "gone")
        self.assertNotIn('id="kept-by-you"', self.page())

    def test_the_section_offers_no_way_to_allow(self):
        self.ledger(self.entry())
        box = self.section(self.page())
        self.assertNotIn("walls-allow", box)
        self.assertEqual(["Remove"], re.findall(r"<button[^>]*>([^<]*)</button>", box))
        self.assertNotIn("walls-allow'", status.questions_mod().CX_JS)
        self.assertNotIn("verb:'walls-allow", status.questions_mod().CX_JS)

    def test_a_file_edited_since_or_gone_says_so(self):
        self.ledger(self.entry(), self.entry(path="Zones/Work/Acme Review/Threads/Pricing/Gone.md", id="aaaaaaaaaa"))
        (self.root / self.FILE).write_text("# Memo\n\nEdited.\n")
        box = self.section(self.page())
        self.assertIn("The file has changed since, so this no longer allows anything.", box)
        self.assertIn("The file is gone.", box)

    def test_nothing_is_shown_without_a_readable_ledger(self):
        self.assertNotIn('id="kept-by-you"', self.page())                                      # none at all: no line
        (self.root / "System" / "walls-allowed.json").write_text("{not json")
        self.assertNotIn('id="kept-by-you"', self.page())
        self.ledger(self.entry(), version=2)                                          # a version this page does not know
        self.assertNotIn('id="kept-by-you"', self.page())
        self.ledger(self.entry(path="../outside.md"), self.entry(path="/etc/hosts"), {"path": self.FILE})
        self.assertNotIn('id="kept-by-you"', self.page())                                      # an entry that does not read is no allowance

    def test_a_names_free_row_and_escaped_text(self):
        self.ledger(self.entry(rule="<b>x</b>", by="<i>me</i>"))
        box = self.section(self.page())
        self.assertNotIn("<b>x</b>", box)
        self.assertNotIn("<i>me</i>", box)

    @unittest.skipUnless(shutil.which("node"), "Node is not installed")
    def test_remove_sends_walls_unallow_and_a_yes_takes_the_row_away(self):
        harness = r"""
        const vm = require("vm");
        const js = process.argv[1];
        const attrs = { "data-path": "Zones/Work/Acme Review/Memo.md", "data-id": "3f9a1c2b7d" };
        const group = { dataset: {}, querySelectorAll: s => [], querySelector: s => null, remove() {} };
        const row = { getAttribute: a => attrs[a], removed: false, remove() { this.removed = true; }, closest: s => s === ".kept" ? group : null };
        const button = { closest: s => s === ".cxa-row" ? row : null };
        const handlers = [];
        const cx = { querySelectorAll: s => s === ".cxa-row" ? [row] : [], addEventListener: (t, f) => handlers.push(f) };
        const sent = [], said = [];
        const window = { webkit: { messageHandlers: { garrick: { postMessage: m => sent.push(m) } } }, GarrickSay: s => said.push(s) };
        const ctx = { JSON, Object, window, GarrickSay: window.GarrickSay, document: { getElementById: id => id === "kept-by-you" ? cx : null } };
        vm.createContext(ctx);
        vm.runInContext(js, ctx);
        handlers.forEach(h => h({ target: { closest: s => s === "[data-unallow]" ? button : null } }));
        const refused = row.removed;
        window.GarrickActed({ verb: "walls-unallow", path: attrs["data-path"], id: attrs["data-id"] }, { ok: false, say: "No." });
        const afterRefusal = row.removed;
        window.GarrickActed({ verb: "walls-unallow", path: attrs["data-path"], id: attrs["data-id"] }, { ok: true });
        process.stdout.write(JSON.stringify({ sent, refused, afterRefusal, removed: row.removed }));
        """
        done = subprocess.run(["node", "-e", harness, status.questions_mod().CX_JS], capture_output=True, text=True, timeout=30)
        self.assertEqual(0, done.returncode, done.stderr)
        got = json.loads(done.stdout)
        self.assertEqual([{"act": {"verb": "walls-unallow", "path": "Zones/Work/Acme Review/Memo.md", "id": "3f9a1c2b7d"}}], got["sent"])
        self.assertFalse(got["refused"])                                               # nothing leaves the page before the answer
        self.assertFalse(got["afterRefusal"])                                          # a refusal keeps the row
        self.assertTrue(got["removed"])


class TestGuide(StatusCase):
    """#133: the Guide tab shows the docs the workspace was installed with,
    and every link on it stays on the page or opens on GitHub."""

    def setUp(self):
        super().setUp()
        spec = importlib.util.spec_from_file_location("garrick_install", REPO / "install.py")
        install = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(install)
        for rel in install.docs_files():                                       # as the installer ships them
            target = self.root / "System" / "garrick-docs" / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((REPO / "docs" / rel).read_bytes())

    def guide(self, html):
        start = html.index('<section class="tab" id="tab-guide"')
        return html[start:html.index("</section>", start)]

    def pages(self, html):
        start = html.index('<script type="text/html" id="guide-src">')
        return html[start:html.index("</script>", start)]

    def test_the_tab_comes_after_status_and_holds_no_cards(self):
        html = self.page()
        self.assertEqual(["overview", "todo", "status", "questions", "guide"], re.findall(r'role="tab" data-tab="([a-z]+)"', html))
        self.assertIn('data-tab="guide">Guide</button>', html)
        guide = self.guide(html)
        self.assertIn('id="tab-guide" hidden', guide)
        for card in ('class="card', "data-slot", 'class="totab"'):           # never a place a card moves to
            self.assertNotIn(card, guide)

    def test_the_pages_wait_as_text_at_the_end_until_the_tab_opens(self):
        html = self.page()
        self.assertEqual('<div class="gd" id="guide"></div>', self.guide(html).split(">", 1)[1])
        start = html.index('<script type="text/html" id="guide-src">')
        self.assertTrue(html.endswith("</script></body></html>"))
        self.assertEqual(html.index("</script>", start) + len("</script></body></html>"), len(html))   # after every script
        self.assertEqual(html.count("<article"), html[start:].count("<article"))
        self.assertIn("if(n==='guide'&&window.GarrickGuide)GarrickGuide.mount()", status.JS)
        self.assertIn("GarrickGuide.reveal(id)", status.JS)                  # a link into it shows its page first
        self.assertIn("garrick-guide-page", status.guide_mod().GUIDE_JS)     # the last page read

    def test_every_page_in_reading_order(self):
        guide = self.pages(self.page())
        pages = sorted(p.relative_to(REPO / "docs").as_posix() for p in (REPO / "docs").rglob("*.md")
                       if not p.relative_to(REPO / "docs").as_posix().startswith(("assets/", "decisions/")))   # decision notes are for those who change Garrick
        ids = re.findall(r'<article class="gd-page" id="([^"]+)"', guide)
        self.assertEqual(sorted(status.guide_mod().page_id(p) for p in pages), sorted(ids))
        self.assertEqual(["Start here", "Understand", "Do", "Extras", "Look up"], re.findall(r'<div class="gd-sec"><h3>([^<]+)</h3>', guide))
        toc = re.findall(r'<li class="gd-it" data-p="guide-([^"]+)"', guide)
        self.assertEqual(["using-the-app", "try-it-safely", "first-steps", "terminal-setup", "first-session", "guided-session",
                          "principles", "concepts", "architecture", "context", "enforced", "read-guard", "machines", "harnesses", "updating",
                          "extras-index"],
                         toc[:16])
        self.assertEqual("commands", toc[toc.index("extras-toolkit") + 1])      # each extras page, then Look up
        self.assertIn('class="gd-q" type="search"', guide)

    def test_tables_code_headings_and_images(self):
        guide = self.pages(self.page())
        enforced = guide[guide.index('id="guide-enforced"'):]
        enforced = enforced[:enforced.index("</article>")]
        self.assertIn('<div class="gd-table"><table><thead><tr><th>Protection</th>', enforced)
        self.assertIn('<h2 id="guide-enforced--the-wall-checks-known-gaps">', enforced)
        self.assertIn('<pre><code class="lang-sh">', guide)
        self.assertRegex(guide, r'<img src="data:image/png;base64,[A-Za-z0-9+/=]{1000,}" alt="The Claude app')
        self.assertEqual([], [s for s in re.findall(r'\ssrc="([^"]*)"', guide) if not s.startswith("data:image/")])

    def test_every_link_stays_on_the_page_or_opens_on_github(self):
        html = self.page()
        guide = self.pages(html)
        ids = set(re.findall(r'\sid="([^"]+)"', html))
        hrefs = [htmllib.unescape(h) for h in re.findall(r'<a href="([^"]*)"', guide)]
        self.assertGreater(len(hrefs), 300)
        for h in hrefs:
            if h.startswith("#"):
                self.assertIn(h[1:], ids, h)
            else:
                self.assertTrue(h.startswith(("https://", "http://", "mailto:")), h)
            self.assertFalse(re.search(r"\.md(#|$)", h) and not h.startswith(status.PROJECT + "/blob/"), h)
        for tag in re.findall(r'<a href="(?:https?|mailto):[^>]*>', guide):
            self.assertIn('target="_blank" rel="noopener"', tag)              # outside, in a browser too
        self.assertIn("#guide-principles--what-the-check-covers", hrefs)       # page to page, with a heading
        self.assertIn("#guide-first-steps", hrefs)                             # page to page

    def test_a_link_into_garrick_opens_the_release_it_runs(self):
        write(self.root / "System" / "garrick-changelog.md", "# Changelog\n\n## [Unreleased]\n\n## [0.29.0] - 2026-10-15\n")
        write(self.root / "System" / "garrick-version.json", json.dumps({"commit": "abc1234", "from": "download"}))
        hrefs = [htmllib.unescape(h) for h in re.findall(r'<a href="([^"]*)"', self.pages(self.page()))]
        self.assertIn(status.PROJECT + "/blob/v0.29.0/template/System/rules.md#autonomy", hrefs)
        self.assertIn(status.PROJECT + "/blob/v0.29.0/extras/hooks/README.md", hrefs)
        self.assertIn(status.PROJECT + "/blob/v0.29.0/docs/architecture/overview.png", hrefs)   # in docs/, but not a page
        write(self.root / "System" / "garrick-version.json", json.dumps({"commit": "abc1234", "from": "clone"}))
        hrefs = [htmllib.unescape(h) for h in re.findall(r'<a href="([^"]*)"', self.pages(self.page()))]
        self.assertIn(status.PROJECT + "/blob/main/template/System/rules.md#autonomy", hrefs)   # a clone follows main

    def test_a_link_the_build_cannot_place_keeps_its_text(self):
        gd = status.guide_mod()
        docs = gd.Docs(self.root / "System" / "garrick-docs", "v1.0.0")
        self.assertEqual("#guide-concepts--wall", docs.resolve("extras/cmux.md", "../concepts.md#wall"))
        self.assertEqual("#guide-extras-cmux--a-sidebar", docs.resolve("extras/index.md", "#a-sidebar".join(("cmux.md", ""))))
        self.assertEqual("#guide-extras-index--x", docs.resolve("extras/index.md", "#x"))
        for bad in ("javascript:alert(1)", "file:///etc/passwd", "obsidian://open?vault=x", "/etc/passwd", "../../../x.md"):
            self.assertIsNone(docs.resolve("concepts.md", bad), bad)
        out = gd.inline("[x](javascript:alert(1)) and ![y](../../../secret.png)", lambda h: docs.resolve("concepts.md", h),
                        lambda s: docs.image("concepts.md", s))
        self.assertEqual("x and y", out)

    def test_no_docs_says_how_to_get_them(self):
        shutil.rmtree(self.root / "System" / "garrick-docs")
        html = self.page()
        guide = self.guide(html)
        self.assertIn("no copy of Garrick&#x27;s docs", guide)
        self.assertIn("Garrick App", guide)
        self.assertNotIn('id="guide-src"', html)


class TestLayout(StatusCase):
    def test_cards_can_move_and_hide(self):
        html = self.page()
        self.assertIn('data-slot="top"', html)
        self.assertGreaterEqual(html.count('class="grip"'), 6)
        self.assertIn('id="reset-view"', html)
        dialog = html[html.index('<dialog id="settings"'):html.index("</dialog>", html.index('<dialog id="settings"'))]
        self.assertIn('id="reset-view"', dialog)                               # Reset view lives in Settings
        self.assertIn("k!=='garrick-launchers'", status.LAYOUT_JS)             # and keeps the launcher choices

    def test_right_column_is_not_right_aligned(self):
        html = self.page()
        self.assertIn('class="slot stack right" data-slot="right"', html)
        self.assertIsNone(re.search(r"(^|[\s,}>])\.r[\s{,:.\[]", status.CSS))  # .r styles table cells only
        self.assertIn("th.r,td.r{text-align:right", status.CSS)

    def test_there_is_no_needs_attention_card(self):
        write(self.root / "Zones" / "Work" / "Inbox" / "Quote.eml", "Subject: quote\n\nhello\n")
        html = self.page()
        self.assertNotIn('id="attention"', html)
        self.assertEqual("waiting-now", [t for t in trouble(html) if "waiting" in t[2]][0][1])  # the list stays, as data (#443); its row is on the Waiting card (#593)


def overview(html):
    start = html.index('id="tab-overview"')
    return html[start:html.index("</section>", start)]


def card_order(section):
    return re.findall(r'<details class="card" id="([a-z]+)"', section)


class TestOpensOnTheWork(StatusCase):
    """#102: the Overview opens on what you were doing and what you owe, not on
    the graph; a thread is urgent for its own next action, never for its age."""

    def actions(self, *lines):
        write(self.root / "Zones" / "Work" / "Todo.md",
              "# Work: open actions\n\n## Inbox\n\n" + "".join("- [ ] %s\n" % l for l in lines) + "\n## Done\n")

    def touched(self, project, thread, day):
        note = self.root / "Zones" / "Work" / project / "Threads" / thread / (thread + ".md")
        note.write_text(thread_note(project, thread, "acme").replace("updated: 2026-03-01", "updated: " + day))

    def rows(self, html, card):
        """One card, whole: from its id to the next card, since the cards hold
        folds of their own."""
        start = html.index('<details class="card" id="%s"' % card)
        after = html.find('<details class="card" id="', start + 1)
        end = html.index("</section>", start) if after < 0 else after
        return html[start:end]

    def row(self, html, name):
        """One live thread's row on the Threads card, by its name."""
        threads = self.rows(html, "threads").split('<details class="parked')[0]
        start = threads.index('data-card="%s' % htmllib.escape('{"n":"%s"' % name, quote=True))
        start = threads.rindex('<div class="thread', 0, start)
        end = threads.find('<div class="thread', start + 1)
        return threads[start:end if end > 0 else len(threads)]

    def test_threads_lead_and_the_graph_sits_behind_explore(self):
        # #143: Recent work, Due and overdue, A thought and Waiting on you are gone.
        self.actions("[[Pricing]]: send the floor 📅 %s" % self.now.date())
        html = self.page()
        tab = overview(html)
        self.assertEqual(["threads", "graph"], card_order(tab))
        self.assertIn('<div class="slot full" data-slot="top"><details class="card calm" id="waiting-now" data-n="0" data-view="Work"', tab)   # #474: the sessions waiting on you first; one line when nothing waits (#595)
        self.assertLess(tab.index('id="waiting-now"'), tab.index('<details class="card" id="threads" open>'))
        self.assertIn('<div class="slot stack left" data-slot="left"></div>', tab)       # the Todo card is gone (#594)
        for gone in ("recent", "due", "thought", "waiting"):
            self.assertNotIn('id="%s"' % gone, html, gone)
        for gone in ("Recent work", "Due and overdue", "<textarea"):
            self.assertNotIn(gone, html, gone)
        self.assertNotRegex(html, r"Waiting on you(?! now)")                        # the old card; #474's is Waiting on you now
        self.assertIn('<details class="card" id="graph">', tab)                    # folded shut: Explore opens it
        self.assertNotIn('class="top"', tab)                                       # the figures stay on Status
        machinery = html[html.index('id="tab-status"'):html.index("</section>", html.index('id="tab-status"'))]
        for cid in ("jobs", "checks", "repos", "wikis"):                           # the machinery stays off the Overview
            self.assertNotIn('id="%s"' % cid, tab, cid)
        self.assertIn('id="repos"', machinery)
        self.assertNotIn('class="top"', machinery)                              # no figures row on Status (#595)

    def test_parked_and_finished_work_stays_out(self):
        note = self.root / "Zones" / "Work" / "Acme Review" / "Threads" / "Pricing" / "Pricing.md"
        note.write_text(thread_note("Acme Review", "Pricing", "acme", status="parked"))
        done = self.root / "Zones" / "Work" / "Birch Entry" / "Threads" / "Market Sizing" / "Market Sizing.md"
        done.write_text(thread_note("Birch Entry", "Market Sizing", "birch", status="done"))
        self.actions("[[Pricing]]: send the floor 📅 2026-03-18")
        threads = self.rows(self.page(), "threads")
        parked = threads[threads.index('<details class="parked'):]
        self.assertIn("Pricing", parked)                                     # in its fold, and quiet there
        self.assertNotIn("send the floor", parked)
        self.assertNotIn("tchip", parked)
        self.assertNotIn(">Market Sizing<", threads)

    def test_age_alone_is_never_a_fault(self):
        self.touched("Acme Review", "Pricing", "2025-01-01")        # well over a year
        html = self.page()
        threads = self.rows(html, "threads")
        self.assertNotIn('class="fresh warning', threads)           # no amber, no red for age
        self.assertNotIn('class="fresh critical', threads)
        self.assertIn('class="fresh age mu"', threads)              # a plain bar, and the figure beside it
        self.assertRegex(threads, r'class="num muted mu" style="text-align:right" title="[^"]*">\d+d<')
        self.assertNotIn("aging", threads)
        self.assertNotIn("stale", threads)
        self.assertNotIn("Over 45 days", html)
        self.assertNotIn("15 to 45 days", html)
        self.assertIn("a figure, not a fault", threads)
        self.assertIn("return'Touched '+ago(o.d)", status.PANEL_JS)       # and the card says it plainly (#620)
        self.assertNotIn("Aging", status.PANEL_JS)
        row = threads[threads.index('data-card="%s' % htmllib.escape('{"n":"Pricing"', quote=True)) - 40:]
        self.assertIn('data-ok="1"', row[:60])                       # not something that needs attention
        self.assertNotIn("n.d>45", status.GRAPH_JS)                  # nor on the graph: its ring is the action's
        self.assertIn("function ring(n){return n.s||!n.lt?null:C['--critical']}", status.GRAPH_JS)

    def chips(self, row):
        """The chips under a row's name, as their words: `todo 2`, `check`."""
        small = re.search(r'<div class="t">.*?</div>', row, re.S).group(0)
        return [htmllib.unescape(t) for t in re.findall(r'<button type="button" class="chip tchip[^"]*"[^>]*>([^<]*)</button>', small)]

    def pop(self, row, kind):
        """The list a row's `todo` (tp) or `check` (cp) chip opens."""
        m = re.search(r'<div class="tpop" id="%s-[0-9a-f]+" hidden>' % kind, row)
        return row[m.start():] if m else ""

    def test_a_thread_with_open_actions_shows_only_its_todo_chip(self):
        # #179's follow-up: the next action no longer sits under the name; the chip carries the count.
        self.actions("[[Pricing]]: send the renewal floor to Dana 📅 2026-03-18",
                     "[[Market Sizing]]: chase the survey #waiting ⏳ 2026-03-19")
        html = self.page()
        for name in ("Pricing", "Market Sizing"):
            row = self.row(html, name)
            self.assertEqual(["todo 1"], self.chips(row), name)
            head = re.search(r'<div class="t">.*?</div>', row, re.S).group(0)
            self.assertEqual(name, re.sub(r"<[^>]+>|todo 1", "", head).strip(), name)     # no text under the name
            self.assertNotIn("tnext", row)
            self.assertNotIn("no next action", row)
        self.assertNotIn("tnext", status.CSS + status.HOME_CSS + status.TVIEW_CSS)

    def test_no_legend_under_the_list_each_chip_and_figure_says_what_it_means(self):
        # #228: the legend under the list is gone; a chip or a figure it explained says so when pointed at.
        self.actions("[[Pricing]]: send the renewal floor to Dana 📅 2026-03-18",
                     "[[Market Sizing]]: chase the survey #waiting ⏳ 2026-03-19")
        html = self.page()
        threads = self.rows(html, "threads")
        self.assertNotIn('class="legend', threads)
        self.assertNotIn("A red <code>todo</code>", threads)
        self.assertNotIn(".legend .lt", status.CSS)
        row = self.row(html, "Pricing")
        todo = re.search(r'<button type="button" class="chip tchip todo late"[^>]*title="([^"]+)"', row).group(1)
        self.assertIn("late: send the renewal floor", htmllib.unescape(todo))
        figure = re.search(r'<span class="num muted mu" style="text-align:right" title="([^"]+)">\d+d<', row).group(1)
        self.assertRegex(figure, r"^\d+ days? since its note moved: a figure, not a fault$")
        self.assertRegex(threads, r'<div class="thread proj".*?<span class="num muted mu" style="text-align:right" '
                                  r'title="\d+ days? since its newest thread moved: a figure, not a fault">')

    def test_the_chip_sits_on_the_names_line_not_under_it(self):
        # #186: at the name's right, so a row with open actions takes one line; text under a name keeps its own.
        self.actions("[[Pricing]]: send the renewal floor to Dana 📅 2026-03-18",
                     "[[Market Sizing]]: chase the survey #waiting ⏳ 2026-03-19")
        html = self.page()
        for name in ("Pricing", "Market Sizing"):
            head = re.search(r'<div class="t">.*?</div>', self.row(html, name), re.S).group(0)
            self.assertRegex(head, r'</a>(?:<span class="live[^>]*></span>)?<span class="tchips"><button type="button" '
                                   r'class="chip tchip todo', name)
            self.assertNotRegex(head, r"<small>[^<]*<button", name)
        css = status.CSS
        self.assertIn(".thread:not(.proj)>.t>.tchips{flex:none", css)          # never squeezed: the name's ellipsis goes first
        self.assertIn(".thread:not(.proj)>.t>a{flex:0 1 auto;min-width:0", css)
        self.assertIn(".thread:not(.proj)>.t>small{flex:0 0 100%", css)        # text under the name stays below it

    def test_two_open_lines_neither_late_show_a_green_todo_2(self):
        later = self.now.date() + dt.timedelta(days=5)
        self.actions("[[Pricing]]: send the renewal floor to Dana 📅 %s" % later, "[[Pricing]]: book the call with Dana")
        pricing = self.row(self.page(), "Pricing")
        self.assertEqual(["todo 2"], self.chips(pricing))
        self.assertIn('class="chip tchip todo ok"', pricing)
        self.assertIn('title="2 open actions, none late. Click to list them">todo 2</button>', pricing)
        self.assertIn('data-ok="1"', pricing[:60])                             # owed, and nothing late: not a fault
        listed = self.pop(pricing, "tp")
        self.assertIn("2 open, none late", listed)
        self.assertEqual(2, listed.count(' data-k="'))
        self.assertEqual(2, listed.count('<button class="tick" type="button"'))    # each with its box, as the Todo tab draws it

    def test_a_late_line_turns_the_chip_red_and_leads_its_list(self):
        self.touched("Acme Review", "Pricing", str(self.now.date()))          # touched today: the red is the line's
        later = self.now.date() + dt.timedelta(days=5)
        self.actions("[[Pricing]]: book the call with Dana 📅 %s" % later, "[[Pricing]]: send the floor 📅 2026-03-01")
        html = self.page()
        threads, pricing = self.rows(html, "threads"), self.row(html, "Pricing")
        self.assertEqual(["todo 2"], self.chips(pricing))
        self.assertIn('class="chip tchip todo late"', pricing)
        self.assertIn('title="1 of 2 open actions late: send the floor, was due Sun 1 Mar. Click to list them"', pricing)
        listed = self.pop(pricing, "tp")
        self.assertIn("2 open · 1 late", listed)
        self.assertLess(listed.index("send the floor"), listed.index("book the call"))       # the late one first
        self.assertIn('<span class="lateby">was due Sun 1 Mar</span>', listed)                 # said in words, not by colour alone
        self.assertIn('data-ok="0"', threads)
        self.assertRegex(threads, r'<span class="cnt muted subn mu">\d+ threads? · 1 late')   # the project's row (#233)
        self.assertRegex(threads, r'<span class="meta mu">\d+ live · <span class="late">1 late</span>')          # and its zone's meta
        for gone in (">overdue</span>", ">chase due</span>", "needing a chase"):
            self.assertNotIn(gone, threads)

    def test_the_row_carries_its_urgency_so_a_park_recounts_in_the_same_words(self):
        self.touched("Acme Review", "Pricing", str(self.now.date()))
        self.actions("[[Pricing]]: send the floor 📅 2026-03-01")
        html = self.page()
        self.assertEqual(1, cards(html)[("Acme Review", "Pricing")]["lt"])          # the card says it, not its age
        self.assertNotIn("lt", cards(html)[("Birch Entry", "Market Sizing")])
        self.assertIn("' · <span class=\"late\">'+a+' late</span>'", status.PARK_JS)    # and PARK_JS recounts in those words
        self.assertIn("' · '+urg+' late'", status.PARK_JS)
        self.assertIn("'.thread:not(.proj) .tchip.todo.late'", status.PARK_JS)    # a red todo, as the build counts
        self.assertNotIn("needing a chase", status.PARK_JS)
        for word in ("aging", "stale", ".fresh.warning", ".fresh.critical"):
            self.assertNotIn(word, status.PARK_JS, word)

    def test_a_chase_date_that_has_come_is_late_too(self):
        self.actions("[[Pricing]]: chase Dana #waiting ⏳ %s" % self.now.date())
        pricing = self.row(self.page(), "Pricing")
        self.assertIn('class="chip tchip todo late"', pricing)
        self.assertIn("chase Dana, to chase since today", pricing)
        self.assertIn('<span class="lateby">to chase since today</span>', self.pop(pricing, "tp"))

    def test_ticking_the_only_line_leaves_the_row_with_no_chip(self):
        self.actions("[[Pricing]]: send the floor 📅 2026-03-01")
        self.assertEqual(["todo 1"], self.chips(self.row(self.page(), "Pricing")))
        write(self.root / "Zones" / "Work" / "Todo.md",
              "# Work: open actions\n\n## Inbox\n\n## Done\n\n- [x] [[Pricing]]: send the floor 📅 2026-03-01 ✅ %s\n" % self.now.date())
        html = self.page()                                              # the rebuild after the tick
        pricing = self.row(html, "Pricing")
        self.assertEqual([], self.chips(pricing))
        self.assertNotIn('class="tpop"', pricing)
        self.assertNotIn("<small>", pricing)                            # its name and its age bar, nothing else
        self.assertIn('data-ok="1"', pricing[:60])
        self.assertIn(">1 thread<", self.rows(html, "threads"))         # and the project's row adds no count for it

    def fake_check(self, *findings):
        tools = self.root / "System" / "tools"
        tools.mkdir(parents=True, exist_ok=True)
        errors = sum(1 for f in findings if f["severity"] == "error")
        (tools / "check.py").write_text("import json\nprint(json.dumps(%r))\n" % {
            "errors": errors, "warnings": len(findings) - errors, "findings": list(findings)})

    def test_a_warning_never_marks_a_row(self):
        self.fake_check({"check": "deliverables", "severity": "warning",
                         "path": "Zones/Work/Acme Review/Threads/Pricing/261019 6.55pm - Deck.pptx",
                         "message": "name does not start with its creation date, `YYMMDD - <name>`"})
        html = self.page()
        pricing = self.row(html, "Pricing")
        self.assertEqual([], self.chips(pricing))
        self.assertIn('data-ok="1"', pricing[:60])
        self.assertNotIn("261019 6.55pm - Deck.pptx", self.rows(html, "checks"))  # no list on the card, and no Findings view (#541)
        self.assertNotIn("261019 6.55pm - Deck.pptx", html)

    def test_an_error_the_page_cannot_explain_marks_no_row(self):
        self.fake_check({"check": "threads", "severity": "error",
                         "path": "Zones/Work/Acme Review/Threads/Pricing/Pricing.md", "message": "a kind no entry knows"})
        self.assertEqual([], self.chips(self.row(self.page(), "Pricing")))

    def test_an_error_finding_shows_check_with_what_is_wrong_and_what_fixes_it(self):
        self.fake_check({"check": "threads", "severity": "error",
                         "path": "Zones/Work/Acme Review/Threads/Pricing/Pricing.md", "message": "no `### Resume here` block"})
        html = self.page()
        pricing = self.row(html, "Pricing")
        self.assertEqual(["check"], self.chips(pricing))
        self.assertIn('class="chip tchip check late"', pricing)
        self.assertIn('data-ok="0"', pricing[:60])
        self.assertNotRegex(self.rows(html, "threads"), r" · \d+ late")      # its chip says it; nothing is late (#233)
        self.assertNotIn("lt", cards(html)[("Acme Review", "Pricing")])
        found = self.pop(pricing, "cp")
        self.assertIn("<b>Pricing.md</b> It has no Resume here block, so nobody can pick it up cold.", found)
        self.assertIn("Wrap it: a wrap writes the block.", found)
        self.assertIn('data-copy="wrap Pricing"', found)                     # no mechanical fix: the request to copy
        self.assertNotIn('"verb": "fix"', htmllib.unescape(found))

    def test_a_wall_finding_is_explained_without_its_material(self):
        self.fake_check({"check": "walls", "severity": "error",
                         "path": "Zones/Work/Acme Review/Threads/Pricing/Pricing.md",
                         "message": "names Birch Entry, but birch is walled and this project does not name it"})
        pricing = self.row(self.page(), "Pricing")
        self.assertEqual(["check"], self.chips(pricing))
        found = self.pop(pricing, "cp")
        self.assertIn("from the far side of a wall", found)
        self.assertIn('data-copy="nurture Pricing"', found)
        for said in ("birch", "Birch", "a wall stands between"):
            self.assertNotIn(said, pricing)

    def test_a_missing_resume_block_keeps_its_count_on_the_project_row(self):
        note = self.root / "Zones" / "Work" / "Acme Review" / "Threads" / "Pricing" / "Pricing.md"
        text = note.read_text(encoding="utf-8")
        note.write_text(re.sub(r"### Resume here.*?(?=\n## |\Z)", "", text, flags=re.S), encoding="utf-8")
        html = self.page()
        self.assertIn("1 thread · 1 without a resume block", self.rows(html, "threads"))
        self.assertNotIn("no resume block</span>", self.row(html, "Pricing"))      # on the row it is the check's error (#179)
        self.assertEqual(0, cards(html)[("Acme Review", "Pricing")]["r"])          # and its card still says so

    def test_by_name_or_recent(self):
        threads = self.rows(self.page(), "threads")
        self.assertIn('<div class="tview" data-tm="updated" data-to="name">', threads)
        self.assertIn('<div class="tmodes torder" role="group" aria-label="Order"><button type="button" data-to="name" class="on" '
                      'aria-pressed="true">By name</button><button type="button" data-to="recent" aria-pressed="false">Recent</button></div>',
                      threads)
        self.assertIn("· by name ·", threads)                         # the line under the card says which
        self.assertIn("garrick-threads-order", status.TVIEW_JS)       # remembered in this window, and Reset view clears it
        self.assertTrue("garrick-threads-order".startswith("garrick-"))

    def test_an_empty_workspace_offers_the_one_request(self):
        shutil.rmtree(self.root / "Zones" / "Work" / "Acme Review")
        shutil.rmtree(self.root / "Zones" / "Work" / "Birch Entry")
        html = self.page()
        tab = overview(html)
        self.assertEqual(["start", "threads", "graph"], card_order(tab))
        start = self.rows(html, "start")
        self.assertIn("help me prepare my next supplier call", start)              # the skill's own request
        self.assertIn("Your next step is that one request", start)               # the user's step, in plain words
        for internal in ("SKILL.md", "System/skills", "Nothing there yet"):       # no internal skill file or procedure (#503)
            self.assertNotIn(internal, start)
        for step in ("scaffold.py party", "git commit", "Shall I add it as a party"):   # the route is not copied here
            self.assertNotIn(step, html, step)

    def test_a_long_name_and_a_long_action_keep_the_rows_whole(self):
        long_thread = "Supply Chain Resilience And Procurement Review Programme"
        write(self.root / "Zones" / "Work" / "Acme Review" / "Threads" / long_thread / (long_thread + ".md"),
              thread_note("Acme Review", long_thread, "acme"))
        self.actions("[[%s]]: %s 📅 2026-03-01" % (long_thread, "chase the quote " * 20))
        html = self.page()
        row = self.row(html, long_thread)
        self.assertIn(">%s</a>" % long_thread, row)                                # whole, never cut
        self.assertIn("chase the quote " * 19, row)
        self.assertIn(".thread .t small{display:block;color:var(--muted);font-size:var(--fs-meta);overflow:hidden;"
                      "text-overflow:ellipsis;white-space:nowrap}", status.CSS)    # one line, cut by the browser
        self.assertIn(".thread .t a{display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}", status.CSS)

    def test_every_control_can_be_reached_from_the_keyboard(self):
        self.actions("[[Pricing]]: send the floor 📅 2026-03-01")
        html = self.page()
        threads = self.rows(html, "threads")
        self.assertIn('<summary class="head">', threads)                           # the fold itself takes the focus
        for button in re.findall(r'<button[^>]*data-to=[^>]*>', threads) + re.findall(r"<button[^>]*>", status.THOUGHT_LEFT):
            self.assertIn('type="button"', button, button)                         # never a submit, always focusable
            self.assertNotIn('tabindex="-1"', button, button)
        self.assertEqual(2, len(re.findall(r'<button[^>]*data-to=', threads)))
        self.assertNotIn("outline:none", status.HOME_CSS)                          # nothing here takes the focus ring away


class TestCheckpointChip(StatusCase):
    """The checkpoint beside a resume point, read from the block's comment line
    and nothing else: a chip saying when the work was recorded, or that the
    block is out of date, and the order Recent gives the Threads card. No
    content of the block reaches the page, and the page gets no button for
    it: confirming a checkpoint is a wrap."""

    def setUp(self):
        super().setUp()
        # Whether a block is out of date is the workspace's own `resume_hash`
        # to answer, so the page reads a note the way the check does.
        tools = self.root / "System" / "tools"
        tools.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO / "template" / "System" / "tools" / "garrick_lib.py", tools / "garrick_lib.py")
        status._LIBS.clear()
        self.addCleanup(status._LIBS.clear)

    def note(self, project="Acme Review", thread="Pricing"):
        return self.root / "Zones" / "Work" / project / "Threads" / thread / (thread + ".md")

    def put(self, project="Acme Review", thread="Pricing", **kw):
        note = self.note(project, thread)
        note.write_text(fixtures.checkpoint(note.read_text(encoding="utf-8"), **kw), encoding="utf-8")
        return note

    def updated(self, project, thread, day):
        note = self.note(project, thread)
        note.write_text(note.read_text(encoding="utf-8").replace("updated: 2026-03-01", "updated: " + day),
                        encoding="utf-8")

    def touched(self, html, name):
        """What Recent on the Threads card sorts a row by: its data-r."""
        card = 'data-card="%s' % htmllib.escape('{"n":"%s"' % name, quote=True)
        threads = html[html.index('<details class="card" id="threads"'):]    # Your work draws the same card data above it
        tag = threads[threads.index(card):]
        return re.search(r' data-r="([^"]*)"', tag[:tag.index(">")]).group(1)

    def test_the_chip_says_when_the_work_was_recorded(self):
        self.put()
        html = self.page()
        self.assertIn(">unwrapped since 14:32</span>", html)
        self.assertIn("Work recorded at 14:32 on 14 March 2026 that no wrap has folded in yet", html)
        self.assertNotIn("this session", html)          # any session may have written it, often one now gone (#280)
        self.assertNotIn("checkpoint out of date", html)

    def test_a_block_a_wrap_left_behind_says_it_is_out_of_date(self):
        self.put(base="0" * 12)
        html = self.page()
        self.assertIn(">checkpoint out of date</span>", html)
        self.assertIn("was written against an older resume point", html)
        self.assertNotIn("unwrapped since", html)

    def test_no_content_of_the_block_reaches_the_page(self):
        self.put()
        html = self.page()
        for held in ("tier-two rate as drafted", "dropping tier three", "row 14", "send Dana the price sheet",
                     "tier-three tab is half filled", "Pricing memo.md", "garrick-checkpoint", "Unconfirmed"):
            self.assertNotIn(held, html, held)

    def test_the_page_offers_no_way_to_write_or_confirm_one(self):
        self.put()
        html = self.page()
        self.assertNotIn('"checkpoint"', html)
        self.assertNotIn("verb: 'checkpoint'", html)
        self.assertNotIn("checkpoint", status.ZONE_VERBS)

    def test_recent_orders_by_the_later_of_updated_and_the_checkpoint(self):
        self.updated("Birch Entry", "Market Sizing", "2026-03-20")
        html = self.page()
        self.assertEqual(("2026-03-01", "2026-03-20"), (self.touched(html, "Pricing"), self.touched(html, "Market Sizing")))
        self.put(at="2026-03-25T14:32:10+01:00")                    # unwrapped work since that wrap
        html = self.page()
        self.assertEqual("2026-03-25", self.touched(html, "Pricing"))
        self.assertEqual("2026-03-25", self.touched(html, "Acme Review"))      # the project's row, its newest thread's

    def test_the_days_figure_stays_the_days_since_the_note_moved(self):
        self.put(at="2026-03-25T14:32:10+01:00")
        row = status.threads(self.root)["Work"]["rows"]
        pricing = next(r for r in row if r["thread"] == "Pricing")
        self.assertEqual(dt.date(2026, 3, 1), pricing["updated"])
        self.assertEqual(dt.date(2026, 3, 25), pricing["touched"])

    def test_a_block_that_cannot_be_read_still_carries_its_time(self):
        note = self.put()
        note.write_text(note.read_text(encoding="utf-8").replace("dropping tier three", "dropping tier two"),
                        encoding="utf-8")
        html = self.page()
        self.assertIn("unwrapped since 14:32", html)        # the comment line is all the page reads
        self.assertNotIn("dropping tier two", html)

    def test_without_the_workspaces_own_library_the_time_still_shows(self):
        self.put(base="0" * 12)
        (self.root / "System" / "tools" / "garrick_lib.py").unlink()
        status._LIBS.clear()
        html = self.page()
        self.assertIn("unwrapped since 14:32", html)        # true either way
        self.assertNotIn("checkpoint out of date", html)    # the second claim would be a guess

    def test_a_thread_with_no_checkpoint_has_no_chip(self):
        html = self.page()
        self.assertNotIn("unwrapped since", html)
        self.assertNotIn("checkpoint out of date", html)
        self.assertIsNone(status.checkpoint_mark(self.note(), self.root))


class TestSelfContained(StatusCase):
    def test_nothing_from_the_network(self):
        # Settings' links to Garrick's GitHub page are the only web addresses,
        # and only as links the reader follows; TestSettings holds them to that.
        html = re.sub(r'<a class="setlink" href="https://github\.com/iamvenuti/garrick/[^"]*"', "<a", self.page())
        html = re.sub(r'<a href="https://github\.com/iamvenuti/garrick/security/advisories/new"', "<a", html)
        self.assertNotIn("http://", html)
        self.assertNotIn("https://", html)
        self.assertNotIn("<script src", html)
        links = re.findall(r"<link[^>]*>", html)
        self.assertEqual(1, len(links))                      # the tab icon, carried in the page
        self.assertIn('rel="icon" type="image/svg+xml" href="data:image/svg+xml,', links[0])
        self.assertNotRegex(html, r"<[^>]+\ssrc=")

    def test_file_links_by_default(self):
        html = self.page()
        self.assertIn("file://", html)
        self.assertNotIn("obsidian://", html)

    def test_a_symlinked_note_is_linked_by_its_place_never_its_target(self):
        """#318: a link names the path in the workspace, so a note that is a
        symlink to a file elsewhere stays one, and Garrick.app refuses it."""
        outside = Path(self._tmp.name).resolve() / "Elsewhere" / "Shared notes.md"
        write(outside, "# Shared notes\n")
        os.symlink(str(outside), str(self.root / "Zones" / "Work" / "Acme Review" / "Threads" / "Pricing" / "Shared notes.md"))
        (self.jobs / "brief.heartbeat.json").write_text(json.dumps({"job": "brief", "finished": stamp(time.time()), "exit": 0}))
        html = self.page()
        node = next(n for n in graph_data(html)["nodes"] if n["n"] == "Shared notes")
        self.assertEqual((self.root / "Zones/Work/Acme Review/Threads/Pricing/Shared notes.md").as_uri(), node["u"])
        self.assertNotIn(outside.as_uri(), html)
        self.assertIn('href="%s"' % (self.jobs / "brief.log").as_uri(), html)   # a job's log, outside the workspace: its own file

    def test_no_link_is_obsidians_whatever_obsidian_has(self):
        """#318: with Obsidian installed and every folder a vault, the page
        still links files, on every card, and reads none of Obsidian's lists."""
        for vault in (self.root, self.root / "Zones" / "Work", self.root / "Wikis"):
            (vault / ".obsidian").mkdir(parents=True, exist_ok=True)
        self.assertFalse(hasattr(status, "obsidian_vaults"))
        html = self.page()
        self.assertNotIn("obsidian://", html)
        self.assertNotIn("Open in Obsidian", html)
        self.assertIn('<span>Open the note</span>', html)

    def test_builds_without_git(self):
        (self.root / ".git").mkdir()
        empty = Path(self._tmp.name) / "no-tools"
        empty.mkdir()
        with mock.patch.dict(os.environ, {"PATH": str(empty)}):
            self.run_main()
        self.assertTrue((self.root / "System" / "generated" / "status.html").is_file())

    def run_main(self, *extra):
        old = os.environ.get("GARRICK_JOBS_DIR")
        os.environ["GARRICK_JOBS_DIR"] = str(self.jobs)
        err = io.StringIO()
        try:
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
                status.main(["--workspace", str(self.root), *extra])
        finally:
            if old is None:
                os.environ.pop("GARRICK_JOBS_DIR", None)
            else:
                os.environ["GARRICK_JOBS_DIR"] = old
        return err.getvalue()

    def test_writes_nothing_but_itself_and_its_flags(self):
        before = set(str(p.relative_to(self.root)) for p in self.root.rglob("*"))
        self.run_main()
        after = set(str(p.relative_to(self.root)) for p in self.root.rglob("*"))
        self.assertEqual({"System/generated", "System/generated/status.html", "System/generated/status.flags.json",
                          "System/generated/status.html.generation",          # the file that numbers the builds, kept beside the page
                          "System/generated/explore.html"},                   # the second page, Explore's own view (S1)
                         after - before)
        self.assertEqual(set(), before - after)
        self.assertEqual([], list(self.jobs.iterdir()))

    def test_warns_when_written_elsewhere_in_the_workspace(self):
        err = self.run_main("--out", str(self.root / "Zones" / "Work" / "status.html"))
        self.assertIn("not in System/generated/", err)

    @unittest.skipUnless(shutil.which("git"), "git is not installed")
    def test_names_the_missing_ignore_line(self):
        from fixtures import git_init
        git_init(self.root)
        write(self.root / ".gitignore", "Zones/\nWikis/\n")
        self.assertIn("does not name System/generated/", self.run_main())
        write(self.root / ".gitignore", "Zones/\nWikis/\nSystem/generated/\n")
        self.assertNotIn("System/generated", self.run_main())


class TestParkedAndCopy(StatusCase):
    def park(self):
        note = self.root / "Zones" / "Work" / "Birch Entry" / "Threads" / "Market Sizing" / "Market Sizing.md"
        note.write_text(thread_note("Birch Entry", "Market Sizing", "birch", status="parked"))

    def test_parked_is_folded_away_and_not_live(self):
        self.park()
        html = self.page()
        self.assertIn('id="parked-work"', html)
        self.assertIn("1 live · 1 parked", html)
        card = cards(html)[("Birch Entry", "Market Sizing")]
        self.assertEqual((1, "Market Sizing"), (card["s"], card["w"]))   # the card offers "wake", not "park"
        self.assertEqual(["Birch Entry", "Market Sizing"], thread_order(html, 'id="parked-work"'))

    def test_cards_carry_the_phrase_to_say(self):
        html = self.page()
        card = cards(html)[("Acme Review", "Pricing")]
        self.assertEqual((0, "Pricing"), (card["s"], card["w"]))          # "open Pricing" and "park Pricing"

    def test_shared_names_are_said_with_their_project(self):
        write(self.root / "Zones" / "Work" / "Birch Entry" / "Threads" / "Pricing" / "Pricing.md",
              thread_note("Birch Entry", "Pricing", "birch"))
        found = cards(self.page())
        self.assertEqual("Acme Review, Pricing", found[("Acme Review", "Pricing")]["w"])
        self.assertEqual("Birch Entry, Pricing", found[("Birch Entry", "Pricing")]["w"])

    def test_a_shared_project_name_is_said_with_its_zone(self):
        for zone in ("Work", "Personal"):
            write(self.root / "Zones" / zone / "House" / "House.md", project_hub(zone, "House", ""))
            write(self.root / "Zones" / zone / "House" / "Threads" / "Kitchen" / "Kitchen.md", thread_note("House", "Kitchen", ""))
        write(self.root / "Zones" / "Personal" / "House" / "Threads" / "Roof" / "Roof.md", thread_note("House", "Roof", ""))
        html = self.page()
        rows = [json.loads(htmllib.unescape(raw)) for raw in re.findall(r'class="thread(?: sub)?"[^>]*data-card="([^"]*)"', html)]
        said = {(c["z"], c["p"], c["n"]): c["w"] for c in rows}
        self.assertEqual("Work, House, Kitchen", said[("Work", "House", "Kitchen")])
        self.assertEqual("Personal, House, Kitchen", said[("Personal", "House", "Kitchen")])
        self.assertEqual("Roof", said[("Personal", "House", "Roof")])        # unique, so said alone
        nodes = {(n["z"], n["n"]): n["w"] for n in graph_data(html)["nodes"] if n["n"] == "Kitchen"}
        self.assertEqual({("Work", "Kitchen"): "Work, House, Kitchen", ("Personal", "Kitchen"): "Personal, House, Kitchen"}, nodes)

    def test_buttons_only_copy(self):
        html = self.page()
        self.assertNotIn("shortcuts://", html)
        self.assertNotIn("<form", html)
        for js in (status.PANEL_JS, status.JS, status.GRAPH_JS):
            self.assertNotIn("fetch(", js)
            self.assertNotIn("XMLHttpRequest", js)
            self.assertNotIn("location.href=", js.replace("location.href=h.n.u", ""))  # double-click opens the note itself


class TestThreadCards(StatusCase):
    def test_rows_carry_a_card_not_buttons(self):
        html = self.page()
        start = html.index('<div class="zones">')
        block = html[start:html.index('<p class="hint gsum', start)]
        self.assertEqual(set(re.findall(r'<button type="button" class="(\w+)"', block)), {"pchev"})   # only the folds of a project's threads
        self.assertEqual(block.count("<button"), block.count('class="pchev"') + block.count('class="act rbtn"'))      # and the button of a project set to one job
        self.assertNotIn("data-tip", block)
        self.assertEqual({("Acme Review", "Pricing"), ("Birch Entry", "Market Sizing")}, set(cards(html)))

    @mock.patch.object(status, "desk_ready", return_value=False)      # the desk's keys depend on cmux; tested with a fake one in test_status_more
    def test_a_card_carries_names_tags_dates_status_and_phrases_only(self, _desk):
        note = self.root / "Zones" / "Work" / "Acme Review" / "Threads" / "Pricing" / "Pricing.md"
        note.write_text(thread_note("Acme Review", "Pricing", "acme", "The renewal floor is a private figure."))
        card = cards(self.page(now=dt.datetime(2026, 3, 11, 9, 0)))[("Acme Review", "Pricing")]
        self.assertEqual({"n", "kl", "z", "p", "t", "d", "s", "w", "h", "u", "r", "rd", "mg", "pa", "oc"}, set(card))
        self.assertEqual(["Work", "Acme Review/Threads/Pricing/Pricing.md"], card["oc"])     # what Open in Claude continues (#180)
        self.assertEqual((1, 10), (card["r"], card["rd"]))                     # a Resume here block, dated 1 March
        self.assertEqual(("Pricing", "thread", "Work", "Acme Review", ["acme"], 10, 0, "Pricing", 0),
                         tuple(card[k] for k in ("n", "kl", "z", "p", "t", "d", "s", "w", "h")))
        self.assertTrue(card["u"].startswith("file://") and card["u"].endswith("/Pricing/Pricing.md"))
        self.assertNotIn("private figure", json.dumps(card))

    def page(self, **kw):
        return status.build(self.root, folder=self.jobs, **dict({"now": self.now}, **kw))

    def test_one_helper_builds_both_sets_of_actions(self):
        # The graph panel and the thread card draw their actions from Panel.acts
        # and their heading from Panel.head; neither builds a button of its own.
        self.assertEqual(1, status.PANEL_JS.count("function acts("))
        for label in (">Open</a>", "Copy “", "'open '", "'wake '", "'park '"):
            self.assertIn(label, status.PANEL_JS)
        for js in (status.JS, status.GRAPH_JS):
            # a row's card as itself, the graph's as a panel, with Preview before the rest (#206)
            self.assertRegex(js, r"Panel\.card\(o(,[01])?(,window\.GarrickNote\?GarrickNote\.button\(notePath\(n\),n\.N\|\|n\.n\):'')?\)")
            self.assertNotIn("data-copy=", js)
            self.assertNotIn('class="act"', js)

    def test_the_card_stays_reachable(self):
        # What a card needs so the pointer can reach it on a scrolled page.
        self.assertIn(".tcard{position:fixed", status.CSS)
        self.assertNotRegex(status.CSS, r"\.tcard\{[^}]*position:absolute")
        self.assertIn("y=b.bottom-1", status.JS)           # overlaps its row by a pixel
        self.assertNotIn("350", status.JS[status.JS.index("A thread's card:"):status.JS.index("window.ThreadRows")])      # no dwell: a click moves the card
        self.assertIn("tc.addEventListener('mouseenter'", status.JS)
        self.assertIn("'focusin'", status.JS)
        self.assertIn("'Escape'", status.JS)
        self.assertIn("document.addEventListener('click'", status.JS)   # copies inside a card work

    def test_threads_sorted_by_name(self):
        acme = self.root / "Zones" / "Work" / "Acme Review" / "Threads"
        write(acme / "Zebra" / "Zebra.md", thread_note("Acme Review", "Zebra").replace("updated: 2026-03-01", "updated: 2026-03-09"))
        write(acme / "alpha" / "alpha.md", thread_note("Acme Review", "alpha").replace("updated: 2026-03-01", "updated: 2026-01-09"))
        write(acme / "beta" / "beta.md", thread_note("Acme Review", "beta", status="parked"))
        write(acme / "Aardvark" / "Aardvark.md", thread_note("Acme Review", "Aardvark", status="parked"))
        html = self.page()
        self.assertEqual(["Acme Review", "alpha", "Pricing", "Zebra", "Birch Entry", "Market Sizing"], thread_order(html))   # projects, then threads, by name
        self.assertEqual(["Acme Review", "Aardvark", "beta"], thread_order(html, 'id="parked-work"'))


class TestProjectRows(StatusCase):
    """Issue #14: threads fold under an expandable row for their project."""

    def test_a_project_row_folds_its_threads(self):
        write(self.root / "Zones" / "Work" / "Cedar Notes" / "Cedar Notes.md", project_hub("Work", "Cedar Notes", "cedar"))
        html = self.page()
        zone = html[html.index('id="zone-work"'):]
        zone = zone[:zone.index("</details>")]
        self.assertIn('<button type="button" class="pchev" data-sub="sub-work-acme-review" aria-expanded="false" title="Show its 1 thread">', zone)
        self.assertIn('<div class="subthreads tsort" id="sub-work-acme-review" hidden><div class="thread sub"', zone)
        self.assertIn('<span class="cnt muted subn mu">1 thread</span>', zone)
        self.assertNotIn('data-sub="sub-work-cedar-notes"', zone)           # a project with no thread notes is a row of its own
        project = [c for c in re.findall(r'class="thread proj"[^>]*data-card="([^"]*)"', zone)]
        self.assertEqual({json.loads(htmllib.unescape(c))["kl"] for c in project}, {"project"})
        self.assertIn("st.get('garrick-fold-'+b.dataset.sub)==='1'", status.JS)   # the fold is remembered


class TestSettings(StatusCase):
    """Settings › About Garrick: the version, and links to Garrick's GitHub page."""

    def dialog(self):
        html = self.page()
        return html[html.index('<dialog id="settings"'):html.index("</dialog>", html.index('<dialog id="settings"'))]

    def stamp(self):
        (self.root / "System" / "tools").mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / "template" / "System" / "tools" / "garrick_lib.py", self.root / "System" / "tools")
        write(self.root / "System" / "garrick-version.json",
              json.dumps({"commit": "abc1234", "date": "2026-10-04", "from": "download"}))
        status._LIBS.clear()

    def hrefs(self, dialog):
        return [htmllib.unescape(h) for h in re.findall(r'href="(https://[^"]*)"', dialog)]

    def test_without_a_stamp_the_version_is_unknown(self):
        self.assertIn(htmllib.escape(status.UNKNOWN), self.dialog())

    def test_the_version_is_the_stamps(self):
        self.stamp()
        self.assertIn("Garrick abc1234 of 4 October 2026, installed from a download.", self.dialog())

    def test_a_band_from_an_older_commit_is_said_beside_the_version(self):
        self.stamp()
        home = self.root.parent / "home"
        band = self.root.parent / "older" / "extras" / "mods" / "garrick-band"
        band.mkdir(parents=True)
        write(band.parent.parent.parent / "VERSION", "commit: 3b61b83\ndate: 2026-09-01\n")
        write(home / ".claude" / "settings.json", json.dumps({"env": {"CLAUDE_CODE_PLUGIN_DIRS": str(band)}}))
        with mock.patch.dict(os.environ, {"HOME": str(home)}):
            dialog = self.dialog()
            self.assertIn("is from 3b61b83 of 2026-09-01; the workspace runs abc1234 of 2026-10-04.", dialog)
            self.assertIn('id="band-stale"', dialog)
            write(band.parent.parent.parent / "VERSION", "commit: abc1234\n")
            self.assertNotIn("band-stale", self.dialog())
            write(band.parent.parent.parent / "VERSION", "commit: $Format:%h$\n")      # a clone: it cannot say
            self.assertNotIn("band-stale", self.dialog())

    def test_the_bug_form_arrives_with_the_version(self):
        self.stamp()
        bug = next(h for h in self.hrefs(self.dialog()) if "/issues/new?template=bug.yml" in h)
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(bug).query)
        form = (REPO / ".github" / "ISSUE_TEMPLATE" / query["template"][0]).read_text(encoding="utf-8")
        self.assertIn("id: garrick\n", form)                  # the field the link fills must still exist
        self.assertTrue(query["garrick"][0].startswith("Garrick abc1234 of 4 October 2026"))

    def test_the_release_number_when_the_changelog_says_it(self):
        self.stamp()
        write(self.root / "System" / "garrick-changelog.md", "# Changelog\n\n## [Unreleased]\n\n## [0.29.0] - 2026-10-15\n")
        dialog = self.dialog()
        self.assertIn('<p class="setver" id="garrick-version">Garrick 0.29.0</p>', dialog)
        self.assertNotIn("abc1234", dialog)                                           # a release number, never a commit

    def test_links_go_only_to_garrick_and_open_outside(self):
        dialog = self.dialog()
        links = self.hrefs(dialog)
        self.assertEqual(3, len(links))
        for h in links:
            self.assertTrue(h.startswith(status.PROJECT + "/"), h)
        for tag in re.findall(r'<a [^>]*href="https://[^>]*>', dialog):
            self.assertIn('target="_blank" rel="noopener"', tag)
        self.assertTrue((REPO / ".github" / "ISSUE_TEMPLATE" / "wall-check.yml").is_file())
        chooser = (REPO / ".github" / "ISSUE_TEMPLATE" / "config.yml").read_text(encoding="utf-8")
        self.assertIn(status.PROJECT + "/discussions/categories/ideas", chooser)   # the same category the chooser names
        self.assertIn(status.PROJECT + "/discussions/new?category=ideas", links)
        self.assertIn(status.PROJECT + "/releases", links)

    def test_about_is_a_version_and_three_links(self):
        self.stamp()
        dialog = self.dialog()
        about = dialog[dialog.index('id="about-settings"'):dialog.index("</section>", dialog.index('id="about-settings"'))]
        self.assertEqual(["Report a bug", "Suggest a change", "Release notes"], re.findall(r'class="setlink"[^>]*><b>([^<]+)</b>', about))
        links = about[about.index('<div class="setlinks">'):]
        links = links[:links.index("</div>")]
        for gone in ("Copy version", "Copy a report", "What&#x27;s new", "Report a wrong refusal", "Report a bypass", "Announcements",
                     "Ask a question", "data-copy"):
            self.assertNotIn(gone, about)
        self.assertNotIn("<small>", links)

    def test_each_explanation_is_behind_a_question_mark(self):
        dialog = self.dialog()
        for key, name in (("launchers", "Opening work"), ("zones", "Look")):
            self.assertIn('<h3>%s<button class="qhelp" type="button" aria-expanded="false" aria-controls="help-%s" '
                          'aria-label="Explain %s"' % (name, key, name), dialog)      # a button, so the keyboard reaches it
        self.assertIn('<h3>About</h3>', dialog)                                       # About has none of its own: the links do (#681)
        for key in ("launchers", "zones", "about"):
            self.assertEqual(1, dialog.count('<p class="hint sethelp" id="help-%s" hidden>' % key), key)   # hidden until asked for
        self.assertNotIn('<p class="hint">', dialog)                                  # no explanation left showing
        self.assertNotIn("<h3>View</h3>", dialog)                                     # the section went; its button stayed
        self.assertIn("q.setAttribute('aria-expanded',String(!p.hidden))", status.JS)
        for key, lede in (("launchers", "Where a project or thread opens when you click it."),
                          ("zones", "Colours and icons, so you can tell zones apart.")):
            self.assertRegex(dialog, r'aria-controls="help-%s"[^>]*>\?</button></h3><p class="setlede">%s' % (key, lede))  # said, not asked for

    def test_explanations_keep_their_words(self):
        dialog = htmllib.unescape(self.dialog())
        for words in ("Tick the apps you want on each card. Default is the app that opens when you click a name.",       # #681's texts
                      "With cmux, the tab of a zone takes the same colour.",
                      "These links open GitHub in your browser. Use made-up names there, never the name of a real client.",
                      "Cards dragged or hidden, folds, the graph's view and the open tab are remembered in this window only."):
            self.assertIn(words, dialog)

    def test_a_bypass_is_reported_privately_and_the_bug_form_says_where(self):
        bug = (REPO / ".github" / "ISSUE_TEMPLATE" / "bug.yml").read_text(encoding="utf-8")
        self.assertIn("way past the wall check", bug)
        self.assertIn("SECURITY.md", bug)
        self.assertIn(status.PROJECT + "/security/advisories/new", (REPO / "SECURITY.md").read_text(encoding="utf-8"))

    def test_the_forms_that_publish_warn_in_their_tooltip(self):
        dialog = self.dialog()
        warn = htmllib.escape("Use invented names (Acme, Birch), never a real client's.")
        for label in ("Report a bug", "Suggest a change"):
            self.assertRegex(dialog, r'<a class="setlink" [^>]*title="%s"><b>%s</b>' % (re.escape(warn), label))
        self.assertEqual(2, dialog.count('title="%s"' % warn))

    def test_reset_view_is_the_last_row_of_look(self):
        dialog = self.dialog()
        look = dialog[dialog.index('id="look-settings"'):dialog.index("</section>", dialog.index('id="look-settings"'))]
        foot = look[look.index('<div class="setpart" id="view-settings">'):]
        button = re.search(r'<button class="act lg" type="button" id="reset-view" title="([^"]*)">Reset view</button>', foot)
        self.assertIsNotNone(button)
        self.assertTrue(htmllib.unescape(button.group(1)).startswith(
            "Cards dragged or hidden, folds, the graph's view and the open tab are remembered in this window only."))
        self.assertNotIn('aria-controls="help-view"', foot)                            # its line says it: no "?" (#681)
        self.assertIn('<div class="hiddencards" id="hidden-cards" hidden></div>', foot)

    def test_the_app_never_opens_it(self):
        """0.96.0, P6e: the page keeps its dialog for a browser; the app opens only its own Settings."""
        swift = app_source.read(REPO / "extras" / "status" / "app")
        self.assertNotIn("StatusSettings.open()", swift)
        self.assertIn("window.StatusSettings=", status.JS)


class TestSettingsLayout(StatusCase):
    """Settings as one column of sections, read in order, with the list of
    them beside it (#205): a link per section, seven sections and no group heading (#682), and the one being read marked."""

    ORDER = [k for k, _ in status.SET_SECTIONS]

    def dialog(self, **kw):
        html = self.page(**kw)
        return html[html.index('<dialog id="settings"'):html.index("</dialog>", html.index('<dialog id="settings"'))]

    def test_one_column_in_the_order_the_list_names(self):
        fixtures.write_fade_stub(self.root)
        dialog = self.dialog()
        nav = dialog[dialog.index('<nav class="setnav" aria-label="Settings sections">'):dialog.index("</nav>")]
        listed = re.findall(r'<a href="#([a-z-]+)" data-setgo="\1">', nav)
        built = re.findall(r'<section class="setsec[^"]*" id="([a-z-]+)"', dialog)
        self.assertEqual(built, listed)                                             # every section, once, in its order
        self.assertEqual([k for k in self.ORDER if k in built], built)
        for must in ("launcher-settings", "notify-settings", "memory-settings", "look-settings", "about-settings"):
            self.assertIn(must, built)
        heads = dict(re.findall(r'<section class="setsec[^"]*" id="([a-z-]+)"[^>]*><h3>([^<]+)<', dialog))
        self.assertEqual(heads, dict(re.findall(r'data-setgo="([a-z-]+)">([^<]+)</a>', nav)))   # named as its heading
        self.assertEqual("Older pages", heads["memory-settings"])
        self.assertEqual(dict(status.SET_SECTIONS), {k: v for k, v in dict(status.SET_SECTIONS).items() if k in heads} | heads)
        self.assertNotIn("setnavh", nav)                                            # no group heading (#682)
        self.assertNotIn("setgrp", dialog)
        main = dialog[dialog.index('<div class="setmain" id="settings-main">'):]
        self.assertLess(main.index('id="notify-settings"'), main.index('id="memory-settings"'))
        self.assertGreater(main.index('id="preview-settings"'), main.index('id="about-settings"'))  # Preview features end About
        self.assertLess(main.index('id="view-settings"'), main.index('id="about-settings"'))      # Reset view ends Look
        self.assertNotIn("setcols", dialog)
        self.assertEqual(len(built) - 1, len(re.findall(r'</h3><p class="setlede">', dialog)))       # each opens with what it is for, About with nothing
        self.assertNotIn('id="catch-settings"', dialog)                            # nor does anything else (#226)
        for lede in re.findall(r'<p class="setlede">(.*?)</p>', dialog):
            self.assertLessEqual(len(re.findall(r"[.;:]\s+[A-Z]", htmllib.unescape(lede))), 1, lede)   # two sentences at most

    def test_a_section_left_out_is_not_listed(self):
        dialog = self.dialog()                                                      # no fade.py here
        self.assertNotIn('id="memory-settings"', dialog)
        self.assertNotIn("#memory-settings", dialog)
        self.assertNotIn("How it keeps older material", dialog)                     # nor its group

    def test_the_list_follows_what_the_host_shows_and_marks_where_the_reader_is(self):
        js = status.JS
        self.assertIn("function snShown(s){return!!s&&!s.hidden&&getComputedStyle(s).display!=='none'}", js)   # .apponly, Menu bar
        self.assertIn("a.parentNode.hidden=!snShown(document.getElementById(a.dataset.setgo))", js)
        self.assertIn("a.setAttribute('aria-current','true')", js)
        self.assertIn("sd.showModal();snHold=null;snSync()", js)                         # checked each time it opens
        self.assertIn("s.focus({preventScroll:true})", js)                               # the keyboard lands on the section
        css = status.SETTINGS_CSS
        self.assertIn("dialog.settings[open]{display:flex;flex-direction:column}", css)
        self.assertIn(".setbody{flex:1 1 auto;min-height:0;display:grid;grid-template-columns:212px minmax(0,1fr)}", css)
        self.assertIn(".setmain{position:relative;overflow:auto", css)
        self.assertIn("max-width:1040px", css)
        self.assertIn("@media (max-width:759px){.setbody{grid-template-columns:minmax(0,1fr)", css)   # a strip on top
        self.assertIn(".setnav a[aria-current]", css)
        self.assertNotIn(".nohost", css)

    @unittest.skipUnless(shutil.which("node"), "Node is not installed")
    def test_the_script_parses(self):
        done = subprocess.run(["node", "-e", "new Function(require('fs').readFileSync(0,'utf8'))"], input=status.JS,
                              capture_output=True, text=True, timeout=30)
        self.assertEqual(0, done.returncode, done.stderr)


class TestNoWaitSettings(StatusCase):
    """While you wait is gone (#529): no Settings section, no flag, and what an
    older workspace left in its files does nothing."""

    def test_no_section_script_or_request(self):
        page = self.page()
        for gone in ('id="wait-settings"', "window.GarrickWait=", "while-you-wait", "wsrc"):
            self.assertNotIn(gone, page)
        self.assertNotIn("While you wait", page)
        self.assertFalse(hasattr(status, "wait_settings"))

    def test_a_leftover_flag_does_nothing(self):
        write(self.root / "System" / "garrick-flags.json", json.dumps({"while-you-wait": True}))
        self.assertNotIn("while-you-wait", status.preview_flags(self.root))
        page = self.page()
        self.assertNotIn("While you wait", page)
        self.assertNotIn('id="wait-settings"', page)

    def test_a_leftover_setting_does_nothing(self):
        write(self.root / "System" / "garrick-settings.json", json.dumps({"while-you-wait": {"on": False, "threshold": 120}}))
        write(self.root / "System" / "garrick-flags.json", json.dumps({"while-you-wait": True}))
        page = self.page()
        self.assertNotIn('id="wait-settings"', page)
        self.assertNotIn("While you wait", page)


class TestNoCatchUpButton(StatusCase):
    """#441: "catch me up" is a prompt, here, in a session or in Ask, and has no button, dialog, menu
    item or Obsidian command of its own."""

    def test_the_page_has_no_dialog_button_or_script(self):
        html = self.page()
        for gone in ('id="catchup"', 'id="open-catchup"', "GarrickCatchUp", "cu-go", "dialog.catchup"):
            self.assertNotIn(gone, html)
        for name in ("catch_lib", "catch_button", "catch_dialog", "CATCH_JS", "CATCH_CSS"):
            self.assertFalse(hasattr(status, name), name)

    def test_the_app_has_no_command_for_it(self):
        swift = app_source.read(REPO / "extras" / "status" / "app")
        self.assertNotRegex(swift, r"(?i)catch.?up")

    def test_the_menu_keeps_process_the_inbox(self):
        menu = json.loads(htmllib.unescape(re.search(r'id="menu-data">(.*?)</script>', self.page(launchers=("claude",)), re.S).group(1)))
        self.assertNotIn("catchup", menu)
        self.assertIn("intake", menu)


class TestAnOldPageSaysSoPlainly(StatusCase):
    """#511: a page built long ago says it is old, with Refresh and the build time under Details."""

    def test_the_banner_is_a_sentence_a_refresh_and_details(self):
        js = status.JS
        self.assertIn("' hours old, so what it shows may have changed. '", js)
        self.assertIn("rb.textContent='Refresh'", js)
        self.assertIn("document.getElementById('rebuild')", js)                  # the page's own rebuild, or its copy of the command
        self.assertIn("sm.textContent='Details'", js)
        self.assertNotIn("Run status.py again to refresh it", js)                # the tool's words moved under Details
        self.assertNotIn("Built '+Math.round(h)+' hours ago", js)


class TestLaunchers(StatusCase):
    """Claude, Codex or cmux: offered for what is installed, chosen in Settings. Claude and Codex have one row each, a new
    session through the app's link (#652, #682)."""

    def app(self, folder, name, bundle=None, schemes=None):
        app = folder / (name + ".app")
        (app / "Contents").mkdir(parents=True)
        if bundle:
            info = {"CFBundleIdentifier": bundle}
            if schemes:                          # the link the app takes, as Claude's and Codex's own are
                info["CFBundleURLTypes"] = [{"CFBundleURLSchemes": list(schemes)}]
            with (app / "Contents" / "Info.plist").open("wb") as f:
                plistlib.dump(info, f)
        return app

    @unittest.skipUnless(sys.platform == "darwin", "the launchers are Mac apps")
    def test_known_by_bundle_id(self):
        apps = Path(self._tmp.name) / "Applications"
        self.app(apps, "ChatGPT", "com.openai.chat")                     # ChatGPT is not Codex
        self.app(apps, "Claude", "com.anthropic.claudefordesktop", ["claude"])
        self.app(apps, "cmux")                                           # no Info.plist: taken at its name
        self.assertEqual(("finder", "cmux", "claude"), status.launchers_installed([apps]))   # Finder: every Mac has it
        self.app(apps, "Codex", "com.openai.codex", ["codex"])
        self.assertEqual(("finder", "cmux", "codex", "claude"), status.launchers_installed([apps]))

    @unittest.skipUnless(sys.platform == "darwin", "the launchers are Mac apps")
    def test_a_launcher_that_cannot_work_is_not_offered(self):
        # Codex opens a new session through its link. An app too old to take it is never offered (#652, #682).
        apps = Path(self._tmp.name) / "Applications"
        self.app(apps, "Codex", "com.openai.codex")                      # installed, no link it takes
        self.assertEqual(("finder",), status.launchers_installed([apps]))
        self.assertEqual({"finder": None, "cmux": status.NOT_INSTALLED, "codex": status.NO_NEW_SESSION % "Codex",
                          "claude": status.NOT_INSTALLED}, status.launcher_state([apps]))
        shutil.rmtree(apps)
        self.app(apps, "Codex", "com.openai.codex", ["codex"])
        self.assertIsNone(status.launcher_state([apps])["codex"])

    def test_a_greyed_row_says_why_it_cannot_work(self):
        # The reason sits on the row, before any click rather than after it.
        dialog = status.launcher_choices(("finder", "claude"), why={"codex": status.NO_NEW_SESSION % "Codex",
                                                                   "cmux": status.NOT_INSTALLED})
        icon = lambda k: '<i class="lico" aria-hidden="true" style="--ic:var(--icon-%s)"></i>' % k
        self.assertIn('id="launch-codex" data-launcher="codex" disabled', dialog)
        self.assertIn('for="launch-codex">%s<span>Codex<small>%s</small>'
                      % (icon("codex"), htmllib.escape(status.NO_NEW_SESSION % "Codex", quote=False)), dialog)
        self.assertIn('id="launch-cmux" data-launcher="cmux" disabled', dialog)
        self.assertIn('for="launch-cmux">%s<span>Open in cmux<small>%s</small>'
                      % (icon("cmux"), status.NOT_INSTALLED), dialog)
        self.assertIn('for="launch-claude">%s<span>Claude<small>%s</small>' % (icon("claude"), status.NEW_SESSION_LINE), dialog)   # what it does
        self.assertIn('for="launch-finder">%s<span>Reveal in Finder</span>' % icon("finder"), dialog)

    def test_each_row_carries_its_card_icon(self):
        dialog = status.launcher_choices(("finder",), why={})
        self.assertIn('for="launch-note"><i class="lico" aria-hidden="true" style="--ic:var(--icon-note)"></i>'
                      '<span>Open the note</span>', dialog)                      # never Obsidian's, installed or not (#318)
        self.assertNotIn("obsidian", dialog.lower())
        self.assertIn('for="launch-preview"><svg class="lico lglass"', dialog)        # Preview's magnifier, as on the card
        glass = re.search(r"var GLASS='(.*?)'\s*\+'(.*?)';", status.NOTE_JS, re.S)
        self.assertIn(glass.group(2), status.GLASS)
        self.assertIn(".lico{display:none}", status.SETTINGS_CSS)                        # a browser, whose cards show words, shows none
        self.assertIn(".appicons .lico{display:inline-block", status.SETTINGS_CSS)
        self.assertNotIn("is now on the clipboard", htmllib.unescape(dialog))            # how each app takes the phrase is in the docs

    def test_the_page_names_what_is_installed(self):
        html = self.page(launchers=("claude", "cmux"))
        self.assertIn('data-launchers="claude,cmux"', html)
        self.assertIn('"f":', htmllib.unescape(html))                   # cards carry their folder
        dialog = html[html.index('<dialog id="settings"'):html.index("</dialog>", html.index('<dialog id="settings"'))]
        self.assertIn('data-launcher="codex" disabled', dialog)          # not installed: shown, greyed
        self.assertNotIn('data-launcher="claude" disabled', dialog)
        self.assertNotIn('"f":', htmllib.unescape(self.page()))          # nothing to open it in, no folder

    def test_only_the_app_opens_anything(self):
        self.assertIn("if(o.f&&host)chosen().forEach", status.PANEL_JS)
        self.assertIn("local('garrick-launchers')", status.PANEL_JS)   # in a browser the choice stays in this viewer
        self.assertIn("var m={launch:", status.JS)
        self.assertIn("if(m.launch==='cmux'){m.cmux=m.folder;m.copy=m.phrase}", status.JS)   # an older app still opens cmux

    def test_a_checkbox_and_a_default_for_each_way_to_open(self):
        dialog = self.page(launchers=("finder", "claude"))
        dialog = dialog[dialog.index('<dialog id="settings"'):dialog.index("</dialog>", dialog.index('<dialog id="settings"'))]
        self.assertEqual(["note", "preview", "finder", "cmux", "codex", "claude"],
                         re.findall(r'data-launcher="([a-z-]+)"', dialog))
        # Explore's Preview (#219) is a box beside them, on by default, and never what a click does
        self.assertEqual(["note", "finder", "cmux", "codex", "claude"],
                         re.findall(r'name="garrick-default" value="([a-z-]+)"', dialog))
        self.assertIn('<div class="launcher-row srow apponly"><div class="slab"><label class="launcher-choice" for="launch-preview">'
                      '<svg class="lico lglass"', dialog)                            # a browser, which never offers it, leaves it out
        self.assertIn("KEYS=['note','preview','finder','cmux','codex','claude']", status.PANEL_JS)
        self.assertEqual(("note", "preview", "finder", "cmux", "codex", "claude"), status.LAUNCH_KEYS)
        self.assertIn('value="cmux" disabled', dialog)                            # not installed: no default either
        self.assertIn('id="close-settings"', dialog[:dialog.index("<h2")])          # the close box, top right
        self.assertNotIn(">Done<", dialog)
        self.assertIn("e.target.closest('.thread:not(.proj) .t>a,.sres .t>a')", status.PANEL_JS)   # a click on a thread, or a match for one, follows the default; a project's name opens its card

    def test_which_assistant_a_cmux_tab_starts(self):
        # #279: under Open in cmux, read from and saved to the desk's own setting, only where cmux can open
        def dialog(**kw):
            html = self.page(**kw)
            return html[html.index('<dialog id="settings"'):html.index("</dialog>", html.index('<dialog id="settings"'))]
        with mock.patch.dict(os.environ):
            os.environ.pop("GARRICK_DESK_CONFIG", None)
            self.assertNotIn('id="desk-agent"', dialog(launchers=("finder", "claude")))     # no cmux, no choice
            shown = dialog(launchers=("cmux",))
            self.assertIn('<option value="claude" selected>Claude Code</option><option value="codex">Codex</option>', shown)
            self.assertLess(shown.index('data-launcher="cmux"'), shown.index('id="desk-agent-row"'))
            self.assertLess(shown.index('id="desk-agent-row"'), shown.index('data-launcher="codex"'))
            write(self.root / "System" / "desk.json", json.dumps({"agent": "codex", "skip": ["archive"]}))
            self.assertIn('<option value="codex" selected>Codex</option>', dialog(launchers=("cmux",)))
            write(self.root / "System" / "desk.json", "{")
            self.assertEqual("claude", status.desk_agent(self.root))                      # as the desk reads a default
        self.assertIn("q['desk-agent']=document.getElementById('desk-agent').value", status.JS)   # saved when Settings closes
        self.assertIn("r.style.display=!c||c.disabled||!c.checked?'none':''", status.JS)    # shown while Open in cmux is on

    def test_settings_open_from_the_cog(self):
        html = self.page()
        brand = html[html.index('<header class="bar">'):html.index("</header>")]
        self.assertIn('id="open-settings"', brand)
        self.assertIn('aria-label="Settings"', brand)


class TestReleaseNotes(StatusCase):
    def test_settings_names_the_release_and_shows_no_notes(self):
        (self.root / "System" / "tools").mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / "template" / "System" / "tools" / "garrick_lib.py", self.root / "System" / "tools")
        write(self.root / "System" / "garrick-changelog.md", "# Changelog\n\n## [Unreleased]\n\n- Something on main.\n\n"
              "## [0.4.0] - 2026-10-05\n\n- **Settings** with a cog.\n")
        write(self.root / "System" / "garrick-version.json", json.dumps({"commit": "abc1234", "from": "clone"}))
        status._LIBS.clear()
        html = self.page()
        dialog = html[html.index('<dialog id="settings"'):html.index("</dialog>", html.index('<dialog id="settings"'))]
        self.assertIn(">Garrick 0.4.0<", dialog)
        for gone in ("What&#x27;s new", "Coming next", "Something on main", 'class="notes"'):
            self.assertNotIn(gone, dialog)


class TestPreviewFeatures(StatusCase):
    """The Todo list, the buttons that act and the menu bar, previews once and on with no flag now;
    the features still in preview stay off unless the workspace switches them on."""

    def todo(self):
        write(self.root / "Zones" / "Work" / "Todo.md",
              "# Work: open actions\n\n## Inbox\n\n- [ ] <action>\n- [ ] [[Pricing]]: Send the revised terms 📅 2000-01-03\n"
              "- [ ] Book the room · [src](https://example.com/mail) 📅 2999-01-01\n\n## Waiting on\n\n"
              "- [ ] [[Market Sizing]]: Numbers from Birch #waiting ⏳ 2999-02-01\n\n## Done\n\n- [x] Old one ✅ 2000-01-01\n")
        write(self.root / "Zones" / "Work" / "Acme Review" / "Threads" / "Pricing" / "Notes.md", "- [ ] Check the clause\n")

    def test_the_previews_left(self):
        html = self.page()
        self.assertEqual(["Time and cost per thread"], re.findall(r'<div class="flagrow" title="[^"]+"><b>([^<]+)</b><span class="chip">off</span>', html))
        self.assertIn("Not released yet. Ask your assistant to switch one on.", html)   # no file or setting is named on the page (#621, #682)
        for broken in ("{not json", json.dumps(["effort"]), json.dumps({"effort": "yes"})):
            write(self.root / "System" / "garrick-flags.json", broken)
            self.assertFalse(status.preview_flags(self.root)["effort"])
        write(self.root / "System" / "garrick-flags.json", json.dumps({"effort": True}))
        self.assertRegex(self.page(), r'Time and cost per thread</b><span class="chip on">on</span>')

    def test_a_released_flag_left_behind_changes_nothing(self):
        self.todo()
        write(self.root / "System" / "garrick-flags.json", json.dumps({"todo-list": False, "page-actions": False, "menu-bar": False}))
        html = self.page()
        for gone in ("Todo list</b>", "Actions</b>", "Menu bar</b>"):
            self.assertNotIn(gone, html)
        self.assertIn('id="todolist"', html)
        self.assertIn('<button class="tick" type="button"', html)
        self.assertIsNotNone(self.menu(html))

    def test_the_todo_list(self):
        self.todo()
        html = self.page()
        self.assertIn('id="todolist"', html)
        self.assertIn('href="#todolist"', html)                                   # in the sidebar too
        card = html[html.index('id="todolist"'):]
        self.assertNotIn("&lt;action&gt;", card)                                  # the template's placeholder
        self.assertNotIn("Old one", card)                                         # ticked
        order = [card.index(t) for t in ("Book the room", "Send the revised terms", "Numbers from Birch", "Check the clause")]
        self.assertEqual(sorted(order), order)                                    # by section, then A-Z by thread
        self.assertIn('<button class="tdate late" type="button" title="Set the date">Due Mon 3 Jan</button>', card)
        self.assertIn("Chase", card)
        for group in ("Inbox", "Waiting on", "In thread notes"):
            self.assertIn('<span class="tname">%s</span>' % group, card)
        self.assertIn("Check the clause", card)                                  # a thread note's own action
        self.assertIn("in the thread note", card)
        self.assertNotIn("example.com", card)                                     # a source link is not followed

    def test_the_todo_list_is_a_tab(self):
        self.todo()
        html = self.page()
        self.assertIn('<button type="button" role="tab" data-tab="todo">Todo', html)
        over, todo = html.index('id="tab-overview"'), html.index('id="tab-todo" hidden')
        self.assertLess(over, html.index('id="graph"'))
        self.assertLess(html.index('id="graph"'), todo)
        self.assertLess(todo, html.index('id="todolist"'))                    # the list sits in its own tab
        self.assertIn("StatusTab(sec.id.slice(4))", status.JS)                  # a link opens the tab its target is in

    def test_add_a_line(self):
        self.todo()
        html = self.page()
        self.assertIn('<button type="button" class="act primary tadd-open" data-zone="Work"', html)
        self.assertIn('<button type="button" class="act primary tadd-open" data-zone="Personal"', html)   # an empty list takes a line too
        dialog = html[html.index('<dialog id="tadd"'):html.index("</dialog>", html.index('<dialog id="tadd"'))]
        work = dialog[dialog.index('<div class="ttree" data-zone="Work"'):]
        self.assertIn('value="-" checked><span>No thread</span>', work)
        self.assertIn('value="Acme Review"', work)                               # a project can be picked
        self.assertIn('value="Acme Review/Pricing"', work)                       # and a thread under it
        self.assertIn('<input type="date" id="tadd-date"', dialog)
        self.assertIn("verb:'todo-add'", status.JS)                               # the app runs page_action.py with it
        self.assertIn("window.TaddOpen=function(z)", status.TADD_JS)
        self.assertNotIn(".nohost", status.CSS)                                   # the app is the one frontend (#654)

    def test_actions(self):
        self.todo()
        html = self.page()
        rows = re.findall(r'<div class="trow[^"]*" data-z="([^"]*)" data-f="([^"]*)" data-k="([^"]*)"', html)
        self.assertTrue(rows)
        self.assertTrue(all(z == "Work" and re.fullmatch(r"[0-9a-f]{16}", k) for z, _, k in rows))     # what a button sends back
        self.assertEqual(len(rows), html.count('<button class="tick" type="button"'))
        self.assertEqual(len(rows), html.count('<button class="tdate'))
        self.assertIn("var q={verb:verb,zone:r.dataset.z,file:r.dataset.f,key:r.dataset.k}", status.TODO_JS)
        for verb in ("'todo-done'", "'todo-undo'", "'todo-date'"):
            self.assertIn(verb, status.TODO_JS)
        card = cards(html)[("Acme Review", "Pricing")]
        self.assertEqual(["Work", "Acme Review/Threads/Pricing/Pricing.md"], card["pa"])     # what Park acts on
        self.assertIn("if(host&&(o.h?o.pp:o.pa)){var v=s?'wake':'park'", status.PANEL_JS)          # only the app parks
        self.assertIn("'<div class=\"phead\"><h4>'+esc(o.N||o.n)+'</h4></div>'", status.PANEL_JS)           # the name alone: the state is a chip on line 1 (#633)
        self.assertIn("function stchip(o)", status.PANEL_JS)
        self.assertNotIn("nohost", status.JS)                                                # no class hides them for a browser (#654)
        self.assertNotIn(".nohost", status.CSS)

    def menu(self, html):
        m = re.search(r'<script type="application/json" id="menu-data">(.*?)</script>', html, re.S)
        return json.loads(m.group(1)) if m else None

    def test_the_menu_bar(self):
        html = self.page()
        self.assertIsNotNone(self.menu(html))
        self.assertIn("host.postMessage({menu:data&&", status.MENU_JS)       # a page with none takes the icon away
        self.assertIn('<div class="setpart menuset apponly" id="menu-settings" hidden>', html)   # a part of Opening work (#682), until the app answers
        self.assertIn("if(!host||!box)return;['menu-settings','askbox-settings','ask-settings'].forEach(function(id){var e=document.getElementById(id);if(e)e.hidden=false});",
                      status.MENU_SETTINGS_JS)
        for control in ('id="menu-show"', 'id="menu-style"', 'id="menu-login"', 'id="menu-hotkey"'):   # the four settings
            self.assertIn(control, html)
        for edge in ("left", "right", "top"):
            self.assertIn('<option value="%s">' % edge, html)
        self.assertIn("'style' in a?'':'none'", status.MENU_SETTINGS_JS)    # an app without the panel never shows the choice
        self.assertNotIn(".nohost", status.SETTINGS_CSS)

    @mock.patch.object(status, "desk_ready", return_value=False)      # the desk's keys depend on cmux; tested with a fake one in test_status_more
    def test_what_the_menu_lists(self, _desk):
        work = self.root / "Zones" / "Work"
        write(work / "Acme Review" / "Threads" / "Renewal" / "Renewal.md", thread_note("Acme Review", "Renewal", "acme", status="parked"))
        write(work / "Solo" / "Solo.md", project_hub("Work", "Solo", "acme"))
        menu = self.menu(self.page())
        self.assertFalse(menu["trouble"])
        zones = {z["z"]: z for z in menu["zones"]}
        self.assertEqual({"Work", "Personal"}, set(zones))
        self.assertEqual([], zones["Personal"]["p"])
        projects = {p["n"]: p for p in zones["Work"]["p"]}
        self.assertEqual(["Acme Review", "Birch Entry", "Solo"], list(projects))           # projects first, by name
        acme = projects["Acme Review"]
        self.assertEqual(["Pricing"], [t["n"] for t in acme["t"]])                          # parked threads stay out
        self.assertEqual({"n", "w", "u", "t"}, set(acme))                             # names and links, no figures
        self.assertIn("Acme%20Review", acme["u"])                                           # the project's own hub
        self.assertEqual("Acme Review", acme["w"])
        self.assertEqual([], projects["Solo"]["t"])                                         # a project that is its own thread
        self.assertEqual("Solo", projects["Solo"]["w"])
        pricing = acme["t"][0]
        self.assertEqual({"n", "w", "u"}, set(pricing))
        self.assertEqual("Pricing", pricing["w"])
        # no note for Claude Code's command-line tool to continue (#682): Claude opens a new session, as Codex does
        self.assertNotIn("oc", projects["Solo"])
        self.assertNotIn("cli", menu)
        self.assertNotIn("cli", self.menu(self.page(cli=True)))
        work_zone = [z for z in self.menu(self.page(launchers=("claude",)))["zones"] if z["z"] == "Work"][0]
        self.assertEqual(str(work / "Acme Review" / "Threads" / "Pricing"), work_zone["p"][0]["t"][0]["f"])   # a folder where an app can open it
        self.assertEqual(str(work / "Acme Review"), work_zone["p"][0]["f"])

    def test_the_menu_offers_the_inbox(self):
        write(self.root / "Zones" / "Work" / "Inbox" / "Quote.eml", "Subject: quote\n\nhello\n")
        write(self.root / "Wikis" / "Meetings" / "raw" / "inbox" / "call.txt", "A: hello\n")
        intake = self.menu(self.page(launchers=("claude",)))["intake"]
        self.assertEqual({"n": "Process the Inbox", "w": "process the inbox", "f": str(self.root), "c": 2,
                          "b": [["Work", 1], ["Meetings", 1]]}, intake)   # the page's own count, and where they wait
        self.assertNotIn("intake", self.menu(self.page()))                    # nothing installed to open it in

    def test_the_menus_script_stands_alone(self):
        # In a script element of its own, an error anywhere else on the page
        # cannot keep the app from hearing what its menu lists.
        html = self.page()
        self.assertIn("<script>%s</script>" % status.MENU_JS, html)
        self.assertEqual(1, html.count(status.MENU_JS))
        if not shutil.which("node"):
            self.skipTest("Node is not installed")
        js = """const vm=require("vm");const [code,data]=JSON.parse(process.argv[1]);const posted=[];
const ctx={JSON,String,setTimeout:()=>0,localStorage:{getItem:()=>null},document:{body:{dataset:{launchers:"claude,cmux"}},
addEventListener:()=>{},getElementById:(id)=>id==="menu-data"?{textContent:data}:null}};
ctx.window={webkit:{messageHandlers:{garrick:{postMessage:(m)=>posted.push(m)}}}};vm.createContext(ctx);vm.runInContext(code,ctx);
process.stdout.write(JSON.stringify(posted));"""
        data = re.search(r'id="menu-data">(.*?)</script>', html, re.S).group(1)
        done = subprocess.run(["node", "-e", js, json.dumps([status.MENU_JS, data])], capture_output=True, text=True, timeout=30)
        self.assertEqual(0, done.returncode, done.stderr)
        menu = json.loads(done.stdout)[0]["menu"]                 # no GarrickPrefs: PANEL_JS's script failed, and still it says
        self.assertEqual(("note", True, ["claude", "cmux"]), (menu["def"], menu["note"], menu["launchers"]))
        self.assertEqual({"Work", "Personal"}, {z["z"] for z in menu["data"]["zones"]})

    def test_the_menu_follows_the_graph_and_settings(self):
        self.assertIn("g('garrick-graph-place')", status.MENU_JS)
        self.assertIn("def:P?P.def():'note'", status.MENU_JS)                                 # what Settings chose, shared or this window's
        self.assertIn("var P=window.GarrickPrefs,on=P?P.launchers():{}", status.MENU_JS)
        self.assertIn("document.addEventListener('change',function(){setTimeout(sync,0)},true)", status.MENU_JS)
        self.assertIn("note:on.note!==false", status.MENU_JS)                                  # the note's link, unless switched off
        self.assertIn("e.stopPropagation();host.postMessage({app:o})", status.MENU_SETTINGS_JS)     # the app's settings do not rebuild the page

    def test_a_project_without_threads_is_its_own_thread(self):
        write(self.root / "Zones" / "Work" / "Solo" / "Solo.md",
              "---\ntitle: Solo\ntype: project\nparty: acme\nstatus: dormant\nupdated: 2026-03-02\n---\n\n# Solo\n")
        write(self.root / "Zones" / "Work" / "Gone" / "Gone.md", "---\ntype: project\nstatus: closed\n---\n")
        T = status.threads(self.root)
        solo = [r for r in T["Work"]["parked"] if r["project"] == "Solo"]
        self.assertEqual(1, len(solo))                                   # dormant reads as parked
        self.assertEqual(("Solo", "Solo/Solo.md"), (solo[0]["thread"], solo[0]["rel"]))
        self.assertFalse([r for r in T["Work"]["rows"] + T["Work"]["parked"] if r["project"] == "Gone"])
        self.assertEqual(["Acme Review", "Birch Entry"], sorted({r["project"] for r in T["Work"]["rows"]}))   # projects with threads list those

    def test_garrick_and_the_workspace_read_lines_alike(self):
        tl = status.todo_lines()
        p = tl.parse("- [ ] [[Acme/Pricing|Pricing]]: Send it #waiting 🔺 ⏳ 2026-10-09")
        self.assertEqual(("Pricing", "Send it", "2026-10-09", True), (p["thread"], p["text"], p["scheduled"], p["waiting"]))


class TestPanels(StatusCase):
    def test_inbox_waiting(self):
        write(self.root / "Zones" / "Work" / "Inbox" / "Quote.eml", "Subject: quote\n\nhello\n")
        html = self.page()
        self.assertIn("1 item waiting in the inboxes", html)
        self.assertNotIn("1 waiting", html)                                 # no tile saying so (#593)

    def inbox_rows(self, html):
        return re.findall(r'<div class="wrow wneed"[^>]*>(?:(?!</div>).)*?in the inboxes.*?</div>', html, re.S)

    def test_every_inbox_empty_says_nothing_about_inboxes(self):
        html = self.page()
        self.assertNotIn('id="inboxes"', html)
        self.assertEqual([], self.inbox_rows(html))
        self.assertNotIn("Process the Inbox", overview(html))
        self.assertNotIn("in the inboxes", html)

    def test_items_in_two_zones_are_one_row_with_process_the_inbox(self):
        write(self.root / "Zones" / "Work" / "Inbox" / "Quote.eml", "Subject: quote\n\nhello\n")
        write(self.root / "Wikis" / "Meetings" / "raw" / "inbox" / "call.txt", "A: hello\n")
        html = self.page()
        self.assertNotIn('id="inboxes"', html)
        rows = self.inbox_rows(html)
        self.assertEqual(1, len(rows))
        row = rows[0]
        self.assertIn("2 items waiting in the inboxes", row)
        self.assertIn('<span class="wwhat">Work, Meetings</span>', row)             # the zones, in the zone column
        self.assertIn('data-request="process the inbox" data-folder="%s"' % self.root, row)
        self.assertIn(">Process the Inbox</button>", row)
        # each place the row names has its own link, secondary to the button (W4)
        self.assertIn('<a class="alt" href="%s">Open the Work inbox</a>' % (self.root / "Zones" / "Work" / "Inbox").as_uri(), row)
        self.assertIn('<a class="alt" href="%s">Open the Meetings inbox</a>' % (self.root / "Wikis" / "Meetings" / "raw" / "inbox").as_uri(), row)
        self.assertIn("<h2>One thing needs you.</h2>", html)                        # the items are one thing in the sentence, counted once (#595)
        self.assertNotIn('id="lead"', html)

    def test_each_zone_named_by_the_inbox_row_has_its_own_link_to_its_own_inbox(self):
        """W4: the row linked the first zone's inbox whatever zones it named, so Personal's link opened Work's."""
        write(self.root / "Zones" / "Work" / "Inbox" / "Quote.eml", "Subject: quote\n\nhello\n")
        write(self.root / "Zones" / "Personal" / "Inbox" / "Receipt.eml", "Subject: receipt\n\nhello\n")
        row = self.inbox_rows(self.page())[0]
        self.assertIn('<span class="wwhat">Personal, Work</span>', row)
        links = re.findall(r'<a class="alt" href="([^"]*)">Open the ([A-Za-z]+) inbox</a>', row)
        self.assertEqual([("Personal", (self.root / "Zones" / "Personal" / "Inbox").as_uri()),
                          ("Work", (self.root / "Zones" / "Work" / "Inbox").as_uri())], [(n, h) for h, n in links])
        self.assertNotIn(">Open the inbox<", row)                                   # no link that could be any one of them

    def test_one_zone_with_items_keeps_its_one_link(self):
        write(self.root / "Zones" / "Personal" / "Inbox" / "Receipt.eml", "Subject: receipt\n\nhello\n")
        row = self.inbox_rows(self.page())[0]
        self.assertIn('<a class="alt" href="%s">Open the inbox</a>' % (self.root / "Zones" / "Personal" / "Inbox").as_uri(), row)

    def test_a_request_button_opens_the_menus_assistant_or_copies(self):
        js = status.JS
        self.assertIn("var q=t.closest('button[data-request]')", js)
        self.assertIn("host.postMessage({launch:a,folder:q.dataset.folder,phrase:p})", js)   # the launch the menu's row makes
        self.assertIn("put(p).then(", js)                                                    # a browser, or no assistant: copied
        self.assertIn("return a.indexOf(d)>=0?d:a[0]||null", js)                             # the default, else the first switched on

    def test_open_actions_skip_the_placeholder_and_done(self):
        write(self.root / "Zones" / "Work" / "Todo.md",
              "# Work\n\n## Inbox\n\n- [ ] <action> · <project or person> · <date>\n- [ ] Send the memo · Acme · 3 March\n\n## Done\n\n- [ ] stray\n")
        html = self.page()
        self.assertIn('Work<span class="n">2</span></button>', html)       # the tab's own count (#594): the memo and the stray line; the placeholder is skipped

    def test_no_check_tool_is_said_plainly(self):
        self.assertIn("check.py", self.page())

    def test_check_runs_when_present(self):
        tools = self.root / "System" / "tools"
        shutil.copytree(REPO / "template" / "System" / "tools", tools, dirs_exist_ok=True)
        html = self.page()
        self.assertIn('id="checks"', html)
        self.assertNotIn("did not run", html)

    def test_the_page_runs_the_quick_check(self):
        tools = self.root / "System" / "tools"
        shutil.copytree(REPO / "template" / "System" / "tools", tools, dirs_exist_ok=True)
        seen = []
        real = status.subprocess.run
        def spy(cmd, *a, **k):
            if any(str(c).endswith("check.py") for c in cmd):
                seen.append(list(cmd))
            return real(cmd, *a, **k)
        with mock.patch.object(status.subprocess, "run", spy):
            self.page()
        self.assertTrue(seen and "--quick" in seen[0])
        (tools / "check.py").write_text("print('{}')\n")                 # an older check.py, without --quick
        seen.clear()
        with mock.patch.object(status.subprocess, "run", spy):
            self.page()
        self.assertTrue(seen and "--quick" not in seen[0])


class TestJobs(StatusCase):
    def heartbeat(self, code=0):
        now = self.now.timestamp()
        (self.jobs / "brief.heartbeat.json").write_text(json.dumps(
            {"job": "brief", "finished": stamp(now - 60), "exit": code, "seconds": 30, "items": 2, "idle_days": 0}))

    def test_no_jobs_no_panel(self):
        self.assertNotIn('id="jobs"', self.page())

    def test_day_that_ended_failed_is_red(self):
        self.heartbeat(0)
        t = (self.now - dt.timedelta(days=2)).replace(hour=12, minute=0, second=0).timestamp()   # one day, whatever the hour
        (self.jobs / "brief.log").write_text(
            "===== %s  brief  exit 0  (30s) =====\n\n===== %s  brief  exit 4  (5s) =====\n\n" % (stamp(t), stamp(t + 600)))
        html = self.page()
        self.assertIn('id="jobs"', html)
        self.assertIn('class="critical" tabindex="0"', html)

    def test_the_strip_has_no_legend(self):
        self.heartbeat(0)
        html = self.page()
        card = html[html.index('id="jobs"'):html.index("</details>", html.index('id="jobs"'))]
        self.assertNotIn('class="legend"', card)                         # each cell's tooltip says its day (#232)
        self.assertNotIn("One cell per day", card)
        self.assertIn("· no run", card)

    def test_day_that_recovered_is_amber(self):
        self.heartbeat(0)
        t = (self.now - dt.timedelta(days=2)).replace(hour=12, minute=0, second=0).timestamp()   # one day, whatever the hour
        (self.jobs / "brief.log").write_text(
            "===== %s  brief  exit 4  (5s) =====\n\n===== %s  brief  exit 0  (30s) =====\n\n===== %s  brief  exit 0  (30s) =====\n\n"
            % (stamp(t), stamp(t + 600), stamp(t + 1200)))
        html = self.page()
        self.assertIn('class="warning" tabindex="0"', html)
        self.assertNotIn('class="critical" tabindex="0"', html)

    def test_failed_last_run_needs_attention(self):
        self.heartbeat(8)
        html = self.page()
        self.assertIn("brief: exit 8: spending cap", html)
        self.assertIn('<h2>Scheduled jobs</h2><span class="meta">1 failed</span>', html)    # a folded card still says it (#231)

    def test_the_caption_is_empty_when_every_job_is_fine(self):
        self.heartbeat(0)
        html = self.page()
        self.assertIn('<h2>Scheduled jobs</h2><span class="meta"></span>', html)
        self.assertNotIn("heartbeats and logs in", html)

    def plists(self, **jobs):
        """A LaunchAgents folder holding one plist per job, each as given."""
        folder = self.jobs.parent / "LaunchAgents"
        folder.mkdir(exist_ok=True)
        for name, extra in jobs.items():
            body = {"Label": "garrick." + name, "ProgramArguments": ["/usr/bin/python3", "/w/System/jobs/job.py", name, "--", "true"]}
            body.update(extra)
            (folder / (name + ".plist")).write_bytes(plistlib.dumps(body))
        return mock.patch.object(status, "launch_agents", lambda: folder)

    def test_schedules_read_monthly_weekly_and_daily(self):
        with self.plists(monthly={"StartCalendarInterval": {"Day": 1, "Hour": 9, "Minute": 0}},
                         weekly={"StartCalendarInterval": [{"Weekday": 1, "Hour": 7}, {"Weekday": 4, "Hour": 7}]},
                         daily={"StartCalendarInterval": {"Hour": 23, "Minute": 30}}):
            got = status.launchd_jobs()
        self.assertEqual(("monthly day 1, 09:00", dt.timedelta(days=32)), (got["monthly"]["schedule"], got["monthly"]["late"]))
        self.assertEqual(("weekly Mon 07:00, Thu 07:00", dt.timedelta(days=8)), (got["weekly"]["schedule"], got["weekly"]["late"]))
        self.assertEqual(("daily 23:30", dt.timedelta(days=2)), (got["daily"]["schedule"], got["daily"]["late"]))

    def test_a_job_not_run_yet_has_a_neutral_row(self):
        self.heartbeat(0)
        with self.plists(brief={"StartCalendarInterval": {"Hour": 7}}, sweep={"StartCalendarInterval": {"Hour": 6, "Minute": 30}}):
            html = self.page()
            J = status.jobs(self.jobs, self.now)
        sweep = next(j for j in J if j["name"] == "sweep")
        self.assertEqual(("none", "not run yet", "daily 06:30", None), (sweep["state"], sweep["status"], sweep["schedule"], sweep["when"]))
        self.assertEqual(["brief", "sweep"], [j["name"] for j in J])                     # beside the jobs that ran, by name
        row = next(r for r in html[html.index('id="jobs"'):].split('<div class="row" ')[1:] if ">sweep</button>" in r)
        self.assertTrue(row.startswith('data-ok="1">' + status.ICON["none"]))         # hollow, and not something that needs attention
        self.assertIn("<small>daily 06:30</small>", row)
        self.assertIn("not run yet", row)
        self.assertNotIn("sweep: not run yet", html)                                      # no line in Needs attention
        self.assertNotIn('title="something failed"', html)                               # and no red dot on the Status tab

    def test_a_job_not_run_yet_shows_without_a_jobs_folder(self):
        with self.plists(sweep={"StartInterval": 900}):
            J = status.jobs(self.jobs.parent / "no-such-folder", self.now)
        self.assertEqual([("sweep", "not run yet", "every 15 min")], [(j["name"], j["status"], j["schedule"]) for j in J])

    def test_a_monthly_job_is_not_late_after_a_week(self):
        (self.jobs / "brief.heartbeat.json").write_text(json.dumps(
            {"job": "brief", "finished": stamp(self.now.timestamp() - 7 * 86400), "exit": 0, "seconds": 30}))
        with self.plists(brief={"StartCalendarInterval": {"Day": 1, "Hour": 9}}):
            html = self.page()
        self.assertIn("monthly day 1, 09:00", html)
        self.assertNotIn("late: last ran", html)

    def ledger(self, *entries):
        with (self.jobs / "ledger.jsonl").open("w", encoding="utf-8") as f:
            for e in entries:
                f.write(json.dumps(dict({"ts": self.now.timestamp() - 600}, **e)) + "\n")

    def attention(self, html):
        return attention_text(html)

    def test_one_attention_line_per_capped_job(self):
        refused = {"job": "brief", "refused": True}
        self.ledger(refused, refused, refused, {"job": "digest", "refused": True}, {"job": "digest", "cost_usd": 0.2, "exit": 0})
        with self.plists():
            block = self.attention(self.page())
        self.assertEqual(1, block.count("The spending cap stopped brief"))
        self.assertIn("The spending cap stopped brief 3 times in 24 hours<", block)
        self.assertIn("The spending cap stopped digest<", block)

    def test_asks_own_cap_is_named_in_needs_attention(self):
        """#294: Ask at its own cap said "The spending cap stopped ask", even
        when the cap it reached was its requests an hour."""
        hour = {"job": "ask", "refused": "61 calls in the last hour, the cap is 60"}
        self.ledger(hour, hour, {"job": "ask", "refused": "$20.10 spent in the last 24 hours, the cap is $20"},
                    {"job": "ask", "refused": "300 calls in the last 24 hours, the cap is 300"},
                    {"job": "ask", "refused": "the cap GARRICK_CAP_ASK_HOUR is set below zero (-1); set it to 0 to remove it"},
                    {"job": "ask", "refused": True}, {"job": "brief", "refused": True},
                    {"job": "ask", "cost_usd": 0.2, "exit": 0})
        with self.plists():
            block = self.attention(self.page()).replace("&#x27;", "'")
        self.assertNotIn("The spending cap stopped ask", block)
        self.assertIn("Ask's limit on requests an hour stopped it 3 times in 24 hours<", block)
        self.assertIn("Ask's limit on spending a day stopped it<", block)
        self.assertIn("Ask's limit on requests a day stopped it<", block)
        self.assertIn("One of Ask's limits stopped it<", block)                 # a line from before reasons were written
        self.assertIn("The spending cap stopped brief<", block)                 # the jobs' line as it was

    def test_caps_come_from_the_plist_of_the_job_that_calls(self):
        self.ledger({"job": "brief", "cost_usd": 0.5, "exit": 0})
        args = ["/usr/bin/python3", "/w/System/jobs/job.py", "brief", "--agent", "--", "python3", "brief.py"]
        env = {"PATH": "/usr/bin", "GARRICK_CAP_CALLS_DAY": "10", "GARRICK_CAP_COST_DAY": "0"}
        with self.plists(brief={"ProgramArguments": args, "EnvironmentVariables": env, "StartCalendarInterval": {"Hour": 6}},
                         status={"StartCalendarInterval": {"Hour": 23}}), \
                mock.patch.dict(os.environ, {"GARRICK_CAP_CALLS_DAY": "99"}):
            html = self.page()
        self.assertIn(">1 / 10<", html)
        self.assertIn(">1 / 12<", html)                      # a cap the plist leaves out is agent.py's default
        self.assertIn(">$0.50, no cap<", html)               # 0 removes a cap
        self.assertIn('<div class="m" data-tip="Caps from the launchd plist of brief.">', html)   # in the meters' tooltip (#232)
        self.assertNotIn('<p class="hint">Caps from', html)

    def test_without_a_plist_the_caps_say_where_they_come_from(self):
        self.ledger({"job": "brief", "cost_usd": 0.5, "exit": 0})
        with self.plists(), mock.patch.dict(os.environ, {"GARRICK_CAP_CALLS_DAY": "0"}):
            html = self.page()
        self.assertIn(">1, no cap<", html)
        self.assertIn('data-tip="Caps from the GARRICK_CAP_* settings the page was built with', html)

    def card(self, html):
        start = html.index('id="jobs"')
        return html[start:html.index("</details>", start)]

    def test_the_line_a_plist_gives_shows_under_the_name(self):
        self.heartbeat(0)
        with self.plists(brief={"StartCalendarInterval": {"Hour": 7}, "EnvironmentVariables": {"GARRICK_ABOUT": "Writes the Acme brief."}},
                         sweep={"StartCalendarInterval": {"Hour": 6}}):
            card = self.card(self.page())
        self.assertIn('aria-controls="jp-0">brief</button><small class="about" data-tip="Writes the Acme brief.">Writes the Acme brief.</small>'
                      '<small>daily 07:00</small>', card)
        self.assertIn('aria-controls="jp-1">sweep</button><small>daily 06:00</small>', card)    # none given: nothing guessed

    def test_garricks_jobs_and_the_users_are_two_groups(self):
        self.assertEqual((True, True, True, False, False, False),
                         tuple(status.garrick_job(l) for l in ("garrick.gr-todo-sweep", "garrick.todo-sweep", "gr-backup",
                                                               "com.acme.digest", "", None)))
        # No plist, no label: Garrick's only by the prefix of its name (#275).
        self.assertEqual((True, False, False), (status.garrick_job(None, "gr-nightly"), status.garrick_job(None, "nurture"),
                                                status.garrick_job("com.acme.gr-x", "gr-x")))
        with self.plists(brief={"StartCalendarInterval": {"Hour": 7}},
                         digest={"Label": "com.acme.digest", "StartCalendarInterval": {"Hour": 8}}):
            J = {j["name"]: j for j in status.jobs(self.jobs, self.now)}
            card = self.card(self.page())
        self.assertEqual(("garrick.brief", True, "com.acme.digest", False),
                         (J["brief"]["label"], J["brief"]["garrick"], J["digest"]["label"], J["digest"]["garrick"]))
        ours, yours = card.index("<h3>Garrick's</h3>"), card.index("<h3>Yours</h3>")
        self.assertTrue(ours < card.index(">brief</button>") < yours < card.index(">digest</button>"))

    def test_a_heartbeat_without_a_plist_was_started_by_a_session(self):
        self.heartbeat(0)
        with self.plists(sweep={"StartCalendarInterval": {"Hour": 6}}):
            J = {j["name"]: j for j in status.jobs(self.jobs, self.now)}
            card = self.card(self.page())
        self.assertEqual(("started by a session", None, False, "good"),
                         (J["brief"]["schedule"], J["brief"]["label"], J["brief"]["garrick"], J["brief"]["state"]))
        self.assertNotIn("schedule not found", card)
        self.assertTrue(card.index("<h3>Yours</h3>") < card.index(">brief</button>"))
        panel = card[card.index('id="jp-0"'):card.index('id="jp-1"')]
        self.assertNotIn("<dt>Label</dt>", panel)                  # no plist: no label, and no word on the assistant
        self.assertNotIn("<dt>Assistant</dt>", panel)

    def test_the_name_opens_a_panel_not_the_log(self):
        t = self.now - dt.timedelta(hours=2)
        (self.jobs / "brief.heartbeat.json").write_text(json.dumps({"job": "brief", "finished": stamp(t.timestamp()), "exit": 0}))
        (self.jobs / "brief.log").write_text("".join("line %d\n" % n for n in range(40))
                                            + "===== %s  brief  exit 0  (30s) =====\n" % stamp(t.timestamp()))
        args = ["/usr/bin/python3", "/w/System/jobs/job.py", "brief", "--agent", "--", "true"]
        with self.plists(brief={"ProgramArguments": args, "StartCalendarInterval": {"Hour": 7},
                                "EnvironmentVariables": {"GARRICK_ABOUT": "Writes the Acme brief."}}):
            card = self.card(self.page())
        log = (self.jobs / "brief.log").as_uri()
        self.assertIn('<button type="button" class="jname" aria-expanded="false" aria-controls="jp-0">brief</button>', card)
        self.assertNotIn('<a href="%s">brief</a>' % log, card)                    # never the log through file://
        panel = card[card.index('<div class="jpanel" id="jp-0" data-ok="1" hidden>'):]
        self.assertIn("<p>Writes the Acme brief.</p>", panel)
        self.assertIn("<dt>Schedule</dt><dd>daily 07:00</dd><dt>Label</dt><dd>garrick.brief</dd><dt>Assistant</dt><dd>calls it</dd>", panel)
        self.assertIn("<li>%s · ok</li>" % t.strftime("%a %d %b %H:%M"), panel)
        self.assertIn("<pre>line 11\n", panel)                                       # the last 30 lines of the log
        self.assertNotIn("line 10\n", panel)
        self.assertIn('<a class="act" href="%s">Open log</a>' % log, panel)
        self.assertIn("button.jname", status.JOBS_JS)

    def test_the_log_tail_is_cut_and_starts_on_a_whole_line(self):
        log = self.jobs / "brief.log"
        log.write_text("x" * 70000 + "\nshort\n" + "y" * 400 + "\n")
        self.assertEqual(["short", "y" * 300], status.log_tail(log))            # the part line the read began in is dropped
        log.write_text("first\nsecond\n")
        self.assertEqual(["first", "second"], status.log_tail(log))             # read from the start: nothing dropped

    def test_an_about_that_is_not_text_is_not_shown(self):
        with self.plists(brief={"StartCalendarInterval": {"Hour": 7}, "EnvironmentVariables": {"GARRICK_ABOUT": 7}}):
            self.assertEqual("", status.launchd_jobs()["brief"]["about"])

    def test_every_shipped_plist_says_what_its_job_does(self):
        every = sorted(REPO.joinpath("extras").rglob("*.plist"))
        # 0.95.0 (R4, #848): remote access's start-up item, which Garrick.app carries and registers, is a plist too. It is the service's, not
        # a scheduled job's, and runs no job: test_remote_app_agent holds it. The jobs are the rest.
        agent = REPO / "extras" / "remote" / "agent" / "garrick.remote.plist"
        self.assertIn(agent, every)
        shipped = [p for p in every if p != agent]
        self.assertEqual(7, len(shipped))                       # the evening status build is the nightly's last step (#276)
        for plist in shipped:
            with self.subTest(plist.name):
                p = plistlib.loads(plist.read_bytes())
                self.assertTrue(status.garrick_job(p["Label"]))
                self.assertTrue(p["EnvironmentVariables"].get("GARRICK_ABOUT", "").strip())
    def test_the_page_knows_the_renames_the_jobs_extra_makes(self):
        agent = importlib.util.module_from_spec(spec := importlib.util.spec_from_file_location(
            "garrick_agent_names", REPO / "extras" / "jobs" / "agent.py"))
        spec.loader.exec_module(agent)
        self.assertEqual((agent.RENAMED, agent.RETIRED, agent.GARRICK_PREFIX),
                         (status.RENAMED_JOBS, status.RETIRED_JOBS, status.GARRICK_PREFIX))

    def old_runs(self, name, days=(2, 1)):
        """A job's heartbeat and log under `name`, from runs `days` ago."""
        runs = [(self.now - dt.timedelta(days=d)).replace(hour=5, minute=15, second=0, microsecond=0) for d in days]
        (self.jobs / (name + ".log")).write_text("".join("===== %s  %s  exit 0  (40s) =====\n\n" % (stamp(t.timestamp()), name)
                                                         for t in runs))
        (self.jobs / (name + ".heartbeat.json")).write_text(json.dumps(
            {"job": name, "finished": stamp(runs[-1].timestamp()), "exit": 0, "ok": True}))
        return runs

    def test_a_renamed_job_is_one_row_with_its_history(self):
        """#275: before the rename the old plist's row is as it was; after it,
        one row under the new name, with the runs from before."""
        runs = self.old_runs("nurture")
        self.old_runs("status", days=(1,))
        old = {"ProgramArguments": ["/usr/bin/python3", "/w/System/jobs/job.py", "nurture", "--", "true"],
               "Label": "garrick.nurture", "StartCalendarInterval": {"Hour": 5, "Minute": 15}}
        stat = {"ProgramArguments": ["/usr/bin/python3", "/w/System/jobs/job.py", "status", "--", "true"],
                "Label": "garrick.status", "StartCalendarInterval": {"Hour": 23, "Minute": 30}}
        with self.plists(nurture=old, status=stat):
            J = {j["name"]: j for j in status.jobs(self.jobs, self.now)}
        self.assertEqual(["nurture", "status"], sorted(J))                     # nothing renamed yet: as it was
        self.assertTrue(J["nurture"]["garrick"])
        new = {"ProgramArguments": ["/usr/bin/python3", "/w/System/jobs/job.py", "gr-nightly", "--", "true"],
               "StartCalendarInterval": {"Hour": 5, "Minute": 15}}
        agents = self.jobs.parent / "LaunchAgents"
        with self.plists(**{"gr-nightly": new}):                                 # a gr-nightly not renamed from nurture
            J = {j["name"]: j for j in status.jobs(self.jobs, self.now)}
        (agents / "gr-nightly.plist").unlink()
        self.assertEqual(["gr-nightly", "nurture", "status"], sorted(J))        # nothing of nurture's is read as its
        self.assertEqual([], J["gr-nightly"]["runs"])
        (agents / "nurture.plist").unlink()                                      # renamed as update.py says,
        (agents / "status.plist").unlink()                                       # and the evening build unloaded
        new["EnvironmentVariables"] = {"GARRICK_RENAMED_FROM": "nurture"}
        with self.plists(**{"gr-nightly": new}):                                 # renamed, not run yet
            J = {j["name"]: j for j in status.jobs(self.jobs, self.now)}
            card = self.card(self.page())
        self.assertEqual(["gr-nightly"], list(J))                                # no row for nurture, nor for status
        row = J["gr-nightly"]
        self.assertEqual(("good", True, "garrick.gr-nightly"), (row["state"], row["garrick"], row["label"]))
        self.assertEqual(runs, [r[0] for r in row["runs"]])                      # the strip keeps its days
        self.assertEqual(self.jobs / "nurture.log", row["log"])
        self.assertNotIn(">nurture</button>", card)
        self.assertNotIn(">status</button>", card)
        t = self.now - dt.timedelta(hours=3)                                     # its first run under the new name
        (self.jobs / "gr-nightly.log").write_text("===== %s  gr-nightly  exit 1  (50s) =====\n\n" % stamp(t.timestamp()))
        (self.jobs / "gr-nightly.heartbeat.json").write_text(json.dumps(
            {"job": "gr-nightly", "finished": stamp(t.timestamp()), "exit": 1, "ok": False,
             "reason": "exited 1 after 50s; effort (exit 1) failed", "renamed_from": "nurture",
             "renamed_at": t.timestamp() - 60,
             "steps": [{"step": "nurture", "exit": 0}, {"step": "effort", "exit": 1},
                       {"step": "nightly.local", "exit": 0, "skipped": "none"}, {"step": "status", "exit": 0}]}))
        with self.plists(**{"gr-nightly": new}):
            J = {j["name"]: j for j in status.jobs(self.jobs, self.now)}
            card = self.card(self.page())
        row = J["gr-nightly"]
        self.assertEqual(["gr-nightly"], list(J))
        self.assertEqual(("critical", "exit 1: exited 1 after 50s; effort (exit 1) failed"), (row["state"], row["status"]))
        self.assertEqual(3, len(row["runs"]))
        self.assertEqual(self.jobs / "gr-nightly.log", row["log"])
        self.assertIn("<h4>Steps, last run</h4><ul><li>nurture · ok</li><li>effort · exit 1</li>"
                      "<li>nightly.local · skipped: none</li><li>status · ok</li></ul>", card)

    def test_the_nightly_building_the_page_shows_a_step_that_failed_tonight(self):
        """#276: the page is the nightly's last step, built before its
        heartbeat, so a run under way says what failed from its steps so far."""
        self.old_runs("gr-nightly", days=(1,))
        (self.jobs / "gr-nightly.steps.json").write_text(json.dumps(
            [{"step": "nurture", "exit": 0}, {"step": "effort", "exit": 0}, {"step": "nightly.local", "exit": 2}]))
        new = {"ProgramArguments": ["/usr/bin/python3", "/w/System/jobs/job.py", "gr-nightly", "--", "true"],
               "StartCalendarInterval": {"Hour": 5, "Minute": 15}}
        with self.plists(**{"gr-nightly": new}):
            self.assertEqual("good", status.jobs(self.jobs, self.now)[0]["state"])         # not running: last night's
            with mock.patch.object(status, "lock_held", lambda lock, now: lock.name == "gr-nightly.lock"):
                row = status.jobs(self.jobs, self.now)[0]
                html = self.page()
        self.assertEqual(("critical", "nightly.local (exit 2) failed in the run under way"), (row["state"], row["status"]))
        self.assertIn("gr-nightly: nightly.local (exit 2) failed in the run under way", self.attention(html))

    def test_an_agent_job_that_exited_0_with_a_refusal_shows_look_not_fine(self):
        """#567: exit 0 and a reason in the heartbeat: a warning, with the reason as its words."""
        (self.jobs / "gr-todo-sweep.heartbeat.json").write_text(json.dumps({
            "job": "gr-todo-sweep", "finished": self.now.strftime("%Y-%m-%d %H:%M:%S"), "exit": 0, "ok": True, "quiet": False,
            "agent": True, "reason": "the assistant was refused Bash", "title": "Sweep", "seconds": 5}))
        (self.jobs / "gr-clean.heartbeat.json").write_text(json.dumps({
            "job": "gr-clean", "finished": self.now.strftime("%Y-%m-%d %H:%M:%S"), "exit": 0, "ok": True, "quiet": False,
            "agent": True, "reason": None, "title": "Clean", "seconds": 5}))
        rows = {j["name"]: (j["state"], j["status"]) for j in status.jobs(self.jobs, self.now)}
        self.assertEqual(("warning", "the assistant was refused Bash"), rows["gr-todo-sweep"])
        self.assertEqual(("good", "ok"), rows["gr-clean"])

    def test_a_calls_cost_cell_is_never_0_when_the_cost_is_not_known(self):
        """#566: no cost recorded reads `unknown`; an estimate carries a tilde; a known cost is as it was."""
        self.ledger({"job": "gr-nightly", "exit": 124, "cost_usd": None}, {"job": "digest", "exit": 124, "cost_usd": 1.5, "estimated": True},
                    {"job": "brief", "exit": 0, "cost_usd": 0.5}, {"job": "mixed", "exit": 0, "cost_usd": 0.5}, {"job": "mixed", "exit": 124})
        with self.plists():
            L = status.ledger(status.load_agent(self.root), self.jobs, self.now)
        self.assertEqual({"gr-nightly": "unknown", "digest": "~$1.50", "brief": "$0.50", "mixed": "$0.50 + 1 unknown"},
                         {k: status.call_cost(v) for k, v in L["by"].items()})
        with self.plists():
            html = self.page()
        self.assertIn('<td class="r">unknown</td>', html)
        self.assertIn('<td class="r">~$1.50</td>', html)

    def test_a_renamed_jobs_calls_count_under_its_new_name(self):
        self.ledger({"job": "todo-sweep", "cost_usd": 0.5, "exit": 0}, {"job": "gr-todo-sweep", "cost_usd": 0.25, "exit": 0})
        sweep = {"ProgramArguments": ["/usr/bin/python3", "/w/System/jobs/job.py", "gr-todo-sweep", "--agent", "--", "true"],
                 "StartCalendarInterval": {"Hour": 5, "Minute": 45}}
        with self.plists(**{"gr-todo-sweep": sweep}):
            L = status.ledger(status.load_agent(self.root), self.jobs, self.now)
        self.assertEqual({"gr-todo-sweep": 1, "todo-sweep": 1}, {k: v["calls"] for k, v in L["by"].items()})   # not renamed
        sweep["EnvironmentVariables"] = {"GARRICK_RENAMED_FROM": "todo-sweep"}
        with self.plists(**{"gr-todo-sweep": sweep}):                            # renamed now: the calls from before move
            L = status.ledger(status.load_agent(self.root), self.jobs, self.now)
        self.assertEqual({"gr-todo-sweep": 2}, {k: v["calls"] for k, v in L["by"].items()})
        self.ledger({"job": "todo-sweep", "cost_usd": 0.5, "exit": 0, "ts": self.now.timestamp() + 60})
        with self.plists(**{"gr-todo-sweep": sweep}):                            # a call under the old name since: not Garrick's
            L = status.ledger(status.load_agent(self.root), self.jobs, self.now + dt.timedelta(minutes=5))
        self.assertEqual({"todo-sweep": 1}, {k: v["calls"] for k, v in L["by"].items()})

    def test_a_stopped_request_is_not_a_failed_call(self):
        """#294: a request ended with Ask's Stop is billed with exit 1, and
        the calls table counted it as failed."""
        self.ledger({"job": "ask", "cost_usd": 0.01, "exit": 1, "subtype": "stopped"},
                    {"job": "ask", "cost_usd": 0.01, "exit": 1, "subtype": "error_during_execution"},
                    {"job": "ask", "cost_usd": 0.01, "exit": 0, "subtype": "success"})
        with self.plists():
            L = status.ledger(status.load_agent(self.root), self.jobs, self.now)
        self.assertEqual((3, 1), (L["by"]["ask"]["calls"], L["by"]["ask"]["failed"]))

    def test_the_evening_builds_row_goes_by_the_nightlys_first_run(self):
        """#276: the jobs folder decides, not the .retired file, which the
        user may delete: status is hidden once the nightly is there and no
        status run has finished since the nightly's first."""
        self.old_runs("status", days=(2,))
        nightly = {"ProgramArguments": ["/usr/bin/python3", "/w/System/jobs/job.py", "gr-nightly", "--", "true"],
                   "StartCalendarInterval": {"Hour": 5, "Minute": 15}}
        stat = {"ProgramArguments": ["/usr/bin/python3", "/w/System/jobs/job.py", "status", "--", "true"],
                "StartCalendarInterval": {"Hour": 23, "Minute": 30}}
        with self.plists(status=stat):
            self.assertEqual(["status"], [j["name"] for j in status.jobs(self.jobs, self.now)])   # no nightly yet
        (self.jobs.parent / "LaunchAgents" / "status.plist").unlink()                           # unloaded; no .retired kept
        self.assertEqual(["status"], [j["name"] for j in status.jobs(self.jobs, self.now)])       # still no nightly
        self.old_runs("gr-nightly", days=(1,))
        with self.plists(**{"gr-nightly": nightly}):
            self.assertEqual(["gr-nightly"], [j["name"] for j in status.jobs(self.jobs, self.now)])
            t = self.now - dt.timedelta(hours=1)                                                 # a status run since: yours
            (self.jobs / "status.heartbeat.json").write_text(json.dumps({"job": "status", "finished": stamp(t.timestamp()),
                                                                         "exit": 1, "ok": False}))
            J = {j["name"]: j for j in status.jobs(self.jobs, self.now)}
        self.assertEqual(["gr-nightly", "status"], sorted(J))
        self.assertEqual("critical", J["status"]["state"])

    def test_a_job_of_yours_under_an_old_name_keeps_its_row(self):
        """#275: a backup of yours, run by cron or a hook, that fails after
        Garrick's backup was renamed does not hide behind gr-backup's row."""
        self.old_runs("backup", days=(3,))
        backup = {"ProgramArguments": ["/usr/bin/python3", "/w/System/jobs/job.py", "gr-backup", "--", "true"],
                  "StartCalendarInterval": {"Hour": 12, "Minute": 30}, "EnvironmentVariables": {"GARRICK_RENAMED_FROM": "backup"}}
        with self.plists(**{"gr-backup": backup}):
            renamed = (self.now - dt.timedelta(days=2)).timestamp()               # the plist renamed two days ago
            os.utime(self.jobs.parent / "LaunchAgents" / "gr-backup.plist", (renamed, renamed))
            J = {j["name"]: j for j in status.jobs(self.jobs, self.now)}
            self.assertEqual(["gr-backup"], list(J))                              # Garrick's, from before: folded
            t = self.now - dt.timedelta(minutes=10)                               # then a run of yours, failing
            (self.jobs / "backup.log").write_text((self.jobs / "backup.log").read_text()
                                                  + "===== %s  backup  exit 1  (2s) =====\n\n" % stamp(t.timestamp()))
            (self.jobs / "backup.heartbeat.json").write_text(json.dumps({"job": "backup", "finished": stamp(t.timestamp()),
                                                                         "exit": 1, "ok": False}))
            J = {j["name"]: j for j in status.jobs(self.jobs, self.now)}
        self.assertEqual(["backup", "gr-backup"], sorted(J))
        self.assertEqual("critical", J["backup"]["state"])
        self.assertEqual(1, len(J["gr-backup"]["runs"]))                          # only Garrick's run from before
        self.assertEqual("none", J["gr-backup"]["state"])

    def test_a_nightly_local_not_executable_is_amber(self):
        self.old_runs("gr-nightly", days=(1,))
        hb = json.loads((self.jobs / "gr-nightly.heartbeat.json").read_text())
        hb["steps"] = [{"step": "nurture", "exit": 0},
                       {"step": "nightly.local", "exit": 0, "skipped": "not executable (chmod +x /w/System/jobs/nightly.local)"}]
        (self.jobs / "gr-nightly.heartbeat.json").write_text(json.dumps(hb))
        row = status.jobs(self.jobs, self.now, {})[0]
        self.assertEqual(("warning", "nightly.local skipped: not executable (chmod +x /w/System/jobs/nightly.local)"),
                         (row["state"], row["status"]))

    def test_ask_has_meters_of_its_own_beside_the_jobs(self):
        """#282: Ask's calls count against Ask's caps, so the jobs' meters
        leave them out and Ask's own sit beside them."""
        self.ledger({"job": "brief", "cost_usd": 0.5, "exit": 0},
                    *[{"job": "ask", "cost_usd": 0.01, "exit": 0} for _ in range(13)])
        clean = {k: v for k, v in os.environ.items() if not k.startswith("GARRICK_CAP_")}
        with self.plists(), mock.patch.dict(os.environ, clean, clear=True):
            html = self.page()
        card = html[html.index('id="calls"'):html.index("</details>", html.index('id="calls"'))]
        self.assertIn("Job calls, last hour</span><span class=\"num\">1 / 12<", card)   # Ask's 13 are not the jobs'
        self.assertIn("Ask, last hour</span><span class=\"num\">13 / 60<", card)
        self.assertIn("Ask, last 24 h</span><span class=\"num\">13 / 300<", card)
        self.assertIn("Ask cost, last 24 h</span><span class=\"num\">$0.13 / $20<", card)
        self.assertIn("Ask&#x27;s own caps, agent.py&#x27;s defaults", card)

    def test_no_ask_lines_no_ask_meters(self):
        self.ledger({"job": "brief", "cost_usd": 0.5, "exit": 0})
        with self.plists():
            html = self.page()
        self.assertNotIn("Ask, last hour", html)
        self.assertIn("Calls, last hour", html)

    def test_odd_plists_are_passed_over(self):
        folder = self.jobs.parent / "LaunchAgents"
        folder.mkdir()
        (folder / "list.plist").write_bytes(plistlib.dumps(["not", "a", "dict"]))
        (folder / "args.plist").write_bytes(plistlib.dumps({"ProgramArguments": "job.py brief"}))
        (folder / "broken.plist").write_text("<plist>")
        with mock.patch.object(status, "launch_agents", lambda: folder):
            self.assertEqual({}, status.launchd_jobs())



class TestNameAndMark(StatusCase):
    def test_called_garrick(self):
        html = self.page()                                  # the page is called as the app is
        self.assertIn("<title>Garrick</title>", html)
        self.assertIn("<h1>Garrick</h1>", html)

    def test_mark_beside_the_heading_and_in_the_tab(self):
        html = self.page()
        brand = html[html.index('<div class="brand">'):html.index("<h1>")]
        self.assertIn('class="mark" aria-hidden="true"', brand)
        self.assertEqual(2, brand.count("<path"))           # the cabinet: the walls in ink, the open compartment in blue
        self.assertIn('class="mi" fill="#1E2833"', brand)
        self.assertIn('class="mb" fill="#3D73E0"', brand)
        icon = re.search(r'<link rel="icon" type="image/svg\+xml" href="data:image/svg\+xml,([^"]+)">', html)
        svg = urllib.parse.unquote(icon.group(1))
        self.assertTrue(svg.startswith('<svg viewBox="0 0 64 64" xmlns="http://www.w3.org/2000/svg">'))
        self.assertEqual(2, svg.count("<path"))
        self.assertIn('d="M24 4V60H6', svg)                 # the small cut, on the 16-pixel grid
        self.assertIn("@media (prefers-color-scheme:dark){.mi{fill:#F5F0E6}.mb{fill:#8EB1F5}}", svg)

    def test_mark_follows_the_theme(self):
        # Navy and BRAND on light; cream and the lighter blue on dark, chosen or automatic.
        self.assertIn(".mark .mi{fill:var(--mark-ink)}.mark .mb{fill:var(--mark-blue)}", status.CSS)
        light = re.search(r":root\{[^}]*--mark-ink:(#[0-9a-f]{6});--mark-blue:(#[0-9a-f]{6})\}", status.CSS).groups()
        self.assertEqual((status.MARK_INK.lower(), status.BRAND.lower()), light)
        dark = re.findall(r"color-scheme:dark;[^}]*--mark-ink:(#[0-9a-f]{6});--mark-blue:(#[0-9a-f]{6})\}", status.CSS)
        self.assertEqual([(status.MARK_INK_ON_DARK.lower(), status.BRAND_ON_DARK.lower())] * 2, dark)

    def test_app_icon_is_the_mark_on_a_navy_tile(self):
        icon = status.app_icon()
        self.assertTrue(icon.startswith('<svg xmlns="http://www.w3.org/2000/svg" width="1024" height="1024"'))
        self.assertIn('<rect x="100" y="100" width="824" height="824" rx="185.4" fill="%s"/>' % status.MARK_INK, icon)
        self.assertIn('fill="%s"' % status.MARK_INK_ON_DARK, icon)
        self.assertIn('fill="%s"' % status.BRAND_ON_DARK, icon)
        self.assertNotIn("<style>", icon)                   # sips draws it without a stylesheet
        self.assertIn("mod.app_icon()", (Path(status.__file__).parent / "app" / "make-app.sh").read_text())

    def test_one_sans_for_the_numbers_and_the_headings_alike(self):
        # The page has one family: the system's sans, from --sans. No serif display face and no font file (#560).
        self.assertNotIn("--display", status.CSS)
        self.assertNotIn(".hero", status.CSS)                                  # the figures row is gone (#595)
        for rule in (r"\.bar h1\{[^}]*", r"\.head h2\{[^}]*"):
            self.assertIn("var(--sans)", re.search(rule, status.CSS + status.BAR_CSS).group(0))
        self.assertIn('body{margin:0;background:var(--page);color:var(--ink);font:var(--fs-body)/1.55 var(--sans)', status.CSS)
        self.assertNotIn("@font-face", status.CSS)
        self.assertNotIn("url(", status.CSS)

    def test_accent_is_readable_in_both_themes(self):
        light = re.search(r":root\{[^}]*--accent:(#[0-9a-f]{6})", status.CSS).group(1)
        self.assertEqual("#2f5fc4", light)                  # the issue's accent: 4.5 to 1 on the page and the cards (#551)
        for bg in ("#f4f2ed", "#fbfaf7", "#ffffff"):
            self.assertGreaterEqual(contrast(light, bg), 4.5, "%s on %s" % (light, bg))
        dark = re.findall(r'color-scheme:dark;[^}]*?--page:(#[0-9a-f]{6});[^}]*?--surface:(#[0-9a-f]{6});--raise:(#[0-9a-f]{6});'
                          r'[^}]*?--accent:(#[0-9a-f]{6})', status.CSS)
        self.assertEqual(2, len(dark))                      # the automatic dark theme and the chosen one agree
        self.assertEqual(dark[0], dark[1])
        page, surface, raise_, accent = dark[0]
        for bg in (page, surface, raise_):
            self.assertGreaterEqual(contrast(accent, bg), 4.5, "%s on %s" % (accent, bg))


class TestWikisAndRepos(StatusCase):
    def test_wikis_show_the_newest_entry(self):
        write(self.root / "Wikis" / "Meetings" / "wiki" / "log.md",
              "# Log\n\nOne line per ingest, newest first.\n\n"
              "- 2026-03-12: [[wiki/sources/260312-birch-kickoff|Birch kick-off]] (Work; birch)\n"
              "- 2026-03-10: [[wiki/sources/260310-acme-kickoff|Acme kick-off]] (Work; acme)\n")
        write(self.root / "Wikis" / "Knowledge" / "wiki" / "log.md", "# Log\n\nOne line per ingest, newest first.\n")
        html = self.page()
        start = html.index('id="wikis"')
        block = html[start:html.index("</details>", start)]
        self.assertIn("12 Mar 2026 · <a href=", block)
        self.assertIn(">Birch kick-off</a>", block)
        self.assertNotIn("Acme kick-off", block)
        self.assertNotIn("Work; birch", block)                 # nothing else from the line
        self.assertEqual(1, block.count("nothing logged yet"))  # the Knowledge log has no entry

    def block(self, html):
        start = html.index('id="wikis"')
        return html[start:html.index("</details>", start)]

    def write_logs(self, knowledge):
        write(self.root / "Wikis" / "Meetings" / "wiki" / "log.md", "# Log\n\nOne line per ingest, newest first.\n")
        write(self.root / "Wikis" / "Knowledge" / "wiki" / "log.md", "# Log\n\nOne line per ingest, newest first.\n\n" + knowledge)
        return self.block(self.page())

    def test_a_knowledge_log_in_the_skills_old_form_shows_its_newest_entry(self):
        """#322: a dated line with no link, as the knowledge skill wrote it: its
        date, and its text up to the first parenthesis or semicolon, with
        nothing to open."""
        block = self.write_logs("- 2026-10-30: ingested *Resilience at Scale* (Fictus Cloud); touches failover resilience\n"
                                "- 2026-10-12: ingested Pallet lanes; touches lane capacity\n")
        self.assertIn("30 Oct 2026 · ingested Resilience at Scale</small>", block)
        self.assertNotIn("Pallet lanes", block)
        self.assertNotIn("Fictus Cloud", block)
        self.assertEqual(1, block.count("nothing logged yet"))          # Meetings', whose log has no entry

    def test_a_knowledge_log_in_the_linked_form_opens_its_page(self):
        block = self.write_logs("- 2026-10-30: [[wiki/sources/supply-chain-report|Supply chains]], Pellow & Strand; touched resilience\n")
        page = self.root / "Wikis" / "Knowledge" / "wiki" / "sources" / "supply-chain-report.md"
        self.assertIn('30 Oct 2026 · <a href="%s">Supply chains</a>' % page.resolve().as_uri(), block)

    def test_a_log_of_dated_sections_shows_the_newest(self):
        block = self.write_logs("## 2026-10-12\n\n- [[wiki/sources/supply-chain-report|Supply chains]], Pellow & Strand\n\n"
                                "## 2026-10-30 Resilience at Scale\n\nFictus Cloud; touched failover.\n")
        self.assertIn("30 Oct 2026 · Resilience at Scale</small>", block)
        block = self.write_logs("## 2026-10-30\n\n- [[wiki/sources/supply-chain-report|Supply chains]], Pellow & Strand\n")
        self.assertIn(">Supply chains</a>", block)                      # a section's first line, its link

    def test_a_log_it_cannot_read_says_so(self):
        block = self.write_logs("- Ingested the pallet report on 30 October\n- Then the lanes one\n")
        self.assertIn("log not read", block)
        self.assertEqual(1, block.count("nothing logged yet"))          # only where nothing is there

    def test_the_wikis_repository_is_listed(self):
        from fixtures import git_init
        git_init(self.root / "Wikis")
        html = self.page()
        start = html.index('id="repos"')
        self.assertIn('<div class="name">Wikis<small>', html[start:html.index("</details>", start)])


class TestCaptions(StatusCase):
    """A card's caption says a state worth acting on, or nothing (#231): never
    the file, flag or colour behind the card."""

    def metas(self, html):
        return dict(re.findall(r'<h2>([^<]*)</h2><span class="meta">([^<]*)</span>', html))

    def test_a_healthy_page_has_empty_captions(self):
        metas = self.metas(self.page())
        for title in ("Todo", "Context", "Repositories", "Wikis"):
            self.assertEqual("", metas.get(title, ""), title)
        page = self.page()
        for said in ("unticked items", "check.py --quick", "a ring means", "newest entry in each log",
                     "in the zone and meeting inboxes", "run just now"):
            self.assertNotIn(said, page)

    def test_the_checks_caption_counts_the_findings(self):
        tools = self.root / "System" / "tools"
        tools.mkdir(parents=True, exist_ok=True)
        findings = [{"check": "threads", "severity": "error", "path": "a.md", "message": "x"},
                    {"check": "threads", "severity": "warning", "path": "b.md", "message": "y"},
                    {"check": "threads", "severity": "warning", "path": "c.md", "message": "z"}]
        (tools / "check.py").write_text("import json\nprint(json.dumps(%r))\n" % {"errors": 1, "warnings": 2, "findings": findings})
        self.assertEqual("1 error · 2 warnings", self.metas(self.page())["Context"])


class TestChangedFiles(StatusCase):
    """The Repositories card counts changed files and says what they are. It
    never calls them commits, and it offers no way to commit them."""

    def test_reads_porcelain_one_entry_per_file(self):
        porcelain = "\0".join(["M  staged.md", " M edited.md", "MM both.md", "R  new name.md", "old name.md",
                               "?? notes/draft.md", "UU merge.md", " D gone.md", ""])
        self.assertEqual([("staged.md", ("staged",)), ("edited.md", ("unstaged",)), ("both.md", ("staged", "unstaged")),
                          ("new name.md", ("staged",)), ("notes/draft.md", ("untracked",)), ("merge.md", ("conflicted",)),
                          ("gone.md", ("unstaged",))], status.changed_files(porcelain))
        self.assertEqual([], status.changed_files(""))

    @unittest.skipUnless(shutil.which("git"), "needs git")
    def test_counts_match_git_status(self):
        from fixtures import commit_all, git, git_init
        work = self.root / "Zones" / "Work"
        git_init(work)
        commit_all(work)
        hub = work / "Acme Review" / "Acme Review.md"
        hub.write_text(hub.read_text() + "\nEdited.\n")                     # not staged
        write(work / "Acme Review" / "Sources" / "a.csv", "x\n")             # untracked, in a new folder
        write(work / "Acme Review" / "Sources" / "b.csv", "y\n")             # untracked, same folder
        git(work, "mv", "Acme Review/Threads/Pricing/Pricing.md", "Acme Review/Threads/Pricing/Pricing notes.md")
        R = {r["name"]: r for r in status.repos(self.root)}
        self.assertEqual(4, R["Work"]["dirty"])                               # files, the new folder's two included
        self.assertEqual("1 staged, 1 not staged, 2 untracked", status.say_kinds(R["Work"]["changes"]))
        html = self.page()
        start = html.index('id="repos"')
        block = html[start:html.index('<script', start)]     # the last card, before the page's script
        self.assertIn("<small>4 changed files</small>", block)
        self.assertNotIn("uncommitted", block)
        self.assertIn("Work: 4 changed files", block)
        self.assertIn("<code>Acme Review/Sources/a.csv</code>", block)
        self.assertIn("<code>Acme Review/Threads/Pricing/Pricing notes.md</code>", block)
        self.assertNotIn("In Zones/Work.", block)
        self.assertIn('<h2>Repositories</h2><span class="meta">1 with changes</span>', html)
        self.assertNotIn("data-act", block)                                   # nothing here commits
        self.assertNotRegex(block.lower(), r">\s*commit")

    @unittest.skipUnless(shutil.which("git"), "needs git")
    def test_a_git_status_that_fails_is_never_all_committed(self):
        from fixtures import commit_all, git_init
        work = self.root / "Zones" / "Work"
        git_init(work)
        commit_all(work)
        run = subprocess.run

        def slow(cmd, *args, **kw):
            if "status" in cmd:
                raise subprocess.TimeoutExpired(cmd, 30)
            return run(cmd, *args, **kw)
        with mock.patch.object(status.subprocess, "run", slow):
            R = {r["name"]: r for r in status.repos(self.root)}
            html = self.page()
        self.assertTrue(R["Work"]["unread"])
        start = html.index('id="repos"')
        block = html[start:html.index('<script', start)]
        self.assertIn("Work<small>could not be read</small>", block)
        self.assertNotIn("all committed", block)

    @unittest.skipUnless(shutil.which("git"), "needs git")
    def test_reading_a_repository_never_writes_its_index(self):
        """git status refreshes a stale index and writes it under index.lock,
        and a commit a session starts in that moment fails on the lock. The
        page only reads, so it never takes the lock (0.46.1)."""
        from fixtures import commit_all, git_init
        work = self.root / "Zones" / "Work"
        git_init(work)
        commit_all(work)
        hub = work / "Acme Review" / "Acme Review.md"
        later = hub.stat().st_mtime + 120
        os.utime(hub, (later, later))                    # the same bytes, a new time: the index is stale
        index = work / ".git" / "index"
        before = index.read_bytes()
        R = {r["name"]: r for r in status.repos(self.root)}
        self.assertEqual(0, R["Work"]["dirty"])
        self.assertEqual(before, index.read_bytes())
        self.assertFalse((work / ".git" / "index.lock").exists())

    def test_one_file_is_singular_and_a_clean_repository_says_so(self):
        self.assertEqual("1 changed file", status.say_files(1))
        self.assertEqual("12 changed files", status.say_files(12))
        self.assertEqual("", status.say_kinds([]))

    def test_the_root_repository_is_the_workspace_folder(self):
        out = status.repo_changes(self.root, {"name": "Workspace", "folder": self.root, "dirty": 1,
                                              "changes": [("AGENTS.md", ("unstaged",))]})
        self.assertIn("<code>AGENTS.md</code>", out)
        self.assertIn('data-copy="%s"' % self.root, out)
        self.assertNotIn("In the workspace folder", out)                 # the summary above already counts them (#232)
        self.assertNotIn("Nothing here commits", out)                    # the docs say it once

    def test_a_long_list_is_cut_but_the_count_is_not(self):
        changes = [("f%02d.md" % i, ("untracked",)) for i in range(status.REPO_LIST_CAP + 5)]
        out = status.repo_changes(self.root, {"name": "Work", "folder": self.root / "Zones" / "Work",
                                              "dirty": len(changes), "changes": changes})
        self.assertIn("%d changed files" % len(changes), out)
        self.assertIn("and 5 more", out)
        self.assertEqual(status.REPO_LIST_CAP, out.count("<code>"))


class TestRebuildAndWorkspace(StatusCase):
    def test_the_rebuild_button_rebuilds_in_the_app_and_copies_nothing(self):
        # The Garrick App is the one frontend: the button asks the app to rebuild, so it holds no command to copy.
        out = Path(self._tmp.name).resolve() / "elsewhere" / "status.html"
        self.run_main("--out", str(out), "--no-graph", "--obsidian", "My Work")      # a flag gone in 0.51.0: ignored (#318)
        html = out.read_text(encoding="utf-8")
        button = re.search(r'<button class="cog" type="button" id="rebuild"[^>]*>', html).group(0)
        self.assertIn('title="Rebuild the page now"', button)
        self.assertNotIn("data-copy", button)
        self.assertFalse(hasattr(status, "rebuild_command"))

    def run_main(self, *extra):
        return TestSelfContained.run_main(self, *extra)

    def test_open_is_read_and_ignored_and_no_browser_starts(self):
        # The Garrick App is the one frontend: --open, which an old command still carries, builds the page
        # and starts nothing. No program runs but the git probe of a build.
        out = Path(self._tmp.name).resolve() / "opened" / "status.html"
        ran = []
        real = subprocess.run

        def watch(cmd, *a, **k):
            ran.append(cmd[0] if isinstance(cmd, (list, tuple)) else cmd)
            if ran[-1] in ("open", "xdg-open"):          # never starts a program on this machine
                return subprocess.CompletedProcess(cmd, 0)
            return real(cmd, *a, **k)
        with mock.patch.object(status.subprocess, "run", watch):
            self.run_main("--out", str(out), "--no-graph", "--open")
        self.assertTrue(out.is_file())
        self.assertEqual([], [c for c in ran if c in ("open", "xdg-open")])
        self.assertNotIn("--open", status.stored_words(status.flags_file(out)))

    def test_a_mistyped_workspace_stops(self):
        wrong = Path(self._tmp.name).resolve() / "Workspce"
        with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as stop:
            status.main(["--workspace", str(wrong)])
        self.assertIn("is not a Garrick workspace", str(stop.exception.code))
        self.assertFalse(wrong.exists())
        bare = Path(self._tmp.name).resolve() / "Elsewhere"
        bare.mkdir()
        with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit):
            status.main(["--workspace", str(bare)])
        self.assertEqual([], list(bare.iterdir()))


class TestFrontmatter(StatusCase):
    def note(self, text):
        write(self.root / "Zones" / "Work" / "Birch Entry" / "Threads" / "Market Sizing" / "Market Sizing.md", text)

    def parked_with_comment_and_block_list(self):
        self.note("---\ntitle: Market Sizing\ntype: thread\nparty:\n  - birch\n  - acme\n"
                  "status: parked   # until the spring\nupdated: 2026-03-01\n---\n\n# Market Sizing\n")
        html = self.page()
        self.assertIn('id="parked-work"', html)               # the comment does not make it live
        node = next(n for n in graph_data(html)["nodes"] if n["n"] == "Market Sizing")
        self.assertEqual(["birch", "acme"], node["t"])

    def test_the_workspace_parser_is_used(self):
        tools = self.root / "System" / "tools"
        tools.mkdir(parents=True)
        shutil.copy(REPO / "template" / "System" / "tools" / "garrick_lib.py", tools / "garrick_lib.py")
        self.assertIsNotNone(status.workspace_lib(self.root))
        self.parked_with_comment_and_block_list()
        self.assertEqual([], list(tools.glob("__pycache__")))   # nothing written beside it

    def test_the_fallback_reads_comments_and_block_lists_too(self):
        self.assertIsNone(status.workspace_lib(self.root))
        self.parked_with_comment_and_block_list()


class TestOpenActions(StatusCase):
    def test_the_overview_has_no_todo_card_and_the_tab_counts_each_zone(self):
        # #594: the card repeated the tab with less in it; the zone buttons carry each zone's open count
        write(self.root / "Zones" / "Personal" / "Todo.md", "# Personal: open actions\n\n## Inbox\n\n## Done\n")
        write(self.root / "Zones" / "Work" / "Todo.md", "# Work: open actions\n\n## Inbox\n\n- [ ] Call Dana\n\n## Done\n")
        html = self.page()
        self.assertNotIn('id="todo"', html)
        self.assertNotIn('<div class="zt">', html)
        self.assertNotIn("Open Todo.md", html)
        buttons = dict(re.findall(r'<button type="button" data-tz="([^"]*)"[^>]*>(.*?)</button>', html))
        self.assertRegex(buttons["Work"], r'Work<span class="n">\d+</span>$')
        self.assertNotIn('class="n"', buttons["Personal"])                       # nothing open: no count

    def test_no_todo_no_open_actions(self):
        for todo in (self.root / "Zones").glob("*/Todo.md"):
            todo.unlink()
        html = self.page()
        self.assertNotIn('id="todo"', html)
        self.assertNotIn("<h2>Todo</h2>", html)                    # no card, no tile, no sidebar line
        self.assertNotIn('<div class="lbl">Todo</div>', html)


class TestWhatThisMachineHas(StatusCase):
    """cmux and the other apps are optional: the page asks at every build and
    offers only what will work. Obsidian it never asks about (#318)."""

    def setUp(self):
        super().setUp()
        self.apps = Path(self._tmp.name).resolve() / "Applications"
        self.apps.mkdir()

    def install(self, name):
        (self.apps / (name + ".app")).mkdir()

    @unittest.skipUnless(sys.platform == "darwin", "cmux is a macOS app")
    def test_cmux_is_found_by_its_app(self):
        self.assertFalse(status.cmux_installed(apps=[self.apps]))
        self.install("cmux")
        self.assertTrue(status.cmux_installed(apps=[self.apps]))

    def test_folders_only_where_cmux_is(self):
        self.assertNotIn('"f":', htmllib.unescape(self.page()))
        html = self.page(cmux=True)
        pricing = cards(html)[("Acme Review", "Pricing")]
        self.assertEqual(str(self.root / "Zones" / "Work" / "Acme Review" / "Threads" / "Pricing"), pricing["f"])
        nodes = graph_data(html)["nodes"]
        self.assertTrue(all(("f" in n) == bool(n["p"]) for n in nodes))       # every note in a project, nothing outside one
        hub = next(n for n in nodes if n["n"] == "Acme Review")
        self.assertEqual(str(self.root / "Zones" / "Work" / "Acme Review"), hub["f"])

    def test_open_in_cmux_only_inside_the_app(self):
        # A browser has no window.webkit.messageHandlers.garrick, so there the
        # page offers no cmux and every button only copies.
        self.assertIn("if(o.f&&host)chosen().forEach", status.PANEL_JS)
        self.assertIn("window.webkit.messageHandlers.garrick", status.PANEL_JS)
        self.assertIn("if(c&&host){var m={launch:", status.JS)
        self.assertIn("if(host&&rb)rb.onclick=function(){host.postMessage({rebuild:true,asked:true})", status.JS)
        brand = self.page()
        brand = brand[brand.index('<header class="bar">'):brand.index("</header>")]
        self.assertIn('id="rebuild"', brand)                      # an icon beside the cog: rebuilds in the app
        self.assertNotIn('data-copy="', brand)                    # and holds no command to copy (#654)

    @unittest.skipUnless(shutil.which("node"), "Node is not installed")
    def test_copy_open_x_only_where_nothing_opens_it(self):
        # PANEL_JS run in Node, as a browser and as a host with the bridge (the
        # app, or Obsidian's tab), on a card with a folder and one without.
        harness = r"""
        const vm = require("vm");
        const [js, hosted, launchers, card] = JSON.parse(process.argv[1]);
        const store = {};
        const ctx = { JSON, String, Array, localStorage: { getItem: (k) => store[k] || null, setItem: (k, v) => { store[k] = v; } },
                      document: { getElementById: () => null, addEventListener: () => {}, body: { dataset: { launchers } } } };
        ctx.window = hosted ? { webkit: { messageHandlers: { garrick: { postMessage: () => {} } } } } : {};
        vm.createContext(ctx);
        vm.runInContext(js + ";this.out=Panel.acts(" + JSON.stringify(card) + ")", ctx);
        process.stdout.write(ctx.out);
        """
        import subprocess

        def acts(hosted, launchers, card):
            done = subprocess.run(["node", "-e", harness, json.dumps([status.PANEL_JS, hosted, launchers, card])],
                                  capture_output=True, text=True, timeout=30)
            self.assertEqual(0, done.returncode, done.stderr)
            return done.stdout

        card = {"n": "Pricing", "w": "Pricing", "u": "obsidian://open?file=Pricing", "f": "/ws/Zones/Work/Acme Review/Threads/Pricing"}
        self.assertIn("Copy “open Pricing”", acts(False, "finder,cmux", card))         # a browser can only copy
        hosted = acts(True, "finder,cmux", card)
        self.assertIn('data-launch="finder"', hosted)                                   # the app offers its launchers
        self.assertNotIn("Copy “open Pricing”", hosted)                                 # and no phrase to copy beside them
        self.assertIn("Copy “open Pricing”", acts(True, "", card))                      # no app offered: copying is all there is
        self.assertIn("Copy “open Pricing”", acts(True, "finder,cmux", dict(card, f=None)))   # nor a folder to open

    def test_main_asks_the_machine_and_honours_the_switches(self):
        out = Path(self._tmp.name).resolve() / "page.html"
        # main() finds the jobs folder, the transcripts and the launchd plists itself: the test's own, never this Mac's.
        mine = Path(self._tmp.name).resolve()
        for d in ("jobs-here", "claude-here", "agents-here"):
            (mine / d).mkdir()
        with mock.patch.dict(os.environ, {"GARRICK_JOBS_DIR": str(mine / "jobs-here"), "CLAUDE_CONFIG_DIR": str(mine / "claude-here")}), \
                mock.patch.object(status, "launch_agents", lambda: mine / "agents-here"), \
                mock.patch.object(status, "launchers_installed", return_value=("cmux",)), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            status.main(["--workspace", str(self.root), "--out", str(out)])
            found = out.read_text()
            # --no-obsidian, which an app built before 0.51.0 may still pass, is ignored: never stored or copied (#318)
            status.main(["--workspace", str(self.root), "--out", str(out), "--no-cmux", "--no-obsidian"])
            kept = out.read_text()
        self.assertIn('"f":', htmllib.unescape(found))
        self.assertNotIn('"f":', htmllib.unescape(kept))
        self.assertNotIn("obsidian://", found + kept)
        self.assertNotIn("--no-obsidian", htmllib.unescape(kept))
        self.assertEqual({"args": ["--no-cmux"]}, json.loads(out.with_name("page.flags.json").read_text()))


class TestApp(unittest.TestCase):
    APP = REPO / "extras" / "status" / "app"

    def test_the_app_is_built_not_shipped(self):
        self.assertTrue(os.access(self.APP / "make-app.sh", os.X_OK))
        self.assertEqual({"GarrickFinder.swift", "make-app.sh", "sources.txt", *app_source.names()}, {p.name for p in self.APP.iterdir() if not p.name.startswith(".")})

    def test_the_app_changes_no_file(self):
        swift = app_source.read(self.APP)
        # It only looks, but for what it last filled its menu with, in the jobs folder, outside the workspace.
        # contentsOfDirectory lists the zones for the Ask window's selector (#317). Codex opens through its link since 0.80.0 (#682),
        # so the app no longer looks for its command-line launcher; isExecutableFile asks only whether the read helper's Python is there (P7d).
        self.assertEqual({"attributesOfItem", "fileExists", "createDirectory", "contentsOfDirectory", "isExecutableFile"},
                         set(re.findall(r"FileManager\.default\.(\w+)", swift)))
        self.assertEqual(["helper.noPython = !FileManager.default.isExecutableFile(atPath: python)"],
                         re.findall(r".*FileManager\.default\.isExecutableFile.*", swift.replace("\t", "")))
        self.assertEqual(["try? FileManager.default.createDirectory(at: jobsDir,"], re.findall(r"try\? FileManager\.default\.createDirectory\(at: \w+,", swift))
        # The kept documents (L4 of the 0.97.0 review): one file each, in the app's own folder under Application Support, never in the workspace
        self.assertEqual(["write(to: file,", "write(to: menuReport,"], sorted(re.findall(r"write\(to: \w+,", swift)))
        keep = swift[swift.index("func liveKeepWrite("):swift.index("func liveKeptRead(")]
        self.assertIn('let file = liveKeptFolder.appendingPathComponent(name + ".json")', keep)
        self.assertIn("try data.write(to: file, options: [.atomic])", keep)
        self.assertIn("withBundleIdentifier: cmuxBundle", swift)               # cmux through Launch Services, no socket
        self.assertIn("withBundleIdentifier: claudeBundle", swift)
        # Claude and Codex share one launcher since 0.80.0 (#682): each still found through Launch Services by its bundle id
        self.assertIn('let (bundle, label) = app == "claude" ? (claudeBundle, "Claude") : (codexBundle, "Codex")', swift)
        self.assertIn("NSWorkspace.shared.urlForApplication(withBundleIdentifier: bundle)", swift)
        self.assertIn("guard let folder = inWorkspace(path)", swift)          # only a folder of this workspace

    def test_the_menu_bar(self):
        swift = app_source.read(self.APP)
        self.assertIn("statusItem == nil }", swift)                           # with the icon, closing the window keeps the app
        self.assertIn("RegisterEventHotKey(", swift)                          # a hotkey without Accessibility permission
        dictation = app_source.read(self.APP, only="AppDictation.swift")        # the dictation file: the one place that presses a key
        self.assertEqual(swift.count("AXIsProcessTrusted"), dictation.count("AXIsProcessTrusted"))   # asked for only to press a dictation key
        self.assertIn("SMAppService.mainApp", swift)                          # open at login, as a login item
        self.assertIn("final class RowView: NSView", swift)                   # a row is clicked and opens a submenu
        self.assertIn("override func mouseUp(with event: NSEvent)", swift)
        self.assertIn("final class ActionBar: NSView", swift)                 # the actions on one line, as icons
        self.assertIn("guard menu === statusItem?.menu else { return }", swift)   # a submenu is never refilled with the menu
        self.assertIn("if !window.isVisible { showWindow() }", swift)          # never an app with nothing to click
        self.assertIn("NSColor.labelColor.setFill()", swift)                 # the mark in the menu bar's own colours
        self.assertIn("NSAppearance.currentDrawing()", swift)

    def test_the_ask_box_can_start_dictation(self):
        swift = app_source.read(self.APP)
        show = app_source.member(swift, "	@objc func showAsk(")
        self.assertIn("let opening = !(p.isVisible && p.isKeyWindow)", show)   # a second press never stops a tool that toggles
        self.assertLess(show.index("p.makeFirstResponder(askField)"), show.index("if opening { startDictation() }"))   # the field first
        start = swift[swift.index("	func startDictation()"):swift.index("	func setDictation(")]
        self.assertIn('if checking { return heard.append("dictation:" + mode.rawValue) }', start)   # --check presses nothing
        self.assertIn('NSApp.sendAction(Selector(("startDictation:")), to: NSApp, from: nil)', start)   # macOS Dictation needs no key
        self.assertIn("guard self?.askPanel?.isKeyWindow == true else { return }", start)   # the box gone, nothing is pressed
        fn = swift[swift.index("func tapFn()"):swift.index("func press(_ spec:")]
        for part in ("virtualKey: 63", "e.type = .flagsChanged", ".maskSecondaryFn", "e.post(tap: .cghidEventTap)", "now() + 0.08"):
            self.assertIn(part, fn)                                          # Fn as the probes on #35 found a tool hears it
        # A tool that pastes its transcript with ⌘V reaches the field only through Edit › Paste.
        self.assertIn('item("Paste", #selector(NSText.paste(_:)), "v")', swift[swift.index('sub("Edit", ['):])

    def test_the_panel(self):
        swift = app_source.read(self.APP)
        self.assertIn("enum PanelEdge: String { case left, right, top }", swift)
        self.assertIn("[.borderless, .nonactivatingPanel]", swift)             # it never brings the app forward
        self.assertIn(".canJoinAllSpaces, .fullScreenAuxiliary", swift)        # on every Space, beside full-screen apps
        self.assertIn("auxiliaryTopLeftArea", swift)                           # the notch, from the screen itself
        self.assertIn("addGlobalMonitorForEvents(matching: [.mouseMoved", swift)   # the pointer, which needs no permission
        self.assertNotIn("addGlobalMonitorForEvents(matching: [.keyDown", swift)   # keys from other apps would
        self.assertIn("asyncAfter(deadline: .now() + 0.25", swift)              # resting at the edge, not passing by
        self.assertIn("p.y >= v.maxY - v.height / 3", swift)                   # a side opens from its top third only
        self.assertNotIn("Find a thread, or ask Garrick", swift)              # the field only finds (#310)
        self.assertIn('TextField("Find a project or thread", text: $model.filter)', swift)
        self.assertNotIn("launch(app, workspace.path, phrase: text)", swift)    # no assistant opened with the words
        for gone in ("answersHere", "askVia", "model.answer", "submitAsk", "asking()", "var ask: ((String) -> Void)?"):
            self.assertNotIn(gone, swift)
        view = swift[swift.index("struct PanelView: View {"):]
        first = view[view.index("func first()"):]
        self.assertIn("guard !query.isEmpty else { return nil }", first[:first.index("\n\t}\n")])
        self.assertIn(".onSubmit {\n\t\t\t\t\t\tif let open = first() { model.perform(open) }\n\t\t\t\t\t}", view)
        self.assertIn("func takeAway()", swift)                                # neither icon nor panel: the window comes back
        self.assertIn("edgePanel == nil && statusItem == nil }", swift)

    def test_the_inbox_row_is_a_status_line_empty_and_a_button_otherwise(self):
        """#311: empty, "Inbox empty", with nothing to run, in the panel and the
        menu; waiting, "Process the Inbox · N waiting", a button that closes the
        panel and opens assistant()'s app; with no assistant on, it says so."""
        swift = app_source.read(self.APP)
        inbox = swift[swift.index("	func inbox() -> InboxRow? {"):]
        inbox = inbox[:inbox.index("\n	}\n")]
        self.assertIn('guard n > 0 else { return InboxRow(title: "Inbox empty", waiting: 0, places: "", act: nil, why: "") }', inbox)
        self.assertIn('+ " · \\(n) waiting"', inbox)
        self.assertIn("guard let app = assistant() else {", inbox)
        self.assertIn("act: nil,", inbox[inbox.index("guard let app = assistant() else {"):])     # none on: no action
        self.assertIn("Switch on Claude, Codex or cmux", inbox)
        line = swift[swift.index("struct PanelInboxLine: View {"):]
        line = line[:line.index("\n}\n")]
        self.assertIn("if let run = inbox.run {", line)
        self.assertIn("Button {", line)                                       # a button, not a tap gesture
        self.assertNotIn("onTapGesture", line)
        self.assertIn("perform(run)", line)                                   # model.perform: the panel closes, then it opens
        self.assertIn("NSCursor.pointingHand.push()", line)
        self.assertIn(".onDisappear { pointing(false) }", line)             # a row hidden under the pointer pops the hand
        self.assertIn("hover ? Color.primary.opacity(0.09) : .clear", line)
        self.assertIn("} else {\n\t\t\tline\n\t\t}", line)                   # empty: the line alone, no hover, no action
        self.assertIn(".foregroundColor(inbox.run == nil ? .secondary : .primary)", line)
        self.assertIn("PanelInboxLine(inbox: inbox, perform: model.perform)", swift)
        item = swift[swift.index("	func inboxItem() -> NSMenuItem? {"):]
        item = item[:item.index("\n	}\n")]
        self.assertIn("action: row.act == nil ? nil : #selector(processInbox(_:))", item)   # the menu's row alike
        self.assertIn("item.isEnabled = row.act != nil", item)
        opened = swift[swift.index("	func openInbox(_ act: [String: String]) {"):]
        opened = opened[:opened.index("\n	}\n")]
        self.assertIn("toast(", opened)                                       # a click that cannot launch says so
        self.assertIn("self.runInbox(act)", swift[swift.index("	func fillPanel("):])            # the panel runs the inbox in the background first (#634); openInbox is its fallback
        self.assertIn("runInbox(act)", swift[swift.index("	@objc func processInbox(_ sender: NSMenuItem) {"):])        # the menu row too (#634)

    def test_the_icon_menu_only_finds(self):
        """#310: the menu's field finds, takes the keys as the menu opens, and
        never asks; asking is the Ask window's alone."""
        swift = app_source.read(self.APP)
        self.assertIn("final class MenuField: NSView, NSSearchFieldDelegate", swift)   # a field at the top of the menu
        fill = swift[swift.index("	func fill(_ menu: NSMenu) {"):swift.index("	func fillRows(")]
        self.assertIn('MenuField("Find a project or thread")', fill)
        self.assertLess(fill.index("menu.addItem(field)"), fill.index('fillRows(menu, sharedState.query)'))   # first, above every row; with a Find started elsewhere, filled by it (S1)
        self.assertIn("box.changed = { [weak self, weak menu] text in\n\t\t\tsharedState.setQuery(text, from: \"menu\")\n\t\t\tif let self, let menu { self.fillRows(menu, text) }\n\t\t}", fill)     # typed here, kept by the one owner (S1)
        self.assertIn('let projects = found(zone["p"] as? [[String: Any]] ?? [], text, zone: zone["z"] as? String ?? "")', swift)   # it finds as the panel does
        opening = swift[swift.index("	func menuWillOpen(_ menu: NSMenu) {"):]
        opening = opening[:opening.index("\n	}\n")]
        self.assertIn("NSApp.activate()", opening)                                    # the keys reach only an active app
        self.assertIn("menuGaveBack = NSWorkspace.shared.frontmostApplication", opening)
        self.assertIn("box.window?.makeKey()", opening)
        self.assertIn("box.window?.makeFirstResponder(box.field)", opening)           # typing goes to it as the menu opens
        closing = swift[swift.index("	func menuDidClose(_ menu: NSMenu) {"):]
        closing = closing[:closing.index("\n	}\n")]
        self.assertIn("!self.menuActed", closing)                                    # given back only when nothing opened
        self.assertIn("back.activate()", closing)
        enter = swift[swift.index("	func enter(_ typed: String, closing menu: NSMenu?) {"):]
        enter = enter[:enter.index("\n	}\n")]
        self.assertIn("else { return }", enter[enter.index("guard let open"):])     # nothing found: nothing happens
        for gone in ("askFrom", "askItem", "askRow", "canAsk", "Ask Garrick first", "panel:ask", "menu:ask"):
            self.assertNotIn(gone, swift)
        self.assertEqual(1, swift.count("askGarrick(text"))                           # the Ask box's call, and only that
        self.assertIn("askGarrick(text, picked: picked, progress: { [weak self] said in self?.askProgress(said) }) { [weak self] reply, ranAway, out in",
                      swift)

    def test_the_ask_hotkey_is_a_setting(self):
        swift = app_source.read(self.APP)
        self.assertIn('let kAskHotkey = "askHotkey"', swift)
        self.assertIn('let askDefault: [String: Any] = ["code": "KeyG", "mods": ["cmd"], "label": "⌘G"]', swift)
        self.assertIn("if let set = defaults.dictionary(forKey: kAskHotkey) { return set[\"code\"] == nil ? nil : set }", swift)  # set, or none
        self.assertIn("return sameKey(defaults.dictionary(forKey: kHotkey), askDefault) ? nil : askDefault", swift)   # ⌘G gives way to the menu's
        self.assertIn("let wanted = askOn() && !checking && !recording ? askSpec() : nil", swift)   # with Ask on, not while recording
        self.assertIn("if register(wanted, 2, &askKey) == noErr", swift)
        self.assertIn("if which == 2 { return showAsk() }", swift)
        self.assertIn("askMenuItem?.keyEquivalent = key", swift)                      # File › Ask Garrick… shows what is set
        self.assertIn('let ask = item("Ask Garrick…", #selector(showAsk(_:)), "g")', swift)
        self.assertIn('if let key = request["askhotkey"] { setKey(kAskHotkey, "askhotkey", key as? [String: Any]) }', swift)
        self.assertIn('"askhotkey": askSpec()?["label"] as? String ?? ""', swift)
        self.assertNotIn("} else if askOn() { showAsk() }", swift)                     # the hotkey opens the menu, never the box instead

    def test_a_launch_you_make_shows_the_window(self):
        # Left with its window closed, the app starts out of sight only when
        # macOS opens it at login; opened from the Finder, the Dock or
        # Spotlight it shows the window, so one launch is always seen.
        swift = app_source.read(self.APP)
        self.assertIn("let outOfSight = startHidden && launchedAtLogin()", swift)
        self.assertIn("if !outOfSight { showWindow() }", swift)
        self.assertIn("event.paramDescriptor(forKeyword: AEKeyword(keyAEPropData))?.enumCodeValue == OSType(keyAELaunchedAsLogInItem)", swift)
        self.assertIn("if !hasVisibleWindows { showWindow() }", swift)          # and a second one, while it runs
        self.assertNotIn('print("saved menu: "', swift)                           # --check is retired with the page (0.97.0, decision 7)
        self.assertIn('print("--check is retired: Garrick.app has no page to check (0.97.0).', swift)

    def test_a_launch_goes_straight_to_the_window(self):
        # Made an accessory before it ran and a regular app again when the
        # window showed, a launch from the Finder showed the Dock icon, took it
        # away and brought it back. Regular from the start, only a login launch
        # left out of sight turns accessory.
        swift = app_source.read(self.APP)
        self.assertIn("app.setActivationPolicy(checking ? .prohibited : .regular)", swift)
        self.assertNotIn("startHidden ? .accessory", swift)
        launch = swift[swift.index("	func applicationDidFinishLaunching("):swift.index("	func applicationShouldTerminateAfterLastWindowClosed(")]
        self.assertEqual(1, launch.count("setActivationPolicy"))
        self.assertLess(launch.index("if outOfSight { NSApp.setActivationPolicy(.accessory) }"), launch.index("window = NSWindow("))   # first thing
        self.assertNotIn("WKWebView(", launch)                                  # the window holds no web view (0.97.0, P7b)

    def test_the_app_says_what_it_filled_its_menu_with(self):
        # For a menu that lists less than the page holds: each fill leaves
        # garrick-app-menu.json in the jobs folder, in counts and zone names.
        swift = app_source.read(self.APP)
        self.assertIn('ProcessInfo.processInfo.environment["GARRICK_JOBS_DIR"]', swift)     # agent.py's jobs folder
        self.assertIn('NSHomeDirectory() + "/Library/Logs/garrick-jobs"', swift)
        self.assertIn('let menuReport = jobsDir.appendingPathComponent("garrick-app-menu.json")', swift)
        rows = swift[swift.index("	func fillRows("):swift.index("	func header(")]
        self.assertIn('reportMenu("menu", query: text, rows: menu.items.filter { $0.view is RowView }.count)', rows)
        panel = app_source.member(swift, "	func fillPanel(")
        self.assertIn('reportMenu("panel", query: m.filter, rows: m.zones.reduce(0) { $0 + $1.rows.count })', panel)
        report = swift[swift.index("	func reportMenu("):swift.index("	// A row's actions, as its card offers them")]
        self.assertIn("guard !checking else { return }", report)                          # a check never writes over the app's
        for key in ('"style"', '"zones"', '"place"', '"shownZones"', '"query"', '"rows"', '"saved"'):
            self.assertIn(key, report)
        for key in ('"pagePost"', '"pageLoaded"', '"pageErrors"'):
            self.assertNotIn(key, report)                                                  # no page, nothing of a page to say (0.97.0)
        self.assertIn('"z": $0["z"] as? String ?? "?", "projects":', report)                # zone names and counts
        for name in ('["n"]', '["w"]', '["u"]', '["f"]'):
            self.assertNotIn(name, report)                                                 # never a project's or thread's name, link or folder
        self.assertIn(".count, \"rows\": rows", report.replace("\n", " ").replace("\t", ""))  # the query's length, not its words
        self.assertNotIn("menuHeard", swift)                                                # the page's menu posts went with the page (0.97.0, P7b)
        self.assertNotIn("pageLoaded = Date()", swift)
        listener = "window.webkit.messageHandlers.garrick.postMessage({pageError:"
        self.assertEqual(swift.count(listener), app_source.read(self.APP, only="AppExplore.swift").count(listener))   # the Explore window's page only
        self.assertNotIn('print("page errors: ', swift)

    def test_a_field_records_a_key_this_app_holds(self):
        # Carbon's hot keys are taken before any window sees the key, so while
        # a field in Settings records, the app lets go of both; one key never
        # serves both, and macOS's own refusals are said as such.
        swift = app_source.read(self.APP)
        self.assertIn('if let on = request["recording"] as? Bool, on != recording {', swift)
        self.assertIn("if !recording && !checking, let spec = defaults.dictionary(forKey: kHotkey)", swift)
        self.assertNotIn("a page loaded again has no field with the keys", swift)  # no page to load again (0.97.0): the window's close lets go
        self.assertIn("if recording { recording = false; applyHotKeys() }", swift)      # nor a closed window
        self.assertIn("if sameKey(spec, other) {", swift)
        self.assertIn("if status == OSStatus(eventHotKeyExistsErr) {", swift)
        self.assertIn("macOS does not let an app take", swift)
        self.assertIn("RegisterEventHotKey(", swift)

    def test_the_panel_starts_folded_and_remembers(self):
        swift = app_source.read(self.APP)
        self.assertNotIn("@State private var folded", swift)                          # not kept in the view, which forgets
        self.assertIn('let kPanelOpen = "panelUnfolded"', swift)
        self.assertIn("@Published var unfolded = Set(defaults.stringArray(forKey: kPanelOpen) ?? [])", swift)
        self.assertIn("defaults.set(unfolded.sorted(), forKey: kPanelOpen)", swift)
        self.assertIn("let shut = query.isEmpty && !model.unfolded.contains(r.id)", swift)   # folded unless unfolded
        self.assertIn("model.resized = { [weak self] in self?.relayout() }", swift)

    def test_trouble_is_the_red_dot_not_words(self):
        swift = app_source.read(self.APP)
        self.assertNotIn('Text("Something failed")', swift)
        self.assertIn('let troubleSaid = "Something on the Status tab failed"', swift)
        self.assertIn('.help(model.trouble ? troubleSaid : "Garrick")', swift)        # the panel's mark says it on hover
        self.assertIn("statusItem?.button?.toolTip = told", swift)                    # and the menu bar's, with the count of waiting sessions after it
        self.assertIn('let told = said + (waits == 0 ? "" : ", \\(waits) waiting on you")', swift)

    def test_a_rebuild_drops_the_obsidian_flags_an_older_app_kept(self):
        """#318: make-app.sh stores the flags the app rebuilds the page with,
        less --obsidian VAULT and --no-obsidian, which went in 0.51.0, so an
        update's rebuild with an app's old flags keeps the rest only."""
        import plistlib
        import subprocess
        script = (self.APP / "make-app.sh").read_text(encoding="utf-8")
        start = script.index("<<'PY'\n", script.index('"$STATUS" "$WORK"')) + len("<<'PY'\n")   # the writer, not the SDK picker before it
        writer = script[start:script.index("\nPY\n", start)]
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            (work / "Garrick.app" / "Contents").mkdir(parents=True)
            done = subprocess.run([sys.executable, "-", str(STATUS), str(work), "/ws", sys.executable, "token", "app.id", "ext.id", "/state",
                                   "--no-graph", "--obsidian", "My Vault", "--no-obsidian", "--obsidian=Other", "--no-cmux"],
                                  input=writer, capture_output=True, text=True, timeout=60)
            self.assertEqual(0, done.returncode, done.stderr)
            with (work / "Garrick.app" / "Contents" / "Info.plist").open("rb") as f:
                self.assertEqual(["--no-graph", "--no-cmux"], plistlib.load(f)["GarrickStatusArgs"])

    @unittest.skipUnless(sys.platform == "darwin" and shutil.which("xcrun"), "needs the Swift compiler")
    def test_the_app_compiles(self):
        import subprocess
        if subprocess.run(["xcrun", "--find", "swiftc"], capture_output=True).returncode:
            self.skipTest("no swiftc")
        with tempfile.TemporaryDirectory() as tmp:               # as make-app.sh builds it: main.swift beside the shared file
            shutil.copy(self.APP / "Garrick.swift", Path(tmp) / "main.swift")
            rest = [str(self.APP / n) for n in app_source.names() if n != "Garrick.swift"]
            done = subprocess.run(["xcrun", "swiftc", "-typecheck", str(Path(tmp) / "main.swift")] + rest,
                                  capture_output=True, text=True)
        self.assertEqual(0, done.returncode, done.stderr)


class TestLinksOpenAsChosen(StatusCase):
    """#318: every link the page builds is a file link, and the app opens it
    as the user chose: a hub or a thread's note as its row, anything else in
    macOS's own app, a folder in Finder. A link out of the workspace, or
    through a symlink, opens nothing, by the check Ask's cited records use."""

    SWIFT = REPO / "extras" / "status" / "app" / "Garrick.swift"

    def body(self, name):
        swift = app_source.read(self.SWIFT.parent)
        m = re.search(r"\n(\t)(?:@objc )?func %s\b[^\n]*\{\n(.*?)\n\1\}\n" % re.escape(name), swift, re.S)
        self.assertIsNotNone(m, name)
        return m.group(0)

    def test_a_hub_or_a_threads_note_carries_its_place(self):
        link = status.Links(self.root)
        work = self.root / "Zones" / "Work"
        self.assertEqual(str(work / "Acme Review"), link.place(work / "Acme Review" / "Acme Review.md"))
        self.assertEqual(str(work / "Acme Review/Threads/Pricing"), link.place(work / "Acme Review/Threads/Pricing/Pricing.md"))
        self.assertEqual(str(self.root / "System" / "Setup"), link.place(self.root / "System" / "Setup" / "Setup.md"))
        for other in (work / "Todo.md", work / "Acme Review" / "Notes.md", work / "Acme Review/Threads/Pricing/Rates.md",
                      work / "Inbox", self.root / "Wikis/Meetings/wiki/log.md", self.root / "System" / "rules.md",
                      Path(self._tmp.name).resolve() / "Elsewhere" / "Elsewhere.md"):
            self.assertIsNone(link.place(other), other)
        self.assertEqual('href="%s" data-place="%s"' % (htmllib.escape((work / "Birch Entry/Birch Entry.md").as_uri()),
                                                        htmllib.escape(str(work / "Birch Entry"))),
                         link.attrs(work / "Birch Entry/Birch Entry.md"))
        self.assertEqual('href="%s"' % htmllib.escape((work / "Todo.md").as_uri()), link.attrs(work / "Todo.md"))

    def test_the_inboxes_and_the_wikis_link_their_files_and_folders(self):
        write(self.root / "Zones" / "Work" / "Inbox" / "mail.eml", "From: a@acme.example\n")
        write(self.root / "Wikis" / "Meetings" / "wiki" / "log.md",
              "# Log\n\n- 2026-03-10: [[wiki/sources/260310-acme-kickoff|Acme kick-off]] · Work · acme\n")
        html = self.page()
        inbox = html[html.index("1 item waiting in the inboxes"):]      # the row of Waiting on you now (#593)
        inbox = inbox[:inbox.index("</div>")]
        self.assertIn('href="%s"' % (self.root / "Zones" / "Work" / "Inbox").as_uri(), inbox)    # the folder: Finder opens it
        wikis = html[html.index('id="wikis"'):]
        wikis = wikis[:wikis.index("</details>")]
        self.assertIn('href="%s"' % (self.root / "Wikis/Meetings/wiki/log.md").as_uri(), wikis)
        self.assertIn('href="%s">Acme kick-off</a>' % (self.root / "Wikis/Meetings/wiki/sources/260310-acme-kickoff.md").as_uri(), wikis)
        self.assertNotIn("obsidian", (inbox + wikis).lower())
        self.assertNotIn("data-place", inbox + wikis)

    HANDLER = "/* Every link to a file goes to the host over its bridge (#318)"

    def handler(self):
        js = status.JS
        h = js[js.index(self.HANDLER):]
        return h[:h.index("},true);") + 8]

    def test_the_page_hands_every_file_link_to_the_host(self):
        """The app shows the page with read access to System/generated/ alone,
        so WebKit drops a navigation to any other file before the app hears
        of it: every file link, and the graph's double-click, goes over the
        bridge instead, with its place where it has one."""
        handler = self.handler()
        self.assertIn("if(!host||e.defaultPrevented||e.button!==0)return;", handler)    # a browser follows the link; a handler before it keeps it
        self.assertIn("closest('a[href]')", handler)
        self.assertIn("/^file:/i.test(a.getAttribute('href')||'')", handler)              # as written: "#checks" stays on the page
        self.assertIn("host.postMessage({open:a.href,place:a.dataset.place||undefined})", handler)
        self.assertTrue(handler.endswith("},true);"))                                   # capture: heard wherever the link sits
        self.assertIn("hb.postMessage({open:h.n.u,place:h.n.pl||undefined})", status.GRAPH_JS)      # with its place
        nodes = {n["n"]: n for n in graph_data(self.page())["nodes"]}
        self.assertEqual(str(self.root / "Zones/Work/Acme Review/Threads/Pricing"), nodes["Pricing"]["pl"])
        self.assertEqual(str(self.root / "Zones/Work/Acme Review"), nodes["Acme Review"]["pl"])
        self.assertNotIn("pl", nodes["dana-whitlock"] if "dana-whitlock" in nodes else nodes["Dana Whitlock"])

    def test_the_app_opens_a_link_as_chosen(self):
        swift = app_source.read(self.SWIFT.parent)
        # The window's lists hand a link to follow() (0.97.0, P7b): the Todo tab's and the Status tab's, as the page's links did
        self.assertIn("todo.open = { [weak app] url, place in app?.follow(url, place: place) }", swift)
        self.assertIn("self?.app?.follow(url) }", swift)
        self.assertNotIn("decidePolicyFor nav: WKNavigationAction", swift)
        follow = self.body("follow")
        self.assertLess(follow.index("if openJobLog(url) { return }"), follow.index("if url.isFileURL { return openLink(url, place: place) }"))
        self.assertIn('if ["http", "https"].contains(url.scheme?.lowercased() ?? "") { NSWorkspace.shared.open(url) }', follow)
        self.assertNotIn("obsidian", follow.lower())
        self.assertNotIn("a.href='file:///garrick-check'", swift)                  # --check is retired with the page
        opened = self.body("openLink")
        self.assertIn("guard let file = workspaceFile(url,", opened)                     # the one check, before anything opens
        self.assertIn("openAsRow([", opened)                                             # a note with its place: as its row
        self.assertIn("openChecked(file)", opened)                                       # anything else: macOS's own app, Finder for a folder
        self.assertLess(opened.index("workspaceFile("), opened.index("openAsRow(["))
        self.assertIn('case "note": return "Open the note"', self.body("label"))
        run = self.body("run")
        self.assertIn("let file = workspaceFile(url,", run)                              # the note's action too: nothing outside
        self.assertIn("return openChecked(file)", run)
        checked = self.body("openChecked")
        self.assertLess(checked.index("if runsSomething(file) {"), checked.index("return NSWorkspace.shared.open(file)"))
        self.assertIn("activateFileViewerSelecting([file])", checked)                    # shown, never run
        self.assertEqual(1, swift.count("NSWorkspace.shared.open(file)"))                 # the one place a workspace file opens
        self.assertNotIn("obsidian", swift.split("lazy var iconJSON", 1)[1].split("}()", 1)[0])

    def compile(self, name, source):
        import subprocess
        if subprocess.run(["xcrun", "--find", "swiftc"], capture_output=True).returncode:
            self.skipTest("no swiftc")
        harness = Path(self._tmp.name) / name
        harness.mkdir()
        (harness / "main.swift").write_text(source, encoding="utf-8")
        built = subprocess.run(["xcrun", "swiftc", "-o", str(harness / "check"), str(harness / "main.swift")],
                               capture_output=True, text=True)
        self.assertEqual(0, built.returncode, built.stderr)
        return harness / "check"

    @unittest.skipUnless(sys.platform == "darwin" and shutil.which("xcrun"), "needs the Swift compiler")
    def test_a_file_that_could_run_something_is_shown_in_finder_instead(self):
        """runsSomething() itself, on real files: an app or package, an alias,
        a web or file location, a script or anything executable."""
        import subprocess
        check = self.compile("runs", "import AppKit\nimport UniformTypeIdentifiers\n" + self.body("runsSomething").strip("\n").replace("\n\t", "\n")
                             + "\nlet d = URL(fileURLWithPath: CommandLine.arguments[1])\n"
                             "let target = d.appendingPathComponent(\"Proj.md\")\n"
                             "let mark = try! target.bookmarkData(options: .suitableForBookmarkFile, includingResourceValuesForKeys: nil, relativeTo: nil)\n"
                             "try! URL.writeBookmarkData(mark, to: d.appendingPathComponent(\"alias.md\"))\n"
                             "for n in CommandLine.arguments.dropFirst(2) { print(n + \" \" + (runsSomething(d.appendingPathComponent(n)) ? \"shown\" : \"opens\")) }\n")
        d = Path(self._tmp.name).resolve() / "kinds"
        flat = ("run.command", "x.fileloc", "y.webloc", "w.inetloc", "z.terminal", "s.sh", "b.jar", "c.scpt", "tool.py",
                "setup.pkg", "disk.dmg", "wifi.mobileconfig", "do.shortcut", "page.html", "page.htm", "page.xhtml",
                "saved.webarchive", "flat.workflow")
        for n in flat + ("Proj.md", "data.json", "deck.pptx", "rates.csv"):
            write(d / n, "x\n")
        (d / "Evil.app" / "Contents" / "MacOS").mkdir(parents=True)
        (d / "a.workflow" / "Contents").mkdir(parents=True)
        (d / "Many.mpkg" / "Contents").mkdir(parents=True)
        (d / "Folder").mkdir()
        write(d / "Notes.rtfd" / "TXT.rtf", "{\\rtf1 x}\n")                      # a document package opens as a document
        shown = list(flat) + ["Evil.app", "a.workflow", "Many.mpkg", "alias.md"]
        opens = ["Proj.md", "data.json", "deck.pptx", "rates.csv", "Folder", "Notes.rtfd"]
        done = subprocess.run([str(check), str(d)] + shown + opens, capture_output=True, text=True, timeout=60)
        self.assertEqual(0, done.returncode, done.stderr)
        self.assertEqual(["%s shown" % n for n in shown] + ["%s opens" % n for n in opens], done.stdout.splitlines())

    @unittest.skipUnless(sys.platform == "darwin" and shutil.which("xcrun"), "needs the Swift compiler")
    def test_a_real_click_on_a_file_link_reaches_the_app_over_the_bridge(self):
        """The page in a WKWebView set up as the app sets it up, read access to
        its own folder alone, and a real mouse click on a link to a file
        elsewhere: the page's handler hands it over the bridge, where WebKit
        alone would have dropped it."""
        import subprocess
        check = self.compile("click", r"""
import AppKit
import WebKit
setvbuf(stdout, nil, _IONBF, 0)
class D: NSObject, NSApplicationDelegate, WKNavigationDelegate, WKScriptMessageHandler {
  var web: WKWebView!; var win: NSWindow!
  func userContentController(_ c: WKUserContentController, didReceive m: WKScriptMessage) {
    if let b = m.body as? [String: Any], let u = b["open"] as? String { print("open " + u + " " + (b["place"] as? String ?? "-")) }
  }
  func applicationDidFinishLaunching(_ n: Notification) {
    let c = WKWebViewConfiguration()
    c.userContentController.add(self, name: "garrick")
    web = WKWebView(frame: NSRect(x: 0, y: 0, width: 400, height: 300), configuration: c)
    web.navigationDelegate = self
    win = NSWindow(contentRect: NSRect(x: -5000, y: -5000, width: 400, height: 300), styleMask: [.titled], backing: .buffered, defer: false)
    win.contentView = web; win.orderFront(nil)
    let page = URL(fileURLWithPath: CommandLine.arguments[1])
    web.loadFileURL(page, allowingReadAccessTo: page.deletingLastPathComponent())
  }
  func webView(_ w: WKWebView, didFinish n: WKNavigation!) {
    print("loaded")
    for (i, y) in [50.0, 150.0, 250.0].enumerated() {
      DispatchQueue.main.asyncAfter(deadline: .now() + 0.5 + Double(i)) {
        for t in [NSEvent.EventType.leftMouseDown, .leftMouseUp] {
          let ev = NSEvent.mouseEvent(with: t, location: NSPoint(x: 200, y: y), modifierFlags: [], timestamp: ProcessInfo.processInfo.systemUptime,
                                      windowNumber: self.win.windowNumber, context: nil, eventNumber: 0, clickCount: 1, pressure: 1)!
          if t == .leftMouseDown { self.web.mouseDown(with: ev) } else { self.web.mouseUp(with: ev) }
        }
      }
    }
    DispatchQueue.main.asyncAfter(deadline: .now() + 4.5) { exit(0) }
  }
  func webView(_ w: WKWebView, decidePolicyFor nav: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
    if nav.request.url?.lastPathComponent == "page.html" { return decisionHandler(.allow) }
    print("navigation " + (nav.request.url?.absoluteString ?? ""))
    decisionHandler(.cancel)
  }
}
let app = NSApplication.shared
let d = D()
app.delegate = d
app.setActivationPolicy(.accessory)
DispatchQueue.main.asyncAfter(deadline: .now() + 20) { exit(3) }
app.run()
""")
        page = Path(self._tmp.name).resolve() / "generated" / "page.html"
        note = self.root / "Zones/Work/Acme Review/Threads/Pricing/Pricing.md"
        todo = self.root / "Zones/Work/Todo.md"
        link = status.Links(self.root)
        write(page, '<!DOCTYPE html><html><body style="margin:0">'
              '<a style="display:block;height:100px" %s>Pricing</a><a style="display:block;height:100px" %s>Todo</a>'
              '<a style="display:block;height:100px" href="#t" id="t">On the page</a>'
              '<script>var host=window.webkit&&window.webkit.messageHandlers&&window.webkit.messageHandlers.garrick;\n%s</script>'
              '</body></html>' % (link.attrs(note), link.attrs(todo), self.handler()))
        done = subprocess.run([str(check), str(page)], capture_output=True, text=True, timeout=60)
        if "loaded" not in done.stdout:
            self.skipTest("no window server to load the page in (%s)" % done.returncode)
        said = done.stdout.splitlines()
        self.assertEqual("loaded", said[0])
        opened = sorted(l for l in said[1:] if l.startswith("open "))
        self.assertEqual(sorted(["open %s %s" % (note.as_uri(), note.parent), "open %s -" % todo.as_uri()]), opened,
                         done.stdout + done.stderr)         # both file links over the bridge, the note with its place
        self.assertFalse([l for l in said if "#t" in l and l.startswith("open")])   # a link on the page stays on it
        self.assertFalse([l for l in said if l.startswith("navigation file:") and "#t" not in l])   # no file navigation

    # Where `obsidian://` may stand in what Garrick ships (#318, #747): the code
    # that reads links, and the text that says what is read. Nothing writes one.
    OBSIDIAN_READERS = {
        "template/System/tools/check.py": "reads links: the wall check, and the warning about a live note",
        "template/System/tools/fade.py": "reads links, and points them at a page that faded",
        "template/System/tools/nurture.py": "reads the links check.py warns about, and writes each as a link to its file, on a yes",
        "update.py": "resolves a link when it sorts a finding, and rewrites the old ones once",
        "docs/enforced.md": "frozen: what the wall check reads",
        "docs/principles.md": "says what the wall check reads, as enforced.md does",
        "CHANGELOG.md": "history: what an earlier release did",
    }

    def test_nothing_garrick_ships_writes_an_obsidian_link(self):
        """#318's grep, over the whole tree (#747): every file the repository
        ships, extras/mods included, holds obsidian:// only where links are
        read, never where one is made. tests/ is the readers' own tests and the
        walls' forms."""
        found = set()
        skip = {".git", "node_modules", "__pycache__", "tests", ".claude"}
        for top in sorted(REPO.iterdir()):
            if top.name in skip or top.name.startswith("control-"):
                continue
            files = [top] if top.is_file() else [f for f in top.rglob("*") if f.is_file() and not skip & set(f.relative_to(REPO).parts)]
            for f in files:
                if f.name == "release-hashes.json":
                    continue                      # fingerprints, not text
                if b"obsidian://" in f.read_bytes():
                    found.add(f.relative_to(REPO).as_posix())
        self.assertEqual(set(), found - set(self.OBSIDIAN_READERS), "writes an obsidian:// link")
        self.assertIn("template/System/tools/check.py", found)       # the readers still read
        self.assertIn("template/System/tools/fade.py", found)
        self.assertFalse([f for f in found if f.startswith("extras/")])   # the band and the page write none

    @unittest.skipUnless(sys.platform == "darwin" and shutil.which("xcrun"), "needs the Swift compiler")
    def test_a_link_out_of_the_workspace_or_through_a_symlink_opens_nothing(self):
        """workspaceFile() itself, compiled on its own and run on real paths."""
        import subprocess
        if subprocess.run(["xcrun", "--find", "swiftc"], capture_output=True).returncode:
            self.skipTest("no swiftc")
        fn = self.body("workspaceFile").strip("\n").replace("\n\t", "\n")
        harness = Path(self._tmp.name) / "harness"
        harness.mkdir()
        (harness / "main.swift").write_text(
            "import Foundation\nlet workspace = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)\n"
            "func toast(_ s: String) { print(\"toast: \" + s) }\n" + fn + "\n"
            "for u in CommandLine.arguments.dropFirst(2) { print(workspaceFile(URL(string: u)!, said: \"refused\") == nil ? \"refused\" : \"opens\") }\n",
            encoding="utf-8")
        built = subprocess.run(["xcrun", "swiftc", "-o", str(harness / "check"), str(harness / "main.swift")],
                               capture_output=True, text=True)
        self.assertEqual(0, built.returncode, built.stderr)
        base = Path(self._tmp.name).resolve()
        outside = base / "Elsewhere"
        write(outside / "secret.md", "# Not the workspace's\n")
        pricing = self.root / "Zones/Work/Acme Review/Threads/Pricing"
        os.symlink(str(outside / "secret.md"), str(pricing / "Linked.md"))         # a note that is a link out
        os.symlink(str(outside), str(self.root / "Zones" / "Work" / ".shared"))      # a folder that is one
        os.symlink(str(pricing / "Pricing.md"), str(pricing / "Alias.md"))          # a link to a note inside: still a link
        os.symlink(str(self.root / "Zones/Work/Acme Review"), str(self.root / "Zones/Work/Shortcut"))   # a folder link inside
        cases = [
            ((pricing / "Pricing.md").as_uri(), "opens"),
            ((self.root / "Zones/Work/Inbox").as_uri(), "opens"),                    # a folder of the workspace
            ((pricing / "Linked.md").as_uri(), "refused"),
            ((pricing / "Alias.md").as_uri(), "refused"),
            ((self.root / "Zones/Work/.shared/secret.md").as_uri(), "refused"),      # through a symlinked folder, out
            ((self.root / "Zones/Work/Shortcut/Acme Review.md").as_uri(), "refused"),   # through one that stays inside: still through a link
            ((outside / "secret.md").as_uri(), "refused"),
            ((self.root / "Zones/Work/../../Elsewhere/secret.md").as_uri(), "refused"),
            ((self.root / "Zones/Work/Gone.md").as_uri(), "refused"),                 # not there any more
            (self.root.as_uri(), "refused"),                                          # the root itself is no file of it
            ("https://example.com/x.md", "refused"),
        ]
        done = subprocess.run([str(harness / "check"), str(self.root)] + [u for u, _ in cases], capture_output=True, text=True)
        self.assertEqual(0, done.returncode, done.stderr)
        said = [l for l in done.stdout.splitlines() if not l.startswith("toast: ")]
        self.assertEqual([want for _, want in cases], said, list(zip([u for u, _ in cases], said)))
        self.assertEqual(said.count("refused"), done.stdout.count("toast: refused"))      # every refusal says so


class TestDriftRows(StatusCase):
    """#323: a published file that drifted leads, from Needs attention, to its
    project's or thread's row, says which copy changed and when, and offers
    Show both, which the app answers only for the two copies drift.json names."""

    SWIFT = REPO / "extras" / "status" / "app" / "Garrick.swift"
    body = TestLinksOpenAsChosen.body

    def drift(self, *files):
        write(self.root / "System" / "generated" / "drift.json", json.dumps({"files": list(files)}))

    def rows(self, html):
        start = html.index('<div class="attn" id="notices">')
        return html[start:html.index("</details>", start)]

    def test_a_drift_row_leads_to_its_project_or_thread_and_offers_show_both(self):
        self.drift({"zone": "Work", "project": "Acme Review", "file": "261007 - Business case.xlsx", "state": "drifted",
                    "here": "Zones/Work/Acme Review/Deliverables/261007 - Business case.xlsx",
                    "shared": "Zones/Work/.shared/team/Acme/Business case.xlsx",
                    "here_changed": "2026-10-07", "shared_changed": "2026-10-30", "newer": "shared"},
                   {"zone": "Work", "project": "Acme Review", "file": "Threads/Pricing/Rates.csv", "state": "missing"},
                   {"zone": "Work", "project": "Birch Entry", "thread": "Gone", "file": "Old.docx", "state": "unread"})
        html = self.page()
        rows = self.rows(html)
        self.assertIn("Acme Review: 261007 - Business case.xlsx: the shared copy changed on 30 Oct, after the copy here (7 Oct)", rows)
        hrefs = re.findall(r'<a href="([^"]*)"', rows)
        self.assertNotIn("#threads", hrefs)                     # no row leads to the card alone
        for target in ("row-work-acme-review", "row-work-acme-review-pricing", "row-work-birch-entry-gone"):
            self.assertIn("#" + target, hrefs)
        self.assertIn('id="row-work-acme-review"', html)        # the project's row, and its thread's, are there to lead to
        self.assertIn('id="row-work-acme-review-pricing"', html)
        self.assertNotIn('id="row-work-birch-entry-gone"', html)
        go = [json.loads(htmllib.unescape(g)) for g in re.findall(r'data-go="([^"]*)"', rows)]
        self.assertEqual({"row": "row-work-birch-entry-gone", "up": "row-work-birch-entry"}, go[2])   # no such row: its project's
        reveal = re.findall(r'data-reveal="([^"]*)"', rows)
        self.assertEqual([{"zone": "Work", "project": "Acme Review", "thread": "", "file": "261007 - Business case.xlsx"}],
                         [json.loads(htmllib.unescape(r)) for r in reveal])   # only with both copies named, and no path in it
        self.assertIn('class="act apponly" type="button" data-reveal=', rows)

    def test_the_page_opens_the_row_and_asks_the_host_to_show_both(self):
        js = status.JS
        go = js[js.index("/* A drifted file's line in Needs attention (#323)"):]
        go = go[:go.index("say('Showing both copies in Finder…')")]
        self.assertIn("document.getElementById(g.row)||document.getElementById(g.up)", go)
        self.assertIn("StatusTab(sec.id.slice(4))", go)
        self.assertIn(".pchev[data-sub=", go)                    # a thread folded under its project is unfolded
        self.assertIn("l.focus({preventScroll:true})", go)
        self.assertIn("ThreadRows.open(row)", go)                # and its card opens: focus only lights the row now, a click or a key opens it
        self.assertIn("host.postMessage({reveal:q})", go)

    def test_the_app_shows_only_the_two_copies_drift_json_names(self):
        reveal = self.body("revealBoth")
        self.assertIn("guard let (here, shared) = driftCopies(row)", reveal)
        self.assertIn("selectFile(copy.path, inFileViewerRootedAtPath:", reveal)    # Finder selects them; nothing is opened
        self.assertNotIn("NSWorkspace.shared.open", reveal)
        copies = self.body("driftCopies")
        self.assertIn('generated.appendingPathComponent("drift.json")', copies)
        self.assertIn('f["state"] as? String == "drifted"', copies)
        self.assertIn("workspaceFile(workspace.appendingPathComponent(here)", copies)    # the copy here, as any link
        self.assertIn('let share = root + "/Zones/" + zone + "/.shared/"', copies)       # the shared one only through .shared/
        self.assertIn("model.reveal = { [weak self] row in self?.app?.revealBoth(row) }", app_source.read(self.SWIFT.parent))   # the Status tab's button

    @unittest.skipUnless(sys.platform == "darwin" and shutil.which("xcrun"), "needs the Swift compiler")
    def test_show_both_refuses_anything_but_the_rows_two_copies(self):
        """driftCopies() and workspaceFile(), compiled on their own and run on real paths."""
        import subprocess
        if subprocess.run(["xcrun", "--find", "swiftc"], capture_output=True).returncode:
            self.skipTest("no swiftc")
        fns = "\n".join(self.body(n).strip("\n").replace("\n\t", "\n") for n in ("workspaceFile", "driftCopies"))
        harness = Path(self._tmp.name) / "harness"
        harness.mkdir()
        (harness / "main.swift").write_text(
            "import Foundation\nlet workspace = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)\n"
            "let generated = workspace.appendingPathComponent(\"System/generated\", isDirectory: true)\n"
            "func toast(_ s: String) { print(\"toast\") }\n" + fns + "\n"
            "for f in CommandLine.arguments.dropFirst(2) {\n"
            "  let row = [\"zone\": \"Work\", \"project\": \"Acme Review\", \"thread\": \"\", \"file\": f]\n"
            "  if let (a, b) = driftCopies(row) { print(a.path + \" | \" + b.path) } else { print(\"refused\") }\n}\n",
            encoding="utf-8")
        built = subprocess.run(["xcrun", "swiftc", "-o", str(harness / "check"), str(harness / "main.swift")], capture_output=True, text=True)
        self.assertEqual(0, built.returncode, built.stderr)
        cloud = Path(self._tmp.name).resolve() / "Cloud"
        write(cloud / "Acme" / "Business case.xlsx", "theirs")
        write(cloud / "Acme" / "Secret.xlsx", "theirs")
        (self.root / "Zones" / "Work" / ".shared").mkdir()
        os.symlink(str(cloud), str(self.root / "Zones" / "Work" / ".shared" / "team"))
        mine = self.root / "Zones/Work/Acme Review/Deliverables"
        write(mine / "Business case.xlsx", "ours")
        os.symlink(str(cloud / "Acme" / "Secret.xlsx"), str(mine / "Linked.xlsx"))
        row = lambda f, here, shared, state="drifted": {"zone": "Work", "project": "Acme Review", "file": f, "state": state,
                                                       "here": here, "shared": shared}
        D = "Zones/Work/Acme Review/Deliverables/"
        self.drift(row("good", D + "Business case.xlsx", "Zones/Work/.shared/team/Acme/Business case.xlsx"),
                   row("behind", D + "Business case.xlsx", "Zones/Work/.shared/team/Acme/Business case.xlsx", "behind"),
                   row("climbs", D + "Business case.xlsx", "Zones/Work/.shared/team/../../../Elsewhere/x.xlsx"),
                   row("not-shared", D + "Business case.xlsx", "Zones/Work/Acme Review/Deliverables/Business case.xlsx"),
                   row("absolute", D + "Business case.xlsx", str(cloud / "Acme" / "Business case.xlsx")),
                   row("other-zone", D + "Business case.xlsx", "Zones/Personal/.shared/team/Acme/Business case.xlsx"),
                   row("here-linked", D + "Linked.xlsx", "Zones/Work/.shared/team/Acme/Business case.xlsx"),
                   row("here-elsewhere", "Zones/Work/Birch Entry/Birch Entry.md", "Zones/Work/.shared/team/Acme/Business case.xlsx"),
                   row("gone", D + "Business case.xlsx", "Zones/Work/.shared/team/Acme/Gone.xlsx"))
        names = ["good", "behind", "climbs", "not-shared", "absolute", "other-zone", "here-linked", "here-elsewhere", "gone", "unlisted"]
        done = subprocess.run([str(harness / "check"), str(self.root)] + names, capture_output=True, text=True)
        self.assertEqual(0, done.returncode, done.stderr)
        said = [l for l in done.stdout.splitlines() if l != "toast"]
        here, shared = said[0].split(" | ")
        self.assertEqual(((mine / "Business case.xlsx").resolve(), self.root / "Zones/Work/.shared/team/Acme/Business case.xlsx"),
                         (Path(here).resolve(), Path("/private" + shared if shared.startswith("/var/") else shared)))   # the share as named
        self.assertEqual(["refused"] * 9, said[1:], list(zip(names, said)))
        self.assertEqual(9, done.stdout.splitlines().count("toast"))


@unittest.skipUnless(fixtures.HAVE_GIT, "git is not installed")
class TestCheckChipFix(StatusCase):
    """#179: a `check` chip's Fix runs Nurture's own mechanical fix, and the
    chip is gone once the page rebuilds. Real tools, a real repository."""

    rows, row = TestOpensOnTheWork.rows, TestOpensOnTheWork.row

    def setUp(self):
        super().setUp()
        env = mock.patch.dict(os.environ, dict({k: v for k, v in fixtures.GIT_ENV.items() if k.startswith("GIT_")},
                                               GARRICK_JOBS_DIR=str(self.jobs)))
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("GIT_DIR", None)
        os.environ.pop("GARRICK_HEADLESS", None)
        shutil.copytree(REPO / "template" / "System" / "tools", self.root / "System" / "tools",
                        ignore=shutil.ignore_patterns("__pycache__"))
        self.work = self.root / "Zones" / "Work"
        self.note = self.work / "Birch Entry" / "Threads" / "Market Sizing" / "Market Sizing.md"
        self.note.write_text(self.note.read_text(encoding="utf-8").replace("status: active", "status: ongoing"), encoding="utf-8")
        shutil.rmtree(self.work / ".git")
        fixtures.git(self.work, "init", "-q")
        fixtures.git(self.work, "add", "-A")
        fixtures.git(self.work, "-c", "core.hooksPath=" + os.devnull, "commit", "-q", "-m", "start")

    def test_fix_clears_the_chip_once_the_rebuild_finishes(self):
        row = self.row(self.page(), "Market Sizing")
        self.assertIn('class="chip tchip check late"', row)
        self.assertIn("Its status says “ongoing”, a word no tool reads", row)
        self.assertIn("Change it to <code>active</code>, the word every tool reads.", row)
        act = re.search(r'<button class="act primary tacts" type="button" data-act="([^"]+)"[^>]*>Fix</button>', row)
        req = json.loads(htmllib.unescape(act.group(1)))
        self.assertEqual({"verb": "fix", "zone": "Work", "file": "Birch Entry/Threads/Market Sizing/Market Sizing.md"}, req)
        self.assertIn("fix", status.ZONE_VERBS)                       # shown running, and its zone held, while it works
        spec = importlib.util.spec_from_file_location("page_action_for_fix", REPO / "extras" / "status" / "page_action.py")
        page_action = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(page_action)
        said = page_action.act(self.root, req)
        self.assertIn("Fixed: ", said)
        self.assertIn("status: active", self.note.read_text(encoding="utf-8"))
        self.assertEqual("", fixtures.git(self.work, "status", "--porcelain").strip())      # committed, in the zone
        self.assertEqual(2, len(fixtures.git(self.work, "log", "--format=%h").split()))
        row = self.row(self.page(), "Market Sizing")
        self.assertNotIn("tchip", row)
        with self.assertRaises(page_action.Refused):                   # a second click finds nothing left to fix
            page_action.act(self.root, req)



class TestMemorySettings(StatusCase):
    """Settings › Manage older material (#108, #227): fade.py's settings drawn
    as they are, kinds and all: per wiki its switch, its kinds' months and one
    line of counts; the rest under one closed Advanced. A stand-in fade.py,
    since the real one is graded oblivion's and has its own tests."""

    def setUp(self):
        super().setUp()
        fixtures.write_fade_stub(self.root)

    def section(self, html=None):
        html = html or self.page()
        start = html.index('<section class="setsec apponly" id="memory-settings">')
        return html[start:html.index("</section>", start)]

    def test_the_defaults_as_fade_has_them(self):
        sec = self.section()
        self.assertIn('<input type="checkbox" data-mwikion="Meetings" checked', sec)
        self.assertIn('<input type="checkbox" data-mwikion="Knowledge" checked', sec)
        self.assertEqual(["meetings", "reading", "reference"], re.findall(r'data-mkind="([a-z]+)"', sec))
        meetings = sec[sec.index('data-mkind="meetings"'):sec.index('data-mkind="reading"')]
        self.assertIn('data-mwiki="Meetings"', meetings)
        self.assertIn('data-mk="dormant" min="1" max="240" value="6"', meetings)
        self.assertIn('data-mk="archived" min="1" max="240" value="18"', meetings)
        self.assertIn('<input type="checkbox" data-mk="never" aria-label', meetings)
        reference = sec[sec.index('data-mkind="reference"'):]
        self.assertIn('<input type="checkbox" data-mk="never" checked', reference)          # archived: never
        self.assertRegex(reference, r'data-mk="archived"[^>]*disabled>')
        advanced = sec[sec.index('<details class="madv"><summary>More choices</summary>'):]
        self.assertIn('data-mtypes="[&quot;meeting&quot;, &quot;email&quot;]"', meetings)      # each kind's lists, kept off the page (#683)
        self.assertNotIn("textarea", sec)
        self.assertEqual(4, len(re.findall(r'data-mpin="[a-z]+" checked', advanced)))
        self.assertIn('<input type="checkbox" id="m-wake" checked aria-label="Suggest bringing a page back when new work links to it">', advanced)
        self.assertIn('<input type="checkbox" id="m-reach" checked aria-label="A search also reads dormant pages">', advanced)
        self.assertIn('<input type="checkbox" id="m-night" checked', advanced)
        self.assertIn('id="m-min" min="1" max="1000" value="10"', advanced)
        self.assertIn('<p class="mcount"><span data-mc="line">Meetings: 40 working · 12 dormant · 5 archived. 7 pages would move.'
                      '</span> <button class="act sm" type="button" data-request="what would fade in Meetings"', sec)       # no list written yet: no link
        self.assertIn("Knowledge: ", sec)
        self.assertNotIn('class="hint msaid"', sec)            # a fade.py older than its sentences: no rule worded here in its place

    def test_what_was_saved_is_shown(self):
        write(self.root / "System" / "garrick-settings.json", json.dumps({"memory": {
            "wikis": {"Knowledge": False}, "reach": "working", "wake": False, "nightly": {"min": 25},
            "kinds": {"board meetings": {"wiki": "Meetings", "types": ["meeting"], "domains": ["board.example"],
                                          "dormant": 12, "archived": None}}}}))
        sec = self.section()
        self.assertEqual(["board meetings"], re.findall(r'data-mkind="([^"]+)"', sec))      # whatever kinds fade.py returns
        self.assertIn('data-mdomains="[&quot;board.example&quot;]"', sec)
        self.assertIn('<input type="checkbox" data-mwikion="Knowledge" aria-label', sec)
        self.assertIn('<input type="checkbox" id="m-reach" aria-label', sec)                # working only: not ticked
        self.assertIn('<input type="checkbox" id="m-wake" aria-label', sec)
        self.assertIn('id="m-min" min="1" max="1000" value="25"', sec)
        self.assertIn("2 pages would move.</span>", sec)                                   # 24 // 12, never archived, no waking
        self.assertRegex(sec, r'data-mc="line">Knowledge: [^<]* · off</span>')

    def test_left_out_without_fade_and_said_when_it_fails(self):
        os.remove(str(self.root / "System" / "tools" / "fade.py"))
        html = self.page()
        self.assertNotIn('id="memory-settings"', html)
        self.assertIn('id="settings"', html)
        write(self.root / "System" / "tools" / "fade.py", "def settings(root):\n    raise RuntimeError('no')\n"
                                                           "def counts(root, memory=None):\n    return {}\n")
        sec = self.section()
        self.assertIn("did not give its settings (RuntimeError)", sec)
        self.assertNotIn('id="m-prev"', sec)
        write(self.root / "System" / "tools" / "fade.py", "import nothing_by_this_name\n")
        self.assertNotIn('id="memory-settings"', self.page())

    def test_the_form_reads_back_into_fades_keys_and_counts_again(self):
        for key in ("wikis", "kinds", "pins", "wake", "reach", "nightly", "dormant", "archived", "types", "domains", "min"):
            self.assertIn(key, status.MEMORY_JS)
        self.assertIn("window.GarrickMemory=", status.MEMORY_JS)
        self.assertIn("host.postMessage({act:{verb:'memory-preview',memory:request()}})", status.MEMORY_JS)
        self.assertIn("window.GarrickReadsMemory", status.MEMORY_JS)          # only where the host answers it
        self.assertIn("types:kept(f,'mtypes'),domains:kept(f,'mdomains')", status.MEMORY_JS)   # the lists, sent back as they were (#683)
        self.assertIn("reach:document.getElementById('m-reach').checked?'dormant':'working'", status.MEMORY_JS)
        self.assertIn("if(m){q.memory=M.request();M.saved()}", status.JS)     # sent with the rest when Settings closes
        page = self.page()
        self.assertIn(status.MEMORY_CSS.strip()[:60], page)
        self.assertEqual(1, page.count('id="memory-settings"'))
        self.assertIn("window.GarrickMemory=", page)

    def test_the_page_and_its_script_say_the_counts_alike(self):
        c = {"on": True, "working": 3, "dormant": 2, "archived": 1, "to_dormant": 0, "to_archive": 4, "to_wake": 0}
        self.assertEqual("Meetings: 3 working · 2 dormant · 1 archived. 4 pages would move.", status.memory_said("Meetings", c))
        self.assertEqual("Meetings: 3 working · 2 dormant. No page would move.",
                         status.memory_said("Meetings", dict(c, to_archive=0, archived=0)))
        self.assertEqual("Meetings: 3 working · 2 dormant · 1 archived · off", status.memory_said("Meetings", dict(c, on=False)))
        for words in ("' working · '", "' dormant'", "' archived'", "' · off'", "' would move.'", "'. No page would move.'"):
            self.assertIn(words, status.MEMORY_JS)
        self.assertIn("textContent", status.MEMORY_JS)
        self.assertNotIn("innerHTML", status.MEMORY_JS)

    def test_the_choices_and_a_count_with_the_rest_behind_advanced(self):
        sec = htmllib.unescape(self.section())
        self.assertIn('<p class="setlede">Old pages leave everyday answers when you approve it. Nothing is deleted.</p>', sec)   # #681
        shown = sec[:sec.index('<details class="madv">')]
        for gone in ("Put aside: out of the index", "Closing Settings saves the rules below", "msteps", "mgradesay",
                     "Active work is never put aside", 'data-mpin=', 'id="m-wake"', 'id="m-reach"', 'id="m-night"',
                     'data-mk="types"', "The full list, every page with why"):
            self.assertNotIn(gone, shown)                                       # in the docs, or under Advanced
        self.assertEqual(1, sec.count('<details class="madv">'))                # one Advanced, closed
        self.assertNotIn('<details class="madv" open', sec)
        order = [sec.index(x) for x in ('data-mwikion="Meetings"', 'data-mkind="meetings"', '<p class="mcount">', 'data-mwikion="Knowledge"',
                                        '<details class="madv">', 'data-mpin=', 'id="m-wake"', 'id="m-reach"', 'id="m-night"')]
        self.assertEqual(sorted(order), order)

    def test_one_word_for_each_grade_said_once_and_no_other_words_for_them(self):
        sec = htmllib.unescape(self.section())
        visible = re.sub(r"<[^>]+>", " ", sec[:sec.index('id="help-memory"')] + sec[sec.index("</p>", sec.index('id="help-memory"')):])
        self.assertEqual(1, visible.count("Old pages leave everyday answers when you approve it. Nothing is deleted."))   # #681
        for old in ("leave the index", "next pass moves", "nothing to move", "Put aside"):
            self.assertNotIn(old, sec)
        self.assertIn("Meetings: let old pages become dormant", sec)

    def test_a_count_with_something_to_move_has_a_review_button_and_one_without_has_none(self):
        sec = self.section()
        meetings = sec.split('data-mw="Meetings"', 1)[1].split('data-mw="Knowledge"', 1)[0]
        self.assertRegex(meetings, r'<button class="act sm" type="button" data-request="what would fade in Meetings" data-folder="[^"]+" '
                                   r'title="[^"]*">Review them</button>')
        write(self.root / "System" / "garrick-settings.json", json.dumps({"memory": {"wikis": {"Meetings": False}}}))
        off = self.section().split('data-mw="Meetings"', 1)[1].split('data-mw="Knowledge"', 1)[0]
        self.assertNotIn("data-request", off)                                           # nothing would move: no button
        self.assertIn("review(!changed)", status.MEMORY_JS)                             # an unsaved change hides it, an undone or saved one shows it: the list is the saved one
        self.assertNotIn("host.postMessage({act:{verb:'fade", status.MEMORY_JS)         # it never fades anything itself

    def test_more_choices_holds_the_four_rows_under_one_line_and_asks_for_nothing_technical(self):
        sec = self.section()
        self.assertNotIn('<details class="madv" open', sec)                              # closed
        more = htmllib.unescape(sec[sec.index('<details class="madv">'):])
        self.assertIn("<summary>More choices</summary>", more)
        self.assertIn("A page stays working, however old, while:", more)
        labels = re.findall(r'<label class="launcher-choice"[^>]*><span>([^<]+)</span></label>', more)
        self.assertEqual(["a live thread links to it", "the notes of a live project link to it", "an open action links to it",
                          "you pinned it", "Suggest bringing a page back when new work links to it", "A search also reads dormant pages"], labels)
        self.assertRegex(more, r'Tell me in the morning summary when <input type="number" id="m-min"[^>]*value="10"[^>]*> or more pages are due')
        for word in ("Page types", "Page domains", "frontmatter", "Advanced", "pinned: true", "Which pages each kind takes"):
            self.assertNotIn(word, sec)

    def form(self, sec, reach_ticked=None):
        """What MEMORY_JS sends from this markup when Settings closes, run in node with each kind's row as the page drew it."""
        node = shutil.which("node")
        if not node:
            self.skipTest("no node")
        kinds = []
        for part in sec.split('<div class="mkind" ')[1:]:
            m = re.match(r'data-mkind="([^"]+)" data-mwiki="([^"]+)" data-mtypes="([^"]*)" data-mdomains="([^"]*)">', part)
            body = part                                         # up to the next kind's row: its own fields come first
            kinds.append({"mkind": htmllib.unescape(m.group(1)), "mwiki": m.group(2), "mtypes": htmllib.unescape(m.group(3)),
                          "mdomains": htmllib.unescape(m.group(4)),
                          "d": re.search(r'data-mk="dormant"[^>]*value="(\d+)"', body).group(1),
                          "a": re.search(r'data-mk="archived"[^>]*value="(\d+)"', body).group(1),
                          "n": bool(re.search(r'data-mk="never" checked', body))})
        ticked = ('id="m-reach" checked' in sec) if reach_ticked is None else reach_ticked
        harness = r"""
const kinds=JSON.parse(process.argv[3]),ticked=process.argv[4]==='1';
const field=(o)=>Object.assign({value:'',checked:false,defaultValue:'',min:'1',max:'240',dataset:{},matches:()=>false,querySelector:()=>null,querySelectorAll:()=>[]},o||{});
const rows=kinds.map(k=>{const f={dormant:field({value:k.d}),archived:field({value:k.a}),never:field({checked:k.n})};
return field({dataset:k,querySelector:(q)=>f[(q.match(/data-mk="([a-z]+)"/)||[])[1]]||null})});
const els={'m-wake':field({checked:true}),'m-reach':field({checked:ticked}),'m-night':field({checked:true}),'m-min':field({value:'10',max:'1000'}),'m-prevsaid':field(),'m-prev':field()};
const sec={querySelector:(q)=>q==='#m-prev'?els['m-prev']:null,querySelectorAll:(q)=>q==='.mkind'?rows:[],addEventListener:()=>{}};
global.document={getElementById:(id)=>id==='memory-settings'?sec:els[id]||null};global.window={};
new Function(require('fs').readFileSync(process.argv[2],'utf8'))();
console.log(JSON.stringify(window.GarrickMemory.request()));
"""
        with tempfile.TemporaryDirectory() as tmp:
            script, js = Path(tmp) / "h.js", Path(tmp) / "m.js"
            script.write_text(harness, encoding="utf-8")
            js.write_text(status.MEMORY_JS, encoding="utf-8")
            out = subprocess.run([node, str(script), str(js), json.dumps(kinds), "1" if ticked else "0"], capture_output=True, text=True, timeout=60)
        self.assertEqual(0, out.returncode, out.stderr)
        return json.loads(out.stdout.strip().splitlines()[-1])

    def test_page_types_and_domains_set_by_hand_come_back_unchanged_and_build_the_same_lists(self):
        fixtures.write_fade(self.root)
        import view_settings
        fade = view_settings.fade_lib(self.root)
        hand = {"board meetings": {"wiki": "Meetings", "types": ["meeting", "board"], "domains": ["board.example", "acme.example"],
                                   "dormant": 6, "archived": 18}}
        write(self.root / "System" / "garrick-settings.json", json.dumps({"memory": {"kinds": hand}}))
        before = (fade.settings(self.root)["kinds"], fade.counts(self.root))
        sent = self.form(self.section())
        self.assertEqual(["meeting", "board"], sent["kinds"]["board meetings"]["types"])
        self.assertEqual(["board.example", "acme.example"], sent["kinds"]["board meetings"]["domains"])
        spec = importlib.util.spec_from_file_location("page_action_for_memory", REPO / "extras" / "status" / "page_action.py")
        page_action = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(page_action)
        saved = page_action.clean_memory(sent)
        write(self.root / "System" / "garrick-settings.json", json.dumps({"memory": saved}))
        self.assertEqual(before, (fade.settings(self.root)["kinds"], fade.counts(self.root)))

    def test_the_search_tick_box_stores_the_two_values_the_list_stored(self):
        sec = self.section()
        self.assertEqual("dormant", self.form(sec, True)["reach"])
        self.assertEqual("working", self.form(sec, False)["reach"])
        for reach, ticked in (("working", False), ("dormant", True)):
            write(self.root / "System" / "garrick-settings.json", json.dumps({"memory": {"reach": reach}}))
            self.assertEqual(ticked, 'id="m-reach" checked' in self.section(), reach)

    def test_advanced_is_indented_with_a_chevron_that_shows_its_state(self):
        css = status.MEMORY_CSS
        self.assertIn(".madv>summary::before{content:'\\25B8'", css)                       # right while closed
        self.assertIn(".madv[open]>summary::before{content:'\\25BE'}", css)                # down while open
        self.assertIn(".madv>:not(summary){margin-left:18px}", css)

    def test_with_the_real_fade_it_says_its_own_rules_and_links_the_full_list(self):
        fixtures.write_fade(self.root)
        import view_settings
        fade = view_settings.fade_lib(self.root)
        sec = self.section()
        self.assertNotIn(status.said_html(fade.AGE_SAID), sec)                                  # fade.py's words are on the docs page (#681)
        self.assertNotIn("msaid", sec)
        docs = (REPO / "docs" / "extras" / "status-page.md").read_text(encoding="utf-8")
        self.assertIn("How age is counted", docs)
        self.assertIn("This is how waking works", docs)
        self.assertNotIn("Full list", sec)
        self.assertFalse((self.root / "System" / "generated").exists())             # building the page writes nothing
        fade.propose(self.root, "Meetings")
        meetings = self.section().split('data-mw="Meetings"', 1)[1].split('data-mw="Knowledge"', 1)[0]
        self.assertRegex(meetings, r'<a class="act sm mfull" href="[^"]+Meetings\.md[^"]*">Full list</a>')

    @unittest.skipUnless(shutil.which("node"), "Node is not installed")
    def test_the_script_parses(self):
        done = subprocess.run(["node", "-e", "new Function(require('fs').readFileSync(0,'utf8'))"], input=status.MEMORY_JS,
                              capture_output=True, text=True, timeout=30)
        self.assertEqual(0, done.returncode, done.stderr)

class TestContextDebt(StatusCase):
    """#541: the context debt is one line on the Checks card, from the records nurture.py keeps, with nothing run."""

    def setUp(self):
        super().setUp()
        shutil.copytree(REPO / "template" / "System" / "tools", self.root / "System" / "tools",
                        ignore=shutil.ignore_patterns("__pycache__"))
        status._NURTURE.clear()
        self.addCleanup(status._NURTURE.clear)
        self.folder = self.root / "System" / "generated" / "nurture"

    def record(self, back, total, scopes=None, whole=True):
        day = self.now.date() - dt.timedelta(days=back)
        scopes = scopes or {"Wikis/Meetings": {"attribution": total}}
        kinds = {}
        for ks in scopes.values():
            for k, v in ks.items():
                kinds[k] = kinds.get(k, 0) + v
        write(self.folder / ("%s.json" % day.isoformat()), json.dumps({"date": day.isoformat(), "debt": {
            "total": total, "kinds": kinds, "scopes": scopes, "whole": whole, "threshold": 40}}))

    def card(self, html):
        start = html.index('<details class="card" id="checks"')
        ends = [i for i in (html.find('<details class="card" id="', start + 1), html.find("</section>", start)) if i > 0]
        return html[start:min(ends)]

    def test_no_line_before_the_first_record(self):
        card = self.card(self.page())
        self.assertNotIn("Context debt", card)
        self.record(0, 12, whole=False)                     # a scoped run's part is not the workspace's debt
        self.assertNotIn("Context debt", self.card(self.page()))

    def test_the_line_says_the_figure_and_the_threshold_and_the_last_nurture(self):
        self.record(0, 34)
        card = self.card(self.page())
        day = self.now.strftime("%a %d %b")
        self.assertIn('<p class="hint ndebt"><span>Context debt 34, under 40</span> · Last nurture %s</p>' % day, card)
        self.record(0, 40)
        self.assertIn("Context debt 40, at 40", self.card(self.page()))

    def test_over_the_threshold_the_line_is_red(self):
        self.record(0, 42)
        card = self.card(self.page())
        self.assertIn('<span class="over">Context debt 42, over 40</span> · Last nurture ', card)
        self.assertIn(".ndebt .over{color:var(--critical)", status.DEBT_CSS)

    def test_the_page_holds_no_chart_no_kinds_no_scopes_and_builds_none(self):
        for back, total in ((3, 30), (2, 32), (1, 35), (0, 42)):
            self.record(back, total, {"Wikis/Meetings": {"attribution": 25}, "Zones/Work": {"wall": 10, "judgment": 2}})
        write(self.root / "System" / "generated" / "walls" / "refusals.jsonl", json.dumps({
            "at": self.now.astimezone().isoformat(), "zone": "Work", "repo": "zone", "kind": "link", "walled": True}) + "\n")
        html = self.page()
        for gone in ('id="debt"', "dchart", 'class="dfig"', "dkinds", "Most in", "Wall refusals", 'id="refusals"', "dticks"):
            self.assertNotIn(gone, html)
        for name in ("refusals_block", "debt_chart", "debt_scale", "debt_block", "findings_dialog", "FINDINGS_LINK"):
            self.assertFalse(hasattr(status, name), name)       # a build makes no call to what is no longer there

    def test_left_out_without_a_nurture_that_keeps_it(self):
        self.record(0, 42)
        with mock.patch.object(status, "nurture_lib", lambda ws: None):
            self.assertNotIn("Context debt", self.card(self.page()))


class TestNoReviewButton(StatusCase):
    """#433, #542: the Context card has no Review context button and no link to a panel, and reads no review record."""

    def setUp(self):
        super().setUp()
        shutil.copytree(REPO / "template" / "System" / "tools", self.root / "System" / "tools",
                        ignore=shutil.ignore_patterns("__pycache__"))

    def test_the_card_has_no_review_button_and_reads_no_record(self):
        write(self.root / "System" / "nurture-review.md",
              "---\ntype: nurture-review\nstatus: open\nstarted: 2026-03-14\nlast_completed: 2026-03-07\n---\n")
        html = self.page()
        self.assertNotIn("Review context", html)
        self.assertNotIn("review the context with me", html)
        self.assertNotIn("Last review", html)
        for gone in ("Answer in Context", 'id="review"', "hint-away", "hint-here", "context_link"):
            self.assertNotIn(gone, html)
        self.assertFalse(hasattr(status, "context_link"))


class TestChecksSaysWhatNeedsYou(StatusCase):
    """#530, #541: the Checks card says which scopes need the user and for how long, with one word for the trend and the
    context debt in one line; there is no Findings view."""

    def setUp(self):
        super().setUp()
        shutil.copytree(REPO / "template" / "System" / "tools", self.root / "System" / "tools",
                        ignore=shutil.ignore_patterns("__pycache__"))
        status._NURTURE.clear()
        self.addCleanup(status._NURTURE.clear)
        self.folder = self.root / "System" / "generated" / "nurture"

    def record(self, back, standing, total=None):
        day = self.now.date() - dt.timedelta(days=back)
        scopes = {}
        for f in standing:
            scope = status.nurture_lib(self.root)[0].debt_scope(f["path"])
            scopes.setdefault(scope, {})
            scopes[scope][f["kind"]] = scopes[scope].get(f["kind"], 0) + 1
        total = len(standing) if total is None else total
        write(self.folder / ("%s.json" % day.isoformat()), json.dumps({"date": day.isoformat(), "standing": standing, "debt": {
            "total": total, "kinds": {}, "scopes": scopes, "whole": True, "threshold": 40}}))
        # the quick check lists what the record holds (the queue drops a finding the check no longer lists)
        listed = [{"check": f.get("check", ""), "severity": "warning", "path": f["path"], "message": "x"} for f in standing if f["kind"] != "wall"]
        (self.root / "System" / "tools" / "check.py").write_text("import json\nprint(json.dumps(%r))\n" % {
            "errors": 0, "warnings": len(listed), "findings": listed})

    def card(self, html):
        start = html.index('<details class="card" id="checks"')
        ends = [i for i in (html.find('<details class="card" id="', start + 1), html.find("</section>", start)) if i > 0]
        return html[start:min(ends)]

    def test_the_minutes_round_up_to_five(self):
        self.assertEqual(5, status.minutes_for(0, 1))
        self.assertEqual(15, status.minutes_for(2, 8))              # 12 minutes, rounded up
        self.assertEqual(10, status.minutes_for(0, 10))
        self.assertEqual(5, status.minutes_for(0, 5))
        self.assertEqual(10, status.minutes_for(3, 0))

    def test_one_line_for_each_scope_that_needs_you(self):
        standing = ([{"kind": "wall", "path": "Zones/Work/Acme/Notes.md"}] * 2 + [{"kind": "judgment", "path": "Zones/Work/Acme/B.md"}] * 8
                    + [{"kind": "mechanical", "path": "Zones/Birch/X/x.md"}] * 3
                    + [{"kind": "attribution", "path": "Wikis/Meetings/a.md"}, {"kind": "correction", "path": "System/a.md"}]
                    + [{"kind": "judgment", "path": "Zones/Alder/P/p.md"}])
        self.record(0, standing)
        card = self.card(self.page())
        lines = re.findall(r'<span class="nsay"><b>([^<]*)</b>: ([^<]*)</span>', card)
        self.assertEqual([("Alder", "1 question · about 5 minutes"),
                          ("Work", "10 questions · about 15 minutes"),
                          ("The Meetings wiki", "1 question · about 5 minutes"),
                          ("System", "1 question · about 5 minutes")], lines)       # zones by name, the wikis, then System
        self.assertNotIn("Birch", card)                                            # only mechanical findings: no line
        self.assertIn('data-qopen="Zones/Work"', card)                              # the line's button opens that scope's queue (#535)
        self.assertEqual(4, card.count(">Go through them</button>"))
        self.assertNotIn("Nothing needs you.", card)
        self.assertIn("4 places need you.", card)                                   # places, never a sum of two places' counts or minutes
        self.assertIn(" · Last nurture %s</p>" % self.now.strftime("%a %d %b"), card)
        for leaked in ("Acme", "Notes.md", ".md", "in all"):
            self.assertNotIn(leaked, card)                                          # names of places, counts and minutes only

    def test_nothing_needs_you(self):
        self.record(0, [{"kind": "mechanical", "path": "Zones/Work/a.md"}] * 4)
        card = self.card(self.page())
        self.assertIn("Nothing needs you.", card)
        self.assertNotIn('class="need"', card)

    def test_without_a_record_the_card_does_not_claim_nothing_needs_you(self):
        card = self.card(self.page())
        self.assertNotIn("Nothing needs you.", card)
        self.assertNotIn("Last nurture", card)

    def history(self, totals, today=dt.date(2026, 11, 13)):
        """(day, debt) for each total, the last on `today`, one a day; None is a night with no record."""
        out = []
        for i, t in enumerate(totals):
            if t is not None:
                out.append((today - dt.timedelta(days=len(totals) - 1 - i), {"total": t}))
        return out

    def test_the_trend_word(self):
        today = dt.date(2026, 11, 13)
        word = lambda totals: status.trend_word(self.history(totals, today), today)
        self.assertEqual("steady", word([30, 31, 29, 30, 32, 30, 31, 30]))
        self.assertEqual("rising", word([20, 22, 25, 27, 30, 33, 36, 40]))
        self.assertEqual("falling", word([40, 36, 33, 30, 27, 25, 22, 20]))
        self.assertEqual("steady", word([30, 31, 32, 33, 34, 35, 36]))             # +20% of the fitted first value is not more than 20%
        self.assertEqual("", word([30, 30, 30, 30, 30, 30]))                        # six nights with a record: no word
        self.assertEqual("steady", word([30, 30, 30, 30, 30, 30, 30]))              # seven is enough
        self.assertEqual("rising", word([None, 20, None, 24, 28, None, 32, 36, 40, 44]))   # gaps are not nights
        self.assertEqual("", word([None, None, 20, 22, 24, 26, 28, 30]))            # six records in the window
        self.assertEqual("", word([0, 0, 0, 0, 0, 0, 0]))                           # a first value of zero: no word
        self.assertEqual("", word([-1, 0, 0, 0, 0, 0, 0]))
        self.assertEqual("rising", word([90] * 10 + [10] * 7 + [12, 14, 18, 24, 30, 38, 46]))   # only the last 14 nights count

    def test_the_trend_word_is_beside_the_title(self):
        for back in range(8):
            self.record(back, [{"kind": "judgment", "path": "Zones/Work/a.md"}] * (3 + 3 * (back + 1)), total=3 + 3 * (back + 1))
        card = self.card(self.page())
        self.assertRegex(card, r"<h2>Context</h2><span class=\"chip[^\"]*\" id=\"trend\"[^>]*>(Rising|Steady|Falling)</span>")
        self.assertIn(">Falling</span>", card)
        for back in range(8):
            (self.folder / ("%s.json" % (self.now.date() - dt.timedelta(days=back)).isoformat())).unlink()
        self.record(0, [{"kind": "judgment", "path": "Zones/Work/a.md"}])
        self.assertNotIn('id="trend"', self.card(self.page()))                      # one night: no word

    def test_the_card_has_no_all_findings_button_and_the_page_no_findings_view(self):
        for back in (3, 2, 1, 0):
            self.record(back, [{"kind": "judgment", "path": "Zones/Work/a.md"}] * 3)
        write(self.root / "System" / "generated" / "walls" / "refusals.jsonl", json.dumps({
            "at": self.now.astimezone().isoformat(), "zone": "Work", "repo": "zone", "kind": "link", "walled": True}) + "\n")
        html = self.page()
        card = self.card(html)
        for gone in ("dchart", 'class="dfig"', "dkinds", "Most in", 'id="refusals"', "Wall refusals", "One pass over", "fixed,", "answered,",
                     "data-findings", "All findings"):
            self.assertNotIn(gone, card)
        for gone in ("data-findings", 'id="findings"', 'aria-labelledby="findings-h"', "All findings", "Wall refusals"):
            self.assertNotIn(gone, html)
        self.assertIn("Context debt ", card)

    def test_a_failed_check_stays_on_the_card_and_no_list_is_built(self):
        tools = self.root / "System" / "tools"
        (tools / "check.py").write_text("import json\nprint(json.dumps(%r))\n" % {
            "errors": 0, "warnings": 1, "findings": [{"check": "links", "severity": "warning", "path": "Zones/Work/a.md", "message": "x"}]})
        html = self.page()
        self.assertNotIn("Zones/Work/a.md", self.card(html))        # the list is the queue's questions now
        (tools / "check.py").write_text("import sys\nsys.exit(3)\n")
        self.assertIn("The check did not run.", self.card(self.page()))

    def test_the_override_line_is_data_for_the_page_and_holds_no_text(self):
        self.record(0, [{"kind": "judgment", "path": "Zones/Work/a.md"}])
        card = self.card(self.page())
        self.assertIn('<p class="hint dnew" id="newover" data-over="[]" hidden></p>', card)
        with mock.patch.object(status, "override_times", lambda ws: ["2026-11-12T09:00:00+01:00"]):
            card = self.card(self.page())
        self.assertIn('data-over="[&quot;2026-11-12T09:00:00+01:00&quot;]"', card)
        self.assertIn("garrick-checks-seen", status.CHECKS_JS)
        self.assertIn("catch(e)", status.CHECKS_JS)

    def run_js(self, over, seen, works=True, go=""):
        node = shutil.which("node")
        if not node:
            self.skipTest("node is not installed")
        harness = r"""
const [js, over, seen, works, go] = JSON.parse(require('fs').readFileSync(0, 'utf8'));
const store = {}; if (seen) store['garrick-checks-seen'] = seen;
global.localStorage = {getItem: k => { if (!works) throw new Error('no'); return k in store ? store[k] : null },
  setItem: (k, v) => { if (!works) throw new Error('no'); store[k] = v }, removeItem: k => { if (!works) throw new Error('no'); delete store[k] }};
const note = {dataset: {over, go}, hidden: true, textContent: '', appendChild(a) { this.child = a }};
const listeners = {};
global.document = {getElementById: id => id === 'newover' ? note : null, createElement: () => ({attrs: {}, setAttribute(k, v) { this.attrs[k] = v }, set href(v) {}, textContent: ''}),
  addEventListener: (n, f) => { listeners[n] = f }};
new Function(js)();
console.log(JSON.stringify({hidden: note.hidden, text: note.child ? note.child.textContent : note.textContent, link: note.child ? note.child.attrs : null, stored: store['garrick-checks-seen'] || null}));
"""
        done = subprocess.run([node, "-e", harness], input=json.dumps([status.CHECKS_JS, json.dumps(over), seen, works, go]),
                              capture_output=True, text=True, timeout=30)
        self.assertEqual(0, done.returncode, done.stderr)
        return json.loads(done.stdout)

    def test_the_override_line_opens_the_queue_of_the_place_with_most_wall_findings(self):
        standing = ([{"kind": "wall", "path": "Zones/Work/Acme/Notes.md"}] * 2 + [{"kind": "wall", "path": "Zones/Harbour/Cedar/Plan.md"}]
                    + [{"kind": "judgment", "path": "Zones/Alder/P/p.md"}] * 5)
        self.record(0, standing)
        card = self.card(self.page())
        self.assertIn('data-go="Zones/Work"', card)                                 # two walls against one, and the judgments are not walls
        got = self.run_js(["2026-11-12T09:00:00+01:00"], "2026-11-10T09:00:00+01:00", go="Zones/Work")
        self.assertFalse(got["hidden"])
        self.assertEqual("Zones/Work", got["link"]["data-qopen"])                   # the line opens that queue, and counts as a visit
        self.assertIn("data-seen", got["link"])
        self.assertIn("[data-seen]", status.CHECKS_JS)

    def test_a_tie_goes_to_the_first_place_by_name_and_no_wall_leaves_a_plain_line(self):
        queues = {"Zones/Work": [{"id": "wall"}], "Zones/Birch": [{"id": "wall"}, {"id": "note-long"}], "Wikis/Meetings": [{"id": "wall"}]}
        self.assertEqual("Zones/Birch", status.wall_place(queues))
        self.assertEqual("", status.wall_place({"Zones/Work": [{"id": "note-long"}]}))
        self.assertEqual("", status.wall_place(None))
        self.record(0, [{"kind": "judgment", "path": "Zones/Work/a.md"}])
        self.assertNotIn("data-go", self.card(self.page()))
        got = self.run_js(["2026-11-12T09:00:00+01:00"], "2026-11-10T09:00:00+01:00")
        self.assertFalse(got["hidden"])
        self.assertRegex(got["text"], r"^1 wall override since ")
        self.assertIsNone(got["link"])                                              # no link without a place

    def test_a_new_override_shows_once_and_the_page_remembers_the_visit(self):
        week = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=2))
        later = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=1)).isoformat()
        got = self.run_js([later], week.isoformat().replace("+00:00", "Z"))
        self.assertFalse(got["hidden"])
        self.assertRegex(got["text"], r"^1 wall override since \w+$")
        self.assertEqual(week.isoformat().replace("+00:00", "Z"), got["stored"])      # looking at it does not clear it
        got = self.run_js([], week.isoformat().replace("+00:00", "Z"))                # nothing new: nothing shown, the visit kept
        self.assertTrue(got["hidden"])
        self.assertNotEqual(week.isoformat().replace("+00:00", "Z"), got["stored"])
        got = self.run_js([later], None)                                              # a first visit shows nothing and remembers it
        self.assertTrue(got["hidden"])
        self.assertIsNotNone(got["stored"])
        got = self.run_js([later], week.isoformat(), works=False)                     # no browser storage: nothing shown
        self.assertTrue(got["hidden"])


if __name__ == "__main__":
    unittest.main()


class TestOneFrontend(unittest.TestCase):
    """#654: the Garrick App is the one frontend. With no host the page only stops its scripts; it draws no browser version."""

    FILES = ("status", "explore_page", "finding_queue", "questions_panel", "settings_guard", "settings_readguard", "settings_remote")
    STOPS = re.compile(r"if\((?:[^()]|\([^()]*\))*!host(?:[^()]|\([^()]*\))*\)\s*return\b|!!host&&")

    def sources(self):
        base = STATUS.parent
        return {f: (base / (f + ".py")).read_text(encoding="utf-8") for f in self.FILES}

    def test_every_no_host_test_only_stops_a_script(self):
        for name, text in self.sources().items():
            self.assertEqual(text.count("!host"), len(self.STOPS.findall(text)),
                             "%s: a !host that is not a stop or a !!host&& predicate" % name)
            self.assertNotRegex(text, r"if\(host\)[^;]*;\s*else", name)
            self.assertNotIn("navigator.clipboard", text, name)
            self.assertNotIn("else location.reload", text, name)

    def test_put_and_the_explore_double_click_start_with_a_guard(self):
        js = self.sources()["status"]
        self.assertIn("function put(text){if(!host)return Promise.resolve();host.postMessage({copy:text})", js)
        self.assertIn("\nif(!hb||!h.n||!h.n.u)return;if(!/^file:/i.test(h.n.u))", self.sources()["explore_page"])     # Explore's page, its own module (0.98.0, P7i)
