// Links the page and the Ask window hold to files of this workspace.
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
	// A file or folder of this workspace that is still there, as a cited record or a link on
	// the page names it, or nil with `said` as the toast: checked on the paths with every link
	// resolved, and with no symlink anywhere below the workspace's folder, the last part or one
	// on the way. The one check for both (#318).
	func workspaceFile(_ named: URL, said: String) -> URL? {
		let named = named.standardizedFileURL
		let file = named.resolvingSymlinksInPath()
		let root = workspace.standardizedFileURL.resolvingSymlinksInPath().path
		let base = [workspace.standardizedFileURL.path, root].first { named.path.hasPrefix($0 + "/") }
		var through = base == nil
		if let base {                         // every part below the workspace's folder, lstat'ed, never followed
			var at = base
			for part in named.path.dropFirst(base.count + 1).split(separator: "/") {
				at += "/" + part
				if (try? FileManager.default.attributesOfItem(atPath: at)[.type] as? FileAttributeType) == .typeSymbolicLink { through = true }
			}
		}
		guard named.isFileURL, !through, file.path.hasPrefix(root + "/"), FileManager.default.fileExists(atPath: file.path) else {
			toast(said)
			return nil
		}
		return file
	}

	// What opening a file could run, install or follow rather than show (#318): an app, a bundle
	// or any other package that is not a document (.rtfd, a .pages package), an alias, a link to
	// the web or elsewhere (.webloc, .inetloc, .fileloc), anything executable or a script, an
	// installer, a disk image, a configuration profile, a shortcut, an Automator workflow, a
	// Terminal setting, and a web page, which a browser would run. Shown in Finder instead, so
	// what the page links can never start a program.
	func runsSomething(_ file: URL) -> Bool {
		// by name too, for a file whose type this Mac does not know as its kind, such as a flat .workflow
		let names: Set<String> = ["app", "command", "tool", "terminal", "webloc", "inetloc", "fileloc", "workflow", "action", "pkg", "mpkg",
		                          "dmg", "iso", "sparseimage", "sparsebundle", "mobileconfig", "shortcut", "html", "htm", "xhtml", "webarchive"]
		if names.contains(file.pathExtension.lowercased()) { return true }
		guard let v = try? file.resourceValues(forKeys: [.contentTypeKey, .isApplicationKey, .isAliasFileKey, .isPackageKey]) else { return true }
		if v.isApplication == true || v.isAliasFile == true { return true }
		let type = v.contentType
		let runs: [UTType] = [.application, .executable, .script, .aliasFile, .internetLocation, .diskImage, .html, .webArchive]
		let named = ["com.apple.terminal.settings", "com.apple.installer-package-archive", "com.apple.installer-meta-package",
		             "com.apple.mobileconfig", "com.apple.shortcut", "com.apple.automator-workflow", "public.xhtml", "public.iso-image"]
		if let type, runs.contains(where: { type.conforms(to: $0) })
			|| named.contains(where: { id in type.identifier == id || UTType(id).map { type.conforms(to: $0) } == true }) { return true }
		if v.isPackage == true { return !(type.map { $0.conforms(to: .content) || $0.conforms(to: .compositeContent) } ?? false) }
		return false
	}

	// A checked file opened as macOS opens it, or, where that could run something, shown in Finder.
	@discardableResult
	func openChecked(_ file: URL) -> Bool {
		if runsSomething(file) {
			NSWorkspace.shared.activateFileViewerSelecting([file])
			toast("\(file.lastPathComponent) could run something, so it is shown in Finder rather than opened.", alsoNotify: false)
			return true
		}
		return NSWorkspace.shared.open(file)
	}

	// A job's log, from its panel's Open log (#273), opens in the app this Mac
	// uses for plain text, TextEdit failing that, not in Console, which .log
	// goes to by default and which shows its own system log first. Only a .log
	// in the jobs folder; any other file opens as before.
	func openJobLog(_ url: URL) -> Bool {
		guard url.isFileURL, url.pathExtension == "log",
		      url.resolvingSymlinksInPath().deletingLastPathComponent().path == jobsDir.resolvingSymlinksInPath().path,
		      let app = NSWorkspace.shared.urlForApplication(toOpen: UTType.plainText)
		          ?? NSWorkspace.shared.urlForApplication(withBundleIdentifier: "com.apple.TextEdit") else { return false }
		NSWorkspace.shared.open([url], withApplicationAt: app, configuration: NSWorkspace.OpenConfiguration())
		return true
	}

	// Every link the page follows, whichever way it arrives (#318): the page's own click handler
	// over the bridge, decidePolicyFor or window.open. A job's log first, the one file outside the
	// workspace the page links; then a file of the workspace, as openLink() opens it; then the
	// web, http and https only. Anything else opens nothing.
	func follow(_ url: URL, place: String? = nil) {
		if openJobLog(url) { return }
		if url.isFileURL { return openLink(url, place: place) }
		if ["http", "https"].contains(url.scheme?.lowercased() ?? "") { NSWorkspace.shared.open(url) }
	}

	// A link on the page to a file or a folder (#318), from decidePolicyFor or, for a project's
	// hub or a thread's note, from the page with its place: the folder of that project or thread.
	// Only what workspaceFile() lets through opens. A note with its place opens as the row of its
	// project or thread does, through the default Settings picks (openAsRow); anything else in
	// the app macOS opens it in, a folder in Finder.
	func openLink(_ url: URL, place: String? = nil) {
		guard let file = workspaceFile(url, said: "That link leads outside this workspace, so nothing was opened.") else { return }
		let named = url.standardizedFileURL
		if let place, !place.isEmpty, URL(fileURLWithPath: place).standardizedFileURL.path == named.deletingLastPathComponent().path {
			openAsRow(["folder": named.deletingLastPathComponent().path, "name": named.deletingLastPathComponent().lastPathComponent,
			           "note": file.path])
			return
		}
		openChecked(file)
	}

	// Show both (#323), on a Needs attention row for a published file drift.py found changed: the copy
	// here and the shared copy, each in a Finder window of its own, as Reveal in Finder shows a thread.
	// Finder only selects them; no file's content is read and an online-only copy is not downloaded.
	func revealBoth(_ row: [String: Any]) {
		guard let (here, shared) = driftCopies(row) else { return }
		for copy in [here, shared] {
			NSWorkspace.shared.selectFile(copy.path, inFileViewerRootedAtPath: copy.deletingLastPathComponent().path)
		}
		toast("Showed both copies of \(here.lastPathComponent) in Finder: the one here and the shared one.", alsoNotify: false)
	}

	// The two copies of one row of a project's published.md, only as System/generated/drift.json
	// names them for that row: the page sends which row, never a path. The copy here goes through
	// workspaceFile(), as any link on the page does, and must sit in that project's folder. The
	// shared copy lives through the zone's .shared/ link by design, so it is the one path let through
	// a symlink: only under Zones/<zone>/.shared/, with no step back up, and still there (#323).
	func driftCopies(_ row: [String: Any]) -> (URL, URL)? {
		let said = "Garrick could not find both copies of that file. Rebuild the page after drift.py runs again."
		let keys = ["zone", "project", "thread", "file"]
		guard let data = try? Data(contentsOf: generated.appendingPathComponent("drift.json")),
		      let files = (try? JSONSerialization.jsonObject(with: data) as? [String: Any])?["files"] as? [[String: Any]],
		      let f = files.first(where: { f in f["state"] as? String == "drifted"
		          && keys.allSatisfy { (f[$0] as? String ?? "") == (row[$0] as? String ?? "") } }),
		      let zone = f["zone"] as? String, let project = f["project"] as? String,
		      let here = f["here"] as? String, let shared = f["shared"] as? String else {
			toast(said)
			return nil
		}
		let plain = { (s: String) in !s.isEmpty && !s.hasPrefix("/") && !s.split(separator: "/").contains { $0 == ".." || $0 == "." } }
		let root = workspace.standardizedFileURL.path
		let home = root + "/Zones/" + zone + "/" + project + "/"
		let share = root + "/Zones/" + zone + "/.shared/"
		let theirs = workspace.appendingPathComponent(shared).standardizedFileURL
		guard plain(zone), plain(project), !zone.contains("/"), !project.contains("/"), plain(here), plain(shared),
		      workspace.appendingPathComponent(here).standardizedFileURL.path.hasPrefix(home),
		      theirs.path.hasPrefix(share), FileManager.default.fileExists(atPath: theirs.path) else {
			toast(said)
			return nil
		}
		guard let mine = workspaceFile(workspace.appendingPathComponent(here), said: said) else { return nil }
		return (mine, theirs)
	}
}
