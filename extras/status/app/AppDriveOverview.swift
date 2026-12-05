// --drive, the head's commands (tools/app_check.py), in a file of their own so that the drive's main file, which the cases lay over an older release's app to
// read its window, never names what only this release has. driveDialogs hands each command it does not own to this.
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import AppKit
import SwiftUI

extension StatusApp {
	func driveOverview(_ op: String, _ command: [String: Any], _ id: Any) -> Bool {
		guard op == "headact" else { return false }
		guard let n = nativeTodo else { driveSay(["id": id, "error": "no tab"]); return true }
		// The head's buttons, as a click on each does.
		switch command["do"] as? String ?? "" {
		case "refresh": n.headModel.clicks.append("refresh"); n.headModel.refresh()
		case "graph": n.headModel.clicks.append("graph"); n.headModel.graph()
		case "settings": n.headModel.clicks.append("settings"); n.headModel.settings()
		case "theme": n.headModel.clicks.append("theme:" + (command["theme"] as? String ?? "")); n.chooseTheme(command["theme"] as? String ?? "")
		case "closesettings": n.settingsClosed()
		default: driveSay(["id": id, "error": "unknown action"]); return true
		}
		driveSay(["id": id, "ok": true])
		return true
	}
}
