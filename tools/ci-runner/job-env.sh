#!/bin/bash
# For a job on the Mac's own runner (#954). The runner's account has no git identity, no /etc/gitconfig, no sudo and no
# login session, so the job makes what it needs under RUNNER_TEMP and names it in GITHUB_ENV for the later steps.
# A hosted runner has all of this: the workflows run this only where runner.environment is self-hosted.
set -euo pipefail
: "${RUNNER_TEMP:?}" "${GITHUB_ENV:?}"

# A git identity in git's system file, so a test that points HOME at a temporary folder still has it.
conf="$RUNNER_TEMP/gitconfig-system"
rm -f "$conf"
git config --file "$conf" user.name "CI"
git config --file "$conf" user.email "ci@example.invalid"
git config --file "$conf" init.defaultBranch main

# As on a hosted runner: a UTF-8 locale and a temporary folder of the account's own. What a job downloads goes under
# RUNNER_TEMP, which the runner empties when the job ends.
{
  echo "GIT_CONFIG_SYSTEM=$conf"
  echo "LANG=en_US.UTF-8"
  echo "TMPDIR=$(getconf DARWIN_USER_TEMP_DIR)"
  echo "PIP_CACHE_DIR=$RUNNER_TEMP/pip-cache"
  echo "UV_PYTHON_INSTALL_DIR=$RUNNER_TEMP/uv-python"
} >> "$GITHUB_ENV"

# The newest SDK of the command line tools can lack the plugin SwiftUI's macros need, which the type-check would fail
# on (make-app.sh has the same fallback for a build). Only then is SDKROOT named: the newest real SDK that compiles one.
if ! xcrun --find swiftc >/dev/null 2>&1; then
  echo "No Swift compiler on this runner."
  exit 0
fi
probe="$(mktemp -d "$RUNNER_TEMP/sdk.XXXXXX")/probe.swift"
printf '%s\n' 'import SwiftUI' 'struct Probe: View { @State private var n = 0; var body: some View { Text("\(n)") } }' > "$probe"
if env -u SDKROOT xcrun swiftc -typecheck "$probe" >/dev/null 2>&1; then
  exit 0
fi
sdks="${CI_SDKS_DIR:-$(xcode-select -p)/SDKs}"
for sdk in $(ls -d "$sdks"/MacOSX[0-9]*.sdk 2>/dev/null | sort -rV); do
  [ -L "$sdk" ] && continue
  if SDKROOT="$sdk" xcrun swiftc -typecheck "$probe" >/dev/null 2>&1; then
    echo "SDKROOT=$sdk" >> "$GITHUB_ENV"
    echo "The default SDK cannot build SwiftUI: SDKROOT is $sdk."
    exit 0
  fi
done
echo "No SDK here builds SwiftUI: the Swift steps will say why."
