// The Context tab's closed line (0.107.0, #970): what Garrick could not tidy, "38 small things Garrick could not tidy", closed until it is opened. It
// comes in the helper's `context` document (`small`, view_context.py) and is no question: it is in no count of what needs the user, and "Nothing needs
// you." stands above it. Each row says what and where, why it was not tidied, and offers what the user can do, sent as an answer of the queue is. Nothing
// here writes a file. A document of an older extra has no `small`, and there is no line.
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import SwiftUI

struct CtxChoice: Identifiable {
	var id = "", label = "", does = ""
	var send: CtxJSON = [:]
}

struct CtxSmall: Identifiable {
	var id = "", scope = "", text = "", note = ""
	var choices: [CtxChoice] = []
}

let ctxSmallPage = 50          // the rows drawn at once; the button under them draws as many again

func ctxSmallParse(_ doc: CtxJSON) -> [CtxSmall] {
	(doc["small"] as? [Any] ?? []).compactMap { r in
		guard let r = r as? CtxJSON else { return nil }
		var row = CtxSmall(id: ctxText(r, "key"), scope: ctxText(r, "scope"), text: ctxText(r, "text"), note: ctxText(r, "note"))
		if row.id.isEmpty || row.text.isEmpty || row.note.isEmpty { return nil }
		row.choices = (r["answers"] as? [CtxJSON] ?? []).compactMap { a in
			guard let send = a["send"] as? CtxJSON, !ctxText(a, "id").isEmpty, !ctxText(a, "label").isEmpty else { return nil }
			return CtxChoice(id: ctxText(a, "id"), label: ctxText(a, "label"), does: ctxText(a, "does"), send: send)
		}
		return row
	}
}

// Rows next to each other that say the same of another page, for the same reason: the reason is said once, above them.
struct CtxSmallRun: Identifiable {
	var rows: [CtxSmall] = []
	var id: String { rows[0].id }
	var note: String { rows[0].note }
	var said: String { rows.count > 1 ? "These \(rows.count): \(note)" : "" }
}

func ctxSmallSame(_ text: String) -> String { text.replacingOccurrences(of: "\u{201C}[^\u{201D}]*\u{201D}", with: "\u{201C}\u{201D}", options: .regularExpression) }

func ctxSmallRuns(_ rows: [CtxSmall]) -> [CtxSmallRun] {
	rows.reduce(into: [CtxSmallRun]()) { runs, r in
		if let last = runs.last?.rows[0], last.note == r.note, last.scope == r.scope, ctxSmallSame(last.text) == ctxSmallSame(r.text) { runs[runs.count - 1].rows.append(r) }
		else { runs.append(CtxSmallRun(rows: [r])) }
	}
}

func ctxSmallTitle(_ n: Int) -> String { "\(n) small thing\(n == 1 ? "" : "s") Garrick could not tidy" }

extension ContextModel {
	var smallShown: [CtxSmall] { small.filter { !smallGone.contains($0.id) } }

	// The next document replaces the rows. One whose change is still being made stays as it is; one that was pressed and is still in the document is shown again.
	func smallApply(_ doc: CtxJSON) {
		small = ctxSmallParse(doc)
		smallGone = []
		let here = Set(small.map { $0.id })
		smallSaid = smallSaid.filter { here.contains($0.key) }
	}

	func smallPress(_ row: CtxSmall, _ choice: CtxChoice) {
		guard smallBusy[row.id] == nil else { return }          // one press, one request
		smallSaid[row.id] = nil
		let phrase = choice.send["phrase"] as? String ?? ""
		if choice.send["a"] as? String == "open" {
			for r in choice.send["reqs"] as? [CtxJSON] ?? [] { send(r) }
		} else if let req = choice.send["req"] as? CtxJSON, phrase.isEmpty || boundedOK() {
			smallBusy[row.id] = CtxJob(req: req, key: row.id, id: choice.id, phrase: phrase)
			send(req)
		} else if !phrase.isEmpty {
			handoffPhrase(phrase)
			smallGone.insert(row.id)
		}
		redraw()
	}

	// The reply to a request a row sent; false when it is not one of these. A change that was made, or that went to the assistant, takes the row away.
	func smallReplied(_ q: CtxJSON, _ res: CtxJSON) -> Bool {
		func same(_ a: CtxJSON) -> Bool { ["verb", "kind", "path", "answer"].allSatisfy { a[$0] as? String == q[$0] as? String } }
		guard let (id, job) = smallBusy.first(where: { same($0.value.req) }) else { return false }
		smallBusy[id] = nil
		if res["ok"] as? Bool == true { smallGone.insert(id) }
		else if res["unavailable"] as? Bool == true && !job.phrase.isEmpty { handoffPhrase(job.phrase); smallGone.insert(id) }
		else {
			let line = band(res)
			smallSaid[id] = line.isEmpty ? res["say"] as? String ?? "That did not work." : line
		}
		redraw()
		return true
	}

	func smallState() -> [CtxJSON] {
		smallShown.map { ["key": $0.id, "scope": $0.scope, "text": $0.text, "note": $0.note, "choices": $0.choices.map { $0.id }, "busy": smallBusy[$0.id] != nil,
		                  "said": smallSaid[$0.id] ?? ""] }
	}
}

struct ContextClosedView: View {
	@ObservedObject var m: ContextModel
	var body: some View {
		let rows = m.smallShown
		if !rows.isEmpty {
			DisclosureGroup(isExpanded: m.lowerOpenBinding("small")) {
				VStack(alignment: .leading, spacing: 0) {
					ForEach(ctxSmallRuns(Array(rows.prefix(m.smallMost)))) { run in
						if !run.said.isEmpty {
							Text(verbatim: run.said).font(.caption).foregroundColor(PageMeasure.soft).fixedSize(horizontal: false, vertical: true)
								.padding(.top, 8).padding(.bottom, 2).accessibilityIdentifier("ctx-small-note")
						}
						ForEach(run.rows) { r in ContextSmallRowView(m: m, r: r, alone: run.said.isEmpty) }
						Divider()
					}
					if rows.count > m.smallMost {
						Button("Show \(min(ctxSmallPage, rows.count - m.smallMost)) more") { m.smallMost += ctxSmallPage; m.redraw() }
							.controlSize(.small).padding(.vertical, 6).accessibilityIdentifier("ctx-small-more")
					}
				}
				.padding(.top, 4)
			} label: {
				Text(verbatim: ctxSmallTitle(rows.count)).font(.callout).foregroundColor(PageMeasure.soft)
			}
			.accessibilityIdentifier("ctx-small")
			.padding(.top, 6)
		}
	}
}

struct ContextSmallRowView: View {
	@ObservedObject var m: ContextModel
	var r: CtxSmall
	var alone = true          // the reason stands under the sentence; in a run it stands once, above the rows
	var body: some View {
		let busy = m.smallBusy[r.id] != nil
		HStack(alignment: .top, spacing: 10) {
			VStack(alignment: .leading, spacing: 2) {
				Text(verbatim: r.text).font(.callout).fixedSize(horizontal: false, vertical: true)
				if alone { Text(verbatim: r.note).font(.caption).foregroundColor(PageMeasure.soft).fixedSize(horizontal: false, vertical: true).accessibilityIdentifier("ctx-small-note") }
				if let said = m.smallSaid[r.id] {
					Text(verbatim: said).font(.caption).foregroundColor(StInk.warning).fixedSize(horizontal: false, vertical: true).accessibilityIdentifier("ctx-small-said")
				}
			}
			Spacer(minLength: 0)
			if !r.choices.isEmpty {
				HStack(spacing: 6) {
					if busy { ProgressView().controlSize(.small).accessibilityIdentifier("ctx-small-progress") }
					ForEach(r.choices) { c in
						Button(c.label) { m.smallPress(r, c) }.controlSize(.small).disabled(busy).help(c.does).accessibilityIdentifier("ctx-small-" + c.id)
					}
				}
				.fixedSize()
			}
		}
		.frame(maxWidth: .infinity, alignment: .leading)
		.padding(.vertical, 4)
		.accessibilityElement(children: .contain)
		.accessibilityIdentifier("ctx-small-row")
	}
}
