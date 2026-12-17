// The head, drawn by the app (0.91.0): the mark, the name and when the helper last read the workspace, then refresh, the graph, Settings and the
// theme buttons. It sits under the tab row and above every tab, so no tab draws a head of its own and every tab shows the same one at the same
// height. Refresh reads the workspace again and runs the duties (0.97.0, P7a), the graph opens Explore (or goes to the card, where the switch says
// so), Settings opens Settings, and the theme buttons set the app's theme.
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import AppKit
import SwiftUI

let headHeight: CGFloat = 58

// The words under the name, as the page's own script says them.
func headAge(builtMs: Double?, now: Date = Date()) -> String {
	guard let ms = builtMs else { return "just now" }
	let hours = (now.timeIntervalSince1970 * 1000 - ms) / 3_600_000
	if hours < 1 { return "\(max(1, Int((hours * 60).rounded()))) min ago" }
	if hours < 48 { return "\(Int(hours.rounded())) h ago" }
	return "\(Int((hours / 24).rounded())) days ago"
}

final class HeadModel: ObservableObject {
	@Published var builtMs: Double?
	@Published var role = ""
	@Published var theme = "auto"
	@Published var now = Date()
	@Published var old = false           // what the window shows came from the last launch, or from a helper that stopped (P7d)
	var age: String { headAge(builtMs: builtMs, now: now) }
	var refresh: () -> Void = {}
	var graph: () -> Void = {}
	var settings: () -> Void = {}
	var choose: (String) -> Void = { _ in }
	var graphWent = ""                   // --drive: where the graph button went last, "card" or "window"
	var clicks: [String] = []            // --drive: what the head's buttons were asked, in order
}

let settingsStillRead = "Settings is still being read. Try again in a moment."
let settingsNotRead = "Settings could not be read. The helper's log is open: it says why."

struct HeadView: View {
	@ObservedObject var m: HeadModel
	var body: some View {
		HStack(spacing: 14) {
			Image(nsImage: NSApp.applicationIconImage).resizable().frame(width: 30, height: 30).accessibilityHidden(true)
			VStack(alignment: .leading, spacing: 1) {
				Text("Garrick").font(.title3.weight(.semibold)).accessibilityIdentifier("head-name")
				Text("Updated \(m.age)" + (m.old ? " · may be old" : "") + (m.role.isEmpty ? "" : " · " + m.role)).font(.caption).foregroundColor(.secondary).accessibilityIdentifier("head-built")
			}
			Spacer(minLength: 8)
			button("arrow.clockwise", "Refresh", "head-refresh") { m.clicks.append("refresh"); m.refresh() }
			button("point.3.connected.trianglepath.dotted", "Explore the graph", "head-graph") { m.clicks.append("graph"); m.graph() }
			button("gearshape", "Settings", "head-settings") { m.clicks.append("settings"); m.settings() }
			HStack(spacing: 0) {
				theme("circle.lefthalf.filled", "auto", "Follow the system")
				theme("sun.max", "light", "Light")
				theme("moon", "dark", "Dark")
			}
			.overlay(RoundedRectangle(cornerRadius: 6).stroke(Color.secondary.opacity(0.35)))
			.accessibilityElement(children: .contain).accessibilityLabel("Theme")
		}
		.padding(.horizontal, 20)
		.frame(height: headHeight)
		.overlay(Divider(), alignment: .bottom)
		.accessibilityElement(children: .contain)
		.accessibilityIdentifier("app-head")
	}

	func button(_ symbol: String, _ label: String, _ id: String, _ action: @escaping () -> Void) -> some View {
		Button(action: action) { Image(systemName: symbol).frame(width: 28, height: 24).contentShape(Rectangle()) }
			.buttonStyle(.plain).help(label).accessibilityLabel(label).accessibilityIdentifier(id)
	}

	func theme(_ symbol: String, _ value: String, _ label: String) -> some View {
		Button(action: { m.clicks.append("theme:" + value); m.choose(value) }) {
			Image(systemName: symbol).frame(width: 28, height: 24)
				.background(m.theme == value ? Color.accentColor.opacity(0.18) : Color.clear).contentShape(Rectangle())
		}
		.buttonStyle(.plain).help(label).accessibilityLabel("Theme: " + label.lowercased()).accessibilityIdentifier("head-theme-" + value)
		.accessibilityAddTraits(m.theme == value ? [.isSelected, .isButton] : .isButton)
	}
}

// The theme the head's buttons choose, kept in the app's own settings (0.95.0, P2): "auto", "light" or "dark". No key: "auto".
let kTheme = "headTheme"
let kGraphFollows = "graphFollows"         // the graph follows the zone you read (P2): false while off, no key while on

extension NativeTodo {
	// When the helper last read what the window shows (P2). No page is loaded under it since 0.97.0 (P7b), so it is the helper's time alone.
	func helperBuilt(_ at: Date) {
		self.headModel.now = Date()
		headModel.builtMs = headTime()
	}

	func headTime() -> Double? { helper.built.map { $0.timeIntervalSince1970 * 1000 } }

	// The head's own parts: the role from the helper's `tabs` document, and the theme from the app's own setting.
	func headFromHelper() {
		if let role = app.flatMap({ _ in helper.docs["tabs"]?["role"] as? String }) { headModel.role = role }
		if let t = defaults.string(forKey: kTheme), ["auto", "light", "dark"].contains(t) {
			headModel.theme = t
			if !driving { applyAppearance(t) }
		}
	}

	// The theme chosen in the head is the app's own setting (P2), and the app's views follow it.
	func chooseTheme(_ t: String) {
		guard ["auto", "light", "dark"].contains(t) else { return }
		headModel.theme = t
		defaults.set(t, forKey: kTheme)
		applyAppearance(t)
	}

	// Settings is always the app's, in a window of its own (AppSettings.swift; 0.96.0, P6e): the page's dialog is never opened from the app. Before the
	// helper's `settings` document has come, or where it could not be read, the app asks for it again and says so; nothing else opens.
	// L2 (0.97.0, P7h): a second try that still finds no document says Settings could not be read, and opens the helper's log, which says why.
	func openSettings() {
		if nativeSettings.enabled { settingsTries = 0; return nativeSettings.open() }
		settingsAsked += 1
		settingsTries += 1
		app?.liveSend(["type": "reread", "documents": ["settings"]])
		if settingsTries < 2 { return nativeWork.shared.say(settingsStillRead) }
		nativeWork.shared.say(settingsNotRead)
		app?.showLiveLog()
	}

	func applyAppearance(_ t: String) {
		NSApp.appearance = t == "light" ? NSAppearance(named: .aqua) : t == "dark" ? NSAppearance(named: .darkAqua) : nil
	}

	func headState() -> [String: Any] {
		["shown": !head.isHidden, "height": Double(head.frame.height), "age": headModel.age, "old": headModel.old, "built": headModel.builtMs.map { $0 as Any } ?? NSNull(), "theme": headModel.theme,
		 "clicks": headModel.clicks, "graphWent": headModel.graphWent, "role": headModel.role,
		 "settingsAsked": settingsAsked]
	}
}
