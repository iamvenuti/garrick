// Settings, drawn by the app (0.93.0, S3): the helper's `settings` document (view_settings.py), the eight sections in a window of their own that
// ⌘, and the Garrick menu open. A control saves through the same verb the page's dialog sends, by the one owner of what is in flight
// (AppActions.swift) to page_action.py; nothing here writes a file. What only the app owns (the menu bar item, its style, open at login, the
// shortcuts, the Ask box's close keys, dictation) is the app's own and stays in AppPreferences.swift's `setting`.
// The page's own dialog is hidden while this window draws Settings (status.py: `appsettings`), and is the page's again whenever it does not
// (no readable document, a helper that is gone), and for a page opened in a browser.
// The views are in AppSettingsViews.swift; the drive's commands in AppDriveSettings.swift.
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import AppKit
import SwiftUI
import WebKit

typealias SetJSON = [String: Any]

// The sections, in the order the page lists them: the name the page's heading carries, and the section id the page's links name.
let settingsSections: [(id: String, name: String, page: String)] = [
	("launchers", "Opening work", "launcher-settings"), ("ask", "Ask", "ask-settings"), ("notify", "Notifications", "notify-settings"),
	("memory", "Older pages", "memory-settings"), ("walls", "Walls", "walls-settings"), ("remote", "Remote access", "remote-settings"),
	("look", "Look", "look-settings"), ("about", "About", "about-settings")]

let settingsWidthLeast: CGFloat = 640
let launchKeys = ["note", "preview", "finder", "cmux", "codex", "claude"]

// MARK: the model

final class SettingsModel: ObservableObject {
	@Published var doc: SetJSON = [:]
	@Published var readable = false
	@Published var section = "launchers"
	@Published var reach: String?                     // whether cmux lets the app in (AppNotice.swift): "ok", a row of cmuxSays, or nil where nobody can tell
	@Published var appv: SetJSON = [:]               // what the app keeps for itself (StatusApp.appState())
	@Published var said: [String: String] = [:]      // the last line a reply left for a part: "role", "guard", "remote", "release", "ask"
	@Published var bad: Set<String> = []             // the parts whose line is a refusal
	@Published var detail: [String: String] = [:]    // the tool's own words behind a part's line, with folders and commits: for its "?", never the line
	@Published var rolePanel = false
	@Published var pick = "solo"
	@Published var pickName = ""
	@Published var pickServer = ""
	@Published var roleError = ""
	@Published var folds: Set<String> = []            // the folds that are open
	@Published var code = ""                          // remote access: the sign-in code on show
	@Published var zoneAsked: [String: [String: Bool]] = [:]          // remote access: Read and Write of a zone as the last request asked for them, until the helper says how they are
	@Published var zonePending: SetJSON?             // remote access: a walled zone's notice, waiting for its yes
	@Published var release: SetJSON?                  // the answer to Check for updates
	var overview: OverviewModel?                      // the Overview's, for About's row that brings the Start here card back (#959)
	// The graph follows the zone you read: the app's own setting (0.95.0, P2), no key while on. The page is not asked.
	@Published var follows: Bool = defaults.object(forKey: kGraphFollows) as? Bool ?? true {
		didSet {
			if follows { defaults.removeObject(forKey: kGraphFollows) } else { defaults.set(false, forKey: kGraphFollows) }
		}
	}
	var resets = 0                                    // --drive: Reset view pressed
	@Published var installed: [String] = []
	@Published var why: [String: String] = [:]
	@Published var showList = false
	@Published var remoteUrl: String?                 // remote access: the address as typed; nil until typed, so the saved one shows
	@Published var adapter: String?                   // remote access: the choice as picked; nil until picked, so the saved one shows
	@Published var report: SetJSON?                   // About: the report of an update that held, waits, stopped or finished, as the page draws it
	@Published var remotePick = ""
	@Published var typing = false
	@Published var powerPending: (grant: String, key: String)?          // Remote access: a switch ticked and not turned on yet: its warning is read first
	@Published var goTo: String?                      // the row a link leads to, until the window has brought it into view
	@Published var asking = false                     // About: Check for updates or Update now is waiting for its answer

	// What is in flight: one request at a time leaves for page_action.py, so two saves never read and write the same file together; the next waits for the reply.
	struct Flight { var request: SetJSON; var back: SetJSON? }
	var flying: Flight?
	var waiting: [Flight] = []
	var flyStart = Date()
	var hold = false                                  // --drive: a request stays in flight until the case answers it
	var late: SetJSON?                                // a document that came while a save was in flight: read when it settles
	var sent: [SetJSON] = []                          // --drive: what the controls sent
	var handed: [String] = []                         // --drive: what was handed to the assistant
	var opened: [String] = []                         // --drive: what was opened in the browser
	var send: (SetJSON) -> Void = { _ in }
	var idle: () -> Void = {}                         // the queue is empty after a refusal left saves waiting: the document is asked for again (L9)
	var rereadAtIdle = false
	var look: (() -> Void)?              // asks for the document again
	// The connection whose *End its sessions* waits for its yes (#1083). While it does, the document is asked for again at once and every few seconds, so
	// that the number is the one of now: the helper does not watch the sessions. The timer ends with the question.
	@Published var ending = "" {
		didSet {
			guard ending != oldValue else { return }
			endingTimer?.invalidate()
			endingTimer = nil
			if ending.isEmpty { return }
			look?()
			let t = Timer(timeInterval: 4, repeats: true) { [weak self] _ in self?.look?() }
			RunLoop.main.add(t, forMode: .common)
			endingTimer = t
		}
	}
	private var endingTimer: Timer?
	var appSet: (SetJSON) -> Void = { _ in }
	var hand: (String) -> Void = { _ in }
	var openPage: (String) -> Void = { _ in }
	var openFile: (String) -> Void = { _ in }         // a file of the workspace, by its path from the workspace's folder (Older pages' Full list)
	var resetView: () -> Void = {}
	var refresh: () -> Void = {}
	var recorder: (Bool) -> Void = { _ in }

	// MARK: reading the document

	func dict(_ key: String) -> SetJSON { doc[key] as? SetJSON ?? [:] }
	func part(_ key: String, _ sub: String) -> SetJSON { dict(key)[sub] as? SetJSON ?? [:] }
	func bool(_ p: [String], _ fallback: Bool = false) -> Bool { (value(p) as? Bool) ?? fallback }
	func int(_ p: [String], _ fallback: Int = 0) -> Int { (value(p) as? NSNumber)?.intValue ?? fallback }
	func str(_ p: [String], _ fallback: String = "") -> String { (value(p) as? String) ?? fallback }

	func value(_ p: [String]) -> Any? {
		var at: Any? = doc
		for k in p { at = (at as? SetJSON)?[k] }
		return at
	}

	func put(_ p: [String], _ v: Any) {
		func set(_ d: SetJSON, _ rest: ArraySlice<String>) -> SetJSON {
			var out = d
			guard let k = rest.first else { return out }
			out[k] = rest.count == 1 ? v : set(d[k] as? SetJSON ?? [:], rest.dropFirst())
			return out
		}
		doc = set(doc, p[...])
	}

	// A change is made in the document at once and sent; a refusal puts it back (replied).
	func save(_ request: SetJSON, _ edit: () -> Void) {
		let back = doc
		edit()
		enqueue(request, back: back)
	}

	static let serial = ["settings", "channel-answers", "read-guard", "connected-service", "machine-role", "remote"]

	var busy: Bool { flying != nil || !waiting.isEmpty }

	// A request that writes leaves when nothing else is in flight; otherwise it waits. A whole-section request replaces the newest one waiting for the same section.
	func enqueue(_ request: SetJSON, back: SetJSON? = nil) {
		let verb = request["verb"] as? String ?? ""
		guard SettingsModel.serial.contains(verb), request["action"] as? String != "waiting" else { send(request); return }
		unstick()
		let f = Flight(request: request, back: back)
		if flying == nil && waiting.isEmpty { return fly(f) }
		// Only the newest waiting change that touches the same value gives way: one put in the place of an older one would be sent before a change that came first.
		if let key = section(request), let i = waiting.lastIndex(where: { section($0.request) == key || touches($0.request, request) }), section(waiting[i].request) == key {
			waiting[i] = Flight(request: request, back: waiting[i].back)
		} else { waiting.append(f) }
	}

	func section(_ r: SetJSON) -> String? {
		guard r["verb"] as? String == "settings" else { return nil }
		if let c = r["change"] as? SetJSON { return "change:" + leaves(c).sorted().joined(separator: "|") }     // the newest change of the same row, no other
		let keys = r.keys.filter { $0 != "verb" }.sorted()
		return keys == ["channels"] ? nil : keys.joined(separator: "|")
	}

	func touches(_ a: SetJSON, _ b: SetJSON) -> Bool {
		guard let x = a["change"] as? SetJSON, let y = b["change"] as? SetJSON else { return false }
		return !Set(leaves(x)).isDisjoint(with: leaves(y))
	}

	func leaves(_ d: SetJSON, _ at: String = "") -> [String] {
		if at.hasPrefix("memory.kinds."), d["never"] != nil { return [at + "archived"] }          // Never archive and its months are one value (#1072)
		return d.flatMap { k, v in (v as? SetJSON).map { $0.isEmpty ? [at + k] : leaves($0, at + k + ".") } ?? [at + k] }
	}

	// MARK: one row at a time (#1072)

	// Whether the helper saves one row alone. One that does not (a workspace older than this app) gets a whole section, as its own app sent it.
	var rowwise: Bool { bool(["values", "row"]) }

	static func nested(_ p: [String], _ v: Any) -> SetJSON {
		var out: Any = v
		for k in p.reversed() { out = [k: out] as SetJSON }
		return out as? SetJSON ?? [:]
	}

	static func merge(_ a: SetJSON, _ b: SetJSON) -> SetJSON {
		var out = a
		for (k, v) in b { if let x = v as? SetJSON, let y = out[k] as? SetJSON { out[k] = merge(y, x) } else { out[k] = v } }
		return out
	}

	// The change of these places in the settings file, and what the document then holds; `whole` is the request an older helper takes.
	func saveRow(_ rows: [([String], Any)], whole: () -> SetJSON, _ edit: () -> Void) {
		let back = doc
		edit()
		for (p, v) in rows { mark(p, v) }
		let change = rows.reduce(SetJSON()) { SettingsModel.merge($0, SettingsModel.nested($1.0, $1.1)) }
		enqueue(rowwise ? ["verb": "settings", "change": change] : whole(), back: back)
	}

	// What the document says of a value, once it changed here: the helper says it again with its next document.
	func mark(_ p: [String], _ v: Any) {
		let key = p.joined(separator: ".")
		guard var all = value(["values", "of"]) as? SetJSON, var one = all[key] as? SetJSON else { return }
		let gone = v is NSNull
		one["stored"] = !gone
		one["value"] = gone ? one["default"] ?? NSNull() : v
		one["differs"] = !gone && !SettingsModel.same(v, one["default"])
		all[key] = one
		put(["values", "of"], all)
	}

	static func same(_ a: Any?, _ b: Any?) -> Bool {
		if a == nil || a is NSNull { return b == nil || b is NSNull }
		guard let x = a as? NSObject, let y = b as? NSObject else { return false }
		return x.isEqual(y)
	}

	// Whether the file holds a value of its own here, and not Garrick's default. An older helper does not say, and then nothing is said.
	func differs(_ key: String) -> Bool { bool(["values", "of", key, "differs"]) }

	// Whether Garrick's default lets it do or spend more than the value a person has: no button offers that way back (#1072). What costs or reaches more is chosen
	// at the row itself, by its name.
	func wider(_ key: String) -> Bool {
		guard differs(key) else { return false }
		let now = value(["values", "of", key, "value"]), then = defaultOf(key)
		func rank(_ x: Any?, _ order: [String]) -> Int { order.firstIndex(of: x as? String ?? "") ?? -1 }
		func less(_ order: [String]) -> Bool { rank(now, order) < rank(then, order) }
		switch key {
		case "ask", "usage-counts": return then as? Bool == true
		case "tidy": return less(["ask", "auto"])
		case "memory.reach": return less(["working", "dormant"])
		default:
			guard key.hasPrefix("channels.") else { return false }
			if key.hasSuffix(".autonomy") { return less(["read", "act", "full"]) }
			if key.hasSuffix(".tier") { return less(["haiku", "sonnet", "opus"]) }
			return key.hasSuffix(".effort") && less(["low", "medium", "high"])
		}
	}
	func defaultOf(_ key: String) -> Any? { value(["values", "of", key, "default"]) }

	// Where the document keeps a value of the settings file.
	static func place(_ key: [String]) -> [String] {
		switch key[0] {
		case "memory", "notifications", "channels": return [key[0], "settings"] + key.dropFirst()
		case "release-notice": return ["release", "notice_on"]
		case "release-notice-every": return ["release", "notice_every"]
		case "usage-counts", "graph-place", "desk-agent", "open-with": return [key[0].replacingOccurrences(of: "-", with: "_")]
		default: return key
		}
	}

	// *Put back the default*: the value leaves the file, so that a later default of Garrick's reaches it too. Only what differs is touched.
	func putBack(_ keys: [[String]]) {
		let mine = keys.filter { differs($0.joined(separator: ".")) }
		guard rowwise, !mine.isEmpty else { return }
		if mine.contains(where: { $0[0] == "launchers" }) { put(["launchers"], launchMap) }        // a list of names is no place for one
		saveRow(mine.map { ($0, NSNull()) }, whole: { [:] }) {
			for k in mine { put(SettingsModel.place(k), defaultOf(k.joined(separator: ".")) ?? NSNull()) }
		}
	}

	// What stands under *More choices* in each section, by the name a person reads, with its values: what the closed fold says of them.
	static func inMore(_ section: String) -> [(name: String, keys: [String])] {
		switch section {
		case "launchers": return [("Apps in the menus", ["note", "preview", "finder", "cmux", "codex", "claude"].map { "launchers." + $0 }),
		                          ("Assistant in a new cmux tab", ["desk-agent"]), ("Suggest related notes", ["memory.related"])]
		case "notify": return [("Morning summary", ["notifications.morning"])]
		case "memory": return [("Months", ["meetings", "newsletters", "reports"].flatMap { ["memory.kinds.\($0).dormant", "memory.kinds.\($0).archived"] }),
		                       ("What keeps a page working", ["thread", "project", "todo", "pinned"].map { "memory.pins." + $0 }), ("Bringing a page back", ["memory.wake"]),
		                       ("Searching dormant pages", ["memory.reach"]), ("Pages in the morning summary", ["memory.nightly.on", "memory.nightly.min"])]
		case "look": return [("The graph", ["graph-place"]), ("Graph colours", graphKinds.map { "graph." + $0.0 })]
		case "about": return [("Count which cards I open", ["usage-counts"])]
		default: return []
		}
	}

	// Where a row is that a link names: its section, and the folds it stands in. A link to a row in a closed fold opens the fold.
	static let folded: [String: (section: String, folds: [String])] = {
		var out: [String: (section: String, folds: [String])] = [:]
		func add(_ section: String, _ folds: [String], _ rows: [String]) { for r in rows { out[r] = (section, folds) } }
		add("launchers", ["more-launchers"], ["note", "preview", "finder", "cmux", "codex", "claude"].map { "launch-" + $0 } + ["desk-agent", "menu-style", "menu-finder", "m-related"])
		add("launchers", [], ["resume-in", "open-with", "cmux-reach", "menu-show", "menu-login", "menu-hotkey", "dock-number"])
		add("ask", ["more-ask"], ["menu-askclose", "menu-dictation", "menu-dictkey"])
		add("ask", [], ["menu-ask", "menu-askkey", "ch-ask-answers", "ch-ask-autonomy", "ch-telegram-answers", "ch-telegram-autonomy"])
		add("notify", ["more-notify"], ["n-morning"])
		add("notify", [], ["nt-needs-you", "nt-finished", "nt-todo-summary", "nt-context-summary", "nt-job-failed", "nt-phone", "nt-quiet"])
		add("memory", ["more-memory"], ["thread", "project", "todo", "pinned"].map { "mem-pin-" + $0 } + ["m-wake", "m-reach", "m-night"]
		    + ["meetings", "newsletters", "reports"].flatMap { k in ["dormant", "archived", "never"].map { "mem-\(k)-\($0)" } })
		add("memory", [], ["mem-old", "mem-review", "m-tidy"])
		add("walls", [], ["rg-on", "rg-ask"])
		add("remote", ["more-remote"], ["remote-adapter", "remote-url"])
		add("remote", [], ["remote-pill"])
		add("look", ["more-look"], ["graph-place", "graph-follow", "reset-view"])
		add("look", ["more-look", "graph-colours"], graphKinds.map { "graph-" + $0.0 })
		add("about", ["more-about"], ["usage-on", "start-back", "update-kept"])
		add("about", [], ["rel-on", "nt-release", "machine-role", "band", "restart"])
		return out
	}()

	// A sentence of a tool's without its paths and commands, which stay in the report a person copies.
	static func plain(_ text: String) -> String {
		var s = text
		for (find, with) in [(#"\s*Run `[^`]*`[^.]*\."#, ""), (#"`[^`]*`"#, "a command"), (#"(?<![\w:/])(?:~|\.{0,2})/[^\s,;:()]*[^\s,;:().]"#, "a folder on this Mac"),
		                     (#"\b(?:System|Wikis|Zones)/[^\s,;:()]*[^\s,;:().]"#, "a file of Garrick's")] {
			s = s.replacingOccurrences(of: find, with: with, options: .regularExpression)
		}
		return s.trimmingCharacters(in: .whitespaces)
	}

	// Exactly the string given goes on the clipboard. Under --drive it goes on a pasteboard of the scratch app's own, never the person's, and what that one then holds
	// is what a case reads.
	func copyOut(_ text: String) -> Bool {
		let board = driving ? NSPasteboard(name: NSPasteboard.Name("local.garrick.status.scratch.copy")) : NSPasteboard.general
		board.clearContents()
		guard board.setString(text, forType: .string) else { return false }
		if driving { handed.append("copy:" + (board.string(forType: .string) ?? "")) }
		return true
	}

	func fly(_ f: Flight) {
		flying = f
		flyStart = Date()
		send(f.request)
		if driving && !hold && !CommandLine.arguments.contains("--worklive") { settle(f.request, ok: true) }
	}

	// The section of the window a request belongs to: a refusal drops what waits behind it for the same section and nothing else (N2).
	func windowSection(_ r: SetJSON) -> String {
		switch r["verb"] as? String ?? "" {
		case "settings":
			let keys = Set((r["change"] as? SetJSON ?? r).keys)
			if !keys.isDisjoint(with: ["launchers", "default", "open-with", "desk-agent"]) { return "launchers" }
			if !keys.isDisjoint(with: ["ask", "channels"]) { return "ask" }
			if keys.contains("notifications") { return "notify" }
			if keys.contains("memory") || keys.contains("tidy") { return "memory" }
			if !keys.isDisjoint(with: ["release-notice", "release-notice-every", "usage-counts"]) { return "about" }
			return "look"
		case "channel-answers": return r["away"] == nil ? "ask" : "notify"
		case "read-guard", "connected-service": return "walls"
		case "remote": return "remote"
		case "machine-role": return "about"
		default: return r["verb"] as? String ?? ""
		}
	}

	// The reply to the request in flight: the next one leaves; a refusal puts the document back as it was before that change and drops what waited behind it
	// for the same section. The count of those dropped is the answer, so the line can say the changes after it were not sent.
	@discardableResult
	func settle(_ request: SetJSON, ok: Bool) -> Int {
		guard let f = flying, NSDictionary(dictionary: f.request).isEqual(to: request) else { return 0 }
		flying = nil
		var dropped = 0
		if !ok {
			if let back = f.back { doc = back }
			let mine = windowSection(f.request)
			let before = waiting.count
			waiting.removeAll { windowSection($0.request) == mine }
			dropped = before - waiting.count
			if !waiting.isEmpty { rereadAtIdle = true }        // `back` is the whole document from before the refused change: the saves still to go would show their old values
		}
		if !waiting.isEmpty { fly(waiting.removeFirst()) }
		else {
			if let l = late { late = nil; doc = l }
			if rereadAtIdle { rereadAtIdle = false; idle() }
		}
		forgetZones()
		return dropped
	}

	func abandon() { flying = nil; waiting = []; late = nil; rereadAtIdle = false; zoneAsked = [:] }

	// What was asked of the zones goes once no request about one is on its way: the helper's own word, which came with the reply, holds again.
	func forgetZones() {
		let left = ([flying].compactMap { $0 } + waiting).contains { $0.request["action"] as? String == "zone" }
		if !left && !zoneAsked.isEmpty { zoneAsked = [:] }
	}

	func setZone(_ grant: String, _ zone: String, read: Bool, write: Bool, acknowledged: Bool) {
		zoneAsked[grant + "/" + zone] = ["read": read, "write": write]
		remote("zone", ["grant": grant, "zone": zone, "read": read, "write": write, "acknowledged": acknowledged])
	}

	// A request with no reply after longer than the slowest commit the helper allows (five minutes) is given up: the next waiting one leaves, or the latest document is shown.
	static let flightLimit: TimeInterval = 330

	func unstick() {
		guard flying != nil, Date().timeIntervalSince(flyStart) > SettingsModel.flightLimit else { return }
		flying = nil
		if !waiting.isEmpty { fly(waiting.removeFirst()) }
		else if let l = late { late = nil; doc = l }
		forgetZones()
	}

	// MARK: Opening work

	func launchOn(_ k: String) -> Bool {
		switch doc["launchers"] {
		case let d as SetJSON: return (d[k] as? Bool) != false
		case let l as [String]: return l.contains(k)
		default: return true
		}
	}

	func launchDefault() -> String {
		let d = str(["default"], "note")
		return d == "claude-new" ? "claude" : d == "codex-new" ? "codex" : d
	}

	// *Resume in* and *Open with* (0.99.0). `resume_in` and `open_with` are the document's, read from the file by view_launchers.carried; a helper of before
	// 0.99.0 sends neither, and the one saved default says them. What is shown is what the rows run: a choice that cannot run here gives way (openingWays).
	var savedResume: String? { (doc["resume_in"] as? String) ?? (doc["resume_in"] == nil ? carriedWays(launchDefault()).resumeIn : nil) }
	var savedOpen: String? { (doc["open_with"] as? String) ?? (doc["open_with"] == nil ? carriedWays(launchDefault()).openWith : nil) }
	func offered(_ map: [String: Bool]) -> [String] { launchKeys.filter { $0 != "preview" && map[$0] != false && unavailable($0) == nil } }
	var launchMap: [String: Bool] { Dictionary(uniqueKeysWithValues: launchKeys.map { ($0, launchOn($0)) }) }
	func opening() -> (resume: String?, open: String?) { openingWays(resumeIn: savedResume, openWith: savedOpen, offered: offered(launchMap)) }

	// The request of every change here: the ways on the cards, the default an older Garrick and the menu bar read, and *Open with* beside it.
	// A helper of before 0.99.0 has no `open_with` in its document and refuses a request that names one: it gets the one default, and the document keeps its shape.
	var keepsBoth: Bool { doc["open_with"] != nil }

	func launchRequest(_ on: [String: Bool], _ def: String, _ open: String) -> SetJSON {
		var out: SetJSON = ["verb": "settings", "launchers": launchKeys.filter { on[$0] != false }, "default": def]
		if keepsBoth { out["open-with"] = open }
		return out
	}

	// Only what changed leaves (#1072): the ways ticked or unticked, and one of the two choices where it moves. An older helper gets the whole section.
	func saveLaunch(_ map: [String: Bool], resume: String?, open: String, _ rows: [([String], Any)]) {
		// The one default: the app *Resume in* names; with none chosen it stays what shows the material, as it was before there were two choices.
		let def = resume ?? open
		saveRow(rows, whole: { launchRequest(map, def, open) }) {
			let both = keepsBoth
			put(["launchers"], map)
			if !rowwise || rows.contains(where: { $0.0 == ["default"] }) { put(["default"], def) }
			if both { put(["open_with"], open); put(["resume_in"], resume ?? NSNull()) }
		}
	}

	// A way ticked or unticked. One that is what *Resume* or *Open* runs gives its place to the next one that is on, and the section says so.
	func setLaunch(_ k: String, _ on: Bool) {
		var map = launchMap
		let was = opening()
		map[k] = on
		let now = openingWays(resumeIn: savedResume, openWith: savedOpen, offered: offered(map))
		var line: String?
		if !on && was.resume == k { line = now.resume.map { "Resume now opens \(launchName($0))." } ?? "Resume has no app to open in now." }
		if !on && was.open == k { line = now.open.map { $0 == "finder" ? "Open now shows the folder in Finder." : "Open now opens the note." } ?? "Open has nothing to show now." }
		said["launch"] = line
		// The saved choices stay as they are: what is not ticked gives way when a row is opened (openingWays), and comes back with its tick. An older
		// helper refuses a default that is off, so the one that took its place is sent with the section.
		if rowwise { return saveLaunch(map, resume: savedResume, open: savedOpen ?? now.open ?? "note", [(["launchers", k], on)]) }
		let resume = savedResume.flatMap { map[$0] != false ? $0 : now.resume }
		let open = savedOpen.flatMap { $0 == "note" || map[$0] != false ? $0 : nil } ?? now.open ?? "note"
		saveLaunch(map, resume: resume, open: open, [])
	}

	// A choice in one of the two menus. One that is not ticked is ticked with it: no row sends a person to another row first (decision 10 of #1072).
	func setResume(_ k: String) {
		said["launch"] = nil
		var map = launchMap, rows: [([String], Any)] = [(["default"], k)]
		if map[k] == false { map[k] = true; rows.append((["launchers", k], true)) }
		saveLaunch(map, resume: k, open: opening().open ?? "note", rows)
	}

	func setOpen(_ k: String) {
		let resume = savedResume.flatMap { launchOn($0) ? $0 : nil }
		said["launch"] = nil
		// The one default of an older helper already says where *Resume* goes: this choice has no place there, and saving it would change nothing.
		if !keepsBoth && resume != nil {
			if k != opening().open { said["launch"] = "Open with was not changed: your Garrick files are older than this app. Update Garrick, then choose again." }
			return
		}
		var map = launchMap, rows: [([String], Any)] = [(["open-with"], k)]
		if map[k] == false { map[k] = true; rows.append((["launchers", k], true)) }
		saveLaunch(map, resume: rowwise ? savedResume : resume, open: k, rows)
	}

	// The apps a menu lists: the ticked ones that are here; with none ticked, every one that is here.
	func listed(_ keys: [String]) -> [String] {
		let here = keys.filter { unavailable($0) == nil }
		let on = here.filter { launchOn($0) }
		return on.isEmpty ? here : on
	}

	// Why *Resume* opens something else than the app chosen, or "".
	func gaveWay() -> String {
		guard let chosen = savedResume, let now = opening().resume, now != chosen else { return "" }
		let name = launchName(chosen), says = unavailable(chosen) == nil ? "is not ticked" : "cannot open here"
		return "\(name) \(says), so Resume opens \(launchName(now))."
	}

	func launchName(_ k: String) -> String { ["claude": "Claude", "codex": "Codex"][k] ?? k }

	func setDesk(_ agent: String) { saveRow([(["desk-agent"], agent)], whole: { ["verb": "settings", "desk-agent": agent] }) { put(["desk_agent"], agent) } }

	// The reason an app cannot be switched on here, or nil. The note and Finder always work; Preview opens no app.
	func unavailable(_ k: String) -> String? {
		guard ["cmux", "codex", "claude"].contains(k) else { return nil }
		if installed.contains(k) { return nil }
		return why[k] ?? "Not installed on this computer"
	}

	// MARK: what the app keeps (AppPreferences.swift)

	func appBool(_ k: String) -> Bool { appv[k] as? Bool ?? false }
	func appStr(_ k: String) -> String { appv[k] as? String ?? "" }
	func appSaid(_ k: String) -> String { (appv["said"] as? [String: String])?[k] ?? "" }
	func has(_ k: String) -> Bool { appv[k] != nil }
	func tell(_ request: SetJSON) { appSet(request) }
	func spec(_ x: SetJSON?) -> Any { if let x { return x }; return NSNull() }

	func setAsk(_ on: Bool) {
		saveRow([(["ask"], on)], whole: { ["verb": "settings", "ask": on] }) { appv["ask"] = on }
	}

	// MARK: Ask and Telegram

	func channel(_ c: String, _ key: String) -> String { str(["channels", "settings", c, key]) }

	func answers(_ c: String) -> String {
		let tier = channel(c, "tier"), effort = channel(c, "effort")
		switch (tier, effort) {
		case ("haiku", "low"): return "faster"
		case ("sonnet", "medium"): return "balanced"
		case ("opus", "high"): return "fuller"
		default: return "custom"
		}
	}

	func setAnswers(_ c: String, _ a: String) {
		let pair: [String: (String, String)] = ["faster": ("haiku", "low"), "balanced": ("sonnet", "medium"), "fuller": ("opus", "high")]
		save(["verb": "channel-answers", "channel": c, "answers": a]) {
			if let p = pair[a] { put(["channels", "settings", c, "tier"], p.0); put(["channels", "settings", c, "effort"], p.1) }
		}
	}

	func setAutonomy(_ c: String, _ v: String) {
		saveRow([(["channels", c, "autonomy"], v)], whole: { ["verb": "settings", "channels": [c: ["autonomy": v]]] }) { put(["channels", "settings", c, "autonomy"], v) }
	}

	// MARK: Notifications

	func notify(_ e: String) -> Bool { bool(["notifications", "settings", "tell", e], true) }

	func notifyRequest() -> SetJSON {
		var tell: [String: Bool] = [:]
		for pair in (value(["notifications", "tell"]) as? [[Any]] ?? []) { if let e = pair.first as? String { tell[e] = notify(e) } }
		let quiet: SetJSON = ["on": bool(["notifications", "settings", "quiet", "on"]), "from": str(["notifications", "settings", "quiet", "from"], "22:00"),
		                      "to": str(["notifications", "settings", "quiet", "to"], "07:00")]
		var out: SetJSON = ["tell": tell, "after": max(0, min(240, int(["notifications", "settings", "after"]))), "quiet": quiet]
		if value(["notifications", "settings", "morning"]) != nil {
			let m = str(["notifications", "settings", "morning"])
			out["morning"] = m == "all" || m == "each" ? m : "each"
		}
		return out
	}

	func saveNotify(_ rows: [([String], Any)], _ edit: () -> Void) {
		saveRow(rows.map { (["notifications"] + $0.0, $0.1) }, whole: { ["verb": "settings", "notifications": notifyRequest()] }, edit)
	}

	func setNotify(_ events: [String], _ on: Bool) {
		saveNotify(events.map { (["tell", $0], on) }) { for e in events { put(["notifications", "settings", "tell", e], on) } }
	}
	func setAfter(_ n: Int) { let v = max(0, min(240, n)); saveNotify([(["after"], v)]) { put(["notifications", "settings", "after"], v) } }
	// The phone choice (#966) has a verb of its own: only the app may send it, and the other notices' request leaves it as it is saved.
	func setPhone(_ on: Bool) {
		save(["verb": "channel-answers", "channel": "telegram", "away": on]) { put(["notifications", "settings", "phone"], on) }
	}
	func setQuiet(_ on: Bool) { saveNotify([(["quiet", "on"], on)]) { put(["notifications", "settings", "quiet", "on"], on) } }
	func setQuietTime(_ key: String, _ text: String) {
		let t = text.trimmingCharacters(in: .whitespaces)
		let ok = t.range(of: #"^([01]\d|2[0-3]):([0-5]\d)$"#, options: .regularExpression) != nil
		guard ok else { said["notify"] = "Quiet hours are times such as 22:00."; bad.insert("notify"); objectWillChange.send(); return }
		said["notify"] = nil; bad.remove("notify")
		saveNotify([(["quiet", key], t)]) { put(["notifications", "settings", "quiet", key], t) }
	}
	func setMorning(_ v: String) { saveNotify([(["morning"], v)]) { put(["notifications", "settings", "morning"], v) } }

	// MARK: Older pages

	func memoryRequest() -> SetJSON {
		let cfg = part("memory", "settings")
		var wikis: [String: Bool] = [:], pins: [String: Bool] = [:], kinds: [String: Any] = [:]
		for (w, v) in cfg["wikis"] as? [String: Any] ?? [:] { wikis[w] = (v as? Bool) != false }
		for (p, v) in cfg["pins"] as? [String: Any] ?? [:] { pins[p] = (v as? Bool) != false }
		for (name, raw) in cfg["kinds"] as? [String: Any] ?? [:] {
			guard let k = raw as? SetJSON else { continue }
			let dormant = max(1, min(240, (k["dormant"] as? NSNumber)?.intValue ?? 6))
			let archived: Any = (k["archived"] as? NSNumber).map { max(dormant, min(240, $0.intValue)) } ?? NSNull()
			kinds[name] = ["wiki": k["wiki"] as? String ?? "", "types": k["types"] as? [String] ?? [], "domains": k["domains"] as? [String] ?? [],
			               "dormant": dormant, "archived": archived] as SetJSON
		}
		let nightly = cfg["nightly"] as? SetJSON ?? [:]
		var out: SetJSON = ["wikis": wikis, "kinds": kinds, "pins": pins, "wake": (cfg["wake"] as? Bool) != false,
		        "reach": (cfg["reach"] as? String) == "working" ? "working" : "dormant",
		        "nightly": ["on": (nightly["on"] as? Bool) != false, "min": max(1, min(1000, (nightly["min"] as? NSNumber)?.intValue ?? 10))] as SetJSON]
		// The related-notes switch is sent only when the helper's document carries it: an older helper refuses a memory setting it does not know.
		if cfg["related"] != nil { out["related"] = relatedNotesOn }
		return out
	}

	// On by default; a value that is not true shows off, as the helper reads it.
	// An older helper's document has no such key and refuses it: the row is drawn off its switch and nothing is sent.
	// A settings file the helper cannot read has no such key either, and says so: it is off, and nothing is sent.
	var relatedUnreadable: Bool { (value(["memory", "unreadable"]) as? Bool) == true }
	var relatedKnown: Bool { !relatedUnreadable && part("memory", "settings")["related"] != nil }
	var relatedNotesOn: Bool { relatedUnreadable ? false : part("memory", "settings")["related"].map { ($0 as? Bool) == true } ?? true }

	func saveMemory(_ rows: [([String], Any)], _ edit: () -> Void) {
		saveRow(rows.map { (["memory"] + $0.0, $0.1) }, whole: { ["verb": "settings", "memory": memoryRequest()] }, edit)
	}

	func setWikis(_ names: [String], _ on: Bool) {
		saveMemory(names.map { (["wikis", $0], on) }) { for w in names { put(["memory", "settings", "wikis", w], on) } }
	}

	// The months of a kind. Archived is never before dormant: a dormant later than it takes it along, and an earlier archived stops at dormant.
	func setMonths(_ kind: String, _ key: String, _ given: Int) {
		let at = ["memory", "settings", "kinds", kind]
		let dormant = int(at + ["dormant"], 6), archived = (value(at + ["archived"]) as? NSNumber)?.intValue
		let n = max(key == "archived" ? dormant : 1, min(240, given))
		var rows: [([String], Any)] = [(["kinds", kind, key], n)]
		if key == "dormant", let a = archived, a < n { rows.append((["kinds", kind, "archived"], n)) }
		saveMemory(rows) { for r in rows { put(["memory", "settings"] + r.0, r.1) } }
	}

	func setNever(_ kind: String, _ never: Bool) {
		let at = ["memory", "settings", "kinds", kind]
		let n = max(int(at + ["dormant"], 6), 12)
		saveMemory([(["kinds", kind, never ? "never" : "archived"], never ? true : n)]) {
			put(at + ["archived"], never ? NSNull() : n)
			let key = "memory.kinds.\(kind).archived"
			if value(["values", "of", key]) != nil { put(["values", "of", key, "differs"], never || !SettingsModel.same(n, defaultOf(key))) }
		}
	}

	func setPin(_ p: String, _ on: Bool) { saveMemory([(["pins", p], on)]) { put(["memory", "settings", "pins", p], on) } }
	func setTidy(_ on: Bool) {
		let v = on ? "auto" : "ask"
		saveRow([(["tidy"], v)], whole: { ["verb": "settings", "tidy": v] }) { put(["tidy"], v) }
	}
	func setWake(_ on: Bool) { saveMemory([(["wake"], on)]) { put(["memory", "settings", "wake"], on) } }
	func setRelated(_ on: Bool) { guard relatedKnown else { return }; saveMemory([(["related"], on)]) { put(["memory", "settings", "related"], on) } }
	func setReach(_ on: Bool) { saveMemory([(["reach"], on ? "dormant" : "working")]) { put(["memory", "settings", "reach"], on ? "dormant" : "working") } }
	func setNightly(_ on: Bool) { saveMemory([(["nightly", "on"], on)]) { put(["memory", "settings", "nightly", "on"], on) } }
	func setNightlyMin(_ given: Int) {
		let n = max(1, min(1000, given))
		saveMemory([(["nightly", "min"], n)]) { put(["memory", "settings", "nightly", "min"], n) }
	}

	// MARK: Walls

	func setGuard(_ key: String, _ v: String) {
		var out: SetJSON = ["verb": "read-guard"]
		out[key] = v
		save(out) { put(["read_guard", "state", key == "mode" ? "mode" : "cross"], v) }
	}

	// The answer about one service (#1070): it leaves the question and goes to the list of answers, where it can be changed.
	func answerService(_ name: String, _ choice: String) {
		save(["verb": "connected-service", "service": name, "choice": choice]) {
			let waiting = value(["read_guard", "state", "waiting"]) as? [SetJSON] ?? []
			put(["read_guard", "state", "waiting"], waiting.filter { $0["name"] as? String != name })
			var list = value(["read_guard", "state", "answered"]) as? [SetJSON] ?? []
			if let i = list.firstIndex(where: { $0["name"] as? String == name }) { list[i]["checked"] = choice == "check" }
			else { list.append(["name": name, "checked": choice == "check"]) }
			put(["read_guard", "state", "answered"], list)
		}
	}

	// MARK: Remote access

	func remote(_ action: String, _ extra: SetJSON = [:]) {
		var out: SetJSON = ["verb": "remote", "action": action]
		for (k, v) in extra { out[k] = v }
		enqueue(out, back: nil)
	}

	// MARK: Look

	func zoneStyle(_ zone: String, _ key: String) -> String { str(["zones", zone, key]) }

	func zonesRequest() -> SetJSON {
		var out: SetJSON = [:]
		for z in zoneNames() {
			var s: [String: String] = [:]
			let c = zoneStyle(z, "color"), i = zoneStyle(z, "icon")
			if !c.isEmpty { s["color"] = c }
			if !i.isEmpty { s["icon"] = i }
			out[z] = s
		}
		return out
	}

	func zoneNames() -> [String] {
		var names = Set((dict("walls")["flags"] as? SetJSON ?? [:]).keys)
		for z in (dict("zones")).keys { names.insert(z) }
		return names.sorted()
	}

	func setZone(_ zone: String, _ key: String, _ v: String) {
		var styles = dict("zones")
		var s = styles[zone] as? [String: String] ?? [:]
		if v.isEmpty { s[key] = nil } else { s[key] = v }
		styles[zone] = s
		saveRow([(["zones", zone, key], v.isEmpty ? NSNull() : v)], whole: { ["verb": "settings", "zones": zonesRequest()] }) { doc["zones"] = styles }
	}

	func graphRequest() -> SetJSON {
		var out: SetJSON = [:]
		for (k, v) in dict("graph") { if let c = v as? String, !c.isEmpty { out[k] = c } }
		return out
	}

	func setGraph(_ kind: String, _ v: String) {
		var g = dict("graph")
		if v.isEmpty { g[kind] = nil } else { g[kind] = v }
		saveRow([(["graph", kind], v.isEmpty ? NSNull() : v)], whole: { ["verb": "settings", "graph": graphRequest()] }) { doc["graph"] = g }
	}

	func resetGraph() {
		let kinds = dict("graph").keys.sorted()
		guard !kinds.isEmpty else { return }
		saveRow(kinds.map { (["graph", $0], NSNull()) }, whole: { ["verb": "settings", "graph": [String: Any]()] }) { doc["graph"] = [String: Any]() }
	}

	func setPlace(_ v: String) { saveRow([(["graph-place"], v)], whole: { ["verb": "settings", "graph-place": v] }) { put(["graph_place"], v) } }

	// MARK: About

	func setRelease(on: Bool? = nil, every: Int? = nil) {
		let nowOn = on ?? bool(["release", "notice_on"])
		let nowEvery = (every ?? int(["release", "notice_every"], 1)) == 7 ? 7 : 1
		saveRow(on != nil ? [(["release-notice"], nowOn)] : [(["release-notice-every"], nowEvery)],
		        whole: { ["verb": "settings", "release-notice": nowOn, "release-notice-every": nowEvery] }) {
			put(["release", "notice_on"], nowOn)
			put(["release", "notice_every"], nowEvery)
		}
	}

	func setUsage(_ on: Bool) { saveRow([(["usage-counts"], on)], whole: { ["verb": "settings", "usage-counts": on] }) { put(["usage_counts"], on) } }

	func openRolePanel() {
		let m = dict("machine")
		pick = (m["role"] as? String).flatMap { ["solo", "server", "roaming"].contains($0) ? $0 : nil } ?? "solo"
		pickName = m["name"] as? String ?? ""
		pickServer = m["server"] as? String ?? ""
		roleError = ""
		rolePanel = true
	}

	func changeRole() {
		let name = pickName.trimmingCharacters(in: .whitespaces), server = pickServer.trimmingCharacters(in: .whitespaces)
		if pick == "roaming" && server.isEmpty { roleError = "A laptop copy needs the name of the home server."; return }
		var out: SetJSON = ["verb": "machine-role", "role": pick]
		if pick != "solo" && !name.isEmpty { out["name"] = name }
		if pick == "roaming" { out["server"] = server }
		rolePanel = false
		said["role"] = nil; bad.remove("role")
		enqueue(out, back: nil)
	}

	func checkRelease() {
		release = nil; report = nil; asking = true
		said["release"] = "Asking GitHub\u{2026}"; bad.remove("release")
		send(["verb": "release-check"])
	}

	// The time the answer was asked, as the page says it after the line: " Asked at 09:41." (empty where the reply has none).
	static func askedAt(_ r: SetJSON) -> String {
		guard let text = r["asked"] as? String, !text.isEmpty else { return "" }
		let plain = ISO8601DateFormatter(), fine = ISO8601DateFormatter()
		fine.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
		// A time with no offset is the computer's own time, as the page's Date reads it.
		let naive = DateFormatter()
		naive.locale = Locale(identifier: "en_US_POSIX"); naive.dateFormat = "yyyy-MM-dd'T'HH:mm:ss"
		guard let d = fine.date(from: text) ?? plain.date(from: text) ?? naive.date(from: String(text.prefix(19))) else { return "" }
		let f = DateFormatter()
		f.dateStyle = .none; f.timeStyle = .short
		return " Asked at " + f.string(from: d) + "."
	}

	// Update now, with the answer to the files that have changes not committed ("commit" or "rest"), or none.
	func update(held answer: String? = nil) {
		var out: SetJSON = ["verb": "release-update"]
		if let answer { out["held"] = answer }
		release = nil; report = nil; asking = true
		said["release"] = "Updating\u{2026} this takes a minute."; bad.remove("release")
		send(out)
	}

	func updateBand() {
		asking = true
		said["band"] = "Updating the band\u{2026} This downloads Garrick again and takes a minute."; bad.remove("band"); detail["band"] = nil
		send(["verb": "band-update"])
	}

	// The button beside "The guard hooks are from an older Garrick" in the update's report (#955). The request names no folder.
	func refreshHooks() {
		asking = true
		said["hooks"] = "Updating the hooks\u{2026} This downloads Garrick again and takes a minute."; bad.remove("hooks")
		send(["verb": "hooks-refresh"])
	}

	// What an update left for the person to do, as its report lists it: the line, and the button the app draws beside it.
	static func needs(_ r: SetJSON?) -> [(say: String, act: String)] {
		(r?["needs"] as? [SetJSON] ?? []).map { ($0["say"] as? String ?? "", $0["act"] as? String ?? "") }
	}

	// MARK: replies

	// A reply to a request a control sent. A refusal puts the document back and says the one sentence that is the line a person sees.
	func replied(_ request: SetJSON, _ reply: SetJSON) {
		let verb = request["verb"] as? String ?? ""
		let ok = reply["ok"] as? Bool == true
		let plain = (reply["plain"] as? SetJSON)?["band"] as? String
		let line = ok ? (reply["say"] as? String ?? "") : (plain ?? reply["say"] as? String ?? "That did not work.")
		if verb == "release-check" || verb == "release-update" || verb == "band-update" || verb == "hooks-refresh" { asking = false }
		func tellPart(_ part: String) { said[part] = line; if ok { bad.remove(part) } else { bad.insert(part) } }
		switch verb {
		case "machine-role": tellPart("role")
		case "band-update":
			tellPart("band")
			detail["band"] = reply[ok ? "detail" : "say"] as? String
		case "hooks-refresh":
			tellPart("hooks")
			if ok, var r = report {                    // done: its line leaves the report, and what was done is with the other steps, in the copied report
				r["needs"] = (r["needs"] as? [SetJSON] ?? []).filter { $0["act"] as? String != "hooks-refresh" }
				r["then"] = (r["then"] as? [String] ?? []) + [reply["detail"] as? String ?? line]
				report = r; said["hooks"] = nil
			}
		case "read-guard", "connected-service": tellPart("guard")
		case "release-check":
			if ok, let r = reply["release"] as? SetJSON {
				release = r; report = nil
				said["release"] = (r["line"] as? String ?? "") + SettingsModel.askedAt(r); bad.remove("release")
			} else { tellPart("release") }
		case "release-update":
			if ok, let r = reply["release"] as? SetJSON {
				// An update's own report says its line itself, once; any other answer is the line under Check for updates.
				report = r["was"] != nil ? r : nil
				release = nil; said["release"] = report == nil ? r["line"] as? String ?? "" : ""; bad.remove("release")
				said["hooks"] = nil; bad.remove("hooks")
			} else { report = nil; tellPart("release") }
		case "remote":
			if request["action"] as? String == "waiting" { break }
			tellPart("remote")
			if ok, request["action"] as? String == "pair", let c = reply["code"] as? String {
				code = c
				// The code works once, for five minutes: it goes off the window as it does off the page.
				DispatchQueue.main.asyncAfter(deadline: .now() + 300) { [weak self] in if self?.code == c { self?.code = "" } }
			}
			if ok, request["action"] as? String == "zone" { zonePending = nil }
			if !ok, request["action"] as? String == "zone" { zonePending = nil }
		case "settings", "channel-answers":
			if !ok { said["save"] = line; bad.insert("save") } else { said["save"] = nil; bad.remove("save") }
		default: break
		}
		if let view = reply["remote_view"] as? SetJSON { doc["remote"] = view }
		if SettingsModel.serial.contains(verb) {
			let dropped = settle(request, ok: ok)
			if dropped > 0 {
				let part = ["settings": "save", "channel-answers": "save", "machine-role": "role", "read-guard": "guard", "connected-service": "guard", "remote": "remote"][verb] ?? "save"
				said[part] = (said[part] ?? line) + " The changes after it were not sent."
			}
		}
		objectWillChange.send()
	}
}

// MARK: the window

// A click anywhere else ends a shortcut field's recording: the window's blank space takes no keyboard of its own, so the field would keep it (K2).
final class SettingsWindow: NSWindow {
	override func sendEvent(_ event: NSEvent) {
		if event.type == .leftMouseDown, let field = firstResponder as? RecorderField, let content = contentView,
		   content.hitTest(content.superview?.convert(event.locationInWindow, from: nil) ?? event.locationInWindow) !== field {
			makeFirstResponder(nil)
		}
		super.sendEvent(event)
	}
}

final class NativeSettings: NSObject, NSWindowDelegate {
	let model = SettingsModel()
	var window: NSWindow?
	var reachAsked = 0                   // --drive: how often cmux was asked whether it lets the app in
	var forcedOff = false                // the drive's switch: an app that does not draw Settings, as a test has it
	var frozen = false                   // the drive's switch: a document of the helper's is passed over, so a case's own stays
	var app: StatusApp? { NSApp.delegate as? StatusApp }

	override init() {
		super.init()
		model.send = { [weak self] request in self?.send(request) }
		model.idle = { [weak self] in self?.reread() }
		model.look = { [weak self] in self?.reread() }
		model.appSet = { [weak self] request in self?.appSet(request) }
		model.hand = { [weak self] phrase in self?.hand(phrase) }
		model.openPage = { [weak self] url in self?.openPage(url) }
		model.openFile = { [weak self] path in self?.openFile(path) }
		model.resetView = { [weak self] in self?.resetView() }
		model.recorder = { [weak self] on in self?.appSet(["recording": on]) }
	}

	// Whether the app draws Settings now: a readable document of this release and no switch against it.
	var enabled: Bool { model.readable && !forcedOff }

	// A request leaves through the one owner of what is in flight (AppActions.swift), as every request of a native tab does.
	func send(_ request: SetJSON) {
		if driving { model.sent.append(request) }
		workActions.app = app
		workActions.act(request, say: "", lines: nil)
	}

	func appSet(_ request: SetJSON) {
		guard let app else { return }
		app.setting(request)
		model.appv = app.appState()
	}

	func hand(_ phrase: String) {
		if driving { model.handed.append(phrase); return }
		app?.nativeTodo?.context.handoff(phrase)
	}

	// A file of the workspace, opened as a link on the page to it is: the app's one check of a link to a file (workspaceFile), then the app macOS opens it in.
	// The path is the document's, from the workspace's folder; one that goes up, or starts at the root, opens nothing.
	func openFile(_ path: String) {
		guard !path.hasPrefix("/"), !path.split(separator: "/").contains("..") else { return }
		if driving { model.opened.append("file:" + path); return }
		app?.openLink(workspace.appendingPathComponent(path))
	}

	func openPage(_ url: String) {
		if driving { model.opened.append(url); return }
		if let u = URL(string: url) { NSWorkspace.shared.open(u) }
	}

	// Reset view (0.95.0, P2): the app's own views go back as built, the Overview's cards and folds and the graph following the zone again.
	// While Explore is loaded, what it keeps in its own storage goes too: every `garrick-` key but the theme and the launchers (the graph's
	// view and filter), and it loads again. There is no page to clear (0.97.0, P7b).
	func resetView() {
		model.resets += 1
		app?.nativeTodo?.nativeWork.threads.resetFolds()
		app?.nativeTodo?.nativeWork.overview.reset()
		model.follows = true
		guard let app else { return }
		for view in app.exploreViews where view.web.url != nil {
			view.web.evaluateJavaScript(resetStorageJS + "0") { _, _ in view.load() }
		}
	}

	// The helper's `settings` document.
	func document(_ doc: SetJSON) {
		if frozen { return }
		feed(doc)
	}

	func feed(_ doc: SetJSON) {
		restartModel.look()
		model.readable = doc["api"] as? Int == 1
		if model.readable { model.unstick(); if model.busy { model.late = doc } else { model.doc = doc } }
		model.appv = app?.appState() ?? model.appv
		refresh()
	}

	func gone() {
		if frozen { return }
		model.readable = false
		model.abandon()
		refresh()
	}

	// A window that is open when the document goes closes.
	func refresh() {
		if !enabled, let w = window, w.isVisible { w.makeFirstResponder(nil); w.close() }
	}

	// The scan of the apps that open a thread, as the app reads it for the helper.
	func scan() {
		guard let app else { return }
		let found = scanLaunchers(folders: app.launcherFolders)
		model.installed = found.installed
		model.why = found.why
		askReach()
	}

	// Opening work says beside cmux when the app cannot get in: asked when the window opens and when it comes forward again, as after the setup steps.
	func askReach() {
		guard let app, model.unavailable("cmux") == nil else { model.reach = nil; return }
		reachAsked += 1
		app.cmuxReach { [weak self] in self?.model.reach = $0 }
	}

	// The window, made once and kept.
	func open(_ section: String? = nil) {
		guard enabled else { return }
		if let section, settingsSections.contains(where: { $0.id == section }) { model.section = section }
		else if let row = section, let at = SettingsModel.folded[row] {
			model.section = at.section
			model.folds.formUnion(at.folds)
			DispatchQueue.main.async { [weak self] in self?.model.goTo = row }          // once the section is drawn
		}
		model.overview = app?.nativeTodo?.nativeWork.overview
		scan()
		restartModel.look()
		model.appv = app?.appState() ?? model.appv
		reread()
		if window == nil {
			let w = SettingsWindow(contentRect: NSRect(x: 0, y: 0, width: 780, height: 620), styleMask: [.titled, .closable, .miniaturizable, .resizable],
			                 backing: .buffered, defer: false)
			w.title = "Settings"
			w.identifier = NSUserInterfaceItemIdentifier("app-settings")
			w.isReleasedWhenClosed = false
			w.contentMinSize = NSSize(width: settingsWidthLeast, height: 420)
			let host = NSHostingView(rootView: SettingsRootView(m: model))
			host.setAccessibilityIdentifier("app-settings")
			if #available(macOS 13.0, *) { host.sizingOptions = [] }
			w.contentView = host
			w.delegate = self
			w.center()
			window = w
		}
		if driving { window?.makeKeyAndOrderFront(nil) } else {
			NSApp.setActivationPolicy(.regular)
			dockBadge.again()
			window?.makeKeyAndOrderFront(nil)
			NSApp.activate(ignoringOtherApps: true)
		}
		if model.section == "remote" || model.bool(["remote", "installed"]) { waiting() }
	}

	// Opening Remote access asks for the waiting sign-ins again: it reads and changes nothing.
	func waiting() {
		guard model.str(["remote", "status"]) == "on" else { return }
		send(["verb": "remote", "action": "waiting"])
	}

	// A field being typed in is ended first, so what it holds is kept, as the page's dialog kept it when it closed.
	func windowShouldClose(_ sender: NSWindow) -> Bool {
		sender.makeFirstResponder(nil)
		return true
	}

	// A shortcut field records only in the window being typed in: it lets go when the window stops being the key window (a click in another window or app), and
	// shows its stored shortcut again (L8). The app's hot keys come back with it.
	func windowDidResignKey(_ notification: Notification) {
		if let w = window, w.firstResponder is RecorderField { w.makeFirstResponder(nil) }
		if app?.recording == true { appSet(["recording": false]) }
	}

	func windowDidBecomeKey(_ notification: Notification) {
		restartModel.look()
		if model.reach != nil, model.reach != "ok" { askReach() }
	}

	func windowWillClose(_ notification: Notification) {
		// Opened over a main window that is shut, in menu-bar mode: the Dock icon goes with the window, as it does with the main window's.
		if !driving, let a = app, a.resident, !a.window.isVisible { a.leaveDock() }
		model.adapter = nil; model.remoteUrl = nil          // a pick that was never sent is forgotten with the window: the next one shows the saved way
		model.typing = false
		model.rolePanel = false
		model.zonePending = nil
		model.powerPending = nil
		model.ending = ""
		model.code = ""
		if model.pick.isEmpty { model.pick = "solo" }
		if app?.recording == true { appSet(["recording": false]) }
	}

	// A page's own links that name Settings, or a part of it: the window opens at the section that holds it.
	func openFromPage(_ m: SetJSON) {
		guard enabled else { return }
		let at = m["open"] as? String ?? ""
		open(settingsSections.first { $0.page == at }?.id ?? (SettingsModel.folded[at] == nil ? nil : at))
	}

	// What a reply means for the window: the document is read again where the file the verb saved is outside the workspace.
	func replied(_ request: SetJSON, _ reply: SetJSON) {
		model.replied(request, reply)
		if request["verb"] as? String == "release-update" { restartModel.look() }
		let verb = request["verb"] as? String ?? ""
		if reply["ok"] as? Bool == true, ["machine-role", "read-guard", "remote", "band-update", "hooks-refresh", "release-update"].contains(verb), request["action"] as? String != "waiting" {
			reread()
		}
		if reply["ok"] as? Bool == true, ["settings", "channel-answers", "connected-service"].contains(verb) { model.appv = app?.appState() ?? model.appv }
		if reply["ok"] as? Bool == false, ["settings", "channel-answers", "machine-role", "read-guard", "connected-service", "remote"].contains(verb) { reread() }
	}

	func reread() {
		if driving && !CommandLine.arguments.contains("--worklive") { model.sent.append(["reread": "settings"]); return }
		app?.liveSend(["type": "reread", "documents": ["settings"]])
	}

	func state() -> SetJSON {
		var s: SetJSON = ["enabled": enabled, "readable": model.readable, "section": model.section, "open": window?.isVisible ?? false,
		                  "sections": settingsSections.map { $0.name }, "typing": model.typing]
		if let w = window {
			s["width"] = Double(w.contentView?.frame.width ?? 0)
			s["height"] = Double(w.contentView?.frame.height ?? 0)
			s["least"] = Double(w.contentMinSize.width)
			s["key"] = w.isKeyWindow
		}
		s["said"] = model.said
		s["bad"] = model.bad.sorted()
		s["rolePanel"] = model.rolePanel
		return s
	}
}

let nativeSettings = NativeSettings()

// Every `garrick-` key Explore keeps in its storage, but the theme and the launchers: what the page's own Reset view cleared (M2).
// The theme, the launchers, a thought not yet copied and the Undo of the last minute are kept: Reset view is about the view (N1).
let resetStorageJS = "try{var ks=[];for(var i=0;i<localStorage.length;i++){var k=localStorage.key(i);if(k.indexOf('garrick-')===0&&k!=='garrick-status-theme'&&k!=='garrick-launchers'&&k!=='garrick-thought'&&k!=='garrick-undo')ks.push(k)}ks.forEach(function(k){localStorage.removeItem(k)})}catch(x){};"


// MARK: Extras (G3, #872)

// Settings › About's extras rows: one per extra the helper's `settings` document lists under `extras` (extra_manifest.settings_rows), in the
// order to set them up. The name, and under it what the extra sends; on the right, whether it is installed and working, in the helper's
// words, and under that what is not so. The words are the helper's; this view draws them and writes nothing. No rows, no heading.
struct ExtrasRows: View {
	@ObservedObject var m: SettingsModel
	var body: some View {
		let rows = m.doc["extras"] as? [SetJSON] ?? []
		if !rows.isEmpty {
			VStack(alignment: .leading, spacing: 0) {
				SubHead(title: "Extras", help: "What each extra needs, costs and sends is in the Guide, under Every extra. Working is what the files on this Mac and the last check show.")
				ForEach(Array(rows.enumerated()), id: \.offset) { _, r in
					let id = "extra-" + (r["name"] as? String ?? "")
					let bad = r["healthy"] as? Bool == false
					// One short line each; the whole of what it sends is under the "?" (#898), where it says more.
					let sends = SettingsModel.plain(r["sends"] as? String ?? ""), short = SettingsModel.plain(r["short"] as? String ?? r["sends"] as? String ?? "")
					SRow(id, r["title"] as? String ?? "", hint: short, help: short == sends ? "" : sends, tall: true) {
						VStack(alignment: .leading, spacing: 2) {
							Text(r["state"] as? String ?? "").font(PageMeasure.font(PageMeasure.meta, .semibold)).foregroundColor(bad ? .red : .primary)
								.frame(minHeight: PageMeasure.line, alignment: .leading)          // on the name's line: the name sits in a frame this high
								.accessibilityIdentifier("set-" + id + "-state")
							if let why = r["why"] as? String, !why.isEmpty {
								Text(SettingsModel.plain(why)).font(PageMeasure.font(PageMeasure.meta)).foregroundColor(.red).fixedSize(horizontal: false, vertical: true)
									.accessibilityIdentifier("set-" + id + "-why")
							}
						}
					}
				}
			}.accessibilityElement(children: .contain).accessibilityIdentifier("set-extras")
		}
	}
}
