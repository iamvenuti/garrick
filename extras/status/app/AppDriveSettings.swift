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
		case "restart":
			// What About says of the build on disk, what would hold a quit, and whether a case says Ask's window is open (a driven app never shows it).
			if let open = command["askopen"] as? Bool { driveAskOpen = open }
			if command["turn"] as? Bool == true { askTurns.append(AskTurn(request: "A question")) }      // added, never set anew: only New conversation clears it
			if let dialog = command["dialog"] as? Bool, let window {          // a sheet on the window, as a dialog of the app's is
				if dialog { window.beginSheet(NSPanel(contentRect: NSRect(x: 0, y: 0, width: 200, height: 80), styleMask: [.titled], backing: .buffered, defer: false)) } else { window.attachedSheet.map { window.endSheet($0) } }
			}
			driveSay(["id": id, "line": restartModel.line, "said": restartModel.said, "held": restartHeld() ?? "", "restarts": restartModel.restarts])
			return true
		case "dictation":
			// The permission's words for the version a case names (#946), the line in the Ask box and the button that opens the pane. Nothing is opened.
			if let v = command["version"] as? String {
				let n = v.split(separator: ".").compactMap { Int($0) }
				paneVersion = OperatingSystemVersion(majorVersion: n.first ?? 0, minorVersion: n.count > 1 ? n[1] : 0, patchVersion: n.count > 2 ? n[2] : 0)
			}
			if command["clear"] as? Bool == true { panesOpened = []; keySaid["dictation"] = nil }
			if command["missing"] as? Bool == true {
				keySaid["dictation"] = dictationAllow()
				if askPanel == nil { showAsk() }
				askPermit(dictationMissing())
				nativeSettings.model.appv = appState()
			}
			if command["press"] as? Bool == true { (askPermitRow?.arrangedSubviews.last as? NSButton)?.performClick(nil) }
			// The design gate's picture of the Ask box's line: the box, never shown, drawn into a PNG at the width named, light or dark.
			if let path = command["shot"] as? String, let p = askPanel, let content = p.contentView {
				p.appearance = NSAppearance(named: command["dark"] as? Bool == true ? .darkAqua : .aqua)
				askWidthHeld.constant = CGFloat(command["width"] as? Double ?? 640)
				p.setContentSize(NSSize(width: askWidthHeld.constant, height: content.fittingSize.height))
				askFit()
				content.layoutSubtreeIfNeeded()
				if let rep = content.bitmapImageRepForCachingDisplay(in: content.bounds) {
					content.cacheDisplay(in: content.bounds, to: rep)
					try? rep.representation(using: .png, properties: [:])?.write(to: URL(fileURLWithPath: path))
				}
			}
			driveSay(["id": id, "pane": controlPaneName(), "missing": dictationMissing(), "allow": dictationAllow(), "opened": panesOpened,
			          "line": askPermitRow?.isHidden == false ? askPermitText.stringValue : ""])
			return true
		case "settings":
			var said = n.state()
			said["id"] = id
			said["sent"] = m.sent
			said["handed"] = m.handed
			said["opened"] = m.opened
			said["follows"] = m.follows
			said["resets"] = m.resets
			said["inFlight"] = m.flying?.request ?? NSNull()
			said["waiting"] = m.waiting.map { $0.request }
			var kept = m.appv.mapValues { $0 is NSNull ? "none" : $0 }
			kept["recording"] = recording
			said["app"] = kept
			driveSay(said)
			return true
		case "settingsfeed":
			// A `settings` document as the helper would send it; or, with `off`, the helper gone, so the page's own dialog is back.
			if let frozen = command["frozen"] as? Bool { n.frozen = frozen }
			if let forced = command["forced"] as? Bool { n.forcedOff = forced }
			if command["clear"] as? Bool == true { m.sent = []; m.handed = []; m.opened = [] }
			if let folds = command["folds"] as? [String] { m.folds = Set(folds) }                // the folds that are open, as a person left them
			if let hold = command["hold"] as? Bool { m.hold = hold; if !hold { m.abandon() } }
			if command["off"] as? Bool == true { let held = n.frozen; n.frozen = false; n.gone(); n.frozen = held }
			else if let doc = command["doc"] as? [String: Any] { n.feed(doc); showMenu(composeMenu()) }      // the lists follow Settings' launchers, as the helper's document does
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
			case "focus":
				// The keyboard goes to the field with this identifier, as a click on it does.
				guard let w = n.window, let field = driveField(w.contentView, command["ident"] as? String ?? "") else { driveSay(["id": id, "error": "no such field"]); return true }
				w.makeFirstResponder(field)
			case "resign":
				// The window stops being the key window: what its delegate does then (a shortcut field stops recording and the app's hot keys come back).
				if let w = n.window { n.windowDidResignKey(Notification(name: NSWindow.didResignKeyNotification, object: w)) }
			case "becomekey":
				// The window becomes the key window again: what its delegate does then (no shortcut field records again by itself).
				if let w = n.window { n.windowDidBecomeKey(Notification(name: NSWindow.didBecomeKeyNotification, object: w)) }
			case "clickfield":
				// Send the click only to this scratch window. Its hit test decides who gets it.
				guard let w = n.window, let field = driveField(w.contentView, command["ident"] as? String ?? "") else { driveSay(["id": id, "error": "no such field"]); return true }
				field.scrollToVisible(field.bounds)
				w.contentView?.layoutSubtreeIfNeeded()
				let at = field.convert(NSPoint(x: field.bounds.midX, y: field.bounds.midY), to: nil)
				for type in [NSEvent.EventType.leftMouseDown, .leftMouseUp] {
					if let e = NSEvent.mouseEvent(with: type, location: at, modifierFlags: [], timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: w.windowNumber,
					                              context: nil, eventNumber: 1, clickCount: 1, pressure: type == .leftMouseDown ? 1 : 0) { w.sendEvent(e) }
				}
				driveSay(["id": id, "focused": w.firstResponder === field]); return true
			case "clickaway":
				// A click on the window's blank space, at the foot of the sidebar, sent only to this scratch window.
				guard let w = n.window else { driveSay(["id": id, "error": "no window"]); return true }
				for type in [NSEvent.EventType.leftMouseDown, .leftMouseUp] {
					if let e = NSEvent.mouseEvent(with: type, location: NSPoint(x: 60, y: 30), modifierFlags: [], timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: w.windowNumber,
					                              context: nil, eventNumber: 2, clickCount: 1, pressure: type == .leftMouseDown ? 1 : 0) { w.sendEvent(e) }
				}
			case "keyevent", "windowkey":
				// keyevent targets a field directly. windowkey leaves focus where the click put it.
				guard let w = n.window else { driveSay(["id": id, "error": "no window"]); return true }
				if command["do"] as? String == "keyevent" {
					guard let field = driveField(w.contentView, command["ident"] as? String ?? "") else { driveSay(["id": id, "error": "no such field"]); return true }
					w.makeFirstResponder(field)
				}
				let code = command["code"] as? String ?? "KeyK"
				var flags: NSEvent.ModifierFlags = []
				for mod in command["mods"] as? [String] ?? [] {
					switch mod { case "cmd": flags.insert(.command); case "ctrl": flags.insert(.control); case "alt": flags.insert(.option); case "shift": flags.insert(.shift); default: break }
				}
				let vk = UInt16(code == "Escape" ? 53 : keyCodes[code] ?? 40)          // 53: kVK_Escape, which keyCodes has no name for
				if let e = NSEvent.keyEvent(with: .keyDown, location: .zero, modifierFlags: flags, timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: w.windowNumber,
				                            context: nil, characters: "", charactersIgnoringModifiers: "", isARepeat: false, keyCode: vk) { w.sendEvent(e) }
				// What the field named by `shows` reads at once after the key, before the window has drawn again (L9).
				if let shown = command["shows"] as? String { driveSay(["id": id, "ok": true, "shows": driveField(w.contentView, shown)?.stringValue ?? NSNull()]); return true }
			case "set":
			// A menu is chosen and a field is typed in through the control itself, as a person does: the model is not called.
			guard let w = n.window else { driveSay(["id": id, "error": "no window"]); return true }
			let ident = "set-" + (command["control"] as? String ?? "")
			if let title = command["title"] as? String {
			guard let pop = drivePopup(w.contentView, ident) else { driveSay(["id": id, "error": "no such menu", "views": driveViews(w.contentView)]); return true }
			guard pop.itemTitles.contains(title) else { driveSay(["id": id, "error": "no such choice", "titles": pop.itemTitles]); return true }
			pop.selectItem(withTitle: title)
			if let action = pop.action { NSApp.sendAction(action, to: pop.target, from: pop) }
			} else {
			guard let field = driveField(w.contentView, ident) else { driveSay(["id": id, "error": "no such field", "views": driveViews(w.contentView)]); return true }
			w.makeFirstResponder(field)
			guard let editor = field.currentEditor() as? NSTextView else { driveSay(["id": id, "error": "no editor"]); return true }
			editor.selectAll(nil)
			let typed: String = (command["value"] as? String) ?? (command["value"] as? NSNumber)?.stringValue ?? ""
			editor.insertText(typed, replacementRange: editor.selectedRange())
			if command["stay"] as? Bool != true { w.makeFirstResponder(nil) }          // `stay`: the field keeps the keyboard, as while a person types
			}
			case "leave": n.window?.makeFirstResponder(nil)                              // what Return or a click elsewhere does to a field: its editing ends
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
			// The window's content area, in the same coordinates (the top left of the main screen), so that a case can hold every element inside it.
			var win: [String: Double] = [:]
			if let w = n.window, let main = NSScreen.screens.first {
				let r = w.convertToScreen(w.contentLayoutRect)
				win = ["x": Double(r.minX), "y": Double(main.frame.height - r.maxY), "w": Double(r.width), "h": Double(r.height)]
			}
			driveSay(["id": id, "items": items, "trusted": true, "open": n.window != nil, "win": win])
			return true
		case "settingstree":
			var lines: [String] = []
			var wt: CFTypeRef?
			let err = AXUIElementCopyAttributeValue(AXUIElementCreateApplication(getpid()), kAXWindowsAttribute as CFString, &wt)
			lines.append("err=\(err.rawValue) windows=\((wt as? [AXUIElement])?.count ?? -1) nsWindows=\(NSApp.windows.map { "\($0.identifier?.rawValue ?? "?"):\($0.isVisible)" })")
			for w in (wt as? [AXUIElement] ?? []).prefix(4) {
				var ch: CFTypeRef?
				let e = AXUIElementCopyAttributeValue(w, kAXChildrenAttribute as CFString, &ch)
				let kids = (ch as? [AXUIElement]) ?? []
				lines.append("window role=\(axText(w, kAXRoleAttribute)) title=\(axText(w, kAXTitleAttribute)) err=\(e.rawValue) kids=" + kids.prefix(6).map { axText($0, kAXRoleAttribute) + ":" + axText($0, "AXIdentifier") }.joined(separator: ","))
			}
			driveSay(["id": id, "tree": lines])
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

	func drivePopup(_ root: NSView?, _ ident: String) -> NSPopUpButton? {
		guard let root else { return nil }
		if let p = root as? NSPopUpButton, p.accessibilityIdentifier() == ident { return p }
		for v in root.subviews { if let p = drivePopup(v, ident) { return p } }
		return nil
	}

	// What the window's views are called, when a case names one that is not there: the class and identifier of each control.
	func driveViews(_ root: NSView?) -> [String] {
		guard let root else { return [] }
		var out: [String] = []
		if root is NSControl || root is NSPopUpButton { out.append("\(type(of: root)):\(root.accessibilityIdentifier()):\(root.accessibilityLabel() ?? "")") }
		for v in root.subviews { out += driveViews(v) }
		return out
	}

	func driveField(_ root: NSView?, _ ident: String) -> NSTextField? {
		guard let root else { return nil }
		if let f = root as? NSTextField, f.accessibilityIdentifier() == ident { return f }
		for v in root.subviews { if let f = driveField(v, ident) { return f } }
		return nil
	}
}
