// --drive (tools/app_check.py): the scratch app's commands on stdin, answered on stdout.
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
	// Only with --drive, which does nothing in a build that is not a scratch build (see `driving`). One JSON command per
	// line on stdin, one answer per line on stdout, starting "@drive ". The commands: `js` evaluates a script in the
	// page's own web view; `state` says how often the page loaded, the window's subtitle and how many bridge messages
	// came; `bridge` returns the messages the page sent (and clears them with "clear"); `leave` and `back` take the
	// window out of sight and bring it back; `act` hands a request to act() for real, as the page's button does.
	func startDriving() {
		NSApp.setActivationPolicy(.accessory)           // a window that stays, and no Dock icon
		window.setFrame(NSRect(x: 60, y: 60, width: 1200, height: 800), display: true)
		window.orderFrontRegardless()
		watch()
		var pending = Data()
		FileHandle.standardInput.readabilityHandler = { handle in
			let more = handle.availableData
			if more.isEmpty { exit(0) }                   // the case that started this app has gone: so does it
			DispatchQueue.main.async {
				pending.append(more)
				while let end = pending.firstIndex(of: 10) {
					let line = pending.subdata(in: pending.startIndex..<end)
					pending.removeSubrange(pending.startIndex...end)
					self.drive(line)
				}
			}
		}
		driveSay(["ready": true])
	}

	func driveSay(_ answer: [String: Any]) {
		guard let data = try? JSONSerialization.data(withJSONObject: answer, options: [.fragmentsAllowed]),
		      let text = String(data: data, encoding: .utf8) else { return }
		print("@drive " + text)
		fflush(stdout)
	}

	func drive(_ line: Data) {
		guard let command = (try? JSONSerialization.jsonObject(with: line)) as? [String: Any], let op = command["op"] as? String else { return }
		let id = command["id"] ?? NSNull()
		switch op {
		case "js":
			web.evaluateJavaScript(command["code"] as? String ?? "null") { result, error in
				let said: Any = (result.flatMap { JSONSerialization.isValidJSONObject([$0]) ? $0 : "\($0)" }) ?? NSNull()
				self.driveSay(["id": id, "result": said, "error": error.map { "\($0)" } ?? NSNull()])
			}
		case "state":
			driveSay(["id": id, "loads": loads, "subtitle": window.subtitle, "bridge": bridgeLog.count, "active": NSApp.isActive,
			          "visible": window.isVisible, "key": window.isKeyWindow, "busy": busy, "held": newerWaiting])
		case "shown":
			// The generation of the page on show, as the window keeps it, for the case of a clock set back (a string, for 19 digits).
			shownGeneration = (command["generation"] as? String).flatMap { Int64($0) }
			driveSay(["id": id, "ok": true])
		case "bridge":
			driveSay(["id": id, "messages": bridgeLog])
			if command["clear"] as? Bool == true { bridgeLog = [] }
		case "leave":
			NSApp.hide(nil)                 // not orderOut: the last window out of sight ends this app
			driveSay(["id": id, "ok": true])
		case "focus":
			// The page's own view given the keys inside this app, for the case that needs a field to have them. The app is
			// never made active and the window is not brought forward, so whatever the person is working in keeps the keyboard.
			window.makeKey()
			window.makeFirstResponder(web)
			driveSay(["id": id, "ok": true])
		case "back":
			NSApp.unhideWithoutActivation()    // the app is back in its own windows' order; it never takes the keys from what is in front
			window.orderFrontRegardless()
			driveSay(["id": id, "ok": true])
		case "size":
			// The window as a phone or a desktop would give it, and the app's light or dark look, for a look check.
			let w = command["width"] as? Double ?? 1200, h = command["height"] as? Double ?? 800
			window.setContentSize(NSSize(width: w, height: h))
			NSApp.appearance = command["dark"] as? Bool == true ? NSAppearance(named: .darkAqua) : NSAppearance(named: .aqua)
			driveSay(["id": id, "ok": true])
		case "snapshot":
			// The window itself, title bar and subtitle with it, drawn from its own views: no screen is read, no permission asked.
			guard let path = command["path"] as? String, let frame = window.contentView?.superview,
			      let rep = frame.bitmapImageRepForCachingDisplay(in: frame.bounds) else {
				return driveSay(["id": id, "error": "no snapshot"])
			}
			frame.cacheDisplay(in: frame.bounds, to: rep)
			let png = rep.representation(using: .png, properties: [:])
			driveSay(["id": id, "ok": (try? png?.write(to: URL(fileURLWithPath: path))) != nil])
		case "act":
			act(command["request"] as? [String: Any] ?? [:])
			driveSay(["id": id, "ok": true])
		default:
			driveSay(["id": id, "error": "unknown command \(op)"])
		}
	}
}
