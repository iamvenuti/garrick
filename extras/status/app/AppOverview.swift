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

	// A layout from what the page kept. Only a layout whose `v` is 2 is read; anything else (absent, another version, not JSON) is no layout, and the cards take their default places.
	// A card the page had on another tab (a slot that is not one of the four) comes back to its default place on the Overview; a hidden card stays hidden.
	static func from(page text: String?) -> OverviewLayout {
		var out = OverviewLayout()
		guard let text, let data = text.data(using: .utf8), let top = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any],
		      top["v"] as? Int == 2 else { return out }
		var places: [String: [String]] = [:]
		for (slot, ids) in top["c"] as? [String: Any] ?? [:] where overviewPlaces.contains(slot) {
			places[slot] = (ids as? [Any] ?? []).compactMap { $0 as? String }
		}
		out.places = places
		out.hidden = (top["h"] as? [Any] ?? []).compactMap { $0 as? String }
		out.normalise()
		return out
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

final class OverviewModel: ObservableObject {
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
	}

	func save() {
		defaults.set(layout.json, forKey: "overview.layout")
		defaults.set("1", forKey: "overview.imported")
		imported = true
		defaults.set(Array(folded).sorted(), forKey: "overview.folded")
	}

	// The first launch of this release: what the page kept, read once. A reading that failed to run, or that finds nothing, is tried again at the next load; one that
	// cannot be understood takes the default order. Nothing is written back to the page's storage.
	// A page that has kept nothing yet says nothing, and the app tries again at its next load: only a layout that is there, whether it can be read or not, ends the reading.
	func importPage(_ text: String?) {
		guard !imported, let text, !text.isEmpty else { return }
		layout = OverviewLayout.from(page: text)
		save()
	}

	func move(_ id: String, to place: String, before: String? = nil) {
		var l = layout
		l.move(id, to: place, before: before)
		guard l != layout else { return }
		layout = l
		moves.append(["move": id, "to": place, "before": before ?? ""])
		save()
	}

	func hide(_ id: String) {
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
		case "start": return work.rows.isEmpty && threads.zones.isEmpty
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
			OverviewCardView(o: o, id: id, title: "Start here", meta: "nothing is set up yet, and nothing needs to be") { StartHereView(o: o) }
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
	let ask = "help me prepare my next supplier call"
	var body: some View {
		VStack(alignment: .leading, spacing: 8) {
			Text("Ask your assistant for the thing you actually need, in your own words. There is no tag, zone or thread to learn first.")
			Text("\u{201C}\(ask)\u{201D}").italic().foregroundColor(.secondary)
			Button("Copy the request") {
				NSPasteboard.general.clearContents()
				NSPasteboard.general.setString(ask, forType: .string)
				o.copied += 1
				o.onCopy()
			}
			Text("Your next step is that one request. Your assistant asks you one question, then sets up your first project and saves the brief in it. Your work then lists here, with what to do next.")
				.font(.caption).foregroundColor(.secondary)
		}
	}
}
