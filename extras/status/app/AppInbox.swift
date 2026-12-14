// Process the inbox and the questions rows of the menu and the panel.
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
	// One row for everything waiting: the intake skill reads each item and
	// decides whether it is a conversation, reading or project material. The
	// row runs it in the background (#634): the page's `inbox-run` starts one
	// run at the workspace root and the window goes on. Only when that says it
	// cannot (Ask at Read, an assistant other than Claude, no background
	// assistant) does the row open the Settings default assistant (Claude,
	// Codex or cmux; the first of those switched on when the default is the
	// note or Finder) at the workspace root with "process the inbox", as a
	// thread's row opens with "open X": Claude gets it typed in, Codex on the
	// clipboard, and cmux too unless the desk is ready, when a tab at the root
	// starts on it.
	// The assistant a phrase goes to: the default for clicking a thread when it
	// is Claude, Codex or cmux, else the first of those switched on.
	func assistant() -> String? {
		let on = sharedState.launch.launchers      // the owner's (AppShared.swift)
		let assistants = ["claude", "codex", "cmux"].filter(on.contains)
		let picked = sharedState.launch.def
		return assistants.contains(picked) ? picked : assistants.first
	}

	// The inbox row, the menu's and the panel's alike (#311): how many wait, where, and what a
	// click runs. Empty, it is a status line, "Inbox empty", with nothing to run. Something
	// waiting, it opens assistant()'s app at the workspace root with "process the inbox"; with
	// no assistant switched on, `act` is nil and `why` says so, and the row does nothing.
	struct InboxRow {
		let title: String
		let waiting: Int
		let places: String
		let act: [String: String]?
		let why: String
	}

	func inbox() -> InboxRow? {
		guard let row = (menuState?["data"] as? [String: Any])?["intake"] as? [String: Any],
		      let folder = row["f"] as? String, let phrase = row["w"] as? String else { return nil }
		let n = sharedState.counts.inbox
		guard n > 0 else { return InboxRow(title: "Inbox empty", waiting: 0, places: "", act: nil, why: "") }
		// Where they wait, as "Meetings 1 · Work 4": a page built before it says only how many.
		let places = (row["b"] as? [[Any]] ?? []).compactMap { b -> String? in
			guard b.count == 2, let name = b[0] as? String, let n = b[1] as? Int else { return nil }
			return "\(name) \(n)"
		}
		let title = (row["n"] as? String ?? "Process the Inbox") + " · \(n) waiting"
		guard let app = assistant() else {
			return InboxRow(title: title, waiting: n, places: places.joined(separator: " · "), act: nil,
			                why: "Switch on Claude, Codex or cmux in Settings › Opening work to process it from here")
		}
		let name = label(["k": app]).replacingOccurrences(of: "Open in ", with: "")
		let said = "Files what settles in the background and asks you about the rest. Where it cannot, "
			+ (app == "cmux" && deskReady()
				? "opens a cmux tab at the workspace root that starts on \u{201C}\(phrase)\u{201D}"
				: "opens \(name) at the workspace root with \u{201C}\(phrase)\u{201D}")
		return InboxRow(title: title, waiting: n, places: places.joined(separator: " · "), act: ["k": app, "f": folder, "w": phrase], why: said)
	}

	// The inbox's launch, from the menu or the panel: launch() says what went wrong in a toast,
	// and anything it could not open without saying so is said here, so a click is never silent.
	func openInbox(_ act: [String: String]) {
		guard let k = act["k"], let f = act["f"] else { return toast("Nothing to open the inbox with.") }
		if !launch(k, f, phrase: act["w"] ?? ""), !["claude", "codex", "cmux", "finder"].contains(k) {
			toast("Garrick cannot open \(k) on the inbox.")
		}
	}

	func inboxItem() -> NSMenuItem? {
		guard let row = inbox() else { return nil }
		let item = NSMenuItem(title: row.title, action: row.act == nil ? nil : #selector(processInbox(_:)), keyEquivalent: "")
		item.identifier = NSUserInterfaceItemIdentifier("inbox")
		item.target = self
		item.representedObject = row.act
		item.isEnabled = row.act != nil
		let text = NSMutableAttributedString(string: row.title, attributes: [.font: NSFont.menuFont(ofSize: 0),
			.foregroundColor: row.act == nil ? NSColor.secondaryLabelColor : NSColor.labelColor])
		if row.act == nil && row.waiting > 0 {
			text.append(NSAttributedString(string: "  switch on an assistant in Settings",
			                               attributes: [.font: NSFont.menuFont(ofSize: 0), .foregroundColor: NSColor.secondaryLabelColor]))
		}
		item.attributedTitle = text
		show(item, symbol("tray.and.arrow.down"))
		item.toolTip = row.why.isEmpty ? nil : row.why
		return item
	}

	@objc func processInbox(_ sender: NSMenuItem) {
		guard let act = sender.representedObject as? [String: String] else { return }
		if checking { return heard.append("menu:inbox") }
		runInbox(act)
	}

	func runInbox(_ visible: [String: String]) {
		inboxFallback = nil                    // an earlier press that got no reply must not open its request now (C9)
		inboxFallback = visible
		act(["verb": "inbox-run"])
	}

	// The Context row, under Ask Garrick in File and beside the inbox in the menu and the panel: it
	// brings the window forward on the page's Context tab. The page sends the open count of each
	// group (menuData "questions", "g"): each zone is one group. The row names each group with its own
	// count and never adds two groups across the zones the menu shows: it cannot tell that no wall stands
	// between them. Knowledge carries no zone and is named apart. A page that sent no groups has no row.
	func questionGroups() -> [(String, Int)]? {
		guard let q = (menuState?["data"] as? [String: Any])?["questions"] as? [String: Any],
		      let g = q["g"] as? [String: Any] else { return nil }
		var out: [(String, Int)] = []
		for z in shownZones() {
			guard let name = z["z"] as? String, let list = g[name] as? [[String: Any]] else { continue }
			for e in list {
				if let h = e["h"] as? String, let n = e["n"] as? Int, n > 0 { out.append((h, n)) }
			}
		}
		if let k = q["k"] as? Int, k > 0 { out.append(("Knowledge", k)) }
		return out
	}

	func questionsTitle() -> String? {
		let counts = sharedState.counts
		guard counts.asked else { return nil }
		let groups = counts.context.map { ($0.head, $0.n) }
		if groups.isEmpty { return "Context" }
		if groups.count == 1 { return "Context · \(groups[0].1) open" }
		return "Context · " + groups.map { "\($0.0) \($0.1)" }.joined(separator: " · ")
	}

	// The Context row opens the window on its Context tab: the app's own tab row where it draws one (0.95.0, P2), the page's tab only where not.
	@objc func openQuestions(_ sender: Any? = nil) {
		if !driving { showWindow() }
		if let t = nativeTodo, t.enabled, t.tabs.items.contains(where: { $0.t == "questions" }) { return t.choose("questions") }
		web.evaluateJavaScript("window.GarrickQuestions && window.GarrickQuestions.open()")
	}

	func questionsItem() -> NSMenuItem? {
		guard let title = questionsTitle() else { return nil }
		let item = NSMenuItem(title: title, action: #selector(openQuestions(_:)), keyEquivalent: "")
		item.identifier = NSUserInterfaceItemIdentifier("questions")
		item.target = self
		show(item, symbol("questionmark.bubble"))
		item.toolTip = "Opens the Context tab"
		return item
	}
}
