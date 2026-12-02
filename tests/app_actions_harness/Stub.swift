// A stand-in for the app, so AppActions.swift can be compiled and driven without a window or a web view (tests/test_app_actions.py).
import Foundation

let driving = CommandLine.arguments.contains("--driving")

final class FakeWeb {
	var scripts: [String] = []
	func evaluateJavaScript(_ script: String) { scripts.append(script) }
}

final class StatusApp {
	var web = FakeWeb()
	var sent: [[String: Any]] = []
	var bridgeLog: [[String: Any]] = []
	func act(_ request: [String: Any]) { sent.append(request) }
}
