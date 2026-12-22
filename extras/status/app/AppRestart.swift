// The app after an update built it again (#906). The update asks the running app to quit and opens the new one (update.py, restart_app). Two things are the
// app's own: it stays when a program asks it to quit while something would be lost, and where it did stay, Settings \u{203A} About says in one line that the
// build on disk is newer, with *Restart*. Nothing here ever forces: a Restart is the app's own Quit, then macOS's `open`.
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import AppKit
import Carbon.HIToolbox
import SwiftUI

// What make-app.sh writes in Info.plist about a build: the release it was built from, and when.
struct AppBuild {
	var version = "", built = 0.0, hash = ""
	init(_ plist: [String: Any]) {
		hash = plist["GarrickAppHash"] as? String ?? ""      // what it was built from (#933): AppBehind.swift
		version = plist["GarrickVersion"] as? String ?? ""
		built = (plist["GarrickBuilt"] as? NSNumber)?.doubleValue ?? 0
	}
	// The app that runs: macOS read its Info.plist when it started, and keeps that.
	static let running = AppBuild(Bundle.main.infoDictionary ?? [:])
	// The app in the same place on disk, read now. An older app put there, or one that cannot be read, is no newer build.
	static func onDisk() -> AppBuild {
		AppBuild(NSDictionary(contentsOf: Bundle.main.bundleURL.appendingPathComponent("Contents/Info.plist")) as? [String: Any] ?? [:])
	}
}

let afterUpdate = CommandLine.arguments.contains("--after-update")      // the update opened this app again: it comes back as it does at login

final class RestartModel: ObservableObject {
	@Published var line = ""              // "" while the app that runs is the one on disk
	@Published var said = ""              // why Restart did not restart
	var restarts = 0                      // --drive: a Restart that would have quit

	func look() {
		let disk = AppBuild.onDisk(), now = AppBuild.running
		let new = disk.built > now.built && now.built > 0
		let text = !new ? "" : "The older app is still running. Restart to use \(disk.version.isEmpty || disk.version == now.version ? "the new build" : disk.version)."
		if text != line { line = text; said = "" }
	}

	// `quietly` opens the new one as an update does (--after-update), for a restart nobody pressed (#933).
	func restart(quietly: Bool = false) {
		guard let app = NSApp.delegate as? StatusApp else { return }
		if let held = app.restartHeld() { said = held; return }
		said = ""
		if driving { restarts += 1; return }
		// A shell of its own waits until this app is gone, a minute at most, then opens the one on disk. Nothing is opened while this one still runs.
		let p = Process()
		p.executableURL = URL(fileURLWithPath: "/bin/sh")
		p.arguments = ["-c", "n=0; while /bin/ps -p \"$1\" >/dev/null 2>&1; do n=$((n+1)); [ $n -gt 240 ] && exit 1; sleep 0.25; done; if [ -n \"$3\" ]; then exec /usr/bin/open -g \"$2\" --args --after-update; fi; exec /usr/bin/open \"$2\"",
		               "garrick-restart", String(ProcessInfo.processInfo.processIdentifier), Bundle.main.bundlePath, quietly ? "1" : ""]
		p.standardInput = FileHandle.nullDevice
		p.standardOutput = FileHandle.nullDevice
		p.standardError = FileHandle.nullDevice
		do { try p.run() } catch { said = "Garrick could not restart itself. Quit it and open it again."; return }
		NSApp.terminate(nil)
	}
}
let restartModel = RestartModel()

struct RestartRow: View {
	@ObservedObject var r = restartModel
	var body: some View {
		if !r.line.isEmpty {
			SRow("restart", r.line, hint: r.said, bad: !r.said.isEmpty) { Act(id: "restart", title: "Restart") { r.restart() } }
		}
	}
}

extension StatusApp {
	// What a quit now would lose, as the sentence that says what to do first; nil when nothing would be. A request to Ask counts with its window closed too.
	func restartHeld() -> String? {
		let open = askPanel?.isVisible == true || driving && driveAskOpen
		if askRunning != nil || askResetting || open && (!askTurns.isEmpty || askField?.string.isEmpty == false) {
			return "Ask is open or working. Let it finish and close it, then restart."
		}
		if dialogCenter.current != nil || NSApp.modalWindow != nil || NSApp.windows.contains(where: { $0.attachedSheet != nil }) {
			return "A dialog is open. Finish or cancel it, then restart."
		}
		if workActions.entries.contains(where: { $0["out"] == nil }) || !workActions.queue.isEmpty {
			return "A change is still being saved. Restart when it is done."
		}
		return nil
	}

	// Words typed in a field and not sent or saved yet.
	var typingNow: Bool { NSApp.windows.contains { $0.isVisible && ($0.firstResponder as? NSTextView).map { $0.isEditable && !$0.string.isEmpty } == true } }

	// A quit a person asks for, from the menu or the Dock, and a logout, go ahead as they always did. One that another program asks for, as an update does,
	// is refused while something is open: it asks once, and its report says to quit Garrick and open it again.
	func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
		guard let event = NSAppleEventManager.shared().currentAppleEvent, event.eventClass == AEEventClass(kCoreEventClass),
		      event.eventID == AEEventID(kAEQuitApplication), event.attributeDescriptor(forKeyword: AEKeyword(kAEQuitReason)) == nil,
		      event.paramDescriptor(forKeyword: AEKeyword(kAEQuitReason)) == nil else { return .terminateNow }
		let from = event.attributeDescriptor(forKeyword: AEKeyword(keySenderPIDAttr))?.int32Value ?? 0
		if from > 0, NSRunningApplication(processIdentifier: from)?.bundleIdentifier == "com.apple.dock" { return .terminateNow }
		return restartHeld() != nil || typingNow ? .terminateCancel : .terminateNow
	}
}
