// Garrick's Finder extension (#346): right-click a project or a thread folder in the
// workspace's Zones/, or any folder inside one (#861), and Finder offers Garrick > Open <it> in
// cmux, Claude or Codex, for the first thread or project found going up from the folder. A file inside
// one shows the same menu (#1055), and the link then names the file too.
//
// It is sandboxed (the App Sandbox entitlement is the only one it has), so it opens
// nothing itself: a choice becomes a garrick://open link that only Garrick.app, the app
// that holds this build's token, answers. The app checks the folder and the opener again.
//
// It reads the names of folders and files, what kind of thing each is, and whether a hub note
// or a thread note exists, never a file's content. Which openers are on is told by files the app keeps in the folder named by
// GarrickFinderState in this extension's Info.plist: one empty file for each opener
// that is switched on in Settings and installed. The extension reads whether the file is
// there, so turning an opener off needs no rebuild. Checked on macOS 27 with a scratch build: the
// sandbox lets this extension stat a path outside its container, anywhere (/tmp, the home folder,
// Library/Application Support), so it sees that a file exists, but it denies reading one and listing a
// folder. So it asks only whether a file exists.
import Cocoa
import FinderSync

final class GarrickFinder: FIFinderSync {
	private let info = Bundle.main.infoDictionary ?? [:]
	private var workspace: String { info["GarrickWorkspace"] as? String ?? "" }
	private var token: String { info["GarrickLinkToken"] as? String ?? "" }
	private var state: String { info["GarrickFinderState"] as? String ?? "" }

	override init() {
		super.init()
		let zones = workspace + "/Zones"
		var watched = [URL(fileURLWithPath: zones, isDirectory: true)]
		if let real = GarrickLink.real(zones), real != zones { watched.append(URL(fileURLWithPath: real, isDirectory: true)) }
		FIFinderSyncController.default().directoryURLs = Set(watched)
	}

	private func chosen() -> [(folder: URL, files: [String])] {
		guard !workspace.isEmpty, !token.isEmpty, let chosen = FIFinderSyncController.default().selectedItemURLs() else { return [] }
		// Each folder and file resolved to its project or thread, each of those once; every one resolved, or none.
		return GarrickLink.selection(chosen.map { $0.path }, workspace: workspace)
	}

	override func menu(for menuKind: FIMenuKind) -> NSMenu? {
		guard menuKind == .contextualMenuForItems, !state.isEmpty else { return nil }
		return menu(targets: chosen().map { $0.folder }, on: GarrickLink.openers.filter { FileManager.default.fileExists(atPath: state + "/" + $0) })
	}

	// The menu for these projects and threads and these openers, or nil with none of either.
	func menu(targets: [URL], on: [String]) -> NSMenu? {
		guard !targets.isEmpty, !on.isEmpty else { return nil }
		let sub = NSMenu(title: "Garrick")
		for k in on {
			let item = NSMenuItem(title: GarrickLink.title(opener: k, targets: targets), action: #selector(open(_:)), keyEquivalent: "")
			item.target = self
			// Finder copies this menu into its own process and keeps an item's title, action and tag, not its
			// representedObject: the opener travels as its place in GarrickLink.openers, plus one, since 0 is no tag.
			item.tag = (GarrickLink.openers.firstIndex(of: k) ?? -1) + 1
			sub.addItem(item)
		}
		let top = NSMenuItem(title: "Garrick", action: nil, keyEquivalent: "")
		if let icon = Bundle.main.image(forResource: "AppIcon") {
			icon.size = NSSize(width: 16, height: 16)
			top.image = icon
		}
		top.submenu = sub
		let menu = NSMenu(title: "")
		menu.addItem(top)
		return menu
	}

	@objc func open(_ sender: NSMenuItem) {
		// Garrick.app is three folders up: <app>/Contents/PlugIns/<this>.appex. Only that app is sent the link.
		let app = Bundle.main.bundleURL.deletingLastPathComponent().deletingLastPathComponent().deletingLastPathComponent()
		let i = sender.tag - 1
		guard GarrickLink.openers.indices.contains(i), app.pathExtension == "app" else { return }
		let opener = GarrickLink.openers[i]
		for one in chosen() {
			guard let link = GarrickLink.url(app: opener, folder: one.folder.path, files: one.files, token: token) else { continue }
			NSWorkspace.shared.open([link], withApplicationAt: app, configuration: NSWorkspace.OpenConfiguration())
		}
	}
}
