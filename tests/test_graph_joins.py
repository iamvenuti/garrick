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


class TestCatalogueJoinsNothing(StatusCase):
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


    def test_the_rule_is_in_the_source_as_one_table(self):
        self.assertEqual({"Meetings": ("meeting", "mail"), "*": ("source",)}, status.RECORDS)


if __name__ == "__main__":
    unittest.main()
