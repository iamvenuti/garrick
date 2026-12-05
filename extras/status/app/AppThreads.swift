// The Threads card, drawn by the app (0.90.0): every live thread by zone, a project's threads folding under it, with Park and Wake.
// The facts come from the read helper's `work` document (view_work.document, its `zones`). Park and Wake go through the one owner of what
// is in flight (AppActions.swift) with the bytes the page's button sends; the row moves at once and the next document confirms it. The page
// keeps its own card for an app that does not draw this one, and for what this list does not do (new project and thread, rename, move,
// delete, checks): a switch above the list shows the page's card in its place, so the list is in one place at a time. The search box above
// the list is the app's one Find (AppShared.swift): it types into that owner and draws the owner's results, so it never holds the page.
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import AppKit
import SwiftUI

// MARK: the rows

struct ThreadRow: Identifiable, Equatable {
	var zone = "", project = "", thread = "", note = "", folder = "", state = "live"
	var held = false, own = false, unitSay = ""
	var days: Int?, chipN = 0, chipLate = 0, late = false, session: String?
	var paZone: String?, paFile: String?
	var id: String { zone + "\u{1}" + project + "\u{1}" + thread + "\u{1}" + note }
	var parked: Bool { state == "parked" }
}

struct ThreadUnit: Identifiable {
	var zone = "", project = "", own = false, hub: String?, note = "", folder = "", session: String?
	var verbs: [String] = [], newest: Int?, late = 0, bare = 0
	var rows: [ThreadRow] = []
	var id: String { zone + "\u{1}" + project }
}

struct ThreadZone: Identifiable {
	var name = "", linked = false, live = 0, late = 0, done = 0
	var rows: [ThreadRow] = []                      // every row of the zone, live and parked, as the document has them
	var hubs: [String: (verbs: [String], hub: String?, note: String, folder: String, session: String?, newest: Int?, late: Int, bare: Int)] = [:]
	var id: String { name }
}

// The page's words over its search results, and the line under each (FIND_JS `render` and `line`), as two pure functions.
func threadsFindSaid(ready: Bool, n: Int, live: Int, shown: Int) -> String {
	guard ready else { return "Search is ready once the page has loaded." }
	if n == 0 { return "Nothing by that name in any zone, live, parked or finished." }
	return "\(n) \(n == 1 ? "match" : "matches") in every zone" + (live < n ? ", \(live) live" : "")
		+ (n > shown ? "; the first \(shown) are shown, so type more of the name" : "")
}

func threadsFindWhere(kind: String, project: String, name: String, zone: String) -> String {
	(kind == "p" ? "Project \u{00B7} " : (!project.isEmpty && project != name ? project + " \u{00B7} " : "")) + zone
}

// MARK: the model

final class ThreadsModel: ObservableObject {
	@Published var zones: [ThreadZone] = []
	@Published var overrides: [String: Bool] = [:]        // a request in flight: its key, and whether the rows it names are now parked
	@Published var said = ""
	@Published var onPage = false                         // 0.91.0: the page's card is not shown on the Overview; the key is kept for the drive's old command
	var requests: [String: WorkJSON] = [:]                // the same keys: what was sent
	var ops: [String: String] = [:]                       // the same keys: the operation id the request went out with
	var opened: [[String: String]] = []
	var sent: [WorkJSON] = []                             // what Park and Wake sent, for --drive
	var open: (([String: Any]) -> Void)?
	var ways: (([String: Any]) -> [OpenWay])?

	func request(_ r: ThreadRow) -> [String: Any] { ["folder": r.folder, "name": r.thread, "note": workspace.appendingPathComponent(r.note).path] }
	func request(_ u: ThreadUnit) -> [String: Any] { ["folder": u.folder, "name": u.project, "note": workspace.appendingPathComponent(u.note).path] }

	var onSwitch: (() -> Void)?
	var say: ((String) -> Void)?
	func set(onPage on: Bool) { onPage = on; onSwitch?() }
	var checks: (() -> Void)?                             // the Checks button: the page's tab that holds the check's findings

	// ---- Search: the app's one Find (AppShared.swift) ----
	// The query, what Find looks through and its results are the owner's; this list keeps no second copy of them. `query` only lets the box
	// redraw when the owner's changes (a query typed in the menu or on the page shows here, as one typed here shows there).
	@Published var query = sharedState.query
	let findMax = 60                                      // the page's FIND_MAX: results drawn at once
	func search(_ text: String) { sharedState.setQuery(text, from: "threads") }
	func readFind() { if query != sharedState.query { query = sharedState.query } }
	var finding: Bool { !sharedWords(sharedState.query).isEmpty }
	var findReady: Bool { sharedState.items != nil }
	var found: [FindHit] { sharedState.hits }

	// What the page says over its results, and under each: the same words (FIND_JS).
	func findSaid() -> String { threadsFindSaid(ready: findReady, n: found.count, live: found.filter { $0.state == "live" }.count, shown: findMax) }
	func findWhere(_ h: FindHit) -> String { threadsFindWhere(kind: h.kind, project: h.project, name: h.name, zone: h.zone) }

	// The row a result is, where the document has it: a thread by its zone, project and name.
	func row(for h: FindHit) -> ThreadRow? {
		guard h.kind == "t" else { return nil }
		return zones.first(where: { $0.name == h.zone })?.rows.first(where: { $0.project == h.project && $0.thread == h.name })
	}

	// The project a result is, where the document has its hub: Resume opens it as the project's own line does.
	func unit(for h: FindHit) -> ThreadUnit? {
		guard h.kind == "p", let hub = zones.first(where: { $0.name == h.zone })?.hubs[h.name], hub.hub != nil else { return nil }
		return ThreadUnit(zone: h.zone, project: h.name, hub: hub.hub, note: hub.note, folder: hub.folder, session: hub.session, verbs: hub.verbs)
	}

	func findLines() -> [String] {
		var out = ["  search: " + sharedState.query + " | " + (findReady ? findSaid() : "not ready")]
		for h in found.prefix(findMax) { out.append("    hit: \(h.kind) \(h.state) \(h.zone) / \(h.project) / \(h.name)") }
		return out
	}

	func apply(_ doc: [String: Any]) {
		var out: [ThreadZone] = []
		for z in doc["zones"] as? [[String: Any]] ?? [] {
			var zone = ThreadZone(name: z["zone"] as? String ?? "", linked: z["linked"] as? Bool == true, live: z["live"] as? Int ?? 0,
			                      late: z["late"] as? Int ?? 0, done: z["done"] as? Int ?? 0)
			for key in ["units", "parked"] {
				for u in z[key] as? [[String: Any]] ?? [] {
					let project = u["project"] as? String ?? ""
					zone.hubs[project] = (u["verbs"] as? [String] ?? [], u["hub"] as? String, u["note"] as? String ?? "", u["folder"] as? String ?? "",
					                      u["session"] as? String, u["newest"] as? Int, u["late"] as? Int ?? 0, u["bare"] as? Int ?? 0)
					for t in u["threads"] as? [[String: Any]] ?? [] {
						let chip = t["chip"] as? [String: Any], pa = t["pa"] as? [String]
						zone.rows.append(ThreadRow(zone: zone.name, project: project, thread: t["thread"] as? String ?? "", note: t["note"] as? String ?? "",
						                           folder: t["folder"] as? String ?? "", state: t["state"] as? String ?? "live", held: t["held"] as? Bool == true,
						                           own: u["own"] as? Bool == true, unitSay: u["say"] as? String ?? "", days: t["days"] as? Int,
						                           chipN: chip?["n"] as? Int ?? 0, chipLate: chip?["late"] as? Int ?? 0, late: t["late"] as? Bool == true,
						                           session: t["session"] as? String, paZone: pa?.first, paFile: pa?.count == 2 ? pa![1] : nil))
					}
				}
			}
			out.append(zone)
		}
		zones = out
		// The next document confirms what was sent: a request still in flight keeps its row where the click put it.
		overrides = overrides.filter { inFlight($0.key) }
		requests = requests.filter { overrides[$0.key] != nil }
		ops = ops.filter { overrides[$0.key] != nil }
	}

	func inFlight(_ key: String) -> Bool {
		guard let op = ops[key] else { return false }
		return workActions.entries.contains { $0["op"] as? String == op && $0["out"] == nil }
	}

	// The owner of what is in flight changed: a request refused under its own operation id puts its rows back, and what it said is shown.
	func changed() {
		for (key, _) in requests {
			guard let op = ops[key], let e = workActions.entries.first(where: { $0["op"] as? String == op }),
			      let out = e["out"] as? WorkJSON, out["ok"] as? Bool == false else { continue }
			overrides[key] = nil
			requests[key] = nil
			ops[key] = nil
			said = out["say"] as? String ?? said
			say?(said)
		}
		objectWillChange.send()
	}

	func key(_ q: WorkJSON) -> String {
		(q["zone"] as? String ?? "") + "\u{1}" + (q["file"] as? String ?? "\u{2}" + (q["project"] as? String ?? ""))
	}

	// A row as it is now: parked or not, with what was clicked laid over what the document says.
	func parked(_ r: ThreadRow) -> Bool {
		if let v = overrides[r.zone + "\u{1}\u{2}" + r.project] { return v }
		if let f = r.paFile, let v = overrides[r.zone + "\u{1}" + f] { return v }
		return r.parked
	}

	func units(_ z: ThreadZone, parked want: Bool) -> [ThreadUnit] {
		var by: [String: [ThreadRow]] = [:]
		for r in z.rows where parked(r) == want { by[r.project, default: []].append(r) }
		return by.keys.sorted { $0.lowercased() < $1.lowercased() }.map { p in
			let h = z.hubs[p]
			let rows = (by[p] ?? []).sorted { $0.thread.lowercased() < $1.thread.lowercased() }
			var u = ThreadUnit(zone: z.name, project: p, own: rows.count == 1 && rows[0].own, hub: h?.hub, note: h?.note ?? "", folder: h?.folder ?? "",
			                   session: h?.session, verbs: h?.verbs ?? [], newest: h?.newest, late: h?.late ?? 0, bare: h?.bare ?? 0)
			u.rows = rows
			if overrides[z.name + "\u{1}\u{2}" + p] != nil { u.verbs = [want ? "wake" : "park"] }
			return u
		}
	}

	// The session marks as drawn: each thread row's, and each project's own (a session open in its folder).
	func marks() -> [String: String] {
		var out: [String: String] = [:]
		for z in zones {
			for r in z.rows { out[r.id] = r.session ?? "" }
			for (p, h) in z.hubs { out["project:" + z.name + "/" + p] = h.session ?? "" }
		}
		return out
	}

	func liveCount(_ z: ThreadZone) -> Int { z.rows.filter { !parked($0) }.count }

	// MARK: acting

	func verb(for unit: ThreadUnit) -> String? { unit.hub == nil ? nil : unit.verbs.first(where: { $0 == "park" || $0 == "wake" }) }

	// Park or Wake a project with every thread under it: the request is the page's button's (zone and project).
	func flip(_ unit: ThreadUnit) {
		guard let v = verb(for: unit) else { return }
		send(["verb": v, "zone": unit.zone, "project": unit.project], park: v == "park", words: unit.project)
	}

	// Park or Wake one thread: the request names the zone and the thread's note, as the page's button does.
	func flip(_ row: ThreadRow) {
		guard let file = row.paFile else { return }
		send(["verb": parked(row) ? "wake" : "park", "zone": row.zone, "file": file], park: !parked(row), words: row.thread)
	}

	func send(_ q: WorkJSON, park: Bool, words: String) {
		if let busy = workActions.running(q["zone"] as? String ?? "") {
			said = "\(q["zone"] as? String ?? "") is still busy: \(busy["say"] as? String ?? "")"
			say?(said)
			return
		}
		let k = key(q)
		overrides[k] = park
		requests[k] = q
		sent.append(q)
		let before = workActions.entries.count
		workActions.act(q, say: (park ? "Parking " : "Waking ") + words + "\u{2026}", lines: nil)
		if workActions.entries.count > before, let op = workActions.entries.last?["op"] as? String { ops[k] = op }
	}

	func resume(_ unit: ThreadUnit) {
		let note = workspace.appendingPathComponent(unit.note).path
		let request = ["folder": unit.folder, "name": unit.project, "note": note]
		opened.append(request)
		if !driving { open?(request) }
	}

	func resume(_ r: ThreadRow) {
		let request = ["folder": r.folder, "name": r.thread, "note": workspace.appendingPathComponent(r.note).path]
		opened.append(request)
		if !driving { open?(request) }
	}

	// The list as text, for the snapshot, in the order the page draws it: a zone, its projects with their threads, its parked fold.
	func lines() -> [String] {
		var out = ["threads:" + (onPage ? " (the page's card)" : "")]
		if onPage { return out }
		if finding { return out + findLines() }          // the zones give way to the results, as the page's card does
		func row(_ r: ThreadRow, under: String, _ pad: String) -> String {
			pad + "row: " + r.thread + " | " + under + " | " + (r.days.map { "\($0)d" } ?? "\u{2014}") + (parked(r) || r.chipN == 0 ? "" : " | todo \(r.chipN)")
		}
		func unitLines(_ units: [ThreadUnit], _ pad: String) {
			for u in units {
				if u.own {
					out.append(row(u.rows[0], under: "", pad))
				} else {
					let late = u.rows.filter { $0.late && !parked($0) }.count
					out.append(pad + "unit: " + u.project + " | \(u.rows.count) thread\(u.rows.count == 1 ? "" : "s")" + (late > 0 ? " \u{00B7} \(late) late" : ""))
					for r in u.rows { out.append(row(r, under: "", pad + "  ")) }
				}
			}
		}
		for z in zones {
			let late = z.rows.filter { !parked($0) && $0.late }.count
			out.append("  zone: " + z.name + " | \(liveCount(z)) live" + (late > 0 ? " \u{00B7} \(late) late" : "") + (z.done > 0 ? " \u{00B7} \(z.done) done" : ""))
			unitLines(units(z, parked: false), "    ")
			let held = units(z, parked: true)
			if !held.isEmpty {
				out.append("    parked: \(held.reduce(0) { $0 + $1.rows.count })")
				unitLines(held, "      ")
			}
		}
		return out
	}
}

// MARK: the view

struct ThreadLineView: View {
	@ObservedObject var m: ThreadsModel
	var row: ThreadRow
	var under: String
	var indent = false
	var body: some View {
		HStack(spacing: 8) {
			Circle().fill(row.session == "working" ? Color.blue : row.session == nil ? Color.clear : Color.green).frame(width: 7, height: 7)
			VStack(alignment: .leading, spacing: 1) {
				Text(row.thread).fontWeight(.medium)
				if !under.isEmpty { Text(under).font(.caption).foregroundColor(.secondary) }
			}
			Spacer()
			if !m.parked(row), row.chipN > 0 {
				Text("todo \(row.chipN)").font(.caption.weight(.semibold)).padding(.horizontal, 6)
					.background(Capsule().fill((row.chipLate > 0 ? Color.red : Color.secondary).opacity(0.15)))
					.foregroundColor(row.chipLate > 0 ? .red : .secondary)
			}
			Text(row.days.map { "\($0)d" } ?? "\u{2014}").font(.caption).foregroundColor(.secondary).frame(width: 42, alignment: .trailing)
			WaysButton(title: "Resume", ways: m.ways?(m.request(row)) ?? [], main: { m.resume(row) }).controlSize(.small)
			if row.paFile != nil { Button(m.parked(row) ? "Wake" : "Park") { m.flip(row) }.controlSize(.small) }
			if !row.held { DialogMenu(zone: row.zone, project: row.project, thread: row.own ? "" : row.thread) }      // AppDialogs.swift: rename and the rest
		}
		.padding(.vertical, 3).padding(.leading, indent ? 22 : 0)
	}
}

struct ThreadUnitView: View {
	@ObservedObject var m: ThreadsModel
	var unit: ThreadUnit
	var held: Bool
	var body: some View {
		if unit.own, let r = unit.rows.first {
			ThreadLineView(m: m, row: r, under: "")
		} else {
			HStack(spacing: 8) {
				Circle().fill(unit.session == "working" ? Color.blue : unit.session == nil ? Color.clear : Color.green).frame(width: 7, height: 7)
				Text(unit.project).fontWeight(.semibold)
				Text("\(unit.rows.count) thread\(unit.rows.count == 1 ? "" : "s")").font(.caption).foregroundColor(.secondary)
				Spacer()
				if let v = m.verb(for: unit) { Button(v == "wake" ? "Wake" : "Park") { m.flip(unit) }.controlSize(.small) }
				DialogMenu(zone: unit.zone, project: unit.project, thread: "")      // AppDialogs.swift
			}.padding(.top, 4)
			ForEach(unit.rows) { r in ThreadLineView(m: m, row: r, under: unit.project, indent: true) }
		}
	}
}

struct ThreadsSectionView: View {
	@ObservedObject var m: ThreadsModel
	var body: some View {
		VStack(alignment: .leading, spacing: 6) {
			HStack(alignment: .firstTextBaseline, spacing: 10) {
				TextField("Find a project or thread", text: Binding(get: { m.query }, set: { m.search($0) }))
					.textFieldStyle(.roundedBorder).frame(maxWidth: 420)
					.accessibilityLabel("Find a project or thread by name, in every zone, live, parked or finished")
					.accessibilityIdentifier("overview-find")
				Spacer()
				Button("Checks") { m.checks?() }.controlSize(.small).help("Open the findings of the check")
			}
			if !m.said.isEmpty { Text(m.said).font(.caption).foregroundColor(.red) }
			if m.finding {
				Text(m.findSaid()).font(.caption).foregroundColor(.secondary)
				ForEach(Array(m.found.prefix(m.findMax)), id: \.key) { h in
					if let r = m.row(for: h) {
						ThreadLineView(m: m, row: r, under: m.findWhere(h) + (h.state == "live" ? "" : " \u{00B7} " + h.state))
					} else {
						HStack(spacing: 8) {
							VStack(alignment: .leading, spacing: 1) {
								Text(h.name).fontWeight(.medium)
								Text(m.findWhere(h) + (h.state == "live" ? "" : " \u{00B7} " + h.state)).font(.caption).foregroundColor(.secondary)
							}
							Spacer()
							if let u = m.unit(for: h) { WaysButton(title: "Resume", ways: m.ways?(m.request(u)) ?? [], main: { m.resume(u) }).controlSize(.small) }
						}.padding(.vertical, 3)
					}
					Divider()
				}
			} else {
			ForEach(m.zones) { z in
				let live = m.liveCount(z)
				HStack(alignment: .firstTextBaseline) {
					Text(z.name).font(.subheadline.weight(.bold))
					Text("\(live) live").font(.caption).foregroundColor(.secondary)
				}.padding(.top, 6)
				let units = m.units(z, parked: false)
				if units.isEmpty { Text("No live threads.").font(.caption).foregroundColor(.secondary) }
				ForEach(units) { u in ThreadUnitView(m: m, unit: u, held: false); Divider() }
				let held = m.units(z, parked: true)
				if !held.isEmpty {
					DisclosureGroup("Parked (\(held.reduce(0) { $0 + $1.rows.count }))") {
						ForEach(held) { u in ThreadUnitView(m: m, unit: u, held: true); Divider() }
					}
				}
			}
			}
		}
	}
}
