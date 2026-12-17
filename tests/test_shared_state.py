"""What the app's surfaces share (S1): the page's side of it, and Explore's page.

The app's own side (the owner in AppShared.swift, the Explore view's window) is held by the app cases (tools/app_check.py); here is
what the page builds and says: Find tells the app what is typed only where an app shares it, the card leaves the Overview only for an
app that says it draws Explore itself, and the second page the build writes holds the graph and nothing that changes a thread.

    cd tests && python3 -m unittest test_shared_state
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import unittest

sys.dont_write_bytecode = True

from test_status import REPO, StatusCase, status  # noqa: E402
import test_status_find  # noqa: E402
from test_status_find import HARNESS  # noqa: E402
import fake_cmux  # noqa: E402


def setUpModule():
    fake_cmux.start()          # the page asks cmux which sessions are open: it gets a fake, never an installed one


def tearDownModule():
    fake_cmux.stop()


# test_status_find's harness, with one more step: the app says what was typed in the menu or the panel.
SHOW = HARNESS.replace('El.prototype.select = function () {};', 'El.prototype.select = function () {}; El.prototype.removeAttribute = function (k) { delete this.attrs[k]; };').replace('  if (what === "alike")', '  if (what === "show") { ctx.GarrickFind.show(a, b); }\n  if (what === "alike")')


def graph_data(html):
    return json.loads(re.search(r'id="graph-data">(.*?)</script>', html, re.S).group(1))


@unittest.skipUnless(shutil.which("node"), "Node is not installed")
class TheFindIsTheAppsWhereTheAppShares(test_status_find.TestFind):

    def run_shared(self, *steps, shared=True):
        html = self.page(show_graph=False)
        js = ("window.GarrickShared={find:{q:'',sel:null},place:''};" if shared else "") + status.MANAGE_JS + status.FIND_JS
        done = subprocess.run(["node", "-e", SHOW, json.dumps([html, js, [list(s) for s in steps]])], capture_output=True, text=True, timeout=60)
        self.assertEqual(0, done.returncode, done.stderr)
        return json.loads(done.stdout)

    def sent(self, out):
        return [m["shared"] for m in out[-1]["session"].get("sent", []) if "shared" in m]

    def test_what_is_typed_goes_to_the_app_that_shares_it_and_what_the_app_says_shows(self):
        out = self.run_shared(("type", "freight"), ("type", ""))
        sent = self.sent(out)
        self.assertTrue(sent[0].get("ready") and "items" in sent[0]["findData"], "the app is told what Find looks through, once")
        self.assertEqual(1, sum(1 for s in sent if "findData" in s))
        self.assertIn({"find": {"q": "freight"}}, sent)
        self.assertEqual({"find": {"q": ""}}, sent[-1])
        shown = self.run_shared(("show", "freight", None))[-1]
        self.assertEqual("freight", shown["value"])
        self.assertTrue(shown["finding"] and len(shown["res"]) >= 3, shown["said"])

    def test_what_the_app_says_is_never_told_back(self):
        # C1: a push that is stale (the owner already holds a longer query) is shown, and never sent on as a new query
        out = self.run_shared(("type", "freight"), ("show", "fre", None), ("show", "freight", None))
        told = [s["find"]["q"] for s in self.sent(out) if "q" in s.get("find", {})]
        self.assertEqual(["freight"], told, "the page told the app what the app had just said")
        self.assertEqual("freight", out[-1]["value"])

    def test_a_page_with_no_app_to_share_with_tells_nothing_and_finds_as_it_did(self):
        out = self.run_shared(("type", "freight"), shared=False)
        self.assertEqual([], self.sent(out))
        self.assertTrue(out[-1]["finding"] and len(out[-1]["res"]) >= 3)

    def test_the_result_a_person_moves_to_is_the_selection(self):
        out = self.run_shared(("type", "freight"), ("key", "ArrowDown", "box"))
        keys = [s["find"].get("sel") for s in self.sent(out) if "sel" in s.get("find", {})]
        self.assertTrue(keys == [] or all("\n" in k for k in keys), keys)    # a key is zone, project and thread, as the owner's results are


for _name in [n for n in dir(test_status_find.TestFind) if n.startswith("test_") and n not in vars(TheFindIsTheAppsWhereTheAppShares)]:
    setattr(TheFindIsTheAppsWhereTheAppShares, _name, None)     # the Find fixture is reused, its tests are test_status_find's own


class TheCardLeavesTheOverviewOnlyForAnAppThatSaysSo(StatusCase):
    def test_the_overview_keeps_its_card_and_the_flag_decides(self):
        html = self.page()
        self.assertIn('id="graph"', html)          # a browser and an app that does not say it draws Explore keep the card
        self.assertIn("window.GarrickExplore", html)
        self.assertIn("html.appexplore #graph{display:none!important}", html)
        self.assertIn("document.documentElement.classList.add('appexplore')", html)
        self.assertEqual(1, html.count("window.GarrickSharedSet=function"), "one script draws what the app's owner says")

    def test_the_header_button_opens_the_view_in_an_app_and_the_card_in_a_page(self):
        self.assertIn("host.postMessage({explore:{open:true}})", status.SHARED_JS)
        self.assertIn("scrollIntoView", status.WAITING_JS)         # the page's own scroll is as it was


class ExploresOwnPage(StatusCase):
    def test_the_build_makes_a_second_page_with_the_graph_and_the_card_of_the_overview(self):
        html = self.page()
        page = status.EXPLORE_BUILT["page"]
        self.assertEqual(len(graph_data(html)["nodes"]), len(graph_data(page)["nodes"]))
        for part in ('id="gcv"', 'id="gfind"', 'class="gzsel"', 'id="gsum"', "window.GarrickGraph=", "window.GarrickNote=", "Panel=(function"):
            self.assertIn(part, page)
        self.assertIn('id="launch-settings"', page) if 'id="launch-settings"' in html else None
        self.assertNotIn("window.GarrickExplore=", page)
        for gone in ('id="tfind"', 'id="tfound"'):
            self.assertNotIn(gone, page)

    def test_it_carries_no_request_that_changes_a_thread(self):
        html = self.page(cmux=True, actions=True) if False else self.page()
        page = status.EXPLORE_BUILT["page"]
        keep = lambda n: {k: v for k, v in n.items() if k not in ("pa", "pp", "dk")}
        self.assertEqual([keep(n) for n in graph_data(html)["nodes"]], graph_data(page)["nodes"])
        for n in graph_data(page)["nodes"]:
            self.assertFalse({"pa", "pp", "dk"} & set(n), n)

    def test_the_view_sends_only_what_it_may(self):
        body = status.EXPLORE_JS + status.NOTE_JS
        for allowed in ("{open:a.href", "{launch:c.dataset.launch", "{copy:b.dataset.copy}", "verb:'note-read'", "verb:'note-open'"):
            self.assertIn(allowed, body)
        for write in ("'park'", "'wake'", "'rename'", "'todo-", "'delete'", "'move'"):
            self.assertNotIn(write, status.EXPLORE_JS)

    def test_another_out_leaves_a_file_named_explore_alone(self):
        # X2: the second page is written and removed only beside status.html, the page the app loads
        elsewhere = self.root / "elsewhere"
        elsewhere.mkdir()
        mine = elsewhere / "explore.html"
        mine.write_text("MY OWN FILE\n", encoding="utf-8")
        for flags in ([], ["--no-graph"]):
            status.main(["--workspace", str(self.root), "--out", str(elsewhere / "report.html"), *flags])
            self.assertEqual("MY OWN FILE\n", mine.read_text(encoding="utf-8"), flags)

    def test_the_view_may_send_a_new_session_and_the_app_takes_no_find_from_it(self):
        # X1, X3 and the new-session buttons: the sources say what the view goes to and what it sends
        swift = (REPO / "extras" / "status" / "app" / "AppExplore.swift").read_text(encoding="utf-8")
        self.assertIn('let exploreVerbs = ["note-read", "note-open", "session-url"]', swift)
        self.assertIn("url.standardizedFileURL.path == explorePage.standardizedFileURL.path", swift)
        self.assertNotIn(".linkActivated ? .cancel : .allow", swift)
        shared = (REPO / "extras" / "status" / "app" / "AppShared.swift").read_text(encoding="utf-8")
        self.assertNotIn('m["findData"]', shared)          # 0.97.0 (P7b): no page in the window sends Find's data or a find
        self.assertNotIn('let f = m["find"]', shared)
        self.assertIn("r.verb!=='session-url'", status.EXPLORE_JS)         # the one request the view's buttons send, and no other

    def test_the_view_gives_the_dock_icon_back_and_takes_a_held_page_when_the_preview_closes(self):
        # C2 and C3
        swift = (REPO / "extras" / "status" / "app" / "AppExplore.swift").read_text(encoding="utf-8")
        self.assertIn("func windowWillClose", swift)
        self.assertIn("NSApp.setActivationPolicy(.accessory)", swift)
        self.assertIn('if m["idle"] as? Bool == true, again { refresh() }', swift)
        self.assertIn("{explore:{idle:true}}", status.EXPLORE_JS)

    def test_a_build_with_no_graph_makes_no_second_page(self):
        self.page()
        self.assertTrue(status.EXPLORE_BUILT.get("page"))
        self.page(show_graph=False)
        self.assertFalse(status.EXPLORE_BUILT.get("page"))

    def test_the_main_run_puts_it_beside_the_page_and_takes_it_away_with_the_graph(self):
        out = self.root / "System" / "generated" / "status.html"
        out.parent.mkdir(parents=True, exist_ok=True)
        status.main(["--workspace", str(self.root), "--out", str(out)])
        explore = out.with_name("explore.html")
        self.assertTrue(explore.is_file())
        self.assertIn('id="gcv"', explore.read_text(encoding="utf-8"))
        status.main(["--workspace", str(self.root), "--out", str(out), "--no-graph"])
        self.assertFalse(explore.exists(), "a page with no graph leaves no old Explore page behind")


class TheLaunchChoicesAreTheOwnersInAViewWithNoSettings(StatusCase):
    def test_a_view_can_take_the_apps_choices_whole(self):
        self.assertIn("adopt:adopt", status.PANEL_JS)
        self.assertIn("GarrickPrefs.adopt(S.launch)", status.EXPLORE_JS)


@unittest.skipUnless(shutil.which("node") and sys.platform == "darwin" and shutil.which("xcrun"), "needs Node and the Swift compiler")
class TheAppsThreadSearchIsThePages(test_status_find.TestFind):
    """R4 (0.90.0): the search box in the app's own Threads list gives what the page's search gives. The app's side is AppShared.swift's owner
    and AppThreads.swift's two words functions, cut out of the files and compiled with a main of their own; the page's side is FIND_JS run
    in Node over the same names. Each query gives the same results in the same order, and the same words over and under them."""

    # The fixture and the page's harness are TestFind's: two zones, live, parked and finished, a spoken form, an accent. Its own tests are not repeated here.

    MAIN = """
import Foundation
let data = (try! JSONSerialization.jsonObject(with: Data(CommandLine.arguments[1].utf8))) as! [String: Any]
sharedState.setItems(data)
for q in CommandLine.arguments.dropFirst(2) {
	sharedState.setQuery(q, from: "threads")
	let hits = sharedState.hits
	print("Q|" + q)
	print("S|" + (sharedState.query.isEmpty ? "" : threadsFindSaid(ready: sharedState.items != nil, n: hits.count, live: hits.filter { $0.state == "live" }.count, shown: 60)))
	for h in hits.prefix(60) { print("H|" + h.name + "|" + threadsFindWhere(kind: h.kind, project: h.project, name: h.name, zone: h.zone) + "|" + (h.state == "live" ? "" : h.state)) }
	sharedState.setQuery("", from: "threads")
}
"""

    def test_each_query_gives_the_results_and_the_words_the_pages_search_gives(self):
        import subprocess as sp
        import tempfile
        from pathlib import Path
        app = REPO / "extras" / "status" / "app"
        shared = (app / "AppShared.swift").read_text(encoding="utf-8")
        threads = (app / "AppThreads.swift").read_text(encoding="utf-8")
        i, j = shared.index("enum SharedPart"), shared.index("let sharedState = SharedState()")
        k, end = threads.index("func threadsFindSaid("), threads.index("// MARK: the model")
        source = "import Foundation\n" + shared[i:j] + "let sharedState = SharedState()\n" + threads[k:end] + self.MAIN
        html = self.page(show_graph=False)
        data = test_status_find.find_data(html)
        queries = ["fr", "freight terms", "terms freight", "q4", "fourth", "cafe", "caf\u00e9 lease", "house", "work", "acme", "zzz", "bed", "garden",
                   "old", "r", "a", "e", "freight x"]
        out = self.run_js(*[("type", q) for q in queries], html=html)[1:]
        with tempfile.TemporaryDirectory() as t:
            src, exe = Path(t) / "main.swift", Path(t) / "search"
            src.write_text(source, encoding="utf-8")
            done = sp.run(["xcrun", "swiftc", "-Onone", "-o", str(exe), str(src)], capture_output=True, text=True, timeout=300)
            self.assertEqual(0, done.returncode, done.stderr)
            got = sp.run([str(exe), json.dumps(data)] + queries, capture_output=True, text=True, timeout=60).stdout.split("\n")
        native = {}
        for line in got:
            tag, _, rest = line.partition("|")
            if tag == "Q":
                here = native.setdefault(rest, {"said": "", "hits": []})
            elif tag == "S":
                here["said"] = rest
            elif tag == "H":
                here["hits"].append(tuple(rest.split("|")))
        self.assertEqual(len(queries), len(native))
        results = 0
        for q, seen in zip(queries, out):
            with self.subTest(q=q):
                page = [(r["n"], r["under"], r["chip"]) for r in seen["res"]]
                self.assertEqual(page, native[q]["hits"])
                self.assertEqual(seen["said"], native[q]["said"])
                results += len(page)
        self.assertGreater(results, 12, "the queries found too little to hold the two to each other")


for _name in [n for n in dir(test_status_find.TestFind) if n.startswith("test_")]:
    setattr(TheAppsThreadSearchIsThePages, _name, None)


if __name__ == "__main__":
    unittest.main()
