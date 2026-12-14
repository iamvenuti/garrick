// The bridge to the page: its messages, act() and what the page is told of the app.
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
		sharedState.say(text, detail: detail, ok: ok, verb: verb)      // the one owner of feedback (AppShared.swift): the page and Explore draw it
		drawFeedback(text, detail)
		// The toast lives in the window. Asked from the menu, the panel or the
		// Ask box with the window out of sight, the answer would go unseen, so it
		// comes as a notification too.
		if alsoNotify, window == nil || !window.isVisible || !NSApp.isActive { notify(text) }
	}

	// The toast element of each web view the app has, from the owner's one line: the page's and Explore's say the same.
	func drawFeedback(_ text: String, _ detail: String) {
		let quoted = (try? String(data: JSONSerialization.data(withJSONObject: [text, detail]), encoding: .utf8)) ?? "[\"\",\"\"]"
		let code = """
			(function(a){var t=document.getElementById('toast');if(!t)return;t.textContent=a[0];t.title=a[1];t.style.opacity=1;
			clearTimeout(window.GarrickToastTimer);window.GarrickToastTimer=setTimeout(function(){t.style.opacity=0},4000)})(\(quoted))
			"""
		web.evaluateJavaScript(code)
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

	func userContentController(_ c: WKUserContentController, didReceive message: WKScriptMessage) {
		guard let body = message.body as? [String: Any] else { return }
		if driving { bridgeLog.append(body) }          // what the page sent, for the cases to count
		// BUSY_JS's: whether the page has text, a dialog, a drag or ticks a reload would lose. Read only: it never reaches act().
		if let b = body["busy"] as? Bool { return setBusy(b, typed: body["typed"] as? Bool) }
		if let e = body["pageError"] as? [String: Any] {   // appScript's: the page's script stopped somewhere
			pageErrors = Array((pageErrors + [e]).suffix(5))
			return
		}
		if let m = body["menu"] {
			if checking { helper.page = m as? [String: Any]; helper.pageHeard = true; menuState = composeMenu(); liveSendInputs(); liveLearnPage(); return heard.append("menu") }  // --drive and --check build no page of their own: only the cases ask
			let data = (m as? [String: Any])?["data"] as? [String: Any]
			menuHeard = (Date(), data != nil, (data?["zones"] as? [Any])?.count ?? -1, (menuHeard?.count ?? 0) + 1)
			return setMenu(m as? [String: Any])
		}
		// What is in flight is the app's (AppActions.swift): the page asks it to act and to queue a tick. --check
		// builds no page of its own, and --drive only counts what would go (unless a case says --worklive).
		if let work = body["work"] as? [String: Any], !checking || driving { return workMessage(work) }
		// What the page tells the owner of Find, the zone and the launch choices (AppShared.swift): never a write.
		if let shared = body["shared"] as? [String: Any], !checking || driving { return sharedMessage(shared, from: "page") }
		if let open = body["explore"] as? [String: Any], !checking || driving { return exploreMessage(open) }
		// A button the page drew for a dialog the app draws (AppDialogs.swift): the app opens it, and the page draws none.
		if let dialog = body["dialog"] as? [String: Any], !checking || driving { return dialogMessage(dialog) }
		// The page's tab row, and the tab it shows (AppTodo.swift): the app draws the row once it can draw Todo.
		if body["tabs"] is [Any] { return nativeTodo?.pageTabs(body) ?? () }
		if let name = body["tab"] as? String { return nativeTodo?.pageTab(name) ?? () }
		if let c = body["context"] as? [String: Any] { return nativeTodo?.context.openFromPage(c) ?? () }      // a link the page draws that names a place (AppContext.swift)
		if let s = body["settings"] as? [String: Any] { return nativeSettings.openFromPage(s) }      // a link or a button of the page that names Settings (AppSettings.swift)
		if body["resetOverview"] as? Bool == true { nativeTodo?.nativeWork.threads.resetFolds(); return nativeTodo?.nativeWork.overview.reset() ?? () }      // Reset view in Settings: the app's Overview layout goes too
		if body["settingsClosed"] as? Bool == true { return nativeTodo?.settingsClosed() ?? () }      // Settings, shown over a tab the app draws, is closed (AppHead.swift)
		// A case that asked for --worklive also has the page's own requests sent, as an app that is not checking does.
		if driving, CommandLine.arguments.contains("--worklive"), let request = body["act"] as? [String: Any] { return act(request) }
		if checking { return heard.append(body.keys.sorted().joined(separator: "+")) }
		if let u = body["open"] as? String, let url = URL(string: u) { return follow(url, place: body["place"] as? String) }
		if let row = body["reveal"] as? [String: Any] { return revealBoth(row) }
		if let save = body["save"] as? [String: Any] { return saveVersion(save) }
		if let request = body["app"] as? [String: Any] { return setting(request) }
		if let id = body["waitingGo"] as? String { return goToWaiting(id) }
		// A Copy button's own text. A launch carries the phrase too, for an app
		// built before 0.28.0; here the launcher owns the clipboard and says
		// when it replaced it, so the copy is left to it and never happens twice.
		if let text = body["copy"] as? String, !text.isEmpty, body["launch"] == nil {
			NSPasteboard.general.clearContents()
			NSPasteboard.general.setString(text, forType: .string)
		}
		if let app = body["launch"] as? String, let folder = body["folder"] as? String {
			launch(app, folder, phrase: body["phrase"] as? String ?? "", desk: body["dk"] != nil)
		} else if let folder = body["cmux"] as? String {
			openInCmux(folder)                 // a page built before Open in Claude and Codex
		}
		if body["rebuild"] as? Bool == true { if body["asked"] as? Bool == true { askedNext = true }; freshen(force: true) }
		if let request = body["act"] as? [String: Any] { act(request) }
	}

	// Save a copy, on an earlier version of a work's file (#189): macOS's own
	// Save panel, as a sheet on the window, on Downloads, with the name the
	// page gives it ("Launch brief, 3 days ago.docx"). The place chosen goes
	// to page_action.py's `work-file`, which writes the version there as a
	// file of its own and refuses the user's folder and Garrick's copy. Nothing
	// is ever put back over the file itself.
	func saveVersion(_ save: [String: Any]) {
		guard var request = save["act"] as? [String: Any] else { return }
		let panel = NSSavePanel()
		panel.canCreateDirectories = true
		panel.nameFieldStringValue = save["name"] as? String ?? "Earlier version"
		panel.message = "Save this version as a separate file. The file in the work is not changed."
		panel.prompt = "Save"
		panel.directoryURL = URL(fileURLWithPath: NSHomeDirectory() + "/Downloads", isDirectory: true)
		panel.beginSheetModal(for: window) { [weak self] response in
			guard let self, response == .OK, let url = panel.url else { return }
			request["to"] = url.path
			self.act(request)
		}
	}

	// A folder of this workspace that still exists, or nil, with the page rebuilt.
	func inWorkspace(_ path: String) -> URL? {
		let folder = URL(fileURLWithPath: path, isDirectory: true).standardizedFileURL
		let root = workspace.standardizedFileURL.path
		var isDir: ObjCBool = false
		guard folder.path == root || folder.path.hasPrefix(root + "/"),     // the root: Process the Inbox
		      FileManager.default.fileExists(atPath: folder.path, isDirectory: &isDir), isDir.boolValue else {
			toast("That folder is not in this workspace any more. Rebuilding the page.")
			freshen(force: true)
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
			return acted(request, ["ok": false, "say": "This page's actions need page_action.py beside status.py."])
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
				self.refusedWhileHeld(request, reply)
				// A reply that says `"built": true` has settled the page itself: page_action.py asked for the one
				// build (#344), which an older page_action.py still does for this app's own actions. One without the key
				// (a refusal, a read, a verb it does not build for, and since 0.86.0 every action that saved) rebuilds here,
				// at once. A reply that says it saved builds with the check's kept result, as the asked-for build does.
				if self.rebuilds(request) && reply["built"] == nil { self.freshen(force: true, kept: reply["outcome"] as? String == "saved") }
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
		// A layout dialog's plan (#604) only shows what a change would do: no toast, and no rebuild under the dialog.
		// Only the JSON boolean true counts: the number 1 bridges to Bool in Swift, and the page's rule is `is True`.
		if request["verb"] as? String == "layout", let flag = request["check"] as? NSNumber,
		   CFGetTypeID(flag) == CFBooleanGetTypeID(), flag.boolValue { return true }
		// Opening Settings › Remote access asks for the waiting sign-ins again (#827): it changes nothing, so no toast and no rebuild.
		if request["verb"] as? String == "remote", request["action"] as? String == "waiting" { return true }
		if request["verb"] as? String == "session-url" { return true }       // opens an app: no toast of its own, no rebuild under the page
		return ["operations", "files-progress", "memory-preview", "note-read", "release-check", "release-update", "walls-look"].contains(request["verb"] as? String ?? "")
	}

	// What changes nothing the page shows is not followed by a rebuild, which
	// would reload the page under the preview: a request that only reads, and
	// a note opened in its own app from it ("note-open"), which still toasts.
	func rebuilds(_ request: [String: Any]) -> Bool { !reading(request) && request["verb"] as? String != "note-open" }

	// The reply: the toast, then the page, which shows a park or a wake at once
	// (the rebuild confirms it) and ends what it showed running.
	// An action the Ask box ran (#344) is handed to the page the same way, without the toast: the box
	// has its own reply, and the row moves as fast as after a button.
	func acted(_ request: [String: Any], _ said: [String: Any], toasting: Bool = true) {
		if driving { driveSay(["acted": request["verb"] as? String ?? "", "ok": said["ok"] as? Bool ?? false, "built": said["built"] != nil]) }
		// Process the Inbox from the menu or the panel: with no background run to be had, the visible session opens (#634).
		if request["verb"] as? String == "inbox-run", let visible = inboxFallback {
			inboxFallback = nil
			if said["unavailable"] as? Bool == true { return openInbox(visible) }
		}
		if request["verb"] as? String == "session-url" { openNewSession(request, said) }
		// The record's answer to the app's own read, and only while one is waiting, goes to its owner of what is in flight.
		if workActions.live && request["verb"] as? String == "operations" && toasting && workActions.takeRead() { return workActions.heard(said) }
		// The reply settles the entry it belongs to, once; the page is told what it must still do with it.
		let settled = workActions.replied(request, said)
		nativeTodo?.todo.replied(request, said)
		dialogCenter.replied(request, said)     // the dialog that sent it hears the reply (AppDialogs.swift)
		nativeSettings.replied(request, said)   // Settings, drawn by the app, hears the reply to a request it sent (AppSettings.swift)
		nativeStatus.replied(request, said)     // Status, drawn by the app, hears the reply to Run now and Fix (AppStatus.swift)
		if toasting && !reading(request) {
			let line = bandLine(said)
			toast(line.sentence, detail: line.detail, ok: said["ok"] as? Bool, verb: request["verb"] as? String ?? "")
		}
		if let both = try? JSONSerialization.data(withJSONObject: [request, said]),
		   let text = String(data: both, encoding: .utf8) {
			exploreViews.forEach { $0.heard(text, request) }
			web.evaluateJavaScript("(function(a){window.GarrickWorkFlags={swallow:\(settled.swallow),hide:\(settled.hide)};window.GarrickActed&&window.GarrickActed(a[0],a[1])})(\(text))")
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

	// Settings › Opening work and Ask show the app's own values: they are put in the page
	// before it runs, and again whenever one changes.
	func appState() -> [String: Any] {
		var login: Any = NSNull()             // null: this macOS cannot add a login item this way
		if driving { login = defaults.bool(forKey: "driveLogin") }          // --drive: never the real login items (AppPreferences.swift)
		else if #available(macOS 13, *) { login = SMAppService.mainApp.status == .enabled }
		return ["menubar": defaults.bool(forKey: kMenuBar), "style": savedEdge()?.rawValue ?? "icon", "login": login,
		        "hotkey": defaults.dictionary(forKey: kHotkey)?["label"] as? String ?? "",
		        "askhotkey": askSpec()?["label"] as? String ?? "",
		        "askclose": savedAskClose().escape ? (savedAskClose().click ? "both" : "escape") : "click",
		        "askdefault": defaults.object(forKey: kAskHotkey) == nil && askSpec() != nil, "said": keySaid, "ask": askOn(),
		        "finder": finderStatus, "dictation": savedDictation().rawValue, "dictationkey": defaults.dictionary(forKey: kDictationKey)?["label"] as? String ?? ""]
	}

	func appJSON() -> String {
		(try? JSONSerialization.data(withJSONObject: appState())).flatMap { String(data: $0, encoding: .utf8) } ?? "{}"
	}

	// GarrickReads tells the page this app answers a request that only reads, so
	// it may ask what is running (page_action.py's "operations"); GarrickReadsFiles,
	// that it answers how far a copy or a move has got (#189); GarrickReadsMemory,
	// that it counts what Settings › Memory would do (#108); GarrickReadsNotes,
	// that it reads a note for Explore's Preview (#206); and GarrickSaves,
	// that Save a copy opens its Save panel. An app without
	// it is never asked, and the page works as it did before the record. It is
	// set at document start, before the page's own scripts run.
	func appScript() -> WKUserScript {
		WKUserScript(source: """
			window.GarrickApp=\(appJSON());window.GarrickReads=true;window.GarrickTabs=true;\(nativeTodo?.enabled == true ? "window.GarrickTodo=true;window.GarrickHead=true;" : "")\(nativeTodo?.context.enabled == true ? "window.GarrickContext=true;" : "")\(nativeSettings.enabled ? "window.GarrickSettings=true;" : "")\(nativeStatus.enabled ? "window.GarrickStatus=true;" : "")\(workActions.withheld ? "" : "window.GarrickWork=true;")window.GarrickReadsFiles=true;window.GarrickSaves=true;window.GarrickReadsMemory=true;window.GarrickReadsNotes=true;window.GarrickExplore=true;window.GarrickShared=\(sharedText());
			window.GarrickDialogs=\(dialogFlags());
			(function(i){var r=document.documentElement;r.classList.add('appicons');
			for(var k in i)r.style.setProperty('--icon-'+k,i[k])})(\(iconJSON));
			window.addEventListener('error',function(e){try{window.webkit.messageHandlers.garrick.postMessage({pageError:{line:e.lineno||0,
			col:e.colno||0,msg:String(e.message||'').replace(/(["'`]).*?\\1/g,'…').slice(0,160)}})}catch(x){}});
			""", injectionTime: .atDocumentStart, forMainFrameOnly: true)
	}

	func pushAppState() {
		web.configuration.userContentController.removeAllUserScripts()
		web.configuration.userContentController.addUserScript(appScript())
		web.evaluateJavaScript("window.GarrickAppSet&&window.GarrickAppSet(\(appJSON()))")
	}
}
