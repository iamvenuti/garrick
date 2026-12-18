"""A zone's graph is readable (0.91.0, E4).

    cd tests && python3 -m unittest test_graph_readable

The instruction file AGENTS.local.md is no node; a note no link joins has one faint line to its thread or project; each name sits level with its dot, no two drawn
names overlap and none covers a dot, measured from the names' boxes at 1400 by 900; a note's name is cut to about forty characters and is whole on its card.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import unittest

sys.dont_write_bytecode = True

from fixtures import write  # noqa: E402
from test_status import StatusCase, graph_data  # noqa: E402
from test_status_graph_flat import HARNESS, explore_page as explore_scripts  # noqa: E402  (Explore's GRAPH_JS)

def explore_page(case):
    """Explore's page for the case's workspace, as explore.py writes it since 0.98.0: the graph's data block is in it (fixc-0980,
    review M3). The page builder is gone, so the tests that read the graph from its page read explore.py's."""
    import importlib.util
    from pathlib import Path
    name = "garrick_explore_for_graph_tests"
    mod = sys.modules.get(name)
    if mod is None:
        spec = importlib.util.spec_from_file_location(name, Path(__file__).resolve().parent.parent / "extras" / "status" / "explore.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        sys.modules[name] = mod
    return mod.page(case.root, now=case.now, launchers=())


LONG = "A very long note title about the pricing of pallets lanes and freight across the whole winter season"


class TestTheZonesGraph(StatusCase):
    def page(self):
        return explore_page(self)

    def seed(self):
        work = self.root / "Zones" / "Work"
        write(work / "AGENTS.local.md", "# Local\n")
        write(work / "Acme Review" / "AGENTS.local.md", "# Local\n")
        write(work / "Acme Review" / "Threads" / "Pricing" / "AGENTS.local.md", "# Local\n")
        write(work / "Acme Review" / "Threads" / "Pricing" / "Loose note.md", "# Loose note\n\nNo links here.\n")
        write(work / "Acme Review" / "Threads" / "Pricing" / "Linked note.md", "# Linked note\n\nSee [[Loose note]].\n")
        write(work / "Acme Review" / "Sources" / "Brief.md", "# Brief\n\nNo links.\n")
        write(work / "Acme Review" / "Sources" / (LONG + ".md"), "---\ntitle: %s\n---\n# %s\n" % (LONG, LONG))
        return graph_data(self.page())

    def test_a_local_instruction_file_is_no_node(self):
        data = self.seed()
        self.assertFalse([n for n in data["nodes"] if n["m"].endswith("AGENTS.local") or n["n"] in ("Local", "AGENTS.local")], [n["m"] for n in data["nodes"]])

    def test_a_note_no_link_joins_has_one_faint_line_to_its_thread_else_its_project(self):
        data = self.seed()
        at = {n["m"]: i for i, n in enumerate(data["nodes"])}
        loose, brief = at["Acme Review/Threads/Pricing/Loose note"], at["Acme Review/Sources/Brief"]
        linked = at["Acme Review/Threads/Pricing/Linked note"]
        hub, thread = at["Acme Review/Acme Review"], at["Acme Review/Threads/Pricing/Pricing"]
        faint = {tuple(e) for e in data["fe"]}
        self.assertNotIn(tuple(sorted((loose, thread))), faint, "Loose note is the target of a link: it has its own")
        self.assertIn(tuple(sorted((brief, hub))), faint)                    # no thread: its project
        self.assertEqual([], [e for e in faint if linked in e])             # a linked note has none
        by_note = [e for e in faint if brief in e]
        self.assertEqual(1, len(by_note))

    def test_an_unlinked_note_in_a_thread_goes_to_the_thread(self):
        work = self.root / "Zones" / "Work"
        write(work / "Acme Review" / "Threads" / "Pricing" / "Alone.md", "# Alone\n")
        data = graph_data(self.page())
        at = {n["m"]: i for i, n in enumerate(data["nodes"])}
        want = tuple(sorted((at["Acme Review/Threads/Pricing/Alone"], at["Acme Review/Threads/Pricing/Pricing"])))
        self.assertIn(want, {tuple(e) for e in data["fe"]})

    def test_a_note_name_is_cut_to_about_forty_characters_and_whole_on_its_card(self):
        data = self.seed()
        cut = [n for n in data["nodes"] if n.get("N") == LONG]
        self.assertEqual(1, len(cut))
        self.assertTrue(cut[0]["n"].endswith("…") and len(cut[0]["n"]) <= 41, cut[0]["n"])
        project = [n for n in data["nodes"] if n["m"] == "Acme Review/Acme Review"][0]
        self.assertNotIn("N", project)                                        # a project's and a thread's name stay whole

@unittest.skipUnless(shutil.which("node"), "Node is not installed")
class TestNamesAreReadableAt1400By900(StatusCase):
    def page(self):
        return explore_page(self)

    def crowded(self):
        work = self.root / "Zones" / "Work"
        for p in range(4):
            for t in range(3):
                for k in range(8):
                    title = "Note %d %d %d on the pricing of pallets and lanes" % (p, t, k)
                    write(work / ("Project %d" % p) / "Threads" / ("Thread %d" % t) / ("note-%d-%d-%d.md" % (p, t, k)),
                          "---\ntitle: %s\n---\n# %s\n\n%s\n" % (title, title, "[[note-%d-%d-%d]]" % (p, t, (k + 1) % 8) if k % 3 == 0 else ""))
        return graph_data(self.page())

    def labels(self, data):
        script = """({gg, run}) => { run(400); const dots = gg.cam.dots(), labels = gg.cam.labels(); return {dots, labels}; }"""
        done = subprocess.run(["node", "-e", HARNESS, json.dumps([explore_scripts.GRAPH_JS, dict(data), {"script": script, "size": [1400, 900]}])],
                              capture_output=True, text=True, timeout=300)
        self.assertEqual(0, done.returncode, done.stderr)
        return json.loads(done.stdout)

    def test_no_two_names_overlap_none_covers_a_dot_and_each_is_on_one_side_of_its_dot(self):
        data = self.crowded()
        got = self.labels(data)
        labels, dots = got["labels"], {d["i"]: d for d in got["dots"]}
        self.assertGreater(len(labels), 10, "the zone drew almost no names")
        for a in range(len(labels)):
            for b in range(a + 1, len(labels)):
                x, y = labels[a]["box"], labels[b]["box"]
                self.assertFalse(x[0] < y[2] and y[0] < x[2] and x[1] < y[3] and y[1] < x[3], (labels[a], labels[b]))
        for label in labels:
            x0, y0, x1, y1 = label["box"]
            for d in dots.values():
                nearest_x, nearest_y = max(x0, min(d["x"], x1)), max(y0, min(d["y"], y1))
                if d["i"] == label["i"]:
                    continue
                self.assertGreaterEqual(((nearest_x - d["x"]) ** 2 + (nearest_y - d["y"]) ** 2) ** 0.5, d["r"], ("a name covers a dot", label, d))
            own = dots[label["i"]]
            self.assertTrue(x0 >= own["x"] or x1 <= own["x"], ("a name over its own dot", label, own))
            self.assertTrue(abs(((y0 + y1) / 2) - own["y"]) < 3.0, ("a name level with its dot, not above or below", label, own))


@unittest.skipUnless(shutil.which("node"), "Node is not installed")
class TestHubJoinsAreNotFaint(StatusCase):
    """A hub join (ce) carries its number of pages as its third value; only a faint line (fe) is marked, with a value no weight takes."""

    def page(self):
        return explore_page(self)

    def test_a_meetings_hubs_view_keeps_its_link_count_and_draws_joins_at_the_normal_alpha(self):
        m = self.root / "Wikis" / "Meetings" / "wiki"
        for e in ("acme-corp", "birch-co"):
            write(m / "entities" / (e + ".md"), "---\ntitle: %s\ntype: entity\n---\n# %s\n" % (e, e))
        write(m / "sources" / "260401-call.md", "---\ntitle: Call\ntype: meeting\n---\n\n[[acme-corp]] [[birch-co]]\n")
        data = graph_data(self.page())
        self.assertTrue(data["ce"], "the seed joins two entities")
        script = """({gg, els, run}) => { run(5); const s = els.gsum.textContent; return {sum: s, on: gg.cam.notes().map(n => n.i), hubs: gg.cam.notes().every(n => n.c)}; }"""
        done = subprocess.run(["node", "-e", HARNESS, json.dumps([explore_scripts.GRAPH_JS, dict(data), {"script": script, "size": [1400, 900], "store": {"garrick-graph-place": "Meetings", "garrick-graph-kinds-Meetings": json.dumps(["entity"])}}])],
                              capture_output=True, text=True, timeout=300)
        self.assertEqual(0, done.returncode, done.stderr)
        got = json.loads(done.stdout)
        on = set(got["on"])
        both = lambda e: e[0] in on and e[1] in on                                                    # noqa: E731
        self.assertTrue(got["hubs"], "the place opens on its hubs, where the joins are drawn")
        expected = len([e for e in data["edges"] if both(e)]) + len([e for e in data["ce"] if both(e)])
        self.assertTrue(any(both(e) for e in data["ce"]), "the seed's join is on the graph")
        self.assertIn(", %d link" % expected, got["sum"])                    # the joins are counted: a faint mark would take them all out
        self.assertIn("'f'", explore_scripts.GRAPH_JS)
        self.assertIn("e[2]==='f'?.2:", explore_scripts.GRAPH_JS)
        self.assertNotIn("e[2]?.2:", explore_scripts.GRAPH_JS)
        self.assertNotIn("if(e[2])return;", explore_scripts.GRAPH_JS)
        self.assertIn("return e[2]==='f'}).length", explore_scripts.GRAPH_JS)
        for weight in (1, 2, 7):
            self.assertNotEqual("f", weight)


if __name__ == "__main__":
    unittest.main()
