// Your work, the Overview's opening list, drawn by the app (0.90.0).
// The facts come from the read helper's `work` document (view_work.document), never from a second reader. The page keeps its own
// Your work card for an app that does not draw this one; with this one in place the card is hidden, so the list shows in one place.
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import AppKit
import SwiftUI

// MARK: the ways a row opens

// A way to open a row, as the menu's own row offers it: its label, whether Settings made it the default, and what it does.
struct OpenWay: Identifiable {
	var label: String, isDefault: Bool, k: String
	var run: () -> Void
	var id: String { k }
}

extension StatusApp {
	// The ways a row opens in: the menu's own actions for that folder (acts), from the launchers that are on and installed. The default is
	// what a plain click does. A change in what is installed or switched on reaches the menu, so it reaches here the next time the list is drawn.
	func openWays(_ item: [String: Any]) -> [OpenWay] {
		guard let folder = item["folder"] as? String else { return [] }
		var place = menuRow(folder) ?? [:]
		if place.isEmpty {
			let name = item["name"] as? String ?? ""
			place = ["n": name, "w": name, "f": folder]
		}
		if place["u"] == nil, let note = item["note"] as? String { place["u"] = URL(fileURLWithPath: note).absoluteString }
		return acts(place).map { a in
			OpenWay(label: label(a), isDefault: a["d"] as? Bool == true, k: a["k"] as? String ?? "") { [weak self] in _ = self?.run(a) }
		}
	}
}

// MARK: the rows

struct WorkRow: Identifiable, Equatable {
	var id = "", name = "", zone = "", project = "", thread = "", note = "", folder = "", state = "good"
	var next: String?, said: String?, whyText = "", waiting: String?, mine = false, ask = "", moved: String?, example = false
	var chipN = 0, chipLate = 0

	// The name column as the page's work_name_lines has it: the thread in bold with the zone and project under; a piece of one
	// thread has the project in bold and the zone alone below.
	var place: (name: String, below: String) {
		let one = name == project
		return (one ? project : thread, one ? zone : zone + " / " + project)
	}

	// The words under the state, as work_why says them: who it waits on, or what it asks of the user.
	var why: String {
		return whyText
	}

	var stateWord: String { ["good": "Fine", "look": "Look soon", "late": "Late", "act": "Act now", "wait": "Waiting"][state] ?? "Fine" }
}

// The words the page says for when a piece of work was last touched.
func workTouched(_ moved: String?, today: String) -> String {
	guard let moved else { return "Not touched yet" }
	let f = DateFormatter()
	f.locale = Locale(identifier: "en_US_POSIX")
	f.timeZone = TimeZone(identifier: "UTC")
	f.dateFormat = "yyyy-MM-dd"
	guard let a = f.date(from: moved), let t = f.date(from: today) else { return "Not touched yet" }
	let days = Int((t.timeIntervalSince(a) / 86400).rounded())
	return days <= 0 ? "Touched today" : days == 1 ? "Touched yesterday" : "Touched \(days) days ago"
}

let workShown = 10      // rows shown before Show all, as the page's YOUR_WORK_SHOWN

// MARK: the model

final class WorkModel: ObservableObject {
	@Published var rows: [WorkRow] = []
	@Published var today = ""
	@Published var all = defaults.string(forKey: "work.all") == "1"
	var opened: [[String: String]] = []                 // what a Resume asked to open (--drive records, and opens nothing)
	var open: (([String: Any]) -> Void)?
	var ways: (([String: Any]) -> [OpenWay])?

	func apply(_ doc: [String: Any]) {
		today = doc["today"] as? String ?? today
		rows = (doc["rows"] as? [[String: Any]] ?? []).map { r in
			let chip = r["chip"] as? [String: Any]
			return WorkRow(id: r["id"] as? String ?? "", name: r["name"] as? String ?? "", zone: r["zone"] as? String ?? "",
			               project: r["project"] as? String ?? "", thread: r["thread"] as? String ?? "", note: r["note"] as? String ?? "",
			               folder: r["folder"] as? String ?? "", state: r["state"] as? String ?? "good", next: r["next"] as? String,
			               said: r["said"] as? String, whyText: r["why"] as? String ?? "",
			               waiting: r["waiting"] as? String, mine: r["mine"] as? Bool == true, ask: r["ask"] as? String ?? "",
			               moved: r["moved"] as? String, example: r["example"] as? Bool == true,
			               chipN: chip?["n"] as? Int ?? 0, chipLate: chip?["late"] as? Int ?? 0)
		}
	}

	func set(all on: Bool) { all = on; defaults.set(on ? "1" : "0", forKey: "work.all") }

	var shown: [WorkRow] { all ? rows : Array(rows.prefix(workShown)) }

	// Resume: the row opens as every row does, through the way Settings picks.
	func request(_ r: WorkRow) -> [String: Any] { ["folder": r.folder, "name": r.name, "note": workspace.appendingPathComponent(r.note).path] }

	func resume(_ r: WorkRow) {
		let request = ["folder": r.folder, "name": r.name, "note": workspace.appendingPathComponent(r.note).path]
		opened.append(request)
		if !driving { open?(request) }
	}

	// The list as text, for the snapshot: one line a row, what the page's row says in the same order.
	func lines() -> [String] {
		if rows.isEmpty { return ["work: none"] }                                  // no rows: the page builds no card
		var out = ["work: \(rows.count) piece\(rows.count == 1 ? "" : "s"), most recent first"]
		for r in shown {
			let p = r.place
			let chip = r.chipN > 0 ? "todo \(r.chipN)" : ""
			out.append("  row: " + p.name + " | " + p.below + " | " + (r.said ?? r.next ?? "No next step written yet") + " | "
			           + workTouched(r.moved, today: today) + " | " + (r.state == "good" ? "" : r.stateWord) + " | " + r.why + " | " + chip)
		}
		if rows.count > workShown { out.append("  more: " + (all ? "Show fewer" : "Show all \(rows.count)")) }
		return out
	}
}

// MARK: the view

// A button that does the default, with the other ways to open in a menu beside it.
struct WaysButton: View {
	var title: String
	var ways: [OpenWay]
	var main: () -> Void
	var body: some View {
		HStack(spacing: 0) {
			Button(title, action: main)
			if ways.count > 1 {
				Menu {
					ForEach(ways) { w in Button(w.label + (w.isDefault ? " (default)" : "")) { w.run() } }
				} label: { Image(systemName: "chevron.down") }
				.menuStyle(.borderlessButton).menuIndicator(.hidden).fixedSize()
			}
		}
	}
}

struct WorkRowView: View {
	@ObservedObject var m: WorkModel
	var row: WorkRow
	var body: some View {
		let p = row.place
		HStack(alignment: .top, spacing: 14) {
			VStack(alignment: .leading, spacing: 2) {
				Text(p.name).fontWeight(.semibold)
				Text(p.below).font(.caption).foregroundColor(.secondary)
			}.frame(width: 190, alignment: .leading)
			VStack(alignment: .leading, spacing: 2) {
				if let n = row.said ?? row.next { Text(n).foregroundColor(.primary.opacity(0.85)) }
				else { Text("No next step written yet").foregroundColor(.secondary) }
				Text(workTouched(row.moved, today: m.today)).font(.caption).foregroundColor(.secondary)
			}.frame(maxWidth: .infinity, alignment: .leading)
			VStack(alignment: .leading, spacing: 4) {
				if row.state != "good" {
					Text(row.stateWord).font(.caption.weight(.semibold)).padding(.horizontal, 8).padding(.vertical, 2)
						.background(Capsule().fill(tint(row.state).opacity(0.16))).foregroundColor(tint(row.state))
				}
				let why = row.why + (row.chipN > 0 ? (row.why.isEmpty ? "" : " \u{00B7} ") + "todo \(row.chipN)" : "")
				if !why.isEmpty { Text(why).font(.caption).foregroundColor(.secondary).lineLimit(1).truncationMode(.tail) }
			}.frame(width: 190, alignment: .leading)
			WaysButton(title: "Resume", ways: m.ways?(m.request(row)) ?? [], main: { m.resume(row) }).accessibilityLabel("Resume " + p.name)
		}
		.padding(.vertical, 8)
	}

	func tint(_ s: String) -> Color { s == "late" || s == "act" ? .red : s == "look" ? .orange : .secondary }
}

// The rows of Your work and the control that shows the rest; the card around them (its title, its grip, Move to and Hide) is the Overview's (AppOverview.swift).
struct WorkSectionView: View {
	@ObservedObject var m: WorkModel
	var body: some View {
		VStack(alignment: .leading, spacing: 0) {
			ForEach(m.shown) { r in
				WorkRowView(m: m, row: r)
				Divider()
			}
			if m.rows.count > workShown {
				Button(m.all ? "Show fewer" : "Show all \(m.rows.count)") { m.set(all: !m.all) }.padding(.top, 8)
			}
		}
	}
}

// MARK: in the window

// The Overview, whole: under the head, over the page's web view, which is hidden on this tab (AppTodo.swift). It is drawn once the helper has sent its document;
// until then, and whenever the helper is gone, the page's own Overview shows, as before. The page keeps its own cards in its document: Waiting on you now is read
// from its card and its buttons are pressed there, so one request goes out, the same bytes as the page's.
final class NativeWork {
	weak var app: StatusApp?
	let work = WorkModel()
	let threads = ThreadsModel()
	let needs = NeedsModel()
	let overview = OverviewModel()
	var needsTimer: Timer?
	var needsDrawn: Bool { enabled && needs.loaded }
	var shared: OverviewShared
	var pane: NSHostingView<OverviewView>!
	var threadsEnabled = false
	var threadsDrawn: Bool { enabled && threadsEnabled && !threads.zones.isEmpty }
	var enabled = false
	var forcedOff = false
	var onOverview = true
	let listsOn = true                // the lists are the Overview's own, in every launch (0.91.0); the key stays for an older reader of the state

	init(app: StatusApp) {
		self.app = app
		shared = OverviewShared(app: app)
		pane = NSHostingView(rootView: OverviewView(o: overview, work: work, threads: threads, needs: needs))
		pane.isHidden = true
		work.open = { [weak app] request in _ = app?.openAsRow(request) }
		work.ways = { [weak app] request in app?.openWays(request) ?? [] }
		threads.ways = work.ways
		threads.open = work.open
		threads.say = { [weak self] text in self?.shared.say(text) }
		shared.watch { [weak self] in
			self?.work.objectWillChange.send()
			self?.threads.objectWillChange.send()
		}
		sharedState.watch("threads-find", [.find]) { [weak self] in self?.threads.readFind(); self?.layout() }     // the search box and its results read the one Find
		work.ways = { [weak self, weak app] request in (self?.shared.launchers.isEmpty == true && self?.shared.noteOffered == false) ? [] : app?.openWays(request) ?? [] }
		threads.ways = work.ways
		threads.onSwitch = { [weak self] in self?.tell(); self?.layout() }
		threads.checks = { [weak app] in app?.nativeTodo?.openChecks() }
		overview.onThought = { [weak self] what in
			guard let self, let t = self.overview.thought else { return }
			if what == "copy" {
				NSPasteboard.general.clearContents()
				NSPasteboard.general.setString(t, forType: .string)
				self.shared.say("Copied your thought. It is gone from this app.")
			}
			self.app?.web?.evaluateJavaScript("try{localStorage.removeItem('garrick-thought')}catch(e){};0")
			self.overview.thought = nil
		}
		overview.onCopy = { [weak self] in self?.shared.say("Copied the request. Paste it to your assistant.") }
		needs.read = { [weak app] script, done in
			app?.web?.evaluateJavaScript(script) { result, _ in done(result as? String ?? "") }
		}
		needs.press = { [weak self] token in
			guard token.range(of: "^[0-9]+-[0-9]+$", options: .regularExpression) != nil else { return }
			self?.app?.web?.evaluateJavaScript("var e=document.querySelector('[data-nat=\"\(token)\"]'),c=document.getElementById('waiting-now'),h=e&&e.closest('[hidden]');e&&!(h&&c&&h!==c&&c.contains(h))&&e.click()")
			for after in [1.0, 4.0] { DispatchQueue.main.asyncAfter(deadline: .now() + after) { self?.refreshNeeds() } }
		}
		needs.go = { [weak app] id in app?.goToWaiting(id) }
	}

	// N2: what the page kept of the layout, read once on the first launch of this release. A page that cannot be asked yet is asked again at its next load.
	// What the page's old A thought card still holds, shown once at the top of the Overview. Blank text is dropped; nothing else is written to the page's storage.
	func readThought() {
		let script = "(function(){try{return localStorage.getItem('garrick-thought')}catch(e){return null}})()"
		app?.web?.evaluateJavaScript(script) { [weak self] result, error in
			guard let self, error == nil else { return }
			guard let t = result as? String else { self.overview.thought = nil; return }
			if t.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
				self.app?.web?.evaluateJavaScript("try{localStorage.removeItem('garrick-thought')}catch(e){};0")
				self.overview.thought = nil
			} else { self.overview.thought = t }
		}
	}

	func importLayout() {
		guard !overview.imported else { return }
		let script = "(function(){try{return localStorage.getItem('garrick-status-layout')||''}catch(e){return null}})()"
		app?.web?.evaluateJavaScript(script) { [weak self] result, error in
			guard let self, error == nil, !self.overview.imported else { return }
			self.overview.importPage(result as? String ?? "")
		}
	}

	// Read the page's card again: when a document arrives, a minute passes, the page is built anew or a button was pressed.
	func refreshNeeds() {
		guard enabled else { return }
		needs.reads += 1
		needs.read(NeedsModel.extract(needs.reads)) { [weak self] json in
			guard let self else { return }
			self.needs.apply(json)
			self.layout()
		}
	}

	func document(_ doc: [String: Any]) {
		work.apply(doc)
		threads.apply(doc)
		if !threadsEnabled {
			threadsEnabled = true
			workActions.nativeZoned += ["park", "wake"].filter { !workActions.nativeZoned.contains($0) }      // the page names them too; the list needs them either way
			workActions.addNativeVerbs()
		}
		guard !enabled, !forcedOff else { refreshNeeds(); return layout() }
		enabled = true
		needsTimer?.invalidate()
		needsTimer = Timer.scheduledTimer(withTimeInterval: 2, repeats: true) { [weak self] _ in self?.refreshNeeds() }
		refreshNeeds()
		importLayout()
		app?.pushAppState()
		layout()
	}

	// The helper is gone: its list is old, so the page's own Overview comes back.
	func gone() {
		guard enabled else { return }
		enabled = false
		needsTimer?.invalidate()
		needs.loaded = false
		work.rows = []
		threads.zones = []
		layout()
		app?.pushAppState()
	}

	func tell() {}              // the page is hidden on this tab, not asked to hide cards one by one (0.91.0)

	func show(_ tab: String) { onOverview = tab == "overview" }

	// What is on the window follows what the helper and the tab row allow (AppTodo.swift decides, for every tab at once).
	func layout() {
		app?.nativeTodo?.reshow()
		tagScroll()
	}

	// The scroll area of the Overview, named for the cases that count them (identifier only; nothing else changes).
	func tagScroll() {
		DispatchQueue.main.async { [weak self] in
			guard let pane = self?.pane else { return }
			func walk(_ v: NSView) {
				if let s = v as? NSScrollView { s.setAccessibilityIdentifier("overview-scroll") }     // every one, so a second is counted as a second
				v.subviews.forEach(walk)
			}
			walk(pane)
		}
	}

	func state() -> [String: Any] {
		["enabled": enabled, "listsOn": listsOn, "needsReads": needs.reads, "onOverview": onOverview, "shown": !pane.isHidden, "rows": work.rows.count, "ids": work.shown.map { $0.id }, "opened": work.opened, "all": work.all, "launchers": shared.launchers, "default": shared.defaultWay, "inbox": shared.inboxCount, "waiting": shared.waitingCount, "threads": !threads.zones.isEmpty, "marks": threads.marks(), "threadRows": Dictionary(uniqueKeysWithValues: threads.zones.flatMap { $0.rows }.map { ($0.id, threads.parked($0)) }), "threadsOnPage": threads.onPage,
		 "needs": needs.loaded, "needsDrawn": needsDrawn, "needsSent": needs.sent, "sent": threads.sent, "overrides": threads.overrides.mapValues { $0 as Any }, "said": threads.said, "threadOpened": threads.opened,
		 "search": ["q": threads.query, "finding": threads.finding, "ready": threads.findReady, "said": threads.findSaid(), "names": threads.found.prefix(threads.findMax).map { $0.name }, "keys": threads.found.prefix(threads.findMax).map { $0.key }, "shownRows": threads.found.prefix(threads.findMax).filter { threads.row(for: $0) != nil }.count] as [String: Any]]
	}
}
