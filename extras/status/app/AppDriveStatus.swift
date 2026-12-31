// --drive, the commands for the Status tab the app draws (tools/app_check_status.py): feed it a `status` document as the helper would send it, choose the tab, press *Run now* and
// *Fix* as a click does, open a job's panel, and say what the tab holds and where each named view is drawn (for a name that wraps, or a view the window cuts).
// A file of its own so that the other drive files, which the cases lay over an older release's app, name nothing only this release has.
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import AppKit
import SwiftUI

extension StatusApp {
	func driveStatus(_ op: String, _ command: [String: Any], _ id: Any) -> Bool {
		let n = nativeStatus
		let m = n.model
		switch op {
		case "status":
			var said = n.state()
			said["id"] = id
			driveSay(said)
			return true
		case "statusfeed":
			// A `status` document as the helper would send it; or, with `off`, the helper gone, so the page's own tab is back.
			if let frozen = command["frozen"] as? Bool { n.frozen = frozen }
			if let forced = command["forced"] as? Bool { n.forcedOff = forced }
			if let tab = command["contextTab"] as? Bool { n.tabOverride = tab }
			if let on = command["everything"] as? Bool { m.everything = on }        // the switch as a start left it: kept in the app's settings, as a press leaves it
			if let words = command["badge"] as? String { n.badgeHeld = true; m.badge = (words.isEmpty ? "" : "1", words) }          // the tab's number, as a case has it
			if command["clear"] as? Bool == true {
				m.sent = []; m.busy = []; m.revealed = []; m.everything = false; m.led = []; n.badgeHeld = false; m.open = []; m.shut = []; n.tabOverride = nil
				m.opened = []; m.clipboard = []; m.changes = []; m.copied = ""; m.checkNotRun = false; m.notRunSince = 0; m.noLock = ""; m.doc = [:]
			}
			if let ran = command["duties"] as? [String: Any] { n.duties(ran) }          // the helper's answer to the request for the duties
			if command["off"] as? Bool == true { let held = n.frozen; n.frozen = false; n.gone(); n.frozen = held }
			else if let doc = command["doc"] as? [String: Any] { n.feed(doc) }
			else { n.refresh() }
			driveSay(["id": id, "ok": true])
			return true
		case "statusact":
			let text = command["text"] as? String ?? ""
			switch command["do"] as? String ?? "" {
			case "tab":
				nativeTodo?.tabs.selected = "status"
				nativeTodo?.reshow()
			case "run":
				// Only a job whose row has *Run now*: the model is pressed with the row's own request, never one the drive makes up.
				let rows = m.rows("garrick") + m.rows("yours")
				guard let request = rows.first(where: { $0.stName == text })?["run"] as? [String: Any] else { driveSay(["id": id, "error": "no Run now"]); return true }
				m.press(request)
			case "fix":
				// The Fix button of the finding at index `text`: the request the document gives it, as the click sends it.
				let findings = m.check?["findings"] as? [[String: Any]] ?? []
				guard let i = Int(text), findings.indices.contains(i), let request = findings[i]["request"] as? [String: Any] else { driveSay(["id": id, "error": "no Fix"]); return true }
				m.press(request)
			case "lead": m.lead(text)
			case "leave":
				nativeTodo?.tabs.selected = "overview"
				nativeTodo?.reshow()
			case "open": m.toggle(text)
			case "fold": m.fold(text)
			case "answer":
				// The reply to the request of a job or a finding, as page_action.py gives it.
				let request = command["request"] as? [String: Any] ?? [:]
				n.replied(request, command["reply"] as? [String: Any] ?? ["ok": true])
			default: driveSay(["id": id, "error": "unknown action"]); return true
			}
			driveSay(["id": id, "ok": true, "open": m.open.sorted(), "busy": m.busy.sorted()])
			return true
		case "statusax":
			// The controls of the Status pane as the accessibility tree has them: identifier, role, value, label, whether each is enabled.
			var items: [[String: Any]] = []
			for k in statusElements() {
				var en: CFTypeRef?
				items.append(["ident": axText(k, "AXIdentifier"), "role": axText(k, kAXRoleAttribute), "value": axText(k, kAXValueAttribute),
				              "label": axText(k, kAXDescriptionAttribute).isEmpty ? axText(k, kAXTitleAttribute) : axText(k, kAXDescriptionAttribute),
				              "enabled": AXUIElementCopyAttributeValue(k, kAXEnabledAttribute as CFString, &en) == .success ? (en as? Bool ?? true) : true])
			}
			driveSay(["id": id, "items": items, "trusted": !items.isEmpty])         // no controls found: the tree was not readable (no accessibility trust, or the pane is not drawn)
			return true
		case "statuspress":
			// The press a screen reader sends to the control with this identifier: *Run now*, *Fix*, a job's name, the switch, *Show both*. The answer says the error code (0 is none).
			guard let want = command["ident"] as? String else { driveSay(["id": id, "error": "no ident"]); return true }
			guard let hit = statusElements().first(where: { axText($0, "AXIdentifier") == want }) else { driveSay(["id": id, "error": "no such element"]); return true }
			driveSay(["id": id, "pressed": Int(AXUIElementPerformAction(hit, kAXPressAction as CFString).rawValue)])
			return true
		case "statusshot":
			// The pane as its own views draw it, saved as a picture: the cases read the colour of an icon from it (no screen is read, no permission asked).
			guard let path = command["path"] as? String, n.enabled || !n.pane.isHidden, let rep = n.pane.bitmapImageRepForCachingDisplay(in: n.pane.bounds) else { driveSay(["id": id, "error": "no tab"]); return true }
			n.pane.layoutSubtreeIfNeeded()
			n.pane.cacheDisplay(in: n.pane.bounds, to: rep)
			driveSay(["id": id, "ok": (try? rep.representation(using: .png, properties: [:])?.write(to: URL(fileURLWithPath: path))) != nil,
			          "width": Double(n.pane.bounds.width), "height": Double(n.pane.bounds.height), "pixels": rep.pixelsWide])
			return true
		case "statusmarks":
			// Where each named view is, in the pane's own coordinates (the top is the top of the scrolled content), and the words it drew.
			guard n.enabled || !n.pane.isHidden else { driveSay(["id": id, "error": "no tab"]); return true }
			n.pane.layoutSubtreeIfNeeded()
			driveSay(["id": id, "width": Double(n.pane.bounds.width), "height": Double(n.pane.bounds.height), "marks": m.marks.map { (k, v) in
				["ident": k, "top": Double(v.rect.minY), "left": Double(v.rect.minX), "width": Double(v.rect.width), "height": Double(v.rect.height), "text": v.text] as [String: Any] }])
			return true
		default: return false
		}
	}

	// The controls of the Status pane with an identifier of ours, through the AX API: the walk starts at the group named "app-status" and never goes into a web area.
	func statusElements() -> [AXUIElement] {
		var found: [AXUIElement] = []
		var wt: CFTypeRef?
		guard AXUIElementCopyAttributeValue(AXUIElementCreateApplication(getpid()), kAXWindowsAttribute as CFString, &wt) == .success, let windows = wt as? [AXUIElement] else { return found }
		func collect(_ e: AXUIElement, _ depth: Int) {
			guard depth < 60, found.count < 4000 else { return }
			var ch: CFTypeRef?
			guard AXUIElementCopyAttributeValue(e, kAXChildrenAttribute as CFString, &ch) == .success, let kids = ch as? [AXUIElement] else { return }
			for k in kids {
				if axText(k, "AXIdentifier").hasPrefix("status-") { found.append(k) }
				collect(k, depth + 1)
			}
		}
		func find(_ e: AXUIElement, _ depth: Int) -> Bool {
			guard depth < 12 else { return false }
			if axText(e, "AXIdentifier") == "app-status" { collect(e, 0); return true }
			if axText(e, kAXRoleAttribute) == "AXWebArea" { return false }
			var ch: CFTypeRef?
			guard AXUIElementCopyAttributeValue(e, kAXChildrenAttribute as CFString, &ch) == .success, let kids = ch as? [AXUIElement] else { return false }
			return kids.contains { find($0, depth + 1) }
		}
		for w in windows where find(w, 0) { break }
		return found
	}
}
