// What the app keeps in its own defaults: where the menu shows, the login item and the settings the page sets.
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import AppKit
import Carbon.HIToolbox
import IOKit.pwr_mgt
import ServiceManagement
import SwiftUI
import UniformTypeIdentifiers
import UserNotifications
import WebKit

enum PanelEdge: String { case left, right, top }

func savedEdge() -> PanelEdge? { defaults.string(forKey: kStyle).flatMap(PanelEdge.init) }

func savedMenu() -> [String: Any]? {
	defaults.data(forKey: kMenu).flatMap { try? JSONSerialization.jsonObject(with: $0) as? [String: Any] }
}

// Whether this launch is macOS opening the app at login (Settings › Open at
// login), read from the event that opened it.
func launchedAtLogin() -> Bool {
	guard let event = NSAppleEventManager.shared().currentAppleEvent, event.eventID == AEEventID(kAEOpenApplication) else { return false }
	return event.paramDescriptor(forKeyword: AEKeyword(keyAEPropData))?.enumCodeValue == OSType(keyAELaunchedAsLogInItem)
}

extension StatusApp {
	func setting(_ request: [String: Any]) {
		if request.keys.contains(where: { $0.hasPrefix("dock") }) { dockBadge.set(request) }
		if let style = request["style"] as? String {
			defaults.set(PanelEdge(rawValue: style)?.rawValue ?? "icon", forKey: kStyle)
			if defaults.bool(forKey: kMenuBar) && menuState != nil {
				present()
				toast(whereItIs())
			}
		}
		if let on = request["menubar"] as? Bool {
			defaults.set(on, forKey: kMenuBar)
			if on && menuState != nil {
				present()
				toast(whereItIs())
			} else {
				takeAway()
				toast(on ? "Reading the workspace for the menu." : "The menu is off. The window stays.")
				if on { refresh() }
			}
		}
		if let on = request["login"] as? Bool, driving {
			defaults.set(on, forKey: "driveLogin")        // --drive: the scratch app never puts itself among this Mac's login items
			toast(on ? "Garrick opens when you log in." : "Garrick no longer opens at login.")
		} else if let on = request["login"] as? Bool {
			if #available(macOS 13, *) {
				let service = SMAppService.mainApp
				do {
					if on { try service.register() } else { try service.unregister() }
					if service.status == .requiresApproval {
						toast("Allow Garrick in System Settings, under Login Items.")
						SMAppService.openSystemSettingsLoginItems()
					} else {
						toast(on ? "Garrick opens when you log in." : "Garrick no longer opens at login.")
					}
				} catch {
					toast("macOS did not change the login item: \(error.localizedDescription)")
				}
			}
		}
		// A hotkey field has the keys, so a key this app holds reaches it: ⌘G too.
		if let on = request["recording"] as? Bool, on != recording {
			recording = on
			applyHotKeys()
		}
		if let key = request["hotkey"] { setKey(kHotkey, "hotkey", key as? [String: Any]) }
		if let key = request["askhotkey"] { setKey(kAskHotkey, "askhotkey", key as? [String: Any]) }
		if let choice = request["askclose"] as? String { setAskClose(choice) }
		if let mode = request["dictation"] as? String { setDictation(Dictation(rawValue: mode) ?? .off) }
		if let key = request["dictationkey"] { setDictationKey(key as? [String: Any]) }
		if request["finder"] as? String == "settings" {
			if driving { nativeSettings.model.opened.append("finder-extensions") } else { openExtensionSettings() }      // --drive opens no pane of this Mac's System Settings
		}
	}
}
