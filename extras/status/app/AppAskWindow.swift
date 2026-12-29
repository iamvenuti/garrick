// The Ask window: its making, its showing and hiding, and its size.
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import AppKit
import Carbon.HIToolbox
import IOKit.pwr_mgt
import ServiceManagement
import SwiftUI
import UniformTypeIdentifiers
import UserNotifications
import WebKit

// Where a window that wants `frame` goes on a screen that shows `visible` (#894): moved up until its foot is on it, then, where it is still too tall, cut to the
// room there is. The field is at the foot, so the foot is the edge that always stays in view. Its sides are brought in the same way. Screens to the left of or
// under the first one have negative origins: nothing here takes 0 for an edge.
func askPlaced(_ frame: NSRect, in visible: NSRect) -> NSRect {
	guard visible.width > 0, visible.height > 0 else { return frame }
	let size = NSSize(width: min(frame.width, visible.width), height: min(frame.height, visible.height))
	return NSRect(x: max(visible.minX, min(frame.minX, visible.maxX - size.width)), y: max(visible.minY, min(frame.maxY - size.height, visible.maxY - size.height)),
	              width: size.width, height: size.height)
}

// The room of the screen that holds the most of `frame`; nil where none holds any of it.
func askRoom(_ frame: NSRect, on screens: [(frame: NSRect, visible: NSRect)]) -> NSRect? {
	func shared(_ s: NSRect) -> CGFloat { let i = s.intersection(frame); return i.isNull ? 0 : i.width * i.height }
	return screens.max { shared($0.frame) < shared($1.frame) }.flatMap { shared($0.frame) > 0 ? $0.visible : nil }
}

// Where the window at `stands` goes when it takes `size`: its top edge stays, then it comes into the room of the screen it stands on (askPlaced). That screen is
// chosen before it grows: grown, it may lie mostly over a screen underneath, and it would jump there. `wanted` is the frame before it was brought in.
func askFitted(_ stands: NSRect, to size: NSSize, on screens: [(frame: NSRect, visible: NSRect)], main: NSRect?) -> (wanted: NSRect, placed: NSRect) {
	let wanted = NSRect(x: stands.minX, y: stands.maxY - size.height, width: size.width, height: size.height)
	return (wanted, (askRoom(stands, on: screens) ?? main).map { askPlaced(wanted, in: $0) } ?? wanted)
}

extension StatusApp {
	var askScreens: [(frame: NSRect, visible: NSRect)] { NSScreen.screens.map { ($0.frame, $0.visibleFrame) } }

	// One window, made once and kept: the hotkey brings this one forward, with the cursor in its
	// field, and never makes a second. Compact, it is the field and the last reply; it grows for
	// an answer, a question back or a wall reset, and shows the whole exchange (#261).
	@objc func showAsk(_ sender: Any? = nil) {
		guard askReady() else { return }
		if askPanel == nil {
			let width = max(CGFloat(defaults.double(forKey: kAskWidth)), askWidthLeast)
			let p = AskPanel(contentRect: NSRect(x: 0, y: 0, width: defaults.object(forKey: kAskWidth) == nil ? askWidthDefault : width, height: 132),
			                 styleMask: [.titled, .closable, .resizable, .fullSizeContentView, .nonactivatingPanel],
			                 backing: .buffered, defer: false)
			p.textSize = { [weak self] step in self?.askTextStep(step) }
			p.escape = { [weak self] in self?.askEscape() }
			p.titleVisibility = .hidden
			p.titlebarAppearsTransparent = true
			p.isMovableByWindowBackground = true
			p.level = .floating
			p.hidesOnDeactivate = false
			p.isReleasedWhenClosed = false
			p.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary]

			askLog = NSTextView(frame: NSRect(x: 0, y: 0, width: 580, height: 320))
			askLog.isEditable = false
			askLog.isSelectable = true
			askLog.drawsBackground = false
			askLog.textContainerInset = NSSize(width: 0, height: 4)
			askLog.isVerticallyResizable = true
			askLog.maxSize = NSSize(width: CGFloat.greatestFiniteMagnitude, height: CGFloat.greatestFiniteMagnitude)
			askLog.autoresizingMask = [.width]
			askLog.textContainer?.widthTracksTextView = true
			askLog.delegate = self          // a cited record's link opens it (askOpenSource)
			askLogBox = NSScrollView()
			askLogBox.documentView = askLog
			askLogBox.hasVerticalScroller = true
			askLogBox.drawsBackground = false
			askLogBox.borderType = .noBorder

			askField = AskInput(frame: NSRect(x: 0, y: 0, width: 580, height: 28))
			askField.placeholder = askHint
			askField.font = .systemFont(ofSize: askText() + askFieldExtra)
			askField.isRichText = false
			askField.allowsUndo = true
			askField.drawsBackground = false
			askField.focusRingType = .none
			askField.textContainerInset = NSSize(width: 0, height: 2)
			askField.isVerticallyResizable = true
			askField.maxSize = NSSize(width: CGFloat.greatestFiniteMagnitude, height: CGFloat.greatestFiniteMagnitude)
			askField.autoresizingMask = [.width]
			askField.textContainer?.widthTracksTextView = true
			askField.submit = { [weak self] in self?.askSubmit(nil) }
			askField.hide = { [weak self] in self?.askEscape() }
			askField.changed = { [weak self] in self?.askFit() }
			let input = NSScrollView()
			input.documentView = askField
			input.drawsBackground = false
			input.borderType = .noBorder
			input.hasVerticalScroller = false
			askInputHeight = input.heightAnchor.constraint(equalToConstant: 28)
			// The zone the window answers in, beside the field (#317): hidden with one zone or none.
			askZonePicker = NSPopUpButton(frame: .zero, pullsDown: false)
			askZonePicker.controlSize = .small
			askZonePicker.target = self
			askZonePicker.action = #selector(askPickZone(_:))
			askZonePicker.setContentHuggingPriority(.required, for: .horizontal)
			let entry = NSStackView(views: [input, askZonePicker])
			entry.orientation = .horizontal
			entry.alignment = .top
			entry.spacing = 8
			askChoices = NSStackView()
			askChoices.orientation = .horizontal
			askChoices.spacing = 8

			askSpinner = NSProgressIndicator()
			askSpinner.style = .spinning
			askSpinner.controlSize = .small
			askSaid = NSTextField(labelWithString: "")
			askSaid.textColor = .secondaryLabelColor
			askSaid.font = .systemFont(ofSize: askText())
			askStopButton = NSButton(title: "Stop", target: self, action: #selector(askStop(_:)))
			askStopButton.controlSize = .small
			askStopButton.bezelStyle = .rounded
			askWorking = NSStackView(views: [askSpinner, askSaid, NSView(), askStopButton])
			askWorking.orientation = .horizontal
			askWorking.spacing = 8

			askReply = NSTextField(wrappingLabelWithString: "")
			askReply.textColor = .secondaryLabelColor
			askReply.font = .systemFont(ofSize: askText())
			askReply.isSelectable = true

			askPermitText = NSTextField(wrappingLabelWithString: "")
			askPermitText.textColor = .systemOrange
			askPermitText.font = .systemFont(ofSize: askText())
			askPermitText.isSelectable = true
			let open = NSButton(title: "Open System Settings", target: self, action: #selector(openPanePressed(_:)))
			open.controlSize = .small
			open.bezelStyle = .rounded
			open.identifier = NSUserInterfaceItemIdentifier("ask-pane")
			open.setContentCompressionResistancePriority(.required, for: .horizontal)
			askPermitRow = NSStackView(views: [askPermitText, open])
			askPermitRow.orientation = .horizontal
			askPermitRow.alignment = .centerY
			askPermitRow.spacing = 8
			askPermitRow.isHidden = true

			askNewButton = NSButton(title: "New conversation", target: self, action: #selector(askNew(_:)))
			askNewButton.controlSize = .small
			askNewButton.bezelStyle = .rounded
			askFoot = NSStackView(views: [NSView(), askNewButton])
			askFoot.orientation = .horizontal

			askApproval = NSHostingView(rootView: ApprovalView(m: approvalModel))
			askApproval.isHidden = !approvalModel.shown
			let stack = NSStackView(views: [askApproval, askLogBox, entry, askChoices, askWorking, askReply, askPermitRow, askFoot])
			stack.orientation = .vertical
			stack.alignment = .leading
			// The exchange takes whatever height the window has (#309); everything else keeps its own.
			stack.distribution = .fill
			askLogBox.setContentHuggingPriority(.init(1), for: .vertical)
			askLogBox.setContentCompressionResistancePriority(.init(1), for: .vertical)
			for v in [askApproval, askWorking, askReply, askPermitRow, askFoot, askChoices] as [NSView] {
				v.setContentHuggingPriority(.defaultHigh, for: .vertical)
				v.setContentCompressionResistancePriority(.required, for: .vertical)
			}
			stack.spacing = 10
			stack.edgeInsets = NSEdgeInsets(top: 30, left: 20, bottom: 16, right: 20)
			stack.translatesAutoresizingMaskIntoConstraints = false
			let content = NSView()
			content.addSubview(stack)
			p.contentView = content
			// Below a drag's priority, so the window can be dragged to any width, and kept for the next fit.
			askWidthHeld = content.widthAnchor.constraint(equalToConstant: p.contentRect(forFrameRect: p.frame).width)
			askWidthHeld.priority = .init(400)
			askLogLeast = askLogBox.heightAnchor.constraint(greaterThanOrEqualToConstant: askLogLine())
			// A size dragged to is kept, here and in the app's defaults, across hiding and quitting (#309).
			NotificationCenter.default.addObserver(forName: NSWindow.didEndLiveResizeNotification, object: p, queue: .main) { [weak self] _ in
				self?.askResized()
			}
			NSLayoutConstraint.activate([
				stack.leadingAnchor.constraint(equalTo: content.leadingAnchor),
				stack.trailingAnchor.constraint(equalTo: content.trailingAnchor),
				stack.topAnchor.constraint(equalTo: content.topAnchor),
				stack.bottomAnchor.constraint(equalTo: content.bottomAnchor),
				askWidthHeld,
				askLogLeast,
				askInputHeight,
			])
			for v in [askApproval, askLogBox, entry, askChoices, askWorking, askReply, askPermitRow, askFoot] as [NSView] {
				v.widthAnchor.constraint(equalTo: stack.widthAnchor, constant: -40).isActive = true
			}
			askPanel = p
			askRender()
		}
		guard let p = askPanel else { return }
		let opening = !(p.isVisible && p.isKeyWindow)   // pressed again on an open box, it starts nothing a second time
		if !p.isVisible, let screen = NSScreen.main?.visibleFrame {
			p.setFrameOrigin(NSPoint(x: screen.midX - p.frame.width / 2, y: screen.maxY - screen.height / 4 - p.frame.height))
			askFit()                    // a tall saved height, or a smaller screen than last time: the whole window is on it (#894)
		}
		approvalsStart()                // what a session waits for shows above the exchange (#1018)
		if driving { return }           // --drive: the window is made and placed, never shown, and no session is started
		p.makeKeyAndOrderFront(nil)
		p.makeFirstResponder(askField)
		if opening { askOpenedAt = Date() }
		askWatchClicks()
		askWarm()                       // the session starts while the request is typed
		if opening { startDictation() }
	}

	// Closing the box (#411). Hiding keeps the exchange and a request that is running, however it is
	// triggered; the two monitors go with it, and are put in once, never twice.
	func askHide() {
		askPanel?.orderOut(nil)
		askWatchClicks()
	}

	func askEscape() {
		if savedAskClose().escape { askHide() }
	}

	func askWatchClicks() {
		if let m = askClickGlobal { NSEvent.removeMonitor(m) }
		if let m = askClickLocal { NSEvent.removeMonitor(m) }
		askClickGlobal = nil
		askClickLocal = nil
		guard savedAskClose().click, askPanel?.isVisible == true else { return }
		let down: NSEvent.EventTypeMask = [.leftMouseDown, .rightMouseDown, .otherMouseDown]
		// Other apps, the desktop and the menu bar. A mouse monitor needs no Accessibility permission.
		askClickGlobal = NSEvent.addGlobalMonitorForEvents(matching: down) { [weak self] _ in
			DispatchQueue.main.async { self?.askClickOutside(nil) }
		}
		// Garrick's other windows; a click in the box itself passes through untouched.
		askClickLocal = NSEvent.addLocalMonitorForEvents(matching: down) { [weak self] event in
			self?.askClickOutside(event)
			return event
		}
	}

	func askClickOutside(_ event: NSEvent?) {
		guard let p = askPanel else { return }
		guard p.isVisible else { return askWatchClicks() }   // closed some other way: no monitor stays
		if let w = event?.window, w === p { return }
		let at = NSEvent.mouseLocation
		if p.frame.insetBy(dx: -4, dy: -4).contains(at) { return }   // its edges and title bar are inside; a drag to resize or move starts there
		// Dictation: the box ignores clicks while it waits for dictation after opening, and a click on the
		// dictation tool's own window (macOS Dictation's indicator, or a tool with Dictation in its name).
		if savedDictation() != .off && Date().timeIntervalSince(askOpenedAt) < 3 { return }
		if savedDictation() != .off, let owner = askWindowOwner(at)?.lowercased(), owner.contains("dictation") { return }
		askHide()
	}

	// The app that owns the topmost window at a point on screen, from the window list.
	func askWindowOwner(_ at: NSPoint) -> String? {
		guard let list = CGWindowListCopyWindowInfo([.optionOnScreenOnly], kCGNullWindowID) as? [[String: Any]],
		      let top = NSScreen.screens.first?.frame.maxY else { return nil }
		let point = CGPoint(x: at.x, y: top - at.y)
		for w in list {
			guard let b = w[kCGWindowBounds as String] as? [String: CGFloat],
			      CGRect(x: b["X"] ?? 0, y: b["Y"] ?? 0, width: b["Width"] ?? 0, height: b["Height"] ?? 0).contains(point) else { continue }
			return w[kCGWindowOwnerName as String] as? String
		}
		return nil
	}

	// A choice from Settings: kept, and the monitors follow it at once.
	func setAskClose(_ choice: String) {
		guard ["escape", "click", "both"].contains(choice) else { return }
		defaults.set(choice, forKey: kAskClose)
		askWatchClicks()
		toast(choice == "escape" ? "The Ask box closes with Escape." : choice == "click" ? "The Ask box closes with a click outside it." : "The Ask box closes with Escape or a click outside it.")
	}

	// Preparing: the session may be starting. Said only when it takes a moment, so a warm
	// session never makes the window flicker; a request sent meanwhile waits for it once.
	func askWarm() {
		askPreparing = true
		askCall(["warm"]) { [weak self] _ in
			self?.askPreparing = false
			self?.askRender()
		}
		DispatchQueue.main.asyncAfter(deadline: .now() + 0.4) { [weak self] in self?.askRender() }
	}

	// The field grows with what is typed, up to five lines; the window keeps its top edge where it is.
	// Compact, the window is as tall as what it shows, and only its width can be dragged. Grown for an
	// answer, it takes the height it was last dragged to, or the exchange at askLogDefault the first
	// time, and never less than the field and one line of the exchange need (#309).
	func askFit() {
		guard let p = askPanel, let content = p.contentView, let lm = askField.layoutManager, let tc = askField.textContainer else { return }
		lm.ensureLayout(for: tc)
		let line = lm.defaultLineHeight(for: askField.font ?? .systemFont(ofSize: askText() + askFieldExtra))
		let used = max(lm.usedRect(for: tc).height, line)
		askInputHeight.constant = ceil(min(used, line * 5) + askField.textContainerInset.height * 2)
		askLogLeast.constant = askLogLine()
		content.layoutSubtreeIfNeeded()
		let fit = content.fittingSize
		guard fit.height > 0 else { return }
		var size = NSSize(width: askWidthHeld.constant, height: fit.height)
		if askExpanded {
			let saved = CGFloat(defaults.double(forKey: kAskHeight))
			size.height = max(fit.height, saved > 0 ? saved : fit.height - askLogLeast.constant + askLogDefault)
			p.contentMaxSize = NSSize(width: CGFloat.greatestFiniteMagnitude, height: CGFloat.greatestFiniteMagnitude)
		} else {
			p.contentMaxSize = NSSize(width: CGFloat.greatestFiniteMagnitude, height: fit.height)
		}
		// The window keeps its top edge, then comes into the room its screen has (askFitted). A cut takes from the exchange, which scrolls, and is not kept: the
		// next fit starts from the height a person dragged to.
		let wanted = p.frameRect(forContentRect: NSRect(origin: .zero, size: size)).size
		let (at, placed) = askFitted(p.frame, to: wanted, on: askScreens, main: NSScreen.main?.visibleFrame)
		askCutTo = placed.height < at.height ? p.contentRect(forFrameRect: placed).height : nil
		p.contentMinSize = NSSize(width: askWidthLeast, height: min(fit.height, askCutTo ?? fit.height))
		guard placed != p.frame else { return }
		p.setFrame(placed, display: true)
	}

	// A drag that ended (#309): its width is kept for every later fit, and, grown for an answer, its
	// height too, both in the app's own defaults, so hiding the window or quitting the app keeps them.
	func askResized() {
		guard let content = askPanel?.contentView else { return }
		let size = content.frame.size
		askWidthHeld.constant = size.width
		defaults.set(Double(size.width), forKey: kAskWidth)
		if askExpanded && askCutTo != size.height { defaults.set(Double(size.height), forKey: kAskHeight) }          // a cut height is the screen's, not the person's
		askFit()                          // compact, its height follows the new width
	}

	// The exchange's least height: one line at the text size, with the text view's insets.
	func askLogLine() -> CGFloat {
		ceil(NSLayoutManager().defaultLineHeight(for: .systemFont(ofSize: askText()))) + 8
	}

	// ⌘+, ⌘− and ⌘0 (#309): the exchange, the reply, what is being done and the field together,
	// one step of askTextSizes up or down, or back to askTextDefault; kept in the app's defaults.
	func askTextStep(_ step: Int) {
		let now = askText()
		let at = askTextSizes.firstIndex(of: now) ?? askTextSizes.firstIndex(of: askTextDefault) ?? 0
		let next = step == 0 ? askTextDefault : askTextSizes[min(max(at + step, 0), askTextSizes.count - 1)]
		if next == now && step != 0 { return NSSound.beep() }
		defaults.set(Double(next), forKey: kAskTextSize)
		askField.font = .systemFont(ofSize: next + askFieldExtra)
		askReply.font = .systemFont(ofSize: next)
		askSaid.font = .systemFont(ofSize: next)
		askField.needsDisplay = true      // its placeholder, drawn in its font
		askRender()                       // every turn shown again at the new size, and the window fitted to it
	}
}
