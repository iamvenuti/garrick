// The menu's hotkey and the Ask box's: registered with Carbon, set from Settings.
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import AppKit
import Carbon.HIToolbox
import IOKit.pwr_mgt
import ServiceManagement
import SwiftUI
import UniformTypeIdentifiers
import UserNotifications
import WebKit

// The same key and modifiers, whatever the label says.
func sameKey(_ a: [String: Any]?, _ b: [String: Any]?) -> Bool {
	guard let a, let b, let code = a["code"] as? String, code == b["code"] as? String else { return false }
	return Set(a["mods"] as? [String] ?? []) == Set(b["mods"] as? [String] ?? [])
}

// The Ask box's hotkey as things stand: the one set, none, or ⌘G.
func askSpec() -> [String: Any]? {
	if let set = defaults.dictionary(forKey: kAskHotkey) { return set["code"] == nil ? nil : set }
	return sameKey(defaults.dictionary(forKey: kHotkey), askDefault) ? nil : askDefault
}

// A key as a menu item's key equivalent, so File › Ask Garrick… shows it.
func keyEquivalent(_ spec: [String: Any]?) -> (String, NSEvent.ModifierFlags) {
	guard let spec, let code = spec["code"] as? String else { return ("", []) }
	let marks = ["Minus": "-", "Equal": "=", "BracketLeft": "[", "BracketRight": "]", "Backslash": "\\", "Semicolon": ";",
	             "Quote": "'", "Comma": ",", "Period": ".", "Slash": "/", "Backquote": "`", "Space": " "]
	var key = marks[code] ?? ""
	if code.hasPrefix("Key") || code.hasPrefix("Digit") { key = String(code.dropFirst(code.hasPrefix("Key") ? 3 : 5)).lowercased() }
	if code.hasPrefix("F"), let n = Int(code.dropFirst()), let f = UnicodeScalar(NSF1FunctionKey + n - 1) { key = String(Character(f)) }
	var mods: NSEvent.ModifierFlags = []
	for m in spec["mods"] as? [String] ?? [] {
		switch m {
		case "cmd": mods.insert(.command)
		case "alt": mods.insert(.option)
		case "ctrl": mods.insert(.control)
		case "shift": mods.insert(.shift)
		default: break
		}
	}
	return (key, mods)
}

extension StatusApp {
	// Whether macOS would let this app take the key now: taken and let go at once.
	func available(_ spec: [String: Any]) -> OSStatus {
		var ref: EventHotKeyRef?
		let status = register(spec, 9, &ref)
		if let ref { UnregisterEventHotKey(ref) }
		return status
	}

	func applyHotKeys() {
		if let old = hotKey { UnregisterEventHotKey(old); hotKey = nil }
		keySpec = nil
		if !recording && !checking, let spec = defaults.dictionary(forKey: kHotkey), spec["code"] != nil,
		   register(spec, 1, &hotKey) == noErr {
			keySpec = spec
		}
		syncAskKey()
	}

	// A key from a field in Settings: saved and taken, or refused, with why
	// said under the field and in the toast.
	func setKey(_ store: String, _ field: String, _ spec: [String: Any]?) {
		let menu = store == kHotkey
		let other = menu ? (defaults.dictionary(forKey: kAskHotkey).flatMap { $0["code"] == nil ? nil : $0 }) : defaults.dictionary(forKey: kHotkey)
		let label = spec?["label"] as? String ?? "That"
		var refusal: String?
		if let spec {
			if sameKey(spec, other) {
				refusal = "\(label) is already the \(menu ? "Ask" : "menu's") hotkey. Clear it there, or pick another."
			} else {
				let status = available(spec)
				if status == OSStatus(eventHotKeyExistsErr) {
					refusal = "Another app already uses \(label). Try another."
				} else if status != noErr {
					refusal = "macOS does not let an app take \(label). Use ⌘ or ⌃ with the key."
				}
			}
		}
		if let refusal {
			keySaid[field] = refusal
			toast(refusal)
			return
		}
		keySaid[field] = nil
		let gaveWay = menu && sameKey(spec, askDefault) && defaults.object(forKey: kAskHotkey) == nil
		defaults.set(spec ?? [:], forKey: store)          // an empty key: none, which for the Ask box is not ⌘G
		if menu && spec == nil { defaults.removeObject(forKey: kHotkey) }
		applyHotKeys()
		if menu {
			toast(spec == nil ? "No hotkey for the menu." : "\(label) opens the menu from any app."
			      + (gaveWay ? " The Ask box has no hotkey now; set one under Ask hotkey." : ""))
		} else {
			toast(spec == nil ? "No hotkey for the Ask box." : "\(label) opens the Ask box from any app" + (askOn() ? (askCannot().map { ". " + $0 } ?? ".") : ", once Ask is on in Settings."))
		}
	}

	// One handler for both hot keys; the key's id says which was pressed.
	func listenForHotKeys() {
		guard hotKeyHandler == nil else { return }
		var pressed = EventTypeSpec(eventClass: OSType(kEventClassKeyboard), eventKind: UInt32(kEventHotKeyPressed))
		InstallEventHandler(GetApplicationEventTarget(), { _, event, _ in
			var key = EventHotKeyID()
			GetEventParameter(event, EventParamName(kEventParamDirectObject), EventParamType(typeEventHotKeyID), nil,
			                  MemoryLayout<EventHotKeyID>.size, nil, &key)
			let which = key.id
			DispatchQueue.main.async { (NSApp.delegate as? StatusApp)?.hotKeyPressed(which) }
			return noErr
		}, 1, &pressed, nil, &hotKeyHandler)
	}

	// The Ask box's key, held from any app while Ask is on and can run, as
	// File › Ask Garrick… shows it with the window in front. Checked at launch
	// and at every load of the page, so switching Ask needs no restart. The first time the app holds the key
	// it says so once, with where to change it (#528): ⌘G stops being Find Next in the apps that use it.
	// A key another app already holds this way is left to it.
	func syncAskKey() {
		let wanted = askReady() && !checking && !recording ? askSpec() : nil
		let (key, mods) = keyEquivalent(recording ? nil : askSpec())
		askMenuItem?.keyEquivalent = key
		askMenuItem?.keyEquivalentModifierMask = mods
		if sameKey(wanted, askKeySpec) && (askKey != nil) == (wanted != nil) { return }
		if let ask = askKey { UnregisterEventHotKey(ask); askKey = nil }
		askKeySpec = nil
		guard let wanted else { return }
		if register(wanted, 2, &askKey) == noErr {
			askKeySpec = wanted
			tellAskKey(wanted)
		} else { askKey = nil }
	}

	// One notice, the first time this app holds the Ask key: which key it took, what that stops, and where
	// to change it. Kept in the app's own defaults, so it is not said again; a toast, which comes as a
	// notification too when the window is out of sight.
	func tellAskKey(_ spec: [String: Any]) {
		guard !defaults.bool(forKey: kAskKeyTold), !checking else { return }
		defaults.set(true, forKey: kAskKeyTold)
		let label = spec["label"] as? String ?? "The Ask hotkey"
		// A moment later, so a launch has its page loaded and its window up to show it in.
		DispatchQueue.main.asyncAfter(deadline: .now() + 2) { [weak self] in
			self?.toast("\(label) now opens the Ask box from any app, so other apps lose it, Find Next included. Change the key, or switch Ask off, in Settings under Menu bar.")
		}
	}

	// The Ask hotkey opens the Ask box. The hotkey opens the panel with the cursor in its
	// field, or the icon's menu with the cursor in its own: both find and ask.
	func hotKeyPressed(_ which: UInt32) {
		if which == 2 { return showAsk() }     // the one window, brought forward with the exchange it holds
		if let panel = edgePanel {
			if askReady() && !panel.shown { askCall(["warm"]) { _ in } }
			panel.toggle()
		} else if let button = statusItem?.button {
			if askReady() { askCall(["warm"]) { _ in } }
			button.performClick(nil)
		} else { showWindow() }
	}
}
