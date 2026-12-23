# The CI runner on the maintainer's Mac

For whoever maintains the repository (#954). It is not part of the installed Guide.

A release pull request's macOS jobs can wait more than an hour for one of GitHub's runners. With the repository variable `MAC_RUNNER` set, they run on a self-hosted runner on the maintainer's Mac instead.

## What it is

- A GitHub Actions runner registered to this repository, label `garrick-mac`, running as the hidden standard account `garrick-ci`: no administrator rights, no `sudo`, no login session, and no access to the maintainer's home folder.
- A LaunchDaemon, `com.github.actions.garrick-ci`, starts it at boot. It stays registered between jobs. Each job's work folder is emptied when the job ends.
- Two scripts in `/Library/GarrickCI`, owned by root so a job cannot change them: `job-check.sh` runs before every job, `job-done.sh` after it. Both are installed by `tools/ci-runner/runner-setup.sh`.

## What it accepts and refuses

`job-check.sh` reads the event GitHub sends with the job (a workflow cannot change it) and lets through two things only:

- a pull request whose head repository is this one and whose branch starts with `release-`;
- a push to `main`.

Everything else is refused and the job fails before its first step: a fork's pull request whatever its branch is called, a branch pull request, a manual run, a tag, and an event it cannot read. A fork's job can ask for the label, because a fork's pull request runs its own copy of the workflow file, so the label keeps nothing out. The check on the runner does. Approval for fork workflows from every outside contributor stays on in the repository's settings as a second stop.

## What the `MAC_RUNNER` switch does

In *Settings, Secrets and variables, Actions, Variables*, `MAC_RUNNER` is `garrick-mac` or empty.

- **Set:** the macOS jobs of a `release-*` pull request from this repository, and of a push to `main`, ask for that label.
- **Empty:** every macOS job runs on GitHub's `macos-latest`. So does every other event, whatever the variable holds, and a manual run.

It is a switch, with no automatic fallback: with the Mac off and the variable set, the jobs wait. Empty it, then re-run them. Releases are built on that Mac, so a release is not usually waiting while it is off.

A job on this runner gets what a hosted one already has from `tools/ci-runner/job-env.sh`: a git identity (in a file named by `GIT_CONFIG_SYSTEM`), a locale, a temporary folder, and an SDK that builds SwiftUI when the newest one does not. Python comes from uv (`tools/ci-runner/python-from-uv.sh`), because `actions/setup-python` cannot install there.

## Install

Run as root, from an administrator account if yours is not one. `GH_AS` is the account that is signed in to `gh` and may administer the repository:

```sh
su <admin> -c "sudo GH_AS=<account> bash /path/to/tools/ci-runner/runner-setup.sh"
```

It is safe to run again. A registered runner stays registered.

## Check

- *Settings, Actions, Runners* shows the runner online, or `gh api repos/iamvenuti/garrick/actions/runners --jq '.runners[] | [.name, .status]'`.
- `sudo launchctl print system/com.github.actions.garrick-ci` shows the service. Its log is `/Users/garrick-ci/actions-runner/runner.log`.
- `cmp tools/ci-runner/job-check.sh /Library/GarrickCI/job-check.sh` prints nothing when the installed check is the one in the repository.

## Stop and start

```sh
sudo launchctl bootout system /Library/LaunchDaemons/com.github.actions.garrick-ci.plist
sudo launchctl bootstrap system /Library/LaunchDaemons/com.github.actions.garrick-ci.plist
```

Empty `MAC_RUNNER` before you stop it, or release jobs wait for it.

## Remove

```sh
su <admin> -c "sudo GH_AS=<account> bash /path/to/tools/ci-runner/runner-setup.sh --remove"
```

It stops the service, removes the scripts in `/Library/GarrickCI`, unregisters the runner and deletes the `garrick-ci` account. Empty `MAC_RUNNER` too.
