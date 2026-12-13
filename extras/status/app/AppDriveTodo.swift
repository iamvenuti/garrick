// --drive, the commands for the Todo tab's Threaded view (tools/app_check_todo.py): fold a project, put its fold back to the default, and say where the view drew
// each heading and line.
// A file of its own so that the other drive files, which the cases lay over an older release's app, name nothing only this release has.
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import AppKit
import SwiftUI

extension StatusApp {
	func driveTodo(_ op: String, _ command: [String: Any], _ id: Any) -> Bool {
		guard op == "todofold" || op == "todomarks" || op == "todoax" || op == "todoshot" else { return false }
		if op == "todoshot" {
			// The tab as its own views draw it (the pane, not the web view): no screen is read, no permission asked.
			guard let n = nativeTodo, let path = command["path"] as? String, let rep = n.pane.bitmapImageRepForCachingDisplay(in: n.pane.bounds) else { driveSay(["id": id, "error": "no snapshot"]); return true }
			n.pane.cacheDisplay(in: n.pane.bounds, to: rep)
			driveSay(["id": id, "ok": (try? rep.representation(using: .png, properties: [:])?.write(to: URL(fileURLWithPath: path))) != nil])
			return true
		}
		if op == "todoax" {
			// The controls of the tab with an identifier of ours ("todo-…"), as the accessibility tree of the tab's own views has them, with their role and value: what a screen reader
			// is offered. Read in the app, from the pane's views; no permission is asked.
			guard nativeTodo != nil else { driveSay(["id": id, "error": "no tab"]); return true }
			var found: [[String: Any]] = []
			var wt: CFTypeRef?
			if AXUIElementCopyAttributeValue(AXUIElementCreateApplication(getpid()), kAXWindowsAttribute as CFString, &wt) == .success, let windows = wt as? [AXUIElement] {
				func walk(_ e: AXUIElement, _ depth: Int) {
					guard depth < 60, found.count < 600 else { return }
					var ch: CFTypeRef?
					guard AXUIElementCopyAttributeValue(e, kAXChildrenAttribute as CFString, &ch) == .success, let kids = ch as? [AXUIElement] else { return }
					for k in kids {
						let ident = axText(k, "AXIdentifier")
						if ident.hasPrefix("todo-") {
							found.append(["ident": ident, "role": axText(k, kAXRoleAttribute), "value": axText(k, kAXValueAttribute), "label": axText(k, kAXDescriptionAttribute)])
						}
						walk(k, depth + 1)
					}
				}
				for w in windows { walk(w, 0) }
			}
			driveSay(["id": id, "items": found])
			return true
		}
		if op == "todomarks" {
			// Where each heading, line and second line is, from the top of the window's content, and the words it drew; `scroll` is the list's own viewport.
			guard let n = nativeTodo, let content = window.contentView else { driveSay(["id": id, "error": "no tab"]); return true }
			let origin = content.convert(n.pane.bounds, from: n.pane)
			let top = content.isFlipped ? origin.minY : content.bounds.height - origin.maxY
			driveSay(["id": id, "height": Double(content.bounds.height), "width": Double(content.bounds.width), "marks": n.todo.marks.map { (k, v) in
				["ident": k, "top": Double(top + v.rect.minY), "left": Double(origin.minX + v.rect.minX), "width": Double(v.rect.width), "height": Double(v.rect.height), "text": v.text] as [String: Any] }])
			return true
		}
		guard let todo = nativeTodo?.todo else { driveSay(["id": id, "error": "no tab"]); return true }
		let zone = command["zone"] as? String ?? "", project = command["project"] as? String ?? ""
		switch command["do"] as? String ?? "" {
		case "toggle": todo.fold(zone, project)                 // a click on a project's chevron or its name
		case "clear": todo.fold(zone, project, clear: true)     // the default again: open, no key kept
		case "show": todo.set(filter: command["value"] as? String ?? "all")     // the Show picker: all, late or nodate
		case "threaded", "flat": todo.set(threaded: command["do"] as? String == "threaded")     // the Threaded or the Flat view, as the picker sets it
		default: driveSay(["id": id, "error": "unknown action"]); return true
		}
		driveSay(["id": id, "ok": true, "folds": todo.folded.sorted()])
		return true
	}
}
