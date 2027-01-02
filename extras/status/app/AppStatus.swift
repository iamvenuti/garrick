// The Status tab the app draws (0.93.1, T2): the scheduled jobs, the assistant's calls, the check, the repositories and the wikis, from the helper's `status` document
// (core view_status.document). Same words as the page's Status tab, which the contract test tests/test_contract_status.py holds the document to value by value. The page's own
// tab is hidden while the app draws this one (status.py: `appstatus`) and is the page's again whenever the app does not draw it: no readable document, the helper gone, a browser.
//
// 0.94.0 (#846): the page's job and pill icons, Repositories as the page's tiles two to a row, and the cards in the page's order.
//
// Two buttons act, and each sends the page's own request through the one owner of what is in flight (AppActions.swift): *Run now* sends {"verb":"run","job":name}, and *Fix* sends
// {"verb":"fix","zone":Z,"file":F}, as the document gives it. Nothing here writes: page_action.py does, and its reply asks the helper for the document again.
//
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import AppKit
import SwiftUI

typealias StJSON = [String: Any]

// MARK: where a view is drawn (the drive reads it; a person never sees it)

struct StMark: Equatable { var rect: CGRect; var text: String }

struct StMarkKey: PreferenceKey {
	static var defaultValue: [String: StMark] = [:]
	static func reduce(value: inout [String: StMark], nextValue: () -> [String: StMark]) { value.merge(nextValue()) { $1 } }
}

extension View {
	func stMark(_ id: String, _ text: String = "") -> some View {
		background(GeometryReader { g in Color.clear.preference(key: StMarkKey.self, value: id.isEmpty ? [:] : [id: StMark(rect: g.frame(in: .named("status")), text: text)]) })
	}
}

// Where each card's top is in the tab's content, for the drive to compare with how far the tab is scrolled (the L4 case).
struct StCardTopKey: PreferenceKey {
	static var defaultValue: [String: CGFloat] = [:]
	static func reduce(value: inout [String: CGFloat], nextValue: () -> [String: CGFloat]) { value.merge(nextValue()) { $1 } }
}

// MARK: the model

final class StatusModel: ObservableObject {
	@Published var doc: StJSON = [:]
	@Published var scrollTarget: String?          // the card the tab scrolls to: an Overview row that leads to a card of this tab (0.95.0, L4)
	var scrolledTo: [String] = []                 // --drive: the cards it scrolled to, in order
	var cardTops: [String: CGFloat] = [:]         // --drive: each card's top in the tab's content
	@Published var readable = false
	// "Show everything" (#1074): off, only what needs attention is drawn. Kept across starts; the key is there only while the switch is on. The switch it replaces, "Only what
	// needs attention", kept a key of its own only while it was on, so no key tells a person who turned it off from one who never touched it: that key is not read.
	@Published var everything: Bool = defaults.bool(forKey: "status.everything") {
		didSet { if everything { defaults.set(true, forKey: "status.everything") } else { defaults.removeObject(forKey: "status.everything") } }
	}
	@Published var led: Set<String> = []          // the cards a link or a row elsewhere led to: drawn whole until the tab is left, whatever the switch says
	@Published var badge: (n: String, words: String)? = ("", "")          // the tab's own number and its words, as the tab row shows them; nil: the helper could not count
	@Published var open: Set<String> = []     // the jobs whose panel is open
	@Published var shut: Set<String> = []     // the cards folded shut
	@Published var busy: Set<String> = []     // the requests sent and not yet answered, by key
	@Published var contextTab = false         // the page has a Context tab: the findings are there, and this tab does not draw the check
	@Published var checkNotRun = false        // the duty that runs the check said it did not run (L4): the page's words under the Checks card, until a run keeps a result
	@Published var changes: Set<String> = []  // the repositories whose changed files are listed
	@Published var copied = ""                // the repository whose folder's path was just copied: its button says so for a moment
	@Published var noLock = ""                // the helper's sentence when the disk refuses file locks, so no duty ran (M3): said at the top of the tab, in the helper's words
	var notRunSince: Double? = 0.0            // the kept result's time when the line went up, or nil when no document was held then (N1): the first document sets it and takes nothing away; a document whose check is newer than that has been through a run that kept a result (M1)
	var oldFrom: String { doc["from"] as? String ?? "" }          // the day an old release is from, while nobody looks for newer ones (#1081)
	var checkRelease: (() -> Void)?           // *Check now* on that line: About's own Check now, in Settings
	var tellRelease: (() -> Void)?            // *Tell me when one is out*: About's own box
	var send: ((StJSON) -> Bool)?             // false: the one owner of what is in flight turned the request away, so no reply will come
	var sent: [StJSON] = []                   // --drive: what was sent
	var revealed: [StJSON] = []               // --drive: the rows *Show both* asked Finder to show
	var reveal: ((StJSON) -> Void)?
	var openFile: ((String) -> Void)?         // a log or a wiki page, by its path in the workspace or its full path: the app's own way of opening a link
	var copyText: ((String) -> Void)?
	var opened: [String] = []                 // --drive: what a link asked to open
	var clipboard: [String] = []              // --drive: what a button asked to copy
	var marks: [String: StMark] = [:]         // --drive: where each named view is drawn, from the top of the pane

	// The cards the tab draws, in the page's order (status.py `machinery`: the left column's cards, then the right's).
	var cards: [String] {
		let all = ["jobs"] + (calls != nil ? ["calls"] : []) + (!contextTab && check != nil ? ["checks"] : []) + ["repos", "wikis"]
		return stride(from: 0, to: all.count, by: 2).map { all[$0] } + stride(from: 1, to: all.count, by: 2).map { all[$0] }
	}

	// MARK: only what needs attention (#1074)

	// What the helper says beside the rows: when Garrick looked, and a line for each thing it cannot tell. A helper from before 0.116.0 sends none: then every card is
	// drawn as it was, with no switch, and the tab never says "All good.".
	var look: StJSON? { part("look") }
	var filtered: Bool { look != nil && !everything }

	// Whether a row is drawn while the switch is off. A job that has never run is not fine and not failed: it is drawn, so the tab does not call it good.
	func wants(job: StJSON) -> Bool { !stFlag(job, "ok") || stText(job, "state") == "none" }
	func wants(call: StJSON) -> Bool { !stFlag(call, "ok") }
	func wants(repo: StJSON) -> Bool { !stFlag(repo, "ok") }
	func wants(wiki: StJSON) -> Bool { !(wiki["ok"] as? Bool ?? false) }

	// Whether a card draws only the rows above: not with the switch on, and not on a card a link led to.
	func only(_ card: String) -> Bool { filtered && !led.contains(card) }

	// Whether a card has anything that needs attention, or anything it could not read.
	func needs(_ card: String) -> Bool {
		switch card {
		case "jobs": return !stText(jobs, "note").isEmpty || (rows("garrick") + rows("yours")).contains { wants(job: $0) }
		case "calls":
			let c = calls ?? [:]
			return (c["rows"] as? [StJSON] ?? []).contains { wants(call: $0) } || (c["meters"] as? [StJSON] ?? []).contains { !stText($0, "kind").isEmpty }
		case "checks": return checkNotRun || stText(check ?? [:], "state") != "clear" || lines.contains { stText($0, "id").hasPrefix("check") }
		case "repos": return repos.isEmpty || !drift.isEmpty || repos.contains { wants(repo: $0) }
		default: return wikis.isEmpty || wikis.contains { wants(wiki: $0) }
		}
	}

	var lines: [StJSON] { look?["lines"] as? [StJSON] ?? [] }
	// The lines drawn on the tab itself: what a card says is left to the card.
	var said: [StJSON] { filtered ? lines.filter { !(cards.contains("checks") && stText($0, "id").hasPrefix("check")) } : [] }
	var drawn: [String] { cards.filter { !only($0) || needs($0) } }

	// The tab's number counts something no card here draws (a newer Garrick, the deny list): said in the number's own words, never "All good.".
	var elsewhere: String {
		guard look != nil, lines.isEmpty, noLock.isEmpty, !checkNotRun, !cards.contains(where: { needs($0) }) else { return "" }
		guard let badge else { return "Garrick could not count what needs attention." }
		return badge.n.isEmpty ? "" : badge.words + ". The Overview says what."
	}
	var allGood: Bool {
		look != nil && !looked.isEmpty && lines.isEmpty && noLock.isEmpty && !checkNotRun && !cards.contains { needs($0) } && elsewhere.isEmpty
	}

	// When Garrick looked: the time the document gives, never the time it is drawn.
	var looked: String {
		let read = DateFormatter()
		read.locale = Locale(identifier: "en_US_POSIX")
		read.dateFormat = "yyyy-MM-dd'T'HH:mm:ss"
		guard let at = read.date(from: stText(look ?? [:], "at")) else { return "" }
		read.dateFormat = Calendar.current.isDateInToday(at) ? "HH:mm" : "d MMM 'at' HH:mm"
		return "Garrick last looked " + (Calendar.current.isDateInToday(at) ? "today at " : "on ") + read.string(from: at) + "."
	}

	// A link, a notice or a row elsewhere that leads to a card of this tab: the card is drawn whole, whatever the switch says, and the tab goes to it.
	func lead(_ card: String) {
		led.insert(card)
		scrollTarget = card
	}

	func part(_ key: String) -> StJSON? { doc[key] as? StJSON }
	var jobs: StJSON { part("jobs") ?? [:] }
	var calls: StJSON? { part("calls") }
	var check: StJSON? { part("check") }
	var repos: [StJSON] { doc["repos"] as? [StJSON] ?? [] }
	var wikis: [StJSON] { doc["wikis"] as? [StJSON] ?? [] }
	var drift: [StJSON] { doc["drift"] as? [StJSON] ?? [] }       // published files that differ from their shared copy
	func rows(_ key: String) -> [StJSON] { jobs[key] as? [StJSON] ?? [] }

	func key(for request: StJSON) -> String {
		if request["verb"] as? String == "run" { return "run:" + (request["job"] as? String ?? "") }
		return "fix:" + (request["zone"] as? String ?? "") + "/" + (request["file"] as? String ?? "")
	}

	// A press on *Run now* or *Fix*: the page's own request, once; a second press while the first has no answer sends nothing.
	func press(_ request: StJSON) {
		let k = key(for: request)
		guard !busy.contains(k) else { return }
		sent.append(request)
		busy.insert(k)                                       // first, so a reply given while the send runs takes it out again
		if !(send?(request) ?? false) { busy.remove(k) }     // a refused one leaves the button as it was
	}

	// *Not now* beside the text on a missing backup or nightly job (#1057): kept in the workspace's settings, so it stays away after an update.
	func notNow() {
		guard !busy.contains("jobs-note") else { return }
		let request: StJSON = ["verb": "jobs-note-hide"]
		sent.append(request)
		busy.insert("jobs-note")
		if !(send?(request) ?? false) { busy.remove("jobs-note") }
	}

	// *Show both*: the page's request, {zone, project, thread, file}, as its button posts it to the host.
	func showBoth(_ request: StJSON) {
		revealed.append(request)
		if driving { return }                  // a case records the request and opens no Finder window
		reveal?(request)
	}

	func replied(_ request: StJSON, _ reply: StJSON) {
		let verb = request["verb"] as? String ?? ""
		if verb == "jobs-note-hide" { busy.remove("jobs-note"); return }
		guard verb == "run" || verb == "fix" else { return }
		busy.remove(key(for: request))
	}

	// A log or a page: the link goes the way every link goes (follow), and a case records it and opens nothing.
	func open(_ path: String) {
		guard !path.isEmpty else { return }
		opened.append(path)
		if driving { return }
		openFile?(path)
	}

	// The folder's path, for the person to paste where they need it: nothing is written, and a case never touches the clipboard.
	func copyFolder(_ name: String, _ path: String) {
		let full = path.hasPrefix("/") ? path : (path.isEmpty ? workspace.path : workspace.path + "/" + path)
		clipboard.append(full)
		copied = name
		if !driving { copyText?(full) }
		DispatchQueue.main.asyncAfter(deadline: .now() + 3) { [weak self] in if self?.copied == name { self?.copied = "" } }
	}

	func toggle(_ job: String) { if open.contains(job) { open.remove(job) } else { open.insert(job) } }
	func fold(_ card: String) { if shut.contains(card) { shut.remove(card) } else { shut.insert(card) } }

	var failed: Int { jobs["failed"] as? Int ?? 0 }
	var late: Int { jobs["late"] as? Int ?? 0 }
}

func stText(_ d: StJSON, _ key: String) -> String { d[key] as? String ?? "" }
func stFlag(_ d: StJSON, _ key: String) -> Bool { d[key] as? Bool ?? false }
func stNumber(_ d: StJSON, _ key: String) -> Double { (d[key] as? NSNumber)?.doubleValue ?? 0 }

// The page's colours for a state (status.py CSS: --good, --warning, --critical, --none and their washes), one for the light theme and one for the dark one.
func stAdaptive(_ light: (CGFloat, CGFloat, CGFloat, CGFloat), _ dark: (CGFloat, CGFloat, CGFloat, CGFloat)) -> Color {
	Color(NSColor(name: nil) { a in
		let c = a.bestMatch(from: [.aqua, .darkAqua]) == .darkAqua ? dark : light
		return NSColor(red: c.0 / 255, green: c.1 / 255, blue: c.2 / 255, alpha: c.3)
	})
}

enum StInk {
	static var good: Color { stAdaptive((29, 122, 58, 1), (111, 207, 138, 1)) }
	static var warning: Color { stAdaptive((154, 91, 0, 1), (232, 169, 58, 1)) }
	static var critical: Color { stAdaptive((180, 47, 47, 1), (240, 138, 138, 1)) }
	static var muted: Color { stAdaptive((107, 105, 99, 1), (162, 159, 151, 1)) }          // --muted: the ring of a job that has not run
	static var ink2: Color { stAdaptive((69, 68, 63, 1), (207, 204, 196, 1)) }             // --ink2: the waiting pill's word
	static var sunk: Color { stAdaptive((239, 237, 231, 1), (20, 20, 19, 1)) }             // --sunk: the waiting pill's ground
	static var accentInk: Color { stAdaptive((255, 255, 255, 1), (15, 15, 14, 1)) }        // --accent-ink: a mark drawn on a filled icon
	static var raise: Color { stAdaptive((255, 255, 255, 1), (34, 33, 32, 1)) }            // --raise: a repository's tile
	static var goodWash: Color { stAdaptive((29, 122, 58, 0.10), (111, 207, 138, 0.12)) }
	static var warningWash: Color { stAdaptive((196, 128, 10, 0.13), (232, 169, 58, 0.13)) }
	static var criticalWash: Color { stAdaptive((180, 47, 47, 0.10), (240, 138, 138, 0.12)) }
	static var tile: Color { stAdaptive((22, 21, 15, 0.10), (255, 255, 255, 0.09)) }       // --line: the tile's edge
}

// The pill's ink and ground by its word (the page's `.st.good`, `.warn`, `.crit`, `.idle`).
func stPillColor(_ pill: String) -> Color {
	switch pill {
	case "good": return StInk.good
	case "look": return StInk.warning
	case "late", "act": return StInk.critical
	default: return StInk.ink2
	}
}

func stPillWash(_ pill: String) -> Color {
	switch pill {
	case "good": return StInk.goodWash
	case "look": return StInk.warningWash
	case "late", "act": return StInk.criticalWash
	default: return StInk.sunk
	}
}

// The strip's cells keep the page's colours too (`.strip i.good`, `.warning`, `.critical`, `--none`).
func stStateColor(_ state: String) -> Color {
	switch state {
	case "good": return StInk.good
	case "warning": return StInk.warning
	case "critical": return StInk.critical
	default: return stAdaptive((230, 227, 220, 1), (42, 42, 40, 1))
	}
}

// The line icon inside a pill, by its pill (status.py _PILL_PATHS, drawn on a 16-point grid): a tick, a clock, a circle with a mark, a triangle, a pause.
func stPillIconName(_ pill: String) -> String {
	switch pill {
	case "good": return "check"
	case "look": return "clock"
	case "late": return "late"
	case "act": return "alert"
	default: return "pause"
	}
}

struct StPillIcon: Shape {
	let name: String
	func path(in rect: CGRect) -> Path {
		let k = min(rect.width, rect.height) / 16
		func pt(_ x: CGFloat, _ y: CGFloat) -> CGPoint { CGPoint(x: rect.minX + x * k, y: rect.minY + y * k) }
		var p = Path()
		func circle() { p.addEllipse(in: CGRect(x: rect.minX + 2 * k, y: rect.minY + 2 * k, width: 12 * k, height: 12 * k)) }
		func dot(_ x: CGFloat, _ y: CGFloat) { p.move(to: pt(x, y)); p.addLine(to: pt(x + 0.01, y)) }
		switch name {
		case "check": circle(); p.move(to: pt(5.4, 8.2)); p.addLine(to: pt(7.2, 10)); p.addLine(to: pt(10.6, 6.3))
		case "clock": circle(); p.move(to: pt(8, 4.6)); p.addLine(to: pt(8, 8)); p.addLine(to: pt(10.2, 9.4))
		case "late": circle(); p.move(to: pt(8, 4.8)); p.addLine(to: pt(8, 8.6)); dot(8, 11.2)
		case "alert":
			p.move(to: pt(8, 2.2)); p.addLine(to: pt(14, 12.8)); p.addLine(to: pt(2, 12.8)); p.closeSubpath()
			p.move(to: pt(8, 6.6)); p.addLine(to: pt(8, 9.4)); dot(8, 11.4)
		default: circle(); p.move(to: pt(6.6, 5.8)); p.addLine(to: pt(6.6, 10.2)); p.move(to: pt(9.4, 5.8)); p.addLine(to: pt(9.4, 10.2))
		}
		return p
	}
}

// The icon before a job's name, by its state (status.py ICON): a filled circle with a tick, a filled triangle with a mark, a filled circle with a cross, a hollow ring.
struct StStateIcon: View {
	let state: String
	var body: some View {
		ZStack {
			switch state {
			case "good":
				Circle().fill(StInk.good)
				StTick().stroke(StInk.accentInk, style: StrokeStyle(lineWidth: 1.8, lineCap: .round, lineJoin: .round))
			case "warning":
				StTriangle().fill(StInk.warning)
				StTriangle().stroke(StInk.warning, style: StrokeStyle(lineWidth: 1.5, lineJoin: .round))
				StBang().stroke(StInk.accentInk, style: StrokeStyle(lineWidth: 1.7, lineCap: .round))
			case "critical":
				Circle().fill(StInk.critical)
				StCross().stroke(StInk.accentInk, style: StrokeStyle(lineWidth: 1.8, lineCap: .round))
			default:
				Circle().inset(by: 2).stroke(StInk.muted, lineWidth: 1.6)
			}
		}
		.frame(width: 16, height: 16)
		.accessibilityHidden(true)
	}
}

struct StTick: Shape {
	func path(in rect: CGRect) -> Path {
		let k = rect.width / 16
		var p = Path()
		p.move(to: CGPoint(x: 4.8 * k, y: 8.2 * k)); p.addLine(to: CGPoint(x: 6.9 * k, y: 10.3 * k)); p.addLine(to: CGPoint(x: 11.2 * k, y: 5.7 * k))
		return p
	}
}

struct StCross: Shape {
	func path(in rect: CGRect) -> Path {
		let k = rect.width / 16
		var p = Path()
		p.move(to: CGPoint(x: 5.4 * k, y: 5.4 * k)); p.addLine(to: CGPoint(x: 10.6 * k, y: 10.6 * k))
		p.move(to: CGPoint(x: 10.6 * k, y: 5.4 * k)); p.addLine(to: CGPoint(x: 5.4 * k, y: 10.6 * k))
		return p
	}
}

struct StTriangle: Shape {
	func path(in rect: CGRect) -> Path {
		let k = rect.width / 16
		var p = Path()
		p.move(to: CGPoint(x: 8 * k, y: 1.5 * k)); p.addLine(to: CGPoint(x: 15 * k, y: 14 * k)); p.addLine(to: CGPoint(x: 1 * k, y: 14 * k)); p.closeSubpath()
		return p
	}
}

struct StBang: Shape {
	func path(in rect: CGRect) -> Path {
		let k = rect.width / 16
		var p = Path()
		p.move(to: CGPoint(x: 8 * k, y: 6 * k)); p.addLine(to: CGPoint(x: 8 * k, y: 9.6 * k))
		p.move(to: CGPoint(x: 8 * k, y: 11.9 * k)); p.addLine(to: CGPoint(x: 8.01 * k, y: 11.9 * k))
		return p
	}
}

// MARK: the views

// The page's job row (`.jobs .row`: grid-template-columns 18px minmax(160px,1fr) 180px 86px minmax(0,300px); gap 12px; padding 8px 2px) and its cards (.card, .head, .body).
// Every column but the name has one width, so the strip, the age, the pill and *Run now* each start at one x on every row.
enum StatusMeasure {
	static let nameLeast: CGFloat = 160      // the name column's least width
	static let strip: CGFloat = 180          // the strip's column
	static let age: CGFloat = 86             // the age's column
	static let pill: CGFloat = 108           // the widest pill, "Look soon", with its icon and padding (the page's .st: 8 left, 6 gap, 10 right, a 15-point icon)
	static let icon: CGFloat = 18            // .jobs .row's first column, the job's state icon
	static let run: CGFloat = 84             // *Run now* at the small control size
	static let gap: CGFloat = 12             // .row gap
	static let rowY: CGFloat = 8             // .row padding
	static let cell = CGSize(width: 11, height: 18)   // .strip i
	static let cellGap: CGFloat = 2
	static let tileGap: CGFloat = 8          // .tiles gap
	static let margin: CGFloat = 30          // main{padding:22px 30px}
	static let marginTop: CGFloat = 22
	static let cardGap: CGFloat = 16         // .grid gap
	static let radius: CGFloat = 14          // .card
	static let headX: CGFloat = 16           // .head padding 14px 16px
	static let headY: CGFloat = 14
	static let body: CGFloat = 16            // .body padding 0 16px 16px
}
let stPillColumn = StatusMeasure.pill
let stRunColumn = StatusMeasure.run

// The page's pill (`.st`): a line icon and a word, the colour as support only. `mark` names its icon for the drive, which reads which icon was drawn.
struct StPill: View {
	let pill: String, word: String
	var mark = ""
	var body: some View {
		let icon = stPillIconName(pill)
		HStack(spacing: 6) {
			StPillIcon(name: icon).stroke(stPillColor(pill), style: StrokeStyle(lineWidth: 1.6, lineCap: .round, lineJoin: .round)).frame(width: 15, height: 15)
				.accessibilityHidden(true).stMark(mark, icon)
			Text(word).font(PageMeasure.font(PageMeasure.meta, .semibold)).lineLimit(1).fixedSize()
		}
		.padding(.leading, 8).padding(.trailing, 10).padding(.vertical, 2)
		.background(Capsule().fill(stPillWash(pill)))
		.foregroundColor(stPillColor(pill))
	}
}

struct StCard<Content: View>: View {
	@ObservedObject var m: StatusModel
	let id: String, title: String, meta: String
	@ViewBuilder let content: () -> Content
	var body: some View {
		let open = !m.shut.contains(id)
		VStack(alignment: .leading, spacing: 0) {
			Button(action: { m.fold(id) }) {
				HStack(spacing: 8) {
					Image(systemName: open ? "chevron.down" : "chevron.right").font(PageMeasure.font(PageMeasure.meta, .bold)).foregroundColor(PageMeasure.muted).frame(width: 14)
					Text(title).font(PageMeasure.font(PageMeasure.h3, .bold)).lineLimit(1).fixedSize()
					Spacer()
					if !meta.isEmpty { Text(meta).font(PageMeasure.font(PageMeasure.meta)).foregroundColor(PageMeasure.muted).lineLimit(1) }
				}
				.padding(.horizontal, StatusMeasure.headX).padding(.vertical, StatusMeasure.headY).contentShape(Rectangle())
			}
			.buttonStyle(.plain)
			.accessibilityIdentifier("status-card-" + id)
			.accessibilityValue(open ? "1" : "0")
			if open { VStack(alignment: .leading, spacing: 10) { content() }.font(PageMeasure.font(PageMeasure.body)).padding(.horizontal, StatusMeasure.body).padding(.bottom, StatusMeasure.body) }
		}
		.background(RoundedRectangle(cornerRadius: StatusMeasure.radius).fill(TodoMeasure.surface))
		.overlay(RoundedRectangle(cornerRadius: StatusMeasure.radius).stroke(TodoMeasure.line))
		.stMark("card-" + id)
	}
}

struct StJobRow: View {
	@ObservedObject var m: StatusModel
	let job: StJSON
	var body: some View {
		let name = stText(job, "name")
		let open = m.open.contains(name)
		// The job's plain title, as the failure notice says it (#992); its technical name, which *Run now*, the log and the panel use, under it.
		// A row with no title, as an older core sends it, shows the name.
		let title = stText(job, "title").isEmpty ? name : stText(job, "title")
		let under = title == name ? "" : name + " \u{00B7} "
		VStack(alignment: .leading, spacing: 4) {
			// The page's grid, column by column: name (the rest), strip, age, pill, *Run now*. Each of the last four has one width, whatever the word or the button.
			HStack(spacing: StatusMeasure.gap) {
				StStateIcon(state: stText(job, "state")).stMark("job-icon-" + name, stText(job, "state")).frame(width: StatusMeasure.icon, alignment: .leading)
				VStack(alignment: .leading, spacing: 0) {
					Button(action: { m.toggle(name) }) {
						HStack(alignment: .firstTextBaseline, spacing: 6) {
							Image(systemName: open ? "chevron.down" : "chevron.right").font(.system(size: 10, weight: .bold)).foregroundColor(PageMeasure.muted).frame(width: 12)
							Text(title).font(PageMeasure.font(PageMeasure.body, .medium)).lineLimit(2).multilineTextAlignment(.leading).fixedSize(horizontal: false, vertical: true)
						}
						.contentShape(Rectangle())
					}
					.buttonStyle(.plain)
					.accessibilityIdentifier("status-job-" + name)
					.accessibilityValue(open ? "1" : "0")
					.help(title)
					.stMark("job-" + name, title)
					Text("\(Text(verbatim: under).foregroundColor(PageMeasure.soft))\(Text(verbatim: stText(job, "schedule")).foregroundColor(PageMeasure.muted))")
						.font(PageMeasure.font(PageMeasure.meta)).lineLimit(1).truncationMode(.tail).help(under + stText(job, "schedule"))
						.padding(.leading, 18).stMark("job-schedule-" + name, under + stText(job, "schedule"))
				}
				.frame(minWidth: StatusMeasure.nameLeast, maxWidth: .infinity, alignment: .leading)
				HStack(spacing: StatusMeasure.cellGap) {
					ForEach(Array((job["strip"] as? [StJSON] ?? []).enumerated()), id: \.offset) { _, cell in
						RoundedRectangle(cornerRadius: 3).fill(stStateColor(stText(cell, "state"))).frame(width: StatusMeasure.cell.width, height: StatusMeasure.cell.height)
							.help(stText(cell, "tip")).accessibilityLabel(stText(cell, "tip"))
					}
				}
				.accessibilityElement(children: .contain).accessibilityIdentifier("status-strip-" + name)
				.frame(width: StatusMeasure.strip, alignment: .leading).stMark("job-strip-" + name)
				Text(stText(job, "last")).font(PageMeasure.font(PageMeasure.meta)).monospacedDigit().foregroundColor(PageMeasure.soft).lineLimit(1)
					.help(job["took"] == nil || job["took"] is NSNull ? "" : "took \(Int(stNumber(job, "took")))s")
					.frame(width: StatusMeasure.age, alignment: .leading).stMark("job-age-" + name, stText(job, "last"))
				StPill(pill: stText(job, "pill"), word: stText(job, "word"), mark: "job-pillicon-" + name)
					.help(stText(job, "tip")).accessibilityIdentifier("status-pill-" + name).accessibilityValue(stText(job, "word"))
					.frame(width: StatusMeasure.pill, alignment: .leading).stMark("job-pill-" + name, stText(job, "word"))
				Group {
					if let run = job["run"] as? StJSON {
						Button("Run now") { m.press(run) }.controlSize(.small).disabled(m.busy.contains(m.key(for: run)))
							.accessibilityIdentifier("status-run-" + name)
					} else {
						Color.clear.frame(height: 1)
					}
				}
				.frame(width: StatusMeasure.run, alignment: .trailing).stMark("job-run-" + name)
			}
			if !stText(job, "say").isEmpty {
				Text(stText(job, "say")).font(PageMeasure.font(PageMeasure.meta)).foregroundColor(stFlag(job, "ok") ? PageMeasure.soft : StInk.critical).padding(.leading, StatusMeasure.icon + StatusMeasure.gap + 18)
					.accessibilityIdentifier("status-say-" + name)
			}
			if open { StJobPanel(m: m, job: job).padding(.leading, 30) }
		}
		.padding(.vertical, StatusMeasure.rowY).padding(.horizontal, 2)
	}
}

struct StJobPanel: View {
	@ObservedObject var m: StatusModel
	let job: StJSON
	var body: some View {
		let panel = job["panel"] as? StJSON ?? [:]
		VStack(alignment: .leading, spacing: 6) {
			if !stText(panel, "about").isEmpty { Text(stText(panel, "about")).font(PageMeasure.font(PageMeasure.sub)) }
			ForEach(Array((panel["facts"] as? [[String]] ?? []).enumerated()), id: \.offset) { _, f in
				if f.count == 2 { HStack(alignment: .top, spacing: 8) { Text(f[0]).font(PageMeasure.font(PageMeasure.meta)).foregroundColor(.secondary).frame(width: 90, alignment: .leading); Text(f[1]).font(PageMeasure.font(PageMeasure.meta)) } }
			}
			let steps = panel["steps"] as? [[String]] ?? []
			if !steps.isEmpty {
				Text("Steps, last run").font(PageMeasure.font(PageMeasure.meta, .semibold))
				ForEach(Array(steps.enumerated()), id: \.offset) { _, s in Text(s.joined(separator: " \u{00B7} ")).font(PageMeasure.font(PageMeasure.meta)) }
			}
			Text("Last runs").font(PageMeasure.font(PageMeasure.meta, .semibold))
			let runs = panel["runs"] as? [[String]] ?? []
			if runs.isEmpty { Text("None in \(Int(stNumber(panel, "days"))) days.").font(PageMeasure.font(PageMeasure.meta)).foregroundColor(.secondary) }
			ForEach(Array(runs.enumerated()), id: \.offset) { _, r in Text(r.joined(separator: " \u{00B7} ")).font(PageMeasure.font(PageMeasure.meta)) }
			HStack(spacing: 10) {
				Text("Log").font(PageMeasure.font(PageMeasure.meta, .semibold))
				if !stText(panel, "log_file").isEmpty {
					Button("Open log") { m.open(stText(panel, "log_file")) }.controlSize(.small).accessibilityIdentifier("status-openlog-" + stText(job, "name"))
				}
			}
			let log = panel["log"] as? [String] ?? []
			Text(log.isEmpty ? "No log yet." : log.joined(separator: "\n")).font(.system(size: PageMeasure.meta, design: .monospaced)).foregroundColor(.secondary)
				.textSelection(.enabled).frame(maxWidth: .infinity, alignment: .leading)
		}
	}
}

struct StJobsCard: View {
	@ObservedObject var m: StatusModel
	var body: some View {
		let meta = [(m.failed, "failed"), (m.late, "late")].filter { $0.0 > 0 }.map { "\($0.0) \($0.1)" }.joined(separator: " \u{00B7} ")
		StCard(m: m, id: "jobs", title: "Scheduled jobs", meta: meta) {
			// What a missing backup or nightly job means (#1057), in the helper's words; an older helper sends none, and the card draws as before.
			let note = stText(m.jobs, "note")
			if !note.isEmpty {
				HStack(alignment: .firstTextBaseline, spacing: 12) {
					Text(note).foregroundColor(PageMeasure.soft).fixedSize(horizontal: false, vertical: true).accessibilityIdentifier("status-jobs-note").stMark("jobs-note", note)
					if stFlag(m.jobs, "offer") {
						Button("Not now") { m.notNow() }.controlSize(.small).disabled(m.busy.contains("jobs-note")).accessibilityIdentifier("status-jobs-notnow")
							.help("Hides this line for good. You can still say \"set up scheduled jobs\" at any time.")
					}
				}
			} else if stFlag(m.jobs, "present") == false && m.rows("garrick").isEmpty && m.rows("yours").isEmpty {
				let empty = stText(m.jobs, "empty")
				Text(empty.isEmpty ? "No scheduled jobs found." : empty).foregroundColor(.secondary).stMark("jobs-empty", empty.isEmpty ? "No scheduled jobs found." : empty)
			}
			ForEach([("Garrick's", "garrick"), ("Yours", "yours")], id: \.1) { head, key in
				let rows = m.rows(key).filter { !m.only("jobs") || m.wants(job: $0) }
				if !rows.isEmpty {
					Text(head).font(PageMeasure.font(PageMeasure.meta, .semibold)).foregroundColor(.secondary)
					ForEach(rows, id: \.stName) { StJobRow(m: m, job: $0) }
				}
			}
		}
	}
}

extension Dictionary where Key == String, Value == Any {
	var stName: String { self["name"] as? String ?? self["job"] as? String ?? "" }
}

struct StMeter: View {
	let meter: StJSON
	var body: some View {
		let kind = stText(meter, "kind")
		let color: Color = kind == "critical" ? .red : kind == "warning" ? .orange : .accentColor
		HStack(spacing: 10) {
			Text(stText(meter, "label")).font(PageMeasure.font(PageMeasure.sub)).foregroundColor(.secondary).lineLimit(1).frame(width: 190, alignment: .leading)
			GeometryReader { g in
				ZStack(alignment: .leading) {
					Capsule().fill(Color.secondary.opacity(0.18))
					Capsule().fill(color).frame(width: max(0, min(1, stNumber(meter, "pct") / 100)) * g.size.width)
				}
			}
			.frame(height: 6)
			Text(stText(meter, "right")).font(PageMeasure.font(PageMeasure.sub)).monospacedDigit().lineLimit(1).frame(width: 110, alignment: .trailing)
		}
		.help(stText(meter, "tip")).accessibilityElement(children: .combine)
	}
}

struct StChart: View {
	let chart: StJSON
	var body: some View {
		let days = chart["days"] as? [StJSON] ?? []
		VStack(alignment: .leading, spacing: 4) {
			Text(stText(chart, "title")).font(PageMeasure.font(PageMeasure.sub)).foregroundColor(.secondary)
			if stFlag(chart, "enough") && !days.isEmpty {
				HStack(alignment: .bottom, spacing: 3) {
					ForEach(Array(days.enumerated()), id: \.offset) { _, d in
						VStack(spacing: 2) {
							Text(stText(d, "label")).font(.system(size: 9)).foregroundColor(.secondary).lineLimit(1).fixedSize().frame(height: 11)
							RoundedRectangle(cornerRadius: 2).fill(Color.accentColor.opacity(0.75)).frame(height: max(2, 48 * stNumber(d, "height") / 100))
						}
						.frame(maxWidth: .infinity).help(stText(d, "tip")).accessibilityLabel(stText(d, "tip"))
					}
				}
				.frame(height: 64, alignment: .bottom)
				HStack(spacing: 3) { ForEach(Array(days.enumerated()), id: \.offset) { _, d in Text(stText(d, "tick")).font(.system(size: 9)).foregroundColor(.secondary).frame(maxWidth: .infinity) } }
			} else {
				Text("Recording \(stText(chart, "since")). The cost per day shows once three days have calls.").font(PageMeasure.font(PageMeasure.meta)).foregroundColor(.secondary)
			}
		}
		.accessibilityIdentifier("status-chart")
	}
}

struct StCallsCard: View {
	@ObservedObject var m: StatusModel
	let calls: StJSON
	var body: some View {
		StCard(m: m, id: "calls", title: "Assistant calls", meta: "") {
			ForEach(Array((calls["meters"] as? [StJSON] ?? []).enumerated()), id: \.offset) { _, meter in StMeter(meter: meter) }
			HStack(spacing: 10) {
				Text("Per call").font(PageMeasure.font(PageMeasure.sub)).foregroundColor(.secondary).frame(width: 190, alignment: .leading)
				Text(stText(calls, "per_call")).font(PageMeasure.font(PageMeasure.sub)).monospacedDigit()
			}
			.help("What one Claude call may spend before it is stopped: GARRICK_MAX_CALL_USD")
			if let chart = calls["chart"] as? StJSON { StChart(chart: chart) }
			let rows = (calls["rows"] as? [StJSON] ?? []).filter { !m.only("calls") || m.wants(call: $0) }
			if rows.isEmpty {
				Text(stFlag(calls, "empty") || (calls["rows"] as? [StJSON] ?? []).isEmpty ? "No calls yet." : "Nothing here needs attention.").foregroundColor(.secondary)
			} else {
				VStack(spacing: 4) {
					HStack(spacing: 8) {
						Text("Job").frame(maxWidth: .infinity, alignment: .leading).stMark("calls-head-job", "Job")
						Text("Calls").frame(width: 70, alignment: .trailing).stMark("calls-head-calls", "Calls")
						Text("Cost").frame(width: 90, alignment: .trailing).stMark("calls-head-cost", "Cost")
						Text("Failed").frame(width: 70, alignment: .trailing).stMark("calls-head-failed", "Failed")
					}
					.font(PageMeasure.font(PageMeasure.meta, .semibold)).foregroundColor(.secondary)
					Divider()
					ForEach(Array(rows.enumerated()), id: \.offset) { _, r in
						HStack(spacing: 8) {
							Text(stText(r, "job")).lineLimit(1).fixedSize().frame(maxWidth: .infinity, alignment: .leading).stMark("calls-job-" + stText(r, "job"), stText(r, "job"))
							Text(stText(r, "calls")).monospacedDigit().frame(width: 70, alignment: .trailing).stMark("calls-calls-" + stText(r, "job"), stText(r, "calls"))
							Text(stText(r, "cost")).monospacedDigit().frame(width: 90, alignment: .trailing).stMark("calls-cost-" + stText(r, "job"), stText(r, "cost"))
							Text(stText(r, "failed")).monospacedDigit().foregroundColor(stFlag(r, "ok") ? .primary : .red).frame(width: 70, alignment: .trailing)
								.stMark("calls-failed-" + stText(r, "job"), stText(r, "failed"))
						}
						.font(PageMeasure.font(PageMeasure.sub)).accessibilityIdentifier("status-calls-row-" + stText(r, "job"))
					}
				}
			}
		}
	}
}

// The page's words for a check that did not run (view_status.check_card, the page's own Checks card): said under the card when the duty that runs it says it did not.
let stNoLockWords = "No duty ran: this disk does not allow file locks."
let stCheckNotRun = "The check did not run. Run python3 System/tools/check.py to see why."

struct StChecksCard: View {
	@ObservedObject var m: StatusModel
	let check: StJSON
	var body: some View {
		StCard(m: m, id: "checks", title: "Checks", meta: stText(check, "meta")) {
			if !stText(check, "words").isEmpty { Text(stText(check, "words")).foregroundColor(.secondary) }
			else if stText(check, "state") == "clear" { Text("The check found nothing to fix.").foregroundColor(.secondary) }
			if m.checkNotRun {
				Text(stCheckNotRun).font(PageMeasure.font(PageMeasure.meta)).foregroundColor(StInk.critical).accessibilityIdentifier("status-notrun")
			}
			if !stText(check, "kept").isEmpty {
				Text(stText(check, "kept")).font(PageMeasure.font(PageMeasure.meta)).foregroundColor(.secondary).accessibilityIdentifier("status-kept")
			}
			ForEach(Array((check["findings"] as? [StJSON] ?? []).enumerated()), id: \.offset) { i, f in
				VStack(alignment: .leading, spacing: 4) {
					Text(stText(f, "shown")).font(.system(size: PageMeasure.meta, design: .monospaced)).foregroundColor(.secondary).lineLimit(1).truncationMode(.middle)
					Text(stText(f, "what")).font(PageMeasure.font(PageMeasure.sub)).fixedSize(horizontal: false, vertical: true)
					HStack(alignment: .top, spacing: 10) {
						Text(stText(f, "fix")).font(PageMeasure.font(PageMeasure.sub)).foregroundColor(.secondary).fixedSize(horizontal: false, vertical: true)
						Spacer(minLength: 8)
						if let request = f["request"] as? StJSON {
							Button("Fix") { m.press(request) }.controlSize(.small).disabled(m.busy.contains(m.key(for: request)))
								.accessibilityIdentifier("status-fix-\(i)")
						}
					}
				}
				.accessibilityElement(children: .contain).accessibilityIdentifier("status-finding-\(i)")
			}
		}
	}
}

// A repository as the page draws it (`.item`): a tile with its name and what changed, and its pill at the right.
struct StRepoTile: View {
	let repo: StJSON
	var body: some View {
		let name = stText(repo, "name")
		HStack(spacing: 9) {
			VStack(alignment: .leading, spacing: 0) {
				Text(name).fontWeight(.medium).lineLimit(1).truncationMode(.tail)
				Text(stText(repo, "said")).font(PageMeasure.font(PageMeasure.meta)).foregroundColor(PageMeasure.muted).lineLimit(1).truncationMode(.tail)
			}
			Spacer(minLength: 8)
			StPill(pill: stText(repo, "pill"), word: stText(repo, "word"), mark: "pillicon-repo-" + name)
		}
		.padding(.horizontal, 10).padding(.vertical, 8)
		.frame(maxWidth: .infinity, alignment: .leading)
		.background(RoundedRectangle(cornerRadius: 10).fill(StInk.raise))
		.overlay(RoundedRectangle(cornerRadius: 10).stroke(StInk.tile))
		.stMark("repo-" + name, stText(repo, "said"))
		.help(stText(repo, "tip")).accessibilityElement(children: .combine).accessibilityIdentifier("status-repo-" + name)
	}
}

struct StReposCard: View {
	@ObservedObject var m: StatusModel
	var body: some View {
		let changed = m.repos.filter { ($0["dirty"] as? Int ?? 0) > 0 }.count
		let rows = m.repos.filter { !m.only("repos") || m.wants(repo: $0) }
		StCard(m: m, id: "repos", title: "Repositories", meta: changed > 0 ? "\(changed) with changes" : "") {
			// A published file that differs from its shared copy, above the repositories as the page lists it. *Show both* sends the page's own request: the four names
			// the page's button carries, to the one owner of the Finder windows (AppLinks.swift `revealBoth`), which finds the two copies itself from drift.json.
			ForEach(Array(m.drift.enumerated()), id: \.offset) { i, f in
				HStack(alignment: .top, spacing: 10) {
					Image(systemName: "exclamationmark.triangle.fill").foregroundColor(StInk.warning).font(PageMeasure.font(PageMeasure.meta))
					Text(stText(f, "text")).font(PageMeasure.font(PageMeasure.sub)).fixedSize(horizontal: false, vertical: true).stMark("drift-\(i)", stText(f, "text"))
					Spacer(minLength: 8)
					if let reveal = f["reveal"] as? StJSON {
						Button("Show both") { m.showBoth(reveal) }.controlSize(.small).accessibilityIdentifier("status-showboth-\(i)")
							.help("Show the copy here and the shared copy in Finder, each in its own window")
					}
				}
				.accessibilityElement(children: .contain).accessibilityIdentifier("status-drift-\(i)")
			}
			if m.repos.isEmpty { Text("No git repositories found.").foregroundColor(.secondary) }
			// Two to a row at every width the window has: the page's one column starts at 820 points, and the window is never narrower than 840.
			LazyVGrid(columns: [GridItem(.flexible(), spacing: StatusMeasure.tileGap, alignment: .top), GridItem(.flexible(), spacing: StatusMeasure.tileGap, alignment: .top)],
			          alignment: .leading, spacing: StatusMeasure.tileGap) {
				ForEach(Array(rows.enumerated()), id: \.offset) { _, r in StRepoTile(repo: r) }
			}
			// What changed in each repository that has changes, each in a fold of its own, shut, as the page's `details.changes` are.
			ForEach(Array(rows.filter { ($0["dirty"] as? Int ?? 0) > 0 }.enumerated()), id: \.offset) { _, r in StRepoChanges(m: m, repo: r) }
		}
	}
}

struct StRepoChanges: View {
	@ObservedObject var m: StatusModel
	let repo: StJSON
	var body: some View {
		let name = stText(repo, "name")
		let open = m.changes.contains(name)
		VStack(alignment: .leading, spacing: 4) {
			Button(action: { if open { m.changes.remove(name) } else { m.changes.insert(name) } }) {
				HStack(spacing: 6) {
					Image(systemName: open ? "chevron.down" : "chevron.right").font(.system(size: 10, weight: .bold)).foregroundColor(PageMeasure.muted).frame(width: 12)
					Text("\(name): \(stText(repo, "said"))").font(PageMeasure.font(PageMeasure.sub, .medium))
				}.contentShape(Rectangle())
			}
			.buttonStyle(.plain).accessibilityIdentifier("status-changes-" + name).accessibilityValue(open ? "1" : "0")
			if open {
				VStack(alignment: .leading, spacing: 4) {
					ForEach(Array((repo["groups"] as? [StJSON] ?? []).enumerated()), id: \.offset) { _, g in
						Text("\(stText(g, "label")), \(Int(stNumber(g, "n")))").font(PageMeasure.font(PageMeasure.meta, .semibold)).foregroundColor(.secondary)
						ForEach(g["paths"] as? [String] ?? [], id: \.self) { p in Text(p).font(.system(size: PageMeasure.meta, design: .monospaced)).lineLimit(1).truncationMode(.middle) }
						if Int(stNumber(g, "more")) > 0 { Text("and \(Int(stNumber(g, "more"))) more").font(PageMeasure.font(PageMeasure.meta)).foregroundColor(.secondary) }
					}
					Button(m.copied == name ? "Copied" : "Copy the folder's path") { m.copyFolder(name, stText(repo, "folder")) }.controlSize(.small)
						.accessibilityIdentifier("status-copy-" + name)
				}.padding(.leading, 18)
			}
		}
	}
}

struct StWikisCard: View {
	@ObservedObject var m: StatusModel
	var body: some View {
		StCard(m: m, id: "wikis", title: "Wikis", meta: "") {
			if m.wikis.isEmpty { Text("No wiki logs found.").foregroundColor(.secondary) }
			ForEach(Array(m.wikis.filter { !m.only("wikis") || m.wants(wiki: $0) }.enumerated()), id: \.offset) { _, w in
			VStack(alignment: .leading, spacing: 2) {
				// The name opens the wiki's log, and the newest entry's title its page, as the page's two links do; a wiki with neither is words.
				if stText(w, "log").isEmpty { Text(stText(w, "name")).fontWeight(.medium) }
				else {
					Button(action: { m.open(stText(w, "log")) }) { Text(stText(w, "name")).fontWeight(.medium).foregroundColor(.accentColor) }.buttonStyle(.plain)
						.accessibilityIdentifier("status-wikilog-" + stText(w, "name"))
				}
				let newest = stText(w, "newest"), title = stText(w, "title"), page = stText(w, "page")
				if !page.isEmpty, !title.isEmpty, newest.hasSuffix(title) {
					HStack(spacing: 0) {
						Text(String(newest.dropLast(title.count))).font(PageMeasure.font(PageMeasure.meta)).foregroundColor(.secondary)
						Button(action: { m.open(page) }) { Text(title).font(PageMeasure.font(PageMeasure.meta)).foregroundColor(.accentColor) }.buttonStyle(.plain)
							.accessibilityIdentifier("status-wikipage-" + stText(w, "name"))
					}
				} else {
					Text(newest).font(PageMeasure.font(PageMeasure.meta)).foregroundColor(.secondary).fixedSize(horizontal: false, vertical: true)
				}
			}
				.accessibilityElement(children: .contain).accessibilityIdentifier("status-wiki-" + stText(w, "name"))          // the two links stay controls of their own, as the page has them
			}
		}
	}
}

struct StatusTabView: View {
	@ObservedObject var m: StatusModel
	var body: some View {
		ScrollViewReader { proxy in
		ScrollView {
			VStack(alignment: .leading, spacing: StatusMeasure.cardGap) {
				if m.allGood {
					VStack(alignment: .leading, spacing: 4) {
						Text("All good.").font(PageMeasure.font(PageMeasure.h3, .bold)).accessibilityIdentifier("status-allgood").stMark("allgood", "All good.")
						Text(m.looked).foregroundColor(PageMeasure.soft).accessibilityIdentifier("status-looked").stMark("looked", m.looked)
					}
				}
				// Under "All good." the switch stands at the left, where the line is; else at the right, over the cards. It is not there for a helper that sends no `look`.
				if m.look != nil {
					HStack(spacing: 0) {
						if !m.allGood { Spacer(minLength: 0) }
						Toggle("Show everything", isOn: $m.everything).toggleStyle(.switch).labelsHidden().controlSize(.small)
							.accessibilityLabel("Show everything").accessibilityIdentifier("status-everything")
						Text("Show everything").font(.callout).padding(.leading, 8).stMark("everything", "Show everything")
							.onTapGesture { m.everything.toggle() }.accessibilityHidden(true)
						if m.allGood { Spacer(minLength: 0) }
					}
				}
				if !m.oldFrom.isEmpty {          // #1081: information, never a warning, and no part of "All good."
					OldGarrickLine(day: m.oldFrom, ident: "status-old", check: { m.checkRelease?() }, tell: { m.tellRelease?() })
						.frame(maxWidth: .infinity, alignment: .leading)
				}
				ForEach(Array(m.said.enumerated()), id: \.offset) { _, line in
					let id = stText(line, "id")
					Text(stText(line, "text")).foregroundColor(PageMeasure.soft).frame(maxWidth: .infinity, alignment: .leading).fixedSize(horizontal: false, vertical: true)
						.accessibilityIdentifier("status-look-" + id).stMark("look-" + id, stText(line, "text"))
				}
				if m.filtered && !m.elsewhere.isEmpty {
					Text(m.elsewhere).foregroundColor(PageMeasure.soft).frame(maxWidth: .infinity, alignment: .leading).accessibilityIdentifier("status-elsewhere").stMark("elsewhere", m.elsewhere)
				}
				// The page puts these in two columns, the first, third and fifth in the left and the second and fourth in the right; one column of them reads in that
				// order. A card the document has none of (no calls, no check beside a Context tab) leaves the others to take its place, as the page's do.
				if !m.noLock.isEmpty {
					Text(m.noLock).font(PageMeasure.font(PageMeasure.meta)).foregroundColor(StInk.critical).frame(maxWidth: .infinity, alignment: .leading).accessibilityIdentifier("status-nolock")
				}
				if m.contextTab && m.checkNotRun {          // beside a Context tab there is no Checks card: the line stands alone, in the page's words (M1)
					Text(stCheckNotRun).font(PageMeasure.font(PageMeasure.meta)).foregroundColor(StInk.critical).frame(maxWidth: .infinity, alignment: .leading).accessibilityIdentifier("status-notrun")
				}
				ForEach(m.drawn, id: \.self) { card in
					Group {
					switch card {
					case "jobs": StJobsCard(m: m)
					case "calls": if let calls = m.calls { StCallsCard(m: m, calls: calls) }
					case "checks": if let check = m.check { StChecksCard(m: m, check: check) }
					case "repos": StReposCard(m: m)
					default: StWikisCard(m: m)
					}
					}
					.background(GeometryReader { g in Color.clear.preference(key: StCardTopKey.self, value: [card: g.frame(in: .named("status")).minY]) })
					.id("card-" + card)
				}
			}
			.padding(.horizontal, StatusMeasure.margin).padding(.top, StatusMeasure.marginTop).padding(.bottom, 40)
			.frame(maxWidth: .infinity, alignment: .leading)
			.coordinateSpace(name: "status")
		}
		// An Overview row that leads to a card of this tab (the Repositories or the Jobs card) opens the tab at that card, as the page's link does (L4).
		.onReceive(m.$scrollTarget.compactMap { $0 }) { card in
			DispatchQueue.main.async { proxy.scrollTo("card-" + card, anchor: .top); m.scrolledTo.append(card); m.scrollTarget = nil }
		}
		}
		.onPreferenceChange(StMarkKey.self) { m.marks = $0 }
		.onPreferenceChange(StCardTopKey.self) { m.cardTops = $0 }
		.background(Color(NSColor.windowBackgroundColor))
		.accessibilityIdentifier("app-status")
	}
}

// MARK: in the window

let nativeStatus = NativeStatus()

final class NativeStatus {
	var app: StatusApp? { NSApp.delegate as? StatusApp }
	let model = StatusModel()
	var pane: NSHostingView<StatusTabView>!
	var forcedOff = false                // the drive's switch: an app that does not draw Status, as a test has it
	var frozen = false                   // the drive's switch: a document of the helper's is passed over, so a case's own stays
	var shown = false                    // the app draws Status (its document is read): the reread runs only then
	var onTab = false
	var tabOverride: Bool?               // the drive's switch: whether there is a Context tab, as a case has it
	var badgeHeld = false                // the drive's switch: the tab's number is the case's own
	var rereadAt = Date.distantPast
	var timer: Timer?
	var later: Timer?

	init() {
		pane = NSHostingView(rootView: StatusTabView(m: model))
		pane.isHidden = true
		pane.setAccessibilityIdentifier("app-status")
		model.send = { [weak self] request in self?.send(request) ?? false }
		model.reveal = { [weak self] row in self?.app?.revealBoth(row) }
		model.checkRelease = { [weak self] in self?.about { $0.checkRelease() } }
		model.tellRelease = { [weak self] in self?.about { $0.setRelease(on: true) }; self?.reread(force: true) }
		model.openFile = { [weak self] path in
			// A log has its full path, a wiki's log or page its path in the workspace: both go the way every link goes, which opens only what the app may.
			if let url = path.hasPrefix("/") ? URL(fileURLWithPath: path) : URL(string: liveFileLink(path)) { self?.app?.follow(url) }
		}
		model.copyText = { text in
			NSPasteboard.general.clearContents()
			NSPasteboard.general.setString(text, forType: .string)
		}
	}

	// Whether the app draws Status now: a readable document of this release, the app's tab row, and no switch against it.
	var enabled: Bool { model.readable && !forcedOff && app?.nativeTodo?.enabled == true && (app?.nativeTodo?.tabs.items.contains { $0.t == "status" } ?? false) }

	// Settings at About, then what was pressed, as About's own control does it: the answer is said there. Before the settings document is read nothing is sent,
	// and `openSettings` asks for it again and says so.
	func about(_ then: (SettingsModel) -> Void) {
		let settings = nativeSettings
		if settings.enabled {
			settings.open("about")
			then(settings.model)
		} else { app?.nativeTodo?.openSettings() }
	}

	// A request leaves through the one owner of what is in flight (AppActions.swift), as every request of a native tab does.
	func send(_ request: StJSON) -> Bool {
		workActions.app = app
		let file = (request["file"] as? String ?? "").split(separator: "/").last.map(String.init) ?? ""
		let say = request["verb"] as? String == "run" ? "Starting \(request["job"] as? String ?? "")\u{2026}" : "Fixing \(file)\u{2026}"      // the page's own working lines
		return workActions.act(request, say: say, lines: nil)
	}

	// The helper's `status` document.
	func document(_ doc: StJSON) {
		if frozen { return }
		feed(doc)
	}

	func feed(_ doc: StJSON) {
		model.readable = doc["api"] as? Int == 1 && doc["readable"] as? Bool == true
		if model.readable { model.doc = doc }
		if model.checkNotRun, let check = doc["check"] as? StJSON {
			if let since = model.notRunSince { if stNumber(check, "at") > since { model.checkNotRun = false } }          // a later run kept a result (M1)
			else { model.notRunSince = stNumber(check, "at") }          // the first document after a start: it only says what was kept before (N1)
		}
		refresh()
	}

	// What the duty that runs the check answered (the helper's `duties` line, AppLive.swift): a check that ran and kept no result is said under the Checks card, in the page's
	// words, until a run keeps one. A duty held by another runner, or no word of the check, changes nothing.
	func duties(_ ran: StJSON) {
		// A disk that refuses locks: every duty answers `no-lock`, and the helper's `error` line (noLock) has said it in words. A later answer from a duty that did run takes it back.
		let refused = ran.values.contains { ($0 as? StJSON)?["no-lock"] as? Bool == true }
		let ranOne = ran.values.contains { let d = $0 as? StJSON; return d?["no-lock"] as? Bool != true && d?["failed"] as? Bool != true }          // N3: all `failed` says nothing about locks
		if !refused && ranOne { model.noLock = "" }
		else if refused && model.noLock.isEmpty { model.noLock = stNoLockWords }
		guard let check = ran["check"] as? StJSON else { return }
		if check["kept"] as? Bool == true { model.checkNotRun = false }
		else if check["failed"] as? Bool == true || (check["ran"] as? Bool == true && check["kept"] as? Bool == false) {
			if !model.checkNotRun { model.notRunSince = model.check.map { stNumber($0, "at") } }
			model.checkNotRun = true
		}
	}

	// The helper's `error` line `no-lock` (M3): its sentence, as the helper wrote it.
	func noLock(_ words: String) { model.noLock = words.isEmpty ? stNoLockWords : words }

	func gone() {
		if frozen { return }
		model.readable = false
		refresh()
	}

	func replied(_ request: StJSON, _ reply: StJSON) {
		model.replied(request, reply)
		let verb = request["verb"] as? String ?? ""
		if verb == "run" || verb == "fix" || verb == "jobs-note-hide" { reread(force: true) }
	}

	// The helper does not watch what Status reads: the app asks for the document again when the tab is shown, when the jobs or the check change, after its own requests,
	// and once a minute while the tab is shown. Never more than once in two seconds.
	func reread(force: Bool = false) {
		guard shown, onTab || force else { return }
		let since = Date().timeIntervalSince(rereadAt)
		guard since > 2 || force else {                                  // too soon: put it off to two seconds after the last, never drop it (M6)
			if later == nil {
				later = Timer.scheduledTimer(withTimeInterval: 2.1 - since, repeats: false) { [weak self] _ in self?.later = nil; self?.reread() }
			}
			return
		}
		rereadAt = Date()
		if driving && !CommandLine.arguments.contains("--worklive") { return }
		app?.liveSend(["type": "reread", "documents": ["status"]])
	}

	// Whether the app draws Status now, and the window shown again with it.
	func refresh() {
		if !badgeHeld {
			let todo = app?.nativeTodo
			let item = todo?.tabs.items.first { $0.t == "status" }
			model.badge = todo?.helperMarks == true ? (item?.b ?? "", item?.w ?? "") : nil
		}
		model.contextTab = tabOverride ?? (app?.nativeTodo?.tabs.items.contains { $0.t == "questions" } ?? false)
		shown = enabled
		if let todo = app?.nativeTodo { todo.reshow() } else { show("") }
	}

	// The window shows the pane when the Status tab is the tab chosen.
	func show(_ name: String) {
		let on = enabled && name == "status"
		let was = onTab
		onTab = on
		pane.isHidden = !on
		if on != was {                                                    // the minute is restarted only when the tab comes or goes, not at each document (M6)
			timer?.invalidate()
			timer = nil
			later?.invalidate()
			later = nil
			if !on, !model.led.isEmpty { model.led = [] }                     // a card a link led to is drawn until the tab is left
			if on { timer = Timer.scheduledTimer(withTimeInterval: 60, repeats: true) { [weak self] _ in self?.reread() } }
		}
		if on && !was { reread() }
	}

	// --drive: how far the tab is scrolled, how far it can be, and where each card's top is, in the same points (the L4 case reads them).
	func scrollPosition() -> [String: Any] {
		func scroller(_ v: NSView) -> NSScrollView? {
			if let s = v as? NSScrollView { return s }
			for sub in v.subviews { if let s = scroller(sub) { return s } }
			return nil
		}
		guard let s = scroller(pane) else { return ["y": NSNull()] }
		let visible = s.documentVisibleRect, height = s.documentView?.frame.height ?? 0
		return ["y": Double(visible.minY), "most": Double(max(0, height - visible.height)), "tops": model.cardTops.mapValues { Double($0) }]
	}

	func state() -> [String: Any] {
		let doc = model.doc
		return ["enabled": enabled, "readable": model.readable, "shown": !pane.isHidden, "told": shown, "everything": model.everything, "allGood": model.allGood, "looked": model.looked, "drawn": model.drawn, "said": model.said.map { stText($0, "text") },
		        "elsewhere": model.elsewhere, "led": model.led.sorted(), "open": model.open.sorted(), "shut": model.shut.sorted(),
		        "busy": model.busy.sorted(), "contextTab": model.contextTab, "failed": model.failed, "late": model.late,
		        "jobs": (model.rows("garrick") + model.rows("yours")).map { $0.stName }, "calls": (model.calls?["rows"] as? [StJSON] ?? []).map { $0["job"] as? String ?? "" },
		        "check": (model.check?["meta"] as? String) ?? NSNull(), "kept": (model.check?["kept"] as? String) ?? NSNull(),
		        "findings": (model.check?["findings"] as? [StJSON] ?? []).map { ["shown": $0["shown"] as? String ?? "", "request": $0["request"] ?? NSNull()] as [String: Any] },
		        "drift": model.drift.map { $0["text"] as? String ?? "" }, "revealed": model.revealed, "repos": model.repos.map { $0["name"] as? String ?? "" }, "wikis": model.wikis.map { $0["name"] as? String ?? "" }, "sent": model.sent,
		        "meters": (model.calls?["meters"] as? [StJSON] ?? []).count, "doc": doc.isEmpty ? NSNull() : true,
		        "cards": model.cards, "scrolledTo": model.scrolledTo, "scroll": scrollPosition(), "opened": model.opened, "clipboard": model.clipboard, "notRun": model.checkNotRun, "noLock": model.noLock, "changes": model.changes.sorted()]
	}
}
