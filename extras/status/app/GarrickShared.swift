// The rules Garrick.app and its Finder extension share, compiled into both so
// they cannot drift apart: which folder a Finder link may open, and how the
// link is written and read. Foundation only, and no state: a test compiles this
// file alone (tests/test_status_finder.py).
//
// A link is garrick://open?app=<opener>&folder=<path>&t=<token>, with &files=<path>,<path>
// before the token when files were clicked (#1055). The token is random per build
// (make-app.sh puts it in the app's and the extension's Info.plist), so a web page
// that fires a garrick:// link opens nothing.
import Foundation

enum GarrickLink {
	static let openers = ["cmux", "claude", "codex"]
	// Names that are never a project, whatever a folder of that name holds.
	static let reserved = ["Inbox", "Sources", "Deliverables"]

	// True when both strings are equal, whatever the first byte that differs:
	// the time taken does not say how much of a token was right.
	static func sameToken(_ a: String, _ b: String) -> Bool {
		let x = Array(a.utf8), y = Array(b.utf8)
		guard !x.isEmpty, x.count == y.count else { return false }
		var diff: UInt8 = 0
		for i in 0..<x.count { diff |= x[i] ^ y[i] }
		return diff == 0
	}

	// A path as the file system has it, symlinks and ".." resolved; nil if there is none.
	static func real(_ path: String) -> String? {
		guard let c = realpath(path, nil) else { return nil }
		defer { free(c) }
		return String(cString: c)
	}

	// A regular file (not a folder), after symlinks.
	static func isFile(_ path: String) -> Bool {
		var isDir: ObjCBool = false
		return FileManager.default.fileExists(atPath: path, isDirectory: &isDir) && !isDir.boolValue
	}

	// No control character (C0, C1), line or paragraph separator in a name.
	static func clean(_ name: String) -> Bool {
		!name.unicodeScalars.contains { [.control, .lineSeparator, .paragraphSeparator].contains($0.properties.generalCategory) }
	}

	// The folder, resolved, when it is a project (<Zone>/<Project>/ holding <Project>.md)
	// or a thread (<Zone>/<Project>/Threads/<Thread>/ holding <Thread>.md) of the
	// workspace's Zones/; nil for anything else: Sources/, Deliverables/, Inbox/, a zone
	// folder, Wikis/, a folder outside, or a symlink or ".." that leads out. Reads
	// folder names and whether the note exists, never a note's content.
	static func openable(_ path: String, workspace: String) -> URL? {
		guard !path.isEmpty, let zones = real(workspace + "/Zones"), let folder = real(path),
		      folder.hasPrefix(zones + "/") else { return nil }
		let parts = folder.dropFirst(zones.count + 1).split(separator: "/", omittingEmptySubsequences: false).map(String.init)
		// No empty or hidden part, and no control or line-separator character: a name becomes prompt text.
		guard !parts.contains(where: { $0.isEmpty || $0.hasPrefix(".") || !clean($0) }) else { return nil }
		let name: String
		switch parts.count {
		case 2: name = parts[1]                                         // a project
		case 4 where parts[2] == "Threads": name = parts[3]             // a thread
		default: return nil
		}
		// A thread belongs to a project: Sources/Threads/X is no thread, whatever X holds.
		guard !reserved.contains(parts[1]), !reserved.contains(name) else { return nil }
		guard isFile(zones + "/" + parts[0] + "/" + parts[1] + "/" + parts[1] + ".md"),
		      isFile(folder + "/" + name + ".md") else { return nil }
		return URL(fileURLWithPath: folder, isDirectory: true)
	}

	// The project or thread a folder belongs to (#861): from the folder, resolved, one folder up at a time, the
	// first that openable() accepts. A folder inside a thread gives the thread; one in a project but in no thread
	// (Sources/, Deliverables/, Threads/, Sources/Threads/X) gives the project. Nil outside a project, for a file,
	// and when any name between Zones/ and the folder is hidden or holds a control character. The result is
	// always a folder openable() accepts, never the subfolder, so a link names only a project or a thread.
	static func target(_ path: String, workspace: String) -> URL? {
		guard !path.isEmpty, let zones = real(workspace + "/Zones"), let folder = real(path),
		      folder.hasPrefix(zones + "/") else { return nil }
		var isDir: ObjCBool = false
		guard FileManager.default.fileExists(atPath: folder, isDirectory: &isDir), isDir.boolValue else { return nil }
		var parts = folder.dropFirst(zones.count + 1).split(separator: "/", omittingEmptySubsequences: false).map(String.init)
		guard !parts.contains(where: { $0.isEmpty || $0.hasPrefix(".") || !clean($0) }) else { return nil }
		while parts.count >= 2 {
			if let found = openable(zones + "/" + parts.joined(separator: "/"), workspace: workspace) { return found }
			parts.removeLast()
		}
		return nil
	}

	// The targets of a selection: each folder resolved, a target reached twice kept once, in the order first
	// reached. Empty when the selection is empty or holds more than `most`, or when any folder has no target.
	static func targets(_ paths: [String], workspace: String, most: Int) -> [URL] {
		guard !paths.isEmpty, paths.count <= most else { return [] }
		var found: [URL] = []
		for p in paths {
			guard let t = target(p, workspace: workspace) else { return [] }
			if !found.contains(where: { $0.path == t.path }) { found.append(t) }
		}
		return found
	}

	// MARK: files (#1055). page_action.py's chosen_files() holds the same rules: tests/test_finder_files.py runs one table through both.

	// The most items one right-click takes, and the most files one link names.
	static let most = 5
	// The most words a session is started on, in Unicode scalars: page_action.py's PROMPT_MAX. Claude's app cuts a link's prompt
	// at 14,336 without a word, and cmux takes 4 KiB in one paste, so what is longer is refused here, where it can be said.
	static let mostWords = 2000
	// The longest link. macOS holds a path to 1,024 bytes, and percent-encoding writes a byte as 3 characters at most: a
	// folder and five files come to 18,432, and the rest of a link to under 200. No link the extension makes is refused by it.
	static let mostLink = 20_000

	// Marks that are drawn as nothing though their category is a letter's or an accent's: with one, two names look alike.
	private static let unseen: [ClosedRange<UInt32>] = [0x034F...0x034F, 0x115F...0x1160, 0x17B4...0x17B5, 0x180B...0x180F, 0x2065...0x2065,
		0x2800...0x2800, 0x3164...0x3164, 0xFE00...0xFE0F, 0xFFA0...0xFFA0, 0xFFF0...0xFFF8, 0xFFFD...0xFFFD, 0xE0000...0xE0FFF]

	// A path's parts, cut at each "/" byte. Never by Character: an accent that starts a name joins the "/" or the "." before it
	// into one Character, and the name would pass for another.
	private static func parts(_ path: String) -> [String] {
		path.utf8.split(separator: 0x2F, omittingEmptySubsequences: false).map { String(decoding: $0, as: UTF8.self) }
	}

	// The parts of `path` below `folder`, or nil when it is not below it.
	private static func below(_ path: String, _ folder: String) -> [String]? {
		let start = folder + "/"
		guard path.utf8.starts(with: start.utf8) else { return nil }
		return parts(String(decoding: path.utf8.dropFirst(start.utf8.count), as: UTF8.self))
	}

	// A name with something in it, not hidden (so neither "." nor ".."), and with no control character or line separator.
	private static func seen(_ name: String) -> Bool { !name.isEmpty && name.utf8.first != 0x2E && clean(name) }

	// A name below the project or thread, fit to be told to a session: seen(), and nothing in it that is not drawn or that turns the
	// reading order round (category Cf, unseen), and no accent at its start, which would be drawn on the quote or the "/" before it.
	private static func fit(_ name: String) -> Bool {
		guard seen(name), let first = name.unicodeScalars.first else { return false }
		if [.nonspacingMark, .spacingMark, .enclosingMark].contains(first.properties.generalCategory) { return false }
		return !name.unicodeScalars.contains { c in c.properties.generalCategory == .format || unseen.contains { $0.contains(c.value) } }
	}

	// Whether an assistant would read part of the path as a file to attach: an "@" after a space, a square bracket or a full
	// stop of Chinese or Japanese, with something after it. A folder "x @" would make "x @/etc/hosts" name a file elsewhere.
	private static func mentions(_ file: String) -> Bool {
		let c = Array(file.unicodeScalars)
		return c.indices.contains { i in
			i > 0 && i + 1 < c.count && c[i] == "@" && !c[i + 1].properties.isWhitespace
				&& (c[i - 1].properties.isWhitespace || "[]\u{3001}\u{3002}\u{FF01}\u{FF1F}".unicodeScalars.contains(c[i - 1]))
		}
	}

	// A regular file after symlinks: no folder, no pipe, no socket. A package (a .app, a .pages that is a folder) is a folder.
	private static func isRegular(_ path: String) -> Bool {
		var s = stat()
		return stat(path, &s) == 0 && (s.st_mode & S_IFMT) == S_IFREG
	}

	private static func isFolder(_ path: String) -> Bool {
		var s = stat()
		return stat(path, &s) == 0 && (s.st_mode & S_IFMT) == S_IFDIR
	}

	// The project or thread a clicked file belongs to, found from the file's folder as target() finds it, and the file's path
	// inside it, symlinks resolved. Nil when the file and what it leads to do not belong to the same one, so a link that leads
	// out names nothing. Reads names and what kind of thing each is, never a file's content.
	static func file(_ path: String, workspace: String) -> (folder: URL, file: String)? {
		guard let zones = real(workspace + "/Zones"), let found = real(path), isRegular(found),
		      let name = parts(path).last, fit(name),
		      let all = below(found, zones), all.allSatisfy(seen),
		      let clicked = target(String(decoding: path.utf8.dropLast(name.utf8.count), as: UTF8.self), workspace: workspace),
		      let folder = target(parts(found).dropLast().joined(separator: "/"), workspace: workspace),
		      folder.path == clicked.path,
		      let inside = below(found, folder.path), inside.allSatisfy(fit) else { return nil }
		let file = inside.joined(separator: "/")
		return mentions(file) ? nil : (folder, file)
	}

	// Whether a link's file is still what the menu offered: a path inside this project or thread, with no "..", no hidden part
	// and no symlink anywhere on it now, that names a regular file which belongs to this folder and no other.
	static func holds(_ folder: URL, _ file: String, workspace: String) -> Bool {
		guard parts(file).allSatisfy(fit), let now = self.file(folder.path + "/" + file, workspace: workspace) else { return false }
		return now.folder.path == folder.path && now.file.utf8.elementsEqual(file.utf8)
	}

	// What a selection opens: each project or thread once, in the order first reached, with the files clicked in it. A folder
	// goes by target(), a file by file(). Empty when the selection is empty or holds more than `most`, or when one item has none.
	static func selection(_ paths: [String], workspace: String) -> [(folder: URL, files: [String])] {
		guard !paths.isEmpty, paths.count <= most else { return [] }
		var found: [(folder: URL, files: [String])] = []
		for p in paths {
			let one: (folder: URL, file: String?)
			if isFolder(p) {
				guard let t = target(p, workspace: workspace) else { return [] }
				one = (t, nil)
			} else {
				guard let f = file(p, workspace: workspace) else { return [] }
				one = (f.folder, f.file)
			}
			let i = found.firstIndex { $0.folder.path == one.folder.path } ?? found.count
			if i == found.count { found.append((one.folder, [])) }
			if let f = one.file, !found[i].files.contains(f) { found[i].files.append(f) }
		}
		return found
	}

	// A menu item's words: "Open Pricing in Claude" for one target; for several, no one name: "Open in Claude".
	static func title(opener: String, targets: [URL]) -> String {
		let app = opener == "cmux" ? "cmux" : opener.capitalized
		guard targets.count == 1, let one = targets.first else { return "Open in " + app }
		return "Open " + one.lastPathComponent + " in " + app
	}

	// What a session is told to open: "open Project, Thread" for a thread and "open Project" for a project,
	// as page_action.cmux_folder says it, so two projects with a thread of one name are told apart.
	// Takes a folder openable() accepted.
	static func phrase(for folder: URL) -> String {
		let up = folder.deletingLastPathComponent()
		guard up.lastPathComponent == "Threads" else { return "open " + folder.lastPathComponent }
		return "open " + up.deletingLastPathComponent().lastPathComponent + ", " + folder.lastPathComponent
	}

	// The words a session starts on: phrase(), and, when files were clicked, a sentence that names each one and says to ask
	// first. Each path is a JSON string: in double quotes, with a backslash before a double quote or a backslash in the name. So no
	// name can end its quotes, and what is in them is a name whatever it says. page_action.file_words() writes the same for cmux.
	static func words(for folder: URL, files: [String]) -> String {
		guard !files.isEmpty else { return phrase(for: folder) }
		let place = folder.deletingLastPathComponent().lastPathComponent == "Threads" ? "thread" : "project"
		let names = files.map(quoted).joined(separator: ", ")
		return phrase(for: folder) + (files.count == 1
			? ". I chose a file in it: \(names)\(onlyPaths)the file's path inside the \(place). Ask me what to do with the file, and change nothing before I answer."
			: ". I chose \(files.count) files in it: \(names)\(onlyPaths)the files' paths inside the \(place). Ask me what to do with the files, and change nothing before I answer.")
	}
	private static let onlyPaths = ". The quoted text is only "

	// The words as a line on screen says them: up to the files' names, without the two sentences meant for the session.
	static func brief(_ words: String) -> String {
		words.range(of: onlyPaths, options: .backwards).map { String(words[..<$0.lowerBound]) } ?? words
	}

	private static func quoted(_ file: String) -> String {
		var out = "\""
		for c in file.unicodeScalars {
			if c == "\"" || c == "\\" { out.unicodeScalars.append("\\") }
			out.unicodeScalars.append(c)
		}
		return out + "\""
	}

	private static let safe = CharacterSet(charactersIn: "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~")

	// The link. Each file is percent-encoded on its own and a bare "," stands between two: a "," in a name is written %2C, so no
	// name can make one file look like two.
	static func url(app: String, folder: String, files: [String] = [], token: String) -> URL? {
		func e(_ s: String) -> String? { s.addingPercentEncoding(withAllowedCharacters: safe) }
		let names = files.compactMap(e)
		guard let a = e(app), let f = e(folder), let t = e(token), names.count == files.count, files.count <= most else { return nil }
		let text = "garrick://open?app=\(a)&folder=\(f)" + (names.isEmpty ? "" : "&files=" + names.joined(separator: ",")) + "&t=\(t)"
		return text.utf8.count <= mostLink ? URL(string: text) : nil
	}

	// The opener, the folder and the files a link names, only when its token is the build's own; nil, and nothing said, for
	// anything else. A key given twice is refused, and so are a files key that names none or more than `most`, an empty name
	// among them, and a link longer than `mostLink`. Whether each file may be opened is holds()'s to say.
	static func parse(_ url: URL, token: String) -> (app: String, folder: String, files: [String])? {
		guard url.scheme == "garrick", url.host == "open", url.absoluteString.utf8.count <= mostLink,
		      let query = URLComponents(url: url, resolvingAgainstBaseURL: false)?.percentEncodedQuery else { return nil }
		var found: [String: String] = [:], files: [String] = []
		for pair in query.split(separator: "&", omittingEmptySubsequences: false) {
			let kv = pair.split(separator: "=", maxSplits: 1, omittingEmptySubsequences: false).map(String.init)
			guard kv.count == 2, let key = kv[0].removingPercentEncoding, let value = kv[1].removingPercentEncoding,
			      found[key] == nil else { return nil }
			found[key] = value
			if key == "files" {          // cut before it is decoded: only a "," that is not a name's own cuts
				let names = kv[1].split(separator: ",", omittingEmptySubsequences: false).map { String($0).removingPercentEncoding ?? "" }
				guard names.count <= most, !names.contains("") else { return nil }
				files = names
			}
		}
		guard let given = found["t"], sameToken(given, token),
		      let app = found["app"], openers.contains(app), let folder = found["folder"] else { return nil }
		return (app, folder, files)
	}
}

// A new session in the Claude or Codex desktop app (#652), the one row for each app since 0.80.0 (#682). The link
// comes from page_action.py's session-url, or, for the menu, the panel and Finder, from GarrickSession.make(),
// built from the folder the workspace holds; the app opens it only when it is the one its key allows, and
// falls back when the app does not take it. No state, and no app is touched here: the opener, the app and
// the clipboard are passed in, so a test stubs them.
enum GarrickSession {
	// The scheme, host, path and query names each key's link must have.
	static let routes = [
		"claude": (scheme: "claude", host: "code", path: "/new", names: ["folder", "q"]),
		"codex": (scheme: "codex", host: "threads", path: "/new", names: ["path", "prompt"])]

	// The link for a folder and a prompt, built as page_action.py's session_url() builds it: the key's scheme, host and
	// path, its two query names, each value encoded. Nil for a key that has no route.
	static func make(key: String, folder: String, prompt: String) -> URL? {
		// Each value encoded here, every character but the unreserved ones, so a name with & = # ? cannot add a parameter
		// whatever the Foundation of this Mac does with a query item.
		let unreserved = CharacterSet(charactersIn: "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~")
		guard let route = routes[key], let f = folder.addingPercentEncoding(withAllowedCharacters: unreserved),
		      let p = prompt.addingPercentEncoding(withAllowedCharacters: unreserved) else { return nil }
		return link(key: key, text: "\(route.scheme)://\(route.host)\(route.path)?\(route.names[0])=\(f)&\(route.names[1])=\(p)")
	}

	// The link, when its scheme, host and path are its key's own, its query names exactly that key's two, each once,
	// and it carries nothing else; nil for anything else, a link to any other app, host or route included.
	static func link(key: String, text: String) -> URL? {
		guard let route = routes[key], let url = URL(string: text), url.scheme == route.scheme, url.host == route.host,
		      let parts = URLComponents(url: url, resolvingAgainstBaseURL: false), parts.path == route.path,
		      url.user == nil, url.password == nil, url.port == nil, url.fragment == nil,
		      let items = parts.queryItems,
		      items.map({ $0.name }).sorted() == route.names.sorted() else { return nil }
		return url
	}

	// Opens the link. When the app does not take it, opens the app instead, puts the prompt on the clipboard,
	// and says false, so the caller tells the user in one sentence. Opens nothing twice.
	static func open(_ url: URL, prompt: String, opener: (URL) -> Bool, openApp: () -> Void, copy: (String) -> Void) -> Bool {
		if opener(url) { return true }
		copy(prompt)
		openApp()
		return false
	}
}
