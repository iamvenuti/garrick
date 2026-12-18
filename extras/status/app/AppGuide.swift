// The Guide in a window of its own (0.95.0, P4), as Explore is: web content that reads and never writes. guide.py writes the page,
// System/generated/guide.html, with the same pages and script as the status page's Guide tab; this window shows it. The Guide tab of the
// app's own tab row and View › Guide open it. The view has no bridge to the app: no request can leave it. A link to another place in the
// Guide stays in the window; any other link is cancelled and handed to the app's own open, so a web link opens in the browser.
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import AppKit
import WebKit

let guidePage = generated.appendingPathComponent("guide.html")
let guideScript = builder.deletingLastPathComponent().appendingPathComponent("guide.py")

// A guide.py that hangs is stopped after this long (L7), and the window shows the page written before, if there is one.
let guideTimeLimit: TimeInterval = 30

// A page build does not write the Guide (L7): the cure is another open, then an update, which brings guide.py and the docs again.
let guideNotWritten = "The Guide could not be written. Choose Guide once more, and if it fails again, update Garrick."

final class GuideWindow: NSObject, WKNavigationDelegate, NSWindowDelegate {
	let window: NSWindow
	let web: WKWebView
	unowned let app: StatusApp
	var loads = 0
	var ready = false                      // the page has loaded
	var place = ""                         // the heading to open at, by its name in the Guide; "" for where the Guide was
	var at = ""                            // --drive: the heading the last load went to
	var opened: [String] = []              // --drive: the links handed to the app's open, recorded where a case must open nothing

	init(app: StatusApp) {
		self.app = app
		let config = WKWebViewConfiguration()
		config.applicationNameForUserAgent = "GarrickApp"
		web = WKWebView(frame: .zero, configuration: config)
		window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1000, height: 760), styleMask: [.titled, .closable, .miniaturizable, .resizable],
		                  backing: .buffered, defer: false)
		super.init()
		web.navigationDelegate = self
		web.setAccessibilityIdentifier("guide")
		if #available(macOS 13.3, *) { web.isInspectable = true }
		window.title = "Guide"
		window.isReleasedWhenClosed = false
		window.contentView = web
		window.contentMinSize = NSSize(width: 520, height: 420)
		window.delegate = self
		window.center()
		window.setFrameAutosaveName("GarrickGuide")
	}

	func load() {
		ready = false
		loads += 1
		web.loadFileURL(guidePage, allowingReadAccessTo: generated)
	}

	// A driven app never brings a window forward: the case reads the view.
	func show() {
		if driving { return }
		NSApp.setActivationPolicy(.regular)
		window.makeKeyAndOrderFront(nil)
		NSApp.activate(ignoringOtherApps: true)
	}

	func webView(_ web: WKWebView, decidePolicyFor action: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
		guard let url = action.request.url else { return decisionHandler(.cancel) }
		if url.isFileURL && url.standardizedFileURL.path == guidePage.standardizedFileURL.path { return decisionHandler(.allow) }
		decisionHandler(.cancel)
		if driving { opened.append(url.absoluteString); return }
		if !checking { app.follow(url) }
	}

	func webView(_ web: WKWebView, didFinish navigation: WKNavigation!) {
		guard !place.isEmpty, let name = try? String(data: JSONSerialization.data(withJSONObject: [place]), encoding: .utf8) else { ready = true; return }
		place = ""
		web.evaluateJavaScript("(function(a){var el=window.GarrickGuide&&GarrickGuide.reveal(a[0]);if(el)el.scrollIntoView({block:'start'});return el?a[0]:''})(\(name))") { [weak self] said, _ in
			self?.at = said as? String ?? ""
			self?.ready = true
		}
	}
}

extension StatusApp {
	// The Guide tab and View › Guide: guide.py writes the page again (the docs may have changed with an update), then the window shows it.
	// Writing it is a build of a generated page, as the status page's is; nothing in the workspace changes.
	@objc func openGuide(_ sender: Any?) { openGuide(at: "") }

	func openGuide(at place: String) {
		guideWrites += 1
		let p = Process()
		p.executableURL = URL(fileURLWithPath: python)
		p.arguments = [guideScript.path, "--workspace", workspace.path]
		p.currentDirectoryURL = workspace
		p.standardInput = FileHandle.nullDevice
		p.standardOutput = FileHandle.nullDevice
		p.standardError = FileHandle.nullDevice
		p.terminationHandler = { proc in
			DispatchQueue.main.async {
				guard FileManager.default.fileExists(atPath: guidePage.path) else {
					return self.toast(guideNotWritten, alsoNotify: false)
				}
				if proc.terminationStatus != 0 { self.guideFailed += 1 }      // an older page is still the Guide: it is shown
				if self.guideView == nil { self.guideView = GuideWindow(app: self) }
				self.guideView?.place = place
				self.guideView?.load()
				self.guideView?.show()
			}
		}
		do { try p.run() } catch { return toast(guideNotWritten, alsoNotify: false) }
		DispatchQueue.main.asyncAfter(deadline: .now() + guideTimeLimit) { if p.isRunning { p.terminate() } }
	}

	// --drive: `guide` says what the window holds; `guideact` opens it (do: open), or reads its page (do: js, with `js`).
	func driveGuide(_ op: String, _ command: [String: Any], _ id: Any) -> Bool {
		switch op {
		case "guide":
			let g = guideView
			driveSay(["id": id, "writes": guideWrites, "failed": guideFailed, "loads": g?.loads ?? 0, "at": g?.at ?? "", "ready": g?.ready ?? false,
			          "url": g?.web.url?.lastPathComponent ?? NSNull(), "opened": g?.opened ?? [], "visible": g?.window.isVisible ?? false])
		case "guideact":
			switch command["do"] as? String ?? "" {
			case "open": openGuide(nil); driveSay(["id": id, "ok": true])
			case "js":
				guard let g = guideView else { driveSay(["id": id, "error": "no guide"]); return true }
				g.web.evaluateJavaScript(command["js"] as? String ?? "") { result, error in
					self.driveSay(["id": id, "result": result ?? NSNull(), "error": error.map { "\($0)" } ?? NSNull()])
				}
			default: driveSay(["id": id, "error": "unknown action"])
			}
		default: return false
		}
		return true
	}
}
