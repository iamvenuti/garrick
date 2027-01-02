// The Context queue, drawn by the app (0.92.0, C2): the questions the helper's `context` document holds (view_context.py), one place at a time, one
// question at a time, with the answers in the order the page drew them and the recommended one marked. An answer sends the request the page's button
// sent, through the one owner of what is in flight (AppActions.swift), and the reply is read here as the page's queue read it. The page keeps the rest of
// its Context tab (context lines, kept by you, tidied for you) under this pane; its own queue is hidden while this pane draws it, and is the page's again
// whenever the pane does not (no readable document, no tab, a helper that is gone).
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import AppKit
import SwiftUI
import WebKit

typealias CtxJSON = [String: Any]

// MARK: the document

struct CtxFallback {
	var id = "", label = "", does = "", forId = ""
	var send: CtxJSON = [:]
}

struct CtxAnswer {
	var id = "", label = "", does = "", action = "", gate = ""
	var pageOnly = false
	var send: CtxJSON = [:]
	var fallback: CtxFallback?
}

struct CtxField {
	var req: CtxJSON = [:]
	var prefix = "", placeholder = ""
	var first = false, hidden = false
}

struct CtxQuestion: Identifiable {
	var key = "", gk = "", kind = "", scope = "", tag = "", isPrivate = false, subject = "", sentence = "", why = "", details = "", detailsLabel = "Details"
	var path = "", wiki = "", file = "", wallfile = "", fh = "", recommended = ""
	var answers: [CtxAnswer] = []
	var field: CtxField?
	var freePrefix: String?, freePlaceholder = ""
	var id: String { gk }
	// A wall finding of the last Nurture run that the quick check does not list: the document names no file, and the finding is checked again before it is asked (#900).
	var unlisted: Bool { kind == "wall" && wallfile.isEmpty }
}

struct CtxScope: Identifiable {
	var scope = "", name = "", work = ""
	var questions: [CtxQuestion] = []
	var groups: [CtxGroup] = []
	var id: String { scope }
	// How many cards the questions make: a group is one (AppContextGroups.swift).
	var cards: Int { questions.count - groups.reduce(0) { $0 + $1.members.count - 1 } }
	// About how long a place takes: two minutes a wall finding and one a judgment call, rounded up to a multiple of five, at least five (status.py's minutes_for).
	var minutes: Int {
		let walls = questions.filter { $0.kind == "wall" }.count
		let raw = walls * 2 + (cards - walls)
		return max(5, ((raw + 4) / 5) * 5)
	}
}

func ctxText(_ d: CtxJSON, _ k: String) -> String { d[k] as? String ?? "" }

func ctxParse(_ doc: CtxJSON) -> (readable: Bool, scopes: [CtxScope]) {
	// A document that says why it has no list (`state`, #969) is read, with or without one; one that does not say is read when it is `readable`.
	guard doc["api"] as? Int == 1, doc["readable"] as? Bool == true || ["none", "partial", "whole"].contains(doc["state"] as? String ?? "") else { return (false, []) }
	var out: [CtxScope] = []
	for s in doc["scopes"] as? [CtxJSON] ?? [] {
		var scope = CtxScope(scope: ctxText(s, "scope"), name: ctxText(s, "name"), work: ctxText(s, "work"))
		for q in s["questions"] as? [CtxJSON] ?? [] {
			var question = CtxQuestion(key: ctxText(q, "key"), gk: ctxText(q, "gk"), kind: ctxText(q, "kind"), scope: ctxText(q, "scope"), tag: ctxText(q, "tag"),
			                           isPrivate: q["private"] as? Bool == true, subject: ctxText(q, "subject"), sentence: ctxText(q, "sentence"), why: ctxText(q, "why"),
			                           details: ctxText(q, "details"), detailsLabel: ctxText(q, "details_label").isEmpty ? "Details" : ctxText(q, "details_label"),
			                           path: ctxText(q, "path"), wiki: ctxText(q, "wiki"), file: ctxText(q, "file"), wallfile: ctxText(q, "wallfile"), fh: ctxText(q, "fh"),
			                           recommended: ctxText(q, "recommended"))
			for a in q["answers"] as? [CtxJSON] ?? [] {
				var answer = CtxAnswer(id: ctxText(a, "id"), label: ctxText(a, "label"), does: ctxText(a, "does"), action: ctxText(a, "action"), gate: ctxText(a, "gate"),
				                       pageOnly: a["page_only"] as? Bool == true, send: a["send"] as? CtxJSON ?? [:])
				if let f = a["fallback"] as? CtxJSON {
					answer.fallback = CtxFallback(id: ctxText(f, "id"), label: ctxText(f, "label"), does: ctxText(f, "does"), forId: ctxText(f, "for"), send: f["send"] as? CtxJSON ?? [:])
				}
				question.answers.append(answer)
			}
			if let f = q["field"] as? CtxJSON {
				let send = f["send"] as? CtxJSON ?? [:]
				question.field = CtxField(req: send["req"] as? CtxJSON ?? [:], prefix: ctxText(send, "prefix"), placeholder: ctxText(f, "placeholder"),
				                          first: f["first"] as? Bool == true, hidden: f["hidden"] as? Bool == true)
			}
			if let f = q["free"] as? CtxJSON { question.freePrefix = ctxText(f, "prefix"); question.freePlaceholder = ctxText(f, "placeholder") }
			scope.questions.append(question)
		}
		scope.groups = ctxGroups(s)
		out.append(scope)
	}
	return (true, out)
}

// MARK: the state of a place being gone through

struct CtxSaid { var text = "", bad = false, detail = "", again: (() -> Void)? }
struct CtxRefusal { var say = "", id = "", cant = false, phrase = "", band = "" }
struct CtxPend { var key = "", id = "", bounded = false, phrase = "" }
struct CtxJob { var req: CtxJSON, key: String, id: String, phrase: String, together = false }
struct CtxChain { var on: CtxJob?, list: [CtxJob] = [] }
struct CtxLast { var scope = "", text = "", at = Date(); var undo: CtxJSON?; var show: String?; var fail = false }
struct CtxText { var where_ = "", before = "", run = "", after = "" }

// How the line of the findings Garrick could not read begins (`unread_line`, finding_queue.py): with no list, the pane says that line itself (C1).
let ctxUnread = "Not read: "

// The tally's lines, in the order the summary says them.
let ctxLines: [(String, String)] = [("done", "done"), ("handed", "handed to your assistant"), ("opened", "opened"), ("later", "put off to next week"),
                                   ("kept", "left as it is"), ("cleared", "no longer found by the wall check"), ("skipped", "skipped")]
let ctxHanded = 86400.0

enum CtxRowKind { case field, answer, fallback, free }

struct CtxRow: Identifiable {
	var id: String
	var n: Int
	var kind: CtxRowKind
	var answer: CtxAnswer?
	var fallback: CtxFallback?
	var visible = true
	var enabled = true
	var recommended = false
}

final class ContextModel: ObservableObject {
	@Published var tick = 0
	var scopes: [CtxScope] = []
	var readable = false
	var loaded = false
	var overdue = false                      // no document read after the time a first read takes (NativeContext.refresh): only then is the pane said to be unread
	// Why there is a list or none (#969): "none", "partial", "whole" or "fault"; the places not looked at; and what Look now's run is doing.
	var coverage = "fault", missing: [String] = [], look = ""
	var reread: () -> Void = {}
	var current: String?
	var cache: [String: CtxQuestion] = [:]
	var order: [String] = []
	var scopeName: [String: String] = [:], scopeWork: [String: String] = [:]
	var gone: Set<String> = [], skip: Set<String> = [], busy: Set<String> = [], skipShown: Set<String> = [], revealed: Set<String> = []
	var refused: [String: CtxRefusal] = [:]
	var said: [String: CtxSaid] = [:]
	var tally: [String: Int] = [:]
	var taken: [String: (n: Int, work: String)] = [:]
	var pend: CtxPend?
	var last: CtxLast?
	var handed: [String: Date] = [:]
	var chain: [String: CtxChain] = [:]
	var field: [String: String] = [:], free: [String: String] = [:], day: [String: Date] = [:]
	// A wall question: the file the page's look named, the words of both files while they are shown, and what the user must have seen.
	var looked: Set<String> = [], checked: Set<String> = []
	var lookId: [String: String] = [:], wallFile: [String: String] = [:]
	var named: [String: (sentence: String, why: String, details: String)] = [:]
	var texts: [String: [CtxText]] = [:]
	var seen: [String: (id: String, blob: String)] = [:]
	var placed: [String: CtxJSON] = [:]
	var checking: Set<String> = []
	var textsFor: String?
	// A wall finding the look could not settle: it stays, with Check again and Skip. And the ones a whole check no longer finds, which left the queue (#900).
	// `stands`: of those that stay, the ones the whole check still finds though the look cannot name their file. The place's hand-over is offered for them.
	var cant: Set<String> = [], cleared: Set<String> = [], stands: Set<String> = []
	var today = ""
	// Groups (AppContextGroups.swift): the ones whose list is open, the question opened from a list, what one press settled together, and the replies that say nothing.
	var listOpen: Set<String> = [], picked: String?, batch: [String: Int] = [:], batches = 0, quiet = 0, quietKeys: [String: Int] = [:]

	// What the app gives this model.
	var send: (CtxJSON) -> Void = { _ in }
	var handoffPhrase: (String) -> Void = { _ in }
	var boundedOK: () -> Bool = { true }
	var typing: () -> Bool = { false }        // the keyboard is in a text field of the window, or the pane is not shown: the queue takes no key then
	var shown: () -> Bool = { true }          // the pane is on the screen: a change of question asks for the keyboard only then
	var focusTick = 0                        // the pane is shown again: the view asks for the keyboard once more
	var letGo: () -> Void = {}               // the queue has the keyboard, and gives it to nothing: a field, the day picker or another control keeps it
	var nowhere: () -> Bool = { false }      // the pane is shown and nothing in its window has the keyboard
	// Words were being typed for a question when another one came up: the queue takes no number and no Return, and does not ask for the keyboard, until the person chooses it
	// (chosen()). `up` is the question that is up; `asked` is how often the keyboard was asked for again for it.
	var holdBack = false, up: String?, asked = 0
	var paneFocus = false                    // the queue itself has the keyboard (SwiftUI's focus), so 1 to 9, Return and Escape reach it (--drive reads it)
	var band: ([String: Any]) -> String = { _ in "" }         // the sentence a refusal is told in; the reply's own words go under Details
	var onChange: (() -> Void)?
	var closed: (() -> Void)?                // the queue was closed: the app looks again at whether it draws one
	var height: ((CGFloat) -> Void)?          // tells the window how tall the pane's content is
	var sent: [CtxJSON] = []                 // --drive: what was sent, as the cases read it
	var handedOver: [String] = []            // --drive: what was handed to the assistant
	var keptStamp: String?                   // the kept check result as the last `check` document stamped it
	var checkCount = ""                      // the card header's count, "1 error · 2 warnings", from the `check` document; "" with none (round 2 of the design gate)
	var handoffWork: ((String) -> Void)?     // the request that closing the queue sends: to the assistant, or, with none switched on, held on the pane
	var copyHeld: (String) -> Void = { _ in }
	var heldChanged: (([String]) -> Void)?   // the held words changed: the app keeps them in its own settings, so that a quit does not lose them
	var held: [String] = []                  // the closing request that no assistant took: shown on the pane with a button, copied only when it is pressed
var earlier: Set<String> = []            // the held words read back at a start: said to be kept from an earlier run, until a document shows an answer waiting for that place
	var unreadable = 0                       // the unreadable documents in a row: 1 is one passed over, 2 or more is the queue given up
	var unreadableWait: TimeInterval = 30    // how long one unreadable document is passed over with no readable one after it (--drive may shorten it)
	var passTimer: DispatchWorkItem?
	var copied: [String] = []                // --drive: what the button copied
	// The card's lower part (0.97.0, P7c, AppContextLower.swift): what the document carries, the rows whose button was pressed, and when the wall
	// overrides' line was last seen (the app's own setting, one for each workspace; the page kept it in its storage).
	var lower = CtxLower()
	var lowerSent: Set<String> = []
	var lowerOpen: Set<String> = []
	// The closed line (#970, AppContextClosed.swift): its rows, the ones pressed, the requests in flight and what a refusal said.
	var small: [CtxSmall] = [], smallGone: Set<String> = [], smallBusy: [String: CtxJob] = [:], smallSaid: [String: String] = [:], smallMost = ctxSmallPage
	var drafts = CtxDrafts()                 // the draft copies to settle, and the one that is open (#994, AppContextDrafts.swift)
	var overSeen: Date?
	var overSeenChanged: ((Date) -> Void)?
	// *Check these now* (#947): "" at rest, "running" while the helper's check duty runs, "failed" when it did not finish.
	var checkState = ""
	var checkNow: () -> Bool = { false }      // asks the helper for the check duty alone; false where no helper runs

	init() { resetTally() }

	// Every answer, refusal, look and job of the session forgotten, as a new launch has them (--drive: a case starts from nothing).
	func reset() {
		current = nil; order = []; cache = [:]
		gone = []; skip = []; busy = []; skipShown = []; revealed = []
		refused = [:]; said = [:]; taken = [:]; pend = nil; last = nil; handed = [:]; chain = [:]
		field = [:]; free = [:]; day = [:]
		looked = []; checked = []; lookId = [:]; wallFile = [:]; named = [:]; texts = [:]; seen = [:]; placed = [:]; checking = []; textsFor = nil; cant = []; cleared = []; stands = []
		listOpen = []; picked = nil; batch = [:]; batches = 0; quiet = 0; quietKeys = [:]
		checkState = ""
		sent = []; handedOver = []; held = []; heldChanged?([]); unreadable = 0; keptStamp = nil; copied = []; passTimer?.cancel(); passTimer = nil
		lowerSent = []
		small = []; smallGone = []; smallBusy = [:]; smallSaid = [:]; smallMost = ctxSmallPage
		drafts = CtxDrafts()
		resetTally()
		redraw()
	}

	func resetTally() { tally = [:]; for l in ctxLines { tally[l.0] = 0 } }
	func redraw() { noteUp(); tick += 1; onChange?() }

	// Every change of the queue comes through here before it is drawn, so the queue holds back before any focus moves.
	func noteUp() {
		let now = currentQuestion?.gk
		if now == up { return }
		if now == nil { holdBack = false } else if midWords(up) { holdBack = true }
		up = now
		asked = 0
	}

	// The person chose the queue: a click on it, *Use the keys*, an answer pressed. Its keys work again. Coming back to the window or the tab is no choice (userBack()).
	func chosen() {
		let held = holdBack
		holdBack = false; asked = 0
		if held { redraw() }
		if nowhere() { focusTick += 1; redraw() }
	}

	// MARK: the document

	// The one sentence a pane with no list says, and its one button (#969): nil when the list is the whole of what there is to say.
	var whyNoList: (text: String, button: String)? {
		if !loaded { return overdue ? ("Garrick has not read the list yet. Try again in a moment.", "Try again") : nil }
		if look == "running" { return ("Garrick is looking through your whole workspace now. The list appears here when it is done.", "Look now") }
		let none = scopes.isEmpty
		if look == "failed" && coverage != "whole" { return ("Garrick could not finish looking through your workspace.", "Look again") }
		switch coverage {
		case "none": return ("Garrick has not looked through your whole workspace yet, so it cannot list what needs you.", "Look now")
		case "partial":
			let names = missing.count < 2 ? missing.joined() : missing.dropLast().joined(separator: ", ") + " and " + missing[missing.count - 1]
			if let unread = lower.lines.first(where: { $0.hasPrefix(ctxUnread) }) {
				return (unread + (names.isEmpty ? " So" : " Garrick has not looked at \(names) yet either, so") + " it cannot say whether anything else needs you.", "Look now")
			}
			let end = none ? ", so it cannot say whether anything needs you." : "."
			return (names.isEmpty ? "Garrick could not finish looking through your workspace" + end : "Garrick has not looked at \(names) yet" + end, "Look now")
		case "whole":
			// The day of the last look, from the document's own debt line: a list that is empty says nothing about a workspace looked at weeks ago.
			// The line ends "Last <step> Thu 03 Dec" (context_lines.py): the day is what follows its first two words.
			let day = lower.lines.compactMap { $0.components(separatedBy: "\u{00B7} ").last }.first { $0.hasPrefix("Last ") }?.split(separator: " ").dropFirst(2).joined(separator: " ")
			return none && held.isEmpty ? ((drafts.rows.isEmpty ? "Nothing needs you." : "Nothing else needs you.") + (day.map { " Garrick last looked on \($0)." } ?? ""), "Look again") : nil
		default: return ("Garrick could not read the list.", "Try again")
		}
	}

	func whyPressed() {
		if whyNoList?.button == "Try again" { reread() } else if look != "running" { send(["verb": "look-now"]) }
	}

	func apply(_ doc: CtxJSON) {
		let parsed = ctxParse(doc)
		// The lower part is the card's whether or not the queue can be read: every document replaces it, and a row pressed is shown again only if
		// the next document still holds it (the request did not take).
		lower = ctxLowerParse(doc)
		smallApply(doc)
		draftsApply(doc)
		lowerSent = []
		if lower.changed.isEmpty { checkState = "" }
		if overSeen == nil { overSeen = Date(); overSeenChanged?(overSeen!) }          // the first read sees every override: none is new, as on the page
		// One unreadable document does not end an open queue, with its tally and its place: a second one in a row does.
		if parsed.readable { unreadable = 0; passTimer?.cancel(); passTimer = nil }
		else if current != nil && unreadable == 0 {
			// passed over: the queue stays as it was for a short while, and gives way as v0.92.0 did if no readable document comes
			unreadable = 1
			let w = DispatchWorkItem { [weak self] in self?.giveUp() }
			passTimer = w
			DispatchQueue.main.asyncAfter(deadline: .now() + unreadableWait, execute: w)
			return
		}
		else { unreadable += 1 }
		readable = parsed.readable
		let said = doc["state"] as? String ?? ""
		coverage = said.isEmpty ? (parsed.readable ? "whole" : "fault") : said
		missing = doc["missing"] as? [String] ?? []
		look = doc["look"] as? String ?? ""
		scopes = parsed.scopes.filter { !$0.questions.isEmpty }.sorted { ctxScopeOrder($0.scope) < ctxScopeOrder($1.scope) }
		today = doc["today"] as? String ?? ""
		loaded = true
		// What a look at a wall file taught is that question's as it stood: a question that left the document, or came back changed, looks again.
		var now: [String: CtxQuestion] = [:]
		for s in scopes { for q in s.questions { now[q.gk] = q } }
		for gk in looked.union(checked).union(Set(lookId.keys)).union(Set(texts.keys)).union(cant) {
			if let q = now[gk], let old = cache[gk], old.details == q.details, old.fh == q.fh { continue }
			forgetLook(gk)
		}
		for s in scopes {
			scopeName[s.scope] = s.name
			scopeWork[s.scope] = s.work
			for q in s.questions {
				cache[q.gk] = q
				if s.scope == current && !order.contains(q.gk) { order.append(q.gk) }
			}
		}
		redraw()
		advance()
	}

	func withdraw() {
		scopes = []
		drafts.rows = []
		readable = false
		loaded = false
		workIn()
		current = nil
		forgetUnanswered()
		clearTexts()
		redraw()
	}

	// A wall question's look, forgotten: the next time it is up, it looks again.
	func forgetLook(_ gk: String) {
		looked.remove(gk); checked.remove(gk); lookId[gk] = nil; wallFile[gk] = nil; named[gk] = nil
		texts[gk] = nil; seen[gk] = nil
		cant.remove(gk); stands.remove(gk)
		// A finding that left because a check no longer found it is asked again, and checked again, once that check is an old one.
		if cleared.remove(gk) != nil { gone.remove(gk); tally["cleared"] = max(0, (tally["cleared"] ?? 0) - 1) }
		if textsFor == gk { textsFor = nil }
	}

	// The kept check result changed (its stamp, from the `check` document): every look at a wall file is of the old result, and is forgotten.
	func keptCheck(_ stamp: String) {
		let before = keptStamp
		keptStamp = stamp
		guard let before, before != stamp else { return }
		for gk in looked.union(checked).union(Set(lookId.keys)).union(Set(texts.keys)).union(cant) { forgetLook(gk) }
		placed = [:]; checking = []                     // the old result's reply to a look is no answer to the next one
		redraw()
		advance()
	}

	// A look that has not been answered when the queue closes, the helper stops or another place opens is never answered to a question that is up: it is asked again.
	func forgetUnanswered() {
		for gk in checked where lookId[gk] == nil { checked.remove(gk) }
		cant = []; cleared = []; stands = []
		checking = []
		placed = [:]
	}

	func inDocument(_ gk: String) -> Bool { scopes.contains { s in s.questions.contains { $0.gk == gk } } }

	// MARK: reading the session

	func question(_ gk: String) -> CtxQuestion? { cache[gk] }
	func everyQuestion() -> [CtxQuestion] { order.compactMap { cache[$0] } }

	func isHanded(_ q: CtxQuestion) -> Bool {
		guard !q.fh.isEmpty, let t = handed[q.gk + "|" + q.fh] else { return false }
		return Date().timeIntervalSince(t) < ctxHanded
	}

	func pending(_ scope: String?) -> [CtxQuestion] {
		guard let scope else { return [] }
		let list: [CtxQuestion] = scope == current ? everyQuestion() : (scopes.first { $0.scope == scope }?.questions ?? [])
		return list.filter { !gone.contains($0.gk) && !skip.contains($0.gk) && !busy.contains($0.gk) && !isHanded($0) && inDocument($0.gk) }
	}

	var running: Int { busy.count }

	func summary() -> String {
		var p: [String] = []
		for l in ctxLines { if (tally[l.0] ?? 0) > 0 { p.append("\(tally[l.0] ?? 0) \(l.1)") } }
		if running > 0 { p.append("\(running) working in the background") }
		return p.isEmpty ? "Nothing answered." : p.joined(separator: ", ")
	}

	// The next place that has something left, other than this one.
	func nextScope() -> CtxScope? { scopes.first { $0.scope != current && !pending($0.scope).isEmpty } }

	func effective(_ q: CtxQuestion) -> CtxQuestion {
		var out = q
		if let n = named[q.gk] {
			if !n.sentence.isEmpty { out.sentence = n.sentence }
			if !n.why.isEmpty { out.why = n.why }
			if !n.details.isEmpty { out.details = n.details }
		}
		if let f = wallFile[q.gk] { out.wallfile = f }
		// Until the check has answered, nothing is asked of a finding that may be gone.
		if q.unlisted && !looked.contains(q.gk) && !cant.contains(q.gk) {
			out.sentence = "Garrick is checking a finding of the last Nurture run again."
			out.why = ""
		}
		return out
	}

	// What a check said of a wall finding it could not settle is the reason for the choices under it, so it is read before them, as the card's own text.
	func saidFirst(_ q: CtxQuestion) -> Bool { q.kind == "wall" && cant.contains(q.gk) }

	// The two choices of a wall finding the check could not settle. Neither says the finding is solved: Check again looks once more, Skip leaves it for the next time.
	func ownAnswers(_ q: CtxQuestion) -> [CtxAnswer] {
		guard q.kind == "wall", !looked.contains(q.gk) else { return [] }
		let unsettled = cant.contains(q.gk), unlisted = cache[q.gk]?.unlisted ?? q.unlisted
		var out: [CtxAnswer] = []
		if unsettled { out.append(CtxAnswer(id: "check-again", label: "Check again", does: "Runs the wall check on this place once more. Nothing changes.", action: "recheck", send: ["a": "recheck"])) }
		if unsettled || unlisted { out.append(CtxAnswer(id: "skip", label: "Skip", does: "Goes on. Garrick asks again the next time you open this place.", action: "skip", send: ["a": "skip"])) }
		return out
	}

	// A finding the check still finds and the look cannot name: Take it out hands the place's wall findings to the assistant, in words that name no file.
	func placeHandOver(_ q: CtxQuestion, _ a: CtxAnswer) -> Bool {
		stands.contains(q.gk) && cache[q.gk]?.unlisted == true && a.gate == "look" && a.action == "handoff" && a.send["req"] == nil
	}

	// Every row of a question in its order: its own field first or last, each answer (and the answer that stands in for it), and the line that tells Garrick
	// something else. The rows on screen count 1, 2, 3 and a hidden row has no number (0), so the number drawn and the number key() looks for are one list (#900).
	func rows(_ q: CtxQuestion) -> [CtxRow] {
		var out: [CtxRow] = []
		func field() {
			guard let f = q.field else { return }
			out.append(CtxRow(id: "field", n: 0, kind: .field, visible: !f.hidden || revealed.contains(q.gk)))
		}
		if let f = q.field, f.first { field() }
		let refusal = refused[q.gk]
		for a in q.answers {
			var visible = true
			if a.gate == "look" && q.kind == "wall" && !looked.contains(q.gk) { visible = false }
			if a.gate == "seen" && seen[q.gk] == nil { visible = false }
			if q.kind == "wall" && !looked.contains(q.gk) && (cache[q.gk]?.unlisted == true || cant.contains(q.gk)) { visible = placeHandOver(q, a) }      // any other is sure to fail: no file is named
			let cant = refusal?.cant == true && a.fallback != nil
			if cant { visible = false }
			let refusedThis = refusal?.id == a.id
			out.append(CtxRow(id: a.id, n: 0, kind: .answer, answer: a, visible: visible, enabled: !refusedThis,
			                  recommended: !q.recommended.isEmpty && a.id == q.recommended && !refusedThis && !cant))
			if let fb = a.fallback {
				out.append(CtxRow(id: fb.id, n: 0, kind: .fallback, fallback: fb, visible: cant, enabled: true, recommended: cant))
			}
		}
		for a in ownAnswers(q) { out.append(CtxRow(id: a.id, n: 0, kind: .answer, answer: a)) }
		if let f = q.field, !f.first { field() }
		if q.freePrefix != nil {
			out.append(CtxRow(id: "free", n: 0, kind: .free))
		}
		var n = 0
		for i in out.indices where out[i].visible { n += 1; out[i].n = n }
		return out
	}

	// MARK: moving through the questions

	func open(_ scope: String) {
		guard let s = scopes.first(where: { $0.scope == scope }) else { return }
		current = scope
		holdBack = false; asked = 0; up = nil
		resetTally()
		gone = []; skip = []; skipShown = []; refused = [:]; said = [:]; pend = nil
		listOpen = []; picked = nil; batch = batch.filter { busy.contains($0.key) }
		order = s.questions.map { $0.gk }
		for q in s.questions { cache[q.gk] = q }
		clearTexts()
		forgetUnanswered()
		redraw()
		advance()
	}

	// What the page's show() did after each change: the words of the files go with the question, and a wall question looks for its file.
	func advance() {
		guard current != nil else { return }
		let q = currentQuestion
		if textsFor != q?.gk { clearTexts() }
		textsFor = q?.gk
		if let q, q.kind == "wall" { lookup(q) }
		redraw()
	}

	func clearTexts() {
		texts = [:]
		seen = [:]
		textsFor = nil
	}

	// The unreadable document that was passed over is applied: the queue cannot be read, as v0.92.0 had it at once.
	func giveUp() {
		passTimer?.cancel(); passTimer = nil
		guard unreadable == 1 else { return }
		unreadable = 2
		readable = false
		scopes = []
		redraw()
		closed?()
	}

	func close() {
		if unreadable == 1 { passTimer?.cancel(); passTimer = nil; unreadable = 2; readable = false; scopes = [] }
		workIn()
		current = nil
		clearTexts()
		forgetUnanswered()
		redraw()
		closed?()
	}

	func goOn(_ scope: String) {
		guard scopes.contains(where: { $0.scope == scope }) else { return }
		current = scope
		resetTally()
		gone = []; skip = []; skipShown = []; refused = [:]; said = [:]; pend = nil
		listOpen = []; picked = nil; batch = batch.filter { busy.contains($0.key) }
		order = scopes.first { $0.scope == scope }?.questions.map { $0.gk } ?? []
		clearTexts()
		forgetUnanswered()
		advance()
	}

	// Closing the queue works in the answers it took: one request that names the place, to the assistant, for each place that took an answer.
	func workIn() {
		let sent = taken
		taken = [:]
		for (_, t) in sent where t.n > 0 && !t.work.isEmpty { (handoffWork ?? handoffPhrase)(t.work) }
	}

	// No assistant is switched on: the closing request stays on the pane with a button. Nothing is copied until the button is pressed.
	func hold(_ phrase: String) {
	guard phrase.hasPrefix(heldPrefix) else { return }
	if !held.contains(phrase) { held.append(phrase) }
		heldChanged?(held)
		redraw()
	}

	func copyHeldPhrase(_ phrase: String) {
		guard held.contains(phrase) else { return }
		held.removeAll { $0 == phrase }
		heldChanged?(held)
		copyHeld(phrase)
		redraw()
		closed?()
	}

	func dismissHeld(_ phrase: String) {
		held.removeAll { $0 == phrase }
		heldChanged?(held)
		redraw()
		closed?()
	}

	func finish(_ q: CtxQuestion, _ kind: String) {
		gone.insert(q.gk)
		tally[kind, default: 0] += 1
		pend = nil
		if kind == "handed" {
			if !q.fh.isEmpty { handed[q.gk + "|" + q.fh] = Date() }
			setLast("Handed to your assistant: \u{201C}\(q.subject.isEmpty ? "this" : q.subject)\u{201D}.")
		} else {
			clearLast()
		}
		said[q.gk] = nil
		advance()
	}

	func setLast(_ text: String, undo: CtxJSON? = nil, show: String? = nil) {
		last = CtxLast(scope: current ?? "", text: text, at: Date(), undo: undo, show: show, fail: false)
		redraw()
	}

	func clearLast() { last = nil }

	func out(_ q: CtxQuestion, _ text: String, bad: Bool = false, detail: String = "", again: (() -> Void)? = nil) {
		said[q.gk] = text.isEmpty && detail.isEmpty ? nil : CtxSaid(text: text, bad: bad, detail: detail, again: again)
		redraw()
	}

	// MARK: pressing an answer

	func skipIt(_ q: CtxQuestion) {
		skip.insert(q.gk)
		tally["skipped", default: 0] += 1
		pend = nil
		clearLast()
		advance()
	}

	// A press on an answer (or on the answer that stands in for one). `words` and `until` are what the question's own field and its day hold.
	func press(_ q0: CtxQuestion, answer id: String) {
		holdBack = false
		if q0.kind == "group" { pressGroup(q0.gk, id); return }
		let q = effective(q0)
		var d: CtxJSON = [:]
		var gate = ""
		if let a = q.answers.first(where: { $0.id == id }) { d = a.send; gate = placeHandOver(q, a) ? "" : a.gate }
		else if let a = ownAnswers(q).first(where: { $0.id == id }) { d = a.send }
		else if let f = q.answers.compactMap({ $0.fallback }).first(where: { $0.id == id }) { d = f.send }
		else { return }
		let act = d["a"] as? String ?? ""
		let req = d["req"] as? CtxJSON
		// An answer that waits on the page's look, or on both texts, is refused until it has them: the gate is the page's own.
		if gate == "look" && !looked.contains(q.gk) { return }
		if gate == "seen" && seen[q.gk] == nil { return }
		// a second press while the first answer is still out sends nothing: one answer, one request
		if let p = pend, p.key == q.gk, act != "reveal", !(act == "handoff" && !(req != nil && boundedOK())) { return }
		switch act {
		case "handoff":
			let phrase = d["phrase"] as? String ?? ""
			if let req, boundedOK() {
				refused[q.gk] = nil
				busy.insert(q.gk)
				chain[current ?? "", default: CtxChain()].list.append(CtxJob(req: req, key: q.gk, id: d["id"] as? String ?? id, phrase: phrase))
				pump(current ?? "")
				pend = nil
				clearLast()
				advance()
				return
			}
			handoffPhrase(phrase)
			finish(q, "handed")
		case "reveal":
			revealed.insert(q.gk)
			redraw()
		case "recheck": checkAgain(q0)
		case "skip": skipIt(q0)
		case "look":
			guard let lid = lookId[q.gk] else { out(q, "Garrick has not found the file yet.", bad: true); return }
			out(q, "Reading both files…")
			var r = req ?? [:]
			r["path"] = q.wallfile
			r["id"] = lid
			send(r)
		case "allow":
			guard let sn = seen[q.gk], !sn.blob.isEmpty else { return }
			pend = CtxPend(key: q.gk, id: "keep")
			var r = req ?? [:]
			r["path"] = q.wallfile
			r["id"] = sn.id
			r["blob"] = sn.blob
			send(r)
		case "open":
			for r in d["reqs"] as? [CtxJSON] ?? [] { send(r) }
			finish(q, "opened")
		default:
			var r = req ?? [:]
			if act == "words" {
				let w = String((field[q.gk] ?? "").trimmingCharacters(in: .whitespacesAndNewlines).prefix(2000))
				if w.isEmpty { out(q, "Say it in your own words first.", bad: true); return }
				r["words"] = w
			}
			if act == "day" {
				let v = ctxDay(day[q.gk] ?? ctxTomorrow())
				if v <= today { out(q, "Pick a day after today.", bad: true); return }
				r["until"] = v
			}
			pend = CtxPend(key: q.gk, id: d["id"] as? String ?? id)
			send(r)
		}
	}

	// Return in a question's own field: its words go as the field's own request.
	func answerWords(_ q: CtxQuestion) {
		guard let f = q.field else { return }
		let w = String((field[q.gk] ?? "").trimmingCharacters(in: .whitespacesAndNewlines).prefix(2000))
		if w.isEmpty { return }
		pend = CtxPend(key: q.gk, id: "answer")
		holdBack = false
		var r = f.req
		r["words"] = w
		send(r)
	}

	// Return in the line that tells Garrick something else: the words, behind the question's prefix, go to the assistant.
	func answerFree(_ q: CtxQuestion) {
		let w = String((free[q.gk] ?? "").trimmingCharacters(in: .whitespacesAndNewlines).prefix(500))
		guard let prefix = q.freePrefix, !w.isEmpty else { return }
		holdBack = false
		handoffPhrase(prefix + w)
		finish(q, "handed")
	}

	// The queue lost the keyboard: whether it asks for it again. At most three times for one question, so a window that gives it to nobody is not asked for ever.
	func mayAsk() -> Bool {
		guard current != nil, !holdBack, asked < 3, nowhere() else { return false }
		asked += 1
		return true
	}

	// Words or a day are in for a question that is still to be answered, and another one comes up: the queue does not take the keyboard then, or the next digit typed
	// would pick an answer of the other question.
	func midWords(_ gk: String?) -> Bool {
		guard let gk, pending(current).contains(where: { $0.gk == gk }) else { return false }
		return !(free[gk] ?? "").isEmpty || !(field[gk] ?? "").isEmpty || day[gk] != nil
	}

	// The keys of the queue, as the page had them: 1 to 9 pick the visible answer that carries that number, Return the recommended one, Escape closes the queue.
	// A number never picks the answer that needs a day, and never the field or the free line: those need the words or the day first.
	@discardableResult func key(_ k: String) -> Bool {
		guard current != nil, !typing() else { return false }       // a key typed in a field is the field's own
		if k == "escape" { close(); return true }
		if holdBack { return false }                                // what is typed now was meant for the words of the question before
		guard let q0 = currentQuestion else { return false }
		let q = effective(q0)
		let list = rows(q).filter { $0.visible && $0.enabled && ($0.kind == .answer || $0.kind == .fallback) }
		let row: CtxRow?
		if k == "return" { row = list.first { $0.recommended } }
		else if let n = Int(k), (1...9).contains(n) { row = list.first { $0.n == n } }
		else { row = nil }
		guard let row, row.answer?.send["a"] as? String != "day" else { return false }
		press(q0, answer: row.id)
		return true
	}

	func tryAgain(_ q: CtxQuestion) {
		guard let f = refused[q.gk], !f.phrase.isEmpty else { return }
		handoffPhrase(f.phrase)
		refused[q.gk] = nil
		finish(q, "handed")
	}

	func undo() {
		guard let u = last?.undo else { return }
		last?.undo = nil                       // one press: the button goes with it, and the reply says how it went
		redraw()
		send(u)
	}

	func showLast() {
		guard let p = last?.show else { return }
		send(["verb": "note-open", "path": p])
	}

	// MARK: bounded edits in the background

	func pump(_ scope: String) {
		guard var c = chain[scope], c.on == nil, !c.list.isEmpty else { return }
		let job = c.list.removeFirst()
		c.on = job
		chain[scope] = c
		if job.together, let key = ctxRequestKey(job.req) { quiet += 1; quietKeys[key, default: 0] += 1 }
		send(job.req)
	}

	// MARK: a wall question

	func lookup(_ q0: CtxQuestion) {
		let q = effective(q0)
		guard q.kind == "wall", !checked.contains(q.gk), let scope = current else { return }
		checked.insert(q.gk)
		out(q, q.unlisted ? "Checking…" : "Checking the file…")
		var req: CtxJSON = ["verb": "walls-look", "place": scope]
		if !q.wallfile.isEmpty { req["path"] = q.wallfile }
		else {
			if let res = placed[scope] { looked(req, res); return }
			if checking.contains(scope) { return }
			checking.insert(scope)
		}
		send(req)
	}

	func wallQuestion(_ path: String) -> CtxQuestion? {
		guard current != nil else { return nil }
		return everyQuestion().map { effective($0) }.first { $0.kind == "wall" && $0.wallfile == path }
	}

	// The look named no file for this question. That alone never takes a wall finding out of the queue: only `gone` in the reply does (clear()).
	func nothing(_ q: CtxQuestion, _ res: CtxJSON?) {
		cant.insert(q.gk)
		if cache[q.gk]?.unlisted == true, res?["ok"] as? Bool == true, (res?["standing"] as? [String] ?? []).contains(q.key) {
			stands.insert(q.gk)
			out(q, "The check still finds this one, but Garrick cannot show its file here. Your assistant can go through it with you.")
			return
		}
		if cache[q.gk]?.unlisted == true { out(q, "Garrick could not check this finding again, so it stays here."); return }
		if res?["ok"] as? Bool == true { out(q, res?["say"] as? String ?? "The check finds nothing to take out in this file now."); return }
		failed(q, res?["say"] as? String ?? "The check could not run, so nothing can be taken out from here.")
	}

	func checkAgain(_ q: CtxQuestion) {
		guard let scope = current else { return }
		cant.remove(q.gk); stands.remove(q.gk)
		checked.remove(q.gk)
		placed[scope] = nil
		lookup(q)
		redraw()
	}

	// The one way a check takes a wall finding out of the queue (#900): the reply names its key in `gone`, which the action script fills only from a whole check that ran
	// to its end over the finding's own file and no longer finds it. A reply with no such list, a failed one, or one that still finds the key clears nothing.
	func clear(_ res: CtxJSON, found: Set<String>) {
		guard res["ok"] as? Bool == true, let keys = res["gone"] as? [String] else { return }
		let out = everyQuestion().filter { $0.unlisted && !$0.key.isEmpty && keys.contains($0.key) && !found.contains($0.key) && !gone.contains($0.gk) && !skip.contains($0.gk) && !busy.contains($0.gk) }
		guard !out.isEmpty else { return }
		for q in out { forgetLook(q.gk); gone.insert(q.gk); cleared.insert(q.gk); checked.insert(q.gk); cant.remove(q.gk); said[q.gk] = nil; tally["cleared", default: 0] += 1 }
		setLast(out.count == 1 ? "Checked again: the wall check no longer finds one finding, so it left the queue." : "Checked again: the wall check no longer finds \(out.count) findings, so they left the queue.")
	}

	func nameIt(_ q: CtxQuestion, _ f: CtxJSON) {
		wallFile[q.gk] = f["path"] as? String ?? ""
		lookId[q.gk] = f["id"] as? String ?? ""
		named[q.gk] = (f["sentence"] as? String ?? "", f["why"] as? String ?? "", f["details"] as? String ?? "")
		looked.insert(q.gk)
		cant.remove(q.gk); stands.remove(q.gk)           // a second look that names a finding shows both texts again
		out(q, "")
	}

	func looked(_ req: CtxJSON, _ res: CtxJSON?) {
		// the reply is filed under the place that asked, not the one that is open when it comes
		let scope = req["place"] as? String ?? current ?? ""
		if req["path"] == nil {
			checking.remove(scope)
			if scope != current {
				for s in scopes where s.scope == scope { for q in s.questions where lookId[q.gk] == nil { checked.remove(q.gk) } }
				return
			}
			placed[scope] = res ?? [:]
			var by: [String: CtxJSON] = [:]
			for f in (res?["ok"] as? Bool == true ? res?["findings"] as? [CtxJSON] : nil) ?? [] {
				let k = f["key"] as? String ?? ""
				if by[k] == nil || (f["rule"] as? String == "wording" && by[k]?["rule"] as? String != "wording") { by[k] = f }
			}
			clear(res ?? [:], found: Set(by.keys))
			for q0 in everyQuestion() where q0.kind == "wall" && !cleared.contains(q0.gk) && checked.contains(q0.gk) && effective(q0).wallfile.isEmpty && lookId[q0.gk] == nil {
				if let f = by[q0.key] { nameIt(q0, f) } else { nothing(q0, res) }
			}
			advance()
			return
		}
		guard let q = wallQuestion(req["path"] as? String ?? "") else { return }
		if res == nil || res?["ok"] as? Bool != true {
			if req["id"] == nil { nothing(q, res ?? ["say": "That could not be shown."]); redraw(); return }
			failed(q, res?["say"] as? String ?? "That could not be shown.") { [weak self] in
				self?.out(q, "Checking the file\u{2026}")
				self?.send(req)
			}
			return
		}
		guard let res else { return }
		if req["id"] == nil {
			let f = res["findings"] as? [CtxJSON] ?? []
			if f.isEmpty { nothing(q, res); return }
			nameIt(q, f.first { $0["rule"] as? String == "wording" } ?? f[0])
			redraw()
			return
		}
		guard let a = res["a"] as? CtxJSON, let b = res["b"] as? CtxJSON else { out(q, res["say"] as? String ?? "Nothing to show for this one.", bad: true); return }
		func block(_ t: CtxJSON) -> CtxText { CtxText(where_: t["where"] as? String ?? "", before: t["before"] as? String ?? "", run: t["run"] as? String ?? "", after: t["after"] as? String ?? "") }
		texts[q.gk] = [block(a), block(b)]
		seen[q.gk] = (req["id"] as? String ?? "", res["blob"] as? String ?? "")
		out(q, "")
		redraw()
	}

	func allowed(_ req: CtxJSON, _ res: CtxJSON?) {
		pend = nil
		guard let q = wallQuestion(req["path"] as? String ?? "") else { return }
		if res?["ok"] as? Bool == true { finish(q, "done"); return }
		failed(q, res?["say"] as? String ?? "That did not work.")
	}

	func failed(_ q: CtxQuestion, _ raw: String, again: (() -> Void)? = nil) {
		out(q, raw.isEmpty ? "That did not work." : raw, bad: true, again: again)
	}

	// MARK: the reply to a request

	func replied(_ q: CtxJSON, _ res: CtxJSON) {
		let verb = q["verb"] as? String ?? ""
		let answer = q["answer"] as? String ?? ""
		if smallReplied(q, res) || draftReplied(q, res) { return }
		if verb == "walls-look" { looked(q, res); return }
		if verb == "walls-allow" { allowed(q, res); return }
		if verb == "finding" && (answer == "undo-bounded" || answer.hasPrefix("unkeep")) {
			if last != nil {
				let ok = res["ok"] as? Bool == true && res["plain"] == nil
				let code = (res["plain"] as? CtxJSON)?["code"] as? String ?? ""
				let unsure = ["unknown", "lost", "unrecorded"].contains(code)
				last?.text = ok ? (["Undone: the page is as it was.", "Undone. Garrick asks again when the page is built.", "It was not left as it is."].contains(res["say"] as? String ?? "") ? res["say"] as? String ?? "Undone." : "Undone.") : (unsure ? "We cannot tell whether this was undone." : "The change was not undone.")
				last?.fail = !ok
				last?.undo = nil
				last?.at = Date()
			}
			redraw()
			return
		}
		var job: CtxJob?
		var jobScope = ""
		if verb == "finding" {
			for (k, c) in chain where job == nil {
				if let on = c.on, on.req["kind"] as? String == q["kind"] as? String, on.req["path"] as? String == q["path"] as? String, on.req["answer"] as? String == answer {
					job = on
					jobScope = k
				}
			}
		}
		if let job {
			chain[jobScope]?.on = nil
			busy.remove(job.key)
			let same = current == jobScope
			if job.together { togetherReplied(job, res, same: same) }
			else if same, let je = cache[job.key] {
				if res["ok"] as? Bool == true {
					gone.insert(job.key)
					tally["done", default: 0] += 1
					setLast(res["say"] as? String ?? "", undo: res["undo"] as? CtxJSON, show: q["path"] as? String)
				} else if res["unavailable"] as? Bool == true {
					handoffPhrase(job.phrase)
					finish(je, "handed")
				} else {
					refused[job.key] = CtxRefusal(say: res["say"] as? String ?? "That did not work.", id: job.id, cant: false, phrase: job.phrase, band: band(res))
					refusalShown(je)
				}
			}
			pump(jobScope)
			if same { advance() }
			return
		}
		let ask = verb.hasPrefix("question-")
		guard (verb == "finding" || ask), let scope = current else { return }
		let p = pend
		pend = nil
		let el = everyQuestion().first { x in
			if let p, !p.key.isEmpty { return x.gk == p.key }
			if ask { return x.wiki == q["wiki"] as? String && x.file == q["file"] as? String }
			return x.kind == q["kind"] as? String && x.path == q["path"] as? String
		}
		guard let el else { return }
		if res["ok"] as? Bool == true {
			if verb == "question-answer" || verb == "question-decide" {
				let was = taken[scope] ?? (0, scopeWork[scope] ?? "")
				taken[scope] = (was.n + 1, was.work)
			}
			if answer == "preview" {
				said[el.gk] = CtxSaid(text: res["say"] as? String ?? "", bad: false, detail: res["detail"] as? String ?? "")
				redraw()
			} else if answer == "later" || verb == "question-later" {
				finish(el, "later")
			} else if answer.hasPrefix("keep") {
				finish(el, "kept")
				if let u = res["undo"] as? CtxJSON { setLast(res["say"] as? String ?? "", undo: u) }
			} else {
				finish(el, "done")
			}
		} else {
			let say = res["say"] as? String ?? "That did not work."
			let cant = say.range(of: "^nothing (can move|is old enough)", options: [.regularExpression, .caseInsensitive]) != nil
			refused[el.gk] = CtxRefusal(say: say, id: p?.id ?? answer, cant: cant, band: cant ? say : band(res))
			refusalShown(el)
		}
	}

	func refusalShown(_ q: CtxQuestion) {
		guard let f = refused[q.gk] else { return }
		let line = f.band.isEmpty ? f.say : f.band
		out(q, line, bad: true, detail: line == f.say ? "" : f.say)
		skipShown.insert(q.gk)
	}

	// The reply to every request a question sent is read here; a request the model did not send is passed over.
	func state() -> CtxJSON {
		let q = currentQuestion.map { effective($0) }
		let list: [CtxJSON] = q.map { cq in rows(cq).map { r -> CtxJSON in
			["id": r.id, "n": r.n, "kind": "\(r.kind)", "visible": r.visible, "enabled": r.enabled, "recommended": r.recommended,
			 "label": r.answer?.label ?? r.fallback?.label ?? "", "does": r.answer?.does ?? r.fallback?.does ?? ""]
		} } ?? []
		return ["drafts": draftState(), "pane": whyNoList?.text ?? "", "button": whyNoList?.button ?? "", "coverage": coverage, "countShown": !checkCount.isEmpty && !scopes.isEmpty,
		        "readable": readable, "scopes": scopes.map { ["scope": $0.scope, "name": $0.name, "n": $0.questions.count, "cards": $0.cards, "minutes": $0.minutes] as CtxJSON },
		        "current": current ?? NSNull(), "question": q?.gk ?? NSNull(), "kind": q?.kind ?? NSNull(), "sentence": q?.sentence ?? NSNull(), "rows": list,
		        "tally": tally, "summary": summary(), "busy": busy.sorted(), "refused": refused.mapValues { $0.say }, "said": said.mapValues { $0.text },
		        "progress": [progress().at, progress().of], "picked": picked ?? "", "why": q?.why ?? "",
		        "group": q.flatMap { x in x.kind == "group" ? group(x.gk).map { ["kind": $0.0.kind, "members": $0.1.map { $0.gk }, "open": listOpen.contains(x.gk)] as CtxJSON } : nil } ?? NSNull(),
		        "left": pending(current).map { $0.gk }, "total": order.count, "taken": taken.mapValues { $0.n },
		        "skipShown": skipShown.sorted(), "last": last.map { ["text": $0.text, "undo": $0.undo != nil, "show": $0.show ?? "", "fail": $0.fail] as CtxJSON } ?? NSNull(),
		        "texts": q.flatMap { texts[$0.gk] }?.map { ["where": $0.where_, "before": $0.before, "run": $0.run, "after": $0.after] } ?? [],
		        "free": currentQuestion.map { free[$0.gk] ?? "" } ?? "", "sent": sent, "handedOver": handedOver, "held": held, "earlier": earlier.sorted(), "copied": copied]
	}
}

// Words with a run in bold: the words both files share, or the lead of an answer's explanation.
func ctxMarked(_ lead: String, _ run: String, _ rest: String) -> AttributedString {
	var out = AttributedString(lead)
	if !lead.isEmpty && run.isEmpty { out.inlinePresentationIntent = .stronglyEmphasized }
	var mid = AttributedString(run)
	mid.inlinePresentationIntent = .stronglyEmphasized
	out += mid
	out += AttributedString(rest)
	return out
}

// Zones first, by name, then the wikis, then the rest: the card's order of the places.
func ctxScopeOrder(_ scope: String) -> String {
	let k = scope.hasPrefix("Zones/") ? "0" : scope.hasPrefix("Wikis/") ? "1" : "2"
	return k + scope.lowercased()
}

func ctxTomorrow() -> Date { Calendar.current.date(byAdding: .day, value: 1, to: Date()) ?? Date() }

func ctxDay(_ d: Date) -> String {
	let f = DateFormatter()
	f.locale = Locale(identifier: "en_US_POSIX")
	f.dateFormat = "yyyy-MM-dd"
	return f.string(from: d)
}

// MARK: the view

struct CtxHeight: PreferenceKey {
	static var defaultValue: CGFloat = 0
	static func reduce(value: inout CGFloat, nextValue: () -> CGFloat) { value += nextValue() }        // the settle screen has two parts (AppContextDrafts.swift)
}

extension View {
	// This view's height counts in what the pane wants (NativeContext.measured).
	func ctxMeasured() -> some View { background(GeometryReader { g in Color.clear.preference(key: CtxHeight.self, value: g.size.height) }) }
}

struct ContextPaneView: View {
	@ObservedObject var m: ContextModel
	@FocusState private var onPane: Bool
	var body: some View {
		let _ = m.tick
		Group {
			if m.current == nil, let d = m.drafts.open {
				ContextSettleView(m: m, d: d)          // it scrolls its lines itself, under what stays in place
			} else {
				ScrollView {
					VStack(alignment: .leading, spacing: 10) { content }
						.padding(14)
						.frame(maxWidth: .infinity, alignment: .leading)
						.ctxMeasured()
				}
			}
		}
		.onPreferenceChange(CtxHeight.self) { h in m.height?(h) }
	}

	@ViewBuilder var content: some View {
		if m.current == nil {
			ContextPlaces(m: m)
		} else {
			// Keys, as the page's queue had them: the focus starts on the queue, so 1 to 9, Return and Escape reach it; a field that has the focus keeps its own keys.
			// One view, in a stack of its own: what follows is for the queue as a whole. On a bare ContextSession each of its lines had a focus and an onAppear of its own, so the
			// keyboard went with a line that left, and a line that came asked for it (K1).
			VStack(alignment: .leading, spacing: 10) { ContextSession(m: m) }
				.contentShape(Rectangle())
				.focusable().focusEffectDisabled().focused($onPane)
				.onKeyPress(.escape) { m.key("escape") ? .handled : .ignored }
				.onKeyPress(.return) { m.key("return") ? .handled : .ignored }
				.onKeyPress(characters: .decimalDigits, phases: .down) { p in m.key(p.characters) ? .handled : .ignored }
				// A queue opened again may find the focus still set from before: SwiftUI clears it a moment after it appears, so the keyboard is asked
				// for again on the next turn, or no number reaches the queue until a click.
				.onAppear { if m.shown() && !m.holdBack { onPane = true; DispatchQueue.main.async { if m.shown() && m.current != nil && !m.holdBack { onPane = true } } } }
				.simultaneousGesture(TapGesture().onEnded { m.chosen() })
				// The field, or the view that had the keyboard, goes with its question, a moment after the next one is up, and then nothing has it (K1). The queue asks again when it
				// loses the keyboard to nothing: not when a field, the day picker or another control took it.
				.onChange(of: onPane) { _, on in
					m.paneFocus = on
					if !on { DispatchQueue.main.async { if m.mayAsk() { onPane = true } } }
				}
				.onDisappear { m.paneFocus = false }
				.onChange(of: m.currentQuestion?.gk) { _, _ in
					if m.shown() && !m.holdBack { onPane = true }
					// The field goes with its question, and SwiftUI may move its focus to the queue around it, unasked: while the keys wait, the queue lets it go.
					if m.holdBack { DispatchQueue.main.async { if m.holdBack { m.letGo() } } }
				}
				.onChange(of: m.focusTick) { _, _ in if m.shown() { onPane = true } }
		}
	}
}

struct ContextPlaces: View {
	@ObservedObject var m: ContextModel
	var body: some View {
		let n = m.scopes.count
		// The card header, as the page's Context card had it: its title and the kept check's count beside it, only when there is a count.
		// A count with no list under it says that something is wrong and gives no way to act, so it is drawn with a list only (#969).
		if !m.checkCount.isEmpty && n > 0 {
			HStack(alignment: .firstTextBaseline, spacing: 8) {
				Text(verbatim: "Context").font(.headline)
				Text(verbatim: m.checkCount).font(.callout).foregroundColor(.secondary).accessibilityIdentifier("ctx-check-count")
			}
			.frame(maxWidth: .infinity, alignment: .leading)
		}
		// The closing request that no assistant took: its words stay here, and the clipboard is replaced only when the button is pressed.
		ForEach(m.held, id: \.self) { phrase in
			VStack(alignment: .leading, spacing: 6) {
				Text(verbatim: m.earlier.contains(phrase) ? "Kept from an earlier run. No assistant took it. Paste this to yours:" : "No assistant is switched on, so nothing was sent. Paste this to yours:")
.font(.callout).foregroundColor(.secondary).accessibilityIdentifier("ctx-held-line")
				Text(verbatim: phrase).font(.callout).textSelection(.enabled).accessibilityIdentifier("ctx-held")
				HStack(spacing: 8) {
					Button("Copy it") { m.copyHeldPhrase(phrase) }.buttonStyle(.borderedProminent).controlSize(.small).accessibilityIdentifier("ctx-held-copy")
					Button("Dismiss") { m.dismissHeld(phrase) }.controlSize(.small).accessibilityIdentifier("ctx-held-dismiss")
				}
			}
			.padding(.vertical, 4)
			Divider()
		}
		ContextDraftsView(m: m)
		// No list: why, and what to do about it (#969). With a list that does not cover the whole workspace, the questions come first and this stands after them.
		let listed = m.loaded && m.readable && n > 0
		if !listed { ContextWhyView(m: m) }
		if m.loaded && m.readable && n > 0 {
			Text(verbatim: "\(n) place\(n == 1 ? " needs" : "s need") you.").font(.callout).foregroundColor(.secondary).accessibilityIdentifier("ctx-places")
		}
		ForEach(m.scopes) { s in
			HStack(spacing: 12) {
				HStack(spacing: 0) {
					Text(verbatim: s.name).fontWeight(.semibold)
					Text(verbatim: ": \(s.questions.count) question\(s.questions.count == 1 ? "" : "s")\(s.groups.isEmpty ? "" : " on \(s.cards) card\(s.cards == 1 ? "" : "s")") \u{00B7} about \(s.minutes) minute\(s.minutes == 1 ? "" : "s")")
				}
				.font(.callout)
				Spacer()
				Button("Go through them") { m.open(s.scope) }.buttonStyle(.borderedProminent).controlSize(.small)
					.accessibilityIdentifier("ctx-open-" + s.scope)
			}
			.padding(.vertical, 4)
			Divider()
		}
		if listed { ContextWhyView(m: m) }
		ContextChangedView(m: m)
		ContextLowerView(m: m)          // the card's lower part, under the places (P7c)
	}
}

// The one sentence and its one button (#969). A fault and a look that failed carry the warning mark; while Garrick looks, the button is off and
// an indicator turns.
struct ContextWhyView: View {
	@ObservedObject var m: ContextModel
	var body: some View {
		if let why = m.whyNoList {
			let looking = m.loaded && m.look == "running"
			HStack(spacing: 6) {
				if looking { ProgressView().controlSize(.small).accessibilityIdentifier("ctx-why-progress") }
				if why.button == "Look again" && m.look == "failed" && m.coverage != "whole" || m.loaded && why.button == "Try again" {
					Image(systemName: "exclamationmark.triangle.fill").foregroundColor(StInk.warning).accessibilityLabel("Warning").accessibilityIdentifier("ctx-why-mark")
				}
				Text(verbatim: why.text).font(.callout).foregroundColor(PageMeasure.soft).fixedSize(horizontal: false, vertical: true)
					.accessibilityIdentifier(m.loaded ? "ctx-why" : "ctx-not-read")
			}
			Button(why.button) { m.whyPressed() }.controlSize(.small).disabled(looking).accessibilityIdentifier("ctx-why-button")
		}
	}
}

struct ContextSession: View {
	@ObservedObject var m: ContextModel
	var body: some View {
		let q = m.currentQuestion.map { m.effective($0) }
		let name = m.scopeName[m.current ?? ""] ?? m.current ?? ""
		HStack {
			Text(verbatim: name).font(.caption).foregroundColor(.secondary)
			if let q {
				let (k, total) = m.progress()
				ProgressView(value: Double(k), total: Double(total)).frame(maxWidth: .infinity)
				Text(verbatim: "\(k) of \(total)").font(.caption).foregroundColor(.secondary).accessibilityIdentifier("ctx-progress")
				Color.clear.frame(width: 0, height: 0).id(q.gk)
			} else { Spacer() }
			Button("Close") { m.close() }.controlSize(.small).accessibilityIdentifier("ctx-close")
		}
		if let l = m.last, l.scope == (m.current ?? "") {
			HStack(spacing: 8) {
				Text(verbatim: l.text).font(.callout).foregroundColor(l.fail ? .red : .primary)
				if l.undo != nil { Button("Undo") { m.undo() }.controlSize(.small).accessibilityIdentifier("ctx-undo") }
				if l.show != nil { Button("Show me") { m.showLast() }.controlSize(.small).accessibilityIdentifier("ctx-show") }
			}
			.accessibilityIdentifier("ctx-last")
		}
		if let q { ContextQuestionView(m: m, q: q) } else { ContextDone(m: m, name: name) }
		ContextChangedView(m: m, scope: m.current ?? "-")
	}
}

struct ContextDone: View {
	@ObservedObject var m: ContextModel
	var name: String
	var body: some View {
		VStack(spacing: 6) {
			Text(verbatim: "\(name) is done.").font(.title3.weight(.semibold)).accessibilityIdentifier("ctx-done")
			Text(verbatim: m.summary()).font(.callout).foregroundColor(.secondary).accessibilityIdentifier("ctx-summary")
			HStack {
				if let next = m.nextScope() { Button("Go on to \(next.name)") { m.goOn(next.scope) }.buttonStyle(.borderedProminent).accessibilityIdentifier("ctx-next") }
				Button("Back to the overview") { m.close() }.accessibilityIdentifier("ctx-back")
			}
			.padding(.top, 6)
		}
		.frame(maxWidth: .infinity)
		.padding(.vertical, 14)
	}
}

struct ContextQuestionView: View {
	@ObservedObject var m: ContextModel
	var q: CtxQuestion
	// What the last look or request said of this question.
	@ViewBuilder private var said: some View {
		if let s = m.said[q.gk] {
			HStack(spacing: 8) {
				Text(verbatim: s.text).font(.callout).foregroundColor(s.bad ? .red : .secondary).fixedSize(horizontal: false, vertical: true)
				if let again = s.again { Button("Try again") { again() }.controlSize(.small) }
			}
			.accessibilityIdentifier("ctx-said")
			if !s.detail.isEmpty { Text(verbatim: s.detail).font(.caption.monospaced()).textSelection(.enabled) }
		}
	}

	var body: some View {
		VStack(alignment: .leading, spacing: 6) {
			Text(verbatim: q.tag.uppercased()).font(.caption.weight(.semibold)).foregroundColor(q.isPrivate ? .red : .secondary).accessibilityIdentifier("ctx-tag")
			Text(verbatim: q.sentence).fontWeight(.semibold).fixedSize(horizontal: false, vertical: true).accessibilityIdentifier("ctx-sentence")
			if !q.why.isEmpty { Text(verbatim: q.why).font(.callout).foregroundColor(.secondary).fixedSize(horizontal: false, vertical: true) }
			if m.saidFirst(q) { said }
			if m.holdBack {
				HStack(spacing: 8) {
					Text("You were typing. To turn on the number keys and Return, press “Use the keys”.").font(.callout).foregroundColor(.secondary)
						.fixedSize(horizontal: false, vertical: true)
					Button("Use the keys") { m.chosen() }.controlSize(.small)          // a click anywhere on the question does the same
				}
				.accessibilityIdentifier("ctx-heldback")
			}
			VStack(spacing: 7) {
				ForEach(m.rows(q)) { r in
					if r.visible || r.kind == .free { ContextRowView(m: m, q: q, r: r) }
				}
			}
			if q.kind == "group" { ContextGroupList(m: m, gk: q.gk) }
			else if m.picked == q.gk { Button("Back to the list") { m.unpick() }.controlSize(.small).accessibilityIdentifier("ctx-back-to-list") }
			if let texts = m.texts[q.gk], !texts.isEmpty {
				VStack(alignment: .leading, spacing: 8) {
					ForEach(Array(texts.enumerated()), id: \.offset) { _, t in
						VStack(alignment: .leading, spacing: 3) {
							Text(verbatim: t.where_).font(.caption).foregroundColor(.secondary)
							Text(ctxMarked(t.before, t.run, t.after)).font(.caption)
						}
						.padding(8).frame(maxWidth: .infinity, alignment: .leading)
						.background(RoundedRectangle(cornerRadius: 8).fill(Color(nsColor: .controlBackgroundColor)))
						.overlay(RoundedRectangle(cornerRadius: 8).stroke(Color.secondary.opacity(0.25)))
					}
				}
				.accessibilityIdentifier("ctx-texts")
			}
			if !m.saidFirst(q) { said }
			if let f = m.refused[q.gk], !f.phrase.isEmpty {
				Button("Try with my assistant") { m.tryAgain(q) }.controlSize(.small).accessibilityIdentifier("ctx-try")
			}
			if m.skipShown.contains(q.gk) {
				Button("Skip for now") { m.skipIt(q) }.controlSize(.small).accessibilityIdentifier("ctx-skip")
			}
			if !q.details.isEmpty || q.kind != "group" {
				DisclosureGroup(q.detailsLabel) {
					Text(verbatim: q.details).font(.caption.monospaced()).textSelection(.enabled).frame(maxWidth: .infinity, alignment: .leading)
				}
				.font(.caption).foregroundColor(.secondary)
			}
		}
		.id(q.gk)
	}
}

// Do not suggest a handoff when the refused choice offers none.
func ctxTried(_ refusal: String?) -> String {
	refusal?.isEmpty == false ? "This answer did not work. Choose another answer or try with your assistant." : "This answer did not work. Choose another answer."
}

// A choice's own look, also when it is off: the plain style dims the whole label then, and with it the line that says why (words() dims the rest).
struct CtxChoiceStyle: ButtonStyle {
	func makeBody(configuration: Configuration) -> some View { configuration.label.opacity(configuration.isPressed ? 0.75 : 1) }
}

struct ContextRowView: View {
	@ObservedObject var m: ContextModel
	var q: CtxQuestion
	var r: CtxRow

	var badge: some View {
		Text(verbatim: "\(r.n)").font(.caption.weight(.semibold))
			.frame(width: 22, height: 22)
			.background(RoundedRectangle(cornerRadius: 6).fill(r.recommended ? Color.accentColor : Color.secondary.opacity(0.18)))
			.foregroundColor(r.recommended ? .white : .secondary)
	}

	// A choice that is off is faint, and the line that says why it is off is not: that line is there to be read.
	func words(_ label: String, _ does: String, on: Bool = true) -> some View {
		VStack(alignment: .leading, spacing: 2) {
			Text(verbatim: label).opacity(on ? 1 : 0.55)
			Text(ctxMarked(r.recommended ? "Recommended. " : "", "", does)).font(.caption).foregroundColor(.secondary)
		}
		.frame(maxWidth: .infinity, alignment: .leading)
		.multilineTextAlignment(.leading)
	}

	var body: some View {
		switch r.kind {
		case .answer:
			let a = r.answer!
			if a.send["a"] as? String == "day" {
				HStack(alignment: .top, spacing: 10) {
					badge
					VStack(alignment: .leading, spacing: 6) {
						words(a.label, a.does)
						HStack {
							DatePicker("Come back on", selection: Binding(get: { m.day[q.gk] ?? ctxTomorrow() }, set: { m.day[q.gk] = $0; m.redraw() }), displayedComponents: .date).labelsHidden()
							Button("Put off") { m.press(q, answer: a.id) }.controlSize(.small).accessibilityIdentifier("ctx-answer-" + a.id)
						}
					}
				}
				.padding(10).modifier(CtxOption(on: r.recommended))
			} else {
				Button(action: { m.press(q, answer: a.id) }) {
					HStack(alignment: .top, spacing: 10) { badge.opacity(r.enabled ? 1 : 0.55); words(a.label, r.enabled ? a.does : ctxTried(m.refused[q.gk]?.phrase), on: r.enabled) }
						.padding(10).modifier(CtxOption(on: r.recommended)).contentShape(Rectangle())
				}
				.buttonStyle(CtxChoiceStyle()).disabled(!r.enabled)
				.accessibilityIdentifier("ctx-answer-" + a.id)
			}
		case .fallback:
			let f = r.fallback!
			Button(action: { m.press(q, answer: f.id) }) {
				HStack(alignment: .top, spacing: 10) { badge; words(f.label, f.does) }
					.padding(10).modifier(CtxOption(on: true)).contentShape(Rectangle())
			}
			.buttonStyle(.plain).accessibilityIdentifier("ctx-answer-" + f.id)
		case .field:
			HStack(spacing: 10) {
				badge
				TextField(q.field?.placeholder ?? "", text: Binding(get: { m.field[q.gk] ?? "" }, set: { m.field[q.gk] = $0 }))
					.textFieldStyle(.plain).onSubmit { m.answerWords(q) }.accessibilityIdentifier("ctx-field")
			}
			.padding(10).modifier(CtxOption(on: false))
		case .free:
			HStack(spacing: 10) {
				badge
				TextField(q.freePlaceholder, text: Binding(get: { m.free[q.gk] ?? "" }, set: { m.free[q.gk] = $0 }))
					.textFieldStyle(.plain).onSubmit { m.answerFree(q) }.accessibilityIdentifier("ctx-free")
			}
			.padding(10).modifier(CtxOption(on: false))
		}
	}
}

struct CtxOption: ViewModifier {
	var on: Bool
	func body(content: Content) -> some View {
		content
			.background(RoundedRectangle(cornerRadius: 10).fill(on ? Color.accentColor.opacity(0.08) : Color(nsColor: .controlBackgroundColor)))
			.overlay(RoundedRectangle(cornerRadius: 10).stroke(on ? Color.accentColor : Color.secondary.opacity(0.25)))
	}
}

// MARK: in the window

let heldPrefix = "work in the answers in "     // all that is ever held: the closing request, which names a zone or a wiki and nothing a finding says
let kContextOverSeen = "context.overSeen"          // when the wall overrides' line was last seen, one for each workspace (0.97.0, P7c)
let kContextHeld = "context.held"          // the words held for an assistant that was not switched on, as the app's settings keep them

final class NativeContext {
	weak var app: StatusApp?
	let model = ContextModel()
	var pane: NSHostingView<ContextPaneView>!
	var heightConstraint: NSLayoutConstraint!
	var enabled = false             // the app draws the queue: a readable document, the page's Context tab, the tab row
	var forcedOff = false           // the drive's switch: an app that does not draw the queue, as a test has it
	var heldToasts = 0              // how often the note "Nothing was sent" was said for held words
	
	var driveRealCheck = false      // the drive's switch: *Check these now* asks the running helper, as it does with no drive
	var driveNoAssistant = false    // the drive's switch: an app with no assistant switched on, as a case has it
	var frozen = false              // the drive's switch: a document of the helper's is passed over, so a case's own document stays
	var onTab = false
	var keyWatch: NSObjectProtocol?
	var content: CGFloat = 0
	// How long the first read of the list has before the pane says that it is not read: the Todo list is drawn by then, and the list of the same
	// helper takes a few seconds more on a large workspace. Ten seconds is more than twice what the app gives a helper to come back (liveTodoGrace).
	var notReadWait: TimeInterval = 10
	var notReadTimer: DispatchWorkItem?

	init(app: StatusApp) {
		self.app = app
		pane = NSHostingView(rootView: ContextPaneView(m: model))
		pane.isHidden = true
		pane.setAccessibilityIdentifier("app-context")
		model.height = { [weak self] h in self?.measured(h) }
		model.send = { [weak self] request in self?.send(request) }
		model.handoffPhrase = { [weak self] phrase in self?.handoff(phrase) }
		model.handoffWork = { [weak self] phrase in self?.handoffWork(phrase) }
		model.copyHeld = { [weak self] phrase in self?.copyHeld(phrase) }
		model.reread = { [weak self] in
			guard let self else { return }
			if driving && !CommandLine.arguments.contains("--worklive") { self.model.sent.append(["reread": "context"]); return }
			self.app?.liveSend(["type": "reread", "documents": ["context"]])
		}
		model.boundedOK = { askReady() }
		model.checkNow = { [weak self] in
			guard let self else { return false }
			if driving && !self.driveRealCheck && !CommandLine.arguments.contains("--worklive") { self.model.sent.append(["duties": "check"]); return true }
			return self.app?.liveCheckNow() ?? false
		}
		// A hidden pane takes no key (Settings can sit over an open queue); a text field and the day picker of Later keep the keys typed in them.
		model.typing = { [weak self] in
			guard let self, !self.pane.isHidden else { return true }
			let r = self.pane.window?.firstResponder
			return r is NSTextView || r is NSDatePicker
		}
		// The window becomes the key window and nothing in it has the keyboard: the open queue takes it. A field, the day picker or a control that has it keeps it.
		keyWatch = NotificationCenter.default.addObserver(forName: NSWindow.didBecomeKeyNotification, object: nil, queue: .main) { [weak self] note in
			guard let self, let w = self.pane.window, note.object as? NSWindow === w, w.firstResponder === w else { return }
			self.userBack()
		}
		model.letGo = { [weak self] in
			guard let self, let w = self.pane.window, let v = w.firstResponder as? NSView, v.isDescendant(of: self.pane), !(v is NSTextView), !(v is NSDatePicker) else { return }
			w.makeFirstResponder(nil)
		}
		model.nowhere = { [weak self] in
			guard let self, !self.pane.isHidden, let w = self.pane.window else { return false }
			return w.firstResponder === w || w.firstResponder === self.pane
		}
		model.shown = { [weak self] in !(self?.pane.isHidden ?? true) }
		model.closed = { [weak self] in self?.refresh() }
		// The words no assistant took are the app's own setting (no new place in the workspace); a start reads them back and the Context tab shows them.
		// One key for each workspace, as every other value the app keeps: a second workspace never shows the first one's words.
		model.held = (defaults.stringArray(forKey: kContextHeld + "." + liveScope) ?? []).filter { $0.hasPrefix(heldPrefix) }
		model.earlier = Set(model.held)
		model.heldChanged = { words in if words.isEmpty { defaults.removeObject(forKey: kContextHeld + "." + liveScope) } else { defaults.set(words, forKey: kContextHeld + "." + liveScope) } }
		model.band = { [weak self] r in self?.app?.bandLine(r).sentence ?? "" }
		model.overSeen = (defaults.object(forKey: kContextOverSeen + "." + liveScope) as? Double).map { Date(timeIntervalSince1970: $0) }
		model.overSeenChanged = { at in defaults.set(at.timeIntervalSince1970, forKey: kContextOverSeen + "." + liveScope) }
	}

	// A request leaves through the one owner of what is in flight (AppActions.swift), as every request of a native tab does.
	func send(_ request: [String: Any]) {
		if driving { model.sent.append(request) }
		workActions.app = app
		workActions.act(request, say: "", lines: nil)
	}

	// The assistant the page's `GarrickAssistant()` names: the default way where it is on and installed, else the first that is; none, and the request is copied.
	func assistant() -> String? {
		guard let app else { return nil }
		let l = app.readLaunch()
		let ways = l.launchers.filter { ["claude", "codex", "cmux"].contains($0) }
		return ways.contains(l.def) ? l.def : ways.first
	}

	func handoff(_ phrase: String) {
	guard let app else { return }
	if model.held.contains(phrase) { model.held.removeAll { $0 == phrase }; model.heldChanged?(model.held) }    // handed to an assistant: no longer waiting
		if driving { model.handedOver.append(phrase); return }                    // --drive opens nothing and copies nothing; the case reads what was handed over
		if let way = assistant() {
			app.launch(way, workspace.path, phrase: phrase)
		} else {
			app.copyText(phrase)
			app.toast("Copied \u{201C}\(phrase)\u{201D}. Paste it to your assistant.", alsoNotify: false)
		}
	}

	// What closing the queue sends. With no assistant switched on, it is no request to copy: the words stay on the pane with a button, and the clipboard is left alone
	// until the button is pressed. --drive with `noAssistant` is an app with none, as a case has it; it opens nothing.
	func handoffWork(_ phrase: String) {
		if driving && !driveNoAssistant { model.handedOver.append(phrase); return }
		if !driveNoAssistant, assistant() != nil { handoff(phrase); return }
		model.hold(phrase)
		// The pane is not what the user is looking at: say where the words wait. Nothing is copied.
		if !onTab || pane.isHidden { heldToasts += 1; app?.toast("Nothing was sent. The words for your assistant wait on the Context tab.", alsoNotify: false) }
	}

	func copyHeld(_ phrase: String) {
		guard let app else { return }
		if driving { model.copied.append(phrase); return }                         // --drive copies nothing; the case reads what the button copied
		app.copyText(phrase)
		app.toast("Copied \u{201C}\(phrase)\u{201D}. Paste it to your assistant.", alsoNotify: false)
	}

	func measured(_ h: CGFloat) {
		content = h
		guard heightConstraint != nil else { return }
		let want = pane.isHidden ? 0 : h
		if heightConstraint.constant != want { heightConstraint.constant = want }
	}

	// The helper's `context` document.
	func document(_ doc: [String: Any]) {
		if frozen { return }
		feed(doc)
	}

	func feed(_ doc: [String: Any]) {
	model.apply(doc)
		// Words kept from an earlier run are said to be that, until a readable document shows an answer waiting for that place (then they are current).
		if model.readable, !model.earlier.isEmpty { model.earlier.subtract(model.scopes.map { $0.work }) }
	refresh()
	}

	func gone() {
	if frozen { return }
	let before = model.held, told = heldToasts
	model.checkState = ""
	model.withdraw()
	notReadTimer?.cancel(); notReadTimer = nil; model.overdue = false
	// Words held just now: the pane may be hidden at once (the helper's going hides it), so the note is said whatever the pane shows.
	if model.held != before, told == heldToasts { app?.toast("Nothing was sent. The words for your assistant wait on the Context tab.", alsoNotify: false) }
	refresh()
	}

	// Whether the app draws the queue now: a readable document that holds a question, the page's Context tab, the tab row that the app draws.
	func refresh() {
		guard let todo = app?.nativeTodo else { return }
		// A place that is open keeps the pane drawn while the document no longer lists it: the last answer's "done" stays until the queue is closed.
		// The queue is closed on the old condition (a readable document, a place open); held words only keep the pane drawn.
		let readableQueue = todo.enabled && !forcedOff && model.readable && (!model.scopes.isEmpty || model.current != nil) && todo.tabs.items.contains { $0.t == "questions" }
		if !readableQueue && model.current != nil { model.close() }
		// Worked out after the close: closing a queue with no assistant switched on holds its words, and they keep the pane drawn (a queue that gave way shows them).
		// Since 0.97.0 (P7c) the pane draws the card's lower part too, so it is drawn for any document read, a queue or none: the page keeps nothing of the tab.
		if !todo.enabled || forcedOff || model.loaded {
			notReadTimer?.cancel(); notReadTimer = nil; model.overdue = false
		} else if notReadTimer == nil && !model.overdue {
			let work = DispatchWorkItem { [weak self] in
				guard let self else { return }
				self.notReadTimer = nil
				self.model.overdue = true
				self.model.redraw()
				self.refresh()
			}
			notReadTimer = work
			DispatchQueue.main.asyncAfter(deadline: .now() + notReadWait, execute: work)
		}
		let has = todo.enabled && !forcedOff && (model.loaded || model.overdue || !model.held.isEmpty) && todo.tabs.items.contains { $0.t == "questions" }
		enabled = has
		show(todo.tabs.selected)
	}

	func show(_ name: String) {
		let on = enabled && name == "questions"
		onTab = on
		// The queue cannot be closed from a tab that is not shown: what it took is worked in now, and the next opening starts at the places.
		if !on && model.current != nil && !model.taken.isEmpty { model.close() }
		pane.isHidden = !on
		heightConstraint?.constant = on ? content : 0
	}

	// The user's own return to the pane (Settings closed, the tab chosen): the queue takes the keyboard back. A page that loads again under Settings is no return.
	// It is no choice of the question either: keys that wait for one (holdBack) still wait, though Escape closes the queue again.
	func userBack() {
		guard !pane.isHidden, model.current != nil else { return }
		model.asked = 0
		model.focusTick += 1
		model.redraw()
	}

	// A press on a link the page draws that names a place (the wall overrides' line): the queue of that place opens in the pane.
	func openFromPage(_ m: [String: Any]) {
		guard enabled, let scope = m["open"] as? String else { return }
		app?.nativeTodo?.choose("questions")
		model.open(scope)
	}

	func state() -> [String: Any] {
		var s = model.state()
		s["lower"] = model.lowerState()
		s["enabled"] = enabled
		s["paneShown"] = !pane.isHidden
		s["paneFocus"] = model.paneFocus
		s["heldBack"] = model.holdBack
		s["typing"] = pane.window?.firstResponder is NSTextView
		s["height"] = Int(content)
		return s
	}
}

