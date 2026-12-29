// The app's own menus: File, View and the Window menu's items.
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import AppKit
import Carbon.HIToolbox
import IOKit.pwr_mgt
import ServiceManagement
import SwiftUI
import UniformTypeIdentifiers
import UserNotifications
import WebKit

extension StatusApp {
	// File › Ask Garrick… is there only with Ask on.
	func validateMenuItem(_ item: NSMenuItem) -> Bool {
		if item.action == #selector(showAsk(_:)) {
			item.isHidden = !askReady()
			return !item.isHidden
		}
		return true
	}

	// View › Refresh (⌘R): the helper reads everything again and the duties run, the tidy-ups with them (decision 4; no page is built, P7a).
	@objc func refreshAll(_ sender: Any?) { refresh(asked: true) }

	// Settings is always the app's (0.96.0, P6e): the page's dialog is never opened from the menu. With no document yet, the app asks for it again.
	@objc func openSettings(_ sender: Any?) {
		if nativeSettings.enabled { return nativeSettings.open() }       // Settings, drawn by the app in a window of its own (AppSettings.swift)
		if let n = nativeTodo { return n.openSettings() }                  // asks the helper again (AppHead.swift)
		liveSend(["type": "reread", "documents": ["settings"]])
	}

	func menu() -> NSMenu {
		let bar = NSMenu()
		func sub(_ title: String, _ items: [NSMenuItem]) {
			let m = NSMenu(title: title)
			items.forEach(m.addItem)
			let top = NSMenuItem(title: title, action: nil, keyEquivalent: "")
			top.submenu = m
			bar.addItem(top)
		}
		func item(_ title: String, _ sel: Selector?, _ key: String, _ mods: NSEvent.ModifierFlags = .command) -> NSMenuItem {
			let i = NSMenuItem(title: title, action: sel, keyEquivalent: key)
			i.keyEquivalentModifierMask = mods
			return i
		}
		sub("Garrick", [
			item("About Garrick", #selector(NSApplication.orderFrontStandardAboutPanel(_:)), ""),
			item("Settings…", #selector(openSettings(_:)), ","),
			.separator(),
			item("Hide Garrick", #selector(NSApplication.hide(_:)), "h"),
			item("Hide Others", #selector(NSApplication.hideOtherApplications(_:)), "h", [.command, .option]),
			item("Show All", #selector(NSApplication.unhideAllApplications(_:)), ""),
			.separator(),
			item("Quit Garrick", #selector(NSApplication.terminate(_:)), "q"),
		])
		let ask = item("Ask Garrick…", #selector(showAsk(_:)), "g")   // the key Settings › Ask hotkey sets, from syncAskKey()
		askMenuItem = ask
		sub("File", [
			ask,
			item("Context", #selector(openQuestions(_:)), ""),   // the Context tab (#224, #433)
			.separator(),
			item("Close Window", #selector(NSWindow.performClose(_:)), "w"),
		])
		// The standard actions, so ⌘V and the rest reach a text field: the app's
		// own (adding a Todo line, the panel's filter) and the Ask box. AppKit
		// sends each to whatever has the keyboard.
		sub("Edit", [
			item("Undo", Selector(("undo:")), "z"),
			item("Redo", Selector(("redo:")), "z", [.command, .shift]),
			.separator(),
			item("Cut", #selector(NSText.cut(_:)), "x"),
			item("Copy", #selector(NSText.copy(_:)), "c"),
			item("Paste", #selector(NSText.paste(_:)), "v"),
			item("Select All", #selector(NSText.selectAll(_:)), "a"),
		])
		sub("View", [
			item("Explore", #selector(openExplore(_:)), "e"),      // the graph of notes, in a window of its own (AppExplore.swift)
			item("Guide", #selector(openGuide(_:)), ""),           // Garrick's own docs, in a window of their own (AppGuide.swift, 0.95.0 P4)
			item("Refresh", #selector(refreshAll(_:)), "r"),        // one Refresh for Reload and Rebuild (0.97.0, decision 4)
			.separator(),
			item("Enter Full Screen", #selector(NSWindow.toggleFullScreen(_:)), "f", [.command, .control]),
		])
		sub("Window", [
			item("Minimize", #selector(NSWindow.performMiniaturize(_:)), "m"),
			item("Zoom", #selector(NSWindow.performZoom(_:)), ""),
		])
		return bar
	}
}
