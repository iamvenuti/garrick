// Your work, the Overview's opening list, drawn by the app (0.90.0).
// The facts come from the read helper's `work` document (view_work.document), never from a second reader. The page keeps its own
// Your work card for an app that does not draw this one; with this one in place the card is hidden, so the list shows in one place.
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import AppKit
import Combine
import SwiftUI

// MARK: the ways a row opens

// A way to open a row, as the menu's own row offers it: its label, whether Settings made it what *Resume* or *Open* runs, and what it does.
struct OpenWay: Identifiable {
	var label: String, isDefault: Bool, k: String
	var app: String?                    // the app it opens in, where the launcher knows one: its icon is drawn beside the way; none, no icon
	var run: () -> Void
	var id: String { k }
	var title: String { label + (isDefault ? " (default)" : "") }
	var resumes: Bool { resumeKeys.contains(k) }          // it starts or joins a session; any other way shows the material
}

// The icon of the app a way opens in, at the size a menu item draws.
func wayIcon(_ path: String) -> NSImage {
	let icon = NSWorkspace.shared.icon(forFile: path)
	icon.size = NSSize(width: 16, height: 16)
	return icon
}

// A way as the Resume menu and the hover card list it: its words, with the app's icon where it has one.
struct WayLabel: View {
	var way: OpenWay
	var body: some View {
		if let path = way.app {
			Label { Text(way.title) } icon: { Image(nsImage: wayIcon(path)) }
		} else {
			Text(way.title)
		}
	}
}

extension StatusApp {
	// The ways a row opens in: the menu's own actions for that folder (acts), from the launchers that are on and installed, the ones that resume first, then
	// the ones that show the material. One of each kind is the default: what *Resume* runs and what *Open* runs (Settings › Opening work). A change in what is installed or switched on reaches the menu, so it reaches here the next time the list is drawn.
	func openWays(_ item: [String: Any]) -> [OpenWay] {
		guard let folder = item["folder"] as? String else { return [] }
		var place = menuRow(folder) ?? [:]
		if place.isEmpty {
			let name = item["name"] as? String ?? ""
			place = ["n": name, "w": name, "f": folder]
		}
		if place["u"] == nil, let note = item["note"] as? String { place["u"] = URL(fileURLWithPath: note).absoluteString }
		let choice = sharedState.launch
		let all = acts(place).map { a -> OpenWay in
			let k = a["k"] as? String ?? ""
			return OpenWay(label: rowLabel(a), isDefault: k == choice.resume || k == choice.open, k: k, app: wayApp(a)) { [weak self] in _ = self?.run(a) }
		}
		return all.filter { $0.resumes } + all.filter { !$0.resumes }
	}

	// A way's words on a row: an app that takes the session up is *Resume in* it, as the button and its tooltip say; the others read as the menu bar's do.
	func rowLabel(_ a: [String: Any]) -> String {
		switch a["k"] as? String ?? "" {
		case "cmux": return "Resume in cmux"
		case "claude": return "Resume in Claude"
		case "codex": return "Resume in Codex"
		default: return label(a)
		}
	}

	// The app a way opens in, as the menu's own rows find it for their icon (AppMenu.swift icon): the app macOS opens the note in, or the launcher's app by
	// its bundle. A way with no app that is installed has none.
	func wayApp(_ a: [String: Any]) -> String? {
		let k = a["k"] as? String ?? ""
		// Asked of the system once a minute for each kind of way, so a redraw costs none.
		let ext = (a["u"] as? String).flatMap { URL(string: $0)?.pathExtension } ?? ""
		let key = k + "|" + ext
		if let hit = wayAppCache[key], Date().timeIntervalSince(hit.at) < 60 { return hit.path }
		let path = wayAppLookup(a, k)
		wayAppCache[key] = (path, Date())
		return path
	}

	func wayAppLookup(_ a: [String: Any], _ k: String) -> String? {
		let bundles = ["finder": "com.apple.finder", "cmux": cmuxBundle, "codex": codexBundle, "claude": claudeBundle]
		if k == "note", let u = a["u"] as? String, let url = URL(string: u) { return NSWorkspace.shared.urlForApplication(toOpen: url)?.path }
		if let id = bundles[k] { return NSWorkspace.shared.urlForApplication(withBundleIdentifier: id)?.path }
		return nil
	}
}

var wayAppCache: [String: (path: String?, at: Date)] = [:]

// MARK: the rows

// One open line of a piece of work, as the helper's `work` document has it (view_work.py's ACTION): what the `todo N` chip lists.
struct WorkAction: Identifiable, Equatable {
	var zone = "", file = "", key = "", text = "", said = ""
	var marked = false                  // its thread's next step (#1082)
	var late = false, waiting = false
	var when: String?
	var id: String { zone + "\u{1}" + file + "\u{1}" + key }
}

// A thread's next step, ready to show (#1082, view_work.py's `step`): the marked to-do, with a small first step or without, a step on no list, or that none is chosen.
struct NextStep: Equatable {
	var kind = "", said = "", start = ""
	var none: Bool { kind == "none" }
	var first: String { start.isEmpty ? "" : "First: " + start }
	var line: String { first.isEmpty ? said : said + ". " + first }
	init?(_ v: Any?) {
		guard let d = v as? [String: Any], let k = d["kind"] as? String, let s = d["said"] as? String, !s.isEmpty else { return nil }
		kind = k; said = s; start = k == "start" ? d["start"] as? String ?? "" : ""
	}
}

struct WorkRow: Identifiable, Equatable {
	var id = "", name = "", zone = "", project = "", thread = "", note = "", folder = "", state = "good"
	var next: String?, said: String?, whyText = "", waiting: String?, mine = false, ask = "", moved: String?, example = false
	var chipN = 0, chipLate = 0, chipTip = ""
	var actions: [WorkAction] = []
	var effort: String?, checks: [String] = []
	var step: NextStep?                 // nil from tools of before 0.117.0: the row then says `said` or `next`, as it did
	var stepSaid: String { step?.line ?? said ?? next ?? "No next step written yet" }
	var checkLabel: String {
		let count = checks.count
		return count > 99 ? "99+ errors" : "\(count) error" + (count == 1 ? "" : "s")
	}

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
	var chipTaps = 0                                    // how often a chip's button took a click (--drive)
	@Published var listOpen: String?                    // --drive: the scope of the chip whose list a case opened, "" for none (A2)
	var opened: [[String: String]] = []                 // what a Resume or an Open asked to open, and the way it took (--drive records, and opens nothing)
	var ways: (([String: Any]) -> [OpenWay])?
	var resumed: ((String) -> Void)?                    // *Resume* pressed on a row of a zone: the Start here card's fourth step (#959)
	weak var threads: ThreadsModel?                     // the hover card of a row is the Threads card's (AppThreads.swift)

	func apply(_ doc: [String: Any]) {
		today = doc["today"] as? String ?? today
		rows = (doc["rows"] as? [[String: Any]] ?? []).map { r in
			let chip = r["chip"] as? [String: Any]
			let actions = (r["actions"] as? [[String: Any]] ?? []).map { a in
				WorkAction(zone: a["zone"] as? String ?? "", file: a["file"] as? String ?? "", key: a["key"] as? String ?? "", text: a["text"] as? String ?? "",
				           said: a["said"] as? String ?? "", marked: a["marked"] as? Bool == true, late: a["late"] as? Bool == true, waiting: a["waiting"] as? Bool == true, when: a["when"] as? String)
			}
			return WorkRow(id: r["id"] as? String ?? "", name: r["name"] as? String ?? "", zone: r["zone"] as? String ?? "",
			               project: r["project"] as? String ?? "", thread: r["thread"] as? String ?? "", note: r["note"] as? String ?? "",
			               folder: r["folder"] as? String ?? "", state: r["state"] as? String ?? "good", next: r["next"] as? String,
			               said: r["said"] as? String, whyText: r["why"] as? String ?? "",
			               waiting: r["waiting"] as? String, mine: r["mine"] as? Bool == true, ask: r["ask"] as? String ?? "",
			               moved: r["moved"] as? String, example: r["example"] as? Bool == true,
			               chipN: chip?["n"] as? Int ?? 0, chipLate: chip?["late"] as? Int ?? 0, chipTip: chip?["tip"] as? String ?? "", actions: actions,
			               effort: r["effort"] as? String, checks: r["checks"] as? [String] ?? [], step: NextStep(r["step"]))
		}
	}

	// A line ticked in the chip's list goes the Todo tab's way: the same model, the same verb (NativeWork sets these).
	var tick: ((WorkAction) -> Void)?
	var isDone: ((WorkAction) -> Bool)?
	var said: (() -> String)?                           // what the Todo tab's model says of a tick it refused
	var held: (() -> String?)?                          // why no line can be ticked here: an outbox machine whose outbox was not read (A2)
	func ticked(_ a: WorkAction) -> Bool { isDone?(a) ?? false }

	func set(all on: Bool) { all = on; defaults.set(on ? "1" : "0", forKey: "work.all") }

	var shown: [WorkRow] { all ? rows : Array(rows.prefix(workShown)) }

	// Resume and Open: the row's button, through the way Settings picks for it (`with`).
	func request(_ r: WorkRow) -> [String: Any] { ["folder": r.folder, "name": r.name, "note": workspace.appendingPathComponent(r.note).path] }

	func press(_ r: WorkRow, _ way: OpenWay?) {
		guard let way else { return }
		opened.append(["folder": r.folder, "name": r.name, "note": workspace.appendingPathComponent(r.note).path, "with": way.k])
		if way.resumes && !r.example { resumed?(r.zone) }
		if !driving { way.run() }
	}

	// The list as text, for the snapshot: one line a row, what the page's row says in the same order.
	func lines() -> [String] {
		if rows.isEmpty { return ["work: none"] }                                  // no rows: the page builds no card
		var out = ["work: \(rows.count) piece\(rows.count == 1 ? "" : "s"), most recent first"]
		for r in shown {
			let p = r.place
			var chip = r.chipN > 0 ? "todo \(r.chipN)" : ""
			if !r.checks.isEmpty { chip += " | " + r.checkLabel }
			if let effort = r.effort { chip += " | " + effort }
			out.append("  row: " + p.name + " | " + p.below + " | " + r.stepSaid + " | "
			           + workTouched(r.moved, today: today) + " | " + (r.state == "good" ? "" : r.stateWord) + " | " + r.why + " | " + chip)
		}
		if rows.count > workShown { out.append("  more: " + (all ? "Show fewer" : "Show all \(rows.count)")) }
		return out
	}
}

// MARK: the view

// The `todo N` chip as the page draws it (status.py todo_chip): a button, red when a line is late, with the page's tooltip; a click lists the piece's open
// lines with their boxes (todo_pop). A chip with no lines to list (the document has none for its row) is a label that says its tooltip.
struct TodoChip: View {
	@ObservedObject var m: WorkModel
	var n: Int, late: Int, tip: String, actions: [WorkAction], scope: String
	@State private var shown = false
	var color: Color { late > 0 ? .red : .green }
	var help: String { (tip.isEmpty ? "\(n) open action\(n == 1 ? "" : "s"), none late" : tip) + (actions.isEmpty ? "" : ". Click to list them") }
	var body: some View {
		let face = Text("todo \(n)").font(.caption.weight(.semibold)).padding(.horizontal, 7).padding(.vertical, 1)
			.background(Capsule().fill(color.opacity(0.15))).foregroundColor(color)
		if actions.isEmpty {
			face.help(help).reportFrame("todo-label-" + scope)
		} else {
			Button(action: { m.chipTaps += 1; shown.toggle() }) { face.contentShape(Capsule()) }
				.buttonStyle(.plain).help(help)
				.accessibilityLabel("todo \(n)" + (late > 0 ? ", \(late) late" : ""))
				.accessibilityIdentifier("todo-chip-" + scope).reportFrame("todo-chip-" + scope)
				.popover(isPresented: $shown, arrowEdge: .bottom) { TodoListView(m: m, actions: actions) }
				.onReceive(m.$listOpen.compactMap { $0 }) { open in shown = open == scope }
		}
	}
}

// The word on a line that is its thread's next step. Not "Next" alone, which is the name of a section on the same page.
let todoNextWord = "Next step"

// What the list says, as words: its head and, for each line, its text and its date (a late line says since when). The view and the drive read these.
func todoListHead(_ actions: [WorkAction]) -> String {
	let late = actions.filter { $0.late }.count
	return "\(actions.count) open" + (late > 0 ? " \u{00B7} \(late) late" : ", none late")
}

func todoListMeta(_ a: WorkAction, today: String) -> String {
	let day = a.late && !a.said.isEmpty ? a.said : (a.when == nil ? "" : todoChip(TodoRow(when: a.when, waiting: a.waiting), today: today))
	return a.marked ? (day.isEmpty ? todoNextWord : todoNextWord + " \u{00B7} " + day) : day
}

// The list a chip opens: each open line with its box and its date, late first as the document has them. A tick goes the Todo tab's way.
struct TodoListView: View {
	@ObservedObject var m: WorkModel
	var actions: [WorkAction]
	var body: some View {
		VStack(alignment: .leading, spacing: 8) {
			Text(todoListHead(actions)).font(.caption.weight(.semibold)).foregroundColor(.secondary)
			// Held back as the Todo pane is (A2): on an outbox machine whose outbox was not read, a line may already wait to be ticked, and
			// nothing here could show it. So no line and no box, only why.
			if let why = m.held?() {
				Text(why).font(.caption).foregroundColor(.secondary).fixedSize(horizontal: false, vertical: true)
					.accessibilityIdentifier("todo-list-held")
			} else {
				ForEach(actions) { a in
					let words = todoSplit(a.text).text, done = m.ticked(a)
					HStack(alignment: .top, spacing: 8) {
						Button(action: { m.tick?(a) }) {
							Image(systemName: done ? "checkmark.square.fill" : "square").font(.system(size: 15)).foregroundColor(done ? .green : .secondary)
						}
						.buttonStyle(.plain).help(done ? "Reopen" : "Mark done")
						.accessibilityLabel((done ? "Reopen: " : "Mark done: ") + String(words.prefix(80)))
						VStack(alignment: .leading, spacing: 2) {
							Text(words).strikethrough(done).foregroundColor(done ? .secondary : .primary).fixedSize(horizontal: false, vertical: true)
							let meta = todoListMeta(a, today: m.today)
							if !meta.isEmpty { Text(meta).font(.caption).foregroundColor(a.late ? .red : .secondary) }
						}
					}
				}
				if let refused = m.said?(), !refused.isEmpty { Text(refused).font(.caption).foregroundColor(.red).fixedSize(horizontal: false, vertical: true) }
			}
		}.padding(12).frame(minWidth: 260, maxWidth: 420, alignment: .leading)
	}
}

// A row of Your work opens the same card as a Threads row, on hover and on focus.
struct WorkCard: ViewModifier {
	@ObservedObject var m: WorkModel
	var row: WorkRow
	func body(content: Content) -> some View {
		if let t = m.threads { content.threadCard(t, id: t.cardId(work: row)) { t.card(work: row) } } else { content }
	}
}

// The last check's plain explanations only. Editing a note stays in the Context queue.
struct WorkCheckChip: View {
	var row: WorkRow
	@State private var shown = false

	var body: some View {
		Button(action: { shown.toggle() }) {
			Text(row.checkLabel).font(.caption.weight(.semibold)).lineLimit(1).padding(.horizontal, 7).padding(.vertical, 1)
				.background(Capsule().fill(Color.red.opacity(0.15))).foregroundColor(.red).contentShape(Capsule())
		}
		.buttonStyle(.plain).help("See what the last check found")
		.accessibilityLabel("Show \(row.checks.count) check errors for " + row.place.name)
		.accessibilityIdentifier("check-" + row.id).reportFrame("check-" + row.id)
		.popover(isPresented: $shown, arrowEdge: .bottom) {
			ScrollView {
				VStack(alignment: .leading, spacing: 10) {
					Text(row.place.name).bold()
					ForEach(row.checks.indices, id: \.self) { i in
						Text(row.checks[i]).fixedSize(horizontal: false, vertical: true)
					}
				}.padding(12).frame(maxWidth: .infinity, alignment: .leading)
			}.frame(width: 320, height: 180)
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
				if let effort = row.effort {
					Text(effort).font(.caption).monospacedDigit().foregroundColor(.secondary)
						.fixedSize(horizontal: false, vertical: true)
						.help("Recorded active time and estimated cost over the last 30 days")
						.accessibilityIdentifier("effort-" + row.id).reportFrame("effort-" + row.id)
				}
			}.frame(width: 190, alignment: .leading)
			VStack(alignment: .leading, spacing: 2) {
				if let step = row.step {
					Text(step.said).foregroundColor(step.none ? .secondary : .primary.opacity(0.85))
					if !step.first.isEmpty { Text(step.first).font(.caption).foregroundColor(PageMeasure.soft) }
				} else if let n = row.said ?? row.next { Text(n).foregroundColor(.primary.opacity(0.85)) }
				else { Text("No next step written yet").foregroundColor(.secondary) }
				Text(workTouched(row.moved, today: m.today)).font(.caption).foregroundColor(.secondary)
			}.frame(maxWidth: .infinity, alignment: .leading)
			VStack(alignment: .leading, spacing: 4) {
				HStack(spacing: 6) {
					if row.state != "good" {
						Text(row.stateWord).font(.caption.weight(.semibold)).padding(.horizontal, 8).padding(.vertical, 2)
							.background(Capsule().fill(tint(row.state).opacity(0.16))).foregroundColor(tint(row.state))
					}
					if row.chipN > 0 { TodoChip(m: m, n: row.chipN, late: row.chipLate, tip: row.chipTip, actions: row.actions, scope: row.id) }
					if !row.checks.isEmpty { WorkCheckChip(row: row) }
				}
				if !row.why.isEmpty { Text(row.why).font(.caption).foregroundColor(.secondary).lineLimit(1).truncationMode(.tail) }
			}.frame(width: 190, alignment: .leading)
			if let t = m.threads {
				RowOpenButton(info: t.card(work: row), name: p.name, ident: "work-" + row.id, press: { m.press(row, $0) }, closeCard: { t.closeCard() })
			}
		}
		.padding(.vertical, 8)
		.modifier(WorkCard(m: m, row: row))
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
	var unfolded: (zone: String, project: String)?          // --drive: the project a link to a row of the Threads card last unfolded (P7c)
	let needs = NeedsModel()
	let overview = OverviewModel()
	var todoWatch: AnyCancellable?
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
		threads.say = { [weak self] text in self?.shared.say(text) }
		shared.watch { [weak self] in
			self?.work.objectWillChange.send()
			self?.threads.objectWillChange.send()
		}
		sharedState.watch("threads-find", [.find]) { [weak self] in self?.threads.readFind(); self?.layout() }     // the search box and its results read the one Find
		work.ways = { [weak self, weak app] request in (self?.shared.launchers.isEmpty == true && self?.shared.noteOffered == false) ? [] : app?.openWays(request) ?? [] }
		threads.ways = work.ways
		threads.work = work
		threads.zoneOpened = { [weak app] zone in app?.graphFollows(zone) }
		work.threads = threads
		// A tick in a chip's list is the Todo tab's own: its model, its verb, its box as clicked.
		func line(_ a: WorkAction) -> TodoRow { TodoRow(zone: a.zone, file: a.file, key: a.key, text: a.text) }
		// A tick is refused while the outbox is held (A2), whoever asks: the list draws no box then, and the drive's tick meets this too.
		work.tick = { [weak app] a in
			guard let todo = app?.nativeTodo, todo.outboxHeld == nil else { return }
			todo.todo.said = ""; todo.todo.tick(line(a))
		}
		work.held = { [weak app] in app?.nativeTodo?.outboxHeld }
		work.said = { [weak app] in app?.nativeTodo?.todo.said ?? "" }
		work.isDone = { [weak app] a in app?.nativeTodo?.todo.shownDone(line(a)) ?? false }
		threads.onSwitch = { [weak self] in self?.tell(); self?.layout() }
		overview.onThought = { [weak self] what in
			guard let self, let t = self.overview.thought else { return }
			if what == "copy" {
				NSPasteboard.general.clearContents()
				NSPasteboard.general.setString(t, forType: .string)
				self.shared.say("Copied your thought. It is gone from this app.")
			}
			defaults.removeObject(forKey: self.kThought)
			self.overview.thought = nil
		}
		overview.onCopy = { [weak self] in self?.shared.say("Copied the request. Paste it to your assistant.") }
		overview.onGuide = { [weak app] place in app?.openGuide(at: place) }
		overview.onSetup = { [weak app] key in               // the case and the key, never a folder or words (#1065): page_action.py's session-url makes the link
			if workActions.app == nil { workActions.app = app }
			workActions.send(["verb": "session-url", "key": key, "do": "setup"])
		}
		overview.onGet = { [weak app] url in if driving { app?.heard.append("session:get " + url.absoluteString) } else { NSWorkspace.shared.open(url) } }
		overview.onRecord = { [weak app] what in
			if workActions.app == nil { workActions.app = app }
			workActions.act(["verb": "first-steps", "done": what], say: "", lines: nil)
		}
		work.resumed = { [weak self] zone in self?.overview.resumed(zone: zone); self?.layout() }
		threads.resumed = work.resumed
		needs.go = { [weak app] id in app?.goToWaiting(id) }
		// Process the Inbox from the helper's row, as the menu's row runs it, with the same visible session to fall back on (P3)
		needs.inbox = { [weak app] in if let app { if let act = app.inbox()?.act { app.runInbox(act) } else { app.act(["verb": "inbox-run"]) } } }
		// 0.96.0 (P6a): the rows the helper sends whole. A button's request goes through the app's one owner of what is in flight, to page_action.py,
		// as the page's own button sends it; a link opens the app's tab (the Todo list on its zone, Status at a card, the Context tab for the checks),
		// a file of the workspace through the app's own check, or a page in the browser; Try again opens Settings at the update.
		needs.act = { [weak app, weak self] req, say in
			if workActions.app == nil { workActions.app = app }       // nothing else may have named the app the requests leave through yet
			workActions.act(req, say: say, lines: nil)
			self?.needs.acted.append(req["verb"] as? String ?? "")        // --drive: written once the request was handed on, never at the press
		}
		needs.settings = { section in if nativeSettings.enabled { nativeSettings.open(section) } }
		// Try again with no page (P7c): Settings at About, where the reply shows, and the update sent from there through act(), as its own button does.
		needs.retryUpdate = { if nativeSettings.enabled { nativeSettings.model.update() } }
		needs.redraw = { [weak self] in self?.layout() }
		needs.place = { defaults.string(forKey: kPlace) ?? "" }
		needs.nav = { [weak app, weak self] href, tz in
			guard let app, let todo = app.nativeTodo else { return }
			if href.hasPrefix("#") {
				let to = String(href.dropFirst())
				if to == "todolist" { todo.choose("todo"); if !tz.isEmpty { todo.todo.choose(zone: tz) } }
				else if to == "checks" { todo.openChecks() }
				else if nativeStatus.enabled, nativeStatus.model.cards.contains(to) { todo.choose("status"); nativeStatus.model.lead(to) }      // M4: any card of Status, at that card
				else if ["calls", "jobs", "repos"].contains(to) { todo.choose("status") }
				else if to.hasPrefix("row-"), let self, self.unfold(anchor: to) { todo.choose("overview") }      // a drifted file's project, unfolded (P7c)
				else { todo.choose("overview") }
			} else if let url = URL(string: href), url.isFileURL { app.openLink(url) }
			else if let url = URL(string: href), url.scheme == "https" { NSWorkspace.shared.open(url) }
		}
		// A row that leads to the Repositories or the Jobs card opens Status at that card where the app draws Status, as the page's link does (0.95.0, L4).
		needs.card = { [weak app] card in
			guard ["repos", "jobs"].contains(card), nativeStatus.enabled, nativeStatus.model.cards.contains(card), let todo = app?.nativeTodo else { return false }
			todo.choose("status")
			nativeStatus.model.lead(card)
			return true
		}
	}

	// A link to a row of the Threads card (`#row-<zone>-<project>[-<thread>]`, status.py `row_anchor`), as a drifted file's row in Waiting on you now has
	// it: its zone opened and its project unfolded on the Overview, as the page's link did (0.97.0, P7c). False when no project of the card has that id.
	func unfold(anchor: String) -> Bool {
		func id(_ parts: [String]) -> String {
			"row-" + parts.filter { !$0.isEmpty }.joined(separator: "/").lowercased()
				.replacingOccurrences(of: "[^a-z0-9]+", with: "-", options: .regularExpression).trimmingCharacters(in: CharacterSet(charactersIn: "-"))
		}
		for z in threads.zones {
			for r in z.rows where id([r.zone, r.project]) == anchor || id([r.zone, r.project, r.thread]) == anchor {
				threads.setZone(r.zone, folded: false)
				threads.setFold(zone: r.zone, project: r.project, held: r.held, open: true)
				unfolded = (r.zone, r.project)
				return true
			}
		}
		return false
	}

	// What the page's old A thought card held, read once into the app's own settings by 0.96.0 (P6e) and shown from there at the top of the
	// Overview until it is copied or closed. The page's storage is not read any more (0.97.0, decision 3).
	let kThought = "overview.thought"
	func readThought() { overview.thought = defaults.string(forKey: kThought) }

	func document(_ doc: [String: Any]) {
		if todoWatch == nil, let t = app?.nativeTodo?.todo {        // a box ticked in a chip's list is drawn from the Todo tab's model: redraw with it
			todoWatch = t.$overrides.sink { [weak self] _ in DispatchQueue.main.async { self?.work.objectWillChange.send() } }
		}
		work.apply(doc)
		threads.apply(doc)
		overview.take(FirstSteps(doc["steps"]))
		overview.take(setup: doc["setup"] as? Bool)
		threads.dropGoneCard()
		threads.refreshOffers()
		if !threadsEnabled {
			threadsEnabled = true
			workActions.nativeZoned += ["park", "wake"].filter { !workActions.nativeZoned.contains($0) }      // the page names them too; the list needs them either way
			workActions.addNativeVerbs()
		}
		guard !enabled, !forcedOff else { return layout() }
		enabled = true
		readThought()
		layout()
	}

	// The helper is gone: its list is old, so the page's own Overview comes back.
	func gone() {
		needs.helper = nil                // the helper's rows are old with it (P3)
		guard enabled else { return }
		enabled = false
		needs.loaded = false
		work.rows = []
		threads.zones = []
		layout()
	}

	func tell() {}              // the page is hidden on this tab, not asked to hide cards one by one (0.91.0)

	func show(_ tab: String) { onOverview = tab == "overview"; if !onOverview { threads.closeCard() } }

	// What is on the window follows what the helper and the tab row allow (AppTodo.swift decides, for every tab at once).
	func layout() {
		app?.nativeTodo?.reshow()
		if pane.isHidden { threads.closeCard() }          // Settings or another tab covers the Overview: no card stays up over it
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
		["enabled": enabled, "held": work.held?() ?? NSNull(), "cardDrawn": threads.cardDrawn ?? NSNull(), "listsOn": listsOn, "onOverview": onOverview, "shown": !pane.isHidden, "rows": work.rows.count, "ids": work.shown.map { $0.id }, "opened": work.opened, "all": work.all, "launchers": shared.launchers, "default": shared.defaultWay, "inbox": shared.inboxCount, "waiting": shared.waitingCount, "threads": !threads.zones.isEmpty, "marks": threads.marks(), "threadRows": Dictionary(uniqueKeysWithValues: threads.zones.flatMap { $0.rows }.map { ($0.id, threads.parked($0)) }), "threadsOnPage": threads.onPage, "folds": threads.unfolded.sorted(), "zoneFolds": threads.zonesFolded.sorted(), "zoneSaid": Dictionary(uniqueKeysWithValues: threads.zones.map { ($0.name, threads.zoneSaid($0)) }), "cardOpen": threads.cardOpen ?? NSNull(), "cardOpened": threads.cardOpened, "threadsOpened": threads.opened.count, "threadsOpenedLast": threads.opened.last ?? [:], "lit": threads.lit ?? NSNull(), "overCard": threads.overCard, "card": threads.openInfo()?.lines() ?? [], "cardEntries": threads.openInfo()?.entryWords() ?? [],
		 "needs": needs.loaded, "needsDrawn": needsDrawn, "needsSent": needs.sent, "needsWhole": needs.whole, "needsActed": needs.acted, "needsFirst": needs.groups.flatMap { $0.rows }.map { [$0.text, $0.buttons.first.map { $0.nav ? "link" : "button" } ?? ""] }, "sent": threads.sent, "overrides": threads.overrides.mapValues { $0 as Any }, "said": threads.said, "threadOpened": threads.opened,
		 "search": ["q": threads.query, "finding": threads.finding, "ready": threads.findReady, "said": threads.findSaid(), "names": threads.found.prefix(threads.findMax).map { $0.name }, "keys": threads.found.prefix(threads.findMax).map { $0.key }, "shownRows": threads.found.prefix(threads.findMax).filter { threads.row(for: $0) != nil }.count] as [String: Any]]
	}
}
