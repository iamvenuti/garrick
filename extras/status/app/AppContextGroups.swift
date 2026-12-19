// Many findings of one kind as one card of the Context queue (0.99.0, #900): the group's question, its three choices and its list. The document names each group
// by the keys of its questions (finding_queue.py groups_of, checked by view_context.py), and every one of them is still a question of its own in the same document.
// So a group decides nothing: Open them one by one asks each member's own question, Not now sends each member's own Not now, and Ask my assistant hands the file
// names to one session, the way one finding is handed over. No choice here changes a file. A finding about a wall is in no group and comes before every group.
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import SwiftUI

struct CtxMember { var gk = "", name = "" }

struct CtxGroup: Identifiable {
	var gk = "", kind = "", tag = "", words = "", why = "", ask = ""
	var members: [CtxMember] = []
	var id: String { gk }
}

let ctxGroupMin = 5            // fewer than this are asked one by one (view_context.py GROUP_MIN)
let ctxAskMost = 1900          // what one hand-over may hold: cmux's desk takes 2000 characters (PROMPT_MAX)

func ctxGroups(_ s: CtxJSON) -> [CtxGroup] {
	(s["groups"] as? [CtxJSON] ?? []).map { g in
		CtxGroup(gk: ctxText(g, "gk"), kind: ctxText(g, "kind"), tag: ctxText(g, "tag"), words: ctxText(g, "words"), why: ctxText(g, "why"), ask: ctxText(g, "ask"),
		         members: (g["members"] as? [CtxJSON] ?? []).map { CtxMember(gk: ctxText($0, "gk"), name: ctxText($0, "name")) })
	}
}

// What the queue shows in order: a question, or a group in the place of the first of its questions that is left.
enum CtxCard {
	case one(CtxQuestion)
	case many(CtxGroup, [CtxQuestion])
}

extension ContextModel {
	// The cards left in a place, walls first whenever they came. A group with fewer than five left is no group.
	func cards(_ scope: String?) -> [CtxCard] {
		let left = pending(scope)
		let walls = left.filter { $0.kind == "wall" }
		let rest = left.filter { $0.kind != "wall" }
		let groups = scopes.first { $0.scope == scope }?.groups ?? []
		var of: [String: CtxGroup] = [:]
		for g in groups { for m in g.members { of[m.gk] = g } }
		var held: [String: [CtxQuestion]] = [:]
		for q in rest { if let g = of[q.gk] { held[g.gk, default: []].append(q) } }
		var drawn: Set<String> = []
		var out: [CtxCard] = walls.map { .one($0) }
		for q in rest {
			guard let g = of[q.gk], let mine = held[g.gk], mine.count >= ctxGroupMin else { out.append(.one(q)); continue }
			if drawn.insert(g.gk).inserted { out.append(.many(g, mine)) }
		}
		return out
	}

	func group(_ gk: String) -> (CtxGroup, [CtxQuestion])? {
		for c in cards(current) { if case .many(let g, let qs) = c, g.gk == gk { return (g, qs) } }
		return nil
	}

	// The question that is up: a wall first, then the one the user opened from a group's list, then the next card.
	var currentQuestion: CtxQuestion? {
		let list = cards(current)
		guard let first = list.first else { return nil }
		if case .one(let q) = first, q.kind == "wall" { return q }
		if let p = picked, let q = pending(current).first(where: { $0.gk == p }) { return q }
		switch first {
		case .one(let q): return q
		case .many(let g, let qs): return groupQuestion(g, qs)
		}
	}

	// Which of a group's files one hand-over takes: from the first, as many as fit. A file whose name cannot be quoted is not among them.
	func groupAsk(_ g: CtxGroup, _ left: [CtxQuestion]) -> (phrase: String, taken: [CtxQuestion]) {
		let name = Dictionary(g.members.map { ($0.gk, $0.name) }, uniquingKeysWith: { a, _ in a })
		var phrase = g.ask, taken: [CtxQuestion] = [], said: Set<String> = []
		for q in left {
			guard let n = name[q.gk], !n.isEmpty else { continue }
			let more = said.contains(n) ? "" : (said.isEmpty ? "" : ", ") + "\u{201C}" + n + "\u{201D}"
			if phrase.unicodeScalars.count + more.unicodeScalars.count + 1 > ctxAskMost { break }
			phrase += more
			said.insert(n)
			taken.append(q)
		}
		return (phrase + ".", taken)
	}

	func groupQuestion(_ g: CtxGroup, _ left: [CtxQuestion]) -> CtxQuestion {
		let n = left.count, fit = groupAsk(g, left).taken.count, open = listOpen.contains(g.gk)
		var q = CtxQuestion(key: g.gk, gk: g.gk, kind: "group", scope: current ?? "", tag: g.tag, sentence: "\(n) \(g.words)", why: g.why)
		if fit > 0 {
			let does = fit == n ? "One session takes all \(n), by file name, and shows you the changes before anything is saved."
			                    : "One session takes the first \(fit) of \(n), by file name, and shows you the changes before anything is saved. The other \(n - fit) stay here."
			q.answers.append(CtxAnswer(id: "group-ask", label: fit == n ? "Ask my assistant to fix them together" : "Ask my assistant to fix the first \(fit)", does: does, action: "handoff", send: ["a": "group-ask"]))
			q.recommended = "group-ask"
		}
		q.answers.append(CtxAnswer(id: "group-list", label: open ? "Close the list" : "Open them one by one", does: open ? "Nothing changes." : "Lists the \(n). Each one opens as a question of its own.", action: "reveal", send: ["a": "group-list"]))
		q.answers.append(CtxAnswer(id: "group-later", label: "Not now", does: "Puts these \(n) off for a week. One found later is still asked.", action: "later", send: ["a": "group-later"]))
		return q
	}

	func pressGroup(_ gk: String, _ id: String) {
		guard let (g, left) = group(gk) else { return }
		switch id {
		case "group-list":
			if listOpen.remove(gk) == nil { listOpen.insert(gk) }
			redraw()
		case "group-ask":
			let (phrase, took) = groupAsk(g, left)
			guard !took.isEmpty else { return }
			handoffPhrase(phrase)
			settleTogether(took)
			for q in took {
				gone.insert(q.gk)
				if !q.fh.isEmpty { handed[q.gk + "|" + q.fh] = Date() }
			}
			tally["handed", default: 0] += took.count
			setLast(took.count == left.count ? "\(took.count) handed to your assistant." : "\(took.count) of \(left.count) handed to your assistant. The other \(left.count - took.count) stay here.")
			advance()
		case "group-later":
			// Each one's own Not now, one after the other: exactly the findings that are here now, by their own keys, and nothing for the kind.
			guard let scope = current else { return }
			let jobs = left.compactMap { q -> CtxJob? in
				guard let req = q.answers.first(where: { $0.action == "later" })?.send["req"] as? CtxJSON else { return nil }
				return CtxJob(req: req, key: q.gk, id: "later", phrase: "", together: true)
			}
			settleTogether(left)
			for j in jobs { busy.insert(j.key) }
			chain[scope, default: CtxChain()].list.append(contentsOf: jobs)
			clearLast()
			pump(scope)
			advance()
		default: return
		}
	}

	// The reply to one of them. One that was not put off comes back to the queue as a question, with what the reply said.
	func togetherReplied(_ job: CtxJob, _ res: CtxJSON, same: Bool) {
		let mine = batch[job.key]
		if res["ok"] as? Bool == true {
			guard same else { return }
			gone.insert(job.key)
			tally["later", default: 0] += 1
			// the last of them: one line for the press, with what was put off and no more
			if let mine, !batch.contains(where: { $0.value == mine && busy.contains($0.key) }) {
				setLast("\(batch.filter { $0.value == mine && gone.contains($0.key) }.count) put off for a week. One found later is still asked.")
			}
			return
		}
		batch[job.key] = nil
		guard same, let q = cache[job.key] else { return }
		refused[job.key] = CtxRefusal(say: res["say"] as? String ?? "That did not work.", id: job.id, cant: false, phrase: "", band: band(res))
		refusalShown(q)
	}

	// A Not now of a group is one press: its replies that worked say nothing each (AppBridge.swift reads this once for each reply).
	func quietly(_ q: CtxJSON, _ res: CtxJSON) -> Bool {
		guard q["verb"] as? String == "finding", quiet > 0, let key = ctxRequestKey(q), quietKeys[key, default: 0] > 0 else { return false }
		quietKeys[key]! -= 1
		quiet -= 1
		return res["ok"] as? Bool == true
	}

	func ctxRequestKey(_ q: CtxJSON) -> String? { (try? JSONSerialization.data(withJSONObject: q, options: .sortedKeys)).flatMap { String(data: $0, encoding: .utf8) } }

	func settleTogether(_ qs: [CtxQuestion]) {
		batches += 1
		for q in qs { batch[q.gk] = batches }
	}

	func pick(_ gk: String) { picked = gk; redraw(); holdBack = false; advance() }             // the person's own choice of a question
	func unpick() { picked = nil; redraw(); holdBack = false; advance() }

	// Which card this is and how many there are. What one press settled together counts as one.
	func progress() -> (at: Int, of: Int) {
		let left = pending(current).count, show = cards(current).count
		let waiting = Set(pending(current).map { $0.gk })
		let together = order.filter { !waiting.contains($0) && batch[$0] != nil }
		let settled = order.count - left - together.count + Set(together.compactMap { batch[$0] }).count
		return (min(settled + 1, max(settled + show, 1)), max(settled + show, 1))
	}
}

// The list's rows are all of one height. Up to twelve are shown whole; of a longer list the thirteenth is cut in half, so it is seen to go on.
let ctxListRow: CGFloat = 24, ctxListGap: CGFloat = 2, ctxListEdge: CGFloat = 4, ctxListWhole = 12
func ctxListHeight(_ n: Int) -> CGFloat {
	let step = ctxListRow + ctxListGap
	return n <= ctxListWhole ? CGFloat(n) * step - ctxListGap + 2 * ctxListEdge : ctxListEdge + CGFloat(ctxListWhole) * step + ctxListRow / 2
}

// The group's files, each a button to its own question. The list keeps to its own height and scrolls, so the choices stay in view.
struct ContextGroupList: View {
	@ObservedObject var m: ContextModel
	var gk: String
	var body: some View {
		if m.listOpen.contains(gk), let (g, left) = m.group(gk) {
			let name = Dictionary(g.members.map { ($0.gk, $0.name) }, uniquingKeysWith: { a, _ in a })
			Text(verbatim: left.count == 1 ? "1 finding" : "\(left.count) findings").font(.caption).foregroundColor(.secondary).accessibilityIdentifier("ctx-group-count")
			ScrollView {
				LazyVStack(alignment: .leading, spacing: ctxListGap) {
					ForEach(left) { q in
						Button(action: { m.pick(q.gk) }) {
							HStack(spacing: 8) {
								Text(verbatim: (name[q.gk] ?? "").isEmpty ? q.subject : name[q.gk]!).font(.callout).lineLimit(1).truncationMode(.middle)
								Spacer(minLength: 8)
								Image(systemName: "chevron.right").font(.caption).foregroundColor(.secondary)
							}
							.padding(.horizontal, 10).frame(height: ctxListRow).contentShape(Rectangle())
						}
						.buttonStyle(.plain).accessibilityIdentifier("ctx-member-" + q.gk)
					}
				}
				.padding(.vertical, ctxListEdge)
			}
			.frame(height: ctxListHeight(left.count))
			.background(RoundedRectangle(cornerRadius: 8).fill(Color(nsColor: .controlBackgroundColor)))
			.overlay(RoundedRectangle(cornerRadius: 8).stroke(Color.secondary.opacity(0.25)))
			.accessibilityIdentifier("ctx-group-list")
		}
	}
}
