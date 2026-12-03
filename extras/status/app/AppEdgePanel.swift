// The panel's outline, its window and the pointer that opens it.
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import AppKit
import Carbon.HIToolbox
import IOKit.pwr_mgt
import ServiceManagement
import SwiftUI
import UniformTypeIdentifiers
import UserNotifications
import WebKit

// The panel's outline. It is flush with the screen edge it comes out of and
// meets that edge in two concave curves, as the notch meets the top of the
// screen, with round corners on the side facing in. The top one is black,
// like the notch; the side ones are the frosted material of a popover.
final class EdgeShape: NSView {
	static let ear: CGFloat = 16, corner: CGFloat = 22
	let edge: PanelEdge
	let effect: NSVisualEffectView?

	init(_ edge: PanelEdge) {
		self.edge = edge
		if edge == .top {
			effect = nil
		} else {
			let v = NSVisualEffectView()
			v.material = .popover
			v.blendingMode = .behindWindow
			v.state = .active
			effect = v
		}
		super.init(frame: .zero)
		if let effect { addSubview(effect) }
	}
	required init?(coder: NSCoder) { nil }

	// Drawn as if it hung from the top of the screen, w along the edge and
	// h away from it, then turned to the edge it belongs to.
	func outline(_ size: NSSize) -> NSBezierPath {
		let along = edge == .top ? size.width : size.height, depth = edge == .top ? size.height : size.width
		let e = min(EdgeShape.ear, depth / 2, along / 4)
		let c = max(0, min(EdgeShape.corner, depth - e, (along - 2 * e) / 2))
		let w = along, h = depth
		let p = NSBezierPath()
		p.move(to: NSPoint(x: 0, y: h))
		p.appendArc(withCenter: NSPoint(x: 0, y: h - e), radius: e, startAngle: 90, endAngle: 0, clockwise: true)
		p.line(to: NSPoint(x: e, y: c))
		p.appendArc(withCenter: NSPoint(x: e + c, y: c), radius: c, startAngle: 180, endAngle: 270, clockwise: false)
		p.line(to: NSPoint(x: w - e - c, y: 0))
		p.appendArc(withCenter: NSPoint(x: w - e - c, y: c), radius: c, startAngle: 270, endAngle: 360, clockwise: false)
		p.line(to: NSPoint(x: w - e, y: h - e))
		p.appendArc(withCenter: NSPoint(x: w, y: h - e), radius: e, startAngle: 180, endAngle: 90, clockwise: true)
		p.close()
		let t = NSAffineTransform()
		switch edge {
		case .top: break
		case .right: t.transformStruct = NSAffineTransformStruct(m11: 0, m12: 1, m21: 1, m22: 0, tX: 0, tY: 0)        // its top on the right
		case .left: t.transformStruct = NSAffineTransformStruct(m11: 0, m12: 1, m21: -1, m22: 0, tX: depth, tY: 0)   // its top on the left
		}
		p.transform(using: t as AffineTransform)
		return p
	}

	override func setFrameSize(_ size: NSSize) {
		super.setFrameSize(size)
		if let effect {
			effect.frame = bounds
			effect.maskImage = NSImage(size: size, flipped: false) { [weak self] _ in
				NSColor.black.setFill()
				self?.outline(size).fill()
				return true
			}
		}
		needsDisplay = true
	}

	override func draw(_ dirty: NSRect) {
		guard effect == nil else { return }
		NSColor.black.setFill()
		outline(bounds.size).fill()
	}
}

// A borderless panel that can take the keys for the filter without bringing the app forward.
final class SlidePanel: NSPanel {
	override var canBecomeKey: Bool { true }
	override var canBecomeMain: Bool { false }
}

final class EdgePanel: NSObject, NSWindowDelegate {
	let edge: PanelEdge
	let model = PanelModel()
	let panel: SlidePanel
	let clip: EdgeShape
	let host: NSHostingView<PanelView>
	let fill: (PanelModel) -> Void
	let width: CGFloat = 290
	var monitors: [Any] = []
	var dwell: DispatchWorkItem?
	var watch: Timer?
	var away: Date?            // when the pointer left the open panel
	var shut = NSRect.zero     // where it slides back to
	var shown = false, byKey = false

	init(_ edge: PanelEdge, fill: @escaping (PanelModel) -> Void) {
		self.edge = edge
		self.fill = fill
		panel = SlidePanel(contentRect: NSRect(x: 0, y: 0, width: 340, height: 400),
		                   styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: true)
		panel.level = .statusBar               // over the menu bar, so the top one grows out of the notch
		panel.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary, .ignoresCycle]
		panel.isOpaque = false
		panel.backgroundColor = .clear
		panel.hasShadow = true
		panel.hidesOnDeactivate = false
		panel.isReleasedWhenClosed = false
		panel.isFloatingPanel = true
		panel.acceptsMouseMovedEvents = true
		clip = EdgeShape(edge)
		if edge == .top { panel.appearance = NSAppearance(named: .darkAqua) }   // white on the notch's black
		host = NSHostingView(rootView: PanelView(model: model))
		if #available(macOS 13, *) { host.sizingOptions = [] }   // the panel sizes itself; the content follows
		// Pinned to the side it slides from, so a narrower panel shows its inner edge first.
		switch edge {
		case .left: host.autoresizingMask = [.minXMargin]
		case .right: host.autoresizingMask = [.maxXMargin]
		case .top: host.autoresizingMask = [.maxYMargin, .minXMargin, .maxXMargin]
		}
		super.init()
		clip.autoresizingMask = [.width, .height]
		clip.addSubview(host)
		panel.contentView = clip
		panel.delegate = self
		model.after = { [weak self] in self?.close(animated: true) }
		model.resized = { [weak self] in self?.relayout() }
		arm()
	}

	// The notch, where the screen has one: the gap between the two parts of the menu bar beside it.
	func notch(_ s: NSScreen) -> NSRect? {
		guard #available(macOS 12, *), s.safeAreaInsets.top > 0,
		      let l = s.auxiliaryTopLeftArea, let r = s.auxiliaryTopRightArea, r.minX > l.maxX else { return nil }
		return NSRect(x: l.maxX, y: s.frame.maxY - s.safeAreaInsets.top, width: r.minX - l.maxX, height: s.safeAreaInsets.top)
	}

	// As tall as what it lists, up to most of the screen: a guess from the
	// rows, since a scrolling list has no height of its own. Only an unfolded
	// project's threads count.
	func contentHeight() -> CGFloat {
		let rows = model.zones.reduce(0) { n, z in
			n + max(1, z.rows.count) + z.rows.reduce(0) { $0 + (model.unfolded.contains($1.id) ? $1.threads.count : 0) }
		}
		return 24 + 36 + (model.inbox == nil ? 0 : 52) + (model.questions == nil ? 0 : 30) + CGFloat(model.zones.count) * 24 + CGFloat(rows) * 25 + 44 + 24
	}

	// Where it rests open on a screen, where it slides from, and the room its curves and the notch take.
	func frames(_ s: NSScreen) -> (open: NSRect, shut: NSRect, inset: NSEdgeInsets) {
		let f = s.frame, v = s.visibleFrame, e = EdgeShape.ear
		switch edge {
		case .left, .right:
			let h = min(contentHeight() + 2 * e, v.height - 16)
			let y = max(v.minY + 8, v.maxY - 8 - h)   // hung from the top, over the third of the edge that opens it
			let x = edge == .left ? f.minX : f.maxX - width
			let r = NSRect(x: x, y: y, width: width, height: h)
			let from = NSRect(x: edge == .left ? f.minX : f.maxX - 1, y: y, width: 1, height: h)
			return (r, from, NSEdgeInsets(top: e, left: edge == .left ? 0 : 4, bottom: e, right: edge == .right ? 0 : 4))
		case .top:
			let n = notch(s)
			let lid = n?.height ?? 0
			let h = min(contentHeight(), v.height * 0.75) + lid
			let w = max(width + 80, (n?.width ?? 0) + 80) + 2 * e
			let mid = n?.midX ?? f.midX
			let top = n == nil ? v.maxY : f.maxY
			let r = NSRect(x: mid - w / 2, y: top - h, width: w, height: h)
			// Out of the notch itself where there is one, so it seems to grow from it.
			let from = n.map { NSRect(x: $0.minX - e, y: $0.minY, width: $0.width + 2 * e, height: $0.height) }
				?? NSRect(x: r.minX, y: r.maxY - 1, width: r.width, height: 1)
			return (r, from, NSEdgeInsets(top: lid, left: e, bottom: 4, right: e))
		}
	}

	// The pointer at the panel's edge: an outer edge of the screen, not one
	// that leads to another display. On a side, only its top third, which
	// leaves the rest of the edge to other apps that live there; for the
	// top, only across the notch (or the middle of the menu bar on a screen
	// without one), where the menu bar has no items.
	func atEdge(_ p: NSPoint) -> Bool {
		guard let s = NSScreen.screens.first(where: { NSMouseInRect(p, $0.frame, false) }) else { return false }
		let f = s.frame
		func outer(_ q: NSPoint) -> Bool { !NSScreen.screens.contains { NSMouseInRect(q, $0.frame, false) } }
		switch edge {
		case .left: return p.x <= f.minX + 1 && topThird(p, s) && outer(NSPoint(x: f.minX - 2, y: p.y))
		case .right: return p.x >= f.maxX - 2 && topThird(p, s) && outer(NSPoint(x: f.maxX + 2, y: p.y))
		case .top:
			guard p.y >= f.maxY - 2, outer(NSPoint(x: p.x, y: f.maxY + 2)) else { return false }
			let n = notch(s) ?? NSRect(x: f.midX - 100, y: f.maxY, width: 200, height: 0)
			return p.x >= n.minX && p.x <= n.maxX
		}
	}

	// The pointer, from wherever it is: other apps' events for the edge, this
	// app's own when its window is in front. Escape closes it, and a click in
	// another app does too.
	func arm() {
		if let m = NSEvent.addGlobalMonitorForEvents(matching: [.mouseMoved, .leftMouseDragged], handler: { [weak self] _ in self?.moved() }) { monitors.append(m) }
		if let m = NSEvent.addLocalMonitorForEvents(matching: [.mouseMoved], handler: { [weak self] e in self?.moved(); return e }) { monitors.append(m) }
		if let m = NSEvent.addGlobalMonitorForEvents(matching: [.leftMouseDown, .rightMouseDown], handler: { [weak self] _ in self?.close(animated: true) }) { monitors.append(m) }
		if let m = NSEvent.addLocalMonitorForEvents(matching: [.keyDown], handler: { [weak self] e in
			guard let self, self.shown, e.keyCode == 53 else { return e }   // Escape
			self.close(animated: true)
			return nil
		}) { monitors.append(m) }
	}

	func topThird(_ p: NSPoint, _ s: NSScreen) -> Bool {
		let v = s.visibleFrame
		return p.y < v.maxY && p.y >= v.maxY - v.height / 3
	}

	// Resting at the edge for a quarter of a second opens it, so passing by does not.
	func moved() {
		guard !shown else { return }
		if atEdge(NSEvent.mouseLocation) {
			guard dwell == nil else { return }
			let work = DispatchWorkItem { [weak self] in
				guard let self else { return }
				self.dwell = nil
				if !self.shown && self.atEdge(NSEvent.mouseLocation) { self.open(byKey: false) }
			}
			dwell = work
			DispatchQueue.main.asyncAfter(deadline: .now() + 0.25, execute: work)
		} else {
			dwell?.cancel()
			dwell = nil
		}
	}

	func refresh() { fill(model) }

	// A project folded or unfolded while open: the panel takes the height its list now needs.
	func relayout() {
		guard shown, let s = panel.screen ?? NSScreen.main else { return }
		let (to, from, _) = frames(s)
		shut = from
		panel.setFrame(to, display: true)
		host.frame = clip.bounds
		panel.invalidateShadow()
	}

	func toggle() { if shown { close(animated: true) } else { open(byKey: true) } }

	func open(byKey: Bool) {
		fill(model)
		let p = NSEvent.mouseLocation
		guard let s = NSScreen.screens.first(where: { NSMouseInRect(p, $0.frame, false) }) ?? NSScreen.main else { return }
		let (to, from, inset) = frames(s)
		model.inset = inset
		// Laid out open, then shrunk to where it slides from, so the content keeps its place.
		panel.setFrame(to, display: false)
		host.frame = clip.bounds
		panel.setFrame(from, display: false)
		shut = from
		shown = true
		self.byKey = byKey
		away = nil
		panel.orderFrontRegardless()
		if byKey {
			panel.makeKey()
			model.typing += 1
		}
		NSAnimationContext.runAnimationGroup { c in
			c.duration = 0.2
			c.timingFunction = CAMediaTimingFunction(name: .easeOut)
			panel.animator().setFrame(to, display: true)
		} completionHandler: { [weak self] in self?.panel.invalidateShadow() }
		if !byKey {
			watch = Timer.scheduledTimer(withTimeInterval: 0.1, repeats: true) { [weak self] _ in self?.stillHere() }
		}
	}

	// Opened by the pointer, it closes when the pointer has been away a moment.
	func stillHere() {
		let p = NSEvent.mouseLocation
		if panel.frame.insetBy(dx: -16, dy: -16).contains(p) || atEdge(p) || panel.isKeyWindow {
			away = nil
		} else if let a = away {
			if -a.timeIntervalSinceNow > 0.35 { close(animated: true) }
		} else {
			away = Date()
		}
	}

	func windowDidResignKey(_ note: Notification) { if shown { close(animated: true) } }

	func close(animated: Bool = false) {
		watch?.invalidate()
		watch = nil
		guard shown || !animated else { return }
		if !animated {
			monitors.forEach(NSEvent.removeMonitor)
			monitors = []
			dwell?.cancel()
			shown = false
			panel.orderOut(nil)
			return
		}
		shown = false
		sharedState.clear(from: "panel")      // a Find started here ends here; one started elsewhere stays (AppShared.swift)
		if sharedState.query.isEmpty { model.filter = "" }
		NSAnimationContext.runAnimationGroup { c in
			c.duration = 0.15
			c.timingFunction = CAMediaTimingFunction(name: .easeIn)
			panel.animator().setFrame(shut, display: true)
		} completionHandler: { [weak self] in
			guard let self, !self.shown else { return }
			self.panel.orderOut(nil)
		}
	}
}
