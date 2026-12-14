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
	var acted: [String] = []                          // --drive: what the helper's rows asked the app to do
	var page: (lead: String, calm: Bool, groups: [NeedGroup], sessions: [NeedRow], loaded: Bool) = ("", true, [], [], false)
	var card: (String) -> Bool = { _ in false }       // a link to a card of the Status tab the app draws: the app opens the tab at that card (L4)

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
		helper = doc
		compose()
	}

	// The list from the two sources. The sessions and the inboxes' row are the helper's; the rest is the page's card, where one is loaded. Where
	// the page has its own row for the inboxes, that row stays, with its Process button asking the app, so it is never there twice. The lead sentence is the page's while a page
	// counts what only it knows, and the helper's where there is no page.
	func compose() {
		guard let h = helper else {
			(lead, calm, groups, sessions, loaded) = (page.lead, page.calm, page.groups, page.sessions, page.loaded)
			return
		}
		let mine = (h["needs"] as? [[String: Any]] ?? []).enumerated().map { i, n -> (String, NeedRow) in
			let start = n["act"] as? String == "start" && !(n["button"] as? String ?? "").isEmpty
			let level = ["critical": "crit", "warning": "warn"][n["level"] as? String ?? ""] ?? "warn"
			return (n["group"] as? String ?? "todo",
			        NeedRow(id: "h\(i)", text: n["text"] as? String ?? "", zone: n["zone"] as? String ?? "", late: n["late"] as? String ?? "", level: level, parts: [],
			                buttons: start ? [NeedButton(id: "inbox", label: n["button"] as? String ?? "", alt: false, nav: false)] : [], session: nil, place: ""))
		}
		var out = page.loaded ? page.groups : []
		for (g, row) in mine {
			if let gi = out.firstIndex(where: { $0.id == g }) {
				var rows = out[gi].rows
				if let ri = rows.firstIndex(where: { $0.text == row.text }) {
					// The page's own row for the inboxes stays as the page draws it, its links beside; its Process button asks the app.
					let old = rows[ri], label = row.buttons.first?.label
					rows[ri] = NeedRow(id: old.id, text: old.text, zone: old.zone, late: old.late, level: old.level, parts: old.parts,
					                   buttons: old.buttons.map { $0.label == label && !$0.nav ? NeedButton(id: "inbox", label: $0.label, alt: $0.alt, nav: false) : $0 },
					                   session: nil, place: old.place)
				} else { rows.append(row) }
				out[gi] = NeedGroup(id: g, name: out[gi].name, rows: rows)
			} else {
				out.append(NeedGroup(id: g, name: g == "broken" ? "Broken" : "To do", rows: [row]))
			}
		}
		groups = out
		sessions = (h["rows"] as? [[String: Any]] ?? []).map { r in
			let id = r["id"].map { "\($0)" } ?? "", go = r["go"] as? Bool == true
			return NeedRow(id: "s" + id, text: r["name"] as? String ?? "", zone: r["what"] as? String ?? "", late: "", level: "", parts: [],
			               buttons: go ? [NeedButton(id: "go", label: "Go to it", alt: false, nav: false)] : [], session: go ? id : nil, place: r["place"] as? String ?? "")
		}
		lead = page.loaded ? page.lead : h["lead"] as? String ?? ""
		calm = groups.allSatisfy { $0.rows.isEmpty } && sessions.isEmpty
		loaded = true
	}

	func tap(_ row: NeedRow, _ b: NeedButton) {
		sent.append(b.label)
		if let s = row.session { acted.append("go " + s); go(s) }
		else if b.id == "inbox" { acted.append("inbox-run"); inbox() }
		else if b.nav, b.href.hasPrefix("#"), card(String(b.href.dropFirst())) { return }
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
