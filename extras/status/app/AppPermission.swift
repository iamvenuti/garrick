// What macOS allows Garrick to show: its notices, and the number on its Dock icon (0.118.0, #1090). The one place in the app that asks macOS for a permission,
// so that no request leaves out what another one needs. Only MacNotices reaches the notification centre, and a test, a check or a scratch app gets a stand-in.
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import AppKit
import UserNotifications

// Whether macOS draws the number. `unanswered`: it has not said yet. `notAsked`: its question is open. `refused`: no notices at all. `badgesOff`: *Badge application icon*
// is off. `notCovered`: the permission it holds is for alerts alone, as up to 0.117.0. `unknown`: an answer this app does not know, so it claims nothing.
enum BadgeLeave: String, CaseIterable {
	case unanswered, notAsked, allowed, refused, badgesOff, notCovered, unknown

	static func of(_ status: UNAuthorizationStatus, _ badge: UNNotificationSetting) -> BadgeLeave {
		switch status {
		case .notDetermined: return .notAsked
		case .denied: return .refused
		case .authorized, .provisional:
			switch badge {
			case .enabled: return .allowed
			case .disabled: return .badgesOff
			case .notSupported: return .notCovered
			@unknown default: return .unknown
			}
		default: return .unknown        // `ephemeral` is not on a Mac
		}
	}

	var no: Bool { self == .refused || self == .badgesOff || self == .notCovered }
}

protocol Notices: AnyObject {
	func ask(_ options: UNAuthorizationOptions, _ done: @escaping (Bool) -> Void)        // `done` on the main queue, and only once the person has answered
	func read(_ done: @escaping (BadgeLeave) -> Void)
	func send(_ text: String)
}

private final class MacNotices: Notices {
	private var center: UNUserNotificationCenter { UNUserNotificationCenter.current() }

	func ask(_ options: UNAuthorizationOptions, _ done: @escaping (Bool) -> Void) {
		center.requestAuthorization(options: options) { granted, _ in DispatchQueue.main.async { done(granted) } }
	}

	func read(_ done: @escaping (BadgeLeave) -> Void) {
		center.getNotificationSettings { s in
			let leave = BadgeLeave.of(s.authorizationStatus, s.badgeSetting)
			DispatchQueue.main.async { done(leave) }
		}
	}

	func send(_ text: String) {
		let note = UNMutableNotificationContent()
		note.title = "Garrick"
		note.body = text
		center.add(UNNotificationRequest(identifier: UUID().uuidString, content: note, trigger: nil))
	}
}

// The stand-in: it answers what a case tells it to, and keeps what was asked for and sent. Like macOS, it holds an answer back until there is one.
final class StandInNotices: Notices {
	private(set) var asked: [[String]] = []
	private(set) var sent: [String] = []
	private var asks: [(Bool) -> Void] = [], reads: [(BadgeLeave) -> Void] = []
	var leave: BadgeLeave { didSet { answer() } }

	init(_ leave: BadgeLeave) { self.leave = leave }

	func ask(_ options: UNAuthorizationOptions, _ done: @escaping (Bool) -> Void) {
		asked.append((options.contains(.alert) ? ["alert"] : []) + (options.contains(.badge) ? ["badge"] : []) + (options.subtracting([.alert, .badge]).isEmpty ? [] : ["more"]))
		asks.append(done)
		answer()
	}

	func read(_ done: @escaping (BadgeLeave) -> Void) { reads.append(done); answer() }
	func send(_ text: String) { sent.append(text) }

	func forget(_ leave: BadgeLeave) { asks = []; reads = []; asked = []; sent = []; self.leave = leave }

	private func answer() {
		DispatchQueue.main.async { [self] in
			guard leave != .unanswered else { return }
			let now = leave
			let r = reads
			reads = []
			r.forEach { $0(now) }
			guard now != .notAsked else { return }
			let a = asks
			asks = []
			a.forEach { $0(now != .refused) }
		}
	}
}

// A scratch app run by hand is no case and may not ask either: its row says that macOS has not answered.
private let scratchApp = (Bundle.main.bundleIdentifier ?? "").hasSuffix(".scratch")
private func driveLeave() -> BadgeLeave {
	guard driving else { return .unanswered }
	let args = CommandLine.arguments
	return args.firstIndex(of: "--macos").flatMap { $0 + 1 < args.count ? BadgeLeave(rawValue: args[$0 + 1]) : nil } ?? .allowed
}
let notices: Notices = checking || scratchApp ? StandInNotices(driveLeave()) : MacNotices()

// The one request. With the number on it is for alerts and badges, also where a notice asks, so that a notice never asks for less than the number needs;
// with the number off it is for alerts alone, as before.
func askMacOS(_ done: @escaping (Bool) -> Void) { notices.ask(dockBadge.on ? [.alert, .badge] : [.alert], done) }
