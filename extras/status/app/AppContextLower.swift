import AppKit
import SwiftUI

// The Context tab's lower part, drawn by the app (0.97.0, P7c): the card's own lines, *Kept by you* with its Remove and Undo, *Tidied for you* with
// its Undo, and the wall overrides' line. All of it comes in the helper's `context` document (`lines`, `kept`, `kepthelp`, `tidied`, `overrides`, `wallgo`), read
// from the functions the page's card was built from. A button sends the request the page's button sent, through the one owner of requests
// (AppActions.swift `act()`, then page_action.py). Nothing here writes a file.

struct CtxLowerRow: Identifiable {
	var id: String
	var where_ = "", name = "", text = "", note = "", button = ""
	var send: CtxJSON = [:]
}

struct CtxKept: Identifiable {
	var id: String { scope }
	var scope = "", name = ""
	var rows: [CtxLowerRow] = []
}

// A place with a wiki question that changed since the last check (#947): a number, never a word of it. `scope` is "Zones/Work" or "Wikis/Knowledge".
struct CtxChanged: Identifiable {
	var id: String { scope }
	var scope = "", name = ""
	var count = 0
}

struct CtxLower {
	var changed: [CtxChanged] = []
	var lines: [String] = []
	var kept: [CtxKept] = []
	var keptHelp = "", keptDetails = ""       // the help text and Details line under each Kept by you, as the page's card drew them (`kepthelp`)
	var tidied: [CtxLowerRow] = []
	var overrides: [Date] = []
	var wallgo = ""
}

func ctxLowerRow(_ r: Any) -> CtxLowerRow? {
	guard let r = r as? CtxJSON, let send = r["send"] as? CtxJSON, let verb = send["verb"] as? String, !verb.isEmpty else { return nil }
	let key = (try? JSONSerialization.data(withJSONObject: send, options: [.sortedKeys])).map { String(decoding: $0, as: UTF8.self) } ?? verb
	return CtxLowerRow(id: key, where_: ctxText(r, "where"), name: ctxText(r, "name"), text: ctxText(r, "text"), note: ctxText(r, "note"),
	                   button: ctxText(r, "button"), send: send)
}

let ctxOverTime: DateFormatter = {
	let f = DateFormatter()
	f.locale = Locale(identifier: "en_US_POSIX")
	f.dateFormat = "yyyy-MM-dd'T'HH:mm:ss"
	return f
}()

// The lower part of a `context` document; a document of an extra of before 0.97.0 has none, and each part is then empty.
func ctxLowerParse(_ doc: CtxJSON) -> CtxLower {
	var out = CtxLower()
	out.lines = (doc["lines"] as? [Any] ?? []).compactMap { $0 as? String }.filter { !$0.isEmpty }
	for k in doc["kept"] as? [CtxJSON] ?? [] {
		let rows = (k["rows"] as? [Any] ?? []).compactMap(ctxLowerRow)
		if !rows.isEmpty { out.kept.append(CtxKept(scope: ctxText(k, "scope"), name: ctxText(k, "name"), rows: rows)) }
	}
	if let h = doc["kepthelp"] as? CtxJSON { out.keptHelp = ctxText(h, "text"); out.keptDetails = ctxText(h, "details") }
	out.tidied = (doc["tidied"] as? [Any] ?? []).compactMap(ctxLowerRow)
	out.changed = (doc["changed"] as? [CtxJSON] ?? []).compactMap { r in
		guard let n = r["count"] as? Int, n > 0, !ctxText(r, "scope").isEmpty else { return nil }
		return CtxChanged(scope: ctxText(r, "scope"), name: ctxText(r, "name"), count: n)
	}
	out.overrides = (doc["overrides"] as? [Any] ?? []).compactMap { ($0 as? String).flatMap { ctxOverTime.date(from: String($0.prefix(19))) } }
	out.wallgo = doc["wallgo"] as? String ?? ""
	return out
}

// The page's Context card header said the kept check's counts beside its title (status.py's `found`): "1 error · 2 warnings", each only when it
// is not 0. Read from the helper's `check` document; a result with no count, or none kept, says nothing, never a pass.
func ctxCheckCount(_ doc: [String: Any]) -> String {
	guard let result = (doc["kept"] as? [String: Any])?["result"] as? [String: Any] else { return "" }
	let counts = doc["yours"] as? [String: Any] ?? result          // what stands in the closed line is in no count (#970); an older helper says none
	var parts: [String] = []
	for (key, one) in [("errors", "error"), ("warnings", "warning")] {
		if let n = counts[key] as? Int, n > 0 { parts.append("\(n) \(one)\(n == 1 ? "" : "s")") }
	}
	return parts.joined(separator: " \u{00B7} ")
}

// The overrides' line, as the page said it: "2 wall overrides since Monday", for the ones newer than the last time it was seen; none the first time.
func ctxOverLine(_ times: [Date], seen: Date?, now: Date = Date()) -> String {
	guard let seen else { return "" }
	let n = times.filter { $0 > seen }.count
	guard n > 0 else { return "" }
	let days = now.timeIntervalSince(seen) / 86400
	let f = DateFormatter()
	f.locale = Locale(identifier: "en_GB")
	f.dateFormat = days < 6 ? "EEEE" : "d MMM"
	let when = Calendar.current.isDate(seen, inSameDayAs: now) ? "earlier today" : f.string(from: seen)
	return "\(n) wall override\(n == 1 ? "" : "s") since \(when)"
}

func ctxChangedLine(_ count: Int, _ state: String) -> String {
	let said = "\(count) question\(count == 1 ? "" : "s") changed since the last check."
	return state == "running" ? said + " Checking now\u{2026}" : state == "failed" ? said + " The check did not finish." : said
}

extension ContextModel {
	// *Check these now* (#947): the helper is asked for the `check` duty alone. While it runs the line says so; a run that did not finish keeps the line.
	func checkPressed() {
		if checkState == "running" { return }
		checkState = checkNow() ? "running" : "failed"
		redraw()
	}

	func checkAnswered(finished: Bool) {
		guard checkState == "running" else { return }
		checkState = finished ? "" : "failed"
		redraw()
	}

	var lowerShown: CtxLower {
		var l = lower
		l.kept = l.kept.map { k in var k = k; k.rows = k.rows.filter { !lowerSent.contains($0.id) }; return k }.filter { !$0.rows.isEmpty }
		l.tidied = l.tidied.filter { !lowerSent.contains($0.id) }
		return l
	}

	// A row's button: the page's request, through act(). The row goes at once, as the page's did on an ok reply; the next document shows it again
	// if the request did not take.
	func lowerPress(_ row: CtxLowerRow) {
		lowerSent.insert(row.id)
		send(row.send)
		redraw()
	}

	// Which of the lower part's lists are open: collapsed at first, as the page's were; for the session only.
	func lowerOpenBinding(_ key: String) -> Binding<Bool> {
		Binding(get: { [weak self] in self?.lowerOpen.contains(key) ?? false },
		        set: { [weak self] on in if on { self?.lowerOpen.insert(key) } else { self?.lowerOpen.remove(key) }; self?.redraw() })
	}

	func overLine() -> String { ctxOverLine(lower.overrides, seen: overSeen) }

	func overPressed() {
		overSeen = Date()
		overSeenChanged?(overSeen!)
		if !lower.wallgo.isEmpty { open(lower.wallgo) }
		redraw()
	}

	func lowerState() -> [String: Any] {
		let l = lowerShown
		return ["checkCount": checkCount, "changed": l.changed.map { ["scope": $0.scope, "name": $0.name, "text": ctxChangedLine($0.count, checkState)] }, "checkState": checkState, "lines": l.lines, "keptHelp": l.keptHelp, "keptDetails": l.keptDetails, "kept": l.kept.map { ["scope": $0.scope, "name": $0.name, "rows": $0.rows.map { ["where": $0.where_, "name": $0.name, "text": $0.text, "note": $0.note, "button": $0.button] }] },
		        "tidied": l.tidied.map { ["text": $0.text, "note": $0.note, "button": $0.button] }, "over": overLine(), "lowerSent": lowerSent.count, "small": smallState(), "smallTitle": smallShown.isEmpty ? "" : ctxSmallTitle(smallShown.count)]
	}
}

// One line for each place that has a changed question, each with its own number, never added together. `scope` "" is every place.
struct ContextChangedView: View {
	@ObservedObject var m: ContextModel
	var scope = ""
	var body: some View {
		ForEach(m.lowerShown.changed.filter { scope.isEmpty || $0.scope == scope }) { c in
			HStack(spacing: 8) {
				if m.checkState == "running" { ProgressView().controlSize(.small).accessibilityIdentifier("ctx-changed-progress") }
				if m.checkState == "failed" { Image(systemName: "exclamationmark.triangle.fill").foregroundColor(StInk.warning).accessibilityLabel("Warning") }
				Text(verbatim: (scope.isEmpty ? c.name + " \u{00B7} " : "") + ctxChangedLine(c.count, m.checkState)).font(.callout).foregroundColor(PageMeasure.soft)
					.fixedSize(horizontal: false, vertical: true).accessibilityIdentifier("ctx-changed-" + c.scope)
				Spacer(minLength: 8)
				Button("Check these now") { m.checkPressed() }.controlSize(.small).disabled(m.checkState == "running")
					.accessibilityIdentifier("ctx-check-now-" + c.scope)
			}
			.frame(maxWidth: .infinity, alignment: .leading)
		}
	}
}

struct ContextLowerView: View {
	@ObservedObject var m: ContextModel
	var body: some View {
		let l = m.lowerShown
		let over = m.overLine()
		if !over.isEmpty {
			Button(over) { m.overPressed() }.buttonStyle(.link).font(.callout).accessibilityIdentifier("ctx-over")
		}
		ForEach(Array((m.scopes.isEmpty ? [] : l.lines).enumerated()), id: \.offset) { _, line in      // counts and ages stand with a list only (#969)
			Text(verbatim: line).font(.callout).foregroundColor(.secondary).fixedSize(horizontal: false, vertical: true).accessibilityIdentifier("ctx-line")
		}
		if !l.kept.isEmpty {
			VStack(alignment: .leading, spacing: 4) {
				ForEach(l.kept) { k in
					DisclosureGroup(isExpanded: m.lowerOpenBinding("kept:" + k.scope)) {
						ContextKeptHelpView(m: m, l: l, scope: k.scope)
						ForEach(k.rows) { r in ContextLowerRowView(m: m, r: r, ident: "ctx-kept") }
					} label: {
						HStack(spacing: 6) {
							Text(verbatim: "Kept by you \u{00B7} \(k.rows.count)").font(.callout.weight(.semibold))
							if !k.name.isEmpty { Text(verbatim: k.name).font(.callout).foregroundColor(.secondary) }
						}
					}
					.accessibilityIdentifier("ctx-kept-" + (k.scope.isEmpty ? "other" : k.scope))
				}
			}
			.padding(.top, 6)
		}
		if !l.tidied.isEmpty {
			DisclosureGroup(isExpanded: m.lowerOpenBinding("tidied")) {
				ForEach(l.tidied) { r in ContextLowerRowView(m: m, r: r, ident: "ctx-tidied") }
			} label: {
				Text(verbatim: "Tidied for you \u{00B7} \(l.tidied.count)").font(.callout.weight(.semibold))
			}
			.accessibilityIdentifier("ctx-tidied")
			.padding(.top, 6)
		}
		ContextClosedView(m: m)          // last: an open list pushes neither Undo nor what the user kept out of reach
	}
}

// The answer names the page's help text set in italics (questions_panel.KEPT_HELP's <i> spans). The document carries plain text, so the app finds
// them by their words; a name not found is left plain, and with none found the text is drawn as it came.
let ctxKeptHelpItalic = ["The words are mine, keep them", "Leave it as it is"]

func ctxEmphasised(_ text: String, _ names: [String] = ctxKeptHelpItalic) -> AttributedString {
	var out = AttributedString(text)
	for name in names where !name.isEmpty {
		if let r = out.range(of: name) { out[r].inlinePresentationIntent = .emphasized }
	}
	return out
}

// Kept by you's help text and its Details line, under each place, as the page's card drew them: the words wrap at any width.
struct ContextKeptHelpView: View {
	@ObservedObject var m: ContextModel
	var l: CtxLower
	var scope: String
	var body: some View {
		if !l.keptHelp.isEmpty {
			// Left, from the heading's edge, its frame the width of the list (round 2 of the design gate: at 1280 it sat 160 points in)
			Text(ctxEmphasised(l.keptHelp)).font(.caption).foregroundColor(.secondary).multilineTextAlignment(.leading)
				.fixedSize(horizontal: false, vertical: true).frame(maxWidth: .infinity, alignment: .leading)
				.accessibilityIdentifier("ctx-kept-help")
		}
		if !l.keptDetails.isEmpty {
			DisclosureGroup(isExpanded: m.lowerOpenBinding("keptdetails:" + scope)) {
				Text(verbatim: l.keptDetails).font(.caption).foregroundColor(.secondary).textSelection(.enabled).multilineTextAlignment(.leading)
					.fixedSize(horizontal: false, vertical: true).frame(maxWidth: .infinity, alignment: .leading)
					.accessibilityIdentifier("ctx-kept-details")
			} label: {
				Text(verbatim: "Details").font(.caption)
			}
			.frame(maxWidth: .infinity, alignment: .leading)
			.accessibilityIdentifier("ctx-kept-details-line")
		}
	}
}

struct ContextLowerRowView: View {
	@ObservedObject var m: ContextModel
	var r: CtxLowerRow
	var ident: String
	var body: some View {
		HStack(alignment: .top, spacing: 10) {
			VStack(alignment: .leading, spacing: 2) {
				if !r.where_.isEmpty { Text(verbatim: r.where_).font(.caption).foregroundColor(.secondary) }
				if !r.name.isEmpty { Text(verbatim: r.name).font(.callout) }
				if !r.text.isEmpty { Text(verbatim: r.text).font(.callout).fixedSize(horizontal: false, vertical: true) }
				if !r.note.isEmpty { Text(verbatim: r.note).font(.caption).foregroundColor(.secondary).fixedSize(horizontal: false, vertical: true) }
			}
			Spacer()
			Button(r.button.isEmpty ? "Undo" : r.button) { m.lowerPress(r) }.controlSize(.small).accessibilityIdentifier(ident + "-button")
		}
		.padding(.vertical, 3)
		.accessibilityIdentifier(ident + "-row")
	}
}
