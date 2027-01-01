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

// The keep queue held, for the cases of a quit while a kept document waits (A3): it waits here until the case's app quits, or 30 seconds at most.
let driveKeepHold = DispatchSemaphore(value: 0)
func driveKeepWait() { _ = driveKeepHold.wait(timeout: .now() + 30) }

extension StatusApp {
	// Only with --drive, which does nothing in a build that is not a scratch build (see `driving`). One JSON command per
	// line on stdin, one answer per line on stdout, starting "@drive ". The commands: `js` answers that the main window
	// holds no web view (0.97.0, P7b: Explore's and the Guide's have their own); `state` says the window's subtitle and how many requests
	// the app's controls handed to act(); `bridge` returns those requests (and clears them with "clear"); `leave` and `back` take the
	// window out of sight and bring it back; `size` sets the window's size and `drag` pulls its edge, held to its least width; `rows` says the menu's and the panel's rows as text; `act` hands a request to act() for real, as the page's button does; `live`, `livekill`, `livefeed`, `livewatch`, `livewake` and `liveopen` read and move the read helper's side (AppLive.swift).
	func startDriving() {
		NSApp.setActivationPolicy(.accessory)           // a window that stays, and no Dock icon
		if CommandLine.arguments.contains("--keep-held") { liveKeepQueue.async { driveKeepWait() } }     // before the launch's first write (A3)
		window.setFrame(NSRect(x: 60, y: 60, width: 1200, height: 800), display: true)
		window.orderFrontRegardless()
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
		if driveShared(op, command, id) { return }          // AppShared.swift's ops
		if driveDock(op, command, id) { return }            // AppBadge.swift's op
		if driveDialogs(op, command, id) { return }         // AppDialogs.swift's op
		if driveTodo(op, command, id) { return }            // AppDriveTodo.swift's op: the Threaded view's folds
		if driveApprovals(op, command, id) { return }       // AppApprovals.swift's op
		if driveAsk(op, id) { return }                      // AppAsk.swift's op
		switch op {
		case "js":
			driveSay(["id": id, "result": NSNull(), "error": "no page: the main window holds no web view (0.97.0)"])
		case "state":
			driveSay(["id": id, "subtitle": window.subtitle, "bridge": bridgeLog.count, "active": NSApp.isActive,
			          "visible": window.isVisible, "key": window.isKeyWindow])
		case "bridge":
			driveSay(["id": id, "messages": bridgeLog])
			if command["clear"] as? Bool == true { bridgeLog = [] }
		case "leave":
			NSApp.hide(nil)                 // not orderOut: the last window out of sight ends this app
			driveSay(["id": id, "ok": true])
		case "focus":
			// The window given the keys inside this app, for the case that needs a field to have them. The app is never made
			// active and the window is not brought forward, so whatever the person is working in keeps the keyboard.
			window.makeKey()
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
			// The size the window ended with.
			let got = window.contentView?.frame.size ?? .zero
			driveSay(["id": id, "ok": true, "width": Double(got.width), "height": Double(got.height)])
		case "drag":
			// The window's edge pulled to a width, as a hand would pull it. AppKit holds a drag to the window's contentMinSize and a
			// frame set from code is not held, so the width asked for is raised to the least the window keeps and the frame set to that.
			let least = Double(window.contentMinSize.width)
			let width = max(command["width"] as? Double ?? 1200, least)
			window.setContentSize(NSSize(width: width, height: window.contentView?.frame.height ?? 800))
			driveSay(["id": id, "ok": true, "width": Double(window.contentView?.frame.width ?? 0), "least": least])
		case "snapshot":
			// The window itself, title bar and subtitle with it, drawn from its own views: no screen is read, no permission asked.
			guard let path = command["path"] as? String, let frame = window.contentView?.superview,
			      let rep = frame.bitmapImageRepForCachingDisplay(in: frame.bounds) else {
				return driveSay(["id": id, "error": "no snapshot"])
			}
			frame.cacheDisplay(in: frame.bounds, to: rep)
			let png = rep.representation(using: .png, properties: [:])
			driveSay(["id": id, "ok": (try? png?.write(to: URL(fileURLWithPath: path))) != nil])
		case "viewtree":
			// The window's content as the views it holds, for the case *the Overview is one surface* (tools/app_check.py): each view's class, its
			// place in the content view's own coordinates (top, left, width, height, from the top edge), whether it or a view above it is hidden, and
			// whether it is a scroll area. A hidden view is a node and nothing under it. Nothing is drawn or changed.
			guard let root = window.contentView else { return driveSay(["id": id, "error": "no content view"]) }
			var roles: [ObjectIdentifier: String] = [:]
			if let n = nativeTodo {
				roles[ObjectIdentifier(n.bar)] = "tabrow"
				roles[ObjectIdentifier(n.pane)] = "todo"
				roles[ObjectIdentifier(n.nativeWork.pane)] = "lists"
			}
			// What a hosted SwiftUI view says to the accessibility tree (its identifiers and labels, where it sits in the content view's coordinates):
			// the cases read a card's grip, its Move to and its Hide from it. An element with neither identifier nor label is left out.
			var elements: [[String: Any]] = []
			func axWalk(_ e: Any, _ depth: Int) {
				guard depth < 40, elements.count < 4000, let parent = e as? NSAccessibilityProtocol else { return }
				let kids: [Any] = parent.accessibilityChildren() ?? []
				for k in kids {
					guard let o = k as? NSAccessibilityProtocol else { continue }
					let ident: String = o.accessibilityIdentifier() ?? ""
					let label: String = o.accessibilityLabel() ?? ""
					if !ident.isEmpty || !label.isEmpty {
						let f: NSRect = o.accessibilityFrame()
						let r: NSRect = root.convert(window.convertFromScreen(f), from: nil)
						let top: CGFloat = root.isFlipped ? r.minY : root.bounds.height - r.maxY
						var item: [String: Any] = ["ident": ident, "label": label]
						item["top"] = Double(top)
						item["left"] = Double(r.minX)
						item["width"] = Double(r.width)
						item["height"] = Double(r.height)
						elements.append(item)
					}
					axWalk(o, depth + 1)
				}
			}
			var nodes: [[String: Any]] = []
			func walk(_ v: NSView, _ depth: Int, _ hidden: Bool) {
				guard nodes.count < 3000 else { return }
				let r = root.convert(v.bounds, from: v)
				let top = root.isFlipped ? r.minY : root.bounds.height - r.maxY
				let hid = hidden || v.isHidden
				nodes.append(["class": String(describing: type(of: v)), "role": roles[ObjectIdentifier(v)] ?? "", "depth": depth, "top": Double(top), "left": Double(r.minX),
				              "width": Double(r.width), "height": Double(r.height), "hidden": hid, "scroll": v is NSScrollView,
				              "ident": v.accessibilityIdentifier(), "label": v.accessibilityLabel() ?? ""])
				if String(describing: type(of: v)).contains("HostingView") && !hid { axWalk(v, 0) }
				if v is WKWebView || v.isHidden { return }
				for sub in v.subviews { walk(sub, depth + 1, hid) }
			}
			walk(root, 0, false)
			driveSay(["id": id, "width": Double(root.bounds.width), "height": Double(root.bounds.height), "nodes": nodes, "ax": elements])
		case "axtree":
			// The window as an assistive client reads it (0.91.1, C3): the app asks its own accessibility tree through the AX API, so a case can say what a person
			// who cannot see the card is offered: each element's role, label, place and actions. With `press` ({role, label, nth}), the nth element with that role and
			// label gets the press action a screen reader sends; the answer says the error code (0 is none). Reads only, bar the press.
			var found: [(AXUIElement, [String: Any])] = []
			func text(_ e: AXUIElement, _ a: String) -> String {
				var v: CFTypeRef?
				return AXUIElementCopyAttributeValue(e, a as CFString, &v) == .success ? (v as? String ?? "") : ""
			}
			func axWalk(_ e: AXUIElement, _ depth: Int) {
				guard depth < 60, found.count < 6000 else { return }
				var ch: CFTypeRef?
				guard AXUIElementCopyAttributeValue(e, kAXChildrenAttribute as CFString, &ch) == .success, let kids = ch as? [AXUIElement] else { return }
				for k in kids {
					var item: [String: Any] = ["role": text(k, kAXRoleAttribute), "label": text(k, kAXDescriptionAttribute).isEmpty ? text(k, kAXTitleAttribute) : text(k, kAXDescriptionAttribute),
					                           "value": text(k, kAXValueAttribute), "ident": text(k, "AXIdentifier")]
					var pos: CFTypeRef?, size: CFTypeRef?
					var p = CGPoint.zero, z = CGSize.zero
					if AXUIElementCopyAttributeValue(k, kAXPositionAttribute as CFString, &pos) == .success, let pv = pos { AXValueGetValue(pv as! AXValue, .cgPoint, &p) }
					if AXUIElementCopyAttributeValue(k, kAXSizeAttribute as CFString, &size) == .success, let sv = size { AXValueGetValue(sv as! AXValue, .cgSize, &z) }
					item["x"] = Double(p.x); item["y"] = Double(p.y); item["w"] = Double(z.width); item["h"] = Double(z.height)
					var acts: CFArray?
					item["actions"] = AXUIElementCopyActionNames(k, &acts) == .success ? (acts as? [String] ?? []) : []
					found.append((k, item))
					axWalk(k, depth + 1)
				}
			}
			axWalk(AXUIElementCreateApplication(getpid()), 0)
			if let want = command["press"] as? [String: Any] {
				let role = want["role"] as? String ?? "", label = want["label"] as? String ?? "", nth = want["nth"] as? Int ?? 0
				let hits = found.filter { ($0.1["role"] as? String) == role && ($0.1["label"] as? String) == label }
				guard nth < hits.count else { return driveSay(["id": id, "error": "no such element", "count": hits.count]) }
				driveSay(["id": id, "pressed": Int(AXUIElementPerformAction(hits[nth].0, kAXPressAction as CFString).rawValue), "count": hits.count])
			} else {
				driveSay(["id": id, "items": found.map { $0.1 }])
			}
		case "chipopen":
			// A todo chip's list opened as its click opens it (A2), for the chip of scope `scope` (a Your work row's id); "" closes every list. The
			// list is a popover, a window of its own, so the case reads it and presses in it through the accessibility tree.
			nativeTodo?.nativeWork.work.listOpen = command["scope"] as? String ?? ""
			driveSay(["id": id, "ok": nativeTodo != nil])
		case "popshot":
			// A popover open over the window (a todo chip's list), drawn into a PNG at `path`, for the design gate's pair (A2). Reads only.
			guard let path = command["path"] as? String,
			      let w = NSApp.windows.first(where: { $0.isVisible && String(describing: type(of: $0)).contains("Popover") }),
			      let v = w.contentView?.superview ?? w.contentView,
			      let rep = v.bitmapImageRepForCachingDisplay(in: v.bounds) else { return driveSay(["id": id, "ok": false]) }
			v.cacheDisplay(in: v.bounds, to: rep)
			driveSay(["id": id, "ok": rep.representation(using: .png, properties: [:]).map { (try? $0.write(to: URL(fileURLWithPath: path))) != nil } ?? false])
		case "windowshot":
			// The window as `snapshot` draws it, with the graph card's web view drawn in its place (its own snapshot, asked of WebKit), for the case
			// *the Overview is one surface* to keep a picture a person can look at. Scratch builds only, as every command here; nothing is shown or changed.
			guard let path = command["path"] as? String, let frame = window.contentView?.superview,
			      let rep = frame.bitmapImageRepForCachingDisplay(in: frame.bounds) else {
				return driveSay(["id": id, "error": "no snapshot"])
			}
			frame.cacheDisplay(in: frame.bounds, to: rep)
			do {
				// A web view on the window (the graph's card) is drawn in its place too: WebKit draws it, the window's own snapshot does not.
				func find(_ v: NSView) -> WKWebView? {
					if let w = v as? WKWebView, w.accessibilityIdentifier() == "overview-graph", !w.isHidden { return w }
					for sub in v.subviews where !sub.isHidden { if let w = find(sub) { return w } }
					return nil
				}
				let card = find(frame)
				let finish: (NSImage?) -> Void = { cardImage in
				DispatchQueue.main.async {
					let out = NSImage(size: frame.bounds.size)
					out.lockFocus()
					rep.draw(in: frame.bounds)
					if let card, let cardImage { cardImage.draw(in: frame.convert(card.bounds, from: card)) }
					out.unlockFocus()
					var ok = false
					if let tiff = out.tiffRepresentation, let png = NSBitmapImageRep(data: tiff)?.representation(using: .png, properties: [:]) {
						ok = (try? png.write(to: URL(fileURLWithPath: path))) != nil
					}
					self.driveSay(["id": id, "ok": ok])
				}
				}
				if let card { card.takeSnapshot(with: nil) { c, _ in finish(c) } } else { finish(nil) }
			}
		case "rows":
			// The menu's and the panel's rows as text (AppSnapshot.swift), for tools/app_snapshot.py.
			driveSay(["id": id, "rows": snapshotRows()])
		case "live":
			// What the read helper's side of the app holds (AppLive.swift): whether it runs, which start, the generation held for each
			// document, what was applied, and whether the rows say they may be old.
			var said = liveState()
			said["id"] = id
			driveSay(said)
		case "liveduties":
			// The request for the page build's three duties, as a build or the helper's start sends it (AppLive.swift), for the case that
			// reads what the helper answered.
			liveDuties(check: command["check"] as? Bool ?? true, asked: true)
			driveSay(["id": id, "ok": helper.running])
		case "livehourly":
			// The hourly tick, now (M2): the duties, or a helper whose tries ran out started again.
			liveHourly()
			driveSay(["id": id, "ok": true])
		case "livekeephold":
			// The keep queue held (A3): `before` holds the next document's whole keep, `between` holds it after its file and before its digest.
			// The case then quits, as a person may at that moment, and reads what the defaults and the files kept.
			if command["at"] as? String == "between" { liveKeepBetween = { driveKeepWait() } } else { liveKeepQueue.async { driveKeepWait() } }
			driveSay(["id": id, "ok": true])
		case "liverefresh":
			// Refresh as a person asks it, View › Refresh's own action (A1): with no helper running, its start carries the tidy-ups. The answer
			// says what the start left.
			refreshAll(nil)
			driveSay(["id": id, "tidyNext": helper.tidyNext, "started": helper.started0, "running": helper.running])
		case "livekill":
			// The helper killed as a crash would: SIGKILL, no goodbye. The app must see its output close and start another.
			if let pid = helper.process?.processIdentifier { kill(pid, SIGKILL) }
			driveSay(["id": id, "ok": helper.process != nil])
		case "livefeed":
			// A line as if the helper had written it, for the case of a document that arrives late or from an earlier start.
			liveHandle(command["message"] as? [String: Any] ?? [:])
			driveSay(["id": id, "ok": true])
		case "livewatch":
			// What the app's minute watch would hand over: the sessions it found, as agents_working.py's rows.
			liveWatched(command["rows"] as? [[String: Any]] ?? [])
			driveSay(["id": id, "ok": true])
		case "launcherfolders":
			// Where the apps are looked for, for the cases: fake apps in a folder of their own. Looked at again at once.
			helper.appFolders = command["folders"] as? [String]
			rescanLaunchers()
			driveSay(["id": id, "ok": true])
		case "deskstatus":
			// What `desk.py status --json` printed, as the app reads it.
			if let text = command["json"] as? String { deskRead(Data(text.utf8)) }
			driveSay(["id": id, "ok": true])
		case "livewake":
			liveWake()                       // what the Mac waking does
			driveSay(["id": id, "ok": true])
		case "liveopen":
			menuOpened()                     // what opening the menu does before it is filled
			driveSay(["id": id, "ok": true])
		case "act":
			act(command["request"] as? [String: Any] ?? [:])
			driveSay(["id": id, "ok": true])
		case "workact":
			// An action handed to the owner of what is in flight (AppActions.swift) as the page's GarrickAct handed it, for the cases of
			// a reply that is late, lost or doubled (0.97.0, P7e: there is no page to start one). `lost` shortens the time a reply is
			// waited for, as the page's numbers did. It sends through act(), to page_action.py --via page, with the request's own verb.
			workActions.app = self
			if let lost = (command["lost"] as? NSNumber)?.doubleValue, lost.isFinite { workActions.lostSeconds = min(max(lost, 5), 86400) }
			let took = workActions.act(command["request"] as? [String: Any] ?? [:], say: command["say"] as? String ?? "Working…", lines: nil)
			driveSay(["id": id, "ok": took])
		case "work":
			// What the owner of what is in flight holds (AppActions.swift), for the cases to read.
			var said = workActions.summary()
			said["id"] = id
			driveSay(said)
		case "finderlink":
			// A Finder link (#1055) read and checked as handleLink() does it, with nothing opened: what it names, why it is refused, and
			// what a session and a line on screen would say. `say` shows the refusal or the line, as the app shows it.
			let link = URL(string: command["url"] as? String ?? "").flatMap { GarrickLink.parse($0, token: linkToken) }
			let at = link.flatMap { GarrickLink.openable($0.folder, workspace: workspace.path) }
			let why = link.flatMap { filesRefused($0.files, in: $0.folder) }
			let words = at.map { GarrickLink.words(for: $0, files: link?.files ?? []) } ?? ""
			let line = opened("Claude", at?.lastPathComponent ?? "", words)
			if command["say"] as? Bool == true, let link { if let why { filesLeft(why, link.folder) } else { toast(line, alsoNotify: false) } }
			if command["send"] as? Bool == true, let at, let link { sendFiles(at, link.files) }          // to the workspace's page_action.py, as the desk's open sends them
			driveSay(["id": id, "read": link != nil, "folder": at?.path ?? "", "files": link?.files ?? [], "why": why ?? "", "words": words, "line": line])
		case "reply":
			// A reply delivered as the action script would deliver it: twice, or late, for the cases that need that.
			acted(command["request"] as? [String: Any] ?? [:], command["said"] as? [String: Any] ?? [:])
			driveSay(["id": id, "ok": true])
		case "workoff":
			// The app's ownership of what is in flight withheld, as an older app's (no page is told: 0.97.0).
			workActions.withheld = command["off"] as? Bool ?? true
			driveSay(["id": id, "ok": true])
		case "todo":
			// What the app's own Todo tab and tab row hold (AppTodo.swift), for the cases to read; with `rows`, its lines as text.
			var said = nativeTodo?.state() ?? ["enabled": false]
			said["id"] = id
			if command["rows"] as? Bool == true { said["rows"] = nativeTodo?.todo.lines() ?? [] }
			if command["doc"] as? Bool == true { said["doc"] = helper.docs["todo"] ?? NSNull() }
			// Each line's place in its thread (#1082): whether it is drawn as next, and its menu's item, "" for none.
			if command["next"] as? Bool == true, let t = nativeTodo?.todo {
				said["next"] = Dictionary(t.zones.flatMap { $0.groups.flatMap { $0.rows } + $0.done }.map { ($0.key, [t.shownNext($0) ? todoNextWord : "", t.nextTitle($0) ?? ""]) }, uniquingKeysWith: { a, _ in a })
			}
			// Another of the helper's documents, by name, for a case that reads what the page used to hold (0.97.0, P7e). Read only.
			if let name = command["docname"] as? String { said["doc"] = helper.docs[name] ?? NSNull() }
			driveSay(said)
		case "worklist":
			// What the app's own Your work list holds (AppWork.swift), for the cases to read; with `rows`, its lines as text.
			var said = nativeTodo?.nativeWork.state() ?? ["enabled": false]
			said["id"] = id
			if let u = nativeTodo?.nativeWork.unfolded { said["unfolded"] = [u.zone, u.project] }      // the project a link to a Threads row unfolded (P7c)
			if command["rows"] as? Bool == true { said["rows"] = snapshotWork() }
			driveSay(said)
		case "needsact":
			// A click on a button of the Waiting on you now list: the row whose text holds `row`, and its button by label.
			guard let n = nativeTodo?.nativeWork.needs else { return driveSay(["id": id, "error": "no list"]) }
			let want = command["row"] as? String ?? "", label = command["label"] as? String ?? ""
			let rows = n.groups.flatMap { $0.rows } + n.sessions
			if command["rowclick"] as? Bool == true {          // a click on the row itself: what the row's tap gesture calls
				guard let r = rows.first(where: { $0.text.contains(want) }) else { return driveSay(["id": id, "error": "no such row"]) }
				n.tapRow(r)
				return driveSay(["id": id, "ok": true])
			}
			// A button of the row, or of one of its lines (a follow-up's Tick it, P6a).
			guard let r = rows.first(where: { $0.text.contains(want) }), let b = (r.buttons + r.parts.flatMap { $0.buttons }).first(where: { $0.label == label }) else { return driveSay(["id": id, "error": "no such button"]) }
			n.tap(r, b)
			driveSay(["id": id, "ok": true])
		case "worklistfeed":
			// A `work` document as the helper would send it; or, with `off`, the helper gone, so the page's own card is back.
			if command["off"] as? Bool == true { nativeTodo?.nativeWork.gone() }
			else if let doc = command["doc"] as? [String: Any] { nativeTodo?.nativeWork.document(doc) }
			driveSay(["id": id, "ok": true])
		case "worklistact":
			// What a person does in the list: Resume a row (`row` is its id), or Show all / Show fewer.
			guard let n = nativeTodo?.nativeWork else { return driveSay(["id": id, "error": "no list"]) }
			switch command["do"] as? String ?? "" {
			case "resume": if let r = n.work.rows.first(where: { $0.id == (command["row"] as? String ?? "") }) { n.work.press(r, n.threads.card(work: r).resumeWay) }
			case "all": n.work.set(all: command["on"] as? Bool ?? true); n.layout()
			case "park", "wake":
				// A click on Park or Wake: `row` is a thread's id, or `project` (with `zone`) a project and every thread under it.
				let zone = command["zone"] as? String ?? ""
				if let project = command["project"] as? String {
					guard let z = n.threads.zones.first(where: { $0.name == zone }),
					      let u = (n.threads.units(z, parked: false) + n.threads.units(z, parked: true)).first(where: { $0.project == project }) else { return driveSay(["id": id, "error": "no such project"]) }
					n.threads.flip(u)
				} else if let r = n.threads.zones.flatMap({ $0.rows }).first(where: { $0.id == (command["row"] as? String ?? "") }) {
					n.threads.flip(r)
				} else { return driveSay(["id": id, "error": "no such thread"]) }
			case "page": n.threads.set(onPage: command["on"] as? Bool ?? true)
			case "search": n.threads.search(command["text"] as? String ?? "")      // what typing in the list's search box does
			default: return driveSay(["id": id, "error": "unknown action"])
			}
			driveSay(["id": id, "ok": true])
		case "todofeed":
			// A `todo` document as the helper would send it, for the case of a session that edits Todo.md while a line is typed.
			if let doc = command["doc"] as? [String: Any] { nativeTodo?.document(doc) }
			driveSay(["id": id, "ok": true])
		case "todoact":
			// What a person does in the tab: tick, date, add, type, open a name, select a line, or choose a tab. `row` is the line's id.
			guard let n = nativeTodo else { return driveSay(["id": id, "error": "no tab"]) }
			let rows = n.todo.zones.flatMap { $0.groups.flatMap { $0.rows } + $0.done }
			let row = rows.first { $0.id == (command["row"] as? String ?? "") } ?? rows.first { $0.key == (command["key"] as? String ?? "\u{0}") }
			switch command["do"] as? String ?? "" {
			case "tick": if let row { n.todo.tick(row) }
			case "date": if let row { n.todo.setDate(row, command["date"] as? String ?? "-") }
			case "next": if let row { n.todo.setNext(row) }          // *Mark as next* or *Not next*, whichever the line's menu has (#1082)
			case "open": if let row { n.todo.openNote(row) }
			case "select": n.todo.selected = row?.id
			case "type": n.todo.draft = command["text"] as? String ?? ""
			case "add": n.todo.add()
			case "tab": n.choose(command["tab"] as? String ?? "overview")
			case "zone": n.todo.choose(zone: command["zone"] as? String ?? "")
			case "off": n.forcedOff = true; n.disable()
			case "heldshow", "helddrop":          // a held request's two buttons, by its id (P6d)
				guard let h = n.todo.zones.flatMap({ $0.held }).first(where: { $0.id == command["held"] as? String ?? "" }) else { return driveSay(["id": id, "error": "no such held request"]) }
				if command["do"] as? String == "heldshow" { n.todo.showHeld(h) } else { n.todo.dropHeld(h) }
			default: return driveSay(["id": id, "error": "unknown action"])
			}
			driveSay(["id": id, "ok": true, "row": row?.id ?? NSNull()])
		default:
			driveSay(["id": id, "error": "unknown command \(op)"])
		}
	}
}
