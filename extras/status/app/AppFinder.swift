// The Finder menu (#346): which openers are on, and the extension's state.
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import AppKit
import Carbon.HIToolbox
import IOKit.pwr_mgt
import ServiceManagement
import SwiftUI
import UniformTypeIdentifiers
import UserNotifications
import WebKit

func launcherOn(_ k: String) -> Bool {
	guard let data = try? Data(contentsOf: workspace.appendingPathComponent("System/garrick-settings.json")),
	      let saved = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any] else { return true }
	let old = mergedLaunchers[k]
	if let on = saved["launchers"] as? [String: Any] {
		let mine = on[k] == nil || on[k] as? Bool == true
		guard let old, on[old] != nil else { return mine }
		return mine || on[old] as? Bool != false
	}
	if let on = saved["launchers"] as? [String] { return on.contains(k) || (old.map { on.contains($0) } ?? false) }
	return true
}

// Whether an opener's app is here: the page offers none that is not, and neither does the Finder menu.
func openerInstalled(_ k: String) -> Bool {
	guard let id = ["cmux": cmuxBundle, "claude": claudeBundle, "codex": codexBundle][k] else { return false }
	return NSWorkspace.shared.urlForApplication(withBundleIdentifier: id) != nil
}

func syncFinderOpeners() {
	guard let dir = finderState, !checking else { return }
	// The list the page sent with its menu is the newer one while a change in Settings is still being saved.
	let sent = (delegate.menuState?["launchers"] as? [String])
	let fm = FileManager.default
	try? fm.createDirectory(atPath: dir.path, withIntermediateDirectories: true)
	for k in ["cmux", "claude", "codex"] {
		let file = dir.appendingPathComponent(k).path
		if (sent.map { $0.contains(k) } ?? launcherOn(k)) && openerInstalled(k) {
			if !fm.fileExists(atPath: file) { fm.createFile(atPath: file, contents: Data()) }
		} else if fm.fileExists(atPath: file) {
			try? fm.removeItem(atPath: file)
		}
	}
}

extension StatusApp {
	// Whether the extension is switched on in System Settings, as pluginkit reports it: asked at launch
	// and each time the app comes forward, so a switch made in System Settings shows when you come back.
	// "missing": this build has none (it did not build, or the app is older). "off" is also what a
	// extension macOS has not been told of looks like; Settings says how to switch it on.
	var finderStatus: String {
		guard !finderId.isEmpty, let plugins = Bundle.main.builtInPlugInsURL,
		      FileManager.default.fileExists(atPath: plugins.appendingPathComponent("GarrickFinder.appex").path) else { return "missing" }
		return finderOn ? "on" : "off"
	}

	func refreshFinder() {
		guard !checking, !finderId.isEmpty else { return }
		DispatchQueue.global(qos: .utility).async { [weak self] in
			let p = Process()
			p.executableURL = URL(fileURLWithPath: "/usr/bin/pluginkit")
			p.arguments = ["-m", "-i", finderId]
			let out = Pipe()
			p.standardOutput = out
			p.standardError = FileHandle.nullDevice
			guard (try? p.run()) != nil else { return }
			let text = String(data: out.fileHandleForReading.readDataToEndOfFile(), encoding: .utf8) ?? ""
			p.waitUntilExit()
			let on = text.split(separator: "\n").contains { $0.trimmingCharacters(in: .whitespaces).hasPrefix("+") }
			DispatchQueue.main.async {
				guard let self, self.finderOn != on else { return }
				self.finderOn = on
				nativeSettings.model.appv = self.appState()      // Settings shows the extension as it now is
			}
		}
	}

	// System Settings › General › Login Items & Extensions, where the extension is switched on.
	func openExtensionSettings() {
		if let url = URL(string: "x-apple.systempreferences:com.apple.LoginItems-Settings.extension") { NSWorkspace.shared.open(url) }
	}
}
