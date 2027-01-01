// The number on the Dock icon (0.117.0, #1085): how many to-dos need you, one total for the zones you chose, off until you turn it on.
// The helper counts each zone (`badge` in the `todo` document, view_todo.py); this file adds up the zones, takes out what is ticked and not saved yet, and
// writes the total on the icon. Where it cannot be sure it shows no number: a smaller one would look like good news. The choices are the app's own defaults.
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import AppKit
import Combine
import SwiftUI
import UserNotifications

// The choice, what it counts, whether the icon stays, and the zones left out (this workspace's: a zone added later is counted).
let kDockNumber = "dockNumber", kDockCounts = "dockCounts", kDockKeep = "dockKeep", kDockOut = "dockZonesOut." + liveScope

// Whether the icon stays in the Dock with every window shut: only with the number on, since it is a choice of the number's.
func dockKeeps() -> Bool { defaults.bool(forKey: kDockNumber) && defaults.bool(forKey: kDockKeep) }

// What a closed window, a click on the icon and a start do with the icon. With `keeps` false each is what 0.116.0 did.
enum DockRules {
	static func quits(resident: Bool, keeps: Bool) -> Bool { !resident && !keeps }                                     // the last window closed
	static func iconGoes(resident: Bool, keeps: Bool) -> Bool { resident && !keeps }                                   // the main window closed, or another over it
	static func staysShut(resident: Bool, keeps: Bool) -> Bool { resident || keeps }                                   // a start at login leaves the window shut
	static func opens(anyWindow: Bool, mainWindow: Bool, keeps: Bool) -> Bool { !anyWindow || (keeps && !mainWindow) }  // a click on the icon opens the main window
}

final class DockBadge: ObservableObject {
	@Published private(set) var label: String?         // what the icon shows; nil for no badge
	@Published private(set) var says = ""              // the same in words, for Settings and VoiceOver
	@Published private(set) var fault = false          // a place that cannot be read, or macOS, took the number away: Settings shows `says` as a fault
	@Published private(set) var zones: [String] = []   // the zones there are to choose from
	weak var todo: NativeTodo?
	var answeredBy = -1                                // the start of the helper that sent the list on show
	var driveAnswered: Bool?, driveDay: String?        // --drive: whether the helper has answered, and the day it is
	private var watching: Set<AnyCancellable> = []
	private(set) var leave = BadgeLeave.unanswered     // whether macOS draws the number (AppPermission.swift)
	private var followed = false, asking = false, looks = 0
	private(set) var drawnAgain = 0                    // --drive: how often the number was set again on the icon

	var on: Bool { defaults.bool(forKey: kDockNumber) }
	var counts: String { defaults.string(forKey: kDockCounts) == "every" ? "every" : "today" }
	var out: Set<String> { Set(defaults.stringArray(forKey: kDockOut) ?? []) }
	static let meaning = ["today": "late or due today, or a chase day that has come", "every": "every open to-do, without those that wait on someone"]

	func watch(_ native: NativeTodo) {
		todo = native
		// The list and a box as clicked: both are read again once the change is in.
		native.todo.$overrides.sink { [weak self] _ in DispatchQueue.main.async { self?.refresh() } }.store(in: &watching)
		native.todo.$zones.sink { [weak self] _ in DispatchQueue.main.async { self?.refresh() } }.store(in: &watching)
		// Midnight, also one slept through, and a clock or a time zone that was changed: the number of the old day goes at once, and the helper is asked for the new one.
		for name in [Notification.Name.NSCalendarDayChanged, .NSSystemClockDidChange, .NSSystemTimeZoneDidChange] {
			NotificationCenter.default.publisher(for: name).receive(on: DispatchQueue.main).sink { [weak self] _ in self?.dayChanged() }.store(in: &watching)
		}
		refresh()
	}

	private(set) var daysTold = 0                      // --drive: how often a change of day was acted on

	func dayChanged() {
		guard on else { return }                       // with the number off a change of day does nothing here, as in 0.116.0
		daysTold += 1
		NSTimeZone.resetSystemTimeZone()
		refresh()
		todo?.app?.liveSend(["type": "reread", "documents": ["todo"]])
	}

	var day: String {
		if let driveDay { return driveDay }
		let f = DateFormatter()
		f.locale = Locale(identifier: "en_US_POSIX")
		f.calendar = Calendar(identifier: .gregorian)
		f.timeZone = .autoupdatingCurrent
		f.dateFormat = "yyyy-MM-dd"
		return f.string(from: Date())
	}

	// Whether the list on show is what this start of the helper sent.
	var answered: Bool { (driveAnswered ?? (helper.running && answeredBy == helper.token)) && todo?.haveDocument == true && todo?.todoUnread == false }

	// A zone left out that is there no more, renamed or removed, is forgotten, so a later zone of that name is counted. Only the helper's own whole list
	// says so: with no answer, no counts or no zone at all the choice stays.
	func forgetGone() {
		guard on, answered, let there = todo?.todo.badge?.keys, !there.isEmpty else { return }
		let left = out.intersection(there)
		if left != out { keep(left) }
	}

	func keep(_ left: Set<String>) {
		if left.isEmpty { defaults.removeObject(forKey: kDockOut) } else { defaults.set(left.sorted(), forKey: kDockOut) }
	}

	// Why a zone has no number, in words: the helper names the place as a path, and no path is on the page.
	static func cannot(_ place: String, _ zone: String) -> String {
		if place.isEmpty { return "Garrick cannot read all of \(zone)." }
		if place == "Todo.md" { return "Garrick cannot read the to-do list of \(zone)." }
		if !place.hasSuffix(".md") { return "Garrick cannot read a folder in \(zone)." }
		return "Garrick cannot read the note \((place as NSString).lastPathComponent.dropLast(3)) in \(zone)."
	}

	// The total, or why there is none.
	func total() -> (n: Int?, why: String) {
		guard let todo, driveAnswered ?? (helper.running && answeredBy == helper.token), todo.haveDocument else {
			return (nil, todo?.todoUnread == true ? "Garrick cannot read your to-dos." : "Garrick has not read your to-dos yet.")
		}
		if todo.todoUnread || (todo.outbox && !todo.todo.outboxRead) { return (nil, "Garrick cannot read your to-dos.") }
		guard let read = todo.todo.badge else { return (nil, "Update this workspace to get the number.") }
		guard todo.todo.today == day else { return (nil, "Garrick is reading your to-dos for today.") }
		let chosen = read.keys.filter { !out.contains($0) }.sorted()
		if chosen.isEmpty { return (nil, "No zone is ticked.") }
		var n = 0
		for z in chosen {
			guard let count = (read[z] as? [String: Any])?[counts] as? Int else { return (nil, DockBadge.cannot(todo.todo.unreadPlaces[z] ?? "", z)) }
			n += count
		}
		// A tick on its way, or one that waits for the server, counts as the box shows it: gone at once, and back when it is refused.
		for z in todo.todo.zones where chosen.contains(z.name) {
			n -= z.groups.flatMap { $0.rows }.filter { $0.badge.contains(counts) && todo.todo.shownDone($0) }.count
			n += z.done.filter { $0.badge.contains(counts) && !todo.todo.shownDone($0) }.count
		}
		return (max(0, n), "")
	}

	// The number went on or off, in Settings or as the app starts with it on: on, macOS is asked; off, nothing is asked and its answer is forgotten.
	private func follow() {
		guard on != followed else { return }
		followed = on
		leave = .unanswered
		looks += 1                                     // an answer still on its way is not for this one
		guard on else { return }
		asking = true
		askMacOS { [weak self] granted in
			self?.asking = false
			self?.look(granted: granted)
		}
		look()
	}

	// What macOS allows now: read at the start, when the number goes on, and when the app becomes active, since System Settings may have changed it.
	// Right after a yes that the settings do not show yet (`granted`, and alerts alone), it is read once more a second later, before a refusal is said.
	func look(granted: Bool = false) {
		guard on else { return }
		looks += 1
		let mine = looks
		notices.read { [weak self] said in
			guard let self, self.on, mine == self.looks else { return }
			if granted, said == .notCovered { return DispatchQueue.main.asyncAfter(deadline: .now() + 1) { self.look() } }
			// A permission for alerts alone is no refusal while the request for the badge is out.
			let now = said == .notCovered && self.asking ? .unanswered : said
			guard now != self.leave else { return }
			self.leave = now
			self.refresh()
			if now == .allowed { self.again() }        // macOS draws a number only when it is set after the yes
		}
	}

	static let refusal = "macOS does not let Garrick show a number. Allow it in System Settings, Notifications, Garrick: Badge application icon."

	static let silent = "macOS has not said yet whether Garrick may show a number.", open = "Allow Garrick's notifications when macOS asks."
	var unsaid: Bool { says == DockBadge.silent || says == DockBadge.open }        // words that must be read, and no fault: Settings draws them in the lede's ink

	// The row's words with the number on. A refusal comes first: it is the one the person can act on, and no other repair brings the number while it stands.
	func words(_ n: Int?, _ why: String) -> String {
		if leave.no { return DockBadge.refusal }
		guard let n else { return why + " There is no number now." }
		switch leave {
		case .unanswered: return DockBadge.silent
		case .notAsked: return DockBadge.open
		case .allowed: return n == 0 ? "Nothing to count now, so there is no number." : "Now \(n): " + DockBadge.meaning[counts]! + "."
		default: return "Garrick cannot tell whether macOS shows the number."
		}
	}

	func refresh() {
		follow()
		let names = (todo?.todo.badge.map { Array($0.keys) } ?? []).sorted()
		if names != zones { zones = names }
		forgetGone()
		let (n, why) = on ? total() : (nil, "")
		let words = on ? words(n, why) : "How many to-dos need you, on Garrick's icon."
		if words != says { says = words }
		let broken = on && leave.no || why.hasPrefix("Garrick cannot read")
		if broken != fault { fault = broken }
		let text = n.flatMap { $0 > 0 ? String($0) : nil }
		if text != label { label = text }
		if NSApp.dockTile.badgeLabel != text { NSApp.dockTile.badgeLabel = text }
	}

	// The icon came back to the Dock: macOS draws its badge again only when it is set again.
	func again() {
		guard let label else { return }
		drawnAgain += 1
		NSApp.dockTile.badgeLabel = nil
		NSApp.dockTile.badgeLabel = label
	}

	func set(_ request: [String: Any]) {
		if let v = request["docknumber"] as? Bool { defaults.set(v, forKey: kDockNumber) }
		if let v = request["dockcounts"] as? String { defaults.set(v == "every" ? "every" : "today", forKey: kDockCounts) }
		if let v = request["dockkeep"] as? Bool { defaults.set(v, forKey: kDockKeep) }
		if let z = request["dockzone"] as? String, let v = request["on"] as? Bool {
			var left = out
			if v { left.remove(z) } else { left.insert(z) }
			keep(left)
		}
		objectWillChange.send()
		if request["docknumber"] as? Bool == true { NSTimeZone.resetSystemTimeZone() }       // a day that changed while the number was off was not followed
		refresh()
		if on, let todo, todo.haveDocument, todo.todo.today != day { todo.app?.liveSend(["type": "reread", "documents": ["todo"]]) }
	}

	// What --drive reads: the icon's own label, what Settings says, and each rule of the icon with the choice as it is.
	func state() -> [String: Any] {
		var rules: [String: Any] = [:]
		for resident in [true, false] {
			rules[resident ? "menu" : "nomenu"] = ["quits": DockRules.quits(resident: resident, keeps: dockKeeps()), "iconGoes": DockRules.iconGoes(resident: resident, keeps: dockKeeps()),
			                                       "staysShut": DockRules.staysShut(resident: resident, keeps: dockKeeps())]
		}
		let stand = notices as? StandInNotices
		return ["leave": leave.rawValue, "asked": stand?.asked ?? [], "sent": stand?.sent ?? [], "standIn": stand != nil, "drawnAgain": drawnAgain, "badge": NSApp.dockTile.badgeLabel ?? "", "says": says, "fault": fault, "zones": zones, "out": out.sorted(), "on": on, "counts": counts, "daysTold": daysTold, "keeps": dockKeeps(), "rules": rules,
		        "opens": ["none": DockRules.opens(anyWindow: false, mainWindow: false, keeps: dockKeeps()), "other": DockRules.opens(anyWindow: true, mainWindow: false, keeps: dockKeeps()),
		                  "main": DockRules.opens(anyWindow: true, mainWindow: true, keeps: dockKeeps())],
		        "policy": NSApp.activationPolicy() == .regular ? "regular" : NSApp.activationPolicy() == .accessory ? "accessory" : "prohibited"]
	}
}

let dockBadge = DockBadge()

extension StatusApp {
	// The icon leaves the Dock with the last window, unless it was asked to stay.
	func leaveDock() { if DockRules.iconGoes(resident: true, keeps: dockKeeps()) { NSApp.setActivationPolicy(.accessory) } }

	// --drive: `dock` says what the icon shows and what the app would do with it. `answered` and `day` stand in for the helper and the date, `clear` forgets them and
	// the choices, `close` closes the main window as a person's click does, `day` with `changed` is midnight. `macos` is what the stand-in for macOS answers from now on,
	// `active` the app coming forward (no activation), `notice` a notice to send, and `table` says what each answer of macOS is read as.
	func driveDock(_ op: String, _ command: [String: Any], _ id: Any) -> Bool {
		guard op == "dock" else { return false }
		if command["clear"] as? Bool == true {
			for k in [kDockNumber, kDockCounts, kDockKeep, kDockOut] { defaults.removeObject(forKey: k) }
			dockBadge.driveAnswered = nil
			dockBadge.driveDay = nil
			(notices as? StandInNotices)?.forget(.allowed)
			dockBadge.objectWillChange.send()
		}
		if let v = command["answered"] as? Bool { dockBadge.driveAnswered = v }
		if let v = command["day"] as? String { dockBadge.driveDay = v }
		if let v = (command["macos"] as? String).flatMap(BadgeLeave.init) { (notices as? StandInNotices)?.leave = v }
		if let v = command["set"] as? [String: Any] { setting(v) }
		if command["active"] as? Bool == true { applicationDidBecomeActive(Notification(name: NSApplication.didBecomeActiveNotification)) }
		if let v = command["notice"] as? String { notify(v) }
		if command["close"] as? Bool == true { windowWillClose(Notification(name: NSWindow.willCloseNotification)) }
		if command["changed"] as? Bool == true { dockBadge.dayChanged() } else { dockBadge.refresh() }
		var said = dockBadge.state()
		said["id"] = id
		if command["table"] as? Bool == true {
			said["table"] = (0...5).map { s in (0...3).map { b in
				BadgeLeave.of(UNAuthorizationStatus(rawValue: s) ?? .notDetermined, UNNotificationSetting(rawValue: b) ?? .notSupported).rawValue } }
		}
		said["windowShown"] = defaults.object(forKey: kWindowShown) as? Bool ?? true
		driveSay(said)
		return true
	}
}

// Settings, Opening work: the row, and its three choices under it once it is on. The choices are part of the row and no rows of their own.
struct DockRowsView: View {
	@ObservedObject var m: SettingsModel
	@ObservedObject var b = dockBadge
	static let kinds = [("today", "What needs you today", "Late or due today, and people whose chase day has come."), ("every", "Every open to-do", "Without the lines that wait on someone.")]
	static let title = "Show a number on the Dock icon"

	var body: some View {
		SRow("dock-number", DockRowsView.title, hint: b.says, help: "One total for the zones you choose. It never says which zone it comes from, and it is not there at zero.", bad: b.fault, soft: b.unsaid) {
			Check(id: "dock-number", label: DockRowsView.title + ". " + b.says, on: b.on) { m.tell(["docknumber": $0]) }
		}
		if b.on {
			VStack(alignment: .leading, spacing: 10) {
				part("What it counts", "dock-counts") {
					ForEach(DockRowsView.kinds, id: \.0) { k in
						Radio(id: "dock-counts-" + k.0, title: k.1, line: k.2, on: b.counts == k.0) { m.tell(["dockcounts": k.0]) }
					}
				}
				part("Zones", "dock-zones") {
					ForEach(b.zones, id: \.self) { z in
						tick("dock-zone-" + z, z, "", say: "Count \(z)", on: !b.out.contains(z)) { m.tell(["dockzone": z, "on": $0]) }
					}
				}
				tick("dock-keep", "Keep Garrick in the Dock", "Without this, the icon and its number go away when you close the window.", say: "Keep Garrick in the Dock", on: defaults.bool(forKey: kDockKeep)) {
					m.tell(["dockkeep": $0])
				}
			}.padding(.leading, 24).padding(.vertical, 6)
		}
	}

	func part<C: View>(_ title: String, _ id: String, @ViewBuilder _ content: () -> C) -> some View {
		VStack(alignment: .leading, spacing: 4) {
			Text(title).font(PageMeasure.font(PageMeasure.meta, .semibold)).foregroundColor(PageMeasure.soft).accessibilityIdentifier("set-" + id)
			content()
		}
	}

	func tick(_ id: String, _ title: String, _ line: String, say: String, on: Bool, _ set: @escaping (Bool) -> Void) -> some View {
		HStack(alignment: .top, spacing: 8) {
			Check(id: id, label: line.isEmpty ? say : say + ". " + line, on: on, set: set)
			VStack(alignment: .leading, spacing: 1) {
				Text(verbatim: title).font(PageMeasure.font(PageMeasure.meta, .semibold))
				if !line.isEmpty { Text(line).font(PageMeasure.font(PageMeasure.meta)).foregroundColor(PageMeasure.muted).fixedSize(horizontal: false, vertical: true) }
			}
		}
	}
}
