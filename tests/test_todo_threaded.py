"""The Todo tab's Threaded view as the app draws it (0.91.2, #805): one list with heading rows and no box. What can be held without a window.

The app cases run in a scratch app on a Mac (`python3 tools/app_check.py --only "threaded todo"`, in tools/app_check_todo.py).
Here: that the Threaded branch draws no group box, that the fold is kept under the key the notes name, that a line's second line leaves out what
its heading says, and that the Flat view is as it was.

    cd tests && python3 -m unittest test_todo_threaded
"""

import re
import sys
import unittest
from pathlib import Path

import app_source

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "extras" / "status" / "app"
TODO = app_source.read(APP, only="AppTodo.swift")
DRIVE = app_source.read(APP, only="AppDriveTodo.swift")
sys.path.insert(0, str(ROOT / "tools"))


class TheThreadedViewIsOneList(unittest.TestCase):
    def body(self):
        start = TODO.index("func threadedList(")
        return TODO[start:TODO.index("func group(", start)]

    def test_the_threaded_view_draws_a_card_for_each_project_and_calls_no_group(self):
        self.assertNotIn("group(", self.body())
        self.assertIn("modifier(TodoCard())", self.body())
        self.assertIn("modifier(TodoCard(inner: true))", self.body())
        tab = TODO[TODO.index("struct TodoTabView"):TODO.index("func threadedList(")]
        self.assertIn("threadedList(z)", tab)
        self.assertNotIn("tag: true, count:", tab)

    def test_the_flat_view_keeps_its_groups(self):
        tab = TODO[TODO.index("struct TodoTabView"):TODO.index("func threadedList(")]
        self.assertIn('ForEach(z.groups) { g in group(g.name, m.shown(g.rows), empty: g.name == "Inbox" ? "Inbox clear." : "") }', tab)
        self.assertIn('group("Done today", m.shown(z.done), empty: "")', tab)
        self.assertIn(".modifier(TodoCard()).padding(.bottom, TodoMeasure.cardGap)", TODO[TODO.index("func group("):])

    def test_a_project_heading_and_a_thread_heading_each_have_an_arrow_that_folds(self):
        body = self.body()
        self.assertIn('kind: "project", open: open, fold: { m.fold(z.name, p.name) }', body)
        self.assertIn('kind: "thread", open: threadOpen, fold: { m.fold(z.name, p.name + "/" + th.name) }', body)
        self.assertIn("threadX: CGFloat = 16", TODO)
        self.assertIn("threadSize: CGFloat = 14", TODO)
        self.assertRegex(body, r"lines\(p\.own, heading: p\.name\)[^\n]*\s+ForEach\(p\.threads")

    def test_a_heading_with_nothing_under_it_is_not_drawn_and_done_today_counts_what_it_lists(self):
        body = self.body()
        self.assertIn("$0.own.isEmpty && $0.threads.allSatisfy { $0.rows.isEmpty }", body)
        self.assertIn("p.threads.filter { !$0.rows.isEmpty }", body)
        self.assertIn("let done = m.shown(z.done)", body)
        self.assertIn('heading("Done today", rows: done,', body)

    def test_a_hairline_sits_between_lines_only(self):
        lines = TODO[TODO.index("func lines("):TODO.index("func group(")]
        self.assertIn("if i > 0 { Divider()", lines)

    def test_the_list_takes_the_windows_width_between_the_pages_margins(self):
        self.assertNotIn("todoThreadedWidth", TODO)
        self.assertIn("static let marginX: CGFloat = 30", TODO)
        self.assertRegex(TODO, r"\.padding\(\.horizontal, TodoMeasure\.marginX\)[^\n]*\n\s*\.frame\(maxWidth: \.infinity, alignment: \.leading\)\s*\n\s*\.todoMark\(\"todo-column\"\)")


class TheFoldIsKept(unittest.TestCase):
    def test_the_key_is_the_one_the_issue_names(self):
        self.assertIn('"garrick-todo-fold-"', TODO)
        self.assertIn("func foldId(_ zone: String, _ project: String) -> String { zone + \"-\" + project }", TODO)

    def test_a_project_is_open_unless_its_key_says_folded(self):
        self.assertRegex(TODO, r'"\\\(\$0\.value\)" == "0"')
        self.assertIn("func isOpen(_ zone: String, _ project: String) -> Bool { !folded.contains(foldId(zone, project)) }", TODO)

    def test_the_drive_folds_and_clears(self):
        self.assertIn('case "toggle": todo.fold(zone, project)', DRIVE)
        self.assertIn("todo.fold(zone, project, clear: true)", DRIVE)
        self.assertIn("AppDriveTodo.swift", (APP / "sources.txt").read_text(encoding="utf-8").split())
        self.assertIn("driveTodo(op, command, id)", app_source.read(APP, only="AppDrive.swift"))


class ALinesSecondLine(unittest.TestCase):
    def meta(self):
        start = TODO.index("func threadedMeta(")
        return TODO[start:TODO.index("var metaLine: String", start)]

    def test_the_source_is_left_out_when_it_is_the_headings_name(self):
        self.assertIn("row.source.lowercased() == heading.lowercased() ? \"\" : row.source", self.meta())

    def test_the_section_is_a_chip_and_nothing_starts_with_a_dot(self):
        meta = self.meta()
        self.assertIn("RoundedRectangle(cornerRadius: 6)", meta)
        self.assertNotIn('"·', meta)
        self.assertNotIn("· ", re.sub(r"//.*", "", meta))

    def test_no_second_line_when_there_is_nothing_to_say(self):
        self.assertIn("if !source.isEmpty || !section.isEmpty || !rest.isEmpty {", self.meta())

    def test_the_flat_view_second_line_is_as_it_was(self):
        flat = TODO[TODO.index("var metaLine: String"):]
        self.assertIn('meta.append("· " + row.source)', flat)
        self.assertIn('return meta.joined(separator: "   ")', flat)


if __name__ == "__main__":
    unittest.main()
