// The views a menu row is made of: its row, its find field and its actions.
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import AppKit
import Carbon.HIToolbox
import IOKit.pwr_mgt
import ServiceManagement
import SwiftUI
import UniformTypeIdentifiers
import UserNotifications
import WebKit

// A menu row that is both a button and a submenu: AppKit gives a plain item
// with a submenu no action, so the row is a view that draws itself, runs its
// default on a click and leaves the hover to open its submenu.
// The dot of a live session: green while it waits for you, blue while it works.
func liveColor(_ state: String) -> NSColor { state == "working" ? .systemBlue : .systemGreen }

final class RowView: NSView {
	let title: String
	let live: String?
	let indent: CGFloat              // a thread listed under its project, as the field finds it
	let click: () -> Void
	init(_ title: String, live: String? = nil, depth: Int = 0, click: @escaping () -> Void) {
		self.title = title
		self.live = live
		self.indent = CGFloat(depth) * 14
		self.click = click
		let width = (title as NSString).size(withAttributes: [.font: NSFont.menuFont(ofSize: 0)]).width
		super.init(frame: NSRect(x: 0, y: 0, width: max(200, ceil(width) + 60 + indent), height: 22))
		autoresizingMask = [.width]
		setAccessibilityElement(true)
		setAccessibilityRole(.menuItem)
		setAccessibilityLabel(title)
	}
	required init?(coder: NSCoder) { nil }

	override func draw(_ dirty: NSRect) {
		let lit = enclosingMenuItem?.isHighlighted == true
		if lit {
			NSColor.selectedContentBackgroundColor.setFill()
			NSBezierPath(roundedRect: bounds.insetBy(dx: 5, dy: 0), xRadius: 4, yRadius: 4).fill()
		}
		let ink: NSColor = lit ? .selectedMenuItemTextColor : .labelColor
		let attrs: [NSAttributedString.Key: Any] = [.font: NSFont.menuFont(ofSize: 0), .foregroundColor: ink]
		let h = (title as NSString).size(withAttributes: attrs).height
		(title as NSString).draw(at: NSPoint(x: 21 + indent, y: (bounds.height - h) / 2), withAttributes: attrs)
		if let live {                                  // a session is open in it (the cmux extra)
			liveColor(live).setFill()
			NSBezierPath(ovalIn: NSRect(x: 10 + indent, y: bounds.midY - 3, width: 6, height: 6)).fill()
		}
		if enclosingMenuItem?.hasSubmenu == true {     // the chevron AppKit draws for a plain item
			let x = bounds.maxX - 17, y = bounds.midY
			let path = NSBezierPath()
			path.move(to: NSPoint(x: x, y: y + 4)); path.line(to: NSPoint(x: x + 4, y: y)); path.line(to: NSPoint(x: x, y: y - 4))
			path.lineWidth = 1.6; path.lineCapStyle = .round; path.lineJoinStyle = .round
			(lit ? ink : NSColor.secondaryLabelColor).setStroke()
			path.stroke()
		}
	}

	override func mouseUp(with event: NSEvent) {
		enclosingMenuItem?.menu?.cancelTracking()
		DispatchQueue.main.async(execute: click)
	}
}

// The field at the top of the icon's menu, as the panel has one: typing finds
// a project or thread, and Return opens the first found; with none, nothing
// happens. It only finds: asking is the Ask window's (#310). It is a search
// field in the menu's own window, which passes it the keys while the menu is
// open, once menuWillOpen has made the app active.
final class MenuField: NSView, NSSearchFieldDelegate {
	let field = NSSearchField()
	var changed: (String) -> Void = { _ in }
	var submit: (String) -> Void = { _ in }

	init(_ placeholder: String) {
		super.init(frame: NSRect(x: 0, y: 0, width: 240, height: 32))
		autoresizingMask = [.width]
		field.frame = NSRect(x: 14, y: 5, width: 212, height: 22)
		field.autoresizingMask = [.width]
		field.placeholderString = placeholder
		field.setAccessibilityLabel(placeholder)
		field.delegate = self
		addSubview(field)
	}
	required init?(coder: NSCoder) { nil }

	func controlTextDidChange(_ note: Notification) { changed(field.stringValue) }

	func control(_ control: NSControl, textView: NSTextView, doCommandBy sel: Selector) -> Bool {
		guard sel == #selector(NSResponder.insertNewline(_:)) else { return false }
		submit(field.stringValue)
		return true
	}
}

// What a field finds among a zone's projects, the menu's and the panel's
// alike: a project whose name holds the words keeps all its threads;
// otherwise only its threads whose names do.
// The words are the owner's (AppShared.swift): the same Find as the page's, so a match here is a match there. Where the owner
// cannot say (the page has not told it what Find looks through), the words are read as they were: a name that holds them.
func found(_ rows: [[String: Any]], _ query: String, zone: String = "") -> [[String: Any]] {
	let q = query.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
	guard !q.isEmpty else { return rows }
	let owned = sharedState.answers(query) && !zone.isEmpty
	func hit(_ r: [String: Any], _ project: String?) -> Bool {
		let name = r["n"] as? String ?? ""
		guard owned else { return name.lowercased().contains(q) }
		return project.map { sharedState.matches(zone: zone, project: $0, thread: name) } ?? sharedState.matches(zone: zone, project: name, thread: nil)
	}
	return rows.compactMap { r in
		if hit(r, nil) { return r }
		let name = r["n"] as? String ?? ""
		let t = (r["t"] as? [[String: Any]] ?? []).filter { hit($0, name) }
		return t.isEmpty ? nil : r.merging(["t": t]) { _, new in new }
	}
}

// A row's actions on one line: the icon of each app it can open in, the
// default on a tinted square, each named in its tooltip. A click runs it and
// closes the menu.
final class ActionBar: NSView {
	let acts: [[String: Any]]
	let pick: ([String: Any]) -> Void
	let side: CGFloat = 24, gap: CGFloat = 10, pad: CGFloat = 16

	init(_ acts: [[String: Any]], pick: @escaping ([String: Any]) -> Void) {
		self.acts = acts
		self.pick = pick
		super.init(frame: NSRect(x: 0, y: 0, width: pad * 2 + CGFloat(acts.count) * (side + gap) - gap, height: side + 12))
		for (n, a) in acts.enumerated() {
			let b = NSButton(frame: NSRect(x: pad + CGFloat(n) * (side + gap), y: 6, width: side, height: side))
			b.isBordered = false
			b.imageScaling = .scaleProportionallyUpOrDown
			b.image = a["icon"] as? NSImage
			b.toolTip = a["l"] as? String
			b.setAccessibilityLabel(a["l"] as? String)
			b.tag = n
			b.target = self
			b.action = #selector(press(_:))
			addSubview(b)
		}
	}
	required init?(coder: NSCoder) { nil }

	override func draw(_ dirty: NSRect) {
		guard let n = acts.firstIndex(where: { $0["d"] as? Bool == true }) else { return }
		let r = NSRect(x: pad + CGFloat(n) * (side + gap) - 4, y: 2, width: side + 8, height: side + 8)
		NSColor.controlAccentColor.withAlphaComponent(0.25).setFill()
		NSBezierPath(roundedRect: r, xRadius: 6, yRadius: 6).fill()
	}

	@objc func press(_ sender: NSButton) {
		enclosingMenuItem?.menu?.cancelTracking()
		let a = acts[sender.tag]
		DispatchQueue.main.async { self.pick(a) }
	}
}

// An app's icon as a PNG data URL, for the page: the same icon the menu bar
// draws, so a card's ways to open a note look as its menu row's do.
func pngURL(_ image: NSImage, side: Int = 64) -> String? {
	guard let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: side, pixelsHigh: side, bitsPerSample: 8,
	                                 samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB,
	                                 bytesPerRow: 0, bitsPerPixel: 0) else { return nil }
	NSGraphicsContext.saveGraphicsState()
	NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
	image.draw(in: NSRect(x: 0, y: 0, width: side, height: side))
	NSGraphicsContext.restoreGraphicsState()
	return rep.representation(using: .png, properties: [:]).map { "url(data:image/png;base64,\($0.base64EncodedString()))" }
}
