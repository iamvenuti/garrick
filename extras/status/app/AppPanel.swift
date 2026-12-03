// The panel that slides out from an edge: the rows it shows and the views that draw them.
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import AppKit
import Carbon.HIToolbox
import IOKit.pwr_mgt
import ServiceManagement
import SwiftUI
import UniformTypeIdentifiers
import UserNotifications
import WebKit

// MARK: the panel
// The menu as a panel that slides out from the left or right edge of the
// screen, or down from under the notch. It holds the same rows as the menu and
// runs them the same way; StatusApp.fillPanel fills it from the page's menu.
// It opens when the pointer rests at its edge for a moment, or with the
// hotkey, and never takes the app forward: the app you were in stays in
// front. Seeing the pointer needs no permission; only keys would.

struct PanelAct: Identifiable {
	let id: Int
	let icon: NSImage
	let label: String
	let isDefault: Bool
	let run: () -> Void
}

struct PanelRow: Identifiable {
	let id: String
	let name: String
	let acts: [PanelAct]
	let threads: [PanelRow]
	let open: (() -> Void)?
	var live: String? = nil
}

struct PanelZone: Identifiable {
	var id: String { name }
	let name: String
	let rows: [PanelRow]
}

// The inbox row (#311): a button only when something waits and an assistant can take it.
struct PanelInbox {
	let title: String
	let places: String
	let why: String              // the tooltip: what a click opens, or why it opens nothing
	let run: (() -> Void)?
	var icon = "tray.and.arrow.down"
}

// Empty, a status line in secondary text. Something waiting, a button: highlighted under the
// pointer, with the pointing hand, closing the panel and opening the assistant on a click. A
// Button rather than a tap gesture, so the click reaches it in a panel that never activates the app.
struct PanelInboxLine: View {
	let inbox: PanelInbox
	let perform: (@escaping () -> Void) -> Void
	@State private var hover = false

	var line: some View {
		HStack(alignment: .firstTextBaseline, spacing: 6) {
			Image(systemName: inbox.icon).frame(width: 12)
			VStack(alignment: .leading, spacing: 2) {
				Text(inbox.title)
					.font(.system(size: 13, weight: inbox.run == nil ? .regular : .medium))
					.foregroundColor(inbox.run == nil ? .secondary : .primary)
				if !inbox.places.isEmpty {
					Text(inbox.places).font(.system(size: 11)).foregroundColor(.secondary)
				}
				if inbox.run == nil && !inbox.why.isEmpty {
					Text(inbox.why).font(.system(size: 11)).foregroundColor(.secondary).fixedSize(horizontal: false, vertical: true)
				}
			}
			Spacer()
		}
		.padding(.horizontal, 8).padding(.vertical, 5)
		.foregroundColor(inbox.run == nil ? .secondary : .primary)
	}

	var body: some View {
		if let run = inbox.run {
			Button {
				pointing(false)
				perform(run)
			} label: {
				line.contentShape(Rectangle())
			}
			.buttonStyle(.plain)
			.background(RoundedRectangle(cornerRadius: 6).fill(hover ? Color.primary.opacity(0.09) : .clear))
			.onHover { pointing($0) }
			.onDisappear { pointing(false) }	// typing in the field hides the row under the pointer
			.help(inbox.why)
		} else {
			line
		}
	}

	// The pointing hand while over the button, pushed and popped once each.
	func pointing(_ on: Bool) {
		guard on != hover else { return }
		hover = on
		if on { NSCursor.pointingHand.push() } else { NSCursor.pop() }
	}
}

final class PanelModel: ObservableObject {
	@Published var zones: [PanelZone] = []
	@Published var everywhere: [PanelZone] = []    // every zone, the one in view first: what a search looks through (#338)
	@Published var inbox: PanelInbox?
	@Published var questions: PanelInbox?    // the Questions row (#224), under the inbox
	@Published var trouble = false
	@Published var old = ""                  // set when the rows come from a helper that has stopped: they may be old
	@Published var mark = NSImage()
	@Published var awakeLabel = "Keep Awake"
	@Published var awakeHeld = false
	@Published var awakeTag = 0
	@Published var display = false
	@Published var filter = "" { didSet { if filter != oldValue { sharedState.setQuery(filter, from: "panel") } } }   // the owner's (AppShared.swift)
	@Published var inset = NSEdgeInsets()    // room for the curves that meet the screen's edge, and for the notch
	@Published var typing = 0                // bumped when the hotkey opens it, to put the cursor in the filter
	var pickAwake: (Int) -> Void = { _ in }
	var openApp: () -> Void = {}
	var openSettings: () -> Void = {}
	var after: () -> Void = {}
	// Close first, then act, so the app that opens comes forward over a panel already leaving.
	func perform(_ f: @escaping () -> Void) { after(); f() }
	// The projects whose threads show. A project starts folded; the ones you
	// unfold are kept in the app's defaults, so the panel opens as you left it,
	// after a restart too.
	@Published var unfolded = Set(defaults.stringArray(forKey: kPanelOpen) ?? [])
	var resized: () -> Void = {}
	func fold(_ id: String) {
		if unfolded.contains(id) { unfolded.remove(id) } else { unfolded.insert(id) }
		defaults.set(unfolded.sorted(), forKey: kPanelOpen)
		resized()
	}
}

// One project or thread: its name runs the default, a chevron folds a
// project's threads, and pointing at it shows the icons of its other apps.
struct PanelLine: View {
	let row: PanelRow
	let depth: Int
	let folded: Bool?
	let toggle: () -> Void
	let perform: (@escaping () -> Void) -> Void
	@State private var hover = false

	var body: some View {
		HStack(spacing: 6) {
			if let folded {
				Button(action: toggle) {
					Image(systemName: folded ? "chevron.right" : "chevron.down")
						.font(.system(size: 9, weight: .semibold))
						.foregroundColor(.secondary)
						.frame(width: 12, height: 16)
						.contentShape(Rectangle())
				}
				.buttonStyle(.plain)
			} else {
				Color.clear.frame(width: 12, height: 16)
			}
			Text(row.name)
				.font(.system(size: 13, weight: depth == 0 ? .medium : .regular))
				.foregroundColor(depth == 0 ? .primary : .primary.opacity(0.85))
				.lineLimit(1)
				.truncationMode(.tail)
			// After the name, so every name starts at the same place, open or not.
			if let live = row.live {
				Circle().fill(Color(liveColor(live))).frame(width: 6, height: 6)
					.help(live == "working" ? "A session is open in it, working" : "A session is open in it")
			}
			Spacer(minLength: 8)
			if hover {
				HStack(spacing: 4) {
					ForEach(row.acts) { a in
						Button { perform(a.run) } label: {
							Image(nsImage: a.icon).resizable().frame(width: 18, height: 18)
								.padding(2)
								.background(RoundedRectangle(cornerRadius: 5).fill(a.isDefault ? Color.accentColor.opacity(0.3) : .clear))
						}
						.buttonStyle(.plain)
						.help(a.label)
					}
				}
			}
		}
		.padding(.leading, CGFloat(depth) * 18)
		.padding(.horizontal, 8)
		.padding(.vertical, 4)
		.background(RoundedRectangle(cornerRadius: 6).fill(hover ? Color.primary.opacity(0.09) : .clear))
		.contentShape(Rectangle())
		.onHover { hover = $0 }
		.onTapGesture { if let open = row.open { perform(open) } }
	}
}

struct PanelView: View {
	@ObservedObject var model: PanelModel
	@FocusState private var typing: Bool

	var query: String { model.filter.trimmingCharacters(in: .whitespaces).lowercased() }

	// Filtered: a project whose name matches keeps all its threads; otherwise only the threads that match.
	// The words are the owner's, as the menu's are (AppShared.swift); with nothing to say, a name that holds them.
	func shown(_ rows: [PanelRow], zone: String = "") -> [PanelRow] {
		guard !query.isEmpty else { return rows }
		let owned = sharedState.answers(model.filter) && !zone.isEmpty
		return rows.compactMap { r in
			let own = owned ? sharedState.matches(zone: zone, project: r.name, thread: nil) : r.name.lowercased().contains(query)
			if own { return r }
			let t = r.threads.filter { owned ? sharedState.matches(zone: zone, project: r.name, thread: $0.name) : $0.name.lowercased().contains(query) }
			return t.isEmpty ? nil : PanelRow(id: r.id, name: r.name, acts: r.acts, threads: t, open: r.open, live: r.live)
		}
	}

	// The zones the panel lists: with the field empty, the zone in view; with words in it, every
	// zone that has a match, the zone in view first (#338).
	func listed() -> [PanelZone] {
		guard !query.isEmpty else { return model.zones }
		return model.everywhere.filter { !shown($0.rows, zone: $0.name).isEmpty }
	}

	// Return opens the first thread that matches, or the first project, in any zone; with
	// nothing typed, or nothing matching, nothing happens: the field only finds (#310).
	func first() -> (() -> Void)? {
		guard !query.isEmpty else { return nil }
		let zones = listed()
		let rows = zones.flatMap { shown($0.rows, zone: $0.name) }
		let owned = sharedState.answers(model.filter)
		for z in zones {
			for r in shown(z.rows, zone: z.name) {
				if let t = r.threads.first(where: { owned ? sharedState.matches(zone: z.name, project: r.name, thread: $0.name) : $0.name.lowercased().contains(query) }) { return t.open }
			}
		}
		if let open = rows.first?.open { return open }
		return nil
	}

	func awake(_ title: String, _ tag: Int, _ on: Bool) -> some View {
		Toggle(title, isOn: Binding(get: { on }, set: { _ in model.pickAwake(tag) }))
	}

	var body: some View {
		VStack(alignment: .leading, spacing: 8) {
			HStack(spacing: 8) {
				// Trouble is the red dot on the mark, as in the menu bar; said in its tooltip and label.
				Image(nsImage: model.mark).resizable().frame(width: 16, height: 16)
					.help(model.trouble ? troubleSaid : "Garrick")
					.accessibilityLabel(model.trouble ? "Garrick: " + troubleSaid.lowercased() : "Garrick")
				Text("Garrick").font(.system(size: 13, weight: .semibold))
				Spacer()
			}
			HStack(spacing: 6) {
				Image(systemName: "magnifyingglass").font(.system(size: 11)).foregroundColor(.secondary)
				TextField("Find a project or thread", text: $model.filter)
					.textFieldStyle(.plain)
					.font(.system(size: 12))
					.focused($typing)
					.onSubmit {
						if let open = first() { model.perform(open) }
					}
			}
			.padding(.horizontal, 10)
			.padding(.vertical, 6)
			.background(Capsule().fill(Color.primary.opacity(0.08)))
			if !model.old.isEmpty {
				Text(model.old).font(.system(size: 11)).foregroundColor(.secondary).padding(.horizontal, 8)
			}
			ScrollView {
				VStack(alignment: .leading, spacing: 1) {
					if let inbox = model.inbox, query.isEmpty {
						PanelInboxLine(inbox: inbox, perform: model.perform)
						if let questions = model.questions {
							PanelInboxLine(inbox: questions, perform: model.perform)
						}
						Divider().padding(.vertical, 4)
					} else if let questions = model.questions, query.isEmpty {
						PanelInboxLine(inbox: questions, perform: model.perform)
						Divider().padding(.vertical, 4)
					}
					if !query.isEmpty && listed().isEmpty {
						Text("Nothing matches")
							.font(.system(size: 12)).foregroundColor(.secondary).padding(.horizontal, 8).padding(.top, 6)
					}
					ForEach(listed()) { zone in
						Text(zone.name.uppercased())
							.font(.system(size: 10, weight: .semibold))
							.foregroundColor(.secondary)
							.padding(.horizontal, 8).padding(.top, 6).padding(.bottom, 2)
						let rows = shown(zone.rows, zone: zone.name)
						if rows.isEmpty {
							Text(query.isEmpty ? "No live projects" : "Nothing matches")
								.font(.system(size: 12)).foregroundColor(.secondary).padding(.horizontal, 8)
						}
						ForEach(rows) { r in
							let shut = query.isEmpty && !model.unfolded.contains(r.id)     // a search shows every thread it finds
							PanelLine(row: r, depth: 0, folded: r.threads.isEmpty ? nil : shut,
							          toggle: { model.fold(r.id) }, perform: model.perform)
							if !shut {
								ForEach(r.threads) { t in
									PanelLine(row: t, depth: 1, folded: nil, toggle: {}, perform: model.perform)
								}
							}
						}
					}
				}
			}
			Divider()
			HStack(spacing: 12) {
				// Beside the menu, not in its label: a macOS menu button draws only the label's text.
				Image(systemName: model.awakeHeld ? "cup.and.saucer.fill" : "cup.and.saucer")
					.font(.system(size: 12))
					.foregroundColor(model.awakeHeld ? .orange : .secondary)
					.padding(.trailing, -7)
				Menu {
					awake("Off", 0, model.awakeTag == 0)
					awake("For 1 Hour", 1, false)
					awake("For 3 Hours", 2, false)
					awake("Until Turned Off", 3, model.awakeTag == 3)
					awake("While an Agent Is Working", 4, model.awakeTag == 4)
					Divider()
					awake("Display Stays On Too", 5, model.display)
				} label: {
					Text(model.awakeLabel).font(.system(size: 12))
				}
				.menuStyle(.borderlessButton)
				.fixedSize()
				Spacer()
				Button { model.perform(model.openApp) } label: {
					Image(nsImage: model.mark).resizable().frame(width: 15, height: 15)
				}
				.help("Open Garrick")
				Button { model.perform(model.openSettings) } label: { Image(systemName: "gearshape") }
					.help("Settings")
				Button { NSApp.terminate(nil) } label: { Image(systemName: "power") }
					.help("Quit Garrick")
			}
			.buttonStyle(.plain)
		}
		.padding(12)
		.padding(.top, model.inset.top)
		.padding(.leading, model.inset.left)
		.padding(.bottom, model.inset.bottom)
		.padding(.trailing, model.inset.right)
		.onReceive(model.$typing.dropFirst()) { _ in typing = true }
	}
}

extension StatusApp {
	// The menu's rows for the panel: the same zones, rows, actions and Keep
	// awake, each running as its menu item does.
	func fillPanel(_ m: PanelModel) {
		let trouble = sharedState.counts.trouble
		m.trouble = trouble
		if m.filter != sharedState.query { m.filter = sharedState.query }    // a Find started anywhere shows here too (AppShared.swift)
		m.old = helper.old ? liveOld : ""
		m.mark = icon(trouble: trouble, awake: !held.isEmpty)
		func panelZone(_ z: [String: Any]) -> PanelZone { PanelZone(name: z["z"] as? String ?? "", rows: (z["p"] as? [[String: Any]] ?? []).map(panelRow)) }
		m.zones = shownZones().map(panelZone)
		// What a search looks through (#338): every zone the page lists, the zone in view first.
		let every = (menuState?["data"] as? [String: Any])?["zones"] as? [[String: Any]] ?? []
		let inView = Set(m.zones.map { $0.name })
		m.everywhere = m.zones + every.filter { !inView.contains($0["z"] as? String ?? "") }.map(panelZone)
		reportMenu("panel", query: m.filter, rows: m.zones.reduce(0) { $0 + $1.rows.count })
		m.inbox = inbox().map { row in
			PanelInbox(title: row.title, places: row.places, why: row.why, run: row.act.map { act in
				{ [weak self] in
					guard let self else { return }
					if checking { return self.heard.append("panel:inbox") }
					self.runInbox(act)
				}
			})
		}
		m.questions = questionsTitle().map { title in
			PanelInbox(title: title, places: "", why: "Opens the Context tab", run: { [weak self] in
				guard let self else { return }
				if checking { return self.heard.append("panel:questions") }
				self.openQuestions()
			}, icon: "questionmark.bubble")
		}
		m.awakeLabel = "Keep Awake" + awakeState()
		m.awakeHeld = !held.isEmpty
		switch awake {
		case .off: m.awakeTag = 0
		case .on: m.awakeTag = 3
		case .whileWorking: m.awakeTag = 4
		case .until: m.awakeTag = -1
		}
		m.display = defaults.bool(forKey: kAwakeDisplay)
		m.pickAwake = { [weak self] tag in self?.pickAwake(tag: tag) }
		m.openApp = { [weak self] in self?.showWindow() }
		m.openSettings = { [weak self] in self?.showSettings() }
	}

	func panelRow(_ r: [String: Any]) -> PanelRow {
		let acts = acts(r)
		let fallback = acts.first(where: { $0["d"] as? Bool == true })
		let name = r["n"] as? String ?? ""
		// Its folder and name: what the panel remembers it unfolded by, so a line break, which a plist keeps.
		return PanelRow(id: (r["f"] as? String ?? r["u"] as? String ?? "") + "\n" + name, name: name,
		                acts: acts.enumerated().map { n, a in
		                	PanelAct(id: n, icon: icon(a), label: label(a), isDefault: a["d"] as? Bool == true) { [weak self] in self?.run(a) }
		                },
		                threads: (r["t"] as? [[String: Any]] ?? []).map(panelRow),
		                open: fallback.map { a in { [weak self] in self?.run(a) } }, live: r["s"] as? String)
	}

	// Once a minute: agents_working.py reads the transcripts and the hook's markers, and tells the
	// notifier about each new wait. The same minute's result goes to the page's card and, as a count,
	// to the menu bar. Nothing here reads a question's text: the script never carries it.
}
