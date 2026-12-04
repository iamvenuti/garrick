// The one adapter the app's native Overview lists read launch preferences, counts and feedback through (0.90.0).
// It reads the one owner of what the surfaces share (AppShared.swift): the launchers that are on and installed, the default way and whether the
// note is offered, the inbox's and the waiting sessions' counts, and a line of feedback through the one path the app has for it. The lists never
// read those themselves, so this is the only file that changes when that owner does.
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import AppKit

struct OverviewShared {
	weak var app: StatusApp?

	// The launchers switched on and installed, in the card's order.
	var launchers: [String] { sharedState.launch.launchers }
	// The way a plain click opens a row: "note" or a launcher.
	var defaultWay: String { sharedState.launch.def }
	// Whether the note is offered as a way.
	var noteOffered: Bool { sharedState.launch.note }

	// What waits: the inbox's items and the sessions stopped on a question or an approval.
	var inboxCount: Int { sharedState.counts.inbox }
	var waitingCount: Int { sharedState.counts.waiting }

	// A line of feedback: the owner's own path, which also draws it in the page.
	func say(_ text: String) { app?.toast(text, alsoNotify: false) }

	// Told when the launch choices or the counts change, so the lists draw them without a poll.
	func watch(_ redraw: @escaping () -> Void) { sharedState.watch("overview-lists", [.launch, .counts], redraw) }
}
