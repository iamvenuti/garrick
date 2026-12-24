// Explore, in a web view of its own: the graph of the notes in a zone or a wiki, and the preview of one note. It is web content,
// the page build's second page (explore.html, beside status.html), drawn here in a window with its own web view. It keeps what the
// card on the Overview had: the zone choice, the note preview, the open action and the count. It reads the launch choices, the zone
// and the feedback from the app's one owner (AppShared.swift) and never writes. Its requests to the app are the page's own routes
// with the page's own checks: the preview of a note, the opening of a note, a new session in Claude or Codex (which builds a link and
// writes nothing), a link or a folder to open, a phrase to copy, and the zone it shows. The app refuses every other `act`, and takes
// no Find from this view.
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import AppKit
import Foundation
import WebKit

let explorePage = generated.appendingPathComponent("explore.html")

// What this view may ask the app to do with a request: read a note for the preview, open it, or build the link of a new session in
// Claude or Codex (nothing is written for it). Nothing that changes the workspace. Only the first two have a reply it draws.
let exploreVerbs = ["note-read", "note-open", "session-url"]
let exploreReplied = ["note-read", "note-open"]

// The graph as a card of the Overview: a scroll over the graph moves the Overview, not the graph (a pinch, and the card's own buttons, zoom it). A scroll over a
// part of the page that scrolls (the details panel and its linked notes, an open zone list) moves that part, and the Overview takes it over at the part's end.
// The page says, over the bridge, whether the pointer is over such a part and whether it is at its top or its bottom. The choice is made when a gesture
// begins and kept to its last momentum event, so a gesture that began on the graph never turns into a scroll of the panel half way, nor the other way.
// A file's modification time, or nil: Explore's page is loaded again only when it changed.
func modified(_ url: URL) -> Date? {
	(try? FileManager.default.attributesOfItem(atPath: url.path))?[.modificationDate] as? Date
}

final class CardWebView: WKWebView {
	var over = false                               // the pointer is over a part of the page that scrolls
	var atTop = false, atBottom = false            // and that part is at its top, at its bottom
	var latched: Bool?                             // where the gesture under way goes: true the page, false the Overview
	var sent: [Bool] = []                          // --drive: where each scroll went (true: the page's part)

	var onShown: () -> Void = {}                    // the card came back on the Overview: another tab, a fold or a hidden card had taken it off (#938)

	override func viewDidMoveToWindow() { super.viewDidMoveToWindow(); if window != nil { onShown() } }
	override func viewDidUnhide() { super.viewDidUnhide(); onShown() }

	func reset() { over = false; atTop = false; atBottom = false; latched = nil }     // a page that loads again knows nothing of where the pointer was

	func takes(_ event: NSEvent) -> Bool {
		guard over else { return false }
		let up = event.scrollingDeltaY > 0         // the content moves down: the part is read toward its top
		if event.scrollingDeltaY == 0 { return true }
		return !(up ? atTop : atBottom)
	}

	override func scrollWheel(with event: NSEvent) {
		if event.phase.contains(.began) || event.phase.contains(.mayBegin) || (event.phase.isEmpty && event.momentumPhase.isEmpty) { latched = takes(event) }
		let page = latched ?? takes(event)
		if driving { sent.append(page) }
		if page { super.scrollWheel(with: event) } else { nextResponder?.scrollWheel(with: event) }
		if event.momentumPhase.contains(.ended) || event.momentumPhase.contains(.cancelled) || event.phase.contains(.cancelled) { latched = nil }
	}
}

// Where the graph is drawn: "overview" (a card, the default) or "window" (the Explore window only), kept as "graph-place" in the settings file.
// A file that is there but cannot be read (caught in the middle of a write) keeps the last answer (0.96.0, L5); no file is the default.
var graphPlaceLast = true
func graphPlaceIsOverview() -> Bool {
	guard FileManager.default.fileExists(atPath: settingsFile.path) else { graphPlaceLast = true; return true }
	guard let data = try? Data(contentsOf: settingsFile), let saved = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any] else { return graphPlaceLast }
	graphPlaceLast = saved["graph-place"] as? String != "window"
	return graphPlaceLast
}

final class ExploreWindow: NSObject, WKNavigationDelegate, WKScriptMessageHandler, NSWindowDelegate {
	let window: NSWindow
	let web: WKWebView
	unowned let app: StatusApp
	var shown: Date?                       // the modification time of the page on show
	var loads = 0
	var ready = false                      // the page has said it is up: it has been told the owner's state
	var log: [[String: Any]] = []          // --drive: every message the view sent, in order
	var again = false                      // a newer page is waiting for the preview to close
	var opened: [[String: Any]] = []       // --drive: what the view asked the app to open, recorded where a case must open nothing
	var followed: [String] = []            // --drive: each zone the view was told to follow (N4)

	let card: Bool                         // the view is a card of the Overview (E1), not the Explore window: its window is never shown

	init(app: StatusApp, card: Bool = false) {
		self.app = app
		self.card = card
		let config = WKWebViewConfiguration()
		config.applicationNameForUserAgent = "GarrickApp"
		web = card ? CardWebView(frame: .zero, configuration: config) : WKWebView(frame: .zero, configuration: config)
		window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1000, height: 720), styleMask: [.titled, .closable, .miniaturizable, .resizable],
		                  backing: .buffered, defer: false)
		super.init()
		config.userContentController.add(self, name: "garrick")
		config.userContentController.addUserScript(script())
		web.navigationDelegate = self
		if #available(macOS 13.3, *) { web.isInspectable = true }
		window.title = "Explore"
		window.isReleasedWhenClosed = false
		if card { return }                  // the card's view is drawn in the Overview; this window is only the place its owner stands
		window.contentView = web
		window.contentMinSize = NSSize(width: 520, height: 420)
		window.delegate = self
		window.center()
		window.setFrameAutosaveName("GarrickExplore")
	}

	// What the view is told before its scripts run: the app (for the ways to open a note), that it reads notes, that it is the
	// Explore view, and the owner's whole state. Not the page's own flag, GarrickExplore, which tells the Overview to leave its card out.
	func script() -> WKUserScript {
		WKUserScript(source: """
			\(card ? "document.documentElement.classList.add('excard');window.GarrickExploreCard=true;" : "")window.GarrickApp=\(app.appJSON());window.GarrickReads=true;window.GarrickReadsNotes=true;window.GarrickExploreView=true;window.GarrickShared=\(app.sharedText());
			(function(i){var r=document.documentElement;r.classList.add('appicons');
			for(var k in i)r.style.setProperty('--icon-'+k,i[k])})(\(app.iconJSON));
			window.addEventListener('error',function(e){try{window.webkit.messageHandlers.garrick.postMessage({pageError:{line:e.lineno||0,
			col:e.colno||0,msg:String(e.message||'').replace(/(["'`]).*?\\1/g,'…').slice(0,160)}})}catch(x){}});
			""", injectionTime: .atDocumentStart, forMainFrameOnly: true)
	}

	func load() {
		ready = false
		loads += 1
		(web as? CardWebView)?.reset()
		shown = modified(explorePage)
		web.configuration.userContentController.removeAllUserScripts()
		web.configuration.userContentController.addUserScript(script())
		web.loadFileURL(explorePage, allowingReadAccessTo: generated)
	}

	// A newer page is taken at once, unless a note is open in the preview: then it waits, as the Overview's reload waits for a dialog.
	func refresh() {
		guard FileManager.default.fileExists(atPath: explorePage.path), let now = modified(explorePage), now != shown else { return }
		web.evaluateJavaScript("window.GarrickExploreBusy?window.GarrickExploreBusy():false") { [weak self] busy, _ in
			guard let self else { return }
			// The page may have been loaded while the question was out (syncGraphCard loads a newer page at once): one load for one page (L5).
			if busy as? Bool == true { self.again = true } else { self.again = false; if modified(explorePage) != self.shown { self.load() } }
		}
	}

	func open() {
		if shown == nil || modified(explorePage) != shown { load() }
		NSApp.setActivationPolicy(.regular)
		if driving { window.orderFrontRegardless() } else { window.makeKeyAndOrderFront(nil); NSApp.activate(ignoringOtherApps: true) }
	}

	// The zone picked in the menu, the panel or the page, shown as a pick is, and the zone the Threads card follows.
	func show(zone: String) { web.evaluateJavaScript("window.GarrickGraph&&window.GarrickGraph.set&&window.GarrickGraph.set(\(jsString(zone)))") }
	func follow(_ zone: String) { if driving { followed.append(zone) }; web.evaluateJavaScript("window.GarrickGraph&&window.GarrickGraph.follow&&window.GarrickGraph.follow(\(jsString(zone)))") }

	func jsString(_ s: String) -> String {
		(try? JSONSerialization.data(withJSONObject: [s])).flatMap { String(data: $0, encoding: .utf8) }.map { String($0.dropFirst().dropLast()) } ?? "\"\""
	}

	// The reply to a request the view sent (a note's preview or its opening), delivered as the page is: to this view's own script.
	func heard(_ text: String, _ request: [String: Any]) {
		guard exploreReplied.contains(request["verb"] as? String ?? "") else { return }
		web.evaluateJavaScript("(function(a){window.GarrickActed&&window.GarrickActed(a[0],a[1])})(\(text))")
	}

	func userContentController(_ c: WKUserContentController, didReceive message: WKScriptMessage) {
		guard let body = message.body as? [String: Any] else { return }
		if driving { log.append(body) }
		if let m = body["explore"] as? [String: Any] {
			if m["ready"] as? Bool == true { ready = true; app.pushShared(Set(SharedPart.allCases)) }
			if m["idle"] as? Bool == true, again { refresh() }           // the preview closed: take the page that was held
			if let sc = m["scroll"] as? [String: Any], let cw = web as? CardWebView {      // the pointer is over a part that scrolls, or is not
				cw.over = sc["over"] as? Bool == true; cw.atTop = sc["top"] as? Bool == true; cw.atBottom = sc["bottom"] as? Bool == true
			}
			return
		}
		if body["pageError"] != nil { return }
		guard !checking || driving else { return }
		if let s = body["shared"] as? [String: Any] { return app.sharedMessage(s, from: "explore") }
		if let u = body["open"] as? String, let url = URL(string: u) {
			opened.append(["open": u, "place": body["place"] as? String ?? ""])
			if !driving { app.follow(url, place: body["place"] as? String) }       // the app's own open handler, as the page's links reach it
			return
		}
		if let text = body["copy"] as? String, !text.isEmpty, body["launch"] == nil { if !driving { app.copyText(text) }; return }
		if let kind = body["launch"] as? String, let folder = body["folder"] as? String {
			opened.append(["launch": kind, "folder": folder])
			if !driving { _ = app.launch(kind, folder, phrase: body["phrase"] as? String ?? "") }
			return
		}
		// Only a note's preview and its opening: a request that changes the workspace is refused here, whatever the page says.
		if let request = body["act"] as? [String: Any], exploreVerbs.contains(request["verb"] as? String ?? "") { app.act(request) }
	}

	// A link inside the view is the app's to open, never this view's: the page sends it over the bridge, and nothing here navigates.
	// As the main view does (AppWebView.swift): this page's own file is the one place the view goes; any other navigation, a click or a
	// script's, is cancelled and handed to the app's own open, so a web link in a previewed note opens in the browser.
	func webView(_ web: WKWebView, decidePolicyFor action: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
		guard let url = action.request.url else { return decisionHandler(.cancel) }
		if url.isFileURL && url.standardizedFileURL.path == explorePage.standardizedFileURL.path { return decisionHandler(.allow) }
		decisionHandler(.cancel)
		if driving { opened.append(["navigation": url.absoluteString]); return }
		if !checking { app.follow(url) }
	}

	func webView(_ web: WKWebView, didFinish navigation: WKNavigation!) {
		if again { refresh() }
	}

	// A resident app (the menu bar's icon or the panel) has a Dock icon only while a window is up: the main window's close takes it away, and so does this one's.
	func windowWillClose(_ note: Notification) {
		guard app.resident, !app.window.isVisible else { return }
		NSApp.setActivationPolicy(.accessory)
	}

	// What --drive and the cases read of this view: whether it is up, how often it loaded, what it sent.
	func state() -> [String: Any] {
		["open": window.isVisible, "loads": loads, "ready": ready, "messages": log.count, "title": window.title, "opened": opened]
	}
}

extension StatusApp {
	// The graph's card follows the setting: made and loaded while it says "overview" and the page has an Explore page, taken away when it says "window".
	func syncGraphCard() {
		guard let n = nativeTodo else { return }
		let o = n.nativeWork.overview
		if graphPlaceIsOverview() && FileManager.default.fileExists(atPath: explorePage.path) {
			if exploreCard == nil {
				exploreCard = ExploreWindow(app: self, card: true)
				(exploreCard?.web as? CardWebView)?.onShown = { [weak self] in DispatchQueue.main.async { self?.exploreShown() } }
			}
			if let c = exploreCard, c.shown == nil || modified(explorePage) != c.shown { c.load() }
			exploreCard?.web.setAccessibilityIdentifier("overview-graph")
			o.graphView = exploreCard?.web
			o.graphOn = true
		} else {
			o.graphOn = false
			o.graphView = nil
			exploreCard = nil
		}
		n.nativeWork.layout()
	}

	// The zone a person opened on the Threads card (0.99.0, T2): every Explore view, the Overview's card and the window, shows it while Settings' *The graph
	// follows the zone you read* is on. Off, the graph stays where it is.
	func graphFollows(_ zone: String) {
		guard nativeSettings.model.follows else { return }
		exploreViews.forEach { $0.follow(zone) }
	}

	// The helper's `explore` document (0.95.0, P5): Explore's page was written again. The window and the graph card take a newer page
	// (each waits while a note is open in its preview), and the graph card is made or taken away as the page and the setting say, with no
	// status page loading first.
	func exploreFromHelper() {
		helper.explores = true
		exploreView?.refresh()
		exploreCard?.refresh()
		syncGraphCard()
		let doc = helper.docs["explore"]
		exploreStale = doc?["stale"] as? Bool == true ? "\(doc?["notes"] ?? "")" : nil
		exploreShown()
	}

	// Explore or its card may have come on screen, or its page may have become older than its notes (#938): a stale page is written again only while
	// one of them can be seen, so a note that changes with Explore closed costs nothing, and the next look at Explore runs explore.py once.
	func exploreShown() {
		if let notes = exploreStale, exploreOnScreen() { writeExplore(for: notes) }
	}

	// Whether a person can see Explore: its window, or its card on the Overview (or, with no page yet, the Overview that would hold the card).
	func exploreOnScreen() -> Bool {
		func seen(_ w: NSWindow?) -> Bool {
			guard let w else { return false }
			if driving && w === window { return true }                     // --drive never shows the main window: a case counts it as up
			guard w.isVisible, !w.isMiniaturized else { return false }
			return driving || w.occlusionState.contains(.visible)          // behind another window, or on a locked screen, nothing is seen
		}
		if seen(exploreView?.window) { return true }
		if let web = exploreCard?.web { return seen(web.window) && !web.isHiddenOrHasHiddenAncestor }
		guard seen(window), graphPlaceIsOverview(), !FileManager.default.fileExists(atPath: explorePage.path) else { return false }
		return nativeTodo?.nativeWork.pane?.isHidden == false
	}

	// Asked again each time something comes on screen: a window that is opened, uncovered or taken out of the Dock. The card says for itself when the
	// Overview draws it again (CardWebView).
	func watchExplore() {
		for name in [NSWindow.didChangeOcclusionStateNotification, NSWindow.didDeminiaturizeNotification, NSWindow.didBecomeKeyNotification] {
			NotificationCenter.default.addObserver(self, selector: #selector(exploreMayShow(_:)), name: name, object: nil)
		}
	}

	@objc func exploreMayShow(_ note: Notification) {
		if exploreStale != nil { DispatchQueue.main.async { self.exploreShown() } }
	}

	// Explore's page is older than the notes it draws (0.96.0, P6f): explore.py writes it again, once for each change the helper saw, one run at a
	// time, and the helper's next `explore` document has the window and the graph card take it. The app builds no status page (0.97.0, P7a), so
	// it runs explore.py in every start where the helper says Explore is stale, page or none (M5 of 0.96.0); the helper itself never writes.
	func writeExplore(for key: String) {
		guard !exploreWriting, key != exploreWroteFor else { return }
		exploreWroteFor = key
		exploreWriting = true
		exploreWrites += 1
		let p = Process()
		p.executableURL = URL(fileURLWithPath: python)
		// The page flags it was built with (make-app.sh -- --no-graph), which explore.py keeps for the nightly run too (M2 of 0.98.0).
		p.arguments = [builder.deletingLastPathComponent().appendingPathComponent("explore.py").path, "--workspace", workspace.path]
			+ flags.filter { $0 == "--no-graph" || $0 == "--no-cmux" }
		p.currentDirectoryURL = workspace
		p.standardInput = FileHandle.nullDevice
		p.standardOutput = FileHandle.nullDevice
		p.standardError = FileHandle.nullDevice
		p.terminationHandler = { proc in
			DispatchQueue.main.async {
				self.exploreWriting = false
				if proc.terminationStatus != 0 { self.exploreWriteFailed += 1 }      // the page written before stays Explore's
			}
		}
		do { try p.run() } catch { exploreWriting = false; exploreWriteFailed += 1; return }
		DispatchQueue.main.asyncAfter(deadline: .now() + guideTimeLimit) { if p.isRunning { p.terminate() } }
	}

	// The page's message for the view: the head's Explore button opens it.
	func exploreMessage(_ m: [String: Any]) {
		if m["open"] as? Bool == true { openExplore(nil) }
	}

	@objc func openExplore(_ sender: Any?) {
		guard FileManager.default.fileExists(atPath: explorePage.path) else {
			if let notes = exploreStale { writeExplore(for: notes) }
			return toast(exploreWriting ? "Explore is being written. Try again in a moment." : "Explore has no page yet. Choose Refresh and try again in a moment.")
		}
		if exploreView == nil { exploreView = ExploreWindow(app: self) }
		exploreView?.open()
		exploreShown()
	}
}
