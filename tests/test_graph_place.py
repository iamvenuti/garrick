"""Where the Mac app draws Explore's graph (0.91.0, E1): the setting and its verb.

    cd tests && python3 -m unittest test_graph_place

`"graph-place"` in System/garrick-settings.json is "overview" (the default: a card on the Overview) or "window" (the Explore window only). The `settings`
verb accepts it and refuses any other value. The app cases (tools/app_check.py, "graph card") hold the card itself.
"""

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True

from fixtures import build_workspace  # noqa: E402
from test_page_action import pa  # noqa: E402
from test_status import REPO, status  # noqa: E402


SETTINGS = ("System", "garrick-settings.json")


class TheSettingVerb(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.ws = build_workspace(self.tmp)
        self.file = self.ws.joinpath(*SETTINGS)

    def saved(self):
        return json.loads(self.file.read_text(encoding="utf-8"))

    def test_the_default_is_the_overview(self):
        self.assertEqual("overview", pa.prefs().graph_place(self.ws))

    def test_the_window_is_kept_and_the_overview_is_kept_again(self):
        self.assertEqual("Settings saved", pa.save_settings(self.ws, {"verb": "settings", "graph-place": "window"}))
        self.assertEqual("window", self.saved()["graph-place"])
        self.assertEqual("window", pa.prefs().graph_place(self.ws))
        pa.save_settings(self.ws, {"verb": "settings", "graph-place": "overview"})
        self.assertEqual("overview", pa.prefs().graph_place(self.ws))

    def test_any_other_value_is_refused_and_nothing_is_written(self):
        before = self.file.read_bytes() if self.file.exists() else None
        for bad in ("Overview", "", "both", None, 1, True, ["window"], {"place": "window"}):
            with self.assertRaises(pa.Refused, msg=repr(bad)):
                pa.save_settings(self.ws, {"verb": "settings", "graph-place": bad})
        self.assertEqual(before, self.file.read_bytes() if self.file.exists() else None)

    def test_saving_it_leaves_every_other_choice_as_it_was(self):
        pa.save_settings(self.ws, {"verb": "settings", "usage-counts": False})
        pa.save_settings(self.ws, {"verb": "settings", "graph-place": "window"})
        data = self.saved()
        self.assertIs(False, data["usage-counts"])
        self.assertEqual("window", data["graph-place"])
        pa.save_settings(self.ws, {"verb": "settings", "usage-counts": True})
        self.assertEqual("window", self.saved()["graph-place"])      # another save keeps it

    def test_a_file_that_does_not_read_gives_the_default(self):
        self.file.write_text("not json", encoding="utf-8")
        self.assertEqual("overview", pa.prefs().graph_place(self.ws))
        self.file.write_text(json.dumps({"graph-place": "elsewhere"}), encoding="utf-8")
        self.assertEqual("overview", pa.prefs().graph_place(self.ws))

    def test_the_operation_table_names_the_key(self):
        self.assertIn('"graph-place"', (REPO / "template" / "System" / "tools" / "operations.py").read_text(encoding="utf-8"))


class TheChoiceSurvivesAnUpdate(unittest.TestCase):
    def test_the_updates_one_edit_of_the_file_leaves_the_graph_place_alone(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("garrick_update_for_graph_place", REPO / "update.py")
        update = importlib.util.module_from_spec(spec)
        sys.path.insert(0, str(REPO))
        spec.loader.exec_module(update)
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        ws = build_workspace(tmp)
        pa.save_settings(ws, {"verb": "settings", "graph-place": "window"})
        data = json.loads(ws.joinpath(*SETTINGS).read_text(encoding="utf-8"))
        data["home"] = "full"
        ws.joinpath(*SETTINGS).write_text(json.dumps(data), encoding="utf-8")
        update.remove_home_key(ws)
        self.assertEqual("window", json.loads(ws.joinpath(*SETTINGS).read_text(encoding="utf-8"))["graph-place"])


class TheGraphCardIsExploresOwnView(unittest.TestCase):
    APP = REPO / "extras" / "status" / "app"

    def source(self, name):
        return (self.APP / name).read_text(encoding="utf-8")

    def test_the_card_is_an_explore_view_of_the_same_class_as_the_window(self):
        explore = self.source("AppExplore.swift")
        self.assertIn("init(app: StatusApp, card: Bool = false)", explore)
        self.assertIn("ExploreWindow(app: self, card: true)", explore)
        self.assertIn("window.GarrickExploreView=true", explore)

    def test_a_scroll_over_the_card_moves_the_overview(self):
        explore = self.source("AppExplore.swift")
        self.assertIn("final class CardWebView: WKWebView", explore)
        body = explore.split("final class CardWebView: WKWebView")[1].split("// Where the graph is drawn")[0]
        self.assertIn("override func scrollWheel(with event: NSEvent)", body)
        self.assertIn("nextResponder?.scrollWheel(with: event)", body)            # the Overview takes a scroll over the graph, and at a part's end
        self.assertIn("super.scrollWheel(with: event)", body)                    # a part of the page that scrolls takes its own (#797)
        self.assertIn("latched = takes(event)", body)                            # chosen when a gesture begins, kept to its momentum's end
        self.assertNotIn("magnif", body.lower())      # a pinch is left to the web view

    def test_the_card_follows_the_setting_and_the_default_is_the_overview(self):
        explore = self.source("AppExplore.swift")
        self.assertIn('saved["graph-place"] as? String != "window"', explore)
        self.assertIn("func syncGraphCard()", explore)
        for caller in ("AppExplore.swift", "AppLive.swift"):          # 0.97.0: the explore document and the settings document, no page load
            self.assertIn("syncGraphCard()", self.source(caller))

    def test_every_surface_that_tells_explore_something_tells_the_card_too(self):
        for name in ("AppBridge.swift", "AppShared.swift"):
            self.assertIn("exploreViews.forEach", self.source(name))
        self.assertIn("exploreCard?.refresh()", self.source("AppExplore.swift"))      # 0.97.0: the helper's explore document, no page load

    def test_the_card_has_its_grip_move_and_hide_like_every_card(self):
        overview = self.source("AppOverview.swift")
        self.assertIn('OverviewCardView(o: o, id: id, title: "Explore")', overview)
        self.assertIn("GraphHost(view: o.graphView)", overview)


class ThePageOffersItInTheApp(unittest.TestCase):
    def test_settings_look_has_the_row_and_the_page_sends_it(self):
        html = status.graph_place_settings(Path(tempfile.mkdtemp()))
        self.assertIn('id="graph-place"', html)
        self.assertIn('<option value="overview" selected>On the Overview</option>', html)
        self.assertIn('<option value="window">In its own window</option>', html)
        self.assertIn("apponly", html)
        src = (REPO / "extras" / "status" / "status.py").read_text(encoding="utf-8")
        self.assertIn("if(gpChanged){q['graph-place']=document.getElementById('graph-place').value;gpChanged=false}", src)


if __name__ == "__main__":
    unittest.main()
