// The read helper, from the app's side (#650): the app starts extras/status/live.py as a child, talks to it over its standard
// input and output, applies the documents it sends by the protocol's order rule, and keeps the last ones. The menu and the panel
// read the `menu` document; until one has arrived (no helper, an old one, a protocol that does not match) the page's own
// message is their source, as it was. An action never goes through the helper, and the app never sends it a write.
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import AppKit
import Carbon.HIToolbox
import CryptoKit
import IOKit.pwr_mgt
import ServiceManagement
import SwiftUI
import UniformTypeIdentifiers
import UserNotifications
import WebKit

// The helper lives beside status.py, as the page's other scripts do; the cmux extra's library beside the status folder.
let liveScript = builder.deletingLastPathComponent().appendingPathComponent("live.py")

let cmuxLibrary = builder.deletingLastPathComponent().deletingLastPathComponent().appendingPathComponent("cmux/cmuxlib.py")

let liveProtocol = 1

// The longest line the app reads from the helper: a longer one is dropped, never held.
let liveMaxLine = 16 * 1024 * 1024

// A helper that ends is started again at most once a minute, three times; then the app waits for Refresh or the next launch.
// Opening the menu may start it sooner, never twice within liveNudgeGap seconds, and it counts as one of the three.
let liveRetryGap: TimeInterval = 60
let liveTodoGrace: TimeInterval = 4      // the app's Todo tab goes after this long with no helper running

let liveRetryTries = 3

let liveNudgeGap: TimeInterval = 10

// The tries come back only after a helper has stayed up this long (five minutes), not when it has sent a document.
let liveStableFor: TimeInterval = 5 * 60

// A change in a zone's outbox folder asks for the outbox duty once the burst has settled (0.97.0, P7a): the app builds no page.
let liveOutboxDelay: TimeInterval = 2

// What the app keeps in its own defaults for the helper's documents and for the three choices the menu used to read from the
// page's storage: the zone the graph shows, the default way to open, and which launchers are on. The apps that work on this Mac
// are kept too, as the page last said them.
let kLiveDocs = "liveDocuments." + liveScope, kLiveDigests = "liveDigests." + liveScope, kPlace = "menuPlace." + liveScope
let kLiveBuilt = "liveBuilt." + liveScope       // when the helper last read the documents kept (P7d): the head's time on a cold start
let kWay = "menuDefault." + liveScope, kWays = "menuLaunchers." + liveScope, kInstalled = "menuInstalled." + liveScope

// Each is kept for this workspace alone: the app's defaults belong to the app, and one app may have served another workspace.
let liveScope = SHA256.hash(data: Data(workspace.path.utf8)).prefix(6).map { String(format: "%02x", $0) }.joined()

// Every document the app applied is kept whole between launches (0.97.0, P7d, decision 8), so a cold start draws the last state, and the head says it
// may be old until the helper sends its own. A digest of each is kept too, so that a change made while the app was closed is a change when the
// helper first speaks. A document larger than liveKeptMost is not kept whole (its digest is).
// The documents the app draws, and those of them a helper of the last release does not know. A helper refuses the whole `draws` list for
// one name it does not know (bad-input) and then builds only its defaults: no tab row. So a refusal sends the list again without the newer
// names, once a start, and the window is drawn without what they carry (0.97.0, P7f: this app with the last release's helper).
let liveDraws = ["menu", "todo", "jobs", "check", "work", "launchers", "context", "settings", "status", "tabs", "waiting", "explore", "outbox"]
let liveDrawsNewer: Set<String> = ["outbox"]            // 0.97.0, P7a

let liveKept = ["menu", "todo", "jobs", "check", "work", "launchers", "context", "settings", "status", "tabs", "waiting", "explore", "outbox"]
let liveKeptMost = 4 * 1024 * 1024

// Where they are kept (L4 of the 0.97.0 review): one file per document, in a folder of this workspace's own under the app's Application Support,
// named by the app's bundle identifier, only the person's to read (0700, each file 0600). Not the app's defaults: there every document was
// written again, whole, each time any one was applied, into one value. HOME is read as the app was started with it.
let liveKeptFolder = URL(fileURLWithPath: ProcessInfo.processInfo.environment["HOME"] ?? NSHomeDirectory(), isDirectory: true)
	.appendingPathComponent("Library/Application Support", isDirectory: true)
	.appendingPathComponent(Bundle.main.bundleIdentifier ?? "local.garrick.status", isDirectory: true)
	.appendingPathComponent("kept", isDirectory: true).appendingPathComponent(liveScope, isDirectory: true)
let liveKeepQueue = DispatchQueue(label: "garrick.live.keep")          // the writes, one after another, never on the main queue

// One document written: whole, to a file of its own, by a rename over the last (.atomic), or nothing kept for it. A body larger than
// liveKeptMost, one that cannot be written, or nil removes the file: a part is never kept.
func liveKeepWrite(_ name: String, _ body: [String: Any]?) {
	let file = liveKeptFolder.appendingPathComponent(name + ".json")
	let fm = FileManager.default
	guard let body, let data = try? JSONSerialization.data(withJSONObject: body), data.count <= liveKeptMost else {
		try? fm.removeItem(at: file)
		return
	}
	do {
		try fm.createDirectory(at: liveKeptFolder, withIntermediateDirectories: true, attributes: [.posixPermissions: 0o700])
		try data.write(to: file, options: [.atomic])
		try fm.setAttributes([.posixPermissions: 0o600], ofItemAtPath: file.path)
	} catch {
		try? fm.removeItem(at: file)
	}
}

// One document kept, on the keep queue (A3 of the 0.98.0 plan): its digest leaves the defaults, its file is written, then its digest goes back. A quit
// at any moment leaves a digest that matches its file, or none: never the digest of a body whose file was not written yet.
func liveKeepDigested(_ name: String, _ body: [String: Any], _ digest: String) {
	liveDigestKept(name, nil)
	liveKeepWrite(name, body)
	liveKeepBetween?()
	liveDigestKept(name, digest)
}

// One name's digest in the defaults, set or taken out; the others stay as they are. Only the keep queue calls it.
func liveDigestKept(_ name: String, _ digest: String?) {
	var all = defaults.dictionary(forKey: kLiveDigests) as? [String: String] ?? [:]
	all[name] = digest
	defaults.set(all, forKey: kLiveDigests)
}

var liveKeepBetween: (() -> Void)?        // --drive: run on the keep queue between a document's file and its digest, for the case of a quit there (A3)

// What a launch reads: each document's file, whole or not at all.
func liveKeptRead(_ name: String) -> [String: Any]? {
	guard let data = try? Data(contentsOf: liveKeptFolder.appendingPathComponent(name + ".json")) else { return nil }
	return (try? JSONSerialization.jsonObject(with: data)) as? [String: Any]
}

// The pane a window shows when it has no document at all (P7d): what it says, and why.
let liveCannotRead = "Garrick cannot read this workspace."
let liveLogMost = 64 * 1024              // the helper's standard error the app keeps in memory for Show the log: the last 64 KB, never a file

// The one place the name of the helper's feature shows: the menu and the panel say the rows may be old.
let liveOld = "Live view has stopped, so these rows may be old."

// The helper gets an environment built from this list and nothing else, never a copy of the app's: the three variables that
// are for the helper's own tests (GARRICK_LIVE_NOW, GARRICK_LIVE_WATCH, GARRICK_LIVE_SLOW_WRITE) cannot reach it from a session.
let liveEnvironmentNames = ["HOME", "PATH", "TMPDIR", "USER", "LOGNAME", "LANG", "LC_ALL", "LC_CTYPE"]

func liveEnvironment(_ from: [String: String] = ProcessInfo.processInfo.environment) -> [String: String] {
	var out = ["PYTHONDONTWRITEBYTECODE": "1", "PYTHONUNBUFFERED": "1"]
	for name in liveEnvironmentNames { if let value = from[name] { out[name] = value } }
	return out
}

// The protocol's rule: a document is applied only if its identity is the current one and its generation is higher than the one
// held for its name (live.accepts is the reference).
func liveAccepts(identity: String?, held: [String: Int], name: String, docIdentity: String?, generation: Int?) -> Bool {
	guard let identity, let docIdentity, let generation, identity == docIdentity else { return false }
	return generation > (held[name] ?? 0)
}

// A folder as os.path.realpath says it, which is how the helper matches a session to a row. Foundation's own
// resolvingSymlinksInPath would drop the /private of /private/var and /private/tmp, and a folder there would match no row.
func liveRealPath(_ path: String) -> String {
	var buffer = [Int8](repeating: 0, count: Int(PATH_MAX))
	guard realpath(path, &buffer) != nil else { return path }
	return String(cString: buffer)
}

// A document's digest: its text with the keys in order, hashed. Two bodies are the same where their digests are.
func liveDigest(_ body: [String: Any]) -> String {
	let data = (try? JSONSerialization.data(withJSONObject: body, options: [.sortedKeys])) ?? Data()
	return SHA256.hash(data: data).map { String(format: "%02x", $0) }.joined()
}

// A file's link as the page makes it: file:// and the path, percent-encoded as Python's Path.as_uri does.
func liveFileLink(_ relative: String) -> String {
	// Normalised by hand, as os.path.abspath does: Foundation's own path would decompose an accented name, and the link would differ.
	var parts: [Substring] = []
	for part in (workspace.path + "/" + relative).split(separator: "/") {
		if part == "." { continue }
		if part == ".." { _ = parts.popLast(); continue }
		parts.append(part)
	}
	let path = "/" + parts.joined(separator: "/")
	let safe = CharacterSet(charactersIn: "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_.-~/")
	return "file://" + (path.addingPercentEncoding(withAllowedCharacters: safe) ?? path)
}

// The page's own menu data, from the helper's `menu` document: the mapping view_menu.to_menu_data makes, with the Process the
// Inbox row where the page has it (where any app can open a folder). The Context row's counts are the page's: the document has none.
func liveMenuData(_ doc: [String: Any], questions: Any?) -> [String: Any] {
	let launchers = doc["launchers"] as? [String: Any] ?? [:]
	let folders = launchers["folders"] as? Bool == true, drive = launchers["drive"] as? Bool == true
	func one(_ e: [String: Any]) -> [String: Any] {
		var out: [String: Any] = ["n": e["name"] as? String ?? "", "w": e["say"] as? String ?? "", "u": liveFileLink(e["note"] as? String ?? "")]
		if drive, let desk = e["desk"] as? [String] { out["dk"] = desk }
		if folders, let folder = e["folder"] as? String { out["f"] = folder }
		if let session = e["session"] as? String, !session.isEmpty { out["s"] = session }
		return out
	}
	var zones: [[String: Any]] = []
	for z in doc["zones"] as? [[String: Any]] ?? [] {
		let projects = (z["projects"] as? [[String: Any]] ?? []).map { p -> [String: Any] in
			var row = one(p)
			row["t"] = (p["threads"] as? [[String: Any]] ?? []).map(one)
			return row
		}
		zones.append(["z": z["zone"] as? String ?? "", "p": projects])
	}
	var out: [String: Any] = ["trouble": (doc["trouble"] as? [String: Any])?["on"] as? Bool == true, "zones": zones]
	if drive { out["dk"] = 1 }
	if folders, let intake = doc["intake"] as? [String: Any] {
		out["intake"] = ["n": "Process the Inbox", "w": "process the inbox", "f": workspace.path,
		                 "c": intake["count"] as? Int ?? 0, "b": intake["by"] as? [[Any]] ?? []] as [String: Any]
	}
	if let questions { out["questions"] = questions }
	return out
}

// The helper's `built`, its own local time with no zone ("2026-11-22T09:00:00"), as a date.
func liveTime(_ text: String?) -> Date? {
	guard let text else { return nil }
	let f = DateFormatter()
	f.locale = Locale(identifier: "en_US_POSIX")
	f.timeZone = TimeZone.current
	f.dateFormat = "yyyy-MM-dd'T'HH:mm:ss"
	return f.date(from: text)
}

final class LiveHelper {
	var process: Process?
	var input: FileHandle?
	var token = 0                         // which start a callback belongs to: a late one from an earlier start is dropped
	var pending = Data()                  // the last line, read in part
	var dropping = false                  // a line past liveMaxLine is being dropped up to its line feed
	var identity: String?                 // the current start's, from its hello
	var held: [String: Int] = [:]         // the generation applied for each document
	var docs: [String: [String: Any]] = [:]    // the last documents applied, and those kept from the last launch
	var digests: [String: String] = [:]        // the digest of the last body applied or kept, by name
	var keptDigests: [String: String] = [:]    // the digest of the body last written to its file this launch, by name (L4)
	var keptWrites = 0                         // --drive: the documents written to their files this launch (L4)
	var started = false                   // a helper was started at least once this launch
	var missing = false                   // there is no live.py to start
	var fatal: String?                    // the code of an error the helper ended with: no tries; the window says it cannot read the workspace
	var tries = 0                         // starts since a document was last applied
	var lastStart = Date.distantPast
	var waiting = false                   // the three tries are used: Refresh or the next launch
	var retry: DispatchWorkItem?
	var outboxRun: DispatchWorkItem?      // the outbox duty asked for after a change in a zone's outbox folder, once the burst has settled (P7a)
	var tidyNext = false                  // Refresh asked for the tidy-ups while no helper ran: the next start's duties carry them (P7a)
	var outboxAsked = 0                   // --drive: the outbox duties asked for because an outbox folder changed (P7a)
	var outboxNames: Set<String>?         // the request files of the last `outbox` document, by zone and name: only a new one asks for the duty (L6)
	var hourlyStarts = 0                  // --drive: the starts the hourly tick made after the tries ran out (M2)
	var lastInputs = ""                   // the last inputs sent, as text, so one that changes nothing is not sent again
	var olderDraws = false                // this start refused the draws for a name it does not know: it is an older helper (P7f)
	var applied: [String: Int] = [:]      // how many documents of each name were applied this launch
	var watched: [String: String] = [:]   // folders of waiting cmux sessions the app's minute watch named
	var open: [String: String]?           // every session open in cmux, as the desk lists them (nil: not read yet)
	var scanning = false                  // a read of the desk's list is running
	var scanned = false                   // the apps that work were read by the app itself
	var launcherWhy: [String: String] = [:]
	var appFolders: [String]?             // where the apps are looked for; set only by the cases
	var started0 = 0
	var dutiesAsked = 0                   // the requests to run the page build's duties that were sent this launch (0.93.1)
	var dutiesAnswered = 0                // the helper's answers to them
	var dutiesRan: [String] = []          // the duties the last answer says were run or held, by name
	var built: Date?                      // when the helper last read a document it sent: the head's "Updated … ago" (0.95.0, P2; "Built" until 0.97.0)
	var explores = false                  // the helper has sent the `explore` document: Explore follows it, not the page's load (P5)
	var fresh: Set<String> = []           // the documents the helper sent this launch; the others on show are kept from the last (P7d)
	var log = Data()                      // the helper's standard error, the last liveLogMost bytes, in memory only (P7d)
	var noPython = false                  // the Python the app runs the helper with is not there (P7d)

	var running: Bool { process?.isRunning == true }
	// A usable `menu` document: one the helper sent this launch or one kept, and no fatal error that sets every document aside.
	var usable: Bool { fatal == nil && docs["menu"] != nil }
	// The rows may be old: they come from a helper that is not running now.
	var old: Bool { usable && !running && started0 > 0 }
	// What the window shows may be old (P7d): documents are on show and the helper is not running, or has sent none of its own yet this launch.
	var stale: Bool { !docs.isEmpty && (!running || fresh.isEmpty) }
	// The window has nothing to draw and the helper is not going to send it now: the native pane says so (P7d).
	var cannotRead: Bool { docs.isEmpty && (missing || noPython || fatal != nil || (started0 > 0 && !running)) }
	// Why, in one sentence, for the pane.
	var reason: String {
		if missing { return "The helper, live.py, is not in this workspace's System/status folder." }
		if noPython { return "There is no Python 3 at \(python) to run the helper with." }
		if let fatal { return "The helper refused to start (\(fatal)). Update Garrick, then try again." }
		return "The helper stopped before it could read anything."
	}
}

let helper = LiveHelper()

extension StatusApp {
	// At launch: the documents kept last time, then the helper. Never in a plain --check; in --drive the cases start it.
	func startLive() {
		signal(SIGPIPE, SIG_IGN)       // a helper that went away closes its pipe: a write is then an error to read, never a signal
		// The documents kept from the last launch are drawn first, whatever the helper does next (P7d): the head says they may be old.
		// A driven app (the cases) reads only the kept menu, as before, unless a case starts it with --kept: each case seeds what it reads.
		// The first launch of this release reads once what the app's defaults held (0.97.0 before L4), writes each to its file, and deletes it
		// only after the files are written, on the keep queue (A3): a quit before then leaves the value, and the next launch moves it again.
		if let data = defaults.data(forKey: kLiveDocs) {
			let old = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any] ?? [:]
			liveKeepQueue.async {
				for name in liveKept { if liveKeptRead(name) == nil, let body = old[name] as? [String: Any] { liveKeepWrite(name, body) } }
				defaults.removeObject(forKey: kLiveDocs)
			}
			for name in liveKept where !driving || name == "menu" || CommandLine.arguments.contains("--kept") {
				if let body = old[name] as? [String: Any] { helper.docs[name] = body }
			}
		}
		for name in liveKept where helper.docs[name] == nil && (!driving || name == "menu" || CommandLine.arguments.contains("--kept")) {
			if let body = liveKeptRead(name) { helper.docs[name] = body }
		}
		helper.digests = defaults.dictionary(forKey: kLiveDigests) as? [String: String] ?? [:]
		if !helper.docs.isEmpty, let ms = defaults.object(forKey: kLiveBuilt) as? Double { helper.built = Date(timeIntervalSince1970: ms / 1000) }
		for name in liveKept where helper.docs[name] != nil { liveApplied(name, changed: false) }
		if let at = helper.built, !helper.docs.isEmpty { nativeTodo?.helperBuilt(at) }
		if !FileManager.default.fileExists(atPath: liveScript.path) {
			helper.missing = true
			return liveShowState()
		}
		NSWorkspace.shared.notificationCenter.addObserver(forName: NSWorkspace.didWakeNotification, object: nil, queue: .main) { [weak self] _ in
			self?.liveWake()
		}
		liveLaunch()
	}

	func liveLaunch() {
		guard helper.process == nil, helper.fatal == nil, !helper.missing else { return }
		helper.token += 1
		let mine = helper.token
		let p = Process()
		p.executableURL = URL(fileURLWithPath: python)
		p.arguments = ["-I", liveScript.path]
		p.currentDirectoryURL = workspace
		p.environment = liveEnvironment()
		let toHelper = Pipe(), fromHelper = Pipe()
		p.standardInput = toHelper
		p.standardOutput = fromHelper
		// The helper's standard error is kept in memory, its last liveLogMost bytes, for Show the log (P7d); never written to a file.
		let errors = Pipe()
		p.standardError = errors
		errors.fileHandleForReading.readabilityHandler = { handle in
			let chunk = handle.availableData
			if chunk.isEmpty { handle.readabilityHandler = nil; return }
			DispatchQueue.main.async {
				guard mine == helper.token else { return }
				helper.log.append(chunk)
				if helper.log.count > liveLogMost { helper.log = helper.log.suffix(liveLogMost) }
			}
		}
		fromHelper.fileHandleForReading.readabilityHandler = { [weak self] handle in
			let chunk = handle.availableData
			if chunk.isEmpty { handle.readabilityHandler = nil; return }
			DispatchQueue.main.async { self?.liveTake(chunk, token: mine) }
		}
		p.terminationHandler = { [weak self] _ in
			DispatchQueue.main.async { self?.liveEnded(token: mine) }
		}
		helper.pending = Data()
		helper.dropping = false
		helper.lastStart = Date()
		helper.started = true
		helper.started0 += 1
		helper.noPython = !FileManager.default.isExecutableFile(atPath: python)
		do {
			try p.run()
		} catch {
			fromHelper.fileHandleForReading.readabilityHandler = nil
			errors.fileHandleForReading.readabilityHandler = nil
			helper.tidyNext = false          // a person's Refresh asked this start; a later one, at a wake or a retry, is no one's (L3, decision 5)
			return liveEnded(token: mine)
		}
		helper.process = p
		helper.input = toHelper.fileHandleForWriting
		helper.lastInputs = ""
		helper.olderDraws = false
		liveSend(["type": "hello", "protocol": liveProtocol, "workspace": workspace.path, "jobs": jobsDir.path])
		liveSendInputs()
		// At start: the app builds no page (0.97.0, P7a), so the start asks for every duty, once. A Refresh that came while no helper ran asks for the tidy-ups too.
		let tidy = helper.tidyNext
		helper.tidyNext = false
		liveDuties(check: true, tidy: tidy)
	}

	// The duties (0.93.1), which the helper owns while the app is open: the outbox replay, the check's kept result, the release check and,
	// on a person's Refresh only, the tidy-ups (0.97.0, P7a, decision 5). A request only: the helper runs them through duties.py, and nothing of the
	// app writes. The app builds no page, so it asks for them at the helper's start, at Refresh and hourly, and for the outbox alone when a zone's
	// outbox folder changes. In the cases (--drive) it is sent only when a case asks (`asked`): a duty writes the kept check result, which other cases seed.
	func liveDuties(check: Bool, tidy: Bool = false, only: [String]? = nil, asked: Bool = false) {
		guard helper.running, !checking || (driving && asked) else { return }
		helper.dutiesAsked += 1
		var run = only ?? (check ? ["outbox", "check", "release"] : ["outbox", "release"])
		if tidy { run.append("tidy") }
		liveSend(["type": "duties", "run": run, "asked": tidy])
	}

	// *Check these now* (#947): the `check` duty alone, through the same request. No outbox run, release check or tidy-up with it.
	func liveCheckNow() -> Bool {
		guard helper.running else { return false }
		liveDuties(check: true, only: ["check"], asked: true)
		return true
	}

	// Refresh (0.97.0, P7a, decision 4): the head's button and View › Refresh. The helper reads everything again and the duties run, the tidy-ups
	// with them where a person asked. No page is built. A helper that is not running starts afresh and its start asks for them.
	func refresh(asked: Bool = false) {
		if asked { checkAppBuild() }          // and whether this app is older than its code (#933)
		if helper.running {
			liveSend(["type": "reread"])
			liveDuties(check: true, tidy: asked, asked: asked && driving)
		} else {
			helper.tidyNext = helper.tidyNext || asked
			liveRefresh()
		}
	}

	func liveSend(_ message: [String: Any]) {
		guard let input = helper.input, var data = try? JSONSerialization.data(withJSONObject: message) else { return }
		data.append(10)
		try? input.write(contentsOf: data)       // a helper that has gone makes this an error, which the end of its output reports
	}

	// What the helper's output holds: whole lines only. A last line with no line feed is a message a kill cut short, and is dropped.
	func liveTake(_ chunk: Data, token: Int) {
		guard token == helper.token else { return }
		var rest = chunk
		while !rest.isEmpty {
			// Only the new chunk is searched for the line feed, and a line past liveMaxLine is dropped whole, the rest of it with it.
			guard let end = rest.firstIndex(of: 10) else {
				if !helper.dropping {
					helper.pending.append(rest)
					if helper.pending.count > liveMaxLine { helper.pending = Data(); helper.dropping = true }
				}
				return
			}
			let head = rest.subdata(in: rest.startIndex..<end)
			rest = rest.subdata(in: rest.index(after: end)..<rest.endIndex)
			let tooLong = helper.dropping || helper.pending.count + head.count > liveMaxLine
			var line = helper.pending
			line.append(head)
			helper.pending = Data()
			helper.dropping = false
			if !tooLong, let message = (try? JSONSerialization.jsonObject(with: line)) as? [String: Any] { liveHandle(message) }
		}
	}

	func liveHandle(_ message: [String: Any]) {
		switch message["type"] as? String ?? "" {
		case "hello":
			helper.identity = message["identity"] as? String
			helper.held = [:]               // a new start forgets every generation: its first documents are applied
		case "doc":
			guard let name = message["name"] as? String, let body = message["body"] as? [String: Any],
			      liveAccepts(identity: helper.identity, held: helper.held, name: name, docIdentity: message["identity"] as? String,
			                  generation: message["generation"] as? Int) else { return }
			helper.held[name] = message["generation"] as? Int ?? 0
			helper.fresh.insert(name)
			// A document that differs from the one held, or from the one the app kept, is a change. The first of a name with nothing held is none.
			let digest = liveDigest(body)
			let changed = helper.digests[name].map { $0 != digest } ?? false
			helper.digests[name] = digest
			helper.docs[name] = body
			helper.applied[name, default: 0] += 1
			if name == "todo" { dockBadge.answeredBy = helper.token }
			if let at = liveTime(message["built"] as? String) {
				helper.built = helper.fresh.count == 1 ? at : max(helper.built ?? at, at)          // the first fresh document's time replaces the kept one
				nativeTodo?.helperBuilt(helper.built!)
			}
			if changed || helper.keptDigests[name] != digest { liveKeep(name, body, digest) }          // only the document that changed is written (L4)
			liveApplied(name, changed: changed)
			liveShowState()
		case "duties":
			helper.dutiesAnswered += 1
			helper.dutiesRan = ((message["ran"] as? [String: Any]).map { Array($0.keys) } ?? []).sorted()
			nativeStatus.duties(message["ran"] as? [String: Any] ?? [:])          // the Checks card says a check that did not run, in the page's words
			if let check = (message["ran"] as? [String: Any])?["check"] as? [String: Any] { nativeTodo?.context.model.checkAnswered(finished: check["kept"] as? Bool == true) }
		case "error":
			// A helper's error that is not fatal says one thing the person must see: the disk allows no file locks, so no duty ran (M3). The rest stay with the helper.
			if message["fatal"] as? Bool != true, message["code"] as? String == "bad-input", message["field"] as? String == "draws", !helper.olderDraws {
				helper.olderDraws = true
				liveSendInputs()
			}
			if message["fatal"] as? Bool != true, message["code"] as? String == "no-lock" { nativeStatus.noLock(message["message"] as? String ?? ""); nativeTodo?.context.model.checkAnswered(finished: false) }
			// The Todo list could not be built: its pane says so and names the log, never "not read yet" for good.
			if message["fatal"] as? Bool != true, message["code"] as? String == "build-failed", message["document"] as? String == "todo" { nativeTodo?.todoNotRead() }
			if message["fatal"] as? Bool == true, let code = message["code"] as? String {
				// The helper's protocol is not this app's, or its readers are not there: its documents are not used, and the window says why (P7d).
				helper.fatal = code
				helper.docs = [:]
				nativeTodo?.helperGone(); nativeSettings.gone()
				defaults.removeObject(forKey: kLiveDocs)
				defaults.removeObject(forKey: kLiveDigests)
				helper.keptDigests = [:]
				liveKeepQueue.async {                       // nothing kept of a helper refused for good, nor a digest a write still queued put back (A3)
					for name in liveKept { liveKeepWrite(name, nil) }
					defaults.removeObject(forKey: kLiveDigests)
				}
				showMenu(composeMenu())
				liveShowState()
			}
		default:
			break
		}
	}

	func liveEnded(token: Int) {
		guard token == helper.token else { return }
		helper.process = nil
		helper.input = nil
		helper.pending = Data()
		if helper.fatal != nil { return }
		// A helper that stayed up for liveStableFor has earned its tries back; one that sends a document and dies at once has not.
		if Date().timeIntervalSince(helper.lastStart) >= liveStableFor { helper.tries = 0; helper.waiting = false }
		if !helper.fresh.contains("todo") { nativeTodo?.todoNotRead() }          // ended with no Todo list sent this launch: the pane names the log
		showMenu(composeMenu())            // the rows stay, now with a note that they may be old
		// The window keeps what it draws (P7d): with no page behind it, a helper gone leaves the documents on show, and the head says they may be old.
		// A window with nothing on show says it cannot read the workspace, after a few seconds' grace for a helper that starts again at once.
		DispatchQueue.main.asyncAfter(deadline: .now() + liveTodoGrace) { [weak self] in
			if let self, !helper.running { self.liveShowState() }
		}
		liveSchedule()
	}

	// Once a minute at the soonest, three times. Then it waits for Refresh, or the next launch.
	func liveSchedule() {
		helper.retry?.cancel()
		guard helper.tries < liveRetryTries else { helper.waiting = true; return }
		let wait = max(0, liveRetryGap - Date().timeIntervalSince(helper.lastStart))
		let work = DispatchWorkItem { [weak self] in
			guard let self, helper.process == nil else { return }
			helper.tries += 1
			self.liveLaunch()
		}
		helper.retry = work
		DispatchQueue.main.asyncAfter(deadline: .now() + wait, execute: work)
	}

	// The hourly tick (M2): the duties, as a build ran them each hour until 0.96.0. A helper that is not running, and has used its tries,
	// gets them back and starts: its start asks for the duties. One that is missing or refused for good is left as it is.
	func liveHourly() {
		if helper.running { return liveDuties(check: true) }
		guard helper.process == nil, helper.fatal == nil, !helper.missing, helper.started else { return }
		helper.retry?.cancel()
		helper.tries = 0
		helper.waiting = false
		helper.hourlyStarts += 1
		liveLaunch()
	}

	// The menu opened: a helper that is not running and has tries left starts now, unless it started a moment ago.
	func liveNudge() {
		guard helper.process == nil, helper.fatal == nil, !helper.missing, helper.started, helper.tries < liveRetryTries,
		      Date().timeIntervalSince(helper.lastStart) >= liveNudgeGap else { return }
		helper.retry?.cancel()
		helper.tries += 1
		liveLaunch()
	}

	// Refresh: the helper reads everything again; one that is not running, and has waited, starts afresh.
	func liveRefresh() {
		guard !helper.missing, helper.fatal == nil else { return }
		if helper.running {
			liveSend(["type": "reread"])
		} else {
			helper.tries = 0
			helper.waiting = false
			helper.retry?.cancel()
			liveLaunch()
		}
	}

	func liveWake() {
		rescanLaunchers()
		rescanSessions()
		if helper.running { liveSend(["type": "wake"]) } else { liveNudge() }
	}

	// The documents the app keeps: the last ones applied, every one (P7d), each in its own file (L4), written off the main queue. The digests and
	// the time stay in the app's defaults: they are small. Each digest goes there after its file is written, on the same queue (A3).
	func liveKeep(_ name: String, _ body: [String: Any], _ digest: String) {
		guard liveKept.contains(name) else { return }
		helper.keptDigests[name] = digest
		helper.keptWrites += 1
		liveKeepQueue.async { liveKeepDigested(name, body, digest) }
		if let at = helper.built { defaults.set(at.timeIntervalSince1970 * 1000, forKey: kLiveBuilt) }
	}

	// What the window says of its data (P7d): the head, that what it shows may be old; the native pane, that the workspace cannot be read.
	func liveShowState() {
		nativeTodo?.liveState(stale: helper.stale, cannotRead: helper.cannotRead, reason: helper.reason)
		dockBadge.refresh()
	}

	// The pane's Try again: the helper starts afresh, its tries given back, as Refresh does.
	@objc func liveTryAgain(_ sender: Any? = nil) {
		helper.missing = !FileManager.default.fileExists(atPath: liveScript.path)
		helper.fatal = nil
		liveTries += 1
		liveRefresh()
		liveShowState()
	}

	// Show the log (P7d): the helper's standard error, as the app kept it in memory, in a window of its own. Nothing is written.
	@objc func showLiveLog(_ sender: Any? = nil) {
		let text = String(decoding: helper.log, as: UTF8.self)
		let shown = text.isEmpty ? "The helper has written nothing to its log since Garrick started." : text
		liveLogShown += 1
		if driving { return }
		let w = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 640, height: 420), styleMask: [.titled, .closable, .resizable], backing: .buffered, defer: false)
		w.title = "Garrick: the helper's log"
		w.isReleasedWhenClosed = false
		let scroll = NSScrollView(frame: w.contentView!.bounds)
		scroll.autoresizingMask = [.width, .height]
		scroll.hasVerticalScroller = true
		let view = NSTextView(frame: scroll.bounds)
		view.isEditable = false
		view.font = NSFont.monospacedSystemFont(ofSize: 11, weight: .regular)
		view.string = shown
		view.autoresizingMask = [.width]
		scroll.documentView = view
		w.contentView = scroll
		w.center()
		w.makeKeyAndOrderFront(nil)
		liveLogWindow = w
	}

	// A document applied. The menu and the panel are drawn from the `menu` document. No document asks for a page build (0.97.0, P7a).
	func liveApplied(_ name: String, changed: Bool) {
		if name == "menu" { showMenu(composeMenu()) }
		if name == "todo", let doc = helper.docs["todo"] { nativeTodo?.document(doc) }
		if name == "work", let doc = helper.docs["work"] { nativeTodo?.nativeWork.document(doc) }
		if name == "waiting", let doc = helper.docs["waiting"], let w = nativeTodo?.nativeWork { w.needs.document(doc); w.layout() }      // Waiting on you now's sessions and inboxes' row (P3)
		if name == "context", let doc = helper.docs["context"] { nativeTodo?.context.document(doc) }
		if name == "settings", let doc = helper.docs["settings"] {
			nativeSettings.document(doc)          // Settings, drawn by the app (AppSettings.swift)
			showMenu(composeMenu())              // the default way and the launchers: Settings says them (0.97.0, P7b)
			syncGraphCard()                       // the graph's place may have changed: no page load does this any more (0.97.0, P7b)
		}
		if name == "status", let doc = helper.docs["status"] { nativeStatus.document(doc) }            // Status, drawn by the app (AppStatus.swift)
		if name == "tabs", let doc = helper.docs["tabs"] {
			nativeTodo?.helperTabsDocument(doc); showMenu(composeMenu())     // the tab row, the head's role and the menu's Context counts, with no page needed (P1, P2)
			nativeTodo?.nativeWork.threads.refreshOffers()                // each card's layout switch is in its manage data: no page load asks again (0.97.0, P7b)
			// What Find looks through, for the menu, the panel and the Threads list: the page said it until 0.97.0; the helper's names say it now.
			if let names = (doc["manage"] as? [String: Any])?["names"] as? [[String: Any]] { sharedState.setItems(["items": names]) }
		}
		if name == "explore" { exploreFromHelper() }      // Explore's page is newer: its window and the graph card take it (P5, AppExplore.swift)
		if name == "jobs" || name == "check" { nativeStatus.reread() }     // the helper does not watch what Status reads: the app asks again, at most once in two seconds
		// The kept check result's stamp: a look at a wall file is of one result, and a new result forgets it (a question that names no finding by its own words).
		if name == "check", let doc = helper.docs["check"] { nativeTodo?.context.model.keptCheck(liveDigest(((doc["kept"] as? [String: Any])?["result"] as? [String: Any]) ?? [:])) }
		if name == "check", let doc = helper.docs["check"], let m = nativeTodo?.context.model, m.checkCount != ctxCheckCount(doc) {
			m.checkCount = ctxCheckCount(doc); m.redraw()          // the card header's "1 error", as the page's card said it (round 2 of the design gate)
		}
		if name == "launchers" { showMenu(composeMenu()) }
		// A zone's outbox folder changed (the helper's `outbox` document): a server applies a roaming request now, not at the next hour (P7a).
		// Only a request file that was not there before asks (L6): the duty's own writes (a request joined to an operation, one removed or held)
		// change the document too, and asking again for them ran the duty for nothing. A file in the first document asks too: the start's own
		// duties may have run before it arrived.
		if name == "outbox", changed, let doc = helper.docs["outbox"] {
			let names = Set((doc["requests"] as? [[Any]] ?? []).compactMap { r -> String? in
				guard r.count >= 2, let z = r[0] as? String, let n = r[1] as? String else { return nil }
				return z + "/" + n
			})
			if !names.subtracting(helper.outboxNames ?? []).isEmpty { liveAskOutbox() }
			helper.outboxNames = names
		}
		// A roaming or server machine (M3): a tick made in a Todo.md by hand is queued by the outbox duty (outbox.hand_ticks), so a changed `todo`
		// asks for it, as each build did until 0.96.0.
		if name == "todo" && changed && nativeTodo?.outbox == true { liveAskOutbox() }
	}

	// The outbox duty, once a burst of changes in the outbox folders has settled. A server applied a roaming request at every build the helper's
	// change asked for until 0.96.0; with no build, this is what applies it.
	func liveAskOutbox() {
		helper.outboxRun?.cancel()
		let work = DispatchWorkItem { [weak self] in
			guard let self else { return }
			helper.outboxAsked += 1
			self.liveDuties(check: false, only: ["outbox"], asked: driving)
		}
		helper.outboxRun = work
		DispatchQueue.main.asyncAfter(deadline: .now() + liveOutboxDelay, execute: work)
	}

	// What only the app knows, as the helper takes it: the sessions and the apps that work. Whether the desk can act is the helper's own
	// judgment (the page's rule, P6c), and the sessions are only what the desk lists, or the app's own minute watch before it has been
	// read: nothing here reads the page or its kept menu (0.96.0).
	func liveInputs() -> [String: Any] {
		var launchers = defaults.stringArray(forKey: kInstalled) ?? []
		if !helper.scanned {
			// The app's own scan is kept, as rescanLaunchers keeps it: with no page to fall back on, the next inputs would otherwise send none, the
			// menu document would change and ask a build in the middle of a hold (0.96.0, P6c).
			let found = scanLaunchers(folders: launcherFolders)
			launchers = found.installed
			defaults.set(found.installed, forKey: kInstalled)
			helper.launcherWhy = found.why
			helper.scanned = true
		}
		var sessions: Any = NSNull()
		if FileManager.default.fileExists(atPath: cmuxLibrary.path) {
			sessions = helper.open ?? helper.watched        // what the desk lists now, once read; else the waiting sessions the app's watch found
		}
		return ["type": "inputs", "sessions": sessions, "launchers": launchers, "why": helper.launcherWhy,
		        "draws": liveDraws.filter { !helper.olderDraws || !liveDrawsNewer.contains($0) }]
	}

	func liveSendInputs() {
		guard helper.running else { return }
		let message = liveInputs()
		guard let data = try? JSONSerialization.data(withJSONObject: message, options: [.sortedKeys]),
		      let text = String(data: data, encoding: .utf8), text != helper.lastInputs else { return }
		helper.lastInputs = text
		liveSend(message)
	}

	// The minute watch's result: the waiting sessions that run in a cmux tab show on their row, as an idle session.
	func liveWatched(_ rows: [[String: Any]]) {
		var found: [String: String] = [:]
		for r in rows where r["state"] as? String == "waiting" && r["where"] as? String == "cmux" {
			if let folder = r["folder"] as? String { found[liveRealPath(folder)] = "idle" }
		}
		guard found != helper.watched else { return }
		helper.watched = found
		liveSendInputs()
	}

	// The menu the app draws: the menu last saved, with its rows replaced by the helper's `menu` document when there is one, and
	// the three choices taken from the app's own copy. No document, no change.
	func composeMenu() -> [String: Any]? {
		let base = savedMenu()
		guard helper.usable, let doc = helper.docs["menu"] else { return base }
		var out = base ?? [:]
		// The Context row's counts: the helper's `tabs` document says them (P2); the saved menu's only where the helper has not.
		let counts = (helper.docs["tabs"]?["questions"]).flatMap { $0 is NSNull ? nil : $0 } ?? (base?["data"] as? [String: Any])?["questions"]
		out["data"] = liveMenuData(doc, questions: counts)
		if let place = defaults.string(forKey: kPlace) { out["place"] = place }
		// The default way and the launchers that are on: what Settings holds (the helper's `settings` document) since 0.97.0, when the page,
		// which said them in its menu message, went (P7b); what an older page left in the app's defaults only where Settings has no word.
		let chosen = settingsLaunch()
		let way = chosen.def ?? defaults.string(forKey: kWay)
		if let way { out["def"] = way }
		// *Resume in* and *Open with* (0.99.0): the document's own two, else what the one default says of them.
		let settings = nativeSettings.model.readable ? nativeSettings.model.doc : [:], carried = carriedWays(way)
		out["resumeIn"] = (settings["resume_in"] as? String) ?? carried.resumeIn
		out["openWith"] = (settings["open_with"] as? String) ?? carried.openWith
		let kept = defaults.data(forKey: kWays).flatMap { (try? JSONSerialization.jsonObject(with: $0)) as? [String: Any] }
		// Nothing saved anywhere (a new workspace, with no page to have said it): every app installed is on, as Settings draws it (P7b).
		let on = chosen.on ?? kept ?? [:]
		let installed = (doc["launchers"] as? [String: Any])?["installed"] as? [String] ?? []
		out["note"] = on["note"] as? Bool != false
		out["launchers"] = installed.filter { on[$0] as? Bool != false }
		return out
	}

	// Settings' word on opening work, from the document it shows: the default way (a new session's name as its app's) and each launcher on
	// or off. Nil where the document is not read or says nothing.
	func settingsLaunch() -> (def: String?, on: [String: Any]?) {
		guard nativeSettings.model.readable else { return (nil, nil) }
		let doc = nativeSettings.model.doc
		var def = doc["default"] as? String
		if def == "claude-new" { def = "claude" } else if def == "codex-new" { def = "codex" }
		if def?.isEmpty == true { def = nil }
		switch doc["launchers"] {
		case let m as [String: Any]: return (def, m)
		case let l as [String]: return (def, Dictionary(uniqueKeysWithValues: launchKeys.map { ($0, l.contains($0)) }))
		default: return (def, nil)
		}
	}

	// What --drive says of the helper: whether it runs, its identity, the generation held for each document, what it applied.
	func liveState() -> [String: Any] {
		["running": helper.running, "identity": helper.identity ?? NSNull(), "held": helper.held, "applied": helper.applied,
		 "fatal": helper.fatal ?? NSNull(), "missing": helper.missing, "tries": helper.tries, "waiting": helper.waiting,
		 "old": helper.old, "stale": helper.stale, "cannotRead": helper.cannotRead, "reason": helper.reason, "fresh": helper.fresh.sorted(),
		 "logBytes": helper.log.count, "logTail": String(decoding: helper.log.suffix(1500), as: UTF8.self), "logShown": liveLogShown, "tryAgain": liveTries, "documents": helper.docs.keys.sorted(), "started": helper.started0, "inputs": helper.lastInputs, "olderDraws": helper.olderDraws,
		 "pid": helper.process.map { Int($0.processIdentifier) } ?? NSNull(),
		 "dutiesAsked": helper.dutiesAsked, "dutiesAnswered": helper.dutiesAnswered, "dutiesRan": helper.dutiesRan,
		 "deskReady": deskReady(), "outboxAsked": helper.outboxAsked, "hourlyStarts": helper.hourlyStarts, "keptWrites": helper.keptWrites, "keptFolder": liveKeptFolder.path, "tidyNext": helper.tidyNext, "exploreWrites": exploreWrites, "exploreStale": exploreStale != nil, "exploreWriteFailed": exploreWriteFailed, "built": helper.built.map { $0.timeIntervalSince1970 * 1000 } ?? NSNull()]
	}
}
