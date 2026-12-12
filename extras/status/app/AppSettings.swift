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
	@Published var appv: SetJSON = [:]               // what the app keeps for itself (StatusApp.appState())
	@Published var said: [String: String] = [:]      // the last line a reply left for a part: "role", "guard", "remote", "release", "ask"
	@Published var bad: Set<String> = []             // the parts whose line is a refusal
	@Published var rolePanel = false
	@Published var pick = "solo"
	@Published var pickName = ""
	@Published var pickServer = ""
	@Published var roleError = ""
	@Published var folds: Set<String> = []            // the folds that are open
	@Published var code = ""                          // remote access: the sign-in code on show
	@Published var zonePending: SetJSON?             // remote access: a walled zone's notice, waiting for its yes
	@Published var release: SetJSON?                  // the answer to Check for updates
	@Published var follows = true                     // the graph follows the zone you read: the page keeps it in its own storage
	@Published var installed: [String] = []
	@Published var why: [String: String] = [:]
	@Published var showList = false
	@Published var serviceName = ""
	@Published var remoteUrl = ""
	@Published var adapter = "relay"
	@Published var remotePick = ""
	@Published var typing = false

	var undo: SetJSON?
	var sent: [SetJSON] = []                          // --drive: what the controls sent
	var handed: [String] = []                         // --drive: what was handed to the assistant
	var opened: [String] = []                         // --drive: what was opened in the browser
	var send: (SetJSON) -> Void = { _ in }
	var appSet: (SetJSON) -> Void = { _ in }
	var hand: (String) -> Void = { _ in }
	var openPage: (String) -> Void = { _ in }
	var pageClick: (String) -> Void = { _ in }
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
		undo = doc
		edit()
		send(request)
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

	func launchRequest(_ on: [String: Bool], _ def: String) -> SetJSON {
		["verb": "settings", "launchers": launchKeys.filter { on[$0] != false }, "default": def]
	}

	func setLaunch(_ k: String, _ on: Bool) {
		var map: [String: Bool] = [:]
		for key in launchKeys { map[key] = launchOn(key) }
		map[k] = on
		let def = launchDefault()
		save(launchRequest(map, def)) { put(["launchers"], map) }
	}

	func setDefault(_ k: String) {
		var map: [String: Bool] = [:]
		for key in launchKeys { map[key] = launchOn(key) }
		save(launchRequest(map, k)) { put(["default"], k) }
	}

	func setDesk(_ agent: String) { save(["verb": "settings", "desk-agent": agent]) { put(["desk_agent"], agent) } }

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
		save(["verb": "settings", "ask": on]) { appv["ask"] = on }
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
		save(["verb": "settings", "channels": [c: ["autonomy": v]]]) { put(["channels", "settings", c, "autonomy"], v) }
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

	func saveNotify(_ edit: () -> Void) {
		undo = doc
		edit()
		send(["verb": "settings", "notifications": notifyRequest()])
	}

	func setNotify(_ e: String, _ on: Bool) { saveNotify { put(["notifications", "settings", "tell", e], on) } }
	func setAfter(_ n: Int) { saveNotify { put(["notifications", "settings", "after"], max(0, min(240, n))) } }
	func setQuiet(_ on: Bool) { saveNotify { put(["notifications", "settings", "quiet", "on"], on) } }
	func setQuietTime(_ key: String, _ text: String) {
		let t = text.trimmingCharacters(in: .whitespaces)
		let ok = t.range(of: #"^([01]\d|2[0-3]):([0-5]\d)$"#, options: .regularExpression) != nil
		guard ok else { said["notify"] = "Quiet hours are times such as 22:00."; bad.insert("notify"); objectWillChange.send(); return }
		said["notify"] = nil; bad.remove("notify")
		saveNotify { put(["notifications", "settings", "quiet", key], t) }
	}
	func setMorning(_ v: String) { saveNotify { put(["notifications", "settings", "morning"], v) } }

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
		return ["wikis": wikis, "kinds": kinds, "pins": pins, "wake": (cfg["wake"] as? Bool) != false,
		        "reach": (cfg["reach"] as? String) == "working" ? "working" : "dormant",
		        "nightly": ["on": (nightly["on"] as? Bool) != false, "min": max(1, min(1000, (nightly["min"] as? NSNumber)?.intValue ?? 10))] as SetJSON]
	}

	func saveMemory(_ edit: () -> Void) {
		undo = doc
		edit()
		send(["verb": "settings", "memory": memoryRequest()])
	}

	func setWiki(_ w: String, _ on: Bool) { saveMemory { put(["memory", "settings", "wikis", w], on) } }
	func setMonths(_ kind: String, _ key: String, _ n: Int) { saveMemory { put(["memory", "settings", "kinds", kind, key], max(1, min(240, n))) } }
	func setNever(_ kind: String, _ never: Bool) {
		saveMemory {
			let dormant = int(["memory", "settings", "kinds", kind, "dormant"], 6)
			put(["memory", "settings", "kinds", kind, "archived"], never ? NSNull() : max(dormant, 12))
		}
	}
	func setPin(_ p: String, _ on: Bool) { saveMemory { put(["memory", "settings", "pins", p], on) } }
	func setWake(_ on: Bool) { saveMemory { put(["memory", "settings", "wake"], on) } }
	func setReach(_ on: Bool) { saveMemory { put(["memory", "settings", "reach"], on ? "dormant" : "working") } }
	func setNightly(_ on: Bool) { saveMemory { put(["memory", "settings", "nightly", "on"], on) } }
	func setNightlyMin(_ n: Int) { saveMemory { put(["memory", "settings", "nightly", "min"], max(1, min(1000, n))) } }

	// MARK: Walls

	func setGuard(_ key: String, _ v: String) {
		var out: SetJSON = ["verb": "read-guard"]
		out[key] = v
		save(out) { put(["read_guard", "state", key == "mode" ? "mode" : "cross"], v) }
	}

	func setService(_ name: String, _ choice: String, add: Bool = false) {
		var out: SetJSON = ["verb": "connected-service", "service": name, "choice": choice]
		if add { out["add"] = true }
		save(out) {
			var list = value(["read_guard", "state", "services"]) as? [SetJSON] ?? []
			if let i = list.firstIndex(where: { ($0["name"] as? String) == name }) { list[i]["choice"] = choice }
			else if add { list.append(["name": name, "choice": choice]) }
			put(["read_guard", "state", "services"], list)
		}
	}

	// MARK: Remote access

	func remote(_ action: String, _ extra: SetJSON = [:]) {
		var out: SetJSON = ["verb": "remote", "action": action]
		for (k, v) in extra { out[k] = v }
		undo = nil
		send(out)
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
		undo = doc
		var styles = dict("zones")
		var s = styles[zone] as? [String: String] ?? [:]
		if v.isEmpty { s[key] = nil } else { s[key] = v }
		styles[zone] = s
		doc["zones"] = styles
		send(["verb": "settings", "zones": zonesRequest()])
	}

	func graphRequest() -> SetJSON {
		var out: SetJSON = [:]
		for (k, v) in dict("graph") { if let c = v as? String, !c.isEmpty { out[k] = c } }
		return out
	}

	func setGraph(_ kind: String, _ v: String) {
		undo = doc
		var g = dict("graph")
		if v.isEmpty { g[kind] = nil } else { g[kind] = v }
		doc["graph"] = g
		send(["verb": "settings", "graph": graphRequest()])
	}

	func resetGraph() {
		undo = doc
		doc["graph"] = [String: Any]()
		send(["verb": "settings", "graph": [String: Any]()])
	}

	func setPlace(_ v: String) { save(["verb": "settings", "graph-place": v]) { put(["graph_place"], v) } }

	// MARK: About

	func setRelease(on: Bool? = nil, every: Int? = nil) {
		let nowOn = on ?? bool(["release", "notice_on"])
		let nowEvery = (every ?? int(["release", "notice_every"], 1)) == 7 ? 7 : 1
		save(["verb": "settings", "release-notice": nowOn, "release-notice-every": nowEvery]) {
			put(["release", "notice_on"], nowOn)
			put(["release", "notice_every"], nowEvery)
		}
	}

	func setUsage(_ on: Bool) { save(["verb": "settings", "usage-counts": on]) { put(["usage_counts"], on) } }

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
		send(out)
	}

	func checkRelease() {
		release = nil
		said["release"] = "Asking GitHub\u{2026}"; bad.remove("release")
		send(["verb": "release-check"])
	}

	// MARK: replies

	// A reply to a request a control sent. A refusal puts the document back and says the one sentence that is the line a person sees.
	func replied(_ request: SetJSON, _ reply: SetJSON) {
		let verb = request["verb"] as? String ?? ""
		let ok = reply["ok"] as? Bool == true
		let plain = (reply["plain"] as? SetJSON)?["band"] as? String
		let line = ok ? (reply["say"] as? String ?? "") : (plain ?? reply["say"] as? String ?? "That did not work.")
		func tellPart(_ part: String) { said[part] = line; if ok { bad.remove(part) } else { bad.insert(part) } }
		switch verb {
		case "machine-role": tellPart("role")
		case "read-guard", "connected-service": tellPart("guard")
		case "release-check":
			if ok, let r = reply["release"] as? SetJSON { release = r; said["release"] = r["line"] as? String ?? ""; bad.remove("release") } else { tellPart("release") }
		case "release-update":
			if ok, let r = reply["release"] as? SetJSON { release = nil; said["release"] = r["line"] as? String ?? ""; bad.remove("release") } else { tellPart("release") }
		case "remote":
			if request["action"] as? String == "waiting" { break }
			tellPart("remote")
			if ok, request["action"] as? String == "pair", let c = reply["code"] as? String { code = c }
			if ok, request["action"] as? String == "zone" { zonePending = nil }
			if !ok, request["action"] as? String == "zone" { zonePending = nil }
		case "settings", "channel-answers":
			if !ok { said["save"] = line; bad.insert("save") } else { said["save"] = nil; bad.remove("save") }
		default: break
		}
		if let view = reply["remote_view"] as? SetJSON { doc["remote"] = view }
		if !ok, let back = undo, ["settings", "channel-answers", "machine-role", "read-guard", "connected-service"].contains(verb) {
			doc = back
			undo = nil
		}
		objectWillChange.send()
	}
}

// MARK: the window

final class NativeSettings: NSObject, NSWindowDelegate {
	let model = SettingsModel()
	var window: NSWindow?
	var forcedOff = false                // the drive's switch: an app that does not draw Settings, as a test has it
	var frozen = false                   // the drive's switch: a document of the helper's is passed over, so a case's own stays
	var shown = false                    // the page has been told the app draws Settings
	var app: StatusApp? { NSApp.delegate as? StatusApp }

	override init() {
		super.init()
		model.send = { [weak self] request in self?.send(request) }
		model.appSet = { [weak self] request in self?.appSet(request) }
		model.hand = { [weak self] phrase in self?.hand(phrase) }
		model.openPage = { [weak self] url in self?.openPage(url) }
		model.pageClick = { [weak self] id in self?.pageClick(id) }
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

	func openPage(_ url: String) {
		if driving { model.opened.append(url); return }
		if let u = URL(string: url) { NSWorkspace.shared.open(u) }
	}

	// A control of the page's own dialog that keeps what it holds in the page's storage (the graph follows the zone, Reset view): the page does it.
	func pageClick(_ id: String) {
		guard ["graph-follow", "reset-view"].contains(id) else { return }
		app?.web.evaluateJavaScript("(function(){var e=document.getElementById('\(id)');if(e)e.click();return e?e.checked:null})()") { [weak self] result, _ in
			if id == "graph-follow", let on = result as? Bool { self?.model.follows = on }
		}
	}

	func readPage() {
		app?.web.evaluateJavaScript("(function(){var e=document.getElementById('graph-follow');return e?e.checked:null})()") { [weak self] result, _ in
			if let on = result as? Bool { self?.model.follows = on }
		}
	}

	// The helper's `settings` document.
	func document(_ doc: SetJSON) {
		if frozen { return }
		feed(doc)
	}

	func feed(_ doc: SetJSON) {
		model.readable = doc["api"] as? Int == 1
		if model.readable { model.doc = doc }
		model.appv = app?.appState() ?? model.appv
		refresh()
	}

	func gone() {
		if frozen { return }
		model.readable = false
		refresh()
	}

	// The page is told whether the app draws Settings, which hides its own dialog; a window that is open when the document goes closes.
	func refresh() {
		let on = enabled
		if on != shown {
			shown = on
			app?.web.evaluateJavaScript("window.GarrickSettingsNative&&GarrickSettingsNative(\(on))")
			app?.pushAppState()
		}
		if !on, let w = window, w.isVisible { w.close() }
	}

	func syncPage() {
		guard shown else { return }
		app?.web.evaluateJavaScript("window.GarrickSettingsNative&&GarrickSettingsNative(true)")
	}

	// The scan of the apps that open a thread, as the app reads it for the helper.
	func scan() {
		guard let app else { return }
		let found = scanLaunchers(folders: app.launcherFolders)
		model.installed = found.installed
		model.why = found.why
	}

	// The window, made once and kept.
	func open(_ section: String? = nil) {
		guard enabled else { return }
		if let section, settingsSections.contains(where: { $0.id == section }) { model.section = section }
		scan()
		model.appv = app?.appState() ?? model.appv
		readPage()
		if window == nil {
			let w = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 780, height: 620), styleMask: [.titled, .closable, .miniaturizable, .resizable],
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

	func windowWillClose(_ notification: Notification) {
		model.typing = false
		model.rolePanel = false
		model.zonePending = nil
		model.code = ""
		if model.pick.isEmpty { model.pick = "solo" }
		if app?.recording == true { appSet(["recording": false]) }
	}

	// A page's own links that name Settings, or a part of it: the window opens at the section that holds it.
	func openFromPage(_ m: SetJSON) {
		guard enabled else { return }
		let at = m["open"] as? String ?? ""
		open(settingsSections.first { $0.page == at }?.id)
	}

	// What a reply means for the window: the document is read again where the file the verb saved is outside the workspace.
	func replied(_ request: SetJSON, _ reply: SetJSON) {
		model.replied(request, reply)
		let verb = request["verb"] as? String ?? ""
		if reply["ok"] as? Bool == true, ["machine-role", "read-guard", "remote"].contains(verb), request["action"] as? String != "waiting" {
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
		                  "sections": settingsSections.map { $0.name }, "pageHidden": shown, "typing": model.typing]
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
