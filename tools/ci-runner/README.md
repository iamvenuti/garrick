# The CI runner on the maintainer's Mac

For whoever maintains the repository (#954). It is not part of the installed Guide.

A release pull request's macOS jobs can wait more than an hour for one of GitHub's runners. With the repository variable `MAC_RUNNER` set, they run on a self-hosted runner on the maintainer's Mac instead.

## What it is

- A GitHub Actions runner registered to this repository, label `garrick-mac`, running as the hidden standard account `garrick-ci`: no administrator rights, no `sudo`, no login session, and no access to the maintainer's home folder.
- A LaunchDaemon, `com.github.actions.garrick-ci`, starts it at boot. It stays registered between jobs. Each job's work folder is emptied when the job ends.
- Two scripts in `/Library/GarrickCI`, owned by root: `job-check.sh` runs before every job, `job-done.sh` after it. Both are installed by `tools/ci-runner/runner-setup.sh`.
- What a job can change: the check keeps out a job that never passes it. A job that passed it runs as `garrick-ci`, which owns the runner's program files, the file that names the two scripts, the runner's credentials and its caches, so a hostile one could turn the check off for the jobs after it. It cannot reach the maintainer's home folder.

## What it accepts and refuses

`job-check.sh` reads the event GitHub sends with the job (a workflow cannot change it) and lets through two things only:

- a pull request whose head repository is this one and whose branch starts with `release-`;
- a push to `main`.

Everything else is refused: a fork's pull request whatever its branch is called, a branch pull request, a manual run, a tag, and an event it cannot read. A refusal stops the runner's worker process, so no step of the job runs and the job is marked failed. Failing the check alone would not be enough: a step marked `if: always()` and an action's `pre:` step run after a failed hook.

A fork's job can ask for the label, because a fork's pull request runs its own copy of the workflow file, so the label keeps nothing out. The check on the runner does, once the installed copy is the one in this repository (see *Check*). Approval for fork workflows from every outside contributor stays on in the repository's settings: nothing of a fork's runs before someone has read it and approved it. With an older installed copy it is the only stop.

## What the `MAC_RUNNER` switch does

In *Settings, Secrets and variables, Actions, Variables*, `MAC_RUNNER` is `garrick-mac` or empty.

- **Set:** the macOS jobs of a `release-*` pull request from this repository, and of a push to `main`, ask for that label.
- **Empty:** every macOS job runs on GitHub's `macos-latest`. So does every other event, whatever the variable holds, and a manual run.

It is a switch, with no automatic fallback: with the Mac off and the variable set, the jobs wait. Empty it, cancel the waiting run, then re-run its jobs. Releases are built on that Mac, so a release is not usually waiting while it is off.

A job on this runner gets what a hosted one already has from `tools/ci-runner/job-env.sh`: `node`, `npm` and `npx` (from Homebrew, with a global folder of the job's own), a git identity (in a file named by `GIT_CONFIG_SYSTEM`), a locale, a temporary folder, and an SDK that builds SwiftUI when the newest one does not. Python comes from uv (`tools/ci-runner/python-from-uv.sh`), because `actions/setup-python` cannot install there.

## Install

Run as root, from an administrator account if yours is not one. `GH_AS` is the account that is signed in to `gh` and may administer the repository:

```sh
su <admin> -c "sudo GH_AS=<account> bash /path/to/tools/ci-runner/runner-setup.sh"
```

It is safe to run again. A registered runner stays registered. Run it again after a change to `job-check.sh` or to the script itself: the installed copies change only then.

## Check

- *Settings, Actions, Runners* shows the runner online, or `gh api repos/iamvenuti/garrick/actions/runners --jq '.runners[] | [.name, .status]'`.
- `sudo launchctl print system/com.github.actions.garrick-ci` shows the service. Its log is `/Users/garrick-ci/actions-runner/runner.log`.
- `cmp tools/ci-runner/job-check.sh /Library/GarrickCI/job-check.sh` prints nothing when the installed check is the one in the repository. If it prints a difference, run the setup again.
- After the runner updates itself, or the setup is run again, check that a refusal still stops a job: on a branch named `runner-probe-<something>`, a workflow that runs on push, with a job on `garrick-mac` that has a step marked `if: always()` which echoes a line. The job fails and the line is not printed. If the log says "the worker was not stopped", the check no longer finds the runner's worker: empty `MAC_RUNNER` until it is fixed. Delete the branch.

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

It stops the service, unregisters the runner, removes the scripts in `/Library/GarrickCI` and deletes the `garrick-ci` account. If GitHub does not unregister the runner, it says so and stops there. Empty `MAC_RUNNER` too.
