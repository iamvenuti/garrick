// What the app finds by itself on this Mac, for the helper's `sessions` and `launchers` documents (0.90.0, L1): which apps can open a thread,
// and which assistant sessions are open in cmux. Both are read here and handed to the helper as inputs, so an app installed or removed,
// or a session opened or closed, reaches the lists with no page build and no note changed. Nothing here writes a file or starts an app.
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import AppKit
import Foundation

// The apps a thread can open in, as status.py's LAUNCHERS: key, bundle id, the names its .app may carry, and the URL scheme a new session needs.
let launcherTable: [(key: String, label: String, bundle: String, names: [String], scheme: String?)] = [
	("finder", "Finder", "com.apple.finder", [], nil),
	("cmux", "cmux", "com.cmuxterm.app", ["cmux"], nil),
	("codex", "Codex", "com.openai.codex", ["Codex", "ChatGPT"], "codex"),
	("claude", "Claude", "com.anthropic.claudefordesktop", ["Claude"], "claude"),
]

struct OpenFound {
	var installed: [String] = []
	var why: [String: String] = [:]
}

// status.launcher_state(), as the app reads it: an app is known by its bundle id (one with no readable Info.plist is taken at its name); one
// that opens a new session needs its URL scheme registered.
func scanLaunchers(folders: [String]) -> OpenFound {
	var out = OpenFound()
	for l in launcherTable {
		if l.key == "finder" { out.installed.append(l.key); continue }
		var plist: [String: Any]?
		var found = false
		search: for name in l.names {
			for f in folders {
				let app = URL(fileURLWithPath: f).appendingPathComponent(name + ".app")
				var isDir: ObjCBool = false
				guard FileManager.default.fileExists(atPath: app.path, isDirectory: &isDir), isDir.boolValue else { continue }
				let data = try? Data(contentsOf: app.appendingPathComponent("Contents/Info.plist"))
				let info = data.flatMap { try? PropertyListSerialization.propertyList(from: $0, options: [], format: nil) as? [String: Any] }
				if let id = info?["CFBundleIdentifier"] as? String, id != l.bundle { continue }
				plist = info
				found = true
				break search
			}
		}
		if !found { out.why[l.key] = "Not installed on this computer"; continue }
		if let scheme = l.scheme {
			let schemes = (plist?["CFBundleURLTypes"] as? [[String: Any]] ?? []).flatMap { $0["CFBundleURLSchemes"] as? [String] ?? [] }.map { $0.lowercased() }
			if !schemes.contains(scheme) { out.why[l.key] = "Installed, but this version cannot open a new session: update the \(l.label) app"; continue }
		}
		out.installed.append(l.key)
	}
	return out
}

// `desk.py status --json`: every live assistant tab, with its folder (relative to the workspace, "." for the workspace itself) and state. A tab
// with no folder or no state is left out; a folder outside the workspace is never kept. A tab with no prompt yet (`empty`) is idle, as the page
// reads it: a state that is not `working` is idle.
func parseDeskSessions(_ data: Data, workspace: URL) -> [String: String]? {
	guard let rows = (try? JSONSerialization.jsonObject(with: data)) as? [[String: Any]] else { return nil }
	var found: [String: String] = [:]
	let root = workspace.resolvingSymlinksInPath().path
	for r in rows {
		guard let rel = r["folder"] as? String, !rel.isEmpty, let state = r["state"] as? String else { continue }
		let folder = rel.hasPrefix("/") ? rel : (rel == "." ? root : root + "/" + rel)
		let real = URL(fileURLWithPath: folder).resolvingSymlinksInPath().path
		guard real == root || real.hasPrefix(root + "/") else { continue }
		found[real] = state == "working" ? "working" : found[real] == "working" ? "working" : "idle"
	}
	return found
}

extension StatusApp {
	var launcherFolders: [String] {
		helper.appFolders ?? ["/Applications", NSHomeDirectory() + "/Applications"]
	}

	// The apps that work, read again: a change goes to the helper as an input. Called at launch, each minute and when the app comes forward.
	func rescanLaunchers() {
		let found = scanLaunchers(folders: launcherFolders)
		guard found.installed != (defaults.stringArray(forKey: kInstalled) ?? []) || found.why != helper.launcherWhy else { return }
		defaults.set(found.installed, forKey: kInstalled)
		helper.launcherWhy = found.why
		helper.scanned = true
		liveSendInputs()
	}

	// The sessions open in cmux, from the desk's own list, in the background. Where there is no cmux extra the page's answer stays.
	func rescanSessions() {
		guard FileManager.default.fileExists(atPath: cmuxLibrary.path), FileManager.default.fileExists(atPath: deskScript.path), !helper.scanning else { return }
		helper.scanning = true
		let p = Process()
		p.executableURL = URL(fileURLWithPath: python)
		// --records: this read uses cmux's records on disk only: no socket call and no password. The page build's own read of cmux is v0.89.1's and is not changed here.
		p.arguments = [deskScript.path, "--workspace", workspace.path, "status", "--json", "--records"]
		let out = Pipe()
		p.standardOutput = out
		p.standardError = FileHandle.nullDevice
		var collected = Data()
		let lock = NSLock()
		out.fileHandleForReading.readabilityHandler = { h in
			let chunk = h.availableData
			lock.lock(); collected.append(chunk); lock.unlock()
		}
		p.terminationHandler = { [weak self] _ in
			out.fileHandleForReading.readabilityHandler = nil
			let rest = out.fileHandleForReading.readDataToEndOfFile()
			lock.lock(); collected.append(rest); let data = collected; lock.unlock()
			DispatchQueue.main.async {
				guard let self else { return }
				helper.scanning = false
				self.deskRead(data)
			}
		}
		do { try p.run() } catch { helper.scanning = false }
	}

	// What the desk printed, as the app takes it. A read that gave nothing usable (cmux gone, a setting refused, an older desk) gives the page's
	// own answer back; the last read is never kept for good.
	func deskRead(_ data: Data) {
		if let found = parseDeskSessions(data, workspace: workspace) { liveOpenSessions(found) } else if helper.open != nil { helper.open = nil; liveSendInputs() }
	}

	func liveOpenSessions(_ found: [String: String]) {
		guard found != helper.open || helper.open == nil else { return }
		helper.open = found
		liveSendInputs()
	}
}
