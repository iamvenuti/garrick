// Waiting on you now, drawn by the app (0.90.0, L1): the lead sentence, what the page knows from its records (a failed job, late actions,
// the inboxes, a question, files not committed), and the sessions that wait. The page's own card stays in its document, hidden; the app
// reads what that card says (the page's own `waiting_card`, `need_groups` and WAITING_JS made it) and draws it as a list. A button here
// presses the page's button, so one request goes out, the same bytes as the page's own. Go to it asks the app, as the page's does.
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import AppKit
import SwiftUI
import WebKit

struct NeedButton: Identifiable {
	let id: Int
	let label: String
	let alt: Bool
}

struct NeedRow: Identifiable {
	let id: String
	let text: String
	let zone: String
	let late: String
	let level: String
	let lines: [String]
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
	var sent: [String] = []
	var read: (@escaping (String) -> Void) -> Void = { _ in }
	var press: (Int) -> Void = { _ in }
	var go: (String) -> Void = { _ in }

	// The page's card as JSON: each button of a row is given a number the page's own button answers to.
	static let extract = """
	(function(){var c=document.getElementById('waiting-now');if(!c)return '';var n=0;var t=function(x){return x?x.textContent.replace(/\\s+/g,' ').trim():''};
	var out={lead:t(c.querySelector('h2')),calm:c.classList.contains('calm'),groups:[],sessions:[]};
	function btns(r){var b=[];[].forEach.call(r.querySelectorAll('.act,.alt'),function(e){n++;e.setAttribute('data-nat',n);b.push({t:n,label:t(e),alt:e.classList.contains('alt')})});return b}
	[].forEach.call(c.querySelectorAll('#wneeds .wgroup'),function(g){var rows=[];[].forEach.call(g.querySelectorAll('.wneed'),function(r){if(r.hidden)return;
	var ico=r.querySelector('.wico');rows.push({text:t(r.querySelector('.wname')),zone:t(r.querySelector('.wwhat')),late:t(r.querySelector('.wfor')),level:ico?ico.className.replace('wico','').trim():'',
	lines:[].map.call(r.querySelectorAll('.wlate .trow'),function(x){var k=x.cloneNode(true);[].forEach.call(k.querySelectorAll('.act,.alt,button'),function(y){y.remove()});return t(k)}),buttons:btns(r)})});
	var h=g.querySelector('.wgh');out.groups.push({g:g.dataset.g||'',name:h&&h.firstChild?h.firstChild.textContent.trim():'',rows:rows})});
	[].forEach.call(c.querySelectorAll('#wrows .wrow'),function(r){var go=r.querySelector('[data-wgo]');out.sessions.push({id:r.dataset.id||'',text:t(r.querySelector('.wname')),what:t(r.querySelector('.wwhat')),
	place:t(r.querySelector('.wwhere')),go:go?go.getAttribute('data-wgo'):''})});
	return JSON.stringify(out)})()
	"""

	func refresh() {
		read { [weak self] json in self?.apply(json) }
	}

	func apply(_ json: String) {
		guard let data = json.data(using: .utf8), let d = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any] else { loaded = false; return }
		lead = d["lead"] as? String ?? ""
		calm = d["calm"] as? Bool ?? true
		groups = (d["groups"] as? [[String: Any]] ?? []).map { g in
			NeedGroup(id: g["g"] as? String ?? "", name: g["name"] as? String ?? "", rows: (g["rows"] as? [[String: Any]] ?? []).enumerated().map { i, r in
				NeedRow(id: "\(g["g"] as? String ?? "")\(i)", text: r["text"] as? String ?? "", zone: r["zone"] as? String ?? "", late: r["late"] as? String ?? "",
				        level: r["level"] as? String ?? "", lines: r["lines"] as? [String] ?? [],
				        buttons: (r["buttons"] as? [[String: Any]] ?? []).map { NeedButton(id: $0["t"] as? Int ?? 0, label: $0["label"] as? String ?? "", alt: $0["alt"] as? Bool ?? false) },
				        session: nil, place: "")
			})
		}.filter { !$0.rows.isEmpty }
		sessions = (d["sessions"] as? [[String: Any]] ?? []).map { s in
			let go = s["go"] as? String ?? ""
			return NeedRow(id: "s" + (s["id"] as? String ?? ""), text: s["text"] as? String ?? "", zone: s["what"] as? String ?? "", late: "", level: "",
			               lines: [], buttons: go.isEmpty ? [] : [NeedButton(id: 0, label: "Go to it", alt: false)], session: go.isEmpty ? nil : go, place: s["place"] as? String ?? "")
		}
		loaded = true
	}

	func tap(_ row: NeedRow, _ b: NeedButton) {
		sent.append(b.label)
		if let s = row.session { go(s) } else { press(b.id) }
	}

	// The card as text: the same lines the page's own card gives (tools/app_check.py PAGE_NEEDS_LINES).
	func lines() -> [String] {
		if !loaded { return [] }                          // the page has no card to compare with
		var out = ["waiting: " + lead]
		for g in groups {
			out.append("  group: \(g.name) | \(g.rows.count)")
			for r in g.rows {
				out.append("    need: \(r.text) | \(r.zone) | \(r.late) | " + r.buttons.map { $0.label }.joined(separator: ", "))
				for l in r.lines { out.append("      line: " + l) }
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
			Text(m.lead).font(.headline).padding(.bottom, m.calm ? 0 : 6)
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

	var body: some View {
		VStack(alignment: .leading, spacing: 2) {
			HStack(alignment: .firstTextBaseline, spacing: 8) {
				Circle().fill(row.level == "crit" ? Color.red : row.level == "warn" ? Color.orange : Color.accentColor).frame(width: 8, height: 8)
				Text(row.text).fontWeight(.semibold)
				Text(row.zone).font(.caption).foregroundColor(.secondary)
				if !row.late.isEmpty { Text(row.late).font(.caption).foregroundColor(.secondary) }
				Spacer()
				ForEach(row.buttons) { b in
					Button(b.label) { m.tap(row, b) }.buttonStyle(.link).controlSize(.small)
				}
				if row.session != nil || row.buttons.isEmpty, !row.place.isEmpty { Text(row.place).font(.caption).foregroundColor(.secondary) }
			}
			ForEach(Array(row.lines.enumerated()), id: \.offset) { _, l in Text(l).font(.caption).foregroundColor(.secondary).padding(.leading, 16) }
		}.padding(.vertical, 5)
	}
}
