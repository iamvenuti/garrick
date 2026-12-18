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
	var sentence: String { cmuxSays[code] ?? "" }
	var changed: () -> Void = {}
	var how: () -> Void = {}
	func show(_ code: String) { guard cmuxSays[code] != nil else { return }; self.code = code; changed() }
	func close() { code = ""; changed() }
}
let noticeModel = NoticeModel()

struct NoticeView: View {
	@ObservedObject var m: NoticeModel
	var body: some View {
		HStack(spacing: 10) {
			Image(systemName: "exclamationmark.triangle.fill").foregroundColor(.orange).accessibilityHidden(true)
			Text(m.sentence).font(.callout).lineLimit(2).fixedSize(horizontal: false, vertical: true).accessibilityIdentifier("notice-text")
			Button("Show me how") { m.how() }.controlSize(.small).accessibilityIdentifier("notice-how")
			Spacer(minLength: 8)
			Button(action: { m.close() }) { Image(systemName: "xmark").frame(width: 22, height: 22).contentShape(Rectangle()) }
				.buttonStyle(.plain).help("Close").accessibilityLabel("Close this message").accessibilityIdentifier("notice-close")
		}
		.padding(.horizontal, 20).frame(maxWidth: .infinity, minHeight: noticeHeight, maxHeight: noticeHeight)
		.background(Color.orange.opacity(0.12)).overlay(Divider(), alignment: .bottom)
		.accessibilityElement(children: .contain).accessibilityIdentifier("app-notice")
	}
}
let noticeHeight: CGFloat = 46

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
			          "shown": nativeTodo.map { !$0.notice.isHidden } ?? false, "reach": nativeSettings.model.reach ?? NSNull(), "asked": nativeSettings.reachAsked])
		case "noticeact":
			if command["do"] as? String == "how" { noticeModel.how() } else { noticeModel.close() }
			driveSay(["id": id, "ok": true])
		default: return false
		}
		return true
	}
}
