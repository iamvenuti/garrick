// The Overview, drawn whole by the app (0.91.0): one scroll area under the head, the cards in the order the person chose, each with its grip, Move to and Hide.
// The cards are Waiting on you now, Your work, Threads and, where the page has nothing yet, Start here (the graph's card is Explore's own web view, AppExplore.swift: ExploreWindow(card: true)). Their facts are
// the read helper's `work` document and the page's own Waiting on you now card, as 0.90.0 read them; the page is not shown on this tab.
// Where each card sits and which are hidden is the app's own: it is kept in the app's settings, read once from the page's old storage on the first launch of
// this release (N2), and never written back there.
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import AppKit
import SwiftUI
import UniformTypeIdentifiers

// MARK: the layout

let overviewPlaces = ["top", "left", "right", "bottom"]
let overviewPlaceWords = ["top": "Top of the Overview", "left": "Left column", "right": "Right column", "bottom": "Bottom of the Overview"]
let overviewCardIds = ["start", "waiting-now", "your-work", "threads", "graph"]
let overviewTitles = ["start": "Start here", "waiting-now": "Waiting on you now", "your-work": "Your work", "threads": "Threads", "graph": "Explore"]
let overviewColumn: CGFloat = 1200          // N3: a column of cards is no wider than this
let overviewColumnLeast: CGFloat = 560      // and no narrower than this when there are two: a card's row (name, chips, buttons) and a graph stay readable. A 14-inch laptop (1512 points) fits two
let overviewGap: CGFloat = 16
let overviewPad: CGFloat = 24

// What the page keeps in its own storage (`garrick-status-layout`, v 2): where each card sits by slot, and which are hidden. The page's slots are the app's places;
// the slots of the other tabs hold cards the app does not draw here.
func overviewDefaultPlaces() -> [String: [String]] {
	["top": ["start", "waiting-now", "your-work"], "left": ["threads"], "right": ["graph"], "bottom": []]
}

struct OverviewLayout: Equatable {
	var places: [String: [String]] = overviewDefaultPlaces()
	var hidden: [String] = []

	// Every card is in exactly one place: one the layout lacks goes to its default place, one named twice stays at the first.
	mutating func normalise() {
		var seen: Set<String> = []
		for p in overviewPlaces { places[p] = (places[p] ?? []).filter { overviewCardIds.contains($0) && seen.insert($0).inserted } }
		for (p, ids) in overviewDefaultPlaces() { for id in ids where !seen.contains(id) { places[p, default: []].append(id); seen.insert(id) } }
		hidden = hidden.filter { overviewCardIds.contains($0) }
		var h: Set<String> = []
		hidden = hidden.filter { h.insert($0).inserted }
	}

	func place(of id: String) -> String? { overviewPlaces.first { places[$0]?.contains(id) == true } }

	mutating func move(_ id: String, to place: String, before: String? = nil) {
		guard overviewPlaces.contains(place), overviewCardIds.contains(id), id != before else { return }
		for p in overviewPlaces { places[p]?.removeAll { $0 == id } }
		var list = places[place] ?? []
		if let b = before, let i = list.firstIndex(of: b) { list.insert(id, at: i) } else { list.append(id) }
		places[place] = list
	}

	var json: String {
		let obj: [String: Any] = ["v": 1, "c": places, "h": hidden]
		return (try? JSONSerialization.data(withJSONObject: obj, options: [.sortedKeys])).flatMap { String(data: $0, encoding: .utf8) } ?? "{}"
	}

	static func from(saved text: String?) -> OverviewLayout? {
		guard let text, let data = text.data(using: .utf8), let top = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any], top["v"] as? Int == 1 else { return nil }
		var out = OverviewLayout()
		var places: [String: [String]] = [:]
		for (slot, ids) in top["c"] as? [String: Any] ?? [:] where overviewPlaces.contains(slot) { places[slot] = (ids as? [Any] ?? []).compactMap { $0 as? String } }
		out.places = places
		out.hidden = (top["h"] as? [Any] ?? []).compactMap { $0 as? String }
		out.normalise()
		return out
	}
}

// The five first steps (#959), as the helper's `work` document says them: each true, false, or nil where the workspace cannot be read, which shows no tick
// and closes nothing. `example` is the worked example's zone, whose rows count for no step.
struct FirstSteps: Equatable {
	var project, meeting, briefed, wrapped, resumed, closed: Bool?
	var example = ""

	init?(_ doc: Any?) {
		guard let d = doc as? [String: Any] else { return nil }
		func flag(_ k: String) -> Bool? { d[k] as? Bool }
		project = flag("project"); meeting = flag("meeting"); briefed = flag("briefed"); wrapped = flag("wrapped"); resumed = flag("resumed"); closed = flag("closed")
		example = d["example"] as? String ?? ""
	}

	var done: [Bool?] { [project, meeting, briefed, wrapped, resumed] }
	var all: Bool { done.allSatisfy { $0 == true } }
}

// A step's one line: its title, the words to say (none where the step is a button of Garrick's own), what stands after them or instead of them, and its
// place in the Guide. docs/app/overview.md says
// the same words in *The five first steps*; tests/test_first_steps.py holds them together.
struct FirstStep {
	let title: String, say: String?, line: String, guide: String
}

let firstSteps = [
	FirstStep(title: "Say what you need to prepare", say: "help me prepare my next supplier call with Northwind Paper, for Acme", line: "",
	          guide: "guide-first-session--1-say-what-you-need-to-prepare"),
	FirstStep(title: "Give Garrick one conversation", say: "file these as notes of my call", line: "with your own notes; Copy takes this sentence with sample notes after it",
	          guide: "guide-first-session--2-give-it-one-conversation"),
	FirstStep(title: "Get a brief from Garrick", say: "prepare a brief for the supplier call and save it", line: "",
	          guide: "guide-first-session--3-get-something-useful-back"),
	FirstStep(title: "Save where you stand", say: "wrap it", line: "", guide: "guide-first-session--4-save-where-you-stand"),
	FirstStep(title: "Come back to it", say: nil, line: "Press Resume on the row of the work you saved.", guide: "guide-first-session--5-open-a-fresh-chat-and-resume"),
]

// *Set up Garrick*, the line above the five steps (#1065). It is no step: the card and the core read the five by their number. page_action.py holds
// the same words for the link, and a test keeps the two the same.
let setupWords = "Set up Garrick"
let setupApps: [(key: String, name: String, get: String, page: String)] = [
	("claude", "Claude", "Get Claude", "https://claude.com/download"),
	("codex", "Codex", "Get ChatGPT", "https://learn.chatgpt.com/docs/app")]
var workspacePlace: String { (workspace.path as NSString).abbreviatingWithTildeInPath }

// The invented supplier's call to paste in step 2; docs/first-session.md holds the same words.
let firstNotes = "Call with Northwind Paper for Acme. They hold the price to March if Acme orders 40 pallets a quarter. "
	+ "Delivery moves to Wednesdays. I owe Acme a comparison of both offers by Friday."

final class OverviewModel: ObservableObject {
	@Published var steps: FirstSteps?
	// Whether "Set up Garrick" was done, as the helper says beside the steps: nil where the core says nothing of it or cannot read it, and the card is then
	// as it was without the line. Done, the line is gone: the five steps are the card's own.
	@Published var setup: Bool?
	@Published var setupSaid = ""                   // what came of the line's last press, said in the line: the window draws no toast
	var onSetup: (String) -> Void = { _ in }        // the assistant app pressed, "claude" or "codex"
	var onGet: (URL) -> Void = { _ in }             // where to get one, opened in the browser
	var linkTaken = true                            // --drive: whether the app of a new session's link takes it
	// Whether this workspace's card began on a workspace with nothing wrapped: it then stays through the wrap, until it is done or closed. Kept in the app's
	// settings by the workspace's path; a workspace first seen with a wrapped piece of work is never marked, so it never shows the card.
	@Published var stepsNew = defaults.string(forKey: "steps.new") == workspace.path
	var onRecord: (String) -> Void = { _ in }       // "resumed" or "closed", to be kept in the workspace
	var recorded: [String] = []                     // --drive: what was asked to be kept
	var onGuide: (String) -> Void = { _ in }
	var guided: [String] = []                       // --drive: the Guide places asked for
	@Published var layout = OverviewLayout()
	@Published var folded: Set<String> = []
	var moves: [[String: String]] = []              // --drive: what Move to, a drag and Hide did, in order
	var imported = false                            // the page's old layout was read (or none was there to read)
	var copied = 0                                  // Start here's Copy the request, pressed (--drive)
	var frames: [String: CGRect] = [:]              // --drive: where each card and its grip, Move to and Hide are, in the Overview's own coordinates (the cases measure them)
	var onCopy: () -> Void = {}
	@Published var scrollTarget: String?            // the card the view scrolls to (the head's graph button, when the graph is a card)
	@Published var graphOn = false                  // the graph card is on the Overview (the setting "graph-place" says "overview" and Explore has a page)
	var graphView: NSView?                          // Explore's web view, the card's content
	@Published var narrow = false                   // the window is too narrow for two columns: Left and Right column stack (the Move to menu says so)
	@Published var thought: String?                 // a note typed into the page's old A thought card, still kept in its storage (shown once, at the top)
	var thoughtDone: [String] = []                  // --drive: "copy" or "close", as pressed
	var onThought: (String) -> Void = { _ in }      // "copy" or "close": the app copies it if asked, and takes the note from the page's storage

	init() {
		if let saved = OverviewLayout.from(saved: defaults.string(forKey: "overview.layout")) { layout = saved }
		imported = defaults.string(forKey: "overview.imported") == "1" || defaults.string(forKey: "overview.layout") != nil
		folded = Set((defaults.stringArray(forKey: "overview.folded") ?? []))
		sharedState.watch("start-here", [.launch]) { [weak self] in if self?.setup == false { self?.objectWillChange.send() } }      // an assistant app installed, or its switch
	}

	func save() {
		defaults.set(layout.json, forKey: "overview.layout")
		defaults.set("1", forKey: "overview.imported")
		imported = true
		defaults.set(Array(folded).sorted(), forKey: "overview.folded")
	}

	func move(_ id: String, to place: String, before: String? = nil) {
		var l = layout
		l.move(id, to: place, before: before)
		guard l != layout else { return }
		layout = l
		moves.append(["move": id, "to": place, "before": before ?? ""])
		save()
	}

	func take(_ now: FirstSteps?) {
		guard let now else { return }            // a document with no steps says nothing new of them: the card stays as it was
		if steps != now { steps = now }          // and one that says the same steps redraws nothing
		if now.all { if stepsNew { stepsNew = false; defaults.removeObject(forKey: "steps.new") } }
		else if now.wrapped == false && now.closed != true && !stepsNew { stepsNew = true; defaults.set(workspace.path, forKey: "steps.new") }
	}

	func take(setup now: Bool?) {
		guard setup != now else { return }
		setup = now
		setupSaid = ""
	}

	// The assistant apps the line has a button for: on this Mac and switched on in Settings, as *Resume* offers them.
	var setupWays: [String] { setupApps.map(\.key).filter(sharedState.launch.launchers.contains) }

	// The line's own words: what a button does, or why there is none.
	var setupLine: String {
		if !setupSaid.isEmpty { return setupSaid }
		if !setupWays.isEmpty { return "Opens a new session in this workspace with the words typed in. Press Enter there to send them." }
		let here = defaults.stringArray(forKey: kInstalled) ?? [], off = setupApps.filter { here.contains($0.key) }.map(\.name)
		let paste = "copy the words and paste them into a new session in \(workspacePlace)."
		if off.isEmpty { return "You need Claude\u{2019}s desktop app, or Codex in the ChatGPT desktop app. With an assistant in Terminal, " + paste }
		return off.joined(separator: " and ") + (off.count == 1 ? " is" : " are") + " switched off in Settings, under Opening work. Switch one on, or " + paste
	}

	// Where to get an assistant app: only where this Mac has none.
	var setupGets: [String] { setupWays.isEmpty && (defaults.stringArray(forKey: kInstalled) ?? []).allSatisfy { k in !setupApps.contains { $0.key == k } } ? setupApps.map(\.key) : [] }

	func copySetup() {
		copied += 1
		if !driving {
			NSPasteboard.general.clearContents()
			NSPasteboard.general.setString(setupWords, forType: .string)
		}
		setupSaid = "The clipboard now holds \u{201C}\(setupWords)\u{201D}. Paste it into a new session in \(workspacePlace)."
	}

	// The one line of the card marked as next: *Set up Garrick* while it is not done, then the first step not done, one that cannot be read included.
	var next: String {
		if setup == false { return "setup" }
		return String((steps?.done.firstIndex { $0 != true } ?? 0) + 1)
	}

	// Start here. With no steps to read (an older workspace's core) it shows where the Overview has nothing, as it did.
	func startShown(nothing: Bool) -> Bool {
		guard let s = steps else { return nothing }
		return s.closed != true && !s.all && (stepsNew || s.wrapped == false)
	}

	// *Settings* can bring a closed card back, until its five steps are done.
	var canReturn: Bool { steps.map { $0.closed == true && !$0.all } ?? false }

	func bringBack() {
		guard canReturn, var s = steps else { return }
		s.closed = false
		steps = s
		if !stepsNew { stepsNew = true; defaults.set(workspace.path, forKey: "steps.new") }
		show("start")                 // and out of Hidden cards, where an older release's cross put it
		record("back")
	}

	func record(_ what: String) {
		recorded.append(what)
		onRecord(what)
	}

	// *Resume* pressed on a row of the zone `zone`: kept once, while the card is there to tick it.
	func resumed(zone: String) {
		guard var s = steps, s.resumed != true, startShown(nothing: false), zone != s.example else { return }
		s.resumed = true
		steps = s             // shown at once; the workspace's own word, in the next document, is what is kept (take)
		record("resumed")
	}

	func copy(step: Int) {
		guard firstSteps.indices.contains(step), let words = firstSteps[step].say else { return }
		copied += 1
		if !driving {
			NSPasteboard.general.clearContents()
			NSPasteboard.general.setString(step == 1 ? words + ":\n" + firstNotes : words, forType: .string)
		}
		onCopy()
	}

	func guide(step: Int) {
		guard firstSteps.indices.contains(step) else { return }
		guided.append(firstSteps[step].guide)
		onGuide(firstSteps[step].guide)
	}

	func hide(_ id: String) {
		// Closing Start here is kept in the workspace, not in the layout: *Settings* can bring it back.
		if id == "start", var s = steps {
			s.closed = true
			steps = s
			moves.append(["hide": id])
			return record("closed")
		}
		guard !layout.hidden.contains(id) else { return }
		layout.hidden.append(id)
		moves.append(["hide": id])
		save()
	}

	func show(_ id: String) {
		guard layout.hidden.contains(id) else { return }
		layout.hidden.removeAll { $0 == id }
		moves.append(["show": id])
		save()
	}

	// Reset view in Settings: the page's own storage is cleared by the page, and the app's layout, its note that the page's was read and its folds go too, so
	// every card is back in its first place, shown and open.
	func reset() {
		layout = OverviewLayout()
		folded = []
		imported = false
		for key in ["overview.layout", "overview.imported", "overview.folded"] { defaults.removeObject(forKey: key) }
		moves.append(["reset": ""])
	}

	// Reset view keeps the page's layout marked as read (M2), so a layout the page still holds is not read in again at the next load.
	func markImported() {
		imported = true
		defaults.set("1", forKey: "overview.imported")
	}

	func fold(_ id: String) {
		if folded.contains(id) { folded.remove(id) } else { folded.insert(id) }
		save()
	}
}

// MARK: the card

struct OverviewCardView<Body: View>: View {
	@ObservedObject var o: OverviewModel
	let id: String
	let title: String
	var meta = ""
	var tools: AnyView?
	let content: Body

	init(o: OverviewModel, id: String, title: String, meta: String = "", tools: AnyView? = nil, @ViewBuilder content: () -> Body) {
		self.o = o; self.id = id; self.title = title; self.meta = meta; self.tools = tools; self.content = content()
	}

	var body: some View {
		let open = !o.folded.contains(id)
		VStack(alignment: .leading, spacing: 0) {
			HStack(alignment: .firstTextBaseline, spacing: 8) {
				Button(action: { o.fold(id) }) {
					Image(systemName: open ? "chevron.down" : "chevron.right").frame(width: 14, height: 14).contentShape(Rectangle())
				}.buttonStyle(.plain).accessibilityLabel((open ? "Fold " : "Open ") + title)
				Text(title).font(.headline)
				if !meta.isEmpty { Text(meta).font(.caption).foregroundColor(.secondary) }
				if let tools { tools }
				Spacer(minLength: 8)
				grip
				moveMenu
				Button(action: { o.hide(id) }) { Image(systemName: "xmark").frame(width: 22, height: 20).contentShape(Rectangle()) }
					.buttonStyle(.plain).help("Hide this card").accessibilityLabel("Hide " + title).accessibilityIdentifier("overview-hide-" + id).reportFrame("overview-hide-" + id)
			}
			.padding(.horizontal, 14).padding(.vertical, 10)
			if open {
				Divider()
				content.padding(14).frame(maxWidth: .infinity, alignment: .leading).accessibilityIdentifier("overview-content-" + id).reportFrame("overview-content-" + id)
			}
		}
		.background(RoundedRectangle(cornerRadius: 12).fill(Color(nsColor: .controlBackgroundColor)))
		.overlay(RoundedRectangle(cornerRadius: 12).stroke(Color.secondary.opacity(0.25)))
		.accessibilityElement(children: .contain)
		.accessibilityIdentifier("overview-card-" + id)
		.reportFrame("overview-card-" + id)
		.onDrop(of: [UTType.plainText], delegate: CardDrop(o: o, target: id))
	}

	var grip: some View {
		Image(systemName: "line.3.horizontal").frame(width: 22, height: 20).foregroundColor(.secondary).contentShape(Rectangle())
			.onDrag { NSItemProvider(object: id as NSString) }
			.help("Drag to move").accessibilityLabel("Drag " + title + " to move it").accessibilityIdentifier("overview-grip-" + id).reportFrame("overview-grip-" + id)
	}

	// Left and Right column only sit side by side from a wider window: the menu says so while the window is narrow.
	func moveWords(_ p: String) -> String {
		let w = overviewPlaceWords[p] ?? p
		return o.narrow && (p == "left" || p == "right") ? w + " (side by side in a wider window)" : w
	}

	var moveMenu: some View {
		Menu {
			ForEach(overviewPlaces, id: \.self) { p in
				Button(moveWords(p)) { o.move(id, to: p) }
			}
		} label: { Image(systemName: "arrow.up.and.down.and.arrow.left.and.right").frame(width: 22, height: 20) }
		.menuStyle(.borderlessButton).menuIndicator(.hidden).fixedSize().help("Move to…")
		.accessibilityLabel("Move " + title + " to another place").accessibilityIdentifier("overview-move-" + id).reportFrame("overview-move-" + id)
	}
}

struct CardDrop: DropDelegate {
	let o: OverviewModel
	let target: String
	func performDrop(info: DropInfo) -> Bool {
		guard let p = info.itemProviders(for: [UTType.plainText]).first else { return false }
		_ = p.loadObject(ofClass: NSString.self) { item, _ in
			guard let dragged = item as? String else { return }
			DispatchQueue.main.async {
				guard let place = o.layout.place(of: target) else { return }
				o.move(dragged, to: place, before: target)
			}
		}
		return true
	}
}

struct PlaceDrop: DropDelegate {
	let o: OverviewModel
	let place: String
	func performDrop(info: DropInfo) -> Bool {
		guard let p = info.itemProviders(for: [UTType.plainText]).first else { return false }
		_ = p.loadObject(ofClass: NSString.self) { item, _ in
			guard let dragged = item as? String else { return }
			DispatchQueue.main.async { o.move(dragged, to: place) }
		}
		return true
	}
}

// MARK: the Overview

// Where a card and its three controls are drawn, reported up to the model for the cases (the accessibility tree does not show a hosted scroll area's views).
struct OverviewFrames: PreferenceKey {
	static var defaultValue: [String: CGRect] = [:]
	static func reduce(value: inout [String: CGRect], nextValue: () -> [String: CGRect]) { value.merge(nextValue()) { $1 } }
}

extension View {
	func reportFrame(_ name: String) -> some View {
		background(GeometryReader { g in Color.clear.preference(key: OverviewFrames.self, value: [name: g.frame(in: .named("overview"))]) })
	}
}

struct OverviewView: View {
	@ObservedObject var o: OverviewModel
	@ObservedObject var work: WorkModel
	@ObservedObject var threads: ThreadsModel
	@ObservedObject var needs: NeedsModel

	func shown(_ id: String) -> Bool {
		if o.layout.hidden.contains(id) { return false }
		switch id {
		case "waiting-now": return needs.loaded
		case "your-work": return !work.rows.isEmpty
		case "threads": return !threads.zones.isEmpty
		case "start": return o.startShown(nothing: work.rows.isEmpty && threads.zones.isEmpty)
		case "graph": return o.graphOn && o.graphView != nil
		default: return false
		}
	}

	func cards(_ place: String) -> [String] { (o.layout.places[place] ?? []).filter(shown) }

	var body: some View {
		GeometryReader { g in
			let fits = g.size.width - 2 * overviewPad >= 2 * overviewColumnLeast + overviewGap
			let columns = cards("left").isEmpty || cards("right").isEmpty ? false : fits
			let span = min(g.size.width - 2 * overviewPad, columns ? 2 * overviewColumn + overviewGap : overviewColumn)
			ScrollViewReader { proxy in
			ScrollView {
				VStack(alignment: .leading, spacing: overviewGap) {
					if let t = o.thought { ThoughtLeftView(o: o, text: t) }
					stack("top")
					if columns {
						HStack(alignment: .top, spacing: overviewGap) { stack("left"); stack("right") }
					} else {
						VStack(alignment: .leading, spacing: overviewGap) { stack("left"); stack("right") }
					}
					stack("bottom")
					hiddenBar
				}
				.frame(width: max(span, 0), alignment: .leading)
				.padding(.vertical, overviewPad)
				.frame(maxWidth: .infinity)
			}
			.onReceive(o.$scrollTarget.compactMap { $0 }) { id in withAnimation { proxy.scrollTo(id, anchor: .top) }; o.scrollTarget = nil }
			}
			.task(id: fits) { o.narrow = !fits }      // on appear and on each change; onChange(of:perform:) is deprecated on macOS 14 and the type check fails on it
		}
		.coordinateSpace(name: "overview")
		.onPreferenceChange(OverviewFrames.self) { o.frames = $0 }
	}

	func stack(_ place: String) -> some View {
		VStack(alignment: .leading, spacing: overviewGap) {
			ForEach(cards(place), id: \.self) { id in card(id) }
		}
		.frame(maxWidth: .infinity, alignment: .topLeading)
		.onDrop(of: [UTType.plainText], delegate: PlaceDrop(o: o, place: place))
	}

	@ViewBuilder func card(_ id: String) -> some View {
		switch id {
		case "waiting-now":
			OverviewCardView(o: o, id: id, title: needs.lead.isEmpty ? overviewTitles[id]! : needs.lead) { NeedsSectionView(m: needs) }
		case "your-work":
			OverviewCardView(o: o, id: id, title: "Your work", meta: "\(work.rows.count) piece\(work.rows.count == 1 ? "" : "s"), most recent first") { WorkSectionView(m: work) }
		case "threads":
			OverviewCardView(o: o, id: id, title: "Threads", tools: AnyView(DialogHeadButtons())) { ThreadsSectionView(m: threads) }
		case "start":
			OverviewCardView(o: o, id: id, title: "Start here", meta: "\(o.steps?.done.filter { $0 == true }.count ?? 0) of \(firstSteps.count) done") { StartHereView(o: o) }
		case "graph":
			OverviewCardView(o: o, id: id, title: "Explore") { GraphHost(view: o.graphView).frame(height: overviewGraphHeight) }
		default:
			EmptyView()
		}
	}

	// The cards put away: one button each brings the card back to where it was.
	@ViewBuilder var hiddenBar: some View {
		let gone = o.layout.hidden.filter { overviewCardIds.contains($0) }
		if !gone.isEmpty {
			HStack(spacing: 8) {
				Text("Hidden cards").font(.caption).foregroundColor(.secondary)
				ForEach(gone, id: \.self) { id in
					Button(overviewTitles[id] ?? id) { o.show(id) }.controlSize(.small).accessibilityLabel("Show " + (overviewTitles[id] ?? id) + " again")
						.accessibilityIdentifier("overview-unhide-" + id)
				}
				Spacer()
			}
		}
	}
}

// The page's old A thought card is gone; text still held in its storage is shown once, at the top, with Copy and Close, and either removes it.
// Explore's web view as the content of the graph card. Its scroll goes to the Overview (CardWebView); the card is as tall as a graph needs to be read.
let overviewGraphHeight: CGFloat = 560

struct GraphHost: NSViewRepresentable {
	let view: NSView?
	func makeNSView(context: Context) -> NSView { view ?? NSView() }
	func updateNSView(_ v: NSView, context: Context) {}
}

struct ThoughtLeftView: View {
	@ObservedObject var o: OverviewModel
	let text: String
	var body: some View {
		VStack(alignment: .leading, spacing: 8) {
			Text("A thought you left on this page.").font(.headline).accessibilityIdentifier("overview-thought-title")
			Text("The A thought card is gone. This is what you had typed into it, still kept in this app only.")
			Text(text).textSelection(.enabled).padding(8).frame(maxWidth: .infinity, alignment: .leading)
				.background(RoundedRectangle(cornerRadius: 8).fill(Color.secondary.opacity(0.12)))
			HStack {
				Button("Copy") { o.thoughtDone.append("copy"); o.onThought("copy") }.accessibilityIdentifier("overview-thought-copy")
				Button("Close") { o.thoughtDone.append("close"); o.onThought("close") }.accessibilityIdentifier("overview-thought-close")
			}
			Text("Paste it to your assistant and say where it belongs, or make it an action with + Add on the Todo tab. Once copied or closed, it is gone from this app.")
				.font(.caption).foregroundColor(.secondary)
		}
		.padding(14).frame(maxWidth: .infinity, alignment: .leading)
		.background(RoundedRectangle(cornerRadius: 12).fill(Color(nsColor: .controlBackgroundColor)))
		.overlay(RoundedRectangle(cornerRadius: 12).stroke(Color.secondary.opacity(0.25)))
		.accessibilityIdentifier("overview-thought")
	}
}

struct StartHereView: View {
	@ObservedObject var o: OverviewModel
	var body: some View {
		VStack(alignment: .leading, spacing: 8) {
			if o.setup == false { setupRow }
			Text("Say these to your assistant.").font(.caption).foregroundColor(.secondary)
			ForEach(firstSteps.indices, id: \.self) { i in row(i, next: o.next == String(i + 1)) }
		}
	}

	// *Set up Garrick*: a button for each assistant app, Copy always, and what came of the last press. It has no circle: it is not one of the steps.
	var setupRow: some View {
		HStack(alignment: .firstTextBaseline, spacing: 10) {
			VStack(alignment: .leading, spacing: 4) {
				VStack(alignment: .leading, spacing: 1) {
					Text(setupWords).fontWeight(.semibold)
					Text(o.setupLine).fixedSize(horizontal: false, vertical: true).accessibilityIdentifier("start-setup-line")
				}
				HStack(spacing: 8) {
					ForEach(setupApps.filter { o.setupWays.contains($0.key) }, id: \.key) { app in
						Button("Open in " + app.name) { o.onSetup(app.key) }.accessibilityLabel(setupWords + " in " + app.name)
							.accessibilityIdentifier("start-setup-" + app.key).reportFrame("start-setup-" + app.key)
					}
					let copy = Button("Copy") { o.copySetup() }.accessibilityLabel("Copy the words " + setupWords)
						.accessibilityIdentifier("start-setup-copy").reportFrame("start-setup-copy")
					if o.setupWays.isEmpty { copy } else { copy.buttonStyle(.link) }
					ForEach(setupApps.filter { o.setupGets.contains($0.key) }, id: \.key) { app in
						Button(app.get) { if let url = URL(string: app.page) { o.onGet(url) } }.buttonStyle(.link).accessibilityHint("Opens in your browser")
							.accessibilityIdentifier("start-get-" + app.key).reportFrame("start-get-" + app.key)
					}
				}.controlSize(.small)
			}
			Spacer(minLength: 8)
		}
		.accessibilityElement(children: .contain).accessibilityLabel("Before the steps").accessibilityIdentifier("start-setup").reportFrame("start-setup")
	}

	func row(_ i: Int, next: Bool) -> some View {
		let step = firstSteps[i]
		let done = o.steps?.done[i] == true
		return HStack(alignment: .firstTextBaseline, spacing: 10) {
			Image(systemName: done ? "checkmark.circle.fill" : "circle").foregroundColor(done ? .green : .secondary)
				.accessibilityLabel(done ? "Done" : "Not done")
			VStack(alignment: .leading, spacing: 1) {
				Text(step.title).fontWeight(next ? .semibold : .regular)
				if let say = step.say {
					HStack(alignment: .firstTextBaseline, spacing: 8) {
						let lead = Text("Say ").foregroundColor(.secondary), tail = Text(step.line.isEmpty ? "" : " " + step.line).foregroundColor(.secondary)
						Text("\(lead)\(Text("\u{201C}" + say + "\u{201D}"))\(tail)").fixedSize(horizontal: false, vertical: true)
						Button("Copy") { o.copy(step: i) }.controlSize(.small).accessibilityLabel("Copy the words for " + step.title)
							.accessibilityIdentifier("start-copy-\(i + 1)").reportFrame("start-copy-\(i + 1)")
					}
				} else {
					Text(step.line).foregroundColor(.secondary).fixedSize(horizontal: false, vertical: true)
				}
			}
			Spacer(minLength: 8)
			Button("Guide") { o.guide(step: i) }.buttonStyle(.link).accessibilityLabel(step.title + " in the Guide")
				.accessibilityIdentifier("start-guide-\(i + 1)").reportFrame("start-guide-\(i + 1)")
		}
		.accessibilityIdentifier("start-step-\(i + 1)").reportFrame("start-step-\(i + 1)")
	}
}
