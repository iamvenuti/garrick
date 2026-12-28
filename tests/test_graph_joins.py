"""Which pages join two hubs of a wiki in the graph (0.91.0, E2).

    cd tests && python3 -m unittest test_graph_joins

Two hubs join only through a page that records something that happened: a meeting or a mail in Meetings, a source in Knowledge. A catalogue page (an index of
entities or domains, log.md, a lint report, a domain page) joins nothing. The Explore window and the Overview's graph card draw the same graph, from one data block.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import unittest
from itertools import combinations

sys.dont_write_bytecode = True

from fixtures import write  # noqa: E402
from test_status import REPO, StatusCase, graph_data, status  # noqa: E402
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


class TestCatalogueJoinsNothing(StatusCase):
    def page(self):
        return explore_page(self)

    def seed_meetings(self):
        m = self.root / "Wikis" / "Meetings" / "wiki"
        ents = ("acme-corp", "birch-co", "cedar-ltd", "delta-inc")
        for e in ents:
            write(m / "entities" / (e + ".md"), "---\ntitle: %s\ntype: entity\n---\n# %s\n" % (e, e))
        # one catalogue page links every entity
        write(m / "index.md", "# Index\n\n" + "\n".join("- [[%s]]" % e for e in ents) + "\n")
        write(m / "log.md", "# Log\n\n" + " ".join("[[%s]]" % e for e in ents) + "\n")
        write(m / "lint-2026.md", "---\ntype: lint\n---\n# Lint\n\n" + " ".join("[[%s]]" % e for e in ents) + "\n")
        write(m / "domains" / "customers.md", "---\ntype: domain\n---\n# Customers\n\n" + " ".join("[[%s]]" % e for e in ents) + "\n")
        # two meetings, each naming two entities
        write(m / "sources" / "260401-call.md", "---\ntitle: Call one\ntype: meeting\n---\n\nWith [[acme-corp]] and [[birch-co]].\n")
        write(m / "sources" / "260402-call.md", "---\ntitle: Call two\ntype: meeting\n---\n\nWith [[cedar-ltd]] and [[delta-inc]].\n")
        return ents

    def pairs(self):
        data = graph_data(self.page())
        by = {n.get("N", n["n"]): data["nodes"].index(n) for n in data["nodes"]}
        names = {i: t for t, i in by.items()}
        return {tuple(sorted((names[a], names[b]))): w for a, b, w in data["ce"]}

    def test_only_the_two_meetings_pairs_are_joined(self):
        self.seed_meetings()
        got = self.pairs()
        entities = {k: v for k, v in got.items() if all(n in ("acme-corp", "birch-co", "cedar-ltd", "delta-inc") for n in k)}
        self.assertEqual({("acme-corp", "birch-co"): 1, ("cedar-ltd", "delta-inc"): 1}, entities)

    def test_a_mail_joins_as_a_meeting_does(self):
        m = self.root / "Wikis" / "Meetings" / "wiki"
        for e in ("acme-corp", "birch-co"):
            write(m / "entities" / (e + ".md"), "---\ntitle: %s\ntype: entity\n---\n# %s\n" % (e, e))
        write(m / "sources" / "260403-mail.md", "---\ntitle: A mail\ntype: mail\n---\n\n[[acme-corp]] [[birch-co]]\n")
        self.assertEqual(1, self.pairs().get(("acme-corp", "birch-co")))

    def test_a_source_in_knowledge_joins_what_it_cites_and_its_index_does_not(self):
        k = self.root / "Wikis" / "Knowledge" / "wiki"
        write(k / "concepts" / "lane-capacity.md", "---\ntype: concept\n---\n# Lane capacity\n")
        write(k / "concepts" / "safety-stock.md", "---\ntype: concept\n---\n# Safety stock\n")
        write(k / "concepts" / "cycle-time.md", "---\ntype: concept\n---\n# Cycle time\n")
        write(k / "sources" / "pallet-report.md", "---\ntype: source\n---\n# Pallet report\n\n[[lane-capacity]] and [[safety-stock]].\n")
        write(k / "index.md", "# Index\n\n[[lane-capacity]] [[safety-stock]] [[cycle-time]]\n")
        got = self.pairs()
        self.assertEqual(1, got[("Lane capacity", "Safety stock")] if ("Lane capacity", "Safety stock") in got else got[("lane-capacity", "safety-stock")])
        self.assertFalse([k for k in got if "cycle-time" in k or "Cycle time" in k])

    def test_the_rule_is_in_the_source_as_one_table(self):
        self.assertEqual({"Meetings": ("meeting", "mail"), "*": ("source",)}, status.RECORDS)


class TestARealSizeWiki(StatusCase):
    """The issue's fault (#784) at the size it was seen: 60 entities, 40 people and 300 meetings in Meetings, a Knowledge wiki whose
    sources have a type name of their own, and in both the pages that list the hubs. The expected pairs are worked out from the meetings
    and the sources alone, never read back from the graph."""

    ENTITIES = ["Entity %02d" % i for i in range(60)]
    PEOPLE = ["Person %02d" % i for i in range(40)]

    @staticmethod
    def pairs_of(records):
        out = {}
        for names in records:
            for pair in combinations(sorted(set(names)), 2):
                out[pair] = out.get(pair, 0) + 1
        return out

    @staticmethod
    def slug(name):
        return name.lower().replace(" ", "-")

    def links(self, names):
        return " ".join("[[%s]]" % self.slug(n) for n in names)

    def seed_meetings(self):
        m = self.root / "Wikis" / "Meetings" / "wiki"
        shutil.rmtree(m, ignore_errors=True)
        every = self.ENTITIES + self.PEOPLE
        for n in self.ENTITIES:
            write(m / "entities" / (self.slug(n) + ".md"), "---\ntitle: %s\ntype: entity\n---\n# %s\n" % (n, n))
        for n in self.PEOPLE:
            write(m / "people" / (self.slug(n) + ".md"), "---\ntitle: %s\ntype: person\n---\n# %s\n" % (n, n))
        records = []
        for i in range(300):
            named = [self.ENTITIES[i % 60], self.ENTITIES[(i * 7 + 1) % 60], self.PEOPLE[i % 40]]
            kind = "mail" if i % 5 == 0 else "email" if i % 5 == 1 else "meeting"
            write(m / "sources" / ("26%02d%02d-call-%03d.md" % (i % 12 + 1, i % 28 + 1, i)),
                  "---\ntitle: Call %d\ntype: %s\n---\n\nWith %s.\n" % (i, kind, self.links(named)))
            records.append(named)
        # The pages that list the hubs: none records anything that happened.
        write(m / "index.md", "# Index\n\n%s\n" % self.links(every))
        write(m / "log.md", "# Log\n\n%s\n" % self.links(every))
        write(m / "index-dormant.md", "# Dormant\n\n%s\n" % self.links(every))
        for i in range(4):                                     # enough of each to be a kind of its own in the legend (KIND_FROM_PAGES)
            write(m / "lint" / ("lint-26%02d.md" % (i + 1)), "---\ntype: lint\n---\n# Lint\n\n%s\n" % self.links(every))
            write(m / "domains" / ("domain-%d.md" % i), "---\ntype: domain\n---\n# Domain\n\n%s\n" % self.links(every))
            write(m / "odd" / ("odd-%d.md" % i), "---\ntype: roundup\n---\n# Roundup\n\n%s\n" % self.links(every))
        write(m / "sources" / "catalogue.md", "---\ntitle: Every call\ntype: catalogue\n---\n\n%s\n" % self.links(every))
        write(m / "sources" / "no-type.md", "# A page of no type\n\n%s\n" % self.links(every))
        write(m / "sources" / "no-frontmatter-value.md", "---\ntype:\n---\n%s\n" % self.links(every))
        write(m / "decisions" / "list.md", "---\ntype: decision\n---\n%s\n" % self.links(every))
        write(m / "questions" / "list.md", "---\ntype: question\n---\n%s\n" % self.links(every))
        return self.pairs_of(records)

    CONCEPTS = ["Concept %02d" % i for i in range(30)]

    def seed_knowledge(self):
        k = self.root / "Wikis" / "Knowledge"
        shutil.rmtree(k / "wiki", ignore_errors=True)
        tools = self.root / "System" / "tools"                  # an installed workspace has the library that reads schema.json
        tools.mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / "template" / "System" / "tools" / "garrick_lib.py", tools / "garrick_lib.py")
        write(k / "schema.json", json.dumps({"source": {"type": "paper", "fields": []}}))
        k = k / "wiki"
        for n in self.CONCEPTS:
            write(k / "concepts" / (self.slug(n) + ".md"), "---\ntitle: %s\ntype: concept\n---\n# %s\n" % (n, n))
        records = []
        for i in range(40):
            named = [self.CONCEPTS[i % 30], self.CONCEPTS[(i * 3 + 1) % 30]]
            write(k / "sources" / ("paper-%02d.md" % i), "---\ntitle: Paper %d\ntype: paper\n---\n\n%s\n" % (i, self.links(named)))
            records.append(named)
        write(k / "index.md", "# Index\n\n%s\n" % self.links(self.CONCEPTS))
        write(k / "sources" / "catalogue.md", "---\ntitle: Every paper\ntype: catalogue\n---\n\n%s\n" % self.links(self.CONCEPTS))
        write(k / "sources" / "reading-list.md", "# No type\n\n%s\n" % self.links(self.CONCEPTS))
        write(k / "overview.md", "---\ntype: paper\n---\nA paper by its type, outside sources/: %s\n" % self.links(self.CONCEPTS))
        write(k / "sources" / "call.md", "---\ntype: meeting\n---\nA meeting is no record of this wiki: %s\n" % self.links(self.CONCEPTS))
        return self.pairs_of(records)

    def joins(self, data, place):
        said = lambda i: data["nodes"][i].get("N", data["nodes"][i]["n"])                              # noqa: E731
        return {tuple(sorted((said(a), said(b)))): w for a, b, w in data["ce"] if data["nodes"][a]["z"] == place}

    def test_only_what_happened_joins_two_hubs(self):
        meetings, knowledge = self.seed_meetings(), self.seed_knowledge()
        data = graph_data(explore_page(self))
        self.assertEqual(meetings, self.joins(data, "Meetings"))
        self.assertEqual(knowledge, self.joins(data, "Knowledge"))
        # Far from complete: the fault drew about 70% of every possible pair.
        self.assertLess(len([p for p in meetings if all(n in self.ENTITIES for n in p)]), 60 * 59 // 2 // 3)

    @unittest.skipUnless(shutil.which("node"), "Node is not installed")
    def test_explore_draws_and_counts_those_pairs_and_no_other(self):
        """The page's own script, with one kind shown in the legend: the lines it draws are what the footer counts."""
        meetings, knowledge = self.seed_meetings(), self.seed_knowledge()
        data = graph_data(explore_page(self))
        for place, kind, names, all_pairs in (("Meetings", "entity", self.ENTITIES, meetings), ("Meetings", "person", self.PEOPLE, meetings),
                                              ("Knowledge", "concept", self.CONCEPTS, knowledge)):
            with self.subTest(place=place, kind=kind):
                want = len([p for p in all_pairs if p[0] in names and p[1] in names])
                script = "({gg, els, run}) => { run(2); return {sum: els.gsum.textContent, notes: gg.cam.notes().length}; }"
                store = {"garrick-graph-place": place, "garrick-graph-kinds-" + place: json.dumps([kind])}
                # On standard input: Linux allows one argument 128 KB, and a graph of this size is more.
                done = subprocess.run(["node", "-e", 'process.argv[1] = require("fs").readFileSync(0, "utf8");\n' + HARNESS],
                                      input=json.dumps([explore_scripts.GRAPH_JS, data, {"script": script, "store": store}]),
                                      capture_output=True, text=True, timeout=300)
                self.assertEqual(0, done.returncode, done.stderr)
                got = json.loads(done.stdout)
                self.assertEqual(len(names), got["notes"])
                self.assertIn(" %d notes, %d link%s " % (len(names), want, "" if want == 1 else "s"), got["sum"])


if __name__ == "__main__":
    unittest.main()
