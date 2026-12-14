// Waiting on you now (#474): what the menu bar and the page are told is waiting.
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
	func startWaitingWatch() {
		waitingTimer?.invalidate()
		waitingTimer = Timer.scheduledTimer(withTimeInterval: 60, repeats: true) { [weak self] _ in self?.waitingTick() }
		waitingTick()
	}

	func waitingTick() {
		rescanLaunchers()
		rescanSessions()
		guard !waitingRunning, FileManager.default.fileExists(atPath: agentsCheck.path) else { return }
		waitingRunning = true
		let p = Process()
		p.executableURL = URL(fileURLWithPath: python)
		p.arguments = [agentsCheck.path, "--json", "--workspace", workspace.path, "--notify"]
		let out = Pipe()
		p.standardOutput = out
		p.standardError = FileHandle.nullDevice
		// Read while it runs: a result over the pipe's 64 KB would otherwise block the child until the app waits forever.
		let lock = NSLock()
		var collected = Data()
		out.fileHandleForReading.readabilityHandler = { h in
			let chunk = h.availableData
			lock.lock(); collected.append(chunk); lock.unlock()
		}
		p.terminationHandler = { [weak self] _ in
			out.fileHandleForReading.readabilityHandler = nil
			let rest = out.fileHandleForReading.readDataToEndOfFile()
			lock.lock(); collected.append(rest); let data = collected; lock.unlock()
			DispatchQueue.main.async {
				guard let self else { return }
				self.waitingRunning = false
				let parsed = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any]
				let rows = (parsed?["sessions"] as? [[String: Any]] ?? []).filter { $0["state"] as? String == "waiting" }
				let changed = rows.count != self.waitingRows.count
				self.waitingRows = rows
				self.liveWatched(parsed?["sessions"] as? [[String: Any]] ?? [])
				self.waitingJSON = parsed == nil ? "" : String(data: data, encoding: .utf8) ?? ""   // only what parsed goes to the page
				self.pushWaiting()
				self.sharedRefresh()
				if changed, self.statusItem != nil { self.showStatusItem() }
			}
		}
		do { try p.run() } catch { waitingRunning = false }
	}

	// Hand the page the same minute's result, so the card never shows data older than a minute.
	func pushWaiting() {
		guard !checking, web != nil, !waitingJSON.isEmpty else { return }
		web.evaluateJavaScript("window.GarrickWaiting&&window.GarrickWaiting(\(waitingJSON))")
		DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) { [weak self] in self?.nativeTodo?.nativeWork.refreshNeeds() }
	}

	// Go to it: only a session cmux runs in a tab, and only one the last minute named. Claude's desktop
	// app has no documented way to bring one session forward, so its row names the app and the folder.
	func goToWaiting(_ id: String) {
		guard waitingRows.contains(where: { $0["id"] as? String == id && $0["where"] as? String == "cmux" }),
		      id.range(of: "^[A-Za-z0-9_.:-]{1,80}$", options: .regularExpression) != nil,
		      driving || FileManager.default.fileExists(atPath: deskScript.path) else { return toast("That session cannot be brought forward from here.") }
		if driving { driveSent.append("go " + id); return }          // a driven app records the session it would bring forward, and never asks cmux
		let p = Process()
		p.executableURL = URL(fileURLWithPath: python)
		p.arguments = [deskScript.path, "--workspace", workspace.path, "focus", "--session", id]
		p.standardOutput = FileHandle.nullDevice
		p.standardError = FileHandle.nullDevice
		p.terminationHandler = { [weak self] proc in
			if proc.terminationStatus != 0 { DispatchQueue.main.async { self?.toast("cmux did not bring that session forward.") } }
		}
		do { try p.run() } catch { toast("cmux did not bring that session forward.") }
	}

	// macOS's own power assertions, as caffeinate takes them, held by this
	// process: macOS drops them when the app quits or crashes, so nothing is
	// left keeping the Mac awake. System sleep only, unless *Display stays on
	// too*. A closed lid without an external display still sleeps: only root
	// can stop that (pmset disablesleep), and this does not try.
}
