// Waiting on you now, drawn by the app (0.90.0, L1): the lead sentence, what the records say needs the person (a failed job, late actions,
// the inboxes, a question, files not committed), and the sessions that wait. Since 0.96.0 (P6a) every row comes whole in the helper's
// `waiting` document, with the request each button sends through act(); since 0.97.0 (P7b) there is no page and no card to read.
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import AppKit
import SwiftUI
import WebKit

struct NeedButton: Identifiable {
	let id: String          // "<read>-<n>": a number from an older read answers to nothing
	let label: String
	let alt: Bool
	let nav: Bool           // a link on the page (it goes somewhere), not a button (it may write)
	var href = ""           // where a link goes on the page: "#repos" or "#jobs" is a card of the Status tab (L4)
	var req: [String: Any]? = nil      // the request the page's own button sends, for act() (0.96.0, P6a)
	var say = ""                       // what is said while it runs
	var tz = ""                        // the zone a link to the Todo list opens on
	var setting = ""                   // a section of the app's Settings (the update's Try again, which has no verb of its own)
}

// One part of a row that is not its first line: a late action, a follow-up, a note (Committing, a refusal, Undo, a draft), each with its own buttons.
struct NeedPart: Identifiable {
	let id: Int
	let kind: String
	let text: String
	let buttons: [NeedButton]
}

struct NeedRow: Identifiable {
	let id: String
	let text: String
	let zone: String
	let late: String
	let level: String
	let parts: [NeedPart]
	let buttons: [NeedButton]
	let session: String?       // a waiting session's id; nil for what the page knows from its records
	let place: String          // where a session that cannot be brought forward is
	var nz = ""                // the zone whose view shows it, "" for every view (the page's W7 rule)
	var kind = ""              // the helper's kind of row: "inbox" is the inboxes' row (L4)
}

struct NeedGroup: Identifiable {
	let id: String
	let name: String
	let rows: [NeedRow]
}

final class NeedsModel: ObservableObject {
	@Published var lead = ""
	@Published var calm = true
	@Published var groups: [NeedGroup] = []
	@Published var sessions: [NeedRow] = []
	var loaded = false
	var sent: [String] = []
	var go: (String) -> Void = { _ in }
	var inbox: () -> Void = {}                        // Process the Inbox, from the helper's row: the app's own act() (P3)
	var helper: [String: Any]?                        // the helper's `waiting` document (P3); nil: nothing to draw (there is no page, 0.97.0)
	var card: (String) -> Bool = { _ in false }       // a link to a card of the Status tab the app draws: the app opens the tab at that card (L4)
	var act: ([String: Any], String) -> Void = { _, _ in }      // a button's request, through the app's one owner of what is in flight (P6a)
	var nav: (String, String) -> Void = { _, _ in }             // a link of a row the helper sent: a tab of the app, a file or a page (P6a)
	var settings: (String) -> Void = { _ in }                   // the update's Try again: Settings at its section (P6a)
	var retryUpdate: () -> Void = {}                            // the update's Try again with no page: the update starts, in Settings (0.97.0, P7c)
	// Commit them with no page (0.97.0, P7c): the note the reply leaves on its zone's row, as the page drew it: "Committing…", then the reply's
	// sentence with Undo (the same verb, `undo` and `repo`), or the refusal. A row the helper no longer sends keeps its note (the files are committed).
	var commitNotes: [String: (text: String, undo: [String: Any]?)] = [:]
	var commitRows: [String: NeedRow] = [:]
	var redraw: () -> Void = {}
	var place: () -> String = { "" }                            // the zone in view, the app's own (the page's W7 rule)
	var whole = false                                           // the helper sent every row (P6a)
	var acted: [String] = []                                    // --drive: the requests the buttons handed to act()

	// The helper's `waiting` document (P3), or nil when the helper is gone and nothing it sent is kept.
	func document(_ doc: [String: Any]?) {
		helper = doc
		compose()
	}

	// The lead sentence, from the count of rows and sessions.
	static func leadSaid(_ n: Int) -> String {
		let words = ["Nothing", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten"]
		if n <= 0 { return "Nothing needs you right now." }
		if n == 1 { return "One thing needs you." }
		return "\(n < words.count ? words[n] : String(n)) things need you."
	}

	static func helperButtons(_ list: [[String: Any]], _ key: String) -> [NeedButton] {
		list.enumerated().map { j, b in
			NeedButton(id: b["inbox"] as? Bool == true ? "inbox" : "\(key)-\(j)", label: b["label"] as? String ?? "", alt: b["alt"] as? Bool ?? false,
			           nav: b["nav"] as? Bool ?? false, href: b["href"] as? String ?? "", req: b["req"] as? [String: Any], say: b["say"] as? String ?? "",
			           tz: b["tz"] as? String ?? "", setting: b["settings"] as? String ?? "")
		}
	}

	// Every row from the helper (0.96.0, P6a), in the page's two groups and with the zone in view as the page's W7 rule showed it. The inboxes'
	// row is among them once (L4). Each button is the helper's own (0.97.0, P7c, P7b): no page's button is pressed in its place.
	func composeWhole(_ h: [String: Any], _ all: [[String: Any]]) {
		let zones = h["zones"] as? [String] ?? []
		let mine = place()
		let view = zones.contains(mine) ? mine : h["view"] as? String ?? ""
		var broken: [NeedRow] = [], todo: [NeedRow] = []
		for (i, n) in all.enumerated() {
			let nz = n["nz"] as? String ?? ""
			if !nz.isEmpty && nz != view { continue }
			let key = "w\(i)", text = n["text"] as? String ?? ""
			var parts = (n["parts"] as? [[String: Any]] ?? []).enumerated().map { j, p in
				NeedPart(id: j, kind: p["kind"] as? String ?? "line", text: p["text"] as? String ?? "",
				         buttons: NeedsModel.helperButtons(p["buttons"] as? [[String: Any]] ?? [], "\(key)p\(j)"))
			}
			var buttons = NeedsModel.helperButtons(n["buttons"] as? [[String: Any]] ?? [], key)
			// The note of a commit this app sent from the row (P7c).
			if let zone = buttons.first(where: { $0.req?["verb"] as? String == "commit-files" })?.req?["zone"] as? String, let note = commitNotes[zone] {
				parts.append(NeedsModel.commitPart(parts.count, key, note))
				if note.undo != nil { buttons.removeAll { $0.req?["verb"] as? String == "commit-files" } }      // committed: Commit them goes, as on the page
			}
			let row = NeedRow(id: key, text: text, zone: n["zone"] as? String ?? "", late: n["late"] as? String ?? "",
			                  level: n["level"] as? String ?? "", parts: parts,
			                  buttons: buttons,
			                  session: nil, place: "", nz: nz, kind: n["kind"] as? String ?? "")
			if n["group"] as? String == "broken" { broken.append(row) } else { todo.append(row) }
		}
		// A row this app committed from, which the helper no longer sends: it stays with its note and its Undo, as the page kept its own (P7c).
		let shown = Set((broken + todo).map { "\($0.text)\u{1F}\($0.zone)" })
		for (zone, row) in commitRows.sorted(by: { $0.key < $1.key }) where !shown.contains("\(row.text)\u{1F}\(row.zone)") {
			guard let note = commitNotes[zone] else { continue }
			let parts = row.parts.filter { $0.kind != "note" } + [NeedsModel.commitPart(row.parts.count, row.id, note)]
			todo.append(NeedRow(id: row.id, text: row.text, zone: row.zone, late: row.late, level: row.level, parts: parts,
			                    buttons: row.buttons.filter { $0.req?["verb"] as? String != "commit-files" }, session: nil, place: "", nz: row.nz, kind: row.kind))
		}
		groups = (broken.isEmpty ? [] : [NeedGroup(id: "broken", name: "Broken", rows: broken)]) + (todo.isEmpty ? [] : [NeedGroup(id: "todo", name: "To do", rows: todo)])
	}

	static func commitPart(_ id: Int, _ key: String, _ note: (text: String, undo: [String: Any]?)) -> NeedPart {
		NeedPart(id: id, kind: "note", text: note.text,
		         buttons: note.undo.map { [NeedButton(id: key + "-undo", label: "Undo", alt: false, nav: false, req: $0, say: "Undoing\u{2026}")] } ?? [])
	}

	// The reply to a commit, or to its Undo, sent from a row (P7c): the row's note says it, as the page's COMMIT_JS did.
	func replied(_ q: [String: Any], _ out: [String: Any]) {
		guard q["verb"] as? String == "commit-files" else { return }
		let ok = out["ok"] as? Bool == true
		let say = out["say"] as? String ?? (ok ? "Done." : "Nothing was committed.")
		if let undo = q["undo"] as? String {
			guard let zone = commitNotes.first(where: { $0.value.undo?["undo"] as? String == undo })?.key else { return }
			commitNotes[zone] = (say, ok ? nil : commitNotes[zone]?.undo)
		} else if let zone = q["zone"] as? String {
			if ok, let b = out["bounded"] as? [String: Any], let commit = b["commit"] as? String {
				commitNotes[zone] = (say, ["verb": "commit-files", "undo": commit, "repo": b["repo"] as? String ?? ""])
			} else {
				commitNotes[zone] = (say, nil)
			}
		}
		compose()
		redraw()
	}

	func compose() {
		guard let h = helper else {
			whole = false
			(lead, calm, groups, sessions, loaded) = ("", true, [], [], false)
			return
		}
		if let all = h["all"] as? [[String: Any]] {
			whole = true
			composeWhole(h, all)
			composeSessions(h)
			lead = NeedsModel.leadSaid(groups.reduce(0) { $0 + $1.rows.count } + sessions.count)
			calm = groups.allSatisfy { $0.rows.isEmpty } && sessions.isEmpty
			loaded = true
			return
		}
		whole = false
		let mine = (h["needs"] as? [[String: Any]] ?? []).enumerated().map { i, n -> (String, NeedRow) in
			let start = n["act"] as? String == "start" && !(n["button"] as? String ?? "").isEmpty
			let level = ["critical": "crit", "warning": "warn"][n["level"] as? String ?? ""] ?? "warn"
			return (n["group"] as? String ?? "todo",
			        NeedRow(id: "h\(i)", text: n["text"] as? String ?? "", zone: n["zone"] as? String ?? "", late: n["late"] as? String ?? "", level: level, parts: [],
			                buttons: start ? [NeedButton(id: "inbox", label: n["button"] as? String ?? "", alt: false, nav: false)] : [], session: nil, place: ""))
		}
		// A helper of before 0.96.0 sends only its own rows (the inboxes', the sessions): they are all there is, with no page to add to them.
		var out: [NeedGroup] = []
		for (g, row) in mine {
			if let gi = out.firstIndex(where: { $0.id == g }) {
				out[gi] = NeedGroup(id: g, name: out[gi].name, rows: out[gi].rows + [row])
			} else {
				out.append(NeedGroup(id: g, name: g == "broken" ? "Broken" : "To do", rows: [row]))
			}
		}
		groups = out
		composeSessions(h)
		lead = h["lead"] as? String ?? ""
		calm = groups.allSatisfy { $0.rows.isEmpty } && sessions.isEmpty
		loaded = true
	}

	func composeSessions(_ h: [String: Any]) {
		sessions = (h["rows"] as? [[String: Any]] ?? []).map { r in
			let id = r["id"].map { "\($0)" } ?? "", go = r["go"] as? Bool == true
			return NeedRow(id: "s" + id, text: r["name"] as? String ?? "", zone: r["what"] as? String ?? "", late: "", level: "", parts: [],
			               buttons: go ? [NeedButton(id: "go", label: "Go to it", alt: false, nav: false)] : [], session: go ? id : nil, place: r["place"] as? String ?? "")
		}
	}

	func tap(_ row: NeedRow, _ b: NeedButton) {
		sent.append(b.label)
		if let s = row.session { go(s) }
		else if b.id == "inbox" { inbox() }
		else if let req = b.req, req["verb"] as? String == "commit-files" {
			// Commit them, or its Undo (P7c): "Committing…" on the row, then the reply's note
			if let zone = req["zone"] as? String {
				commitNotes[zone] = ("Committing\u{2026}", nil)
				commitRows[zone] = row
			}
			act(req, b.say)
			compose(); redraw()
		}
		else if let req = b.req { act(req, b.say) }          // P6a: the page's request, through act(), which notes it once handed on
		else if !b.setting.isEmpty {
			settings(b.setting)
			if b.setting == "about" && b.label == "Try again" { retryUpdate() }      // the helper's Try again: the update starts, as the page's did (P7c)
		}
		else if b.nav, b.href.hasPrefix("#"), card(String(b.href.dropFirst())) { return }
		else if b.nav { nav(b.href, b.tz) }                        // a link of a row the helper sent: a tab of the app, a file or a page (P6a)
	}

	// A click on the row itself does what its first (main) button does only when that button is a link on the page, as a row link would: a button may write
	// (answer a question, commit, process an inbox), and a stray click on a row must not. Otherwise the row click does nothing; the buttons work as before.
	func tapRow(_ row: NeedRow) {
		if let b = row.buttons.first, b.nav { tap(row, b) }
	}

	// The card as text: the same lines the page's own card gives (tools/app_check.py PAGE_NEEDS_LINES).
	func lines() -> [String] {
		if !loaded { return [] }                          // the page has no card to compare with
		var out = ["waiting: " + lead]
		for g in groups {
			out.append("  group: \(g.name) | \(g.rows.count)")
			for r in g.rows {
				out.append("    need: \(r.text) | \(r.zone) | \(r.late) | " + r.buttons.map { $0.label }.joined(separator: ", "))
				for p in r.parts { out.append("      \(p.kind): \(p.text) | " + p.buttons.map { $0.label }.joined(separator: ", ")) }
			}
		}
		for s in sessions { out.append("  session: \(s.text) | \(s.zone) | " + (s.buttons.first?.label ?? s.place)) }
		return out
	}
}

struct NeedsSectionView: View {
	@ObservedObject var m: NeedsModel

	var body: some View {
		VStack(alignment: .leading, spacing: 0) {
			ForEach(m.groups) { g in
				HStack { Text(g.name).font(.subheadline.bold()); Text("\(g.rows.count)").font(.caption).foregroundColor(.secondary) }.padding(.top, 6)
				ForEach(g.rows) { r in NeedRowView(m: m, row: r); Divider() }
			}
			ForEach(m.sessions) { r in NeedRowView(m: m, row: r); Divider() }
		}
	}
}

struct NeedRowView: View {
	@ObservedObject var m: NeedsModel
	let row: NeedRow

	// A bordered button, as the Your work card's: the accessibility tree has it as a button with the page's label (a link-style button was a link there,
	// which a tree read for buttons did not find), and its target is the whole control, not the glyphs of its words.
	func needButton(_ b: NeedButton) -> some View {
		Button(b.label) { m.tap(row, b) }.buttonStyle(.bordered).controlSize(.small).accessibilityLabel(b.label)
	}

	var body: some View {
		VStack(alignment: .leading, spacing: 2) {
			HStack(alignment: .firstTextBaseline, spacing: 8) {
				Circle().fill(row.level == "crit" ? Color.red : row.level == "warn" ? Color.orange : Color.accentColor).frame(width: 8, height: 8)
				Text(row.text).fontWeight(.semibold)
				Text(row.zone).font(.caption).foregroundColor(.secondary)
				if !row.late.isEmpty { Text(row.late).font(.caption).foregroundColor(.secondary) }
				Spacer()
				ForEach(row.buttons) { b in needButton(b) }
				if row.session != nil || row.buttons.isEmpty, !row.place.isEmpty { Text(row.place).font(.caption).foregroundColor(.secondary) }
			}
			.contentShape(Rectangle()).onTapGesture { m.tapRow(row) }
			ForEach(row.parts) { p in
				HStack(spacing: 8) {
					Text(p.text).font(.caption).foregroundColor(p.kind == "note" ? .primary : .secondary)
					Spacer()
					ForEach(p.buttons) { b in needButton(b) }
				}.padding(.leading, 16)
			}
		}.padding(.vertical, 5)
	}
}
