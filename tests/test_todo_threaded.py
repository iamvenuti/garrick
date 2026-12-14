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

    def test_no_view_draws_a_card_any_more(self):
        # #851: a project is a heading and a thread a smaller one, not a card and a card inside it
        self.assertNotIn("TodoCard", TODO)
        self.assertNotIn("cardGap", TODO)
        self.assertNotIn("Divider().overlay", TODO)
        self.assertNotIn("TodoRowView(m: m, row: r, showName", TODO)

    def test_the_threaded_view_calls_no_group_but_the_sweeps(self):
        self.assertNotIn("group(", self.body())
        self.assertIn("newGroup(z, t.fresh)", self.body())
        tab = TODO[TODO.index("struct TodoTabView"):TODO.index("func threadedList(")]
        self.assertIn("threadedList(z)", tab)

    def test_the_flat_view_keeps_its_groups(self):
        tab = TODO[TODO.index("struct TodoTabView"):TODO.index("func threadedList(")]
        self.assertIn('ForEach(z.groups) { g in group(g.name, m.shown(g.rows), empty: g.name == "Inbox" ? "Nothing new from the sweep." : "") }', tab)
        self.assertIn('group("Done today", m.shown(z.done), empty: "")', tab)

    def test_a_project_heading_and_a_thread_heading_each_have_an_arrow_that_folds(self):
        body = self.body()
        self.assertIn('kind: "project", open: open, fold: { m.fold(z.name, p.name) }', body)
        self.assertIn('kind: "thread", open: threadOpen, fold: { m.fold(z.name, p.name + "/" + th.name) }', body)
        self.assertIn("threadSize: CGFloat = 14", TODO)
        self.assertRegex(body, r"lines\(p\.own, heading: p\.name\)[^\n]*\s+ForEach\(p\.threads")

    def test_a_heading_with_nothing_under_it_is_not_drawn_and_done_today_counts_what_it_lists(self):
        body = self.body()
        self.assertIn("$0.own.isEmpty && $0.threads.allSatisfy { $0.rows.isEmpty }", body)
        self.assertIn("p.threads.filter { !$0.rows.isEmpty }", body)
        self.assertIn("let done = m.shown(z.done)", body)
        self.assertIn('heading("Done today", rows: done,', body)

    def test_done_today_names_each_lines_thread_and_opens_its_note(self):
        """M2: no heading over a Done today line says its thread, so the line does, as in the Flat view."""
        self.assertIn("lines(done, heading: nil, place: true)", self.body())

    def test_no_hairline_sits_between_lines(self):
        lines = TODO[TODO.index("@ViewBuilder func lines("):TODO.index("func group(")]
        self.assertNotIn("Divider", lines)
        self.assertIn("ForEach(rows) { r in TodoRowView(m: m, row: r, place: place, heading: heading) }", lines)

    def test_each_level_is_one_step_in(self):
        body = self.body()
        self.assertIn("static let step: CGFloat = 20", TODO)
        self.assertIn("lines(p.own, heading: p.name).padding(.leading, TodoMeasure.step)", body)
        self.assertIn(".padding(.leading, TodoMeasure.step)\n", body)
        self.assertIn("lines(th.rows, heading: th.name).padding(.leading, 2 * TodoMeasure.step)", body)

    def test_the_list_takes_the_windows_width_between_the_pages_margins(self):
        self.assertNotIn("todoThreadedWidth", TODO)
        self.assertIn("static let marginX: CGFloat = 30", TODO)
        self.assertRegex(TODO, r"\.padding\(\.horizontal, TodoMeasure\.marginX\)[^\n]*\n\s*\.frame\(maxWidth: \.infinity, alignment: \.leading\)\s*\n\s*\.todoMark\(\"todo-column\"\)")


class TheUntriagedLinesAreShownOnce(unittest.TestCase):
    """#851: the sweep's lines are one group, not a chip on each line."""

    def test_the_group_is_named_for_what_it_holds_in_both_views(self):
        self.assertIn('let todoNewName = "Not sorted yet"', TODO)          # 0.95.0, L8: true of a line just typed too
        self.assertIn("heading(todoNewName, rows: rows, kind: \"project\"", TODO)
        self.assertIn("let shownName = foldable ? todoNewName : name", TODO)

    def test_a_swept_line_leaves_the_projects_and_is_the_first_group(self):
        model = TODO[TODO.index("func isNew("):TODO.index("func lines() -> [String]")]
        self.assertIn('r.file == "Todo.md" && !r.done && r.section == "Inbox"', model)
        self.assertIn("let rows = all.filter { !isNew($0) }", model)
        body = TODO[TODO.index("func threadedList("):TODO.index("func newGroup(")]
        self.assertLess(body.index("newGroup(z, t.fresh)"), body.index("ForEach(t.projects"))

    def test_no_line_carries_the_inbox_as_a_chip(self):
        row = TODO[TODO.index("struct TodoRowView"):TODO.index("// The dates a menu offers")]
        self.assertNotIn('"Inbox"', row)
        self.assertNotIn("RoundedRectangle(cornerRadius: 6)", row)
        self.assertIn('row.section == "Waiting on" && heading != nil', row)


class ALineIsOneLine(unittest.TestCase):
    def row(self):
        return TODO[TODO.index("struct TodoRowView"):TODO.index("// The dates a menu offers")]

    def test_the_source_is_left_out_when_it_is_the_headings_name(self):
        self.assertIn("row.source.lowercased() != (heading ?? \"\").lowercased()", self.row())

    def test_the_grey_words_follow_the_action_in_one_run_and_none_starts_with_a_dot(self):
        row = self.row()
        self.assertIn("text.append(tail)", row)
        self.assertIn("tail.foregroundColor = PageMeasure.muted", row)
        self.assertIn('tail.append(AttributedString("  ·  "))', row)
        self.assertIn('rest.joined(separator: "  ·  ")', row)
        self.assertEqual(1, TODO.count('var greySeparator: String { "   ·  " }'))
        self.assertNotIn('"· "', re.sub(r"//.*", "", row))

    def test_the_name_that_opens_a_note_is_drawn_as_a_link_not_as_grey_words(self):          # L8
        row = self.row()
        self.assertIn("for run in tail.runs where run.link != nil { tail[run.range].foregroundColor = Color.accentColor }", row)
        self.assertLess(row.index("tail.foregroundColor = PageMeasure.muted"), row.index("tail[run.range].foregroundColor"), "the grey is set after the link's colour and takes it back")

    def test_a_thread_is_said_after_the_words_only_where_no_heading_says_it(self):
        self.assertIn("if place && !p.name.isEmpty && !sameName { out.append((named, opens)) }", self.row())          # the name with its project (0.95.0, L8)

    def test_the_date_is_shown_when_set_and_the_empty_one_to_the_pointer_the_choice_and_the_keyboard(self):
        row = self.row()
        self.assertIn("let shown = row.when != nil || over || dateFocus || m.selected == row.id", row)
        self.assertIn(".opacity(done || !shown ? 0 : 1).disabled(done)", row)
        self.assertIn(".focused($dateFocus)", row)
        self.assertIn(".onHover { over = $0 }", row)
        # hidden is not gone: the control keeps its room, so a line's words do not move when the pointer arrives, and a screen reader has it
        self.assertNotIn("if shown", row)

    def test_the_menu_keeps_every_choice_it_had(self):
        row = self.row()
        self.assertIn("ForEach(todoDateChoices(today: m.today)", row)
        self.assertIn('Button("Clear the date") { m.setDate(row, "-") }', row)
        self.assertIn("m.setDate(row, choice.1)", row)
        self.assertIn("m.tick(row)", row)
        # the thread's name, where a line names it after its words, opens its note, as the name column's button did
        self.assertIn('piece.link = URL(string: "garrick-note:open")', row)
        self.assertIn(".environment(\\.openURL, OpenURLAction { _ in m.openNote(row); return .handled })", row)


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



class TheThreadIsNamedWithItsProject(unittest.TestCase):
    """0.95.0, L8: where no heading says the line's place (the sweep's group, the Flat view), its thread is named with its project, so two projects that each
    have a thread of one name give lines that read apart; the name that opens the note is the whole of it."""

    def test_the_grey_words_name_the_project_beside_the_thread(self):
        self.assertIn('p.name + " in " + row.project', TODO)
        self.assertIn("if place && !p.name.isEmpty && !sameName { out.append((named, opens)) }", TODO)

if __name__ == "__main__":
    unittest.main()
