// Settings as the app draws it (0.93.0, S3): the window's views, one for each of the eight sections, in the words the page's dialog says. A control changes
// the model (AppSettings.swift), which sends the request the page's control sends.
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import AppKit
import Carbon.HIToolbox
import SwiftUI

// MARK: the page's measures

// What the page's Settings dialog (status.py: `dialog.settings`, its `--sctl`, `--sgap`, `--sq`) and its tabs measure, in points, so that the window and the native tabs
// are drawn from the page's own numbers and never by eye. One list: Settings and the Status and Todo tabs take their spacing, sizes and colours from here.
enum PageMeasure {
	static let control: CGFloat = 232        // the column of fields: --sctl
	static let gap: CGFloat = 12             // the gap between a row's columns, and between a heading and its "?": --sgap
	static let helpColumn: CGFloat = 20      // the column of the "?": --sq
	static let helpSize: CGFloat = 17        // the round "?" (.qhelp)
	static let rowLeast: CGFloat = 32        // a row's least height (.srow min-height)
	static let rowPad: CGFloat = 2           // a row's padding above and below
	static let section: CGFloat = 736        // a section's widest line, 46rem (.setmain>*)
	static let margin: CGFloat = 32          // the main column's side margin (.setmain)
	static let box: CGFloat = 16             // a checkbox and a radio
	static let swatchBox: CGFloat = 112      // the first column of a row with two (.sbox, .shcol): "On cards", then "Default"
	static let groupGap: CGFloat = 16        // above a sub-heading (.setsubh)
	static let sectionGap: CGFloat = 26      // between two sections (.setsec)
	static let meta: CGFloat = 13            // --fs-meta: labels, hints, lines, buttons
	static let sub: CGFloat = 14             // --fs-sub
	static let body: CGFloat = 15            // --fs-body: a section's heading, a sub-heading
	static let h3: CGFloat = 17              // --fs-h3
	static let h2: CGFloat = 20              // --fs-h2
	// --good, the page's green for a state that is fine: the dark green on the light theme, the light green on the dark one, where it keeps its contrast on the pill's wash.
	static var walled: Color { Color(NSColor(name: nil) { a in a.bestMatch(from: [.aqua, .darkAqua]) == .darkAqua ? NSColor(red: 0.435, green: 0.812, blue: 0.541, alpha: 1) : NSColor(red: 0.1, green: 0.5, blue: 0.25, alpha: 1) }) }
	static let radius: CGFloat = 8           // a field's and a card's corners
	static var labelColumn: CGFloat { section - control - 2 * gap - helpColumn }     // what is left of a row for its label
	static var line: CGFloat { rowLeast - 2 * rowPad }          // the first line of a row: a label sits level with the first line of its control
	static var rule: Color { Color(NSColor.separatorColor) }    // --line
	static var muted: Color { Color(NSColor.secondaryLabelColor) }                 // --muted: a hint, a count
	static var soft: Color { Color(NSColor.labelColor).opacity(0.72) }             // --ink2: a lede, a fold's name
	static func font(_ size: CGFloat, _ weight: Font.Weight = .regular) -> Font { .system(size: size, weight: weight) }
}

enum SettingsMeasure {
	static let iconSlot: CGFloat = 16        // the icon before a zone's name in Look, and the empty place where a zone has none
	static let sectionX: CGFloat = 18        // a section's text starts here from the window's pane edge; the line under it ("Garrick saves your changes.") starts at the same x
}

// MARK: building blocks

// A field that still has the keyboard keeps what was typed when a control is used: a click on a button does not take the keyboard from it, so the field is ended first.
func endTyping() {
	// The field being typed in ends, in whichever window has it: a press in the sidebar need not make the window key first.
	for w in NSApp.windows where w.firstResponder is NSText { w.makeFirstResponder(nil) }
	NSApp.keyWindow?.makeFirstResponder(nil)
}

// The page's "?": a small round button, its line the page's, the question mark in the muted ink.
struct SetHelp: View {
	let id: String
	@Binding var open: Bool
	var body: some View {
		Button { open.toggle() } label: {
			Text("?").font(PageMeasure.font(PageMeasure.meta, .semibold)).foregroundColor(open ? .primary : PageMeasure.muted)
				.frame(width: PageMeasure.helpSize, height: PageMeasure.helpSize)
				.overlay(Circle().stroke(open ? PageMeasure.muted : PageMeasure.rule, lineWidth: 1))
				.contentShape(Circle())
		}
		.buttonStyle(.plain)
		.accessibilityLabel("Explain").accessibilityIdentifier("set-help-" + id)
	}
}

// A fold the model holds open or shut, so a case can open it as a person does.
struct Fold<C: View>: View {
	@ObservedObject var m: SettingsModel
	let id: String
	let title: String
	let label: String          // what a screen reader says after the title, such as what is in it
	let content: C
	init(_ m: SettingsModel, _ id: String, _ title: String, label: String = "", @ViewBuilder content: () -> C) { self.m = m; self.id = id; self.title = title; self.label = label; self.content = content() }
	var open: Bool { m.folds.contains(id) }
	// The fold's own control is a button with an identifier of ours, so a press reaches it as a screen reader's does (a case presses it; it is never set from the model).
	var body: some View {
		VStack(alignment: .leading, spacing: 6) {
			Button {
				endTyping()
				if open { m.folds.remove(id) } else { m.folds.insert(id) }
			} label: {
				HStack(spacing: 0) {
					Image(systemName: open ? "arrowtriangle.down.fill" : "arrowtriangle.right.fill").font(.system(size: 7)).frame(width: 14, alignment: .leading).accessibilityHidden(true)
					Text(title).font(PageMeasure.font(PageMeasure.meta, .semibold)).foregroundColor(PageMeasure.soft)
					Spacer(minLength: 0)
				}.padding(.vertical, 5).contentShape(Rectangle())
			}
			.buttonStyle(.plain).accessibilityLabel(label.isEmpty ? title : title + ". " + label).accessibilityIdentifier("set-fold-" + id).accessibilityValue(open ? "1" : "0").accessibilityAddTraits(.isButton)
			if open { content.padding(.leading, 14) }
		}.padding(.top, 10)
	}
}

// A section's *More choices* (#1072): what a person sets once or never. Shut, its line says which value inside is not Garrick's default, or what inside is wrong,
// so that nothing is hidden by it. Whether it is open is the window's, never a setting. It is a fold as the others are: a button with a name and a state, which the
// keyboard and VoiceOver reach.
struct More<C: View>: View {
	@ObservedObject var m: SettingsModel
	let section: String
	var own: [String] = []         // what differs in the app's own choices, which the settings document does not hold
	var wrong = ""
	let content: C
	init(_ m: SettingsModel, _ section: String, own: [String] = [], wrong: String = "", @ViewBuilder content: () -> C) {
		self.m = m; self.section = section; self.own = own; self.wrong = wrong; self.content = content()
	}
	var says: String {
		let names = SettingsModel.inMore(section).filter { $0.keys.contains { m.differs($0) } }.map { $0.name } + own
		return names.isEmpty ? "" : "Not Garrick's default: " + names.joined(separator: ", ") + "."
	}
	var body: some View {
		VStack(alignment: .leading, spacing: 0) {
			Divider().padding(.top, 10)
			Fold(m, "more-" + section, "More choices", label: [wrong, says].filter { !$0.isEmpty }.joined(separator: " ")) {
				VStack(alignment: .leading, spacing: 0) { content }
			}
			if !m.folds.contains("more-" + section) {
				if !wrong.isEmpty { Note(id: "more-wrong-" + section, text: wrong, bad: true).padding(.leading, 14) }
				Note(id: "more-says-" + section, text: says, soft: true).padding(.leading, 14)
			}
		}
	}
}

// Under a row whose stored value is not Garrick's default. It says that the value differs, never that somebody chose it: an older Garrick saved a whole section at a
// time, so a value in the file may be the default of another day.
struct Differs: View {
	@ObservedObject var m: SettingsModel
	let id: String
	let when: Bool
	var says = "This differs from Garrick's default."
	let back: () -> Void
	// Nothing is said, and no button is there, where the default lets Garrick do or spend more than the value it would replace.
	init(_ m: SettingsModel, _ id: String, _ keys: [[String]], says: String = "This differs from Garrick's default.", then: @escaping () -> Void = {}) {
		self.m = m; self.id = id; self.says = says
		let names = keys.map { $0.joined(separator: ".") }
		when = names.contains { m.differs($0) } && !names.contains { m.wider($0) }
		back = { m.putBack(keys); then() }
	}
	init(_ m: SettingsModel, _ id: String, app when: Bool, back: @escaping () -> Void) { self.m = m; self.id = id; self.when = when; self.back = back }
	var body: some View {
		if when {
			HStack(alignment: .firstTextBaseline, spacing: 8) {
				Text(says).font(PageMeasure.font(PageMeasure.meta)).foregroundColor(PageMeasure.soft).accessibilityIdentifier("set-differs-" + id)
				Act(id: "default-" + id, title: "Put back the default", small: true, whole: true, run: back)
				Spacer(minLength: 0)
			}.padding(.bottom, 4)
		}
	}
}

struct SecHead: View {
	let title: String
	var lede = ""
	var help = ""
	@State private var open = false
	var body: some View {
		VStack(alignment: .leading, spacing: 4) {
			HStack(spacing: PageMeasure.gap) {
				Text(title).font(PageMeasure.font(PageMeasure.body, .bold)).accessibilityAddTraits(.isHeader).accessibilityIdentifier("set-heading")
				if !help.isEmpty { SetHelp(id: "section-" + title, open: $open) }
			}
			if !lede.isEmpty {
				Text(lede).font(PageMeasure.font(PageMeasure.meta)).foregroundColor(PageMeasure.soft).fixedSize(horizontal: false, vertical: true)
					.accessibilityIdentifier("set-lede")
			}
			if open { Text(help).font(PageMeasure.font(PageMeasure.meta)).fixedSize(horizontal: false, vertical: true).accessibilityIdentifier("set-help-text") }
		}.padding(.bottom, 6)
	}
}

// A group's heading, with a line above it: the page's `.setsubh`, which sets a group apart from the one before.
struct SubHead: View {
	let title: String
	var help = ""
	var rule = true
	@State private var open = false
	var body: some View {
		VStack(alignment: .leading, spacing: 4) {
			if rule { Divider().padding(.bottom, PageMeasure.groupGap - 4) }
			HStack(spacing: PageMeasure.gap) {
				Text(title).font(PageMeasure.font(PageMeasure.body, .semibold)).accessibilityAddTraits(.isHeader)
				if !help.isEmpty { SetHelp(id: "sub-" + title, open: $open) }
			}
			if open { Text(help).font(PageMeasure.font(PageMeasure.meta)).fixedSize(horizontal: false, vertical: true) }
		}.padding(.top, rule ? 10 : PageMeasure.groupGap)
	}
}

// One setting, as the page's grid draws it: the label cell with its line under it, then the control cell at the column of fields, then the "?" at the far right.
// The column of fields has one width, so one left edge, in every row of every section; a control that is a group starts at that edge. A row with a tall control
// (`tall`: a group of radios) puts its label level with the first line of the control, never in the middle of it.
struct SRow<C: View>: View {
	let id: String
	let title: String
	var hint = ""
	var help = ""
	var bad = false
	var tall = false
	var strong = false
	var compact = false            // the page's `.mkrow` (Older pages' months): no least height of its own
	var tint: Color?               // the label in a colour, with its icon in front (Look's zones)
	var symbol: String?
	var slot = false               // keep the icon's place when there is no icon, so every name in the list starts at one x (Look)
	var soft = false               // a hint that must be read, such as what to do first: the lede's ink, not the grey
	var loud = false               // the one sentence on the screen that must be read, such as why Ask is off: the primary ink
	let control: C
	@State private var open = false
	init(_ id: String, _ title: String, hint: String = "", help: String = "", bad: Bool = false, tall: Bool = false, strong: Bool = false, compact: Bool = false, tint: Color? = nil, symbol: String? = nil, slot: Bool = false, soft: Bool = false, loud: Bool = false,
	     @ViewBuilder control: () -> C) {
		self.id = id; self.title = title; self.hint = hint; self.help = help; self.bad = bad; self.tall = tall; self.strong = strong; self.compact = compact; self.tint = tint; self.symbol = symbol; self.slot = slot; self.soft = soft; self.loud = loud
		self.control = control()
	}
	var body: some View {
		VStack(alignment: .leading, spacing: 3) {
			HStack(alignment: tall ? .top : .center, spacing: PageMeasure.gap) {
				VStack(alignment: .leading, spacing: 1) {
					HStack(spacing: 6) {
						if let symbol { Image(systemName: symbol).font(PageMeasure.font(PageMeasure.meta, .semibold)).frame(width: SettingsMeasure.iconSlot).accessibilityHidden(true) }
						else if slot { Color.clear.frame(width: SettingsMeasure.iconSlot, height: 1).accessibilityHidden(true) }
						Text(title).font(PageMeasure.font(PageMeasure.meta, strong ? .semibold : .regular)).fixedSize(horizontal: false, vertical: true)
							.accessibilityIdentifier("set-label-" + id)
					}.foregroundColor(tint ?? .primary).frame(minHeight: tall ? PageMeasure.line : 0, alignment: .leading)
					if !hint.isEmpty {
						Text(hint).font(PageMeasure.font(PageMeasure.meta)).foregroundColor(bad ? StInk.critical : loud ? .primary : soft ? PageMeasure.soft : PageMeasure.muted).fixedSize(horizontal: false, vertical: true)
							.accessibilityIdentifier("set-hint-" + id)
					}
				}.frame(maxWidth: .infinity, alignment: .leading)
				control.frame(width: PageMeasure.control, alignment: .leading)
				ZStack { if !help.isEmpty { SetHelp(id: id, open: $open) } }
					.frame(width: PageMeasure.helpColumn, height: tall ? PageMeasure.line : nil, alignment: .leading)
			}.frame(minHeight: compact ? 0 : PageMeasure.rowLeast)
			if open { Text(help).font(PageMeasure.font(PageMeasure.meta)).foregroundColor(PageMeasure.muted).fixedSize(horizontal: false, vertical: true).accessibilityIdentifier("set-help-text-" + id) }
		}.padding(.vertical, PageMeasure.rowPad).id("row-" + id)          // where a link to this row leads (SettingsRootView)
	}
}

struct Note: View {
	let id: String
	let text: String
	var bad = false
	var soft = false      // words that must be read: the lede's ink, not the grey
	var body: some View {
		if !text.isEmpty {
			Text(text).font(PageMeasure.font(PageMeasure.meta)).foregroundColor(bad ? StInk.critical : soft ? PageMeasure.soft : PageMeasure.muted).fixedSize(horizontal: false, vertical: true)
				.padding(.vertical, 2).accessibilityIdentifier("set-note-" + id)
		}
	}
}

// The words under the one notice that leaves this computer (#966).
enum PhoneWords {
	static let what = "When a session needs you and this computer is locked or not in use: one Telegram message that names the thread, with a link to Claude."
}

// A checkbox of the system's own, drawn the page's way: empty when it is off (a box with its edge, never a grey square), ticked when on, the same size in every row.
struct Check: View {
	let id: String
	let label: String
	let on: Bool
	var disabled = false
	var greyed = false      // a disabled box with no tick is filled grey too, so it does not read as one to press
	let set: (Bool) -> Void
	var body: some View {
		BoxButton(on: on, disabled: disabled, greyed: greyed) { endTyping(); set(!on) }
			.accessibilityLabel(label).accessibilityIdentifier("set-" + id).accessibilityValue(on ? "1" : "0")
			.accessibilityAddTraits(.isButton)
	}
}

// The checkbox itself: a rounded box with its own edge; on it is the accent colour with a tick. Drawn, so an unticked one is empty in the window as on the page.
struct BoxButton: View {
	let on: Bool
	var disabled = false
	var greyed = false
	let tap: () -> Void
	var body: some View {
		Button(action: tap) {
			// A disabled box keeps its edge and its tick in the muted ink at full strength, as a disabled radio's ring does: dimmed, the tick was lost in dark.
			ZStack {
				RoundedRectangle(cornerRadius: 4).fill(on && !disabled ? Color.accentColor : greyed && disabled ? Color.gray.opacity(0.35) : Color(NSColor.controlBackgroundColor))
				RoundedRectangle(cornerRadius: 4).stroke(disabled ? PageMeasure.muted : on ? Color.accentColor : Color(NSColor.tertiaryLabelColor), lineWidth: 1)
				if on { Image(systemName: "checkmark").font(.system(size: 10, weight: .heavy)).foregroundColor(disabled ? PageMeasure.muted : .white) }
			}.frame(width: PageMeasure.box, height: PageMeasure.box).contentShape(Rectangle())
		}.buttonStyle(.plain).disabled(disabled)
	}
}

// A radio of the page's size, with its name in bold and, under it, the line that says what it does. Its first line is the height of a row's first line, so a label beside
// a group of them is level with the first.
struct Radio: View {
	let id: String
	let title: String
	var line = ""
	var bare = false           // only the circle: its name is said to a screen reader, and the row beside it draws the word
	let on: Bool
	var disabled = false
	let set: () -> Void
	var body: some View {
		Button { endTyping(); set() } label: {
			HStack(alignment: .top, spacing: 8) {
				ZStack {
					// The ring of a disabled button keeps the muted ink at full strength (the page's disabled field is 3 to 1 or more); only the words beside it are dimmed.
					Circle().stroke(on ? Color.accentColor : disabled ? PageMeasure.muted : Color(NSColor.tertiaryLabelColor), lineWidth: 1)
					if on { Circle().fill(Color.accentColor).frame(width: 8, height: 8) }
				}.frame(width: PageMeasure.box, height: PageMeasure.box).frame(height: PageMeasure.line)
				if !bare {
					VStack(alignment: .leading, spacing: 1) {
						Text(title).font(PageMeasure.font(PageMeasure.meta, .semibold)).frame(minHeight: PageMeasure.line, alignment: .leading)
						if !line.isEmpty { Text(line).font(PageMeasure.font(PageMeasure.meta)).foregroundColor(PageMeasure.muted).fixedSize(horizontal: false, vertical: true).padding(.top, -6) }
					}.opacity(disabled ? 0.5 : 1)
					Spacer(minLength: 0)
				}
			}.contentShape(Rectangle())
		}
		.buttonStyle(.plain).disabled(disabled)
		.accessibilityLabel(title + (line.isEmpty ? "" : ". " + line))
		.accessibilityIdentifier("set-" + id).accessibilityValue(on ? "1" : "0")
	}
}

// A menu of choices as a pop-up button of the system's own, so that it is one control with an identifier a screen reader and a case can reach: the choice's value is the
// accessibility value, the item's title is what is drawn. It fills the column of fields, as the page's select does. An item may carry a picture (a colour's dot, an icon,
// drawn in the closed pop-up and in its menu) and a line under its name (the menu's own, on a Mac that draws one, else in the item's title after the name).
struct Menu1: NSViewRepresentable {
	let id: String
	let label: String
	let value: String
	let options: [(String, String)]
	var disabled = false
	var pictures: [String: NSImage] = [:]
	var lines: [String: String] = [:]
	let set: (String) -> Void

	func makeNSView(context: Context) -> NSPopUpButton {
		let p = NSPopUpButton(frame: .zero, pullsDown: false)
		p.target = context.coordinator
		p.action = #selector(Coordinator.chosen(_:))
		p.setAccessibilityIdentifier("set-" + id)
		p.setAccessibilityLabel(label)
		p.controlSize = .regular
		p.font = NSFont.systemFont(ofSize: PageMeasure.meta)
		p.setContentHuggingPriority(.defaultLow, for: .horizontal)
		p.setContentCompressionResistancePriority(.defaultLow, for: .horizontal)
		return p
	}

	func updateNSView(_ p: NSPopUpButton, context: Context) {
		context.coordinator.parent = self
		let want = signature(options.map { o in [o.0, o.1, pictures[o.0] == nil ? "-" : "i", lines[o.0] ?? ""] })
		let items: [NSMenuItem] = p.menu?.items ?? []
		let drawn = signature(items.map { item in [item.representedObject as? String ?? "", item.title, item.image == nil ? "-" : "i", subtitle(item)] })
		if drawn != want {
			p.removeAllItems()
			for o in options {
				let item = NSMenuItem(title: o.1, action: nil, keyEquivalent: "")
				item.representedObject = o.0
				item.image = pictures[o.0]
				if let line = lines[o.0] {
					if #available(macOS 14.4, *) { item.subtitle = line } else {
						let s = NSMutableAttributedString(string: o.1, attributes: [.font: NSFont.boldSystemFont(ofSize: PageMeasure.meta)])
						s.append(NSAttributedString(string: "  " + line, attributes: [.font: NSFont.systemFont(ofSize: PageMeasure.meta), .foregroundColor: NSColor.secondaryLabelColor]))
						item.attributedTitle = s
					}
				}
				p.menu?.addItem(item)
			}
		}
		if let i = options.firstIndex(where: { $0.0 == value }) { p.selectItem(at: i) } else { p.select(nil) }
		p.isEnabled = !disabled
		// A disabled pop-up draws its choice in the system's faintest ink (under 2 to 1). The page's disabled field is in its muted ink (3 to 1 or more): the chosen item says it so.
		for item in p.menu?.items ?? [] where lines[item.representedObject as? String ?? ""] == nil {
			item.attributedTitle = disabled && item === p.selectedItem
				? NSAttributedString(string: item.title, attributes: [.foregroundColor: NSColor.secondaryLabelColor, .font: NSFont.systemFont(ofSize: PageMeasure.meta)]) : nil
		}
		p.setAccessibilityValue(value)
	}

	// It takes the width it is given, as the page's select and text field take the column of fields: 100 per cent.
	@available(macOS 13.0, *)
	func sizeThatFits(_ proposal: ProposedViewSize, nsView: NSPopUpButton, context: Context) -> CGSize? {
		let ideal = nsView.fittingSize
		guard let w = proposal.width, w.isFinite else { return CGSize(width: ideal.width, height: ideal.height) }
		return CGSize(width: w, height: ideal.height)
	}

	func signature(_ rows: [[String]]) -> String { rows.map { $0.joined(separator: "\u{1}") }.joined(separator: "\u{2}") }

	func subtitle(_ item: NSMenuItem) -> String {
		if #available(macOS 14.4, *) { return item.subtitle ?? "" }
		return ""
	}

	func makeCoordinator() -> Coordinator { Coordinator(self) }

	final class Coordinator: NSObject {
		var parent: Menu1
		init(_ p: Menu1) { parent = p }
		@objc func chosen(_ sender: NSPopUpButton) {
			guard let v = sender.selectedItem?.representedObject as? String else { return }
			parent.set(v)
		}
	}
}

// A button, the page's `.act`: a rounded button with its own line; `small` is the page's `.act.sm` (a line beside a count).
struct Act: View {
	let id: String
	let title: String
	var disabled = false
	var small = false
	var whole = false          // the words are never cut: the button takes the width they need
	let run: () -> Void
	var body: some View {
		Button(title) { endTyping(); run() }.disabled(disabled).controlSize(small ? .small : .regular).lineLimit(whole ? 1 : nil).fixedSize(horizontal: whole, vertical: false)
			.font(PageMeasure.font(PageMeasure.meta, .semibold)).accessibilityIdentifier("set-" + id)
	}
}

// A field that keeps what was typed when it loses the keyboard or Return is pressed: a number, a time, a name.
struct EntryField: NSViewRepresentable {
	let id: String
	let text: String
	var placeholder = ""
	var width: CGFloat? = 64          // nil: the field fills the column of fields, as the page's text field does
	var label = ""
	var disabled = false              // a field that cannot be used now: it stays readable, in the muted ink
	var typing: (Bool) -> Void = { _ in }
	let commit: (String) -> Void

	func makeNSView(context: Context) -> NSTextField {
		let f = NSTextField(string: text)
		f.placeholderString = placeholder
		f.delegate = context.coordinator
		f.font = NSFont.systemFont(ofSize: PageMeasure.meta)
		f.setAccessibilityIdentifier("set-" + id)
		f.setAccessibilityLabel(label.isEmpty ? id : label)
		if let width { f.widthAnchor.constraint(equalToConstant: width).isActive = true } else {
			f.setContentHuggingPriority(.defaultLow, for: .horizontal)
			f.setContentCompressionResistancePriority(.defaultLow, for: .horizontal)
		}
		return f
	}

	func updateNSView(_ f: NSTextField, context: Context) {
		context.coordinator.parent = self
		if f.currentEditor() == nil && f.stringValue != text { f.stringValue = text }
		f.isEnabled = !disabled
		if disabled {
			f.attributedStringValue = NSAttributedString(string: text, attributes: [.foregroundColor: NSColor.secondaryLabelColor, .font: NSFont.systemFont(ofSize: PageMeasure.meta)])
		} else {
			f.textColor = NSColor.labelColor
		}
	}

	@available(macOS 13.0, *)
	func sizeThatFits(_ proposal: ProposedViewSize, nsView: NSTextField, context: Context) -> CGSize? {
		let ideal = nsView.fittingSize
		guard width == nil, let w = proposal.width, w.isFinite else { return CGSize(width: width ?? ideal.width, height: ideal.height) }
		return CGSize(width: w, height: ideal.height)
	}

	func makeCoordinator() -> Coordinator { Coordinator(self) }

	final class Coordinator: NSObject, NSTextFieldDelegate {
		var parent: EntryField
		init(_ p: EntryField) { parent = p }
		func controlTextDidBeginEditing(_ n: Notification) { parent.typing(true) }
		func controlTextDidEndEditing(_ n: Notification) {
			guard let f = n.object as? NSTextField else { return }
			parent.typing(false)
			if f.stringValue != parent.text { parent.commit(f.stringValue) }
		}
	}
}

// A shortcut field: it records the keys pressed in it, as the page's field does, and holds the app's own hot keys while it has the keyboard.
final class RecorderField: NSTextField {
	var recording: (Bool) -> Void = { _ in }
	var captured: (SetJSON?) -> Void = { _ in }
	var refuse: (String) -> Void = { _ in }
	var dictation = false

	override var acceptsFirstResponder: Bool { isEnabled }        // a dimmed row takes no keys

	var held = false          // this field has the keyboard, so the app's hot keys are off
	var stored = ""           // the saved shortcut, shown while the field does not have the keyboard
	var current: () -> String = { "" }          // the saved shortcut as the app holds it now, ahead of the next redraw
	static let prompt = "Press keys\u{2026}"

	// While the field has the keyboard it says so, in words, and has a ring of its own (K2). The saved shortcut comes back when it lets go.
	func show() {
		let text = held ? RecorderField.prompt : stored
		stringValue = text
		setAccessibilityValue(text)
		needsDisplay = true
	}

	override func draw(_ dirty: NSRect) {
		super.draw(dirty)
		guard held else { return }
		let ring = NSBezierPath(roundedRect: bounds.insetBy(dx: 1, dy: 1), xRadius: 5, yRadius: 5)
		ring.lineWidth = 2
		NSColor.controlAccentColor.setStroke()
		ring.stroke()
	}

	override func becomeFirstResponder() -> Bool {
		let ok = super.becomeFirstResponder()
		if ok { held = true; show(); recording(true) }
		return ok
	}

	override func resignFirstResponder() -> Bool {
		held = false
		show()
		recording(false)
		return super.resignFirstResponder()
	}

	override func performKeyEquivalent(with event: NSEvent) -> Bool {
		if window?.firstResponder === self || (currentEditor() != nil && window?.firstResponder === currentEditor()) { record(event); return true }
		return super.performKeyEquivalent(with: event)
	}

	// A click gives the field the keyboard, so the next keys are recorded (#921). Nothing else about the field changes.
	override func mouseDown(with event: NSEvent) { window?.makeFirstResponder(self) }

	override func keyDown(with event: NSEvent) { record(event) }

	func record(_ e: NSEvent) {
		if e.keyCode == UInt16(kVK_Tab) { window?.selectNextKeyView(nil); return }
		if e.keyCode == UInt16(kVK_Escape) { window?.makeFirstResponder(nil); return }
		let plain = !e.modifierFlags.contains(.command) && !e.modifierFlags.contains(.control) && !e.modifierFlags.contains(.option)
		if (e.keyCode == UInt16(kVK_Delete) || e.keyCode == UInt16(kVK_ForwardDelete)) && plain { captured(nil); stored = current(); window?.makeFirstResponder(nil); return }
		guard let code = keyCodes.first(where: { $0.value == Int(e.keyCode) })?.key else { return }
		let name = RecorderField.name(code)
		if plain && !code.hasPrefix("F") { refuse("Use \u{2318}, \u{2303} or \u{2325} with the key."); return }
		if !dictation && e.modifierFlags.contains(.option) && !e.modifierFlags.contains(.command) && !e.modifierFlags.contains(.control) {
			refuse("Since macOS 15, a shortcut with only \u{2325} or \u{2325}\u{21E7} never reaches an app: add \u{2318} or \u{2303}.")
			return
		}
		var mods: [String] = [], label = ""
		if e.modifierFlags.contains(.control) { mods.append("ctrl"); label += "\u{2303}" }
		if e.modifierFlags.contains(.option) { mods.append("alt"); label += "\u{2325}" }
		if e.modifierFlags.contains(.shift) { mods.append("shift"); label += "\u{21E7}" }
		if e.modifierFlags.contains(.command) { mods.append("cmd"); label += "\u{2318}" }
		captured(["code": code, "mods": mods, "label": label + name])
		stored = current()                       // read now, so the old shortcut is never shown for a moment (a refused one reads as the old)
		window?.makeFirstResponder(nil)          // taken: the field lets go of the keyboard and shows it
	}

	static func name(_ code: String) -> String {
		if code.hasPrefix("Key") { return String(code.dropFirst(3)) }
		if code.hasPrefix("Digit") { return String(code.dropFirst(5)) }
		let marks = ["Minus": "-", "Equal": "=", "BracketLeft": "[", "BracketRight": "]", "Backslash": "\\", "Semicolon": ";", "Quote": "'",
		             "Comma": ",", "Period": ".", "Slash": "/", "Backquote": "`", "Space": "Space"]
		return marks[code] ?? code
	}
}

struct KeyField: NSViewRepresentable {
	let id: String
	let label: String
	var name = ""              // what a screen reader calls the field: the row's name (the page's `aria-label`)
	var placeholder = "Click, then press keys"
	var dictation = false
	var current: () -> String = { "" }
	let recording: (Bool) -> Void
	let captured: (SetJSON?) -> Void
	let refuse: (String) -> Void

	func makeNSView(context: Context) -> RecorderField {
		let f = RecorderField(string: label)
		f.isEditable = false
		f.isSelectable = false
		f.isBezeled = true
		f.bezelStyle = .roundedBezel
		f.setAccessibilityRole(.textField)           // a field a screen reader can name and a list of controls can count, though it is read-only
		f.placeholderString = placeholder
		f.font = NSFont.systemFont(ofSize: PageMeasure.meta)
		f.alignment = .center
		f.setAccessibilityIdentifier("set-" + id)
		f.setAccessibilityLabel(name.isEmpty ? id : name)
		f.focusRingType = .none                          // the field draws its own ring, one only
		f.setContentHuggingPriority(.defaultLow, for: .horizontal)
		f.setContentCompressionResistancePriority(.defaultLow, for: .horizontal)
		return f
	}

	func updateNSView(_ f: RecorderField, context: Context) {
		f.isEnabled = context.environment.isEnabled
		f.stored = label
		f.current = current
		f.dictation = dictation
		f.recording = recording
		f.captured = captured
		f.refuse = refuse
		f.show()
	}

	// A field that goes away while it has the keyboard (the section changed, or the dictation menu left My dictation app) gives the app's hot keys back (L1).
	static func dismantleNSView(_ f: RecorderField, coordinator: ()) {
		guard f.held else { return }
		f.held = false
		f.recording(false)
		if f.window?.firstResponder === f { f.window?.makeFirstResponder(nil) }
	}

	// It takes the width it is given, as the page's select and text field take the column of fields: 100 per cent.
	@available(macOS 13.0, *)
	func sizeThatFits(_ proposal: ProposedViewSize, nsView: RecorderField, context: Context) -> CGSize? {
		let ideal = nsView.fittingSize
		guard let w = proposal.width, w.isFinite else { return CGSize(width: ideal.width, height: ideal.height) }
		return CGSize(width: w, height: ideal.height)
	}
}

// A shortcut field as the page draws it: the field fills the column of fields, and its clear mark is inside it, at the right, only when there is a shortcut to clear.
struct ShortcutField: View {
	let id: String
	let label: String
	var name = ""
	var placeholder = "Click, then press keys"
	var dictation = false
	var current: () -> String = { "" }
	let recording: (Bool) -> Void
	let captured: (SetJSON?) -> Void
	let refuse: (String) -> Void
	let clear: () -> Void
	var body: some View {
		ZStack(alignment: .trailing) {
			KeyField(id: id, label: label, name: name, placeholder: placeholder, dictation: dictation, current: current, recording: recording, captured: captured, refuse: refuse)
			if !label.isEmpty {
				Button { endTyping(); clear() } label: {
					Image(systemName: "xmark").font(.system(size: 9, weight: .bold)).foregroundColor(PageMeasure.muted).frame(width: 20, height: 20).contentShape(Circle())
				}.buttonStyle(.plain).padding(.trailing, 6).accessibilityLabel("Clear").accessibilityIdentifier("set-" + id + "-clear")
			}
		}
	}
}

// MARK: the window

// One row of the sidebar, as the page's list of sections draws it: the name in the muted ink, the chosen one in the ink with a light ground and a bar at its edge.
struct SettingsNavRow: View {
	let title: String
	let on: Bool
	let id: String
	let pick: () -> Void
	var body: some View {
		Button { endTyping(); pick() } label: {
			Text(title).font(PageMeasure.font(PageMeasure.meta, on ? .semibold : .regular)).foregroundColor(on ? .primary : PageMeasure.soft)
				.frame(maxWidth: .infinity, alignment: .leading).padding(.vertical, 5).padding(.horizontal, 8)
				.background(on ? Color.primary.opacity(0.07) : Color.clear).cornerRadius(7)
				.overlay(HStack(spacing: 8) { if on { Rectangle().fill(Color.accentColor).frame(width: 2) }; Spacer() }.cornerRadius(1).padding(.vertical, 3))
				.contentShape(Rectangle())
		}
		.buttonStyle(.plain).settingsNoFocusRing()
		.accessibilityIdentifier("set-nav-" + id).accessibilityValue(on ? "1" : "0").accessibilityAddTraits(.isButton)
	}
}

extension View {
	// No ring of focus on a row of the sidebar when the window opens: the chosen row is marked by its own ground.
	@ViewBuilder func settingsNoFocusRing() -> some View {
		if #available(macOS 14.0, *) { self.focusEffectDisabled() } else { self }
	}
}

struct SettingsRootView: View {
	@ObservedObject var m: SettingsModel
	var body: some View {
		HStack(spacing: 0) {
			VStack(alignment: .leading, spacing: 2) {
				ForEach(settingsSections, id: \.id) { s in
					SettingsNavRow(title: s.name, on: m.section == s.id, id: s.id) { m.section = s.id }
				}
				Spacer()
			}.padding(.top, 14).padding(.horizontal, 10).frame(width: 150).background(Color(NSColor.windowBackgroundColor))
			Divider()
			VStack(spacing: 0) {
				ScrollViewReader { reader in
				ScrollView {
					VStack(alignment: .leading, spacing: 8) {
						sectionBody
						if let say = m.said["save"], m.bad.contains("save") {
							Text(say).foregroundColor(StInk.critical).font(PageMeasure.font(PageMeasure.meta)).fixedSize(horizontal: false, vertical: true).accessibilityIdentifier("set-note-save")
						}
					}.frame(maxWidth: PageMeasure.section, alignment: .leading).padding(.horizontal, SettingsMeasure.sectionX).padding(.top, 18).padding(.bottom, 28)
						.frame(maxWidth: .infinity, alignment: .leading)
				}
				// A link to a row: its section is open and its fold too (NativeSettings.open), and the row is brought into view once it is drawn.
				.onReceive(m.$goTo) { row in
					guard let row else { return }
					DispatchQueue.main.async { reader.scrollTo("row-" + row, anchor: .center); m.goTo = nil }
				}
				}
				Divider()
				Text("Garrick saves your changes.").font(PageMeasure.font(PageMeasure.meta)).foregroundColor(PageMeasure.muted).padding(.horizontal, SettingsMeasure.sectionX).padding(.vertical, 8).frame(maxWidth: .infinity, alignment: .leading)
					.accessibilityIdentifier("set-foot")
			}
		}
		.frame(minWidth: settingsWidthLeast, minHeight: 420)
		.accessibilityElement(children: .contain).accessibilityIdentifier("app-settings")
	}

	@ViewBuilder var sectionBody: some View {
		switch m.section {
		case "ask": AskSettingsView(m: m)
		case "notify": NotifySettingsView(m: m)
		case "memory": MemorySettingsView(m: m)
		case "walls": WallsSettingsView(m: m)
		case "remote": RemoteSettingsView(m: m)
		case "look": LookSettingsView(m: m)
		case "about": AboutSettingsView(m: m)
		default: LaunchersSettingsView(m: m)
		}
	}
}

// MARK: Opening work

struct LaunchersSettingsView: View {
	@ObservedObject var m: SettingsModel
	static let rows: [(String, String, String)] = [
		("note", "Open the note", ""), ("preview", "Preview", "Reads a note on the page. Opens no app."), ("finder", "Reveal in Finder", ""),
		("cmux", "Resume in cmux", ""), ("codex", "Codex", "Opens a new session on the thread. You press Enter."),
		("claude", "Claude", "Opens a new session on the thread. You press Enter.")]
	static let resumes: [(String, String)] = [("cmux", "cmux"), ("codex", "Codex"), ("claude", "Claude")], opens: [(String, String)] = [("finder", "Finder"), ("note", "The note")]

	var body: some View {
		VStack(alignment: .leading, spacing: 0) {
			SecHead(title: "Opening work", lede: "What the Resume and Open buttons of a project or thread do.",
			        help: "Resume starts or joins a session in the app you choose. Open shows the folder in Finder, or the note. The other ways are under the wrench of each row.")
			let picked = m.opening(), apps = m.listed(["cmux", "codex", "claude"]), shows = m.listed(["finder", "note"])
			// With no app here at all there is nothing to choose. With none ticked, each app that is here can be chosen, and a choice ticks it.
			SRow("resume-in", "Resume in", hint: apps.isEmpty ? "None of cmux, Codex and Claude is on this computer." : m.gaveWay(),
			     help: "Once you choose one, a click on a name in the menu bar opens there too, and so does Process the Inbox.", soft: true) {
				Menu1(id: "resume-in", label: "Resume in", value: picked.resume ?? "",
				      options: (picked.resume == nil ? [("", apps.isEmpty ? "No app" : "Choose an app")] : []) + LaunchersSettingsView.resumes.filter { apps.contains($0.0) },
				      disabled: apps.isEmpty) { if !$0.isEmpty { m.setResume($0) } }
			}
			SRow("open-with", "Open with") {
				Menu1(id: "open-with", label: "Open with", value: picked.open ?? "",
				      options: (picked.open == nil ? [("", "Choose what it shows")] : []) + LaunchersSettingsView.opens.filter { shows.contains($0.0) }) { if !$0.isEmpty { m.setOpen($0) } }
			}
			Differs(m, "open-with", [["open-with"]])
			if m.unavailable("cmux") == nil, let says = m.reach.flatMap({ cmuxSays[$0] }) {
				// A fault and not a setting: the sign and the weight set it apart from the rows around it.
				SRow("cmux-reach", says, strong: true, symbol: "exclamationmark.triangle.fill") { Act(id: "cmux-how", title: "Show me how") { noticeModel.how() } }
			}
			MenuRowsView(m: m)
			DockRowsView(m: m)
			More(m, "launchers", own: m.has("style") && style != "icon" ? ["Show the menu as"] : []) {
				if m.has("menubar") && m.has("style") {
					SRow("menu-style", "Show the menu as", help: "A panel opens when the pointer rests at the top of that edge of the screen.") {
						Menu1(id: "menu-style", label: "Show the menu as", value: style,
						      options: [("icon", "Menu bar icon"), ("left", "Panel from the left"), ("right", "Panel from the right"), ("top", "Panel from the top")],
						      disabled: !m.appBool("menubar")) { m.tell(["style": $0]) }
					}
					Differs(m, "menu-style", app: style != "icon") { m.tell(["style": "icon"]) }
				}
				if m.has("finder") && m.appStr("finder") != "missing" {
					SRow("menu-finder", "Right-click menu in Finder", hint: ["on": "On. Right-click a project folder, or a file in it, and choose Garrick."][m.appStr("finder")] ?? "Off. Switch on Garrick under Extensions, in System Settings.",
					     help: "Adds Garrick to the right-click menu of a project folder and of a file in it. macOS asks you to switch it on, and the button opens that place.") {
						Act(id: "menu-finder", title: "Open Login Items & Extensions") { m.tell(["finder": "settings"]) }
					}
				}
				RelatedRow(m: m)
				if m.unavailable("cmux") == nil {
					SRow("desk-agent", "Assistant in a new cmux tab", hint: "A tab that is open keeps its own.") {
						Menu1(id: "desk-agent", label: "Assistant in a new cmux tab", value: m.str(["desk_agent"], "claude"),
						      options: [("claude", "Claude Code"), ("codex", "Codex")]) { m.setDesk($0) }
					}
					Differs(m, "desk-agent", [["desk-agent"]])
				}
				SubHead(title: "Apps in the menus", help: "The ticked ones are in Resume in, in Open with, and under the wrench of each row.")
				ForEach(LaunchersSettingsView.rows, id: \.0) { row in
					let k = row.0, off = m.unavailable(k)
					SRow("launch-" + k, row.1, hint: off ?? row.2) {
						Check(id: "launch-" + k, label: "Show \(row.1) in the menus", on: m.launchOn(k), disabled: off != nil) { m.setLaunch(k, $0) }
					}
					if off == nil { Differs(m, "launch-" + k, [["launchers", k]]) }
				}
				Note(id: "launch", text: m.said["launch"] ?? "")
			}
		}
	}

	var style: String { m.appStr("style").isEmpty ? "icon" : m.appStr("style") }
}

// The related notes a thread opens with: a memory setting, and about opening (#1072).
struct RelatedRow: View {
	@ObservedObject var m: SettingsModel
	var body: some View {
		if m.value(["memory", "settings"]) != nil {
			SRow("m-related", "Suggest related notes when I open a thread", help: "Garrick offers up to three notes that link to the thread or share its name. It saves nothing.") {
				VStack(alignment: .leading, spacing: 3) {
					Check(id: "m-related", label: "Suggest related notes when I open a thread", on: m.relatedNotesOn, disabled: !m.relatedKnown, greyed: m.relatedUnreadable) { m.setRelated($0) }
					if !m.relatedKnown {
						Text(m.relatedUnreadable ? "Garrick cannot read your settings file." : "Update this workspace to change this.")
							.font(PageMeasure.font(PageMeasure.meta)).foregroundColor(PageMeasure.muted).fixedSize(horizontal: false, vertical: true)
							.accessibilityIdentifier(m.relatedUnreadable ? "set-m-related-unreadable" : "set-m-related-old")
					}
				}
			}
			Differs(m, "m-related", [["memory", "related"]])
		}
	}
}

struct MenuRowsView: View {
	@ObservedObject var m: SettingsModel
	var body: some View {
		if m.has("menubar") {
			VStack(alignment: .leading, spacing: 0) {
				Divider().padding(.vertical, 8)
				SRow("menu-show", "Show the menu", hint: "Your live projects, one click away from any app.", help: "The menu icon turns red when a check on the Status tab fails.") {
					Check(id: "menu-show", label: "Show the menu", on: m.appBool("menubar")) { m.tell(["menubar": $0]) }
				}
				SRow("menu-hotkey", "Shortcut", hint: m.said["key-hotkey"] ?? (m.appSaid("hotkey").isEmpty ? "Opens the menu from any app." : m.appSaid("hotkey")),
				     bad: m.said["key-hotkey"] != nil) {
					ShortcutField(id: "menu-hotkey", label: m.appStr("hotkey"), name: "Shortcut", current: { m.appStr("hotkey") }, recording: { m.recorder($0) },
					              captured: { m.said["key-hotkey"] = nil; m.tell(["hotkey": m.spec($0)]) }, refuse: { m.said["key-hotkey"] = $0 },
					              clear: { m.said["key-hotkey"] = nil; m.tell(["hotkey": NSNull()]) })
				}
				SRow("menu-login", "Open at login", hint: m.appv["login"] is NSNull ? (m.appSaid("login").isEmpty ? "Needs macOS 13 or later" : m.appSaid("login")) : "With the window as you left it.") {
					Check(id: "menu-login", label: "Open at login", on: m.appBool("login"), disabled: m.appv["login"] is NSNull) { m.tell(["login": $0]) }
				}
			}
		}
	}
}

// MARK: Ask

struct AskSettingsView: View {
	@ObservedObject var m: SettingsModel
	static let said = ["read": "answers from your workspace, changes nothing",
	                   "act": "may also make changes you would make by hand, and asks before anything is sent, shared or deleted",
	                   "full": "as Act, and also sends what you asked for without asking you first"]
	static let names = ["read": "Read", "act": "Act", "full": "Full"]
	static let dict = ["off": "Starts when the Ask box opens.", "macos": "Starts macOS Dictation in the box."]
	var body: some View {
		VStack(alignment: .leading, spacing: 0) {
			SecHead(title: "Ask", lede: "Ask Garrick a question from any app, or from a Telegram chat.")
			if m.has("ask") {
				// Where Ask cannot run, the box shows the owner's choice, dimmed: it is not at work. It still takes a no, before an assistant is there.
				let ticked = m.appv["ask"] as? Bool != false
				let why = ticked ? m.appStr("askwhy") : ""
				SRow("menu-ask", "Ask box", hint: why.isEmpty ? "Answers from your workspace, from any app. While it is on, Garrick keeps an assistant ready, which uses some of your allowance." : why,
				     help: "Off, the box opens your assistant instead.",
				     loud: !why.isEmpty) {
					Check(id: "menu-ask", label: "Ask box", on: ticked) { m.setAsk($0) }
						.opacity(why.isEmpty ? 1 : AskSettingsView.dim)
				}
				Differs(m, "ask", [["ask"]]) { m.appv["ask"] = true }
			}
			Group { front }.disabled(!inForce).opacity(inForce ? 1 : AskSettingsView.dim)
			if m.value(["channels", "settings"]) != nil { ChannelsView(m: m, askInForce: inForce) }
			if m.has("askclose") || m.has("dictation") {
				More(m, "ask", own: own, wrong: inForce && !m.appSaid("dictation").isEmpty ? "Dictation needs a permission." : "") {
					Group { rows }.disabled(!inForce).opacity(inForce ? 1 : AskSettingsView.dim)
				}
			}
		}
	}

	var closes: String { m.appStr("askclose").isEmpty ? "escape" : m.appStr("askclose") }
	var dictates: String { m.appStr("dictation").isEmpty ? "off" : m.appStr("dictation") }
	var own: [String] { (m.has("askclose") && closes != "escape" ? ["Close it with"] : []) + (m.has("dictation") && dictates != "off" ? ["Dictation"] : []) }

	static let dim = 0.65
	// Whether Ask answers: switched on, with nothing in the way.
	var inForce: Bool { !m.has("ask") || (m.appv["ask"] as? Bool != false && m.appStr("askwhy").isEmpty) }

	// The Ask box's own rows, under its switch.
	@ViewBuilder var front: some View {
			if m.has("askhotkey") {
				SRow("menu-askkey", "Shortcut", hint: m.said["key-askhotkey"] ?? (m.appSaid("askhotkey").isEmpty ? (m.appBool("askdefault") ? "\u{2318}G until you set another." : "Opens the Ask box from any app.") : m.appSaid("askhotkey")),
				     bad: m.said["key-askhotkey"] != nil) {
					ShortcutField(id: "menu-askkey", label: m.appStr("askhotkey"), name: "Ask box shortcut", current: { m.appStr("askhotkey") }, recording: { m.recorder($0) },
					              captured: { m.said["key-askhotkey"] = nil; m.tell(["askhotkey": m.spec($0)]) }, refuse: { m.said["key-askhotkey"] = $0 },
					              clear: { m.said["key-askhotkey"] = nil; m.tell(["askhotkey": NSNull()]) })
				}
			}
	}

	@ViewBuilder var rows: some View {
			if m.has("askclose") {
				let mode = closes
				SRow("menu-askclose", "Close it with", hint: "One way always stays on.") {
					HStack(spacing: PageMeasure.gap) {
						HStack(spacing: 6) {
							Check(id: "menu-askclose-esc", label: "Escape", on: mode != "click", disabled: mode == "escape") { on in
								m.tell(["askclose": on && mode != "escape" ? "both" : "click"])
							}
							Text("Escape").font(PageMeasure.font(PageMeasure.meta))
						}
						HStack(spacing: 6) {
							Check(id: "menu-askclose-click", label: "A click outside it", on: mode != "escape", disabled: mode == "click") { on in
								m.tell(["askclose": on ? "both" : "escape"])
							}
							Text("A click outside it").font(PageMeasure.font(PageMeasure.meta))
						}
					}
				}
			}
			if m.has("askclose") { Differs(m, "askclose", app: closes != "escape") { m.tell(["askclose": "escape"]) } }
			if m.has("dictation") {
				let mode = dictates
				SRow("menu-dictation", "Dictation", hint: m.appSaid("dictation").isEmpty ? (AskSettingsView.dict[mode] ?? "Needs the \(controlPaneName()) permission.") : m.appSaid("dictation")) {
					VStack(alignment: .leading, spacing: 4) {
						Menu1(id: "menu-dictation", label: "Dictation", value: mode,
						      options: [("off", "Off"), ("macos", "macOS Dictation"), ("fn", "Press Fn"), ("fn2", "Press Fn twice"), ("key", "My dictation app")], disabled: !inForce) { m.tell(["dictation": $0]) }
						if !m.appSaid("dictation").isEmpty {          // the permission is missing: the button opens its pane (#946)
							Act(id: "dictation-pane", title: "Open System Settings", small: true) { openControlPane() }
						}
					}
				}
				Differs(m, "dictation", app: mode != "off") { m.tell(["dictation": "off"]) }
				if mode == "key" {
					SRow("menu-dictkey", "Dictation shortcut", hint: m.said["key-dictationkey"] ?? m.appSaid("dictationkey"), help: "Press the shortcut that starts your dictation app. If the app takes the keys, pause it first.",
					     bad: m.said["key-dictationkey"] != nil) {
						ShortcutField(id: "menu-dictkey", label: m.appStr("dictationkey"), name: "Dictation shortcut", dictation: true, current: { m.appStr("dictationkey") }, recording: { m.recorder($0) },
						              captured: { m.said["key-dictationkey"] = nil; m.tell(["dictationkey": m.spec($0)]) }, refuse: { m.said["key-dictationkey"] = $0 },
						              clear: { m.said["key-dictationkey"] = nil; m.tell(["dictationkey": NSNull()]) })
					}
				}
			}
	}
}

struct ChannelsView: View {
	@ObservedObject var m: SettingsModel
	var askInForce = true
	static let choices: [(String, String, String)] = [("faster", "Faster", "Short answers, soonest."), ("balanced", "Balanced", "Right for most questions."),
	                                                   ("fuller", "Fuller", "More thought. Slower, and it costs more.")]
	var body: some View {
		VStack(alignment: .leading, spacing: 0) {
			if m.value(["channels", "capability", "ok"]) as? Bool == false {
				let said = (m.value(["channels", "capability", "said"]) as? [String] ?? []).joined(separator: "; ")
				let failed = (m.value(["channels", "capability", "failed"]) as? [String] ?? []).map { $0.replacingOccurrences(of: "_", with: " ") }.joined(separator: ", ")
				Note(id: "capability", text: "Running at Read: \(SettingsModel.plain(said)). Check: \(failed).")
			}
			block("ask").disabled(!askInForce)     // the controls draw themselves dimmed, as Telegram's do: a second dimming loses their words
			telegram
			held
		}
	}

	// Telegram is one line until a chat is connected; then its two settings, and a line only where the receiver is not at work.
	static let faults = ["down": "Telegram does not answer now. Ask your assistant to look at it.", "conflict": "Another program reads this Telegram chat, so Garrick does not. Ask your assistant to look at it."]
	@ViewBuilder var telegram: some View {
		let state = m.str(["channels", "telegram", "state"])
		SubHead(title: "Telegram", help: "Telegram keeps your messages and the answers on its servers. Remember this before you ask about a walled zone.")
		if state == "off" || state == "unpaired" {
			HStack(spacing: PageMeasure.gap) {
				Note(id: "telegram-service", text: "Telegram is not connected.")
				Act(id: "telegram-setup", title: "Set up Telegram", small: true) { m.hand("set up Telegram") }
				Spacer(minLength: 0)
			}
		} else {
			if !state.isEmpty && state != "running" {
				Note(id: "telegram-service", text: ChannelsView.faults[state] ?? "Telegram is not running. Ask your assistant to look at it.", bad: true)
			}
			block("telegram")
		}
	}

	@ViewBuilder func block(_ c: String) -> some View {
		let off = c == "ask" && !askInForce
		let now = m.answers(c)
		let rows = ChannelsView.choices + (now == "custom" ? [("custom", "Custom", "Set by your assistant.")] : [])
		SRow("ch-\(c)-answers", "Answers", help: c == "ask" ? "Start a message with deep: to get one Fuller answer without changing this choice." : "") {
			Menu1(id: "ch-\(c)-answers", label: "Answers", value: now, options: rows.map { ($0.0, $0.1) }, disabled: off,
			      lines: Dictionary(uniqueKeysWithValues: rows.map { ($0.0, $0.2) })) { if $0 != "custom" { m.setAnswers(c, $0) } }
		}
		if !off { Differs(m, "ch-\(c)-answers", [["channels", c, "tier"], ["channels", c, "effort"]]) }
		let levels = m.value(["channels", "levels", c]) as? [String] ?? (c == "ask" ? ["read", "act", "full"] : ["read", "act"])
		SRow("ch-\(c)-autonomy", "How far it may go", help: c == "ask" ? "Start with Read. Choose Act when you trust the answers." : "") {
			// The three levels are in the menu, each with its name set apart from the sentence under it.
			Menu1(id: "ch-\(c)-autonomy", label: "How far it may go", value: m.channel(c, "autonomy"),
			      options: levels.map { ($0, AskSettingsView.names[$0] ?? $0.capitalized) }, disabled: off, lines: AskSettingsView.said.mapValues { $0.prefix(1).uppercased() + $0.dropFirst() }) { m.setAutonomy(c, $0) }
		}
		if !off { Differs(m, "ch-\(c)-autonomy", [["channels", c, "autonomy"]]) }
	}

	@ViewBuilder var held: some View {
		let rows = m.value(["channels", "held"]) as? [SetJSON] ?? []
		if !rows.isEmpty {
			SubHead(title: "Waiting for your yes")
			Note(id: "held", text: "Nothing runs until you say so:")
			ForEach(Array(rows.enumerated()), id: \.offset) { _, r in
				let channel = (r["channel"] as? String).map { $0 == "telegram" ? "Telegram" : "Ask" } ?? ""
				Text("\(r["what"] as? String ?? "") (\(r["where"] as? String ?? "no destination"), \(channel); \((r["hours_left"] as? NSNumber)?.intValue ?? 0) h left)")
					.font(PageMeasure.font(PageMeasure.meta)).fixedSize(horizontal: false, vertical: true)
			}
		}
	}
}

// MARK: Notifications

struct NotifySettingsView: View {
	@ObservedObject var m: SettingsModel
	static let labels = ["job-failed": "a nightly job fails or works again", "todo-summary": "the morning summary is ready"]
	static let summaries = ["todo-summary", "context-summary"]
	static func minutes(_ n: Int) -> String { n == 0 ? "Every task, however short." : "A task that ran \(n) minute\(n == 1 ? "" : "s") or more." }

	// The rows of *Tell me when*: the two summaries are one box while they agree, and two while they differ (decision 8 of #1072). A newer Garrick is in About.
	func rows(_ own: [String: Any]) -> [(events: [String], label: String)] {
		let tell = (m.value(["notifications", "tell"]) as? [[Any]] ?? []).compactMap { p -> (String, String)? in
			guard let e = p.first as? String, let l = p.last as? String else { return nil }
			return (e, l)
		}.filter { own[$0.0] == nil && $0.0 != "release" }
		let both = NotifySettingsView.summaries.allSatisfy { s in tell.contains { $0.0 == s } }
		let one = both && m.notify("todo-summary") == m.notify("context-summary")
		return tell.filter { !(one && $0.0 == "context-summary") }.map { e, l in
			e == "todo-summary" && one ? (NotifySettingsView.summaries, NotifySettingsView.labels[e] ?? l) : ([e], e == "todo-summary" ? l : NotifySettingsView.labels[e] ?? l)
		}
	}

	var body: some View {
		let own = m.value(["notifications", "own_way"]) as? [String: Any] ?? [:]
		VStack(alignment: .leading, spacing: 0) {
			SecHead(title: "Notifications", lede: "What Garrick tells you about on this computer.",
			        help: "A notification names the zone or thread and what happened. It never shows what a note or a meeting says.")
			if m.value(["notifications"]) != nil && !(m.value(["notifications"]) is NSNull) {
				Text("Tell me when").font(PageMeasure.font(PageMeasure.meta, .semibold)).foregroundColor(.primary).padding(.top, 6).padding(.bottom, 2)
				ForEach(rows(own), id: \.label) { r in
					let e = r.events[0]
					let unset = ["needs-you", "finished"].contains(e) && !m.bool(["notifications", "notify_set_up"], true)
					let after = m.int(["notifications", "settings", "after"], 2)
					SRow("nt-" + e, r.label, hint: [unset ? "Not set up yet. Ask your assistant to set up notifications." : "", e == "finished" && (!unset || m.bool(["values", "of", "notifications.after", "stored"])) ? NotifySettingsView.minutes(after) : ""]
					         .filter { !$0.isEmpty }.joined(separator: " "),
					     help: e == "needs-you" ? "A session waits for your permission, your answer or your approval. You get one notification for each wait." : "") {
						Check(id: "nt-" + e, label: r.label, on: m.notify(e)) { m.setNotify(r.events, $0) }
					}
					Differs(m, "nt-" + e, r.events.map { ["notifications", "tell", $0] })
					// The minutes go back by themselves: a notice that is off stays off.
					if e == "finished" { Differs(m, "n-after", [["notifications", "after"]], says: "The minutes differ from Garrick's default.") }
				}
				if !own.isEmpty { Note(id: "n-own", text: "The morning summaries are set by your assistant. Ask it to change them.") }
				phone
				SRow("nt-quiet", "Quiet hours", hint: "Notifications wait until morning.", help: "A session that needs you still gets through.") {
					HStack(spacing: 8) {
						Check(id: "n-quiet", label: "Quiet hours", on: m.bool(["notifications", "settings", "quiet", "on"])) { m.setQuiet($0) }
						EntryField(id: "n-from", text: m.str(["notifications", "settings", "quiet", "from"], "22:00"), width: 64, label: "Quiet from", typing: { m.typing = $0 }) { m.setQuietTime("from", $0) }
						Text("to").font(PageMeasure.font(PageMeasure.meta))
						EntryField(id: "n-to", text: m.str(["notifications", "settings", "quiet", "to"], "07:00"), width: 64, label: "Quiet until", typing: { m.typing = $0 }) { m.setQuietTime("to", $0) }
					}
				}
				Differs(m, "quiet", ["on", "from", "to"].map { ["notifications", "quiet", $0] })
				Note(id: "notify", text: m.said["notify"] ?? "", bad: m.bad.contains("notify"))
				if m.value(["notifications", "settings", "morning"]) != nil && own["todo-summary"] == nil {
					More(m, "notify") {
						SRow("n-morning", "Morning summary") {
							Menu1(id: "n-morning", label: "Morning summary", value: m.str(["notifications", "settings", "morning"], "all"),
							      options: [("all", "One for all zones"), ("each", "One for each zone")]) { m.setMorning($0) }
						}
						Differs(m, "n-morning", [["notifications", "morning"]])
					}
				}
			}
		}
	}

	// The one notice that leaves this computer (#966): there once a chat is connected, and while it is on, so that it can always be turned off.
	@ViewBuilder var phone: some View {
		let on = m.bool(["notifications", "settings", "phone"]), paired = m.bool(["notifications", "phone_paired"])
		if m.value(["notifications", "settings", "phone"]) != nil && (paired || on) {
			SRow("nt-phone", "Tell my phone when I am away", hint: !on ? "" : !paired ? "No Telegram chat is connected, so nothing is sent." : !m.notify("needs-you") ? "Nothing is sent while \u{201C}a session needs me\u{201D} is off." : "",
			     help: "Not in use is 5 minutes with no key and no pointer. Several sessions that wait are one message. Quiet hours hold it.", soft: true) {
				Check(id: "nt-phone", label: "Tell my phone when I am away", on: on) { now in
					if now && !m.notify("needs-you") { m.setNotify(["needs-you"], true) }      // it tells of the same wait: the two go on together
					m.setPhone(now)
				}
			}
			// What leaves this computer, and when, is said in the open: no press on the help button is needed to know it.
			Text(PhoneWords.what).font(PageMeasure.font(PageMeasure.meta)).foregroundColor(PageMeasure.soft).fixedSize(horizontal: false, vertical: true)
				.padding(.vertical, 2).accessibilityIdentifier("set-nt-phone-what")
		}
	}
}

// MARK: Older pages

struct MemorySettingsView: View {
	@ObservedObject var m: SettingsModel
	static let pins: [(String, String)] = [("thread", "a live thread links to it"), ("project", "the notes of a live project link to it"),
	                                       ("todo", "an open action links to it"), ("pinned", "you pinned it")]
	static let names = ["Meetings", "Knowledge"]

	func count(_ w: String, _ k: String) -> Int { ((m.part("memory", "counts")[w] as? SetJSON)?[k] as? NSNumber)?.intValue ?? 0 }
	func moves(_ w: String) -> Int { count(w, "to_dormant") + count(w, "to_archive") + count(w, "to_wake") }

	func line(_ w: String) -> String {
		var s = "\(w): \(count(w, "working")) working \u{00B7} \(count(w, "dormant")) dormant"
		if count(w, "archived") > 0 { s += " \u{00B7} \(count(w, "archived")) archived" }
		if (m.part("memory", "counts")[w] as? SetJSON)?["on"] as? Bool == false { return s + " \u{00B7} off" }
		return s + (moves(w) > 0 ? ". \(moves(w)) page\(moves(w) == 1 ? "" : "s") would move." : ". No page would move.")
	}
	var body: some View {
		VStack(alignment: .leading, spacing: 0) {
			SecHead(title: "Older pages", lede: "Old pages leave everyday answers when you approve it. Nothing is deleted.",
			        help: "A working page is used in every answer. A dormant page is used only when a search reaches back. An archived page is used only when you ask for it.")
			if m.value(["memory"]) == nil || m.value(["memory"]) is NSNull {
				Note(id: "memory-none", text: "")
			} else if m.str(["memory", "error"]) != "" {
				Note(id: "memory-error", text: "Garrick cannot read these settings, so they cannot be changed here. Ask your assistant to look at it.", bad: true)
			} else {
				switches
				ready
			}
			tidy
			if m.value(["memory", "settings"]) != nil { More(m, "memory") { more } }
		}
	}

	@ViewBuilder var tidy: some View {
		if m.str(["tidy"]) != "" {          // an older helper sends no such choice and refuses it: no row (#970)
			SRow("m-tidy", "Tidy small things by itself", help: "Garrick fixes what is only untidy and lists each fix in Context under Tidied for you, with Undo. Off, it asks you instead.", strong: true) {
				Check(id: "m-tidy", label: "Tidy small things by itself", on: m.str(["tidy"]) == "auto") { m.setTidy($0) }
			}
			Text(m.str(["tidy"]) == "auto" ? "Each night Garrick may use your assistant for up to 10 pages and up to 3 dollars; the rest waits for the next night."
			     : "With this off, Garrick does not use your assistant for these at night; Context asks you instead.").font(PageMeasure.font(PageMeasure.meta)).foregroundColor(PageMeasure.soft)
				.fixedSize(horizontal: false, vertical: true).accessibilityIdentifier("set-m-tidy-limit")
			Differs(m, "m-tidy", [["tidy"]])
		}
	}

	// One box for both wikis while they agree, and a box for each while they differ: a choice for one alone is never folded into the other (decision 8 of #1072).
	@ViewBuilder var switches: some View {
		if m.part("memory", "settings")["wikis"] != nil {
			let on = MemorySettingsView.names.map { m.bool(["memory", "settings", "wikis", $0], true) }
			if on[0] == on[1] {
				SRow("mem-old", "Let old pages leave everyday answers", strong: true) {
					Check(id: "mem-old", label: "Let old pages leave everyday answers", on: on[0]) { m.setWikis(MemorySettingsView.names, $0) }
				}
				Differs(m, "mem-old", MemorySettingsView.names.map { ["memory", "wikis", $0] })
			} else {
				ForEach(MemorySettingsView.names, id: \.self) { w in
					SRow("mem-wiki-" + w, "Let old pages of \(w) leave everyday answers", strong: true) {
						Check(id: "mem-wiki-" + w, label: "Let old pages of \(w) leave everyday answers", on: m.bool(["memory", "settings", "wikis", w], true)) { m.setWikis([w], $0) }
					}
					Differs(m, "mem-wiki-" + w, [["memory", "wikis", w]])        // under its own row, so the button is read with the box it changes
				}
			}
		}
	}

	// What waits for a yes, as a number, and the one button. A wiki whose pages do not leave has none waiting.
	@ViewBuilder var ready: some View {
		let due = MemorySettingsView.names.filter { moves($0) > 0 && (m.part("memory", "counts")[$0] as? SetJSON)?["on"] as? Bool != false }
		let n = due.map { moves($0) }.reduce(0, +)
		if n > 0 {
			HStack(alignment: .firstTextBaseline, spacing: 12) {
				Text(n == 1 ? "1 page is ready." : "\(n) pages are ready.").font(PageMeasure.font(PageMeasure.meta)).accessibilityIdentifier("set-mem-ready")
				Act(id: "mem-review", title: n == 1 ? "Review it" : "Review them", whole: true) { m.hand(due.count == 1 ? "what would fade in \(due[0])" : "what would fade") }
				Spacer(minLength: 0)
			}.padding(.top, 6).id("row-mem-review")
		}
	}

	@ViewBuilder func wiki(_ w: String) -> some View {
		let kinds = (m.part("memory", "settings")["kinds"] as? SetJSON ?? [:]).filter { ($0.value as? SetJSON)?["wiki"] as? String == w }.keys.sorted()
		VStack(alignment: .leading, spacing: 0) {
			ForEach(kinds, id: \.self) { kind in
				let never = m.value(["memory", "settings", "kinds", kind, "archived"]) is NSNull || m.value(["memory", "settings", "kinds", kind, "archived"]) == nil
				let dormant = m.int(["memory", "settings", "kinds", kind, "dormant"], 6)
				VStack(alignment: .leading, spacing: 0) {
					Text(kind.prefix(1).uppercased() + kind.dropFirst()).font(PageMeasure.font(PageMeasure.meta, .semibold)).padding(.top, 8)
					SRow("mem-\(kind)-dormant", "Dormant after", help: kind == kinds.first ? "The age of a page counts from the date of its meeting, or the date its reading came out. Opening a page does not make it newer." : "", compact: true) {
						HStack(spacing: 8) {
							EntryField(id: "mem-\(kind)-dormant", text: String(dormant), width: 56, label: "\(kind): months to dormant", typing: { m.typing = $0 }) { m.setMonths(kind, "dormant", Int($0.trimmingCharacters(in: .whitespaces)) ?? dormant) }
							Text("months").font(PageMeasure.font(PageMeasure.meta))
						}
					}
					SRow("mem-\(kind)-archived", "Archived after", compact: true) {
						HStack(spacing: 8) {
							EntryField(id: "mem-\(kind)-archived", text: String(never ? dormant : m.int(["memory", "settings", "kinds", kind, "archived"], 12)), width: 56,
							           label: "\(kind): months to archived", disabled: never,
							           typing: { m.typing = $0 }) { m.setMonths(kind, "archived", Int($0.trimmingCharacters(in: .whitespaces)) ?? dormant) }
								.disabled(never)          // SwiftUI sets a control's own state from its environment, after the field's update
							Text("months").font(PageMeasure.font(PageMeasure.meta))
						}
					}
					SRow("mem-\(kind)-never", "Never archive", compact: true) {
						Check(id: "mem-\(kind)-never", label: "\(kind): never archived", on: never) { m.setNever(kind, $0) }
					}
					// The months alone go back: which pages are of this kind is a list of the person's own, and no button here touches it.
					Differs(m, "mem-" + kind, ["dormant", "archived"].map { ["memory", "kinds", kind, $0] })
				}
			}
			// The count line, with the full list the last review wrote after it.
			let full = (m.part("memory", "full_list")[w] as? String) ?? ""
			let countLine = Text(line(w)).font(PageMeasure.font(PageMeasure.meta)).foregroundColor(PageMeasure.soft).fixedSize(horizontal: false, vertical: true)
				.accessibilityIdentifier("set-memory-count-" + w)
			let button = Group { if !full.isEmpty { Act(id: "mem-full-" + w, title: "Full list") { m.openFile(full) } } }
			// The button after the count line on its row, a space between them; under it where the row is too narrow.
			ViewThatFits(in: .horizontal) {
				HStack(spacing: 12) { countLine; button }
				VStack(alignment: .leading, spacing: 6) { countLine; button }
			}.padding(.top, 6)
			Divider().padding(.top, 10).padding(.bottom, 8)
		}
	}

	@ViewBuilder var more: some View {
		ForEach(MemorySettingsView.names, id: \.self) { w in wiki(w) }
		Text("A page stays working, however old, while:").font(PageMeasure.font(PageMeasure.meta)).foregroundColor(PageMeasure.muted)
		ForEach(MemorySettingsView.pins, id: \.0) { p in
			SRow("mem-pin-" + p.0, p.1, help: p.0 == "thread" ? "Pages about a person, an organisation or a topic never become dormant. To pin a page, ask your assistant." : "") {
				Check(id: "mem-pin-" + p.0, label: p.1, on: m.bool(["memory", "settings", "pins", p.0], true)) { m.setPin(p.0, $0) }
			}
			Differs(m, "mem-pin-" + p.0, [["memory", "pins", p.0]])
		}
		SRow("m-wake", "Suggest bringing a page back when new work links to it", help: "Garrick suggests it and waits for your yes. An archived page comes back only when you pin it.") {
			Check(id: "m-wake", label: "Suggest bringing a page back when new work links to it", on: m.bool(["memory", "settings", "wake"], true)) { m.setWake($0) }
		}
		Differs(m, "m-wake", [["memory", "wake"]])
		SRow("m-reach", "A search also reads dormant pages", help: "On, answers also use dormant pages. Off, answers are quicker and stay on recent work.") {
			Check(id: "m-reach", label: "A search also reads dormant pages", on: m.str(["memory", "settings", "reach"], "dormant") != "working") { m.setReach($0) }
		}
		Differs(m, "m-reach", [["memory", "reach"]])
		SRow("m-night", "Tell me in the morning summary when") {
			HStack(spacing: 6) {
				EntryField(id: "m-min", text: String(m.int(["memory", "settings", "nightly", "min"], 10)), width: 52, label: "How many pages are due", typing: { m.typing = $0 }) {
					m.setNightlyMin(Int($0.trimmingCharacters(in: .whitespaces)) ?? m.int(["memory", "settings", "nightly", "min"], 10))
				}
				Text("or more pages are due")
				Check(id: "m-night", label: "Tell me in the morning summary when pages are due", on: m.bool(["memory", "settings", "nightly", "on"], true)) { m.setNightly($0) }
			}
		}
		Differs(m, "m-night", [["memory", "nightly", "on"], ["memory", "nightly", "min"]])
	}
}

// MARK: Walls

struct WallsSettingsView: View {
	@ObservedObject var m: SettingsModel
	static let keep = "Keep zones apart when reading"
	static let limit = "This narrows the gap between zones. It does not close it: a program your assistant runs can still read a file, and a mail or event is judged by the email addresses in it."
	static let noAddress = "Garrick checks by email address. If this service shows none, your assistant will get nothing from it in a project."
	static let cannot = ["parties": "Garrick cannot read your Parties table, so it cannot check mail and calendar results.",
	                     "intake": "A part of Garrick that matches addresses is missing, so it cannot check mail and calendar results. Update Garrick."]
	static let cannotNext = ["warn": " On trial, every result is let through.", "enforce": " Every result from those services is held back until this is repaired."]

	var body: some View {
		let flags = m.part("walls", "flags")
		VStack(alignment: .leading, spacing: 0) {
			SecHead(title: "Walls", lede: "A walled zone keeps its material to itself. Material from an open zone may go anywhere.",
			        help: "Change asks your assistant to make the switch. Your assistant asks you first.")
			ForEach(flags.keys.sorted(), id: \.self) { z in
				let walled = flags[z] as? Bool == true
				Divider()
				SRow("wall-" + z, z, strong: true) {
					HStack(spacing: 8) {
						Text(walled ? "Walled" : "Open").font(PageMeasure.font(PageMeasure.meta, .semibold)).foregroundColor(walled ? PageMeasure.walled : PageMeasure.muted)
							.padding(.horizontal, 10).padding(.vertical, 3).frame(width: 72)      // one width for both words, so the buttons after them are at one x
							.background(Capsule().fill(walled ? Color.green.opacity(0.18) : Color.gray.opacity(0.18))).accessibilityIdentifier("set-wall-state-" + z)
						Act(id: "wall-change-" + z, title: "Change\u{2026}") { m.hand("Make \(z) \(walled ? "open" : "walled")") }
					}
				}
			}
			if m.dict("walls")["pending"] as? Bool == true {
				Note(id: "walls-pending", text: "These flags are read from your Parties and Zones tables until the update to zone walls is accepted.")
			}
			if m.value(["read_guard", "state"]) != nil { guardBlock }
		}
	}

	// The calls (reads, session starts, mail results) the guard gave up on because it was slow, in the last 7 days, when the helper's document counts them (#919). Nothing at 0.
	@ViewBuilder func slowLine(_ st: SetJSON) -> some View {
		if let n = (st["timed_out"] as? NSNumber)?.intValue, n > 0 {
			Text("In the last 7 days Garrick gave up on " + (n == 1 ? "1 check" : String(n) + " checks") + " because it was slow.")
				.font(PageMeasure.font(PageMeasure.meta)).foregroundColor(PageMeasure.muted).fixedSize(horizontal: false, vertical: true).accessibilityIdentifier("set-rg-slow")
		}
	}

	// One switch, and a question only when Garrick needs an answer (#1070). What stops the check from working stays in front of everything else.
	@ViewBuilder var guardBlock: some View {
		let st = m.part("read_guard", "state")
		let mode = st["mode"] as? String ?? "off"
		let fault = st["fault"] as? String ?? ""
		VStack(alignment: .leading, spacing: 0) {
			Divider()
			if m.str(["machine", "role"], "solo") == "roaming" {
				SRow("rg-on", WallsSettingsView.keep, hint: "This is set on the home server.", help: WallsSettingsView.limit, strong: true) { Text("") }
			} else if mode == "warn" {
				SRow("rg-on", WallsSettingsView.keep, hint: "Trying it out: nothing is stopped yet. " + WallsSettingsView.whenOnSays, help: WallsSettingsView.limit, strong: true, soft: true) {
					HStack(spacing: 8) {
						Act(id: "rg-turn-on", title: "Turn on") { m.setGuard("mode", "enforce") }
						Act(id: "rg-turn-off", title: "Turn off") { m.setGuard("mode", "off") }
					}
				}
			} else {
				// With a settings file that does not read, the hook stops no file: the row says nothing it cannot hold, and the note under it says what is so.
				SRow("rg-on", WallsSettingsView.keep, hint: st["unreadable"] as? Bool == true ? "" : mode == "enforce" ? "Your assistant can't open notes or mail from another walled zone." : WallsSettingsView.whenOnSays, help: WallsSettingsView.limit, strong: true) {
					Check(id: "rg-on", label: WallsSettingsView.keep, on: mode == "enforce") { m.setGuard("mode", $0 ? "enforce" : "off") }
				}
			}
			if m.str(["machine", "role"], "solo") != "roaming" {
				faults(st, mode, fault)
				if mode == "enforce" { whenOn(st) }
				if mode == "warn" {
					trial(st)
					slowLine(st).padding(.top, 4)
				}
			}
			Note(id: "guard", text: m.said["guard"] ?? "", bad: m.bad.contains("guard"))
		}
	}

	// What a trial found (#1084). Every word but the times is the helper's (settings_readguard.trial), so one place writes them; a helper that gives none draws nothing.
	@ViewBuilder func trial(_ st: SetJSON) -> some View {
		let t = st["trial"] as? SetJSON ?? [:]
		let lines = t["lines"] as? [String] ?? [], zones = t["zones"] as? [SetJSON] ?? []
		VStack(alignment: .leading, spacing: 4) {
			ForEach(Array(lines.enumerated()), id: \.offset) { i, l in
				Text(verbatim: l).font(PageMeasure.font(PageMeasure.meta)).foregroundColor(t["unread"] as? Bool == true && i == lines.count - 1 ? StInk.critical : PageMeasure.soft)
					.fixedSize(horizontal: false, vertical: true).accessibilityIdentifier("set-rg-trial-\(i)")
			}
			if !zones.isEmpty {
				Fold(m, "rg-trial", "Show", label: "What the trial found") {
					VStack(alignment: .leading, spacing: 8) {
						ForEach(Array(zones.enumerated()), id: \.offset) { z, one in
							VStack(alignment: .leading, spacing: 2) {
								ForEach(Array((one["rows"] as? [SetJSON] ?? []).enumerated()), id: \.offset) { i, r in
									Text(verbatim: row(r)).font(PageMeasure.font(PageMeasure.meta)).foregroundColor(PageMeasure.soft).accessibilityIdentifier("set-rg-trial-row-\(z)-\(i)")
								}
							}
						}
					}
				}
			}
		}.padding(.vertical, lines.isEmpty ? 0 : 4)
	}

	@ViewBuilder func faults(_ st: SetJSON, _ mode: String, _ fault: String) -> some View {
		if fault == "unregistered" {
			HStack(alignment: .firstTextBaseline, spacing: 8) {
				Note(id: "rg-unregistered", text: "You turned this on, but your assistant's settings no longer hold it. Nothing is stopped now.", bad: true)
				Act(id: "rg-again", title: "Turn it on again", small: true, whole: true) { m.setGuard("mode", "enforce") }
			}
		}
		if fault == "version" {
			HStack(alignment: .firstTextBaseline, spacing: 8) {
				Note(id: "rg-version", text: "This check comes from another version of Garrick, so Garrick cannot tell whether it works.", bad: true)
				Act(id: "rg-hooks", title: "Update the hooks", disabled: m.asking, small: true, whole: true) { m.refreshHooks() }
			}
			if let said = m.said["hooks"] { Note(id: "rg-hooks", text: said, bad: m.bad.contains("hooks")) }
		}
		if st["unreadable"] as? Bool == true {
			Note(id: "rg-unreadable", text: "Garrick cannot read your settings file. Until it can, notes and files from another walled zone are not stopped. Mail and calendar results are checked as if this were on. Ask your assistant to look at it.", bad: true)
		}
		if mode != "off", let p = st["problem"] as? String, !p.isEmpty {
			Note(id: "rg-cannot", text: (WallsSettingsView.cannot[p] ?? WallsSettingsView.cannot["parties"]!) + (WallsSettingsView.cannotNext[mode] ?? ""), bad: true)
		}
	}

	static let whenOnSays = "When this is on, your assistant can't open notes or mail from another walled zone."

	@ViewBuilder func whenOn(_ st: SetJSON) -> some View {
		if m.bool(["read_guard", "codex"]) || st["codex_too"] as? Bool == true {
			Note(id: "rg-codex", text: "In Codex, mail and calendar results are not checked. Codex runs the rest only after you trust it in Codex's own settings, and again after each change here.")
		}
		SRow("rg-ask", "Ask me first, so I can allow one", help: "Your assistant asks you before each read across a wall. A yes counts for one session. Off, every such read is stopped.") {
			Check(id: "rg-ask", label: "Ask me first, so I can allow one", on: st["cross"] as? String == "ask") { m.setGuard("cross", $0 ? "ask" : "deny") }
		}
		if !m.bool(["read_guard", "codex"]) { question(st) }
		let stopped = st["stopped"] as? SetJSON ?? [:]
		if !stopped.isEmpty { whatWasStopped(stopped, st) } else { slowLine(st).padding(.top, 4) }
		if !m.bool(["read_guard", "codex"]) { answers(st) }
	}

	// One question at a time. Until the answer, the page says that the service is not checked.
	@ViewBuilder func question(_ st: SetJSON) -> some View {
		let waiting = st["waiting"] as? [SetJSON] ?? []
		if let first = waiting.first, let name = first["name"] as? String {
			VStack(alignment: .leading, spacing: 6) {
				if first["short"] as? Bool == true {
					Text(verbatim: "\(name) is not checked.").bold().fixedSize(horizontal: false, vertical: true).accessibilityIdentifier("set-rg-question")
				} else if first["known"] as? Bool == true {
					Text(verbatim: "\(name) holds messages, and it is not checked yet.").bold().fixedSize(horizontal: false, vertical: true).accessibilityIdentifier("set-rg-question")
				} else {
					Text(verbatim: "Does \(name) hold your mail, calendar or messages?").bold().fixedSize(horizontal: false, vertical: true).accessibilityIdentifier("set-rg-question")
					Text(verbatim: "Until you answer, \(name) is not checked.").font(PageMeasure.font(PageMeasure.meta)).foregroundColor(PageMeasure.soft).accessibilityIdentifier("set-rg-unchecked")
				}
				if first["short"] as? Bool == true {        // an answer would take in other services: only services like it are left, since they come last
					Text(verbatim: "Garrick can't ask about a service with this name. Give the connection another name in your assistant, with three or more letters and numbers, and Garrick asks again.")
						.font(PageMeasure.font(PageMeasure.meta)).foregroundColor(PageMeasure.soft).fixedSize(horizontal: false, vertical: true).accessibilityIdentifier("set-rg-short")
				} else {
					Text(WallsSettingsView.noAddress).font(PageMeasure.font(PageMeasure.meta)).foregroundColor(PageMeasure.soft).fixedSize(horizontal: false, vertical: true).accessibilityIdentifier("set-rg-no-address")
					HStack(spacing: 8) {
						Act(id: "rg-yes", title: first["known"] as? Bool == true ? "Check it" : "Yes") { m.answerService(name, "check") }
						Act(id: "rg-no", title: first["known"] as? Bool == true ? "Do not check it" : "No") { m.answerService(name, "leave") }
					}
				}
				if waiting.count > 1 {
					Text(verbatim: "Also not checked yet: " + waiting.dropFirst().compactMap { $0["name"] as? String }.joined(separator: ", ") + ".")
						.font(PageMeasure.font(PageMeasure.meta)).foregroundColor(PageMeasure.soft).fixedSize(horizontal: false, vertical: true).accessibilityIdentifier("set-rg-more")
				}
			}.padding(10).overlay(RoundedRectangle(cornerRadius: 8).stroke(Color.gray.opacity(0.4))).padding(.vertical, 6)
			.accessibilityElement(children: .contain)
		}
	}

	// What was stopped: files and messages, never a search over several zones, and never the name of what sits behind the wall.
	static func count(_ s: SetJSON) -> String {
		func n(_ k: String) -> Int { (s[k] as? NSNumber)?.intValue ?? 0 }
		var parts: [String] = []
		if n("files") > 0 { parts.append(n("files") == 1 ? "1 file" : "\(n("files")) files") }
		if n("messages") > 0 { parts.append(n("messages") == 1 ? "1 mail or calendar result" : "\(n("messages")) mail or calendar results") }
		let asked = n("asked") > 0 ? " Garrick asked you first \(n("asked") == 1 ? "once" : "\(n("asked")) times")." : ""
		return (parts.isEmpty ? "Nothing was stopped in the last 7 days." : "Stopped in the last 7 days: " + parts.joined(separator: " and ") + ".") + asked
	}

	@ViewBuilder func whatWasStopped(_ s: SetJSON, _ st: SetJSON) -> some View {
		let rows = s["rows"] as? [SetJSON] ?? []
		VStack(alignment: .leading, spacing: 4) {
			Text(WallsSettingsView.count(s)).font(PageMeasure.font(PageMeasure.meta)).fixedSize(horizontal: false, vertical: true).accessibilityIdentifier("set-rg-stopped")
			slowLine(st)
			if !rows.isEmpty {
				Fold(m, "rg-list", "What was stopped") {
					VStack(alignment: .leading, spacing: 2) {
						ForEach(Array(rows.enumerated()), id: \.offset) { i, r in
							Text(verbatim: row(r)).font(PageMeasure.font(PageMeasure.meta)).foregroundColor(PageMeasure.soft).accessibilityIdentifier("set-rg-row-\(i)")
						}
					}
				}
			}
		}.padding(.vertical, 4)
	}

	func row(_ r: SetJSON) -> String {
		let parse = DateFormatter(), show = DateFormatter()
		parse.locale = Locale(identifier: "en_US_POSIX"); parse.dateFormat = "yyyy-MM-dd'T'HH:mm:ss"
		show.locale = Locale(identifier: "en_US_POSIX"); show.dateFormat = "dd MMM HH:mm"
		let when = (r["when"] as? String).flatMap { parse.date(from: String($0.prefix(19))) }.map { show.string(from: $0) } ?? ""
		let zone = r["zone"] as? String ?? ""
		return when + ", " + (r["what"] as? String ?? "") + (zone.isEmpty ? "" : ", in a session in \(zone)")
	}

	// Where an answer is changed: the services the assistant used that Garrick checks or not.
	@ViewBuilder func answers(_ st: SetJSON) -> some View {
		let list = st["answered"] as? [SetJSON] ?? []
		if !list.isEmpty {
			Fold(m, "rg-answers", "Which services are checked") {
				VStack(alignment: .leading, spacing: 0) {
					ForEach(Array(list.enumerated()), id: \.offset) { _, s in
						let name = s["name"] as? String ?? "", checked = s["checked"] as? Bool == true
						SRow("svc-" + name, name.isEmpty || name == "Every connected service" ? "Every service" : name, hint: checked ? "Checked by email address." : "Not checked, as you chose.") {
							Act(id: "svc-change-" + name, title: checked ? "Do not check it" : "Check it", small: true) { m.answerService(name, checked ? "leave" : "check") }
						}
					}
					Text(WallsSettingsView.noAddress).font(PageMeasure.font(PageMeasure.meta)).foregroundColor(PageMeasure.muted).fixedSize(horizontal: false, vertical: true).padding(.top, 4)
				}
			}
		}
	}
}

// MARK: Remote access

// One switch on a connection's card (decision 13 of #1072): its title, a sentence of what it gives away in the open, and the whole of it behind the "?". A tick is no yes
// yet: the whole warning stands under it with *Turn on* and *Cancel*, and only that button sends the request, which says the warning was read.
struct PowerRow: View {
	@ObservedObject var m: SettingsModel
	let grant: String, key: String, title: String, says: String, full: String
	let on: Bool
	let cannot: String
	@State private var open = false
	var ident: String { key == RemoteSettingsView.sessionsKey ? "remote-sessions-" + grant : "remote-switch-" + grant + "-" + key }

	func send(_ value: Bool) {
		var out: SetJSON = key == RemoteSettingsView.sessionsKey ? ["grant": grant, "on": value] : ["grant": grant, "name": key, "on": value]
		if value { out["acknowledged"] = true }
		m.remote(key == RemoteSettingsView.sessionsKey ? "sessions" : "switch", out)
	}

	var body: some View {
		let shut = !on && !cannot.isEmpty
		let asks = !on && m.powerPending?.grant == grant && m.powerPending?.key == key
		VStack(alignment: .leading, spacing: 4) {
			HStack(alignment: .top, spacing: 8) {
				Check(id: ident, label: title, on: on, disabled: shut, greyed: shut) { value in
					if value { m.powerPending = asks ? nil : (grant, key) } else { m.powerPending = nil; send(false) }
				}
				VStack(alignment: .leading, spacing: 2) {
					Text(verbatim: title).font(PageMeasure.font(PageMeasure.meta)).fixedSize(horizontal: false, vertical: true).accessibilityHidden(true)
					Text(verbatim: shut ? cannot : says).font(PageMeasure.font(PageMeasure.meta)).foregroundColor(PageMeasure.soft).fixedSize(horizontal: false, vertical: true)
						.accessibilityIdentifier("set-" + ident + "-says")
					if open && !asks && !shut { whole(full).accessibilityIdentifier("set-" + ident + "-full") }
					if asks {
						VStack(alignment: .leading, spacing: 6) {
							let blank = full.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
							if blank { Text(RemoteSettingsView.unread).font(PageMeasure.font(PageMeasure.meta)).foregroundColor(StInk.critical).fixedSize(horizontal: false, vertical: true).accessibilityIdentifier("set-" + ident + "-unread") }
							else { whole(full).accessibilityIdentifier("set-" + ident + "-warning") }
							HStack(spacing: 8) {
								if !blank { Act(id: ident + "-yes", title: "Turn on") { m.powerPending = nil; send(true) } }
								Act(id: ident + "-no", title: "Cancel") { m.powerPending = nil }
							}
						}.padding(8).overlay(RoundedRectangle(cornerRadius: 8).stroke(Color.gray.opacity(0.4)))
					}
				}.frame(maxWidth: .infinity, alignment: .leading)
				if !shut && full != says { SetHelp(id: ident, open: $open) }
			}
		}.padding(.top, 8)
	}

	func whole(_ text: String) -> some View {
		// Its paragraphs stand closer to each other than two switches do: the empty line between them is a low one.
		var words = AttributedString()          // plain: a String put in it is not read as Markdown
		for (i, part) in text.components(separatedBy: "\n\n").enumerated() {
			if i > 0 {
				var low = AttributedString("\n")
				low.font = .system(size: 6)
				words += AttributedString("\n") + low
			}
			words += AttributedString(part)
		}
		return Text(words).font(PageMeasure.font(PageMeasure.meta)).foregroundColor(PageMeasure.soft).fixedSize(horizontal: false, vertical: true)
	}
}

struct RemoteSettingsView: View {
	@ObservedObject var m: SettingsModel
	static let states = ["off": "Off", "on": "On", "paused": "Paused"]
	static let groupGap: CGFloat = PageMeasure.groupGap     // between the section's groups: the gap above a sub-heading in the other sections (#856)
	@State private var copied = ""                           // the address the last Copy put on the clipboard
	@State private var revoking = ""                         // the id of the connection whose Revoke waits for its yes; never with `m.ending`, the one whose End its sessions does (#1083)
	var body: some View {
		let v = m.dict("remote")
		VStack(alignment: .leading, spacing: 0) {
			SecHead(title: "Remote access", lede: "Lets an assistant on your phone work with this workspace, when you allow it.",
			        help: "Nothing is served until you turn this on. Anything an assistant reads leaves this computer, and you set what each one may reach.")
			if v["installed"] as? Bool != true {
				SRow("remote-missing", "Remote access", hint: "Not installed. Your assistant can add it.", tall: true) {
					VStack(alignment: .leading, spacing: 6) {       // the pill above the button, as the page has it: the button's words are never cut
						Text("Not installed").font(PageMeasure.font(PageMeasure.meta)).padding(.horizontal, 8).padding(.vertical, 2).background(Capsule().fill(Color.gray.opacity(0.2)))
							.accessibilityIdentifier("set-remote-state")
						Act(id: "remote-add", title: "Ask my assistant to add it", whole: true) {
							m.hand("copy the folder extras/remote of my Garrick download to System/remote in this workspace, leave out its tests folder, and tell me when it is done")
						}
					}
				}
			} else if let refusal = v["refusal"] as? String, !refusal.isEmpty {
				let state = v["status"] as? String ?? ""
				SRow("remote-refused", "Remote access", hint: state == "on" || state == "paused" ? "Remote access is still on. Turn it off: a laptop copy cannot serve it." : SettingsModel.plain(refusal)) {
					Text("Cannot be turned on").font(PageMeasure.font(PageMeasure.meta)).padding(.horizontal, 8).padding(.vertical, 2).background(Capsule().fill(Color.gray.opacity(0.2)))
						.accessibilityIdentifier("set-remote-state")
				}
				if state == "on" || state == "paused" { Act(id: "remote-off", title: "Turn off") { m.remote("off") } }
			} else { installed(v) }
			Note(id: "remote", text: m.said["remote"] ?? "", bad: m.bad.contains("remote"))
		}.onReceive(m.$doc) { doc in if !m.ending.isEmpty && !stillOpen(doc, m.ending) { m.ending = "" } }
		.onDisappear { m.ending = "" }
	}

	@ViewBuilder func installed(_ v: SetJSON) -> some View {
		let state = v["status"] as? String ?? "off"
		let addr = v["address"] as? SetJSON ?? [:]
		let own = addr["adapter"] as? String == "own"
		// The pill level with the row's name (#856): a tall row puts the control on the first line.
		SRow("remote-pill", "Remote access", tall: true) {
			Text(RemoteSettingsView.states[state] ?? state).font(PageMeasure.font(PageMeasure.meta, .semibold)).padding(.horizontal, 8).padding(.vertical, 2)
				.background(Capsule().fill(state == "on" ? Color.green.opacity(0.2) : Color.gray.opacity(0.2))).accessibilityIdentifier("set-remote-state")
				.accessibilityValue(state)
				.frame(height: PageMeasure.line, alignment: .leading)       // centred on the first line, as the name is
		}
		if state == "paused" { Note(id: "remote-paused", text: "Nothing gets in until you choose Resume.", soft: true) }
		if state == "off" {
			// An address of one's own is what Turn on uses, so it stands beside it.
			let mine = m.remoteUrl ?? (addr["adapter"] as? String == "own" ? addr["url"] as? String ?? "" : "")
			if (m.adapter ?? (own ? "own" : "relay")) == "own" && !mine.isEmpty {
				Text(verbatim: "Your assistant will use your address: " + mine).font(PageMeasure.font(PageMeasure.meta)).fixedSize(horizontal: false, vertical: true)
					.padding(.top, 6).accessibilityIdentifier("set-remote-own-address")
			}
			Act(id: "remote-enable", title: "Turn on") { enable(v) }.padding(.top, 6)
		} else {
			// The address with its sign-ins, the one next step, the buttons with the code, and the connections are groups, each a group's gap from the next (#856).
			VStack(alignment: .leading, spacing: 4) {
				address(addr)
				if state == "on" { requests(v) }
			}.padding(.top, RemoteSettingsView.groupGap - 6)
			if state == "on" { next(v) }
			VStack(alignment: .leading, spacing: 4) {
				HStack(spacing: 8) {
					if state == "paused" { Act(id: "remote-resume", title: "Resume") { m.remote("resume") } }
					if state == "on" { Act(id: "remote-pair", title: "Show a code") { pair(v) } }
					Act(id: "remote-off", title: "Turn off") { m.remote("off") }
				}
				if !m.code.isEmpty {
					Text("Your code: \(m.code)  It works once, for five minutes.").accessibilityIdentifier("set-remote-code")
				}
				if (v["pairing"] as? SetJSON)?["waiting"] as? Bool == true { Note(id: "remote-waiting", text: "A code is waiting.") }
				if (v["pairing"] as? SetJSON)?["locked"] as? Bool == true {
					Note(id: "remote-locked", text: "Many wrong codes were tried. A sign-in with no code made for it takes none for a while. Show a code still works.", bad: true)
				}
			}.padding(.top, RemoteSettingsView.groupGap)
		}
		if !(v["grants"] as? [SetJSON] ?? []).isEmpty { VStack(alignment: .leading, spacing: 8) { grants(v) }.padding(.top, RemoteSettingsView.groupGap) }
		let way = m.adapter ?? (own ? "own" : "relay")
		if state == "off" || state == "on" {
			More(m, "remote", own: way == "own" ? ["Through an address I already have"] : []) {
				if state == "off" {
					SRow("remote-adapter", "How will your assistant reach this Mac?") {
						Menu1(id: "remote-adapter", label: "How will your assistant reach this Mac?", value: way,
						      options: [("relay", "Through a relay"), ("own", "Through an address I already have")]) { m.adapter = $0 }
					}
					if way == "own" {
						SRow("remote-url", "Your address") {
							EntryField(id: "remote-url", text: m.remoteUrl ?? (own ? (addr["url"] as? String ?? "") : ""), placeholder: "https://mcp.your-name.example", width: nil,
							           label: "Your address", typing: { m.typing = $0 }) { m.remoteUrl = $0 }
						}
					}
				}
				if way == "own" {
					Note(id: "remote-port", text: "Your address must lead to the service on this computer. Your assistant can say how to set that up.")
					Act(id: "remote-port-ask", title: "Ask my assistant", small: true) { m.hand("tell me how my own address must reach the remote access service on this computer") }
				}
				if state == "on" {
					SRow("remote-recheck", "Check the address again", hint: "Use it after you change the address, or when your assistant cannot reach this Mac.") { Act(id: "remote-recheck", title: "Check now") { enable(v) } }
				}
			}
		}
	}

	// What an extra from before 0.116.0 says to choose, in the buttons this page has.
	static func repair(_ note: String) -> String {
		SettingsModel.plain(note).replacingOccurrences(of: "choose Pause and Resume", with: "choose Turn off, then Turn on").replacingOccurrences(of: "Choose Pause, then Resume", with: "Choose Turn off, then Turn on")
	}

	static let todo = ["software": "The service software is not installed yet.", "address": "Your address is not set.", "service": "The service does not run yet.",
	                   "assistant": "Give your assistant the address. When its sign-in page opens, choose Show a code here."]

	// The one next step: the first that is not done. A step that is done and has something wrong says it too, with the button that repairs it.
	@ViewBuilder func next(_ v: SetJSON) -> some View {
		let list = v["steps"] as? [SetJSON] ?? []
		let first = list.first { $0["done"] as? Bool != true }?["key"] as? String
		VStack(alignment: .leading, spacing: 6) {
			ForEach(Array(list.enumerated()), id: \.offset) { _, s in
				let key = s["key"] as? String ?? "", done = s["done"] as? Bool == true
				let note = RemoteSettingsView.repair(s["note"] as? String ?? "")
				if key == first || done && !note.isEmpty {
					HStack(alignment: .firstTextBaseline, spacing: 8) {
						VStack(alignment: .leading, spacing: 1) {
							if !done && !(key == "assistant" && !(v["requests"] as? [SetJSON] ?? []).isEmpty) {      // a sign-in that waits says what to do itself
								Text((first == key ? "Next: " : "") + (RemoteSettingsView.todo[key] ?? s["text"] as? String ?? "")).font(PageMeasure.font(PageMeasure.meta)).fixedSize(horizontal: false, vertical: true)
									.accessibilityIdentifier("set-remote-step-" + key)
							}
							if !note.isEmpty {
								Text(note).font(PageMeasure.font(PageMeasure.meta)).foregroundColor(done || key == "service" ? StInk.critical : PageMeasure.soft).fixedSize(horizontal: false, vertical: true)
									.accessibilityIdentifier("set-remote-step-note-" + key)
							}
						}
						if key == "service" && note.lowercased().contains("turn") {
							Act(id: "remote-again", title: "Turn off, then on", small: true, whole: true) { m.remote("off"); enable(v) }      // the second waits for the first, and does not go when it is refused
						} else if ["software", "address"].contains(key) && !(key == "software" && note.hasPrefix("Setting up")) {
							Act(id: "remote-try", title: "Try again", small: true, whole: true) { enable(v) }
						}
						Spacer(minLength: 0)
					}
				}
			}
		}.padding(.top, 8).accessibilityElement(children: .contain).accessibilityIdentifier("set-remote-steps")
	}

	// The address to give the assistant, whole and alone in its element, so that a selection or Copy holds nothing else (#896). The extra makes it
	// (address.py); an extra from before gives none, and then the plain address is shown with no Copy, because it is not the one to enter.
	@ViewBuilder func address(_ addr: SetJSON) -> some View {
		if let whole = addr["connector"] as? String, !whole.isEmpty {
			Text("Give your assistant this address:").font(PageMeasure.font(PageMeasure.meta)).foregroundColor(PageMeasure.muted).accessibilityIdentifier("set-remote-address-label")
			HStack(alignment: .firstTextBaseline, spacing: 8) {
				Text(verbatim: whole).bold().textSelection(.enabled).fixedSize(horizontal: false, vertical: true).accessibilityIdentifier("set-remote-address")
				Act(id: "remote-copy", title: copied == whole ? "Copied" : "Copy", small: true, whole: true) { copyAddress(whole) }
			}
		} else if let url = addr["url"] as? String, !url.isEmpty {
			Text(verbatim: "Your address: " + url).bold().accessibilityIdentifier("set-remote-address")
		}
	}

	// Exactly the string given goes on the clipboard. Under --drive it goes on a pasteboard of the scratch app's own, never the person's, and
	// what that one then holds is what a case reads.
	func copyAddress(_ text: String) { if m.copyOut(text) { copied = text } }

	// What the request carries is what the menu shows: the choice the person made, else the one saved. An address left as it was is the saved one.
	func enable(_ v: SetJSON) {
	let addr = v["address"] as? SetJSON ?? [:]
	let saved = addr["adapter"] as? String == "own"
	let way = m.adapter ?? (saved ? "own" : "relay")
	var extra: SetJSON = ["adapter": way]
	if way == "own" { extra["address"] = (m.remoteUrl ?? (saved ? addr["url"] as? String ?? "" : "")).trimmingCharacters(in: .whitespaces) }
	m.remote("enable", extra)
	}

	func pair(_ v: SetJSON) {
		var extra: SetJSON = [:]
		let list = v["requests"] as? [SetJSON] ?? []
		if !m.remotePick.isEmpty, list.contains(where: { ($0["id"] as? String) == m.remotePick }) { extra["request"] = m.remotePick }
		else if list.count == 1, let id = list.first?["id"] as? String { extra["request"] = id }
		m.remote("pair", extra)
	}

	@ViewBuilder func requests(_ v: SetJSON) -> some View {
		if let list = v["requests"] as? [SetJSON] {
			if !list.isEmpty {
				Note(id: "remote-requests", text: (list.count > 1 ? "Pick the sign-in you started, then choose Show a code." : "Choose Show a code for this sign-in.") + " The sign-in number must match the one on the sign-in page. This list is as of the last refresh.")
				ForEach(Array(list.enumerated()), id: \.offset) { _, r in
					let id = r["id"] as? String ?? ""
					HStack(spacing: 8) {
						if list.count > 1 {
							Radio(id: "remote-request-" + id, title: "", on: m.remotePick == id) { m.remotePick = id }.frame(width: 24)
						}
						Text(r["name"] as? String ?? "").bold()
						Text("Sign-in \(id). Started \(r["started"] as? String ?? "").").font(PageMeasure.font(PageMeasure.meta)).foregroundColor(PageMeasure.muted)
					}
				}
			}
		}
	}

	@ViewBuilder func grants(_ v: SetJSON) -> some View {
		let list = v["grants"] as? [SetJSON] ?? []
		if !list.isEmpty {
			// Said once, above the cards, and again in the question of Revoke.
			Text(verbatim: RemoteSettingsView.shared).font(PageMeasure.font(PageMeasure.meta)).foregroundColor(PageMeasure.muted).fixedSize(horizontal: false, vertical: true)
				.accessibilityIdentifier("set-remote-shared")
			// A card is its connection's, never its place's: a name half typed stays with the connection it is for when the list changes.
			ForEach(list.map { GrantCard(id: $0["id"] as? String ?? "", grant: $0) }) { card in
				let g = card.grant, id = card.id
				let classes = g["classes"] as? [String] ?? []
				VStack(alignment: .leading, spacing: 4) {
					// Every word here is the owner's, the client's or the store's: drawn as it is, never read as Markdown, so none can be a link (#897).
					HStack(alignment: .firstTextBaseline, spacing: 8) {
						Text(verbatim: title(g)).bold().fixedSize(horizontal: false, vertical: true).accessibilityIdentifier("set-remote-name-shown-" + id)
						if title(g) != client(g) {
							Text(verbatim: client(g)).font(PageMeasure.font(PageMeasure.meta)).foregroundColor(PageMeasure.muted).fixedSize(horizontal: false, vertical: true)
								.accessibilityIdentifier("set-remote-client-" + id)
						}
						Spacer()
						Act(id: "remote-revoke-" + id, title: "Revoke") { revoking = id; m.ending = "" }
					}
					if revoking == id { revokeAsk(g, id) }
					Text(verbatim: grantLine(g, classes)).font(PageMeasure.font(PageMeasure.meta)).foregroundColor(PageMeasure.muted).fixedSize(horizontal: false, vertical: true)
						.accessibilityIdentifier("set-remote-facts-" + id)
					if g["zones"] != nil {
						let on = zoneRows(g).filter { $0["read"] as? Bool == true || $0["write"] as? Bool == true }.compactMap { $0["zone"] as? String }
						if !on.isEmpty {
							Text(verbatim: "Reaches " + (on.count == 1 ? on[0] : on.dropLast().joined(separator: ", ") + " and " + on.last!) + ".").font(PageMeasure.font(PageMeasure.meta))
								.fixedSize(horizontal: false, vertical: true).accessibilityIdentifier("set-remote-reaches-" + id)
						}
					}
					if let label = g["label"] as? String {       // an extra from before keeps no name: no field for one
						HStack(spacing: 8) {
							Text("Your name for it").font(PageMeasure.font(PageMeasure.meta))
							EntryField(id: "remote-name-" + id, text: label, placeholder: "For example: personal account", width: 260, label: "Your name for this connection",
							           typing: { m.typing = $0 }) { m.remote("rename", ["grant": id, "name": $0]) }
						}
					}
					if let zones = g["zones"] as? [SetJSON], !zones.contains(where: { $0["read"] as? Bool == true || $0["write"] as? Bool == true }) {
						// The one thing to do after a sign-in: in the normal ink, not a hint's grey, with the button that opens the zones.
						HStack(alignment: .firstTextBaseline, spacing: 8) {
							Text("It reaches no zone yet.").font(PageMeasure.font(PageMeasure.meta)).fixedSize(horizontal: false, vertical: true).accessibilityIdentifier("set-note-remote-nozone-" + id)
							if !m.folds.contains("reach-" + id) { Act(id: "remote-zones-" + id, title: "Choose its zones", small: true, whole: true) { m.folds.insert("reach-" + id) } }
						}.padding(.vertical, 2)
					}
					sessions(g, id)
					switches(g, id)
					writes(g)
					Fold(m, "reach-" + id, "What it may reach") { reach(g, classes) }
				}.padding(8).overlay(RoundedRectangle(cornerRadius: 8).stroke(Color.gray.opacity(0.3)))
				.accessibilityElement(children: .contain).accessibilityIdentifier("set-remote-grant-" + id)
			}
		}
	}

	struct GrantCard: Identifiable { let id: String; let grant: SetJSON }

	static let shared = "A connection is one sign-in. Every device that uses this sign-in shares it."

	// The client's own name, and the name a card is read by: the owner's where there is one.
	func client(_ g: SetJSON) -> String { g["name"] as? String ?? "" }
	func title(_ g: SetJSON) -> String {
		let label: String = g["label"] as? String ?? ""
		return label.isEmpty ? client(g) : label
	}

	// Revoke asks first, with the name and the short id, because two connections may carry one name. The yes sends the id of the card it stands in.
	@ViewBuilder func revokeAsk(_ g: SetJSON, _ id: String) -> some View {
		let short: String = g["short"] as? String ?? ""
		let which: String = title(g) + (title(g) == client(g) ? "" : " (" + client(g) + ")") + (short.isEmpty ? "" : ", connection " + short)
		VStack(alignment: .leading, spacing: 4) {
			Text(verbatim: "Revoke " + which + "? " + RemoteSettingsView.shared + " None of them can use it after this.").font(PageMeasure.font(PageMeasure.meta))
				.fixedSize(horizontal: false, vertical: true).accessibilityIdentifier("set-remote-revoke-ask")
			HStack(spacing: 8) {
				Act(id: "remote-revoke-yes", title: "Revoke this connection") { revoking = ""; m.remote("revoke", ["grant": id]) }
				Act(id: "remote-revoke-no", title: "Cancel") { revoking = "" }
			}
		}.padding(.vertical, 4)
	}

	// *End its sessions* asks first, as Revoke does and on the same card, so one of the two questions is open at a time (#1083). The number is the document's, so it
	// follows a session that ends or starts while the question is open (the model asks for the document again meanwhile); at none the question is closed (`body`). The yes sends the id of the card it stands in.
	@ViewBuilder func endAsk(_ g: SetJSON, _ id: String, _ open: Int) -> some View {
		VStack(alignment: .leading, spacing: 4) {
			Text(verbatim: "End the " + (open == 1 ? "1 session" : String(open) + " sessions") + " of " + title(g) + "? Work " + (open == 1 ? "it is" : "they are") + " doing now stops.")
				.font(PageMeasure.font(PageMeasure.meta)).fixedSize(horizontal: false, vertical: true).accessibilityIdentifier("set-remote-end-ask")
			HStack(spacing: 8) {
				Act(id: "remote-end-yes", title: "End its sessions") { m.ending = ""; m.remote("sessions-end", ["grant": id]) }
				Act(id: "remote-end-no", title: "Cancel") { m.ending = "" }
			}
		}.padding(.vertical, 4).padding(.leading, 24)
	}

	// Whether the connection asked about still has a session open.
	func stillOpen(_ doc: SetJSON, _ id: String) -> Bool {
		let g = ((doc["remote"] as? SetJSON)?["grants"] as? [SetJSON] ?? []).first { $0["id"] as? String == id }
		return (((g?["sessions"] as? SetJSON)?["open"] as? NSNumber)?.intValue ?? 0) > 0
	}

	// What Garrick knows and nothing more: a connection from before has no time, no place and no id here, so the line leaves them out.
	func grantLine(_ g: SetJSON, _ classes: [String]) -> String {
		let reader: Bool = (g["kind"] as? String) == "reader"
		var what: String = "Can read"
		if reader { what = "Reads in every zone you give it, and never writes" }
		else if classes.contains("write") { what = "Can read and write" }
		func first(_ a: String, _ b: String) -> String { let v: String = g[a] as? String ?? ""; return v.isEmpty ? (g[b] as? String ?? "") : v }
		let made: String = first("connected_at", "created")
		let used: String = first("used_at", "last_used")
		let tail: String = used.isEmpty ? ", not used yet" : ", last used " + used
		let place: String = g["returns"] as? String ?? ""
		let short: String = g["short"] as? String ?? ""
		let signed: String = place == "this computer" ? "an app on a computer" : place
		return what + ". Connected " + made + tail + "." + (place.isEmpty ? "" : " Signed in from " + signed + ".") + (short.isEmpty ? "" : " Connection " + short + ".")
	}

	static let unread = "Garrick cannot read what this gives away, so it cannot be turned on. Update Garrick."

	static let sessionsKey = "sessions"
	static let sessionsTitle = "Open a Claude Code session that you continue in the Claude app"
	static let sessionsSays = "It can start one without asking you. A session can change files and run programs on this Mac, also outside its zone."
	static let sessionsWarning = "A session can change files and run programs on this Mac, also outside its zone. The assistant can start one without you: Garrick cannot check that you said yes. What your Claude Code settings allow runs without asking."
	static let sessionsHint = "Turning this off ends no session that is open."

	// May this connection start a Claude Code session here (#952)? The helper says why it cannot be turned on; one that is on can always be turned off.
	@ViewBuilder func sessions(_ g: SetJSON, _ id: String) -> some View {
		if let s = g["sessions"] as? SetJSON {       // an extra from before has no such switch: no row for one
			let open: Int = (s["open"] as? NSNumber)?.intValue ?? 0
			PowerRow(m: m, grant: id, key: RemoteSettingsView.sessionsKey, title: RemoteSettingsView.sessionsTitle, says: RemoteSettingsView.sessionsSays,
			         full: RemoteSettingsView.sessionsWarning + "\n\n" + RemoteSettingsView.sessionsHint, on: s["on"] as? Bool == true, cannot: s["cannot"] as? String ?? "")
			if open > 0 {
				HStack(alignment: .firstTextBaseline, spacing: 8) {
					Text(verbatim: open == 1 ? "1 session is open." : String(open) + " sessions are open.").font(PageMeasure.font(PageMeasure.meta))
						.accessibilityIdentifier("set-remote-sessions-open-" + id)
					if m.ending != id { Act(id: "remote-sessions-end-" + id, title: "End its sessions", small: true, whole: true) { revoking = ""; m.ending = id } }
				}.padding(.leading, 24)
				if m.ending == id { endAsk(g, id, open) }
			}
		}
	}

	// What else the owner lets this connection do: a row for each switch the extra lists (switches.py). No list, no part. An extra from before 0.116.0 has no short
	// sentence for one: its whole text stands in the open then, so that nothing it gives away goes unsaid.
	@ViewBuilder func switches(_ g: SetJSON, _ id: String) -> some View {
		ForEach(Array((g["switches"] as? [SetJSON] ?? []).enumerated()), id: \.offset) { _, w in
			let detail: String = w["detail"] as? String ?? ""
			PowerRow(m: m, grant: id, key: w["key"] as? String ?? "", title: w["title"] as? String ?? "", says: w["says"] as? String ?? detail, full: detail,
			         on: w["on"] as? Bool == true, cannot: w["cannot"] as? String ?? "")
		}
	}

	@ViewBuilder func writes(_ g: SetJSON) -> some View {
		if let rows = g["writes"] as? [SetJSON] {
			if !rows.isEmpty {
				Fold(m, "writes-" + (g["id"] as? String ?? ""), "Its last changes") {
					VStack(alignment: .leading, spacing: 2) {
						ForEach(Array(rows.enumerated()), id: \.offset) { _, w in
							Text("\(w["when"] as? String ?? ""): \(w["verb"] as? String ?? "") in \(w["zone"] as? String ?? ""). \(w["state"] as? String ?? "")").font(PageMeasure.font(PageMeasure.meta))
						}
					}
				}
			}
		}
	}

	@ViewBuilder func reach(_ g: SetJSON, _ classes: [String]) -> some View {
		let id = g["id"] as? String ?? ""
		VStack(alignment: .leading, spacing: 4) {
			let only: Bool = (g["kind"] as? String) == "reader"
			// An extra from before 0.110.0 sends `reach` alone, and there an open zone is always in reach: its rows and its words stay as they were.
			let entries: Bool = g["zones"] != nil
			Text((only ? "" : "Use a separate chat for each zone. Each chat works in one " + (entries ? "" : "walled ") + "zone at a time. ")
				+ (entries ? "A zone is off until you turn it on here, open or walled." : "Walled zones are off by default.") + " Read and Write are separate permissions. If Garrick no longer recognises a zone after an update, a new folder or a change of disk, the zone stays off until you turn it on here again.")
				.font(PageMeasure.font(PageMeasure.meta)).foregroundColor(PageMeasure.muted).fixedSize(horizontal: false, vertical: true)
				.accessibilityIdentifier("set-remote-reach-advice-\(id)")
			ForEach(Array(zoneRows(g).enumerated()), id: \.offset) { _, z in
				let zone = z["zone"] as? String ?? ""
				let walled = z["walled"] as? Bool == true
				let read = z["read"] as? Bool == true, write = z["write"] as? Bool == true
				if !walled && !entries {
					HStack(spacing: 8) { Text(zone).bold(); Text("Open").font(PageMeasure.font(PageMeasure.meta)); Text("Always in reach: reads" + (classes.contains("write") ? " and writes" : "")).font(PageMeasure.font(PageMeasure.meta)).foregroundColor(PageMeasure.muted) }
				} else {
					// Columns: every part but the name and the last has a width of its own, and those two share what is left up to their most, whatever they say, so the boxes of all rows stand under each other.
					// A long name or reason goes on in a second line.
					let since: String = z["since"] as? String ?? "", why: String = z["why"] as? String ?? ""
					HStack(alignment: .top, spacing: 8) {
						Text(verbatim: zone).bold().fixedSize(horizontal: false, vertical: true).frame(minWidth: 80, maxWidth: 180, alignment: .leading)
							.accessibilityIdentifier("set-remote-zone-\(id)-\(zone)")
						Text(walled ? "Walled" : "Open").font(PageMeasure.font(PageMeasure.meta)).frame(width: 46, alignment: .leading)
						HStack(spacing: 6) {
							Check(id: "remote-\(id)-\(zone)-read", label: zone + ", Read", on: read) { zoneChange(g, zone, read: $0, write: write) }
							Text("Read").accessibilityHidden(true)
						}.frame(width: 62, alignment: .leading)
						HStack(spacing: 6) {
							Check(id: "remote-\(id)-\(zone)-write", label: zone + ", Write", on: write, disabled: !classes.contains("write"), greyed: !classes.contains("write")) { zoneChange(g, zone, read: read, write: $0) }
							Text("Write").foregroundColor(classes.contains("write") ? .primary : PageMeasure.muted).accessibilityHidden(true)
						}.frame(width: 62, alignment: .leading)
						Text(verbatim: since.isEmpty ? why : "On since " + since).font(PageMeasure.font(PageMeasure.meta)).foregroundColor(since.isEmpty ? PageMeasure.soft : PageMeasure.muted)
							.fixedSize(horizontal: false, vertical: true).frame(minWidth: 132, maxWidth: 180, alignment: .leading).accessibilityIdentifier("set-remote-since-\(id)-\(zone)")
					}
					if let p = m.zonePending, p["grant"] as? String == id, p["zone"] as? String == zone {
						VStack(alignment: .leading, spacing: 4) {
							let notice = ((z["notice"] as? String) ?? (g["notice"] as? String) ?? (m.dict("remote")["notice"] as? String) ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
							if notice.isEmpty {
								Text(RemoteSettingsView.unread).font(PageMeasure.font(PageMeasure.meta)).foregroundColor(StInk.critical).fixedSize(horizontal: false, vertical: true).accessibilityIdentifier("set-remote-unread")
							} else {
								Text(notice.replacingOccurrences(of: "{zone}", with: zone)).font(PageMeasure.font(PageMeasure.meta))
									.fixedSize(horizontal: false, vertical: true).accessibilityIdentifier("set-remote-notice")
							}
							HStack(spacing: 8) {
								if !notice.isEmpty {
									Act(id: "remote-confirm", title: "Turn on") {
										m.setZone(id, zone, read: p["read"] as? Bool ?? false, write: p["write"] as? Bool ?? false, acknowledged: true)
									}
								}
								Act(id: "remote-cancel", title: "Cancel") { m.zonePending = nil }
							}
						}
					}
				}
			}
		}
	}

	// Each zone's row, with Read and Write as the last request asked for them while its answer is on the way, so that a second box never sends the first one's old value.
	func zoneRows(_ g: SetJSON) -> [SetJSON] {
		((g["zones"] ?? g["reach"]) as? [SetJSON] ?? []).map { z in
			guard let asked = m.zoneAsked[(g["id"] as? String ?? "") + "/" + (z["zone"] as? String ?? "")] else { return z }
			return z.merging(asked) { $1 }
		}
	}

	// Turning a zone off goes at once, and so does turning an open one on; a walled one shows the notice first and waits for the yes.
	func zoneChange(_ g: SetJSON, _ zone: String, read: Bool, write: Bool) {
		let id = g["id"] as? String ?? ""
		let was = zoneRows(g).first { ($0["zone"] as? String) == zone }
		let turnedOn = (read && was?["read"] as? Bool != true) || (write && was?["write"] as? Bool != true)
		if turnedOn && was?["walled"] as? Bool != false { m.zonePending = ["grant": id, "zone": zone, "read": read, "write": write] }
		else { m.zonePending = nil; m.setZone(id, zone, read: read, write: write, acknowledged: false) }
	}
}

// MARK: Look

let zoneColours = ["Red", "Crimson", "Orange", "Amber", "Olive", "Green", "Teal", "Aqua", "Blue", "Navy", "Indigo", "Purple", "Magenta", "Rose", "Brown", "Charcoal"]
let zoneIcons = ["briefcase", "house", "flask", "rocket", "book", "globe", "heart", "star", "leaf", "wrench", "chart", "shield"]
let graphKinds: [(String, String)] = [("project", "Projects"), ("thread", "Threads"), ("note", "Other notes"), ("meeting", "Meetings"), ("mail", "Mail"),
                                      ("person", "People"), ("source", "Sources"), ("concept", "Concepts"), ("entity", "Entities"), ("decision", "Decisions")]

// A zone's colour as a dot, in the ink the page draws it in (light or dark as the window is); no colour is a dashed circle, as the page's "No colour".
func zoneDot(_ name: String?) -> NSImage {
	let size = NSSize(width: 12, height: 12)
	let coloured = name.map { askZoneInks[$0] != nil } ?? false
	let image = NSImage(size: size, flipped: false) { r in
		let box = r.insetBy(dx: 1, dy: 1)
		if let name, coloured {
			askZoneColour(name).setFill()
			NSBezierPath(ovalIn: box).fill()
		} else {
			let path = NSBezierPath(ovalIn: box)
			path.lineWidth = 1.25
			path.setLineDash([2, 2], count: 2, phase: 0)
			NSColor.black.setStroke()           // a template: the control draws it in its own ink, so it shows on the dark theme too
			path.stroke()
		}
		return true
	}
	image.isTemplate = !coloured
	return image
}

// A zone's icon, the SF Symbol nearest to the page's, in the ink of the menu; no icon is a dashed circle.
func zoneIconImage(_ name: String?) -> NSImage {
	if let name, let symbol = zoneSymbols[name]?.first(where: { NSImage(systemSymbolName: $0, accessibilityDescription: nil) != nil }),
	   let image = NSImage(systemSymbolName: symbol, accessibilityDescription: nil) {
		image.isTemplate = true
		return image
	}
	return zoneDot(nil)
}

struct LookSettingsView: View {
	@ObservedObject var m: SettingsModel
	var body: some View {
		VStack(alignment: .leading, spacing: 0) {
			SecHead(title: "Look", lede: "Colours and icons, so you can tell zones apart.", help: "With cmux, the tab of a zone takes the same colour.")
			ForEach(m.zoneNames(), id: \.self) { z in
				let colour = m.zoneStyle(z, "color"), icon = m.zoneStyle(z, "icon")
				let look = zoneLooks(["zones": [z: ["color": colour, "icon": icon]]])[z]
				SRow("zone-" + z, z, strong: true, tint: look?.colour.map { Color(askZoneColour($0)) }, symbol: look?.symbol, slot: true) {
					HStack(spacing: 8) {
						Menu1(id: "zone-color-" + z, label: "\(z) colour", value: colour, options: [("", "No colour")] + zoneColours.map { ($0, $0) },
						      pictures: Dictionary(uniqueKeysWithValues: ([""] + zoneColours).map { ($0, zoneDot($0.isEmpty ? nil : $0)) })) { m.setZone(z, "color", $0) }
						Menu1(id: "zone-icon-" + z, label: "\(z) icon", value: icon, options: [("", "No icon")] + zoneIcons.map { ($0, $0.prefix(1).uppercased() + $0.dropFirst()) },
						      pictures: Dictionary(uniqueKeysWithValues: ([""] + zoneIcons).map { ($0, zoneIconImage($0.isEmpty ? nil : $0)) })) { m.setZone(z, "icon", $0) }
					}
				}
			}
			More(m, "look", own: m.follows ? [] : ["The graph follows the zone you read"]) {
				SRow("graph-place", "The graph", hint: "Where Explore's graph is drawn.") {
					Menu1(id: "graph-place", label: "The graph", value: m.str(["graph_place"], "overview"), options: [("overview", "On the Overview"), ("window", "In its own window")]) { m.setPlace($0) }
				}
				Differs(m, "graph-place", [["graph-place"]])
				SRow("graph-follow", "The graph follows the zone you read") {
					Check(id: "graph-follow", label: "The graph follows the zone you read", on: m.follows) { m.follows = $0 }
				}
				Differs(m, "graph-follow", app: !m.follows) { m.follows = true }
				Fold(m, "graph-colours", "Graph colours") {
					VStack(alignment: .leading, spacing: 0) {
						ForEach(graphKinds, id: \.0) { k in
							let names = zoneColours.filter { !["Red", "Crimson", "Amber"].contains($0) }
							SRow("graph-" + k.0, k.1) {
								Menu1(id: "graph-color-" + k.0, label: "\(k.1) colour", value: m.str(["graph", k.0]),
								      options: [("", "Default")] + names.map { ($0, $0) },
								      pictures: Dictionary(uniqueKeysWithValues: ([""] + names).map { ($0, zoneDot($0.isEmpty ? nil : $0)) })) { m.setGraph(k.0, $0) }
							}
						}
						Act(id: "graph-reset", title: "Reset colours") { m.resetGraph() }.padding(.top, 8)
					}.padding(.top, 4)
				}
				SRow("reset-view", "Reset view", hint: "Shows every card again, in its first place.",
				     help: "Cards dragged or hidden, folds, the graph's view and the open tab are remembered in this window only. Reset view puts every card back in place and shown, in the order this Garrick builds, folds, graph and filter as built.") {
					Act(id: "reset-view", title: "Reset view") { m.resetView() }
				}.padding(.top, 8)
			}
		}
	}
}

// MARK: About

// An installed Garrick more than 30 days old while nobody looks for newer ones (#1081): said in About and on the Status tab, as information, with the two things that
// can be done and what the second sends, in setup's words. The day comes from the document (`from`, view_settings.old_since); no call is made to draw it.
struct OldGarrickLine: View {
	let day: String
	let ident: String
	let check: () -> Void
	let tell: () -> Void
	var body: some View {
		VStack(alignment: .leading, spacing: 3) {
			Text("This Garrick is from \(day). It does not look for newer ones by itself.").fixedSize(horizontal: false, vertical: true).accessibilityIdentifier(ident + "-line")
			HStack(spacing: 14) {
				Button { endTyping(); check() } label: { Text("Check now").underline().foregroundColor(.accentColor).contentShape(Rectangle()) }
					.buttonStyle(.plain).accessibilityLabel("Check now").accessibilityAddTraits(.isButton).accessibilityIdentifier(ident + "-check")
				Button { endTyping(); tell() } label: { Text("Tell me when one is out").underline().foregroundColor(.accentColor).contentShape(Rectangle()) }
					.buttonStyle(.plain).accessibilityLabel("Tell me when one is out").accessibilityAddTraits(.isButton).accessibilityIdentifier(ident + "-tell")
			}
			Text("Telling you asks GitHub once a day, and sends nothing about your workspace.").font(PageMeasure.font(PageMeasure.meta)).foregroundColor(.secondary)
				.fixedSize(horizontal: false, vertical: true).accessibilityIdentifier(ident + "-sends")
		}.font(PageMeasure.font(PageMeasure.meta))
	}
}

// The line that brings the Overview's Start here card back after its cross (#959): there only while the card is closed with a step left.
struct StartBackRow: View {
	@ObservedObject var o: OverviewModel
	var body: some View {
		if o.canReturn {
			SRow("start-back", "The Start here card", hint: "You closed it.", help: "The five first steps, at the top of the Overview.") {
				Act(id: "start-back", title: "Show it again") { o.bringBack() }
			}
		}
	}
}

struct AboutSettingsView: View {
	@ObservedObject var m: SettingsModel
	static let roles: [(String, String, String)] = [
		("solo", "One computer", "Everything happens here: your sessions, the nightly jobs and your Todo lists."),
		("server", "Home server", "This computer is always on and holds the real workspace. The nightly jobs run here, and it applies the ticks your laptop sends."),
		("roaming", "Laptop copy", "This computer keeps a copy that only receives. You can read everything, even with no network. A tick on a Todo list waits until the home server applies it. Nightly jobs do not run here.")]
	static let changes = [
		"solo": "This computer works on its own again. Its sessions, jobs and Todo lists all run here.",
		"server": "This computer becomes the home server. Its nightly jobs keep running, and it applies the ticks a laptop sends. Set up the sync so the laptop receives the workspace from here.",
		"roaming": "This computer stops writing in the workspace. You can still read everything, ticks wait for the home server, and nightly jobs stop running here."]
	static let project = "https://github.com/iamvenuti/garrick"

	var body: some View {
		let rel = m.dict("release")
		let number = rel["number"] as? String ?? ""
		VStack(alignment: .leading, spacing: 0) {
			SecHead(title: "About")
			Text(number.isEmpty ? "Garrick, version unknown." : "Garrick \(number)").accessibilityIdentifier("set-version")
			let day = rel["from"] as? String ?? ""
			if !day.isEmpty && !m.bool(["release", "notice_on"]) {
				OldGarrickLine(day: day, ident: "set-old", check: { m.checkRelease() }, tell: { m.setRelease(on: true) }).padding(.top, 4)
			}
			// The build on disk is newer than the app that runs (#906): AppRestart.swift. An update's report that says to restart is the one line for it (#955).
			if !SettingsModel.needs(m.report).contains(where: { $0.act == "restart" }) { RestartRow().padding(.top, 4) }
			// The band's warning in one line (#898).
			let stale = rel["stale"] as? [String] ?? []
			// *Update the band* runs the update's own step; its answer takes the hint's place, and stays once the band is no longer older.
			if !stale.isEmpty || m.said["band"] != nil {
				SRow("band", stale.isEmpty ? "The Garrick band" : "The Garrick band is older than this Garrick", hint: m.said["band"] ?? "The band is the line about your work in Claude Code.",
				     help: bandHelp(), bad: m.bad.contains("band")) {
					if !stale.isEmpty { Act(id: "band-update", title: "Update the band", disabled: m.asking) { m.updateBand() } }
				}
			}
			let checks = m.bool(["release", "notice_on"])
			SRow("rel-on", "Check for updates", hint: m.said["release"] ?? rel["last"] as? String ?? "",
			     help: "Garrick looks at its public release page. It sends nothing about your work, and it never updates without you.", bad: m.bad.contains("release")) {
				VStack(alignment: .leading, spacing: 6) {
					HStack(spacing: 8) {
						Check(id: "rel-on", label: "Check for updates", on: checks) { m.setRelease(on: $0) }
						Menu1(id: "rel-every", label: "How often", value: m.int(["release", "notice_every"], 1) == 7 ? "7" : "1", options: [("1", "Daily"), ("7", "Weekly")],
						      disabled: !checks) { m.setRelease(every: Int($0) ?? 1) }
					}
					Act(id: "rel-check", title: "Check now", disabled: m.asking) { m.checkRelease() }
				}
			}
			Differs(m, "rel", [["release-notice"], ["release-notice-every"]])
			// Its notice is beside it, and only while Garrick looks at all: without the check there is nothing to tell (from Notifications, #1072).
			if checks, (m.value(["notifications", "tell"]) as? [[Any]] ?? []).contains(where: { $0.first as? String == "release" }) {
				SRow("nt-release", "Tell me when a newer Garrick is out") {
					Check(id: "nt-release", label: "Tell me when a newer Garrick is out", on: m.notify("release")) { m.setNotify(["release"], $0) }
				}
				Differs(m, "nt-release", [["notifications", "tell", "release"]])
			}
			if let r = m.release, r["state"] as? String == "newer" {
				HStack(spacing: 8) {
					if let url = r["url"] as? String { Act(id: "rel-notes", title: "Release notes") { m.openPage(url) } }
					Act(id: "rel-update", title: "Update now", disabled: m.asking) { m.update() }
					Act(id: "rel-later", title: "Not now") { m.release = nil }
				}
			}
			if let r = m.report { UpdateReport(m: m, r: r) }
			machine
			// The three links as the page lists them: a line above each and one under the last, the name in the link's own ink, in the label column; the "?" at the far right
			// of the row opens the line that says where they go.
			AboutLinks(m: m, number: number)
			let ill = (m.doc["extras"] as? [SetJSON] ?? []).filter { $0["healthy"] as? Bool == false }.compactMap { $0["title"] as? String }
			More(m, "about", wrong: ill.isEmpty ? "" : "Not working: " + ill.joined(separator: ", ") + ".") {
				SRow("usage-on", "Count which cards I open", help: "Counts which cards you open, on this computer only. No name or text is kept, and nothing is sent.") {
					Check(id: "usage-on", label: "Count which cards I open", on: m.bool(["usage_counts"], true)) { m.setUsage($0) }
				}
				Differs(m, "usage", [["usage-counts"]])
				if let o = m.overview { StartBackRow(o: o) }
				// The full report as the update kept it is there after a restart too (R1 of the 0.105.0 review).
				if let kept = rel["report"] as? String, !kept.isEmpty, m.report == nil {
					SRow("update-kept", "Report of the last update", hint: CopyReport.warning) { CopyReport(m: m, id: "update-kept", text: kept) }
				}
				ExtrasRows(m: m)                     // G3 (#872): AppSettings.swift
			}
		}
	}

	// Why the band was not updated, in words: a folder's path and a command stay out of the page.
	func bandHelp() -> String {
		var reason = m.detail["band"] ?? ""
		if m.bad.contains("band"), !reason.isEmpty {
			let prefix = "the band was not updated: "
			if reason.hasPrefix(prefix) { reason.removeFirst(prefix.count) }
			if reason.hasPrefix("The download is not a ZIP archive:") {
				reason = "Garrick could not open the downloaded file. Download it again with Update the band."
			} else {
				reason = "Reason: " + reason
			}
		}
		return SettingsModel.plain(reason)
	}

	@ViewBuilder var machine: some View {
		let mach = m.dict("machine")
		let role = AboutSettingsView.roles.first { $0.0 == (mach["role"] as? String ?? "solo") } ?? AboutSettingsView.roles[0]
		let server = mach["server"] as? String ?? ""
		let shown = role.1 + (role.0 == "roaming" && !server.isEmpty ? " of \(server)" : "")
		SRow("machine-role", "This computer", hint: m.said["role"] ?? "", help: "Change this only if a second computer keeps a copy of your workspace.", bad: m.bad.contains("role")) {
			HStack(spacing: 8) {
				Text(shown).font(PageMeasure.font(PageMeasure.meta)).foregroundColor(PageMeasure.muted).help(role.2).accessibilityIdentifier("set-machine-role-said")
				Act(id: "role-change", title: "Change\u{2026}") { m.openRolePanel() }
			}
		}
		if m.rolePanel {
			VStack(alignment: .leading, spacing: 8) {
				Text("This computer is").bold()
				ForEach(AboutSettingsView.roles, id: \.0) { r in
					Radio(id: "role-pick-" + r.0, title: r.1, line: r.2, on: m.pick == r.0) { m.pick = r.0; m.roleError = "" }
				}
				if m.pick != "solo" {
					HStack(spacing: 8) { Text("This computer's name (optional)"); EntryField(id: "role-name", text: m.pickName, placeholder: "laptop", width: 160, typing: { m.typing = $0 }) { m.pickName = $0 } }
				}
				if m.pick == "roaming" {
					HStack(spacing: 8) { Text("The home server's name"); EntryField(id: "role-server", text: m.pickServer, placeholder: "mini", width: 160, typing: { m.typing = $0 }) { m.pickServer = $0 } }
				}
				Text(AboutSettingsView.changes[m.pick] ?? "").font(PageMeasure.font(PageMeasure.meta))
				Text("This changes this computer only. Nothing in your workspace changes, and the other computer keeps its own role.").font(PageMeasure.font(PageMeasure.meta)).foregroundColor(PageMeasure.muted)
				if !m.roleError.isEmpty { Text(m.roleError).foregroundColor(StInk.critical).font(PageMeasure.font(PageMeasure.meta)).accessibilityIdentifier("set-role-error") }
				HStack(spacing: 8) {
					Act(id: "role-yes", title: "Change the role") { m.changeRole() }
					Act(id: "role-no", title: "Cancel") { m.rolePanel = false }
				}
			}.padding(10).overlay(RoundedRectangle(cornerRadius: 8).stroke(Color.gray.opacity(0.4)))
		}
	}
}

// What an update said (#955): one line, then only what there is to do, or "All good."; everything else is what *Copy the report* puts on the clipboard (#1072). The
// struct is below, after the section's links: UpdateNeed and UpdateReport.
struct AboutLinks: View {
	@ObservedObject var m: SettingsModel
	let number: String
	@State private var open = false
	var body: some View {
		VStack(alignment: .leading, spacing: 4) {
			ZStack(alignment: .topTrailing) {          // the lines run the section's width, as the group's above them do
				VStack(alignment: .leading, spacing: 0) {
					ForEach([("Report a bug", "/issues/new?template=bug.yml&garrick=" + number), ("Suggest a change", "/discussions/new?category=ideas"), ("Release notes", "/releases")], id: \.0) { l in
						Divider()
						Button { endTyping(); m.openPage(AboutSettingsView.project + l.1) } label: {
							Text(l.0).underline().foregroundColor(.accentColor).font(PageMeasure.font(PageMeasure.meta)).padding(.vertical, 6).padding(.horizontal, 2)
								.frame(maxWidth: .infinity, alignment: .leading).contentShape(Rectangle())
						}.buttonStyle(.plain).accessibilityLabel(l.0).accessibilityIdentifier("set-link-" + l.0).accessibilityAddTraits(.isButton)
					}
					Divider()
				}
				SetHelp(id: "links", open: $open).padding(.top, 8).frame(width: PageMeasure.helpColumn, alignment: .leading)
			}
			if open { Note(id: "links", text: "These links open GitHub in your browser. Use made-up names there, never the name of a real client.") }
		}.padding(.top, 8)
	}
}

// One thing an update left to do: its line, with the button that does it where the app has one. No path is in it: the details have them.
struct UpdateNeed: View {
	@ObservedObject var m: SettingsModel
	@ObservedObject var restarting = restartModel
	let i: Int, say: String, act: String
	var body: some View {
		VStack(alignment: .leading, spacing: 2) {
			HStack(alignment: .firstTextBaseline, spacing: 8) {
				Text(say).font(PageMeasure.font(PageMeasure.meta)).fixedSize(horizontal: false, vertical: true).accessibilityIdentifier("set-rep-need-\(i)")
				if act == "hooks-refresh" { Act(id: "rep-hooks", title: "Update the hooks", disabled: m.asking, whole: true) { m.refreshHooks() } }
				if act == "restart" { Act(id: "rep-restart", title: "Restart", whole: true) { restarting.restart() } }
				if act.isEmpty { Act(id: "rep-ask-\(i)", title: "Ask my assistant", whole: true) { m.hand(UpdateNeed.phrase(say)) } }
			}
			if act == "hooks-refresh", let said = m.said["hooks"] { Note(id: "rep-hooks", text: said, bad: m.bad.contains("hooks")) }
			if act == "restart" { Note(id: "rep-restart", text: restarting.said, bad: true) }
		}
	}
}

extension UpdateNeed {
	// What the assistant is asked: the words the line gives for it, else the line itself.
	static func phrase(_ say: String) -> String {
		if let a = say.firstIndex(of: "\u{201C}"), let b = say.firstIndex(of: "\u{201D}"), a < b { return String(say[say.index(after: a)..<b]) }
		return "Garrick's update left this: \(say) Help me with it."
	}
}

// The whole report on the clipboard: it holds file names, so it says so beside the button.
struct CopyReport: View {
	@ObservedObject var m: SettingsModel
	static let warning = "It holds the names of your files. Read it before you send it to anybody."
	let id: String
	let text: String
	@State private var done = false
	var body: some View { Act(id: id, title: done ? "Copied" : "Copy the report", whole: true) { done = m.copyOut(text) } }
}

struct UpdateReport: View {
	@ObservedObject var m: SettingsModel
	let r: SetJSON

	func list(_ id: String, _ head: String, _ items: [String]) -> some View {
		VStack(alignment: .leading, spacing: 2) {
			if !items.isEmpty {
				Text(head).font(PageMeasure.font(PageMeasure.meta)).accessibilityIdentifier("set-rep-\(id)-head")
				ForEach(Array(items.enumerated()), id: \.offset) { i, x in Text("\u{2022} " + x).font(PageMeasure.font(PageMeasure.meta)).foregroundColor(PageMeasure.muted).fixedSize(horizontal: false, vertical: true).accessibilityIdentifier("set-rep-\(id)-\(i)") }
				}
				}
	}

	func names(_ key: String) -> [String] { (r[key] as? [String]) ?? [] }

	func files() -> [String] {
		(r["uncommitted"] as? [SetJSON] ?? []).map { x in
			let repo: String = x["repo"] as? String ?? ""
			return (x["path"] as? String ?? "") + " (" + (repo == "." ? "the workspace" : repo) + ")"
		}
	}

	func skipped() -> [String] { (r["skipped"] as? [[Any]] ?? []).map { x in "\(x.first ?? ""): \(x.last ?? "")" } }

	func counts() -> String {
		let replaced: Int = (r["replaced"] as? NSNumber)?.intValue ?? 0
		let added: Int = (r["added"] as? NSNumber)?.intValue ?? 0
		return "\(replaced) file\(replaced == 1 ? "" : "s") replaced, \(added) added."
	}

	func pairs(_ k: String) -> [String] { (r[k] as? [[String]] ?? []).map { $0.joined(separator: ": ") } }

	// Everything the update said, every file and step of it, as text for the clipboard, with the report the update kept under it.
	func whole(_ state: String) -> String {
		var out: [String] = [r["line"] as? String ?? ""]
		func list(_ head: String, _ items: [String]) { if !items.isEmpty { out.append(head + "\n" + items.map { "- " + $0 }.joined(separator: "\n")) } }
		if let was = r["was"] as? String, !was.isEmpty, was != r["line"] as? String { out.append(was) }
		list("To do:", SettingsModel.needs(r).map { $0.say })
		list("If you want:", names("optional"))
		if state == "held" { list("These files, by repository:", files()) }
		if r["replaced"] != nil { out.append(counts()) }
		if state == "waits", let text = r["text"] as? String, !text.isEmpty { out.append(text) }
		// #956: what the update merged by itself, and how to take it back; then the ones it left, each with its reason.
		list("Merged your changes with Garrick's:", pairs("merged"))
		list("To take a merge back, run git revert on:", names("undo"))
		list("Left for you to merge:", pairs("waits"))
		list("Written as .new beside the file you changed. Merge each, then remove the .new.", names("new").map { $0 + ".new" })
		list("Instruction files you changed, left as they are (Split):", names("split"))
		list("Skipped:", skipped())
		list("After the files:", names("then"))
		list("The check found:", names("problems"))
		list("Committed as:", names("commits"))
		if let kept = m.dict("release")["report"] as? String, !kept.isEmpty, state == "updated" || state == "stopped" { out.append("The report the update kept:\n" + kept) }
		return out.filter { !$0.isEmpty }.joined(separator: "\n\n")
	}

	var body: some View {
		let state: String = r["state"] as? String ?? ""
		let needs = SettingsModel.needs(r)
		VStack(alignment: .leading, spacing: 6) {
			Text(r["line"] as? String ?? "").font(PageMeasure.font(PageMeasure.meta, .semibold)).fixedSize(horizontal: false, vertical: true).accessibilityIdentifier("set-rep-line")
			if state == "updated" && needs.isEmpty { Text("All good.").font(PageMeasure.font(PageMeasure.meta)).accessibilityIdentifier("set-rep-good") }
			ForEach(Array(needs.enumerated()), id: \.offset) { i, n in UpdateNeed(m: m, i: i, say: n.say, act: n.act) }
			if state == "waits" {          // the walls step, in the update's own full words: a yes to it is about zones
				if let text = r["text"] as? String, !text.isEmpty {
					Text(verbatim: text).font(PageMeasure.font(PageMeasure.meta)).fixedSize(horizontal: false, vertical: true).textSelection(.enabled).accessibilityIdentifier("set-rep-text")
				}
			}
			if state == "held" {
				list("files", "Commit these and update saves these files first, by repository:", files())
				HStack(spacing: 8) {
					Act(id: "rel-commit", title: "Commit these and update", disabled: m.asking) { m.update(held: "commit") }
					Act(id: "rel-rest", title: "Update the rest", disabled: m.asking) { m.update(held: "rest") }
					Act(id: "rel-cancel", title: "Cancel") { m.report = nil; m.said["release"] = "Nothing was changed." }
				}
			}
			VStack(alignment: .leading, spacing: 2) {
				CopyReport(m: m, id: "rep-copy", text: whole(state))
				Text(CopyReport.warning).font(PageMeasure.font(PageMeasure.meta)).foregroundColor(PageMeasure.muted).fixedSize(horizontal: false, vertical: true).accessibilityIdentifier("set-rep-copy-warning")
			}
		}.padding(10).overlay(RoundedRectangle(cornerRadius: 8).stroke(Color.gray.opacity(0.4)))
	}
}
