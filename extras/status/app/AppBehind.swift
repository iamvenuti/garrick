// The app that is older than its code (#933): a second computer gets the workspace's files by sync or `git pull`, and nothing there builds the app
// again. At launch and at *Refresh* the app asks app_hash.py whether what it was built from is what the folder holds. Where the folder is what the
// last update recorded, it builds itself with the flags it has and starts again through the relaunch of #906 (AppRestart.swift). Anywhere else it
// says the command in one line and builds nothing: a folder a sync has not finished is never compiled.
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import AppKit

let appHashScript = workspace.appendingPathComponent("System/tools/app_hash.py")

var behindBusy = false          // one look, or one build, at a time

extension StatusApp {
	func checkAppBuild() {
		// The cases (--drive) ask only where one says so: a build of another tree is not this workspace's code.
		if checking && !(driving && ProcessInfo.processInfo.environment["GARRICK_APP_BEHIND"] == "1") { return }
		guard !behindBusy, FileManager.default.fileExists(atPath: appHashScript.path) else { return }
		behindBusy = true
		let ask = ["-I", "-B", appHashScript.path, "state", "--root", workspace.path, "--built", AppBuild.running.hash, "--app", Bundle.main.bundlePath, "--"] + flags
		behindRun(python, ask) { [weak self] ok, out in
			guard let self else { return }
			let said = (try? JSONSerialization.jsonObject(with: out)) as? [String: Any]
			let disk = said?["hash"] as? String ?? ""
			let word = ok ? said?["state"] as? String ?? "" : ""
			// Built already, and the restart is held or not yet made: nothing is compiled again, the restart alone is offered.
			if (word == "rebuild" || word == "wait") && !disk.isEmpty && AppBuild.onDisk().hash == disk { behindBusy = false; return self.startNewBuild() }
			switch word {
			case "rebuild": self.buildAgain(said?["hash"] as? String ?? "", say: said?["say"] as? String ?? "")
			case "wait": behindBusy = false; noticeModel.older(said?["say"] as? String ?? "")
			// The app is as new as its folder, so no rebuild is under way or to come: the band of this computer is looked at next (#1056).
			case "ok": noticeModel.older(""); self.checkBand()
			default: behindBusy = false; if said != nil { noticeModel.older("") }
			}
		}
	}

	// The band another computer's update left behind (#1056). The helper decides whether it runs: the band is older than the workspace, the
	// files are what the last update recorded, another computer ran that update, and it was not tried for this release here. It is Settings'
	// *Update the band* and no second way; the app says nothing of it. `behindBusy` stays until it ends, so it never runs beside a rebuild.
	private func checkBand() {
		let script = builder.deletingLastPathComponent().appendingPathComponent("page_action.py")
		guard FileManager.default.fileExists(atPath: script.path),
		      let request = try? JSONSerialization.data(withJSONObject: ["verb": "band-update", "auto": true]) else { behindBusy = false; return }
		behindRun(python, [script.path, "--workspace", workspace.path, "--via", "page"], input: request) { _, _ in behindBusy = false }
	}

	// make-app.sh, as an update runs it: it leaves this app open (GARRICK_KEEP_RUNNING), and the relaunch comes after it.
	private func buildAgain(_ expected: String, say: String) {
		let script = workspace.appendingPathComponent("System/status/app/make-app.sh").path
		var arguments = [script, "--workspace", workspace.path, "--dest", Bundle.main.bundleURL.deletingLastPathComponent().path]
		if Bundle.main.bundleIdentifier?.hasSuffix(".scratch") == true { arguments.append("--scratch") }
		var env = ProcessInfo.processInfo.environment
		env["GARRICK_KEEP_RUNNING"] = "1"
		env["PATH"] = (python as NSString).deletingLastPathComponent + ":" + (env["PATH"] ?? "/usr/bin:/bin")
		behindRun("/bin/bash", arguments + ["--"] + flags, env) { [weak self] ok, _ in
			guard let self else { return }
			behindBusy = false
			// Only a build that says it was made from what was asked is started: anything else is said, so no restart can repeat itself.
			guard ok, AppBuild.onDisk().hash == expected else { return noticeModel.older(say) }
			self.startNewBuild()
		}
	}

	// The build on disk is the folder's: it is started, or, while a restart is held, said.
	private func startNewBuild() {
		noticeModel.older("")
		restartModel.look()
		if restartHeld() == nil && !typingNow { restartModel.restart(quietly: true) }
		else { noticeModel.older("A new build of Garrick is ready. Quit Garrick and open it again to use it.") }
	}

	private func behindRun(_ program: String, _ arguments: [String], _ env: [String: String]? = nil, input: Data? = nil, _ done: @escaping (Bool, Data) -> Void) {
		let p = Process(), out = Pipe(), asked = Pipe()
		p.executableURL = URL(fileURLWithPath: program)
		p.arguments = arguments
		if let env { p.environment = env }
		p.currentDirectoryURL = workspace
		if input == nil { p.standardInput = FileHandle.nullDevice } else { p.standardInput = asked }
		p.standardOutput = out
		p.standardError = FileHandle.nullDevice
		do { try p.run() } catch { behindBusy = false; return }
		if let input { asked.fileHandleForWriting.write(input); asked.fileHandleForWriting.closeFile() }
		DispatchQueue.global(qos: .utility).async {
			let data = out.fileHandleForReading.readDataToEndOfFile()
			p.waitUntilExit()
			let ok = p.terminationStatus == 0
			DispatchQueue.main.async { done(ok, data) }
		}
	}
}
