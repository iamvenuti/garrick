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
	var waits = ""            // on a roaming machine, a tick ("todo-done") or an untick ("todo-undo") waiting for the server (P6d)
	var badge: [String] = []  // the Dock icon's counts the line is in while it is open (#1085)
	// Its thread's next step (#1082): whether the line is marked, whether it can be, the note it belongs to, and a mark or its taking off that waits for the server.
	var marked = false, markable = false, belongs: String?, waitsNext = ""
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
	var held: [TodoHeld] = []
	var id: String { name }
}

// A request the server held because its line is not as it was (#612, drawn by the app since 0.96.0, P6d): what was asked, by which
// machine, the line as it was, and the open lines of Todo.md that read nearest to it now.
struct TodoHeld: Identifiable, Equatable {
	var id = "", zone = "", verb = "", line = "", text = "", machine = "", role = ""
	var now: [String] = []

	// The page's own sentence (status.py held_block).
	var said: String {
		let word = ["todo-done": "ticked", "todo-undo": "reopened", "todo-edit": "reworded", "todo-add": "added", "todo-next": "marked as next", "todo-not-next": "taken off as next"][verb] ?? "changed"
		return "A line \(word) on \(machine.isEmpty ? "another machine" : machine) was not changed \(role == "roaming" ? "on the server" : "here"), because the line is not as it was. Nothing was applied."
	}
	var was: String { line.isEmpty ? (text.isEmpty ? "(no text)" : text) : line }
}

func todoHeld(_ list: [[String: Any]]) -> [TodoHeld] {
	list.prefix(50).map { h in
		TodoHeld(id: h["id"] as? String ?? "", zone: h["zone"] as? String ?? "", verb: h["verb"] as? String ?? "", line: h["line"] as? String ?? "",
		         text: h["text"] as? String ?? "", machine: h["machine"] as? String ?? "", role: h["role"] as? String ?? "",
		         now: (h["now"] as? [String] ?? []).prefix(5).map { todoSplit($0).text })
	}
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
		               priority: r["priority"] as? String, also: (r["also"] as? [Any])?.count ?? 0, source: split.source, waits: r["waits"] as? String ?? "", badge: r["badge"] as? [String] ?? [],
		               marked: r["marked"] as? Bool == true, markable: r["markable"] as? Bool == true, belongs: r["belongs"] as? String, waitsNext: r["waitsNext"] as? String ?? "")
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
	@Published var heldOpen: Set<String> = []          // the held requests whose line is shown (P6d)
	@Published var dropping: Set<String> = []          // the held requests asked to be dropped, until the list no longer holds them
	var heldSent: [String] = []                        // --drive: each Drop it sent
	var outboxRead = false                             // the helper's document says what this machine's outbox holds: the app may draw its Todo (P6d)
	@Published var why = ""                            // why the list cannot be drawn, said in its own pane (M1): the other tabs stand without it
	@Published var today = ""
	var canMark = false                                // the tools beside the app can mark a line as its thread's next step (#1082)
	var unreadPlaces: [String: String] = [:]           // for a zone with no count, the first place that cannot be read, from the zone's top
	var badge: [String: Any]?                          // the Dock icon's counts, zone by zone (AppBadge.swift); nil from a helper of before 0.117.0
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

	var chose: (() -> Void)?                          // the zone changed: the tab row's badge follows it at once (L9)
	func choose(zone z: String) { zone = z; defaults.set(z, forKey: "todo.zone"); chose?() }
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
			                    open: z["open"] as? Int ?? 0, late: z["late"] as? Int ?? 0, undated: z["undated"] as? Int ?? 0,
			                    held: todoHeld(z["held"] as? [[String: Any]] ?? [])))
		}
		outboxRead = doc["outboxRead"] as? Bool == true
		badge = doc["badge"] as? [String: Any]
		unreadPlaces = doc["unread"] as? [String: String] ?? [:]
		canMark = doc["marks"] as? Bool == true
		zones = out
		let heldIds = Set(out.flatMap { $0.held.map { $0.id } })
		heldOpen = heldOpen.intersection(heldIds)
		dropping = dropping.intersection(heldIds)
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

	// A tick or an untick waiting for the server shows as asked, as the page shows it (P6d).
	func shownDone(_ row: TodoRow) -> Bool { overrides[row.id] ?? ((row.done || row.waits == "todo-done") && row.waits != "todo-undo") }

	// A tick that is not saved and takes longer than a quick save, such as behind a wrap (#1089): the zone's running request, its own or the one it waits behind, is past
	// its first seconds (`shown` and `why`, AppActions.swift). Its box stays ticked, and its words are not drawn as a finished line's until it is saved.
	func tickWaits(_ row: TodoRow) -> Bool {
		guard overrides[row.id] == true, inFlight(row.id), let e = workActions.running(row.zone) else { return false }
		return e["shown"] != nil || e["why"] != nil
	}

	// A held request's two answers (P6d): Show me the line opens what it was and what reads nearest now; Drop it asks page_action.py, through the
	// app's one owner of what is in flight, with the page's own verb. Applying it anyway is not one.
	func showHeld(_ h: TodoHeld) { if heldOpen.contains(h.id) { heldOpen.remove(h.id) } else { heldOpen.insert(h.id) } }
	func dropHeld(_ h: TodoHeld) {
		guard !dropping.contains(h.id) else { return }
		dropping.insert(h.id)
		heldSent.append(h.id)
		workActions.act(["verb": "outbox-drop", "zone": h.zone, "id": h.id], say: "Dropping it…", lines: nil)
	}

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

	// A mark that waits for the server shows as asked (#1082), and a thread has one: while a line's mark waits, the thread's other line is drawn without its own.
	func shownNext(_ row: TodoRow) -> Bool {
		if shownDone(row) { return false }
		if !row.waitsNext.isEmpty { return row.waitsNext == "todo-next" }
		guard row.marked else { return false }
		guard let note = row.belongs, let z = zones.first(where: { $0.name == row.zone }) else { return true }
		return !z.groups.contains { $0.rows.contains { $0.id != row.id && $0.belongs == note && $0.waitsNext == "todo-next" } }
	}

	// The menu's item, or nil where there is none: with older tools, and on a line that cannot be a next step (the helper says which can).
	func nextTitle(_ row: TodoRow) -> String? { canMark && row.markable && !shownDone(row) ? (shownNext(row) ? "Not next" : "Mark as next") : nil }

	func setNext(_ row: TodoRow) {
		guard nextTitle(row) != nil else { return }
		if let busy = workActions.running(row.zone) {
			workActions.note("\(row.zone) is still busy: \(busy["say"] as? String ?? "")")
			return workActions.publish()
		}
		let on = !shownNext(row)
		dating.insert(row.id)          // the line's words change, so its key does: the row is dimmed and followed as one whose date changes
		workActions.act(["verb": on ? "todo-next" : "todo-not-next", "zone": row.zone, "file": row.file, "key": row.key], say: on ? "Marking it as next…" : "Taking the mark off…", lines: nil)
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

	// A line the sweep put in the Inbox and nobody has triaged: the list shows these once, as a group of their own, and not on every line.
	func isNew(_ r: TodoRow) -> Bool { r.file == "Todo.md" && !r.done && r.section == "Inbox" }

	// The Threaded view: the untriaged lines as one group first, then a group for each project, its own lines first, then a group for each thread;
	// a line with no place is under No thread.
	func threads(_ z: TodoZone) -> (fresh: [TodoRow], projects: [(name: String, own: [TodoRow], threads: [(name: String, rows: [TodoRow])])], loose: [TodoRow]) {
		let all = z.groups.flatMap { $0.rows }
		let rows = all.filter { !isNew($0) }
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
		return (shown(all.filter { isNew($0) }), projects, shown(loose))
	}

	func lines() -> [String] {
		var out = ["todo:"]
		out.append("  zone: " + zones.map { $0.name + ($0.name == (current?.name ?? "") ? "*" : "") + ($0.open > 0 ? " \($0.open)" : "") }.joined(separator: ", "))
		out.append("  show: " + ["all", "late", "nodate"].map { $0 + ($0 == filter ? "*" : "") }.joined(separator: ", ")
		           + " | view: " + (threaded ? "threaded*" : "flat*") + " | sort: " + sort + "*")
		guard let z = current else { return out }
		out.append("  summary: \(z.open) open, \(z.late) late, \(z.undated) without a date")
		for h in z.held { out.append("  held: " + h.said + " | " + h.was + " | Show me the line, Drop it") }
		func row(_ r: TodoRow) -> String {
			let p = r.place
			var meta: [String] = []
			if !r.source.isEmpty { meta.append("· " + r.source) }
			if r.priority == "🔺" || r.priority == "⏫" { meta.append((r.priority == "🔺" ? "highest" : "high") + " priority") }
			if r.also > 0 { meta.append("also in \(r.also) more") }
			if r.file != "Todo.md" { meta.append("in the thread note") }
			if !r.waits.isEmpty { meta.append((r.waits == "todo-undo" ? "reopened" : "ticked") + ", waits for the server") }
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

// What the Todo tab measures, in points. It follows the page's main column (status.py TODO_CSS: margins, row padding, tick, text sizes) for what is shared, and
// draws the list flat, as #851's sketch has it: a heading for each project, a smaller one for each thread, one line for each action, and no card.
enum TodoMeasure {
	static let marginX: CGFloat = 30         // main{padding:22px 30px}
	static let marginTop: CGFloat = 22
	static let step: CGFloat = 20            // one level in: a project's heading and its lines start at the chevron's width and gap, a thread's heading one step more
	static let headY: CGFloat = 6            // above and below a heading's words
	static let groupGap: CGFloat = 14        // between two projects
	static let rowX: CGFloat = 8             // .trow padding: 9px 8px, less the vertical: a line is one line
	static let rowY: CGFloat = 5
	static let rowGap: CGFloat = 10          // .trow gap
	static let tickColumn: CGFloat = 22      // .trow grid: 22px
	static let tick: CGFloat = 18            // .tick
	static let threadSize: CGFloat = 14      // the thread heading: one step under the project's 17 and under its lines' 15
	static var grid: Color { Color(NSColor.separatorColor).opacity(0.55) }       // --grid
	static var line: Color { PageMeasure.rule }                                  // --line: the edge of a control
	static var surface: Color { Color(NSColor.controlBackgroundColor) }          // --surface
	static var wash: Color { Color.primary.opacity(0.07) }                       // --wash: the chosen filter, a hovered line
}

// One action, on one line: the box, the words, what the words come from in grey after them, and at the end the date, only when there is one. A line with no
// date has its "＋ date" button too, shown while the pointer is over the line, the line is chosen or the button has the keyboard (a screen reader has it always).
struct TodoRowView: View {
	@ObservedObject var m: TodoModel
	let row: TodoRow
	var place = false        // the list names no thread above this line (the sweep's group, the Flat view): its thread or project is said after the words
	var heading: String?     // the Threaded view's line under a heading: the grey words leave out what that heading already says
	@State private var over = false
	@FocusState private var dateFocus: Bool

	var body: some View {
		let done = m.shownDone(row)
		HStack(alignment: .top, spacing: TodoMeasure.rowGap) {
			box(done).frame(width: TodoMeasure.tickColumn, alignment: .leading)
			words(done && !m.tickWaits(row)).frame(maxWidth: .infinity, alignment: .leading)
			dateMenu(done)
		}
		.padding(.vertical, TodoMeasure.rowY).padding(.horizontal, TodoMeasure.rowX)
		.background(RoundedRectangle(cornerRadius: 8).fill(m.selected == row.id ? Color.accentColor.opacity(0.14) : (over ? TodoMeasure.wash : Color.clear)))
		.contentShape(Rectangle())
		.onHover { over = $0 }
		.onTapGesture { m.selected = row.id }
		.contextMenu { nextItem }
		.opacity(m.dating.contains(row.id) ? 0.6 : 1)
		.accessibilityElement(children: .contain)
		.todoMark("todo-line-" + row.key, drawn)
	}

	// The words as the line draws them: the action, then its grey words.
	var drawn: String { rest.isEmpty ? row.text : row.text + greySeparator + rest.joined(separator: "  ·  ") }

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

	// The grey words after the action: where it came from (not when the heading says it), its thread where no heading does, then what the page's second line said.
	// `note` marks the one that names the line's thread: where the line has a note to open, that name opens it, as the name column's did.
	var parts: [(text: String, note: Bool)] {
		var out: [(text: String, note: Bool)] = []
		if m.shownNext(row) { out.append((todoNextWord, false)) }
		let p = row.place
		let opens = place && row.note != nil && !p.unsure
		let sameName = p.name.lowercased() == row.source.lowercased()
		// A thread is named with its project (0.95.0, L8): two projects that each have a Pricing thread give lines that read apart.
		let named = place && !row.tname.isEmpty && !row.project.isEmpty && row.project.lowercased() != row.tname.lowercased() ? p.name + " in " + row.project : p.name
		if !row.source.isEmpty && row.source.lowercased() != (heading ?? "").lowercased() { out.append((opens && sameName ? named : row.source, opens && sameName)) }
		if place && !p.name.isEmpty && !sameName { out.append((named, opens)) }
		if row.file == "Todo.md" && !row.done && row.section == "Waiting on" && heading != nil { out.append(("waiting on", false)) }
		if row.priority == "🔺" || row.priority == "⏫" { out.append(((row.priority == "🔺" ? "highest" : "high") + " priority", false)) }
		if row.also > 0 { out.append(("also in \(row.also) more", false)) }
		if row.file != "Todo.md" { out.append(("in the thread note", false)) }
		if !row.waits.isEmpty { out.append(((row.waits == "todo-undo" ? "reopened" : "ticked") + ", waits for the server", false)) }
		if !row.waitsNext.isEmpty { out.append(((row.waitsNext == "todo-next" ? "marked" : "mark taken off") + ", waits for the server", false)) }
		return out
	}
	var rest: [String] { parts.map { $0.text } }
	var greySeparator: String { "   ·  " }

	// The words and the grey words are one run of text, so a long action wraps under its box and the grey words follow where it ends.
	func words(_ done: Bool) -> some View {
		var text = AttributedString(row.text)
		text.foregroundColor = done ? PageMeasure.muted : Color.primary
		if done { text.strikethroughStyle = .single }
		let grey = parts, next = m.shownNext(row)
		if !grey.isEmpty {
			var tail = AttributedString(greySeparator)
			for (i, part) in grey.enumerated() {
				if i > 0 { tail.append(AttributedString("  ·  ")) }
				var piece = AttributedString(part.text)
				if part.note { piece.link = URL(string: "garrick-note:open") }
				if i == 0 && next { piece.font = PageMeasure.font(PageMeasure.body, .semibold) }
				tail.append(piece)
			}
			tail.foregroundColor = PageMeasure.muted
			if next, let word = tail.range(of: todoNextWord) { tail[word].foregroundColor = Color.primary }
			for run in tail.runs where run.link != nil { tail[run.range].foregroundColor = Color.accentColor }          // the name that opens the note looks like a link (L8)
			text.append(tail)
		}
		return Text(text).font(PageMeasure.font(PageMeasure.body)).fixedSize(horizontal: false, vertical: true)
			.environment(\.openURL, OpenURLAction { _ in m.openNote(row); return .handled })
			.background(GeometryReader { g in
				Color.clear.modifier(MeasureX(x: g.frame(in: .named("todotab")).minX) { m.textX[row.id] = $0 })
			})
	}

	// *Mark as next* and *Not next*: in the menu at the end of the line, and in the one a right-click on the line opens.
	@ViewBuilder var nextItem: some View {
		if let title = m.nextTitle(row) { Button(title) { m.setNext(row) } }
	}

	// The date at the end of every line, wrapped or not. A date that is set is always shown; the empty one is `＋ date`, there for the pointer, the choice and the keyboard.
	func dateMenu(_ done: Bool) -> some View {
		let chip = todoChip(row, today: m.today)
		let shown = row.when != nil || over || dateFocus || m.selected == row.id
		return Menu {
			ForEach(todoDateChoices(today: m.today), id: \.1) { choice in
				Button(choice.0 + "  " + choice.2) { m.setDate(row, choice.1) }
			}
			if row.when != nil { Divider(); Button("Clear the date") { m.setDate(row, "-") } }
			if m.nextTitle(row) != nil { Divider(); nextItem }
		} label: {
			Text(chip).font(PageMeasure.font(PageMeasure.meta)).foregroundColor(row.late ? .red : (row.when == nil ? PageMeasure.muted : PageMeasure.soft))
				.padding(.horizontal, 9).padding(.vertical, 3)
				.overlay(RoundedRectangle(cornerRadius: 7).stroke(row.late ? Color.red.opacity(0.5) : TodoMeasure.line,
				                                                  style: StrokeStyle(lineWidth: 1, dash: row.when == nil ? [3] : [])))
				.todoMark("todo-date-" + row.key, shown && !done ? chip : "")
		}
		.menuStyle(.button).buttonStyle(.plain).menuIndicator(.hidden).fixedSize()
		.focused($dateFocus)
		.opacity(done || !shown ? 0 : 1).disabled(done)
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
			if !m.why.isEmpty {
				Text(m.why).foregroundColor(.secondary).padding(20).frame(maxWidth: .infinity, alignment: .leading)
					.accessibilityIdentifier("todo-why").accessibilityLabel(m.why)
			} else {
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
						if !z.held.isEmpty { heldBlock(z).padding(.bottom, 14) }
						addLine(z).padding(.bottom, 14)
						if m.threaded {
							threadedList(z)
						} else {
							ForEach(z.groups) { g in group(g.name, m.shown(g.rows), empty: g.name == "Inbox" ? "Nothing new from the sweep." : "") }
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
	// The question the zone asks about the requests the server did not apply (P6d), as the page's held_block says it.
	func heldBlock(_ z: TodoZone) -> some View {
		VStack(alignment: .leading, spacing: 10) {
			ForEach(z.held) { h in
				VStack(alignment: .leading, spacing: 6) {
					Text(h.said).font(PageMeasure.font(PageMeasure.body))
					HStack(spacing: 8) {
						Button("Show me the line") { m.showHeld(h) }
						Button("Drop it") { m.dropHeld(h) }.disabled(m.dropping.contains(h.id))
					}
					if m.heldOpen.contains(h.id) {
						Text("As it was: " + h.was).font(PageMeasure.font(PageMeasure.meta))
						Text("Now in Todo.md, nearest first:").font(PageMeasure.font(PageMeasure.meta)).foregroundColor(.secondary)
						ForEach(Array((h.now.isEmpty ? ["No line reads like it."] : h.now).enumerated()), id: \.offset) { _, l in
							Text("• " + l).font(PageMeasure.font(PageMeasure.meta))
						}
					}
				}
				.padding(10).frame(maxWidth: .infinity, alignment: .leading)
				.background(RoundedRectangle(cornerRadius: 8).fill(Color.orange.opacity(0.10)))
				.opacity(m.dropping.contains(h.id) ? 0.6 : 1)
				.accessibilityElement(children: .contain)
			}
		}
	}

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

	// The Threaded view, flat: the lines the sweep brought in that nobody has triaged, once, at the top; then a heading for each project (its name, its count and its
	// late count; the chevron folds it), the project's own lines, and a smaller heading for each thread with its lines. One step in for each level, no card, no rule.
	func threadedList(_ z: TodoZone) -> some View {
		let t = m.threads(z)
		let done = m.shown(z.done)
		return VStack(alignment: .leading, spacing: TodoMeasure.groupGap) {
			if !t.fresh.isEmpty { newGroup(z, t.fresh) }
			// A heading with nothing under it (a *Show* filter took its lines) is not drawn.
			ForEach(t.projects.filter { !($0.own.isEmpty && $0.threads.allSatisfy { $0.rows.isEmpty }) }, id: \.name) { p in
				let all = p.own + p.threads.flatMap { $0.rows }
				let open = m.isOpen(z.name, p.name)
				VStack(alignment: .leading, spacing: 0) {
					heading(p.name, rows: all, kind: "project", open: open, fold: { m.fold(z.name, p.name) })
					if open {
						lines(p.own, heading: p.name).padding(.leading, TodoMeasure.step)
						ForEach(p.threads.filter { !$0.rows.isEmpty }, id: \.name) { th in
							let threadOpen = m.isOpen(z.name, p.name + "/" + th.name)
							heading(th.name, rows: th.rows, kind: "thread", open: threadOpen, fold: { m.fold(z.name, p.name + "/" + th.name) }).padding(.leading, TodoMeasure.step)
							if threadOpen { lines(th.rows, heading: th.name).padding(.leading, 2 * TodoMeasure.step) }
						}
					}
				}
			}
			if !t.loose.isEmpty {
				let open = m.isOpen(z.name, "No thread")
				VStack(alignment: .leading, spacing: 0) {
					heading("No thread", rows: t.loose, kind: "project", open: open, fold: { m.fold(z.name, "No thread") })
					if open { lines(t.loose, heading: "No thread").padding(.leading, TodoMeasure.step) }
				}
			}
			if !done.isEmpty {
				let open = m.isOpen(z.name, "Done today")
				VStack(alignment: .leading, spacing: 0) {
					heading("Done today", rows: done, kind: "project", open: open, fold: { m.fold(z.name, "Done today") })
					if open { lines(done, heading: nil, place: true).padding(.leading, TodoMeasure.step) }
				}
			}
		}
	}

	// The group of what the sweep brought in and nobody has triaged. Its fold is the Inbox's (the key the Flat view keeps), and its lines say their thread, since no heading does.
	func newGroup(_ z: TodoZone, _ rows: [TodoRow]) -> some View {
		let open = m.isOpen(z.name, "Inbox")
		return VStack(alignment: .leading, spacing: 0) {
			heading(todoNewName, rows: rows, kind: "project", open: open, fold: { m.fold(z.name, "Inbox") })
			if open { lines(rows, heading: nil, place: true).padding(.leading, TodoMeasure.step) }
		}
	}

	// A heading, the page's summary without its card: a project's in the page's h3 size, a thread's in its body size; the count in the muted ink, the late count in red.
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
		.padding(.vertical, TodoMeasure.headY).padding(.horizontal, TodoMeasure.rowX)
		.contentShape(Rectangle())
		if let fold {
			Button(action: fold) { label }.buttonStyle(.plain)
				.accessibilityLabel("\(name), \(rows.count) actions" + (late > 0 ? ", \(late) late" : ""))
				.accessibilityValue(open == true ? "open" : "folded")
		} else {
			label.accessibilityElement(children: .combine)
		}
	}

	// The lines under a heading, one after the other.
	@ViewBuilder func lines(_ rows: [TodoRow], heading: String?, place: Bool = false) -> some View {
		ForEach(rows) { r in TodoRowView(m: m, row: r, place: place, heading: heading) }
	}

	// The Flat view's group: its name, its count and its late count, then its lines, with no card. The Inbox has its arrow, which folds it, as the page's does, and is
	// named for what it holds: what the sweep brought in.
	func group(_ name: String, _ rows: [TodoRow], empty: String, count: Int? = nil) -> some View {
		let foldable = name == "Inbox"
		let shownName = foldable ? todoNewName : name
		let zone = m.current?.name ?? ""
		let open = !foldable || m.isOpen(zone, name)
		let head = HStack(spacing: 8) {
			if foldable { Image(systemName: open ? "chevron.down" : "chevron.right").font(.system(size: 10, weight: .semibold)).foregroundColor(PageMeasure.muted).frame(width: 12) }
			Text(shownName).font(PageMeasure.font(PageMeasure.h3, .semibold)); Text("\(count ?? rows.count)").foregroundColor(PageMeasure.muted).font(PageMeasure.font(PageMeasure.meta))
			if rows.contains(where: { $0.late }) { Text("\(rows.filter { $0.late }.count) late").font(PageMeasure.font(PageMeasure.meta, .semibold)).foregroundColor(.red) }
			Spacer()
		}.padding(.vertical, TodoMeasure.headY).padding(.horizontal, TodoMeasure.rowX).contentShape(Rectangle())
			.todoMark("todo-group-" + name, "\(shownName) \(count ?? rows.count)")
		return VStack(alignment: .leading, spacing: 0) {
			if foldable {
				Button(action: { m.fold(zone, name) }) { head }.buttonStyle(.plain)
					.accessibilityLabel("\(shownName), \(count ?? rows.count) actions").accessibilityValue(open ? "open" : "folded").accessibilityIdentifier("todo-group-" + name)
			} else { head }
			if open && rows.isEmpty, !empty.isEmpty {
				Text(empty).font(PageMeasure.font(PageMeasure.meta)).foregroundColor(PageMeasure.muted).padding(.leading, TodoMeasure.step + TodoMeasure.rowX).padding(.bottom, 6)
			}
			if open { lines(rows, heading: nil, place: true).padding(.leading, TodoMeasure.step) }
		}
		.padding(.bottom, TodoMeasure.groupGap)
	}
}

// The window with no document at all (0.97.0, P7d): one native pane says the workspace cannot be read, why, and offers Try again and Show the log.
final class CannotReadModel: ObservableObject {
	@Published var reason = ""
	var tryAgain: () -> Void = {}
	var showLog: () -> Void = {}
}

struct CannotReadView: View {
	@ObservedObject var m: CannotReadModel
	var body: some View {
		VStack(spacing: 12) {
			Text(liveCannotRead).font(.title3.weight(.semibold)).accessibilityIdentifier("cannot-read-title")
			Text(m.reason).font(.callout).foregroundColor(.secondary).multilineTextAlignment(.center).frame(maxWidth: 460)
				.accessibilityIdentifier("cannot-read-reason")
			HStack(spacing: 10) {
				Button("Try again") { m.tryAgain() }.keyboardShortcut(.defaultAction).accessibilityIdentifier("cannot-read-again")
				Button("Show the log") { m.showLog() }.accessibilityIdentifier("cannot-read-log")
			}
		}
		.padding(32)
		.frame(maxWidth: .infinity, maxHeight: .infinity)
		.background(Color(NSColor.windowBackgroundColor))
		.accessibilityElement(children: .contain)
		.accessibilityIdentifier("cannot-read")
	}
}

// What the sweep's untriaged lines are called where they are shown once, as a group.
let todoNewName = "Not sorted yet"          // the sweep's lines and a line just typed: true of both (0.95.0, L8)

// MARK: in the window

final class NativeTodo {
	weak var app: StatusApp?
	let tabs = TabsModel(), todo = TodoModel()
	var bar: NSHostingView<TabRowView>!
	var pane: NSHostingView<TodoTabView>!
	let cannotModel = CannotReadModel()
	var cannot: NSHostingView<CannotReadView>!      // the pane of a window with no document (P7d), over everything
	var barHeight: NSLayoutConstraint!
	let headModel = HeadModel()
	var head: NSHostingView<HeadView>!       // the head under the tab row (AppHead.swift), shown with the row
	var headConstraint: NSLayoutConstraint!
	var headTimer: Timer?
	var notice: NSHostingView<NoticeView>!   // a message that stays, under the head (AppNotice.swift)
	var noticeConstraint: NSLayoutConstraint!
	var enabled = false             // the app draws the tab row and the head: once the helper's `tabs` document has come (M1)
	var haveDocument = false
	var todoUnread = false          // the helper said it could not build the `todo` document, or ended without sending it this launch
	var forcedOff = false           // the drive's switch: an app that does not draw this tab, as a test has it
	let nativeWork: NativeWork
	let context: NativeContext      // the Context tab the app draws (AppContext.swift)
	var outbox = false              // this machine keeps an outbox (a roaming or server machine): Todo waits until the helper reads it (P6d)
	// The helper's `tabs` document (0.95.0, P1): the tabs, each badge, the Todo add targets and the outbox role. There is no page to say them (0.97.0, P7b).
	var helperTabs = false          // the tab row came from the helper's document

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
		notice = NSHostingView(rootView: NoticeView(m: noticeModel))
		notice.isHidden = true
		noticeModel.how = { [weak app] in app?.showCmuxSteps() }
		noticeModel.changed = { [weak self] in
			self?.notice.isHidden = noticeModel.sentence.isEmpty
			self?.noticeConstraint?.constant = noticeModel.height
		}
		cannot = NSHostingView(rootView: CannotReadView(m: cannotModel))
		cannot.isHidden = true
		cannotModel.tryAgain = { [weak app] in app?.liveTryAgain() }
		cannotModel.showLog = { [weak app] in app?.showLiveLog() }
		headModel.refresh = { [weak app] in app?.refresh(asked: true) }      // reads again and runs the duties, the tidy-ups with them: no page is built (P7a)
		headModel.graph = { [weak self] in self?.graphButton() }
		headModel.settings = { [weak self] in self?.openSettings() }
		headModel.choose = { [weak self] t in self?.chooseTheme(t) }
		tabs.choose = { [weak self] name in self?.choose(name) }
		todo.open = { [weak app] url, place in app?.follow(url, place: place) }
		workActions.onChange = { [weak self] in self?.todo.changed(); self?.nativeWork.threads.changed(); self?.tabs.todoLate = self?.todo.late ?? 0 }
		// The badge is the late count of the zone the Todo list shows: a zone picked there is said at once, with a page or none, not at the
		// helper's next todo document (L9).
		todo.chose = { [weak self] in self?.tabs.todoLate = self?.todo.late ?? 0 }
	}

	// The window's content: the tab row and the head over the app's own tabs, which share the room under them. No web view (0.97.0, P7b).
	func content() -> NSView {
		let root = NSView()
		let list = nativeWork.pane!
		let ctx = context.pane!
		let status = nativeStatus.pane!
		for v in [bar!, head!, notice!, list, ctx, pane!, status, cannot!] as [NSView] { v.translatesAutoresizingMaskIntoConstraints = false; root.addSubview(v) }
		barHeight = bar.heightAnchor.constraint(equalToConstant: 0)
		context.heightConstraint = ctx.heightAnchor.constraint(equalToConstant: 0)
		// Under the window's own hold on its size (windowSizeStayPut, 500): what the tab holds takes the room there is and scrolls in it, and never makes the window taller.
		context.heightConstraint.priority = NSLayoutConstraint.Priority(rawValue: NSLayoutConstraint.Priority.windowSizeStayPut.rawValue - 20)
		context.heightConstraint.isActive = true
		headConstraint = head.heightAnchor.constraint(equalToConstant: 0)
		noticeConstraint = notice.heightAnchor.constraint(equalToConstant: noticeModel.sentence.isEmpty ? 0 : noticeHeight)
		NSLayoutConstraint.activate([
			bar.topAnchor.constraint(equalTo: root.topAnchor), bar.leadingAnchor.constraint(equalTo: root.leadingAnchor),
			bar.trailingAnchor.constraint(equalTo: root.trailingAnchor), barHeight,
			head.topAnchor.constraint(equalTo: bar.bottomAnchor), head.leadingAnchor.constraint(equalTo: root.leadingAnchor),
			head.trailingAnchor.constraint(equalTo: root.trailingAnchor), headConstraint,
			notice.topAnchor.constraint(equalTo: head.bottomAnchor), notice.leadingAnchor.constraint(equalTo: root.leadingAnchor),
			notice.trailingAnchor.constraint(equalTo: root.trailingAnchor), noticeConstraint,
			list.topAnchor.constraint(equalTo: notice.bottomAnchor), list.leadingAnchor.constraint(equalTo: root.leadingAnchor),
			list.trailingAnchor.constraint(equalTo: root.trailingAnchor), list.bottomAnchor.constraint(equalTo: root.bottomAnchor),
			// The Context tab takes the whole room under the head: the queue, and the card's lower part under it (P7c).
			ctx.topAnchor.constraint(equalTo: notice.bottomAnchor), ctx.leadingAnchor.constraint(equalTo: root.leadingAnchor), ctx.trailingAnchor.constraint(equalTo: root.trailingAnchor),
			ctx.bottomAnchor.constraint(lessThanOrEqualTo: root.bottomAnchor),
			pane.topAnchor.constraint(equalTo: notice.bottomAnchor), pane.leadingAnchor.constraint(equalTo: root.leadingAnchor),
			pane.trailingAnchor.constraint(equalTo: root.trailingAnchor), pane.bottomAnchor.constraint(equalTo: root.bottomAnchor),
			// The Status tab the app draws (AppStatus.swift), under the head, as the Todo tab is.
			status.topAnchor.constraint(equalTo: notice.bottomAnchor), status.leadingAnchor.constraint(equalTo: root.leadingAnchor),
			status.trailingAnchor.constraint(equalTo: root.trailingAnchor), status.bottomAnchor.constraint(equalTo: root.bottomAnchor),
			// The pane of a window with no document covers the whole window (P7d).
			cannot.topAnchor.constraint(equalTo: root.topAnchor), cannot.leadingAnchor.constraint(equalTo: root.leadingAnchor),
			cannot.trailingAnchor.constraint(equalTo: root.trailingAnchor), cannot.bottomAnchor.constraint(equalTo: root.bottomAnchor)])
		// The window's least width is the one StatusApp.swift sets, held on the app's own rows: the hosting views ask for none of their own.
		if #available(macOS 13.0, *) { bar.sizingOptions = []; pane.sizingOptions = []; list.sizingOptions = []; head.sizingOptions = []; notice.sizingOptions = []; ctx.sizingOptions = []; status.sizingOptions = []; cannot.sizingOptions = [] }
		bar.isHidden = true
		return root
	}

	// The helper's `tabs` document: the row, each tab's badge, the Todo add targets and the outbox role, with no page needed. A document
	// that says no badge (a helper that could not read them, or one of before 0.96.0) keeps the badge the page said on its tab.
	func helperTabsDocument(_ body: [String: Any]) {
		guard body["api"] as? Int == 1, let list = body["tabs"] as? [[String: Any]] else { return }
		let old = Dictionary(tabs.items.map { ($0.t, $0) }, uniquingKeysWith: { a, _ in a })
		helperMarks = !list.isEmpty && list.allSatisfy { $0["b"] is String }
		tabs.items = list.prefix(12).compactMap { t -> TabItem? in
			guard let id = t["t"] as? String, !id.isEmpty else { return nil }
			if helperMarks { return TabItem(t: id, l: t["l"] as? String ?? id, b: String((t["b"] as? String ?? "").prefix(6)), w: String((t["w"] as? String ?? "").prefix(80)), c: t["c"] as? Bool == true) }
			let kept = old[id]
			return TabItem(t: id, l: t["l"] as? String ?? id, b: kept?.b ?? "", w: kept?.w ?? "", c: kept?.c ?? false)
		}
		var targets: [String: [String]] = [:]
		for (zone, list) in body["add"] as? [String: Any] ?? [:] { targets[zone] = (list as? [String])?.prefix(400).map { $0 } ?? [] }
		todo.targets = targets
		helperTabs = true
		outbox = body["outbox"] as? Bool == true
		headFromHelper()
		todoWhy()                      // an outbox machine's Todo is drawn once the helper reads its outbox (P6d); until then its pane says why (M1)
		if enabled, !tabs.items.contains(where: { $0.t == tabs.selected }), let first = tabs.items.first?.t { choose(first) }     // no Todo tab: the first there is
		maybeEnable()
		context.refresh()
		nativeStatus.refresh()
	}

	// The helper could not build the `todo` document, or ended without sending it this launch.
	func todoNotRead() {
		todoUnread = true
		todoWhy()
		dockBadge.refresh()
	}

	// The helper is gone (a fatal error, or not running for a few seconds) and nothing it sent is kept: the app's list is dropped. The next
	// `todo` document draws the app's tab again.
	func helperGone() {
		nativeWork.gone()
		context.gone()
		nativeStatus.gone()
		haveDocument = false
		todo.badge = nil
		todo.zones = []
		todo.selected = nil
		todo.overrides = [:]
		if enabled { disable() }
		// The helper's row is old with it.
		if helperTabs {
			helperTabs = false
			tabs.items = []
		}
	}

	// What the window says of its data (P7d): the head, that what is on show may be old; the pane, that the workspace cannot be read and why.
	func liveState(stale: Bool, cannotRead: Bool, reason: String) {
		headModel.old = stale
		cannotModel.reason = reason
		cannot.isHidden = !cannotRead
	}

	// The helper's `todo` document.
	func document(_ doc: [String: Any]) {
		todo.apply(doc)
		tabs.todoLate = todo.late
		haveDocument = true
		todoUnread = false
		todoWhy()
		dockBadge.refresh()
		maybeEnable()
	}

	func maybeEnable() {
		// The row and the head are said by the helper's `tabs` document alone (P1; M1 of the 0.97.0 review): each tab stands on its own document,
		// so a workspace with no Todo.md, an outbox that could not be read or a Todo reader that failed leaves the other tabs drawn.
		guard !enabled, !forcedOff, helperTabs else { return }
		enable()
		if !tabs.items.contains(where: { $0.t == tabs.selected }), let first = tabs.items.first?.t { choose(first) }
	}

	// Whether the Todo list can be drawn: its document has come and, on a machine that keeps an outbox, the outbox was read with it.
	var todoReady: Bool { haveDocument && (!outbox || todo.outboxRead) }

	// The Overview's Todo lines are held back as this pane is (A2): on a machine that keeps an outbox not read with its document, they are
	// not shown, and the list says why. nil: they are shown and may be ticked.
	var outboxHeld: String? {
		guard outbox && !todo.outboxRead else { return nil }
		return haveDocument ? "The outbox could not be read, so the lines are not shown here. The Todo tab says why." : todo.why
	}

	// What the Todo pane says when it cannot draw the list (M1). Once the helper has said it could not build the list, or has ended
	// without sending it, the pane says so and names the log, as the outbox sentence does: never "not read yet" for good.
	func todoWhy() {
		todo.why = !haveDocument ? (todoUnread ? "The Todo list could not be read. Show the log says why." : "The Todo list has not been read yet.")
			: (outbox && !todo.outboxRead ? "The outbox could not be read, so this machine's Todo list is not drawn. Show the log says why." : "")
	}

	func enable() {
		enabled = true
		bar.isHidden = false
		barHeight.constant = 36
		head.isHidden = false
		headConstraint.constant = headHeight
		headFromHelper()
		headTimer?.invalidate()
		headTimer = Timer.scheduledTimer(withTimeInterval: 60, repeats: true) { [weak self] _ in self?.headModel.now = Date() }      // "Updated … ago" moves
		reshow()
		workActions.startNative(zoned: ["todo-done", "todo-undo", "todo-date", "todo-add", "todo-next", "todo-not-next"], ticks: ["todo-done", "todo-undo"])
		if workActions.app == nil { workActions.app = app }      // nothing else names the app the tab's requests leave through (P6d)
		context.refresh()
		nativeStatus.refresh()
	}

	// An app that draws this tab no more (a test switch, an outbox not read yet, or no document): the row and the tabs go, and the window
	// shows what it can (the pane that says the workspace cannot be read, P7d).
	func disable() {
		headTimer?.invalidate()
		headTimer = nil
		enabled = false
		bar.isHidden = true
		head.isHidden = true
		headConstraint.constant = 0
		pane.isHidden = true
		nativeWork.pane.isHidden = true
		nativeStatus.refresh()
		barHeight.constant = 0
		workActions.native = false
		context.refresh()
	}

	var helperMarks = false               // the helper's `tabs` document said every tab's badge (P6b)
	var settingsAsked = 0                 // --drive: Settings asked for while the app had no document to draw it from (P6e)
	var settingsTries = 0                 // the tries since Settings last opened: the second with no document names the log (L2)

	// The window shows one of the app's tabs under the head: Todo, the Overview, Status or Context, each once its helper's document has come.
	func show(_ name: String) {
		nativeWork.show(name)
		pane.isHidden = !(enabled && name == "todo")
		nativeWork.pane.isHidden = !(enabled && nativeWork.enabled && name == "overview")
		nativeStatus.show(name)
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
		if !names.contains("questions"), nativeStatus.enabled, nativeStatus.model.cards.contains("checks") { nativeStatus.model.lead("checks") }
	}

	// A tab chosen in the app's row (0.96.0, P6e). A tab the app does not draw (an older helper that sends no document for it) shows nothing.
	func choose(_ name: String) {
		// The Guide is a window of its own (P4): its tab opens the window and the tab in view stays.
		if name == "guide" && enabled && helperTabs { app?.openGuide(nil); return }
		tabs.selected = name
		show(name)
		context.userBack()
	}

	// Whether the app draws a tab itself, from the helper's documents.
	func drawsTab(_ name: String) -> Bool {
		guard enabled, helperTabs else { return false }
		switch name {
		case "overview": return nativeWork.enabled
		case "todo": return true                 // its pane says why when the list cannot be drawn (M1)
		case "status": return nativeStatus.enabled
		case "questions": return context.enabled
		case "guide": return true
		default: return false
		}
	}

	func state() -> [String: Any] {
		["enabled": enabled, "tabs": tabs.items.map { $0.t }, "selected": tabs.selected, "badge": tabs.todoLate, "helperMarks": helperMarks, "outbox": outbox, "outboxRead": todo.outboxRead, "todoReady": todoReady, "why": todo.why, "heldSent": todo.heldSent, "heldOpen": Array(todo.heldOpen), "marks": Dictionary(tabs.items.map { ($0.t, ["b": $0.b, "w": $0.w, "c": $0.c] as [String: Any]) }, uniquingKeysWith: { a, _ in a }), "zone": todo.current?.name ?? "",
		 "draft": todo.draft, "field": todo.fieldAppeared, "selectedRow": todo.selected ?? NSNull(), "said": todo.said, "busy": todo.busy,
		 "paneShown": !pane.isHidden, "cannotRead": !cannot.isHidden, "cannotReason": cannotModel.reason, "head": headState(), "opened": todo.opened,
		 "overrides": todo.overrides.mapValues { $0 as Any }, "native": workActions.native,
		 "queued": workActions.queue.count, "textX": Array(Set(todo.textX.values.map { Int($0.rounded()) })).sorted(), "textRows": todo.textX.count, "folds": todo.folded.sorted(), "ids": todo.zones.flatMap { $0.groups.flatMap { $0.rows } + $0.done }.map { $0.id }]
	}
}
