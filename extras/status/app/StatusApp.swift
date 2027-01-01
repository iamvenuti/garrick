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

// The narrowest the window goes, in points: the width where the app's own tab row, head and rows cut and overlap nothing on the Overview,
// Status, Todo and Context tabs, rounded up to ten. It was the page's measure (838 points) until 0.96.0; with no page (0.97.0, P7b) it is held
// on the app's own rows (tools/app_check_nopage.py measures them at this width).
let windowWidthLeast: CGFloat = 840

final class StatusApp: NSObject, NSApplicationDelegate, NSWindowDelegate, NSMenuDelegate, NSMenuItemValidation, NSTextViewDelegate {
	var window: NSWindow!
	var nativeTodo: NativeTodo?       // the app's own Todo tab and tab row (AppTodo.swift), drawn once the page and the helper allow it
	var exploreView: ExploreWindow?   // Explore, in a web view of its own (AppExplore.swift)
	var exploreCard: ExploreWindow?   // the same view, drawn as a card of the Overview while the setting says so (AppExplore.swift)
	var exploreViews: [ExploreWindow] { [exploreView, exploreCard].compactMap { $0 } }
	var guideView: GuideWindow?       // the Guide, in a window of its own (AppGuide.swift, 0.95.0 P4)
	var guideWrites = 0, guideFailed = 0       // --drive: how often guide.py was asked to write the Guide's page, and how often it failed
	var exploreStale: String?         // a note changed after Explore's page was written, by the time the helper saw it: the page is written when Explore is next seen (#938)
	var exploreWriting = false, exploreWroteFor = "", exploreWrites = 0, exploreWriteFailed = 0     // explore.py's runs, for a stale Explore (P6f, P7a)
	var heard: [String] = []          // --drive: what a case caught instead of acting on (a launch, a dictation, a menu's row)
	var bridgeLog: [[String: Any]] = []   // --drive: every request the app's own controls handed to act(), in order
	var statusItem: NSStatusItem?
	var edgePanel: EdgePanel?
	// Living outside the window, as an icon or a panel: closing the window keeps the app.
	var resident: Bool { statusItem != nil || edgePanel != nil }
	var menuState: [String: Any]?     // what the menu lists: the helper's `menu` document, else the menu last saved
	let launched = Date()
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
	var liveLogShown = 0, liveTries = 0    // --drive: how often Show the log and Try again were asked (P7d)
	var liveLogWindow: NSWindow?      // the helper's log, shown (P7d)
	var awake: Awake = .off
	var held: [String: IOPMAssertionID] = [:]   // the sleep assertions this app holds, by type
	var agentsBusy: Bool?                       // the last check: nil when it could not tell
	// Waiting on you now (#474): the sessions stopped on a question or an approval, from the last minute's
	// agents_working.py --json. Rows carry ids, folders, states and times, never a question's text.
	var waitingRows: [[String: Any]] = []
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
	var askPermitRow: NSStackView!    // the permission to press the dictation key is missing: its sentence and *Open System Settings* (#946)
	var askPermitText: NSTextField!
	var askFoot: NSStackView!
	var askNewButton: NSButton!
	var askTurns: [AskTurn] = []      // the exchange: only New conversation and quit clear it
	var askLayouts: [[String: Any]] = []    // --drive: the changes of layout Ask's box offered and a person chose (P2)
	var askRunning: AskRequest?       // the request on its way, which Stop interrupts
	var driveAskOpen = false          // --drive: a case says the Ask window is open, since a driven app never shows it (AppRestart.swift)
	var askCutTo: CGFloat?            // the height a small screen cut the window to: never kept as the height a person chose (#894)
	var askExpanded = false           // grown for an answer, a question back or a wall reset; compact again on New conversation
	var askPreparing = false          // the session starting when the window opened: a request sent now waits for it once
	var askNewAfterStop = false       // Stop and start new: the new conversation starts once the request has stopped
	var askResetting = false          // a new conversation asked for and not yet started: nothing is sent until it is
	var askNextAfresh = false         // the next request starts under a divider: a new conversation began after a reply kept on screen
	var askZonePicker: NSPopUpButton! // the zone the window answers in, beside the field (#317)
	var askApproval: NSView!          // an action of a session that waits for a yes (AppApprovals.swift)
	var approvalTimer: Timer?
	var askChoices: NSStackView!      // "Which zone?": a button for each zone, in its colour
	var askAfterReset: (() -> Void)?  // what waits for a new conversation to have started: a zone's question sent again
	var finderOn = false              // the Finder extension is switched on in System Settings (pluginkit says so)
	var linkReady = false             // the window is up: a garrick:// link can be answered
	var pendingLinks: [URL] = []      // links that arrived while the app was starting
	var askZoneAfterStop = false      // a zone picked during a request: it is stopped, then a new conversation starts under a divider

	// Each installed app's icon as --icon-<key> on Explore's root, with .appicons, which Explore reads as "draw the ways to open a
	// note as icons". The note's own is the app macOS opens a .md file in (#318). Made once.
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
	// (GarrickShared.swift), each file it names one the menu would take in that folder, and the opener
	// switched on in Settings and installed, checked again here. One bad file, and nothing opens.
	func handleLink(_ url: URL) {
		guard !checking, let link = GarrickLink.parse(url, token: linkToken) else { return }
		// With files, a refusal stays under the head and brings the window forward (#1064); without, it is said as before.
		let refuse = { (why: String) in link.files.isEmpty ? self.toast(why) : self.filesLeft(why, link.folder) }
		guard GarrickLink.openable(link.folder, workspace: workspace.path) != nil else {
			return refuse("Garrick opens only a project or a thread from Finder. Nothing was opened.")
		}
		if let why = filesRefused(link.files, in: link.folder) { return filesLeft(why, link.folder) }
		let name = link.app == "cmux" ? "cmux" : link.app.capitalized
		guard launcherOn(link.app) else {
			return refuse("\(name) is switched off in Settings, under Opening work. Nothing was opened.")
		}
		guard openerInstalled(link.app) else {
			return refuse("\(name) is not installed here. Nothing was opened.")
		}
		// launch() checks the folder lexically only. The folder and the files are checked once more, symlinks resolved, right
		// before the opener gets them, and the opener gets the resolved path: nothing swapped in the meantime is opened.
		guard let now = GarrickLink.openable(link.folder, workspace: workspace.path) else {
			return refuse("Garrick opens only a project or a thread from Finder. Nothing was opened.")
		}
		if let why = filesRefused(link.files, in: now.path) { return filesLeft(why, now.path) }
		guard link.files.isEmpty else { return launchFiles(link.app, now, link.files) }
		launch(link.app, now.path, phrase: GarrickLink.phrase(for: now))
	}

	func applicationDidFinishLaunching(_ note: Notification) {
		// The app starts as a regular one, in the Dock (the end of this file), so a launch you make goes
		// straight to the window. Only macOS opening it at login, left in the menu bar, goes out of sight,
		// and loses its Dock icon first thing: this is the first point a login launch can be told from yours.
		// An update that opened the app again (#906) brings it back the same way.
		let outOfSight = startHidden && (launchedAtLogin() || afterUpdate)
		if outOfSight { leaveDock() }
		NSApp.mainMenu = menu()
		// --check was the page's self-test; with no page it is retired (0.97.0, decision 7): the cases drive the app with --drive.
		if checking && !driving {
			print("--check is retired: Garrick.app has no page to check (0.97.0). Run tools/app_check.py, which drives the app with --drive.")
			exit(2)
		}

		window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1400, height: 900),
		                  styleMask: [.titled, .closable, .miniaturizable, .resizable],
		                  backing: .buffered, defer: false)
		window.title = "Garrick"
		sharedState.read = (launch: { [unowned self] in self.readLaunch() }, counts: { [unowned self] in self.readCounts() }, place: { [unowned self] in self.readPlace() })
		sharedState.send = { [weak self] parts in self?.pushShared(parts) }   // AppShared.swift: what the surfaces share has one owner
		sharedState.watch("redraw", [.find, .counts, .launch]) { [weak self] in self?.sharedRedraw() }
		let native = NativeTodo(app: self)
		// The app is where every request leaves for page_action.py. The page's first message named it until 0.97.0; with no page, a list drawn
		// before the Todo tab (the Threads list's Park, a Waiting row's button) would send to no one (P7b).
		workActions.app = self
		nativeTodo = native
		dockBadge.watch(native)
		window.contentView = native.content()      // the app's own tab row, head and tabs: the window holds no web view (0.97.0, P7b)
		window.contentMinSize = NSSize(width: windowWidthLeast, height: 0)   // no narrower than where the app's head and rows fit
		window.isReleasedWhenClosed = false   // closed into the menu bar, it opens again
		window.delegate = self
		window.acceptsMouseMovedEvents = true   // so the panel's edge is felt with this window in front too
		window.center()
		window.setFrameAutosaveName("GarrickStatus")   // the name it had as Garrick, so the window keeps its place
		if driving { checkAppBuild() }          // only where a case asks (#933)
		watchExplore()
		if driving { startDriving(); startLive(); return }      // the cases (--drive): the app's tabs come from the helper, as in every start
		menuState = savedMenu()
		present()
		applyHotKeys()    // the menu's, and the Ask box's with Ask on
		if resident && defaults.bool(forKey: kAwakeWorking) { setAwake(.whileWorking) }
		if resident { startWaitingWatch() }
		startLive()
		checkAppBuild()       // older than its code? (#933)
		// The duties a page build ran in passing keep its cadence with no build (0.97.0, P7a): at the helper's start, at Refresh, hourly, and the outbox
		// when a zone's outbox folder changes (AppLive.swift).
		hourly = Timer.scheduledTimer(withTimeInterval: 3600, repeats: true) { [weak self] _ in self?.liveHourly() }
		if !outOfSight { if afterUpdate { window.orderFront(nil) } else { showWindow() } }   // a launch you make always shows something; after an update it takes no keys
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
	func applicationShouldTerminateAfterLastWindowClosed(_ app: NSApplication) -> Bool { DockRules.quits(resident: resident, keeps: dockKeeps()) }

	func applicationShouldHandleReopen(_ app: NSApplication, hasVisibleWindows: Bool) -> Bool {
		if DockRules.opens(anyWindow: hasVisibleWindows, mainWindow: window.isVisible, keeps: dockKeeps()) { showWindow() }
		return true
	}

	func windowWillClose(_ note: Notification) {
		if recording { recording = false; applyHotKeys() }    // the field that had the keys goes with the window
		guard DockRules.staysShut(resident: resident, keeps: dockKeeps()) else { return }
		defaults.set(false, forKey: kWindowShown)
		leaveDock()  // no Dock icon while only the menu bar's or the panel is there
	}

	@objc func showWindow(_ sender: Any? = nil) {
		NSApp.setActivationPolicy(.regular)
		dockBadge.again()
		window.makeKeyAndOrderFront(nil)
		NSApp.activate(ignoringOtherApps: true)
		defaults.set(true, forKey: kWindowShown)
	}

	// Settings from the menu or the panel (#34): the window forward, as Open Garrick brings it, then Settings, as ⌘, opens it.
	@objc func showSettings(_ sender: Any? = nil) {
		if nativeSettings.enabled { return nativeSettings.open() }       // Settings, drawn by the app: its window comes forward, not the page's
		showWindow()
		openSettings(nil)          // the app's own Settings, or the helper asked again (0.96.0, P6e)
	}

	// Coming forward builds nothing (0.97.0, P7a): a helper that ended and has tries left starts again; the helper reads what changed by itself.
	// What macOS allows may have changed in System Settings meanwhile (#1090).
	func applicationDidBecomeActive(_ note: Notification) {
		dockBadge.look()
		if !checking { liveNudge(); syncFinderOpeners(); refreshFinder() }
	}
}
