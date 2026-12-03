// The one adapter the app's native Overview lists read launch preferences, counts and feedback through (0.90.0).
// Today it reads the app's own sources: the menu the page last said (the launchers that are on and installed, the default way, whether the note
// is offered, the inbox's count), the minute watch's waiting sessions, and the toast. The lists never read those themselves, so the day the one
// owner of what the surfaces share replaces them, this file is the only one that changes.
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import AppKit

struct OverviewShared {
	weak var app: StatusApp?

	private var menu: [String: Any] { app?.menuState ?? [:] }

	// The launchers switched on and installed, in the card's order.
	var launchers: [String] { menu["launchers"] as? [String] ?? [] }
	// The way a plain click opens a row: "note" or a launcher.
	var defaultWay: String { menu["def"] as? String ?? "note" }
	// Whether the note is offered as a way.
	var noteOffered: Bool { menu["note"] as? Bool != false }

	// What waits: the inbox's items and the sessions stopped on a question or an approval.
	var inboxCount: Int { ((menu["data"] as? [String: Any])?["intake"] as? [String: Any])?["c"] as? Int ?? 0 }
	var waitingCount: Int { app?.waitingRows.count ?? 0 }

	// A line of feedback: the one path the app has for it.
	func say(_ text: String) { app?.toast(text, alsoNotify: false) }
}
