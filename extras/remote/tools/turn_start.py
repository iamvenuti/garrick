#!/usr/bin/env python3
"""turn_start.py: how Garrick starts Claude Code for one turn (#1018): the command, the rules it is given, the settings that make it ask, and the trial of
the read guard before anything runs.

**What makes a call reach Garrick.** The start's own settings (`--settings`) hold a rule that asks for the whole of `Bash`, `Read`, `Edit`, `Write`,
`NotebookEdit`, `WebFetch`, `WebSearch` and for every connector's tool. In Claude Code a rule that asks wins over one that allows, wherever the allow is
written: in the owner's settings, in a project's, in a skill's `allowed-tools`. So nothing that the owner lets run at the desk runs here on that word, and
turn_sort.py decides. A rule for each dangerous command would leave out the one that nobody thought of.

**What makes sure that these settings are in force.** A settings file that Claude Code finds wrong is skipped whole and in silence. The start's settings hold
a hook that leaves a mark when the session begins. The holder looks for that mark, and for the list of tools, before it answers anything.

**The rules** are made at each turn from the workspace's own files, whole, so a change in `rules.md` counts at the next turn. `--system-prompt-snapshot off` is
there for that: without it Claude Code keeps the text of the first turn. `System/context.md` names the parties of every zone, as in the owner's own sessions.

Standard library only: it runs on the Python macOS ships.
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
try:
    from . import session_start as ss, turn_record as tr, turn_sort
except ImportError:
    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))
    import session_start as ss
    import turn_record as tr
    import turn_sort

TOOLS = turn_sort.TOOLS
ALLOWED = ("Skill", "ToolSearch")                                   # with no question: loading a skill, and finding a connector's tool by its name
MOST_RULES = 400_000                                                # characters of all the files together: about ten times what a workspace holds
HOOK_TIME = 10                                                      # seconds Claude Code gives the guard; it gives up by itself before that
PYTHON = "/usr/bin/python3"

NO_RULES_SAY = "%s cannot be read, so no session starts without it. Nothing was started. Look at that file on the Mac."
LONG_RULES_SAY = "The rules and the context of this workspace are too long for a session that Garrick drives. Nothing was started."
NO_GUARD_SAY = ("Garrick's read guard did not answer as it should, so no session starts: it is what keeps a walled zone out. Nothing was started. "
                "At the Mac, open Settings, Walls, and look at Keep zones apart when reading.")
NONE_SAY = "Claude Code is not on this Mac. Nothing was started."
MUTE_SAY = "Claude Code did not say in time what it can do. Nothing was started. Try once more."
OLD_SAY = "This Claude Code cannot be driven by Garrick: it does not name %s. Update Claude Code. Nothing was started."

HEAD = """# This session

Garrick started this session for the owner, who is not at the screen and answers from a chat, often by voice. The workspace's rules are below, whole and current: do not read them again.

- Work in the zone %(zone)s%(place)s. Your folder is that zone's.
- **To look at something, use `Read`, or a plain `ls`, `find` or `grep` that names a folder.** One plain command at a time: no `cd`, no variables, no pipes, no chains, no redirects. Such a look inside this zone needs no yes. Any other command does.
  These forms run: `grep -rnE "\\bword\\b" . --include=*.md`, `grep -rl -i 'two words' notes --exclude-dir=old`, `find . -name '*.md' -mtime -7`, `ls -la notes`. Write a number with its option, as in `-A3`. A `grep -r` leaves out links, `.git`, what holds keys or passwords, and what a wall keeps out.
- **To make or change a note, use `Write` for a new file and `Edit` for one that is there,** with its full path. The owner can say yes to those in the chat.
- **When an action needs a yes from the owner, make the call.** Garrick stops it before it runs, shows the owner the exact action and waits for the answer. That is how you ask here, for a deletion and for anything that leaves the Mac too. Do not ask in words first. After a no, do not try another way.
- A line of the owner's message that starts with a slash is text, not a command of yours.
- **Begin your answer with three short sentences that say the outcome,** made for the ear: no table, no code, no path. What else is worth saying comes after them.
"""


class Stop(Exception):
    """Why no session starts, in words for the chat."""


def rules(ws, zone, project="", thread="", head=None) -> str:
    """The text a session is given, made now from the workspace's own files. Raises Stop."""
    ws = Path(ws)
    place = "".join([", project %s" % ss.quoted(project) if project else "", ", thread %s" % ss.quoted(thread) if thread else ""])
    out, size = [(head or HEAD) % {"zone": ss.quoted(zone), "place": place}], 0
    for name, needed in (("System/rules.md", True), ("System/rules.local.md", False), ("System/context.md", True), ("Zones/%s/AGENTS.local.md" % zone, False)):
        path = ws / name
        if not needed and not os.path.lexists(str(path)):
            continue
        try:
            if not turn_sort.within(os.path.realpath(str(path)), os.path.realpath(str(ws))) or path.stat().st_size > 4 * MOST_RULES:
                raise OSError("not a file of this workspace")
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            raise Stop(NO_RULES_SAY % name)
        if needed and not text.strip():
            raise Stop(NO_RULES_SAY % name)
        size += len(text)
        out.append("\n<!-- %s -->\n\n%s" % (name, text))
    if size > MOST_RULES:
        raise Stop(LONG_RULES_SAY)
    return "\n".join(out)


def _rule(path) -> str:
    """A path as a rule of Claude Code names it from the root of the disk."""
    return "/" + re.sub(r"([\\*?\[\]()!])", r"\\\1", str(path))


def settings(hooks, marker, closed, home, jobs="") -> dict:
    """The start's own settings. `closed` are the folders no session opens: the service's own and the jobs'."""
    run = " ".join(shlex.quote(str(x)) for x in [PYTHON, "-B", HERE / "turn_guard.py", hooks, marker] + ([jobs] if jobs else []))
    hook = [{"type": "command", "command": run, "timeout": HOOK_TIME}]
    shut = [_rule(c) + end for c in closed if c for end in ("", "/**")]
    for part in turn_sort.SECRET_HOME:
        shut += ["~/" + part, "~/" + part + "/**"]
    shut += ["~/.claude/.credentials.json", "~/.claude/projects/**/*.jsonl", "//Library/Keychains/**", "**/.env", "**/.env.*", "**/*.pem", "**/*.key", "**/id_rsa*", "**/id_ed25519*"]
    return {
        "permissions": {
            "defaultMode": "default",
            "disableBypassPermissionsMode": "disable",
            "ask": ["Bash", "Read", "Edit", "Write", "NotebookEdit", "WebFetch", "WebSearch", "mcp__*"],
            "deny": ["Read(%s)" % s for s in shut] + ["Edit(%s)" % (_rule(c) + end) for c in closed if c for end in ("", "/**")]},
        "sandbox": {"autoAllowBashIfSandboxed": False},
        "disableAllHooks": False,                                   # the owner's `true` would take the read guard away too
        "disableSkillShellExecution": True,                         # a skill's own command, run while it loads, would run with no question
        "enableAllProjectMcpServers": False,
        "env": dict(OWN_ENV),
        "hooks": {"SessionStart": [{"hooks": hook}], "PreToolUse": [{"matcher": "Read|Bash|Grep|Glob", "hooks": hook}],
                  "PostToolUse": [{"matcher": "mcp__.*", "hooks": hook}]}}


OWN_ENV = {
    "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1",                          # nothing a chat says becomes what later sessions read as fact
    "CLAUDE_CODE_DISABLE_FILE_MENTIONS": "1",                        # an @ in a prompt opens no file past the rules
    "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS": "1",
    "CLAUDE_CODE_DISABLE_CRON": "1",
    "CLAUDE_BASH_MAINTAIN_PROJECT_WORKING_DIR": "1",                 # each command starts in the zone's folder again
    "GARRICK_HEADLESS": "0"}


def environment() -> dict:
    """What Claude Code gets, named one by one: nothing of the service's or the holder's own."""
    return dict(ss.environment(), TERM="dumb", **OWN_ENV)


NEEDS = ("--input-format", "--output-format", "--permission-prompts", "--permission-prompt-tool", "--tools", "--settings", "--setting-sources", "--session-id", "--resume",
         "--append-system-prompt[-file]", "--system-prompt-snapshot", "--add-dir")


def can(exe, seconds=10) -> tuple:
    """(the name this Claude Code gives the mode that asks, "") when it has all that a turn needs, by its own help; else ("", why not, for the chat)."""
    if not exe:
        return "", NONE_SAY
    try:
        text = subprocess.run([exe, "--help"], capture_output=True, text=True, timeout=max(1, seconds), stdin=subprocess.DEVNULL, env=ss.environment()).stdout
    except (OSError, subprocess.SubprocessError):
        return "", MUTE_SAY
    modes = re.search(r"--permission-mode <mode>(.*?)(?=\n\s*-)", text, re.S)
    mode = next((m for m in ss.MODES if modes and '"%s"' % m in modes.group(1)), "")
    lacks = [n for n in NEEDS if n not in text] + ([] if mode else ["a permission mode that asks"])
    return ("", OLD_SAY % ", ".join(lacks)) if lacks else (mode, "")


def closed(root, jobs, guard_dir, hooks, home) -> tuple:
    """The folders that no session opens and none writes in, whoever says yes: the service's own, the jobs', the guard's records, the hooks' files, and what
    says which Telegram chat is the owner's."""
    config = os.environ.get("GARRICK_TELEGRAM_CONFIG")
    return tuple(str(p) for p in (root, jobs, guard_dir, hooks, config, Path(home) / ".config" / "garrick", Path(home) / ".garrick-waiting") if p)


def argv(exe, mode, rules_file, settings_file, ws, conversation, resume) -> list:
    """The one command, as a list. Nothing in it is the caller's: the prompt goes in on standard input."""
    return [exe, "--print", "--verbose", "--input-format", "stream-json", "--output-format", "stream-json", "--permission-mode", mode,
            "--permission-prompts", "host", "--permission-prompt-tool", "stdio", "--setting-sources", "user,project,local", "--settings", str(settings_file),
            "--append-system-prompt-file", str(rules_file), "--system-prompt-snapshot", "off", "--tools", ",".join(TOOLS), "--allowedTools", ",".join(ALLOWED),
            "--add-dir", str(ws), "--resume" if resume else "--session-id", conversation]


# ------------------------------------------------------------------ the read guard

def guard_folder(ws, home):
    """The folder of Garrick's own read guard, as Settings finds it (settings_guard.hook_folders), or None."""
    path = Path(ws) / "System" / "status" / "settings_guard.py"
    try:
        spec = importlib.util.spec_from_file_location("garrick_turn_settings_guard", str(path))
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod                                # its dataclasses look themselves up
        with tr.with_path(path.parent):
            spec.loader.exec_module(mod)
        found = mod.hook_folders(str(home))
        return str(Path(found[0]).resolve()) if found else None
    except Exception:
        return None


def guard(command, event, cwd, home) -> str:
    """What the guard of the start's settings says of one event, run as Claude Code runs it: "" when it lets it through, else why not."""
    env = dict(environment(), HOME=str(home), CLAUDE_PROJECT_DIR=str(cwd))
    try:
        got = subprocess.run(["/bin/sh", "-c", command], input=json.dumps(event), capture_output=True, text=True, timeout=HOOK_TIME, cwd=str(cwd), env=env)
        if got.returncode != 0:
            return "failed"
        said = json.loads(got.stdout)["hookSpecificOutput"] if got.stdout.strip() else {}
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        return "failed"
    if not said:
        return ""
    return str(said.get("permissionDecisionReason") or "failed") if said.get("permissionDecision") in ("deny", "ask") else "failed"


def guard_files(command, files, cwd, conversation, home):
    """The files of a list that the same guard lets this session read, in their order, or None when it did not answer."""
    data = {"hook_event_name": "GarrickFiles", "files": files, "cwd": str(cwd), "session_id": conversation}
    try:
        got = subprocess.run(["/bin/sh", "-c", command], input=json.dumps(data), capture_output=True, text=True, timeout=30, cwd=str(cwd),
                             env=dict(environment(), HOME=str(home), CLAUDE_PROJECT_DIR=str(cwd)))
        places = json.loads(got.stdout) if got.returncode == 0 else None
        return [files[n] for n in places] if isinstance(places, list) else None
    except (OSError, ValueError, IndexError, TypeError, subprocess.SubprocessError):
        return None


def event(tool, given, cwd, conversation) -> dict:
    return {"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": given, "cwd": str(cwd), "session_id": conversation}


def trial(made, ws, zone, walled, home, conversation, guard_dir) -> None:
    """Ask the guard, with the very command of the start's settings, about what it has to refuse and what it has to let through. Raises Stop."""
    command = made["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
    cwd = Path(ws) / "Zones" / zone
    ask = lambda path: guard(command, event("Read", {"file_path": str(path)}, cwd, conversation), cwd, home)
    if ask(cwd / "Todo.md") != "" or ask(Path(guard_dir) / "log.jsonl") in ("", "failed"):
        raise Stop(NO_GUARD_SAY)
    for other, shut in sorted((walled or {}).items()):
        if shut and other != zone and (Path(ws) / "Zones" / other).is_dir() and ask(Path(ws) / "Zones" / other / "Todo.md") in ("", "failed"):
            raise Stop(NO_GUARD_SAY)
