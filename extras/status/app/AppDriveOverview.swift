// --drive, the Overview's and the head's commands (tools/app_check.py), in a file of their own so that the drive's main file, which the cases lay over an older
// release's app to read its window, never names what only this release has. driveDialogs hands each command it does not own to this.
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import AppKit
import SwiftUI
import WebKit

extension StatusApp {
	func driveOverview(_ op: String, _ command: [String: Any], _ id: Any) -> Bool {
		guard op == "overview" || op == "overviewact" || op == "headact" || op == "cardjs" || op == "cardwheel" else { return false }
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
		if op == "cardwheel" {
			// A scroll wheel event, as the trackpad makes one, handed to the graph card's view as its window would hand it; and where the Overview's own scroll stands.
			guard let card = exploreCard?.web as? CardWebView else { driveSay(["id": id, "error": "no graph card"]); return true }
			let dy = Int32(command["dy"] as? Double ?? Double(command["dy"] as? Int ?? 0))
			var scroll: NSScrollView?
			func find(_ v: NSView) {      // the Overview's own scroll area is the tallest one in the pane
				if let s = v as? NSScrollView, (s.documentView?.frame.height ?? 0) > (scroll?.documentView?.frame.height ?? 0) { scroll = s }
				for sub in v.subviews where !(sub is WKWebView) { find(sub) }
			}
			if let pane = n.nativeWork.pane { find(pane) }
			let before = Double(scroll?.contentView.bounds.origin.y ?? 0)
			var made = false
			if dy != 0, let w = card.window, let cg = CGEvent(scrollWheelEvent2Source: nil, units: .pixel, wheelCount: 1, wheel1: dy, wheel2: 0, wheel3: 0) {
				let at = NSPoint(x: command["x"] as? Double ?? Double(card.bounds.midX), y: command["y"] as? Double ?? Double(card.bounds.midY))     // the view's own points (the page's, from its top left)
				let p = card.convert(at, to: nil)
				let screen = w.convertToScreen(NSRect(origin: p, size: .zero)).origin
				let top = NSScreen.screens.first?.frame.maxY ?? 0
				cg.location = CGPoint(x: screen.x, y: top - screen.y)
				// a gesture's phases, as a trackpad gives them: scroll phase 1 began, 2 changed, 4 ended; momentum phase 1 begin, 2 continue, 3 end
				if let ph = command["phase"] as? Int { cg.setIntegerValueField(CGEventField(rawValue: 99)!, value: Int64(ph)) }
				if let mo = command["momentum"] as? Int { cg.setIntegerValueField(CGEventField(rawValue: 123)!, value: Int64(mo)) }
				if let ev = NSEvent(cgEvent: cg) { card.scrollWheel(with: ev); made = true }
			}
			// the answer waits for the scroll to settle
			DispatchQueue.main.asyncAfter(deadline: .now() + 1.0) {
				self.driveSay(["id": id, "made": made, "before": before, "after": Double(scroll?.contentView.bounds.origin.y ?? 0),
				               "range": Double((scroll?.documentView?.frame.height ?? 0) - (scroll?.contentView.bounds.height ?? 0)), "sent": card.sent,
				               "over": card.over, "atTop": card.atTop, "atBottom": card.atBottom])
			}
			return true
		}
		switch op {
		case "overview":
			// What the Overview holds: each card's place and whether it is hidden or folded, the order, the moves made, and where the layout came from.
			var said: [String: Any] = ["id": id, "places": o.layout.places, "hidden": o.layout.hidden, "folded": Array(o.folded).sorted(), "moves": o.moves,
			                           "imported": o.imported, "copied": o.copied, "saved": defaults.string(forKey: "overview.layout") ?? NSNull(),
			                           "shown": !n.nativeWork.pane.isHidden, "drawn": n.nativeWork.enabled, "head": n.headState(),
			                           "steps": o.steps.map { s in ["project": s.project as Any? ?? NSNull(), "meeting": s.meeting as Any? ?? NSNull(), "wrapped": s.wrapped as Any? ?? NSNull(),
			                                                "briefed": s.briefed as Any? ?? NSNull(), "resumed": s.resumed as Any? ?? NSNull(), "closed": s.closed as Any? ?? NSNull()] as [String: Any] } ?? NSNull(),
			                           "setup": o.setup as Any? ?? NSNull(), "setupLine": o.setupLine, "setupWays": o.setupWays, "setupGets": o.setupGets, "next": o.next,
			                           "sessions": heard.filter { $0.hasPrefix("session:") },
			                           "stepsNew": o.stepsNew, "recorded": o.recorded, "guided": o.guided,
			                           "thought": o.thought ?? NSNull(), "thoughtDone": o.thoughtDone, "graphOn": o.graphOn, "narrow": o.narrow,
			                           "graphLoads": exploreCard?.loads ?? 0, "graphPlace": graphPlaceIsOverview() ? "overview" : "window"]
			said["visible"] = overviewCardIds.filter { cid in
				switch cid {
				case "waiting-now": return n.nativeWork.needs.loaded
				case "your-work": return !n.nativeWork.work.rows.isEmpty
				case "threads": return !n.nativeWork.threads.zones.isEmpty
				case "start": return o.startShown(nothing: n.nativeWork.work.rows.isEmpty && n.nativeWork.threads.zones.isEmpty)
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
			case "copy": o.copy(step: (command["step"] as? Int ?? 1) - 1)
			case "guide": o.guide(step: (command["step"] as? Int ?? 1) - 1)
			case "setup": o.onSetup(command["way"] as? String ?? "")
			case "setupcopy": o.copySetup()
			case "setupget": if let app = setupApps.first(where: { $0.key == command["way"] as? String }), let url = URL(string: app.page) { o.onGet(url) }
			case "linktaken": o.linkTaken = command["on"] as? Bool ?? true          // whether the next link of a new session is taken: a driven app opens none
			case "forget":
				defaults.removeObject(forKey: "overview.layout")
				defaults.removeObject(forKey: "overview.imported")
				o.layout = OverviewLayout()
				o.imported = false
			case "thoughtread": n.nativeWork.readThought()
			case "graphsync": syncGraphCard()
			case "thoughtcopy": o.thoughtDone.append("copy"); o.onThought("copy")
			case "thoughtclose": o.thoughtDone.append("close"); o.onThought("close")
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
			case "helperbuilt":                              // the helper's last read at a given time (ms), as its next document would say it (L6)
				helper.built = Date(timeIntervalSince1970: (command["ms"] as? Double ?? 0) / 1000); n.helperBuilt(helper.built!)
			default: driveSay(["id": id, "error": "unknown action"]); return true
			}
			driveSay(["id": id, "ok": true])
		}
		return true
	}
}
