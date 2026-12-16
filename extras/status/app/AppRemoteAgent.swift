// Remote access's launch agent, registered by Garrick.app itself (#848), so that Login Items and the notice name Garrick and not python3.
//
// `Garrick --remote-agent register|unregister|status` answers one JSON line on stdout and exits, before anything of the app starts: no window,
// no Dock icon, no page. remote access's launchagent.py runs it, and only when the bundle holds the agent's plist
// (Contents/Library/LaunchAgents/garrick.remote.plist, which make-app.sh puts there). The answer is `{"ok": true}` or `{"ok": false, "why": W}`, W one
// word from a fixed list (`RemoteAgent.reasons`): never the system's message. Where registration fails, launchagent.py keeps the start-up file in
// ~/Library/LaunchAgents, as before, and Settings says why in one sentence.
// Part of Garrick.app: make-app.sh compiles every file named in sources.txt, with Garrick.swift as main.swift.

import Foundation
import ServiceManagement

// What registration needs of the system, so that a test gives a fake one (tests/test_remote_app_agent.py) and no test reaches the real
// Service Management.
protocol RemoteAgentService {
	var state: String { get }               // "enabled", "requires_approval", "not_registered", "not_found"
	func register() throws
	func unregister() throws
}

@available(macOS 13, *)
struct SystemRemoteAgent: RemoteAgentService {
	let service = SMAppService.agent(plistName: RemoteAgent.plistName)
	var state: String {
		switch service.status {
		case .enabled: return "enabled"
		case .requiresApproval: return "requires_approval"
		case .notRegistered: return "not_registered"
		case .notFound: return "not_found"
		@unknown default: return "not_found"
		}
	}
	func register() throws { try service.register() }
	func unregister() throws { try service.unregister() }
}

enum RemoteAgent {
	static let plistName = "garrick.remote.plist"
	static let reasons = ["signature", "denied", "approval", "not_found", "unavailable", "failed"]

	// The word for an error of Service Management, by its code only (SMErrors.h).
	static func why(_ error: Error) -> String {
		let e = error as NSError
		switch e.code {
		case kSMErrorInvalidSignature: return "signature"
		case kSMErrorLaunchDeniedByUser: return "denied"
		case kSMErrorAuthorizationFailure: return "denied"
		case kSMErrorJobNotFound, kSMErrorJobPlistNotFound, kSMErrorToolNotValid, kSMErrorInvalidPlist: return "not_found"
		case kSMErrorServiceUnavailable: return "unavailable"
		default: return "failed"
		}
	}

	// One verb, one answer. Registered already is registered; unregistered already is unregistered.
	static func answer(_ verb: String, _ service: RemoteAgentService) -> [String: Any] {
		switch verb {
		case "status":
			return ["ok": true, "state": service.state]
		case "register":
			if service.state == "enabled" { return ["ok": true, "state": "enabled"] }
			do { try service.register() } catch {
				let w = why(error)
				if (error as NSError).code != kSMErrorAlreadyRegistered { return ["ok": false, "why": w] }
			}
			// A registration the person must still allow in System Settings is not running: the start-up file stays the way it starts.
			if service.state == "requires_approval" { return ["ok": false, "why": "approval"] }
			// Anything but enabled did not take (0.95.0: not_found after Pause and Resume): say so, so the start-up file starts the service.
			if service.state != "enabled" { return ["ok": false, "why": "not_found"] }
			return ["ok": true, "state": "enabled"]
		case "unregister":
			if service.state == "not_registered" || service.state == "not_found" { return ["ok": true, "state": service.state] }
			do { try service.unregister() } catch {
				if (error as NSError).code == kSMErrorJobNotFound { return ["ok": true, "state": "not_registered"] }
				return ["ok": false, "why": why(error)]
			}
			return ["ok": true, "state": service.state]
		default:
			return ["ok": false, "why": "failed"]
		}
	}

	// `--remote-agent VERB`, from the command line: the answer on stdout, and the exit code 0 when it is ok.
	static func main(_ args: [String], _ service: RemoteAgentService? = nil) -> Int32 {
		let verb = args.first ?? ""
		var said: [String: Any]
		if let service { said = answer(verb, service) }
		else if #available(macOS 13, *) { said = answer(verb, SystemRemoteAgent()) }
		else { said = ["ok": false, "why": "unavailable"] }
		if let data = try? JSONSerialization.data(withJSONObject: said, options: [.sortedKeys]), let text = String(data: data, encoding: .utf8) {
			FileHandle.standardOutput.write((text + "\n").data(using: .utf8)!)
		}
		return said["ok"] as? Bool == true ? 0 : 1
	}
}
