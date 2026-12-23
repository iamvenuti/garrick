#!/bin/bash
# job-check.sh: the runner starts this before every job (ACTIONS_RUNNER_HOOK_JOB_STARTED, #954). It lets through a push
# to main and a pull request from a release-* branch of this repository. Anything else, or anything it cannot read, is
# refused: the job fails before its first step. The event file comes from GitHub; a workflow cannot change it.
exec /usr/bin/python3 -I -c '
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
'
