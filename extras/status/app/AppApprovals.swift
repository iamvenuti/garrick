// An action of a session that Garrick drives, waiting for the owner's yes, at the top of the Ask box (#1018).
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import AppKit
import SwiftUI

// Read while the Ask box is open, through page_action.py as every control is, and answered the same way. One action shows at a time, the oldest first, with its
// exact text whole. After the action on show changes, its buttons rest for a moment: a second click meant for the one before releases nothing.
final class ApprovalModel: ObservableObject {
	@Published var rows: [[String: Any]] = []
	@Published var said = ""
	private var whose = ""                    // the session that `said` is about, and its zone
	@Published var resting = false
	@Published var sending = ""               // the approval whose answer is on its way
	var changed: () -> Void = {}
	var send: ([String: Any]) -> Void = { _ in }
	var rest = 1.0
	@Published var full: CGFloat = 0          // how tall the exact text is, as drawn
	private var turns = 0

	var first: [String: Any]? { rows.first }
	func word(_ key: String) -> String { first?[key] as? String ?? "" }
	var shown: Bool { !rows.isEmpty || !said.isEmpty }
	var ready: Bool { !resting && sending.isEmpty && !word("approval").isEmpty && !word("digest").isEmpty }
	var more: String { rows.count < 2 ? "" : rows.count == 2 ? "1 more waits after this one." : String(rows.count - 1) + " more wait after this one." }
	var why: String { word("why") }
	// What became of the one before, with its session's name in front.
	var saidLine: String { said.isEmpty ? "" : (first == nil ? "" : "The one before, ") + whose + ": " + said }
	var minutes: String {
		let n = first?["minutes"] as? Int ?? 0
		return "With no answer it does not run. " + (n == 1 ? "1 minute left." : String(n) + " minutes left.")
	}

	// As many lines as the text is likely to take, from two to nine; the rest scrolls, and `scroll` says so.
	var tall: CGFloat {
		let lines = word("exact").split(separator: "\n", omittingEmptySubsequences: false).reduce(0) { $0 + 1 + $1.count / 60 }
		return CGFloat(min(max(lines, 2), 9)) * 17 + 18
	}
	var scroll: String {
		guard first != nil, full > tall + 1 else { return "" }
		let n = word("exact").split(separator: "\n", omittingEmptySubsequences: false).count
		return n == 1 ? "1 long line. Scroll to read it all." : String(n) + " lines. Scroll to read them all."
	}

	func heard(_ request: [String: Any], _ out: [String: Any]) {
		let answered = request["action"] as? String == "approval"
		if answered { sending = "" }
		let before = word("approval"), now = out["approvals"] as? [[String: Any]] ?? (answered ? rows : [])
		let next = now.first?["approval"] as? String ?? ""
		if answered { said = out["say"] as? String ?? "" }
		else if !before.isEmpty, !now.contains(where: { $0["approval"] as? String == before }), sending != before {
			let ended = out["ended"] as? [String: Any]                 // only for the very action this box had on show
			let known = ended?["approval"] as? String == before ? ended?["say"] as? String ?? "" : ""
			said = known.isEmpty ? "Garrick does not know whether it ran." : known
		}
		if !before.isEmpty, !said.isEmpty, next != before { whose = word("name") + " in " + word("zone") }
		if next != before, !next.isEmpty, !before.isEmpty {
			resting = true
			turns += 1
			let mine = turns
			DispatchQueue.main.asyncAfter(deadline: .now() + rest) { [weak self] in if self?.turns == mine { self?.resting = false } }
		}
		rows = now
		changed()
	}

	func answer(_ yes: Bool) {
		guard ready else { return }
		sending = word("approval")
		said = ""
		changed()
		send(["verb": "remote", "action": "approval", "session": word("session"), "approval": sending, "digest": word("digest"), "on": yes])
	}

	func forget() { rows = []; said = ""; sending = ""; resting = false }
}
let approvalModel = ApprovalModel()

struct ApprovalHeight: PreferenceKey {
	static var defaultValue: CGFloat = 0
	static func reduce(value: inout CGFloat, nextValue: () -> CGFloat) { value = max(value, nextValue()) }
}

struct ApprovalView: View {
	@ObservedObject var m: ApprovalModel
	var body: some View {
		VStack(alignment: .leading, spacing: 8) {
			if !m.said.isEmpty { small(m.saidLine, "approval-said") }
			if m.first != nil {
				Text(verbatim: m.word("name") + " in " + m.word("zone") + " wants to " + m.word("what") + ".").font(.headline)
					.fixedSize(horizontal: false, vertical: true).accessibilityIdentifier("approval-what")
				if !m.scroll.isEmpty { small(m.scroll, "approval-scroll") }
				ScrollView([.vertical]) {
					Text(verbatim: m.word("exact")).font(.system(.body, design: .monospaced)).textSelection(.enabled)
						.frame(maxWidth: .infinity, alignment: .leading).fixedSize(horizontal: false, vertical: true).padding(8).accessibilityIdentifier("approval-exact")
						.background(GeometryReader { g in Color.clear.preference(key: ApprovalHeight.self, value: g.size.height) })
				}
				.onPreferenceChange(ApprovalHeight.self) { m.full = $0 }
				.frame(height: m.tall).background(Color(nsColor: .textBackgroundColor)).overlay(RoundedRectangle(cornerRadius: 5).stroke(Color(nsColor: .separatorColor)))
				if !m.word("means").isEmpty { small(m.word("means"), "approval-means", .primary) }
				if !m.why.isEmpty { small(m.why, "approval-why") }
				small(m.minutes, "approval-minutes")
				HStack(spacing: 8) {
					Button("Yes, this once") { m.answer(true) }.disabled(!m.ready).accessibilityIdentifier("approval-yes")
					Button { m.answer(false) } label: { ZStack { Text("Yes, this once").hidden(); Text("No") } }.accessibilityLabel("No").disabled(!m.ready).accessibilityIdentifier("approval-no")
					if !m.more.isEmpty { small(m.more, "approval-more") }
				}
			}
		}
		.frame(maxWidth: .infinity, alignment: .leading).accessibilityElement(children: .contain).accessibilityIdentifier("approval")
	}
	func small(_ text: String, _ id: String, _ ink: Color = PageMeasure.soft) -> some View {
		Text(verbatim: text).font(.callout).foregroundColor(ink).fixedSize(horizontal: false, vertical: true).accessibilityIdentifier(id)
	}
}

extension StatusApp {
	func approvalsStart() {
		approvalModel.send = { q in workActions.act(q, say: "", lines: nil) }
		approvalModel.changed = { [weak self] in self?.approvalsShow() }
		approvalsRead()
		approvalTimer?.invalidate()
		approvalTimer = driving ? nil : Timer.scheduledTimer(withTimeInterval: 5, repeats: true) { [weak self] _ in self?.approvalsTick() }
	}

	// Only while the box is on screen: closed, nothing is read, and what it showed is not kept.
	func approvalsTick() {
		guard askPanel?.isVisible == true else {
			approvalTimer?.invalidate()
			approvalTimer = nil
			approvalModel.forget()
			return approvalsShow()
		}
		approvalsRead()
	}

	func approvalsRead() {
		guard approvalModel.sending.isEmpty else { return }
		var ask: [String: Any] = ["verb": "remote", "action": "approvals"]
		for key in ["session", "approval", "digest"] where approvalModel.first != nil { ask[key] = approvalModel.word(key) }     // the one on show: how it ended, if it has
		workActions.act(ask, say: "", lines: nil)
	}

	func approvalsShow() {
		askApproval?.isHidden = !approvalModel.shown
		DispatchQueue.main.async { [weak self] in if self?.askPanel != nil { self?.askFit() } }
	}

	// The reply to a read or an answer; false for every other request.
	func approvalsHeard(_ request: [String: Any], _ said: [String: Any]) -> Bool {
		guard request["verb"] as? String == "remote", ["approvals", "approval"].contains(request["action"] as? String ?? "") else { return false }
		approvalModel.heard(request, said)
		return true
	}

	// --drive: `feed` is a reply as page_action.py gives it, `press` one of the two buttons, `shot` a picture of the box.
	func driveApprovals(_ op: String, _ command: [String: Any], _ id: Any) -> Bool {
		guard op == "approvals" else { return false }
		if askPanel == nil { showAsk() } else if command["read"] as? Bool == true { approvalsRead() }
		if let feed = command["feed"] as? [[String: Any]] { approvalModel.heard(["verb": "remote", "action": command["answered"] as? Bool == true ? "approval" : "approvals"], ["ok": true, "approvals": feed, "say": command["say"] as? String ?? "", "ended": command["ended"] as? [String: Any] ?? [:]]) }
		if let press = command["press"] as? String { approvalModel.answer(press == "yes") }
		if let path = command["shot"] as? String, let p = askPanel, let content = p.contentView {
			p.appearance = NSAppearance(named: command["dark"] as? Bool == true ? .darkAqua : .aqua)
			askWidthHeld.constant = CGFloat(command["width"] as? Double ?? 640)
			p.setContentSize(NSSize(width: askWidthHeld.constant, height: content.fittingSize.height))
			askFit()
			content.layoutSubtreeIfNeeded()
			if let rep = content.bitmapImageRepForCachingDisplay(in: content.bounds) {
				if let g = NSGraphicsContext(bitmapImageRep: rep) {          // the window's own ground, which the view does not draw
					NSGraphicsContext.saveGraphicsState()
					NSGraphicsContext.current = g
					p.effectiveAppearance.performAsCurrentDrawingAppearance { NSColor.windowBackgroundColor.setFill(); content.bounds.fill() }
					NSGraphicsContext.restoreGraphicsState()
				}
				content.cacheDisplay(in: content.bounds, to: rep)
				try? rep.representation(using: .png, properties: [:])?.write(to: URL(fileURLWithPath: path))
			}
		}
		let m = approvalModel
		driveSay(["id": id, "hidden": askApproval?.isHidden ?? true, "what": m.first == nil ? "" : m.word("name") + " in " + m.word("zone") + " wants to " + m.word("what") + ".", "exact": m.word("exact"),
		          "why": m.why, "means": m.word("means"), "scroll": m.scroll, "minutes": m.first == nil ? "" : m.minutes, "more": m.more, "said": m.saidLine, "ready": m.ready, "count": m.rows.count,
		          "height": Double(askApproval?.fittingSize.height ?? 0)])
		return true
	}
}
