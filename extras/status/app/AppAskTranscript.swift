// The Ask window's exchange as text: each turn, its sources and its links.
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import AppKit
import Carbon.HIToolbox
import IOKit.pwr_mgt
import ServiceManagement
import SwiftUI
import UniformTypeIdentifiers
import UserNotifications
import WebKit

extension StatusApp {
	// Each state the window can be in, from the exchange and the request on its way: Ready,
	// Preparing, Command, Finding an answer, Answer, Clarification, Stopped or failed.
	func askRender() {
		guard askPanel != nil else { return }
		askZoneShow()
		askChoicesShow()
		let last = askTurns.last
		let running = askRunning != nil
		askLogBox.isHidden = !askExpanded
		if askExpanded {
			askLog.textStorage?.setAttributedString(askTranscript())
			askLog.scrollToEndOfDocument(nil)
		}
		let preparing = (askPreparing || askResetting) && !running
		askField.isEditable = !askResetting
		askWorking.isHidden = !running && !preparing
		askStopButton.isHidden = !running
		askStopButton.isEnabled = askRunning?.stopped != true
		if running {
			if askRunning?.stopped == true {
				askSaid.stringValue = "Stopping…"
			} else if askSaid.stringValue.isEmpty || askSaid.stringValue == "Preparing the assistant…" {
				askSaid.stringValue = askPreparing ? "Waiting for the assistant to start…" : "Working…"
			}
			askSpinner.startAnimation(nil)
		} else if preparing {
			askSaid.stringValue = "Preparing the assistant…"
			askSpinner.startAnimation(nil)
		} else {
			askSaid.stringValue = ""
			askSpinner.stopAnimation(nil)
		}
		// Compact: the last request stands in the empty field, and its reply under it.
		let reply = !askExpanded && !running ? (last?.reply ?? "") + (last?.refreshed == true ? "\n" + askRefreshed : "") : ""
		askReply.stringValue = reply
		askReply.isHidden = reply.isEmpty
		askReply.textColor = last?.failed == true || last?.stopped == true ? .systemOrange : .secondaryLabelColor
		askField.placeholder = askExpanded ? askHint : last?.request ?? askHint
		askFoot.isHidden = askTurns.isEmpty
		askNewButton.title = running ? "Stop and start new" : "New conversation"
		askNewButton.isEnabled = askRunning?.stopped != true && !askResetting
		askFit()
	}

	// The exchange as the expanded window shows it: each request, then what came back; a
	// stop or a failure said as such; a wall reset as a divider above the turn it came with.
	func askTranscript() -> NSAttributedString {
		let out = NSMutableAttributedString()
		// At the text size ⌘+ and ⌘− set (#309): every turn is drawn again from askTurns, so one already
		// shown follows it, and so do the sources under an answer and their numbered links, which take `aside`.
		let size = askText()
		let asked: [NSAttributedString.Key: Any] = [.font: NSFont.boldSystemFont(ofSize: size), .foregroundColor: NSColor.labelColor]
		let said: [NSAttributedString.Key: Any] = [.font: NSFont.systemFont(ofSize: size), .foregroundColor: NSColor.labelColor]
		var aside: [NSAttributedString.Key: Any] = [.font: NSFont.systemFont(ofSize: size - 1), .foregroundColor: NSColor.secondaryLabelColor]
		for (i, turn) in askTurns.enumerated() {
			if turn.afresh && i > 0 {
				let centred = NSMutableParagraphStyle()
				centred.alignment = .center
				aside[.paragraphStyle] = centred
				out.append(NSAttributedString(string: askAfresh + "\n\n", attributes: aside))
				aside[.paragraphStyle] = nil
			}
			out.append(NSAttributedString(string: turn.request + "\n", attributes: asked))
			if turn.running {
				out.append(NSAttributedString(string: "…\n\n", attributes: aside))
				continue
			}
			var reply = said
			if turn.stopped || turn.failed { reply[.foregroundColor] = NSColor.systemOrange }
			if turn.claims.isEmpty {
				out.append(NSAttributedString(string: turn.reply + "\n\n", attributes: reply))
			} else {
				out.append(askCited(turn, at: i, said: reply, aside: aside))
			}
			if turn.refreshed { out.append(NSAttributedString(string: askRefreshed + "\n\n", attributes: aside)) }
			if !turn.detail.isEmpty || turn.next == "Try again" {
				var link = aside
				if turn.next == "Try again" {
					link[.link] = URL(string: askTryLink + "\(i)")
					out.append(NSAttributedString(string: "Try again", attributes: link))
					out.append(NSAttributedString(string: "   ", attributes: aside))
				}
				if !turn.detail.isEmpty {
					link[.link] = URL(string: askDetailLink + "\(i)")
					out.append(NSAttributedString(string: turn.detailOpen ? "Hide details" : "Details", attributes: link))
					if turn.detailOpen { out.append(NSAttributedString(string: "\n" + turn.detail, attributes: aside)) }
				}
				out.append(NSAttributedString(string: "\n\n", attributes: aside))
			}
		}
		return out
	}

	// An answer with its claims: each claim, then the number of each record it rests on as a
	// link; the sentences Garrick adds; the rest of an actions list, once its "And N more" is
	// clicked (#329); then the records cited, each with when it happened and when it was filed.
	// The links name the turn and the source, and only askOpenSource opens one; "And N more"
	// names the turn, and only askOpenMore opens it.
	func askCited(_ turn: AskTurn, at i: Int, said: [NSAttributedString.Key: Any], aside: [NSAttributedString.Key: Any]) -> NSAttributedString {
		let out = NSMutableAttributedString()
		let ids = turn.sources.map { $0["id"] as? String ?? "" }
		func link(_ text: String, _ n: Int) -> NSAttributedString {
			var a = aside
			a[.link] = URL(string: askSourceLink + "\(i)-\(n)")
			return NSAttributedString(string: text, attributes: a)
		}
		var first = true
		// An actions list reads one item to a line, its [n] at the end of it, and the count of the rest
		// on a line of its own after the last (#339); an answer's claims run on as sentences.
		let between = turn.listed ? "\n" : " "
		func claimed(_ claims: [[String: Any]]) {
			for claim in claims {
				guard let text = claim["text"] as? String, !text.isEmpty else { continue }
				out.append(NSAttributedString(string: first ? "" : between, attributes: said))
				out.append(askInline(text, said))
				first = false
				if claim["mark"] as? Bool == false { continue }      // the next claim rests on the same record: its marker stands for both
				for id in claim["ids"] as? [String] ?? [] {
					guard let n = ids.firstIndex(of: id) else { continue }
					out.append(NSAttributedString(string: " ", attributes: said))
					out.append(link("[\(n + 1)]", n))
				}
			}
		}
		claimed(turn.claims)
		// "And N more" is a link while the rest it counts is still to be listed.
		let opens = turn.rest.isEmpty ? turn.more["said"] as? String : nil
		for sentence in turn.after {
			out.append(NSAttributedString(string: first ? "" : between, attributes: said))
			var a = said
			if sentence == opens { a[.link] = URL(string: askMoreLink + "\(i)") }
			out.append(NSAttributedString(string: sentence, attributes: a))
			first = false
		}
		out.append(NSAttributedString(string: "\n", attributes: said))
		if !turn.rest.isEmpty {
			first = true
			claimed(turn.rest)
			out.append(NSAttributedString(string: "\n", attributes: said))
		}
		for (n, s) in turn.sources.enumerated() {
			let path = s["path"] as? String ?? ""
			let title = s["title"] as? String ?? ""
			out.append(NSAttributedString(string: "[\(n + 1)] ", attributes: aside))
			out.append(link(title.isEmpty ? (path as NSString).lastPathComponent : title, n))
			var when: [String] = []
			if let d = s["date"] as? String, !d.isEmpty { when.append(askDay(d)) }
			if let d = s["updated"] as? String, !d.isEmpty { when.append("updated " + askDay(d)) }
			else if let d = s["imported"] as? String, !d.isEmpty { when.append("filed " + askDay(d)) }
			out.append(NSAttributedString(string: (when.isEmpty ? "" : " · " + when.joined(separator: " · ")) + "\n", attributes: aside))
		}
		out.append(NSAttributedString(string: "\n", attributes: said))
		return out
	}

	// A claim as one line of text with the small inline subset of Markdown a session may write (#521):
	// **bold** and __bold__, *italic* and _italic_, and a leading "- " or "* " as a bullet. A marker
	// opens only before a word and closes only after one, so "5 * 3" and snake_case keep theirs, and an
	// unpaired marker stays as typed. No headings, no tables, no links: the brief says so too.
	func askInline(_ text: String, _ said: [NSAttributedString.Key: Any]) -> NSAttributedString {
		let out = NSMutableAttributedString()
		for run in askInlineRuns(text) {
			var a = said
			if (run.bold || run.italic), let font = said[.font] as? NSFont {
				var f = font
				if run.bold { f = NSFontManager.shared.convert(f, toHaveTrait: .boldFontMask) }
				if run.italic { f = NSFontManager.shared.convert(f, toHaveTrait: .italicFontMask) }
				a[.font] = f
			}
			out.append(NSAttributedString(string: run.text, attributes: a))
		}
		return out
	}

	// askInlineRuns begin: pure, the text and its emphasis, with nothing of AppKit in it.
	func askInlineRuns(_ line: String) -> [(text: String, bold: Bool, italic: Bool)] {
		var chars = Array(line)
		var runs: [(text: String, bold: Bool, italic: Bool)] = []
		if chars.count > 2, (chars[0] == "-" || chars[0] == "*"), chars[1] == " ", chars[2] != " " {
			runs.append(("\u{2022} ", false, false))
			chars.removeFirst(2)
		}
		func word(_ c: Character?) -> Bool { c.map { $0.isLetter || $0.isNumber } ?? false }
		func scan(_ cs: [Character], _ bold: Bool, _ italic: Bool) -> [(text: String, bold: Bool, italic: Bool)] {
			var out: [(text: String, bold: Bool, italic: Bool)] = []
			var plain = ""
			var i = 0
			while i < cs.count {
				let c = cs[i]
				if c == "*" || c == "_" {
					let n = (i + 1 < cs.count && cs[i + 1] == c) ? 2 : 1
					let before: Character? = i > 0 ? cs[i - 1] : nil
					let start = i + n
					if !word(before), start < cs.count, !cs[start].isWhitespace, cs[start] != c {
						var j = start
						var close: Int? = nil
						while j + n <= cs.count {
							if cs[j] == c, (n == 2 ? (j + 1 < cs.count && cs[j + 1] == c) : (j + 1 >= cs.count || cs[j + 1] != c)),
							   !cs[j - 1].isWhitespace, j > start, !word(j + n < cs.count ? cs[j + n] : nil) {
								close = j
								break
							}
							j += 1
						}
						if let end = close {
							if !plain.isEmpty { out.append((plain, bold, italic)); plain = "" }
							out += scan(Array(cs[start..<end]), bold || n == 2, italic || n == 1)
							i = end + n
							continue
						}
					}
				}
				plain.append(c)
				i += 1
			}
			if !plain.isEmpty { out.append((plain, bold, italic)) }
			return out
		}
		return runs + scan(chars, false, false)
	}
	// askInlineRuns end.

	// A date as ask.py gives it, YYYY-MM-DD, said the way this Mac writes dates; a month or a year as it stands.
	func askDay(_ iso: String) -> String {
		let f = DateFormatter()
		f.locale = Locale(identifier: "en_US_POSIX")
		f.dateFormat = "yyyy-MM-dd"
		guard iso.count == 10, let d = f.date(from: iso) else { return iso }
		return DateFormatter.localizedString(from: d, dateStyle: .medium, timeStyle: .none)
	}

	// A link in the exchange: the source it names, looked up in the turn that holds it.
	func textView(_ view: NSTextView, clickedOnLink link: Any, at charIndex: Int) -> Bool {
		guard view === askLog else { return false }
		let said = (link as? URL)?.absoluteString ?? link as? String ?? ""
		if said.hasPrefix(askMoreLink) {
			if let n = Int(said.dropFirst(askMoreLink.count)) { askOpenMore(n) }
			return true
		}
		if said.hasPrefix(askDetailLink) {
			if let n = Int(said.dropFirst(askDetailLink.count)), askTurns.indices.contains(n) {
				askTurns[n].detailOpen.toggle()
				askRender()
			}
			return true
		}
		if said.hasPrefix(askTryLink) {
			// The same request, once more, when none is on its way and this is the last turn: an earlier one is history.
			if let n = Int(said.dropFirst(askTryLink.count)), n == askTurns.count - 1, askRunning == nil, !askResetting {
				askSend(askTurns[n].request)
			}
			return true
		}
		guard said.hasPrefix(askSourceLink) else { return false }
		let n = said.dropFirst(askSourceLink.count).split(separator: "-").compactMap { Int($0) }
		guard n.count == 2, n[0] < askTurns.count, n[1] < askTurns[n[0]].sources.count else { return true }
		askOpenSource(askTurns[n[0]].sources[n[1]])
		return true
	}

	// "And N more" under an actions list, clicked (#329): the rest ask.py read with the list, from
	// what its reply already holds, listed under the answer with its sources numbered after the
	// others. No request goes to ask.py, and no session is told anything.
	func askOpenMore(_ i: Int) {
		guard askTurns.indices.contains(i), askTurns[i].rest.isEmpty else { return }
		var turn = askTurns[i]
		let rest = turn.more["claims"] as? [[String: Any]] ?? []
		guard !rest.isEmpty else { return }
		turn.rest = rest
		turn.sources += turn.more["sources"] as? [[String: Any]] ?? []
		askTurns[i] = turn
		askRender()
	}
}
