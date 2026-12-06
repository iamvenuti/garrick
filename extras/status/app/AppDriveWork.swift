// --drive, the commands for what a person does on a row of Your work or the Threads card (tools/app_check.py): fold a project, open a row's chip or hover
// card, tick a line. A file of its own so that the other drive files, which the cases lay over an older release's app, name nothing only this release has.
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import AppKit
import SwiftUI

extension StatusApp {
	func driveWork(_ op: String, _ command: [String: Any], _ id: Any) -> Bool {
		guard op == "rowact" else { return false }
		guard let n = nativeTodo?.nativeWork else { driveSay(["id": id, "error": "no list"]); return true }
		let threads = n.threads
		let zone = command["zone"] as? String ?? "", project = command["project"] as? String ?? ""
		switch command["do"] as? String ?? "" {
		case "fold":
			// A click on a project's chevron or its name: `held` is the Parked fold's.
			let held = command["held"] as? Bool == true
			guard let z = threads.zones.first(where: { $0.name == zone }),
			      let u = threads.units(z, parked: held).first(where: { $0.project == project }) else { driveSay(["id": id, "error": "no such project"]); return true }
			threads.fold(u, held: held)
		case "hover", "unhover", "focus", "cardhover", "cardleave":
			// What the pointer does over a row (its id from `zone`, `project` and `thread`, or `key` for a result of Find), over its card, and the keyboard's focus.
			var rowId = command["key"] as? String ?? ""
			if let w = command["work"] as? String { rowId = threads.cardId(work: WorkRow(id: w)) }
			let overCard = ["cardhover", "cardleave"].contains(command["do"] as? String ?? "")
			if rowId.isEmpty && !overCard {
				let thread = command["thread"] as? String ?? ""
				guard let z = threads.zones.first(where: { $0.name == zone }) else { driveSay(["id": id, "error": "no such zone"]); return true }
				if thread.isEmpty, let u = threads.units(z, parked: false).first(where: { $0.project == project }), !u.own { rowId = threads.cardId(u, held: false) }
				else if let r = z.rows.first(where: { $0.project == project && ($0.thread == thread || (thread.isEmpty && $0.own)) }) { rowId = r.id }
				else { driveSay(["id": id, "error": "no such row"]); return true }
			}
			switch command["do"] as? String ?? "" {
			case "hover": threads.rowHover(rowId, true)
			case "unhover": threads.rowHover(rowId, false)
			case "focus": threads.focused(rowId)
			case "cardhover": threads.cardHover(true)
			default: threads.cardHover(false)
			}
			driveSay(["id": id, "ok": true, "row": rowId])
			return true
		case "click":
			// A real click, as AppKit has it from the mouse: a mouse-down and a mouse-up in the window's queue at the middle of a view the Overview reports (`ident`).
			// The app's own event loop takes them, so a transient popover that watches for a press outside it sees this one.
			guard let r = n.overview.frames[command["ident"] as? String ?? ""], let content = window.contentView, let pane = n.pane else { driveSay(["id": id, "error": "no such view"]); return true }
			let origin = content.convert(pane.bounds, from: pane)
			let y = content.isFlipped ? origin.minY + r.midY : origin.maxY - r.midY
			let at = content.convert(NSPoint(x: origin.minX + r.midX, y: y), to: nil)
			let before = n.work.chipTaps
			for (type, number) in [(NSEvent.EventType.leftMouseDown, 1), (.leftMouseUp, 2)] {
				if let e = NSEvent.mouseEvent(with: type, location: at, modifierFlags: [], timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: window.windowNumber,
				                              context: nil, eventNumber: number, clickCount: 1, pressure: type == .leftMouseDown ? 1 : 0) { NSApp.postEvent(e, atStart: false) }
			}
			driveSay(["id": id, "ok": true, "taps": before]); return true
		case "taps":
			// How often a chip's button took a click, and what windows the app has besides its own (a card or a list that is drawn as a window of its own).
			driveSay(["id": id, "taps": n.work.chipTaps, "windows": NSApp.windows.filter { $0.isVisible && $0 !== window }.map { "\(type(of: $0))" },
			          "all": NSApp.windows.map { "\(type(of: $0)) visible=\($0.isVisible) \($0.frame)" }]); return true
		case "more", "ways":
			// What a row's More menu holds (`more`), or its Resume menu (`ways`): its words, whether each is the default, and the app whose icon it draws.
			let thread = command["thread"] as? String ?? ""
			guard let z = threads.zones.first(where: { $0.name == zone }) else { driveSay(["id": id, "error": "no such zone"]); return true }
			let unit = thread.isEmpty ? threads.units(z, parked: false).first(where: { $0.project == project && !$0.own }) : nil
			let row = z.rows.first(where: { $0.project == project && ($0.thread == thread || (thread.isEmpty && $0.own)) })
			if command["do"] as? String == "more" {
				if let unit { threads.loadOffers(zone, project); driveSay(["id": id, "items": threads.moreItems(unit).map { $0.label }]) }
				else if let row { driveSay(["id": id, "items": threads.moreItems(row).map { $0.label }]) }
				else { driveSay(["id": id, "error": "no such row"]) }
			} else {
				let list: [OpenWay] = row.map { threads.ways?(threads.request($0)) ?? [] } ?? (unit.map { threads.ways?(threads.request($0)) ?? [] } ?? [])
				driveSay(["id": id, "ways": list.map { ["label": $0.label, "title": $0.title, "default": $0.isDefault, "k": $0.k, "app": $0.app ?? NSNull()] as [String: Any] }])
			}
			return true
		case "offers":
			// What the page's card offers a project, as the app's card reads it (a case without that project on the page sets it).
			threads.pinned.insert(zone + "\u{1}" + project)
			threads.offers[zone + "\u{1}" + project] = command["value"] as? [String] ?? []
		case "foldset":
			// A fold set open or closed, or its key taken away (no `value`): a case starts and ends with the page's default.
			threads.setFold(zone: zone, project: project, held: command["held"] as? Bool == true, open: command["value"] as? Bool)
		case "tick":
			// A tick in a chip's list: the line whose text holds `text`, in a row of Your work.
			let want = command["text"] as? String ?? ""
			guard let a = n.work.rows.flatMap({ $0.actions }).first(where: { $0.text.contains(want) }) else { driveSay(["id": id, "error": "no such line"]); return true }
			n.work.tick?(a)
		case "list":
			// What a chip's list says for a row of Your work (`row` is its id): the chip's words and tooltip, then the list's head and each line.
			guard let r = n.work.rows.first(where: { $0.id == (command["row"] as? String ?? "") }) else { driveSay(["id": id, "error": "no such row"]); return true }
			let lines = r.actions.map { ["text": todoSplit($0.text).text, "meta": todoListMeta($0, today: n.work.today), "late": $0.late, "done": n.work.ticked($0)] as [String: Any] }
			driveSay(["id": id, "chip": "todo \(r.chipN)", "late": r.chipLate, "tip": r.chipTip, "head": todoListHead(r.actions), "lines": lines, "said": n.work.said?() ?? ""])
			return true
		default: driveSay(["id": id, "error": "unknown action"]); return true
		}
		driveSay(["id": id, "ok": true])
		return true
	}
}
