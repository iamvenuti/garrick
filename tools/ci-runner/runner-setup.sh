#!/bin/bash
# runner-setup.sh: the self-hosted macOS runner for iamvenuti/garrick (#954), on this Mac.
# Run it as root. From an account that is not an administrator, run it through an administrator account and set GH_AS
# to the account gh is signed in with, so the script fetches the token itself:
#
#   su <admin> -c "sudo GH_AS=<account> bash /path/to/tools/ci-runner/runner-setup.sh"
#
# It makes a hidden standard account, garrick-ci, with a random password nobody keeps; installs the GitHub Actions
# runner in that account's home; registers it with the label garrick-mac; and starts it as a LaunchDaemon that runs
# under garrick-ci. Before each job, job-check.sh (beside this file) refuses any job that is not a release-* pull request
# of this repository or a push to main. Each job's work folder is emptied when the job ends. Both scripts are copied to
# /Library/GarrickCI, owned by root. A job that passed the check still runs as garrick-ci, which owns the runner's own
# files and can change what names those scripts (tools/ci-runner/README.md). Safe to run again: a registered runner
# stays registered.
# Nothing runs as the maintainer or as root after setup.
# To remove it all: the same command with --remove at the end.
set -euo pipefail
U=garrick-ci; H=/Users/$U; R=$H/actions-runner; VER=2.339.1; LABEL=garrick-mac; REPO=iamvenuti/garrick
# GitHub's published SHA-256 of actions-runner-osx-arm64-$VER.tar.gz: change it with VER.
SHA=7858ee3f0b31047857e4d2a5ab1858ac57dc585152033cc3c806434376826962
HOOKS=/Library/GarrickCI; HERE=$(cd "$(dirname "$0")" && pwd)
PLIST=/Library/LaunchDaemons/com.github.actions.garrick-ci.plist
[ "$(id -u)" = 0 ] || { echo "Run it with sudo."; exit 1; }
# The token: from standard input when it is piped in, otherwise fetched here as GH_AS (the account gh is signed in
# with), so nothing has to pass through su's or sudo's own standard input. It is never printed or written to a file.
TOKEN=""; NEED=yes
[ "${1:-}" != --remove ] && [ -f "$R/.runner" ] && NEED=no      # registered already: no token is needed
[ "${1:-}" = --remove ] && [ ! -f "$R/.runner" ] && NEED=no     # never registered: nothing to unregister
if [ $NEED = yes ] && [ ! -t 0 ]; then read -r TOKEN || true; fi
if [ $NEED = yes ] && [ -z "$TOKEN" ] && [ -n "${GH_AS:-}" ]; then
  KIND=registration-token; [ "${1:-}" = --remove ] && KIND=remove-token
  TOKEN=$(sudo -u "$GH_AS" -H /opt/homebrew/bin/gh api -X POST "repos/$REPO/actions/runners/$KIND" --jq .token)
fi
[ $NEED = no ] || [ -n "${TOKEN:-}" ] || { echo "No token: pipe one in, or set GH_AS to the account gh is signed in with."; exit 1; }

if [ "${1:-}" = --remove ]; then
  launchctl bootout system "$PLIST" 2>/dev/null || true
  # The token goes in through standard input and the environment: every account on the Mac can read a command's arguments.
  if [ -x "$R/config.sh" ] && [ -f "$R/.runner" ]; then
    if ! printf '%s\n' "$TOKEN" | sudo -u $U -H bash -c 'read -r ACTIONS_RUNNER_INPUT_TOKEN; export ACTIONS_RUNNER_INPUT_TOKEN; cd "$1" && ./config.sh remove' _ "$R"; then
      echo "The runner is still registered, and its service is stopped. Nothing else was removed: run this again."
      exit 1
    fi
  fi
  rm -f "$PLIST"; rm -rf "$HOOKS"
  sysadminctl -deleteUser $U
  echo "Removed the runner and the $U account."; exit 0
fi

# 1. The account: standard (not admin), hidden from the login window, a password nobody keeps.
if ! id $U >/dev/null 2>&1; then
  sysadminctl -addUser $U -fullName "Garrick CI" -password "$(openssl rand -base64 30)" -home $H
  createhomedir -c -u $U >/dev/null
  dscl . create /Users/$U IsHidden 1
fi
chmod 700 $H

# The two job scripts, root's own.
[ -f "$HERE/job-check.sh" ] || { echo "job-check.sh is not beside this script."; exit 1; }
install -d -o root -g wheel -m 755 "$HOOKS"
install -o root -g wheel -m 755 "$HERE/job-check.sh" "$HOOKS/job-check.sh"
cat > "$HOOKS/job-done.sh" <<'DONE'
#!/bin/bash
# When a job ends: empty its work folder, keep the tool cache.
# Something that cannot be deleted does not turn a green job red.
W="${RUNNER_WORKSPACE:-}"; case "$W" in "$HOME"/actions-runner/_work/*) find "$W" -mindepth 1 -maxdepth 1 -exec rm -rf {} + || true ;; esac
rm -rf "$HOME"/actions-runner/_work/_temp/* 2>/dev/null || true
DONE
chown root:wheel "$HOOKS/job-done.sh"; chmod 755 "$HOOKS/job-done.sh"

# 2. The runner, in its home, as that account.
sudo -u $U -H bash -s "$VER" "$R" "$HOOKS" "$SHA" <<'AS_RUNNER'
set -euo pipefail; VER=$1; R=$2; HOOKS=$3; SHA=$4
mkdir -p "$R"; cd "$R"
if [ ! -x ./config.sh ]; then
  curl -fsSL -o runner.tgz "https://github.com/actions/runner/releases/download/v$VER/actions-runner-osx-arm64-$VER.tar.gz"
  echo "$SHA  runner.tgz" | shasum -a 256 -c - || { rm -f runner.tgz; echo "The runner archive is not the published one."; exit 1; }
  tar xzf runner.tgz && rm runner.tgz
fi
# npm installs into this account's own folder, never /opt/homebrew, which belongs to another account.
mkdir -p "$HOME/.npm-global"
# setup-python's macOS builds install into /Users/runner unless AGENT_TOOLSDIRECTORY says otherwise.
printf 'NPM_CONFIG_PREFIX=%s\nACTIONS_RUNNER_HOOK_JOB_STARTED=%s\nACTIONS_RUNNER_HOOK_JOB_COMPLETED=%s\nAGENT_TOOLSDIRECTORY=%s\n' "$HOME/.npm-global" "$HOOKS/job-check.sh" "$HOOKS/job-done.sh" "$R/_work/_tool" > .env
rm -f job-done.sh      # the first install kept it here
AS_RUNNER
# The token goes in through standard input and the environment, never as an argument. The name is shown on every job's
# page of a public repository, so it is not the Mac's own.
[ $NEED = no ] || printf '%s\n' "$TOKEN" | sudo -u $U -H bash -c 'read -r ACTIONS_RUNNER_INPUT_TOKEN; export ACTIONS_RUNNER_INPUT_TOKEN; cd "$1" && ./config.sh --unattended --replace --url "https://github.com/$2" --name garrick-ci --labels "$3" --work _work' _ "$R" "$REPO" "$LABEL"

# 3. The service: a LaunchDaemon under garrick-ci, started now and at every boot.
cat > "$PLIST" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>com.github.actions.garrick-ci</string>
  <key>UserName</key><string>$U</string>
  <key>WorkingDirectory</key><string>$R</string>
  <key>ProgramArguments</key><array><string>$R/run.sh</string></array>
  <key>EnvironmentVariables</key><dict><key>HOME</key><string>$H</string><key>PATH</key><string>/usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin</string></dict>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>ProcessType</key><string>Interactive</string>
  <key>StandardOutPath</key><string>$R/runner.log</string>
  <key>StandardErrorPath</key><string>$R/runner.log</string>
</dict></plist>
PL
chmod 644 "$PLIST"; chown root:wheel "$PLIST"
launchctl bootout system "$PLIST" 2>/dev/null || true
for _ in $(seq 30); do launchctl print system/com.github.actions.garrick-ci >/dev/null 2>&1 || break; sleep 1; done
launchctl bootstrap system "$PLIST"
echo "Runner registered, label $LABEL, running as $U. The job check is on."
