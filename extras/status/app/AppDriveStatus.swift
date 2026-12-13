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
			if command["clear"] as? Bool == true { m.sent = []; m.busy = [] }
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
			case "run": m.press(["verb": "run", "job": text])
			case "fix":
				// The Fix button of the finding at index `text`: the request the document gives it, as the click sends it.
				let findings = m.check?["findings"] as? [[String: Any]] ?? []
				guard let i = Int(text), findings.indices.contains(i), let request = findings[i]["request"] as? [String: Any] else { driveSay(["id": id, "error": "no Fix"]); return true }
				m.press(request)
			case "open": m.toggle(text)
			case "only": m.attention = command["on"] as? Bool ?? !m.attention
			case "fold": m.fold(text)
			case "answer":
				// The reply to the request of a job or a finding, as page_action.py gives it.
				let request = command["request"] as? [String: Any] ?? [:]
				n.replied(request, command["reply"] as? [String: Any] ?? ["ok": true])
			default: driveSay(["id": id, "error": "unknown action"]); return true
			}
			driveSay(["id": id, "ok": true, "open": m.open.sorted(), "busy": m.busy.sorted()])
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
}
