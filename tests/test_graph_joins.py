"""Which pages join two hubs of a wiki in the graph (0.91.0, E2).

    cd tests && python3 -m unittest test_graph_joins

Two hubs join only through a page that records something that happened: a meeting or a mail in Meetings, a source in Knowledge. A catalogue page (an index of
entities or domains, log.md, a lint report, a domain page) joins nothing. The Explore window and the Overview's graph card draw the same graph, from one data block.
"""

from __future__ import annotations

import sys
import unittest

sys.dont_write_bytecode = True

from fixtures import write  # noqa: E402
from test_status import StatusCase, graph_data, status  # noqa: E402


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


if __name__ == "__main__":
    unittest.main()
