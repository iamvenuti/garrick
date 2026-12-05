"""The legend's Parked square is the one switch for parked notes (0.91.0, E3).

    cd tests && python3 -m unittest test_graph_parked
"""

from __future__ import annotations

import sys
import unittest

sys.dont_write_bytecode = True

from test_status import StatusCase, status  # noqa: E402


class TestParkedSquare(StatusCase):
    def test_the_square_is_a_labelled_button_in_the_legend_and_hide_parked_is_gone(self):
        html = self.page()
        self.assertIn('<button type="button" id="gparked" aria-pressed="false" aria-label="Parked notes, hidden. Press to show them and their links."><i style="background:var(--muted)"></i>Parked</button>', html)
        self.assertNotIn('id="gpark"', html)
        self.assertNotIn("Hide parked", html + status.GRAPH_JS)
        self.assertNotIn("Show parked", html + status.GRAPH_JS)

    def test_the_choice_is_kept_per_place(self):
        js = status.GRAPH_JS
        self.assertIn("garrick-graph-parked-for", js)
        self.assertIn("function setParked(on)", js)
        self.assertIn("parked=parkedFor(z)", js)                       # another place reads its own
        self.assertIn("st.get('garrick-graph-parked')==='1'", js)      # a page that kept the old one reads it until the place has its own

    def test_next_action_late_stays_a_marker(self):
        self.assertIn("Next action late</span>", self.page())


if __name__ == "__main__":
    unittest.main()
