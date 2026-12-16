// Waiting on you now, drawn by the app (0.90.0, L1): the lead sentence, what the page knows from its records (a failed job, late actions,
// the inboxes, a question, files not committed), and the sessions that wait. The page's own card stays in its document, hidden; the app
// reads what that card says (the page's own `waiting_card`, `need_groups` and WAITING_JS made it) and draws it as a list. Since 0.95.0 (P3)
// the sessions and the inboxes' row are read from the helper's `waiting` document, with no page, and their buttons ask the app (Go to it;
// Process the Inbox through act()). What that document leaves to the page (its `left`: jobs, the check, late actions, follow-ups,
// questions, repositories, a release, drift) is still read from the page's card while one is loaded, and a button of one of those
// presses the page's button, so one request goes out, the same bytes as the page's own.
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import AppKit
import SwiftUI
import WebKit

struct NeedButton: Identifiable {
	let id: String          // "<read>-<n>": a number from an older read answers to nothing
	let label: String
	let alt: Bool
	let nav: Bool           // a link on the page (it goes somewhere), not a button (it may write)
	var href = ""           // where a link goes on the page: "#repos" or "#jobs" is a card of the Status tab (L4)
	var req: [String: Any]? = nil      // the request the page's own button sends, for act() (0.96.0, P6a)
	var say = ""                       // what is said while it runs
	var tz = ""                        // the zone a link to the Todo list opens on
	var setting = ""                   // a section of the app's Settings (the update's Try again, which has no verb of its own)
}

// One part of a row that is not its first line: a late action, a follow-up, a note (Committing, a refusal, Undo, a draft), each with its own buttons.
struct NeedPart: Identifiable {
	let id: Int
	let kind: String
	let text: String
	let buttons: [NeedButton]
}

struct NeedRow: Identifiable {
	let id: String
	let text: String
	let zone: String
	let late: String
	let level: String
	let parts: [NeedPart]
	let buttons: [NeedButton]
	let session: String?       // a waiting session's id; nil for what the page knows from its records
	let place: String          // where a session that cannot be brought forward is
	var nz = ""                // the zone whose view shows it, "" for every view (the page's W7 rule)
	var kind = ""              // the helper's kind of row: "inbox" is the inboxes' row (L4)
}

struct NeedGroup: Identifiable {
	let id: String
	let name: String
	let rows: [NeedRow]
}

final class NeedsModel: ObservableObject {
	@Published var lead = ""
	@Published var calm = true
	@Published var groups: [NeedGroup] = []
	@Published var sessions: [NeedRow] = []
	var loaded = false
	var reads = 0
	var sent: [String] = []
	var read: (String, @escaping (String) -> Void) -> Void = { _, _ in }
	var press: (String) -> Void = { _ in }
	var go: (String) -> Void = { _ in }
	var inbox: () -> Void = {}                        // Process the Inbox, from the helper's row: the app's own act() (P3)
	var helper: [String: Any]?                        // the helper's `waiting` document (P3); nil: the page's card alone
	var page: (lead: String, calm: Bool, groups: [NeedGroup], sessions: [NeedRow], loaded: Bool) = ("", true, [], [], false)
	var card: (String) -> Bool = { _ in false }       // a link to a card of the Status tab the app draws: the app opens the tab at that card (L4)
	var act: ([String: Any], String) -> Void = { _, _ in }      // a button's request, through the app's one owner of what is in flight (P6a)
	var nav: (String, String) -> Void = { _, _ in }             // a link of a row the helper sent: a tab of the app, a file or a page (P6a)
	var settings: (String) -> Void = { _ in }                   // the update's Try again: Settings at its section (P6a)
	var retryUpdate: () -> Void = {}                            // the update's Try again with no page: the update starts, in Settings (0.97.0, P7c)
	// Commit them with no page (0.97.0, P7c): the note the reply leaves on its zone's row, as the page drew it: "Committing…", then the reply's
	// sentence with Undo (the same verb, `undo` and `repo`), or the refusal. A row the helper no longer sends keeps its note (the files are committed).
	var commitNotes: [String: (text: String, undo: [String: Any]?)] = [:]
	var commitRows: [String: NeedRow] = [:]
	var redraw: () -> Void = {}
	var place: () -> String = { "" }                            // the zone in view, the app's own (the page's W7 rule)
	var whole = false                                           // the helper sent every row (P6a): the page's card is not read
	var acted: [String] = []                                    // --drive: the requests the buttons handed to act()

	// The page's card as JSON. Every old number is taken off first, and each button of a row in view gets "<read>-<n>", so a click can reach
	// only a button this read numbered. A row that is hidden (another zone) has no number and is not drawn.
	static func extract(_ read: Int) -> String {
		"""
		(function(){var c=document.getElementById('waiting-now');if(!c)return '';var n=0,R='\(read)-';var t=function(x){if(!x)return '';var q=[],w=document.createTreeWalker(x,NodeFilter.SHOW_TEXT);while(w.nextNode()){var u=w.currentNode.textContent;if(u.trim())q.push(u)}return q.join(' ').replace(/\\s+/g,' ').replace(/ ([,.;:!?)”]|['’]s\\b)/g,'$1').replace(/([(“‘]) /g,'$1').trim()};
		[].forEach.call(c.querySelectorAll('[data-nat]'),function(e){e.removeAttribute('data-nat')});
		var out={lead:t(c.querySelector('h2')),calm:c.classList.contains('calm'),groups:[],sessions:[]};
		var PART='.wlate .trow,.wfu,.wnote';
		function btns(root,r){var b=[];[].forEach.call(r.querySelectorAll('.act,.alt'),function(e){var hh=e.closest('[hidden]');if(e.closest('.webonly')||(hh&&hh!==c&&c.contains(hh)))return;
		var own=e.closest(PART);if(root===r?own:own!==root)return;
		n++;e.setAttribute('data-nat',R+n);b.push({t:R+n,label:t(e),alt:e.classList.contains('alt'),nav:e.tagName==='A',href:e.tagName==='A'?(e.getAttribute('href')||''):''})});return b}
		function bare(x){var k=x.cloneNode(true);[].forEach.call(k.querySelectorAll('.act,.alt,button'),function(y){y.remove()});return t(k)}
		[].forEach.call(c.querySelectorAll('#wneeds .wgroup'),function(g){var rows=[];[].forEach.call(g.querySelectorAll('.wneed'),function(r){if(r.hidden)return;
		var ico=r.querySelector('.wico'),main=btns(r,r),parts=[];
		[].forEach.call(r.querySelectorAll(PART),function(p){var k=p.classList.contains('wfu')?'followup':p.classList.contains('wnote')?'note':'line';parts.push({kind:k,text:bare(p),buttons:btns(p,r)})});
		rows.push({text:t(r.querySelector('.wname')),zone:t(r.querySelector('.wwhat')),late:t(r.querySelector('.wfor')),level:ico?ico.className.replace('wico','').trim():'',parts:parts,buttons:main})});
		var h=g.querySelector('.wgh');out.groups.push({g:g.dataset.g||'',name:h&&h.firstChild?h.firstChild.textContent.trim():'',rows:rows})});
		[].forEach.call(c.querySelectorAll('#wrows .wrow'),function(r){var go=r.querySelector('[data-wgo]');out.sessions.push({id:r.dataset.id||'',text:t(r.querySelector('.wname')),what:t(r.querySelector('.wwhat')),
		place:t(r.querySelector('.wwhere')),go:go?go.getAttribute('data-wgo'):''})});
		return JSON.stringify(out)})()
		"""
	}

	func refresh() {
		reads += 1
		read(NeedsModel.extract(reads)) { [weak self] json in self?.apply(json) }
	}

	func buttons(_ list: [[String: Any]]) -> [NeedButton] {
		list.map { NeedButton(id: $0["t"] as? String ?? "", label: $0["label"] as? String ?? "", alt: $0["alt"] as? Bool ?? false, nav: $0["nav"] as? Bool ?? false, href: $0["href"] as? String ?? "") }
	}

	func apply(_ json: String) {
		guard let data = json.data(using: .utf8), let d = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any] else { page.loaded = false; return compose() }
		page.lead = d["lead"] as? String ?? ""
		page.calm = d["calm"] as? Bool ?? true
		page.groups = (d["groups"] as? [[String: Any]] ?? []).map { g in
			NeedGroup(id: g["g"] as? String ?? "", name: g["name"] as? String ?? "", rows: (g["rows"] as? [[String: Any]] ?? []).enumerated().map { i, r in
				NeedRow(id: "\(g["g"] as? String ?? "")\(i)", text: r["text"] as? String ?? "", zone: r["zone"] as? String ?? "", late: r["late"] as? String ?? "",
				        level: r["level"] as? String ?? "",
				        parts: (r["parts"] as? [[String: Any]] ?? []).enumerated().map { j, p in
					        NeedPart(id: j, kind: p["kind"] as? String ?? "line", text: p["text"] as? String ?? "", buttons: buttons(p["buttons"] as? [[String: Any]] ?? []))
				        },
				        buttons: buttons(r["buttons"] as? [[String: Any]] ?? []), session: nil, place: "")
			})
		}.filter { !$0.rows.isEmpty }
		page.sessions = (d["sessions"] as? [[String: Any]] ?? []).map { s in
			let go = s["go"] as? String ?? ""
			return NeedRow(id: "s" + (s["id"] as? String ?? ""), text: s["text"] as? String ?? "", zone: s["what"] as? String ?? "", late: "", level: "",
			               parts: [], buttons: go.isEmpty ? [] : [NeedButton(id: "go", label: "Go to it", alt: false, nav: false)], session: go.isEmpty ? nil : go, place: s["place"] as? String ?? "")
		}
		page.loaded = true
		compose()
	}

	// The helper's `waiting` document (P3), or nil when the helper is gone: the page's card alone again.
	func document(_ doc: [String: Any]?) {
		helper = pageOnly ? nil : doc
		compose()
	}
	var pageOnly = false        // --drive: a case reads the page's card alone, whatever the helper sends meanwhile (the fallback where no document is)

	// The list from the two sources. The sessions and the inboxes' row are the helper's; the rest is the page's card, where one is loaded. Where
	// the page has its own row for the inboxes, that row stays, with its Process button asking the app, so it is never there twice. The lead sentence is the page's while a page
	// counts what only it knows, and the helper's where there is no page.
	static func leadSaid(_ n: Int) -> String {
		let words = ["Nothing", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten"]
		if n <= 0 { return "Nothing needs you right now." }
		if n == 1 { return "One thing needs you." }
		return "\(n < words.count ? words[n] : String(n)) things need you."
	}

	static func helperButtons(_ list: [[String: Any]], _ key: String) -> [NeedButton] {
		list.enumerated().map { j, b in
			NeedButton(id: b["inbox"] as? Bool == true ? "inbox" : "\(key)-\(j)", label: b["label"] as? String ?? "", alt: b["alt"] as? Bool ?? false,
			           nav: b["nav"] as? Bool ?? false, href: b["href"] as? String ?? "", req: b["req"] as? [String: Any], say: b["say"] as? String ?? "",
			           tz: b["tz"] as? String ?? "", setting: b["settings"] as? String ?? "")
		}
	}

	// M4 (0.96.0 fix round): four buttons of a row the helper sends do less than the page's, and page_action.py has no verb for what the page's do:
	// Try again (the page opens Settings and starts the update), Commit them (the page adds a note with Undo once the commit is made), a link to
	// a place of the page the app has no tab for (a drifted file's row, with Show both beside it; a card such as #wikis). While a page is loaded,
	// each stays the page's press, as v0.95.0 had it (decision 4); with no page, the helper's request is all there is.
	static let tabCards: Set<String> = ["todolist", "checks", "calls", "jobs", "repos"]
	static func lessThanThePage(_ b: NeedButton) -> Bool {
		if !b.setting.isEmpty { return true }
		if b.req?["verb"] as? String == "commit-files" { return true }
		if b.nav && b.href.hasPrefix("#") { return !tabCards.contains(String(b.href.dropFirst())) }
		return false
	}
	static func isPageToken(_ id: String) -> Bool { id.range(of: "^[0-9]+-[0-9]+$", options: .regularExpression) != nil }

	// The page's own row for a row the helper sent, by its words and its zone, and its button of the same label in the same place (the row's own,
	// or the part's). Two zones' repositories with the same count say the same words; with more than one of the page's rows alike, none is the
	// row's, and the row keeps the helper's own buttons (N1).
	func pageRow(_ text: String, zone: String) -> NeedRow? {
		guard page.loaded else { return nil }
		let alike = page.groups.flatMap { $0.rows }.filter { $0.text == text && $0.zone == zone }
		return alike.count == 1 ? alike[0] : nil
	}
	static func swapped(_ list: [NeedButton], _ theirs: [NeedButton]) -> [NeedButton] {
		list.map { b in lessThanThePage(b) ? theirs.first(where: { $0.label == b.label && isPageToken($0.id) }) ?? b : b }
	}

	// Every row from the helper (0.96.0, P6a): the page's own rows, drawn by its code and read back as this app reads its card, in the page's two groups
	// and with the zone in view as the page's W7 rule shows it. The inboxes' row is among them once (L4).
	func composeWhole(_ h: [String: Any], _ all: [[String: Any]]) {
		let zones = h["zones"] as? [String] ?? []
		let mine = place()
		let view = zones.contains(mine) ? mine : h["view"] as? String ?? ""
		var broken: [NeedRow] = [], todo: [NeedRow] = []
		for (i, n) in all.enumerated() {
			let nz = n["nz"] as? String ?? ""
			if !nz.isEmpty && nz != view { continue }
			let key = "w\(i)", text = n["text"] as? String ?? ""
			let theirs = pageRow(text, zone: n["zone"] as? String ?? "")
			var parts = (n["parts"] as? [[String: Any]] ?? []).enumerated().map { j, p in
				NeedPart(id: j, kind: p["kind"] as? String ?? "line", text: p["text"] as? String ?? "",
				         buttons: NeedsModel.swapped(NeedsModel.helperButtons(p["buttons"] as? [[String: Any]] ?? [], "\(key)p\(j)"),
				                                     theirs?.parts.first(where: { $0.text == p["text"] as? String ?? "" })?.buttons ?? []))
			}
			// A note the page drew on its row once a button was pressed (Committing, the commit's Undo, a refusal): the helper's row has none (M4).
			for note in theirs?.parts ?? [] where note.kind == "note" && !parts.contains(where: { $0.kind == "note" && $0.text == note.text }) {
				parts.append(NeedPart(id: parts.count, kind: "note", text: note.text, buttons: note.buttons))
			}
			var buttons = NeedsModel.swapped(NeedsModel.helperButtons(n["buttons"] as? [[String: Any]] ?? [], key), theirs?.buttons ?? [])
			// The note of a commit this app sent from the row (P7c), when no page drew its own.
			if theirs == nil, let zone = buttons.first(where: { $0.req?["verb"] as? String == "commit-files" })?.req?["zone"] as? String, let note = commitNotes[zone] {
				parts.append(NeedsModel.commitPart(parts.count, key, note))
				if note.undo != nil { buttons.removeAll { $0.req?["verb"] as? String == "commit-files" } }      // committed: Commit them goes, as on the page
			}
			let row = NeedRow(id: key, text: text, zone: n["zone"] as? String ?? "", late: n["late"] as? String ?? "",
			                  level: n["level"] as? String ?? "", parts: parts,
			                  buttons: buttons,
			                  session: nil, place: "", nz: nz, kind: n["kind"] as? String ?? "")
			if n["group"] as? String == "broken" { broken.append(row) } else { todo.append(row) }
		}
		// A row the page still shows with a note on it, such as the commit's Undo, after the helper has dropped it (the files are committed): the
		// page's row stays, with its own buttons, as the page keeps it until its next build (M4).
		let sent = Set(all.map { "\($0["text"] as? String ?? "")\u{1F}\($0["zone"] as? String ?? "")" })        // by words and zone (N1)
		for g in page.loaded ? page.groups : [] {
			for r in g.rows where !sent.contains("\(r.text)\u{1F}\(r.zone)") && r.parts.contains(where: { $0.kind == "note" && $0.buttons.contains { NeedsModel.isPageToken($0.id) } }) {
				if g.id == "broken" { broken.append(r) } else { todo.append(r) }
			}
		}
		// A row this app committed from, which the helper no longer sends: it stays with its note and its Undo, as the page kept its own (P7c).
		let shown = Set((broken + todo).map { "\($0.text)\u{1F}\($0.zone)" })
		for (zone, row) in commitRows.sorted(by: { $0.key < $1.key }) where !shown.contains("\(row.text)\u{1F}\(row.zone)") {
			guard let note = commitNotes[zone] else { continue }
			let parts = row.parts.filter { $0.kind != "note" } + [NeedsModel.commitPart(row.parts.count, row.id, note)]
			todo.append(NeedRow(id: row.id, text: row.text, zone: row.zone, late: row.late, level: row.level, parts: parts,
			                    buttons: row.buttons.filter { $0.req?["verb"] as? String != "commit-files" }, session: nil, place: "", nz: row.nz, kind: row.kind))
		}
		groups = (broken.isEmpty ? [] : [NeedGroup(id: "broken", name: "Broken", rows: broken)]) + (todo.isEmpty ? [] : [NeedGroup(id: "todo", name: "To do", rows: todo)])
	}

	static func commitPart(_ id: Int, _ key: String, _ note: (text: String, undo: [String: Any]?)) -> NeedPart {
		NeedPart(id: id, kind: "note", text: note.text,
		         buttons: note.undo.map { [NeedButton(id: key + "-undo", label: "Undo", alt: false, nav: false, req: $0, say: "Undoing\u{2026}")] } ?? [])
	}

	// The reply to a commit, or to its Undo, sent from a row with no page (P7c): the row's note says it, as the page's COMMIT_JS did.
	func replied(_ q: [String: Any], _ out: [String: Any]) {
		guard q["verb"] as? String == "commit-files" else { return }
		let ok = out["ok"] as? Bool == true
		let say = out["say"] as? String ?? (ok ? "Done." : "Nothing was committed.")
		if let undo = q["undo"] as? String {
			guard let zone = commitNotes.first(where: { $0.value.undo?["undo"] as? String == undo })?.key else { return }
			commitNotes[zone] = (say, ok ? nil : commitNotes[zone]?.undo)
		} else if let zone = q["zone"] as? String {
			if ok, let b = out["bounded"] as? [String: Any], let commit = b["commit"] as? String {
				commitNotes[zone] = (say, ["verb": "commit-files", "undo": commit, "repo": b["repo"] as? String ?? ""])
			} else {
				commitNotes[zone] = (say, nil)
			}
		}
		compose()
		redraw()
	}

	// The page's row for the inboxes, whatever count its words say: its main button is the app's Process the Inbox, or its links open an inbox, or its
	// words are the page's sentence for them (L4).
	static func isInboxRow(_ r: NeedRow, label: String?) -> Bool {
		if let label, !label.isEmpty, r.buttons.contains(where: { !$0.nav && $0.label == label }) { return true }
		if r.buttons.contains(where: { $0.nav && $0.label.hasPrefix("Open the ") && $0.label.hasSuffix(" inbox") }) { return true }
		return r.text.range(of: #"^\d+ items? waiting in the inbox(es)?$"#, options: .regularExpression) != nil
	}

	func compose() {
		guard let h = helper else {
			whole = false
			(lead, calm, groups, sessions, loaded) = (page.lead, page.calm, page.groups, page.sessions, page.loaded)
			return
		}
		if let all = h["all"] as? [[String: Any]] {
			whole = true
			composeWhole(h, all)
			composeSessions(h)
			lead = NeedsModel.leadSaid(groups.reduce(0) { $0 + $1.rows.count } + sessions.count)
			calm = groups.allSatisfy { $0.rows.isEmpty } && sessions.isEmpty
			loaded = true
			return
		}
		whole = false
		let mine = (h["needs"] as? [[String: Any]] ?? []).enumerated().map { i, n -> (String, NeedRow) in
			let start = n["act"] as? String == "start" && !(n["button"] as? String ?? "").isEmpty
			let level = ["critical": "crit", "warning": "warn"][n["level"] as? String ?? ""] ?? "warn"
			return (n["group"] as? String ?? "todo",
			        NeedRow(id: "h\(i)", text: n["text"] as? String ?? "", zone: n["zone"] as? String ?? "", late: n["late"] as? String ?? "", level: level, parts: [],
			                buttons: start ? [NeedButton(id: "inbox", label: n["button"] as? String ?? "", alt: false, nav: false)] : [], session: nil, place: ""))
		}
		var out = page.loaded ? page.groups : []
		for (i, (g, row)) in mine.enumerated() {
			let n = (h["needs"] as? [[String: Any]] ?? [])[i]
			let inbox = n["kind"] as? String == "inbox"
			// The page's row for the same thing: the inboxes' row by its kind (L4), so a count that moved between the page's build and the
			// helper's read never draws it twice; any other row by its words.
			var at: (Int, Int)?
			for (gi, group) in out.enumerated() {
				if let ri = group.rows.firstIndex(where: { inbox ? NeedsModel.isInboxRow($0, label: row.buttons.first?.label) : $0.text == row.text }) { at = (gi, ri); break }
			}
			if let (gi, ri) = at {
				// The page's own row for the inboxes keeps its links beside; its Process button asks the app, and its words are the helper's, which is newer.
				var rows = out[gi].rows
				let old = rows[ri], label = row.buttons.first?.label
				rows[ri] = NeedRow(id: old.id, text: inbox ? row.text : old.text, zone: inbox ? row.zone : old.zone, late: old.late, level: old.level, parts: old.parts,
				                   buttons: old.buttons.map { $0.label == label && !$0.nav ? NeedButton(id: "inbox", label: $0.label, alt: $0.alt, nav: false) : $0 },
				                   session: nil, place: old.place)
				out[gi] = NeedGroup(id: out[gi].id, name: out[gi].name, rows: rows)
			} else if let gi = out.firstIndex(where: { $0.id == g }) {
				out[gi] = NeedGroup(id: g, name: out[gi].name, rows: out[gi].rows + [row])
			} else {
				out.append(NeedGroup(id: g, name: g == "broken" ? "Broken" : "To do", rows: [row]))
			}
		}
		groups = out
		composeSessions(h)
		lead = page.loaded ? page.lead : h["lead"] as? String ?? ""
		calm = groups.allSatisfy { $0.rows.isEmpty } && sessions.isEmpty
		loaded = true
	}

	func composeSessions(_ h: [String: Any]) {
		sessions = (h["rows"] as? [[String: Any]] ?? []).map { r in
			let id = r["id"].map { "\($0)" } ?? "", go = r["go"] as? Bool == true
			return NeedRow(id: "s" + id, text: r["name"] as? String ?? "", zone: r["what"] as? String ?? "", late: "", level: "", parts: [],
			               buttons: go ? [NeedButton(id: "go", label: "Go to it", alt: false, nav: false)] : [], session: go ? id : nil, place: r["place"] as? String ?? "")
		}
	}

	func tap(_ row: NeedRow, _ b: NeedButton) {
		sent.append(b.label)
		if let s = row.session { go(s) }
		else if b.id == "inbox" { inbox() }
		else if let req = b.req, req["verb"] as? String == "commit-files", !NeedsModel.isPageToken(b.id) {
			// Commit them, or its Undo, with no page to draw the note (P7c): "Committing…" on the row, then the reply's note
			if let zone = req["zone"] as? String {
				commitNotes[zone] = ("Committing\u{2026}", nil)
				commitRows[zone] = row
			}
			act(req, b.say)
			compose(); redraw()
		}
		else if let req = b.req { act(req, b.say) }          // P6a: the page's request, through act(), which notes it once handed on
		else if !b.setting.isEmpty {
			settings(b.setting)
			if b.setting == "about" && b.label == "Try again" { retryUpdate() }      // the helper's Try again: the update starts, as the page's did (P7c)
		}
		else if b.nav, b.href.hasPrefix("#"), card(String(b.href.dropFirst())) { return }
		else if whole {
			if NeedsModel.isPageToken(b.id) { press(b.id) }      // M4: the page's own button, where the helper's would do less (decision 4)
			else if b.nav { nav(b.href, b.tz) }                    // a row the helper sent has no button on a page to press
		}
		else { press(b.id) }
	}

	// A click on the row itself does what its first (main) button does only when that button is a link on the page, as a row link would: a button may write
	// (answer a question, commit, process an inbox), and a stray click on a row must not. Otherwise the row click does nothing; the buttons work as before.
	func tapRow(_ row: NeedRow) {
		if let b = row.buttons.first, b.nav { tap(row, b) }
	}

	// The card as text: the same lines the page's own card gives (tools/app_check.py PAGE_NEEDS_LINES).
	func lines() -> [String] {
		if !loaded { return [] }                          // the page has no card to compare with
		var out = ["waiting: " + lead]
		for g in groups {
			out.append("  group: \(g.name) | \(g.rows.count)")
			for r in g.rows {
				out.append("    need: \(r.text) | \(r.zone) | \(r.late) | " + r.buttons.map { $0.label }.joined(separator: ", "))
				for p in r.parts { out.append("      \(p.kind): \(p.text) | " + p.buttons.map { $0.label }.joined(separator: ", ")) }
			}
		}
		for s in sessions { out.append("  session: \(s.text) | \(s.zone) | " + (s.buttons.first?.label ?? s.place)) }
		return out
	}
}

struct NeedsSectionView: View {
	@ObservedObject var m: NeedsModel

	var body: some View {
		VStack(alignment: .leading, spacing: 0) {
			ForEach(m.groups) { g in
				HStack { Text(g.name).font(.subheadline.bold()); Text("\(g.rows.count)").font(.caption).foregroundColor(.secondary) }.padding(.top, 6)
				ForEach(g.rows) { r in NeedRowView(m: m, row: r); Divider() }
			}
			ForEach(m.sessions) { r in NeedRowView(m: m, row: r); Divider() }
		}
	}
}

struct NeedRowView: View {
	@ObservedObject var m: NeedsModel
	let row: NeedRow

	// A bordered button, as the Your work card's: the accessibility tree has it as a button with the page's label (a link-style button was a link there,
	// which a tree read for buttons did not find), and its target is the whole control, not the glyphs of its words.
	func needButton(_ b: NeedButton) -> some View {
		Button(b.label) { m.tap(row, b) }.buttonStyle(.bordered).controlSize(.small).accessibilityLabel(b.label)
	}

	var body: some View {
		VStack(alignment: .leading, spacing: 2) {
			HStack(alignment: .firstTextBaseline, spacing: 8) {
				Circle().fill(row.level == "crit" ? Color.red : row.level == "warn" ? Color.orange : Color.accentColor).frame(width: 8, height: 8)
				Text(row.text).fontWeight(.semibold)
				Text(row.zone).font(.caption).foregroundColor(.secondary)
				if !row.late.isEmpty { Text(row.late).font(.caption).foregroundColor(.secondary) }
				Spacer()
				ForEach(row.buttons) { b in needButton(b) }
				if row.session != nil || row.buttons.isEmpty, !row.place.isEmpty { Text(row.place).font(.caption).foregroundColor(.secondary) }
			}
			.contentShape(Rectangle()).onTapGesture { m.tapRow(row) }
			ForEach(row.parts) { p in
				HStack(spacing: 8) {
					Text(p.text).font(.caption).foregroundColor(p.kind == "note" ? .primary : .secondary)
					Spacer()
					ForEach(p.buttons) { b in needButton(b) }
				}.padding(.leading, 16)
			}
		}.padding(.vertical, 5)
	}
}
