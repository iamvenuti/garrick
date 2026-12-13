// The Todo tab, drawn by the app (0.89.0), and the tab row that chooses between it and the page's other tabs.
// The facts come from the read helper's `todo` document (view_todo.tab), never from a second reader; ticks, dates and new lines go through the
// one owner of what is in flight (AppActions.swift), so the page and this tab agree what a zone is busy with. The page keeps its own Todo
// tab for an app that does not draw this one.
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import AppKit
import SwiftUI
import WebKit

// MARK: the rows

struct TodoRow: Identifiable, Equatable {
	var zone = "", file = "", key = "", section = "", text = ""
	var label: String?, project = "", tname = "", unsure = false, note: String?
	var when: String?, late = false, done = false, waiting = false, priority: String?, also = 0, source = ""
	var id: String { zone + "\u{1}" + file + "\u{1}" + key }

	// The name column, as Your work draws it (and status.py's todo_place): the thread in bold with the zone and project under it; a project
	// and no thread, the project in bold and the zone alone under it; no place, nothing. An unsure line says `thread?`.
	var place: (name: String, below: String, unsure: Bool) {
		if unsure && (label ?? "").isEmpty { return ("thread?", "", true) }
		if !tname.isEmpty { return (tname, project.isEmpty ? zone : zone + " / " + project, false) }
		if !project.isEmpty { return (project, zone, false) }
		let l = label ?? ""
		return (l, l.isEmpty ? "" : zone, false)
	}

	// The key the page sorts A to Z by: the thread, then the action.
	var alpha: String { ((label ?? "").isEmpty ? (unsure ? "\u{FFFF}" : "") : label!).lowercased() + "\u{1}" + text.lowercased() }
}

struct TodoGroup: Identifiable { var name: String; var rows: [TodoRow]; var id: String { name } }

struct TodoZone: Identifiable {
	var name: String, file: String?
	var groups: [TodoGroup], done: [TodoRow]
	var open = 0, late = 0, undated = 0
	var id: String { name }
}

let todoSourcePattern = try! NSRegularExpression(pattern: #"\s+·\s+(\[[^\[\]]*\]\([^()\s]*\)|\[\[[^\[\]]*\]\])\s*$"#)
let todoLinkPattern = try! NSRegularExpression(pattern: #"\[([^\]]*)\]\([^)]*\)"#)

// A line's words as the tab shows them: a trailing source taken off (it goes to the meta line), links kept as their text.
func todoSplit(_ raw: String) -> (text: String, source: String) {
	var text = raw, source = ""
	let ns = raw as NSString
	if let m = todoSourcePattern.firstMatch(in: raw, range: NSRange(location: 0, length: ns.length)) {
		let found = ns.substring(with: m.range(at: 1))
		text = ns.substring(to: m.range.location)
		if found.hasPrefix("[[") { source = String(found.dropFirst(2).dropLast(2)) }
		else if let close = found.firstIndex(of: "]") { source = String(found[found.index(after: found.startIndex)..<close]) }
	}
	let t = text as NSString
	text = todoLinkPattern.stringByReplacingMatches(in: text, range: NSRange(location: 0, length: t.length), withTemplate: "$1")
	return (text, source)
}

func todoRows(_ list: [[String: Any]], zone: String) -> [TodoRow] {
	list.map { r in
		let split = todoSplit(r["text"] as? String ?? "")
		return TodoRow(zone: zone, file: r["file"] as? String ?? "", key: r["key"] as? String ?? "", section: r["section"] as? String ?? "",
		               text: split.text, label: r["label"] as? String, project: r["project"] as? String ?? "", tname: r["tname"] as? String ?? "",
		               unsure: r["unsure"] as? Bool == true, note: r["note"] as? String, when: r["when"] as? String,
		               late: r["late"] as? Bool == true, done: r["done"] as? Bool == true, waiting: r["waiting"] as? Bool == true,
		               priority: r["priority"] as? String, also: (r["also"] as? [Any])?.count ?? 0, source: split.source)
	}
}

// The date chip's words, from the day the document counts from: `Due today`, `Chase tomorrow`, `Due Mon 9 Mar`; none says `＋ date`.
func todoChip(_ row: TodoRow, today: String) -> String {
	guard let when = row.when else { return row.waiting ? "＋ chase date" : "＋ date" }
	let f = DateFormatter()
	f.locale = Locale(identifier: "en_US_POSIX")
	f.timeZone = TimeZone(identifier: "UTC")
	f.dateFormat = "yyyy-MM-dd"
	var rel = when
	if let a = f.date(from: when), let t = f.date(from: today) {
		let days = Int((a.timeIntervalSince(t) / 86400).rounded())
		if days == 0 { rel = "today" } else if days == 1 { rel = "tomorrow" } else {
			f.dateFormat = "EEE d MMM"
			rel = f.string(from: a)
		}
	}
	return (row.waiting ? "Chase " : "Due ") + rel
}

// MARK: the model

final class TodoModel: ObservableObject {
	@Published var zones: [TodoZone] = []
	@Published var today = ""
	@Published var zone = ""
	@Published var filter = "all"            // all, late, nodate
	@Published var sort = "alpha"            // alpha, date
	@Published var threaded = false
	@Published var selected: String?         // a row's id; follows the line when an edit changes its key
	@Published var draft = ""                // the new line being typed: never touched by a document
	@Published var target = "-"
	@Published var due = "-"
	@Published var overrides: [String: Bool] = [:]    // the box as clicked, until the note says so or the tick is refused
	@Published var dating: Set<String> = []           // lines whose date was just set and wait for their new key
	@Published var said = ""
	@Published var busy: [String] = []
	// The projects the Threaded view has folded, as `<zone>-<project>`: kept as `garrick-todo-fold-<zone>-<project>` ("0" is folded; no key, or "1", is open).
	@Published var folded: Set<String> = Set(defaults.dictionaryRepresentation().filter { $0.key.hasPrefix("garrick-todo-fold-") && "\($0.value)" == "0" }
		.map { String($0.key.dropFirst("garrick-todo-fold-".count)) })
	@Published var looks: [String: ZoneLook] = [:]   // each zone's colour and icon from Settings, read with each document
	@Published var targets: [String: [String]] = [:]  // the threads and projects a new line can go to, as the page lists them
	var fieldAppeared = 0                             // how often the draft field was made: a document must not make it again
	var seenBack = 0, seenToast = 0
	var seenEnds: [String] = []
	var marks: [String: TodoMark] = [:]                // where the Threaded view drew its headings and lines (not published: a measure, not a state)
	var textX: [String: CGFloat] = [:]                // where each row's action text starts, as drawn (not published: a measure, not a state)
	var opened: [[String: String]] = []               // what a click on a name asked to open (--drive records, and opens nothing)
	var open: ((URL, String?) -> Void)?
	var loaded = false

	init() {
		zone = defaults.string(forKey: "todo.zone") ?? ""
		filter = ["all", "late", "nodate"].contains(defaults.string(forKey: "todo.filter") ?? "") ? defaults.string(forKey: "todo.filter")! : "all"
		sort = defaults.string(forKey: "todo.sort") == "date" ? "date" : "alpha"
		threaded = defaults.string(forKey: "todo.view") == "threaded"
	}

	var current: TodoZone? { zones.first { $0.name == zone } ?? zones.first }
	var late: Int { current?.late ?? 0 }

	func choose(zone z: String) { zone = z; defaults.set(z, forKey: "todo.zone") }
	func set(filter f: String) { filter = f; defaults.set(f, forKey: "todo.filter") }
	func set(sort s: String) { sort = s; defaults.set(s, forKey: "todo.sort") }
	func foldId(_ zone: String, _ project: String) -> String { zone + "-" + project }
	func isOpen(_ zone: String, _ project: String) -> Bool { !folded.contains(foldId(zone, project)) }
	// A click on a project's chevron or its name; `open` (a drive's) sets it, and `nil` with `clear` takes the key away.
	func fold(_ zone: String, _ project: String, open: Bool? = nil, clear: Bool = false) {
		let id = foldId(zone, project)
		if clear { folded.remove(id); defaults.removeObject(forKey: "garrick-todo-fold-" + id); return }
		let now = open ?? !isOpen(zone, project)
		if now { folded.remove(id) } else { folded.insert(id) }
		defaults.set(now ? "1" : "0", forKey: "garrick-todo-fold-" + id)
	}
	func set(threaded t: Bool) { threaded = t; defaults.set(t ? "threaded" : "flat", forKey: "todo.view") }

	// A document from the helper: the lists change, and nothing the person is typing does.
	func apply(_ doc: [String: Any]) {
		today = doc["today"] as? String ?? today
		var out: [TodoZone] = []
		for z in doc["zones"] as? [[String: Any]] ?? [] {
			let name = z["zone"] as? String ?? ""
			var groups: [TodoGroup] = []
			for g in z["groups"] as? [[String: Any]] ?? [] {
				groups.append(TodoGroup(name: g["name"] as? String ?? "", rows: todoRows(g["rows"] as? [[String: Any]] ?? [], zone: name)))
			}
			out.append(TodoZone(name: name, file: z["file"] as? String, groups: groups, done: todoRows(z["done"] as? [[String: Any]] ?? [], zone: name),
			                    open: z["open"] as? Int ?? 0, late: z["late"] as? Int ?? 0, undated: z["undated"] as? Int ?? 0))
		}
		zones = out
		let looks = readZoneLooks()
		if looks != self.looks { self.looks = looks }
		if !out.contains(where: { $0.name == zone }) { zone = out.first(where: { $0.name == "Work" })?.name ?? out.first?.name ?? "" }
		let all = out.flatMap { $0.groups.flatMap { $0.rows } + $0.done }
		// A box as clicked is kept while its tick is on its way, and let go once the note shows it, or nothing is in flight for it.
		for (id, want) in overrides {
			let row = all.first { $0.id == id }
			if row == nil || row!.done == want || !inFlight(id) { overrides[id] = nil }
		}
		dating = dating.filter { id in all.contains { $0.id == id } && inFlight(id) }
		if let s = selected, !all.contains(where: { $0.id == s }) { selected = nil }
		loaded = true
	}

	func inFlight(_ id: String) -> Bool {
		let parts = id.components(separatedBy: "\u{1}")
		guard parts.count == 3 else { return false }
		let zone = parts[0], key = parts[2]
		if workActions.queue.contains(where: { let q = $0["q"] as? WorkJSON; return q?["zone"] as? String == zone && q?["key"] as? String == key }) { return true }
		return workActions.entries.contains { e in
			guard e["out"] == nil, let q = e["q"] as? WorkJSON, q["zone"] as? String == zone else { return false }
			return (q["keys"] as? [String])?.contains(key) == true || q["key"] as? String == key
		}
	}

	// The owner of what is in flight changed: a refused batch puts its boxes back, and what it said is shown.
	func changed() {
		for b in workActions.backs {
			guard let n = b["n"] as? Int, n > seenBack else { continue }
			seenBack = max(seenBack, n)
			let z = b["z"] as? String ?? ""
			for k in b["keys"] as? [String] ?? [] { overrides = overrides.filter { !($0.key.hasPrefix(z + "\u{1}") && $0.key.hasSuffix("\u{1}" + k)) } }
		}
		if workActions.toastCount > seenToast { seenToast = workActions.toastCount; said = workActions.toastText }
		// A batch the record refused: its sentence, as the reply gave it, word for word (a wall's sentence is the rules' own).
		for e in workActions.entries {
			guard let op = e["op"] as? String, !seenEnds.contains(op), let out = e["out"] as? WorkJSON, out["ok"] as? Bool == false else { continue }
			seenEnds.append(op)
			seenEnds = Array(seenEnds.suffix(100))
			said = out["say"] as? String ?? said
		}
		busy = Array(Set(workActions.entries.filter { $0["out"] == nil }.compactMap { ($0["q"] as? WorkJSON)?["zone"] as? String })).sorted()
		objectWillChange.send()
	}

	// A reply to a request the app sent: a line whose date changed has a new key, and the selected line follows it.
	func replied(_ request: WorkJSON, _ said: WorkJSON) {
		guard let nk = said["new_key"] as? String, let zone = request["zone"] as? String, let key = request["key"] as? String, nk != key else { return }
		let file = request["file"] as? String ?? ""
		let old = zone + "\u{1}" + file + "\u{1}" + key, new = zone + "\u{1}" + file + "\u{1}" + nk
		if selected == old { selected = new }
		if dating.contains(old) { dating.remove(old); dating.insert(new) }
	}

	func shownDone(_ row: TodoRow) -> Bool { overrides[row.id] ?? row.done }

	func tick(_ row: TodoRow) {
		let d = !shownDone(row)
		overrides[row.id] = d
		workActions.tick(["v": d ? "todo-done" : "todo-undo", "z": row.zone, "f": row.file, "k": row.key], words: String(row.text.prefix(80)))
	}

	func setDate(_ row: TodoRow, _ iso: String) {
		if let busy = workActions.running(row.zone) {
			workActions.note("\(row.zone) is still busy: \(busy["say"] as? String ?? "")")
			return workActions.publish()
		}
		dating.insert(row.id)
		workActions.act(["verb": "todo-date", "zone": row.zone, "file": row.file, "key": row.key, "date": iso], say: "Dating it…", lines: nil)
	}

	func add() {
		let text = draft.split(whereSeparator: { $0 == " " || $0 == "\n" || $0 == "\t" }).joined(separator: " ")
		guard !text.isEmpty, let z = current?.name else { return }
		if workActions.running(z) != nil {
			said = "\(z) is still busy. Add it when that is done."
			return
		}
		workActions.act(["verb": "todo-add", "zone": z, "target": target, "date": due, "text": text], say: "Adding to \(z): \(text.prefix(60))…", lines: nil)
		draft = ""
		target = "-"
		due = "-"
	}

	// The workspace-relative note is `Zones/<zone>/<project>/<project>.md`, `System/<project>/<project>.md` or a thread's own note.
	func noteHasPlace(_ note: String) -> Bool {
		let p = note.split(separator: "/").map(String.init)
		guard let last = p.last, last.hasSuffix(".md"), p.count >= 3, String(last.dropLast(3)) == p[p.count - 2], ["Zones", "System"].contains(p[0]) else { return false }
		return (p[0] == "Zones" && p.count == 4) || (p[0] == "System" && p.count == 3) || (p.count >= 5 && p[p.count - 3] == "Threads")
	}

	func openNote(_ row: TodoRow) {
		guard let note = row.note, !note.isEmpty else { return }
		let url = liveFileLink(note)
		// A line that names its thread opens as the thread's row does: with its place, the folder of the note.
		// The page gives a place only to a hub note, a System project note or a thread's own note (Links.place): any other note opens as a file.
		let place = (!(row.label ?? "").isEmpty && noteHasPlace(note)) ? workspace.appendingPathComponent(note).deletingLastPathComponent().standardizedFileURL.path : nil
		opened.append(["open": url, "place": place ?? ""])
		if !driving, let u = URL(string: url) { open?(u, place) }
	}

	// The rows a zone shows: the filter, the sort and the view as the page's Todo tab had them.
	func shown(_ rows: [TodoRow]) -> [TodoRow] {
		var out = rows.filter { filter == "late" ? $0.late : filter == "nodate" ? $0.when == nil : true }
		if sort == "date" {
			out.sort { a, b in
				if a.when != b.when { guard let x = a.when else { return false }; guard let y = b.when else { return true }; return x < y }
				return a.alpha < b.alpha
			}
		} else {
			out.sort { $0.alpha < $1.alpha }
		}
		return out
	}

	// The Threaded view: a group for each project, its own lines first, then a group for each thread; a line with no place is under No thread.
	func threads(_ z: TodoZone) -> (projects: [(name: String, own: [TodoRow], threads: [(name: String, rows: [TodoRow])])], loose: [TodoRow]) {
		let rows = z.groups.flatMap { $0.rows }
		var by: [String: [String: [TodoRow]]] = [:]
		var loose: [TodoRow] = []
		for r in rows {
			if r.project.isEmpty { loose.append(r) } else { by[r.project, default: [:]][r.tname, default: []].append(r) }
		}
		let byName = { (a: String, b: String) in a.lowercased() < b.lowercased() }
		let projects = by.keys.sorted(by: byName).map { p -> (name: String, own: [TodoRow], threads: [(name: String, rows: [TodoRow])]) in
			let t = by[p] ?? [:]
			return (p, shown(t[""] ?? []), t.keys.filter { !$0.isEmpty }.sorted(by: byName).map { ($0, shown(t[$0] ?? [])) })
		}
		return (projects, shown(loose))
	}

	func lines() -> [String] {
		var out = ["todo:"]
		out.append("  zone: " + zones.map { $0.name + ($0.name == (current?.name ?? "") ? "*" : "") + ($0.open > 0 ? " \($0.open)" : "") }.joined(separator: ", "))
		out.append("  show: " + ["all", "late", "nodate"].map { $0 + ($0 == filter ? "*" : "") }.joined(separator: ", ")
		           + " | view: " + (threaded ? "threaded*" : "flat*") + " | sort: " + sort + "*")
		guard let z = current else { return out }
		out.append("  summary: \(z.open) open, \(z.late) late, \(z.undated) without a date")
		func row(_ r: TodoRow) -> String {
			let p = r.place
			var meta: [String] = []
			if !r.source.isEmpty { meta.append("· " + r.source) }
			if r.priority == "🔺" || r.priority == "⏫" { meta.append((r.priority == "🔺" ? "highest" : "high") + " priority") }
			if r.also > 0 { meta.append("also in \(r.also) more") }
			if r.file != "Todo.md" { meta.append("in the thread note") }
			return "    row: [" + (shownDone(r) ? "x" : " ") + "] " + p.name + " | " + p.below + " | " + r.text + " | " + todoChip(r, today: today)
				+ (meta.isEmpty ? "" : " | " + meta.joined(separator: "; "))
		}
		for g in z.groups {
			out.append("  group: " + g.name + " (\(g.rows.count))")
			for r in shown(g.rows) { out.append(row(r)) }
		}
		if !z.done.isEmpty {
			out.append("  group: Done today (\(z.done.count))")
			for r in shown(z.done) { out.append(row(r)) }
		}
		return out
	}
}

// MARK: the tab row

struct TabItem: Identifiable, Equatable {
	var t: String, l: String, b = "", w = "", c = false
	var id: String { t }
}

final class TabsModel: ObservableObject {
	@Published var items: [TabItem] = []
	@Published var selected = "overview"
	@Published var todoLate = 0
	var choose: ((String) -> Void)?
}

struct TabRowView: View {
	@ObservedObject var tabs: TabsModel
	var body: some View {
		HStack(spacing: 2) {
			ForEach(tabs.items) { item in
				let badge = item.t == "todo" ? (tabs.todoLate > 0 ? String(tabs.todoLate) : "") : item.b
				let crit = item.t == "todo" ? true : item.c
				Button(action: { tabs.choose?(item.t) }) {
					HStack(spacing: 6) {
						Text(item.l).fontWeight(.semibold)
						if !badge.isEmpty {
							Text(badge).font(.caption.weight(.bold)).padding(.horizontal, 6)
								.background(Capsule().fill(crit ? Color.red.opacity(0.15) : Color.orange.opacity(0.18)))
								.foregroundColor(crit ? .red : .orange)
								.accessibilityLabel(item.t == "todo" ? "\(badge) actions are late" : (item.w.isEmpty ? badge : item.w))
						}
					}
					.foregroundColor(tabs.selected == item.t ? .primary : .secondary)
					.padding(.horizontal, 12).padding(.top, 8).padding(.bottom, 7)
					.overlay(Rectangle().fill(tabs.selected == item.t ? Color.accentColor : Color.clear).frame(height: 2), alignment: .bottom)
					.contentShape(Rectangle())
				}
				.buttonStyle(.plain)
				.accessibilityAddTraits(tabs.selected == item.t ? [.isSelected, .isButton] : .isButton)
			}
			Spacer()
		}
		.padding(.horizontal, 12)
		.frame(height: 36)
		.overlay(Divider(), alignment: .bottom)
	}
}

// MARK: the tab

// Tells where a view starts, when it first appears and whenever that changes (onChange has one form before macOS 14 and another from it).
struct MeasureX: ViewModifier {
	let x: CGFloat
	let tell: (CGFloat) -> Void
	func body(content: Content) -> some View {
		if #available(macOS 14.0, *) {
			content.onAppear { tell(x) }.onChange(of: x) { _, v in tell(v) }
		} else {
			content.onAppear { tell(x) }.onChange(of: x) { v in tell(v) }
		}
	}
}

// What the page's Todo tab measures (status.py TODO_CSS and the main column), in points: the same numbers the window draws from, with PageMeasure's sizes and colours.
enum TodoMeasure {
	static let marginX: CGFloat = 30         // main{padding:22px 30px}
	static let marginTop: CGFloat = 22
	static let card: CGFloat = 14            // .tgroup radius
	static let cardGap: CGFloat = 12         // .tgroup margin-bottom
	static let headX: CGFloat = 16           // .tgroup>summary padding: 12px 16px
	static let headY: CGFloat = 12
	static let rowsX: CGFloat = 8            // .trows padding: 0 8px 6px
	static let rowsBottom: CGFloat = 6
	static let rowX: CGFloat = 8             // .trow padding: 9px 8px
	static let rowY: CGFloat = 9
	static let rowGap: CGFloat = 10          // .trow gap
	static let tickColumn: CGFloat = 22      // .trow grid: 22px
	static let tick: CGFloat = 18            // .tick
	static let inset: CGFloat = 8            // .tthread margin: 0 8px 8px
	static let threadX: CGFloat = 16         // a thread heading: its card is 8 points in, its text 8 more than the project's, with its arrow (the page: 5)
	static let threadSize: CGFloat = 14      // the thread heading: one step under the project's 17 and under its lines' 15
	static let threadY: CGFloat = 9
	static let name: CGFloat = 190           // the name column of a line that names its thread (the page's clamp(130px,22%,240px) at the window's usual width)
	static var grid: Color { Color(NSColor.separatorColor).opacity(0.55) }       // --grid: the line between two lines, the edge of a thread's card
	static var line: Color { PageMeasure.rule }                                  // --line: a card's edge
	static var surface: Color { Color(NSColor.controlBackgroundColor) }          // --surface
	static var wash: Color { Color.primary.opacity(0.07) }                       // --wash: the chosen filter, a hovered line
}

// A card as the page draws a group: its ground, its edge, its corners; a thread's card inside a project is lighter, with the grid's edge and no shadow.
struct TodoCard: ViewModifier {
	var inner = false
	func body(content: Content) -> some View {
		content.background(RoundedRectangle(cornerRadius: TodoMeasure.card).fill(TodoMeasure.surface))
			.overlay(RoundedRectangle(cornerRadius: TodoMeasure.card).stroke(inner ? TodoMeasure.grid : TodoMeasure.line))
	}
}

struct TodoRowView: View {
	@ObservedObject var m: TodoModel
	let row: TodoRow
	let showName: Bool
	var tag = false          // the Threaded view: the section a line sits in (Inbox or Waiting on) says itself, as the page's tag does
	var heading: String?     // the Threaded view's line under a heading: its second line says only what that heading does not

	var body: some View {
		let p = row.place
		let done = m.shownDone(row)
		ViewThatFits(in: .horizontal) {
			HStack(alignment: .top, spacing: TodoMeasure.rowGap) {
				box(done).frame(width: TodoMeasure.tickColumn, alignment: .leading)
				if showName { name(p).frame(width: TodoMeasure.name, alignment: .leading) }
				words(done).frame(minWidth: 200, maxWidth: .infinity, alignment: .leading)
				dateMenu(done)
			}
			// The window is too narrow for the name beside the words: the name goes above them. The date stays at the end of the line.
			HStack(alignment: .top, spacing: TodoMeasure.rowGap) {
				box(done).frame(width: TodoMeasure.tickColumn, alignment: .leading)
				VStack(alignment: .leading, spacing: 4) {
					if showName && !p.name.isEmpty { name(p) }
					words(done)
				}.frame(maxWidth: .infinity, alignment: .leading)
				dateMenu(done)
			}
		}
		.padding(.vertical, TodoMeasure.rowY).padding(.horizontal, TodoMeasure.rowX)
		.background(RoundedRectangle(cornerRadius: 8).fill(m.selected == row.id ? Color.accentColor.opacity(0.14) : Color.clear))
		.contentShape(Rectangle())
		.onTapGesture { m.selected = row.id }
		.opacity(m.dating.contains(row.id) ? 0.6 : 1)
		.accessibilityElement(children: .contain)
		.todoMark(heading == nil ? "" : "todo-line-" + row.key, row.text)
	}

	// The page's tick: a rounded box with its own edge, empty until done, then the page's green with a check.
	func box(_ done: Bool) -> some View {
		Button(action: { m.tick(row) }) {
			ZStack {
				RoundedRectangle(cornerRadius: 5).fill(done ? Color.green : Color(NSColor.controlBackgroundColor))
				RoundedRectangle(cornerRadius: 5).stroke(done ? Color.green : Color(NSColor.tertiaryLabelColor), lineWidth: 1.5)
				if done { Image(systemName: "checkmark").font(.system(size: 10, weight: .heavy)).foregroundColor(.white) }
			}.frame(width: TodoMeasure.tick, height: TodoMeasure.tick).padding(.top, 1)
		}
		.buttonStyle(.plain)
		.help(done ? "Reopen" : "Mark done")
		.accessibilityLabel((done ? "Reopen: " : "Mark done: ") + String(row.text.prefix(80)))
	}

	@ViewBuilder func name(_ p: (name: String, below: String, unsure: Bool)) -> some View {
		VStack(alignment: .leading, spacing: 1) {
			if !p.name.isEmpty {
				if row.note != nil && !p.unsure {
					Button(action: { m.openNote(row) }) { Text(p.name).font(PageMeasure.font(PageMeasure.body, .semibold)).foregroundColor(.accentColor).multilineTextAlignment(.leading) }
						.buttonStyle(.plain)
				} else {
					Text(p.name).font(PageMeasure.font(PageMeasure.body, p.unsure ? .regular : .semibold)).foregroundColor(p.unsure ? PageMeasure.muted : .primary)
				}
			}
			if !p.below.isEmpty { Text(p.below).font(PageMeasure.font(PageMeasure.meta)).foregroundColor(PageMeasure.muted) }
		}
	}

	func words(_ done: Bool) -> some View {
		VStack(alignment: .leading, spacing: 3) {
			Text(row.text).font(PageMeasure.font(PageMeasure.body)).strikethrough(done).foregroundColor(done ? PageMeasure.muted : .primary).fixedSize(horizontal: false, vertical: true)
			if let h = heading { threadedMeta(h) } else {
				let meta = metaLine
				if !meta.isEmpty { Text(meta).font(PageMeasure.font(PageMeasure.meta)).foregroundColor(PageMeasure.muted) }
			}
		}
		.background(GeometryReader { g in
			Color.clear.modifier(MeasureX(x: g.frame(in: .named("todotab")).minX) { m.textX[row.id] = $0 })
		})
	}

	// The Threaded view's second line: the source when it is not the heading's name, then the section as a small chip, then priority and "also in N more".
	// Nothing to say, no line. No leading "·".
	var threadedRest: [String] {
		var rest: [String] = []
		if row.priority == "🔺" || row.priority == "⏫" { rest.append((row.priority == "🔺" ? "highest" : "high") + " priority") }
		if row.also > 0 { rest.append("also in \(row.also) more") }
		if row.file != "Todo.md" { rest.append("in the thread note") }
		return rest
	}

	@ViewBuilder func threadedMeta(_ heading: String) -> some View {
		let source = row.source.lowercased() == heading.lowercased() ? "" : row.source
		let section = (row.file == "Todo.md" && !row.done && ["Inbox", "Waiting on"].contains(row.section)) ? row.section : ""
		let rest = threadedRest
		if !source.isEmpty || !section.isEmpty || !rest.isEmpty {
			HStack(spacing: 8) {
				if !source.isEmpty { Text(source) }
				if !section.isEmpty {
					Text(section).font(PageMeasure.font(PageMeasure.meta)).padding(.horizontal, 6)
						.overlay(RoundedRectangle(cornerRadius: 6).stroke(TodoMeasure.line))
				}
				if !rest.isEmpty { Text(rest.joined(separator: "   ")) }
			}
			.font(PageMeasure.font(PageMeasure.meta)).foregroundColor(PageMeasure.muted)
			.todoMark("todo-meta-" + row.key, ([source] + (section.isEmpty ? [] : [section]) + rest).filter { !$0.isEmpty }.joined(separator: " "))
		}
	}

	var metaLine: String {
		var meta: [String] = []
		if !row.source.isEmpty { meta.append("· " + row.source) }
		if tag && row.file == "Todo.md" && !row.done && ["Inbox", "Waiting on"].contains(row.section) { meta.append(row.section) }
		if row.priority == "🔺" || row.priority == "⏫" { meta.append((row.priority == "🔺" ? "highest" : "high") + " priority") }
		if row.also > 0 { meta.append("also in \(row.also) more") }
		if row.file != "Todo.md" { meta.append("in the thread note") }
		return meta.joined(separator: "   ")
	}

	// The page's date chip: its edge in the line's colour, dashed and muted when there is no date. At the end of every line, wrapped or not.
	func dateMenu(_ done: Bool) -> some View {
		let chip = todoChip(row, today: m.today)
		return Menu {
			ForEach(todoDateChoices(today: m.today), id: \.1) { choice in
				Button(choice.0 + "  " + choice.2) { m.setDate(row, choice.1) }
			}
			if row.when != nil { Divider(); Button("Clear the date") { m.setDate(row, "-") } }
		} label: {
			Text(chip).font(PageMeasure.font(PageMeasure.meta)).foregroundColor(row.late ? .red : (row.when == nil ? PageMeasure.muted : PageMeasure.soft))
				.padding(.horizontal, 9).padding(.vertical, 3)
				.overlay(RoundedRectangle(cornerRadius: 7).stroke(row.late ? Color.red.opacity(0.5) : TodoMeasure.line,
				                                                  style: StrokeStyle(lineWidth: 1, dash: row.when == nil ? [3] : [])))
				.todoMark("todo-date-" + row.key, chip)
		}
		.menuStyle(.button).buttonStyle(.plain).menuIndicator(.hidden).fixedSize()
		.opacity(done ? 0 : 1).disabled(done)
	}
}

// The dates a menu offers, worked out from the day the document counts from: label, ISO date, how it reads.
func todoDateChoices(today: String) -> [(String, String, String)] {
	let f = DateFormatter()
	f.locale = Locale(identifier: "en_US_POSIX")
	f.timeZone = TimeZone(identifier: "UTC")
	f.dateFormat = "yyyy-MM-dd"
	guard let t = f.date(from: today) else { return [] }
	let cal = Calendar(identifier: .gregorian)
	func at(_ n: Int) -> Date { t.addingTimeInterval(Double(n) * 86400) }
	func weekday(_ d: Date) -> Int { var c = cal; c.timeZone = TimeZone(identifier: "UTC")!; return c.component(.weekday, from: d) - 1 }
	func next(_ w: Int) -> Date { let k = (w - weekday(t) + 7) % 7; return at(k == 0 ? 7 : k) }
	let raw: [(String, Date)] = [("Today", at(0)), ("Tomorrow", at(1)), (weekday(t) == 5 ? "Next Friday" : "Friday", next(5)), ("Next Monday", next(1)),
	                             ("In a week", at(7)), ("In two weeks", at(14))]
	var seen: Set<String> = []
	var out: [(String, String, String)] = []
	for (label, d) in raw {
		f.dateFormat = "yyyy-MM-dd"
		let iso = f.string(from: d)
		if seen.contains(iso) { continue }
		seen.insert(iso)
		f.dateFormat = "EEE d MMM"
		out.append((label, iso, f.string(from: d)))
	}
	return out
}

// Where the Threaded view drew each heading, line and second line, in the tab's own coordinates, with the words it drew: the cases measure them (--drive todomarks).
struct TodoMark: Equatable { var rect: CGRect; var text: String }
struct TodoMarks: PreferenceKey {
	static var defaultValue: [String: TodoMark] = [:]
	static func reduce(value: inout [String: TodoMark], nextValue: () -> [String: TodoMark]) { value.merge(nextValue()) { $1 } }
}
extension View {
	func todoMark(_ id: String, _ text: String = "") -> some View {
		background(GeometryReader { g in
			Color.clear.preference(key: TodoMarks.self, value: id.isEmpty ? [:] : [id: TodoMark(rect: g.frame(in: .named("todowin")), text: text)])
		})
	}
}

// A zone's picture for a menu: its icon in its colour, else its colour as a dot, else a dashed circle (Settings' Look draws the same).
func todoZoneImage(_ look: ZoneLook?) -> NSImage {
	if let look, let symbol = look.symbol, let base = NSImage(systemSymbolName: symbol, accessibilityDescription: nil) {
		if let colour = look.colour {
			let tinted = base.withSymbolConfiguration(NSImage.SymbolConfiguration(paletteColors: [askZoneColour(colour)])) ?? base
			tinted.isTemplate = false
			return tinted
		}
		base.isTemplate = true
		return base
	}
	return zoneDot(look?.colour)
}

// The page's segmented control (.seg): a ground, an edge, small corners; the chosen one marked by the light wash, never by the accent colour.
struct PageSeg<T: Hashable>: View {
	let id: String
	let items: [(String, T)]
	let selection: T
	let pick: (T) -> Void
	var body: some View {
		HStack(spacing: 0) {
			ForEach(Array(items.enumerated()), id: \.offset) { _, item in
				let on = item.1 == selection
				Button { pick(item.1) } label: {
					Text(item.0).font(PageMeasure.font(PageMeasure.meta, on ? .semibold : .regular)).foregroundColor(on ? .primary : PageMeasure.soft)
						.padding(.horizontal, 12).padding(.vertical, 5)
						.background(RoundedRectangle(cornerRadius: 6).fill(on ? TodoMeasure.wash : Color.clear)).contentShape(Rectangle())
				}
				.buttonStyle(.plain).accessibilityLabel(item.0).accessibilityIdentifier("todo-\(id)-\(item.0)")
				.accessibilityAddTraits(on ? [.isSelected, .isButton] : .isButton)
			}
		}
		.padding(2).background(RoundedRectangle(cornerRadius: 8).fill(TodoMeasure.surface)).overlay(RoundedRectangle(cornerRadius: 8).stroke(TodoMeasure.line))
		.accessibilityElement(children: .contain).accessibilityIdentifier("todo-" + id)
	}
}

struct TodoTabView: View {
	@ObservedObject var m: TodoModel
	var body: some View {
		VStack(alignment: .leading, spacing: 0) {
			if !m.said.isEmpty {
				Text(m.said).font(PageMeasure.font(PageMeasure.meta)).padding(8).frame(maxWidth: .infinity, alignment: .leading).background(Color.orange.opacity(0.12))
					.accessibilityLabel(m.said)
			}
			if m.loaded, m.zones.isEmpty {
				Text("No actions yet.").foregroundColor(.secondary).padding(20)
			}
			ScrollView {
				// The page's main column: its margins on every side, and the window's whole width between them.
				VStack(alignment: .leading, spacing: 0) {
					bar.padding(.bottom, 14)
					if let z = m.current {
						summary(z).padding(.bottom, 12)
						addLine(z).padding(.bottom, 14)
						if m.threaded {
							threadedList(z)
						} else {
							ForEach(z.groups) { g in group(g.name, m.shown(g.rows), empty: g.name == "Inbox" ? "Inbox clear." : "") }
							if !z.done.isEmpty { group("Done today", m.shown(z.done), empty: "") }
						}
					}
				}
				.padding(.horizontal, TodoMeasure.marginX).padding(.top, TodoMeasure.marginTop).padding(.bottom, 40)
				.frame(maxWidth: .infinity, alignment: .leading)
				.todoMark("todo-column")
				.coordinateSpace(name: "todotab")
			}
			.todoMark("todo-scroll")
		}
		.coordinateSpace(name: "todowin")
		.onPreferenceChange(TodoMarks.self) { m.marks = $0 }
	}

	// One control for every zone, at any number of them: the chosen zone with its icon in its colour and its count; the menu lists every zone the same way.
	var zonePicker: some View {
		Group {
			if m.zones.count > 1 {
				let now = m.current?.name ?? ""
				let open = m.current?.open ?? 0
				Menu {
					ForEach(m.zones) { z in
						Button { m.choose(zone: z.name) } label: {
							Label { Text(z.name + (z.open > 0 ? "  \(z.open)" : "")) } icon: { Image(nsImage: todoZoneImage(m.looks[z.name])) }
						}
					}
				} label: {
					HStack(spacing: 6) {
						Image(nsImage: todoZoneImage(m.looks[now])).accessibilityHidden(true)
						Text(now).font(PageMeasure.font(PageMeasure.meta, .semibold)).foregroundColor(m.looks[now]?.colour.map { Color(askZoneColour($0)) } ?? .primary)
						if open > 0 { Text("\(open)").font(PageMeasure.font(PageMeasure.meta)).foregroundColor(PageMeasure.muted) }
						Image(systemName: "chevron.up.chevron.down").font(.system(size: 8, weight: .semibold)).foregroundColor(PageMeasure.muted).accessibilityHidden(true)
					}
					.padding(.horizontal, 10).padding(.vertical, 5)
					.background(RoundedRectangle(cornerRadius: 8).fill(TodoMeasure.surface)).overlay(RoundedRectangle(cornerRadius: 8).stroke(TodoMeasure.line))
				}
				.menuStyle(.button).buttonStyle(.plain).menuIndicator(.hidden).fixedSize()
				.accessibilityLabel("Zone").accessibilityValue(now).accessibilityIdentifier("todo-zone")
			}
		}
	}
	var showPicker: some View {
		PageSeg(id: "show", items: [("All", "all"), ("Late", "late"), ("No date", "nodate")], selection: m.filter) { m.set(filter: $0) }
	}
	var viewPicker: some View {
		PageSeg(id: "view", items: [("Flat", false), ("Threaded", true)], selection: m.threaded) { m.set(threaded: $0) }
	}
	var sortPicker: some View {
		PageSeg(id: "sort", items: [("A–Z", "alpha"), ("Due date", "date")], selection: m.sort) { m.set(sort: $0) }
	}

	// The page's bar: its controls with 14 points between them, wrapping to a second row where the window is narrow.
	var bar: some View {
		ViewThatFits(in: .horizontal) {
			HStack(spacing: 14) { zonePicker; showPicker; viewPicker; sortPicker; Spacer(minLength: 0) }
			VStack(alignment: .leading, spacing: 10) {
				HStack(spacing: 14) { zonePicker; showPicker; Spacer(minLength: 0) }
				HStack(spacing: 14) { viewPicker; sortPicker; Spacer(minLength: 0) }
			}
			ScrollView(.horizontal, showsIndicators: false) {
				HStack(spacing: 14) { zonePicker; showPicker; viewPicker; sortPicker }
			}
		}
	}

	// The page's count line (.tsum): open, late, without a date; the numbers in the ink, the rest in the page's second ink.
	func summary(_ z: TodoZone) -> some View {
		HStack(spacing: 4) {
			Text("\(z.open)").fontWeight(.bold).foregroundColor(.primary); Text("open ·")
			Text("\(z.late)").fontWeight(.bold).foregroundColor(z.late > 0 ? .red : .primary)
			Text("late ·").foregroundColor(z.late > 0 ? .red : PageMeasure.soft)
			Text("\(z.undated)").fontWeight(.bold).foregroundColor(.primary); Text("without a date")
			if !m.busy.isEmpty, m.busy.contains(z.name) { Text("· working…").foregroundColor(PageMeasure.muted) }
			Spacer(minLength: 0)
		}
		.font(PageMeasure.font(PageMeasure.meta)).foregroundColor(PageMeasure.soft).padding(.horizontal, 2)
	}

	// The new line, typed in place, at the list's own left and right edges: a document that changes the list never touches this field.
	func addLine(_ z: TodoZone) -> some View {
		HStack(spacing: 8) {
			TextField("Add an action to \(z.name)", text: $m.draft, onCommit: { m.add() })
				.textFieldStyle(.roundedBorder).todoMark("todo-add").onAppear { m.fieldAppeared += 1 }
			Picker("Thread", selection: $m.target) {
				Text("No thread").tag("-")
				ForEach(m.targets[z.name] ?? [], id: \.self) { Text($0.replacingOccurrences(of: "/", with: " / ")).tag($0) }
			}.frame(width: 190)
			Picker("Date", selection: $m.due) {
				Text("No date").tag("-")
				ForEach(todoDateChoices(today: m.today).prefix(3), id: \.1) { Text($0.0).tag($0.1) }
			}.frame(width: 130)
			Button("Add") { m.add() }.disabled(m.draft.trimmingCharacters(in: .whitespaces).isEmpty || z.file == nil)
		}
		.labelsHidden().font(PageMeasure.font(PageMeasure.meta))
	}

	// The Threaded view, as the page draws it: a card for each project (its name, its count and its late count; the chevron folds it), the project's own lines first,
	// then a lighter card for each thread inside it. One step in from the card's edge for each level: the project's heading, the thread's, the lines. A hairline
	// between two lines, on every line but the first, in every card.
	func threadedList(_ z: TodoZone) -> some View {
		let t = m.threads(z)
		let done = m.shown(z.done)
		return VStack(alignment: .leading, spacing: TodoMeasure.cardGap) {
			// A heading with nothing under it (a *Show* filter took its lines) is not drawn.
			ForEach(t.projects.filter { !($0.own.isEmpty && $0.threads.allSatisfy { $0.rows.isEmpty }) }, id: \.name) { p in
				let all = p.own + p.threads.flatMap { $0.rows }
				let open = m.isOpen(z.name, p.name)
				VStack(alignment: .leading, spacing: 0) {
					heading(p.name, rows: all, kind: "project", open: open, fold: { m.fold(z.name, p.name) })
					if open {
						lines(p.own, heading: p.name).padding(.horizontal, TodoMeasure.rowsX).padding(.bottom, TodoMeasure.rowsBottom)
						ForEach(p.threads.filter { !$0.rows.isEmpty }, id: \.name) { th in
							VStack(alignment: .leading, spacing: 0) {
								let threadOpen = m.isOpen(z.name, p.name + "/" + th.name)
								heading(th.name, rows: th.rows, kind: "thread", open: threadOpen, fold: { m.fold(z.name, p.name + "/" + th.name) })
								if threadOpen { lines(th.rows, heading: th.name).padding(.horizontal, TodoMeasure.rowsX).padding(.bottom, TodoMeasure.rowsBottom) }
							}.modifier(TodoCard(inner: true)).padding(.horizontal, TodoMeasure.inset).padding(.bottom, TodoMeasure.inset)
						}
					}
				}.modifier(TodoCard())
			}
			if !t.loose.isEmpty {
				let open = m.isOpen(z.name, "No thread")
				VStack(alignment: .leading, spacing: 0) {
					heading("No thread", rows: t.loose, kind: "project", open: open, fold: { m.fold(z.name, "No thread") })
					if open { lines(t.loose, heading: "No thread").padding(.horizontal, TodoMeasure.rowsX).padding(.bottom, TodoMeasure.rowsBottom) }
				}.modifier(TodoCard())
			}
			if !done.isEmpty {
				let open = m.isOpen(z.name, "Done today")
				VStack(alignment: .leading, spacing: 0) {
					heading("Done today", rows: done, kind: "project", open: open, fold: { m.fold(z.name, "Done today") })
					if open { lines(done, heading: nil).padding(.horizontal, TodoMeasure.rowsX).padding(.bottom, TodoMeasure.rowsBottom) }
				}.modifier(TodoCard())
			}
		}
	}

	// A card's heading, the page's summary: a project's in the page's h3 size, a thread's in its body size; the count in the muted ink, the late count in red.
	@ViewBuilder func heading(_ name: String, rows: [TodoRow], kind: String, open: Bool?, fold: (() -> Void)?) -> some View {
		let late = rows.filter { $0.late }.count
		let isProject = kind == "project"
		let words = "\(name) \(rows.count)" + (late > 0 ? " \(late) late" : "")
		let label = HStack(spacing: 8) {
			if let open { Image(systemName: open ? "chevron.down" : "chevron.right").font(.system(size: 10, weight: .semibold)).foregroundColor(PageMeasure.muted).frame(width: 12) }
			Text(name).font(PageMeasure.font(isProject ? PageMeasure.h3 : TodoMeasure.threadSize, .semibold))
			Text("\(rows.count)").foregroundColor(PageMeasure.muted).font(PageMeasure.font(PageMeasure.meta))
			if late > 0 { Text("\(late) late").font(PageMeasure.font(PageMeasure.meta, .semibold)).foregroundColor(.red) }
			Spacer(minLength: 0)
		}
		.todoMark("todo-" + kind + "-" + name, words)
		.padding(.horizontal, isProject ? TodoMeasure.headX : TodoMeasure.threadX).padding(.vertical, isProject ? TodoMeasure.headY : TodoMeasure.threadY)
		.contentShape(Rectangle())
		if let fold {
			Button(action: fold) { label }.buttonStyle(.plain)
				.accessibilityLabel("\(name), \(rows.count) actions" + (late > 0 ? ", \(late) late" : ""))
				.accessibilityValue(open == true ? "open" : "folded")
		} else {
			label.accessibilityElement(children: .combine)
		}
	}

	// The lines of a card: a hairline above every line but the first.
	@ViewBuilder func lines(_ rows: [TodoRow], heading: String?) -> some View {
		ForEach(Array(rows.enumerated()), id: \.element.id) { i, r in
			if i > 0 { Divider().overlay(TodoMeasure.grid) }
			TodoRowView(m: m, row: r, showName: heading == nil, tag: heading != nil, heading: heading)
		}
	}

	// The Flat view's group: a card with its name, its count and its late count, then its lines with a hairline between each. The Inbox has its arrow, which folds it, as the page's does.
	func group(_ name: String, _ rows: [TodoRow], empty: String, tag: Bool = false, count: Int? = nil) -> some View {
		let foldable = name == "Inbox"
		let zone = m.current?.name ?? ""
		let open = !foldable || m.isOpen(zone, name)
		let head = HStack(spacing: 8) {
			if foldable { Image(systemName: open ? "chevron.down" : "chevron.right").font(.system(size: 10, weight: .semibold)).foregroundColor(PageMeasure.muted).frame(width: 12) }
			Text(name).font(PageMeasure.font(PageMeasure.h3, .semibold)); Text("\(count ?? rows.count)").foregroundColor(PageMeasure.muted).font(PageMeasure.font(PageMeasure.meta))
			if rows.contains(where: { $0.late }) { Text("\(rows.filter { $0.late }.count) late").font(PageMeasure.font(PageMeasure.meta, .semibold)).foregroundColor(.red) }
			Spacer()
		}.padding(.horizontal, TodoMeasure.headX).padding(.vertical, TodoMeasure.headY).contentShape(Rectangle())
		return VStack(alignment: .leading, spacing: 0) {
			if foldable {
				Button(action: { m.fold(zone, name) }) { head }.buttonStyle(.plain)
					.accessibilityLabel("\(name), \(count ?? rows.count) actions").accessibilityValue(open ? "open" : "folded").accessibilityIdentifier("todo-group-" + name)
			} else { head }
			if open && rows.isEmpty, !empty.isEmpty {
				Text(empty).font(PageMeasure.font(PageMeasure.meta)).foregroundColor(PageMeasure.muted).padding(.horizontal, TodoMeasure.headX).padding(.bottom, 10)
			}
			if open {
				VStack(alignment: .leading, spacing: 0) {
					ForEach(Array(rows.enumerated()), id: \.element.id) { i, r in
						if i > 0 { Divider().overlay(TodoMeasure.grid) }
						TodoRowView(m: m, row: r, showName: !tag, tag: tag)
					}
				}.padding(.horizontal, TodoMeasure.rowsX).padding(.bottom, TodoMeasure.rowsBottom)
			}
		}
		.modifier(TodoCard()).padding(.bottom, TodoMeasure.cardGap)
	}
}

// MARK: in the window

final class NativeTodo {
	weak var app: StatusApp?
	let tabs = TabsModel(), todo = TodoModel()
	var bar: NSHostingView<TabRowView>!
	var pane: NSHostingView<TodoTabView>!
	var barHeight: NSLayoutConstraint!
	let headModel = HeadModel()
	var head: NSHostingView<HeadView>!       // the head under the tab row (AppHead.swift), shown with the row
	var headConstraint: NSLayoutConstraint!
	var headTimer: Timer?
	var settingsOver = false                  // the page's Settings dialog is open over what the app draws
	var enabled = false             // the app draws the tab row and Todo: only once the page has said it has a tab row and the helper has sent its document
	var tabsHeard = false           // this page has said which tabs it has
	var haveDocument = false
	var forcedOff = false           // the drive's switch: an app that does not draw this tab, as a test has it
	let nativeWork: NativeWork
	let context: NativeContext      // the Context queue the app draws over the page's Context tab (AppContext.swift)
	var outbox = false              // the page keeps what this machine's outbox holds (a roaming or server machine): its Todo tab stays the page's

	init(app: StatusApp) {
		self.app = app
		nativeWork = NativeWork(app: app)
		context = NativeContext(app: app)
		workActions.onReply = { [weak self] request, reply in self?.context.model.replied(request, reply) }
		bar = NSHostingView(rootView: TabRowView(tabs: tabs))
		pane = NSHostingView(rootView: TodoTabView(m: todo))
		pane.isHidden = true
		head = NSHostingView(rootView: HeadView(m: headModel))
		head.isHidden = true
		head.setAccessibilityIdentifier("app-head")
		headModel.refresh = { [weak app] in app?.askedNext = true; app?.freshen(force: true) }
		headModel.graph = { [weak self] in self?.graphButton() }
		headModel.settings = { [weak self] in self?.openSettings() }
		headModel.choose = { [weak self] t in self?.chooseTheme(t) }
		tabs.choose = { [weak self] name in self?.choose(name) }
		todo.open = { [weak app] url, place in app?.follow(url, place: place) }
		workActions.onChange = { [weak self] in self?.todo.changed(); self?.nativeWork.threads.changed(); self?.tabs.todoLate = self?.todo.late ?? 0 }
	}

	// The window's content: the tab row over the page's web view and the Todo tab, which share the room under it.
	func content(web: WKWebView) -> NSView {
		let root = NSView()
		let list = nativeWork.pane!
		let ctx = context.pane!
		let status = nativeStatus.pane!
		for v in [bar!, head!, list, ctx, web, pane!, status] as [NSView] { v.translatesAutoresizingMaskIntoConstraints = false; root.addSubview(v) }
		barHeight = bar.heightAnchor.constraint(equalToConstant: 0)
		context.heightConstraint = ctx.heightAnchor.constraint(equalToConstant: 0)
		context.heightConstraint.priority = .defaultHigh
		context.heightConstraint.isActive = true
		headConstraint = head.heightAnchor.constraint(equalToConstant: 0)
		NSLayoutConstraint.activate([
			bar.topAnchor.constraint(equalTo: root.topAnchor), bar.leadingAnchor.constraint(equalTo: root.leadingAnchor),
			bar.trailingAnchor.constraint(equalTo: root.trailingAnchor), barHeight,
			head.topAnchor.constraint(equalTo: bar.bottomAnchor), head.leadingAnchor.constraint(equalTo: root.leadingAnchor),
			head.trailingAnchor.constraint(equalTo: root.trailingAnchor), headConstraint,
			list.topAnchor.constraint(equalTo: head.bottomAnchor), list.leadingAnchor.constraint(equalTo: root.leadingAnchor),
			list.trailingAnchor.constraint(equalTo: root.trailingAnchor), list.bottomAnchor.constraint(equalTo: root.bottomAnchor),
			// The Context queue sits over the page's Context tab and takes the room its content needs, at most seven tenths of the window; the page has the rest.
			ctx.topAnchor.constraint(equalTo: head.bottomAnchor), ctx.leadingAnchor.constraint(equalTo: root.leadingAnchor), ctx.trailingAnchor.constraint(equalTo: root.trailingAnchor),
			ctx.heightAnchor.constraint(lessThanOrEqualTo: root.heightAnchor, multiplier: 0.7),
			web.topAnchor.constraint(equalTo: ctx.bottomAnchor), web.leadingAnchor.constraint(equalTo: root.leadingAnchor),
			web.trailingAnchor.constraint(equalTo: root.trailingAnchor), web.bottomAnchor.constraint(equalTo: root.bottomAnchor),
			pane.topAnchor.constraint(equalTo: head.bottomAnchor), pane.leadingAnchor.constraint(equalTo: root.leadingAnchor),
			pane.trailingAnchor.constraint(equalTo: root.trailingAnchor), pane.bottomAnchor.constraint(equalTo: root.bottomAnchor),
			// The Status tab the app draws (AppStatus.swift) covers the page's web view under the head, as the Todo tab does.
			status.topAnchor.constraint(equalTo: head.bottomAnchor), status.leadingAnchor.constraint(equalTo: root.leadingAnchor),
			status.trailingAnchor.constraint(equalTo: root.trailingAnchor), status.bottomAnchor.constraint(equalTo: root.bottomAnchor)])
		// The window's least width is measured on the page (WIDTH_LEAST): the hosting views ask for none of their own.
		if #available(macOS 13.0, *) { bar.sizingOptions = []; pane.sizingOptions = []; list.sizingOptions = []; head.sizingOptions = []; ctx.sizingOptions = []; status.sizingOptions = [] }
		bar.isHidden = true
		return root
	}

	// The tabs the page has, as its own row says them.
	func pageTabs(_ body: [String: Any]) {
		tabs.items = (body["tabs"] as? [[String: Any]] ?? []).prefix(12).compactMap { t in
			guard let id = t["t"] as? String, !id.isEmpty else { return nil }
			return TabItem(t: id, l: t["l"] as? String ?? id, b: t["b"] as? String ?? "", w: t["w"] as? String ?? "", c: t["c"] as? Bool == true)
		}
		var targets: [String: [String]] = [:]
		for (zone, list) in body["add"] as? [String: Any] ?? [:] { targets[zone] = (list as? [String])?.prefix(400).map { $0 } ?? [] }
		todo.targets = targets
		outbox = body["outbox"] as? Bool == true
		tabsHeard = true
		if enabled && outbox { disable() }
		maybeEnable()
		context.refresh()
		nativeStatus.refresh()
	}

	// A page is loading: it must say its tabs again. One that does not (a page of before this release) leaves the app drawing nothing of its own.
	func pageLoading() {
		tabsHeard = false
		guard enabled else { return }
		DispatchQueue.main.asyncAfter(deadline: .now() + 6) { [weak self] in
			if let me = self, me.enabled, !me.tabsHeard { me.disable() }
		}
	}

	// The helper is gone (a fatal error, or not running for a few seconds): its list is old, so the page's own Todo tab and row come back,
	// and the app's list is dropped. The next `todo` document draws the app's tab again.
	func helperGone() {
		nativeWork.gone()
		context.gone()
		nativeStatus.gone()
		haveDocument = false
		todo.zones = []
		todo.selected = nil
		todo.overrides = [:]
		if enabled { disable() }
	}

	// The helper's `todo` document.
	func document(_ doc: [String: Any]) {
		todo.apply(doc)
		tabs.todoLate = todo.late
		haveDocument = true
		maybeEnable()
	}

	func maybeEnable() {
		guard !enabled, !forcedOff, haveDocument, tabsHeard, !outbox, tabs.items.contains(where: { $0.t == "todo" }) else { return }
		enable()
	}

	func enable() {
		enabled = true
		bar.isHidden = false
		barHeight.constant = 36
		head.isHidden = false
		headConstraint.constant = headHeight
		readHead()
		headTimer?.invalidate()
		headTimer = Timer.scheduledTimer(withTimeInterval: 60, repeats: true) { [weak self] _ in self?.headModel.now = Date() }      // "Built … ago" moves
		reshow()
		workActions.startNative(zoned: ["todo-done", "todo-undo", "todo-date", "todo-add"], ticks: ["todo-done", "todo-undo"])
		app?.web.evaluateJavaScript("window.GarrickNative&&GarrickNative(true)")
		app?.pushAppState()
		context.refresh()
		nativeStatus.refresh()
	}

	// An app that draws this tab no more (a test switch, or a rebuilt app with the page's own): the page's Todo tab and row are back.
	func disable() {
		settingsOver = false
		headTimer?.invalidate()
		headTimer = nil
		enabled = false
		bar.isHidden = true
		head.isHidden = true
		headConstraint.constant = 0
		pane.isHidden = true
		nativeWork.pane.isHidden = true
		nativeStatus.refresh()
		app?.web.isHidden = false
		barHeight.constant = 0
		workActions.native = false
		app?.web.evaluateJavaScript("window.GarrickNative&&GarrickNative(false)")
		app?.pushAppState()
		context.refresh()
	}

	// The page says which tab it shows, and the app's row follows it.
	// A tab the app chose itself is said back by the page. Until it is said back (for a moment only), a different tab the page says is an older one that was
	// still on its way: it never overwrites the app's choice. A tab the user picks on the page after that moment, or the one the app asked for, goes through.
	var awaiting: (name: String, until: Date)?
	func pageTab(_ name: String) {
		if let a = awaiting {
			awaiting = nil
			if a.until > Date() && a.name != name { awaiting = a; return }
		}
		tabs.selected = name
		show(name)
	}

	// The window shows one of three things under the head: the page's web view, the app's Todo tab, or the app's Overview (once its helper's document has come).
	// Settings is the page's dialog, so while it is open the web view is shown over whichever the app draws.
	func show(_ name: String) {
		nativeWork.show(name)
		let todoNative = enabled && name == "todo"
		let overviewNative = enabled && nativeWork.enabled && name == "overview"
		pane.isHidden = !todoNative || settingsOver
		nativeWork.pane.isHidden = !overviewNative || settingsOver
		nativeStatus.show(name)
		app?.web.isHidden = (todoNative || overviewNative || nativeStatus.onTab) && !settingsOver
		context.show(name)
	}

	func reshow() { show(tabs.selected) }

	// The head's graph button: the card when the graph is a card on the Overview, else the window. Scrolling to the card shows the Overview first.
	func graphButton() {
		let o = nativeWork.overview
		if graphPlaceIsOverview(), o.graphOn, o.graphView != nil, enabled, nativeWork.enabled {
			choose("overview")
			headModel.graphWent = "card"
			DispatchQueue.main.async { o.scrollTarget = "graph" }
		} else {
			headModel.graphWent = "window"
			app?.openExplore(nil)
		}
	}

	// The Checks button of the Threads card: the findings sit on the Context tab where the page has one, else on Status.
	func openChecks() {
		let names = tabs.items.map { $0.t }
		choose(names.contains("questions") ? "questions" : "status")
	}

	// A tab chosen in the app's row: the page is told, which keeps the saved tab as it did, and it says it back.
	func choose(_ name: String) {
		awaiting = (name, Date().addingTimeInterval(0.6))
		tabs.selected = name
		show(name)
		context.userBack()
		let quoted = (try? String(data: JSONSerialization.data(withJSONObject: [name]), encoding: .utf8)) ?? "[\"overview\"]"
		app?.web.evaluateJavaScript("(function(a){window.StatusTab&&StatusTab(a[0])})(\(quoted))")
	}

	func state() -> [String: Any] {
		["enabled": enabled, "tabs": tabs.items.map { $0.t }, "selected": tabs.selected, "badge": tabs.todoLate, "zone": todo.current?.name ?? "",
		 "draft": todo.draft, "field": todo.fieldAppeared, "selectedRow": todo.selected ?? NSNull(), "said": todo.said, "busy": todo.busy,
		 "paneShown": !pane.isHidden, "head": headState(), "webShown": !(app?.web.isHidden ?? false), "opened": todo.opened,
		 "overrides": todo.overrides.mapValues { $0 as Any }, "native": workActions.native,
		 "queued": workActions.queue.count, "textX": Array(Set(todo.textX.values.map { Int($0.rounded()) })).sorted(), "textRows": todo.textX.count, "folds": todo.folded.sorted(), "ids": todo.zones.flatMap { $0.groups.flatMap { $0.rows } + $0.done }.map { $0.id }]
	}
}
