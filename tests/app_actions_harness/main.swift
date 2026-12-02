// The messages a page would send to AppActions, one scenario for each argument; the answer is one line of JSON.
import Foundation

let app = StatusApp()
workActions.app = app

func say(_ d: [String: Any]) {
	let data = try! JSONSerialization.data(withJSONObject: d, options: [.sortedKeys])
	print(String(data: data, encoding: .utf8)!)
}

func hello(_ extra: [String: Any] = [:]) {
	var h: [String: Any] = ["toast": 4, "why": 10, "lost": 960, "poll": 3, "unknown": 60, "batch": 2,
	                        "zoned": ["todo-done", "todo-undo", "park", "wake"], "ticks": ["todo-done", "todo-undo"]]
	for (k, v) in extra { h[k] = v }
	workActions.message(["hello": h])
}

func act(_ zone: String, _ op: String, verb: String = "todo-done") {
	workActions.message(["act": ["verb": verb, "zone": zone, "op": op], "say": "Working…"])
}

func reply(_ zone: String, _ op: String, ok: Bool = false, verb: String = "todo-done") {
	_ = workActions.replied(["verb": verb, "zone": zone, "op": op], ["ok": ok, "say": ok ? "Saved." : "No."])
}

func opsSent() -> [String] { app.sent.compactMap { $0["op"] as? String } }

let A = "aaaaaaaaaaaaaaaa", B = "bbbbbbbbbbbbbbbb", X = "cccccccccccccccc"
let scenario = CommandLine.arguments.count > 1 ? CommandLine.arguments[1] : ""

switch scenario {
case "late_reply":
	// A is refused; B runs in the same zone; a repeated reply for A must leave B running, and B's own reply settles B.
	hello()
	act("Z", A)
	reply("Z", A)
	act("Z", B)
	reply("Z", A)
	let mid = workActions.summary()
	reply("Z", B)
	let end = workActions.summary()
	say(["openMid": mid["open"]!, "endedMid": mid["ended"]!, "openEnd": end["open"]!, "endedEnd": end["ended"]!])
case "duplicate_id":
	// The same id in two zones: the second is given an id of its own, and a reply for it settles it alone.
	hello()
	act("Y", X)
	act("Z", X)
	let ops = opsSent()
	reply("Z", ops.count > 1 ? ops[1] : X)
	let s = workActions.summary()
	say(["sent": ops, "open": s["open"]!, "busy": s["busy"]!, "ended": s["ended"]!])
case "bad_id":
	hello()
	act("Z", "NOT-A-HEX-ID!!!!")
	say(["sent": opsSent()])
case "drop_running":
	// A drop removes an entry that has ended, never one that runs.
	hello()
	act("Z", A)
	workActions.message(["drop": A])
	let s1 = workActions.summary()
	act("Z", B)
	reply("Z", A)
	workActions.message(["drop": A])
	let s2 = workActions.summary()
	say(["openAfterDrop": s1["open"]!, "sent": opsSent(), "entriesAfterEnded": s2["entries"]!])
case "clamp_lost":
	// A page's number below zero must not end the app: the lost time is clamped, and the first tick of the clock is safe.
	hello(["lost": -1e300])
	act("Z", A)
	workActions.tickClock()
	say(["numbers": workActions.numbers(), "open": workActions.summary()["open"]!])
case "infinite_toast":
	hello(["toast": NSNumber(value: -Double.infinity), "why": NSNumber(value: Double.nan)])
	act("Z", A)
	let flags = workActions.replied(["verb": "todo-done", "zone": "Z", "op": A], ["ok": true, "outcome": "saved", "say": "Saved."])
	workActions.publish()
	say(["numbers": workActions.numbers(), "scripts": app.web.scripts.count, "hide": flags.hide])
case "huge_batch":
	hello(["batch": 1e12, "lost": 1e12, "poll": 0, "unknown": 1e12])
	say(["numbers": workActions.numbers()])
case "invalid_snapshot":
	// A value no JSON can carry in a request is never written into a snapshot: publish skips it instead of raising.
	hello()
	workActions.message(["act": ["verb": "todo-done", "zone": "Z", "op": A, "when": Date()], "say": "Working…"])
	workActions.publish()
	say(["scripts": app.web.scripts.count])
case "many_ticks":
	// 4000 ticks: the queue is capped, the ones past it are refused with a word, and the snapshots stay few.
	// The longest batch, so a slow or loaded Mac never sends the queue while the ticks are still arriving.
	hello(["batch": 60])
	let started = Date()
	for i in 0..<4000 {
		workActions.message(["tick": ["v": "todo-done", "z": "Z", "f": "Todo.md", "k": String(format: "%016x", i)], "w": "Line \(i)"])
	}
	RunLoop.main.run(until: Date().addingTimeInterval(0.3))
	let s = workActions.summary()
	let last = app.web.scripts.last ?? ""
	say(["queued": s["queued"]!, "scripts": app.web.scripts.count, "bytes": last.utf8.count, "toasts": s["toasts"]!,
	     "seconds": Date().timeIntervalSince(started)])
case "many_acts":
	hello()
	for i in 0..<300 { act("Z\(i)", String(format: "%016x", i + 1)) }
	let s = workActions.summary()
	say(["entries": s["entries"]!, "sent": app.sent.filter { ($0["verb"] as? String) != "operations" }.count, "toasts": s["toasts"]!])
case "long_lists":
	hello(["zoned": (0..<5000).map { "verb\($0)" } + ["todo-done"], "ticks": (0..<5000).map { "tick\($0)" }])
	say(["zoned": workActions.zoned.count, "ticks": workActions.ticks.count])
case "not_zoned_driving":
	// Under --drive without --worklive nothing leaves for page_action.py, a request that is not a zoned one included.
	hello()
	workActions.message(["act": ["verb": "settings", "zone": "Z", "op": A], "say": "Working…"])
	say(["sent": app.sent.count, "logged": app.bridgeLog.count])
case "tick_cancel":
	// A tick and its untick before sending cancel: nothing is queued and nothing goes out.
	hello()
	workActions.message(["tick": ["v": "todo-done", "z": "Z", "f": "Todo.md", "k": "0000000000000001"], "w": "Line"])
	let queuedOne = workActions.summary()["queued"]!
	workActions.message(["tick": ["v": "todo-undo", "z": "Z", "f": "Todo.md", "k": "0000000000000001"], "w": "Line"])
	_ = workActions.flush(workActions.now + 10000)
	say(["queuedOne": queuedOne, "queued": workActions.summary()["queued"]!, "sent": app.sent.filter { ($0["verb"] as? String) != "operations" }.count])
case "tick_batches":
	// One request for each zone, and in a zone for the oldest tick's verb and note; the rest wait for the zone.
	hello()
	func tick(_ verb: String, _ zone: String, _ file: String, _ key: String) {
		workActions.message(["tick": ["v": verb, "z": zone, "f": file, "k": key], "w": key])
	}
	tick("todo-done", "Z", "Todo.md", "k1"); tick("todo-done", "Z", "Todo.md", "k2")
	tick("todo-done", "Z", "Other.md", "k3"); tick("todo-undo", "Z", "Todo.md", "k5")
	tick("todo-done", "Y", "Todo.md", "k4")
	_ = workActions.flush(workActions.now + 10000)
	let out = app.sent.filter { ($0["verb"] as? String) != "operations" }
	let shape = out.map { "\($0["zone"] as! String)|\($0["file"] as! String)|\($0["verb"] as! String)|" + ($0["keys"] as! [String]).sorted().joined(separator: ",") }.sorted()
	_ = workActions.flush(workActions.now + 10000)                    // the zones are busy: nothing more goes
	say(["sent": shape, "queued": workActions.summary()["queued"]!, "again": app.sent.count])
case "reads":
	// Only a read the app sent is answered by the record; a second reply with none waiting is not.
	hello()
	let first = workActions.takeRead()
	let second = workActions.takeRead()
	say(["first": first, "second": second])
case "read_leak":
	// Three page loads with a read out, then a fourth hello: the record is read again.
	var counts: [Int] = []
	for _ in 0..<4 {
		let before = app.sent.filter { $0["verb"] as? String == "operations" }.count
		workActions.pageLoading()
		hello()
		counts.append(app.sent.filter { $0["verb"] as? String == "operations" }.count - before)
	}
	say(["reads": counts, "waiting": workActions.readsOutstanding])
case "native_keeps_the_pages_verbs":
	// The page has said hello and a park holds its zone; then the app's Todo tab starts. The page's verbs still hold their zone, and a
	// hello that names none does not take the tab's own four away.
	hello()
	act("Z", A, verb: "park")
	reply("Z", A, ok: true, verb: "park")
	workActions.startNative(zoned: ["todo-done", "todo-undo", "todo-date", "todo-add"], ticks: ["todo-done", "todo-undo"])
	let before = app.sent.filter { ($0["verb"] as? String) != "operations" }.count
	act("Z", B, verb: "park")
	act("Z", X, verb: "park")
	let parks = app.sent.filter { ($0["verb"] as? String) == "park" }.count - 1       // the first park was before
	hello(["zoned": [String]()])
	say(["zonedAfter": workActions.zoned, "parksSentAtOnce": parks, "before": before, "tabVerbsKept": ["todo-done", "todo-undo", "todo-date", "todo-add"].allSatisfy { workActions.zoned.contains($0) }])
case "native_ticks":
	// The app's own Todo tab runs the owner with no page: ticks batch for one zone, file and verb, a tick and its untick cancel,
	// a page that loads does not stop it, and a refused batch puts its boxes back and tells the tab.
	var changes = 0
	workActions.onChange = { changes += 1 }
	workActions.startNative(zoned: ["todo-done", "todo-undo", "todo-date", "todo-add"], ticks: ["todo-done", "todo-undo"])
	workActions.pageLoading()
	func t(_ verb: String, _ key: String) { workActions.tick(["v": verb, "z": "Z", "f": "Todo.md", "k": key], words: key) }
	t("todo-done", "k1"); t("todo-done", "k2"); t("todo-done", "k3"); t("todo-undo", "k3")
	let queued = workActions.queue.count
	_ = workActions.flush(workActions.now + 10000)
	let out = app.sent.filter { ($0["verb"] as? String) != "operations" }
	let op = (out.first?["op"] as? String) ?? ""
	let keys = (out.first?["keys"] as? [String] ?? []).sorted()
	_ = workActions.replied(["verb": "todo-done", "zone": "Z", "op": op], ["ok": false, "say": "No."])
	say(["queued": queued, "requests": out.count, "keys": keys, "backs": workActions.backs.map { ($0["keys"] as? [String] ?? []).sorted() },
	     "changed": changes > 0, "native": workActions.native, "active": workActions.active, "timer": workActions.timer != nil])
default:
	say(["error": "unknown scenario"])
}
