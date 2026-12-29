// Ask: a request sent to ask.py, its answer, and the zone it is answered in.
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
	// Ask's background session (#261): kept while Ask is on, started again by ask.py if it
	// died, and stopped once Ask is switched off in Settings. Read at each tick, so the switch needs no restart.
	// What a tick calls: "keep" while Ask answers, "stop" once after it no longer does, else nothing at all.
	func askTick() -> String? { askReady() ? "keep" : (askKept ? "stop" : nil) }

	func askKeep() {
		if checking { return }
		syncAskKey()                      // an assistant installed, or gone, since the last tick
		guard let op = askTick() else { return }
		askKept = op == "keep"
		askCall([op]) { _ in }
	}

	// --drive's "askstate": what a tick would call, the key the app would hold, and why Ask is off.
	func driveAsk(_ op: String, _ id: Any) -> Bool {
		guard op == "askstate" else { return false }
		let menu = NSMenuItem(title: "", action: #selector(showAsk(_:)), keyEquivalent: "")
		driveSay(["id": id, "why": askCannot() ?? "", "on": askOn(), "tick": askTick() ?? "", "key": askReady() && askSpec() != nil,
		          "menu": validateMenuItem(menu)])
		return true
	}

	// The request goes to ask.py, which keeps a warm assistant session, checks
	// what it proposes and runs it through page_action.py. What comes back to
	// open, a project or a thread, opens here, as its row's icons open it, in
	// the app the request named, or, with none named, as clicking its row
	// opens it, through the default Settings picks (#307). The reply is the
	// session's sentence and what was done; ranAway says an app came forward;
	// and the reply itself, with its kind. Progress comes before it, line by line.
	// An app the request named must be switched on in Settings, as on the page.
	@discardableResult
	func askGarrick(_ text: String, picked: Bool = false, progress: @escaping (String) -> Void = { _ in },
	                done: @escaping (String, Bool, [String: Any]) -> Void) -> AskRequest? {
		// The zone the window answers in goes with every request (#317); `picked` when a zone's button chose it.
		let zone = askZone()
		let args = zone.isEmpty ? ["ask", "--", text] : ["ask", "--zone", zone] + (picked ? ["--picked"] : []) + ["--", text]
		return askStream(args, progress: progress) { [weak self] out in
			guard let self else { return }
			let say = out["say"] as? String ?? ""
			var lines = out["done"] as? [String] ?? []
			var ok = out["ok"] as? Bool ?? false
			var opened = false
			for item in out["launch"] as? [[String: Any]] ?? [] {
				guard let folder = item["folder"] as? String else { continue }
				let app = item["app"] as? String ?? ""
				let agent = item["agent"] as? String ?? ""
				// No app named: exactly what clicking its row does (#307).
				if app.isEmpty {
					if self.openAsRow(item) { opened = true }
					continue
				}
				// Named: that app, and for cmux the assistant named with it, each switched on in Settings.
				if let off = [app, agent].first(where: { !$0.isEmpty && !launcherOn($0) }) {
					lines.append("Refused: \(off == "cmux" ? off : off.capitalized) is switched off in Settings")
					ok = false
					continue
				}
				if self.launch(app, folder, phrase: item["phrase"] as? String ?? "", desk: item["dk"] != nil, agent: agent) { opened = true }
			}
			// Each action the box ran moves its row on the page at once, as a button's does (#344).
			let ran = out["acted"] as? [[String: Any]] ?? []
			for one in ran {
				if let request = one["request"] as? [String: Any], let reply = one["reply"] as? [String: Any] {
					self.acted(request, reply, toasting: false)
				}
			}
			// No build follows (0.97.0, P7a): the helper reads what the actions changed.
			// A line of what was done that says what the sentence says, case and a final full stop
			// aside, is not shown a second time under it (#283).
			let same = { (s: String) -> String in
				var t = s.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
				if t.hasSuffix(".") { t.removeLast() }
				return t
			}
			let shown = lines.filter { same($0) != same(say) }
			done(([say] + shown.map { "  " + $0 }).filter { !$0.isEmpty }.joined(separator: "\n"), opened && ok, out)
		}
	}

	// An answer, a question back or a refusal stays in the window to be read or
	// answered; when an app came forward with what was asked for, the window hides.
	// Either way the exchange is kept. One request at a time: Return while one runs does nothing.
	@objc func askSubmit(_ sender: Any? = nil) {
		let text = askField.string.trimmingCharacters(in: .whitespacesAndNewlines)
		guard !text.isEmpty, askRunning == nil, !askResetting else { return }
		askField.string = ""
		askSend(text)
	}

	// One request on its way, as a turn of the exchange; `picked` when a zone's button sent it again (#317).
	func askSend(_ text: String, picked: Bool = false) {
		var asked = AskTurn(request: text)
		let sentZone = askZone()          // the zone this request goes in: a reply moves the selector only from it
		asked.afresh = askNextAfresh
		askNextAfresh = false
		askTurns.append(asked)
		let at = askTurns.count - 1
		askRunning = askGarrick(text, picked: picked, progress: { [weak self] said in self?.askProgress(said) }) { [weak self] reply, ranAway, out in
			guard let self else { return }
			self.askRunning = nil
			let startNew = self.askNewAfterStop
			self.askNewAfterStop = false
			let zoneNew = self.askZoneAfterStop
			self.askZoneAfterStop = false
			if startNew && out["stopped"] as? Bool == true {    // Stop and start new, stopped: nothing was done to keep
				return self.askNew(nil)
			}
			guard at < self.askTurns.count else { return self.askRender() }
			var turn = self.askTurns[at]
			turn.running = false
			turn.reply = reply.isEmpty ? "No answer." : reply
			turn.kind = out["kind"] as? String ?? "command"
			turn.stopped = out["stopped"] as? Bool == true
			turn.failed = out["failed"] as? Bool == true
			// A wall reset, or a zone the sessions had not answered in (#317): the divider either way.
			turn.afresh = turn.afresh || out["reset"] is String
			turn.refreshed = out["refreshed"] as? Bool == true
			turn.zones = out["zones"] as? [[String: Any]] ?? []
			turn.retry = out["retry"] as? String ?? ""
			// A failure says the table's sentence; the words ask.py gave are the Details, and nothing is dropped (#511).
			if out["ok"] as? Bool == false, !turn.stopped, out["capped"] as? Bool != true,
			   let plain = out["plain"] as? [String: Any], let line = plain["say"] as? String, !line.isEmpty {
				turn.detail = turn.reply == line ? "" : turn.reply
				turn.reply = line
				turn.next = plain["next"] as? String ?? ""
				turn.failed = true
				self.askExpanded = true
			}
			turn.choices = out["choices"] as? [[String: Any]] ?? []
			// The zone the answer was read in: the selector follows it, with no new conversation, since
			// ask.py started one itself when the zone changed (#317).
			// Never over a zone you picked after sending: that one stands, and starts its own conversation.
			if let z = out["zone"] as? String, askZoneNames().contains(z), !zoneNew, self.askZone() == sentZone {
				self.askSetZone(z)
			}
			if turn.kind == "answer" {
				turn.claims = out["claims"] as? [[String: Any]] ?? []
				turn.after = out["after"] as? [String] ?? []
				turn.sources = out["sources"] as? [[String: Any]] ?? []
				turn.more = out["more"] as? [String: Any] ?? [:]
				turn.listed = out["listed"] as? Bool == true
			}
			self.askTurns[at] = turn
			if turn.kind != "command" || turn.afresh || startNew { self.askExpanded = true }
			// Stopped: nothing was done, so the question goes back in the field, to be sent again or changed.
			if turn.stopped && self.askField.string.isEmpty { self.askField.string = text }
			// The answer to a question back crossed a wall (#294): nothing of it was sent, and the question
			// comes back in the field with the option it was settled to, the cursor at its end, for you to
			// read and send. Never sent from here.
			if let refill = out["refill"] as? String, !refill.isEmpty, self.askField.string.isEmpty {
				self.askField.string = refill
				self.askField.setSelectedRange(NSRange(location: (refill as NSString).length, length: 0))
				self.askPanel?.makeFirstResponder(self.askField)
			}
			// Stop and start new, but the request had finished, or was past where Stop is heard: what it
			// did stays on screen, and the new conversation starts under it.
			if startNew || zoneNew {
				self.askNextAfresh = true
				self.askReset()
			}
			self.askRender()
			if ranAway { self.askHide() }
		}
		askRender()
	}

	// Finding an answer: the window grows to show what is being done, with Stop.
	func askProgress(_ said: String) {
		guard askRunning != nil else { return }
		askExpanded = true
		askRender()
		askSaid.stringValue = said
	}

	@objc func askStop(_ sender: Any?) {
		askRunning?.stop()
		askSaid.stringValue = "Stopping…"
		askStopButton.isEnabled = false
	}

	// New conversation: the exchange goes, and so does the session's context (`reset`). The only
	// place, with quit, that clears it. While a request runs the button is Stop and start new: the
	// request is stopped, and the new conversation starts once it has (#261, slice E).
	@objc func askNew(_ sender: Any?) {
		if askRunning != nil {
			askNewAfterStop = true
			return askStop(nil)
		}
		askTurns.removeAll()
		askExpanded = false
		askNextAfresh = false
		askField.string = ""
		askReset()
		askPanel?.makeFirstResponder(askField)
	}

	// The session's context goes (`reset`). askCall() returns at once, so nothing is sent until
	// ask.py says the reset is done: a request typed straight after would reach the server first.
	func askReset() {
		askResetting = true
		askCall(["reset"]) { [weak self] _ in
			guard let self else { return }
			self.askResetting = false
			let next = self.askAfterReset
			self.askAfterReset = nil
			self.askRender()
			next?()
		}
		askRender()
	}

	// The zone the window answers in: the one kept in the app's defaults, if it is still a zone (#317).
	func askZone() -> String {
		let zones = askZoneNames()
		if zones.count == 1 { return zones[0] }
		let saved = defaults.string(forKey: kAskZone) ?? ""
		return zones.contains(saved) ? saved : ""
	}

	// The selector set to a zone and kept in the app's defaults, never in the workspace: nothing else.
	func askSetZone(_ zone: String) {
		defaults.set(zone, forKey: kAskZone)
		askZoneShow()
	}

	// The selector's items: the zones, and while none is chosen a first item that says so. Hidden with one zone.
	func askZoneShow() {
		guard let picker = askZonePicker else { return }
		let zones = askZoneNames()
		let zone = askZone()
		let items = (zone.isEmpty ? ["Zone"] : []) + zones
		if picker.itemTitles != items {           // rebuilt only when the zones change, never under an open menu
			picker.removeAllItems()
			picker.addItems(withTitles: items)
		}
		picker.selectItem(withTitle: zone.isEmpty ? "Zone" : zone)
		picker.isHidden = zones.count <= 1
	}

	// One click on the selector: another zone starts a new conversation, under the divider a wall reset
	// draws, since the sessions were told the other zone's material (#317).
	@objc func askPickZone(_ sender: NSPopUpButton) {
		let zone = sender.titleOfSelectedItem ?? ""
		guard askZoneNames().contains(zone), zone != askZone() else { return askZoneShow() }
		let had = !askZone().isEmpty
		askSetZone(zone)
		if had && askRunning != nil {
			// A request on its way in the old zone: it is stopped, and the new conversation starts once it
			// has, as Stop and start new does, the exchange kept above the divider.
			askZoneAfterStop = true
			askStop(nil)
		} else if had && !askTurns.isEmpty {
			askNextAfresh = true
			askReset()
		}
		askPanel?.makeFirstResponder(askField)
	}

	// A zone's button under "Which zone?": the selector takes that zone, starting a new conversation when it
	// was set to another, and the question goes again, in that zone, once any new conversation has started.
	@objc func askChooseZone(_ sender: NSButton) {
		guard let turn = askTurns.last, askRunning == nil, !askResetting else { return }
		let zone = sender.identifier?.rawValue ?? sender.title
		guard askZoneNames().contains(zone), !turn.retry.isEmpty else { return }
		let moved = !askZone().isEmpty && zone != askZone()
		askSetZone(zone)
		askTurns[askTurns.count - 1].zones = []
		let retry = turn.retry
		if moved {
			askNextAfresh = true
			askAfterReset = { [weak self] in self?.askSend(retry, picked: true) }
			askReset()
		} else {
			askSend(retry, picked: true)
		}
	}

	// A button under a reply that asks which party, or offers Undo for what it made (#345): the button's index in
	// the last turn's `choices`. A `request` goes again as a new request; an `act` is run as the page's button would
	// run it, with its toast, and the choices go, so it is clicked once.
	@objc func askChoose(_ sender: NSButton) {
		guard let turn = askTurns.last, askRunning == nil, !askResetting, sender.tag >= 0, sender.tag < turn.choices.count else { return }
		let choice = turn.choices[sender.tag]
		askTurns[askTurns.count - 1].choices = []
		if let request = choice["act"] as? [String: Any] {
			act(request)
			askRender()
		} else if let change = choice["layout"] as? [String: Any] {
			askLayout(change)
			askRender()
		} else if let request = choice["request"] as? String, !request.isEmpty {
			askSend(request)
		}
	}

	// The buttons of the last turn's "Which zone?", each in its zone's colour; none once a request is on its way.
	// A change of layout the box offered (#604): the app's own layout dialog opens, with the plan (0.95.0, P2: the page is not asked).
	// Nothing is run here. A change that names no project, or neither way, opens nothing, as the page's said.
	func askLayout(_ change: [String: Any]) {
		let zone = change["zone"] as? String ?? "", project = change["project"] as? String ?? ""
		let heading = change["heading"] as? Bool == true, join = change["join"] as? Bool == true
		askLayouts.append(change)
		guard !zone.isEmpty && !project.isEmpty && (heading || join) else { return toast("That change needs a project.", alsoNotify: false) }
		if !driving { showWindow() }
		dialogCenter.open(.layout, zone: zone, project: project, thread: "", layout: heading ? "split" : "join")
	}

	func askChoicesShow() {
		guard let row = askChoices else { return }
		row.arrangedSubviews.forEach { $0.removeFromSuperview() }
		let offered = askRunning == nil ? askTurns.last?.zones ?? [] : []
		let chosen = askRunning == nil ? askTurns.last?.choices ?? [] : []
		for z in offered {
			guard let name = z["zone"] as? String else { continue }
			let b = NSButton(title: name, target: self, action: #selector(askChooseZone(_:)))
			b.identifier = NSUserInterfaceItemIdentifier(name)
			b.bezelStyle = .rounded
			b.attributedTitle = NSAttributedString(string: name, attributes: [
				.foregroundColor: askZoneColour(z["color"] as? String ?? ""),
				.font: NSFont.boldSystemFont(ofSize: askText())])
			row.addArrangedSubview(b)
		}
		for (i, c) in chosen.enumerated() {
			guard let label = c["label"] as? String, !label.isEmpty else { continue }
			let b = NSButton(title: label, target: self, action: #selector(askChoose(_:)))
			b.tag = i
			b.bezelStyle = .rounded
			b.font = .boldSystemFont(ofSize: askText())
			row.addArrangedSubview(b)
		}
		row.addArrangedSubview(NSView())
		row.isHidden = offered.isEmpty && chosen.isEmpty
	}

	// A cited record, opened as the app opens it anywhere else: a thread's note as its row
	// opens it, through run() and the default Settings picks; any other record in the app
	// macOS opens it in. Only what workspaceFile() lets through.
	func askOpenSource(_ source: [String: Any]) {
		guard let rel = source["path"] as? String, !rel.isEmpty, !rel.hasPrefix("/") else { return }
		guard let file = workspaceFile(workspace.appendingPathComponent(rel), said: "That record is not in this workspace any more.") else { return }
		if var place = source["place"] as? [String: Any] {
			place["u"] = file.absoluteString
			let offered = acts(place)
			if let a = offered.first(where: { $0["d"] as? Bool == true }) ?? offered.first {
				run(a)
				return
			}
		}
		run(["k": "note", "u": file.absoluteString])
	}
}
