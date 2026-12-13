// The Status tab the app draws (0.93.1, T2): the scheduled jobs, the assistant's calls, the check, the repositories and the wikis, from the helper's `status` document
// (core view_status.document). Same words as the page's Status tab, which the contract test tests/test_contract_status.py holds the document to value by value. The page's own
// tab is hidden while the app draws this one (status.py: `appstatus`) and is the page's again whenever the app does not draw it: no readable document, the helper gone, a browser.
//
// Two buttons act, and each sends the page's own request through the one owner of what is in flight (AppActions.swift): *Run now* sends {"verb":"run","job":name}, and *Fix* sends
// {"verb":"fix","zone":Z,"file":F}, as the document gives it. Nothing here writes: page_action.py does, and its reply asks the helper for the document again.
//
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import AppKit
import SwiftUI

typealias StJSON = [String: Any]

// MARK: where a view is drawn (the drive reads it; a person never sees it)

struct StMark: Equatable { var rect: CGRect; var text: String }

struct StMarkKey: PreferenceKey {
	static var defaultValue: [String: StMark] = [:]
	static func reduce(value: inout [String: StMark], nextValue: () -> [String: StMark]) { value.merge(nextValue()) { $1 } }
}

extension View {
	func stMark(_ id: String, _ text: String = "") -> some View {
		background(GeometryReader { g in Color.clear.preference(key: StMarkKey.self, value: [id: StMark(rect: g.frame(in: .named("status")), text: text)]) })
	}
}

// MARK: the model

final class StatusModel: ObservableObject {
	@Published var doc: StJSON = [:]
	@Published var readable = false
	@Published var attention = false          // "Only what needs attention": the rows that are fine are not drawn
	@Published var open: Set<String> = []     // the jobs whose panel is open
	@Published var shut: Set<String> = []     // the cards folded shut
	@Published var busy: Set<String> = []     // the requests sent and not yet answered, by key
	@Published var contextTab = false         // the page has a Context tab: the findings are there, and this tab does not draw the check
	var send: ((StJSON) -> Bool)?             // false: the one owner of what is in flight turned the request away, so no reply will come
	var sent: [StJSON] = []                   // --drive: what was sent
	var revealed: [StJSON] = []               // --drive: the rows *Show both* asked Finder to show
	var reveal: ((StJSON) -> Void)?
	var marks: [String: StMark] = [:]         // --drive: where each named view is drawn, from the top of the pane

	func part(_ key: String) -> StJSON? { doc[key] as? StJSON }
	var jobs: StJSON { part("jobs") ?? [:] }
	var calls: StJSON? { part("calls") }
	var check: StJSON? { part("check") }
	var repos: [StJSON] { doc["repos"] as? [StJSON] ?? [] }
	var wikis: [StJSON] { doc["wikis"] as? [StJSON] ?? [] }
	var drift: [StJSON] { doc["drift"] as? [StJSON] ?? [] }       // published files that differ from their shared copy
	func rows(_ key: String) -> [StJSON] { jobs[key] as? [StJSON] ?? [] }

	func key(for request: StJSON) -> String {
		if request["verb"] as? String == "run" { return "run:" + (request["job"] as? String ?? "") }
		return "fix:" + (request["zone"] as? String ?? "") + "/" + (request["file"] as? String ?? "")
	}

	// A press on *Run now* or *Fix*: the page's own request, once; a second press while the first has no answer sends nothing.
	func press(_ request: StJSON) {
		let k = key(for: request)
		guard !busy.contains(k) else { return }
		sent.append(request)
		busy.insert(k)                                       // first, so a reply given while the send runs takes it out again
		if !(send?(request) ?? false) { busy.remove(k) }     // a refused one leaves the button as it was
	}

	// *Show both*: the page's request, {zone, project, thread, file}, as its button posts it to the host.
	func showBoth(_ request: StJSON) {
		revealed.append(request)
		if driving { return }                  // a case records the request and opens no Finder window
		reveal?(request)
	}

	func replied(_ request: StJSON, _ reply: StJSON) {
		let verb = request["verb"] as? String ?? ""
		guard verb == "run" || verb == "fix" else { return }
		busy.remove(key(for: request))
	}

	func toggle(_ job: String) { if open.contains(job) { open.remove(job) } else { open.insert(job) } }
	func fold(_ card: String) { if shut.contains(card) { shut.remove(card) } else { shut.insert(card) } }

	var failed: Int { jobs["failed"] as? Int ?? 0 }
	var late: Int { jobs["late"] as? Int ?? 0 }
}

func stText(_ d: StJSON, _ key: String) -> String { d[key] as? String ?? "" }
func stFlag(_ d: StJSON, _ key: String) -> Bool { d[key] as? Bool ?? false }
func stNumber(_ d: StJSON, _ key: String) -> Double { (d[key] as? NSNumber)?.doubleValue ?? 0 }

func stPillColor(_ pill: String) -> Color {
	switch pill {
	case "good": return .green
	case "look": return .orange
	case "late", "act": return .red
	default: return .secondary
	}
}

func stStateColor(_ state: String) -> Color {
	switch state {
	case "good": return .green
	case "warning": return .orange
	case "critical": return .red
	default: return Color.secondary.opacity(0.35)
	}
}

// MARK: the views

// The page's job row (`.jobs .row`: grid-template-columns 18px minmax(160px,1fr) 180px 86px minmax(0,300px); gap 12px; padding 8px 2px) and its cards (.card, .head, .body).
// Every column but the name has one width, so the strip, the age, the pill and *Run now* each start at one x on every row.
enum StatusMeasure {
	static let nameLeast: CGFloat = 160      // the name column's least width
	static let strip: CGFloat = 180          // the strip's column
	static let age: CGFloat = 86             // the age's column
	static let pill: CGFloat = 76            // the widest pill word, "Act now", with its padding
	static let run: CGFloat = 84             // *Run now* at the small control size
	static let gap: CGFloat = 12             // .row gap
	static let rowY: CGFloat = 8             // .row padding
	static let cell = CGSize(width: 11, height: 18)   // .strip i
	static let cellGap: CGFloat = 2
	static let margin: CGFloat = 30          // main{padding:22px 30px}
	static let marginTop: CGFloat = 22
	static let cardGap: CGFloat = 16         // .grid gap
	static let radius: CGFloat = 14          // .card
	static let headX: CGFloat = 16           // .head padding 14px 16px
	static let headY: CGFloat = 14
	static let body: CGFloat = 16            // .body padding 0 16px 16px
}
let stPillColumn = StatusMeasure.pill
let stRunColumn = StatusMeasure.run

struct StPill: View {
	let pill: String, word: String
	var body: some View {
		Text(word).font(PageMeasure.font(PageMeasure.meta, .semibold)).lineLimit(1).fixedSize()
			.padding(.horizontal, 8).padding(.vertical, 2)
			.background(Capsule().fill(stPillColor(pill).opacity(pill == "wait" ? 0.12 : 0.16)))
			.foregroundColor(pill == "wait" ? .secondary : stPillColor(pill))
	}
}

struct StCard<Content: View>: View {
	@ObservedObject var m: StatusModel
	let id: String, title: String, meta: String
	@ViewBuilder let content: () -> Content
	var body: some View {
		let open = !m.shut.contains(id)
		VStack(alignment: .leading, spacing: 0) {
			Button(action: { m.fold(id) }) {
				HStack(spacing: 8) {
					Image(systemName: open ? "chevron.down" : "chevron.right").font(PageMeasure.font(PageMeasure.meta, .bold)).foregroundColor(PageMeasure.muted).frame(width: 14)
					Text(title).font(PageMeasure.font(PageMeasure.h3, .bold)).lineLimit(1).fixedSize()
					Spacer()
					if !meta.isEmpty { Text(meta).font(PageMeasure.font(PageMeasure.meta)).foregroundColor(PageMeasure.muted).lineLimit(1) }
				}
				.padding(.horizontal, StatusMeasure.headX).padding(.vertical, StatusMeasure.headY).contentShape(Rectangle())
			}
			.buttonStyle(.plain)
			.accessibilityIdentifier("status-card-" + id)
			.accessibilityValue(open ? "1" : "0")
			if open { VStack(alignment: .leading, spacing: 10) { content() }.font(PageMeasure.font(PageMeasure.body)).padding(.horizontal, StatusMeasure.body).padding(.bottom, StatusMeasure.body) }
		}
		.background(RoundedRectangle(cornerRadius: StatusMeasure.radius).fill(TodoMeasure.surface))
		.overlay(RoundedRectangle(cornerRadius: StatusMeasure.radius).stroke(TodoMeasure.line))
		.stMark("card-" + id)
	}
}

struct StJobRow: View {
	@ObservedObject var m: StatusModel
	let job: StJSON
	var body: some View {
		let name = stText(job, "name")
		let open = m.open.contains(name)
		VStack(alignment: .leading, spacing: 4) {
			// The page's grid, column by column: name (the rest), strip, age, pill, *Run now*. Each of the last four has one width, whatever the word or the button.
			HStack(spacing: StatusMeasure.gap) {
				VStack(alignment: .leading, spacing: 0) {
					Button(action: { m.toggle(name) }) {
						HStack(spacing: 6) {
							Image(systemName: open ? "chevron.down" : "chevron.right").font(.system(size: 10, weight: .bold)).foregroundColor(PageMeasure.muted).frame(width: 12)
							Text(name).font(PageMeasure.font(PageMeasure.body, .medium)).lineLimit(1)
						}
						.contentShape(Rectangle())
					}
					.buttonStyle(.plain)
					.accessibilityIdentifier("status-job-" + name)
					.accessibilityValue(open ? "1" : "0")
					.stMark("job-" + name, name)
					Text(stText(job, "schedule")).font(PageMeasure.font(PageMeasure.meta)).foregroundColor(PageMeasure.muted).lineLimit(1).truncationMode(.tail)
						.padding(.leading, 18).stMark("job-schedule-" + name, stText(job, "schedule"))
				}
				.frame(minWidth: StatusMeasure.nameLeast, maxWidth: .infinity, alignment: .leading)
				HStack(spacing: StatusMeasure.cellGap) {
					ForEach(Array((job["strip"] as? [StJSON] ?? []).enumerated()), id: \.offset) { _, cell in
						RoundedRectangle(cornerRadius: 3).fill(stStateColor(stText(cell, "state"))).frame(width: StatusMeasure.cell.width, height: StatusMeasure.cell.height)
							.help(stText(cell, "tip")).accessibilityLabel(stText(cell, "tip"))
					}
				}
				.accessibilityElement(children: .contain).accessibilityIdentifier("status-strip-" + name)
				.frame(width: StatusMeasure.strip, alignment: .leading).stMark("job-strip-" + name)
				Text(stText(job, "last")).font(PageMeasure.font(PageMeasure.meta)).monospacedDigit().foregroundColor(PageMeasure.soft).lineLimit(1)
					.help(job["took"] == nil || job["took"] is NSNull ? "" : "took \(Int(stNumber(job, "took")))s")
					.frame(width: StatusMeasure.age, alignment: .leading).stMark("job-age-" + name, stText(job, "last"))
				StPill(pill: stText(job, "pill"), word: stText(job, "word"))
					.help(stText(job, "tip")).accessibilityIdentifier("status-pill-" + name).accessibilityValue(stText(job, "word"))
					.frame(width: StatusMeasure.pill, alignment: .leading).stMark("job-pill-" + name, stText(job, "word"))
				Group {
					if let run = job["run"] as? StJSON {
						Button("Run now") { m.press(run) }.controlSize(.small).disabled(m.busy.contains(m.key(for: run)))
							.accessibilityIdentifier("status-run-" + name)
					} else {
						Color.clear.frame(height: 1)
					}
				}
				.frame(width: StatusMeasure.run, alignment: .trailing).stMark("job-run-" + name)
			}
			if !stText(job, "say").isEmpty {
				Text(stText(job, "say")).font(PageMeasure.font(PageMeasure.meta)).foregroundColor(stFlag(job, "ok") ? PageMeasure.soft : .red).padding(.leading, 18)
					.accessibilityIdentifier("status-say-" + name)
			}
			if open { StJobPanel(job: job).padding(.leading, 16) }
		}
		.padding(.vertical, StatusMeasure.rowY).padding(.horizontal, 2)
	}
}

struct StJobPanel: View {
	let job: StJSON
	var body: some View {
		let panel = job["panel"] as? StJSON ?? [:]
		VStack(alignment: .leading, spacing: 6) {
			if !stText(panel, "about").isEmpty { Text(stText(panel, "about")).font(PageMeasure.font(PageMeasure.sub)) }
			ForEach(Array((panel["facts"] as? [[String]] ?? []).enumerated()), id: \.offset) { _, f in
				if f.count == 2 { HStack(alignment: .top, spacing: 8) { Text(f[0]).font(PageMeasure.font(PageMeasure.meta)).foregroundColor(.secondary).frame(width: 90, alignment: .leading); Text(f[1]).font(PageMeasure.font(PageMeasure.meta)) } }
			}
			let steps = panel["steps"] as? [[String]] ?? []
			if !steps.isEmpty {
				Text("Steps, last run").font(PageMeasure.font(PageMeasure.meta, .semibold))
				ForEach(Array(steps.enumerated()), id: \.offset) { _, s in Text(s.joined(separator: " \u{00B7} ")).font(PageMeasure.font(PageMeasure.meta)) }
			}
			Text("Last runs").font(PageMeasure.font(PageMeasure.meta, .semibold))
			let runs = panel["runs"] as? [[String]] ?? []
			if runs.isEmpty { Text("None in \(Int(stNumber(panel, "days"))) days.").font(PageMeasure.font(PageMeasure.meta)).foregroundColor(.secondary) }
			ForEach(Array(runs.enumerated()), id: \.offset) { _, r in Text(r.joined(separator: " \u{00B7} ")).font(PageMeasure.font(PageMeasure.meta)) }
			Text("Log").font(PageMeasure.font(PageMeasure.meta, .semibold))
			let log = panel["log"] as? [String] ?? []
			Text(log.isEmpty ? "No log yet." : log.joined(separator: "\n")).font(.system(size: PageMeasure.meta, design: .monospaced)).foregroundColor(.secondary)
				.textSelection(.enabled).frame(maxWidth: .infinity, alignment: .leading)
		}
	}
}

struct StJobsCard: View {
	@ObservedObject var m: StatusModel
	var body: some View {
		let meta = [(m.failed, "failed"), (m.late, "late")].filter { $0.0 > 0 }.map { "\($0.0) \($0.1)" }.joined(separator: " \u{00B7} ")
		StCard(m: m, id: "jobs", title: "Scheduled jobs", meta: meta) {
			if stFlag(m.jobs, "present") == false && m.rows("garrick").isEmpty && m.rows("yours").isEmpty {
				Text("No scheduled jobs found.").foregroundColor(.secondary)
			}
			ForEach([("Garrick's", "garrick"), ("Yours", "yours")], id: \.1) { head, key in
				let rows = m.rows(key).filter { !m.attention || !stFlag($0, "ok") }
				if !rows.isEmpty {
					Text(head).font(PageMeasure.font(PageMeasure.meta, .semibold)).foregroundColor(.secondary)
					ForEach(rows, id: \.stName) { StJobRow(m: m, job: $0) }
				}
			}
		}
	}
}

extension Dictionary where Key == String, Value == Any {
	var stName: String { self["name"] as? String ?? self["job"] as? String ?? "" }
}

struct StMeter: View {
	let meter: StJSON
	var body: some View {
		let kind = stText(meter, "kind")
		let color: Color = kind == "critical" ? .red : kind == "warning" ? .orange : .accentColor
		HStack(spacing: 10) {
			Text(stText(meter, "label")).font(PageMeasure.font(PageMeasure.sub)).foregroundColor(.secondary).lineLimit(1).frame(width: 190, alignment: .leading)
			GeometryReader { g in
				ZStack(alignment: .leading) {
					Capsule().fill(Color.secondary.opacity(0.18))
					Capsule().fill(color).frame(width: max(0, min(1, stNumber(meter, "pct") / 100)) * g.size.width)
				}
			}
			.frame(height: 6)
			Text(stText(meter, "right")).font(PageMeasure.font(PageMeasure.sub)).monospacedDigit().lineLimit(1).frame(width: 110, alignment: .trailing)
		}
		.help(stText(meter, "tip")).accessibilityElement(children: .combine)
	}
}

struct StChart: View {
	let chart: StJSON
	var body: some View {
		let days = chart["days"] as? [StJSON] ?? []
		VStack(alignment: .leading, spacing: 4) {
			Text(stText(chart, "title")).font(PageMeasure.font(PageMeasure.sub)).foregroundColor(.secondary)
			if stFlag(chart, "enough") && !days.isEmpty {
				HStack(alignment: .bottom, spacing: 3) {
					ForEach(Array(days.enumerated()), id: \.offset) { _, d in
						VStack(spacing: 2) {
							Text(stText(d, "label")).font(.system(size: 9)).foregroundColor(.secondary).lineLimit(1).fixedSize().frame(height: 11)
							RoundedRectangle(cornerRadius: 2).fill(Color.accentColor.opacity(0.75)).frame(height: max(2, 48 * stNumber(d, "height") / 100))
						}
						.frame(maxWidth: .infinity).help(stText(d, "tip")).accessibilityLabel(stText(d, "tip"))
					}
				}
				.frame(height: 64, alignment: .bottom)
				HStack(spacing: 3) { ForEach(Array(days.enumerated()), id: \.offset) { _, d in Text(stText(d, "tick")).font(.system(size: 9)).foregroundColor(.secondary).frame(maxWidth: .infinity) } }
			} else {
				Text("Recording \(stText(chart, "since")). The cost per day shows once three days have calls.").font(PageMeasure.font(PageMeasure.meta)).foregroundColor(.secondary)
			}
		}
		.accessibilityIdentifier("status-chart")
	}
}

struct StCallsCard: View {
	@ObservedObject var m: StatusModel
	let calls: StJSON
	var body: some View {
		StCard(m: m, id: "calls", title: "Assistant calls", meta: "") {
			ForEach(Array((calls["meters"] as? [StJSON] ?? []).enumerated()), id: \.offset) { _, meter in StMeter(meter: meter) }
			HStack(spacing: 10) {
				Text("Per call").font(PageMeasure.font(PageMeasure.sub)).foregroundColor(.secondary).frame(width: 190, alignment: .leading)
				Text(stText(calls, "per_call")).font(PageMeasure.font(PageMeasure.sub)).monospacedDigit()
			}
			.help("What one Claude call may spend before it is stopped: GARRICK_MAX_CALL_USD")
			if let chart = calls["chart"] as? StJSON { StChart(chart: chart) }
			let rows = (calls["rows"] as? [StJSON] ?? []).filter { !m.attention || !stFlag($0, "ok") }
			if rows.isEmpty {
				Text(stFlag(calls, "empty") || (calls["rows"] as? [StJSON] ?? []).isEmpty ? "No calls yet." : "Nothing here needs attention.").foregroundColor(.secondary)
			} else {
				VStack(spacing: 4) {
					HStack(spacing: 8) {
						Text("Job").frame(maxWidth: .infinity, alignment: .leading).stMark("calls-head-job", "Job")
						Text("Calls").frame(width: 70, alignment: .trailing).stMark("calls-head-calls", "Calls")
						Text("Cost").frame(width: 90, alignment: .trailing).stMark("calls-head-cost", "Cost")
						Text("Failed").frame(width: 70, alignment: .trailing).stMark("calls-head-failed", "Failed")
					}
					.font(PageMeasure.font(PageMeasure.meta, .semibold)).foregroundColor(.secondary)
					Divider()
					ForEach(Array(rows.enumerated()), id: \.offset) { _, r in
						HStack(spacing: 8) {
							Text(stText(r, "job")).lineLimit(1).fixedSize().frame(maxWidth: .infinity, alignment: .leading).stMark("calls-job-" + stText(r, "job"), stText(r, "job"))
							Text(stText(r, "calls")).monospacedDigit().frame(width: 70, alignment: .trailing).stMark("calls-calls-" + stText(r, "job"), stText(r, "calls"))
							Text(stText(r, "cost")).monospacedDigit().frame(width: 90, alignment: .trailing).stMark("calls-cost-" + stText(r, "job"), stText(r, "cost"))
							Text(stText(r, "failed")).monospacedDigit().foregroundColor(stFlag(r, "ok") ? .primary : .red).frame(width: 70, alignment: .trailing)
								.stMark("calls-failed-" + stText(r, "job"), stText(r, "failed"))
						}
						.font(PageMeasure.font(PageMeasure.sub)).accessibilityIdentifier("status-calls-row-" + stText(r, "job"))
					}
				}
			}
		}
	}
}

struct StChecksCard: View {
	@ObservedObject var m: StatusModel
	let check: StJSON
	var body: some View {
		StCard(m: m, id: "checks", title: "Checks", meta: stText(check, "meta")) {
			if !stText(check, "words").isEmpty { Text(stText(check, "words")).foregroundColor(.secondary) }
			else if stText(check, "state") == "clear" { Text("The check found nothing to fix.").foregroundColor(.secondary) }
			if !stText(check, "kept").isEmpty {
				Text(stText(check, "kept")).font(PageMeasure.font(PageMeasure.meta)).foregroundColor(.secondary).accessibilityIdentifier("status-kept")
			}
			ForEach(Array((check["findings"] as? [StJSON] ?? []).enumerated()), id: \.offset) { i, f in
				VStack(alignment: .leading, spacing: 4) {
					Text(stText(f, "shown")).font(.system(size: PageMeasure.meta, design: .monospaced)).foregroundColor(.secondary).lineLimit(1).truncationMode(.middle)
					Text(stText(f, "what")).font(PageMeasure.font(PageMeasure.sub)).fixedSize(horizontal: false, vertical: true)
					HStack(alignment: .top, spacing: 10) {
						Text(stText(f, "fix")).font(PageMeasure.font(PageMeasure.sub)).foregroundColor(.secondary).fixedSize(horizontal: false, vertical: true)
						Spacer(minLength: 8)
						if let request = f["request"] as? StJSON {
							Button("Fix") { m.press(request) }.controlSize(.small).disabled(m.busy.contains(m.key(for: request)))
								.accessibilityIdentifier("status-fix-\(i)")
						}
					}
				}
				.accessibilityElement(children: .contain).accessibilityIdentifier("status-finding-\(i)")
			}
		}
	}
}

struct StReposCard: View {
	@ObservedObject var m: StatusModel
	var body: some View {
		let changed = m.repos.filter { ($0["dirty"] as? Int ?? 0) > 0 }.count
		let rows = m.repos.filter { !m.attention || !stFlag($0, "ok") }
		StCard(m: m, id: "repos", title: "Repositories", meta: changed > 0 ? "\(changed) with changes" : "") {
			// A published file that differs from its shared copy, above the repositories as the page lists it. *Show both* sends the page's own request: the four names
			// the page's button carries, to the one owner of the Finder windows (AppLinks.swift `revealBoth`), which finds the two copies itself from drift.json.
			ForEach(Array(m.drift.enumerated()), id: \.offset) { i, f in
				HStack(alignment: .top, spacing: 10) {
					Image(systemName: "exclamationmark.triangle.fill").foregroundColor(.orange).font(PageMeasure.font(PageMeasure.meta))
					Text(stText(f, "text")).font(PageMeasure.font(PageMeasure.sub)).fixedSize(horizontal: false, vertical: true).stMark("drift-\(i)", stText(f, "text"))
					Spacer(minLength: 8)
					if let reveal = f["reveal"] as? StJSON {
						Button("Show both") { m.showBoth(reveal) }.controlSize(.small).accessibilityIdentifier("status-showboth-\(i)")
							.help("Show the copy here and the shared copy in Finder, each in its own window")
					}
				}
				.accessibilityElement(children: .contain).accessibilityIdentifier("status-drift-\(i)")
			}
			if m.repos.isEmpty { Text("No git repositories found.").foregroundColor(.secondary) }
			ForEach(Array(rows.enumerated()), id: \.offset) { _, r in
				VStack(alignment: .leading, spacing: 4) {
					HStack(spacing: 10) {
						Text(stText(r, "name")).fontWeight(.medium).lineLimit(1).fixedSize()
						Text(stText(r, "said")).font(PageMeasure.font(PageMeasure.meta)).foregroundColor(.secondary).lineLimit(1)
						Spacer()
						StPill(pill: stText(r, "pill"), word: stText(r, "word"))
					}
					.help(stText(r, "tip")).accessibilityElement(children: .combine).accessibilityIdentifier("status-repo-" + stText(r, "name"))
					ForEach(Array((r["groups"] as? [StJSON] ?? []).enumerated()), id: \.offset) { _, g in
						Text("\(stText(g, "label")), \(Int(stNumber(g, "n")))").font(PageMeasure.font(PageMeasure.meta, .semibold)).foregroundColor(.secondary)
						ForEach(g["paths"] as? [String] ?? [], id: \.self) { p in Text(p).font(.system(size: PageMeasure.meta, design: .monospaced)).lineLimit(1).truncationMode(.middle) }
						if Int(stNumber(g, "more")) > 0 { Text("and \(Int(stNumber(g, "more"))) more").font(PageMeasure.font(PageMeasure.meta)).foregroundColor(.secondary) }
					}
				}
			}
		}
	}
}

struct StWikisCard: View {
	@ObservedObject var m: StatusModel
	var body: some View {
		StCard(m: m, id: "wikis", title: "Wikis", meta: "") {
			if m.wikis.isEmpty { Text("No wiki logs found.").foregroundColor(.secondary) }
			ForEach(Array(m.wikis.enumerated()), id: \.offset) { _, w in
				VStack(alignment: .leading, spacing: 2) {
					Text(stText(w, "name")).fontWeight(.medium)
					Text(stText(w, "newest")).font(PageMeasure.font(PageMeasure.meta)).foregroundColor(.secondary).fixedSize(horizontal: false, vertical: true)
				}
				.accessibilityElement(children: .combine).accessibilityIdentifier("status-wiki-" + stText(w, "name"))
			}
		}
	}
}

struct StatusTabView: View {
	@ObservedObject var m: StatusModel
	var body: some View {
		ScrollView {
			VStack(alignment: .leading, spacing: StatusMeasure.cardGap) {
				HStack(spacing: 0) {                // the page's switch: at the right, the switch first and its words after (.switch)
					Spacer(minLength: 0)
					Toggle("Only what needs attention", isOn: $m.attention).toggleStyle(.switch).labelsHidden().controlSize(.small)
						.accessibilityLabel("Only what needs attention").accessibilityIdentifier("status-only")
					Text("Only what needs attention").font(.callout).padding(.leading, 8)
						.onTapGesture { m.attention.toggle() }.accessibilityHidden(true)
				}
				StJobsCard(m: m)
				if let calls = m.calls { StCallsCard(m: m, calls: calls) }
				if !m.contextTab, let check = m.check { StChecksCard(m: m, check: check) }
				StReposCard(m: m)
				StWikisCard(m: m)
			}
			.padding(.horizontal, StatusMeasure.margin).padding(.top, StatusMeasure.marginTop).padding(.bottom, 40)
			.frame(maxWidth: .infinity, alignment: .leading)
			.coordinateSpace(name: "status")
		}
		.onPreferenceChange(StMarkKey.self) { m.marks = $0 }
		.background(Color(NSColor.windowBackgroundColor))
		.accessibilityIdentifier("app-status")
	}
}

// MARK: in the window

let nativeStatus = NativeStatus()

final class NativeStatus {
	var app: StatusApp? { NSApp.delegate as? StatusApp }
	let model = StatusModel()
	var pane: NSHostingView<StatusTabView>!
	var forcedOff = false                // the drive's switch: an app that does not draw Status, as a test has it
	var frozen = false                   // the drive's switch: a document of the helper's is passed over, so a case's own stays
	var shown = false                    // the page has been told the app draws Status
	var onTab = false
	var tabOverride: Bool?               // the drive's switch: whether the page has a Context tab, as a case has it
	var rereadAt = Date.distantPast
	var timer: Timer?
	var later: Timer?

	init() {
		pane = NSHostingView(rootView: StatusTabView(m: model))
		pane.isHidden = true
		pane.setAccessibilityIdentifier("app-status")
		model.send = { [weak self] request in self?.send(request) ?? false }
		model.reveal = { [weak self] row in self?.app?.revealBoth(row) }
	}

	// Whether the app draws Status now: a readable document of this release, the app's tab row, and no switch against it.
	var enabled: Bool { model.readable && !forcedOff && app?.nativeTodo?.enabled == true && (app?.nativeTodo?.tabs.items.contains { $0.t == "status" } ?? false) }

	// A request leaves through the one owner of what is in flight (AppActions.swift), as every request of a native tab does.
	func send(_ request: StJSON) -> Bool {
		workActions.app = app
		let file = (request["file"] as? String ?? "").split(separator: "/").last.map(String.init) ?? ""
		let say = request["verb"] as? String == "run" ? "Starting \(request["job"] as? String ?? "")\u{2026}" : "Fixing \(file)\u{2026}"      // the page's own working lines
		return workActions.act(request, say: say, lines: nil)
	}

	// The helper's `status` document.
	func document(_ doc: StJSON) {
		if frozen { return }
		feed(doc)
	}

	func feed(_ doc: StJSON) {
		model.readable = doc["api"] as? Int == 1 && doc["readable"] as? Bool == true
		if model.readable { model.doc = doc }
		refresh()
	}

	func gone() {
		if frozen { return }
		model.readable = false
		refresh()
	}

	func replied(_ request: StJSON, _ reply: StJSON) {
		model.replied(request, reply)
		let verb = request["verb"] as? String ?? ""
		if verb == "run" || verb == "fix" { reread(force: true) }
	}

	// The helper does not watch what Status reads: the app asks for the document again when the tab is shown, when the jobs or the check change, after its own requests,
	// and once a minute while the tab is shown. Never more than once in two seconds.
	func reread(force: Bool = false) {
		guard shown, onTab || force else { return }
		let since = Date().timeIntervalSince(rereadAt)
		guard since > 2 || force else {                                  // too soon: put it off to two seconds after the last, never drop it (M6)
			if later == nil {
				later = Timer.scheduledTimer(withTimeInterval: 2.1 - since, repeats: false) { [weak self] _ in self?.later = nil; self?.reread() }
			}
			return
		}
		rereadAt = Date()
		if driving && !CommandLine.arguments.contains("--worklive") { return }
		app?.liveSend(["type": "reread", "documents": ["status"]])
	}

	// The page is told whether the app draws Status, which hides its own tab.
	func refresh() {
		model.contextTab = tabOverride ?? (app?.nativeTodo?.tabs.items.contains { $0.t == "questions" } ?? false)
		let on = enabled
		if on != shown {
			shown = on
			app?.web.evaluateJavaScript("window.GarrickStatusNative&&GarrickStatusNative(\(on))")
			app?.pushAppState()
		}
		if let todo = app?.nativeTodo { todo.reshow() } else { show("") }     // the web view is hidden or shown with the pane
	}

	func syncPage() {
		guard shown else { return }
		app?.web.evaluateJavaScript("window.GarrickStatusNative&&GarrickStatusNative(true)")
	}

	// The window shows the pane over the page's web view when the Status tab is the tab chosen.
	func show(_ name: String) {
		let on = enabled && name == "status" && app?.nativeTodo?.settingsOver != true
		let was = onTab
		onTab = on
		pane.isHidden = !on
		if on != was {                                                    // the minute is restarted only when the tab comes or goes, not at each document (M6)
			timer?.invalidate()
			timer = nil
			later?.invalidate()
			later = nil
			if on { timer = Timer.scheduledTimer(withTimeInterval: 60, repeats: true) { [weak self] _ in self?.reread() } }
		}
		if on && !was { reread() }
	}

	func state() -> [String: Any] {
		let doc = model.doc
		return ["enabled": enabled, "readable": model.readable, "shown": !pane.isHidden, "told": shown, "attention": model.attention, "open": model.open.sorted(), "shut": model.shut.sorted(),
		        "busy": model.busy.sorted(), "contextTab": model.contextTab, "failed": model.failed, "late": model.late,
		        "jobs": (model.rows("garrick") + model.rows("yours")).map { $0.stName }, "calls": (model.calls?["rows"] as? [StJSON] ?? []).map { $0["job"] as? String ?? "" },
		        "check": (model.check?["meta"] as? String) ?? NSNull(), "kept": (model.check?["kept"] as? String) ?? NSNull(),
		        "findings": (model.check?["findings"] as? [StJSON] ?? []).map { ["shown": $0["shown"] as? String ?? "", "request": $0["request"] ?? NSNull()] as [String: Any] },
		        "drift": model.drift.map { $0["text"] as? String ?? "" }, "revealed": model.revealed, "repos": model.repos.map { $0["name"] as? String ?? "" }, "wikis": model.wikis.map { $0["name"] as? String ?? "" }, "sent": model.sent,
		        "meters": (model.calls?["meters"] as? [StJSON] ?? []).count, "doc": doc.isEmpty ? NSNull() : true]
	}
}
