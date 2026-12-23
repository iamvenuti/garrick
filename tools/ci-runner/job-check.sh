#!/bin/bash
# job-check.sh: the runner starts this before every job (ACTIONS_RUNNER_HOOK_JOB_STARTED, #954). It lets through a push
# to main and a pull request from a release-* branch of this repository. Anything else, or anything it cannot read, is
# refused. The event file comes from GitHub; a workflow cannot change it. A refusal also stops the runner's worker: a
# failed hook only fails the job, and a step with `if: always()` or an action's `pre:` step would still run.
if /usr/bin/python3 -I -c '
import json, os, sys
REPO = "iamvenuti/garrick"
def allowed():
    name = os.environ.get("GITHUB_EVENT_NAME")
    with open(os.environ["GITHUB_EVENT_PATH"], encoding="utf-8") as f:
        event = json.load(f)
    if event["repository"]["full_name"] != REPO:
        return False
    if name == "push":
        return event["ref"] == "refs/heads/main"
    if name == "pull_request":
        head = event["pull_request"]["head"]
        return head["repo"]["full_name"] == REPO and head["ref"].startswith("release-")
    return False
try:
    ok = allowed() is True
except Exception:
    ok = False
print("Runner check: allowed." if ok else "Runner check: refused. This runner takes only release-* pull requests from %s and pushes to main." % REPO)
sys.exit(0 if ok else 1)
'; then exit 0; fi
# Refused, or Python did not run. Only the runner's worker, and only when it started this hook itself; the listener
# then marks the job failed and takes the next one.
parent="$(/bin/ps -o comm= -p "$PPID")" || parent=unknown
case "$parent" in
  # The pause lets the refusal reach the log; a pause that fails must not stop the kill (bash -e).
  Runner.Worker | */Runner.Worker) /bin/sleep 2 || true; kill -KILL "$PPID" ;;
  *) echo "Runner check: the worker was not stopped (parent: $parent). Later steps of this job may still run." ;;
esac
exit 1
