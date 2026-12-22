#!/bin/bash
# Builds Garrick.app: the status page in a window of its own, for the
# Dock and the app launcher. macOS only. It compiles the files in sources.txt with
# the Xcode command line tools, which a Mac with git and python3 already has,
# and downloads nothing.
#
#   System/status/app/make-app.sh [--workspace FOLDER] [--dest FOLDER] [--scratch] [-- STATUS.PY FLAGS]
#
# --workspace  the workspace (default: GARRICK_WORKSPACE, or the one this
#              script sits in, three folders up)
# --dest       where the app goes (default: ~/Applications)
# --scratch    a build to look at or test: it touches nothing outside --dest.
#              No lsregister, no tccutil, no pluginkit; the app is never made
#              known to macOS. Use it with a --dest of your own, never with the
#              folder the app is installed in.
# After --, --no-graph or --no-cmux: the app hands them to explore.py, which
# keeps them for the nightly run, so Explore draws no graph or leaves cmux
# out of its launchers. No page is built. --obsidian VAULT and --no-obsidian, which
# Garrick before 0.51.0 took, are dropped, so a rebuild with an app's old
# flags stores the rest only (#318).
#
# GARRICK_SWIFT_CACHE, a folder, is for tests and the app cases only; nothing a
# person runs sets it. When it is set, the two compiled binaries are kept there
# under a key: a hash of every file sources.txt names, GarrickFinder.swift, this
# script, the flags, the SDK (path, version and build), macOS's build and
# `swiftc --version`. A build whose key is there
# copies them instead of compiling, and says so; every later step runs as always.
# Only a --scratch build, or one whose HOME is not the account's own, takes it.
# --cache-key prints the key and stops; --cache-check prints off, use or ignore.
#
# GARRICK_KEEP_RUNNING=1, which an update sets, leaves an app that runs from the folder open: the update asks it to
# quit once the new one is in place, and opens that (#906). Without it, this script asks the app to quit itself.
#
# The workspace, the python3 that runs this and the flags go into the app's
# Info.plist, so run this again after moving the workspace or changing them.
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
STATUS="$(cd "$HERE/.." && pwd)/status.py"
WS="${GARRICK_WORKSPACE:-$(cd "$HERE/../../.." && pwd)}"
DEST="$HOME/Applications"
SCRATCH=0
CACHE_KEY_ONLY=0
CACHE_CHECK_ONLY=0
ARGS=()
while [ $# -gt 0 ]; do
  case "$1" in
    --workspace) WS="$2"; shift 2 ;;
    --dest) DEST="$2"; shift 2 ;;
    --scratch) SCRATCH=1; shift ;;
    --cache-key) CACHE_KEY_ONLY=1; shift ;;
    --cache-check) CACHE_CHECK_ONLY=1; shift ;;
    --) shift; ARGS=("$@"); break ;;
    *) echo "make-app: unknown option $1" >&2; exit 64 ;;
  esac
done

[ "$(uname)" = Darwin ] || { echo "make-app: Garrick.app is for macOS." >&2; exit 1; }
WS="$(cd "$WS" 2>/dev/null && pwd)" || { echo "make-app: no such folder." >&2; exit 1; }
[ -f "$WS/System/rules.md" ] && [ -d "$WS/Zones" ] || { echo "make-app: $WS is not a Garrick workspace." >&2; exit 1; }
[ -f "$STATUS" ] || { echo "make-app: status.py is not beside app/." >&2; exit 1; }
xcrun --find swiftc >/dev/null 2>&1 || { echo "make-app: no Swift compiler. Install Apple's command line tools (run xcode-select --install), then try again." >&2; exit 1; }
PY="$(command -v python3)"
# GARRICK_SWIFT_OPT=-Onone builds faster, for a test; nothing else sets it.
OPT=(${GARRICK_SWIFT_OPT:--O})
# The compiled binaries depend on these inputs and nothing else: the sources, this script (the compile
# lines), the flags, the SDK and the compiler. A key that missed one could hand back an old binary.
cache_key() {
  local tools
  tools="arch $(uname -m)
opt ${OPT[*]}
sdkroot ${SDKROOT:-}
sdk $(xcrun --show-sdk-path 2>&1 || true)
sdk-version $(xcrun --show-sdk-version 2>&1 || true)
sdk-build $(xcrun --show-sdk-build-version 2>&1 || true)
macos $(sw_vers -buildVersion 2>&1 || true)
swiftc $(xcrun swiftc --version 2>&1 || true)"
  "$PY" -I - "$HERE" "$tools" <<'PY'
import hashlib, os, sys
here, tools = sys.argv[1], sys.argv[2]
h = hashlib.sha256(b"garrick-swift-cache 1\n" + tools.encode() + b"\n")
with open(os.path.join(here, "sources.txt"), encoding="utf-8") as f:
    names = [n.strip() for n in f.read().splitlines() if n.strip()]
agent = [p for p in ("../../remote/agent/garrick.remote.plist", "../../remote/agent/garrick-remote") if os.path.isfile(os.path.join(here, p))]
for name in ["sources.txt", "make-app.sh", "GarrickFinder.swift", "GarrickShared.swift"] + names + agent:
    with open(os.path.join(here, name), "rb") as f:
        data = f.read()
    h.update(b"file %s %d\n" % (name.encode(), len(data)))
    h.update(data)
print(h.hexdigest())
PY
}
CACHE=""
if [ "$CACHE_KEY_ONLY" = 1 ]; then cache_key; exit 0; fi
# The cache is for test builds only: a --scratch build, or one whose HOME is not the account's own (the tests and the
# app cases each give the build a home of its own). A real install never takes a binary from it, whatever the
# environment holds (L5).
CACHE_USE=off
if [ -n "${GARRICK_SWIFT_CACHE:-}" ]; then
  CACHE_USE=use
  if [ "$SCRATCH" = 0 ]; then
    "$PY" -I - "$HOME" <<'PY' || CACHE_USE=ignore
import os, pwd, sys
own = pwd.getpwuid(os.getuid()).pw_dir
sys.exit(1 if os.path.realpath(sys.argv[1]) == os.path.realpath(own) else 0)
PY
  fi
fi
if [ "$CACHE_CHECK_ONLY" = 1 ]; then echo "$CACHE_USE"; exit 0; fi
if [ "$CACHE_USE" = ignore ]; then
  echo "make-app: GARRICK_SWIFT_CACHE is for test builds; this build is an install, so it compiles the app." >&2
elif [ "$CACHE_USE" = use ]; then
  KEY="$(cache_key)" || { echo "make-app: the build cache's key could not be made." >&2; exit 1; }
  CACHE="$GARRICK_SWIFT_CACHE/$KEY"
fi
# What a garrick:// link must carry to be answered: new with every build, in the
# app's Info.plist and the Finder extension's.
mkdir -p "$DEST"
DEST="$(cd "$DEST" && pwd)"
# The folder where the app tells the extension which openers are on: one empty file each. A scratch
# build keeps it beside itself, so it never answers for the installed app's extension, and the
# extension gets an identifier of its own, so it never takes the installed one's place in macOS's list.
FINDER_STATE="$HOME/Library/Application Support/Garrick/Finder"
APP_ID="local.garrick.status"
EXT_ID="local.garrick.status.finder"
# A scratch app has identifiers of its own throughout: its own defaults, its own requirement (so it never
# matches the installed app's permissions), and it can run beside the installed app.
if [ "$SCRATCH" = 1 ]; then APP_ID="$APP_ID.scratch"; EXT_ID="$EXT_ID.scratch"; FINDER_STATE="$DEST/.finder-state"; fi
TOKEN="$("$PY" -I -c 'import secrets; print(secrets.token_hex(16))')"
# What the app is built from, in Info.plist: the app and check.py compare it with the folder on disk (#933). app_hash.py is the one
# definition. It sits in the workspace's System/tools. Where it cannot be had, the key is empty and the app looks no further.
folder_hash() {
  local tool
  for tool in "$HERE/../../tools/app_hash.py" "$WS/System/tools/app_hash.py"; do
    [ -f "$tool" ] || continue
    "$PY" -I -B "$tool" hash "$HERE" 2>/dev/null || true
    return 0
  done
}
APPHASH="$(folder_hash)"

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
NAME="Garrick.app"
OLDNAME="Garrick's Status.app"   # its name before 0.10.0
BUNDLE="$WORK/$NAME/Contents"
mkdir -p "$BUNDLE/MacOS" "$BUNDLE/Resources"
# Remote access's launch agent (#848): the installed app carries it, so that the app registers it through Service Management and
# Login Items names Garrick, not python3. Its plist goes beside the app's launch agents and its program among the resources; both are
# sealed by the app's signature. A scratch build carries none: nothing of it may ever be registered.
AGENT_SRC="$HERE/../../remote/agent"
if [ "$SCRATCH" = 0 ] && [ -f "$AGENT_SRC/garrick.remote.plist" ] && [ -f "$AGENT_SRC/garrick-remote" ]; then
  mkdir -p "$BUNDLE/Library/LaunchAgents"
  cp "$AGENT_SRC/garrick.remote.plist" "$BUNDLE/Library/LaunchAgents/garrick.remote.plist"
  cp "$AGENT_SRC/garrick-remote" "$BUNDLE/Resources/garrick-remote"
  chmod 755 "$BUNDLE/Resources/garrick-remote"
fi

# The app is every file sources.txt names, one a line: Garrick.swift, which holds the top-level
# code and is built as main.swift, and the files of its concerns beside it, GarrickShared.swift
# among them, which the Finder extension is built from too. install.py and update.py read the same list.
mkdir "$WORK/src"
SOURCES=()
while IFS= read -r NAMEF || [ -n "$NAMEF" ]; do
  [ -n "$NAMEF" ] || continue
  [ -f "$HERE/$NAMEF" ] || { echo "make-app: $NAMEF is in sources.txt and not beside it." >&2; exit 1; }
  if [ "$NAMEF" = Garrick.swift ]; then
    cp "$HERE/$NAMEF" "$WORK/src/main.swift"
    SOURCES+=("$WORK/src/main.swift")
  else
    SOURCES+=("$HERE/$NAMEF")
  fi
done < "$HERE/sources.txt"
compile_app() { xcrun swiftc "${OPT[@]}" -o "$BUNDLE/MacOS/Garrick" "${SOURCES[@]}" 2>"${1:-$WORK/app.log}"; }
# A hit in the build cache (tests only) takes both binaries, the app's and the extension's, from it. Only a
# build whose first compile of each passed with the default SDK is stored, so a fallback is never kept.
HIT=0
STORE=0
if [ -n "$CACHE" ] && [ -f "$CACHE/Garrick" ] && [ -f "$CACHE/GarrickFinder" ]; then
  cp "$CACHE/Garrick" "$BUNDLE/MacOS/Garrick"
  HIT=1
  echo "make-app: the app's binaries are from the build cache $CACHE (GARRICK_SWIFT_CACHE)." >&2
elif compile_app; then
  [ -z "$CACHE" ] || STORE=1
else
  STORE=0
  # The newest SDK of the command line tools can lack the plugin that SwiftUI's macros (@State and the
  # like) need (#759). Only that error is met by trying the older SDKs in the same tools folder, newest
  # first; any other failure is the app's own, and stays one. A SDKROOT the user set is theirs: no fallback.
  # The fallback gives swiftc only a SDKROOT that names a real MacOSX<version>.sdk directly under the
  # tools' SDKs folder, never a link, and the list is read here, not written into this script.
  MACRO_ERROR=0
  grep -q "plugin for module 'SwiftUIMacros' not found" "$WORK/app.log" && MACRO_ERROR=1
  BUILT=0
  if [ "$MACRO_ERROR" = 1 ] && [ -z "${SDKROOT:-}" ]; then
    DEFAULT_SDK="$(xcrun --show-sdk-path 2>/dev/null || true)"
    if [ -n "$DEFAULT_SDK" ]; then
      CANDIDATES="$("$PY" -I - "$DEFAULT_SDK" <<'PY'
import os, re, sys
default = os.path.realpath(sys.argv[1])
folder = os.path.dirname(sys.argv[1].rstrip("/"))
found = []
try:
    if os.path.basename(folder) == "SDKs" and not os.path.islink(folder):
        for name in os.listdir(folder):
            m = re.fullmatch(r"MacOSX(\d+(?:\.\d+)*)\.sdk", name)
            path = os.path.join(folder, name)
            if m and os.path.isdir(path) and not os.path.islink(path) and os.path.realpath(path) != default \
                    and os.path.dirname(os.path.realpath(path)) == os.path.realpath(folder):
                found.append((tuple(int(n) for n in m.group(1).split(".")), path))
except OSError:
    pass
for _, path in sorted(found, reverse=True):
    print(path)
PY
)" || CANDIDATES=""
      while IFS= read -r CAND; do
        [ -n "$CAND" ] || continue
        if SDKROOT="$CAND" compile_app "$WORK/app-candidate.log"; then
          export SDKROOT="$CAND"
          BUILT=1
          echo "make-app: built with the $(basename "$CAND" .sdk) SDK, because the newest one cannot build the app's SwiftUI parts." >&2
          break
        fi
      done <<< "$CANDIDATES"
    fi
  fi
  if [ "$BUILT" = 0 ]; then
    if [ "$MACRO_ERROR" = 1 ]; then
      echo "make-app: This Mac's developer tools cannot build the app's SwiftUI parts. Install a matching Xcode or Command Line Tools, then build again." >&2
    else
      echo "make-app: the app did not build." >&2
    fi
    cat "$WORK/app.log" >&2
    exit 1
  fi
fi

# The icon is Garrick's mark from mark.py, beside status.py (0.98.0: the page
# builder is not loaded for it), on a navy tile on the macOS icon grid; the app
# draws the menu bar's icon itself.
# The bundle identifier is the one the app had as Garrick's Status, so its
# settings carry over. The plist is written by plistlib, so no path or flag
# can break it.
"$PY" -I - "$STATUS" "$WORK" "$WS" "$PY" "$TOKEN" "$APP_ID" "$EXT_ID" "$FINDER_STATE" "$APPHASH" "${ARGS[@]+"${ARGS[@]}"}" <<'PY'
import importlib.util, plistlib, sys
status, work, ws, py, token, app_id, ext_id, state, app_hash, given = sys.argv[1:10] + [sys.argv[10:]]
args, i = [], 0
while i < len(given):                  # the flags gone in 0.51.0 (#318), and --obsidian's vault with it
    if given[i] == "--obsidian":
        i += 2
        continue
    if given[i] != "--no-obsidian" and not given[i].startswith("--obsidian="):
        args.append(given[i])
    i += 1
import os, re, time
# The release this build is of, from the workspace's copy of the release notes, and when it was built: About compares them with the app on disk (#906).
try:
    with open(ws + "/System/garrick-changelog.md", encoding="utf-8") as f:
        version = re.search(r"^## \[v?(\d[^\]]*)\]", f.read(), re.M)
except (OSError, ValueError):
    version = None
spec = importlib.util.spec_from_file_location("garrick_mark", os.path.join(os.path.dirname(status), "mark.py"))
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
open(work + "/icon.svg", "w").write(mod.app_icon())
with open(work + "/Garrick.app/Contents/Info.plist", "wb") as f:
    plistlib.dump({
        "CFBundleIdentifier": app_id, "CFBundleName": "Garrick",
        "CFBundleDisplayName": "Garrick", "CFBundleExecutable": "Garrick",
        "CFBundleIconFile": "AppIcon", "CFBundlePackageType": "APPL",
        "CFBundleShortVersionString": "1.0", "CFBundleVersion": "1", "LSMinimumSystemVersion": "12.0",
        "LSApplicationCategoryType": "public.app-category.productivity", "NSHighResolutionCapable": True,
        "CFBundleURLTypes": [{"CFBundleURLName": "Garrick link", "CFBundleURLSchemes": ["garrick"]}], "GarrickLinkToken": token,
        "GarrickFinderState": state, "GarrickFinderId": ext_id, "GarrickWorkspace": ws, "GarrickStatusScript": status, "GarrickPython": py, "GarrickStatusArgs": args,
        "GarrickVersion": version.group(1) if version else "", "GarrickBuilt": time.time(), "GarrickAppHash": app_hash,
    }, f)
# The Finder extension (#346): a Finder Sync extension, which macOS loads from Contents/PlugIns.
# Its only entitlement is the App Sandbox. It holds the workspace's place, the token a link must
# carry and the folder the app keeps the opener files in, and nothing else of the app's.
with open(work + "/appex-Info.plist", "wb") as f:
    plistlib.dump({
        "CFBundleIdentifier": ext_id, "CFBundleName": "GarrickFinder", "CFBundleDisplayName": "Garrick",
        "CFBundleExecutable": "GarrickFinder", "CFBundlePackageType": "XPC!",
        "CFBundleShortVersionString": "1.0", "CFBundleVersion": "1", "LSMinimumSystemVersion": "12.0",
        "NSExtension": {"NSExtensionPointIdentifier": "com.apple.FinderSync",
                        "NSExtensionPrincipalClass": "GarrickFinder.GarrickFinder"},
        "GarrickWorkspace": ws, "GarrickLinkToken": token, "GarrickFinderState": state,
    }, f)
with open(work + "/appex.entitlements", "wb") as f:
    plistlib.dump({"com.apple.security.app-sandbox": True}, f)
PY
sips -s format png "$WORK/icon.svg" --out "$WORK/icon-1024.png" >/dev/null
ICONSET="$WORK/AppIcon.iconset"
mkdir "$ICONSET"
for s in 16 32 128 256 512; do
  sips -z $s $s "$WORK/icon-1024.png" --out "$ICONSET/icon_${s}x${s}.png" >/dev/null
  sips -z $((s*2)) $((s*2)) "$WORK/icon-1024.png" --out "$ICONSET/icon_${s}x${s}@2x.png" >/dev/null
done
iconutil -c icns "$ICONSET" -o "$BUNDLE/Resources/AppIcon.icns"

# Signed ad hoc, with a requirement that does not change between builds.
# macOS refuses to launch an unsigned app on Apple silicon, and an ad hoc
# signature carries no identity, so by default its designated requirement is
# the build's own cdhash. macOS keeps a permission, such as Accessibility,
# against that requirement, and every rebuild has a new cdhash: the grant
# stopped matching at every update (#361). Naming the bundle identifier as the
# requirement keeps the grant across builds, once it has been made under this
# requirement. The trade-off: ANY ad hoc signed app with the identifier
# local.garrick.status matches the requirement, and so inherits what was
# granted to Garrick. That is acceptable on a Mac whose owner builds the app
# from a workspace they run, and it is not a signature of a publisher.
FIXED_REQ="identifier \"$APP_ID\""
sign() {   # sign FILE IDENTIFIER [ENTITLEMENTS]
  local ent=()
  [ -z "${3:-}" ] || ent=(--entitlements "$3")
  codesign --force --sign - -r="designated => identifier \"$2\"" ${ent[@]+"${ent[@]}"} "$1" 2>/dev/null
}
# The extension is signed first, with its entitlements, then the app that holds it. Its failure to
# build leaves the app without the Finder menu: the app is still worth having.
APPEX="$BUNDLE/PlugIns/GarrickFinder.appex"
mkdir -p "$APPEX/Contents/MacOS"
compile_appex() {
  xcrun swiftc "${OPT[@]}" -application-extension -parse-as-library -module-name GarrickFinder \
     -o "$APPEX/Contents/MacOS/GarrickFinder" "$HERE/GarrickFinder.swift" "$HERE/GarrickShared.swift" \
     -Xlinker -e -Xlinker _NSExtensionMain 2>"$WORK/appex.log"
}
if [ "$HIT" = 1 ]; then
  cp "$CACHE/GarrickFinder" "$APPEX/Contents/MacOS/GarrickFinder"
  APPEX_BUILT=1
elif compile_appex; then
  APPEX_BUILT=1
else
  APPEX_BUILT=0
fi
# Both binaries are stored before either is signed, under a folder of the build's own moved into place whole.
if [ "$STORE" = 1 ] && [ "$APPEX_BUILT" = 1 ] && [ ! -e "$CACHE" ]; then
  if mkdir -p "$GARRICK_SWIFT_CACHE" 2>/dev/null && PART="$(mktemp -d "$GARRICK_SWIFT_CACHE/.part.XXXXXX" 2>/dev/null)"; then
    cp "$BUNDLE/MacOS/Garrick" "$APPEX/Contents/MacOS/GarrickFinder" "$PART/" && mv "$PART" "$CACHE" 2>/dev/null || rm -rf "$PART"
  fi
fi
if [ "$APPEX_BUILT" = 1 ]; then
  cp "$WORK/appex-Info.plist" "$APPEX/Contents/Info.plist"
  # The menu item carries Garrick's icon; a sandboxed extension reads only its own bundle, so it gets a copy.
  mkdir -p "$APPEX/Contents/Resources"
  cp "$BUNDLE/Resources/AppIcon.icns" "$APPEX/Contents/Resources/AppIcon.icns"
  # sign() hides codesign's words, so the signature is checked: an extension that is not signed is not shipped.
  if ! { sign "$APPEX" "$EXT_ID" "$WORK/appex.entitlements" && codesign --verify --strict "$APPEX" 2>/dev/null; }; then
    echo "make-app: the Finder extension did not build, so the app has no Finder menu: its signature failed." >&2
    rm -rf "$BUNDLE/PlugIns"
  fi
else
  echo "make-app: the Finder extension did not build, so the app has no Finder menu." >&2
  head -n 5 "$WORK/appex.log" >&2
  rm -rf "$BUNDLE/PlugIns"
fi
# A sync that lands while this compiles would leave a mixed app stamped with the old hash (#933): where the files changed, the app
# carries no hash, so it counts as older than its code and is built again.
if [ -n "$APPHASH" ] && [ "$(folder_hash)" != "$APPHASH" ]; then
  plutil -replace GarrickAppHash -string "" "$BUNDLE/Info.plist"
  echo "make-app: the app's files changed while it was built, so it is not stamped with what it was built from. Build it again." >&2
fi
sign "$WORK/$NAME" "$APP_ID"

# The requirement an installed app was signed with: empty when it cannot be read.
requirement() { codesign -d -r- "$1" 2>&1 | sed -n 's/^# *//; s/^designated => //p' | head -n 1; }

mkdir -p "$DEST"
RESET=0
# Permissions and the extension list are macOS's, by identifier, not by folder: a build into any other
# --dest would act on the installed app's. So the reset and the extension steps run only for the folders
# the app is installed in, and a build anywhere else says it skipped them.
SYSTEM_STEPS=0
if [ "$SCRATCH" = 0 ]; then
  for HOMEDIR in "$HOME/Applications" /Applications; do
    [ -d "$HOMEDIR" ] && [ "$DEST" = "$(cd "$HOMEDIR" && pwd)" ] && SYSTEM_STEPS=1
  done
  [ "$SYSTEM_STEPS" = 1 ] || echo "make-app: $DEST is not an Applications folder, so the Accessibility reset and the Finder extension steps are skipped." >&2
fi
# Whether the user has the Finder extension switched on, read before this build replaces it. Never
# asked for a scratch build, which touches no election. The menu is on in every install (#860): the
# ways to say off are "finder": false in System/garrick-settings.json, read here as JSON, and the
# switch under Login Items & Extensions, where the app's Settings sends the person, which pluginkit
# answers as a "-" election. A file that does not read counts as off, so a build never switches on
# what it cannot read.
WAS_ON=0
FINDER_OFF=0
if [ "$SYSTEM_STEPS" = 1 ]; then
  ELECTION="$(pluginkit -m -i "$EXT_ID" 2>/dev/null || true)"
  case "$ELECTION" in "+"*|" +"*) WAS_ON=1 ;; "-"*|" -"*) FINDER_OFF=1 ;; esac
  "$PY" -I - "$WS/System/garrick-settings.json" <<'PYOFF' || FINDER_OFF=1
import json, sys
try:
    with open(sys.argv[1], encoding="utf-8") as f:
        saved = json.load(f)
except FileNotFoundError:
    sys.exit(0)
except (OSError, ValueError):
    sys.exit(1)
sys.exit(1 if not isinstance(saved, dict) or saved.get("finder") is False else 0)
PYOFF
fi
# Replace only an earlier build of this app, under either name, never another
# app of that name.
for N in "$NAME" "$OLDNAME"; do
  [ -e "$DEST/$N" ] || continue
  OLD="$(/usr/libexec/PlistBuddy -c 'Print :CFBundleIdentifier' "$DEST/$N/Contents/Info.plist" 2>/dev/null || true)"
  if [ "$OLD" != "$APP_ID" ]; then
    [ "$N" = "$NAME" ] || continue   # another app called Garrick's Status is none of ours
    echo "make-app: $DEST/$N is another app; move it, or pass --dest." >&2; exit 1
  fi
  # Quit it only if it is the copy being replaced that is running, not an installed one elsewhere.
  # The match is anchored: the command line must begin with that path, not merely contain it.
  # An update asks by itself, after the build, so that an open question is never lost (GARRICK_KEEP_RUNNING, #906).
  if [ "${GARRICK_KEEP_RUNNING:-}" != 1 ] && ps -axo command= | awk -v p="$DEST/$N/Contents/MacOS/" 'index($0, p) == 1 { found = 1 } END { exit !found }'; then
    osascript -e 'tell application id "'"$APP_ID"'" to quit' >/dev/null 2>&1 || true
    sleep 1
  fi
  # An earlier build whose requirement is not the fixed one holds a grant that
  # can never match this build, and macOS would not ask again, since an entry
  # for the identifier exists. Reset it, once, in the folder this build
  # replaces and nowhere else. Unreadable: no reset.
  OLDREQ="$(requirement "$DEST/$N")"
  if [ -n "$OLDREQ" ] && [ "$OLDREQ" != "$FIXED_REQ" ]; then RESET=1; fi
  rm -rf "${DEST:?}/$N"
done
mv "$WORK/$NAME" "$DEST/$NAME"
if [ "$SCRATCH" = 0 ]; then
  "${GARRICK_LSREGISTER:-/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister}" -f "$DEST/$NAME" 2>/dev/null || true
  # The new extension is made known to macOS. Finder keeps running the copy it started until the
  # extension is switched off and on, so for a user who had it on it is switched off and on again
  # here. One who had it off is switched on (#860), unless "finder" is false in the settings.
  if [ "$SYSTEM_STEPS" = 1 ] && [ -d "$DEST/$NAME/Contents/PlugIns/GarrickFinder.appex" ]; then
    pluginkit -a "$DEST/$NAME/Contents/PlugIns/GarrickFinder.appex" >/dev/null 2>&1 || true
    if [ "$WAS_ON" = 1 ]; then
      pluginkit -e ignore -i "$EXT_ID" >/dev/null 2>&1 || true
      pluginkit -e use -i "$EXT_ID" >/dev/null 2>&1 || true
    elif [ "$FINDER_OFF" = 0 ]; then
      pluginkit -e use -i "$EXT_ID" >/dev/null 2>&1 || true
    fi
  fi
  if [ "$SYSTEM_STEPS" = 1 ] && [ "$RESET" = 1 ]; then
    # The last time macOS asks: the next permission is kept across builds.
    tccutil reset Accessibility "$APP_ID" >/dev/null 2>&1 || true
    echo "make-app: Accessibility was reset for Garrick once; allow it again when macOS asks." >&2
  fi
fi
echo "$DEST/$NAME"
