// What the Ask window is made of: the request to ask.py, one turn of the exchange, the window and its field, the zone colours.
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import AppKit
import Carbon.HIToolbox
import IOKit.pwr_mgt
import ServiceManagement
import SwiftUI
import UniformTypeIdentifiers
import UserNotifications
import WebKit

func askOn() -> Bool {
	guard let data = try? Data(contentsOf: settingsFile),
	      let saved = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any] else { return true }
	return saved["ask"] as? Bool != false
}

// The entries agent.py's deny list must hold (its CORE_DENY; a test holds the two alike): Ask calls nothing without them.
let askCoreDeny = [
	"mcp__claude_ai_Gmail__send_message", "mcp__claude_ai_Gmail__reply", "mcp__claude_ai_Gmail__forward",
	"mcp__claude_ai_Gmail__trash_message", "mcp__claude_ai_Gmail__trash_thread",
	"mcp__claude_ai_Google_Calendar__create_event", "mcp__claude_ai_Google_Calendar__delete_event",
	"mcp__claude_ai_Google_Drive__share_file", "mcp__claude_ai_Google_Drive__trash_file",
	"mcp__claude_ai_Notion__notion-update-page", "mcp__claude_ai_Notion__notion-create-comment",
	"Bash(curl:*)", "Bash(git push:*)", "Bash(rm:*)",
]

// Why Ask cannot run here, in one sentence, or nil (#1042). Read from disk each time, so an assistant installed later
// brings Ask on at the next tick, with no new start. ask.py's cannot() answers the same, with the same words.
func askCannot() -> String? {
	let env = ProcessInfo.processInfo.environment
	let status = asker.deletingLastPathComponent()
	var folder = status.deletingLastPathComponent().appendingPathComponent("jobs")          // the jobs extra's copy first: one ledger
	if !FileManager.default.fileExists(atPath: folder.appendingPathComponent("agent.py").path) { folder = status }
	if !FileManager.default.fileExists(atPath: folder.appendingPathComponent("agent.py").path) {
		return "Ask is off: some of its files are missing from this workspace. Ask your assistant to update Garrick."
	}
	let list = (try? Data(contentsOf: folder.appendingPathComponent("headless-settings.json")))
		.flatMap { (try? JSONSerialization.jsonObject(with: $0)) as? [String: Any] }
	let deny = (list?["permissions"] as? [String: Any])?["deny"] as? [Any]
	let held = Set((deny ?? []).compactMap { $0 as? String })
	if deny == nil || !askCoreDeny.allSatisfy({ held.contains($0) }) {
		return "Ask is off: the list of what it must never do (headless-settings.json) is missing or was changed. Ask your assistant to put it back."
	}
	var harness = (env["GARRICK_HARNESS"] ?? "").trimmingCharacters(in: .whitespaces).lowercased()
	if harness.isEmpty { harness = "claude" }
	let onPath = (env["PATH"] ?? "").split(separator: ":").map { String($0) + "/" + harness }
	func runs(_ path: String) -> Bool {
		var dir: ObjCBool = false
		let real = NSString(string: path).expandingTildeInPath
		return FileManager.default.fileExists(atPath: real, isDirectory: &dir) && !dir.boolValue && FileManager.default.isExecutableFile(atPath: real)
	}
	var places = onPath
	if harness == "claude" {
		if let given = env["GARRICK_CLAUDE"], !given.isEmpty { places = [given] }        // named: that one, or none
		else { places += ["~/.local/bin/claude", "~/.claude/local/claude", "/opt/homebrew/bin/claude", "/usr/local/bin/claude"] }
	}
	if places.contains(where: runs) { return nil }
	return "Ask is off: \(harness == "codex" ? "Codex" : "Claude Code") was not found on this Mac. Install it, and Ask comes on within two minutes."
}

// Whether Ask answers: switched on, and able to run.
func askReady() -> Bool { askOn() && askCannot() == nil }

func askText() -> CGFloat {
	let saved = CGFloat(defaults.double(forKey: kAskTextSize))
	return askTextSizes.contains(saved) ? saved : askTextDefault
}

func savedAskClose() -> (escape: Bool, click: Bool) {
	switch defaults.string(forKey: kAskClose) {
	case "click": return (false, true)
	case "both": return (true, true)
	default: return (true, false)
	}
}

func askHex(_ hex: String) -> NSColor {
	let v = UInt32(hex.dropFirst(), radix: 16) ?? 0
	return NSColor(srgbRed: CGFloat((v >> 16) & 0xFF) / 255, green: CGFloat((v >> 8) & 0xFF) / 255,
	               blue: CGFloat(v & 0xFF) / 255, alpha: 1)
}

// A zone's colour by its cmux name, following the light or dark appearance; the label colour for none.
func askZoneColour(_ name: String) -> NSColor {
	guard let (light, dark) = askZoneInks[name] else { return .labelColor }
	return NSColor(name: nil) { a in a.bestMatch(from: [.darkAqua, .aqua]) == .darkAqua ? askHex(dark) : askHex(light) }
}

// The zones the selector offers: the workspace's zone folders, as ask.py's scan() lists them.
func askZoneNames() -> [String] {
	let dir = workspace.appendingPathComponent("Zones")
	let found = (try? FileManager.default.contentsOfDirectory(at: dir, includingPropertiesForKeys: [.isDirectoryKey])) ?? []
	return found.filter { u in
		let n = u.lastPathComponent
		return !n.hasPrefix(".") && !n.hasPrefix("_") && (try? u.resourceValues(forKeys: [.isDirectoryKey]).isDirectory) == true
	}.map { $0.lastPathComponent }.sorted { $0.localizedCaseInsensitiveCompare($1) == .orderedAscending }
}

// One request to ask.py, running: Stop interrupts it (SIGINT), and ask.py then says
// stop on its connection to the server, which ends the turn (#261).
final class AskRequest {
	let process = Process()
	var stopped = false
	func stop() {
		guard process.isRunning, !stopped else { return }
		stopped = true
		process.interrupt()
	}
}

// ask.py with its arguments, its output read line by line as it comes (#261): each
// {"progress": …} line to progress, then the final line, the reply with its kind, to done.
// Both on the main queue. Nil when ask.py could not be run, done told so first.
@discardableResult
func askStream(_ args: [String], progress: @escaping (String) -> Void, done: @escaping ([String: Any]) -> Void) -> AskRequest? {
	let r = AskRequest()
	let p = r.process
	p.executableURL = URL(fileURLWithPath: python)
	p.arguments = [asker.path, "--workspace", workspace.path, "--json"] + args
	p.currentDirectoryURL = workspace
	let out = Pipe()
	p.standardOutput = out
	p.standardError = FileHandle.nullDevice
	p.standardInput = FileHandle.nullDevice
	let late = DispatchWorkItem { if p.isRunning { p.terminate() } }
	var pending = Data()
	var final: [String: Any]?
	// The handler runs on one queue of its own, a chunk at a time; the end of the output is the end of the request.
	out.fileHandleForReading.readabilityHandler = { h in
		let chunk = h.availableData
		guard !chunk.isEmpty else {
			h.readabilityHandler = nil
			DispatchQueue.global().async {
				p.waitUntilExit()
				let timedOut = !late.isCancelled && !r.stopped && p.terminationReason == .uncaughtSignal
				late.cancel()
				// It may yet finish, so this says what to look at and never to ask again (#92).
				let gaveUp = "Garrick did not answer in \(Int(askWait / 60)) minutes. The change may still be on its way: "
					+ "an action that commits waits for the zone's wall check. Look at the Todo list, or the thread, "
					+ "before you ask again, because asking again does it a second time."
				let none: [String: Any] = r.stopped ? ["say": "Stopped.", "ok": false, "stopped": true]
					: ["say": timedOut ? gaveUp : "No answer.", "ok": false, "failed": true, "plain": timedOut ? askNoReply : askNoAnswer]
				DispatchQueue.main.async { done(final ?? none) }
			}
			return
		}
		pending.append(chunk)
		while let nl = pending.firstIndex(of: 0x0A) {
			let line = pending.subdata(in: pending.startIndex..<nl)
			pending.removeSubrange(pending.startIndex...nl)
			guard let said = (try? JSONSerialization.jsonObject(with: line)) as? [String: Any] else { continue }
			if said["kind"] == nil, let text = said["progress"] as? String {
				DispatchQueue.main.async { progress(text) }
			} else {
				final = said
			}
		}
	}
	do { try p.run() } catch {
		out.fileHandleForReading.readabilityHandler = nil
		done(["say": "Cannot run \(python)", "ok": false, "failed": true, "plain": askNoStart])
		return nil
	}
	DispatchQueue.global().asyncAfter(deadline: .now() + askWait, execute: late)
	return r
}

// ask.py with its arguments; its answer, parsed, back on the main queue.
func askCall(_ args: [String], done: @escaping ([String: Any]) -> Void) {
	askStream(args, progress: { _ in }, done: done)
}

// One request and what came back, as the Ask window shows it. The exchange is a list of
// these, kept until New conversation or quit, however long the window is hidden (#261).
struct AskTurn {
	var request: String
	var reply = ""
	var kind = "command"
	var stopped = false
	var failed = false
	var afresh = false        // a wall reset came before it: the assistant started again, and what is above is on screen only
	var refreshed = false     // the session was renewed by its size after it: the assistant holds nothing before it
	var running = true
	var claims: [[String: Any]] = []    // an answer's claims, each with the ids of the records it rests on
	var after: [String] = []            // the sentences Garrick says after them: the records incomplete, a wall
	var sources: [[String: Any]] = []   // each record cited this turn, as ask.py checked it: path, title, dates
	var more: [String: Any] = [:]       // an actions list's rest, from the same reading: its sentence, claims and sources (#329)
	var rest: [[String: Any]] = []      // that rest's claims once "And N more" is clicked, listed under the answer
	var listed = false                  // an actions list: each item on a line of its own (#339)
	var zones: [[String: Any]] = []     // "Which zone?": each zone offered, with its colour, a button each (#317)
	var retry = ""                      // the question to send again in the zone a button picks
	var detail = ""                     // a failure's own words, shown under "Details" once it is clicked (#511)
	var next = ""                       // a failure's one next step: "Try again" or "Show why"
	var detailOpen = false
	var choices: [[String: Any]] = []   // a question back, or an action just made: a button each, with `label` and
	                                    // either `request` to send as a new request or `act` to run as a button would (#345)
}

// The Ask window: it takes the keys without bringing the app forward, as
// Spotlight does. Escape hides it and keeps the exchange; the hotkey brings the same one back.
final class AskPanel: NSPanel {
	// ⌘+ (or ⌘=), ⌘− and ⌘0: the text size one step up, one down, or back to the
	// default (#309). The window takes them before any view or menu does, so they
	// work with the cursor in the field or in the exchange. +1, -1 or 0.
	var textSize: (Int) -> Void = { _ in }

	override var canBecomeKey: Bool { true }
	var escape: () -> Void = { }   // Escape: the app hides the window, or does nothing when Escape is not a way to close it (#411)
	override func cancelOperation(_ sender: Any?) { escape() }

	override func performKeyEquivalent(with event: NSEvent) -> Bool {
		let mods = event.modifierFlags.intersection(.deviceIndependentFlagsMask).subtracting([.shift, .numericPad, .function, .capsLock])
		if event.type == .keyDown, mods == .command, let key = event.charactersIgnoringModifiers {
			switch key {
			case "+", "=": textSize(1); return true
			case "-": textSize(-1); return true
			case "0": textSize(0); return true
			default: break
			}
		}
		return super.performKeyEquivalent(with: event)
	}
}

// The field the request is typed in: Return sends it, Shift-Return starts a new line, and
// Escape hides the window, where a text view would otherwise offer completions.
final class AskInput: NSTextView {
	var placeholder = "" { didSet { needsDisplay = true } }
	var submit: () -> Void = {}
	var hide: () -> Void = {}
	var changed: () -> Void = {}

	override func doCommand(by sel: Selector) {
		if sel == #selector(insertNewline(_:)) {
			if NSApp.currentEvent?.modifierFlags.contains(.shift) == true { return insertNewlineIgnoringFieldEditor(nil) }
			return submit()
		}
		if sel == #selector(cancelOperation(_:)) || sel == #selector(complete(_:)) { return hide() }
		super.doCommand(by: sel)
	}

	override func didChangeText() {
		super.didChangeText()
		needsDisplay = true
		changed()
	}

	override func draw(_ dirty: NSRect) {
		super.draw(dirty)
		guard string.isEmpty, !placeholder.isEmpty else { return }
		let at = NSPoint(x: textContainerInset.width + (textContainer?.lineFragmentPadding ?? 0), y: textContainerInset.height)
		(placeholder as NSString).draw(at: at, withAttributes: [.font: font ?? NSFont.systemFont(ofSize: 20),
		                                                        .foregroundColor: NSColor.placeholderTextColor])
	}
}
