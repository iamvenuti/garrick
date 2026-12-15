// The app: its delegate, its state and its launch.
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import AppKit
import Carbon.HIToolbox
import IOKit.pwr_mgt
import ServiceManagement
import SwiftUI
import UniformTypeIdentifiers
import UserNotifications
import WebKit

// The narrowest the window goes, in points: the width where the page needs no sideways scroll, cuts no Todo row, and cuts or overlaps nothing
// in its head (the tab row, the theme buttons, the zone strip) on the Overview, Status and Todo tabs, rounded up to ten. Measured on the
// fixture with long Todo lines (tools/app_check.py measures it and holds this number to the measure): the page fits from 838 points. Under
// that the head wraps into rows that the header's own height does not hold, and the second lies over the page's first lines.
let windowWidthLeast: CGFloat = 840

final class StatusApp: NSObject, NSApplicationDelegate, NSWindowDelegate, NSMenuDelegate, NSMenuItemValidation, NSTextViewDelegate, WKNavigationDelegate, WKUIDelegate, WKScriptMessageHandler {
	var window: NSWindow!
	var web: WKWebView!
	var nativeTodo: NativeTodo?       // the app's own Todo tab and tab row (AppTodo.swift), drawn once the page and the helper allow it
	var exploreView: ExploreWindow?   // Explore, in a web view of its own (AppExplore.swift)
	var exploreCard: ExploreWindow?   // the same view, drawn as a card of the Overview while the setting says so (AppExplore.swift)
	var exploreViews: [ExploreWindow] { [exploreView, exploreCard].compactMap { $0 } }
	var guideView: GuideWindow?       // the Guide, in a window of its own (AppGuide.swift, 0.95.0 P4)
	var guideWrites = 0, guideFailed = 0       // --drive: how often guide.py was asked to write the Guide's page, and how often it failed
	var watcher: DispatchSourceFileSystemObject?
	var shown: Date?
	var rebuilding = false
	var notBuilt = 0
	var exploreWriting = false, exploreWroteFor = "", exploreWrites = 0, exploreWriteFailed = 0     // explore.py's runs, for a stale Explore (P6f)              // --drive: builds asked for and not made, in a driven app started with no page (N3)
	var pendingReload: DispatchWorkItem?
	var busy = false                  // BUSY_JS says the page has something a reload would lose (V1)
	var hinted = false                // the subtitle has told the user to choose Reload
	var waitingLine: String { hinted ? pageWaitingHint : pageWaiting }
	var typedDraft = false            // and whether text a user typed is what holds it (BUSY_JS's "typed")
	var newerWaiting = false          // a newer page is waiting for the page to be idle
	var shownGeneration: Int64?       // the generation of the page on show, where it carries one (V2: an older page never replaces a newer)
	var heard: [String] = []          // what --check caught instead of acting on
	var bridgeLog: [[String: Any]] = []   // --drive: every message the page sent over the bridge, in order
	var loads = 0                     // --drive: how many times the page finished loading
	var statusItem: NSStatusItem?
	var edgePanel: EdgePanel?
	// Living outside the window, as an icon or a panel: closing the window keeps the app.
	var resident: Bool { statusItem != nil || edgePanel != nil }
	var menuState: [String: Any]?     // what the page last said the menu lists
	var menuHeard: (at: Date, data: Bool, zones: Int, count: Int)?   // when the page last said it, with rows or not, and how often since launch
	var pageLoaded: Date?             // when the page last finished loading
	var settingsAsked: Date?          // Settings asked for from the menu or the panel, opened at the next load within a minute
	var pageErrors: [[String: Any]] = []   // the page's script errors since, where and of what kind
	let launched = Date()
	var again = false                 // a rebuild asked for during one: one more after it
	var againKept = false             // and whether that one may use the check's kept result
	var askedNext = false             // a person pressed Refresh: the next build passes --asked, which lets Garrick tidy long notes after it (#763)
	var hotKey: EventHotKeyRef?
	var keySpec: [String: Any]?       // the hotkey Settings set, as registered
	var askKey: EventHotKeyRef?       // the Ask box's, from any app
	var askKeySpec: [String: Any]?    // and the key it holds
	var askMenuItem: NSMenuItem?      // File › Ask Garrick…, which shows that key
	var recording = false             // a hotkey field in Settings has the keys: both hot keys let go of theirs
	var keySaid: [String: String] = [:]   // why a key was refused, said under its field
	var hotKeyHandler: EventHandlerRef?
	var menuField: MenuField?         // the icon's menu's field, made anew each time it opens
	var menuGaveBack: NSRunningApplication?   // the app in front before the menu made Garrick active (#310)
	var menuActed = false             // the menu opened something, so the app in front stays where it went
	var hourly: Timer?
	var awake: Awake = .off
	var held: [String: IOPMAssertionID] = [:]   // the sleep assertions this app holds, by type
	var agentsBusy: Bool?                       // the last check: nil when it could not tell
	// Waiting on you now (#474): the sessions stopped on a question or an approval, from the last minute's
	// agents_working.py --json. Rows carry ids, folders, states and times, never a question's text.
	var waitingRows: [[String: Any]] = []
	var waitingJSON = ""                       // the same result as text, for the page
	var waitingTimer: Timer?
	var waitingRunning = false
	var awakeTimer: Timer?
	var askPanel: AskPanel?
	var askClickGlobal: Any?          // mouse-down monitors while the box is visible and a click outside closes it (#411)
	var askClickLocal: Any?
	var askOpenedAt = Date.distantPast
	var askKeeper: Timer?             // the `keep` every askKeepEvery seconds
	var askKept = false               // whether this app has a background session kept, for quit to stop it
	var askField: AskInput!
	var askInputHeight: NSLayoutConstraint!
	var askWidthHeld: NSLayoutConstraint!   // the width the window was left at, below what a drag asks (#309)
	var askLogLeast: NSLayoutConstraint!    // the exchange's least height: one line at the text size (#309)
	var askLog: NSTextView!           // the exchange, once the window has expanded
	var askLogBox: NSScrollView!
	var askWorking: NSStackView!      // what is happening now, with Stop
	var askSpinner: NSProgressIndicator!
	var askSaid: NSTextField!
	var askStopButton: NSButton!
	var askReply: NSTextField!        // the last reply, while the window is compact
	var askFoot: NSStackView!
	var askNewButton: NSButton!
	var askTurns: [AskTurn] = []      // the exchange: only New conversation and quit clear it
	var askLayouts: [[String: Any]] = []    // --drive: the changes of layout Ask's box offered and a person chose (P2)
	var askRunning: AskRequest?       // the request on its way, which Stop interrupts
	var askExpanded = false           // grown for an answer, a question back or a wall reset; compact again on New conversation
	var askPreparing = false          // the session starting when the window opened: a request sent now waits for it once
	var askNewAfterStop = false       // Stop and start new: the new conversation starts once the request has stopped
	var askResetting = false          // a new conversation asked for and not yet started: nothing is sent until it is
	var askNextAfresh = false         // the next request starts under a divider: a new conversation began after a reply kept on screen
	var askZonePicker: NSPopUpButton! // the zone the window answers in, beside the field (#317)
	var askChoices: NSStackView!      // "Which zone?": a button for each zone, in its colour
	var askAfterReset: (() -> Void)?  // what waits for a new conversation to have started: a zone's question sent again
	var finderOn = false              // the Finder extension is switched on in System Settings (pluginkit says so)
	var linkReady = false             // the window is up: a garrick:// link can be answered
	var pendingLinks: [URL] = []      // links that arrived while the app was starting
	var askZoneAfterStop = false      // a zone picked during a request: it is stopped, then a new conversation starts under a divider

	// Each installed app's icon as --icon-<key> on the page's root, with
	// .appicons, which the page reads as "draw the ways to open a note as
	// icons". The note's own is the app macOS opens a .md file in (#318). Made once.
	lazy var iconJSON: String = {
		var urls: [String: String] = [:]
		let bundles = ["finder": "com.apple.finder", "cmux": cmuxBundle, "codex": codexBundle, "claude": claudeBundle]
		for (key, id) in bundles {
			if let app = NSWorkspace.shared.urlForApplication(withBundleIdentifier: id) { urls[key] = pngURL(NSWorkspace.shared.icon(forFile: app.path)) }
		}
		let md = URL(fileURLWithPath: workspace.path + "/AGENTS.md")
		urls["note"] = pngURL(NSWorkspace.shared.urlForApplication(toOpen: md).map { NSWorkspace.shared.icon(forFile: $0.path) }
			?? NSImage(systemSymbolName: "doc.text", accessibilityDescription: nil) ?? NSImage())
		return (try? JSONSerialization.data(withJSONObject: urls)).flatMap { String(data: $0, encoding: .utf8) } ?? "{}"
	}()
	// Process the Inbox (#634): the page's own verb first. `inboxFallback` holds the visible request for the one reply that
	// says the background run is not available; page_action.py's reply names that case, and nothing else opens a session.
	var inboxFallback: [String: String]? = nil
	var driveSent: [String] = []            // --drive: each request the app handed on, once it was handed (page_action.py started, a session to go to found)

	// The Finder extension's links (garrick://open, #346) arrive as Apple events, a cold launch's
	// first one before the window exists, so the handler is set here and a link that comes
	// too early waits for the end of applicationDidFinishLaunching.
	func applicationWillFinishLaunching(_ note: Notification) {
		NSAppleEventManager.shared().setEventHandler(self, andSelector: #selector(getURL(_:reply:)),
		                                             forEventClass: AEEventClass(kInternetEventClass), andEventID: AEEventID(kAEGetURL))
	}

	@objc func getURL(_ event: NSAppleEventDescriptor, reply: NSAppleEventDescriptor) {
		guard let text = event.paramDescriptor(forKeyword: AEKeyword(keyDirectObject))?.stringValue,
		      let url = URL(string: text) else { return }
		if linkReady { handleLink(url) } else { pendingLinks.append(url) }
	}

	// A link opens a project or a thread in an opener and nothing else. A link without this build's
	// token is dropped without a word, so a web page that fires garrick:// links cannot make the app
	// say or do anything. With the token, the folder must be one the Finder menu would offer
	// (GarrickShared.swift), the opener switched on in Settings and installed, checked again here.
	func handleLink(_ url: URL) {
		guard !checking, let link = GarrickLink.parse(url, token: linkToken) else { return }
		guard GarrickLink.openable(link.folder, workspace: workspace.path) != nil else {
			return toast("Garrick opens only a project or a thread from Finder. Nothing was opened.")
		}
		let name = link.app == "cmux" ? "cmux" : link.app.capitalized
		guard launcherOn(link.app) else {
			return toast("\(name) is switched off in Settings, under Opening work. Nothing was opened.")
		}
		guard openerInstalled(link.app) else {
			return toast("\(name) is not installed here. Nothing was opened.")
		}
		// launch() checks the folder lexically only. The folder is checked once more, symlinks resolved, right
		// before the opener gets it, and the opener gets the resolved path: nothing swapped in the meantime is opened.
		guard let now = GarrickLink.openable(link.folder, workspace: workspace.path) else {
			return toast("Garrick opens only a project or a thread from Finder. Nothing was opened.")
		}
		launch(link.app, now.path, phrase: GarrickLink.phrase(for: now))
	}

	func applicationDidFinishLaunching(_ note: Notification) {
		// The app starts as a regular one, in the Dock (the end of this file), so a launch you make goes
		// straight to the window. Only macOS opening it at login, left in the menu bar, goes out of sight,
		// and loses its Dock icon first thing: this is the first point a login launch can be told from yours.
		let outOfSight = startHidden && launchedAtLogin()
		if outOfSight { NSApp.setActivationPolicy(.accessory) }
		NSApp.mainMenu = menu()
		let config = WKWebViewConfiguration()
		// So the page, and Safari's Web Inspector, can tell the app's view from a browser's.
		config.applicationNameForUserAgent = "GarrickApp"
		config.userContentController.add(self, name: "garrick")
		config.userContentController.addUserScript(appScript())
		web = WKWebView(frame: .zero, configuration: config)
		web.navigationDelegate = self
		web.uiDelegate = self
		// Safari › Develop › this Mac lists the page, for its console and its storage.
		if #available(macOS 13.3, *) { web.isInspectable = true }
		web.allowsMagnification = true

		window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1400, height: 900),
		                  styleMask: [.titled, .closable, .miniaturizable, .resizable],
		                  backing: .buffered, defer: false)
		window.title = "Garrick"
		sharedState.read = (launch: { [unowned self] in self.readLaunch() }, counts: { [unowned self] in self.readCounts() }, place: { [unowned self] in self.readPlace() })
		sharedState.send = { [weak self] parts in self?.pushShared(parts) }   // AppShared.swift: what the surfaces share has one owner
		sharedState.watch("redraw", [.find, .counts, .launch]) { [weak self] in self?.sharedRedraw() }
		let native = NativeTodo(app: self)
		nativeTodo = native
		window.contentView = native.content(web: web)
		window.initialFirstResponder = web   // the page has the keys, as when it was the window's whole content
		window.makeFirstResponder(web)
		window.contentMinSize = NSSize(width: windowWidthLeast, height: 0)   // no narrower than where the page's head and Todo rows fit
		window.isReleasedWhenClosed = false   // closed into the menu bar, it opens again
		window.delegate = self
		window.acceptsMouseMovedEvents = true   // so the panel's edge is felt with this window in front too
		window.center()
		window.setFrameAutosaveName("GarrickStatus")   // the name it had as Garrick, so the window keeps its place
		if checking {
			// The cases (--drive) may start on a workspace with no page (0.95.0): the app's tabs come from the helper, and the window loads no page.
			if driving {
				startDriving(); startLive()
				if FileManager.default.fileExists(atPath: page.path) { load() }
				return
			}
			guard FileManager.default.fileExists(atPath: page.path) else {
				print("no page at \(page.path): build it with status.py first")   // the check would wait for it forever
				exit(1)
			}
			return load()
		}
		menuState = savedMenu()
		present()
		applyHotKeys()    // the menu's, and the Ask box's with Ask on
		if resident && defaults.bool(forKey: kAwakeWorking) { setAwake(.whileWorking) }
		if resident { startWaitingWatch() }
		startLive()
		// Out of sight, nothing brings the app forward to check the page's age.
		hourly = Timer.scheduledTimer(withTimeInterval: 3600, repeats: true) { [weak self] _ in self?.freshen() }
		if !outOfSight { showWindow() }   // a launch you make always shows something

		watch()
		if FileManager.default.fileExists(atPath: page.path) { load() }
		freshen()
		// The Ask session starts once the window is up, never before it: askCall() runs ask.py off
		// the main queue, so the window waits for none of it (#261).
		DispatchQueue.main.asyncAfter(deadline: .now() + 1) { [weak self] in
			guard let self = self else { return }
			self.askKeep()
			self.askKeeper = Timer.scheduledTimer(withTimeInterval: askKeepEvery, repeats: true) { [weak self] _ in self?.askKeep() }
		}
		syncFinderOpeners()
		refreshFinder()
		linkReady = true
		let early = pendingLinks
		pendingLinks = []
		for url in early { handleLink(url) }
	}

	// Quit stops the session this app kept. Run here and waited for, briefly: askCall() would return
	// before the app is gone. A crash or a force quit never gets here, and ask.py's lease covers those.
	func applicationWillTerminate(_ note: Notification) {
		askKeeper?.invalidate()
		guard askKept && !checking else { return }
		let p = Process()
		p.executableURL = URL(fileURLWithPath: python)
		p.arguments = [asker.path, "--workspace", workspace.path, "--json", "stop"]
		p.currentDirectoryURL = workspace
		p.standardOutput = FileHandle.nullDevice
		p.standardError = FileHandle.nullDevice
		p.standardInput = FileHandle.nullDevice
		guard (try? p.run()) != nil else { return }
		let until = Date().addingTimeInterval(2)
		while p.isRunning && Date() < until { usleep(50_000) }
		if p.isRunning { p.terminate() }
	}

	// With the icon in the menu bar, or the panel at an edge, closing the window leaves the app there.
	func applicationShouldTerminateAfterLastWindowClosed(_ app: NSApplication) -> Bool { edgePanel == nil && statusItem == nil }

	func applicationShouldHandleReopen(_ app: NSApplication, hasVisibleWindows: Bool) -> Bool {
		if !hasVisibleWindows { showWindow() }
		return true
	}

	func windowWillClose(_ note: Notification) {
		if recording { recording = false; applyHotKeys() }    // the field that had the keys goes with the window
		guard resident else { return }
		defaults.set(false, forKey: kWindowShown)
		NSApp.setActivationPolicy(.accessory)  // no Dock icon while only the menu bar's or the panel is there
	}

	@objc func showWindow(_ sender: Any? = nil) {
		NSApp.setActivationPolicy(.regular)
		window.makeKeyAndOrderFront(nil)
		NSApp.activate(ignoringOtherApps: true)
		defaults.set(true, forKey: kWindowShown)
	}

	// Settings from the menu or the panel (#34): the window forward, as Open
	// Garrick brings it, then Settings, as ⌘, opens it. A page not loaded yet, or
	// reloaded by the rebuild that coming forward can start, opens it once loaded.
	@objc func showSettings(_ sender: Any? = nil) {
		if nativeSettings.enabled { return nativeSettings.open() }       // Settings, drawn by the app: its window comes forward, not the page's
		showWindow()
		openSettings(nil)          // never the page's dialog (0.96.0, P6e): the app's own, or the helper asked again, so no page load is waited for
	}

	// Left in the Dock for days, it still checks the page's age when it comes forward.
	func applicationDidBecomeActive(_ note: Notification) { if !checking { freshen(); syncFinderOpeners(); refreshFinder() } }
}
