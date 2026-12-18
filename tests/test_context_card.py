"""The Context tab's one card (#542): a line for each zone or wiki that holds something, one queue for every kind, and no
count that adds two zones.

    cd tests && python3 -m unittest test_context_card

Invented names only: the zones are Work and Personal, the projects Acme and Birch.
"""

from __future__ import annotations

import datetime as dt
import html as htmllib
import json
import re
import sys
import unittest
from unittest import mock

sys.dont_write_bytecode = True

from fixtures import write  # noqa: E402
from panel_case import commit_all  # noqa: E402
from test_decisions import RECORD, answer_record, decision  # noqa: E402
from test_questions_panel import ACME, BIRCH, ELSEWHERE, TODAY, Panel, fq, question, status  # noqa: E402

NOW = dt.datetime(2026, 11, 5, 9, 0)
RESUME = ("Zones/Work/Acme/Threads/Pricing/Pricing.md: its Resume here block has 520 words, over the 400 of `resume-max-words`; "
          "the next wrap or Nurture proposes a shorter one, and nothing changes without a yes")
THREAD = "Zones/Work/Acme/Threads/Pricing/Pricing.md"
KNOWLEDGE = "Knowledge: which year?"


import fake_cmux  # noqa: E402


def setUpModule():
    fake_cmux.start()          # the page asks cmux which sessions are open: it gets a fake, never an installed one


def tearDownModule():
    fake_cmux.stop()


class CardCase(Panel):
    def page(self, now=NOW):
        with mock.patch.object(status, "launch_agents", lambda: self.root / "LaunchAgents"):
            return status.build(self.root, now=now, folder=self.jobs)

    def card(self, html):
        start = html.index('<details class="card" id="checks"')
        ends = [i for i in (html.find('<details class="card" id="', start + 1), html.find("</section>", start)) if i > 0]
        return html[start:min(ends)]

    def queue(self, html):
        start = html.index('<dialog id="queue"')
        return html[start:html.index("</dialog>", start)]

    def scope(self, html, scope):
        q = self.queue(html)
        at = q.index('data-scope="%s"' % scope)
        return q[at:q.index("</section>", at)]

    def lines(self, card):
        return dict(re.findall(r'<span class="nsay"><b>([^<]*)</b>: ([^<]*)</span>', card))

    def record(self, standing=(), back=0):
        """A Nurture record, and a quick check that lists what it holds, so the queue keeps it."""
        day = NOW.date() - dt.timedelta(days=back)
        N = status.nurture_lib(self.root)[0]
        scopes = {}
        for f in standing:
            sc = N.debt_scope(f["path"])
            scopes.setdefault(sc, {})
            scopes[sc][f["kind"]] = scopes[sc].get(f["kind"], 0) + 1
        write(self.root / "System" / "generated" / "nurture" / ("%s.json" % day.isoformat()), json.dumps({
            "date": day.isoformat(), "standing": list(standing), "debt": {"total": len(standing), "kinds": {}, "scopes": scopes, "whole": True, "threshold": 40}}))
        listed = [{"check": f.get("check", ""), "severity": "warning", "path": f["path"], "message": f["line"].split(": ", 1)[-1]}
                  for f in standing if f["kind"] != "wall"]
        write(self.root / "System" / "tools" / "check.py", "import json\nprint(json.dumps(%r))\n" % {
            "errors": 0, "warnings": len(listed), "findings": listed})
        status._NURTURE.clear()
        self.addCleanup(status._NURTURE.clear)


if __name__ == "__main__":
    unittest.main()
