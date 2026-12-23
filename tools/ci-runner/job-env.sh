#!/bin/bash
# For a job on the Mac's own runner (#954). The runner's account has no git identity, no /etc/gitconfig, no sudo and no
# login session, so the job makes what it needs under RUNNER_TEMP and names it in GITHUB_ENV for the later steps.
# A hosted runner has all of this: the workflows run this only where runner.environment is self-hosted.
set -euo pipefail
: "${RUNNER_TEMP:?}" "${GITHUB_ENV:?}" "${GITHUB_PATH:?}"

# node, npm and npx: a runner installed before the setup named them has only the system folders on its PATH (a newer
# one has Homebrew after them). Links to the three, put first, and a global folder of this job's own, so what a job
# installs with npm is not on the next job's PATH.
nodes=""
for dir in ${CI_NODE_DIRS:-/opt/homebrew/bin /usr/local/bin}; do
  if [ -x "$dir/node" ] && [ -x "$dir/npm" ] && [ -x "$dir/npx" ]; then nodes="$dir"; break; fi
done
if [ -z "$nodes" ]; then
  echo "Node is missing on this runner: no node, npm and npx in /opt/homebrew/bin or /usr/local/bin."
  exit 1
fi
mkdir -p "$RUNNER_TEMP/node-bin" "$RUNNER_TEMP/npm/bin"
for tool in node npm npx; do ln -sf "$nodes/$tool" "$RUNNER_TEMP/node-bin/$tool"; done
printf '%s\n' "$RUNNER_TEMP/node-bin" "$RUNNER_TEMP/npm/bin" >> "$GITHUB_PATH"

# A git identity in git's system file, so a test that points HOME at a temporary folder still has it.
conf="$RUNNER_TEMP/gitconfig-system"
rm -f "$conf"
git config --file "$conf" user.name "CI"
git config --file "$conf" user.email "ci@example.invalid"
git config --file "$conf" init.defaultBranch main

# As on a hosted runner: a UTF-8 locale and a temporary folder of the account's own. What pip, npm and uv's Python
# install goes under RUNNER_TEMP, which the runner empties when the job ends; uv's cache and the tool cache stay.
{
  echo "GIT_CONFIG_SYSTEM=$conf"
  echo "LANG=en_US.UTF-8"
  echo "TMPDIR=$(getconf DARWIN_USER_TEMP_DIR)"
  echo "PIP_CACHE_DIR=$RUNNER_TEMP/pip-cache"
  echo "NPM_CONFIG_PREFIX=$RUNNER_TEMP/npm"
  echo "NPM_CONFIG_CACHE=$RUNNER_TEMP/npm-cache"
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
while IFS= read -r sdk; do
  [ -d "$sdk" ] && [ ! -L "$sdk" ] || continue
  if SDKROOT="$sdk" xcrun swiftc -typecheck "$probe" >/dev/null 2>&1; then
    echo "SDKROOT=$sdk" >> "$GITHUB_ENV"
    echo "The default SDK cannot build SwiftUI: SDKROOT is $sdk."
    exit 0
  fi
done < <(printf '%s\n' "$sdks"/MacOSX[0-9]*.sdk | sort -rV)
echo "No SDK here builds SwiftUI: the Swift steps will say why."
