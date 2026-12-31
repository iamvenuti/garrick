// A message that stays (0.99.0, #901): a line under the head of every tab, with one button and a cross, for a failure that has one thing to do about it. It
// is there until it is closed, or until the thing it speaks of works. cmux that does not let Garrick in is the one such failure: Resume in cmux says it, and
// Settings \u{203A} Opening work says it beside cmux. *Show me how* opens the setup steps in the Guide. Garrick never sets cmux's password and never changes its
// access; the sentences here are page_action.py's rows of FAILURES, word for word, and a test holds the two together.
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import AppKit
import SwiftUI

let cmuxSays = ["cmux-closed": "cmux does not let Garrick open tabs yet.",
                "cmux-password": "cmux did not accept the password Garrick has for it.",
                "cmux-password-file": "Other people on this Mac can read the file with cmux's password, so Garrick did not use it."]
let cmuxSteps = "guide-extras-cmux--the-socket-password"         // docs/extras/cmux.md, The socket password, as guide.py names it

final class NoticeModel: ObservableObject {
	@Published var code = ""                             // the row of FAILURES it says; "" while there is none
	@Published var behind = ""                           // the app is older than its code (#933, AppBehind.swift); "" while it is not
	@Published var files = ""                            // why a file chosen in Finder did not go with its work (#1055, AppOpen.swift); "" while none is left out
	var filesOf = ""                                     // the project or thread it speaks of
	var sentence: String { cmuxSays[code] ?? (files.isEmpty ? behind : files) }
	var height: CGFloat { sentence.isEmpty ? 0 : code.isEmpty && files.isEmpty ? noticeTall : noticeHeight }    // the behind line holds a command: it wraps, never cut
	var changed: () -> Void = {}
	var how: () -> Void = {}
	func show(_ code: String) { guard cmuxSays[code] != nil else { return }; self.code = code; changed() }
	func older(_ line: String) { behind = line; changed() }
	func left(_ line: String, of folder: String) { files = line; filesOf = folder; changed() }
	func passed(_ folder: String) { if !files.isEmpty && filesOf == folder { files = ""; changed() } }          // the same work opened: the line has had its use
	func close() { if !code.isEmpty { code = "" } else if !files.isEmpty { files = "" } else { behind = "" }; changed() }
}
let noticeModel = NoticeModel()

struct NoticeView: View {
	@ObservedObject var m: NoticeModel
	var body: some View {
		HStack(spacing: 10) {
			Image(systemName: "exclamationmark.triangle.fill").foregroundColor(.orange).accessibilityHidden(true)
			Text(m.sentence).font(.callout).lineLimit(m.code.isEmpty ? 4 : 2).textSelection(.enabled).fixedSize(horizontal: false, vertical: true).accessibilityIdentifier("notice-text")
			if !m.code.isEmpty { Button("Show me how") { m.how() }.controlSize(.small).accessibilityIdentifier("notice-how") }
			Spacer(minLength: 8)
			Button(action: { m.close() }) { Image(systemName: "xmark").frame(width: 22, height: 22).contentShape(Rectangle()) }
				.buttonStyle(.plain).help("Close").accessibilityLabel("Close this message").accessibilityIdentifier("notice-close")
		}
		.padding(.horizontal, 20).frame(maxWidth: .infinity, minHeight: m.height, maxHeight: m.height)
		.background(Color.orange.opacity(0.12)).overlay(Divider(), alignment: .bottom)
		.accessibilityElement(children: .contain).accessibilityIdentifier("app-notice")
	}
}
let noticeHeight: CGFloat = 46
let noticeTall: CGFloat = 76          // four lines of the command at the window's least width

extension StatusApp {
	// Whether cmux lets this app in: "ok", a row of `cmuxSays`, or nil where nobody can tell (no extra, an older desk, cmux not running or not answering).
	// The desk sends cmux one ping. It is asked only while cmux is running, so nothing here starts it, and nothing is changed or kept.
	func cmuxReach(_ done: @escaping (String?) -> Void) {
		let running = driving ? ProcessInfo.processInfo.environment["GARRICK_CMUX"] != nil      // a driven app asks a stand-in by name, never this Mac's cmux
			: !NSRunningApplication.runningApplications(withBundleIdentifier: "com.cmuxterm.app").isEmpty
		guard running, FileManager.default.fileExists(atPath: deskScript.path) else { return done(nil) }
		let p = Process(), out = Pipe()
		p.executableURL = URL(fileURLWithPath: python)
		p.arguments = [deskScript.path, "--workspace", workspace.path, "reach", "--json"]
		p.standardInput = FileHandle.nullDevice
		p.standardOutput = out
		p.standardError = FileHandle.nullDevice
		p.terminationHandler = { _ in
			let said = (try? JSONSerialization.jsonObject(with: out.fileHandleForReading.readDataToEndOfFile())) as? [String: Any]
			let word = said?["reach"] as? String ?? ""
			DispatchQueue.main.async { done(word == "ok" ? "ok" : cmuxSays["cmux-" + word] != nil ? "cmux-" + word : nil) }
		}
		do { try p.run() } catch { done(nil) }
	}

	func showCmuxSteps() { openGuide(at: cmuxSteps) }

	// --drive: `notice` says what the line holds and what Settings heard; `noticeact` presses its button (do: how) or its cross (do: close).
	func driveNotice(_ op: String, _ command: [String: Any], _ id: Any) -> Bool {
		switch op {
		case "notice":
			driveSay(["id": id, "code": noticeModel.code, "sentence": noticeModel.sentence, "height": Double(nativeTodo?.notice?.frame.height ?? 0),
			          "shown": nativeTodo.map { !$0.notice.isHidden } ?? false, "front": heard.filter { $0.hasPrefix("front:") }, "reach": nativeSettings.model.reach ?? NSNull(), "asked": nativeSettings.reachAsked])
		case "noticeact":
			if command["do"] as? String == "how" { noticeModel.how() } else { noticeModel.close() }
			driveSay(["id": id, "ok": true])
		case "askplace":
			// askPlaced on rectangles the case names ([x, y, width, height]), so every screen can be tried on any Mac (#894).
			func rect(_ k: String) -> NSRect { let v = (command[k] as? [NSNumber] ?? []).map { $0.doubleValue }; return v.count == 4 ? NSRect(x: v[0], y: v[1], width: v[2], height: v[3]) : .zero }
			let r = askPlaced(rect("frame"), in: rect("visible"))
			driveSay(["id": id, "placed": [r.minX, r.minY, r.width, r.height].map { Double($0) }])
		case "askfit":
			// askFitted, as the window's own fit calls it, on screens the case names (each [its frame, its room]): from where the window stands to the size it takes.
			func rect(_ a: Any?) -> NSRect { let v = (a as? [NSNumber] ?? []).map { $0.doubleValue }; return v.count == 4 ? NSRect(x: v[0], y: v[1], width: v[2], height: v[3]) : .zero }
			let screens = (command["screens"] as? [[Any]] ?? []).map { (frame: rect($0.first), visible: rect($0.last)) }
			let size = (command["size"] as? [NSNumber] ?? []).map { $0.doubleValue }
			let r = askFitted(rect(command["stands"]), to: NSSize(width: size.first ?? 0, height: size.last ?? 0), on: screens, main: screens.first?.visible).placed
			driveSay(["id": id, "placed": [r.minX, r.minY, r.width, r.height].map { Double($0) }])
		case "askwindow":
			// The Ask window made, as the first press of its key makes it, and not shown: grown over an exchange of `turns` long answers, its foot `foot` points
			// over its screen's. `height` is the height kept from a drag; `ended`, a drag that ends as the window stands. What the fit did is read back.
			let had = defaults.object(forKey: kAskHeight), grown = askExpanded
			defer { if let had { defaults.set(had, forKey: kAskHeight) } else { defaults.removeObject(forKey: kAskHeight) }; askExpanded = grown; askRender() }
			showAsk()
			guard let p = askPanel, let room = askRoom(p.frame, on: askScreens) ?? NSScreen.main?.visibleFrame else { driveSay(["id": id, "error": "no Ask window"]); return true }
			if let h = command["height"] as? NSNumber { defaults.set(h.doubleValue, forKey: kAskHeight) } else { defaults.removeObject(forKey: kAskHeight) }
			for i in 0..<(command["turns"] as? Int ?? 1) {          // added to the exchange, as an answer is: nothing but New conversation takes it away
				var t = AskTurn(request: "Question \(i)"); t.reply = String(repeating: "A line of the answer.\n", count: 12); t.running = false; askTurns.append(t)
			}
			askExpanded = false
			askRender()
			p.setFrameOrigin(NSPoint(x: room.midX - p.frame.width / 2, y: room.minY + CGFloat((command["foot"] as? NSNumber)?.doubleValue ?? 100)))
			askExpanded = true
			askRender()
			p.contentView?.layoutSubtreeIfNeeded()
			if command["ended"] as? Bool == true { askResized() }
			let f = p.frame, field = askField.enclosingScrollView.map { p.convertToScreen($0.convert($0.bounds, to: nil)) } ?? .zero
			func said(_ r: NSRect) -> [Double] { [r.minX, r.minY, r.width, r.height].map { Double($0) } }
			driveSay(["id": id, "frame": said(f), "room": said(room), "field": said(field), "saved": defaults.double(forKey: kAskHeight), "shown": p.isVisible,
			          "log": Double(askLogBox.frame.height), "text": Double(askLog.frame.height)])
		default: return false
		}
		return true
	}
}
