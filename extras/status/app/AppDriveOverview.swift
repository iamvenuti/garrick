// --drive, the Overview's and the head's commands (tools/app_check.py), in a file of their own so that the drive's main file, which the cases lay over an older
// release's app to read its window, never names what only this release has. driveDialogs hands each command it does not own to this.
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import AppKit
import SwiftUI

extension StatusApp {
	func driveOverview(_ op: String, _ command: [String: Any], _ id: Any) -> Bool {
		guard op == "overview" || op == "overviewact" || op == "headact" || op == "cardjs" else { return false }
		guard let n = nativeTodo else { driveSay(["id": id, "error": "no tab"]); return true }
		let o = n.nativeWork.overview
		if op == "cardjs" {
			// A script run in the graph card's web view, and what its page says of itself: a case reads that it is Explore's own page, in its own mode.
			guard let card = exploreCard else { driveSay(["id": id, "error": "no graph card"]); return true }
			card.web.evaluateJavaScript(command["code"] as? String ?? "null") { result, error in
				let said: Any = (result.flatMap { JSONSerialization.isValidJSONObject([$0]) ? $0 : "\($0)" }) ?? NSNull()
				self.driveSay(["id": id, "result": said, "error": error.map { "\($0)" } ?? NSNull(), "loads": card.loads, "ready": card.ready])
			}
			return true
		}
		switch op {
		case "overview":
			// What the Overview holds: each card's place and whether it is hidden or folded, the order, the moves made, and where the layout came from.
			var said: [String: Any] = ["id": id, "places": o.layout.places, "hidden": o.layout.hidden, "folded": Array(o.folded).sorted(), "moves": o.moves,
			                           "imported": o.imported, "copied": o.copied, "saved": defaults.string(forKey: "overview.layout") ?? NSNull(),
			                           "shown": !n.nativeWork.pane.isHidden, "webShown": !web.isHidden, "drawn": n.nativeWork.enabled, "head": n.headState(),
			                           "thought": o.thought ?? NSNull(), "thoughtDone": o.thoughtDone, "graphOn": o.graphOn,
			                           "graphLoads": exploreCard?.loads ?? 0, "graphPlace": graphPlaceIsOverview() ? "overview" : "window"]
			said["visible"] = overviewCardIds.filter { cid in
				switch cid {
				case "waiting-now": return n.nativeWork.needs.loaded
				case "your-work": return !n.nativeWork.work.rows.isEmpty
				case "threads": return !n.nativeWork.threads.zones.isEmpty
				case "start": return n.nativeWork.work.rows.isEmpty && n.nativeWork.threads.zones.isEmpty
				default: return o.graphOn && o.graphView != nil
				}
			}.filter { !o.layout.hidden.contains($0) }
			// Each card's box and its grip, Move to and Hide, from the top of the content view, as the accessibility tree would give them where it shows them.
			if let content = window.contentView {
				guard let pane = n.nativeWork.pane else { driveSay(said); break }
				let origin = content.convert(pane.bounds, from: pane)
				let top = content.isFlipped ? origin.minY : content.bounds.height - origin.maxY
				said["frames"] = o.frames.map { (k, r) in ["ident": k, "top": Double(top + r.minY), "left": Double(origin.minX + r.minX), "width": Double(r.width), "height": Double(r.height)] as [String: Any] }
			}
			driveSay(said)
		case "overviewact":
			// What a person does with a card: Move to… (or a drag, which is a move before another card), Hide, show it again, fold it, Copy on Start here.
			// `import` asks the app to read the page's old storage as it does at a first launch; `forget` takes the app's own saved layout away, as a first launch has none.
			let card = command["card"] as? String ?? ""
			switch command["do"] as? String ?? "" {
			case "move": o.move(card, to: command["to"] as? String ?? "", before: command["before"] as? String)
			case "reset": o.reset()
			case "hide": o.hide(card)
			case "show": o.show(card)
			case "fold": o.fold(card)
			case "copy": o.copied += 1; o.onCopy()
			case "forget":
				defaults.removeObject(forKey: "overview.layout")
				defaults.removeObject(forKey: "overview.imported")
				o.layout = OverviewLayout()
				o.imported = false
			case "import": n.nativeWork.importLayout()
			case "thoughtread": n.nativeWork.readThought()
			case "graphsync": syncGraphCard()
			case "thoughtcopy": o.thoughtDone.append("copy"); o.onThought("copy")
			case "thoughtclose": o.thoughtDone.append("close"); o.onThought("close")
			case "importtext": o.importPage(command["text"] as? String)
			case "reload": if let saved = OverviewLayout.from(saved: defaults.string(forKey: "overview.layout")) { o.layout = saved }     // what a restart reads
			default: driveSay(["id": id, "error": "unknown action"]); return true
			}
			driveSay(["id": id, "ok": true])
		default:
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
		}
		return true
	}
}
