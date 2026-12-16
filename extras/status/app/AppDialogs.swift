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
let nativeDialogKinds: [DialogKind] = [.rename, .move, .delete, .newThread, .newProject, .layout]

struct DialogZone {
	var projects: [String] = [], headings: [String] = [], parties: [[String]] = [], folder = ""
}

// What a dialog will do, as words and as the request that does it. Only the engine below turns it into a ShownPlan.
struct PlanDraft {
	var title: String
	var lines: [String]
	var lists: [Int: [String]] = [:]   // what a plan lists under one of its lines, as bullets: the line's place, and the bullets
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
	case looking                    // the layout dialog asking for its plan, which writes nothing
	case plan(ShownPlan)
	case sending(String)
	case done(DialogResult)
}

final class DialogModel: ObservableObject, Identifiable {
	let kind: DialogKind
	let mg: [Any]                     // the card's data, as the page's dialogs hold it: zone, project, thread, files, open lines, threads, layout offers
	let zones: [String: DialogZone]
	var order: [String] = []          // the zones, in the page's order
	var place = ""                    // the zone the page is reading, where a dialog starts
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

	init(kind: DialogKind, mg: [Any], zones: [String: DialogZone], order: [String] = [], place: String = "") {
		self.kind = kind
		self.mg = mg
		self.zones = zones
		self.order = order.isEmpty ? zones.keys.sorted() : order
		self.place = place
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
		case .move: return "Move " + thread
		case .delete: return "Delete " + oldName + "?"
		case .newThread: return "New thread"
		case .newProject: return "New project"
		case .layout: return layoutHeading ? "Split \(project) into separate jobs" : "Join \(project) into one job"
		}
	}

	var layoutHeading = false          // a Split (the project becomes separate jobs); else a Join (it becomes one job)
	var layoutPlan: [String: Any] = [:]
	var layoutSay = ""
	var lookOp = ""
	@Published var resumeFrom = ""

	func projects(in z: String) -> [String] { zones[z]?.projects ?? [] }
	var otherProjects: [String] { projects(in: zone).filter { $0 != project } }

	// MARK: the form

	func setup() {
		switch kind {
		case .rename: f["name"] = oldName
		case .move: f["project"] = otherProjects.first ?? ""
		case .delete: if let draft = deleteDraft() { stage = .plan(ShownPlan(draft)) }
		case .newThread:
			f["zone"] = mg.isEmpty ? place : zone
			f["project"] = !mg.isEmpty && zone == f["zone"] ? project : (projects(in: f["zone"] ?? "").first ?? "")
		case .newProject:
			f["zone"] = place
			f["kind"] = "piece"
			f["party"] = ""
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
		case .move: draft = reviewMove()
		case .newThread: draft = reviewNewThread()
		case .newProject: draft = reviewNewProject()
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

	let moveNote = "Its folder, its note and every link to it in %@ follow, in one commit. It stays in %@; a project walled from it is refused."

	func reviewMove() -> PlanDraft? {
		let to = trimmed("project")
		if to.isEmpty { message = "Pick a project."; return nil }
		let q: WorkJSON = ["verb": "move", "zone": zone, "project": project, "thread": thread, "to": to]
		return PlanDraft(title: title, lines: ["Move \(thread) to \(to).", String(format: moveNote, zone, zone)],
		                 request: q, say: "Moving \(thread)\u{2026}", action: "Move", undoable: true)
	}

	func reviewNewThread() -> PlanDraft? {
		let z = trimmed("zone"), p = trimmed("project"), n = trimmed("name")
		if p.isEmpty || n.isEmpty { message = "Pick a project and give the thread a name."; return nil }
		let q: WorkJSON = ["verb": "new-thread", "zone": z, "project": p, "name": n]
		return PlanDraft(title: title, lines: ["Make the thread \(n) in \(p), in \(z).",
		                                       "It gets a folder and a note of its own in the project, and a line in the project\u{2019}s note, in one commit."],
		                 details: "Makes Zones/\(z)/\(p)/Threads/\(n)/ with its note, and adds its line to Zones/\(z)/\(p)/\(p).md.",
		                 request: q, say: "Making \(n) in \(p)\u{2026}", action: "Make it")
	}

	static let newParty = "__new__"

	func partyName(_ tag: String) -> String { (zones[trimmed("zone")]?.parties.first { $0.first == tag }).flatMap { $0.count > 1 ? $0[1] : nil } ?? tag }

	func reviewNewProject() -> PlanDraft? {
		let z = trimmed("zone"), nm = trimmed("name"), pt = trimmed("party"), np = pt == DialogModel.newParty
		let th = trimmed("thread"), w = trimmed("what"), hd = trimmed("kind") == "heading"
		if nm.isEmpty { message = "A project needs a name."; return nil }
		var q: WorkJSON
		if np {
			let party = trimmed("newparty")
			if party.isEmpty { message = "Give the new party a name."; return nil }
			q = ["verb": "new-project-party", "zone": z, "name": nm, "new_party": party]
			if !th.isEmpty { q["thread"] = th }
			if !w.isEmpty { q["party_what"] = w }
		} else {
			q = ["verb": "new-project", "zone": z, "name": nm]
			if !pt.isEmpty { q["party"] = pt }
			if !th.isEmpty { q["thread"] = th }
		}
		if hd { q["heading"] = true }
		var lines = ["Make the project \(nm) in \(z), as \(hd ? "separate jobs" : "one job")."]
		if np { lines.append("A new party, \(trimmed("newparty")), is added for it first, in a commit of its own.") }
		else if !pt.isEmpty { lines.append("It is for the party \(partyName(pt)).") }
		lines.append(th.isEmpty ? "It starts with no thread." : "Its first thread is \(th).")
		lines.append("It gets a folder and a note of its own, in one commit.")
		return PlanDraft(title: title, lines: lines, details: "Makes Zones/\(z)/\(nm)/ with its note \(nm).md" + (th.isEmpty ? "." : " and Threads/\(th)/."),
		                 request: q, say: "Making \(nm)\u{2026}", action: "Make it")
	}

	// Delete opens at its plan: what goes, which the page's dialog listed, with the project's name to be typed before it is allowed.
	func deleteDraft() -> PlanDraft? {
		let files = mgInt(3), open = mgInt(4), subs = mgList(5)
		var gone = ["its folder, \(files) file\(files == 1 ? "" : "s")"]
		if isThread { gone.append("its line in the project\u{2019}s note") }
		if open > 0 { gone.append("\(open) open line\(open == 1 ? "" : "s") in Todo.md that name\(open == 1 ? "s" : "") it") }
		if !subs.isEmpty { gone.append("its threads: " + subs.joined(separator: ", ")) }
		var q: WorkJSON = ["verb": "delete", "zone": zone, "project": project, "confirm": oldName]
		if isThread { q["thread"] = thread }
		return PlanDraft(title: title, lines: ["Deleting \(oldName) removes:",
		                                       "Meetings pages stay, and so does \(zone)\u{2019}s history: the deletion can be undone. To keep it on record, finish it or park it instead."],
		                 lists: [0: gone], request: q, say: "Deleting \(oldName)\u{2026}", action: "Delete", undoable: true)
	}

	// Park instead: the other thing the page's delete dialog offers, as a plan of its own, and written only on its own confirm.
	func parkDraft() -> PlanDraft {
		var q: WorkJSON = ["verb": "park", "zone": zone, "project": project]
		if isThread { q["thread"] = thread }
		return PlanDraft(title: "Park " + oldName, lines: ["Park \(oldName) instead of deleting it.", "It leaves your live list and comes back when you wake it. Nothing is removed."],
		                 request: q, say: "Parking \(oldName)\u{2026}", action: "Park")
	}

	func parkInstead() {
		guard case .plan = stage, kind == .delete else { return }
		message = ""
		stage = .plan(ShownPlan(parkDraft()))
		parking = true
	}

	// Finish instead copies the phrase to say, as the page's dialog does; nothing is written in the workspace.
	func finishInstead() {
		guard case .plan = stage, kind == .delete, let app = center?.app else { return }
		app.copyText("finish " + oldName)
		app.toast("Copied \u{201C}finish \(oldName)\u{201D}. Paste it to your assistant.", alsoNotify: false)
		cancel()
	}

	var parking = false

	// The button the Return key presses. A plan that writes is never confirmed by a held Return: the delete plan makes Cancel the default, as the
	// page focuses Cancel there, and the others have none. The form's Review, and Close once it is done, are safe.
	var defaultButton: String {
		switch stage {
		case .form: return "Review"
		case .plan: return kind == .delete && !parking ? "Cancel" : ""
		case .done: return "Close"
		default: return ""
		}
	}

	// Delete a project only once its name is typed, as the page's dialog holds its button.
	var canConfirm: Bool {
		guard kind == .delete, !parking, !isThread else { return true }
		return trimmed("confirm") == oldName
	}

	// MARK: the change of layout, in two steps: the plan (which writes nothing) and then the change itself

	static func hex() -> String { (0..<16).map { _ in String(format: "%x", Int.random(in: 0..<16)) }.joined() }

	func look() {
		stage = .looking
		message = ""
		lookOp = DialogModel.hex()
		center?.look(zone: zone, project: project, heading: layoutHeading, op: lookOp)
	}

	func looked(_ request: WorkJSON, _ said: WorkJSON) {
		guard case .looking = stage, (request["op"] as? String ?? "") == lookOp else { return }
		if said["ok"] as? Bool == true, let plan = said["plan"] as? [String: Any] {
			layoutPlan = plan
			layoutSay = said["say"] as? String ?? ""
			if resumeFrom.isEmpty { resumeFrom = plan["resume_from"] as? String ?? "" }
			stage = .plan(ShownPlan(layoutDraft()))
		} else {
			let first = (said["say"] as? String ?? "").components(separatedBy: "\n").first ?? ""
			lookFailed = true
			stage = .done(DialogResult(ok: false, say: "Nothing moved. " + (((said["plain"] as? WorkJSON)?["band"] as? String).flatMap { $0.isEmpty ? nil : $0 } ?? first), detail: said["say"] as? String ?? ""))
		}
	}

	var lookFailed = false

	func lookAgain() {
		guard case .done = stage, lookFailed else { return }
		lookFailed = false
		look()
	}

	var resumeChoices: [(String, String)] {
		guard layoutPlan["opens_resume"] as? Bool == true else { return [] }
		return (layoutPlan["next_actions"] as? [[Any]] ?? []).compactMap { n in
			guard let name = n.first as? String else { return nil }
			return (name, (n.count > 1 ? n[1] as? String : nil) ?? "no Next action written")
		}
	}

	func chooseResume(_ name: String) {
		resumeFrom = name
		if case .plan = stage, kind == .layout { stage = .plan(ShownPlan(layoutDraft())) }
	}

	func layoutDraft() -> PlanDraft {
		let p = layoutPlan
		func base(_ path: String) -> String { path.components(separatedBy: "/").last ?? path }
		func place(_ to: String) -> String {
			if let r = to.range(of: "^Threads/([^/]+)/", options: .regularExpression) { return "to " + String(to[r].dropFirst(8).dropLast()) }
			return "into the project\u{2019}s papers"
		}
		let moves = (p["moves"] as? [[String]] ?? []).filter { $0.count > 1 }.map { base($0[0]) + " " + place($0[1]) }
		let left = (p["left"] as? [[String]] ?? []).filter { $0.count > 1 }.map { base($0[0]) + " (" + $0[1] + ")" }
		var lines = [(p["what"] as? String ?? "") + "."]
		var lists: [Int: [String]] = [:]
		if moves.isEmpty { lines.append("No file moves.") } else { lines.append("What moves, and where:"); lists[lines.count - 1] = moves }
		if p["resume_block"] as? Bool == true {
			lines.append("The hub still holds a Resume here block, and separate jobs hold none: move it into a thread, or close it as an Outcome.")
		}
		if !resumeChoices.isEmpty {
			lines.append("The project\u{2019}s Resume here block opens with the Next action of one thread. The others stay in Todo.md as they are.")
			lists[lines.count - 1] = resumeChoices.map { $0.0 + ": " + $0.1 }
		}
		if !left.isEmpty { lines.append("Left for you to place. Nothing here puts them anywhere:"); lists[lines.count - 1] = left }
		var q: WorkJSON = ["verb": "layout", "zone": zone, "project": project]
		q[layoutHeading ? "heading" : "join"] = true
		if !resumeChoices.isEmpty, !resumeFrom.isEmpty { q["resume_from"] = resumeFrom }
		return PlanDraft(title: title, lines: lines, lists: lists, details: layoutSay, request: q, say: "Moving\u{2026}", action: "Move them", undoable: true)
	}

	func back() {
		guard case .plan = stage else { return }
		message = ""
		if kind == .delete {
			parking = false
			f["confirm"] = ""                       // the name is typed again for the plan it came from
			if let draft = deleteDraft() { stage = .plan(ShownPlan(draft)) }
			return
		}
		stage = .form
	}

	// MARK: what the form asks the page

	// A name close to one already there warns and never refuses: Make it still makes it. The page's own test (its Find) answers.
	func nameChanged() {
		let n = trimmed("name")
		guard !n.isEmpty else { dup = ""; return }
		center?.ask("GarrickManageAlike", [n]) { [weak self] text in
			guard let self, self.trimmed("name") == n, let data = text.data(using: .utf8), let hits = (try? JSONSerialization.jsonObject(with: data)) as? [[String: Any]] else { return }
			func what(_ h: [String: Any]) -> String {
				var parts = [h["k"] as? String == "p" ? "a project" : (h["p"] as? String ?? ""), h["z"] as? String ?? ""]
				if h["s"] as? String != "live" { parts.append(h["s"] as? String ?? "") }
				return parts.joined(separator: ", ")
			}
			if hits.isEmpty { self.dup = "" }
			else if hits.count == 1 { self.dup = "Already there: \(hits[0]["n"] as? String ?? "") (\(what(hits[0])))." }
			else {
				let shown = hits.prefix(3).map { "\($0["n"] as? String ?? "") (\(what($0)))" }.joined(separator: "; ")
				self.dup = "Already there: " + shown + (hits.count > 3 ? "; and \(hits.count - 3) more" : "") + "."
			}
		}
	}

	@Published var partyDup = ""

	func partyNameChanged() {
		let n = trimmed("newparty")
		let names = (zones[trimmed("zone")]?.parties ?? []).compactMap { $0.count > 1 ? $0[1] : nil }
		guard !n.isEmpty else { partyDup = ""; return }
		center?.ask("GarrickManageSounds", [n, names]) { [weak self] text in
			guard let self, let data = text.data(using: .utf8), let hits = (try? JSONSerialization.jsonObject(with: data)) as? [String] else { return }
			self.partyDup = hits.isEmpty ? "" : "Already there: " + hits.joined(separator: "; ") + "."
		}
	}

	func zoneChanged() {
		let z = trimmed("zone")
		switch kind {
		case .newThread: f["project"] = (!mg.isEmpty && mgString(0) == z ? project : nil) ?? projects(in: z).first ?? ""
		case .newProject: f["party"] = ""
		default: break
		}
	}

	// MARK: confirming

	// The only way a dialog writes: from the plan on show. A second confirm, a confirm while the request is out, or one with no plan sends nothing.
	func confirm() {
		guard case .plan(let plan) = stage, canConfirm else { return }
		if busyRefusal(plan.draft) { return }
		guard let sent = center?.transmit(plan) else {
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
		if request["verb"] as? String == "layout", let flag = request["check"] as? NSNumber,
		   CFGetTypeID(flag) == CFBooleanGetTypeID(), flag.boolValue { return looked(request, said) }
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
		if kind == .layout {
			// The page's words for a change of layout: what it did and that it was committed, or that nothing moved, with the tool's text under Details.
			let all = said["say"] as? String ?? ""
			let first = all.components(separatedBy: "\n").first ?? ""
			if ok, let r = all.range(of: "Changed in commit [0-9a-f]{7,40}", options: .regularExpression) {
				result.say = (first.hasSuffix(".") ? String(first.dropLast()) : first) + ". It was committed."
				result.detail = all
				_ = r
			} else if !ok {
				let band = ((said["plain"] as? WorkJSON)?["band"] as? String) ?? ""
				result.say = band.isEmpty ? "Nothing moved. " + first : band
				result.detail = all
			}
		}
		if ok, !undoSent, let plan = planSent, plan.draft.undoable {
			var commit = said["commit"] as? String ?? ""
			// A change of layout names its commit as the page reads it: "Changed in commit <hex>". Any other reply: the first "commit <hex>".
			let phrase = kind == .layout ? "Changed in commit [0-9a-f]{7,40}" : "commit [0-9a-f]{7,40}"
			if kind == .layout { commit = "" }
			if commit.isEmpty, let all = said["say"] as? String, let r = all.range(of: phrase, options: .regularExpression) { commit = String(all[r].split(separator: " ").last ?? "") }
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
		guard let sent = center?.transmit(undo: token) else { undoSent = false; return }
		op = sent
		sentRequest = token.request
		stage = .sending("Undoing\u{2026}")
	}

	// MARK: as text, for the snapshot

	func lines() -> [String] {
		var out = ["dialog: " + (title.isEmpty ? kind.rawValue : title)]
		switch stage {
		case .looking:
			out.append("  stage: looking")
		case .form:
			out.append("  stage: form")
			for k in f.keys.sorted() { out.append("  field: " + k + " = " + (f[k] ?? "")) }
		case .plan(let p):
			out.append("  stage: plan")
			for (i, l) in p.draft.lines.enumerated() {
				out.append("  plan: " + l)
				for it in p.draft.lists[i] ?? [] { out.append("  item: " + it) }
			}
			let extra = kind == .delete && !parking ? "Finish instead, Park instead, " : ""
			out.append("  buttons: " + extra + (kind == .delete && !parking ? "" : "Back, ") + "Cancel, " + p.draft.action + "*" + (canConfirm ? "" : " (off)"))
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

let dialogNotReadYet = "Not read yet. Try again in a moment."      // a dialog with no helper data yet (P7c): nothing is drawn and nothing is written

final class DialogCenter {
	var asked: [String] = []          // --drive: the page's functions the helper's data answered (P2)
	var notReadYet = 0                // --drive: a dialog or a question of one with no helper data, said and not drawn (P7c)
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

	// The two hand-overs of a request to the owner of what is in flight, and the types are what hold them: one takes a ShownPlan, the other an
	// UndoToken, and each reads the request from its argument. Neither is callable from another file. Each returns the operation id the request
	// went out with, or nil when nothing left.
	fileprivate func transmit(_ plan: ShownPlan) -> String? { hand(plan.draft.request, say: plan.draft.say) }

	fileprivate func transmit(undo token: UndoToken) -> String? { hand(token.request, say: "Undoing\u{2026}") }

	// The one call that gives a request to the owner. A verb the owner does not hold as its own (the list is cut at 100) is refused here, so
	// "not sent" is only ever said of a request that did not leave.
	private func hand(_ q: WorkJSON, say: String) -> String? {
		ready()
		guard workActions.isZoned(q) else { return nil }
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
	func open(_ kind: DialogKind, zone: String, project: String, thread: String, layout: String? = nil, then: ((DialogModel?) -> Void)? = nil) {
		guard let app, !checking || driving, nativeDialogKinds.contains(kind) else { then?(nil); return }
		// The helper's data (P2, AppManage.swift). With none yet, the dialog says so and writes nothing: no page is asked (0.97.0, P7c).
		guard let fromHelper = ManageData.read(zone, project, thread) else {
			notReadYet += 1
			app.toast(dialogNotReadYet, alsoNotify: false)
			then?(nil)
			return
		}
		asked.append("GarrickManageRead")           // --drive: the helper's data answered
		let source: (@escaping (Any?, Error?) -> Void) -> Void = { done in done(fromHelper, nil) }
		source { [weak self] result, _ in
			guard let self, let text = result as? String, let data = text.data(using: .utf8),
			      let doc = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any], doc["acting"] as? Bool == true else {
				app.toast("This page cannot make changes right now. Nothing was done.")
				then?(nil)
				return
			}
			let order = doc["order"] as? [String] ?? []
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
			if (kind == .newThread || kind == .newProject) && zones.isEmpty {
				app.toast("There is no zone yet.", alsoNotify: false)
				return then?(nil) ?? ()
			}
			if kind == .move, (zones[zone]?.projects ?? []).filter({ $0 != project }).isEmpty {
				app.toast("There is no other project in \(zone) to move it to.", alsoNotify: false)
				return then?(nil) ?? ()
			}
			let model = DialogModel(kind: kind, mg: mg, zones: zones, order: order, place: doc["place"] as? String ?? order.first ?? "")
			if kind == .layout {
				model.layoutHeading = layout == "split"
				if let busy = workActions.running(zone) {      // a zone still busy keeps the dialog from opening, as the page's does
					app.toast("\(zone) is still busy: \(busy["say"] as? String ?? "") Try again when it is done.", alsoNotify: false)
					return then?(nil) ?? ()
				}
				self.present(model)
				model.look()
				return then?(model) ?? ()
			}
			self.present(model)
			then?(model)
		}
	}

	static func json(_ v: Any) -> String {
		(try? JSONSerialization.data(withJSONObject: v, options: [.fragmentsAllowed])).flatMap { String(data: $0, encoding: .utf8) } ?? "null"
	}

	// The layout dialog's look at its plan: a request that only reads, sent as the page's dialog sends it, outside the owner of what is in flight.
	// The request is built here and is always a look (check and plan are true), so nothing that writes can be given to it.
	fileprivate func look(zone: String, project: String, heading: Bool, op: String) {
		var q: WorkJSON = ["verb": "layout", "zone": zone, "project": project, "check": true, "plan": true, "op": op]
		q[heading ? "heading" : "join"] = true
		sent.append(q)
		app?.act(q)
	}

	// The change of layout the project's card offers, as the page's card holds it: "split", "join" or "mend", or none.
	func offers(zone: String, project: String, _ done: @escaping ([String]) -> Void) {
		ask("GarrickManageRead", [zone, project, ""]) { text in
			guard let data = text.data(using: .utf8), let doc = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any], let mg = doc["mg"] as? [Any], mg.count > 6 else { return done([]) }
			done(mg[6] as? [String] ?? [])
		}
	}

	// A call into the page's own functions, which return text: answered from the helper's data (P2); with none yet, an empty answer (P7c).
	func ask(_ function: String, _ args: [Any], _ done: @escaping (String) -> Void) {
		if let said = ManageData.answer(function, args) { asked.append(function); return done(said) }
		notReadYet += 1                                 // no helper data yet: nothing is asked of a page, and nothing is offered (P7c)
		done(function == "GarrickManageRead" ? "" : "[]")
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
		guard let kind = DialogKind(rawValue: d["kind"] as? String ?? ""), dialogCenter.current == nil else { return }     // one dialog at a time: a page cannot replace the one on show
		dialogCenter.open(kind, zone: d["zone"] as? String ?? "", project: d["project"] as? String ?? "", thread: d["thread"] as? String ?? "",
		                  layout: d["heading"] as? Bool == true ? "split" : d["join"] as? Bool == true ? "join" : nil)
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
		case .looking: HStack { ProgressView().controlSize(.small); Text("Checking what would move\u{2026}") }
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
		case .move:
			Text("To project").font(.caption)
			Picker("", selection: bind("project")) { ForEach(m.otherProjects, id: \.self) { Text($0).tag($0) } }.labelsHidden()
		case .newThread:
			Text("Zone").font(.caption)
			Picker("", selection: bind("zone", { m.zoneChanged() })) { ForEach(m.order, id: \.self) { Text($0).tag($0) } }.labelsHidden()
			if m.projects(in: m.f["zone"] ?? "").isEmpty {
				Text("No project in this zone yet: make one first.").font(.callout).foregroundColor(.secondary)
			} else {
				Text("Project").font(.caption)
				Picker("", selection: bind("project")) {
					if let chosen = m.f["project"], !chosen.isEmpty, !m.projects(in: m.f["zone"] ?? "").contains(chosen) { Text(chosen + " (not yet on the page)").tag(chosen) }
					ForEach(m.projects(in: m.f["zone"] ?? ""), id: \.self) { Text($0).tag($0) }
				}.labelsHidden()
			}
			Text("Name, one you can say").font(.caption)
			TextField("", text: bind("name", { m.nameChanged() })).onSubmit { m.review() }
			dupLine
		case .newProject:
			Text("Zone").font(.caption)
			Picker("", selection: bind("zone", { m.zoneChanged() })) { ForEach(m.order, id: \.self) { Text($0).tag($0) } }.labelsHidden()
			Text("Name, one you can say").font(.caption)
			TextField("", text: bind("name", { m.nameChanged() }))
			dupLine
			Text("One job or separate jobs?").font(.caption)
			Picker("", selection: bind("kind")) { Text("One job").tag("piece"); Text("Separate jobs").tag("heading") }.labelsHidden()
			Text("For").font(.caption)
			Picker("", selection: bind("party")) {
				Text("None").tag("")
				ForEach(m.zones[m.f["zone"] ?? ""]?.parties ?? [], id: \.self) { p in Text(p.count > 1 ? p[1] : p[0]).tag(p[0]) }
				Text("New party\u{2026}").tag(DialogModel.newParty)
			}.labelsHidden()
			if m.f["party"] == DialogModel.newParty {
				Text("The party\u{2019}s name").font(.caption)
				TextField("", text: bind("newparty", { m.partyNameChanged() }))
				if !m.partyDup.isEmpty { Text(m.partyDup).font(.callout).foregroundColor(.secondary) }
				Text("What it is").font(.caption)
				TextField("", text: bind("what"))
			}
			Text("Its first thread, if you want one").font(.caption)
			TextField("None to start with", text: bind("thread"))
		default: EmptyView()
		}
	}

	@ViewBuilder var dupLine: some View {
		if !m.dup.isEmpty { Text(m.dup).font(.callout).foregroundColor(.secondary).fixedSize(horizontal: false, vertical: true) }
	}

	func planView(_ p: ShownPlan) -> some View {
		VStack(alignment: .leading, spacing: 6) {
			ForEach(Array(p.draft.lines.enumerated()), id: \.offset) { i, l in
				Text(l).fixedSize(horizontal: false, vertical: true)
				ForEach(Array((p.draft.lists[i] ?? []).enumerated()), id: \.offset) { _, it in Text("\u{2022} " + it).fixedSize(horizontal: false, vertical: true).padding(.leading, 12) }
			}
			if m.kind == .layout && !m.resumeChoices.isEmpty {
				Picker("", selection: Binding(get: { m.resumeFrom }, set: { m.chooseResume($0) })) {
					ForEach(m.resumeChoices, id: \.0) { c in Text(c.0 + ": " + c.1).tag(c.0) }
				}.pickerStyle(RadioGroupPickerStyle()).labelsHidden()
			}
			if m.kind == .delete && !m.parking && !m.isThread {
				Text("Type \(m.oldName) to delete it").font(.caption)
				TextField("", text: bind("confirm"))
			}
			if !p.draft.details.isEmpty { DisclosureGroup("Details") { Text(p.draft.details).font(.caption).textSelection(.enabled) } }
		}
	}

	@ViewBuilder var buttons: some View {
		switch m.stage {
		case .form:
			Button("Cancel") { m.cancel() }.keyboardShortcut(.cancelAction)
			Button("Review") { m.review() }.keyboardShortcut(.defaultAction)
		case .plan(let p):
			if m.kind == .delete && !m.parking {
				Button("Finish instead") { m.finishInstead() }
				Button("Park instead") { m.parkInstead() }
			} else {
				Button("Back") { m.back() }
			}
			if m.defaultButton == "Cancel" {
				Button("Cancel") { m.cancel() }.keyboardShortcut(.defaultAction)
				Button("") { m.cancel() }.keyboardShortcut(.cancelAction).frame(width: 0, height: 0).opacity(0)       // Escape still cancels
			} else {
				Button("Cancel") { m.cancel() }.keyboardShortcut(.cancelAction)
			}
			Button(p.draft.action) { m.confirm() }.disabled(!m.canConfirm)
		case .looking, .sending:
			Button("Close") { m.cancel() }.keyboardShortcut(.cancelAction)
		case .done(let r):
			if m.lookFailed { Button("Try again") { m.lookAgain() } }
			if r.undo != nil { Button("Undo") { m.undo() } }
			Button("Close") { m.cancel() }.keyboardShortcut(.defaultAction)
		}
	}
}

// MARK: the list's entry point

// The menu a row of the Threads list offers, and the buttons at the head of the list: each opens a dialog, and nothing more.
// One item of a row's manage menu, as the chevron menu and the details card both list it: Park or Wake first, then what the page's card offers, in its order.
struct DialogItem: Identifiable {
	var id: String
	var label: String
	var dividerBefore = false
	var run: () -> Void
}

// Park or Wake, for the row the menu is of: its label and what it does. A row that has no verb (held with its project, or no hub) passes none.
struct DialogPark {
	var label: String
	var run: () -> Void
}

// The items a row's menu holds, by what the page offers for it: Park or Wake, New thread here (a project), Rename, Move (a thread), the layout switch (a
// project: Split or Join, by what the project is now), and Delete last, set apart. `offers` is what the page's card holds for the project.
func dialogItems(zone: String, project: String, thread: String, offers: [String], park: DialogPark?) -> [DialogItem] {
	var out: [DialogItem] = []
	if let park { out.append(DialogItem(id: "park", label: park.label, run: park.run)) }
	if thread.isEmpty && nativeDialogKinds.contains(.newThread) {
		out.append(DialogItem(id: "new", label: "New thread here") { dialogCenter.open(.newThread, zone: zone, project: project, thread: "") })
	}
	if nativeDialogKinds.contains(.rename) {
		out.append(DialogItem(id: "rename", label: "Rename\u{2026}") { dialogCenter.open(.rename, zone: zone, project: project, thread: thread) })
	}
	if !thread.isEmpty && nativeDialogKinds.contains(.move) {
		out.append(DialogItem(id: "move", label: "Move\u{2026}") { dialogCenter.open(.move, zone: zone, project: project, thread: thread) })
	}
	if thread.isEmpty && nativeDialogKinds.contains(.layout) && offers.contains("split") {
		out.append(DialogItem(id: "split", label: "Split into separate jobs\u{2026}") { dialogCenter.open(.layout, zone: zone, project: project, thread: "", layout: "split") })
	}
	if thread.isEmpty && nativeDialogKinds.contains(.layout) && (offers.contains("join") || offers.contains("mend")) {
		out.append(DialogItem(id: "join", label: "Join into one job\u{2026}") { dialogCenter.open(.layout, zone: zone, project: project, thread: "", layout: "join") })
	}
	if nativeDialogKinds.contains(.delete) {
		out.append(DialogItem(id: "delete", label: "Delete\u{2026}", dividerBefore: true) { dialogCenter.open(.delete, zone: zone, project: project, thread: thread) })
	}
	if out.count > 1, park != nil { out[1].dividerBefore = true }          // Park or Wake stands apart from the rest, above Rename and the others
	return out
}

// What a project is now, as the page's layout chip says it (GarrickLayoutChip): from the switch its card offers.
func dialogLayoutChip(_ offers: [String]) -> String? {
	if offers.contains("split") || offers.contains("mend") { return "One job" }
	return offers.contains("join") ? "Separate jobs" : nil
}

// The buttons at the head of the Threads list: the two dialogs that start from no row.
struct DialogHeadButtons: View {
	var body: some View {
		HStack(spacing: 6) {
			if nativeDialogKinds.contains(.newProject) { Button("New project") { dialogCenter.open(.newProject, zone: "", project: "", thread: "") }.controlSize(.small) }
			if nativeDialogKinds.contains(.newThread) { Button("New thread") { dialogCenter.open(.newThread, zone: "", project: "", thread: "") }.controlSize(.small) }
		}
	}
}

// MARK: --drive

extension StatusApp {
	// The commands a case sends to a dialog, as a person would act: open one, type into it, review, confirm, cancel, press Escape, Back, Undo.
	func driveDialogs(_ op: String, _ command: [String: Any], _ id: Any) -> Bool {
		if driveWork(op, command, id) { return true }          // AppDriveWork.swift: what a person does on a row
		if driveContext(op, command, id) { return true }       // AppDriveContext.swift: the Context queue the app draws
		if driveSettings(op, command, id) { return true }      // AppDriveSettings.swift: the Settings the app draws
		if driveStatus(op, command, id) { return true }        // AppDriveStatus.swift: the Status tab the app draws
		if driveOverview(op, command, id) { return true }          // AppDriveOverview.swift's ops, reached from here so that AppDrive.swift names none
		if driveShell(op, command, id) { return true }             // AppManage.swift: P2's cases
		guard op == "dialog" else { return false }
		let center = dialogCenter
		func said(_ extra: [String: Any] = [:]) {
			var out: [String: Any] = ["id": id, "ok": true, "open": center.current != nil, "shown": center.shown, "sent": center.sent.count, "asked": center.asked, "notReadYet": center.notReadYet]
			if let m = center.current {
				out["dup"] = m.dup
				out["partyDup"] = m.partyDup
				out["zones"] = m.order
				out["kind"] = m.kind.rawValue
				out["place"] = m.place                        // the zone the dialog starts on (M3)
				out["card"] = [m.zone, m.project, m.thread]    // the card it was opened on, from its own data
				out["rows"] = m.lines()
				out["message"] = m.message
				out["default"] = m.defaultButton
				switch m.stage {
				case .form: out["stage"] = "form"
				case .looking: out["stage"] = "looking"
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
			center.open(kind, zone: command["zone"] as? String ?? "", project: command["project"] as? String ?? "", thread: command["thread"] as? String ?? "",
			            layout: command["layout"] as? String) { _ in said() }
			return true
		case "frompage":        // the page's own message, as its click sends it: it opens a dialog only when none is on show
			dialogMessage(["kind": command["kind"] as? String ?? "", "zone": command["zone"] as? String ?? "", "project": command["project"] as? String ?? "", "thread": command["thread"] as? String ?? ""])
			DispatchQueue.main.asyncAfter(deadline: .now() + 1.0) { said() }
			return true
		case "set":
			let field = command["field"] as? String ?? ""
			center.current?.f[field] = command["value"] as? String ?? ""
			if command["typed"] as? Bool == true { if field == "name" { center.current?.nameChanged() } else if field == "newparty" { center.current?.partyNameChanged() } }   // as a key typed in the field does
		case "review": center.current?.review()
		case "back": center.current?.back()
		case "confirm": center.current?.confirm()
		case "cancel", "escape": center.current?.cancel()
		case "undo": center.current?.undo()
		case "again": center.current?.lookAgain()
		case "resume": center.current?.chooseResume(command["name"] as? String ?? "")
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
