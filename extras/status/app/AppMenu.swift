// The menu bar icon and its menu: the rows, the field and what each row runs.
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import AppKit
import Carbon.HIToolbox
import IOKit.pwr_mgt
import ServiceManagement
import SwiftUI
import UniformTypeIdentifiers
import UserNotifications
import WebKit

extension StatusApp {
	// The page sends the menu at every load and change; nil means the flag is
	// off, which takes the icon or the panel away and brings the window back if it was hidden.
	func setMenu(_ m: [String: Any]?) {
		helper.page = m
		helper.pageHeard = true
		showMenu(composeMenu())
		liveSendInputs()
		liveLearnPage()
		if liveNamesDiffer() { liveAskBuild() }       // a page built before what the helper has read: build it again
		recording = false     // a page loaded again has no field with the keys
		if askOn() != askKept { askKeep() }     // a change in Settings starts or stops the session at once
		applyHotKeys()        // the page is loaded again whenever it is rebuilt, so the flag is read often
	}

	// What the menu and the panel draw, from the page's message and the helper's `menu` document where there is one (composeMenu).
	// The helper's documents come here as well as the page's message: neither leaves the window's hotkeys alone, so this does.
	func showMenu(_ m: [String: Any]?) {
		menuState = m
		syncFinderOpeners()
		if let m, let data = try? JSONSerialization.data(withJSONObject: m) {
			defaults.set(data, forKey: kMenu)
		} else {
			defaults.removeObject(forKey: kMenu)
		}
		present()
		sharedRefresh()        // the launch choices, the counts and the zone, from what the page and the helper said (AppShared.swift)
	}

	// The icon or the panel, whichever Settings picks, or neither.
	func present() {
		guard menuState != nil, defaults.bool(forKey: kMenuBar) else { return takeAway() }
		if let edge = savedEdge() {
			removeStatusItem()
			if edgePanel?.edge != edge {
				edgePanel?.close()
				edgePanel = EdgePanel(edge) { [weak self] m in self?.fillPanel(m) }
			}
			edgePanel?.refresh()
		} else {
			edgePanel?.close()
			edgePanel = nil
			showStatusItem()
		}
	}

	func whereItIs() -> String {
		switch savedEdge() {
		case .left?: return "Rest the pointer at the left edge of the screen for Garrick's panel. Close the window and it stays there."
		case .right?: return "Rest the pointer at the right edge of the screen for Garrick's panel. Close the window and it stays there."
		case .top?: return "Rest the pointer on the notch, or the top of the screen, for Garrick's panel. Close the window and it stays there."
		case nil: return "Garrick is in the menu bar. Close the window and it stays there."
		}
	}

	func showStatusItem() {
		if statusItem == nil {
			let item = NSStatusBar.system.statusItem(withLength: NSStatusItem.squareLength)
			let menu = NSMenu()
			menu.delegate = self
			item.menu = menu
			statusItem = item
		}
		let trouble = sharedState.counts.trouble
		let said = (trouble ? "Garrick: " + troubleSaid.lowercased() : "Garrick") + (held.isEmpty ? "" : ", keeping the Mac awake")
		let waits = sharedState.counts.waiting
		let told = said + (waits == 0 ? "" : ", \(waits) waiting on you")
		statusItem?.length = waits == 0 ? NSStatusItem.squareLength : NSStatusItem.variableLength
		statusItem?.button?.image = icon(trouble: trouble, awake: !held.isEmpty)
		statusItem?.button?.imagePosition = waits == 0 ? .imageOnly : .imageLeft
		statusItem?.button?.title = waits == 0 ? "" : " \(waits)"
		statusItem?.button?.toolTip = told
		statusItem?.button?.setAccessibilityLabel(told)
	}

	func removeStatusItem() {
		guard let item = statusItem else { return }
		NSStatusBar.system.removeStatusItem(item)
		statusItem = nil
	}

	// Neither icon nor panel.
	func takeAway() {
		guard resident else { return }
		removeStatusItem()
		edgePanel?.close()
		edgePanel = nil
		setAwake(.off, remember: false)    // its controls live in the menu; never hold the Mac awake out of reach
		if !window.isVisible { showWindow() }  // never leave the app with nothing to click
	}

	// Garrick's mark, the small cut from status.py on its 64-unit grid: the
	// walls in the menu bar's own text colour, the open compartment in the
	// mark's blue for that ground, the Status tab's red dot at the top right,
	// and an amber dot at the bottom right while Keep awake holds the Mac.
	// Drawn at each draw, so it follows the menu bar from light to dark.
	func icon(trouble: Bool, awake: Bool = false) -> NSImage {
		NSImage(size: NSSize(width: 18, height: 18), flipped: true) { rect in
			let m = rect.insetBy(dx: 1, dy: 1), k = m.width / 64
			func box(_ x: CGFloat, _ y: CGFloat, _ w: CGFloat, _ h: CGFloat) -> NSBezierPath {
				NSBezierPath(rect: NSRect(x: m.minX + x * k, y: m.minY + y * k, width: w * k, height: h * k))
			}
			let dark = NSAppearance.currentDrawing().bestMatch(from: [.aqua, .darkAqua]) == .darkAqua
			NSColor.labelColor.setFill()
			box(4, 4, 20, 56).fill()
			box(28, 32, 32, 28).fill()
			(dark ? NSColor(srgbRed: 0x8E / 255, green: 0xB1 / 255, blue: 0xF5 / 255, alpha: 1)
			      : NSColor(srgbRed: 0x3D / 255, green: 0x73 / 255, blue: 0xE0 / 255, alpha: 1)).setFill()
			box(28, 4, 32, 24).fill()
			if trouble {
				let dot = NSRect(x: rect.maxX - 7.5, y: rect.minY, width: 7.5, height: 7.5)
				NSColor.white.setFill(); NSBezierPath(ovalIn: dot).fill()
				NSColor.systemRed.setFill(); NSBezierPath(ovalIn: dot.insetBy(dx: 1, dy: 1)).fill()
			}
			if awake {
				let dot = NSRect(x: rect.maxX - 7.5, y: rect.maxY - 7.5, width: 7.5, height: 7.5)
				NSColor.white.setFill(); NSBezierPath(ovalIn: dot).fill()
				NSColor.systemOrange.setFill(); NSBezierPath(ovalIn: dot.insetBy(dx: 1, dy: 1)).fill()
			}
			return true
		}
	}

	// Filled as it opens, so it is always the page's latest; an old page is
	// rebuilt meanwhile, and the next opening shows the result.
	func menuNeedsUpdate(_ menu: NSMenu) {
		guard menu === statusItem?.menu else { return }   // a row's submenu is built with its row
		menuOpened()
		fill(menu)
		freshen()
	}

	// A menu opened: a helper that ended and has tries left starts again now, and the rows say, until it does, that they may be old.
	func menuOpened() {
		liveNudge()
	}

	// The field takes the keys as the menu opens, so typing finds at once. Its
	// window exists only once the menu is on screen, during its tracking. A
	// status item's menu opens without making its app active, and the keys of
	// an app that is not active go to the app in front, so the field took none
	// (#310): Garrick becomes active as the menu opens, its menu window key, and
	// the app that was in front comes back when the menu closes having opened
	// nothing.
	func menuWillOpen(_ menu: NSMenu) {
		guard menu === statusItem?.menu, let box = menuField else { return }
		menuActed = false
		if !NSApp.isActive && !checking {
			menuGaveBack = NSWorkspace.shared.frontmostApplication
			if #available(macOS 14, *) { NSApp.activate() } else { NSApp.activate(ignoringOtherApps: true) }
		}
		RunLoop.main.perform(inModes: [.eventTracking, .default]) {
			box.window?.makeKey()
			box.window?.makeFirstResponder(box.field)
		}
	}

	// After what the menu's click runs, which goes on the main queue as the menu closes: when
	// that opened nothing, the app that was in front before the menu is given back the keys.
	func menuDidClose(_ menu: NSMenu) {
		if menu === statusItem?.menu { sharedState.clear(from: "menu") }     // a Find started here ends here
		guard menu === statusItem?.menu, let back = menuGaveBack else { return }
		menuGaveBack = nil
		DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) { [weak self] in
			guard let self, !self.menuActed, NSApp.isActive, back.processIdentifier != getpid() else { return }
			back.activate()
		}
	}

	// A view-backed row repaints only when told: the highlight moves here.
	func menu(_ menu: NSMenu, willHighlight item: NSMenuItem?) {
		menu.items.forEach { $0.view?.needsDisplay = true }
	}

	// The zone the graph shows. A wiki, a zone gone since, or the All a page
	// before #250 stored (*), falls back to Work, as the graph does, or to
	// every zone.
	func shownZones() -> [[String: Any]] {
		let zones = (menuState?["data"] as? [String: Any])?["zones"] as? [[String: Any]] ?? []
		let place = menuState?["place"] as? String ?? ""
		if let z = zones.first(where: { $0["z"] as? String == place }) { return [z] }
		if let z = zones.first(where: { $0["z"] as? String == "Work" }) { return [z] }
		return zones
	}

	// What a fill had to go on, left in the jobs folder as garrick-app-menu.json:
	// the menu or the panel, the style, the zones it held with a count of
	// projects each (-1: not a list the app can read), the zones shown, the
	// length of what the field held and the rows built; when the page last
	// sent its menu (a post comes just before the load it belongs to ends),
	// with rows or not, and its script errors since; and the menu saved for the
	// next launch. Zone names and counts only. A failure to write is no failure to fill.
	func reportMenu(_ place: String, query: String, rows: Int) {
		guard !checking else { return }
		let iso = ISO8601DateFormatter()
		let data = menuState?["data"] as? [String: Any]
		func zones(_ d: [String: Any]?) -> Any {
			guard let raw = d?["zones"] else { return NSNull() }
			guard let list = raw as? [[String: Any]] else { return "not a list of zones" }
			return list.map { ["z": $0["z"] as? String ?? "?", "projects": ($0["p"] as? [[String: Any]])?.count ?? -1] as [String: Any] }
		}
		let report: [String: Any] = [
			"time": iso.string(from: Date()), "launched": iso.string(from: launched), "filled": place,
			"style": savedEdge()?.rawValue ?? "icon", "menuBar": defaults.bool(forKey: kMenuBar),
			"menuState": menuState != nil, "keys": data.map { $0.keys.sorted() } ?? [],
			"zones": zones(data), "place": menuState?["place"] as? String ?? "",
			"shownZones": shownZones().map { $0["z"] as? String ?? "?" },
			"query": query.trimmingCharacters(in: .whitespacesAndNewlines).count, "rows": rows,
			"pagePost": menuHeard.map { ["time": iso.string(from: $0.at), "data": $0.data, "zones": $0.zones, "posts": $0.count] as [String: Any] } ?? NSNull(),
			"pageLoaded": pageLoaded.map { iso.string(from: $0) } ?? NSNull(),
			"pageErrors": pageErrors,
			"saved": zones(savedMenu()?["data"] as? [String: Any]),
		]
		guard JSONSerialization.isValidJSONObject(report),
		      let out = try? JSONSerialization.data(withJSONObject: report, options: [.prettyPrinted, .sortedKeys]) else { return }
		try? FileManager.default.createDirectory(at: jobsDir, withIntermediateDirectories: true)
		try? out.write(to: menuReport, options: .atomic)
	}

	// A row's actions, as its card offers them: the note's own link, then each
	// app switched on in Settings that can open its folder. The one Settings
	// picks for clicking a thread is the default, and the note where it is not
	// on offer. Claude and Codex open a new session in the folder (#682).
	func acts(_ r: [String: Any]) -> [[String: Any]] {
		var out: [[String: Any]] = []
		let choice = sharedState.launch      // the owner's (AppShared.swift)
		if choice.note, let u = r["u"] as? String { out.append(["k": "note", "u": u]) }
		if let f = r["f"] as? String {
			for k in choice.launchers {
				var a: [String: Any] = ["k": k, "f": f, "w": r["w"] as? String ?? ""]
				if k == "cmux", let dk = r["dk"] { a["dk"] = dk }      // the cmux extra's desk opens it
				out.append(a)
			}
		}
		let picked = choice.def
		let n = out.firstIndex(where: { $0["k"] as? String == picked }) ?? out.firstIndex(where: { $0["k"] as? String == "note" }) ?? 0
		if !out.isEmpty { out[n]["d"] = true }
		return out
	}

	// The menu: a field, Process the Inbox, then the shown zone's projects.
	// Hovering one opens its actions and its threads; hovering a thread opens
	// its actions. Clicking a project or a thread itself runs its default.
	func fill(_ menu: NSMenu) {
		menu.removeAllItems()
		let box = MenuField("Find a project or thread")
		box.field.stringValue = sharedState.query          // a Find started anywhere shows here too
		box.changed = { [weak self, weak menu] text in
			sharedState.setQuery(text, from: "menu")
			if let self, let menu { self.fillRows(menu, text) }
		}
		box.submit = { [weak self, weak menu] text in self?.enter(text, closing: menu) }
		let field = NSMenuItem()
		field.view = box
		menu.addItem(field)
		menuField = box
		fillRows(menu, sharedState.query)
	}

	// Everything under the field, again at each key typed in it. With words in
	// it the inbox goes; a thread found lists under its project, as the panel
	// lists it. Nothing here asks (#310).
	func fillRows(_ menu: NSMenu, _ typed: String) {
		while menu.items.count > 1 { menu.removeItem(at: menu.items.count - 1) }
		let text = typed.trimmingCharacters(in: .whitespacesAndNewlines)
		if text.isEmpty, let inbox = inboxItem() {
			menu.addItem(inbox)
		}
		if text.isEmpty, let questions = questionsItem() {
			menu.addItem(questions)
		}
		menu.addItem(.separator())
		if helper.old {
			let note = NSMenuItem(title: liveOld, action: nil, keyEquivalent: "")
			note.isEnabled = false
			menu.addItem(note)
		}
		for (n, zone) in shownZones().enumerated() {
			if n > 0 { menu.addItem(.separator()) }
			menu.addItem(header(zone["z"] as? String ?? ""))
			let projects = found(zone["p"] as? [[String: Any]] ?? [], text, zone: zone["z"] as? String ?? "")
			if projects.isEmpty {
				let none = NSMenuItem(title: text.isEmpty ? "No live projects" : "Nothing matches", action: nil, keyEquivalent: "")
				none.isEnabled = false
				menu.addItem(none)
			}
			for p in projects {
				menu.addItem(row(p))
				if !text.isEmpty { (p["t"] as? [[String: Any]] ?? []).forEach { menu.addItem(row($0, depth: 1)) } }
			}
		}
		reportMenu("menu", query: text, rows: menu.items.filter { $0.view is RowView }.count)
		menu.addItem(.separator())
		menu.addItem(awakeItem())
		let open = NSMenuItem(title: "Open Garrick", action: #selector(showWindow(_:)), keyEquivalent: "")
		show(open, mark(16))
		open.target = self
		menu.addItem(open)
		let settings = NSMenuItem(title: "Settings…", action: #selector(showSettings(_:)), keyEquivalent: "")
		show(settings, symbol("gearshape"))
		settings.target = self
		menu.addItem(settings)
		let quit = NSMenuItem(title: "Quit Garrick", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "")
		show(quit, symbol("power"))
		menu.addItem(quit)
	}

	func header(_ title: String) -> NSMenuItem {
		if #available(macOS 14, *) { return NSMenuItem.sectionHeader(title: title) }
		let i = NSMenuItem(title: title, action: nil, keyEquivalent: "")
		i.isEnabled = false
		return i
	}

	// A project or a thread: a row that runs its default when clicked, with a
	// submenu of its actions on one line and, for a project, its threads.
	func row(_ r: [String: Any], depth: Int = 0) -> NSMenuItem {
		let acts = acts(r)
		let fallback = acts.first(where: { $0["d"] as? Bool == true })
		let item = NSMenuItem(title: r["n"] as? String ?? "", action: nil, keyEquivalent: "")
		item.view = RowView(item.title, live: r["s"] as? String, depth: depth) { [weak self] in if let a = fallback { self?.run(a) } }
		let sub = NSMenu()
		sub.delegate = self
		if !acts.isEmpty {
			let bar = NSMenuItem()
			bar.view = ActionBar(acts.map { a in a.merging(["icon": icon(a), "l": label(a)]) { _, new in new } }) { [weak self] a in self?.run(a) }
			sub.addItem(bar)
		}
		let threads = r["t"] as? [[String: Any]] ?? []
		if !threads.isEmpty {
			sub.addItem(.separator())
			sub.addItem(header("Threads"))
			threads.forEach { sub.addItem(row($0)) }
		}
		item.submenu = sub
		return item
	}

	// Return in the menu's field: the first thread found, or the first project,
	// opens the default way, as the panel's Return does. With nothing found,
	// nothing happens, and the menu stays open: the field only finds (#310).
	func enter(_ typed: String, closing menu: NSMenu?) {
		let text = typed.trimmingCharacters(in: .whitespacesAndNewlines)
		guard !text.isEmpty else { return }
		let q = text.lowercased()
		let zones = shownZones()
		let rows = zones.flatMap { found($0["p"] as? [[String: Any]] ?? [], text, zone: $0["z"] as? String ?? "") }
		// The first thread whose own name is found, as the field lists it.
		let thread = zones.lazy.flatMap { z -> [[String: Any]] in
			let zone = z["z"] as? String ?? ""
			return found(z["p"] as? [[String: Any]] ?? [], text, zone: zone).flatMap { p -> [[String: Any]] in
				let project = p["n"] as? String ?? ""
				return (p["t"] as? [[String: Any]] ?? []).filter { t in
					let name = t["n"] as? String ?? ""
					return sharedState.answers(text) && !zone.isEmpty ? sharedState.matches(zone: zone, project: project, thread: name) : name.lowercased().contains(q)
				}
			}
		}.first
		guard let open = (thread ?? rows.first).flatMap({ r in acts(r).first { $0["d"] as? Bool == true } }) else { return }
		if checking { return heard.append("menu:enter") }
		menuActed = true
		menu?.cancelTracking()
		DispatchQueue.main.async { [weak self] in self?.run(open) }   // once the menu has gone, so what opens comes forward
	}

	func label(_ a: [String: Any]) -> String {
		switch a["k"] as? String ?? "" {
		case "note": return "Open the note"
		case "finder": return "Reveal in Finder"
		case "cmux": return "Open in cmux"
		case "codex": return "Open in Codex"
		case "claude": return "Open in Claude"
		default: return ""
		}
	}

	// The icon of the app an action opens: for the note, the app macOS opens it in.
	func icon(_ a: [String: Any]) -> NSImage {
		let k = a["k"] as? String ?? ""
		let bundles = ["finder": "com.apple.finder", "cmux": cmuxBundle, "codex": codexBundle, "claude": claudeBundle]
		var app: URL?
		if k == "note", let u = a["u"] as? String, let url = URL(string: u) {
			app = NSWorkspace.shared.urlForApplication(toOpen: url)
		} else if let id = bundles[k] {
			app = NSWorkspace.shared.urlForApplication(withBundleIdentifier: id)
		}
		if let app { return NSWorkspace.shared.icon(forFile: app.path) }
		return NSImage(systemSymbolName: "doc.text", accessibilityDescription: nil) ?? NSImage()
	}

	// An action: the note's link to macOS, or the folder to an app, as the
	// card's button opens it. Claude and Codex open a new session in the
	// folder (#682); no action runs Claude Code's command-line tool.
	@discardableResult
	func run(_ a: [String: Any]) -> Bool {
		let k = a["k"] as? String ?? ""
		menuActed = true                  // something opens: the menu gives nothing back (menuDidClose)
		if checking {
			heard.append("menu:" + k)
			return false
		}
		if k == "note" {             // only a note of this workspace, by the one check every link goes through (#318)
			guard let u = a["u"] as? String, let url = URL(string: u),
			      let file = workspaceFile(url, said: "That note is not in this workspace any more, so nothing was opened.") else { return false }
			return openChecked(file)
		} else if let f = a["f"] as? String {
			let w = a["w"] as? String ?? ""
			return launch(k, f, phrase: w.isEmpty ? "" : "open " + w, desk: a["dk"] != nil)
		}
		return false
	}

	// The menu's own row for a folder, from every zone the page gave it, so an
	// open Ask sends with no app does exactly what clicking that row does (#307).
	func menuRow(_ folder: String) -> [String: Any]? {
		func find(_ rows: [[String: Any]]) -> [String: Any]? {
			for r in rows {
				if r["f"] as? String == folder { return r }
				if let t = r["t"] as? [[String: Any]], let hit = find(t) { return hit }
			}
			return nil
		}
		let zones = (menuState?["data"] as? [String: Any])?["zones"] as? [[String: Any]] ?? []
		return find(zones.flatMap { $0["p"] as? [[String: Any]] ?? [] })
	}

	// An open with no app (#307): the default Settings › Opening work picks
	// for clicking a thread, whatever it is, Finder and the note included, or,
	// where it is switched off, what the row falls back to: acts() decides, as
	// it does for the row. A thread the menu does not list, a parked one, is
	// given the row's fields from what ask.py sent: its name, folder and note.
	@discardableResult
	func openAsRow(_ item: [String: Any]) -> Bool {
		guard let folder = item["folder"] as? String else { return false }
		var place = menuRow(folder) ?? [:]
		if place.isEmpty {
			let name = item["name"] as? String ?? ""
			place = ["n": name, "w": name, "f": folder]
			if item["dk"] != nil { place["dk"] = 1 }
		}
		if place["u"] == nil, let note = item["note"] as? String { place["u"] = URL(fileURLWithPath: note).absoluteString }
		let offered = acts(place)
		guard let a = offered.first(where: { $0["d"] as? Bool == true }) ?? offered.first else {
			toast("Switch on a way to open threads in Settings › Opening work.")
			return false
		}
		return run(a)
	}

	// A row's icon, kept visible: macOS 27 hides menu item images unless the
	// item asks for them (preferredImageVisibility = .visible, 1). Set by name,
	// so the app still compiles with an SDK older than macOS 27's.
	func show(_ item: NSMenuItem, _ image: NSImage?) {
		item.image = image
		if item.responds(to: NSSelectorFromString("setPreferredImageVisibility:")) {
			item.setValue(1, forKey: "preferredImageVisibility")
		}
	}

	// A menu row's icon: an SF Symbol, drawn in the menu's own text colour.
	func symbol(_ name: String) -> NSImage? {
		NSImage(systemSymbolName: name, accessibilityDescription: nil)
	}

	// Garrick's mark at a menu row's size, as the menu bar draws it.
	func mark(_ side: CGFloat) -> NSImage {
		let image = icon(trouble: false)
		image.size = NSSize(width: side, height: side)
		return image
	}
}
