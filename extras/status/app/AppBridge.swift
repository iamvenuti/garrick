// act(), the one way the app's controls write, its reply, and the app's feedback line. The page and its bridge went in 0.97.0 (P7b).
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
	// `alsoNotify: false` keeps a message in the window only. A launcher that
	// opened at once passes it: the app it opened is in front, saying as much,
	// and a notification for every click of the menu's icons would be noise.
	// A cold start, which takes seconds, and every failure keep the notification.
	// `detail` is the tool's own text behind a plain sentence (#511): the window's toast keeps it as its title, and the
	// notification line carries the sentence alone.
	func toast(_ text: String, alsoNotify: Bool = true, detail: String = "", ok: Bool? = nil, verb: String = "") {
		sharedState.say(text, detail: detail, ok: ok, verb: verb)      // the one owner of feedback (AppShared.swift): the app's line and Explore draw it
		drawFeedback(text, detail)
		// The toast lives in the window. Asked from the menu, the panel or the
		// Ask box with the window out of sight, the answer would go unseen, so it
		// comes as a notification too.
		if alsoNotify, window == nil || !window.isVisible || !NSApp.isActive { notify(text) }
	}

	// The toast element of Explore's web views, from the owner's one line.
	func drawFeedback(_ text: String, _ detail: String) {
		let quoted = (try? String(data: JSONSerialization.data(withJSONObject: [text, detail]), encoding: .utf8)) ?? "[\"\",\"\"]"
		let code = """
			(function(a){var t=document.getElementById('toast');if(!t)return;t.textContent=a[0];t.title=a[1];t.style.opacity=1;
			clearTimeout(window.GarrickToastTimer);window.GarrickToastTimer=setTimeout(function(){t.style.opacity=0},4000)})(\(quoted))
			"""
		exploreViews.forEach { $0.web.evaluateJavaScript(code) }
	}

	func notify(_ text: String) {
		if checking { return }
		let center = UNUserNotificationCenter.current()
		center.requestAuthorization(options: [.alert]) { granted, _ in
			guard granted else { return }
			let note = UNMutableNotificationContent()
			note.title = "Garrick"
			note.body = text
			center.add(UNNotificationRequest(identifier: UUID().uuidString, content: note, trigger: nil))
		}
	}

	// A folder of this workspace that still exists, or nil, with the workspace read again.
	func inWorkspace(_ path: String) -> URL? {
		let folder = URL(fileURLWithPath: path, isDirectory: true).standardizedFileURL
		let root = workspace.standardizedFileURL.path
		var isDir: ObjCBool = false
		guard folder.path == root || folder.path.hasPrefix(root + "/"),     // the root: Process the Inbox
		      FileManager.default.fileExists(atPath: folder.path, isDirectory: &isDir), isDir.boolValue else {
			toast("That folder is not in this workspace any more. Reading the workspace again.")
			refresh()
			return nil
		}
		return folder
	}

	// The clipboard is replaced in one place only, and only where a launcher
	// cannot take the phrase itself and did open the folder: Codex and cmux.
	// The toast that follows says the clipboard now holds the phrase, so it is
	// never replaced without the user being told in the same breath.
	func copyText(_ text: String) {
		guard !text.isEmpty else { return }
		NSPasteboard.general.clearContents()
		NSPasteboard.general.setString(text, forType: .string)
	}

	// A button that changes something: page_action.py,
	// beside status.py, does it and commits it, and says what it did. The app
	// only passes the request on; the script checks every part of it. It waits
	// as long as the script takes, a slow wall check included, and every
	// request gets a reply on the page, a failed one too: the page shows a
	// request running until its reply comes.
	func act(_ request: [String: Any]) {
		guard let data = try? JSONSerialization.data(withJSONObject: request) else {
			if request["verb"] as? String == "inbox-run" { inboxFallback = nil }          // no reply will come to clear it (C9)
			return
		}
		let script = builder.deletingLastPathComponent().appendingPathComponent("page_action.py")
		guard FileManager.default.fileExists(atPath: script.path) else {
			return acted(request, ["ok": false, "say": "Garrick's actions need page_action.py in System/status."])
		}
		let p = Process()
		p.executableURL = URL(fileURLWithPath: python)
		p.arguments = [script.path, "--workspace", workspace.path, "--via", "page"]
		p.currentDirectoryURL = workspace
		let input = Pipe(), output = Pipe()
		p.standardInput = input
		p.standardOutput = output
		p.standardError = FileHandle.nullDevice
		p.terminationHandler = { _ in
			let reply = output.fileHandleForReading.readDataToEndOfFile()
			let said = (try? JSONSerialization.jsonObject(with: reply)) as? [String: Any]
			DispatchQueue.main.async {
				let reply = said ?? ["ok": false, "say": "That did not work."]
				self.acted(request, reply)
				// No build follows a reply (0.97.0, P7a): the helper reads the files the action changed and sends the documents again.
			}
		}
		do {
			try p.run()
			input.fileHandleForWriting.write(data)
			input.fileHandleForWriting.closeFile()
			if driving { driveSent.append(request["verb"] as? String ?? "") }
		} catch {
			acted(request, ["ok": false, "say": "Cannot run \(python)"])
		}
	}

	// The page asking what is running (page_action.py's "operations"), how
	// far a copy or a move of a work's files has got ("files-progress"), what
	// Settings › Memory's unsaved values would do ("memory-preview"), or a note
	// for Explore's Preview ("note-read", #206), or Settings › About's
	// Check for updates and the update it starts ("release-check", "release-update",
	// #410, which show their reply in the section), or the wall question's look at a finding ("walls-look", #548), only reads: the reply goes to
	// the page, with no toast and no rebuild, or asking would rebuild the page
	// it asks from.
	func reading(_ request: [String: Any]) -> Bool {
		// A card opened is counted ("count-card", #651) without a word and without a rebuild: the page is already showing it.
		if request["verb"] as? String == "count-card" { return true }
		if request["verb"] as? String == "first-steps" { return true }      // the Start here card's record (#959): nothing to say
		// A layout dialog's plan (#604) only shows what a change would do: no toast, and no rebuild under the dialog.
		// Only the JSON boolean true counts: the number 1 bridges to Bool in Swift, and the page's rule is `is True`.
		if request["verb"] as? String == "layout", let flag = request["check"] as? NSNumber,
		   CFGetTypeID(flag) == CFBooleanGetTypeID(), flag.boolValue { return true }
		// Opening Settings › Remote access asks for the waiting sign-ins again (#827): it changes nothing, so no toast and no rebuild.
		if request["verb"] as? String == "remote", request["action"] as? String == "waiting" { return true }
		if request["verb"] as? String == "session-url" { return true }       // opens an app: no toast of its own, no rebuild under the page
		return ["operations", "files-progress", "memory-preview", "note-read", "release-check", "release-update", "walls-look", "copy-look"].contains(request["verb"] as? String ?? "")
	}

	// The reply: the toast, then each of the app's own surfaces that sent it, which shows a park or a wake at once and ends what it
	// showed running. An action the Ask box ran (#344) is handed on the same way, without the toast: the box has its own reply.
	func acted(_ request: [String: Any], _ said: [String: Any], toasting: Bool = true) {
		if request["verb"] as? String == "band-update", request["auto"] as? Bool == true { behindBusy = false; return }          // the app's own ask (#1056): nothing is said
		if driving { driveSay(["acted": request["verb"] as? String ?? "", "ok": said["ok"] as? Bool ?? false, "built": said["built"] != nil]) }
		if approvalsHeard(request, said) { return }          // the Ask box's own reading and its yes or no (#1018)
		guard let said = heardFiles(request, said) else { return }          // an older page_action.py takes no files (AppOpen.swift, #1055)
		// Process the Inbox from the menu or the panel: with no background run to be had, the visible session opens (#634).
		if request["verb"] as? String == "inbox-run", let visible = inboxFallback {
			inboxFallback = nil
			if said["unavailable"] as? Bool == true { return openInbox(visible) }
		}
		if request["verb"] as? String == "session-url" { openNewSession(request, said) }
		// The record's answer to the app's own read, and only while one is waiting, goes to its owner of what is in flight.
		if workActions.live && request["verb"] as? String == "operations" && toasting && workActions.takeRead() { return workActions.heard(said) }
		// The reply settles the entry it belongs to, once.
		_ = workActions.replied(request, said)
		nativeTodo?.todo.replied(request, said)
		dialogCenter.replied(request, said)     // the dialog that sent it hears the reply (AppDialogs.swift)
		nativeSettings.replied(request, said)   // Settings, drawn by the app, hears the reply to a request it sent (AppSettings.swift)
		nativeStatus.replied(request, said)     // Status, drawn by the app, hears the reply to Run now and Fix (AppStatus.swift)
		nativeTodo?.nativeWork.needs.replied(request, said)      // a row's Commit them, or its Undo, sent with no page: the row's note (P7c)
		// cmux did not let Garrick in (#901): the sentence stays under the head until it is closed, and a tab that opens takes it away. The line below says it too.
		if let code = (said["plain"] as? [String: Any])?["code"] as? String, cmuxSays[code] != nil { noticeModel.show(code) }
		else if request["verb"] as? String == "open", said["ok"] as? Bool == true, !noticeModel.code.isEmpty { noticeModel.close() }
		let quiet = nativeTodo?.context.model.quietly(request, said) ?? false     // one of many that one Not now put off (AppContextGroups.swift): no toast each
		if toasting && !quiet && !reading(request) {
			let line = bandLine(said)
			toast(line.sentence, detail: line.detail, ok: said["ok"] as? Bool, verb: request["verb"] as? String ?? "")
		}
		if let both = try? JSONSerialization.data(withJSONObject: [request, said]),
		   let text = String(data: both, encoding: .utf8) {
			exploreViews.forEach { $0.heard(text, request) }
		}
	}

	// What the toast and the notification line say of a reply (#511). A failure says the plain sentence from page_action.py's
	// table, which the reply carries as "plain", and its hint for the next step; the tool's own text is the detail, never the
	// line. A failure with no row there says the fallback. A reply that says it worked, for an action the record keeps but
	// holds no outcome for, carries a "plain" too, so "saved" is only ever the record's word. A reply that asks whether to
	// do it again, or says it is under way, is not a failure and keeps its own words.
	func bandLine(_ said: [String: Any]) -> (sentence: String, detail: String) {
		let own = said["say"] as? String ?? "That did not work."
		if let plain = said["plain"] as? [String: Any], let band = plain["band"] as? String, !band.isEmpty {
			return (band, band == own ? "" : own)
		}
		// The rules' wall sentence stands alone, so an older reply that has no "plain" keeps it whole.
		if said["ok"] as? Bool == false, own.hasPrefix("A wall holds ") { return (own, "") }
		if said["ok"] as? Bool == false, said["again"] == nil, !["asked", "running", "queued"].contains(said["state"] as? String ?? "") {
			return (didNotFinish, own)
		}
		return (own, "")
	}

	// Settings › Opening work and Ask show the app's own values (Settings reads them, Explore is told them at its start).
	func appState() -> [String: Any] {
		var login: Any = NSNull()             // null: this macOS cannot add a login item this way
		if driving { login = defaults.bool(forKey: "driveLogin") }          // --drive: never the real login items (AppPreferences.swift)
		else if #available(macOS 13, *) { login = SMAppService.mainApp.status == .enabled }
		return ["menubar": defaults.bool(forKey: kMenuBar), "style": savedEdge()?.rawValue ?? "icon", "login": login,
		        "hotkey": defaults.dictionary(forKey: kHotkey)?["label"] as? String ?? "",
		        "askhotkey": askSpec()?["label"] as? String ?? "",
		        "askclose": savedAskClose().escape ? (savedAskClose().click ? "both" : "escape") : "click",
		        "askdefault": defaults.object(forKey: kAskHotkey) == nil && askSpec() != nil, "said": keySaid, "ask": askOn(), "askwhy": askCannot() ?? "",
		        "finder": finderStatus, "dictation": savedDictation().rawValue, "dictationkey": defaults.dictionary(forKey: kDictationKey)?["label"] as? String ?? ""]
	}

	func appJSON() -> String {
		(try? JSONSerialization.data(withJSONObject: appState())).flatMap { String(data: $0, encoding: .utf8) } ?? "{}"
	}
}
