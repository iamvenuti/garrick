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

// A change in a document asks for a page build once the burst has settled.
let liveBuildDelay: TimeInterval = 3

// Without a helper, the page is rebuilt at launch and whenever the app comes forward after this long. With one, a change asks.
let rebuildWithoutHelperAfter: TimeInterval = 30 * 60

// What the app keeps in its own defaults for the helper's documents and for the three choices the menu used to read from the
// page's storage: the zone the graph shows, the default way to open, and which launchers are on. The apps that work on this Mac
// are kept too, as the page last said them.
let kLiveDocs = "liveDocuments." + liveScope, kLiveDigests = "liveDigests." + liveScope, kPlace = "menuPlace." + liveScope
let kWay = "menuDefault." + liveScope, kWays = "menuLaunchers." + liveScope, kInstalled = "menuInstalled." + liveScope

// Each is kept for this workspace alone: the app's defaults belong to the app, and one app may have served another workspace.
let liveScope = SHA256.hash(data: Data(workspace.path.utf8)).prefix(6).map { String(format: "%02x", $0) }.joined()

// The one document the app keeps whole between launches: what the menu and the panel draw. Of every document it keeps a digest, so that a
// change made while the app was closed is a change when the helper first speaks, without storing a Todo list in the app's defaults.
let liveKept = ["menu"]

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
	var started = false                   // a helper was started at least once this launch
	var missing = false                   // there is no live.py to start
	var fatal: String?                    // the code of an error the helper ended with: no tries, the page's rows are used
	var tries = 0                         // starts since a document was last applied
	var lastStart = Date.distantPast
	var waiting = false                   // the three tries are used: Refresh or the next launch
	var retry: DispatchWorkItem?
	var build: DispatchWorkItem?
	var lastInputs = ""                   // the last inputs sent, as text, so one that changes nothing is not sent again
	var applied: [String: Int] = [:]      // how many documents of each name were applied this launch
	var page: [String: Any]?              // the page's last menu message
	var pageHeard = false                 // the page has sent one this launch (nil then is the page saying it has no menu)
	var askedFor = ""                     // the `menu` document a build was last asked for because the page's names differed from it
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
	var built: Date?                      // when the helper last read a document it sent: the head's "Built … ago" (0.95.0, P2)
	var explores = false                  // the helper has sent the `explore` document: Explore follows it, not the page's load (P5)

	var running: Bool { process?.isRunning == true }
	// A usable `menu` document: one the helper sent this launch or one kept, and no fatal error that sends the app back to the page.
	var usable: Bool { fatal == nil && docs["menu"] != nil }
	// The rows may be old: they come from a helper that is not running now.
	var old: Bool { usable && !running && started0 > 0 }
}

let helper = LiveHelper()

extension StatusApp {
	// At launch: the documents kept last time, then the helper. Never in a plain --check; in --drive the cases start it.
	func startLive() {
		signal(SIGPIPE, SIG_IGN)       // a helper that went away closes its pipe: a write is then an error to read, never a signal
		if !FileManager.default.fileExists(atPath: liveScript.path) {
			helper.missing = true
			return
		}
		if let data = defaults.data(forKey: kLiveDocs), let kept = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any] {
			for name in liveKept { if let body = kept[name] as? [String: Any] { helper.docs[name] = body } }
		}
		helper.digests = defaults.dictionary(forKey: kLiveDigests) as? [String: String] ?? [:]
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
		p.standardError = FileHandle.nullDevice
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
		do {
			try p.run()
		} catch {
			fromHelper.fileHandleForReading.readabilityHandler = nil
			return liveEnded(token: mine)
		}
		helper.process = p
		helper.input = toHelper.fileHandleForWriting
		helper.lastInputs = ""
		liveSend(["type": "hello", "protocol": liveProtocol, "workspace": workspace.path, "jobs": jobsDir.path])
		liveSendInputs()
		// At start, where a page build runs them. With no page yet, freshen() builds at once, and that build runs the three itself and sends its own
		// request (rebuild()), so the start sends none: each runs once at the app's start (L1, 0.95.0 L7). With a page, no build starts and the request asks for all three.
		if modified(page) != nil { liveDuties(check: true) }
	}

	// The page build's three duties (0.93.1), which the helper owns while the app is open: the outbox replay, the check's kept result
	// and the release check. A request only: the helper runs them through duties.py, and nothing of the app writes. Sent where a page
	// build runs them (at the helper's start and at each build); only the start asks for the check, because each build runs it or keeps its result.
	// In the cases (--drive) it is sent only when a case asks (`asked`): a duty writes the kept check result, which other cases seed.
	func liveDuties(check: Bool, asked: Bool = false) {
		guard helper.running, !checking || (driving && asked) else { return }
		helper.dutiesAsked += 1
		liveSend(["type": "duties", "run": check ? ["outbox", "check", "release"] : ["outbox", "release"]])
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
			// A document that differs from the one held, or from the one the app kept, asks for a build. The first of a name with
			// nothing held asks for none; the menu's is held to the page's own names instead (liveNamesDiffer).
			let digest = liveDigest(body)
			// With no digest kept (the first launch with this code) the first `menu` document asks for one build: the page may be old.
			let changed = helper.digests[name].map { $0 != digest } ?? (name == "menu" && !driving)
			helper.digests[name] = digest
			helper.docs[name] = body
			helper.applied[name, default: 0] += 1
			if let at = liveTime(message["built"] as? String) { helper.built = max(helper.built ?? at, at); nativeTodo?.helperBuilt(helper.built!) }
			liveKeep()
			liveApplied(name, changed: changed)
		case "duties":
			helper.dutiesAnswered += 1
			helper.dutiesRan = ((message["ran"] as? [String: Any]).map { Array($0.keys) } ?? []).sorted()
			nativeStatus.duties(message["ran"] as? [String: Any] ?? [:])          // the Checks card says a check that did not run, in the page's words
		case "error":
			// A helper's error that is not fatal says one thing the person must see: the disk allows no file locks, so no duty ran (M3). The rest stay with the helper.
			if message["fatal"] as? Bool != true, message["code"] as? String == "no-lock" { nativeStatus.noLock(message["message"] as? String ?? "") }
			if message["fatal"] as? Bool == true, let code = message["code"] as? String {
				// The helper's protocol is not this app's, or its readers are not there: its documents are not used, the page's rows are.
				helper.fatal = code
				helper.docs = [:]
				nativeTodo?.helperGone(); nativeSettings.gone()
				defaults.removeObject(forKey: kLiveDocs)
				defaults.removeObject(forKey: kLiveDigests)
				showMenu(composeMenu())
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
		showMenu(composeMenu())            // the rows stay, now with a note that they may be old
		// The app's Todo tab shows no old list: a helper not running a few seconds on gives the page its own tab back.
		DispatchQueue.main.asyncAfter(deadline: .now() + liveTodoGrace) { [weak self] in
			if let self, !helper.running { nativeTodo?.helperGone(); nativeSettings.gone() }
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

	// The documents the app keeps: the last ones applied, in its own defaults.
	func liveKeep() {
		var kept: [String: Any] = [:]
		for name in liveKept { if let body = helper.docs[name] { kept[name] = body } }
		defaults.set(helper.digests, forKey: kLiveDigests)
		guard !kept.isEmpty, let data = try? JSONSerialization.data(withJSONObject: kept) else { return }
		defaults.set(data, forKey: kLiveDocs)
	}

	// A document applied. The menu and the panel are drawn from the `menu` document; a changed one asks for a page build.
	func liveApplied(_ name: String, changed: Bool) {
		if name == "menu" { showMenu(composeMenu()) }
		if name == "todo", let doc = helper.docs["todo"] { nativeTodo?.document(doc) }
		if name == "work", let doc = helper.docs["work"] { nativeTodo?.nativeWork.document(doc) }
		if name == "waiting", let doc = helper.docs["waiting"], let w = nativeTodo?.nativeWork { w.needs.document(doc); w.layout() }      // Waiting on you now's sessions and inboxes' row (P3)
		if name == "context", let doc = helper.docs["context"] { nativeTodo?.context.document(doc) }
		if name == "settings", let doc = helper.docs["settings"] { nativeSettings.document(doc) }      // Settings, drawn by the app (AppSettings.swift)
		if name == "status", let doc = helper.docs["status"] { nativeStatus.document(doc) }            // Status, drawn by the app (AppStatus.swift)
		if name == "tabs", let doc = helper.docs["tabs"] { nativeTodo?.helperTabsDocument(doc); showMenu(composeMenu()) }     // the tab row, the head's role and the menu's Context counts, with no page needed (P1, P2)
		if name == "explore" { exploreFromHelper() }      // Explore's page is newer: its window and the graph card take it (P5, AppExplore.swift)
		if name == "jobs" || name == "check" { nativeStatus.reread() }     // the helper does not watch what Status reads: the app asks again, at most once in two seconds
		// The kept check result's stamp: a look at a wall file is of one result, and a new result forgets it (a question that names no finding by its own words).
		if name == "check", let doc = helper.docs["check"] { nativeTodo?.context.model.keptCheck(liveDigest(((doc["kept"] as? [String: Any])?["result"] as? [String: Any]) ?? [:])) }
		nativeTodo?.nativeWork.refreshNeeds()
		if name == "launchers" { showMenu(composeMenu()) }
		// The check's result is written by the page's own build, so a change in it is no reason for another; the others are. The launchers are
		// drawn by the menu and the ways list, which need no page.
		if (changed && name != "check" && name != "launchers" && name != "status" && name != "tabs" && name != "waiting" && name != "explore") || (name == "menu" && liveNamesDiffer()) { liveAskBuild() }
	}

	// The names the page lists for the menu, as zone, project and thread: a page built before a note was added lacks it. Compared
	// once for each `menu` document, so a difference that a build does not mend asks for one build, never a loop.
	func liveNames(_ data: [String: Any]?) -> [String] {
		var out: [String] = []
		for z in data?["zones"] as? [[String: Any]] ?? [] {
			let zone = z["z"] as? String ?? ""
			for p in z["p"] as? [[String: Any]] ?? [] {
				let project = zone + "|" + (p["n"] as? String ?? "")
				out.append(project)
				for t in p["t"] as? [[String: Any]] ?? [] { out.append(project + "|" + (t["n"] as? String ?? "")) }
			}
		}
		return out
	}

	func liveNamesDiffer() -> Bool {
		guard helper.pageHeard, let page = helper.page, let doc = helper.docs["menu"],
		      let text = (try? JSONSerialization.data(withJSONObject: doc, options: [.sortedKeys])).flatMap({ String(data: $0, encoding: .utf8) }),
		      text != helper.askedFor else { return false }
		let differ = liveNames(page["data"] as? [String: Any]) != liveNames(liveMenuData(doc, questions: nil))
		if differ { helper.askedFor = text }
		return differ
	}

	// The web tabs show the page: a change in what the helper read asks for a build after the burst has settled, with the check's
	// kept result, as a build after an action that saved does. The publication order and the hold of a page being typed in are the
	// page's own and are not changed here.
	func liveAskBuild() {
		guard !checking || driving else { return }       // a plain --check builds nothing; the cases (--drive) see what a change asks for
		helper.build?.cancel()
		let work = DispatchWorkItem { [weak self] in self?.rebuild(queue: true, kept: true) }
		helper.build = work
		DispatchQueue.main.asyncAfter(deadline: .now() + liveBuildDelay, execute: work)
	}

	// What only the app knows, as the helper takes it: the sessions, the apps that work, whether the desk can act.
	func liveInputs() -> [String: Any] {
		// The apps that work and whether the desk acts come from what the page said, or from the menu the app kept before the page has
		// spoken; the sessions only from the page of this launch, never from the kept menu, which holds the helper's own rows.
		var launchers = defaults.stringArray(forKey: kInstalled) ?? []
		if !helper.scanned { launchers = scanLaunchers(folders: launcherFolders).installed; helper.launcherWhy = scanLaunchers(folders: launcherFolders).why; helper.scanned = true }
		let known = helper.pageHeard ? helper.page : savedMenu()
		let data = known?["data"] as? [String: Any]
		let current = (helper.pageHeard ? helper.page : nil)?["data"] as? [String: Any]
		if launchers.isEmpty { launchers = known?["launchers"] as? [String] ?? [] }
		var sessions: Any = NSNull()
		if FileManager.default.fileExists(atPath: cmuxLibrary.path) {
			var found: [String: String] = [:]
			func walk(_ rows: [[String: Any]]) {
				for r in rows {
					let threads = r["t"] as? [[String: Any]] ?? []
					if let folder = r["f"] as? String, let state = r["s"] as? String, state == "idle" || state == "working" {
						// A project's own state is what its threads give; where it differs, a session is open in its folder itself.
						let below = threads.compactMap { $0["s"] as? String }
						let given = below.contains("working") ? "working" : below.isEmpty ? nil : "idle"
						if threads.isEmpty || given != state { found[liveRealPath(folder)] = state }
					}
					walk(threads)
				}
			}
			for z in current?["zones"] as? [[String: Any]] ?? [] { walk(z["p"] as? [[String: Any]] ?? []) }
			for (folder, state) in helper.watched where found[folder] != "working" { found[folder] = state }
			sessions = helper.open ?? found                 // what the desk lists now, once read; else what the page said
		}
		return ["type": "inputs", "sessions": sessions, "launchers": launchers, "why": helper.launcherWhy, "drive": data?["dk"] as? Int == 1,
		        "draws": ["menu", "todo", "jobs", "check", "work", "launchers", "context", "settings", "status", "tabs", "waiting", "explore"]]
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

	// What the page says, kept: the zone the graph shows, the way a thread opens by default, which launchers are on and which work
	// here, which the page's storage held until now. The app's copy is the one the menu reads when the page is not there. Read from
	// the page's own script at each load and after each message; where it cannot be read, what the app has stays.
	func liveLearnPage() {
		guard web != nil else { return }
		// What the page itself holds, as its own script reads it: from the workspace's saved choices where the page is in the app
		// and has them (#launch-settings), else from this window's storage. A value the page does not hold comes back null, and the
		// app keeps the one it has: a storage that was cleared must not clear a choice.
		web.evaluateJavaScript("""
			(function(){try{var P=window.GarrickPrefs,shared=!!document.getElementById('launch-settings'),ls=function(k){try{return localStorage.getItem(k)}catch(e){return null}};
			var on=null;if(P&&shared){on=P.launchers()}else{try{on=JSON.parse(ls('garrick-launchers')||'null')}catch(e){}}
			return JSON.stringify({place:ls('garrick-graph-place')||null,way:P&&shared?P.def():ls('garrick-default'),on:on,
			installed:document.body?(document.body.dataset.launchers||''):null})}catch(e){return null}})()
			""") { [weak self] result, _ in
			guard let self, let text = result as? String, let data = text.data(using: .utf8),
			      let got = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any] else { return }
			if let place = got["place"] as? String, !place.isEmpty { defaults.set(place, forKey: kPlace) }
			if let way = got["way"] as? String, !way.isEmpty { defaults.set(way == "claude-new" ? "claude" : way == "codex-new" ? "codex" : way, forKey: kWay) }
			if let on = got["on"] as? [String: Any], !on.isEmpty, let kept = try? JSONSerialization.data(withJSONObject: on) { defaults.set(kept, forKey: kWays) }
			if let installed = got["installed"] as? String, !helper.scanned {
				defaults.set(installed.split(separator: ",").map(String.init).filter { !$0.isEmpty }, forKey: kInstalled)
			}
			self.liveSendInputs()
			if helper.usable { self.showMenu(self.composeMenu()) }
		}
	}

	// The menu the app draws: the page's own message, with its rows replaced by the helper's `menu` document when there is one, and
	// the three choices the page's storage held taken from the app's own copy. No document, no change.
	func composeMenu() -> [String: Any]? {
		let base = helper.pageHeard ? helper.page : savedMenu()
		guard helper.usable, let doc = helper.docs["menu"] else { return base }
		if helper.pageHeard && helper.page == nil { return nil }        // the page says there is no menu: there is none
		var out = base ?? [:]
		// The Context row's counts: the helper's `tabs` document says them (P2); a page's message only where the helper has not.
		let counts = (helper.docs["tabs"]?["questions"]).flatMap { $0 is NSNull ? nil : $0 } ?? (base?["data"] as? [String: Any])?["questions"]
		out["data"] = liveMenuData(doc, questions: counts)
		if let place = defaults.string(forKey: kPlace) { out["place"] = place }
		if let way = defaults.string(forKey: kWay) { out["def"] = way }
		if let kept = defaults.data(forKey: kWays), let on = (try? JSONSerialization.jsonObject(with: kept)) as? [String: Any] {
			let installed = (doc["launchers"] as? [String: Any])?["installed"] as? [String] ?? []
			out["note"] = on["note"] as? Bool != false
			out["launchers"] = installed.filter { on[$0] as? Bool != false }
		}
		return out
	}

	// What --drive says of the helper: whether it runs, its identity, the generation held for each document, what it applied.
	func liveState() -> [String: Any] {
		["running": helper.running, "identity": helper.identity ?? NSNull(), "held": helper.held, "applied": helper.applied,
		 "fatal": helper.fatal ?? NSNull(), "missing": helper.missing, "tries": helper.tries, "waiting": helper.waiting,
		 "old": helper.old, "documents": helper.docs.keys.sorted(), "started": helper.started0, "inputs": helper.lastInputs,
		 "pid": helper.process.map { Int($0.processIdentifier) } ?? NSNull(),
		 "dutiesAsked": helper.dutiesAsked, "dutiesAnswered": helper.dutiesAnswered, "dutiesRan": helper.dutiesRan]
	}
}
