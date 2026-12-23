// Dictation after the Ask box opens: macOS's own, or the key another tool listens for.
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import AppKit
import Carbon.HIToolbox
import IOKit.pwr_mgt
import ServiceManagement
import SwiftUI
import UniformTypeIdentifiers
import UserNotifications
import WebKit

enum Dictation: String { case off, macos, fn, fn2, key }

func savedDictation() -> Dictation { defaults.string(forKey: kDictation).flatMap(Dictation.init) ?? .off }

// The permission to press a key, named as the running macOS names it (#946). macOS 27.3 calls it System & App Protection Override and keeps
// Accessibility for another list (https://support.apple.com/en-us/149699). A version nobody has checked keeps Accessibility, and the button
// opens the pane whatever its name is.
var paneVersion = ProcessInfo.processInfo.operatingSystemVersion        // --drive sets it, for the cases
func controlPaneName(_ v: OperatingSystemVersion = paneVersion) -> String {
	v.majorVersion == 27 && v.minorVersion == 3 ? "System & App Protection Override" : "Accessibility"
}
func dictationMissing() -> String {
	"Garrick cannot press your dictation key. The permission may belong to an earlier build of Garrick. In System Settings › Privacy & Security › \(controlPaneName()), remove Garrick with the minus button, then allow it again."
}
func dictationAllow() -> String {          // the row's button names System Settings, so the long 27.3 name is said without it and the line stays short
	let pane = controlPaneName()
	return "Allow Garrick in \(pane == "Accessibility" ? "System Settings › " : "")Privacy & Security › \(pane), so it can press the key."
}

// The pane of that permission: the anchor macOS has had since it was Accessibility, under the pane's old identifier, which macOS 13 on still answers.
let controlPaneURL = "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility"
var panesOpened: [String] = []          // --drive: what a press would have opened
func openControlPane() {
	if driving { panesOpened.append(controlPaneURL); return }
	if let url = URL(string: controlPaneURL) { NSWorkspace.shared.open(url) }
}

// Fn as the keyboard sends it: not a key going down and up, but the Fn flag set
// on key code 63 and cleared 80 ms later. Posted at the HID tap, so a tool that
// watches the keyboard sees it as it sees the real key.
func tapFn() {
	func flags(_ down: Bool) {
		guard let e = CGEvent(keyboardEventSource: CGEventSource(stateID: .hidSystemState), virtualKey: 63, keyDown: down) else { return }
		e.type = .flagsChanged
		e.flags = down ? .maskSecondaryFn : []
		e.post(tap: .cghidEventTap)
	}
	flags(true)
	DispatchQueue.main.asyncAfter(deadline: .now() + 0.08) { flags(false) }
}

// A recorded shortcut, pressed and let go with its modifiers held, at the same tap.
func press(_ spec: [String: Any]) {
	guard let code = spec["code"] as? String, let vk = keyCodes[code] else { return }
	var mods: CGEventFlags = []
	for m in spec["mods"] as? [String] ?? [] {
		switch m {
		case "cmd": mods.insert(.maskCommand)
		case "alt": mods.insert(.maskAlternate)
		case "ctrl": mods.insert(.maskControl)
		case "shift": mods.insert(.maskShift)
		default: break
		}
	}
	let source = CGEventSource(stateID: .hidSystemState)
	for down in [true, false] {
		guard let e = CGEvent(keyboardEventSource: source, virtualKey: CGKeyCode(vk), keyDown: down) else { return }
		e.flags = mods
		e.post(tap: .cghidEventTap)
	}
}

extension StatusApp {
	// Started once the box has opened with the cursor in its field, so the words
	// land there, and only then: a second press of the Ask hotkey on an open box
	// would stop a tool that toggles. macOS Dictation starts through the action
	// behind Edit › Start Dictation, which needs nothing; another tool through its
	// own key, posted where the keyboard's own events come in, which needs the
	// Accessibility permission. Stopping it is the tool's, as is where it pastes:
	// a tool that pastes with ⌘V reaches the field through Edit › Paste.
	func startDictation() {
		let mode = savedDictation()
		askPermit("")
		guard mode != .off else { return }
		if checking { return heard.append("dictation:" + mode.rawValue) }
		if mode != .macos && !AXIsProcessTrusted() {
			askPermit(dictationMissing())          // in the box too, where you are looking, with the button
			return toast(dictationMissing())
		}
		DispatchQueue.main.asyncAfter(deadline: .now() + 0.15) { [weak self] in
			guard self?.askPanel?.isKeyWindow == true else { return }   // closed meanwhile: the words would go elsewhere
			switch mode {
			case .macos: NSApp.sendAction(Selector(("startDictation:")), to: NSApp, from: nil)
			case .fn: tapFn()
			case .fn2: tapFn(); DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) { tapFn() }
			case .key: if let spec = defaults.dictionary(forKey: kDictationKey) { press(spec) }
			case .off: break
			}
		}
	}

	// The line in the Ask box that says the permission is missing, with the button that opens its pane; "" takes it away.
	func askPermit(_ text: String) {
		guard askPermitRow != nil else { return }
		askPermitText.stringValue = text
		askPermitRow.isHidden = text.isEmpty
		askFit()
	}

	@objc func openPanePressed(_ sender: Any?) { openControlPane() }

	// A choice from Settings: kept, and for a key, the permission asked for at
	// once, so macOS's prompt comes while you are looking at the setting.
	func setDictation(_ mode: Dictation) {
		defaults.set(mode.rawValue, forKey: kDictation)
		keySaid["dictation"] = nil
		switch mode {
		case .off: toast("The Ask box starts no dictation.")
		case .macos: toast("The Ask box starts macOS Dictation when it opens.")
		case .fn, .fn2, .key:
			let trusted = driving || AXIsProcessTrustedWithOptions(["AXTrustedCheckOptionPrompt": true] as CFDictionary)   // --drive never raises the permission prompt
			if !trusted { keySaid["dictation"] = dictationAllow() }
			toast(keySaid["dictation"] ?? "The Ask box presses your dictation key when it opens.")
		}
	}

	// A key the Ask hotkey or the menu's would answer is refused: pressed, it would open the box again or the menu.
	func setDictationKey(_ spec: [String: Any]?) {
		let label = spec?["label"] as? String ?? "That"
		if let spec, sameKey(spec, askSpec()) || sameKey(spec, defaults.dictionary(forKey: kHotkey)) {
			keySaid["dictationkey"] = "\(label) is already a hotkey of Garrick's. Pick your dictation tool's key."
			return toast(keySaid["dictationkey"]!)
		}
		keySaid["dictationkey"] = nil
		if let spec { defaults.set(spec, forKey: kDictationKey) } else { defaults.removeObject(forKey: kDictationKey) }
		toast(spec == nil ? "No dictation key." : "The Ask box presses \(label) when it opens.")
	}
}
