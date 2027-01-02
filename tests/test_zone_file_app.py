"""A file of a zone that is in no project, in the app: both texts of a finding, and the allowance under Kept by you.

    cd tests && python3 -m unittest test_zone_file_app
"""

from __future__ import annotations

import json
import sys
import unittest

sys.dont_write_bytecode = True

import test_walls_page as walls  # noqa: E402
from fixtures import git, write  # noqa: E402

sys.path.insert(0, str(walls.REPO / "extras" / "status"))
import page_action as pa  # noqa: E402
import questions_panel as qp  # noqa: E402

FAR, NEAR = "Zones/Personal/Todo.md", "Zones/Work/Todo.md"
LINE = "Ask the plumber whether the copper boiler valve leaks again before the autumn inspection visit"


class TestTheApp(walls.WallsPageCase):
    def setUp(self):
        super().setUp()
        write(self.root / FAR, "# Personal: open actions\n\n- [ ] %s\n" % LINE)
        write(self.root / NEAR, "# Work: open actions\n\n- [ ] First: %s\n" % LINE)
        git(self.root / "Zones" / "Work", "add", "Todo.md")

    def finding(self):
        return next(f for f in self.findings(NEAR)["findings"] if f["rule"] == "wording")

    def both(self):
        return self.send({"verb": "walls-look", "place": "Zones/Work", "path": NEAR, "id": self.finding()["id"]})

    def kept(self):
        """(the state of each allowance, what Kept by you says of it)."""
        rows = qp.read_allowed(self.root, str)
        return [r["state"] for r in rows], json.dumps(pa.finding_queue().kept_document(rows, [], str, qp), ensure_ascii=False)

    def allow(self):
        got = self.send({"verb": "walls-allow", "path": NEAR, "id": self.finding()["id"], "blob": self.both()["blob"]})
        self.assertTrue(got["ok"], got)

    def test_show_me_both_texts_finds_the_other_list(self):
        got = self.both()
        self.assertTrue(got["ok"], got)
        self.assertEqual((LINE.lower(), LINE.lower()), (got["a"]["run"].lower(), got["b"]["run"].lower()))
        other = pa.walls_other_files(self.root, self.finding()["details"])
        self.assertEqual([self.root / FAR], other)

    def test_the_other_file_is_found_when_more_files_hold_the_words(self):
        message = "repeats wording from %s and 2 more of its files, a file of the Personal zone; that zone is walled" % FAR
        self.assertEqual([self.root / FAR], pa.walls_other_files(self.root, message))

    def test_kept_by_you_says_the_allowance_holds_after_the_list_changes(self):
        self.assertIn(NEAR, self.every())
        self.allow()
        self.assertEqual(["same"], self.kept()[0])
        text = (self.root / NEAR).read_text(encoding="utf-8")
        write(self.root / NEAR, text + "- [ ] Call the printer\n")
        states, said = self.kept()
        self.assertEqual(["same"], states)
        self.assertNotIn(qp.KEPT_STATE["changed"], said)
        self.assertNotIn(NEAR, self.every())

    def every(self):
        """The files of the place that the whole check has a finding for, which is where an allowance counts."""
        return [f["path"] for f in self.send({"verb": "walls-look", "place": "Zones/Work"})["findings"]]

    def test_a_list_that_is_gone_is_said_to_be_gone(self):
        self.allow()
        (self.root / NEAR).unlink()
        self.assertEqual(["gone"], self.kept()[0])

    def test_a_note_of_a_project_is_said_to_have_changed(self):
        f = self.wording()
        got = self.send({"verb": "walls-allow", "path": walls.COPY, "id": f["id"], "blob": self.look()["blob"]})
        self.assertTrue(got["ok"], got)
        write(self.root / walls.COPY, (self.root / walls.COPY).read_text(encoding="utf-8") + "\nMore.\n")
        self.assertEqual(["changed"], self.kept()[0])


if __name__ == "__main__":
    unittest.main()
