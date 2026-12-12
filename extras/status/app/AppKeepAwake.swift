// Keep awake: the sleep assertions the menu holds.
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import AppKit
import Carbon.HIToolbox
import IOKit.pwr_mgt
import ServiceManagement
import SwiftUI
import UniformTypeIdentifiers
import UserNotifications
import WebKit

enum Awake: Equatable { case off, on, until(Date), whileWorking }

extension StatusApp {
	func setAwake(_ mode: Awake, remember: Bool = true) {
		awake = mode
		if remember { defaults.set(mode == .whileWorking, forKey: kAwakeWorking) }
		agentsBusy = nil
		awakeTimer?.invalidate()
		awakeTimer = mode == .off ? nil : Timer.scheduledTimer(withTimeInterval: 60, repeats: true) { [weak self] _ in self?.awakeTick() }
		awakeTick()
	}

	// Once a minute while a mode is on: end a timed one that has run out, or ask
	// agents_working.py whether an assistant is mid-turn.
	func awakeTick() {
		switch awake {
		case .off: hold(false)
		case .on: hold(true)
		case .until(let end): if end.timeIntervalSinceNow <= 0 { setAwake(.off) } else { hold(true) }
		case .whileWorking:
			let p = Process()
			p.executableURL = URL(fileURLWithPath: python)
			p.arguments = [agentsCheck.path]
			p.standardOutput = FileHandle.nullDevice
			p.standardError = FileHandle.nullDevice
			p.terminationHandler = { proc in
				DispatchQueue.main.async {
					guard self.awake == .whileWorking else { return }
					let status = proc.terminationStatus
					self.agentsBusy = status == 0 ? true : status == 1 ? false : nil
					self.hold(status == 0)
				}
			}
			do { try p.run() } catch { agentsBusy = nil; hold(false) }
		}
	}

	func hold(_ on: Bool) {
		var wanted: [String] = []
		if on {
			wanted.append(kIOPMAssertionTypePreventUserIdleSystemSleep as String)
			if defaults.bool(forKey: kAwakeDisplay) { wanted.append(kIOPMAssertionTypePreventUserIdleDisplaySleep as String) }
		}
		let was = !held.isEmpty
		for (type, id) in held where !wanted.contains(type) {
			IOPMAssertionRelease(id)
			held[type] = nil
		}
		for type in wanted where held[type] == nil {
			var id = IOPMAssertionID(0)
			if IOPMAssertionCreateWithName(type as CFString, IOPMAssertionLevel(kIOPMAssertionLevelOn),
			                               "Garrick: Keep awake" as CFString, &id) == kIOReturnSuccess { held[type] = id }
		}
		if was != !held.isEmpty && statusItem != nil { showStatusItem() }
		if was != !held.isEmpty { edgePanel?.refresh() }
	}

	// The menu's Keep awake row: its title says the state, its submenu the choices.
	func awakeItem() -> NSMenuItem {
		let item = NSMenuItem(title: "Keep Awake" + awakeState(), action: nil, keyEquivalent: "")
		show(item, symbol(held.isEmpty ? "cup.and.saucer" : "cup.and.saucer.fill"))
		let sub = NSMenu()
		func choice(_ title: String, _ tag: Int, _ on: Bool) {
			let i = NSMenuItem(title: title, action: #selector(pickAwake(_:)), keyEquivalent: "")
			i.target = self
			i.tag = tag
			i.state = on ? .on : .off
			sub.addItem(i)
		}
		choice("Off", 0, awake == .off)
		choice("For 1 Hour", 1, false)
		choice("For 3 Hours", 2, false)
		choice("Until Turned Off", 3, awake == .on)
		choice("While an Agent Is Working", 4, awake == .whileWorking)
		sub.addItem(.separator())
		choice("Display Stays On Too", 5, defaults.bool(forKey: kAwakeDisplay))
		item.submenu = sub
		return item
	}

	func awakeState() -> String {
		switch awake {
		case .off: return ""
		case .on: return " · On"
		case .until(let end):
			let m = max(1, Int(ceil(end.timeIntervalSinceNow / 60)))
			return " · " + (m >= 60 ? "\(m / 60) h \(m % 60) min" : "\(m) min") + " left"
		case .whileWorking:
			switch agentsBusy {
			case true?: return " · An Agent Is Working"
			case false?: return " · No Agent Working"
			case nil: return held.isEmpty ? " · Checking Agents" : " · Agents Unseen"
			}
		}
	}

	@objc func pickAwake(_ sender: NSMenuItem) { pickAwake(tag: sender.tag) }

	func pickAwake(tag: Int) {
		defer { edgePanel?.refresh() }
		switch tag {
		case 1: setAwake(.until(Date().addingTimeInterval(3600)))
		case 2: setAwake(.until(Date().addingTimeInterval(3 * 3600)))
		case 3: setAwake(.on)
		case 4: setAwake(.whileWorking)
		case 5:
			defaults.set(!defaults.bool(forKey: kAwakeDisplay), forKey: kAwakeDisplay)
			awakeTick()
		default: setAwake(.off)
		}
	}

	// System-wide shortcuts through Carbon's hot keys, which need no
	// Accessibility permission: the menu's (Settings › Hotkey), which opens the
	// menu, or the window when the icon is off, and the Ask box's (Settings ›
	// Ask hotkey) while Ask is on. Never the same key: Settings
	// refuses that, and ⌘G, the Ask box's until you choose, gives way to a
	// menu hotkey set to ⌘G. Both let go while a field in Settings records a
	// key, so the field gets it. Held globally, a key no longer reaches other
	// apps, which is why the Ask box's goes with the switch in Settings.
	func register(_ spec: [String: Any], _ n: UInt32, _ ref: inout EventHotKeyRef?) -> OSStatus {
		guard let code = spec["code"] as? String, let vk = keyCodes[code] else { return OSStatus(paramErr) }
		var mods: UInt32 = 0
		for m in spec["mods"] as? [String] ?? [] {
			switch m {
			case "cmd": mods |= UInt32(cmdKey)
			case "alt": mods |= UInt32(optionKey)
			case "ctrl": mods |= UInt32(controlKey)
			case "shift": mods |= UInt32(shiftKey)
			default: break
			}
		}
		if driving { return noErr }                          // --drive never takes a system-wide key: a case on this Mac would also pass on one and fail on another
		listenForHotKeys()
		let id = EventHotKeyID(signature: OSType(0x4752_4B53), id: n)   // 'GRKS'
		return RegisterEventHotKey(UInt32(vk), mods, id, GetApplicationEventTarget(), 0, &ref)
	}
}
