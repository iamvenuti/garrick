"""The update's part for Garrick's scheduled jobs: those that still run under an old name (#275, #276), and the names they have in Login Items
(#995). It reads ~/Library/LaunchAgents and says what to run; it writes nothing there.

update.py, beside it, loads it with update_part() and hands itself over as `core`: `core.name` is that file's `name` at the time of the call.
It is in the download only, never in a workspace.
"""

import json
import os
import plistlib
import re
import shlex
from pathlib import Path


# --------------------------------------------------------------------------- jobs renamed (#275, #276)

# The script each of Garrick's jobs ran under its old name: a plist that runs
# job.py under that name and this script is Garrick's, whatever its label.
OLD_SCRIPTS = {"backup": "backup.py", "nurture": "nurture_sweep.py", "reading-sweep": "reading_sweep.py",
               "todo-sweep": "todo_sweep.py", "whats-open": "whats_open.py", "status": "status.py"}
NEW_SCRIPTS = {"gr-nightly": "nightly.py"}      # the job whose script changed with its name
NEW_FROM = {"nurture"}                           # its old name: its old script in a gr- plist shows the rename


def job_names():
    """(RENAMED, RETIRED) from this Garrick's agent.py: each old name of a job
    of Garrick's, and the name it runs under now."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("garrick_update_agent", str(core.JOBS_SOURCE / "agent.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.RENAMED, mod.RETIRED


def shipped_about(job):
    """The GARRICK_ABOUT line this Garrick's plist for `job` gives, or ""."""
    try:
        with (core.JOBS_SOURCE / "launchd" / ("garrick.%s.plist" % job)).open("rb") as f:
            return str(plistlib.load(f).get("EnvironmentVariables", {}).get("GARRICK_ABOUT", ""))
    except (OSError, ValueError, AttributeError):
        return ""


def old_jobs(root):
    """Each plist in ~/Library/LaunchAgents that runs one of Garrick's jobs for
    this workspace under the name it had before 0.49.0, or part way through
    its rename, with the commands that finish it: [{plist, label, job, new,
    retired, state, commands}]. A plist counts only when it runs this
    workspace's System/jobs/job.py under an old or new name of Garrick's with
    Garrick's own script for it. Reads the folder and nothing else; never
    writes there, and runs none of the commands."""
    folder = core.launch_agents()
    if not folder.is_dir():
        return []
    renamed, retired = job_names()
    back = {new: old for old, new in renamed.items()}
    jobs_dir = root / "System" / "jobs"
    found = []
    for plist in sorted(folder.glob("*.plist")):
        try:
            with plist.open("rb") as f:
                data = plistlib.load(f)
        except Exception:
            continue
        args = data.get("ProgramArguments") if isinstance(data, dict) else None
        if not isinstance(args, list):
            continue
        args = [str(a) for a in args]
        at = next((i for i, a in enumerate(args) if a.endswith("job.py")), None)
        if at is None or at + 1 >= len(args) or not core.same_place(Path(args[at]).parent, jobs_dir):
            continue
        name = args[at + 1]
        cmd = args[args.index("--", at) + 1:] if "--" in args[at:] else []
        old = name if name in renamed or name in retired else back.get(name)
        if old is None:
            continue
        new = renamed.get(old) or retired[old]
        scripts = {OLD_SCRIPTS[old], NEW_SCRIPTS.get(new, OLD_SCRIPTS[old])} if old in renamed else {OLD_SCRIPTS[old]}
        if not any(Path(a).name in scripts for a in cmd):
            continue
        if name == new and not came_from(plist, data, cmd, old):
            continue                               # a gr- plist with no old name behind it: as shipped, nothing to do
        block = rename_commands(plist, data, args, at, old, new, old in retired)
        if block["commands"] or block["state"] == "manual":
            found.append(block)
    return found


def came_from(plist, data, cmd, old):
    """Whether a plist that already runs a job under its gr- name was once
    the job under its old name, part way through its rename: an old label or
    marker in it, the old script or the old log in it, the old plist set
    aside as .retired beside it, or the old name's heartbeat in the jobs
    folder. A gr- plist copied as shipped has none of these, and is left
    alone. An old plist still beside it is not counted: its own block, set
    aside as a duplicate, marks this one."""
    env = data.get("EnvironmentVariables") if isinstance(data.get("EnvironmentVariables"), dict) else {}
    logs = [data.get(k) for k in ("StandardOutPath", "StandardErrorPath")]
    return (str(data.get("Label")) == "garrick." + old or env.get("GARRICK_RENAMED_FROM") == old
            or any(Path(a).name == OLD_SCRIPTS[old] for a in cmd) and old in NEW_FROM
            or any(isinstance(v, str) and Path(v).name == "%s.launchd.log" % old for v in logs)
            or plist.with_name("garrick.%s.plist.retired" % old).exists()
            or (core.jobs_folder(env) / ("%s.heartbeat.json" % old)).is_file())


def rename_commands(plist, data, args, at, old, new, retired):
    """The commands that take one plist to its new name, kept as the user
    edited it otherwise, each safe to run again: unload it, move the file
    first, then set on the moved file its label, its whole ProgramArguments,
    its log paths and its environment (the job's line of description, and
    GARRICK_RENAMED_FROM, the old name, so the jobs card reads the runs from
    before as this job's), then load it. For the nightly job, its script and
    `--timeout 3600` too. Only what is still to do: a plist part way through
    gets the rest, and one already done gets none. A retired job is unloaded
    and set aside as `.plist.retired`, which launchd does not load."""
    label = str(data.get("Label") or plist.stem)
    out = {"plist": str(plist), "label": label, "job": old, "new": new, "retired": retired, "state": "old",
           "commands": []}
    cmds = out["commands"]

    def q(path):                                # a path under the home folder as ~/..., as the docs write it
        try:
            return "~/" + shlex.quote(str(Path(path).relative_to(Path.home())))
        except ValueError:
            return shlex.quote(str(path))

    target = plist.with_name("garrick.%s.plist" % new)
    if retired or (target.exists() and not core.same_place(target, plist)):
        out["state"] = "retire" if retired else "duplicate"
        mark = None
        if not retired:                            # the copy already there learns the old name, its other keys kept
            try:
                with target.open("rb") as f:
                    there = plistlib.load(f).get("EnvironmentVariables")
                there = dict(there) if isinstance(there, dict) else {}
                if there.get("GARRICK_RENAMED_FROM") != old:
                    mark = "plutil -replace EnvironmentVariables -json %s %s" % (
                        shlex.quote(json.dumps(dict(there, GARRICK_RENAMED_FROM=old), ensure_ascii=False)), q(target))
            except (OSError, ValueError, AttributeError, plistlib.InvalidFileException):
                pass
            except TypeError:
                out["state"] = "manual"
                return out
        cmds.append("launchctl bootout gui/$(id -u)/%s" % shlex.quote(label))
        cmds.append("mv -n %s %s" % (q(plist), q(str(plist) + ".retired")))
        if mark:
            cmds.append(mark)
        return out

    want = list(args)
    want[at + 1] = new
    if new == "gr-nightly":
        for i, a in enumerate(want):
            if i > at and Path(a).name == OLD_SCRIPTS[old]:
                want[i] = str(Path(a).with_name(NEW_SCRIPTS[new]))
        stop = want.index("--", at) if "--" in want[at:] else len(want)
        flags = want[at + 2:stop]
        while "--timeout" in flags:                # four steps need the hour, whatever was set for nurture alone
            i = flags.index("--timeout")
            del flags[i:i + 2]
        want[at + 2:stop] = ["--timeout", "3600"] + flags
    env = data.get("EnvironmentVariables")
    env = dict(env) if isinstance(env, dict) else {}
    want_env = dict(env)
    about = shipped_about(new)
    if about:
        want_env["GARRICK_ABOUT"] = about
    want_env["GARRICK_RENAMED_FROM"] = old
    edits = []
    if label != "garrick." + new:
        edits.append("plutil -replace Label -string %s %s" % (shlex.quote("garrick." + new), q(target)))
    if want != args:
        edits.append("plutil -replace ProgramArguments -json %s %s" % (shlex.quote(json.dumps(want)), q(target)))
    for key in ("StandardOutPath", "StandardErrorPath"):
        value = data.get(key)
        if isinstance(value, str) and Path(value).name == "%s.launchd.log" % old:
            edits.append("plutil -replace %s -string %s %s" % (
                key, q(value[:-len("%s.launchd.log" % old)] + "%s.launchd.log" % new), q(target)))
    if want_env != env:
        try:
            edits.append("plutil -replace EnvironmentVariables -json %s %s" % (
                shlex.quote(json.dumps(want_env, ensure_ascii=False)), q(target)))
        except TypeError:                          # a <date> or <data> value, which JSON cannot carry
            out["state"] = "manual"
            return out
    moved = core.same_place(target, plist)
    if moved and not edits:
        return out                                 # done
    out["state"] = "part" if moved or args[at + 1] == new or label == "garrick." + new else "old"
    for name in dict.fromkeys([label] + (["garrick." + old, "garrick." + new] if out["state"] == "part" else [])):
        cmds.append("launchctl bootout gui/$(id -u)/%s" % shlex.quote(name))
    if not moved:
        cmds.append("mv -n %s %s" % (q(plist), q(target)))
    cmds += edits
    cmds.append("launchctl bootstrap gui/$(id -u) %s" % q(target))
    return out


def say_renames(renames):
    """The report's lines for the plists still running Garrick's jobs under
    their old names, or part way through a rename: one message, then each
    plist and its commands."""
    if not renames:
        return []
    folder = str(Path(renames[0]["plist"]).parent)
    n = len(renames)
    lines = ["", "Garrick's scheduled jobs have new names, which start with gr-, so they read apart from yours "
             "(#275). %d plist%s in %s still need%s the change. Each keeps working as it is until you make it: this "
             "update changes nothing in that folder and runs none of these commands. To make it, run a plist's lines "
             "in Terminal, in order. Each line is safe to run again; launchctl may say a job is not loaded, and mv "
             "that a file is already moved, which is fine. Leave out the last line of a job you keep unloaded." % (
                 n, "" if n == 1 else "s", folder, "s" if n == 1 else "")]
    for r in renames:
        name = Path(r["plist"]).name
        if r["state"] == "retire":
            lines.append("  %s runs %s, which the nightly job gr-nightly now does. Once garrick.gr-nightly is loaded, "
                         "unload this one and set it aside as %s.retired, which launchd does not load. You may delete "
                         "that file afterwards:" % (name, r["job"], name))
        elif r["state"] == "duplicate":
            lines.append("  %s runs %s, and garrick.%s.plist is already there. Unload the old one and set it aside as "
                         "%s.retired, which launchd does not load; you may delete that file afterwards. The last line, "
                         "when there is one, marks garrick.%s.plist with the old name, so the runs from before count "
                         "as its own:" % (name, r["job"], r["new"], name, r["new"]))
        elif r["state"] == "manual":
            lines.append("  %s runs %s, which is now %s, but has a value plutil -json cannot write, a date or data; "
                         "rename it by hand, as docs/extras/scheduled-jobs.md says." % (name, r["job"], r["new"]))
        elif r["state"] == "part":
            lines.append("  %s is part way through its rename from %s to %s. The lines still to run:" % (
                name, r["job"], r["new"]))
        else:
            lines.append("  %s runs %s, which is now %s:" % (name, r["job"], r["new"]))
        lines += ["    " + c for c in r["commands"]]
    if any(r["new"] == "gr-nightly" for r in renames):
        lines.append("  The nightly job now also records effort for the Effort view and rebuilds the status page "
                     "(#276). A job of your own that did either can go: put the checks it ran in "
                     "System/jobs/nightly.local, make that file executable, and unload your job. "
                     "The update does not touch your own jobs.")
    return lines


# --------------------------------------------------------------------------- names in Login Items (#995)

LOGIN_PYTHON = "/usr/bin/python3"       # what Garrick's plists started before each got a launcher; no other program is replaced
# One string is replaced, the first of ProgramArguments, and every other byte of the plist stays. F and T are the string there and
# the one to put in its place.
LOGIN_EDIT = r"perl -0pi -e 's{(<key>ProgramArguments</key>\s*<array>\s*<string>)\Q$ENV{F}\E(</string>)}{$1$ENV{T}$2}'"


def shipped_jobs():
    """{job: its ProgramArguments as this Garrick ships them} of every plist in extras/jobs/launchd."""
    found = {}
    for path in sorted((core.JOBS_SOURCE / "launchd").glob("garrick.*.plist")):
        try:
            with path.open("rb") as f:
                found[path.name[len("garrick."):-len(".plist")]] = [str(a) for a in plistlib.load(f)["ProgramArguments"]]
        except Exception:
            continue
    return found


def xml_text(value):
    return value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def can_swap(raw, old, new):
    """Whether LOGIN_EDIT turns `raw`, a plist's bytes, into the same plist with `new` as its first argument: read back, to be sure."""
    pattern = rb"(<key>ProgramArguments</key>\s*<array>\s*<string>)" + re.escape(xml_text(old).encode("utf-8")) + rb"(</string>)"
    edited, n = re.subn(pattern, lambda m: m.group(1) + xml_text(new).encode("utf-8") + m.group(2), raw, count=1)
    try:
        before, after = plistlib.loads(raw), plistlib.loads(edited)
        before["ProgramArguments"][0] = new
        return n == 1 and before == after
    except Exception:
        return False


def login_job(root, args):
    """(job, launcher path) when `args` run one of Garrick's own jobs for this workspace, else None. A job of the user's own, and
    one of Garrick's names with another script, is not one."""
    jobs = shipped_jobs()
    at = next((i for i, a in enumerate(args) if a.endswith("job.py")), None)
    if at is not None and at + 1 < len(args) and core.same_place(Path(args[at]).parent, root / "System" / "jobs"):
        job = args[at + 1]
        want = jobs.get(job)
        if not want or "--" not in want or "--" not in args[at:]:
            return None
        script = Path(want[want.index("--") + 2]).name
        if script not in [Path(a).name for a in args[args.index("--", at) + 1:]]:
            return None
        return job, root / "System" / "jobs" / "launchers" / Path(want[0]).name
    return None


def login_names(root, coming=()):
    """find_logins(), or nothing at all when it fails: an offer that cannot be made is not an update that fails."""
    try:
        return find_logins(root, coming)
    except Exception:
        return {"offers": [], "stay": []}


def find_logins(root, coming=()):
    """What the update says of the names in Login Items: {"offers": [...], "stay": [sentence]}, for each plist in
    ~/Library/LaunchAgents that runs one of Garrick's jobs for this workspace. `coming` are the launchers this update is about to
    write. Reads, and asks launchctl only whether a job is loaded; writes nothing and runs none of the commands."""
    folder = core.launch_agents()
    out = {"offers": [], "stay": []}
    if not folder.is_dir():
        return out
    renaming = {r["plist"] for r in old_jobs(root)}
    services = {s["plist"]: s for s in core.telegram_services(root)}
    program = core.launchctl_program()
    for plist in sorted(folder.glob("*.plist")):
        try:
            raw = plist.read_bytes()
            data = plistlib.loads(raw)
            args = [str(a) for a in data["ProgramArguments"]]
        except Exception:
            continue
        service = services.get(plist)
        if service:
            at = args.index(str(service["receiver"]))
            job = "gr-telegram"
            launcher = service["receiver"].parent.parent / "jobs" / "launchers" / Path(shipped_jobs()[job][0]).name
        else:
            found = login_job(root, args)
            if not found:
                continue
            job, launcher = found
            at = next(i for i, a in enumerate(args) if a.endswith("job.py"))
        first = args[0]
        name = plist.name
        if first == str(launcher) or (Path(first).name == launcher.name and Path(first).is_file()):
            continue
        label = str(data.get("Label") or plist.stem)
        if str(plist) in renaming:
            out["stay"].append("%s has a new job name to take first; after that, the next update offers its Login Items name." % name)
        elif first != LOGIN_PYTHON or at != 1:
            out["stay"].append("%s runs %s with %s, not %s: it stays as it is." % (name, job, " ".join(args[:at]) or "nothing", LOGIN_PYTHON))
        elif not (os.access(str(launcher), os.X_OK) or str(launcher) in coming):
            out["stay"].append("%s: %s is not there, so it stays as it is. Bring that folder up to date, then update again." % (
                name, launcher))
        elif not can_swap(raw, first, str(launcher)):
            out["stay"].append("%s is laid out in a way the lines below would not change safely: put %s in place of %s, the first "
                               "string of ProgramArguments, by hand." % (name, launcher, LOGIN_PYTHON))
        else:
            loaded = None
            if program:
                r = core.launchctl_run(program, "print", "gui/%d/%s" % (os.getuid(), label))
                loaded = {0: True, 113: False}.get(r.returncode) if r else None
            out["offers"].append(login_offer(plist, label, launcher, loaded))
    out["stay"] += loaded_without_plist(program, folder)
    return out


def login_offer(plist, label, launcher, loaded):
    quoted = shlex.quote(str(plist))

    def lines(old, new):
        edit = "F=%s T=%s %s %s" % (shlex.quote(xml_text(old)), shlex.quote(xml_text(new)), LOGIN_EDIT, quoted)
        if loaded is False:
            return [edit]
        return ["launchctl bootout gui/$(id -u)/%s" % shlex.quote(label), edit,
                "launchctl bootstrap gui/$(id -u) %s" % quoted,
                "launchctl print gui/$(id -u)/%s" % shlex.quote(label)]          # shows whether the job is loaded
    return {"plist": str(plist), "label": label, "name": launcher.name, "loaded": loaded,
            "commands": lines(LOGIN_PYTHON, str(launcher)), "back": lines(str(launcher), LOGIN_PYTHON)}


def loaded_without_plist(program, folder):
    """The shipped labels that are loaded and have no plist left to change."""
    said = []
    for job in shipped_jobs() if program else ():
        label = "garrick." + job
        r = core.launchctl_run(program, "print", "gui/%d/%s" % (os.getuid(), label))
        path = re.search(r"(?m)^\s*path = (.+)$", r.stdout) if r and r.returncode == 0 else None
        if path and Path(path.group(1)).parent == folder and not Path(path.group(1)).exists():
            said.append("%s is loaded, but its plist is gone: it keeps its old name until you copy the plist again." % label)
    return said


def say_logins(logins):
    offers, stay = (logins or {}).get("offers") or [], (logins or {}).get("stay") or []
    if not offers and not stay:
        return []
    lines = [""]
    if offers:
        n = len(offers)
        lines += ["%d scheduled job%s still show%s as python3 in Login Items. Garrick's plists now start a launcher named "
                  "after the job. This update changes no plist and runs none of these commands. %s" % (
                      n, "" if n == 1 else "s", "s" if n == 1 else "", core.LOGIN_WARNING),
                  "To change one, once the update is applied, run its lines in Terminal, in order, while the job is not running: the first "
                  "stops it at once. The last shows the job when it is loaded; if it cannot find it, run the line before it again. Your own "
                  "jobs, and the schedule and options of these, stay as they are."]
        for o in offers:
            lines.append("  %s, as %s:%s" % (Path(o["plist"]).name, o["name"],
                                            " (it is not loaded, so these lines do not load it)" if o["loaded"] is False else
                                            " (leave out the last two lines if you keep it unloaded)" if o["loaded"] is None else ""))
            lines += ["    " + c for c in o["commands"]]
            lines.append("  To go back:")
            lines += ["    " + c for c in o["back"]]
    if stay and not offers:
        lines.append("Names in Login Items: the update offers no change for what is below.")
    lines += ["  " + s for s in stay]
    return lines
