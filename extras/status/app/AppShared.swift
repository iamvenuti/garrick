// The one owner of what the app's surfaces share: Find (its query, its results and its selection), the launch preferences
// (which launchers a card offers and the default), the card counts and an action's feedback, with the zone Explore shows.
// Every surface reads from here: the page and the Explore view through the bridge, the menu, the panel, the menu bar icon,
// the native Todo tab and the native Overview lists in the app itself. Where each value is written stays where it was: the
// launch preferences in the workspace's settings, through the page's Settings; the zone in the app's defaults; an action's
// reply through act(). What is in flight stays AppActions.swift's: feedback reads it and keeps no copy.
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import AppKit
import Foundation
import WebKit

enum SharedPart: String, CaseIterable { case find, launch, counts, feedback, place }

// One project or thread Find looks through, as the page's find-data lists it: names only, never a note's body.
struct FindItem {
	let kind: String        // "p" for a project, "t" for a thread
	let zone: String
	let project: String     // a thread's project; a project's own name for a project
	let name: String
	let state: String       // "live", "parked" or "done", as the build said
	let own: [String]       // the words of its name and its spoken form
	let all: [String]       // and of its project's name, spoken form and its zone
}

struct FindHit: Equatable {
	let key: String
	let kind: String
	let zone: String
	let project: String
	let name: String
	let state: String
}

struct SharedLaunch: Equatable {
	var launchers: [String] = []   // the launchers switched on and installed here, in the order a card offers them
	var def = "note"               // what clicking a thread opens: "note" or one of the launchers
	var note = true                // whether the note itself is offered
	var resume: String?            // Settings' *Resume in* (0.99.0): "claude", "codex" or "cmux", where one is on and installed
	var open: String?              // Settings' *Open with*: "note" or "finder", where one is on
	var on: [String: Bool] = [:]   // every choice Settings keeps, the note and the preview included, where the app has them
}

struct SharedCount: Equatable { let head: String; let n: Int }

struct SharedCounts: Equatable {
	var inbox = 0                  // items waiting in the inboxes
	var waiting = 0                // sessions stopped on a question or an approval, from the last minute
	var context: [SharedCount] = []  // each group's open questions, the Knowledge wiki's last
	var knowledge = 0              // the Knowledge wiki's open questions, which context holds as its last group
	var asked = false              // whether the page said anything of questions at all: it did not, the Context row is not offered
	var trouble = false            // the red dot
	var live: [String: Int] = [:]  // live projects, by zone
}

struct SharedFeedback: Equatable {
	var seq = 0
	var ok: Bool? = nil            // nil: a plain message, not the reply to an action
	var sentence = ""
	var detail = ""
	var verb = ""
}

func sharedFold(_ s: String) -> String {
	let t = s.replacingOccurrences(of: "&", with: " and ").decomposedStringWithCanonicalMapping.lowercased()
	let drop = Set("'\u{2018}\u{2019}`".unicodeScalars)
	return String(String.UnicodeScalarView(t.unicodeScalars.filter { !($0.value >= 0x300 && $0.value <= 0x36F) && !drop.contains($0) }))
}

func sharedWords(_ s: String) -> [String] {
	sharedFold(s).split(whereSeparator: { !($0.isLetter || $0.isNumber) }).map(String.init)
}

func sharedKey(_ zone: String, _ project: String, _ thread: String) -> String { zone + "\n" + project + "\n" + thread }

final class SharedState {
	private(set) var query = ""
	private(set) var queryFrom = ""                // the surface that typed it: only that surface clears it
	private(set) var selection: String? = nil
	private(set) var hits: [FindHit] = []
	private(set) var items: [FindItem]? = nil      // what the page said it looks through; nil until it has said so
	private(set) var feedback = SharedFeedback()
	private var launchCache = SharedLaunch()
	private var countsCache = SharedCounts()
	private var placeCache = ""
	var watchers: [(id: String, parts: Set<SharedPart>, fn: () -> Void)] = []
	var send: (Set<SharedPart>) -> Void = { _ in }  // the app's: the page and the Explore view hear a change over the bridge

	// A surface that draws Find, launch choices, counts or feedback asks to be told when one changes.
	func watch(_ id: String, _ parts: Set<SharedPart>, _ fn: @escaping () -> Void) {
		watchers.removeAll { $0.id == id }
		watchers.append((id, parts, fn))
	}

	func changed(_ parts: Set<SharedPart>) {
		for w in watchers where !w.parts.isDisjoint(with: parts) { w.fn() }
		send(parts)
	}

	// ---- Find ----
	// The page's rule, once: every word typed is the start of a word of the name, its spoken form, its project's or its zone's,
	// a name before a project's or a zone's; live before parked before finished; then by name.
	func setItems(_ data: [String: Any]) {
		let raw = data["items"] as? [[String: Any]] ?? []
		items = raw.map { it in
			let kind = it["k"] as? String ?? "t", name = it["n"] as? String ?? ""
			let project = kind == "p" ? name : it["p"] as? String ?? ""
			let own = sharedWords([name, it["sp"] as? String ?? ""].joined(separator: " "))
			let more = sharedWords([kind == "p" ? "" : project, it["psp"] as? String ?? "", it["z"] as? String ?? ""].joined(separator: " "))
			return FindItem(kind: kind, zone: it["z"] as? String ?? "", project: project, name: name, state: it["s"] as? String ?? "live", own: own, all: own + more)
		}
		compute()
		changed([.find])
	}

	private func compute() {
		let qs = sharedWords(query)
		guard let items, !qs.isEmpty else { hits = []; return }
		func has(_ ws: [String], _ q: String) -> Bool { ws.contains { $0.hasPrefix(q) } }
		let rank = ["live": 0, "parked": 1, "done": 2]
		var out: [(FindHit, Int)] = []
		for it in items where qs.allSatisfy({ has(it.all, $0) }) {
			let own = qs.allSatisfy { has(it.own, $0) } ? 0 : 1
			let key = it.kind == "p" ? sharedKey(it.zone, it.name, "") : sharedKey(it.zone, it.project, it.name)
			out.append((FindHit(key: key, kind: it.kind, zone: it.zone, project: it.project, name: it.name, state: it.state), own))
		}
		out.sort { a, b in
			let x = rank[a.0.state] ?? 0, y = rank[b.0.state] ?? 0
			if x != y { return x < y }
			if a.1 != b.1 { return a.1 < b.1 }
			for (l, r) in [(a.0.name, b.0.name), (a.0.project, b.0.project), (a.0.zone, b.0.zone)] {
				let fl = sharedFold(l), fr = sharedFold(r)
				if fl != fr { return fl < fr }
			}
			return false
		}
		hits = out.map { $0.0 }
		if let s = selection, !hits.contains(where: { $0.key == s }) { selection = nil }
	}

	func setQuery(_ text: String, from surface: String) {
		guard text != query else { return }
		query = text
		queryFrom = text.isEmpty ? "" : surface
		if text.isEmpty { selection = nil }
		compute()
		changed([.find])
	}

	// A surface that did not start the Find leaves it where it is.
	func clear(from surface: String) {
		guard !query.isEmpty, queryFrom == surface else { return }
		setQuery("", from: surface)
	}

	func select(_ key: String?) {
		let now = key.flatMap { k in hits.contains { $0.key == k } ? k : nil }
		guard now != selection else { return }
		selection = now
		changed([.find])
	}

	// What the menu and the panel ask of a row: nil when Find cannot say (the page has not told it what it looks through, or
	// nothing is typed), and the surface keeps its own reading of the words.
	func answers(_ text: String) -> Bool {
		items != nil && !sharedWords(query).isEmpty && query.trimmingCharacters(in: .whitespacesAndNewlines) == text.trimmingCharacters(in: .whitespacesAndNewlines)
	}

	func matches(zone: String, project: String, thread: String?) -> Bool {
		if let thread { return hits.contains { $0.kind == "t" && $0.zone == zone && $0.project == project && $0.name == thread } }
		return hits.contains { $0.zone == zone && (($0.kind == "p" && $0.name == project) || ($0.kind == "t" && $0.project == project && $0.name == project)) }
	}

	// ---- Feedback ----
	func say(_ sentence: String, detail: String = "", ok: Bool? = nil, verb: String = "") {
		feedback = SharedFeedback(seq: feedback.seq + 1, ok: ok, sentence: sentence, detail: detail, verb: verb)
		changed([.feedback])
	}

	// ---- What the app's own state says, read once ----
	func refresh(launch: SharedLaunch, counts: SharedCounts, place: String) {
		var parts = Set<SharedPart>()
		if launch != launchCache { launchCache = launch; parts.insert(.launch) }
		if counts != countsCache { countsCache = counts; parts.insert(.counts) }
		if place != placeCache { placeCache = place; parts.insert(.place) }
		if !parts.isEmpty { changed(parts) }
	}

	// Read from the app's own state each time asked, so a surface never holds a stale one; `refresh` only finds what changed.
	var launch: SharedLaunch { read?.launch() ?? launchCache }
	var counts: SharedCounts { read?.counts() ?? countsCache }
	var place: String { read?.place() ?? placeCache }
	var read: (launch: () -> SharedLaunch, counts: () -> SharedCounts, place: () -> String)?
}

let sharedState = SharedState()

// Settings' two choices (0.99.0): what *Resume* and *Open* run, from what is saved and the ways offered here. A choice that is not offered, or none, takes the
// first that is: Claude, Codex, cmux, the order *Process the Inbox* asks them in; then the note, Finder. Nil where nothing of its kind is offered.
let resumeKeys = ["claude", "codex", "cmux"], openKeys = ["note", "finder"]
func openingWays(resumeIn: String?, openWith: String?, offered: [String]) -> (resume: String?, open: String?) {
	func pick(_ chosen: String?, _ keys: [String]) -> String? {
		let on = keys.filter(offered.contains)
		return chosen.flatMap { on.contains($0) ? $0 : nil } ?? on.first
	}
	return (pick(resumeIn, resumeKeys), pick(openWith, openKeys))
}

// What one saved default says of the two, where nothing else does (the helper's document of before 0.99.0): as view_launchers.carried.
func carriedWays(_ def: String?) -> (resumeIn: String?, openWith: String?) {
	(def.flatMap { resumeKeys.contains($0) ? $0 : nil }, def.flatMap { openKeys.contains($0) ? $0 : nil })
}

extension StatusApp {
	// The launch choices the page said, as the app keeps them (menuState): which launchers a card offers, the default and the note.
	func readLaunch() -> SharedLaunch {
		var l = SharedLaunch()
		l.launchers = menuState?["launchers"] as? [String] ?? []
		l.def = menuState?["def"] as? String ?? "note"
		l.note = menuState?["note"] as? Bool != false
		(l.resume, l.open) = openingWays(resumeIn: menuState?["resumeIn"] as? String, openWith: menuState?["openWith"] as? String,
		                                 offered: l.launchers + (l.note ? ["note"] : []))
		let kept = defaults.data(forKey: kWays).flatMap { (try? JSONSerialization.jsonObject(with: $0)) as? [String: Any] }
		if let on = settingsLaunch().on ?? kept {          // Settings' word first (0.97.0, P7b)
			for (k, v) in on { if let b = v as? Bool { l.on[k] = b } }
		}
		return l
	}

	func readCounts() -> SharedCounts {
		var c = SharedCounts()
		let data = menuState?["data"] as? [String: Any]
		c.inbox = ((data?["intake"] as? [String: Any])?["c"] as? Int) ?? 0
		c.waiting = waitingRows.count
		c.trouble = data?["trouble"] as? Bool == true
		c.asked = questionGroups() != nil
		c.context = (questionGroups() ?? []).map { SharedCount(head: $0.0, n: $0.1) }     // each group's, the Knowledge wiki's last
		c.knowledge = (((data?["questions"] as? [String: Any])?["k"]) as? Int) ?? 0
		for z in data?["zones"] as? [[String: Any]] ?? [] {
			if let name = z["z"] as? String { c.live[name] = (z["p"] as? [[String: Any]])?.count ?? 0 }
		}
		return c
	}

	func readPlace() -> String { menuState?["place"] as? String ?? "" }

	// Called wherever the app's own state may have changed: what the page said, the helper's menu, the minute's watch.
	func sharedRefresh() {
		sharedState.refresh(launch: readLaunch(), counts: readCounts(), place: readPlace())
	}

	// What a change redraws in the app itself: the icon's number and the panel; the menu is filled as it opens.
	func sharedRedraw() {
		if statusItem != nil { showStatusItem() }
		edgePanel?.refresh()
	}

	func sharedLaunchJSON(_ l: SharedLaunch) -> [String: Any] {
		["launchers": l.launchers, "def": l.def, "note": l.note, "on": l.on]
	}

	// The whole state as the page and the Explore view hold it. `inFlight` is AppActions.swift's count, read where it is kept.
	func sharedJSON() -> [String: Any] {
		let s = sharedState, f = s.feedback, c = s.counts
		return [
			"find": ["q": s.query, "sel": s.selection ?? NSNull(), "n": s.hits.count, "keys": s.hits.map { $0.key }, "from": s.queryFrom] as [String: Any],
			"launch": sharedLaunchJSON(s.launch),
			"counts": ["inbox": c.inbox, "waiting": c.waiting, "context": c.context.map { ["h": $0.head, "n": $0.n] as [String: Any] },
			           "knowledge": c.knowledge, "asked": c.asked, "trouble": c.trouble, "live": c.live] as [String: Any],
			"feedback": ["seq": f.seq, "ok": f.ok.map { $0 as Any } ?? NSNull(), "sentence": f.sentence, "detail": f.detail, "verb": f.verb,
			             "inFlight": workActions.summary()["open"] as? Int ?? 0] as [String: Any],
			"place": s.place,
		]
	}

	func sharedText() -> String {
		(try? JSONSerialization.data(withJSONObject: sharedJSON())).flatMap { String(data: $0, encoding: .utf8) } ?? "{}"
	}

	// Told to the Explore views when a part changes (the page that drew them too went in 0.97.0, P7b).
	func pushShared(_ parts: Set<SharedPart>) {
		guard !checking || driving else { return }
		let names = parts.map { "\"" + $0.rawValue + "\"" }.sorted().joined(separator: ",")
		let call = "window.GarrickSharedSet&&window.GarrickSharedSet(\(sharedText()),[\(names)])"
		exploreViews.forEach { $0.web.evaluateJavaScript(call) }
	}

	// What the Explore view tells the owner: the zone the graph shows. Nothing here writes the workspace. What Find looks through and
	// what is typed in it came from the page alone, which went in 0.97.0 (P7b); the drive's `shared` op still sets them for the cases.
	func sharedMessage(_ m: [String: Any], from surface: String) {
		if let z = m["place"] as? String, !z.isEmpty { setPlace(z, from: surface) }
		if m["ready"] as? Bool == true { pushShared(Set(SharedPart.allCases)) }
	}

	// The zone Explore shows: kept in the app's defaults, where the menu already reads it, and told to the page, which keeps its own
	// copy for the Threads card and the Waiting card.
	func setPlace(_ zone: String, from surface: String) {
		defaults.set(zone, forKey: kPlace)
		if var m = menuState { m["place"] = zone; menuState = m }
		sharedRefresh()
		// Waiting on you now shows the zone in view (the page's W7 rule): its rows are drawn again from the document held, at once, not when the
		// next document comes (0.97.0). Read only: nothing is asked of the helper.
		if let needs = nativeTodo?.nativeWork.needs, needs.helper != nil { needs.compose(); needs.redraw() }
		if surface == "page" { exploreViews.forEach { $0.show(zone: zone) } }
	}

	// The lines the cases and the snapshot read: the owner's whole state, one fact a line.
	func sharedSnapshot() -> [String] {
		let s = sharedState, c = s.counts, l = s.launch, f = s.feedback
		var out = ["shared:"]
		out.append("  find: \(s.query.isEmpty ? "(none)" : s.query) | \(s.hits.count) results | selection \(s.selection.map { $0.replacingOccurrences(of: "\n", with: " / ") } ?? "none")")
		for h in s.hits { out.append("    hit: \(h.kind) \(h.state) \(h.zone) / \(h.project) / \(h.name)") }
		out.append("  launch: \(l.launchers.joined(separator: ", ")) | default \(l.def) | note \(l.note ? "on" : "off")")
		out.append("  opening: resume in \(l.resume ?? "none") | open with \(l.open ?? "none")")
		out.append("  counts: inbox \(c.inbox), waiting \(c.waiting), context \(c.context.map { "\($0.head) \($0.n)" }.joined(separator: " · ")), knowledge \(c.knowledge), trouble \(c.trouble ? "yes" : "no")")
		out.append("  place: \(s.place)")
		out.append("  feedback: \(f.seq) | \(f.ok.map { $0 ? "ok" : "failed" } ?? "message") | \(f.sentence)")
		return out
	}

	// The drive ops of this file; a case sends them in the scratch app only. True when the op was this file's.
	func driveShared(_ op: String, _ command: [String: Any], _ id: Any) -> Bool {
		switch op {
		case "shared":
			var said: [String: Any] = sharedJSON()
			said["id"] = id
			said["lines"] = sharedSnapshot()
			driveSay(said)
		case "sharedfind":
			// Find started in a surface: "page", "menu" or "panel" (what the field there would send).
			let from = command["from"] as? String ?? "menu", text = command["text"] as? String ?? ""
			switch from {
			case "menu": if let box = menuField { box.field.stringValue = text; box.changed(text) } else { sharedState.setQuery(text, from: "menu") }
			case "panel": sharedState.setQuery(text, from: "panel")
			default: sharedState.setQuery(text, from: from)
			}
			driveSay(["id": id, "ok": true])
		case "sharedfeed":
			// A Find the page has not said: what it looks through, as its find-data would say.
			if let data = command["data"] as? [String: Any] { sharedState.setItems(data) }
			driveSay(["id": id, "ok": true])
		case "sharedlines":
			// What each native surface would draw of Find, the counts and the launch choices.
			var said: [String: Any] = ["id": id]
			let model = PanelModel()
			fillPanel(model)
			said["panel"] = ["filter": model.filter, "rows": model.zones.reduce(0) { $0 + $1.rows.count },
			                 "inbox": model.inbox?.title ?? NSNull(), "context": model.questions?.title ?? NSNull(), "trouble": model.trouble]
			let menu = NSMenu()
			fill(menu)
			let inboxItem = menu.items.first(where: { $0.identifier?.rawValue == "inbox" }), contextItem = menu.items.first(where: { $0.identifier?.rawValue == "questions" })
			said["menu"] = ["field": menuField?.field.stringValue ?? "", "rows": menu.items.filter { $0.view is RowView }.count,
			                "inbox": inboxItem.map { $0.attributedTitle?.string ?? $0.title } ?? "", "context": contextItem?.title ?? ""]
			said["icon"] = ["waiting": statusItem?.button?.title ?? "", "tip": statusItem?.button?.toolTip ?? ""]
			driveSay(said)
		case "exploreopen":
			openExplore(nil)
			driveSay(["id": id, "ok": exploreView != nil])
		case "exploreclose":                     // as its close button does
			exploreView?.window.close()
			driveSay(["id": id, "ok": true])
		case "explorestate":
			var said = exploreView?.state() ?? ["open": false]
			said["id"] = id
			said["followed"] = exploreViews.flatMap { $0.followed }          // the window's and the Overview card's (N4)
			said["cardLoads"] = exploreCard?.loads ?? 0
			if command["bridge"] as? Bool == true { said["bridge"] = exploreView?.log ?? [] }
			if command["clear"] as? Bool == true { exploreView?.log = [] }
			driveSay(said)
		case "sharedwaiting":
			waitingRows = command["rows"] as? [[String: Any]] ?? []        // what the minute's watch would have found
			sharedRefresh()
			driveSay(["id": id, "ok": true])
		case "explorejs":
			guard let view = exploreView else { driveSay(["id": id, "error": "no Explore view"]); return true }
			view.web.evaluateJavaScript(command["code"] as? String ?? "null") { result, error in
				let said: Any = (result.flatMap { JSONSerialization.isValidJSONObject([$0]) ? $0 : "\($0)" }) ?? NSNull()
				self.driveSay(["id": id, "result": said, "error": error.map { "\($0)" } ?? NSNull()])
			}
		default:
			return false
		}
		return true
	}
}
