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
		case "hover", "unhover", "tap", "focus", "escape", "cardhover", "cardleave":
			// What a person does at a row (its id from `zone`, `project` and `thread`, or `key` for a result of Find, or `work` for a row of Your work): the pointer on it
			// (`hover`) or off it (`unhover`), which only light it; a click on it (`tap`); Space or Return (`focus`); Escape; and the pointer on or off its card.
			var rowId = command["key"] as? String ?? ""
			if let w = command["work"] as? String { rowId = threads.cardId(work: WorkRow(id: w)) }
			let noRow = ["cardhover", "cardleave", "escape"].contains(command["do"] as? String ?? "")
			if rowId.isEmpty && !noRow {
				let thread = command["thread"] as? String ?? ""
				guard let z = threads.zones.first(where: { $0.name == zone }) else { driveSay(["id": id, "error": "no such zone"]); return true }
				if thread.isEmpty, let u = threads.units(z, parked: false).first(where: { $0.project == project }), !u.own { rowId = threads.cardId(u, held: false) }
				else if let r = z.rows.first(where: { $0.project == project && ($0.thread == thread || (thread.isEmpty && $0.own)) }) { rowId = r.id }
				else { driveSay(["id": id, "error": "no such row"]); return true }
			}
			switch command["do"] as? String ?? "" {
			case "hover": threads.rowHover(rowId, true)
			case "unhover": threads.rowHover(rowId, false)
			case "tap": threads.rowClick(rowId)
			case "focus": threads.focused(rowId)
			case "escape": threads.escape()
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
			// The press and the release are 60 ms apart, as a hand's are: a tap gesture on a row that holds its own buttons waits for the release of a press it saw.
			for (type, number) in [(NSEvent.EventType.leftMouseDown, 1), (.leftMouseUp, 2)] {
				DispatchQueue.main.asyncAfter(deadline: .now() + (number == 1 ? 0 : 0.06)) {
					if let e = NSEvent.mouseEvent(with: type, location: at, modifierFlags: [], timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: self.window.windowNumber,
					                              context: nil, eventNumber: number, clickCount: 1, pressure: type == .leftMouseDown ? 1 : 0) { NSApp.postEvent(e, atStart: false) }
				}
			}
			driveSay(["id": id, "ok": true, "taps": before]); return true
		case "escapekey":
			// The Escape key as the keyboard gives it: a key-down and a key-up in the window's queue, which the app's own event loop takes, so a monitor of key presses sees it.
			for (type, number) in [(NSEvent.EventType.keyDown, 1), (.keyUp, 2)] {
				DispatchQueue.main.asyncAfter(deadline: .now() + (number == 1 ? 0 : 0.05)) {
					if let e = NSEvent.keyEvent(with: type, location: .zero, modifierFlags: [], timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: self.window.windowNumber,
					                            context: nil, characters: "\u{1b}", charactersIgnoringModifiers: "\u{1b}", isARepeat: false, keyCode: 53) { NSApp.postEvent(e, atStart: false) }
				}
			}
			driveSay(["id": id, "ok": true]); return true
		case "taps":
			// How often a chip's button took a click, what windows the app has besides its own (a card or a list that is drawn as a window of its own), and whether a
			// day picker has the keyboard.
			driveSay(["id": id, "taps": n.work.chipTaps, "picker": window.firstResponder is NSDatePicker, "windows": NSApp.windows.filter { $0.isVisible && $0 !== window }.map { "\(type(of: $0))" },
			          "all": NSApp.windows.map { "\(type(of: $0)) visible=\($0.isVisible) \($0.frame)" }]); return true
		case "menu", "ways":
			// What a row's chevron menu holds (`menu`): the entries the row's card lists, in one list, with the button's word and tooltip; or its ways to open
			// (`ways`): the words, whether each is the default and the app whose icon it draws. A row is a thread (`thread`), a project, or a row of Your work (`work`).
			let thread = command["thread"] as? String ?? ""
			var info: ThreadCardInfo?
			if let w = command["work"] as? String, let r = n.work.rows.first(where: { $0.id == w }) { info = threads.card(work: r) }
			else {
				guard let z = threads.zones.first(where: { $0.name == zone }) else { driveSay(["id": id, "error": "no such zone"]); return true }
				let held = command["held"] as? Bool == true
				if thread.isEmpty, let u = threads.units(z, parked: held).first(where: { $0.project == project && !$0.own }) { threads.loadOffers(zone, project); info = threads.card(u, held: held) }
				else if let r = z.rows.first(where: { $0.project == project && ($0.thread == thread || (thread.isEmpty && $0.own)) }) { info = threads.card(r) }
			}
			guard let info else { driveSay(["id": id, "error": "no such row"]); return true }
			if command["do"] as? String == "menu" {
				driveSay(["id": id, "entries": info.entryWords(), "resume": info.resumeWay?.k ?? NSNull(), "open": info.openWay?.k ?? NSNull(), "resumeHelp": info.resumeHelp, "openHelp": info.openHelp, "card": info.lines(),
				          "step": info.step, "stepNone": info.stepNone])
			} else {
				driveSay(["id": id, "ways": info.ways.map { ["label": $0.label, "title": $0.title, "default": $0.isDefault, "k": $0.k, "app": $0.app ?? NSNull()] as [String: Any] }])
			}
			return true
		case "buttons":
			// What *Resume* and *Open* run on each row, by row (`Project/Thread`, or `Project` for a project's own row), as "claude,note"; and each project's days.
			var out: [String: String] = [:], days: [String: String] = [:]
			func pair(_ c: ThreadCardInfo) -> String { (c.resumeWay?.k ?? "") + "," + (c.openWay?.k ?? "") }
			for z in threads.zones where z.name == zone {
				for held in [false, true] {
					for u in threads.units(z, parked: held) {
						if u.own, let r = u.rows.first { out[u.project + "/" + r.thread] = pair(threads.card(r)); continue }
						threads.loadOffers(zone, u.project)
						out[u.project] = pair(threads.card(u, held: held))
						days[u.project] = threads.daysSaid(u.newest)
						for r in u.rows { out[u.project + "/" + r.thread] = pair(threads.card(r)) }
					}
				}
			}
			driveSay(["id": id, "buttons": out, "days": days])
			return true
		case "press":
			// *Resume* or *Open* (`which`) pressed on a row, named as `menu` names one: the press its button makes. The press is recorded; nothing opens.
			let thread = command["thread"] as? String ?? "", open = command["which"] as? String == "open"
			guard let z = threads.zones.first(where: { $0.name == zone }) else { driveSay(["id": id, "error": "no such zone"]); return true }
			if thread.isEmpty, let u = threads.units(z, parked: false).first(where: { $0.project == project && !$0.own }) {
				let c = threads.card(u, held: false); threads.press(u, open ? c.openWay : c.resumeWay)
			} else if let r = z.rows.first(where: { $0.project == project && ($0.thread == thread || (thread.isEmpty && $0.own)) }) {
				let c = threads.card(r); threads.press(r, open ? c.openWay : c.resumeWay)
			} else { driveSay(["id": id, "error": "no such row"]); return true }
		case "findescape":
			// Escape in the find field as its editor has it: the field's editor is sent cancelOperation:, the command the key is bound to. No key event is posted.
			func field(_ v: NSView) -> NSTextField? {
				if let t = v as? NSTextField, t.isEditable, t.accessibilityIdentifier() == "overview-find" { return t }
				return v.subviews.lazy.compactMap(field).first
			}
			guard let pane = n.pane, let t = field(pane), window.makeFirstResponder(t), let editor = t.currentEditor() else { driveSay(["id": id, "error": "no find field"]); return true }
			editor.doCommand(by: #selector(NSResponder.cancelOperation(_:)))
			driveSay(["id": id, "ok": true, "editor": "\(type(of: editor))", "query": threads.query]); return true
		case "find":
			threads.search(command["text"] as? String ?? "")
		case "findclear":
			threads.clearFind()
		case "offers":
			// What the page's card offers a project, as the app's card reads it (a case without that project on the page sets it).
			threads.pinned.insert(zone + "\u{1}" + project)
			threads.offers[zone + "\u{1}" + project] = command["value"] as? [String] ?? []
		case "zonelook":
			// A zone heading's look, as the app has read it from Settings › Look (0.92.0): the colour's name and the SF Symbol, or none.
			let look = threads.zoneLooks[zone]
			driveSay(["id": id, "colour": look?.colour ?? NSNull(), "symbol": look?.symbol ?? NSNull(), "looks": threads.zoneLooks.count])
			return true
		case "offersread":
			// What the app holds for a project's layout switch, and how often the page has finished loading since the app began to watch it (0.92.0). Asks nothing.
			let key = zone + "\u{1}" + project
			driveSay(["id": id, "held": threads.offers[key] != nil, "value": threads.offers[key] ?? []])
			return true
		case "offersreset":
			// The project as a row not yet drawn leaves it: nothing held, and not pinned by a case.
			threads.pinned.remove(zone + "\u{1}" + project)
			threads.offers[zone + "\u{1}" + project] = nil
		case "offersask":
			threads.loadOffers(zone, project)
		case "zonefold":
			// A click on a zone's chevron or its name; with `value` true or false, the zone folded or opened as it is set.
			if let v = command["value"] as? Bool { threads.setZone(zone, folded: v) } else { threads.foldZone(zone) }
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
