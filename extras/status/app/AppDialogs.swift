// The dialogs that make, rename, move and delete projects and threads, drawn by the app (0.90.0). Each does what the page's dialog did:
// the same fields, the same checks, the same words and the same request. Each shows its plan first (what it will change, in the page's own
// words) and writes only when the person confirms that plan. The order is built in, not checked: the writing request lives inside a
// ShownPlan, only a dialog that reached its plan makes one, and the one function that hands a request to the owner of what is in flight
// (AppActions.swift) takes a ShownPlan. Closing the dialog, Escape and Cancel end it at any stage and send nothing.
//
// The data a dialog needs (each zone's projects and parties, a card's counts) comes from the page, which built it for its own dialogs
// (window.GarrickManageRead, status.py's MANAGE_JS). The page says which dialogs the app draws with window.GarrickDialogs (appScript);
// a page that is not told draws its own, and a click is answered once, never in both places.
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import AppKit
import SwiftUI
import WebKit

enum DialogKind: String {
	case rename, move, delete, newThread = "new-thread", newProject = "new-project", layout
}

// The dialogs this build draws: the page's ability flag, in the order the page knows them.
let nativeDialogKinds: [DialogKind] = [.rename]

struct DialogZone {
	var projects: [String] = [], headings: [String] = [], parties: [[String]] = [], folder = ""
}

// What a dialog will do, as words and as the request that does it. Only the engine below turns it into a ShownPlan.
struct PlanDraft {
	var title: String
	var lines: [String]
	var details = ""
	var request: WorkJSON
	var say: String                 // the words the action's card says while it runs
	var action: String              // the confirm button's label
	var undoable = false
}

// A plan the person is looking at. Its initialiser is private to this file, and the engine makes one only on the way to the plan stage.
final class ShownPlan {
	let draft: PlanDraft
	fileprivate init(_ draft: PlanDraft) { self.draft = draft }
}

// The way back from a change the dialog made: the request that Undo sends, made only from a reply that says it saved and names its commit.
final class UndoToken {
	let request: WorkJSON
	let what: String
	let until: Date
	fileprivate init(request: WorkJSON, what: String, until: Date) { self.request = request; self.what = what; self.until = until }
}

struct DialogResult {
	var ok: Bool
	var say: String
	var detail = ""
	var undo: UndoToken?
}

enum DialogStage {
	case form
	case plan(ShownPlan)
	case sending(String)
	case done(DialogResult)
}

final class DialogModel: ObservableObject, Identifiable {
	let kind: DialogKind
	let mg: [Any]                     // the card's data, as the page's dialogs hold it: zone, project, thread, files, open lines, threads, layout offers
	let zones: [String: DialogZone]
	@Published var f: [String: String] = [:]
	@Published var stage: DialogStage = .form
	@Published var message = ""       // what is wrong with what was typed, or a refusal
	@Published var dup = ""           // a name close to one already there: a warning, never a refusal
	var op = ""                       // the operation id the confirmed request went out with
	var sentRequest: WorkJSON = [:]   // for --drive
	var polls: Timer?
	var closed = false
	var undoSent = false
	var planSent: ShownPlan?
	weak var center: DialogCenter?

	init(kind: DialogKind, mg: [Any], zones: [String: DialogZone]) {
		self.kind = kind
		self.mg = mg
		self.zones = zones
		setup()
	}

	func mgString(_ i: Int) -> String { i < mg.count ? (mg[i] as? String ?? "") : "" }
	func mgInt(_ i: Int) -> Int { i < mg.count ? (mg[i] as? Int ?? 0) : 0 }
	func mgList(_ i: Int) -> [String] { i < mg.count ? (mg[i] as? [String] ?? []) : [] }
	var zone: String { mgString(0) }
	var project: String { mgString(1) }
	var thread: String { mgString(2) }
	var isThread: Bool { !thread.isEmpty }
	var oldName: String { isThread ? thread : project }

	var title: String {
		switch kind {
		case .rename: return "Rename " + oldName
		default: return ""
		}
	}

	// MARK: the form

	func setup() {
		switch kind {
		case .rename: f["name"] = oldName
		default: break
		}
	}

	func trimmed(_ key: String) -> String { (f[key] ?? "").trimmingCharacters(in: .whitespacesAndNewlines) }

	// The form's Review: what was typed is checked as the page's dialog checked it, and a good form becomes a plan. Nothing is sent.
	func review() {
		guard case .form = stage else { return }
		message = ""
		var draft: PlanDraft?
		switch kind {
		case .rename: draft = reviewRename()
		default: draft = nil
		}
		if let draft, !busyRefusal(draft) { stage = .plan(ShownPlan(draft)) }
	}

	// A zone still busy with another request keeps the dialog where it is and says so, as the page's dialog does.
	func busyRefusal(_ draft: PlanDraft) -> Bool {
		guard let z = draft.request["zone"] as? String, let busy = workActions.running(z) else { return false }
		message = "\(z) is still busy: \(busy["say"] as? String ?? "") Try again when it is done."
		return true
	}

	func reviewRename() -> PlanDraft? {
		let to = trimmed("name")
		if to.isEmpty || to == oldName { message = "Give it a new name."; return nil }
		var q: WorkJSON = ["verb": "rename", "zone": zone, "project": project, "to": to]
		if isThread { q["thread"] = thread }
		return PlanDraft(title: title, lines: ["Rename \(oldName) to \(to).", "Its folder, its note and every link to it in \(zone) follow, in one commit. The old name stays a heard name for it."],
		                 request: q, say: "Renaming \(oldName)\u{2026}", action: "Rename", undoable: true)
	}

	func back() {
		guard case .plan = stage else { return }
		message = ""
		stage = .form
	}

	// MARK: confirming

	// The only way a dialog writes: from the plan on show. A second confirm, a confirm while the request is out, or one with no plan sends nothing.
	func confirm() {
		guard case .plan(let plan) = stage else { return }
		if busyRefusal(plan.draft) { return }
		guard let sent = center?.transmit(plan.draft.request, say: plan.draft.say) else {
			message = "That was not sent. Try again in a moment."
			return
		}
		op = sent
		sentRequest = plan.draft.request
		planSent = plan
		stage = .sending(plan.draft.say)
	}

	func cancel() { center?.close(self) }

	// MARK: the reply

	func replied(_ request: WorkJSON, _ said: WorkJSON) {
		guard case .sending = stage else { return }
		let verb = request["verb"] as? String ?? ""
		if undoSent {
			guard verb == "undo", request["commit"] as? String == sentRequest["commit"] as? String else { return }
		} else {
			guard (request["op"] as? String ?? "") == op, !op.isEmpty else { return }
		}
		if said["state"] as? String == "running" && said["outcome"] == nil { return }     // an identical request is already under way
		let outcome = said["outcome"] as? String
		let again = said["again"] as? String ?? ""
		let recorded = workActions.verbs.contains(verb) || (said["plain"] as? WorkJSON)?["code"] as? String == "unrecorded"
		if said["ok"] as? Bool == true && outcome == nil && again.isEmpty && recorded {
			// The reply says it worked and the record holds the end: wait for the record, which says whether it saved.
			return watchRecord()
		}
		finish(request, said, ok: outcome != nil ? outcome == "saved" : said["ok"] as? Bool == true && again.isEmpty)
	}

	func finish(_ request: WorkJSON, _ said: WorkJSON, ok: Bool) {
		polls?.invalidate()
		polls = nil
		let fallback: (sentence: String, detail: String) = (said["say"] as? String ?? "That did not work.", "")
		let line = (NSApp.delegate as? StatusApp)?.bandLine(said) ?? fallback
		var result = DialogResult(ok: ok, say: ok ? (said["say"] as? String ?? "Saved") : line.sentence, detail: ok ? "" : line.detail)
		if ok, !undoSent, let plan = planSent, plan.draft.undoable {
			var commit = said["commit"] as? String ?? ""
			if commit.isEmpty, let r = (said["say"] as? String)?.range(of: "commit [0-9a-f]{7,40}", options: .regularExpression) { commit = String((said["say"] as! String)[r].dropFirst(7)) }
			if commit.range(of: "^[0-9a-f]{7,40}$", options: .regularExpression) != nil {
				result.undo = UndoToken(request: ["verb": "undo", "zone": request["zone"] as? String ?? zone, "commit": commit], what: result.say, until: Date().addingTimeInterval(60))
			}
		}
		stage = .done(result)
	}

	// The record's own end for a request it keeps: looked at each second until it says.
	func watchRecord() {
		polls?.invalidate()
		polls = Timer.scheduledTimer(withTimeInterval: 1, repeats: true) { [weak self] _ in
			guard let self, let e = workActions.entries.first(where: { $0["op"] as? String == self.op }) else { return }
			if let out = e["out"] as? WorkJSON {
				self.finish(self.sentRequest, out, ok: out["ok"] as? Bool == true)
			}
		}
	}

	// MARK: Undo

	func undo() {
		guard case .done(let r) = stage, let token = r.undo, token.until > Date(), !undoSent else { return }
		undoSent = true
		guard center?.transmit(token.request, say: "Undoing\u{2026}", undo: token) != nil else { undoSent = false; return }
		sentRequest = token.request
		stage = .sending("Undoing\u{2026}")
	}

	// MARK: as text, for the snapshot

	func lines() -> [String] {
		var out = ["dialog: " + (title.isEmpty ? kind.rawValue : title)]
		switch stage {
		case .form:
			out.append("  stage: form")
			for k in f.keys.sorted() { out.append("  field: " + k + " = " + (f[k] ?? "")) }
		case .plan(let p):
			out.append("  stage: plan")
			for l in p.draft.lines { out.append("  plan: " + l) }
			out.append("  buttons: Back, Cancel, " + p.draft.action + "*")
		case .sending(let w):
			out.append("  stage: sending | " + w)
		case .done(let r):
			out.append("  stage: done | " + (r.ok ? "saved" : "refused") + " | " + r.say)
			if r.undo != nil { out.append("  buttons: Undo, Close*") }
		}
		if !message.isEmpty { out.append("  says: " + message) }
		if !dup.isEmpty { out.append("  warns: " + dup) }
		return out
	}
}

// MARK: the one place a dialog's request leaves

final class DialogCenter {
	var current: DialogModel?
	var sheet: NSWindow?
	var sent: [WorkJSON] = []                     // what dialogs sent, for --drive
	var shown = 0                                 // how many dialogs were opened, for --drive
	var app: StatusApp? { NSApp.delegate as? StatusApp }

	static let verbs = ["rename", "move", "delete", "new-project", "new-project-party", "new-thread", "layout", "undo", "park"]

	// The owner of what is in flight holds the verbs a dialog sends, and runs for them, as it does for the Threads list's Park and Wake.
	func ready() {
		let missing = DialogCenter.verbs.filter { !workActions.nativeZoned.contains($0) }
		workActions.nativeZoned += missing
		if workActions.live { workActions.addNativeVerbs() } else { workActions.startNative(zoned: workActions.nativeZoned, ticks: workActions.nativeTicks) }
	}

	// The single hand-over of a request to the owner of what is in flight. A ShownPlan (or an UndoToken) is what it takes: no other
	// route in this file calls it. Returns the operation id the request went out with, or nil when the owner took none.
	@discardableResult
	func transmit(_ q: WorkJSON, say: String, undo: UndoToken? = nil) -> String? {
		ready()
		let before = workActions.entries.count
		workActions.act(q, say: say, lines: nil)
		sent.append(q)
		guard workActions.entries.count > before, let op = workActions.entries.last?["op"] as? String, !op.isEmpty else { return nil }
		return op
	}

	// The reply to a request, from AppBridge's acted(): the dialog that sent it hears it.
	func replied(_ request: WorkJSON, _ said: WorkJSON) {
		current?.replied(request, said)
	}

	// MARK: opening

	// Ask the page for what its own dialog would hold, and draw the dialog from it. Nothing is written; nothing is sent.
	func open(_ kind: DialogKind, zone: String, project: String, thread: String, then: ((DialogModel?) -> Void)? = nil) {
		guard let app, !checking || driving, nativeDialogKinds.contains(kind) else { then?(nil); return }
		let js = "(function(a){return window.GarrickManageRead?window.GarrickManageRead(a[0],a[1],a[2]):''})(\(DialogCenter.json([zone, project, thread])))"
		app.web.evaluateJavaScript(js) { [weak self] result, _ in
			guard let self, let text = result as? String, let data = text.data(using: .utf8),
			      let doc = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any], doc["acting"] as? Bool == true else {
				app.toast("This page cannot make changes right now. Nothing was done.")
				then?(nil)
				return
			}
			var zones: [String: DialogZone] = [:]
			for (name, z) in doc["zones"] as? [String: Any] ?? [:] {
				let o = z as? [String: Any] ?? [:]
				zones[name] = DialogZone(projects: o["projects"] as? [String] ?? [], headings: o["headings"] as? [String] ?? [],
				                         parties: (o["parties"] as? [[String]]) ?? [], folder: o["folder"] as? String ?? "")
			}
			let mg = doc["mg"] as? [Any] ?? []
			if kind != .newProject && mg.isEmpty && !(kind == .newThread && project.isEmpty) {
				app.toast("That is not here any more. Nothing was done.")
				return then?(nil) ?? ()
			}
			let model = DialogModel(kind: kind, mg: mg, zones: zones)
			self.present(model)
			then?(model)
		}
	}

	static func json(_ v: Any) -> String {
		(try? JSONSerialization.data(withJSONObject: v, options: [.fragmentsAllowed])).flatMap { String(data: $0, encoding: .utf8) } ?? "null"
	}

	func present(_ model: DialogModel) {
		if let old = current { close(old) }
		model.center = self
		current = model
		shown += 1
		guard let app, let window = app.window else { return }
		let host = NSHostingController(rootView: DialogView(m: model))
		let s = NSWindow(contentViewController: host)
		s.styleMask = [.titled]
		sheet = s
		window.beginSheet(s, completionHandler: nil)
	}

	// Closing ends the dialog at any stage. A request already sent is not recalled; nothing more is sent.
	func close(_ model: DialogModel) {
		guard current === model else { return }
		model.polls?.invalidate()
		model.closed = true
		current = nil
		if let s = sheet, let window = app?.window { window.endSheet(s) }
		sheet = nil
	}
}

let dialogCenter = DialogCenter()

extension StatusApp {
	// A button the page drew was pressed for a dialog the app draws.
	func dialogMessage(_ d: [String: Any]) {
		guard let kind = DialogKind(rawValue: d["kind"] as? String ?? "") else { return }
		dialogCenter.open(kind, zone: d["zone"] as? String ?? "", project: d["project"] as? String ?? "", thread: d["thread"] as? String ?? "")
	}

	// What an app that draws dialogs tells the page, as JavaScript for the first message.
	func dialogFlags() -> String { DialogCenter.json(nativeDialogKinds.map { $0.rawValue }) }
}

// MARK: the view

struct DialogView: View {
	@ObservedObject var m: DialogModel

	func bind(_ key: String, _ after: @escaping () -> Void = {}) -> Binding<String> {
		Binding(get: { m.f[key] ?? "" }, set: { m.f[key] = $0; after() })
	}

	var body: some View {
		VStack(alignment: .leading, spacing: 10) {
			Text(m.title).font(.headline)
			content
			if !m.message.isEmpty { Text(m.message).font(.callout).foregroundColor(.red).fixedSize(horizontal: false, vertical: true) }
			HStack(spacing: 8) { Spacer(); buttons }
		}
		.padding(20).frame(width: 440)
	}

	@ViewBuilder var content: some View {
		switch m.stage {
		case .form: form
		case .plan(let p): planView(p)
		case .sending(let w): HStack { ProgressView().controlSize(.small); Text(w) }
		case .done(let r):
			Text(r.say).foregroundColor(r.ok ? .primary : .red).fixedSize(horizontal: false, vertical: true)
			if !r.detail.isEmpty { DisclosureGroup("Details") { Text(r.detail).font(.caption).textSelection(.enabled) } }
		}
	}

	@ViewBuilder var form: some View {
		switch m.kind {
		case .rename:
			Text("New name, one you can say").font(.caption)
			TextField("", text: bind("name")).onSubmit { m.review() }
		default: EmptyView()
		}
	}

	func planView(_ p: ShownPlan) -> some View {
		VStack(alignment: .leading, spacing: 6) {
			ForEach(Array(p.draft.lines.enumerated()), id: \.offset) { _, l in Text(l).fixedSize(horizontal: false, vertical: true) }
			if !p.draft.details.isEmpty { DisclosureGroup("Details") { Text(p.draft.details).font(.caption).textSelection(.enabled) } }
		}
	}

	@ViewBuilder var buttons: some View {
		switch m.stage {
		case .form:
			Button("Cancel") { m.cancel() }.keyboardShortcut(.cancelAction)
			Button("Review") { m.review() }.keyboardShortcut(.defaultAction)
		case .plan(let p):
			Button("Cancel") { m.cancel() }.keyboardShortcut(.cancelAction)
			Button("Back") { m.back() }
			Button(p.draft.action) { m.confirm() }.keyboardShortcut(.defaultAction)
		case .sending:
			Button("Close") { m.cancel() }.keyboardShortcut(.cancelAction)
		case .done(let r):
			if r.undo != nil { Button("Undo") { m.undo() } }
			Button("Close") { m.cancel() }.keyboardShortcut(.defaultAction)
		}
	}
}

// MARK: the list's entry point

// The menu a row of the Threads list offers, and the buttons at the head of the list: each opens a dialog, and nothing more.
struct DialogMenu: View {
	var zone: String
	var project: String
	var thread: String
	var body: some View {
		Menu("More") {
			if nativeDialogKinds.contains(.rename) { Button("Rename\u{2026}") { dialogCenter.open(.rename, zone: zone, project: project, thread: thread) } }
		}.menuStyle(BorderlessButtonMenuStyle()).fixedSize().controlSize(.small)
	}
}

// MARK: --drive

extension StatusApp {
	// The commands a case sends to a dialog, as a person would act: open one, type into it, review, confirm, cancel, press Escape, Back, Undo.
	func driveDialogs(_ op: String, _ command: [String: Any], _ id: Any) -> Bool {
		guard op == "dialog" else { return false }
		let center = dialogCenter
		func said(_ extra: [String: Any] = [:]) {
			var out: [String: Any] = ["id": id, "ok": true, "open": center.current != nil, "shown": center.shown, "sent": center.sent.count]
			if let m = center.current {
				out["kind"] = m.kind.rawValue
				out["rows"] = m.lines()
				out["message"] = m.message
				switch m.stage {
				case .form: out["stage"] = "form"
				case .plan: out["stage"] = "plan"
				case .sending: out["stage"] = "sending"
				case .done(let r): out["stage"] = "done"; out["result"] = ["ok": r.ok, "say": r.say, "undo": r.undo != nil]
				}
			}
			for (k, v) in extra { out[k] = v }
			driveSay(out)
		}
		switch command["do"] as? String ?? "" {
		case "open":
			guard let kind = DialogKind(rawValue: command["kind"] as? String ?? "") else { driveSay(["id": id, "error": "no such dialog"]); return true }
			center.open(kind, zone: command["zone"] as? String ?? "", project: command["project"] as? String ?? "", thread: command["thread"] as? String ?? "") { _ in said() }
			return true
		case "set": center.current?.f[command["field"] as? String ?? ""] = command["value"] as? String ?? ""
		case "review": center.current?.review()
		case "back": center.current?.back()
		case "confirm": center.current?.confirm()
		case "cancel", "escape": center.current?.cancel()
		case "undo": center.current?.undo()
		case "state": break
		case "sent": return { driveSay(["id": id, "ok": true, "requests": center.sent]); return true }()
		case "shot":
			// The sheet as drawn, for a look check: the dialog's own view, never the screen.
			guard let path = command["path"] as? String, let view = center.sheet?.contentView, let rep = view.bitmapImageRepForCachingDisplay(in: view.bounds) else {
				driveSay(["id": id, "error": "no dialog to draw"])
				return true
			}
			view.cacheDisplay(in: view.bounds, to: rep)
			let png = rep.representation(using: .png, properties: [:])
			driveSay(["id": id, "ok": (try? png?.write(to: URL(fileURLWithPath: path))) != nil])
			return true
		default: driveSay(["id": id, "error": "unknown action"]); return true
		}
		said()
		return true
	}
}
