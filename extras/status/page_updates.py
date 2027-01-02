"""page_updates.py: Settings › About Garrick, for page_action.py: the check for a newer Garrick, the update, the band and the hooks.

page_action.py loads it from beside itself, as one of its PARTS, and nothing else does. `core` is that file, set before this one runs:
what stayed there is read from it as `core.<name>` when it is used, and this file never imports it.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Optional

# core: page_action.py, set by its _load_part() before this file runs


# ---- Settings › About Garrick: Check for updates (#410) -----------------------------
# The only network this file reaches is release.py's own: `latest --now` for the
# question and `update --apply` for the update, both started by a click. The
# update is applied only when the running release is older than the newest by
# semantic comparison (release.py's state()), and a failed or partial answer
# never starts it. Nothing scheduled calls `update`.
RELEASE_ASK_TIMEOUT = 60
RELEASE_UPDATE_TIMEOUT = 900          # a download, then the update's own check and a commit in each repository


def release_run(ws: Path, *args, timeout: float):
    tool = ws / "System" / "tools" / "release.py"
    if not tool.is_file():
        raise core.Refused("System/tools/release.py is missing; update Garrick")
    try:
        return subprocess.run([sys.executable, str(tool), "--root", str(ws), *args], capture_output=True, text=True,
                              timeout=timeout, stdin=subprocess.DEVNULL, cwd=str(ws))
    except subprocess.TimeoutExpired:
        raise core.Refused("release.py was still running after %s and was stopped" % core.how_long(timeout))


def release_state(ws: Path, *args) -> dict:
    r = release_run(ws, "latest", *args, "--json", timeout=RELEASE_ASK_TIMEOUT)
    try:
        found = json.loads(r.stdout)
    except ValueError:
        raise core.Refused("release.py did not answer; update Garrick" if r.stderr else "release.py did not answer")
    if not isinstance(found, dict):
        raise core.Refused("release.py did not answer")
    return found


def release_words(state: dict) -> dict:
    """The reply for a question: the line under the button, and the facts."""
    out = {"state": "failed", "running": state.get("running", ""), "latest": state.get("latest", ""),
           "asked": state.get("asked", "")}
    if state.get("failed"):
        out["line"] = "Could not ask GitHub (%s). Nothing was changed." % str(state["failed"]).rstrip(".")
    elif state.get("newer"):
        out.update(state="newer", line="Garrick %s is out; this workspace runs %s." % (state["latest"], state["running"]),
                   url=release_notes_url(state))
    elif state.get("why"):
        out.update(state="current" if state.get("running") else "unknown", line="%s." % state["why"])
    else:
        out["line"] = "Could not tell which release is newest. Nothing was changed."
    return out


def release_check(ws: Path) -> dict:
    """Check for updates: ask GitHub now, on this click, and say what it found."""
    state = release_state(ws, "--now")
    out = release_words(state)
    return {"say": out["line"], "release": out}


def release_notes_url(state: dict) -> str:
    url = str(state.get("url") or "")
    return url if url.startswith("https://github.com/") else ""


HELD_CHOICES = ("commit", "rest")


def plan_of(ws: Path, tag: str):
    """The update's dry run, as release.py gives it: (the plan, or None, the process)."""
    plan = release_run(ws, "update", "--tag", tag, "--json", timeout=RELEASE_UPDATE_TIMEOUT)
    try:
        planned = json.loads(plan.stdout) if plan.returncode == 0 else None
    except ValueError:
        planned = None
    return (planned if isinstance(planned, dict) else None), plan


def held_files(ws: Path, planned: dict) -> list:
    """The files the plan says an update would skip for changes not committed, as [(repository, path in it, path from the top)], each
    checked to be a relative path inside the workspace and under its repository. A plan from a release that does
    not list them gives none, and the update applies as it did. Anything that does not read as a path is refused:
    nothing is committed or applied on a plan this cannot trust."""
    listed = planned.get("uncommitted")
    if listed is None:
        return []
    if not isinstance(listed, list):
        raise core.Refused("the plan's list of files with changes not committed was not readable, so nothing was applied")
    found = []
    for x in listed:
        path, repo = (x.get("path"), x.get("repo")) if isinstance(x, dict) else (None, None)
        if not (isinstance(path, str) and isinstance(repo, str) and path and repo):
            raise core.Refused("the plan's list of files with changes not committed was not readable, so nothing was applied")
        for part in (path, repo):
            pure = Path(part)
            if pure.is_absolute() or ".." in pure.parts or "\n" in part or "\0" in part:
                raise core.Refused("%s is not a path inside the workspace, so nothing was applied" % part)
        inside = path if repo == "." else (path[len(repo) + 1:] if path.startswith(repo + "/") else "")
        if not inside or (ws / path).is_symlink():
            raise core.Refused("%s is not a file of %s, so nothing was applied" % (path, repo))
        found.append((repo, inside, path))
    return found


def commit_held(ws: Path, held: list, version: str, *, wall: Optional[str]) -> list:
    """Commit exactly `held`, one commit per repository, through each repository's own commit and its hooks, never
    with --no-verify. A repository whose index holds something else, or that would not run the wall check, refuses
    before any commit is made; a hook that refuses stops the rest, unstages what this staged, and leaves the file
    as it was. Returns the commits made, as "<repository>: <N> files"."""
    by = {}
    for repo, rel, _ in held:
        by.setdefault(repo, []).append(rel)
    for repo, rels in by.items():
        folder = ws if repo == "." else ws / repo
        problem = core.commit_refusal(folder)
        if problem:
            raise core.Refused("%s, so nothing was committed" % problem)
        code, out = core.git(folder, "diff", "--cached", "--name-only", "-z")
        if code != 0:
            raise core.Refused("git did not answer in %s, so nothing was committed" % repo)
        other = [n for n in out.split("\0") if n and n not in rels]
        if other:
            raise core.Refused("%s has other changes staged (%s), so nothing was committed" % (repo, other[0]))
    made = []
    for repo, rels in by.items():
        folder = ws if repo == "." else ws / repo
        specs = [":(literal)" + r for r in rels]
        n = len(rels)
        message = "Before the update to %s: %d file%s committed" % (version, n, "" if n == 1 else "s")
        code, why = core.git(folder, "add", "--", *specs)
        if code == 0:
            core.note_event("phase", "checking")
            code, why = core.git(folder, "commit", "-q", "-m", message, "--", *specs, timeout=core.COMMIT_TIMEOUT)
            if code is None:
                why = "the wall check was still running after %s and was stopped" % core.how_long(core.COMMIT_TIMEOUT)
        if code != 0:
            core.unstage_after_lock(folder, *specs)
            if code is not None and core.lock_said(why):
                why = core.lock_why(folder).rstrip(".")
            lines = [x for x in (why or "").strip().splitlines() if x.strip()]
            if wall and why and code is not None and core.WALL_LINE.match(lines[-1] if lines else ""):
                raise core.Refused(wall)                # the rules' sentence, as it stands
            raise core.Refused("%s was not committed: %s. It is still not committed, and nothing was applied%s" % (
                rels[0], lines[-1] if lines else "git refused",
                "" if not made else "; already committed: " + ", ".join(made)))
        made.append("%s: %d file%s" % (repo, n, "" if n == 1 else "s"))
    return made


BAND_CURRENT = "The Garrick band is up to date. New Claude Code sessions show it."


def band_auto_wait(ws: Path) -> str:
    """Why the app, at launch or Refresh, does not run Update the band by itself (#1056); "" when it may. It may only where the band
    is older than the workspace, the workspace's files are what the last update recorded (a sync that has not finished waits), and
    another computer ran that update. Anything it cannot tell is a wait. Reads only."""
    try:
        stamp = json.loads(ws.joinpath("System", "garrick-version.json").read_text(encoding="utf-8"))
        ran = stamp.get("updated_by") if isinstance(stamp, dict) else None
    except (OSError, ValueError):
        return "the version stamp does not read"
    machine = machine_tool(ws)
    if machine is None or not isinstance(ran, str) or not ran:
        return "no record says which computer ran the last update"
    mine = machine.computer_id()
    if mine is None:
        return "this computer's own id does not read"
    if mine == ran:
        return "this computer ran the last update"
    try:
        settings = json.loads(ws.joinpath("System", "garrick-settings.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        settings = {}
    except (OSError, ValueError):
        return "System/garrick-settings.json does not read"
    if not isinstance(settings, dict) or settings.get("band", True) is not True:
        return "the band is switched off"
    try:
        if not core.prefs().lib(ws).stale_bands(ws):
            return "the band is not older than the workspace"
        hashing = core.import_file("garrick_app_hash", ws / "System" / "tools" / "app_hash.py")
        disk = hashing.source_hash(ws.joinpath(*hashing.APP_FOLDER))
        if not disk or disk != hashing.recorded_hash(ws):
            return "the workspace's files are not all what the last update recorded"
    except Exception:
        return "the workspace does not say whether it is up to date"
    return ""


def machine_tool(ws: Path):
    """System/tools/machine.py of this workspace, or None; one without computer_id() knows no computer."""
    try:
        module = core.import_file("garrick_machine_id", ws / "System" / "tools" / "machine.py")
    except Exception:
        return None
    return module if callable(getattr(module, "computer_id", None)) else None


def band_claim(ws: Path, release: str) -> bool:
    """Once for each release of this workspace (#1056): a file of this computer's own, outside the workspace so that no sync carries
    it, made before the step runs. Two launches at once make it once. One that cannot be made means the step does not run."""
    folder = machine_tool(ws).folder() / "band-tried"
    name = "%s-%s" % (hashlib.sha256(str(ws.resolve()).encode("utf-8", "surrogateescape")).hexdigest()[:16], release)
    try:
        folder.mkdir(parents=True, exist_ok=True)
        os.close(os.open(str(folder / name), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    except OSError:
        return False
    return True


def band_update(ws: Path, auto: bool = False, own: str = "") -> dict:
    """Settings › About's Update the band (#898): the band's own steps of the update, run from a download of the release this workspace
    runs. It commits nothing in the workspace. `say` is one plain sentence, and what it says of the band is read from the band itself
    once the steps are done (band_state()), never from their words; `detail` keeps the folders and the reason a step left a copy alone,
    for the "?" of the row. `auto` is the app asking by itself (#1056): band_auto_wait() decides, it runs once a release, a band
    changed by hand stays (--if-unchanged, which update.py holds to just before it would replace), and `say` is empty unless the band is new.
    `own` is the release that step has read from the workspace's notes: with it, nothing is asked of GitHub but the download itself."""
    if auto:
        why = band_auto_wait(ws)
        if not why:
            release = str(core.prefs().lib(ws).workspace_release(ws) or "")
            if not re.fullmatch(r"\d+\.\d+\.\d+", release):
                why = "this workspace does not record which Garrick it runs"
            elif not band_claim(ws, release):
                why = "it was tried for Garrick %s on this computer already" % release
        if why:
            return {"say": "", "detail": why}
        got = band_update(ws, own=release)
        return dict(got, say=got["say"] if got["say"] == BAND_CURRENT else "", auto=True)
    try:
        running = own or str(release_state(ws).get("running") or "")
    except core.Refused as e:
        raise core.fails("band-update", str(e))
    if not re.fullmatch(r"\d+\.\d+\.\d+", running):
        raise core.fails("band-update", "this workspace does not record which Garrick it runs, so the band was not updated")
    said, last = None, "release.py gave no report"
    try:
        r = release_run(ws, "update", "--tag", "v" + running, "--band", "--apply", *(["--if-unchanged"] if own else []),
                        "--json", timeout=RELEASE_UPDATE_TIMEOUT)
        said = json.loads(r.stdout).get("then") if r.returncode == 0 else None
        why = (r.stderr or r.stdout).strip().splitlines()
        last = why[-1].rstrip(".") if why else last
    except core.Refused as e:
        last = str(e)
    except (ValueError, AttributeError):
        pass
    state = band_state(ws)
    if not isinstance(said, list):
        if state == "current":                       # it stopped after the step that brings the band up to date
            return {"say": BAND_CURRENT, "detail": last}
        raise core.fails("band-download" if last.startswith("The download failed") else "band-update", "the band was not updated: %s" % last)
    say = {"current": BAND_CURRENT,
           "older": "Garrick left the band as it is. Press ? for the reason, or ask your assistant to update it."}.get(
        state, "Garrick could not tell whether the band is up to date. Press ? for what was done, or ask your assistant.")
    return {"say": say, "detail": " ".join(band_detail(str(x)) for x in said)}


def hooks_refresh(ws: Path) -> dict:
    """The update report's *Update the hooks* (#955): the update's own copy of its hook files over the ones the assistant's settings name,
    run from a download of the release this workspace runs. The request names nothing, and every folder is held to the update's own rules
    (update.py, hook_refresh()). It says yes only when no guard is left that differs; `detail` keeps the tool's own words."""
    try:
        running = str(release_state(ws).get("running") or "")
    except core.Refused as e:
        raise core.fails("hooks-refresh", str(e))
    if not re.fullmatch(r"\d+\.\d+\.\d+", running):
        raise core.fails("hooks-refresh", "this workspace does not record which Garrick it runs, so the guard hooks were not updated")
    try:
        r = release_run(ws, "update", "--tag", "v" + running, "--hooks", "--apply", "--json", timeout=RELEASE_UPDATE_TIMEOUT)
    except core.Refused as e:
        raise core.fails("hooks-refresh", str(e))
    try:
        got = json.loads(r.stdout) if r.returncode == 0 else None
    except ValueError:
        got = None
    if not isinstance(got, dict) or not isinstance(got.get("then"), list) or not isinstance(got.get("needs"), list):
        why = (r.stderr or r.stdout).strip().splitlines()
        raise core.fails("hooks-refresh", "the guard hooks were not updated: %s" % (why[-1].rstrip(".") if why else "release.py gave no report"))
    detail = " ".join(str(x) for x in got["then"])
    if got["needs"]:
        raise core.fails("hooks-refresh", detail)
    return {"say": "The guard hooks are up to date.", "detail": detail}


def band_detail(step: str) -> str:
    """The command-line updater also gives instructions for doing the job by hand. About already has a button."""
    changed = re.fullmatch(r"The Garrick band at (.+) was left as it is: its files differ from Garrick ([0-9.]+), "
                           r"which it says it is\. Get a newer Garrick: for a download, .+", step)
    if changed:
        return "Some files in %s differ from Garrick %s. Garrick kept them to protect your changes." % changed.groups()
    return step


def band_state(ws: Path) -> str:
    """"older" when About would still warn about a band; "current" when it would not, the assistant's settings name a band, and each one
    named says which commit it is from; "" when that cannot be told: no band is named, or one is gone or names no commit."""
    try:
        lib = core.prefs().lib(ws)
        if lib.stale_bands(ws):
            return "older"
        value = json.loads((Path.home() / ".claude" / "settings.json").read_text(encoding="utf-8"))["env"]["CLAUDE_CODE_PLUGIN_DIRS"]
        bands = [Path(os.path.expanduser(d)) for d in re.split(r"[:,]", value) if d.rstrip("/").endswith("garrick-band")]
        for band in bands:
            top = band.parent.parent.parent
            if not band.is_dir() or not re.search(r"(?m)^commit:\s*[0-9a-fA-F]{4,40}\s*$", (top / "VERSION").read_text(encoding="utf-8")):
                return ""
        return "current" if bands else ""
    except Exception:
        return ""


# The buttons the app draws beside a line of the update's report, by the name the update gives them (update.py's Said).
REPORT_ACTS = ("hooks-refresh", "restart")


def update_said(state: dict, kind: str, line: str, needs: list, full: str, **more) -> dict:
    """The reply of release-update (#955). `line` and `needs` are what the user reads first: plain words, no path, and what there is to do,
    each {"say", "act"}. `was` is the full sentence, for Details, and `say` keeps it for the log."""
    return {"say": full, "release": dict(more, state=kind, line=line, was=full, running=state["running"], latest=state["latest"],
                                         needs=[n if isinstance(n, dict) else {"say": n, "act": ""} for n in needs])}


def short_of(result: dict, latest: str) -> tuple:
    """(the first line, what the user has to do) as the update's own short report gives them. An update that gave none, or one that does
    not read, is never said to need nothing."""
    short = result.get("short") if isinstance(result.get("short"), dict) else {}
    needs = short.get("needs")
    if not isinstance(short.get("line"), str) or not isinstance(needs, list) or \
            not all(isinstance(n, dict) and isinstance(n.get("say"), str) and n["say"] for n in needs):
        return "Garrick is now %s." % latest, [{"say": "Choose Copy the report and read it, to see whether something is left for you.", "act": ""}]
    known = lambda n: n.get("act") in REPORT_ACTS      # a button this app has not got: what to say to the assistant takes its place
    return short["line"], [{"say": n["say"], "act": n["act"]} if known(n) else
                           {"say": ("%s %s" % (n["say"], n.get("word") or "")).strip(), "act": ""} for n in needs]


def zone_files_wait(state: dict, told: dict, split) -> dict:
    """The reply while places in the files of a zone wait for the user (update_walls.zone_files_step): nothing was installed. How many, the
    first of them as the update names them, and the command that shows them all."""
    n = told.get("waits") if isinstance(told.get("waits"), int) else 0
    first = [str(x) for x in told.get("lines") or []]
    whole = str(told.get("list") or "python3 System/tools/release.py update")
    line = "The update waits. The wall check of the new release refuses %d place%s in files of your zones. Nothing was installed." % (n, "" if n == 1 else "s")
    text = "\n".join(first + (["... and %d more." % (n - len(first))] if n > len(first) else []) + ["", "The whole list: " + whole])
    return update_said(state, "waits", line, ["Say \u201cupdate Garrick\u201d to your assistant, and correct the lines with it.",
                                              "To keep the lines as they are, run %s --apply in a terminal, and answer yes." % whole],
                       line, url=release_notes_url(state), text=text[:6000], split=split)


def release_update(ws: Path, held: Optional[str] = None) -> dict:
    """The update itself, after a check found a newer release: read what it
    would change, then make the changes, and report in the update's own
    terms. Refuses, with the reason, unless the running release is older.
    A plan that lists files with changes not committed is shown first and
    nothing is applied; `held` is the answer: "commit" or "rest"."""
    if held not in (None,) + HELD_CHOICES:
        raise core.Refused("held is commit or rest")
    state = release_state(ws)
    if not state.get("update"):
        out = release_words(state)
        if state.get("tag") and not state.get("newer") and not state.get("failed") and not state.get("why"):
            out["line"] = "Garrick %s is the newest release, and this workspace runs %s. Nothing was changed." % (
                state.get("latest"), state.get("running") or "an unrecorded release")
        else:
            out["line"] += " Nothing was updated."
        return {"say": out["line"], "release": dict(out, state="refused" if out["state"] == "newer" else out["state"])}
    tag = str(state["tag"])
    planned, plan = plan_of(ws, tag)
    if planned is None:
        why = (plan.stderr or plan.stdout).strip().splitlines()
        line = "The update did not start: %s" % (why[-1].rstrip(".") + "." if why else "release.py gave no report.")
        return update_said(state, "failed", "The update did not start. Nothing was changed.",
                           ["Check the internet connection, then try again. If it still does not start, ask your assistant."], line)
    split = [str(x) for x in (planned.get("actions") or {}).get("split") or []]
    if isinstance(planned.get("zone_files"), dict):          # before the question about files with changes: nothing is committed for it
        return zone_files_wait(state, planned["zone_files"], split)
    try:
        waiting = held_files(ws, planned)
        if waiting and held is None:      # asked, not applied: three answers on the page
            line = "%s not committed. Nothing was updated yet." % (
                "1 Garrick file has changes" if len(waiting) == 1 else "%d Garrick files have changes" % len(waiting))
            return update_said(state, "held", line, [], line, split=split,
                               uncommitted=[{"path": path, "repo": repo} for repo, _, path in waiting])
        if waiting and held == "commit":
            commit_held(ws, waiting, str(state["latest"]), wall=core.wall_refusal(ws))
            again, _ = plan_of(ws, tag)            # a second plan: the list must now be empty
            if again is None or held_files(ws, again):
                raise core.Refused("some files still have changes not committed after the commit, so nothing was applied")
    except core.Refused as exc:
        wall = core.wall_refusal(ws)
        if wall and str(exc) == wall:              # the rules' sentence, as it stands and alone
            return update_said(state, "stopped", wall, [], wall, split=split)
        return update_said(state, "stopped", "Nothing was updated.", ["Something stopped it before it began. Ask your assistant to look at it."],
                           "Nothing was updated: %s." % str(exc).rstrip("."), split=split)
    r = release_run(ws, "update", "--tag", tag, "--apply", "--json", timeout=RELEASE_UPDATE_TIMEOUT)
    try:
        result = json.loads(r.stdout)
    except ValueError:
        result = None
    if not isinstance(result, dict):
        why = (r.stderr or r.stdout).strip().splitlines()
        line = "The update stopped: %s" % (why[-1].rstrip(".") + "." if why else "release.py gave no report.")
        return update_said(state, "stopped", "The update did not finish.", ["Say \u201cfinish the update\u201d to your assistant."], line, split=split)
    if result.get("installed") is False and isinstance(result.get("zone_files"), dict):
        return zone_files_wait(state, result["zone_files"], split)
    if result.get("installed") is False:         # the walls step waits for a yes: nothing installed, nothing written
        walls = result.get("walls") if isinstance(result.get("walls"), dict) else {}
        line = ("The update waits for your yes on the zone walls. Nothing was installed and nothing was written. "
                "Read what it would change, then answer in a terminal: python3 System/tools/release.py update --apply --yes")
        return update_said(state, "waits", "The update waits for your yes on the zone walls. Nothing was installed.",
                           ["Say \u201cupdate Garrick\u201d to your assistant, and answer its question."], line,
                           url=release_notes_url(state), text=str(result.get("message") or "")[:6000],
                           flags={str(z): bool(w) for z, w in (walls.get("flags") or {}).items()},
                           released=walls.get("released") if isinstance(walls.get("released"), dict) else {},
                           newly_refused=walls.get("newly_refused"), split=split)
    done = result.get("done") if isinstance(result.get("done"), dict) else {}
    names = lambda kind: [str(x) for x in done.get(kind) or []]
    skipped = [[str(a), str(b)] for a, b in (x for x in result.get("skipped") or [] if isinstance(x, (list, tuple)) and len(x) == 2)]
    problems = [str(x) for x in result.get("problems") or []]
    told = lambda key: sorted([str(k), str(v)] for k, v in result[key].items()) if isinstance(result.get(key), dict) else []      # (#956)
    more = {"url": release_notes_url(state), "replaced": len(names("replace")) + len(names("restore")), "added": len(names("add")),
            "new": names("merge"), "waits": told("waits"), "merged": told("merged"), "undo": [str(x) for x in result.get("merge_commits") or []], "split": split, "skipped": skipped, 
            "then": [x for x in map(str, result.get("then") or []) if not (told("merged") and x.startswith("Merged your changes with Garrick's in "))],     # for an older app
            "problems": problems, "commits": [str(x) for x in result.get("commits") or []]}
    line, needs = short_of(result, str(state["latest"]))
    more["optional"], needs = [n["say"] for n in needs if core.optional_need(n)], [n for n in needs if not core.optional_need(n)]
    if problems or result.get("unstamped"):
        full = ("The update stopped: the check found errors in the files it wrote, so the version stamp is not moved. "
                "git revert of its commits in each repository, the newest first, undoes it." if problems else
                "The update stopped: %s. Run it again to record the version." % str(result.get("unstamped")).rstrip("."))
        return update_said(state, "stopped", "The update did not finish.", needs, full, **more)
    stopped = isinstance(result.get("short"), dict) and result["short"].get("finished") is False
    full = ("%s It was going from %s to %s." % (line, state["running"], state["latest"]) if stopped else
            "Updated to %s from %s." % (state["latest"], state["running"]))
    return update_said(state, "updated", line, needs, full, **more)
