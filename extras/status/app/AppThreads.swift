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
	var days: Int?, chipN = 0, chipLate = 0, chipTip = "", late = false, session: String?
	var paZone: String?, paFile: String?
	var tags: [String] = [], resume = false, resumed: String?, say = ""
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

// The page's name for a project's fold: "sub-" and the zone and project, lower case, each run of other characters one dash (status.py `sid`).
func threadsFoldId(zone: String, project: String, held: Bool) -> String {
	let raw = (zone + "-" + project + (held ? "-parked" : "")).lowercased()
	let dashed = raw.replacingOccurrences(of: #"[^\p{L}\p{N}_]+"#, with: "-", options: .regularExpression)
	return "sub-" + dashed.trimmingCharacters(in: CharacterSet(charactersIn: "-"))
}

// MARK: the model

// What a hover card shows, in the page's order (Panel.card): the name, its kind, zone and project, the tags, the state and layout chips, the state and
// resume line, an open session, the ways to open it and the manage menu. Built by the model; drawn by ThreadCardView; read by the drive.
struct ThreadCardInfo {
	var id = "", name = "", kind = "thread", zone = "", project = ""
	var tags: [String] = [], parked = false, held = false
	var park: DialogPark?
	var layout: String?, stateLine = "", session: String?
	var ways: [OpenWay] = []
	var items: [DialogItem] = []

	// The card as text, one line each, for the cases.
	func lines() -> [String] {
		var out = [name, [kind, zone, project].filter { !$0.isEmpty }.joined(separator: " \u{00B7} ")]
		var chips = tags
		chips.append(held ? "Parked" : (park != nil ? (parked ? "Parked" : "Active") : ""))
		if let layout { chips.append(layout) }
		out.append("chips: " + chips.filter { !$0.isEmpty }.joined(separator: " | "))
		if !stateLine.isEmpty { out.append(stateLine) }
		if let session { out.append("Session open in cmux, " + session) }
		out.append("ways: " + ways.map { $0.label + ($0.isDefault ? " (default)" : "") }.joined(separator: " | "))
		out.append("menu: " + items.map { $0.label }.joined(separator: " | "))
		return out
	}
}

final class ThreadsModel: ObservableObject {
	@Published var zones: [ThreadZone] = []
	@Published var overrides: [String: Bool] = [:]        // a request in flight: its key, and whether the rows it names are now parked
	@Published var said = ""
	var today = ""
	@Published var onPage = false                         // 0.91.0: the page's card is not shown on the Overview; the key is kept for the drive's old command
	var requests: [String: WorkJSON] = [:]                // the same keys: what was sent
	var ops: [String: String] = [:]                       // the same keys: the operation id the request went out with
	var opened: [[String: String]] = []
	var sent: [WorkJSON] = []                             // what Park and Wake sent, for --drive
	var open: (([String: Any]) -> Void)?
	var ways: (([String: Any]) -> [OpenWay])?
	weak var work: WorkModel?                              // Your work's rows hold each piece's open lines, which a row's `todo N` chip lists

	// The card of a row of Your work (new in 0.91.1; the page's rows have none): the thread's own card where the Threads card has the piece, else what the row says.
	func cardId(work r: WorkRow) -> String { "work\u{1}" + r.id }
	func card(work r: WorkRow) -> ThreadCardInfo {
		var c: ThreadCardInfo
		if let t = zones.first(where: { $0.name == r.zone })?.rows.first(where: { $0.note == r.note }) { c = card(t) }
		else {
			c = ThreadCardInfo(id: "", name: r.place.name, kind: r.name == r.project ? "project" : "thread", zone: r.zone, project: r.project)
			c.ways = ways?(["folder": r.folder, "name": r.name, "note": workspace.appendingPathComponent(r.note).path]) ?? []
		}
		c.id = cardId(work: r)
		return c
	}

	func actions(for r: ThreadRow) -> [WorkAction] { work?.rows.first(where: { $0.note == r.note })?.actions ?? [] }

	// ---- A project's threads fold under its row (0.91.1) ----
	// Kept as the page keeps it: `garrick-fold-<id>` is "1" when the project is open, and a project with no key starts folded. The id is the page's
	// own (`sub-<zone>-<project>`, with `-parked` on the Parked fold's), so the two cards name a fold alike.
	@Published var unfolded: Set<String> = Set(defaults.dictionaryRepresentation().filter { $0.key.hasPrefix("garrick-fold-") && "\($0.value)" == "1" }
		.map { String($0.key.dropFirst("garrick-fold-".count)) })
	func foldId(_ u: ThreadUnit, held: Bool) -> String { threadsFoldId(zone: u.zone, project: u.project, held: held) }
	func isOpen(_ u: ThreadUnit, held: Bool) -> Bool { u.own || unfolded.contains(foldId(u, held: held)) }
	// A fold set, or taken away (nil: the page's default, folded), by its zone and project: for --drive, and for Reset view.
	func setFold(zone: String, project: String, held: Bool, open: Bool?) {
		let id = threadsFoldId(zone: zone, project: project, held: held)
		if open == true { unfolded.insert(id) } else { unfolded.remove(id) }
		if open == nil { defaults.removeObject(forKey: "garrick-fold-" + id) } else { defaults.set(open! ? "1" : "0", forKey: "garrick-fold-" + id) }
	}
	func resetFolds() {
		for id in unfolded { defaults.removeObject(forKey: "garrick-fold-" + id) }
		unfolded = []
	}
	func fold(_ u: ThreadUnit, held: Bool) {
		guard !u.own else { return }
		let id = foldId(u, held: held), now = !unfolded.contains(id)
		if now { unfolded.insert(id) } else { unfolded.remove(id) }
		defaults.set(now ? "1" : "0", forKey: "garrick-fold-" + id)
	}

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
		today = doc["today"] as? String ?? today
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
						                           chipN: chip?["n"] as? Int ?? 0, chipLate: chip?["late"] as? Int ?? 0, chipTip: chip?["tip"] as? String ?? "", late: t["late"] as? Bool == true,
						                           session: t["session"] as? String, paZone: pa?.first, paFile: pa?.count == 2 ? pa![1] : nil,
						                           tags: t["party"] as? [String] ?? [], resume: t["resume"] as? Bool == true, resumed: t["resumed"] as? String, say: t["say"] as? String ?? ""))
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

	// MARK: the hover card (0.91.1)

	// A row opens a card after 150 ms on the pointer, or at once on the keyboard's focus, and closes 220 ms after the pointer leaves both the row and the
	// card (status.py `tOpen`, `tLater`); while one card is open, another row takes over after a dwell of 350 ms, so the pointer can cross rows to reach it.
	let cardOpenDelay = 0.15, cardCloseDelay = 0.22, cardSwapDelay = 0.35
	@Published var cardOpen: String?                      // the id of the row whose card is open
	@Published var offers: [String: [String]] = [:]       // each project's layout switch, as the page's card holds it, read when a row is first drawn or hovered
	var pinned: Set<String> = []                           // --drive: a project whose switch a case set, which the page's card does not overwrite
	var cardShow: DispatchWorkItem?, cardHide: DispatchWorkItem?
	var lastOpenAfter: Double?, lastCloseAfter: Double?       // how long the last card waited to open and to close, as the timers ran (--drive)
	var closing: Bool { cardHide != nil && cardOpen != nil }
	var cardOpened = 0                                    // how often a card opened, for --drive

	func rowHover(_ id: String, _ on: Bool) { on ? enter(id) : leave() }

	func enter(_ id: String) {
		cardShow?.cancel(); cardHide?.cancel()
		if cardOpen == id || hushed == id { return }
		let entered = Date()
		let work = DispatchWorkItem { [weak self] in self?.lastOpenAfter = Date().timeIntervalSince(entered); self?.cardShow = nil; self?.openCard(id) }
		cardShow = work
		DispatchQueue.main.asyncAfter(deadline: .now() + (cardOpen == nil ? cardOpenDelay : cardSwapDelay), execute: work)
	}

	func leave() {
		hushed = nil
		cardShow?.cancel(); cardHide?.cancel()
		let left = Date()
		let work = DispatchWorkItem { [weak self] in self?.lastCloseAfter = Date().timeIntervalSince(left); self?.cardHide = nil; self?.closeCard() }
		cardHide = work
		DispatchQueue.main.asyncAfter(deadline: .now() + cardCloseDelay, execute: work)
	}

	func cardHover(_ on: Bool) { if on { cardShow?.cancel(); cardHide?.cancel(); cardHide = nil } else { leave() } }
	func focused(_ id: String) { cardShow?.cancel(); cardHide?.cancel(); lastOpenAfter = 0; openCard(id) }

	func escape() { if let id = cardOpen { hushed = id; closeCard() } }

	func openCard(_ id: String) {
		cardShow?.cancel(); cardHide?.cancel()
		guard cardOpen != id, !typing || driving else { return }
		cardOpen = id
		cardOpened += 1
	}

	// A card whose row has gone from the document is closed with it.
	func dropGoneCard() { if cardOpen != nil && openInfo() == nil { closeCard() } }

	// The Find box, or any field, has the keys: a card that opens then would take them from the person typing.
	var typing: Bool { NSApp.keyWindow?.firstResponder is NSText }
	var hushed: String?                                   // a card Escape closed stays shut until the pointer has left its row

	func closeCard() { cardShow?.cancel(); cardHide?.cancel(); if cardOpen != nil { cardOpen = nil } }
	func closed(_ id: String) { if cardOpen == id { cardOpen = nil } }

	// The layout switch each project's card offers is the page's (GarrickManageRead): asked once for a project, kept until the page changes it.
	func loadOffers(_ zone: String, _ project: String) {
		let key = zone + "\u{1}" + project
		if pinned.contains(key) { return }
		dialogCenter.offers(zone: zone, project: project) { [weak self] list in
			if self?.pinned.contains(key) == true { return }
			if self?.offers[key] != list { self?.offers[key] = list }
		}
	}
	func offered(_ zone: String, _ project: String) -> [String] { offers[zone + "\u{1}" + project] ?? [] }

	// Park or Wake, for the menu of a row or a project: the label and what the button did.
	func park(_ r: ThreadRow) -> DialogPark? { r.paFile == nil ? nil : DialogPark(label: parked(r) ? "Wake" : "Park", run: { self.flip(r) }) }
	func park(_ u: ThreadUnit) -> DialogPark? { verb(for: u).map { v in DialogPark(label: v == "wake" ? "Wake" : "Park", run: { self.flip(u) }) } }

	func moreItems(_ r: ThreadRow) -> [DialogItem] { r.held ? [] : dialogItems(zone: r.zone, project: r.project, thread: r.own ? "" : r.thread, offers: r.own ? offered(r.zone, r.project) : [], park: park(r)) }
	func moreItems(_ u: ThreadUnit) -> [DialogItem] { dialogItems(zone: u.zone, project: u.project, thread: "", offers: offered(u.zone, u.project), park: park(u)) }

	// The words the page says for how long ago (`ago`), and the lines under a card's name (`state`, `resume`).
	func ago(_ d: Int) -> String { d <= 0 ? "today" : d == 1 ? "yesterday" : "\(d) days ago" }
	func daysSince(_ iso: String?) -> Int? {
		guard let iso, !today.isEmpty else { return nil }
		let f = DateFormatter()
		f.locale = Locale(identifier: "en_US_POSIX"); f.timeZone = TimeZone(identifier: "UTC"); f.dateFormat = "yyyy-MM-dd"
		guard let a = f.date(from: iso), let t = f.date(from: today) else { return nil }
		return Int((t.timeIntervalSince(a) / 86400).rounded())
	}

	func card(_ r: ThreadRow) -> ThreadCardInfo {
		var c = ThreadCardInfo(id: r.id, name: r.thread, kind: "thread", zone: r.zone, project: r.project)
		c.tags = r.tags
		c.parked = parked(r)
		c.held = r.held
		c.park = park(r)
		if r.own { c.layout = dialogLayoutChip(offered(r.zone, r.project)) }          // a project that is its own one thread says what it is, as a project does
		var line: [String] = []
		if r.held { line.append("Parked with its project") } else if let d = r.days { line.append("Touched " + ago(d)) }
		if !c.parked && !r.held {
			if !r.resume { line.append("No resume block") }
			else if let rd = daysSince(r.resumed) { line.append("Resume point dated " + ago(rd)) } else { line.append("Resume point not dated") }
		}
		c.stateLine = line.joined(separator: " \u{00B7} ")
		c.session = r.session
		c.ways = ways?(request(r)) ?? []
		c.items = moreItems(r)
		return c
	}

	// "3 threads", then how many are late and how many have no resume block, as the page's project row says them (parked: neither).
	func threadsSaid(_ u: ThreadUnit, held: Bool) -> String {
		let n = u.rows.count
		return "\(n) thread\(n == 1 ? "" : "s")" + (!held && u.late > 0 ? " \u{00B7} \(u.late) late" : "") + (!held && u.bare > 0 ? " \u{00B7} \(u.bare) without a resume block" : "")
	}

	func cardId(_ u: ThreadUnit, held: Bool) -> String { "project\u{1}" + u.id + (held ? "\u{1}parked" : "") }

	func card(_ u: ThreadUnit, held: Bool) -> ThreadCardInfo {
		var c = ThreadCardInfo(id: cardId(u, held: held), name: u.project, kind: "project", zone: u.zone, project: "")
		var tags: [String] = []
		for r in u.rows { for t in r.tags where !tags.contains(t) { tags.append(t) } }
		c.tags = tags
		c.parked = held
		c.park = park(u)
		c.layout = dialogLayoutChip(offered(u.zone, u.project))
		if let d = u.newest { c.stateLine = "Touched " + ago(d) }
		c.session = u.session
		c.ways = u.hub == nil ? [] : (ways?(request(u)) ?? [])
		c.items = moreItems(u)
		return c
	}

	// A result of Find: the row or the project the document has, else only what the hit says.
	func card(hit h: FindHit) -> ThreadCardInfo {
		if let r = row(for: h) { return card(r) }
		if let u = unit(for: h) {
			var c = card(u, held: false)
			c.id = h.key
			return c
		}
		var c = ThreadCardInfo(id: h.key, name: h.name, kind: h.kind == "p" ? "project" : "thread", zone: h.zone, project: h.kind == "p" ? "" : h.project)
		c.parked = h.state == "parked"
		return c
	}

	// The card that is open, as the model builds it: the row, project or result whose id the open card has.
	func openInfo() -> ThreadCardInfo? {
		guard let id = cardOpen else { return nil }
		if id.hasPrefix("work\u{1}") { return work?.rows.first(where: { cardId(work: $0) == id }).map { card(work: $0) } }
		for z in zones {
			if let r = z.rows.first(where: { $0.id == id }) { return card(r) }
			for held in [false, true] { if let u = units(z, parked: held).first(where: { cardId($0, held: held) == id }) { return card(u, held: held) } }
		}
		return found.first(where: { $0.key == id }).map { card(hit: $0) }
	}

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

// The card a row opens (status.py Panel.card): the name and what it is, its chips, its lines, the ways to open it and what can be done to it. It stays
// open while the pointer is on it. An action closes it as it runs.
struct ThreadCardView: View {
	@ObservedObject var m: ThreadsModel
	var info: ThreadCardInfo
	var body: some View {
		VStack(alignment: .leading, spacing: 8) {
			Text(info.name).font(.headline).lineLimit(2)
			Text([info.kind, info.zone, info.project].filter { !$0.isEmpty }.joined(separator: " \u{00B7} ")).font(.caption).foregroundColor(.secondary)
			HStack(spacing: 6) {
				ForEach(info.tags, id: \.self) { t in
					Text(t).font(.caption).padding(.horizontal, 7).padding(.vertical, 1).overlay(Capsule().stroke(Color.secondary.opacity(0.5)))
				}
				if info.held { chip("Parked") }
				else if let p = info.park { Button(action: { m.closeCard(); p.run() }) { chip(info.parked ? "Parked" : "Active") }.buttonStyle(.plain).help(p.label).accessibilityLabel(p.label) }
				if let l = info.layout { chip(l) }
			}
			if !info.stateLine.isEmpty { Text(info.stateLine).font(.caption).foregroundColor(.secondary) }
			if let s = info.session {
				HStack(spacing: 5) {
					Circle().fill(s == "working" ? Color.blue : Color.green).frame(width: 7, height: 7)
					Text("Session open in cmux, " + s).font(.caption).foregroundColor(.secondary)
				}
			}
			if !info.ways.isEmpty {
				Divider()
				VStack(alignment: .leading, spacing: 2) {
					ForEach(info.ways) { w in
						Button(action: { m.closeCard(); w.run() }) { WayLabel(way: w) }.buttonStyle(.plain)
					}
				}
			}
			if !info.items.isEmpty {
				Divider()
				VStack(alignment: .leading, spacing: 2) {
					ForEach(info.items) { i in
						if i.dividerBefore && i.id != info.items.first?.id { Divider() }
						Button(i.label) { m.closeCard(); i.run() }.buttonStyle(.plain).foregroundColor(i.id == "delete" ? .red : .primary)
					}
				}
			}
		}
		.padding(12).frame(width: 300, alignment: .leading)
		.onHover { m.cardHover($0) }
		.accessibilityElement(children: .contain)
		.accessibilityLabel("Details of " + info.name)
	}

	func chip(_ text: String) -> some View {
		Text(text).font(.caption.weight(.semibold)).padding(.horizontal, 8).padding(.vertical, 1).background(Capsule().fill(Color.secondary.opacity(0.16)))
	}
}

// A row opens its card on hover (150 ms), and from the keyboard on Space or Return; Escape closes it and it stays shut until the pointer has left. It never
// opens while a field has the keys. The card is a popover that the app shows and closes itself (`.applicationDefined`), never SwiftUI's `.popover`, which is
// transient: AppKit closes a transient popover on the first press outside it, and a press in the row's own Resume, chip or More must act on that press.
struct ThreadCardOpens: ViewModifier {
	@ObservedObject var m: ThreadsModel
	var id: String
	var info: () -> ThreadCardInfo
	var prepare: () -> Void = {}
	func body(content: Content) -> some View {
		let base = content
			.onHover { on in if on { prepare() }; m.rowHover(id, on) }
			.background(ThreadCardAnchor(open: m.cardOpen == id, close: { m.closed(id) }, card: { ThreadCardView(m: m, info: info()) }))
		if #available(macOS 14, *) {
			base.focusable(interactions: .activate)
				.onKeyPress(keys: [.space, .return]) { _ in prepare(); m.focused(id); return .handled }
				.onKeyPress(.escape) { if m.cardOpen == nil { return .ignored }; m.escape(); return .handled }
		} else {
			base
		}
	}
}

// The card's popover, anchored on the row's own box. It never takes the keys (the Find box keeps them) and it takes no press that is not on it.
struct ThreadCardAnchor<Card: View>: NSViewRepresentable {
	var open: Bool
	var close: () -> Void
	var card: () -> Card

	final class Anchor: NSView {
		var popover: NSPopover?
		var host: NSHostingController<Card>?
		override var isFlipped: Bool { false }
		override func hitTest(_ point: NSPoint) -> NSView? { nil }          // a box to anchor on, never a target
	}

	final class Coordinator: NSObject, NSPopoverDelegate {
		var close: () -> Void = {}
		func popoverDidClose(_ notification: Notification) { close() }
	}

	func makeCoordinator() -> Coordinator { Coordinator() }
	func makeNSView(context: Context) -> Anchor { Anchor() }

	func updateNSView(_ view: Anchor, context: Context) {
		context.coordinator.close = close
		if open {
			if let host = view.host { host.rootView = card() }
			if view.popover?.isShown == true { return }
			let host = NSHostingController(rootView: card())
			if #available(macOS 13, *) { host.sizingOptions = [.preferredContentSize] }
			let popover = NSPopover()
			popover.behavior = .applicationDefined
			popover.contentViewController = host
			popover.delegate = context.coordinator
			view.host = host
			view.popover = popover
			if view.window != nil { popover.show(relativeTo: view.bounds, of: view, preferredEdge: .minY) }
		} else if let popover = view.popover {
			view.popover = nil
			view.host = nil
			popover.delegate = nil
			popover.close()
		}
	}

	static func dismantleNSView(_ view: Anchor, coordinator: Coordinator) {
		view.popover?.delegate = nil
		view.popover?.close()
		view.popover = nil
	}
}

extension View {
	func threadCard(_ m: ThreadsModel, id: String, prepare: @escaping () -> Void = {}, _ info: @escaping () -> ThreadCardInfo) -> some View {
		modifier(ThreadCardOpens(m: m, id: id, info: info, prepare: prepare))
	}
}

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
			if !m.parked(row), row.chipN > 0, let w = m.work {
				TodoChip(m: w, n: row.chipN, late: row.chipLate, tip: row.chipTip, actions: m.actions(for: row), scope: "thread-" + row.id.replacingOccurrences(of: "\u{1}", with: "/"))
			}
			Text(row.days.map { "\($0)d" } ?? "\u{2014}").font(.caption).foregroundColor(.secondary).frame(width: 42, alignment: .trailing)
			WaysButton(title: "Resume", ways: m.ways?(m.request(row)) ?? [], main: { m.resume(row) }).controlSize(.small)
				.accessibilityLabel("Resume " + row.thread).reportFrame("threads-resume-" + row.thread)
			if !row.held {
				DialogMenu(items: m.moreItems(row), appeared: { if row.own { m.loadOffers(row.zone, row.project) } }).reportFrame("threads-more-" + row.thread)
			}      // AppDialogs.swift: Park or Wake, rename and the rest
		}
		.padding(.vertical, 3).padding(.leading, indent ? 22 : 0)
		.threadCard(m, id: row.id, prepare: { if row.own { m.loadOffers(row.zone, row.project) } }) { m.card(row) }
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
			let open = m.isOpen(unit, held: held)
			HStack(spacing: 8) {
				// The chevron and the name fold or open the threads; Resume and More do not.
				Button(action: { m.fold(unit, held: held) }) {
					HStack(spacing: 6) {
						Image(systemName: "chevron.right").font(.caption.weight(.semibold)).rotationEffect(.degrees(open ? 90 : 0)).frame(width: 10)
						Circle().fill(unit.session == "working" ? Color.blue : unit.session == nil ? Color.clear : Color.green).frame(width: 7, height: 7)
						Text(unit.project).fontWeight(.semibold)
						Text(m.threadsSaid(unit, held: held)).font(.caption).foregroundColor(.secondary)
					}.contentShape(Rectangle())
				}
				.buttonStyle(.plain)
				.help(open ? "Fold its threads" : "Show its \(unit.rows.count) thread\(unit.rows.count == 1 ? "" : "s")")
				.accessibilityLabel((open ? "Fold" : "Show") + " the threads of " + unit.project)
				.accessibilityIdentifier("threads-fold-" + m.foldId(unit, held: held))
				.reportFrame("threads-fold-" + m.foldId(unit, held: held))
				Spacer()
				DialogMenu(items: m.moreItems(unit), appeared: { m.loadOffers(unit.zone, unit.project) }).reportFrame("threads-more-" + unit.project)      // AppDialogs.swift
			}.padding(.top, 4)
			.threadCard(m, id: m.cardId(unit, held: held), prepare: { m.loadOffers(unit.zone, unit.project) }) { m.card(unit, held: held) }
			if open { ForEach(unit.rows) { r in ThreadLineView(m: m, row: r, under: unit.project, indent: true) } }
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
						.threadCard(m, id: h.key, prepare: { if h.kind == "p" { m.loadOffers(h.zone, h.name) } }) { m.card(hit: h) }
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
