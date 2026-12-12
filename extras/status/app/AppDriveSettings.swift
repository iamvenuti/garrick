// --drive, the commands for the Settings the app draws (tools/app_check_settings.py): feed it a `settings` document as the helper would send it, open the window
// and its sections, press its controls as a screen reader does, set the ones a press cannot reach (a menu, a typed field), post ⌘, as the keyboard does, and read what
// the window holds. A file of its own so that the other drive files, which the cases lay over an older release's app, name nothing only this release has.
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import AppKit
import SwiftUI

extension StatusApp {
	func driveSettings(_ op: String, _ command: [String: Any], _ id: Any) -> Bool {
		let n = nativeSettings
		let m = n.model
		switch op {
		case "settings":
			var said = n.state()
			said["id"] = id
			said["sent"] = m.sent
			said["handed"] = m.handed
			said["opened"] = m.opened
			said["followsPage"] = m.follows
			said["app"] = m.appv.mapValues { $0 is NSNull ? "none" : $0 }
			driveSay(said)
			return true
		case "settingsfeed":
			// A `settings` document as the helper would send it; or, with `off`, the helper gone, so the page's own dialog is back.
			if let frozen = command["frozen"] as? Bool { n.frozen = frozen }
			if let forced = command["forced"] as? Bool { n.forcedOff = forced }
			if command["clear"] as? Bool == true { m.sent = []; m.handed = []; m.opened = [] }
			if command["off"] as? Bool == true { let held = n.frozen; n.frozen = false; n.gone(); n.frozen = held }
			else if let doc = command["doc"] as? [String: Any] { n.feed(doc) }
			else { n.refresh() }
			driveSay(["id": id, "ok": true])
			return true
		case "settingsact":
			let text = command["text"] as? String ?? ""
			switch command["do"] as? String ?? "" {
			case "open": n.open(text.isEmpty ? nil : text)
			case "close": n.window?.performClose(nil)
			case "section": m.section = text
			case "fold": if m.folds.contains(text) { m.folds.remove(text) } else { m.folds.insert(text) }
			case "size":
				guard let w = n.window else { driveSay(["id": id, "error": "no window"]); return true }
				let width = command["width"] as? Double ?? 780, height = command["height"] as? Double ?? 620
				w.setContentSize(NSSize(width: max(width, Double(w.contentMinSize.width)), height: max(height, Double(w.contentMinSize.height))))
				w.appearance = command["dark"] as? Bool == true ? NSAppearance(named: .darkAqua) : NSAppearance(named: .aqua)
				w.contentView?.layoutSubtreeIfNeeded()
				w.displayIfNeeded()
			case "key":
				// ⌘, as the keyboard gives it, to the main window: the menu's key equivalent opens Settings.
				let flags: NSEvent.ModifierFlags = text == "cmd-w" ? [.command] : [.command]
				let char = text == "cmd-w" ? "w" : ","
				let code: UInt16 = text == "cmd-w" ? 13 : 43
				let target = text == "cmd-w" ? (n.window ?? window!) : window!
				for type in [NSEvent.EventType.keyDown, .keyUp] {
					if let e = NSEvent.keyEvent(with: type, location: .zero, modifierFlags: flags, timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: target.windowNumber,
					                            context: nil, characters: char, charactersIgnoringModifiers: char, isARepeat: false, keyCode: code) { NSApp.sendEvent(e) }
				}
			case "type":
				// What a person types into a field, and leaves it there with the keyboard still in it: the field has not ended.
				guard let w = n.window, let field = driveField(w.contentView, command["ident"] as? String ?? "") else { driveSay(["id": id, "error": "no such field"]); return true }
				w.makeFirstResponder(field)
				guard let editor = field.currentEditor() as? NSTextView else { driveSay(["id": id, "error": "no editor"]); return true }
				editor.selectAll(nil)
				editor.insertText(text, replacementRange: editor.selectedRange())
				driveSay(["id": id, "ok": true, "editing": field.currentEditor() != nil, "typing": m.typing]); return true
			case "commit": n.window?.makeFirstResponder(nil)
			case "keyevent":
				// A real key to the recorder field in focus: its code and modifiers (cmd, ctrl, alt, shift).
				guard let w = n.window, let field = driveField(w.contentView, command["ident"] as? String ?? "") else { driveSay(["id": id, "error": "no such field"]); return true }
				w.makeFirstResponder(field)
				let code = command["code"] as? String ?? "KeyK"
				var flags: NSEvent.ModifierFlags = []
				for mod in command["mods"] as? [String] ?? [] {
					switch mod { case "cmd": flags.insert(.command); case "ctrl": flags.insert(.control); case "alt": flags.insert(.option); case "shift": flags.insert(.shift); default: break }
				}
				let vk = UInt16(keyCodes[code] ?? 40)
				if let e = NSEvent.keyEvent(with: .keyDown, location: .zero, modifierFlags: flags, timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: w.windowNumber,
				                            context: nil, characters: "", charactersIgnoringModifiers: "", isARepeat: false, keyCode: vk) { w.sendEvent(e) }
			case "set":
				guard settingsSet(command["control"] as? String ?? "", command["value"]) else { driveSay(["id": id, "error": "no such control"]); return true }
			default: driveSay(["id": id, "error": "unknown action"]); return true
			}
			driveSay(["id": id, "ok": true])
			return true
		case "settingsax":
			// The Settings window as an assistive client reads it (the AX API, as `axtree` does), from the Settings window only, never the page's: each element
			// with an identifier of ours ("set-…"), its role, label, value, state and place. Reads only.
			var items: [[String: Any]] = []
			for k in settingsElements() {
				var item: [String: Any] = ["ident": axText(k, "AXIdentifier"), "role": axText(k, kAXRoleAttribute), "value": axText(k, kAXValueAttribute),
				                           "label": axText(k, kAXDescriptionAttribute).isEmpty ? axText(k, kAXTitleAttribute) : axText(k, kAXDescriptionAttribute)]
				var en: CFTypeRef?
				item["enabled"] = AXUIElementCopyAttributeValue(k, kAXEnabledAttribute as CFString, &en) == .success ? (en as? Bool ?? true) : true
				var pos: CFTypeRef?, size: CFTypeRef?
				var p = CGPoint.zero, z = CGSize.zero
				if AXUIElementCopyAttributeValue(k, kAXPositionAttribute as CFString, &pos) == .success, let pv = pos { AXValueGetValue(pv as! AXValue, .cgPoint, &p) }
				if AXUIElementCopyAttributeValue(k, kAXSizeAttribute as CFString, &size) == .success, let sv = size { AXValueGetValue(sv as! AXValue, .cgSize, &z) }
				item["x"] = Double(p.x); item["y"] = Double(p.y); item["w"] = Double(z.width); item["h"] = Double(z.height)
				items.append(item)
			}
			driveSay(["id": id, "items": items, "trusted": AXIsProcessTrusted(), "open": n.window != nil])
			return true
		case "settingspress":
			// The press a screen reader sends to the control with this identifier; the answer says the error code (0 is none).
			guard let want = command["ident"] as? String else { driveSay(["id": id, "error": "no ident"]); return true }
			guard let hit = settingsElements().first(where: { axText($0, "AXIdentifier") == want }) else { driveSay(["id": id, "error": "no such element"]); return true }
			driveSay(["id": id, "pressed": Int(AXUIElementPerformAction(hit, kAXPressAction as CFString).rawValue)])
			return true
		case "settingsshot":
			// The Settings window as its own views draw it: no screen is read, no permission asked.
			guard let path = command["path"] as? String, let frame = n.window?.contentView?.superview, let rep = frame.bitmapImageRepForCachingDisplay(in: frame.bounds) else {
				driveSay(["id": id, "error": "no snapshot"]); return true
			}
			frame.cacheDisplay(in: frame.bounds, to: rep)
			let png = rep.representation(using: .png, properties: [:])
			driveSay(["id": id, "ok": (try? png?.write(to: URL(fileURLWithPath: path))) != nil])
			return true
		default: return false
		}
	}

	func axDebug(_ w: AXUIElement) -> String {
		var size: CFTypeRef?, ch: CFTypeRef?
		var z = CGSize.zero
		if AXUIElementCopyAttributeValue(w, kAXSizeAttribute as CFString, &size) == .success, let sv = size { AXValueGetValue(sv as! AXValue, .cgSize, &z) }
		let e = AXUIElementCopyAttributeValue(w, kAXChildrenAttribute as CFString, &ch)
		return "\(z) kids=\((ch as? [AXUIElement])?.count ?? -1) err=\(e.rawValue)"
	}

	func axText(_ e: AXUIElement, _ a: String) -> String {
		var v: CFTypeRef?
		guard AXUIElementCopyAttributeValue(e, a as CFString, &v) == .success, let x = v else { return "" }
		return (x as? String) ?? (x as? NSNumber)?.stringValue ?? ""
	}

	// The elements of the Settings window with an identifier of ours, through the AX API. The window is the one whose first group is ours ("app-settings"):
	// the page's window is not walked, as its web area is large.
	func settingsElements() -> [AXUIElement] {
		var found: [AXUIElement] = []
		var wt: CFTypeRef?
		guard AXUIElementCopyAttributeValue(AXUIElementCreateApplication(getpid()), kAXWindowsAttribute as CFString, &wt) == .success, let windows = wt as? [AXUIElement] else { return found }
		func walk(_ e: AXUIElement, _ depth: Int) {
			guard depth < 60, found.count < 4000 else { return }
			var ch: CFTypeRef?
			guard AXUIElementCopyAttributeValue(e, kAXChildrenAttribute as CFString, &ch) == .success, let kids = ch as? [AXUIElement] else { return }
			for k in kids {
				if axText(k, "AXIdentifier").hasPrefix("set-") { found.append(k) }
				walk(k, depth + 1)
			}
		}
		for w in windows {
			var ch: CFTypeRef?
			guard AXUIElementCopyAttributeValue(w, kAXChildrenAttribute as CFString, &ch) == .success, let kids = ch as? [AXUIElement],
			      kids.contains(where: { axText($0, "AXIdentifier") == "app-settings" }) else { continue }
			walk(w, 0)
		}
		return found
	}

	func driveField(_ root: NSView?, _ ident: String) -> NSTextField? {
		guard let root else { return nil }
		if let f = root as? NSTextField, f.accessibilityIdentifier() == ident { return f }
		for v in root.subviews { if let f = driveField(v, ident) { return f } }
		return nil
	}

	// A control a press does not reach: a menu or a typed field is set as its binding sets it, through the model's own method.
	func settingsSet(_ control: String, _ value: Any?) -> Bool {
		let m = nativeSettings.model
		let s = value as? String ?? "", b = value as? Bool ?? false, i = (value as? NSNumber)?.intValue ?? 0
		if control.hasPrefix("desk-agent") { m.setDesk(s); return true }
		if control.hasPrefix("menu-style") { m.tell(["style": s]); return true }
		if control.hasPrefix("menu-dictation") { m.tell(["dictation": s]); return true }
		if control == "menu-login" { m.tell(["login": b]); return true }
		if control == "menu-show" { m.tell(["menubar": b]); return true }
		if control == "menu-ask" { m.setAsk(b); return true }
		if control.hasPrefix("ch-"), control.hasSuffix("-autonomy") { m.setAutonomy(String(control.dropFirst(3).dropLast(9)), s); return true }
		if control.hasPrefix("ch-"), control.hasSuffix("-answers") { m.setAnswers(String(control.dropFirst(3).dropLast(8)), s); return true }
		if control == "n-morning" { m.setMorning(s); return true }
		if control == "n-after" { m.setAfter(i); return true }
		if control == "n-from" { m.setQuietTime("from", s); return true }
		if control == "n-to" { m.setQuietTime("to", s); return true }
		if control == "m-min" { m.setNightlyMin(i); return true }
		if control.hasPrefix("mem-"), control.hasSuffix("-dormant") { m.setMonths(String(control.dropFirst(4).dropLast(8)), "dormant", i); return true }
		if control.hasPrefix("mem-"), control.hasSuffix("-archived") { m.setMonths(String(control.dropFirst(4).dropLast(9)), "archived", i); return true }
		if control.hasPrefix("zone-color-") { m.setZone(String(control.dropFirst(11)), "color", s); return true }
		if control.hasPrefix("zone-icon-") { m.setZone(String(control.dropFirst(10)), "icon", s); return true }
		if control.hasPrefix("graph-color-") { m.setGraph(String(control.dropFirst(12)), s); return true }
		if control == "graph-place" { m.setPlace(s); return true }
		if control == "rel-every" { m.setRelease(every: Int(s) ?? i); return true }
		if control == "remote-adapter" { m.adapter = s; return true }
		if control == "remote-url" { m.remoteUrl = s; return true }
		if control == "role-name" { m.pickName = s; return true }
		if control == "role-server" { m.pickServer = s; return true }
		return false
	}
}
