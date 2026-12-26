// The Context tab's draft copies (0.109.0, #994): a connection made a copy of a note that revises it, and the owner settles it here. The list comes in the
// helper's `context` document (`copies`, view_context.py); a document of an older helper has none, and nothing is drawn. Compare asks page_action.py for the
// differences (`copy-look`, which only reads). Replace the original and Discard the copy are one request each, and so is Undo: page_action.py makes each one
// commit in the zone. A request carries what the screen showed, so a text that changed since is refused. Nothing here writes a file.
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import SwiftUI

struct CtxDraft: Identifiable, Equatable {
	var zone = "", file = "", name = "", original = "", place = "", by = "", state = "", created = ""
	var id: String { zone + "/" + file }
	var made: String {
		let day = ctxDraftDay(created)
		let who = (by.isEmpty ? "" : " by \(by)") + (day.isEmpty ? "" : " on \(day)")
		return [who.isEmpty ? "" : "Made" + who, place, zone].filter { !$0.isEmpty }.joined(separator: " \u{00B7} ")
	}
}

// The day a draft was made, as the app says a day: "4 Dec", with the year when it is not this one. "" for no day, as an older helper sends none.
func ctxDraftDay(_ iso: String, now: Date = Date()) -> String {
	let read = DateFormatter()
	read.locale = Locale(identifier: "en_US_POSIX")
	read.dateFormat = "yyyy-MM-dd"
	guard let d = read.date(from: iso) else { return "" }
	let say = DateFormatter()
	say.locale = Locale(identifier: "en_GB")
	say.dateFormat = Calendar.current.isDate(d, equalTo: now, toGranularity: .year) ? "d MMM" : "d MMM yyyy"
	return say.string(from: d)
}

// One row of the differences: "same", "out" (in the original, not in the draft), "in" (the other way) or "skip" (lines that are the same and not shown).
struct CtxDiffRow {
	var what = "", count = 0
	var parts: [(changed: Bool, text: String)] = []
	var text: String { parts.map { $0.text }.joined() }
	var mark: String { what == "out" ? "Taken out" : what == "in" ? "Put in" : "" }
	// What VoiceOver reads: the mark, the words that changed when they are a part of the line, then the whole line.
	var spoken: String {
		if what == "skip" { return ctxSkipped(count) }
		let words = parts.filter { $0.changed && !$0.text.trimmingCharacters(in: .whitespaces).isEmpty }.map { $0.text.trimmingCharacters(in: .whitespaces) }
		let some = parts.contains { !$0.changed } && !words.isEmpty
		return mark.isEmpty ? "Not changed: \(text)" : some ? "\(mark): \(words.joined(separator: ", ")). The whole line: \(text)" : "\(mark): \(text)"
	}
}

struct CtxLook {
	var zone = "", file = "", name = "", original = "", originalFile = "", seen = "", originalSeen = "", state = "", why = ""
	var links = 0, more = 0, out = 0, put = 0, spacing = false
	var rows: [CtxDiffRow] = []
}

struct CtxDrafts {
	var rows: [CtxDraft] = []
	var open: CtxDraft?                      // the draft whose differences are on the screen
	var look: CtxLook?
	var busy: CtxJSON?                       // the one request on its way
	var asking = false                       // the second question: the original changed after the draft was made
	var stale = false                        // a press was refused: the texts are looked at again before another
	var said = "", bad = false
	var undo: CtxJSON?
}

func ctxLines(_ n: Int) -> String { "\(n) line\(n == 1 ? "" : "s")" }
func ctxSkipped(_ n: Int) -> String { "\(ctxLines(n)) not changed" }

func ctxDraftsParse(_ doc: CtxJSON) -> [CtxDraft] {
	(doc["copies"] as? [Any] ?? []).compactMap { r in
		guard let r = r as? CtxJSON else { return nil }
		let d = CtxDraft(zone: ctxText(r, "zone"), file: ctxText(r, "file"), name: ctxText(r, "name"), original: ctxText(r, "original"),
		                 place: ctxText(r, "place"), by: ctxText(r, "by"), state: ctxText(r, "state"), created: ctxText(r, "created"))
		return d.zone.isEmpty || d.file.isEmpty || d.name.isEmpty || d.original.isEmpty ? nil : d
	}
}

// The look's reply. One that lacks what a press must carry is no look: nil, and the screen offers no button on it.
func ctxLookParse(_ l: CtxJSON) -> CtxLook? {
	var out = CtxLook(zone: ctxText(l, "zone"), file: ctxText(l, "file"), name: ctxText(l, "name"), original: ctxText(l, "original_name"), originalFile: ctxText(l, "original"),
	                  seen: ctxText(l, "seen"), originalSeen: ctxText(l, "original_seen"), state: ctxText(l, "state"), why: ctxText(l, "why"))
	guard !out.seen.isEmpty, ["same", "changed", "gone"].contains(out.state), out.state == "gone" || !out.originalSeen.isEmpty, let rows = l["rows"] as? [CtxJSON] else { return nil }
	out.links = l["links"] as? Int ?? 0; out.more = l["more"] as? Int ?? 0
	out.out = l["out"] as? Int ?? 0; out.put = l["in"] as? Int ?? 0; out.spacing = l["spacing"] as? Bool ?? false
	out.rows = rows.map { r in
		CtxDiffRow(what: ctxText(r, "what"), count: r["count"] as? Int ?? 0, parts: (r["parts"] as? [[Any]] ?? []).compactMap { p in
			guard p.count == 2, let text = p[1] as? String else { return nil }
			return (p[0] as? Bool ?? false, text)
		})
	}
	return out
}

func ctxDiffSummary(_ l: CtxLook) -> String {
	if l.state == "gone" { return "" }
	if l.out == 0 && l.put == 0 { return l.spacing ? "Only empty lines differ." : "The two texts are the same." }
	return "The draft takes out \(ctxLines(l.out)) of the original and puts in \(l.put)."
}

extension ContextModel {
	func draftsApply(_ doc: CtxJSON) {
		drafts.rows = ctxDraftsParse(doc)
	}

	// What can be pressed on the settle screen now: the view draws these and nothing else, and --drive presses only one of them.
	var draftChoices: [(id: String, label: String)] {
		guard drafts.open != nil, drafts.busy == nil else { return [] }
		guard let l = drafts.look, !drafts.stale else { return [("again", "Compare again")] }
		if drafts.asking { return [("replace-all-the-same", "Replace it all the same"), ("cancel", "Cancel")] }
		return (l.state == "gone" ? [] : [("replace", "Replace the original")]) + [("discard", "Discard the copy")]
	}

	// Said before a press, under the buttons that settle the draft; "" while there is none of them. The second question says it itself.
	var draftUndoLine: String {
		let can = draftChoices.map { $0.id }
		return !can.contains("discard") ? "" : can.contains("replace") ? "Either one can be undone." : "This can be undone."
	}

	func draftOpen(_ d: CtxDraft) {
		guard drafts.busy == nil else { return }
		drafts.open = d; drafts.undo = nil
		draftLookAgain()
	}

	func draftClose() {
		drafts.open = nil; drafts.look = nil; drafts.asking = false; drafts.stale = false
		if drafts.bad { drafts.said = ""; drafts.bad = false }
		redraw()
	}

	func draftLookAgain() {
		guard let d = drafts.open else { return }
		drafts.look = nil; drafts.asking = false; drafts.stale = false; drafts.said = ""; drafts.bad = false
		draftSend(["verb": "copy-look", "zone": d.zone, "file": d.file])
	}

	func draftSend(_ q: CtxJSON) {
		drafts.busy = q
		send(q)
		redraw()
	}

	func draftPress(_ id: String) {
		guard draftChoices.contains(where: { $0.id == id }) else { return }
		if id == "again" { return draftLookAgain() }
		if id == "cancel" { drafts.asking = false; return redraw() }
		guard let l = drafts.look else { return }
		if id == "discard" { return draftSend(["verb": "copy-discard", "zone": l.zone, "file": l.file, "seen": l.seen]) }
		if id == "replace" && l.state == "changed" { drafts.asking = true; return redraw() }
		var q: CtxJSON = ["verb": "copy-replace", "zone": l.zone, "file": l.file, "seen": l.seen, "original_seen": l.originalSeen]
		if id == "replace-all-the-same" { q["confirm"] = "changed" }
		draftSend(q)
	}

	func draftUndo() {
		guard drafts.busy == nil, let q = drafts.undo else { return }
		drafts.undo = nil
		draftSend(q)
	}

	func draftRead(_ which: String) {
		guard let d = drafts.open else { return }
		let file = which == "original" ? drafts.look?.originalFile ?? "" : d.file
		if !file.isEmpty { send(["verb": "note-open", "path": "Zones/\(d.zone)/\(file)"]) }
	}

	// The reply to a request of the settle screen; false when it is not one of these.
	func draftReplied(_ q: CtxJSON, _ res: CtxJSON) -> Bool {
		let verb = q["verb"] as? String ?? ""
		guard verb.hasPrefix("copy-") else { return false }
		guard let mine = drafts.busy, ["verb", "file", "commit"].allSatisfy({ mine[$0] as? String == q[$0] as? String }) else { return true }
		drafts.busy = nil
		let ok = res["ok"] as? Bool == true
		var say = res["say"] as? String ?? ""
		// An older page_action.py beside this app knows none of these verbs.
		if !ok && say.lowercased().hasPrefix("unknown action") { say = "This workspace's Garrick is older than the app and cannot settle a draft. Update Garrick, then try again." }
		if !ok && say.isEmpty { say = "That did not work. Nothing is known to have changed." }
		if verb == "copy-look" {
			// Closed while it looked: the reply is for nothing on the screen.
			if drafts.open != nil {
				if ok, let l = (res["look"] as? CtxJSON).flatMap(ctxLookParse) { drafts.look = l }
				else { drafts.said = ok ? "Garrick could not read the differences." : say; drafts.bad = true }
			}
		} else if ok {
			drafts.open = nil; drafts.look = nil; drafts.asking = false; drafts.stale = false
			drafts.said = say; drafts.bad = false
			drafts.undo = verb == "copy-undo" ? nil : res["undo"] as? CtxJSON
			if let file = q["file"] as? String { drafts.rows.removeAll { $0.file == file && $0.zone == q["zone"] as? String } }       // the next document says the same
			// The row went here, on the reply. An Undo that came before the helper looked again leaves its document as it was, and a document that did not
			// change is not sent: asked for by name it always is, so the draft is back in the list.
			if verb == "copy-undo" { reread() }
		} else {
			drafts.said = say; drafts.bad = true
			drafts.asking = false; drafts.stale = drafts.open != nil
		}
		redraw()
		return true
	}

	func draftState() -> CtxJSON {
		let d = drafts
		return ["rows": d.rows.map { ["key": $0.id, "name": $0.name, "original": $0.original, "made": $0.made, "state": $0.state] }, "open": d.open?.id ?? "",
		        "busy": d.busy?["verb"] as? String ?? "", "said": d.said, "bad": d.bad, "undo": d.undo != nil, "choices": draftChoices.map { $0.id }, "asking": d.asking,
		        "state": d.look?.state ?? "", "undoLine": draftUndoLine, "summary": d.look.map(ctxDiffSummary) ?? "", "diff": d.look?.rows.map { $0.spoken } ?? []]
	}
}

func ctxDraftStateLine(_ state: String) -> String {
	state == "changed" ? "The original changed after this draft was made." : state == "gone" ? "The original is no longer where it was." : ""
}

// What the last press did, with its Undo; or why it did not work.
struct ContextDraftSaidView: View {
	@ObservedObject var m: ContextModel
	var body: some View {
		if !m.drafts.said.isEmpty {
			HStack(alignment: .firstTextBaseline, spacing: 8) {
				if m.drafts.bad { Image(systemName: "exclamationmark.triangle.fill").foregroundColor(StInk.warning).accessibilityLabel("Warning") }
				Text(verbatim: m.drafts.said).font(.callout).fixedSize(horizontal: false, vertical: true).accessibilityIdentifier("ctx-draft-said")
				if m.drafts.undo != nil { Button("Undo") { m.draftUndo() }.controlSize(.small).accessibilityIdentifier("ctx-draft-undo") }
			}
		}
	}
}

struct ContextDraftsView: View {
	@ObservedObject var m: ContextModel
	var body: some View {
		if !m.drafts.rows.isEmpty || !m.drafts.said.isEmpty || m.drafts.busy != nil {
			VStack(alignment: .leading, spacing: 8) {
				if !m.drafts.rows.isEmpty {
					Text(verbatim: "Drafts to settle").font(.headline).accessibilityAddTraits(.isHeader).accessibilityIdentifier("ctx-drafts")
					Text(verbatim: "An assistant made these copies to change a note. The original counts until you settle the copy.").font(.callout).foregroundColor(PageMeasure.soft)
						.fixedSize(horizontal: false, vertical: true)
				}
				ContextDraftSaidView(m: m)
				if m.drafts.busy != nil { ProgressView().controlSize(.small).accessibilityIdentifier("ctx-draft-progress") }
				ForEach(m.drafts.rows) { d in
					HStack(alignment: .top, spacing: 12) {
						VStack(alignment: .leading, spacing: 2) {
							Text(verbatim: d.original).font(.callout.weight(.semibold)).fixedSize(horizontal: false, vertical: true)
							Text(verbatim: d.made).font(.caption).foregroundColor(PageMeasure.soft).fixedSize(horizontal: false, vertical: true)
							if !ctxDraftStateLine(d.state).isEmpty {
								Text(verbatim: ctxDraftStateLine(d.state)).font(.caption).foregroundColor(StInk.warning).fixedSize(horizontal: false, vertical: true)
							}
						}
						Spacer(minLength: 0)
						Button("Compare") { m.draftOpen(d) }.controlSize(.small).disabled(m.drafts.busy != nil)
							.accessibilityLabel("Compare the draft of \(d.original)").accessibilityIdentifier("ctx-draft-" + d.id)
					}
					.accessibilityElement(children: .contain)
					Divider()
				}
			}
			.frame(maxWidth: .infinity, alignment: .leading)
		}
	}
}

// The settle screen: what the draft takes out of the original and puts in, and what can be done with it. The title, the warning, the summary and the buttons
// stay in place, and the lines scroll under them, so both buttons are in view wherever the reader is. In a window too low for that, the whole screen scrolls.
struct ContextSettleView: View {
	@ObservedObject var m: ContextModel
	var d: CtxDraft
	@State private var linesHeight: CGFloat = 0
	static let leastLines: CGFloat = 84           // three lines: with less room than that for them, the whole screen scrolls

	var body: some View {
		Group {
			if let l = m.drafts.look, l.state != "gone" {
				ViewThatFits(in: .vertical) {
					VStack(spacing: 0) {
						VStack(alignment: .leading, spacing: 10) { top; Divider() }
							.padding([.top, .horizontal], 14).frame(maxWidth: .infinity, alignment: .leading).fixedSize(horizontal: false, vertical: true).ctxMeasured()
						ScrollView {
							lines(l).padding([.bottom, .horizontal], 14).padding(.top, 10)
								.background(GeometryReader { g in Color.clear.preference(key: CtxLinesHeight.self, value: g.size.height) }).ctxMeasured()
						}
						.scrollIndicators(.visible)
						.frame(minHeight: least, idealHeight: least, maxHeight: .infinity)
					}
					whole { top; Divider(); lines(l) }
				}
			} else {
				whole { top }
			}
		}
		.onPreferenceChange(CtxLinesHeight.self) { h in if h > 0 { linesHeight = h } }
	}

	var least: CGFloat { min(Self.leastLines, linesHeight) }

	func whole<C: View>(@ViewBuilder _ c: () -> C) -> some View {
		ScrollView { VStack(alignment: .leading, spacing: 10, content: c).padding(14).frame(maxWidth: .infinity, alignment: .leading).ctxMeasured() }
	}

	@ViewBuilder var top: some View {
		HStack {
			Text(verbatim: d.made).font(.caption).foregroundColor(PageMeasure.soft)
			Spacer()
			Button("Back to the list") { m.draftClose() }.controlSize(.small).accessibilityIdentifier("ctx-draft-close")
		}
		Text(verbatim: "Draft of \u{201C}\(d.original)\u{201D}").font(.title3.weight(.semibold)).fixedSize(horizontal: false, vertical: true)
			.accessibilityAddTraits(.isHeader).accessibilityIdentifier("ctx-draft-title")
		if let l = m.drafts.look {
			if !ctxDraftStateLine(l.state).isEmpty {
				HStack(alignment: .firstTextBaseline, spacing: 6) {
					Image(systemName: "exclamationmark.triangle.fill").foregroundColor(StInk.warning).accessibilityLabel("Warning")
					Text(verbatim: ctxDraftStateLine(l.state) + (l.state == "gone" ? " There is nothing to replace, so the copy can only be discarded." : " What was written in it since is among the lines taken out."))
						.font(.callout).fixedSize(horizontal: false, vertical: true).accessibilityIdentifier("ctx-draft-warning")
				}
			}
			if !ctxDiffSummary(l).isEmpty { Text(verbatim: ctxDiffSummary(l)).font(.callout).fixedSize(horizontal: false, vertical: true).accessibilityIdentifier("ctx-draft-summary") }
			if l.links > 0 {
				Text(verbatim: "\(l.links) note\(l.links == 1 ? " links" : "s link") to the copy. Such a link opens nothing after either choice.").font(.callout).foregroundColor(PageMeasure.soft)
					.fixedSize(horizontal: false, vertical: true).accessibilityIdentifier("ctx-draft-links")
			}
		}
		ContextDraftSaidView(m: m)
		if m.drafts.asking {
			Text(verbatim: "Replace \u{201C}\(d.original)\u{201D} all the same? What was written in it after the draft was made goes. Undo brings it back.").font(.callout.weight(.semibold))
				.fixedSize(horizontal: false, vertical: true).accessibilityIdentifier("ctx-draft-question")
		}
		HStack(spacing: 8) {
			if let busy = m.drafts.busy?["verb"] as? String {
				ProgressView().controlSize(.small).accessibilityIdentifier("ctx-draft-progress")
				Text(verbatim: busy == "copy-look" ? "Comparing the two texts\u{2026}" : "Saving\u{2026}").font(.callout).foregroundColor(PageMeasure.soft)
			}
			ForEach(m.draftChoices, id: \.id) { c in
				if c.id.hasPrefix("replace") { Button(c.label) { m.draftPress(c.id) }.buttonStyle(.borderedProminent).accessibilityIdentifier("ctx-draft-" + c.id) }
				else { Button(c.label) { m.draftPress(c.id) }.accessibilityIdentifier("ctx-draft-" + c.id) }
			}
			Spacer(minLength: 0)
			Button("Open the copy") { m.draftRead("copy") }.buttonStyle(.link).font(.callout).accessibilityIdentifier("ctx-draft-read-copy")
			if let l = m.drafts.look, l.state != "gone" {
				Button("Open the original") { m.draftRead("original") }.buttonStyle(.link).font(.callout).accessibilityIdentifier("ctx-draft-read-original")
			}
		}
		if !m.draftUndoLine.isEmpty {
			Text(verbatim: m.draftUndoLine).font(.callout).foregroundColor(PageMeasure.soft).accessibilityIdentifier("ctx-draft-undoable")
		}
	}

	func lines(_ l: CtxLook) -> some View {
		VStack(alignment: .leading, spacing: 4) {
			ForEach(Array(l.rows.enumerated()), id: \.offset) { _, r in ContextDiffRowView(r: r) }
			if l.more > 0 {
				Text(verbatim: "\(l.more) more row\(l.more == 1 ? " is" : "s are") not shown. Open the two notes to read the rest.").font(.callout).foregroundColor(PageMeasure.soft)
					.fixedSize(horizontal: false, vertical: true).accessibilityIdentifier("ctx-draft-more")
			}
		}
		.frame(maxWidth: .infinity, alignment: .leading)
	}
}

struct CtxLinesHeight: PreferenceKey {
	static var defaultValue: CGFloat = 0
	static func reduce(value: inout CGFloat, nextValue: () -> CGFloat) { value = max(value, nextValue()) }
}

struct ContextDiffRowView: View {
	var r: CtxDiffRow
	// The changed words of a line are struck through when they go and underlined when they come, beside the sign and the word: never by colour alone.
	var words: AttributedString {
		r.parts.reduce(into: AttributedString()) { out, p in
			var a = AttributedString(p.text)
			if p.changed && r.what == "out" { a.strikethroughStyle = .single }
			if p.changed && r.what == "in" { a.underlineStyle = .single; a.inlinePresentationIntent = .stronglyEmphasized }
			out += a
		}
	}
	var body: some View {
		HStack(alignment: .firstTextBaseline, spacing: 8) {
			if r.what == "skip" {
				Text(verbatim: ctxSkipped(r.count)).font(.caption).foregroundColor(PageMeasure.soft).padding(.leading, 90).padding(.vertical, 4)
			} else {
				Text(verbatim: r.what == "out" ? "\u{2212} Taken out" : r.what == "in" ? "+ Put in" : "").font(.caption.weight(.semibold))
					.foregroundColor(r.what == "out" ? StInk.critical : StInk.good).frame(width: 82, alignment: .leading)
				Text(words).font(.callout).foregroundColor(r.what == "same" ? PageMeasure.soft : .primary).textSelection(.enabled).fixedSize(horizontal: false, vertical: true)
			}
			Spacer(minLength: 0)
		}
		.padding(.horizontal, 8).padding(.vertical, 4)
		.background(RoundedRectangle(cornerRadius: 5).fill(r.what == "out" ? StInk.criticalWash : r.what == "in" ? StInk.goodWash : Color.clear))
		.accessibilityElement(children: .ignore)
		.accessibilityLabel(Text(verbatim: r.spoken))
		.accessibilityAddTraits(.isStaticText)
		.accessibilityIdentifier("ctx-diff-" + r.what)
	}
}
