// The page: its load, hold and generation, and the rebuilds that make a new one.
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import AppKit
import Carbon.HIToolbox
import IOKit.pwr_mgt
import ServiceManagement
import SwiftUI
import UniformTypeIdentifiers
import UserNotifications
import WebKit

// The generation a page carries: the number its build took when it started (status.py's next_generation), in one meta
// element near the top. nil for a page with none, such as one a Garrick before 0.86.0 built, which loads as it always did.
func pageGeneration(_ url: URL) -> Int64? {
	guard let handle = try? FileHandle(forReadingFrom: url) else { return nil }
	defer { try? handle.close() }
	let head = String(decoding: handle.readData(ofLength: 16384), as: UTF8.self)
	guard let found = head.range(of: #"<meta name="garrick-generation" content="[0-9]{1,30}">"#, options: .regularExpression) else { return nil }
	guard let number = Int64(head[found].filter { $0.isNumber }) else { return nil }
	return generationInRange(number)
}

// A number more than a day past the clock is not one a build here made (a clock set back, a page restored): unreadable.
// The same rule holds for the generation the window keeps of the page on show, which the clock can pass in its turn:
// set back more than a day, it must not pass over every new page until Reload.
func generationInRange(_ number: Int64, now: Date = Date()) -> Int64? {
	Double(number) > (now.timeIntervalSince1970 + 86400) * 1e9 ? nil : number
}

func modified(_ url: URL) -> Date? {
	(try? FileManager.default.attributesOfItem(atPath: url.path))?[.modificationDate] as? Date
}

extension StatusApp {
	func load() {
		shown = modified(page)
		shownGeneration = pageGeneration(page)
		busy = false                  // the page that loads says so itself
		clearHold()
		pageErrors = []
		web.loadFileURL(page, allowingReadAccessTo: generated)
		if !helper.explores { exploreView?.refresh(); exploreCard?.refresh() }      // an older helper says nothing of Explore's page: the page's load still refreshes it
	}

	// A page that is not newer than the one on show is passed over: two builds can finish in the other order from
	// the one they started in, and the page the older one wrote must not replace the newer. A page with no
	// generation, or a window whose page has none, loads as it always did. `force` is Reload, which the user asked for.
	func reload(force: Bool = false) {
		guard modified(page) != nil else { return }
		if web.url == nil { return load() }
		let found = pageGeneration(page)
		if !force, let found, let showing = shownGeneration.flatMap({ generationInRange($0) }), found <= showing {
			shown = modified(page)
			clearHold()
			return
		}
		// The page has something a reload would lose: it stays as it is, with its text, its caret and its dialog, however
		// many builds come meanwhile. When it is idle again the newest page loads once. There is no time limit, and
		// leaving the app does not end the hold: only the page says it is idle.
		if !force && busy {
			shown = modified(page)
			newerWaiting = true
			window.subtitle = waitingLine
			return
		}
		shown = modified(page)
		shownGeneration = found
		busy = false
		clearHold()
		pageErrors = []
		web.reload()
	}

	// The page said it is busy or idle. Idle, with a newer page waiting, loads the newest page, once.
	func setBusy(_ now: Bool, typed: Bool? = nil) {
		busy = now
		typedDraft = typed ?? now
		if !now && newerWaiting { newerWaiting = false; reload() }
	}

	// A refusal of the page's own action, with a newer page waiting, only says how to see it: the page never loads under
	// a hold because of a reply. A dialog, a drag and queued ticks end by themselves, and then the page loads (S4).
	// Only a reply to an action that rebuilds counts, not a read such as a plan check or a release check.
	func refusedWhileHeld(_ request: [String: Any], _ reply: [String: Any]) {
		guard newerWaiting, rebuilds(request), reply["ok"] as? Bool == false else { return }
		hinted = true
		window.subtitle = pageWaitingHint
	}

	func clearHold() {
		newerWaiting = false
		hinted = false
		if window.subtitle == pageWaiting || window.subtitle == pageWaitingHint { window.subtitle = "" }
	}

	// With the read helper running, a change in what it reads asks for a build (AppLive.swift), so coming forward asks for none.
	// Without one, the page is rebuilt at launch and when the app comes forward once it is old, as it always was. Refresh also
	// tells the helper to read everything again.
	func freshen(force: Bool = false, kept: Bool = false) {
		if force { liveRefresh() }
		let age = modified(page).map { -$0.timeIntervalSinceNow } ?? .infinity
		// No page yet is a build whatever the helper does: there is nothing for it to have changed.
		if force || modified(page) == nil || (!helper.running && age >= rebuildWithoutHelperAfter) { rebuild(queue: force, kept: kept) }
	}

	// A rebuild asked for (queue) while one runs follows it: the one running may
	// have read the workspace before a button changed it.
	// `kept` builds with the check's last result, never running the check (--reuse-check): the build after an action that
	// saved, which changed nothing the check reads. The one queued behind a running build keeps it only if every request
	// for it asked for it.
	func rebuild(queue: Bool = false, kept: Bool = false) {
		if drivenNoPage { notBuilt += 1; return }       // N3: a driven app started with no page builds none
		guard !rebuilding else {
			if queue { againKept = again ? againKept && kept : kept }
			again = again || queue
			return
		}
		rebuilding = true
		// Only a person's own Refresh passes --asked; a rebuild the app makes itself never does, and one that keeps the check's result never.
		let asked = askedNext && !kept
		askedNext = false
		window.subtitle = "Rebuilding…"
		// The helper owns the page build's duties while the app is open (a request only). The build runs the check itself, or keeps its last result,
		// so the request leaves the check out: two runs of the check at one moment cost a second full check and settle nothing (L1). The helper's
		// start asks for the check once.
		liveDuties(check: false)
		let p = Process()
		p.executableURL = URL(fileURLWithPath: python)
		p.arguments = [builder.path, "--workspace", workspace.path] + flags + (kept ? ["--reuse-check"] : []) + (asked ? ["--asked"] : [])
		p.currentDirectoryURL = workspace
		p.standardInput = FileHandle.nullDevice     // a build reads nothing; it must not share the app's own input (--drive reads it)
		p.standardOutput = FileHandle.nullDevice
		p.standardError = FileHandle.nullDevice
		p.terminationHandler = { proc in
			DispatchQueue.main.async {
				self.rebuilding = false
				if driving { self.driveSay(["rebuilt": Int(proc.terminationStatus)]) }
				self.window.subtitle = proc.terminationStatus == 0 ? (self.newerWaiting ? self.waitingLine : "") : (self.newerWaiting ? self.waitingLine : pageDidNotRebuild)
				if self.watcher == nil { self.watch() }
				if self.web.url == nil { self.load() }
				if self.again { self.again = false; self.rebuild(kept: self.againKept) }
			}
		}
		do { try p.run() } catch {
			rebuilding = false
			window.subtitle = pageDidNotRebuild
		}
	}

	// status.py writes a temporary file and renames it over status.html, so the
	// folder is what changes. Debounced, so one rebuild is one reload.
	func watch() {
		let fd = open(generated.path, O_EVTONLY)
		guard fd >= 0 else { return }
		let src = DispatchSource.makeFileSystemObjectSource(fileDescriptor: fd, eventMask: .write, queue: .main)
		src.setEventHandler { [weak self] in
			guard let self, let m = modified(page), m != self.shown else { return }
			self.pendingReload?.cancel()
			let work = DispatchWorkItem { self.reload() }
			self.pendingReload = work
			DispatchQueue.main.asyncAfter(deadline: .now() + 0.5, execute: work)
		}
		src.setCancelHandler { close(fd) }
		src.resume()
		watcher = src
	}

	// The stored key alternates, so a second --check shows whether the first
	// one's write survived the quit.
	func webView(_ webView: WKWebView, didFinish nav: WKNavigation!) {
		if webView === web { nativeTodo?.settingsGone() }          // the page loaded again, not the graph card
		nativeTodo?.context.syncPage()
		if webView === web { nativeSettings.syncPage(); nativeStatus.syncPage() }
		if driving { loads += 1; liveLearnPage(); nativeTodo?.readHead(); nativeTodo?.nativeWork.importLayout(); nativeTodo?.nativeWork.readThought(); syncGraphCard(); return }
		guard checking else {
			pageLoaded = Date()
			liveLearnPage()
			nativeTodo?.readHead()
			nativeTodo?.nativeWork.importLayout(); nativeTodo?.nativeWork.readThought(); syncGraphCard()
			pushWaiting()
			if let asked = settingsAsked {
				settingsAsked = nil
				if -asked.timeIntervalSinceNow < 60 { openSettings(nil) }
			}
			return
		}
		web.evaluateJavaScript("""
			(function(){var k='garrick-app-check',p=null;
			try{p=localStorage.getItem(k);if(p)localStorage.removeItem(k);else localStorage.setItem(k,String(Date.now()))}catch(e){p='error: '+e}
			var row=document.querySelector('[data-card]');if(row&&window.Panel){var d=document.createElement('div');
			d.innerHTML=Panel.acts(JSON.parse(row.dataset.card));document.body.appendChild(d);
			[].forEach.call(d.querySelectorAll('button'),function(b){b.click()});d.remove()}
			var a=document.createElement('a');a.href='file:///garrick-check';document.body.appendChild(a);a.click();a.remove();
			var rb=document.getElementById('rebuild');
			return JSON.stringify({title:document.title,host:!!(window.webkit&&window.webkit.messageHandlers&&window.webkit.messageHandlers.garrick),
			rebuild:rb?rb.title:null,stored:p,
			cmux:[].filter.call(document.querySelectorAll('[data-card]'),function(r){return JSON.parse(r.dataset.card).f}).length})})()
			""") { result, error in
			DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) {
				print(result as? String ?? "error: \(String(describing: error))")
				// What a normal launch shows first, before the page answers: the menu as last saved.
				let saved = (savedMenu()?["data"] as? [String: Any])?["zones"] as? [[String: Any]] ?? []
				print("saved menu: " + (saved.isEmpty ? "none" : saved.map { "\($0["z"] as? String ?? "?") \(($0["p"] as? [[String: Any]] ?? []).count)" }
				      .joined(separator: ", ") + ", showing \(savedMenu()?["place"] as? String ?? "")"))
				// The menu bar's menu, filled from what the page sent, and its first thread pressed.
				if self.menuState != nil {
					let m = NSMenu()
					self.fill(m)
					let rows = m.items.compactMap { $0.view as? RowView }
					let threads = m.items.flatMap { $0.submenu?.items ?? [] }.filter { $0.view is RowView }.count
					print("menu: \(rows.count) projects, \(threads) threads in \(self.shownZones().count) zone(s)"
					      + (m.items.first?.view is MenuField ? ", under its field" : ", no field"))
					if let inbox = m.items.first(where: { $0.identifier?.rawValue == "inbox" }) {
						print("inbox: \(inbox.attributedTitle?.string ?? inbox.title), via \((inbox.representedObject as? [String: String])?["k"] ?? "nothing")")
					} else {
						print("inbox: none")
					}
					// The field: a thread's name finds it and Return opens it; words that find nothing ask.
					let first = self.shownZones().flatMap { $0["p"] as? [[String: Any]] ?? [] }
						.flatMap { $0["t"] as? [[String: Any]] ?? [] }.first?["n"] as? String
					if let first {
						self.fillRows(m, first)
						print("menu, finding \(first.count) letters: \(m.items.filter { $0.view is RowView }.count) rows")
						self.enter(first, closing: nil)
					}
					self.enter("\u{2042} nothing has this name", closing: nil)
					let panel = PanelModel()
					self.fillPanel(panel)
					let projects = panel.zones.flatMap { $0.rows }
					print("panel: \(projects.count) projects, \(projects.reduce(0) { $0 + $1.threads.count }) threads, "
					      + "\(projects.filter { panel.unfolded.contains($0.id) }.count) unfolded")
					rows.first?.click()
					projects.first?.open?()
				} else {
					print("menu: none")
				}
				self.startDictation()      // what the Ask box would start, heard rather than pressed
				print("heard: \(self.heard)")
				print("page errors: \(self.pageErrors.count)" + self.pageErrors.map { " line \($0["line"] ?? "?"): \($0["msg"] ?? "")" }.joined(separator: ";"))
				exit(0)
			}
		}
	}
}
