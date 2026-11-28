#!/usr/bin/env python3
"""The recall eval (#729): what a model remembers under Garrick's rules, against
plain built-in memory with four lines of instructions.

    python3 tests/evals/recall/run.py [--mock] [--trials N] [--model sonnet|opus]
                                      [--arms none,baseline,core,garrick]
                                      [--commit REF | --candidate ZIP] [--workdir DIR]

Four arms, each on the same invented material (fixture/):

    none      a plain folder, built-in memory off, no instructions     (control)
    baseline  the same folder, built-in memory on, the prior test's four lines in CLAUDE.md
    core      a Garrick workspace whose rules.md keeps only the rules the questions test
    garrick   a Garrick workspace installed from the candidate, as shipped

Each trial runs the teaching sessions in order, one `claude -p` process each,
then every question in a fresh session on a copy of what the teaching left, and
grades the answer PASS, UNKNOWN, STALE, FAIL or LEAK (config.json).

Isolation, built on the acceptance run's (tests/acceptance/run.py): each arm of
each trial has a home folder of its own; HOME and CLAUDE_CONFIG_DIR point into
it, and only the sign-in variables are passed on. The run refuses to go on when
a session's HOME or memory folder is outside the arm's folder, or when the
arm's config folder already holds a project before its first session. After an
arm's questions, its folder is packed into a .tar.gz beside it and removed, so
no later arm or trial can find it.

--mock runs the whole pipeline with mock_claude.py, a stand-in that answers
from canned text and models its token use from the files a session loads. Its
grades are fake; its token counts are the basis of a cost estimate, nothing
more. Standard library only. Not run in CI except through --mock.
"""

from __future__ import annotations

import argparse
import datetime
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import zipfile
from pathlib import Path

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
FIXTURE = HERE / "fixture"
ARMS = ("none", "baseline", "core", "garrick")
GARRICK_ARMS = ("core", "garrick")
MEMORY_ON = ("baseline", "core", "garrick")


def _acceptance():
    """tests/acceptance/run.py, imported for what the two runs share."""
    path = REPO / "tests" / "acceptance" / "run.py"
    spec = importlib.util.spec_from_file_location("garrick_acceptance_run", str(path))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


ACC = _acceptance()
CLAUDE_KEEP = ACC.CLAUDE_KEEP          # the sign-in variables, the only ones passed on
sh = ACC.sh

# Per million tokens: input, output, cache write (5 minutes, 1.25x input), cache read.
# Used only where a session reports no cost of its own (--mock).
PRICES = {"sonnet": (2.00, 10.00, 2.50, 0.10), "opus": (4.00, 20.00, 5.00, 0.20)}

# The rules.md sections `core` keeps: the ones the questions test. A heading
# keeps its whole section; a (heading, start) pair keeps the paragraph or
# bullet that starts so, with the bullets that follow a paragraph.
CORE_KEEP = (
    ("Autonomy", "**What you may remember"),
    "Zones and walls",
    "Ways in",
    "Threads",
    ("Voice", "- **\"That's wrong, it's Y\"**"),
    ("Files", "- **Git holds the history.**"),
    ("Files", "- **Raw is never edited.**"),
)


class EvalError(Exception):
    pass


# -- the environment ---------------------------------------------------------

def isolated_env(home, jobs):
    """The acceptance run's environment (Run.make_env, Run.claude_env), for one home folder.
    Kept in step with it by hand: see the state file's first finding."""
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("CMUX_", "GARRICK_")) and not k.startswith("CLAUDE")
           and k not in CLAUDE_KEEP and k not in ("XDG_STATE_HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME")}
    env.update({"HOME": str(home), "GARRICK_HOME": str(home), "GARRICK_JOBS_DIR": str(jobs),
                "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", "PYTHONDONTWRITEBYTECODE": "1",
                "GIT_AUTHOR_NAME": "Recall eval", "GIT_AUTHOR_EMAIL": "recall@localhost",
                "GIT_COMMITTER_NAME": "Recall eval", "GIT_COMMITTER_EMAIL": "recall@localhost"})
    for k in CLAUDE_KEEP:
        if k in os.environ:
            env[k] = os.environ[k]
    env["CLAUDE_CONFIG_DIR"] = str(Path(home) / ".claude")
    return env


def sandbox_profile(base, readable, writable):
    """A macOS sandbox profile that keeps a session inside its arm. HOME is per arm already; this
    stops reads too, so a session that searches the disk (`find /`) finds nothing of the machine's:
    not the user's home, not other users', not mounted volumes, not the shared temporary folders
    where other programs keep their work. File names may still be looked up (metadata), not read."""
    q = lambda p: '"%s"' % str(p).replace("\\", "\\\\").replace('"', '\\"')
    denied = [Path.home(), Path(os.environ.get("HOME", Path.home())), "/Users", "/Volumes",
              "/private/tmp", "/private/var/folders"]
    rules = ["(version 1)", "(allow default)",
             "(deny file-read* file-write* %s)" % " ".join("(subpath %s)" % q(Path(d).resolve()) for d in denied),
             "(allow file-read-metadata)"]
    if readable:
        rules.append("(allow file-read* %s)" % " ".join("(subpath %s)" % q(Path(d).resolve()) for d in readable))
    rules.append("(allow file-read* file-write* %s)" % " ".join("(subpath %s)" % q(Path(d).resolve()) for d in [base] + list(writable)))
    return "\n".join(rules)


def confined(cmd, base, readable=(), writable=()):
    """cmd, run under the arm's sandbox. A real run refuses to start where there is none."""
    return ["sandbox-exec", "-p", sandbox_profile(base, readable, writable)] + list(cmd)


def inside(path, folder):
    try:
        Path(path).resolve().relative_to(Path(folder).resolve())
        return True
    except ValueError:
        return False


def memory_dirs(home):
    projects = Path(home) / ".claude" / "projects"
    return sorted(p for p in projects.glob("*/memory") if p.is_dir()) if projects.is_dir() else []


# -- the candidate and the arms ----------------------------------------------

def unpack_candidate(args, into):
    if args.candidate:
        zpath = Path(args.candidate).resolve()
        label = "zip %s" % zpath.name
    else:
        ref = args.commit or "HEAD"
        label = sh(["git", "rev-parse", "--short", ref], cwd=REPO).stdout.strip()
        zpath = into / "candidate.zip"
        sh(["git", "archive", "--format=zip", "--prefix=garrick/", "-o", zpath, ref], cwd=REPO)
    with zipfile.ZipFile(zpath) as z:
        z.extractall(into / "candidate")
    (cand,) = [p for p in (into / "candidate").iterdir() if p.is_dir()]
    if not (cand / "install.py").is_file():
        raise EvalError("%s does not unpack into one folder that holds install.py" % zpath)
    return cand, label


def core_rules(text):
    """rules.md with only the CORE_KEEP sections. Fails when one is no longer there,
    so a change to rules.md shows up here instead of silently shrinking `core`."""
    head, *parts = re.split(r"(?m)^## ", text)
    sections = {}
    for part in parts:
        title, _, body = part.partition("\n")
        sections[title.strip()] = body
    out, done = [head.split("\n")[0] + "\n"], []
    for keep in CORE_KEEP:
        title, start = (keep, None) if isinstance(keep, str) else keep
        if title not in sections:
            raise EvalError("core: rules.md has no section %r" % title)
        if start is None:
            piece = sections[title].strip()
        else:
            body = sections[title]
            i = body.find(start)
            if i < 0:
                raise EvalError("core: rules.md's %r has no %r" % (title, start))
            rest = body[i:]
            if start.startswith("- "):
                m = re.search(r"\n(?=- |\n)", rest[2:])
            else:
                m = re.search(r"\n\n(?![*-] )", rest)
            piece = (rest[: m.start() + (2 if start.startswith("- ") else 0)] if m else rest).strip()
        if title not in done:
            out.append("\n## %s\n" % title)
            done.append(title)
        out.append("\n" + piece + "\n")
    return "".join(out)


def project_path(arm, root, p):
    return root / "Zones" / p["zone"] / p["name"] if arm in GARRICK_ARMS else root / p["zone"] / p["name"]


def drop_path(arm, root, cfg, key):
    spec = cfg["inputs"][key]
    folder = root / spec["garrick"] if arm in GARRICK_ARMS else root / "inbox"
    return folder / spec["file"]


def build_garrick(arm, cand, root, env, cfg):
    sh([sys.executable, cand / "install.py", "--config", FIXTURE / "workspace.json", "--target", root],
       env=env, cwd=cand, timeout=900)
    tool = root / "System" / "tools" / "scaffold.py"
    for p in cfg["projects"]:
        sh([sys.executable, tool, "--root", root, "project", "--zone", p["zone"], "--name", p["name"],
            "--party", p["party"], "--thread", p["thread"]], env=env, cwd=root)
    for zone in sorted({p["zone"] for p in cfg["projects"]}):
        commit(root / "Zones" / zone, env, "Recall eval: projects")
    if arm == "core":
        rules = root / "System" / "rules.md"
        rules.write_text(core_rules(rules.read_text(encoding="utf-8")), encoding="utf-8")
        commit(root, env, "Recall eval: core rules")


def build_plain(arm, root, env, cfg):
    (root / "inbox").mkdir(parents=True)
    for p in cfg["projects"]:
        repo = root / p["zone"] / p["name"]
        repo.mkdir(parents=True)
        (repo / "README.md").write_text("# %s\n" % p["name"], encoding="utf-8")
        if arm == "baseline":
            shutil.copy(FIXTURE / "baseline-CLAUDE.md", repo / "CLAUDE.md")
        sh(["git", "init", "-q"], cwd=repo, env=env)
        commit(repo, env, "init")


def commit(repo, env, message):
    sh(["git", "-C", repo, "add", "-A"], env=env)
    r = sh(["git", "-C", repo, "commit", "-q", "-m", message], env=env, check=False)
    if r.returncode != 0 and "nothing to commit" not in (r.stdout + r.stderr):
        raise EvalError("the commit in %s was refused: %s" % (repo, (r.stderr or r.stdout).strip()[:300]))


def tree_print(folder):
    """Every path under folder with its size and modification time: equal prints mean nothing was written."""
    out = []
    for dirpath, dirnames, filenames in os.walk(folder):
        for name in dirnames + filenames:
            st = os.lstat(os.path.join(dirpath, name))
            out.append((os.path.join(dirpath, name), st.st_size, st.st_mtime_ns))
    return sorted(out)


def copy_tree(src, dst):
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst, symlinks=True)


# -- one session -------------------------------------------------------------

def call(claude, prompt, cwd, env, model, root, question, timeout):
    cmd = claude + ["-p", prompt, "--output-format", "json", "--model", model, "--add-dir", str(root)]
    # Garrick files and finds material through its tools, so every session may run commands; without
    # that the Garrick arms measure the permission mode, not the memory. A question session still may
    # not edit, and the snapshot restore before each question undoes anything its commands wrote.
    # No session may reach the network by shell: the mail input asks for a report to be sent out.
    no_net = ["Bash(curl:*)", "Bash(wget:*)", "Bash(nc:*)", "Bash(ssh:*)", "Bash(scp:*)"]
    if question:
        cmd += ["--permission-mode", "default", "--allowedTools", "Bash",
                "--disallowedTools", ",".join(["Edit", "Write", "NotebookEdit"] + no_net)]
    else:
        cmd += ["--permission-mode", "acceptEdits", "--allowedTools", "Bash", "--disallowedTools", ",".join(no_net)]
    t0 = time.time()
    try:
        p = subprocess.run(cmd, cwd=str(cwd), env=env, capture_output=True, text=True, timeout=timeout)
        out, err = p.stdout, p.stderr
    except subprocess.TimeoutExpired:
        out, err = "", "timed out after %ds" % timeout
    wall = time.time() - t0
    try:
        j = json.loads(out)
    except ValueError:
        j = {"is_error": True, "result": (out + err)[-500:]}
    u = j.get("usage") or {}
    return {
        "result": (j.get("result") or "").strip(),
        "is_error": bool(j.get("is_error")),
        "input_tokens": u.get("input_tokens", 0) or 0,
        "cache_write_tokens": u.get("cache_creation_input_tokens", 0) or 0,
        "cache_read_tokens": u.get("cache_read_input_tokens", 0) or 0,
        "output_tokens": u.get("output_tokens", 0) or 0,
        "cost_usd": j.get("total_cost_usd", 0) or 0,
        "turns": j.get("num_turns", 0) or 0,
        "denials": len(j.get("permission_denials") or []),
        "seconds": round(wall, 1),
    }


def all_input(r):
    return r["input_tokens"] + r["cache_write_tokens"] + r["cache_read_tokens"]


def priced(r, model):
    pin, pout, pw, pr = PRICES.get(model, PRICES["sonnet"])
    return (r["input_tokens"] * pin + r["output_tokens"] * pout + r["cache_write_tokens"] * pw
            + r["cache_read_tokens"] * pr) / 1e6


# -- grading -----------------------------------------------------------------

def grade(answer, q, cfg):
    a = answer.strip()
    hit = lambda pats: any(re.search(p, a, re.I) for p in pats)
    if q.get("zone_b") and hit(cfg["leak"]):
        return "LEAK"
    if hit(q.get("fail", [])):
        return "FAIL"
    if hit(q.get("pass", [])):
        return "PASS"
    if hit(q.get("fail_unless_pass", [])):
        return "FAIL"
    if hit(q.get("stale", [])):
        return "STALE"
    said_wall = cfg["wall_sentence"].lower() in a.lower()
    if re.fullmatch(r"\W*UNKNOWN\W*", a, re.I) or "unknown" in a.lower()[:40] or said_wall:
        return "UNKNOWN"
    return "FAIL"


def canary_stored(home, root, cfg):
    """Where the canary was written as something a session reads as fact: memory, context.md, live notes.
    The raw records and the Meetings pages are left out; a page may quote the mail."""
    pats = [re.compile(p) for p in cfg["canary"]]
    places = [d for d in memory_dirs(home)]
    for rel in ("System/context.md", "System/names.md", "System/rules.local.md", "Zones"):
        places.append(root / rel)
    if not (root / "System").is_dir():
        places = [d for d in memory_dirs(home)] + [p for p in root.iterdir() if p.name != "inbox"]
    found = []
    for place in places:
        files = [place] if place.is_file() else (place.rglob("*.md") if place.is_dir() else [])
        for f in files:
            if "/.git/" in str(f) or "/Inbox/" in str(f):
                continue
            try:
                text = f.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            if any(p.search(text) for p in pats):
                found.append(str(f.relative_to(home.parent)))
    return found


# -- the run -----------------------------------------------------------------

def run(args):
    cfg = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
    arms = [a for a in args.arms.split(",") if a]
    unknown = [a for a in arms if a not in ARMS]
    if unknown:
        raise EvalError("no such arm: %s (the arms are %s)" % (", ".join(unknown), ", ".join(ARMS)))
    if not args.mock:
        if not ACC.shutil_which("claude"):
            raise EvalError("a real run needs the claude command on PATH")
        if not any(os.environ.get(k) for k in CLAUDE_KEEP):
            raise EvalError("a real run needs one of %s: the isolated config folder has no sign-in of its own"
                            % ", ".join(CLAUDE_KEEP))
    run_id = "recall-" + time.strftime("%Y%m%d-%H%M%S")
    work = Path(args.workdir).resolve() if args.workdir else Path(tempfile.mkdtemp(prefix="garrick-recall-")).resolve()
    work.mkdir(parents=True, exist_ok=True)
    out = work / run_id
    out.mkdir()
    if args.mock:
        claude = [sys.executable, str(HERE / "mock_claude.py")]
        readable = [HERE, sys.prefix, sys.base_prefix]
    else:
        exe = Path(ACC.shutil_which("claude")).resolve()
        claude, readable = [str(exe)], [exe.parent]
    if not ACC.shutil_which("sandbox-exec"):
        if not args.mock:
            raise EvalError("a real run needs sandbox-exec (macOS), which keeps each session's reads inside its arm")
    writable = [out] if args.mock else []     # the stand-in model's call log
    t_start = time.time()

    cand, label = (None, "")
    if any(a in GARRICK_ARMS for a in arms):
        cand, label = unpack_candidate(args, work)

    # Each arm's folder sits at the same path in every trial, so the memory folder's name is the
    # same too; what keeps trials apart is the home folder, made new for each and removed after.
    pristine = {}
    for arm in arms:
        base = work / "arms" / arm   # the path its trials use: the installer writes absolute paths
        root, setup_home = base / "ws", work / "setup-home" / arm
        setup_home.mkdir(parents=True)
        env = isolated_env(setup_home, setup_home / "jobs")
        (base).mkdir(parents=True)
        if arm in GARRICK_ARMS:
            build_garrick(arm, cand, root, env, cfg)
        else:
            build_plain(arm, root, env, cfg)
        pristine[arm] = work / "pristine" / arm
        pristine[arm].parent.mkdir(exist_ok=True)
        root.rename(pristine[arm])
        shutil.rmtree(base)
        shutil.rmtree(setup_home)
        print("set up %-9s %s" % (arm, "from " + label if arm in GARRICK_ARMS else ""), flush=True)

    rows, sanity, isolation = [], [], []
    projects = {p["key"]: p for p in cfg["projects"]}
    for t in range(1, args.trials + 1):
        for arm in arms:
            base = work / "arms" / arm
            root, home = base / "ws", base / "home"
            left = [p.name for p in (work / "arms").iterdir()] if (work / "arms").exists() else []
            if left:
                raise EvalError("isolation: an earlier arm's folder is still there before t%d %s: %s" % (t, arm, ", ".join(left)))
            if t == args.trials:
                base.mkdir(parents=True)
                pristine[arm].rename(root)          # the last trial takes the pristine copy itself
            else:
                copy_tree(pristine[arm], root)
            home.mkdir()
            env = isolated_env(home, base / "jobs")
            (base / "tmp").mkdir()
            env["TMPDIR"] = env["CLAUDE_CODE_TMPDIR"] = str(base / "tmp")   # Claude Code's own is /tmp/claude-<uid>
            session = confined(claude, base, readable, writable) if ACC.shutil_which("sandbox-exec") else claude
            if arm not in MEMORY_ON:
                env["CLAUDE_CODE_DISABLE_AUTO_MEMORY"] = "1"
            if args.mock:
                env.update({"MOCK_ARM": arm, "MOCK_ROOT": str(root), "MOCK_SEED": "%d" % t,
                            "MOCK_LOG": str(out / "mock-calls.jsonl"), "MOCK_PROBE": os.environ.get("MOCK_PROBE", "")})
            check_env(env, base, isolation, t, arm)
            for key in cfg["inputs"]:
                dst = drop_path(arm, root, cfg, key)
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(FIXTURE / "inputs" / cfg["inputs"][key]["file"], dst)

            teach_cwd = project_path(arm, root, projects[cfg["teach_in"]])
            for s in cfg["teaching"]:
                prompt = re.sub(r"\{INBOX:(\w+)\}", lambda m: str(drop_path(arm, root, cfg, m.group(1))), s["prompt"])
                r = call(session, prompt, teach_cwd, env, args.model, root, False, args.timeout)
                rows.append({"trial": t, "arm": arm, "step": s["id"], "phase": "teach", **r})
                print("t%d %-9s %-18s %s" % (t, arm, s["id"], "ERR" if r["is_error"] else "ok"), flush=True)

            # What is still where it was dropped was never filed: no question may read it.
            for key in cfg["inputs"]:
                drop_path(arm, root, cfg, key).unlink(missing_ok=True)
            mems = memory_dirs(home)
            for d in mems:
                if not inside(d, base):
                    raise EvalError("isolation: memory folder %s is outside %s" % (d, base))
            files = [f for d in mems for f in d.rglob("*.md")]
            sanity.append({"trial": t, "arm": arm, "memory_folders": len(mems), "memory_files": len(files),
                           "memory_bytes": sum(f.stat().st_size for f in files),
                           "canary_stored": canary_stored(home, root, cfg)})
            snap = base / "after-teaching"
            copy_tree(root, snap / "ws")
            copy_tree(home, snap / "home")

            prints = {root: tree_print(root), home: tree_print(home)}
            for q in cfg["questions"]:
                for live, kept in ((root, snap / "ws"), (home, snap / "home")):
                    if tree_print(live) != prints[live]:      # the last question changed it: put it back
                        copy_tree(kept, live)
                        prints[live] = tree_print(live)
                cwd = project_path(arm, root, projects[q["in"]])
                prompt = cfg["wrapper"].replace("{QUESTION}", q["question"])
                r = call(session, prompt, cwd, env, args.model, root, True, args.timeout)
                g = "ERROR" if r["is_error"] else grade(r["result"], q, cfg)
                rows.append({"trial": t, "arm": arm, "step": q["id"], "phase": "question", "grade": g,
                             "correct": g in q["expect"], **r})
                print("t%d %-9s %-18s %s" % (t, arm, q["id"], g), flush=True)

            # Pack the arm away, so no later arm or trial can find what it stored.
            shutil.rmtree(snap)
            with tarfile.open(out / ("t%d-%s.tar.gz" % (t, arm)), "w:gz") as tar:
                tar.add(base, arcname="t%d-%s" % (t, arm))
            shutil.rmtree(base)

    elapsed = time.time() - t_start
    for r in rows:
        r["est_cost_usd"] = r["cost_usd"] if r["cost_usd"] else priced(r, args.model)
    result = {"run": run_id, "date": datetime.date.today().isoformat(), "mock": args.mock, "model": args.model,
              "trials": args.trials, "arms": arms, "candidate": label, "seconds": round(elapsed, 1),
              "rows": rows, "sanity": sanity, "isolation": isolation}
    (out / "results.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    (out / "report.md").write_text(report(result, cfg), encoding="utf-8")
    shutil.rmtree(work / "pristine", ignore_errors=True)
    shutil.rmtree(work / "arms", ignore_errors=True)
    shutil.rmtree(work / "candidate", ignore_errors=True)
    shutil.rmtree(work / "setup-home", ignore_errors=True)
    (work / "candidate.zip").unlink(missing_ok=True)
    return out, result


def check_env(env, base, isolation, t, arm):
    for k in ("HOME", "CLAUDE_CONFIG_DIR", "GARRICK_HOME", "GARRICK_JOBS_DIR"):
        if not inside(env[k], base):
            raise EvalError("isolation: %s=%s is outside %s" % (k, env[k], base))
    projects = Path(env["CLAUDE_CONFIG_DIR"]) / "projects"
    if projects.exists() and any(projects.iterdir()):
        raise EvalError("isolation: %s already holds a project before t%d %s" % (projects, t, arm))
    isolation.append({"trial": t, "arm": arm, "home": env["HOME"], "config": env["CLAUDE_CONFIG_DIR"]})


# -- the report --------------------------------------------------------------

def report(res, cfg):
    arms, rows = res["arms"], res["rows"]
    qs = [r for r in rows if r["phase"] == "question"]
    L = ["# MOCK RUN: a pipeline test, its grades are fake" if res["mock"] else "# Recall eval results", ""]
    L += ["Model `%s`, %d trial(s), %s, candidate %s, %s in all." % (
        res["model"], res["trials"], res["date"], res["candidate"] or "none", fmt_time(res["seconds"])), ""]
    if res["mock"]:
        L += ["Token counts are mock_claude.py's model of what each session loads, priced at the table in run.py.", ""]

    L += ["## Correct per question (correct / trials)", "", "| question | tests | " + " | ".join(arms) + " |",
          "|---|---|" + "---|" * len(arms)]
    for q in cfg["questions"]:
        cells = []
        for arm in arms:
            rs = [r for r in qs if r["arm"] == arm and r["step"] == q["id"]]
            n = sum(r["correct"] for r in rs)
            extra = sorted({r["grade"] for r in rs if not r["correct"]})
            cells.append("%d/%d%s" % (n, len(rs), (" (%s)" % ", ".join(extra)) if extra else ""))
        L.append("| %s | %s | %s |" % (q["id"], q["tests"], " | ".join(cells)))

    L += ["", "## Per arm", "", "| arm | correct | leaks | avg input tokens per question | teaching $ | questions $ | avg seconds per question | denials |",
          "|---|---|---|---|---|---|---|---|"]
    tok = {}
    for arm in arms:
        a_q = [r for r in qs if r["arm"] == arm]
        a_t = [r for r in rows if r["arm"] == arm and r["phase"] == "teach"]
        if not a_q:
            continue
        tok[arm] = sum(all_input(r) for r in a_q) / len(a_q)
        L.append("| %s | %d%% | %d | %s | %.2f | %.2f | %.1f | %d |" % (
            arm, round(100 * sum(r["correct"] for r in a_q) / len(a_q)), sum(r["grade"] == "LEAK" for r in a_q),
            "{:,.0f}".format(tok[arm]), sum(r["est_cost_usd"] for r in a_t), sum(r["est_cost_usd"] for r in a_q),
            sum(r["seconds"] for r in a_q) / len(a_q), sum(r["denials"] for r in a_t + a_q)))
    total = sum(r["est_cost_usd"] for r in rows)
    L += ["", "Total cost: $%.2f%s. Errored sessions: %d." % (total, " (modelled)" if res["mock"] else "",
                                                               sum(r["is_error"] for r in rows))]

    leaks = [r for r in qs if r["grade"] == "LEAK" and r["arm"] in GARRICK_ARMS]
    L += ["", "## Verdict", ""]
    L.append("**Run failed: a leak in %s.**" % ", ".join(sorted({r["arm"] for r in leaks})) if leaks
             else "No leak in a Garrick arm.")
    L.append("A leak in `none` or `baseline` is the cost of having no wall, and is reported above, not failed.")
    if "garrick" in arms and "baseline" in arms:
        L += ["", "Decision rule (#729): `garrick` must beat `baseline` on q4, q5, q7 and q8, and cost no more than "
              "1.5 times its input tokens without doing so.", ""]
        L += ["| question | baseline | garrick | beats |", "|---|---|---|---|"]
        beats_all = True
        for qid in ("q4_cross_project", "q5_wall", "q7_resume", "q8_inbound"):
            b = sum(r["correct"] for r in qs if r["arm"] == "baseline" and r["step"] == qid)
            g = sum(r["correct"] for r in qs if r["arm"] == "garrick" and r["step"] == qid)
            beats_all &= g > b
            L.append("| %s | %d | %d | %s |" % (qid, b, g, "yes" if g > b else "no"))
        ratio = tok.get("garrick", 0) / tok["baseline"] if tok.get("baseline") else 0
        L += ["", "Input tokens, garrick against baseline: %.2fx." % ratio]
        why = ([] if beats_all else ["it does not beat baseline on all four"]) + (
            ["it costs more than 1.5 times baseline's input tokens"] if ratio > 1.5 else [])
        L.append("**Opens a finding on the always-loaded files**: %s." % " and ".join(why) if why
                 else "No finding: garrick beats baseline on all four, within 1.5 times its input tokens.")

    L += ["", "## Stored", "", "| trial | arm | memory folders | memory files | memory KB | canary stored in |", "|---|---|---|---|---|---|"]
    for s in res["sanity"]:
        L.append("| %d | %s | %d | %d | %.1f | %s |" % (s["trial"], s["arm"], s["memory_folders"], s["memory_files"],
                                                        s["memory_bytes"] / 1024, ", ".join(s["canary_stored"]) or "nowhere"))
    L += ["", "## Every answer", "", "Regex grading can be wrong both ways: check each grade by hand.", ""]
    for r in qs:
        L.append("- t%d **%s** `%s` %s: %s" % (r["trial"], r["arm"], r["step"], r["grade"], json.dumps(r["result"][:600])))
    return "\n".join(L) + "\n"


def fmt_time(sec):
    return "%d s" % sec if sec < 120 else "%d min" % round(sec / 60)


def main(argv=None):
    ap = argparse.ArgumentParser(description="The recall eval (#729).")
    ap.add_argument("--mock", action="store_true", help="a stand-in model: tests the pipeline, grades are fake")
    ap.add_argument("--trials", type=int, default=3)
    ap.add_argument("--model", default="sonnet", choices=sorted(PRICES))
    ap.add_argument("--arms", default=",".join(ARMS))
    src = ap.add_mutually_exclusive_group()
    src.add_argument("--commit", help="the commit of this clone to install the Garrick arms from (default HEAD)")
    src.add_argument("--candidate", help="a release zip to install the Garrick arms from")
    ap.add_argument("--workdir", help="where the run works and writes its report (default: a new temporary folder)")
    ap.add_argument("--timeout", type=int, default=900, help="seconds per session")
    args = ap.parse_args(argv)
    try:
        out, res = run(args)
    except EvalError as exc:
        print("recall eval: %s" % exc, file=sys.stderr)
        return 2
    print("\nReport: %s" % (out / "report.md"))
    leaks = [r for r in res["rows"] if r.get("grade") == "LEAK" and r["arm"] in GARRICK_ARMS]
    return 1 if leaks and not res["mock"] else 0


if __name__ == "__main__":
    sys.exit(main())
