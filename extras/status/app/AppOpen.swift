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

// How many files an older page_action.py made the app leave out of an open, by the folder it is waiting for (heardFiles()).
var filesLeftOut: [String: Int] = [:]
// When each folder's files were last sent to cmux, and when files were last refused: a tab that takes its own files a moment after another
// refused some brings cmux over the reason, and this says so (heardFiles(), #1064).
var filesSent: [String: Date] = [:], filesRefusedAt = Date.distantPast
let filesSoon: TimeInterval = 3          // seconds: an answer later than this finds the person at work in cmux, and no window is put over it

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
	func opened(_ app: String, _ name: String, _ words: String) -> String {
		let phrase = GarrickLink.brief(words)
		if phrase.isEmpty { return "Opened \(app) in \(name)." }
		if app == "Claude" || app == "Codex" { return "Opened \(app) in \(name) with “\(phrase)” typed in. Press Enter to send it." }
		return "Opened \(app) in \(name). The clipboard now holds “\(phrase)”; paste it to resume."
	}

	func notOpened(_ app: String, _ name: String, _ words: String) -> String {
		let phrase = GarrickLink.brief(words)
		return phrase.isEmpty ? "\(app) did not open \(name)."
			: "\(app) did not open \(name). The phrase that resumes it is “\(phrase)”."
	}

	func showedInFinder(_ name: String, _ phrase: String) -> String {
		phrase.isEmpty ? "Showed \(name) in Finder."
			: "Showed \(name) in Finder. Nothing was copied; the phrase that resumes it is “\(phrase)”."
	}

	func startingClaude(_ name: String) -> String {
		"Starting Claude, then opening \(name). This takes a few seconds."
	}

	func claudeWasLate(_ name: String, _ words: String) -> String {
		let phrase = GarrickLink.brief(words)
		return phrase.isEmpty ? "Claude did not say its window was ready within forty seconds. Opened \(name) anyway."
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
				toast("\(label) is not installed here any more. Garrick no longer offers it.")
				rescanLaunchers()      // the apps that work are read again and the helper told: no page is built (0.97.0, P7a)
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

	// Why the files a Finder link names may not go with it, in one sentence, or nil when each may (#1055). `path` is a folder
	// openable() accepted; each file is looked at now, symlinks resolved (GarrickLink.holds).
	func filesRefused(_ files: [String], in path: String) -> String? {
		guard !files.isEmpty else { return nil }
		let one = files.count == 1
		guard let folder = GarrickLink.openable(path, workspace: workspace.path),
		      files.allSatisfy({ GarrickLink.holds(folder, $0, workspace: workspace.path) }) else {
			return "Garrick cannot pass on \(one ? "that file" : "one of those files"): it is not where it was, or it is not a file of that project or thread. Nothing was opened."
		}
		guard GarrickLink.words(for: folder, files: files).unicodeScalars.count <= GarrickLink.mostWords else {
			return one ? "The path of that file is too long to pass on. Nothing was opened."
				: "The paths of those files are too long to pass on together. Choose fewer. Nothing was opened."
		}
		return nil
	}

	// Says why files did not go with their work, where it is seen: the link brought this app to the front, so no notification comes, and
	// only Explore draws a toast. The line under the head (AppNotice.swift) stays until it is closed or the same work opens.
	func filesLeft(_ why: String, _ folder: String) {
		noticeModel.code = ""          // cmux's own line, if one still stands there, would hide this one
		noticeModel.left(why, of: folder)
		showReason(why)
		toast(why)
	}

	// Garrick's window in front, with the reason under the head of whichever tab is open (#1064): out of the menu bar, out of the Dock, and from
	// another Space, as *Open Garrick* brings it. A sheet covers that line, so an alert over the sheet says it too, and what is typed in the sheet stays.
	func showReason(_ why: String) {
		filesRefusedAt = Date()
		if driving { return heard.append("front:" + why) }          // a driven app never comes forward: the case reads this
		if window.isMiniaturized { window.deminiaturize(nil) }
		showWindow()
		window.orderFrontRegardless()                               // in front even where macOS keeps another app active
		guard var sheet = window.attachedSheet else { return }
		while let over = sheet.attachedSheet { sheet = over }
		let alert = NSAlert()
		alert.messageText = why
		alert.beginSheetModal(for: sheet, completionHandler: nil)
	}

	// Opens a project or a thread with the files chosen in Finder, which filesRefused() let through. As launch() does, on
	// words that name them (GarrickLink.words). The cmux desk is sent the files' paths, never the words: page_action.py checks
	// them again and writes the same words itself.
	func launchFiles(_ app: String, _ folder: URL, _ files: [String]) {
		guard app == "cmux" && deskReady() else {
			noticeModel.passed(folder.path)
			launch(app, folder.path, phrase: GarrickLink.words(for: folder, files: files))
			return
		}
		menuActed = true
		guard inWorkspace(folder.path) != nil else { return }
		sendFiles(folder, files)
	}

	func sendFiles(_ folder: URL, _ files: [String]) {
		noticeModel.passed(folder.path)
		filesSent[folder.path] = Date()
		act(["verb": "open", "folder": folder.path, "prompt": GarrickLink.phrase(for: folder), "files": files])
	}

	// A workspace whose page_action.py or operations.py is older than this app refuses a request that names files. The folder then
	// opens as before 0.114.0, and the reply says that the files were left out. The reply to go on with, or nil: it was sent again.
	func heardFiles(_ request: [String: Any], _ said: [String: Any]) -> [String: Any]? {
		guard request["verb"] as? String == "open" else { return said }
		let key = request["folder"] as? String ?? ""
		if let files = request["files"] as? [String] {
			guard said["ok"] as? Bool == false else {
				// Files of other work were refused while these were on their way: cmux, in front for these, covers that reason. The window comes back
				// or, when the answer is late, the reason goes out as a notification. It stands under the head either way.
				if let sent = filesSent.removeValue(forKey: key), filesRefusedAt > sent, !(noticeModel.files + noticeModel.code).isEmpty {
					if Date().timeIntervalSince(sent) <= filesSoon { showReason(noticeModel.sentence) } else { toast(noticeModel.sentence) }
				}
				return said
			}
			guard said["say"] as? String == "open takes no files field" else {
				filesKept(said, key)
				return said
			}
			filesLeftOut[key] = files.count
			act(request.filter { $0.key != "files" })
			return nil
		}
		guard let n = filesLeftOut.removeValue(forKey: key) else { return said }
		guard said["ok"] as? Bool == true, let say = said["say"] as? String else {
			filesKept(said, key)
			return said
		}
		let line = say + (n == 1 ? ". The file was" : ". The files were") + " not passed on: this workspace's Garrick is older than the app. Update it, then choose \(n == 1 ? "it" : "them") in Finder again."
		noticeModel.code = ""
		noticeModel.left(line, of: key)
		showReason(line)
		return said.merging(["say": line]) { _, new in new }
	}

	// An open with files was refused: the reason under the head, and Garrick's window in front of cmux with it (#1064).
	func filesKept(_ said: [String: Any], _ folder: String) {
		filesSent[folder] = nil
		let line = bandLine(said).sentence
		// cmux that does not let Garrick in has its own line there, with its steps: acted() shows it.
		if cmuxSays[(said["plain"] as? [String: Any])?["code"] as? String ?? ""] == nil {
			noticeModel.code = ""
			noticeModel.left(line, of: folder)
		}
		showReason(line)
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
		// *Set up Garrick* on the Start here card (#1065): what came of it stands in its line too, and where nothing opened the words are on the clipboard.
		let card = request["do"] as? String == "setup" ? nativeTodo?.nativeWork.overview : nil
		let noSession = { (why: String, detail: String) in
			guard let card else { return self.toast(why, detail: detail) }
			card.copySetup()
			card.setupSaid = why + " " + card.setupSaid
			self.toast(card.setupSaid, detail: detail)
		}
		guard said["ok"] as? Bool == true else {
			let line = bandLine(said)            // the plain sentence, the tool's own words as its detail (#511)
			return noSession(line.sentence, line.detail)
		}
		let apps = ["claude": (claudeBundle, "Claude"), "codex": (codexBundle, "Codex")]
		guard let key = request["key"] as? String, let (bundle, app) = apps[key],
		      let url = GarrickSession.link(key: key, text: said["url"] as? String ?? "") else {
			return noSession("That did not open a new session. Nothing was opened.", "")
		}
		if driving { return driveSession(url, app, said, card) }
		guard let appURL = NSWorkspace.shared.urlForApplication(withBundleIdentifier: bundle) else {
			noSession("\(app) is not installed here any more. Garrick no longer offers it.", "")
			return rescanLaunchers()      // no page is built (P7a)
		}
		let prompt = said["prompt"] as? String ?? ""
		let fallback = said["fallback"] as? String ?? "\(app) did not open a new session."
		let send = {
			let took = GarrickSession.open(url, prompt: prompt, opener: { NSWorkspace.shared.open($0) },
				openApp: { NSWorkspace.shared.openApplication(at: appURL, configuration: NSWorkspace.OpenConfiguration()) { _, _ in } },
				copy: { self.copyText($0) })
			self.sessionSaid(took, app, prompt, fallback, card)
		}
		guard bundle == claudeBundle, NSRunningApplication.runningApplications(withBundleIdentifier: claudeBundle).isEmpty else { return send() }
		let from = claudeLogSize()
		toast(startingClaude("a new session"))
		let cfg = NSWorkspace.OpenConfiguration()
		cfg.activates = true
		NSWorkspace.shared.openApplication(at: appURL, configuration: cfg) { _, error in
			DispatchQueue.main.async {
				guard error == nil else {
					if card != nil { return noSession("\(app) did not start.", "") }
					self.copyText(prompt)
					return self.toast("\(app) did not start. The clipboard now holds “\(prompt)”. Paste it into a new session.")
				}
				DispatchQueue.global(qos: .userInitiated).async {
					_ = awaitClaudeWindow(from: from)
					DispatchQueue.main.async { send() }
				}
			}
		}
	}

	func sessionSaid(_ took: Bool, _ app: String, _ prompt: String, _ fallback: String, _ card: OverviewModel?) {
		let line = took ? "Opened a new session in \(app) with “\(prompt)” typed in. Press Enter to send it." : fallback
		// macOS says only that the app took the link, never that a session came of it: the line names the way in that is left.
		card?.setupSaid = took ? line + " If it is not there, press Copy and paste the words into a new session in \(workspacePlace)." : line
		toast(line, alsoNotify: !took)
	}

	// --drive: the same steps with a recorder in place of the opener, the app and the clipboard, so that no case opens an app of this Mac.
	func driveSession(_ url: URL, _ app: String, _ said: [String: Any], _ card: OverviewModel?) {
		let prompt = said["prompt"] as? String ?? "", taken = nativeTodo?.nativeWork.overview.linkTaken ?? true
		let took = GarrickSession.open(url, prompt: prompt, opener: { heard.append("session:open " + $0.absoluteString); return taken },
			openApp: { heard.append("session:app " + app) }, copy: { heard.append("session:copy " + $0) })
		sessionSaid(took, app, prompt, said["fallback"] as? String ?? "", card)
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
			toast("cmux is not installed here any more. Garrick no longer offers it.")
			rescanLaunchers()      // no page is built (P7a)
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
