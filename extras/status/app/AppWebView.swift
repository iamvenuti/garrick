// The web view's delegate: which links it follows and what it does when its process ends.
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
	func webView(_ webView: WKWebView, decidePolicyFor nav: WKNavigationAction,
	             decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
		guard let url = nav.request.url else { return decisionHandler(.cancel) }
		if url.isFileURL && url.standardizedFileURL.path == page.standardizedFileURL.path {
			return decisionHandler(.allow)
		}
		decisionHandler(.cancel)
		if checking { return heard.append("link:" + (url.scheme ?? "")) }
		follow(url)          // a file link the page did not hand over itself, as the bridge's open does (#318)
	}

	// A job's log, from its panel's Open log (#273), opens in the app this Mac
	// uses for plain text, TextEdit failing that, not in Console, which .log
	// goes to by default and which shows its own system log first. Only a .log
	// in the jobs folder; any other file opens as before.
	func openJobLog(_ url: URL) -> Bool {
		guard url.isFileURL, url.pathExtension == "log",
		      url.resolvingSymlinksInPath().deletingLastPathComponent().path == jobsDir.resolvingSymlinksInPath().path,
		      let app = NSWorkspace.shared.urlForApplication(toOpen: UTType.plainText)
		          ?? NSWorkspace.shared.urlForApplication(withBundleIdentifier: "com.apple.TextEdit") else { return false }
		NSWorkspace.shared.open([url], withApplicationAt: app, configuration: NSWorkspace.OpenConfiguration())
		return true
	}

	// target=_blank and window.open land here; nothing opens a second window, and the link goes
	// the one way every link goes (follow()), never straight to macOS (#318).
	func webView(_ webView: WKWebView, createWebViewWith config: WKWebViewConfiguration,
	             for nav: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
		if let url = nav.request.url, !checking { follow(url) }
		return nil
	}

	// A page is loading: it has not yet said it reads what the app keeps of what is in flight (AppActions.swift).
	func webView(_ webView: WKWebView, didCommit nav: WKNavigation!) { workActions.pageLoading(); nativeTodo?.pageLoading() }

	// A crashed or reclaimed web process leaves a blank view; read the file again.
	func webViewWebContentProcessDidTerminate(_ webView: WKWebView) { load() }
}
