// --drive, the commands for the Context queue the app draws (tools/app_check_context.py): feed it a `context` document as the helper would send it, read what it
// holds, and act as a person does at it (open a place, press an answer, type in a field, skip, close). A file of its own so that the other drive files, which the
// cases lay over an older release's app, name nothing only this release has.
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import AppKit
import SwiftUI

extension StatusApp {
	func driveContext(_ op: String, _ command: [String: Any], _ id: Any) -> Bool {
		switch op {
		case "context":
			var said = nativeTodo?.context.state() ?? ["enabled": false]
			said["id"] = id
			said["changeCount"] = NSPasteboard.general.changeCount         // read only: a case sees whether anything wrote the clipboard
			said["toast"] = sharedState.feedback.sentence
			driveSay(said)
			return true
		case "contextfeed":
			// A `context` document as the helper would send it; or, with `off`, the helper gone, so the page's own queue is back.
			guard let n = nativeTodo?.context else { driveSay(["id": id, "error": "no queue"]); return true }
			if let frozen = command["frozen"] as? Bool { n.frozen = frozen }
			if command["forced"] as? Bool == true { n.forcedOff = true }
			if command["forced"] as? Bool == false { n.forcedOff = false }
			if let none = command["noAssistant"] as? Bool { n.driveNoAssistant = none }
			if let wait = command["unreadableWait"] as? Double { n.model.unreadableWait = wait }
			if let wait = command["notReadWait"] as? Double { n.notReadWait = wait }
			if command["off"] as? Bool == true { let held = n.frozen; n.frozen = false; n.gone(); n.frozen = held }
			else if command["helperGone"] as? Bool == true { let held = n.frozen; n.frozen = false; nativeTodo?.helperGone(); n.frozen = held }
			else if let doc = command["doc"] as? [String: Any] { n.feed(doc) }
			else { n.refresh() }
			driveSay(["id": id, "ok": true])
			return true
		case "contextact":
			guard let n = nativeTodo?.context else { driveSay(["id": id, "error": "no queue"]); return true }
			let m = n.model
			let text = command["text"] as? String ?? ""
			switch command["do"] as? String ?? "" {
			case "open": m.open(command["scope"] as? String ?? "")
			case "checkNow":
				n.driveRealCheck = command["real"] as? Bool == true
				m.checkPressed()
				n.driveRealCheck = false
			case "checkAnswer": m.checkAnswered(finished: command["finished"] as? Bool == true)
			case "close": m.close()
			case "focus":
				// The keyboard goes to the question's own field (`field`), the free line (`free`) or the queue itself (`pane`), as a click or Tab would put it.
				func fields(_ v: NSView) -> [NSTextField] { (v as? NSTextField).map { [$0] } ?? [] + v.subviews.flatMap { fields($0) } }
				let all = fields(n.pane)
				let want = text == "free" ? "ctx-free" : "ctx-field"
				// The pane's hosting view alone takes the keyboard from a field, but leaves SwiftUI's focus where the last render put it, or nowhere: a click
				// on the queue focuses it too. So the queue asks for the keyboard again after it, as userBack() does, in that order.
				if text == "pane" { window.makeFirstResponder(n.pane); m.focusTick += 1; m.redraw() }
				else if text == "picker" {
					func pickers(_ v: NSView) -> [NSDatePicker] { (v as? NSDatePicker).map { [$0] } ?? [] + v.subviews.flatMap { pickers($0) } }
					guard let p = pickers(n.pane).first else { driveSay(["id": id, "error": "no day picker"]); return true }
					window.makeFirstResponder(p)
					driveSay(["id": id, "ok": true, "picker": window.firstResponder is NSDatePicker, "typing": window.firstResponder is NSTextView]); return true
				}
				else if let f = all.first(where: { $0.accessibilityIdentifier() == want }) ?? (text == "free" ? all.last : all.first) { window.makeFirstResponder(f) }
				else { driveSay(["id": id, "error": "no such field", "n": all.count]); return true }
				driveSay(["id": id, "ok": true, "typing": window.firstResponder is NSTextView]); return true
			case "keys":
				// Real key events, as the keyboard gives them: a key-down and a key-up in the window's queue for each character; "\r" is Return.
				let codes: [Character: UInt16] = ["1": 18, "2": 19, "3": 20, "4": 21, "5": 23, "6": 22, "7": 26, "8": 28, "9": 25, "\r": 36]
				var at = 0.0
				for ch in text {
					guard let code = codes[ch] else { continue }
					for type in [NSEvent.EventType.keyDown, .keyUp] {
						DispatchQueue.main.asyncAfter(deadline: .now() + at) {
							if let e = NSEvent.keyEvent(with: type, location: .zero, modifierFlags: [], timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: self.window.windowNumber,
							                            context: nil, characters: String(ch), charactersIgnoringModifiers: String(ch), isARepeat: false, keyCode: code) { NSApp.postEvent(e, atStart: false) }
						}
						at += 0.05
					}
				}
				driveSay(["id": id, "ok": true, "after": at]); return true
			case "key": if !m.key(text) { driveSay(["id": id, "error": "no key"]); return true }
			case "reset": m.reset()
			case "chosen": m.chosen()                       // what a click on the queue does
			case "nokeyboard": window.makeFirstResponder(nil)                // nothing in the window has the keyboard
			case "windowkey": NotificationCenter.default.post(name: NSWindow.didBecomeKeyNotification, object: window)      // as when it becomes the key window; it is not brought to the front
			case "loweropen": m.lowerOpen.insert(text); m.redraw()      // a list of the lower part opened, as a click on its line (P7c): `text` is "kept:<scope>", "small" or "tidied"
			case "small":                                   // a button of a row of the closed line (#970): `key` is the row, `answer` the button
				guard let row = m.smallShown.first(where: { $0.id == command["key"] as? String }), let choice = row.choices.first(where: { $0.id == command["answer"] as? String }) else {
					driveSay(["id": id, "error": "no such row"]); return true
				}
				m.smallPress(row, choice)
			case "draft":                                   // Compare on a row of Drafts to settle (#994): `key` is the row
				guard let d = m.drafts.rows.first(where: { $0.id == command["key"] as? String }) else { driveSay(["id": id, "error": "no such draft"]); return true }
				m.draftOpen(d)
			case "draftpress":                              // a button of the settle screen, only when it is drawn
				guard m.draftChoices.contains(where: { $0.id == text }) else { driveSay(["id": id, "error": "no such button", "choices": m.draftChoices.map { $0.id }]); return true }
				m.draftPress(text)
			case "draftundo": m.draftUndo()
			case "scroll":                                  // what scrolls in the tab, put at `at` of its way (0 the top, 1 the end); `room` is that way, 0 when all is in view
				var best: NSScrollView?
				func room(_ s: NSScrollView) -> CGFloat { (s.documentView?.frame.height ?? 0) - s.contentView.bounds.height }
				func find(_ v: NSView) { if let s = v as? NSScrollView, room(s) > (best.map(room) ?? 0) { best = s }; v.subviews.forEach(find) }
				find(n.pane)
				guard let sc = best, let doc = sc.documentView else { driveSay(["id": id, "ok": true, "room": 0]); return true }
				let y = room(sc) * CGFloat(command["at"] as? Double ?? 0)
				sc.contentView.scroll(to: NSPoint(x: 0, y: doc.isFlipped ? y : room(sc) - y))
				sc.reflectScrolledClipView(sc.contentView)
				let f = sc.convert(sc.bounds, to: nil), whole = window.contentView?.bounds.height ?? 0
				driveSay(["id": id, "ok": true, "room": Double(room(sc)), "top": Double(whole - f.maxY), "height": Double(f.height), "bar": sc.hasVerticalScroller]); return true
			case "draftclose": m.draftClose()
			case "kept": m.keptCheck(text)                  // the kept check result's stamp, as the `check` document says it
			case "copyheld": m.copyHeldPhrase(text)         // the button on the held words
			case "dismissheld": m.dismissHeld(text)
			case "goon": if let s = m.nextScope() { m.goOn(s.scope) } else { driveSay(["id": id, "error": "no next place"]); return true }
			case "press":
				guard let q = m.currentQuestion else { driveSay(["id": id, "error": "no question"]); return true }
				let wanted = command["answer"] as? String ?? ""
				// What a press does is what the button does: an answer that is not drawn (a gate, a refusal) cannot be pressed.
				guard let row = m.rows(m.effective(q)).first(where: { $0.id == wanted && $0.kind != .field && $0.kind != .free }), row.visible, row.enabled else {
					driveSay(["id": id, "error": "no such answer", "rows": m.rows(m.effective(q)).filter { $0.visible }.map { $0.id }]); return true
				}
				m.press(q, answer: wanted)
			case "field": if let q = m.currentQuestion { m.field[q.gk] = text }
			case "submit": if let q = m.currentQuestion { m.answerWords(m.effective(q)) }
			case "free": if let q = m.currentQuestion { m.free[q.gk] = text }
			case "submitfree": if let q = m.currentQuestion { m.answerFree(m.effective(q)) }
			case "day":
				if let q = m.currentQuestion {
					let f = DateFormatter()
					f.locale = Locale(identifier: "en_US_POSIX")
					f.dateFormat = "yyyy-MM-dd"
					m.day[q.gk] = f.date(from: text)
				}
			case "skip":
				guard let q = m.currentQuestion, m.skipShown.contains(q.gk) else { driveSay(["id": id, "error": "no skip shown"]); return true }
				m.skipIt(q)
			case "try": if let q = m.currentQuestion { m.tryAgain(q) }
			case "undo": m.undo()
			case "pick": m.pick(text)                       // a row of a group's list (AppContextGroups.swift)
			case "unpick": m.unpick()
			case "show": m.showLast()
			default: driveSay(["id": id, "error": "unknown action"]); return true
			}
			m.redraw()
			driveSay(["id": id, "ok": true])
			return true
		default: return false
		}
	}
}
