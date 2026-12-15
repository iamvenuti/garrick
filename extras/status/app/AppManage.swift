// What the six dialogs ask for, read from the helper's `tabs` document (0.95.0, P2), not from the page: each zone's projects,
// headings and parties, the card data of a project or a thread, and the two tests for a name close to one already there. They answer
// as the page's GarrickManageRead, GarrickManageAlike and GarrickManageSounds answer, from the same data. Read only: nothing here
// writes or sends. With no document (the helper gone, or an older one), the dialogs ask the page as before.

import AppKit

enum ManageData {
	// The `manage` part of the helper's `tabs` document, or nil.
	static var doc: [String: Any]? { helper.docs["tabs"]?["manage"] as? [String: Any] }

	// What GarrickManageRead says, as text: the zones, their order, the zone in view and the card's `mg` (null where no card carries it).
	// The zone in view is the zone asked about where it is one, else the zone the app keeps as the one in view (kPlace), as the page's
	// zoneOf() answered from its storage (M3), and only else the first: New project and New thread ask with no zone, and must not open on
	// another zone than the one the person reads.
	static func read(_ zone: String, _ project: String, _ thread: String) -> String? {
		guard let d = doc else { return nil }
		let zones = d["zones"] as? [String: Any] ?? [:], order = d["order"] as? [String] ?? []
		let mg = (d["cards"] as? [String: Any])?["\(zone)\t\(project)\t\(thread)"] ?? NSNull()
		let kept = defaults.string(forKey: kPlace)
		let place = zones[zone] != nil ? zone : (kept.flatMap { zones[$0] != nil ? $0 : nil } ?? order.first ?? "")
		return DialogCenter.json(["acting": true, "zones": zones, "order": order, "place": place, "mg": mg])
	}

	// What GarrickManageAlike says: every name Find looks through that is close to this one, in Find's order.
	static func alike(_ name: String) -> String? {
		guard let d = doc, let names = d["names"] as? [[String: Any]] else { return nil }
		guard !Sounds.plain(name).isEmpty else { return "[]" }
		let hits = names.filter { it in
			([it["n"] as? String ?? ""] + ((it["sp"] as? String).map { [$0] } ?? [])).contains { Sounds.alike(name, $0) }
		}.map { it -> [String: Any] in
			let k = it["k"] as? String ?? ""
			return ["n": it["n"] ?? "", "k": k, "p": k == "p" ? "" : it["p"] ?? "", "z": it["z"] ?? "", "s": it["s"] ?? ""]
		}
		return DialogCenter.json(hits)
	}

	// What GarrickManageSounds says: the names in the list that sound like this one.
	static func sounds(_ name: String, _ names: [String]) -> String? {
		guard doc != nil else { return nil }
		return DialogCenter.json(Sounds.plain(name).isEmpty ? [] : names.filter { Sounds.alike(name, $0) })
	}

	// One of the page's three functions, answered here; nil where the page must answer.
	static func answer(_ function: String, _ args: [Any]) -> String? {
		switch function {
		case "GarrickManageRead":
			let a = args.map { $0 as? String ?? "" }
			return a.count == 3 ? ManageData.read(a[0], a[1], a[2]) : nil
		case "GarrickManageAlike": return alike(args.first as? String ?? "")
		case "GarrickManageSounds": return sounds(args.first as? String ?? "", args.count > 1 ? args[1] as? [String] ?? [] : [])
		default: return nil
		}
	}
}

// The test scaffold.py puts a sibling's name to (garrick_lib.sounds_alike), as the page's Find has it: the same once case, accents and
// punctuation are gone, the same phonetic key, or, both four letters or more, one edit apart.
enum Sounds {
	static let digits = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]
	static let start = [("kn", "n"), ("gn", "n"), ("pn", "n"), ("wr", "r"), ("ps", "s"), ("wh", "w"), ("x", "s")]
	static let digraphs = [("sch", "sk"), ("tch", "ch"), ("dg", "j"), ("ph", "f"), ("ck", "k"), ("qu", "kw"), ("gh", ""), ("sh", "x"), ("ch", "x"), ("th", "0")]

	// The name with `&` said, accents taken apart, digits said, lower case, and only its letters below U+0250 kept.
	static func plain(_ s: String) -> String {
		let said = s.replacingOccurrences(of: "&", with: " and ").decomposedStringWithCompatibilityMapping
		var spelled = ""
		for ch in said.unicodeScalars {
			if let d = Int(String(ch)), ch.isASCII { spelled += " " + digits[d] + " " } else { spelled.unicodeScalars.append(ch) }
		}
		var out = ""
		for ch in spelled.lowercased().unicodeScalars where ch.value < 0x250 && CharacterSet.letters.contains(ch) { out.unicodeScalars.append(ch) }
		return out
	}

	static func wordKey(_ word: String) -> String {
		var w = plain(word)
		if w.isEmpty { return "" }
		for (a, b) in start where w.hasPrefix(a) { w = b + w.dropFirst(a.count); break }
		w = w.replacingOccurrences(of: "x", with: "ks")
		for (a, b) in digraphs { w = w.replacingOccurrences(of: a, with: b) }
		let cs = Array(w)
		var o: [Character] = []
		for (i, c) in cs.enumerated() {
			let next: Character? = i + 1 < cs.count ? cs[i + 1] : nil
			if c == "c" { o.append(next.map { "eiy".contains($0) } == true ? "s" : "k") }
			else if c == "q" { o.append("k") }
			else if c == "z" { o.append("s") }
			else { o.append(c) }
		}
		guard let first = o.first else { return "" }
		var k: [Character] = ["aeiouy".contains(first) ? "A" : first]
		for c in o.dropFirst() where !"aeiouyhw".contains(c) && c != k.last { k.append(c) }
		return String(k)
	}

	static func key(_ s: String) -> String {
		s.replacingOccurrences(of: "&", with: " and ")
			.components(separatedBy: CharacterSet.whitespacesAndNewlines.union(CharacterSet(charactersIn: "-\u{2010}\u{2011}")))
			.map(wordKey).filter { !$0.isEmpty }.joined(separator: " ")
	}

	static func distance(_ a: [Unicode.Scalar], _ b: [Unicode.Scalar]) -> Int {
		if a == b { return 0 }
		let (x, y) = a.count < b.count ? (b, a) : (a, b)
		if y.isEmpty { return x.count }
		var prev = Array(0...y.count)
		for i in 1...x.count {
			var cur = [i]
			for j in 1...y.count { cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x[i - 1] == y[j - 1] ? 0 : 1))) }
			prev = cur
		}
		return prev[y.count]
	}

	static func alike(_ a: String, _ b: String) -> Bool {
		let na = plain(a), nb = plain(b)
		if na.isEmpty || nb.isEmpty { return false }
		if na == nb { return true }
		let ka = key(a), kb = key(b)
		if !ka.isEmpty && (ka == kb || ka.replacingOccurrences(of: " ", with: "") == kb.replacingOccurrences(of: " ", with: "")) { return true }
		let sa = Array(na.unicodeScalars), sb = Array(nb.unicodeScalars)
		return min(sa.count, sb.count) >= 4 && distance(sa, sb) <= 1
	}
}


extension StatusApp {
	// --drive: what P2's and P3's cases reach. `waitingfeed`: a `waiting` document fed in, and what its rows asked for; `shellask`: a change of layout chosen under an Ask reply; `shellquestions`: the menu's Context row;
	// `sounds`: the app's test for names close to each other, for each pair, held against the page's in a case with a page.
	func driveShell(_ op: String, _ command: [String: Any], _ id: Any) -> Bool {
		if driveGuide(op, command, id) { return true }       // AppGuide.swift: P4's
		switch op {
		case "shellask":
			askLayout(command["change"] as? [String: Any] ?? [:])
			driveSay(["id": id, "ok": true, "layouts": askLayouts.count])
		case "shellquestions":
			openQuestions()
			driveSay(["id": id, "ok": true])
		case "waitingfeed":
			// A `waiting` document as the helper would send it (P3), or with `off`, none: the page's card alone.
			guard let w = nativeTodo?.nativeWork else { driveSay(["id": id, "error": "no list"]); return true }
			if let row = command["addrow"] as? [String: Any] {
				// The helper's own document with one more row in its whole list (P6a): a case adds a row the way the helper would send it.
				guard var doc = helper.docs["waiting"], let all = doc["all"] as? [[String: Any]] else { driveSay(["id": id, "error": "no whole document"]); return true }
				doc["all"] = all + [row]
				w.needs.document(doc)
			} else if let only = command["pageonly"] as? Bool {
				w.needs.pageOnly = only                           // the page's card alone until a case lets go, then the helper's own document again
				w.needs.document(only ? nil : helper.docs["waiting"])
			} else {
				w.needs.document(command["off"] as? Bool == true ? nil : command["doc"] as? [String: Any])
			}
			w.layout()
			driveSay(["id": id, "ok": true, "acted": driveSent.filter { $0 == "inbox-run" || $0.hasPrefix("go ") }])      // what the app handed on, not what was pressed
		case "shellplace":
			// The zone in view, as Explore or the menu sets it (setPlace), or with an empty zone none; says the one kept before, so a case puts it back (M3).
			let was = defaults.string(forKey: kPlace)
			let zone = command["zone"] as? String ?? ""
			if zone.isEmpty { defaults.removeObject(forKey: kPlace) } else { setPlace(zone, from: "drive") }
			driveSay(["id": id, "ok": true, "was": was ?? NSNull()])
		case "sounds":
			let pairs = command["pairs"] as? [[String]] ?? []
			driveSay(["id": id, "ok": true, "alike": pairs.map { $0.count == 2 && Sounds.alike($0[0], $0[1]) }, "keys": pairs.map { $0.map(Sounds.key) }])
		default: return false
		}
		return true
	}
}
