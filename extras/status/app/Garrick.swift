// Garrick.app: the status page in a window of its own, for the Dock
// and the app launcher. It shows System/generated/status.html and nothing else,
// so the page is still made in one place, status.py. Built by make-app.sh,
// which writes the workspace, the Python to run and status.py's flags into
// Info.plist.
//
// What it adds to a browser, and only that:
//   - it rebuilds the page when the read helper (live.py) says something it read has changed; with no helper running, when it is
//     over 30 minutes old, at launch and whenever the app comes forward. It reloads whenever the page is rewritten, by itself, a
//     schedule or a terminal;
//   - it answers the page's buttons: Copy puts the text on the clipboard,
//     Rebuild now runs status.py, and Open in cmux opens a cmux tab in a
//     project's or thread's folder. The page offers Open in cmux only where
//     cmux was installed when it was built; the app checks again on the click;
//   - it gives the page each app's icon, so a card's ways to open a note
//     show as the icons its menu bar draws, where a browser shows words;
//   - every link the page holds to a file of this workspace opens as a row
//     does when it is a project's hub or a thread's note, and otherwise in the
//     app macOS uses for it, a folder in Finder; a link that leads out of the
//     workspace, or through a symlink, opens nothing (#318). The web goes to
//     the browser;
//   - Add your own work opens macOS's folder picker, which grants the app
//     access to the folder picked, and hands it to page_action.py (#182);
//   - Save a copy, on an earlier version of a work's file, opens macOS's
//     Save panel and hands the place chosen to page_action.py (#189);
//   - an icon in the menu bar listing the live
//     threads of the zone the graph shows, each opening a session, with a red
//     dot when the Status tab has one, and Keep awake: for a time, until
//     turned off, or while an assistant is working (agents_working.py). Settings › Opening work switches it on,
//     opens the app at login and sets a hotkey for the menu; the app keeps
//     those three in its own defaults, as it keeps the menu between launches.
//     A field at the top of the menu finds a project or thread, and only finds;
//   - instead of the icon, the same menu as a panel that slides out from the
//     left or right edge of the screen, or down from under the notch, when the
//     pointer rests there or the hotkey is pressed (Settings › Opening work › Shows as);
//     its projects start folded, and it remembers the ones you unfold;
//   - with Ask on (Settings › Ask › Answer in the Ask box, on unless switched off), the window the Ask hotkey opens from any app
//     (⌘G until Settings sets another) answers a request in plain words through
//     ask.py, beside status.py, and runs what it proposes; it is the one place
//     that asks, and the fields of the menu and the panel only find (#310).
//     The window is one, kept: Escape
//     hides it, and its exchange stays until New conversation or quit, with
//     Stop while a request runs. Once the box has opened, it can
//     start dictation (Settings › Then start dictation): macOS's own, or
//     another tool's, by pressing its key;
// Each time it fills the menu or the panel it leaves garrick-app-menu.json in
// the jobs folder: what it had to fill them with, in counts and zone names.
// Nothing here changes a file in the workspace, as nothing on the page does,
// except through page_action.py and ask.py.
import AppKit
import Carbon.HIToolbox
import IOKit.pwr_mgt
import ServiceManagement
import SwiftUI
import UniformTypeIdentifiers
import UserNotifications
import WebKit

// Remote access's launch agent (#848): `Garrick --remote-agent VERB` answers one JSON line and exits before anything of the app starts
// (AppRemoteAgent.swift). remote access's launchagent.py runs it, and only for an app that carries the agent.
if CommandLine.arguments.count > 2, CommandLine.arguments[1] == "--remote-agent" { exit(RemoteAgent.main(Array(CommandLine.arguments.dropFirst(2)))) }

let info = Bundle.main.infoDictionary ?? [:]

let workspace = URL(fileURLWithPath: info["GarrickWorkspace"] as? String ?? NSHomeDirectory() + "/Garrick", isDirectory: true)

let generated = workspace.appendingPathComponent("System/generated", isDirectory: true)

let page = generated.appendingPathComponent("status.html")

let builder = URL(fileURLWithPath: info["GarrickStatusScript"] as? String ?? workspace.path + "/System/status/status.py")

let python = info["GarrickPython"] as? String ?? "/usr/bin/python3"

let flags = info["GarrickStatusArgs"] as? [String] ?? []

// The token a garrick://open link must carry: random per build, put in Info.plist by
// make-app.sh. Without one, every link is refused, so a bare build opens nothing.
let linkToken = info["GarrickLinkToken"] as? String ?? ""

let finderId = info["GarrickFinderId"] as? String ?? ""   // the Finder extension's bundle identifier

let cmuxBundle = "com.cmuxterm.app"

let claudeBundle = "com.anthropic.claudefordesktop"

let codexBundle = "com.openai.codex"

// A Claude that is not running drops a deep link while its window is still
// loading, so a cold Claude is started and the link waits for the window.
// Claude's own log writes `boot: done` once the window has loaded; where that
// log cannot be read, the fixed delay stands in and the link goes anyway.
let claudeLog = URL(fileURLWithPath: NSHomeDirectory() + "/Library/Logs/Claude/main.log")

let claudeReadyMark = "boot: done"

let claudeReadyPoll: TimeInterval = 0.5

let claudeReadyCeiling: TimeInterval = 40

let claudeReadySettle: TimeInterval = 1

let claudeReadyFallback: TimeInterval = 15

// The jobs extra's folder, as agent.py's jobs_dir() finds it, and what the app
// leaves there each time it fills its menu or panel: counts and zone names,
// never a note's content, for a menu that lists less than the page holds.
let jobsDir = URL(fileURLWithPath: ProcessInfo.processInfo.environment["GARRICK_JOBS_DIR"].map { NSString(string: $0).expandingTildeInPath }
	?? NSHomeDirectory() + "/Library/Logs/garrick-jobs", isDirectory: true)

let menuReport = jobsDir.appendingPathComponent("garrick-app-menu.json")

// --check loads the page out of sight, acts on nothing, prints what it found
// and quits: the test that the page loads, sees the app and is answered.
// --drive FOLDER is the app cases' own switch (tools/app_check.py): the same quiet as --check, a window that stays, and
// the page's rebuilds and reloads as they are. It reads one JSON command per line on stdin and answers on stdout; it
// opens no port and needs no permission. It exists only in a build with a scratch identity (make-app.sh --scratch, whose
// bundle identifier ends in .scratch): in the installed app, or any other build, the argument does nothing at all.
let driving = CommandLine.arguments.contains("--drive") && (info["CFBundleIdentifier"] as? String ?? "").hasSuffix(".scratch")

let checking = CommandLine.arguments.contains("--check") || driving

// N3 (0.96.0): a driven app started on a workspace with no page builds none, whatever a reply or a document asks: the cases with no page read only
// what the helper and the app hold, and a build that landed in one of them, or in the next, would race it. Fixed at the start, never changed.
let drivenNoPage = driving && !FileManager.default.fileExists(atPath: page.path)

// What the app keeps between launches, in its own defaults: the three menu bar
// settings, the menu as the page last gave it, and whether the window was open.
let defaults = UserDefaults.standard

let kMenuBar = "menuBar", kHotkey = "hotkey", kMenu = "menu", kWindowShown = "windowShown"

// The Ask box's hotkey: a key as the page records it, an empty
// one for none, or, never set, ⌘G, unless ⌘G is the menu's hotkey.
let kAskHotkey = "askHotkey"

let askDefault: [String: Any] = ["code": "KeyG", "mods": ["cmd"], "label": "⌘G"]

// What the Ask box does once it has opened with the cursor in its field
// (Settings › Then start dictation): nothing; macOS Dictation; or the key another
// dictation tool listens for, Fn once, Fn twice, or a shortcut recorded as the
// hotkeys are. Only a key needs the Accessibility permission, to post the press.
let kDictation = "askDictation", kDictationKey = "askDictationKey"

// The panel's projects whose threads you unfolded, by row: every other one starts folded.
let kPanelOpen = "panelUnfolded"

// Where the menu shows: unset or "icon" in the menu bar, or a panel from an edge.
let kStyle = "menuStyle"

// Keep awake: only the agent-driven mode outlives a quit, since a forgotten
// "until turned off" should not come back at login; and whether the display stays on too.
let kAwakeWorking = "awakeWhileWorking", kAwakeDisplay = "awakeDisplay"

// agents_working.py, beside status.py: exit 0 when an assistant is mid-turn, 1 when none is, 2 when it cannot tell.
let agentsCheck = builder.deletingLastPathComponent().appendingPathComponent("agents_working.py")

// desk.py, in the cmux extra beside the status folder: `focus --session ID` brings a cmux tab forward (#474).
let deskScript = builder.deletingLastPathComponent().deletingLastPathComponent().appendingPathComponent("cmux/desk.py")

// ask.py, beside status.py: a warm assistant session that answers a request and acts on it.
let asker = builder.deletingLastPathComponent().appendingPathComponent("ask.py")

// Settings › Ask › Answer in the Ask box, `"ask": false` in the workspace's settings: Ask is on
// unless the file says false (a missing or unreadable file leaves it on, as ask.py's flag_on() does).
// The flags file is not read. Read at each use, so switching it on or off needs no restart.
let settingsFile = workspace.appendingPathComponent("System/garrick-settings.json")

// Set once the notice about the Ask hotkey has been shown, in the app's own defaults.
let kAskKeyTold = "askKeyTold"

let askHint = "Ask Garrick: open, park, wake, add a line, what's open…"

// The Ask window's size and its text size (#309), kept in the app's own defaults,
// never the workspace: the width, the height it has once grown for an answer, and
// the exchange's text size in points. ⌘+ and ⌘− step through askTextSizes, ⌘0
// goes back to askTextDefault; the field is askFieldExtra points larger, and
// the sources under an answer, with their numbered links, one point smaller.
let kAskWidth = "askWidth", kAskHeight = "askHeight", kAskTextSize = "askTextSize"

let askTextSizes: [CGFloat] = [11, 12, 13, 15, 17, 19, 22, 25, 28]

let askTextDefault: CGFloat = 15

let askFieldExtra: CGFloat = 5

let askWidthDefault: CGFloat = 620, askWidthLeast: CGFloat = 400

let askLogDefault: CGFloat = 320    // the exchange's height the first time the window grows

// Above the turn a wall reset came with (#261, slice C sends it as "reset": "wall"): the earlier
// exchange stays on screen, and nothing of it reaches the new session.
let askAfresh = "———  The assistant started afresh here. What is above is on screen only.  ———"

// Under the turn after which ask.py renewed the session by its size (#261, slice E, "refreshed": true):
// the answer stays on screen, and the assistant no longer holds what came before.
let askRefreshed = "Conversation refreshed"

let didNotFinish = "This did not finish."

// The zone the Ask window answers in (#317), its selector's, kept in the app's own defaults and never in the
// workspace: a question about meetings or a thread is answered inside one zone, the one its names live in or
// this one. Changing it starts a new conversation, with the divider a wall reset draws.
let kAskZone = "askZone"

// How the Ask box closes (#411), from Settings › Ask › Ask hotkey, kept in the app's own defaults: "escape"
// (the default), "click" (a mouse-down outside the window) or "both". Never none: one way always stays on.
let kAskClose = "askClose"

// Each zone's colour from Settings › Zones, cmux's sixteen names, as status.py's ZONE_COLOURS inks them: on a
// light ground, then on a dark one. A zone's button in "Which zone?" takes its colour (#317). A test holds the two
// tables together.
let askZoneInks: [String: (String, String)] = [
	"Red": ("#C0392B", "#E9A39B"), "Crimson": ("#922B21", "#E1857C"), "Orange": ("#A04000", "#ED9960"),
	"Amber": ("#7D6608", "#D6B018"), "Olive": ("#4A5C18", "#8EB12E"), "Green": ("#196F3D", "#2DC86E"),
	"Teal": ("#006B6B", "#15C1C1"), "Aqua": ("#0E6B8C", "#3FBDEA"), "Blue": ("#1565C0", "#82B6F1"),
	"Navy": ("#1A5276", "#50A3D9"), "Indigo": ("#283593", "#7380D9"), "Purple": ("#6A1B9A", "#BB74E7"),
	"Magenta": ("#AD1457", "#F187B6"), "Rose": ("#880E4F", "#ED5CA9"), "Brown": ("#7B3F00", "#E6851F"),
	"Charcoal": ("#3E4B5E", "#8798B0"),
]

// The link a cited record carries in the exchange: the turn and the source, never a path (#261, slice D).
let askSourceLink = "garrick-ask-source:"

// The link "And N more" carries under an actions list: the turn alone, whose reply holds the rest (#329).
let askMoreLink = "garrick-ask-more:"

// A failed turn says one plain sentence (page_action.py's FAILURES, as the reply's "plain"), the one next step, and the tool's own
// words under Details, closed until clicked (#511). These two rows are the ones Ask says for what happens before ask.py answers:
// it could not be run, or it ended with no reply. They are the table's rows "ask-start" and "ask-stopped", and a test holds them.
// The window's subtitle when a rebuild failed or could not start (#511): the page shown is the last good one, so say it may be old.
let pageDidNotRebuild = "This page did not rebuild, so it may be old."

// The window's subtitle while a newer page waits for the page on show to have nothing to lose (V1).
let pageWaiting = "A newer page is waiting"

// The same, once a refused action has shown the page on show is old and typed text keeps it from loading (S4).
let pageWaitingHint = "A newer page is waiting. Choose Reload to see it."

let askDetailLink = "garrick-ask-details:"

let askTryLink = "garrick-ask-again:"

let askNoStart: [String: Any] = ["code": "ask-start", "say": "Ask did not start.", "next": "Try again"]

let askNoAnswer: [String: Any] = ["code": "ask-stopped", "say": "Ask stopped before it answered.", "next": "Show why"]

let askNoReply: [String: Any] = ["code": "ask-silent", "say": "Ask has not answered yet, and it may still finish.", "next": "Show why"]

// What the red dot on the mark means, said where the dot cannot be seen: its tooltip and its label.
let troubleSaid = "Something on the Status tab failed"

// Seconds the app waits for ask.py: longer than ask.py waits for its server
// (ASK_WAIT), so its own message comes first; past it, the request is let go.
// Both cover the slowest request the box can make, an action that commits and
// waits for the zone's wall check among them, because a box that gives up
// while that commit runs used to invite the retry that added the line twice
// (#92). A test holds this against ask.py's ASK_WAIT.
let askWait = 510.0

// Seconds between the app's `keep`s to ask.py (#261): the session starts with
// the app and is started again if it dies. ask.py's LEASE outlasts two of
// them, so a quit the app never heard of (a crash, a force quit) stops the
// server within LEASE; a test holds the two apart.
let askKeepEvery = 120.0

// Settings › Opening work, from the choices the workspace keeps, as
// status.py's shared_launchers() reads them (garrick_lib's PREFERENCES_FILE,
// committed with the workspace): {name: true or false}, a name left out being
// on, or a list of those on. Nothing saved, or nothing that reads: every way is on.
// 0.79.0's two rows for Claude or Codex are read as one (#682): a file that
// holds the old key has the app on when either is on (prefs.py's launchers_merged).
let mergedLaunchers = ["claude": "claude-new", "codex": "codex-new"]

// What the Finder extension may know (#346): a sandboxed process cannot read this app's defaults or the
// workspace's settings, so the app leaves one empty file for each opener that is switched on in Settings
// and installed, in the folder make-app.sh named in Info.plist. The extension reads whether a file exists
// and nothing else. Written at launch and each time the page tells the app its menu.
let finderState = (info["GarrickFinderState"] as? String).map { URL(fileURLWithPath: $0, isDirectory: true) }

// Left in the menu bar with the window closed, it starts that way again when
// macOS opens it at login. Opened by you, from the Finder, the Dock or
// Spotlight, it shows the window all the same: see applicationDidFinishLaunching.
let startHidden = !checking && defaults.bool(forKey: kMenuBar) && savedMenu() != nil
	&& defaults.object(forKey: kWindowShown) as? Bool == false

// The page names a key by where it sits (KeyboardEvent.code); Carbon by the same place.
let keyCodes: [String: Int] = [
	"KeyA": kVK_ANSI_A, "KeyB": kVK_ANSI_B, "KeyC": kVK_ANSI_C, "KeyD": kVK_ANSI_D, "KeyE": kVK_ANSI_E, "KeyF": kVK_ANSI_F,
	"KeyG": kVK_ANSI_G, "KeyH": kVK_ANSI_H, "KeyI": kVK_ANSI_I, "KeyJ": kVK_ANSI_J, "KeyK": kVK_ANSI_K, "KeyL": kVK_ANSI_L,
	"KeyM": kVK_ANSI_M, "KeyN": kVK_ANSI_N, "KeyO": kVK_ANSI_O, "KeyP": kVK_ANSI_P, "KeyQ": kVK_ANSI_Q, "KeyR": kVK_ANSI_R,
	"KeyS": kVK_ANSI_S, "KeyT": kVK_ANSI_T, "KeyU": kVK_ANSI_U, "KeyV": kVK_ANSI_V, "KeyW": kVK_ANSI_W, "KeyX": kVK_ANSI_X,
	"KeyY": kVK_ANSI_Y, "KeyZ": kVK_ANSI_Z,
	"Digit0": kVK_ANSI_0, "Digit1": kVK_ANSI_1, "Digit2": kVK_ANSI_2, "Digit3": kVK_ANSI_3, "Digit4": kVK_ANSI_4,
	"Digit5": kVK_ANSI_5, "Digit6": kVK_ANSI_6, "Digit7": kVK_ANSI_7, "Digit8": kVK_ANSI_8, "Digit9": kVK_ANSI_9,
	"Minus": kVK_ANSI_Minus, "Equal": kVK_ANSI_Equal, "BracketLeft": kVK_ANSI_LeftBracket, "BracketRight": kVK_ANSI_RightBracket,
	"Backslash": kVK_ANSI_Backslash, "Semicolon": kVK_ANSI_Semicolon, "Quote": kVK_ANSI_Quote, "Comma": kVK_ANSI_Comma,
	"Period": kVK_ANSI_Period, "Slash": kVK_ANSI_Slash, "Backquote": kVK_ANSI_Grave, "Space": kVK_Space,
	"F1": kVK_F1, "F2": kVK_F2, "F3": kVK_F3, "F4": kVK_F4, "F5": kVK_F5, "F6": kVK_F6,
	"F7": kVK_F7, "F8": kVK_F8, "F9": kVK_F9, "F10": kVK_F10, "F11": kVK_F11, "F12": kVK_F12,
]

let app = NSApplication.shared
let delegate = StatusApp()
app.delegate = delegate
// Regular from the start, as Info.plist launches it: made an accessory here and a
// regular app again a moment later, a launch from the Finder or the Dock showed the
// Dock icon, took it away and brought it back before the window. A login launch that
// stays out of sight turns accessory in applicationDidFinishLaunching, the first point
// it can tell a login launch from yours.
app.setActivationPolicy(checking ? .prohibited : .regular)
app.run()
