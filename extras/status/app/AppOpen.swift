// Opening work in other apps: a folder in Finder, a session in cmux, Claude or Codex, and a cold Claude's window.
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import AppKit
import Carbon.HIToolbox
import IOKit.pwr_mgt
import ServiceManagement
import SwiftUI
import UniformTypeIdentifiers
import UserNotifications
import WebKit

// How a cold Claude's window was found: the mark in its log, the fixed delay
// where the log could not be read, or the ceiling reached with no mark.
enum ClaudeWindow { case ready, assumed, late }

// Where Claude's log stands now, so only what it writes after the app is
// started is read. nil where the log is not there at all.
func claudeLogSize() -> UInt64? {
	let attrs = try? FileManager.default.attributesOfItem(atPath: claudeLog.path)
	return (attrs?[.size] as? NSNumber)?.uint64Value
}

// Waits for a cold Claude's window: the mark its log writes when the window has
// loaded, read from where the log stood before the app was started, up to the
// ceiling. Blocks, so it runs off the main thread, and never waits for ever:
// every ending sends the link, and the caller says which ending it was.
func awaitClaudeWindow(from: UInt64?, sleep: (TimeInterval) -> Void = { Thread.sleep(forTimeInterval: $0) }) -> ClaudeWindow {
	guard let from, let handle = try? FileHandle(forReadingFrom: claudeLog) else {
		sleep(claudeReadyFallback)
		return .assumed
	}
	defer { try? handle.close() }
	var waited: TimeInterval = 0
	while waited < claudeReadyCeiling {
		sleep(claudeReadyPoll)
		waited += claudeReadyPoll
		guard (try? handle.seek(toOffset: from)) != nil else {    // rotated under us: no mark to find
			sleep(claudeReadyFallback)
			return .assumed
		}
		if String(data: handle.availableData, encoding: .utf8)?.contains(claudeReadyMark) == true {
			sleep(claudeReadySettle)                 // a moment for its URL handler to take the window over
			return .ready
		}
	}
	return .late
}

extension StatusApp {
	// What a launcher says when it is done. Every sentence names the phrase one
	// way or another, so no launcher leaves the phrase to be rebuilt: Claude
	// types it into the session, Codex and cmux put it on the clipboard and say
	// so, and Finder, which can take nothing, names it.
	func opened(_ app: String, _ name: String, _ phrase: String) -> String {
		if phrase.isEmpty { return "Opened \(app) in \(name)." }
		if app == "Claude" || app == "Codex" { return "Opened \(app) in \(name) with “\(phrase)” typed in. Press Enter to send it." }
		return "Opened \(app) in \(name). The clipboard now holds “\(phrase)”; paste it to resume."
	}

	func notOpened(_ app: String, _ name: String, _ phrase: String) -> String {
		phrase.isEmpty ? "\(app) did not open \(name)."
			: "\(app) did not open \(name). The phrase that resumes it is “\(phrase)”."
	}

	func showedInFinder(_ name: String, _ phrase: String) -> String {
		phrase.isEmpty ? "Showed \(name) in Finder."
			: "Showed \(name) in Finder. Nothing was copied; the phrase that resumes it is “\(phrase)”."
	}

	func startingClaude(_ name: String) -> String {
		"Starting Claude, then opening \(name). This takes a few seconds."
	}

	func claudeWasLate(_ name: String, _ phrase: String) -> String {
		phrase.isEmpty ? "Claude did not say its window was ready within forty seconds. Opened \(name) anyway."
			: "Claude did not say its window was ready within forty seconds. Opened \(name) anyway; "
			  + "if the session came up empty, the phrase that resumes it is “\(phrase)”."
	}

	// Open a project or thread folder, or the workspace root, in Claude, Codex or cmux, or show it
	// in Finder. Claude gets the phrase typed into a new session, for you to send; Codex and cmux get
	// the folder, and the phrase goes on the clipboard. Nothing is sent and no
	// command is typed into a terminal. Says whether anything was opened.
	// Every route reports on screen when it is done, a failure included, and
	// not before: the page says it is opening, this says what opened. A cold
	// Claude is started first and the link waits for its window, so the return
	// value there says only that the wait began; startClaude() reports it.
	// cmux with the cmux extra's desk ready (the page's menu says so, or the
	// caller's row or Ask's answer does) goes through page_action.py instead:
	// a tab in that folder that starts the assistant on the phrase, or on
	// "open X" for a project or thread, as the page's buttons open it.
	// `agent` (Ask's "in cmux with Codex", #307) is the assistant that tab
	// starts, for this open only; the desk's own setting is left as it is.
	@discardableResult
	func launch(_ app: String, _ path: String, phrase: String, desk: Bool = false, agent: String = "") -> Bool {
		menuActed = true
		guard let folder = inWorkspace(path) else { return false }
		if app == "cmux" && (desk || deskReady()) {
			act(["verb": "open", "folder": folder.path, "prompt": phrase].merging(agent.isEmpty ? [:] : ["agent": agent]) { a, _ in a })
			return true
		}
		if !agent.isEmpty {
			toast("cmux starts an assistant only through the cmux extra's desk.")
			return false
		}
		switch app {
		case "claude", "codex":
			// One row for each app (#682): a new session in its own window, in the folder, with the phrase typed in and
			// not sent, through the link page_action.py's session-url also builds. A cold Claude is started first.
			let (bundle, label) = app == "claude" ? (claudeBundle, "Claude") : (codexBundle, "Codex")
			guard let appURL = NSWorkspace.shared.urlForApplication(withBundleIdentifier: bundle) else {
				toast("\(label) is not installed here any more. Rebuilding the page without it.")
				freshen(force: true, kept: true)      // an app gone changes nothing the check reads: the build keeps its result (0.95.0, L7)
				return false
			}
			guard let url = GarrickSession.make(key: app, folder: folder.path, prompt: phrase) else { return false }
			let name = folder.lastPathComponent
			if app == "claude" && NSRunningApplication.runningApplications(withBundleIdentifier: claudeBundle).isEmpty {
				startClaude(url, name: name, phrase: phrase)
				return true
			}
			if app == "claude" { return sendToClaude(url, name: name, phrase: phrase, window: nil) }
			let took = GarrickSession.open(url, prompt: phrase, opener: { NSWorkspace.shared.open($0) },
				openApp: { NSWorkspace.shared.openApplication(at: appURL, configuration: NSWorkspace.OpenConfiguration()) { _, _ in } },
				copy: { self.copyText($0) })
			toast(took ? opened("Codex", name, phrase) : "Codex did not open a new session. Opened Codex instead; the clipboard now holds “\(phrase)”. Paste it into a new session.",
			      alsoNotify: !took)
			return true
		case "cmux":
			return openInCmux(folder.path, phrase: phrase)
		case "finder":
			NSWorkspace.shared.activateFileViewerSelecting([folder])
			toast(showedInFinder(folder.lastPathComponent, phrase), alsoNotify: false)
			return true
		default:
			return false
		}
	}

	// Sends the link to a Claude whose window is up, and says what happened.
	// `window` is how a cold Claude's window was found, nil for a Claude that
	// was already running; a wait that ran out says the session may have come
	// up empty and names the phrase again.
	@discardableResult
	func sendToClaude(_ url: URL, name: String, phrase: String, window: ClaudeWindow?) -> Bool {
		guard NSWorkspace.shared.open(url) else {
			toast(notOpened("Claude", name, phrase))
			return false
		}
		toast(window == .late ? claudeWasLate(name, phrase) : opened("Claude", name, phrase), alsoNotify: window != nil)
		return true
	}

	// Starts a Claude that is not running, waits for its window, then sends the
	// link. It says it is starting first, so a ten-second gap does not look
	// like nothing happened, and says what opened when the link has gone.
	// Nothing is sent to anybody: the phrase is typed into the new session, for
	// you to send, exactly as it is for a Claude already running.
	func startClaude(_ url: URL, name: String, phrase: String) {
		guard let app = NSWorkspace.shared.urlForApplication(withBundleIdentifier: claudeBundle) else { return }
		let from = claudeLogSize()                   // before it starts: only what it writes from here counts
		toast(startingClaude(name))
		let cfg = NSWorkspace.OpenConfiguration()
		cfg.activates = true
		NSWorkspace.shared.openApplication(at: app, configuration: cfg) { [weak self] _, error in
			guard let self else { return }
			if error != nil {
				DispatchQueue.main.async { self.toast(self.notOpened("Claude", name, phrase)) }
				return
			}
			DispatchQueue.global(qos: .userInitiated).async {
				let window = awaitClaudeWindow(from: from)
				DispatchQueue.main.async { self.sendToClaude(url, name: name, phrase: phrase, window: window) }
			}
		}
	}

	// A new session in the Claude or Codex desktop app, in the work's folder, with "open <name>" filled in and
	// not sent (#652). page_action.py's session-url built the link from the folder the workspace holds; the page
	// sent only a key and a folder to find the work by. Neither app documents the route, so this opens the link
	// only when it is the one this key allows (scheme and host), and falls back, when the app does not take it,
	// to opening the app and putting the prompt on the clipboard, with one sentence that says so. A cold Claude is
	// started first and waited for, as startClaude() does, since it drops a link that comes while its window loads.
	func openNewSession(_ request: [String: Any], _ said: [String: Any]) {
		menuActed = true
		guard said["ok"] as? Bool == true else {
			let line = bandLine(said)            // the plain sentence, the tool's own words as its detail (#511)
			return toast(line.sentence, detail: line.detail)
		}
		let apps = ["claude": (claudeBundle, "Claude"), "codex": (codexBundle, "Codex")]
		guard let key = request["key"] as? String, let (bundle, app) = apps[key],
		      let url = GarrickSession.link(key: key, text: said["url"] as? String ?? "") else {
			return toast("That did not open a new session. Nothing was opened.")
		}
		guard let appURL = NSWorkspace.shared.urlForApplication(withBundleIdentifier: bundle) else {
			toast("\(app) is not installed here any more. Rebuilding the page without it.")
			return freshen(force: true, kept: true)      // the check is not run again for it (L7)
		}
		let prompt = said["prompt"] as? String ?? ""
		let fallback = said["fallback"] as? String ?? "\(app) did not open a new session."
		let send = {
			let took = GarrickSession.open(url, prompt: prompt, opener: { NSWorkspace.shared.open($0) },
				openApp: { NSWorkspace.shared.openApplication(at: appURL, configuration: NSWorkspace.OpenConfiguration()) { _, _ in } },
				copy: { self.copyText($0) })
			self.toast(took ? "Opened a new session in \(app) with “\(prompt)” typed in. Press Enter to send it." : fallback,
			           alsoNotify: !took)
		}
		guard bundle == claudeBundle, NSRunningApplication.runningApplications(withBundleIdentifier: claudeBundle).isEmpty else { return send() }
		let from = claudeLogSize()
		toast(startingClaude("a new session"))
		let cfg = NSWorkspace.OpenConfiguration()
		cfg.activates = true
		NSWorkspace.shared.openApplication(at: appURL, configuration: cfg) { _, error in
			DispatchQueue.main.async {
				guard error == nil else { return self.toast(fallback) }
				DispatchQueue.global(qos: .userInitiated).async {
					_ = awaitClaudeWindow(from: from)
					DispatchQueue.main.async { send() }
				}
			}
		}
	}

	// Whether the page says the desk opens cmux here: the cmux extra, cmux
	// itself, as its menu's `dk` says.
	func deskReady() -> Bool {
		(menuState?["data"] as? [String: Any])?["dk"] as? Int == 1
	}

	// Only a folder inside this workspace, and only through Launch Services, as
	// Finder's Open With would: no socket, no password, no command typed.
	// Says whether it was asked to; a failure after that is a toast of its own.
	@discardableResult
	// The phrase goes on the clipboard only once cmux has the folder, and the
	// toast says so. A page built before 0.5.0 sends no phrase, and then
	// nothing is copied and the toast names nothing to paste.
	func openInCmux(_ path: String, phrase: String = "") -> Bool {
		guard let folder = inWorkspace(path) else { return false }
		guard let cmux = NSWorkspace.shared.urlForApplication(withBundleIdentifier: cmuxBundle) else {
			toast("cmux is not installed here any more. Rebuilding the page without it.")
			freshen(force: true, kept: true)      // the check is not run again for it (L7)
			return false
		}
		NSWorkspace.shared.open([folder], withApplicationAt: cmux, configuration: NSWorkspace.OpenConfiguration()) { _, error in
			DispatchQueue.main.async {
				guard error == nil else { return self.toast(self.notOpened("cmux", folder.lastPathComponent, phrase)) }
				self.copyText(phrase)
				self.toast(self.opened("cmux", folder.lastPathComponent, phrase), alsoNotify: false)
			}
		}
		return true
	}
}
