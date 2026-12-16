// What is in flight, for the whole app (0.89.0): one owner, so every window and every load of the page sees the same
// thing. It keeps the actions that run in a zone with their operation ids, the busy zones, the queue of ticks and its
// batch, the time after which a request with no reply is given up, and the poll of the record of what runs
// (page_action.py's "operations"). After each change it sends the page the whole state as one snapshot with a
// generation number (window.GarrickWorkSet); the page draws from the latest snapshot and asks the app to act, and
// keeps nothing of its own.
//
// A page says it reads the snapshot with `hello`. Until one has, nothing here starts: an older page's own messages go
// through act() and acted() as they always did. Part of Garrick.app: make-app.sh compiles every file named in
// sources.txt, with Garrick.swift as main.swift.

import AppKit
import Foundation
import WebKit

typealias WorkJSON = [String: Any]

final class AppActions {
	weak var app: StatusApp?
	// A page has said it reads the snapshot. Off again whenever a page loads, until that page says so.
	var active = false
	// The app's own Todo tab draws from this owner and acts through it (0.89.0, AppTodo.swift): the owner then runs whether a page has said
	// hello or not, with the page's default numbers, and each change is also handed to `onChange`. A page that loads does not stop it.
	var native = false
	var onChange: (() -> Void)?
	// The Context tab's queue (AppContext.swift) reads the reply to every request it sent; every other reply it passes over.
	var onReply: ((WorkJSON, WorkJSON) -> Void)?
	var live: Bool { active || native }
	// Test switch, for --drive only: the page is not told this app owns what is in flight, as an older app does not.
	var withheld = false

	// The page's own numbers (status.py's ACTION_*), as its `hello` gives them.
	var toastSeconds = 4.0, whySeconds = 10.0, lostSeconds = 960.0, pollSeconds = 3.0, unknownSeconds = 60.0, batchSeconds = 2.0
	var zoned: [String] = AppActions.zoneVerbs, ticks = ["todo-done", "todo-undo"]
	// The verbs that hold their zone while they run: status.py's ZONE_VERBS, which the page's hello named until 0.97.0. With no page
	// (P7b) no hello comes, and without this list a Fix, an answer or Commit them went out with no operation id and no busy zone.
	static let zoneVerbs = ["todo-done", "todo-undo", "todo-date", "todo-add", "park", "wake", "new-project", "new-project-party", "new-thread", "rename", "move",
	                        "layout", "delete", "undo", "answer", "later", "continue", "fix", "suggestion", "start", "stop-using", "bring-back", "files"]
	let sentFor = 180.0
	// What the app holds for a page is capped: 500 ticks waiting, 200 entries, 100 zoned verbs, 10 tick verbs. A request past
	// a cap is refused with a word, as a busy zone is, and never dropped in silence.
	let maxQueue = 500, maxEntries = 200, maxZonedVerbs = 100, maxTickVerbs = 10
	var publishScheduled = false

	var entries: [WorkJSON] = []         // q, op, say, t0 (ms), lines, why, shown, phase, out, done, fade
	var queue: [WorkJSON] = []           // id, q (verb, zone, file, key), t (ms), w (the line's words)
	var sent: [String: WorkJSON] = [:]   // the ticks sent, by zone, note and key: v, t, d
	var seen: [String] = []              // the operations whose end has been shown
	var acks: [String] = []              // the operation ids the page minted, as the app took them
	var backs: [WorkJSON] = []           // a refused batch's boxes, to put back: n, z, keys, d
	var generation = 0, toastCount = 0, toastText = "", backCount = 0, queueCount = 0
	var durable: Bool? = nil, said = false, asked = 0.0
	var verbs: [String] = [], lostSentence = ""
	var hovered = ""
	var timer: Timer?

	var now: Double { (Date().timeIntervalSince1970 * 1000).rounded() }

	// MARK: what the page tells the app

	func message(_ m: WorkJSON) {
		if let hello = m["hello"] as? WorkJSON { return self.hello(hello) }
		guard active else { return }
		if let act = m["act"] as? WorkJSON { self.act(act, say: m["say"] as? String ?? "Working…", lines: m["lines"] as? [String]); return }
		if let tick = m["tick"] as? WorkJSON { return self.tick(tick, words: m["w"] as? String ?? "") }
		if let op = m["drop"] as? String {
			// A card that has ended is the page's to dismiss; an entry that runs is the app's, and holds its zone.
			entries.removeAll { ($0["op"] as? String) == op && $0["out"] != nil }
			return publish()
		}
		if m["hover"] != nil || m["left"] != nil {
			hovered = m["hover"] as? String ?? ""
			if let left = m["left"] as? String, let i = entries.firstIndex(where: { ($0["op"] as? String) == left }),
			   (entries[i]["fade"] as? Double ?? 0) > 0 {
				entries[i]["fade"] = now + toastSeconds * 1000
			}
			ensureTimer()
		}
	}

	func hello(_ h: WorkJSON) {
		// The page's numbers are taken only when finite, and kept in a range: toast 0.5 to 60 seconds, why 1 to 3600, lost 5 to 86400,
		// poll 1 to 300, unknown 5 to 3600, batch 0.5 to 60. A number outside it is brought to the nearest end; one that is not a
		// finite number leaves the value as it was.
		func number(_ key: String, _ fallback: Double, _ low: Double, _ high: Double) -> Double {
			guard let n = (h[key] as? NSNumber)?.doubleValue, n.isFinite else { return fallback }
			return min(max(n, low), high)
		}
		toastSeconds = number("toast", toastSeconds, 0.5, 60); whySeconds = number("why", whySeconds, 1, 3600)
		lostSeconds = number("lost", lostSeconds, 5, 86400); pollSeconds = number("poll", pollSeconds, 1, 300)
		unknownSeconds = number("unknown", unknownSeconds, 5, 3600); batchSeconds = number("batch", batchSeconds, 0.5, 60)
		// At most 100 zoned verbs and 10 tick verbs are taken, each of 1 to 40 characters: the page names a few.
		func names(_ key: String, _ most: Int, _ fallback: [String]) -> [String] {
			guard let given = h[key] as? [String] else { return fallback }
			return Array(given.filter { !$0.isEmpty && $0.count <= 40 }.prefix(most))
		}
		zoned = names("zoned", maxZonedVerbs, zoned)
		ticks = names("ticks", maxTickVerbs, ticks)
		if native { addNativeVerbs() }     // the tab's own verbs stay, whatever the page names
		active = true
		durable = nil                      // a page that loads asks the record again
		hovered = ""
		publish()
		poll(first: true)
		ensureTimer()
	}

	// The app's Todo tab is drawn: this owner runs for it, with the verbs the page names and the page's numbers as they are.
	func startNative(zoned names: [String], ticks tickVerbs: [String]) {
		native = true
		nativeZoned = names
		nativeTicks = tickVerbs
		addNativeVerbs()
		if durable == nil { poll(first: true) }
		publish()
		ensureTimer()
	}

	// The tab's verbs are added to the ones the page named, never put in their place: the page's own verbs keep holding their zone.
	var nativeZoned: [String] = [], nativeTicks: [String] = []
	func addNativeVerbs() {
		zoned = Array((zoned + nativeZoned.filter { !zoned.contains($0) }).prefix(maxZonedVerbs))
		ticks = Array((ticks + nativeTicks.filter { !ticks.contains($0) }).prefix(maxTickVerbs))
	}

	// A page is loading: it has not said yet that it reads the snapshot.
	// A read still out belongs to the page before: the count starts again with the new page.
	func pageLoading() { active = false; readsOutstanding = 0; if !native { timer?.invalidate(); timer = nil } }

	// MARK: actions

	func isZoned(_ q: WorkJSON) -> Bool { zoned.contains(q["verb"] as? String ?? "") && q["zone"] is String }

	func running(_ zone: String) -> WorkJSON? {
		entries.first { $0["out"] == nil && ($0["q"] as? WorkJSON)?["zone"] as? String == zone }
	}

	func isOperationId(_ op: String) -> Bool {
		op.utf8.count == 16 && op.utf8.allSatisfy { ($0 >= 48 && $0 <= 57) || ($0 >= 97 && $0 <= 102) }
	}

	func mint() -> String { (0..<16).map { _ in String(format: "%x", Int.random(in: 0..<16)) }.joined() }

	// True when the request was sent or is held to be: a request this owner turned away (its zone busy, too many running) is false, and no reply will come for it.
	@discardableResult
	func act(_ given: WorkJSON, say: String, lines: [String]?) -> Bool {
		guard isZoned(given), let zone = given["zone"] as? String else { send(given); return true }
		if let busy = running(zone) {
			// The page checks this first; two clicks inside one round trip meet here.
			note("\(zone) is still busy: \(busy["say"] as? String ?? "")")
			publish()
			return false
		}
		if entries.count >= maxEntries {
			note("Too many actions are running. Wait for some to finish, then try again.")
			publish()
			return false
		}
		var q = given
		// The page proposes an id; the app takes it only when it is 16 lowercase hex characters and neither held nor shown before.
		var op = q["op"] as? String ?? ""
		if !isOperationId(op) || entries.contains(where: { ($0["op"] as? String) == op }) || seen.contains(op) {
			op = mint()
			q["op"] = op
		}
		acks = Array((acks + [op]).suffix(40))
		var entry: WorkJSON = ["q": q, "op": op, "say": say, "t0": now]
		if let lines { entry["lines"] = lines }
		entries.append(entry)
		publish()
		ensureTimer()
		send(q)
		return true
	}

	// The one place a request leaves for page_action.py.
	func send(_ q: WorkJSON) {
		// --drive: what the page used to send is logged, and sent for real only for a case that asked (--worklive).
		if driving { app?.bridgeLog.append(["act": q]) }
		if driving && !CommandLine.arguments.contains("--worklive") { return }
		app?.act(q)
	}

	func tick(_ t: WorkJSON, words: String) {
		guard let verb = t["v"] as? String, ticks.contains(verb), let zone = t["z"] as? String, let key = t["k"] as? String else { return }
		let file = t["f"] as? String
		let known = queue.contains { item in
			let q = item["q"] as? WorkJSON
			return q?["zone"] as? String == zone && q?["file"] as? String == file && q?["key"] as? String == key
		}
		if !known && queue.count >= maxQueue {
			// The line was drawn as clicked by the page: it is put back, and the refusal is said.
			note("Too many ticks are waiting. Wait until they are saved, then tick again.")
			back(["verb": verb, "zone": zone, "keys": [key]])
			return publishSoon()
		}
		let was = queue.firstIndex { item in
			let q = item["q"] as? WorkJSON
			return q?["zone"] as? String == zone && q?["file"] as? String == file && q?["key"] as? String == key
		}
		if was == nil && sentHas(verb, zone, file, key) { return }          // already sent, for this verb: the line is as asked
		if let i = was {
			if (queue[i]["q"] as? WorkJSON)?["verb"] as? String != verb { queue.remove(at: i) }
		} else {
			queueCount += 1
			var q: WorkJSON = ["verb": verb, "zone": zone, "key": key]
			if let file { q["file"] = file }
			queue.append(["id": queueCount, "q": q, "t": now, "w": words])
		}
		publishSoon()
		ensureTimer()
	}

	// MARK: the ticks this app has sent

	func sentId(_ zone: String, _ file: String?, _ key: String) -> String { "\(zone)\u{1}\(file ?? "")\u{1}\(key)" }

	func sentPrune() {
		let n = now
		sent = sent.filter { n - (($0.value["t"] as? Double) ?? 0) <= sentFor * 1000 }
	}

	func sentHas(_ verb: String, _ zone: String, _ file: String?, _ key: String) -> Bool {
		sentPrune()
		return sent[sentId(zone, file, key)]?["v"] as? String == verb
	}

	func sentAdd(_ verb: String, _ zone: String, _ file: String?, _ keys: [String]) {
		sentPrune()
		for k in keys { sent[sentId(zone, file, k)] = ["v": verb, "t": now, "z": zone, "k": k] }
	}

	func sentDrop(_ zone: String, _ file: String?, _ keys: [String]) { for k in keys { sent[sentId(zone, file, k)] = nil } }

	// When a batch saved: a build may have read the note between its send and its save, so the later of the two is what a page is compared with.
	func sentDone(_ verb: String, _ zone: String, _ file: String?, _ keys: [String], _ t: Double) {
		for k in keys where sent[sentId(zone, file, k)]?["v"] as? String == verb { sent[sentId(zone, file, k)]?["d"] = t }
	}

	// A batch refused as a whole: its boxes back as they were, and a click on one of them meanwhile dropped, since the row is back too.
	func back(_ q: WorkJSON) {
		let zone = q["zone"] as? String ?? "", keys = q["keys"] as? [String] ?? []
		sentDrop(zone, q["file"] as? String, keys)
		queue.removeAll { item in
			let x = item["q"] as? WorkJSON
			return x?["zone"] as? String == zone && keys.contains(x?["key"] as? String ?? "")
		}
		backCount += 1
		backs = Array((backs + [["n": backCount, "z": zone, "keys": keys, "d": q["verb"] as? String != "todo-done"]]).suffix(20))
	}

	// MARK: each second

	func tickClock() {
		let t = now
		var changed = sweep(t)
		if flush(t) { changed = true }
		poll(first: false)
		if changed { publish() }
		ensureTimer()
	}

	func took(_ ms: Double) -> String {
		let s = ms.isFinite ? Int(min(max(ms / 1000, 0), 1e9).rounded()) : 0
		return s < 60 ? "\(s) s" : "\(s / 60) min" + (s % 60 > 0 ? " \(s % 60) s" : "")
	}

	// Each second: why after WHY, a request with no reply after LOST given up, a batch's own toast once it has taken TOAST,
	// and a card that says saved gone TOAST after it came, unless the pointer is on it.
	func sweep(_ t: Double) -> Bool {
		var changed = false
		for e in entries {
			guard let op = e["op"] as? String, let i = entries.firstIndex(where: { ($0["op"] as? String) == op }) else { continue }
			let q = e["q"] as? WorkJSON ?? [:]
			if e["out"] != nil {
				if let fade = e["fade"] as? Double, fade > 0, t >= fade, hovered != op { entries.remove(at: i); changed = true }
				continue
			}
			let t0 = e["t0"] as? Double ?? t
			if t - t0 > lostSeconds * 1000 {
				entries[i]["out"] = ["ok": false, "outcome": "lost",
				                     "say": "No reply after \(took(lostSeconds * 1000)). Look at git status in \(q["zone"] as? String ?? "") before trying again."] as WorkJSON
				entries[i]["done"] = t
				changed = true
			} else if e["why"] == nil && t - t0 >= whySeconds * 1000 {
				entries[i]["why"] = 1
				changed = true
			}
			if q["keys"] != nil && entries[i]["shown"] == nil && t - t0 >= toastSeconds * 1000 { entries[i]["shown"] = 1; changed = true }
		}
		return changed
	}

	// The ticks queued in a zone go as one request once the zone is free and BATCH seconds have passed since the last of them:
	// the ones for the same verb and note as the oldest, the rest after it, with whatever was ticked meanwhile.
	func flush(_ t: Double) -> Bool {
		var did = false
		var zones: [String] = []
		for item in queue { if let z = (item["q"] as? WorkJSON)?["zone"] as? String, !zones.contains(z) { zones.append(z) } }
		for z in zones {
			let mine = queue.filter { ($0["q"] as? WorkJSON)?["zone"] as? String == z }
			if running(z) != nil || mine.contains(where: { t - ($0["t"] as? Double ?? 0) < batchSeconds * 1000 }) { continue }
			guard let one = mine.first?["q"] as? WorkJSON, let verb = one["verb"] as? String else { continue }
			let file = one["file"] as? String
			let all = mine.filter {
				let q = $0["q"] as? WorkJSON
				return q?["verb"] as? String == verb && q?["file"] as? String == file
			}
			let go = all.filter { !sentHas(verb, z, file, ($0["q"] as? WorkJSON)?["key"] as? String ?? "") }   // a tick already sent is never sent twice
			let gone = all.compactMap { $0["id"] as? Int }
			queue.removeAll { gone.contains($0["id"] as? Int ?? -1) }
			did = true
			if go.isEmpty { continue }
			let keys = go.compactMap { ($0["q"] as? WorkJSON)?["key"] as? String }
			sentAdd(verb, z, file, keys)
			let op = mint()
			var q: WorkJSON = ["verb": verb, "zone": z, "keys": keys, "op": op]
			if let file { q["file"] = file }
			acks = Array((acks + [op]).suffix(40))
			entries.append(["q": q, "op": op, "t0": t, "lines": go.map { $0["w"] as? String ?? "" },
			                "say": (verb == "todo-done" ? "Ticking " : "Reopening ") + (keys.count == 1 ? "it…" : "\(keys.count) lines…")])
			send(q)
		}
		return did
	}

	// MARK: the record

	// Ask for the open set on load, and every POLL seconds while an entry is running; only Python reads the file.
	func poll(first: Bool) {
		guard live, durable != false else { return }
		let t = now
		if !first && (t - asked < pollSeconds * 1000 - 200 || !entries.contains(where: { $0["out"] == nil })) { return }
		if readsOutstanding >= 3 { return }
		asked = t
		readsOutstanding += 1
		send(["verb": "operations"])
	}

	// A reply to a request named operations is the record's answer only while a read the app sent is waiting for one.
	var readsOutstanding = 0

	func takeRead() -> Bool {
		if readsOutstanding <= 0 { return false }
		readsOutstanding -= 1
		return true
	}

	// The reply to that read, which never reaches the page.
	func heard(_ out: WorkJSON) {
		if out["ok"] as? Bool != true || out["durable"] as? Bool == false {
			durable = false
			if !said { said = true; note("Actions are not recoverable here: if this page reloads while one is running, look at git status in its zone.") }
			publish()
			return ensureTimer()
		}
		durable = true
		verbs = out["verbs"] as? [String] ?? []
		lostSentence = out["lost"] as? String ?? ""
		reconcile(out["ops"] as? [WorkJSON] ?? [])
		publish()
		ensureTimer()
	}

	func mark(_ ops: String?...) { for o in ops { if let o, !o.isEmpty, !seen.contains(o) { seen.append(o) } }; seen = Array(seen.suffix(200)) }

	func reconcile(_ ops: [WorkJSON]) {
		let t = now
		var by: [String: WorkJSON] = [:]
		for r in ops { if let o = r["op"] as? String { by[o] = r } }
		for r in ops {
			guard let op = r["op"] as? String, let verb = r["verb"] as? String else { continue }
			let state = r["state"] as? String ?? ""
			let end = state == "completed" || state == "failed"
			let keys: [String]? = { ticks.contains(verb) ? (r["keys"] as? [String]).flatMap { $0.isEmpty ? nil : $0 } : nil }()
			var at = (r["at"] as? Double ?? 0) * 1000
			at = at.rounded()
			var i = entries.firstIndex { ($0["op"] as? String) == op }
			if i == nil {
				if seen.contains(op) || !zoned.contains(verb) { continue }
				var q: WorkJSON = ["verb": verb, "zone": r["zone"] as? String ?? "", "op": op]
				if let keys { q["keys"] = keys }
				entries.append(["q": q, "op": op, "say": r["label"] as? String ?? "Working…", "t0": at])
				i = entries.count - 1
			}
			guard let at_ = i else { continue }
			let q = entries[at_]["q"] as? WorkJSON ?? [:]
			let outcome = r["outcome"] as? String ?? ""
			let doneAt = ((r["done"] as? Double) ?? (r["at"] as? Double) ?? 0) * 1000
			// A batch that saved while the page was away: the same small notice as one heard here, and no card.
			if end, let keys, outcome == "saved" {
				sentDone(verb, q["zone"] as? String ?? "", q["file"] as? String ?? r["file"] as? String, keys, doneAt.rounded())
				if entries[at_]["out"] == nil {
					entries.remove(at: at_)
					note(r["say"] as? String ?? "Saved")
				}
				mark(op)
				continue
			}
			if end {
				if entries[at_]["out"] == nil {
					let ok = outcome == "saved"
					entries[at_]["out"] = ["ok": ok, "outcome": outcome, "say": r["say"] as? String ?? ""] as WorkJSON
					entries[at_]["done"] = doneAt.rounded()
					if ok { entries[at_]["fade"] = t + toastSeconds * 1000 } else if q["keys"] != nil { back(q) }
				}
				mark(op)
			} else if entries[at_]["out"] == nil {
				entries[at_]["phase"] = r["phase"] as? String ?? ""
			}
		}
		for i in entries.indices.reversed() {
			let e = entries[i]
			let q = e["q"] as? WorkJSON ?? [:]
			guard e["out"] == nil, let op = e["op"] as? String, !op.isEmpty, by[op] == nil, verbs.contains(q["verb"] as? String ?? ""),
			      t - (e["t0"] as? Double ?? t) > unknownSeconds * 1000 else { continue }
			let sentence = lostSentence.isEmpty ? "No record of this action was found. Look at git status in {zone} before trying again." : lostSentence
			entries[i]["out"] = ["ok": false, "outcome": "lost", "say": sentence.replacingOccurrences(of: "{zone}", with: q["zone"] as? String ?? "")] as WorkJSON
			entries[i]["done"] = t
			mark(op)
		}
	}

	// MARK: the reply to a request

	struct Reply { var swallow = false; var hide = false }

	// What the page did with a reply to an action of a zone: the entry it belongs to is settled here, once. A reply for an
	// entry already settled or given up finds none, and is handed on as the page's other scripts always had it.
	func replied(_ q: WorkJSON, _ out: WorkJSON) -> Reply {
		onReply?(q, out)
		var flags = Reply()
		guard live, isZoned(q), let verb = q["verb"] as? String, let zone = q["zone"] as? String else { return flags }
		let qop = q["op"] as? String ?? ""
		// An entry is found by its id, its verb and its zone. A request with no id (one the app itself sent for a menu) finds the
		// running entry of its zone; a request with an id that no running entry holds finds none, so a late or repeated reply
		// for an entry that has ended never settles the next one.
		var i = entries.firstIndex { e in
			e["out"] == nil && !qop.isEmpty && (e["op"] as? String) == qop && ((e["q"] as? WorkJSON)?["zone"] as? String) == zone
		}
		if i == nil && qop.isEmpty, let r = running(zone), let op = r["op"] as? String {
			i = entries.firstIndex { ($0["op"] as? String) == op }
		}
		guard let at = i, let eq = entries[at]["q"] as? WorkJSON, eq["verb"] as? String == verb else { return flags }
		let t = now
		let outcome = out["outcome"] as? String
		let again = out["again"] as? String ?? ""
		if out["state"] as? String == "running" && outcome == nil {
			// An identical request is already under way: this entry becomes that one, and nothing was saved.
			let e = entries.remove(at: at)
			if let o = out["op"] as? String, !o.isEmpty, !entries.contains(where: { ($0["op"] as? String) == o }), !seen.contains(o) {
				var j: WorkJSON = ["q": ["verb": verb, "zone": zone, "op": o] as WorkJSON, "op": o, "say": out["say"] as? String ?? "Working…", "t0": t]
				if let keys = eq["keys"] {
					var jq = j["q"] as? WorkJSON ?? [:]
					jq["keys"] = keys
					j["q"] = jq
					if let lines = e["lines"] { j["lines"] = lines }
				}
				entries.append(j)
			}
			flags.swallow = true
			publish()
			ensureTimer()
			return flags
		}
		// Saved means saved: a reply with no outcome for an action the record keeps is not worded as saved. The record is asked for, and says it.
		if out["ok"] as? Bool == true && outcome == nil && again.isEmpty
			&& (verbs.contains(verb) || (out["plain"] as? WorkJSON)?["code"] as? String == "unrecorded") {
			poll(first: true)
			publish()
			return flags
		}
		mark(entries[at]["op"] as? String, out["op"] as? String)
		let ok = outcome != nil ? outcome == "saved" : (out["ok"] as? Bool == true)
		let t0 = entries[at]["t0"] as? Double ?? t
		let keys = eq["keys"] as? [String]
		if let keys, ok, again.isEmpty {
			sentDone(verb, zone, eq["file"] as? String, keys, t)
			entries.remove(at: at)
			note(out["say"] as? String ?? "Saved")
		} else if t - t0 > toastSeconds * 1000 || !again.isEmpty || keys != nil || !ok {
			var o: WorkJSON = ["ok": ok, "outcome": outcome ?? "", "say": out["say"] as? String ?? "That did not work.", "again": again]
			o["plain"] = out["plain"] ?? NSNull()
			entries[at]["out"] = o
			entries[at]["done"] = t
			if ok && again.isEmpty { entries[at]["fade"] = t + toastSeconds * 1000 } else if keys != nil && again.isEmpty { back(eq) }
			flags.hide = true
		} else {
			entries.remove(at: at)
		}
		publish()
		ensureTimer()
		return flags
	}

	// MARK: telling the page

	func note(_ text: String) { toastCount += 1; toastText = text }

	func snapshot() -> WorkJSON {
		sentPrune()
		var waiting: [WorkJSON] = []
		for item in queue {
			let q = item["q"] as? WorkJSON ?? [:]
			waiting.append(["v": q["verb"] ?? "", "z": q["zone"] ?? "", "k": q["key"] ?? ""])
		}
		return ["gen": generation, "w": entries, "ack": acks, "q": waiting, "sent": Array(sent.values),
		        "toast": ["n": toastCount, "say": toastText] as WorkJSON, "backs": backs]
	}

	// One snapshot for a run of messages: the ticks of a batch come in a burst, and the page has drawn them itself.
	func publishSoon() {
		if publishScheduled { return }
		publishScheduled = true
		DispatchQueue.main.async { [weak self] in
			self?.publishScheduled = false
			self?.publish()
		}
	}

	func publish() {
		guard live, let app else { return }
		generation += 1
		onChange?()
		_ = app        // the app's own rows read the snapshot through onChange; no page is told (0.97.0, P7b)
	}

	// A timer runs only while something is in flight, queued or about to fade, as the page's own did.
	func ensureTimer() {
		let on = live && (entries.contains { $0["out"] == nil || (($0["fade"] as? Double) ?? 0) > 0 } || !queue.isEmpty)
		if on && timer == nil {
			timer = Timer.scheduledTimer(withTimeInterval: 1, repeats: true) { [weak self] _ in self?.tickClock() }
		} else if !on, let t = timer {
			t.invalidate()
			timer = nil
		}
	}

	func numbers() -> WorkJSON {
		["toast": toastSeconds, "why": whySeconds, "lost": lostSeconds, "poll": pollSeconds, "unknown": unknownSeconds, "batch": batchSeconds]
	}

	// What --drive's `work` says: the state, for the cases to read.
	func summary() -> WorkJSON {
		let open = entries.filter { $0["out"] == nil }
		let busy = Array(Set(open.compactMap { ($0["q"] as? WorkJSON)?["zone"] as? String })).sorted()
		return ["active": active, "entries": entries.count, "open": open.count, "busy": busy, "queued": queue.count,
		        "ops": entries.compactMap { $0["op"] as? String }, "ended": entries.filter { $0["out"] != nil }.compactMap { $0["op"] as? String },
		        "seen": seen, "toasts": toastCount, "generation": generation, "durable": durable.map { $0 as Any } ?? NSNull(),
		        "sent": sent.count, "lost": entries.filter { ($0["out"] as? WorkJSON)?["outcome"] as? String == "lost" }.count]
	}
}

let workActions = AppActions()

extension StatusApp {
	// The page's messages for the owner of what is in flight.
	func workMessage(_ m: WorkJSON) {
		workActions.app = self
		workActions.message(m)
	}
}
