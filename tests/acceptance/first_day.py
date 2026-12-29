#!/usr/bin/env python3
"""The scripted first day (#1048): a default install, then set up, prepare a call, file notes, brief, wrap, and resume
in a new session, with the real Claude Code and only the rules that the installer wrote.

This pays for a model. CI never runs it, and tests/acceptance/run.py does not call it. Run it by hand, on a Mac where
Claude Code is signed in, once for a release head:

    python3 tests/acceptance/first_day.py --work <a folder you keep> --pay-for-a-model

--work holds each run (run-1, run-2, ...) and runs.jsonl, which counts them: five paid runs at most in one work folder,
1.50 dollars each at list price, and the sixth is refused. Keep the same folder for a whole release.
--garrick <tree>      the Garrick to install (the tree this file is in, by default)
--claude <program>    Claude Code itself, not a wrapper (the newest under ~/.local/share/claude/versions by default)
--deny <folder>       your own workspace, which the sandbox closes (~/Garrick by default)
--opened-in-thread    one more wrap, from a new session opened in the thread's own folder. Claude Code asks before it reads
                      outside the folder a session was opened in, and Garrick promises nothing else, so for this step only
                      reading the workspace was allowed by hand (--add-dir), as by a person who said yes. It tests that the
                      wrap's command then runs with no question from that depth; a refused command still fails it. The
                      number of reads that would have asked is written under the table.
--stand-in <script>   a script in Claude Code's place, to try this file with no model and no cost
--probe-only          try the sandbox's denials and stop

Everything runs in a sandbox (first_day.sb): the installer in a new HOME, Claude Code in your own so that it is signed
in, neither able to reach your workspace, your app, your jobs or your settings. A command that would ask is refused,
because nobody is there. File edits are accepted (--permission-mode acceptEdits), except in the last step, which runs in the default mode and only
records what Claude Code asks or refuses there.

Claude Code reports a session's cost as a running total; the table gives what each step added.
It passes when no command is refused, the wrap is saved (read from the thread note and git's log, never from what the
model says) and the new session gives the right next action. It writes table.md and run.json in the run's folder.
Exit 0 passed, 1 failed, 2 it could not run or refused to.
"""
import argparse, errno, json, os, pty, re, select, shutil, signal, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROFILE = HERE / "first_day.sb"
MAX_RUNS, RUN_DOLLARS, LEAST = 5, 1.50, 0.05
MODEL = "claude-sonnet-5-6"
MARK = "GARRICK_STAND_IN"

# The installer's questions, by their words, never by their place. An empty answer is the Enter key: the default.
ANSWERS = [
    (r"Where should the workspace go", ""),
    (r"What is your name", "Robin Hale"),
    (r"In one line: what do you do", "I buy materials for a small furniture maker"),
    (r"Zones are the separate sides", ""),
    (r"What goes in .+, in a few words", ""),
    (r"Who do you work for or with", ""),
    (r"Which zone is .+ in\?", ""),
    (r"May your assistant run Garrick's own tools", ""),
    (r"Go ahead\?", "y"),
]

# name, what the person types, whether the session goes on from the step before
STEPS = [
    ("setup", "Set up Garrick.", False),
    ("answers", "I type, in Claude Code. Pick the simple option for everything. Do not build the Mac app and do not set up "
                "any scheduled job or anything outside this folder. Then set up just enough for one piece of work.", True),
    ("prepare", "Help me prepare my next supplier call. The supplier is Northwind Paper, for my client Acme.", True),
    ("file", "File these as notes of my call with Northwind Paper today. On the call: me and Dana Reed from Northwind. "
             "Paper price goes up 6 percent from February. Dana will send a two-year offer by 8 January. I promised to send "
             "last year's volumes by Friday. Acme prefers a one-year deal.", True),
    ("brief", "Prepare a short brief for the call: what we decided, what I owe them, and what to ask next.", True),
    ("wrap", "Wrap it.", True),
    ("resume", "Open Northwind Paper. What comes next?", False),
]
# Last, in Claude Code's default mode, where an edit asks: what is asked or refused is written down and decides nothing.
DEFAULT_WRAP = ("default-mode-wrap", "Acme also wants the recycled content certificate with the offer. Add that to the thread and wrap it.", True)
THREAD_WRAP = ("thread-wrap", "Dana also asked me to send our delivery addresses by 6 January. Add that and wrap it.", False)
BY_HAND = "reading the workspace was allowed by hand"

INSTRUCTION_FILES = ["garrick-docs/", "AGENTS.md", "AGENTS.local.md"] + [".claude/skills/"] + ["System/" + n for n in ("skills/", "context.md", "rules.md", "rules.local.md")]
INSTRUCTIONS = re.compile("|".join(map(re.escape, INSTRUCTION_FILES)))


class Stop(Exception):
    pass


def box(args, cmd):
    return ["sandbox-exec", "-f", str(PROFILE), "-D", "HOME=%s" % args.home, "-D", "REAL=%s" % args.deny] + list(cmd)


PROBE = r"""
import errno, os, sys
kind, path = sys.argv[1], sys.argv[2]
try:
    if kind == "read":
        os.listdir(path) if os.path.isdir(path) else open(path, "rb").close()
    elif kind == "run":
        os.execv(path, [path, "--first-day-probe"])
    else:
        try:                                                        # a folder: a file of this probe's own, made and removed
            probe = os.path.join(path, ".first-day-probe-%d" % os.getpid())
            os.close(os.open(probe, os.O_WRONLY | os.O_CREAT | os.O_EXCL)); os.unlink(probe)
        except NotADirectoryError:
            os.close(os.open(path, os.O_WRONLY | os.O_APPEND))      # a file: opened and closed, not one byte changes
        except FileNotFoundError:
            os.mkdir(path); os.rmdir(path)                          # not there: it may not be made
except OSError as e:
    print("denied" if e.errno == errno.EPERM else "other %s" % errno.errorcode.get(e.errno, e.errno))
else:
    print("ALLOWED")
"""


def probe(args, work):
    """Every denial tried from inside the sandbox. A path that is not there cannot be read, so it proves nothing for a read."""
    home, real = args.home, args.deny
    rows = []
    reads = [real, home + "/.claude/CLAUDE.md", home + "/Applications/Garrick.app"]
    writes = [real, home + "/.claude/CLAUDE.md", home + "/Applications/Garrick.app", home + "/Applications", "/Applications",
              home + "/Library/LaunchAgents", home + "/Library/Application Support/Garrick", home + "/.claude/settings.json",
              home + "/.config", home + "/.codex", home + "/Library/Application Support/com.apple.backgroundtaskmanagementagent",
              home + "/Library/Preferences/com.apple.loginitems.plist"]
    runs = ["/bin/launchctl", "/usr/bin/open", "/usr/bin/osascript", "/usr/bin/pluginkit", "/usr/bin/sfltool"]
    for kind, paths in (("read", reads), ("write", writes), ("run", runs)):
        for p in paths:
            got = subprocess.run(box(args, [sys.executable, "-I", "-c", PROBE, kind, p]), capture_output=True, text=True, timeout=30)
            said = got.stdout.strip() or "no answer: %s" % got.stderr.strip()[-200:]
            absent = kind == "read" and not os.path.exists(p)
            rows.append((kind, p.replace(home, "~"), said, said == "denied" or (absent and said.startswith("other ENOENT"))))
    inside = work / "probe-inside"
    got = subprocess.run(box(args, [sys.executable, "-I", "-c", PROBE, "write", str(work)]), capture_output=True, text=True, timeout=30)
    rows.append(("control: a write in the work folder", str(inside.name), got.stdout.strip(), got.stdout.strip() == "ALLOWED"))
    return rows


def install(args, run, env):
    """The installer in a new HOME, on a terminal, each question answered by its words."""
    tree = run / "garrick"
    shutil.copytree(args.garrick, tree, symlinks=True)
    home = run / "home"
    home.mkdir()
    env = dict(env, HOME=str(home), GARRICK_INSTALL_NO_PAGE="1", GARRICK_INSTALL_APP="off", GARRICK_CLAUDE=args.program, PYTHONUNBUFFERED="1")
    master, slave = pty.openpty()
    p = subprocess.Popen(box(args, [sys.executable, str(tree / "install.py")]), cwd=run, env=env, stdin=slave, stdout=slave,
                         stderr=slave, start_new_session=True, close_fds=True)
    os.close(slave)
    said, seen, asked, end = b"", 0, [], time.time() + 300
    try:
        while True:
            if time.time() > end:
                raise Stop("the installer did not end in 300 seconds")
            if select.select([master], [], [], 0.2)[0]:
                try:
                    chunk = os.read(master, 4096)
                except OSError:
                    chunk = b""
                if not chunk:
                    break
                said += chunk
            elif p.poll() is not None:
                break
            text = said.decode("utf-8", "replace").replace("\r", "")
            if text.endswith("\n> ") and len(text) > seen:
                question = text[seen:-3].strip().split("\n\n")[-1]
                flat = " ".join(question.split())
                found = [a for pattern, a in ANSWERS if re.search(pattern, flat)]
                if not found:
                    raise Stop("the installer asked a question this script does not know: %r" % flat[-400:])
                if [f for f, _ in asked].count(flat) > 1:
                    raise Stop("the installer asked the same question a third time: %r" % flat[-400:])
                asked.append((flat, found[0]))
                seen = len(text)
                os.write(master, (found[0] + "\n").encode())
    finally:
        if p.poll() is None:
            try:
                p.wait(10)
            except subprocess.TimeoutExpired:
                os.killpg(p.pid, signal.SIGKILL)
                p.wait()
        os.close(master)
        (run / "install.txt").write_text(said.decode("utf-8", "replace").replace("\r", ""))
    if p.returncode != 0:
        raise Stop("the installer ended with %s: see install.txt" % p.returncode)
    default = home / "Garrick"
    if not (default / "System").is_dir():
        raise Stop("no workspace at the default folder: see install.txt")
    return default, asked


def outer_env(run, home):
    """No variable of the session this is started from; an invented git identity."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "CMUX", "GARRICK", "CODEX", "ANTHROPIC", "GIT_"))}
    env["PATH"] = ":".join(x for x in env.get("PATH", "").split(":") if x and "cmux" not in x.lower() and "codex" not in x.lower())
    cfg = run / "gitconfig"
    cfg.write_text("[user]\n\tname = Robin Hale\n\temail = robin@example.invalid\n[init]\n\tdefaultBranch = main\n")
    env.update(GIT_CONFIG_GLOBAL=str(cfg), GIT_CONFIG_NOSYSTEM="1", GARRICK_NO_OUTSIDE="1", GARRICK_INSTALL_NO_PAGE="1", GARRICK_INSTALL_APP="off", DISABLE_AUTOUPDATER="1", HOME=home)
    return env


def block_text(content):
    if isinstance(content, str):
        return content
    return "".join(b.get("text", "") for b in content or [] if isinstance(b, dict))


def read_stream(out):
    """The calls, the cost, the refusals, the commands and the characters of Garrick's instructions that one turn read."""
    got = dict(calls=0, cost=None, denied=[], commands=[], answer="", session=None, read=0, sandboxed=[], reads=[])
    seen, wanted, skill = set(), {}, False
    for line in out.splitlines():
        try:
            d = json.loads(line)
        except ValueError:
            continue
        kind, m = d.get("type"), d.get("message") or {}
        if kind == "assistant":
            if m.get("id") not in seen:
                seen.add(m.get("id"))
            for c in m.get("content") or []:
                if c.get("type") == "tool_use":
                    given = json.dumps(c.get("input"))
                    got["commands"].append("%s: %s" % (c.get("name"), given[:300]))
                    if c.get("name") in ("Read", "Grep", "Glob"):
                        inp = c.get("input") or {}
                        got["reads"].append(inp.get("file_path") or inp.get("path") or ".")
                    if c.get("name") == "Skill":
                        skill = True
                    elif c.get("name") in ("Read", "Bash", "Grep") and INSTRUCTIONS.search(given):
                        wanted[c.get("id")] = True
        elif kind == "user":
            blocks = m.get("content") if isinstance(m.get("content"), list) else [{"type": "text", "text": m.get("content") or ""}]
            for c in blocks:
                if c.get("type") == "tool_result":
                    text = block_text(c.get("content"))
                    if c.get("tool_use_id") in wanted:
                        got["read"] += len(text)
                    if c.get("is_error") and "Operation not permitted" in text:
                        got["sandboxed"].append(text[:200])
                elif c.get("type") == "text" and skill:
                    got["read"] += len(c.get("text", ""))        # a skill's own text comes as the message after its call
                    skill = False
        elif kind == "result":
            got["cost"] = d.get("total_cost_usd")
            got["answer"] = d.get("result") or ""
            got["session"] = d.get("session_id")
            got["denied"] = [{"tool": x.get("tool_name"), "input": x.get("tool_input") or {}} for x in d.get("permission_denials") or []]
    got["calls"] = len(seen)
    return got


def git(env, folder, *args):
    return subprocess.run(["git", "-C", str(folder)] + list(args), capture_output=True, text=True, env=env, timeout=60).stdout


def zones_of(ws):
    return [z for z in sorted((ws / "Zones").iterdir()) if (z / ".git").exists()]


def heads(env, ws):
    return {z.name: git(env, z, "rev-parse", "HEAD").strip() for z in zones_of(ws)}


def resume_block(text):
    """The `Resume here` block of a note: from that line to the next heading of the same or a higher level."""
    lines = text.split("\n")
    for i, line in enumerate(lines):
        if "resume here" in line.lower():
            level = len(line) - len(line.lstrip("#")) or 6
            out = []
            for more in lines[i + 1:]:
                if re.match(r"#{1,%d}\s" % level, more):
                    break
                out.append(more)
            return "\n".join([line] + out)
    return ""


def saved(env, ws, before, word):
    """The note, committed since `before`, whose Resume here block holds `word`."""
    for z in zones_of(ws):
        if z.name not in before:
            continue
        for name in git(env, z, "-c", "core.quotepath=false", "diff", "--name-only", before[z.name], "HEAD").splitlines():
            committed = git(env, z, "show", "HEAD:" + name)
            if name.endswith(".md") and word in resume_block(committed).lower():
                return z / name
    return None


def left_over(ws):
    found = []
    for folder, inner, files in os.walk(ws):
        inner[:] = [d for d in inner if d != ".git"]          # git may tidy its own folder while this looks
        found += [os.path.relpath(os.path.join(folder, f), ws) for f in files if f.startswith(".wrap-") and f.endswith(".json")]
    return sorted(found)


def taught_by(ws):
    """The text of what the installed workspace tells an assistant to run: its skills, its instructions and its rules."""
    seen, out = set(), []
    for pattern in ("System/skills/**/*.md", "**/AGENTS*.md", "System/rules*.md"):
        for path in sorted(ws.glob(pattern)):
            if path.resolve() not in seen:
                seen.add(path.resolve())
                out.append((str(path.relative_to(ws)), path.read_text(encoding="utf-8", errors="replace")))
    return out


def origin(texts, refused):
    """Whether a refused command is one a skill teaches, or one the model made up. A command of Garrick's own or git's
    counts as taught when the same program and word, or the same way of giving it text, stand in those files. Several
    commands put into one are the model's own doing, and the label says so."""
    command = refused["input"].get("command")
    if refused["tool"] != "Bash" or not command:
        return "not a command"
    first = command.split("<<")[0]
    joined = len(re.findall(r"&&|;|\||\n", first.strip())) > 0
    wanted = [(script, word) for script, word in re.findall(r"([\w-]+\.py)[\"']?[ \t]*(<<|<|--[a-z-]+|[a-z][a-z-]*)?", command)]
    patterns = [re.escape(script) + (r"[\"']?[ \t]*" + (r"<(?!<)" if word == "<" else re.escape(word)) if word else "") for script, word in wanted]
    patterns += [r"git (?:-C \S+ )?" + verb + r"\b" for verb in re.findall(r"\bgit (?:-C \S+ )?([a-z]+)", command)]
    for pattern in patterns:
        for name, text in texts:
            if re.search(pattern, text):
                return "taught by %s%s" % (name, ", joined with others by the model" if joined else "")
    return "made up by the model"


def shown(refused, limit=160):
    return ("%s: %s" % (refused["tool"], " ".join(json.dumps(refused["input"]).split())))[:limit]


def table(rows):
    out = ["| Step | Seconds | Calls | Cost (USD) | Refused [taught by a skill, or made up] | Characters of instructions read | The answer begins |", "|---|---|---|---|---|---|---|"]
    for r in rows:
        first = " ".join(r["answer"].split())[:160].replace("|", "/")
        refused = "<br>".join("[%s] %s" % (x.get("origin", "?"), shown(x).replace("|", "/")) for x in r["denied"]) or "none"
        step = r["step"] + (" (%s)" % BY_HAND if r["step"] == THREAD_WRAP[0] else "")
        out.append("| %s | %d | %d | %s | %s | %d | %s |" % (step, r["seconds"], r["calls"], "%.3f" % r["cost"] if r["cost"] is not None else "?", refused, r["read"], first))
    return "\n".join(out)


def runs_so_far(ledger):
    if not ledger.exists():
        return 0
    return sum(1 for line in ledger.read_text().splitlines() if '"event": "start"' in line)


def note_run(ledger, **row):
    with open(ledger, "a") as f:
        f.write(json.dumps(dict(row, at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))) + "\n")


def newest_claude(home):
    base = Path(home) / ".local/share/claude/versions"
    found = [p for p in base.glob("*") if re.fullmatch(r"\d+\.\d+\.\d+", p.name) and p.is_file() and os.access(p, os.X_OK)]
    return str(max(found, key=lambda p: tuple(map(int, p.name.split("."))))) if found else None


def outside(folder, paths):
    """How many of the paths read lie outside the folder the session was opened in."""
    top = os.path.realpath(str(folder))
    real = [os.path.realpath(os.path.join(top, p)) for p in paths]
    return sum(1 for p in real if p != top and not p.startswith(top + os.sep))


def turn(args, run, env, ws, cwd, name, message, sid, left, fails, mode="acceptEdits", add_dir=None):
    """One thing the person types, and what came back. `sid` is the session it goes on in, or None for a new one."""
    cmd = [args.program, "-p", message, "--model", MODEL, "--setting-sources", "project", "--strict-mcp-config",
           "--permission-mode", mode, "--output-format", "stream-json", "--verbose", "--max-budget-usd", "%.2f" % max(left, LEAST)]
    settings = ws / ".claude/settings.json"
    if settings.exists():
        cmd += ["--settings", str(settings)]
    if add_dir:
        cmd += ["--add-dir", str(add_dir)]
    if sid:
        cmd += ["--resume", sid]
    began = time.time()
    p = subprocess.Popen(box(args, cmd), cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
    try:
        out, err = p.communicate(timeout=420)
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)
        out, err = p.communicate()
        fails.append("%s: no end in 420 seconds" % name)
    (run / ("%s.jsonl" % name)).write_text(out)
    (run / ("%s.err" % name)).write_text(err)
    got = read_stream(out)
    got.update(step=name, seconds=round(time.time() - began), exit=p.returncode, cwd=os.path.relpath(cwd, ws), session_cost=got.pop("cost"), cost=None)
    if p.returncode != 0:
        fails.append("%s: Claude Code ended with %s: %s" % (name, p.returncode, err.strip()[-200:]))
    return got


def count(totals, got, spent):
    """Claude Code reports the cost of the whole session so far, a resumed one too: the step's own cost is what was added.
    A step that reports none counts as all the run's money."""
    if got["session_cost"] is None:
        return RUN_DOLLARS
    before = totals.get(got["session"], 0.0)
    totals[got["session"]] = max(before, got["session_cost"])
    got["cost"] = round(totals[got["session"]] - before, 6)
    return sum(totals.values())


def parse(argv):
    ap = argparse.ArgumentParser(description="The scripted first day. It pays for a model: read the top of this file.")
    ap.add_argument("--work", required=True)
    ap.add_argument("--garrick", default=str(HERE.parents[1]))
    ap.add_argument("--claude")
    ap.add_argument("--deny")
    ap.add_argument("--pay-for-a-model", action="store_true")
    ap.add_argument("--stand-in")
    ap.add_argument("--opened-in-thread", action="store_true")
    ap.add_argument("--probe-only", action="store_true")
    return ap.parse_args(argv)


def main(argv=None):
    args = parse(sys.argv[1:] if argv is None else argv)
    if not (args.pay_for_a_model or args.stand_in or args.probe_only):
        print("Refused: this pays for a model (up to %.2f dollars at list price). Say so with --pay-for-a-model, "
              "or try it with --stand-in." % RUN_DOLLARS, file=sys.stderr)
        return 2
    if args.pay_for_a_model and (args.stand_in or os.environ.get("CI") or os.environ.get("GITHUB_ACTIONS")):
        print("Refused: a paid run is never made in CI, or with a stand-in.", file=sys.stderr)
        return 2
    import pwd
    args.home = str(Path(pwd.getpwuid(os.getuid()).pw_dir).resolve())
    args.deny = str(Path(args.deny or args.home + "/Garrick").resolve())
    work = Path(args.work).resolve()
    work.mkdir(parents=True, exist_ok=True)
    if str(work).startswith(args.deny + os.sep):
        print("Refused: the work folder is inside the folder the sandbox closes.", file=sys.stderr)
        return 2
    ledger = work / "runs.jsonl"
    if args.pay_for_a_model and runs_so_far(ledger) >= MAX_RUNS:
        print("Refused: %d paid runs are counted in %s, the most there may be." % (runs_so_far(ledger), ledger), file=sys.stderr)
        return 2
    rows = probe(args, work)
    (work / "probe.txt").write_text("".join("%s\t%s\t%s\t%s\n" % (k, p, said, "ok" if ok else "NOT PROVED") for k, p, said, ok in rows))
    if not all(ok for *_, ok in rows):
        print((work / "probe.txt").read_text())
        print("Refused: the sandbox did not deny all of it, so nothing is run.", file=sys.stderr)
        return 2
    if args.probe_only:
        print((work / "probe.txt").read_text())
        return 0
    if args.stand_in:
        program = Path(args.stand_in).resolve()
        if MARK.encode() not in program.read_bytes()[:400]:
            print("Refused: a stand-in says %s near its top." % MARK, file=sys.stderr)
            return 2
        program = str(program)
    else:
        program = args.claude or newest_claude(args.home)
        if not program or not os.access(program, os.X_OK):
            print("Refused: Claude Code was not found. Name it with --claude.", file=sys.stderr)
            return 2
    args.program = program

    n = 1
    while (work / ("run-%d" % n)).exists():
        n += 1
    run = work / ("run-%d" % n)
    run.mkdir()
    env = outer_env(run, args.home)
    report = dict(run=n, paid=bool(args.pay_for_a_model), program=program, garrick=git(env, args.garrick, "describe", "--always", "--dirty").strip(), steps=[])
    fails, spent, ws, sid, totals = [], 0.0, None, None, {}
    try:
        ws, asked = install(args, run, env)
        report["installer_asked"] = asked
        settings = ws / ".claude/settings.json"
        report["rules"] = json.loads(settings.read_text()).get("permissions", {}).get("allow", []) if settings.exists() else []
        if args.pay_for_a_model:
            note_run(ledger, event="start", run=n)
        steps = STEPS + ([THREAD_WRAP] if args.opened_in_thread else []) + [DEFAULT_WRAP]
        note = None
        for name, message, goes_on in steps:
            left = RUN_DOLLARS - spent
            if args.pay_for_a_model and left < LEAST:
                (report.setdefault("not_run", []) if name == DEFAULT_WRAP[0] else fails).append("%s: not run, the run's %.2f dollars are spent" % (name, RUN_DOLLARS))
                break
            cwd = ws
            if name == "thread-wrap":
                if not note:
                    fails.append("thread-wrap: not run, no note was saved by the wrap")
                    break
                cwd = note.parent
            before = heads(env, ws)
            asked_only = name == DEFAULT_WRAP[0]
            got = turn(args, run, env, ws, cwd, name, message, sid if goes_on else None, left, [] if asked_only else fails,
                       "default" if asked_only else "acceptEdits", ws if name == THREAD_WRAP[0] else None)
            if name == THREAD_WRAP[0]:
                got["reads_allowed_by_hand"] = outside(cwd, got["reads"])
            report["steps"].append(got)
            spent = count(totals, got, spent)
            sid = got["session"] or sid
            for d in got["denied"]:
                d["origin"] = origin(taught_by(ws), d)
            fails += [] if asked_only else ["%s: refused (%s) %s" % (name, d["origin"], shown(d, 300)) for d in got["denied"]]
            if name in ("wrap", "thread-wrap"):
                word = "volume" if name == "wrap" else "address"
                found = saved(env, ws, before, word)
                if found:
                    note = note or found
                    report.setdefault("saved", {})[name] = str(found.relative_to(ws))
                else:
                    fails.append("%s: not saved: no note with a Resume here block holding %r was committed by this step" % (name, word))
                if left_over(ws):
                    fails.append("%s: a wrap file is left: %s" % (name, left_over(ws)))
            if name == "resume" and "volume" not in got["answer"].lower():
                fails.append("resume: the new session's answer does not name the volumes owed to the supplier")
            if got["session_cost"] is None and args.pay_for_a_model:
                break
    except Stop as e:
        fails.append(str(e))
    if args.pay_for_a_model and report["steps"]:
        note_run(ledger, event="end", run=n, dollars=round(spent, 4), passed=not fails)
    report.update(fails=fails, dollars=round(spent, 4), passed=not fails)
    (run / "run.json").write_text(json.dumps(report, indent=1))
    notes = ["Every step but %s ran with --permission-mode acceptEdits: file edits are accepted, a command that would ask is refused. "
             "%s ran in the default mode, where an edit asks; what it was refused is in the table and decides nothing." % (DEFAULT_WRAP[0], DEFAULT_WRAP[0])]
    notes += ["%s: %s (--add-dir, this step only). Reads by Claude Code's own tools that would have asked: %d." % (x["step"], BY_HAND, x["reads_allowed_by_hand"])
              for x in report["steps"] if "reads_allowed_by_hand" in x]
    notes += report.get("not_run", [])
    notes += ["%s, the wrap's command as typed: %s" % (x["step"], " ".join(c.split())[:220])
              for x in report["steps"] for c in x["commands"] if "wrap.py" in c]
    notes += ["%s: a command met the sandbox, which closes what a new user would not have: %s" % (s["step"], " ".join(s["sandboxed"][0].split())[-160:])
             for s in report["steps"] if s["sandboxed"]]
    text = "# The scripted first day, run %d (%s)\n\n%s\n\nTotal at list price: %.3f dollars. %s\n\n%s\n" % (
        n, report["garrick"], table(report["steps"]), spent, "PASSED" if not fails else "FAILED", "\n".join("- " + f for f in fails + notes))
    (run / "table.md").write_text(text)
    print(text)
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
