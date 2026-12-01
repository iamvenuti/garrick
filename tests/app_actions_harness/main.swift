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
	hello()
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
case "reads":
	// Only a read the app sent is answered by the record; a second reply with none waiting is not.
	hello()
	let first = workActions.takeRead()
	let second = workActions.takeRead()
	say(["first": first, "second": second])
default:
	say(["error": "unknown scenario"])
}
