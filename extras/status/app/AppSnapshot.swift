// The rows the menu and the panel would draw, as text: one line for each row, in order. Only --drive reads it
// (tools/app_snapshot.py), in a scratch build; nothing here is drawn, written or run.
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
	// What the app would draw from the page's menu: the menu bar's menu as fill() builds it, and the panel as fillPanel()
	// fills its model. Each line holds what a person sees (a label, a dot, the actions a row offers with the default
	// starred, a count) and nothing a run changes: no path, no time, no generation. A row's fold state and the panel's
	// size are the person's own choices and are not rows, so they are left out. Read only: it opens no menu and runs no action.
	func snapshotRows() -> [String] {
		snapshotMenu() + snapshotPanel()
	}

	// Your work as the app draws it (AppWork.swift), as text, for tools/app_snapshot.py --work to hold against the page's own card.
	func snapshotWork() -> [String] {
		(nativeTodo?.nativeWork.work.lines() ?? ["work: none"]) + (nativeTodo?.nativeWork.threads.lines() ?? []) + (nativeTodo?.nativeWork.needs.lines() ?? [])
	}

	func snapshotActions(_ labels: [(String, Bool)]) -> String {
		labels.map { $0.0 + ($0.1 ? "*" : "") }.joined(separator: ", ")
	}

	func snapshotDot(_ live: String?) -> String {
		live.map { " | dot=" + ($0 == "working" ? "blue" : "green") } ?? ""
	}

	func snapshotMenu() -> [String] {
		guard menuState != nil else { return ["menu: none"] }
		let menu = NSMenu()
		fill(menu)
		var out = ["menu:"]
		snapshotWalk(menu, "  ", &out)
		return out
	}

	func snapshotWalk(_ menu: NSMenu, _ pad: String, _ out: inout [String]) {
		for item in menu.items {
			if item.isSeparatorItem {
				out.append(pad + "---")
			} else if let field = item.view as? MenuField {
				out.append(pad + "field: " + (field.field.placeholderString ?? ""))
			} else if let row = item.view as? RowView {
				out.append(pad + "row: " + row.title + snapshotDot(row.live))
				if let sub = item.submenu { snapshotWalk(sub, pad + "  ", &out) }
			} else if let bar = item.view as? ActionBar {
				out.append(pad + "actions: " + snapshotActions(bar.acts.map { ($0["l"] as? String ?? "", $0["d"] as? Bool == true) }))
			} else if #available(macOS 14, *), item.isSectionHeader {
				out.append(pad + "header: " + item.title)
			} else {
				let text = item.attributedTitle?.string ?? item.title
				out.append(pad + "item: " + text + (item.isEnabled ? "" : " (off)") + (item.state == .on ? " (on)" : ""))
				if let sub = item.submenu { snapshotWalk(sub, pad + "  ", &out) }
			}
		}
	}

	func snapshotPanel() -> [String] {
		guard menuState != nil else { return ["panel: none"] }
		let model = PanelModel()
		fillPanel(model)
		var out = ["panel:"]
		out.append("  mark: " + (model.trouble ? "Garrick: " + troubleSaid.lowercased() : "Garrick"))
		out.append("  title: Garrick")
		out.append("  field: Find a project or thread")
		if !model.old.isEmpty { out.append("  old: " + model.old) }
		func line(_ label: String, _ row: PanelInbox) {
			out.append("  " + label + ": " + row.title + (row.places.isEmpty ? "" : " | " + row.places)
			           + (row.run == nil ? " (status)" + (row.why.isEmpty ? "" : " | " + row.why) : " (button)"))
		}
		if let inbox = model.inbox { line("inbox", inbox) }
		if let questions = model.questions { line("context", questions) }
		func rows(_ list: [PanelRow], _ pad: String) {
			for r in list {
				out.append(pad + "row: " + r.name + snapshotDot(r.live))
				if !r.acts.isEmpty { out.append(pad + "  actions: " + snapshotActions(r.acts.map { ($0.label, $0.isDefault) })) }
				rows(r.threads, pad + "  ")
			}
		}
		for zone in model.zones {
			out.append("  zone: " + zone.name.uppercased())
			if zone.rows.isEmpty { out.append("    none: No live projects") }
			rows(zone.rows, "    ")
		}
		out.append("  searches: " + model.everywhere.map { $0.name }.joined(separator: ", "))
		out.append("  awake: " + model.awakeLabel + (model.awakeHeld ? " (held)" : ""))
		out.append("  footer: Open Garrick, Settings, Quit Garrick")
		return out
	}
}
