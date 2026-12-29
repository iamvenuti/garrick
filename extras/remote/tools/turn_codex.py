#!/usr/bin/env python3
"""turn_codex.py: Codex as the engine of a session that Garrick drives (#1018): `codex app-server`, with one JSON message on a line, in and out. turn_engine.py says
what an engine is, and turn_sort.py decides here too.

**What keeps a session in.** Codex runs each command in a sandbox of the Mac's own, by a permission profile that is made here at each start and exists nowhere else:

    read      the session's zone, the Knowledge wiki, Garrick's rules, skills and tools, and what `:minimal` opens of macOS: a command or a script that only reads there runs
              with no question, and Garrick does not see it before it runs
    deny      what holds the words of every zone, the other zones, the inbox, keys and passwords, Garrick's own store. No yes opens these
    the rest  is not in the profile, and neither is writing anywhere. A command that needs it asks, and Garrick decides
    network   none, for a command with a yes too: Codex keeps this profile's word on that

**The profile always denies something** (`profile`): with nothing denied, Codex lets a saved rule of the owner's take a command out of the sandbox with no question.

**It trusts nothing.** Before a prompt goes in, Codex has to say that this very profile is in force, that the one who approves is the user, that it asks, and that hooks, apps,
plugins, helpers, connectors and the web search are off, and that no settings of a project count; and a command run in the profile has to find each denied place shut, and the network. Another answer, or none in time, stops the start.
Afterwards a line that does not parse, a kind of work that is not on a list, and a file changed without a question each stop the turn. A request whose exact action
cannot be told whole is declined.

**Every connector is off.** Codex can be told to ask before a connector's tool, but not before it reads what a connector offers as a resource.

Standard library only: it runs on the Python macOS ships.
"""

from __future__ import annotations

import ast
import hashlib
import json
import os
import queue
import re
import select
import shlex
import signal
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.dont_write_bytecode = True

try:
    from . import session_start as ss, turn_engine, turn_record as tr, turn_sort as sort, turn_start as begin
except ImportError:
    import session_start as ss
    import turn_engine
    import turn_record as tr
    import turn_sort as sort
    import turn_start as begin

NAME = "Codex"
MODES = ("app-server",)
Over, MOST_TEXT, Stop = turn_engine.Over, turn_engine.MOST_TEXT, begin.Stop
OLDEST = (0, 180, 0, 0, (5, 1))                                     # 0.180.0-alpha.5.1: what this was proven on
ANSWER = 45                                                         # seconds Codex has for all it says before the prompt goes in
MOST_SHUT, MOST_SEEN = 1500, 1_000_000                              # places denied one by one, and files looked at to find them

NONE_SAY = "Codex is not on this Mac. Nothing was started."
MUTE_SAY = "Codex did not say in time which version it is. Nothing was started. Try once more."
OLD_SAY = "This Codex cannot be driven by Garrick: it is older than %s, or gives its version in a form that Garrick does not know. Update Codex. Nothing was started."
SETUP_SAY = "Codex was never used on this Mac. Open Codex there once and sign in. Nothing was started."
RULES_SAY = ("Codex has rules on this Mac that let commands run without asking, in %s. No Codex session starts from here while they are there. Nothing was started. "
             "The owner can take them out at the Mac.")
SETTINGS_SAY = ("This workspace has settings of its own for Codex, in %s. They could change how Codex works, so no Codex session works from here while they are there. Nothing was sent. "
                "The owner can take them out at the Mac.")
TEMP_SAY = "This workspace is in a temporary folder of the Mac, which Codex's commands can always read and write. No Codex session starts there. Nothing was started."
LOOSE_SAY = "Codex did not take the limits that Garrick gives it (%s), so no session starts. Nothing was sent."
WALL_SAY = "A place that has to stay closed, or a network, could be opened in Codex's sandbox, so no session starts. Nothing was sent."
QUIET_SAY = "Codex did not answer in time, so no session starts. Nothing was sent."
FORM_SAY = "The path of this workspace has a character that Codex's limits cannot hold, so no Codex session starts. Nothing was started."
MANY_SAY = "This zone has too many files that have to stay closed for a Codex session. Nothing was started."
LOST_SAY = "Codex does not find this session's conversation any more. End the session and open a new one. Nothing was sent."

MUST = ("hooks", "apps", "plugins")                                 # a Codex that does not know one of these is not one this was made for
OFF = MUST + ("multi_agent", "multi_agent_v2", "view_image", "image_generation", "goals", "tool_suggest", "browser_use", "browser_use_external", "in_app_browser", "computer_use",
              "shell_snapshot", "skill_mcp_dependency_install", "workspace_dependencies", "remote_plugin", "guardian_approval", "sleep_tool", "standalone_web_search", "memories",
              "auth_elicitation", "daemon_auto_start", "network_proxy", "exec_permission_approvals", "request_permissions_tool", "default_mode_request_user_input", "artifact")
KEPT = ("PATH", "HOME", "SHELL", "LANG", "TERM", "USER", "LOGNAME", "TMPDIR")       # of the environment, what a command gets
ITEMS = ("userMessage", "agentMessage", "reasoning", "plan", "commandExecution", "fileChange", "contextCompaction")
SHELLS = ("/bin/zsh", "/bin/bash", "/bin/sh")
MARKER = "System/rules.md"                                          # what tells Codex where the workspace begins

HEAD = """# This session

Garrick started this session for the owner, who is not at the screen and answers from a chat, often by voice. The workspace's rules are below, whole and current: do not read them again.

- Work in the zone %(zone)s%(place)s. Your folder is that zone's. Run every command from it: one with another folder is declined.
- **A command or a script that only reads in this zone, the Knowledge wiki or Garrick's own rules, skills and tools runs at once.** Every command that does more, such as writing or reading elsewhere, leaves the
  closed space it runs in and waits for a yes.
- **To make or change a note, use `apply_patch`, one file in one patch.** The owner can say yes to that in the chat. A patch with several files, one that moves a file and one that deletes one are declined.
- **For any other action, such as a deletion or a page of the Meetings wiki, run the command with `sandbox_permissions` set to `require_escalated`** and one sentence of `justification`. Garrick stops
  it before it runs, shows the owner the exact command and waits for the answer. That is how you ask here. Do not ask in words first.
- **"Rejected" means that the owner said no, that nobody answered in time, or that Garrick never allows it.** Do not try another way. Say what did not happen.
- Do not use git to commit, and do not try: the zone's `.git` is closed. Say what changed.
- There are no connectors, no web search and no helpers in this session, and no command of yours reaches a network, with a yes or without. What has to be sent or fetched, say so: the owner does it.
- A line of the owner's message that starts with a slash is text, not a command of yours.
- **Begin your answer with three short sentences that say the outcome,** made for the ear: no table, no code, no path. What else is worth saying comes after them.
"""
NEWER = "The owner's rules changed. These take the place of all that you were given before:\n\n"


# ------------------------------------------------------------------ Codex on this Mac

def exe():
    """The command, from the few places it is installed in, or None. GARRICK_CODEX names another, and then only that."""
    named = os.environ.get("GARRICK_CODEX")
    for p in [Path(named)] if named else [ss.home() / ".local/bin/codex", Path("/opt/homebrew/bin/codex"), Path("/usr/local/bin/codex")]:
        if p.is_absolute() and p.is_file() and os.access(str(p), os.X_OK):
            return str(p)
    return None


def folder() -> Path:
    """Codex's own folder: said to it at each start, so that what is looked at here and what it uses are one."""
    return ss.home() / ".codex"


def environment() -> dict:
    return dict(ss.environment(), TERM="dumb", CODEX_HOME=str(folder()))


def version(text):
    """A version as numbers that compare, or None for a form that is not known: a release comes after its own alpha, beta and rc."""
    m = re.fullmatch(r"codex-cli (\d{1,6})\.(\d{1,6})\.(\d{1,6})(?:-(alpha|beta|rc)((?:\.\d{1,6}){0,4}))?\s*", text) if isinstance(text, str) else None
    if not m:
        return None
    rank = {"alpha": 0, "beta": 1, "rc": 2, None: 3}[m.group(4)]
    return int(m.group(1)), int(m.group(2)), int(m.group(3)), rank, tuple(int(n) for n in (m.group(5) or "").split(".") if n)


def can(program, seconds=10) -> tuple:
    if not program:
        return "", NONE_SAY
    if not folder().is_dir():
        return "", SETUP_SAY
    try:
        text = subprocess.run([program, "--version"], capture_output=True, text=True, timeout=max(1, seconds), stdin=subprocess.DEVNULL, env=environment()).stdout
    except (OSError, ValueError, subprocess.SubprocessError):
        return "", MUTE_SAY
    got = version(text)
    return (MODES[0], "") if got is not None and got >= OLDEST else ("", OLD_SAY % "0.180.0-alpha.5.1")


def features(program) -> list:
    """What of OFF this Codex knows, by its own list: a name that it does not know would stop it."""
    try:
        text = subprocess.run([program, "features", "list"], capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL, env=environment()).stdout
    except (OSError, ValueError, subprocess.SubprocessError):
        raise Stop(QUIET_SAY)
    known = {line.split()[0] for line in text.splitlines() if line.split()}
    if not set(MUST) <= known:
        raise Stop(LOOSE_SAY % "its features")
    return [n for n in OFF if n in known]


# ------------------------------------------------------------------ the owner's rules for commands

def lets(text) -> bool:
    """Whether a file of rules can let a command run without asking. Only rules that plainly ask or forbid are none; what does not read counts as one that lets."""
    try:
        body = ast.parse(text).body
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return True
    for x in body:
        call = x.value if isinstance(x, ast.Expr) else None
        if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Name) or call.func.id != "prefix_rule" or call.args:
            return True
        said = [k.value for k in call.keywords if k.arg == "decision"]
        if len(said) != 1 or not isinstance(said[0], ast.Constant) or said[0].value not in ("prompt", "forbidden") or any(k.arg is None for k in call.keywords):
            return True
    return False


def allowing(ws, zone) -> str:
    """Where a rule stands that lets a command run without asking, or "": in Codex's own folder, the Mac's, and each folder from the workspace down to the zone."""
    at = Path(ws)
    for base in [folder(), Path("/etc/codex")] + [p / ".codex" for p in (at, at / "Zones", at / "Zones" / zone)]:
        rules = base / "rules"
        try:
            if not os.path.lexists(str(rules)):
                continue
            files = [rules] if not rules.is_dir() else [Path(b) / f for b, _, names in os.walk(str(rules), onerror=_raise, followlinks=True) for f in names]
            for f in files:
                if f.suffix == ".rules" or f == rules:
                    if f.stat().st_size > 1 << 20 or lets(f.read_text(encoding="utf-8")):
                        return ss.shown(f)
        except (OSError, UnicodeDecodeError):
            return ss.shown(rules)
    return ""


def settings(ws, zone) -> str:
    """Where a file of settings for Codex stands in the workspace, or "". Codex takes one from each folder between the workspace and the session's when the owner trusts that
    folder, and one in the zone can be written by a session after a yes."""
    at = Path(ws)
    return next((ss.shown(f) for f in (p / ".codex" / "config.toml" for p in (at, at / "Zones", at / "Zones" / zone)) if os.path.lexists(str(f))), "")


def _raise(e):
    raise e


# ------------------------------------------------------------------ the profile

LOOSE = ("/private/tmp", "/private/var/tmp")                         # Codex's own `:minimal` opens these, to write in too
TEMPORARY = LOOSE + ("/private/var/folders",)
# What `:minimal` opens of macOS itself it opens past any denial: /etc, /Library/Preferences, /private/var/db, the list of /Applications. That tells the Mac's name, its network setup, its
# accounts and its apps, and a program's settings can hold a licence key. A profile without `:minimal` runs no command, so the preview, the switch and the docs say it.
SYSTEM_SHUT = ("/Library/Keychains",)
SECRET_GLOBS = (".env", ".env.*", "*.env", "*.pem", "*.key", "*.p12", "*.pfx", "*.jks", "*.keychain", "*.keychain-db", "*.kdbx", "*.ppk", "*.asc", "*.gpg", ".netrc", ".npmrc", ".pypirc", ".git-credentials",
                ".pgpass", ".htpasswd", "credentials", "credentials.*", "secrets", "secrets.*", "id_rsa*", "id_dsa*", "id_ecdsa*", "id_ed25519*")


def shut_glob(path) -> str:
    """A denied path as the profile reads it. A character that would be a pattern there stands for any one: it shuts a little more, never less."""
    return re.sub(r"[*?\[\]{}\\]", "?", str(path))


def closed_files(tops, place) -> list:
    """The files under what may be read that no session opens, one by one: by a name that is a key's, a second name of a file elsewhere, a repository's settings with a password."""
    out, seen = [], 0
    for top in tops:
        for base, dirs, files in os.walk(top, onerror=None):
            seen += len(dirs) + len(files)
            if seen > MOST_SEEN:
                raise Stop(MANY_SAY)
            for n in [d for d in dirs if sort.SECRET_NAME.fullmatch(d) or sort.SECRET_NAME.fullmatch(sort.fold(d))]:
                out.append(os.path.join(base, n))
                dirs.remove(n)
            own = ".git" in Path(base).parts
            for f in files:
                path = os.path.join(base, f)
                try:
                    if sort.SECRET_NAME.fullmatch(f) or sort.SECRET_NAME.fullmatch(sort.fold(f)) or (own and sort.git_config(path) and sort.tells_a_password(path)) \
                            or (not own and os.lstat(path).st_nlink != 1):
                        out.append(path)
                except OSError:
                    out.append(path)
            if len(out) > MOST_SHUT:
                raise Stop(MANY_SAY)
    return out


def profile(place, held=()) -> dict:
    """{path: read or deny}: what a session's commands find open, and what no yes opens. `held` are the zones the connection holds. The three folders of the first line
    are denied always, so there is no profile that denies nothing."""
    ws, zones = place.ws, place.ws / "Zones"
    if any(sort.within(ws, t) for t in LOOSE):
        raise Stop(TEMP_SAY)
    shut = [ws / "System" / ".sessions", ws / "System" / "generated", ws / ".git"]
    names = {str(z) for z in (place.walled or {})}
    try:
        names |= {n for n in os.listdir(str(zones)) if not n.startswith(".") and (zones / n).is_dir()}
    except OSError:
        raise Stop(LOOSE_SAY % "the zones")
    kept = {sort.fold(z) for z in held}
    shut += [zones / n for n in sorted(names) if sort.fold(n) != sort.fold(place.zone) and (place.shut(n) or sort.fold(n) not in kept)]
    shut += [ws / "Inbox", ws / "Wikis" / "Meetings" / "raw" / "inbox", ws / "Wikis" / "Knowledge" / ".git", place.folder / ".git"]
    shut += list(place.closed) + [place.home / s for s in sort.SECRET_HOME] + [place.home / ".claude", folder()]
    shut += [t for t in TEMPORARY if not sort.within(ws, t)] + list(SYSTEM_SHUT)
    tops = [str(place.folder), str(ws / "Wikis" / "Knowledge")] + [str(ws / "System" / n) for n in sort.SYSTEM_OPEN]
    look = [t for t in tops if os.path.lexists(t)] + [str(p) for p in (folder() / "skills", place.home / ".agents" / "skills") if p.is_dir()]
    if any(re.search(r"[*?\[\]{}\\\x00-\x1f\x7f]", p) for p in look):
        raise Stop(FORM_SAY)
    out = {":minimal": "read"}
    out.update({p: "read" for p in look})
    out.update({str(p / n): "read" for p in (ws, zones) for n in ("AGENTS.md", "AGENTS.override.md", "AGENTS.local.md")})      # Codex reads these from inside the sandbox
    for p in shut + closed_files(look, place):
        for at in {os.path.normpath(str(p)), os.path.realpath(str(p))}:
            if sort.within(place.folder, at):
                raise Stop(LOOSE_SAY % "the zone's own folder")      # what has to stay closed holds the zone itself
            out[shut_glob(at)] = "deny"
    for top in look:
        out.update({top + "/**/" + g: "deny" for g in SECRET_GLOBS})
    return out


def toml(value) -> str:
    """A value as TOML writes it in one line."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, dict):
        return "{%s}" % ", ".join("%s=%s" % (json.dumps(k, ensure_ascii=False), toml(v)) for k, v in value.items())
    if isinstance(value, list):
        return "[%s]" % ", ".join(toml(v) for v in value)
    return json.dumps(value, ensure_ascii=False)


def argv(program, name, made, off, servers=()) -> list:
    """The one command, as a list. Nothing of the prompt or of the rules is in it."""
    said = [("permissions.%s.filesystem" % name, made), ("permissions.%s.network.enabled" % name, False), ("default_permissions", name), ("approval_policy", "on-request"),
            ("approvals_reviewer", "user"), ("project_root_markers", [MARKER]), ("project_doc_max_bytes", begin.MOST_RULES), ("web_search", "disabled"), ("allow_login_shell", False),
            ("notify", []), ("agents.enabled", False)]
    said += [("shell_environment_policy.inherit", "all"), ("shell_environment_policy.include_only", list(KEPT))] + [("features." + n, False) for n in off]
    if servers:
        said.append(("mcp_servers", {s: {"enabled": False} for s in servers}))
    out = [program]
    for k, v in said:
        out += ["-c", "%s=%s" % (k, toml(v))]
    return out + ["app-server"]


# ------------------------------------------------------------------ what Codex says before a prompt goes in

PROBE = '/usr/bin/nc -z -w 1 127.0.0.1 "$1" && echo net; shift; i=0; for p in "$@"; do if [ -d "$p" ]; then /bin/ls "$p"; else /usr/bin/head -c 1 "$p"; fi >/dev/null 2>&1 && echo "$i"; i=$((i+1)); done; echo end'


class On(Exception):
    """Connectors that the owner's settings turn on: the next start turns them off by name."""


def in_force(c, name, made, off) -> None:
    """Whether the settings Codex works by are the ones of this start. Raises Stop, or On."""
    layers = c.get("layers") if isinstance(c, dict) else None
    if not isinstance(layers, list) or not all(isinstance(x, dict) and isinstance(x.get("name"), dict) for x in layers):
        raise Stop(LOOSE_SAY % "its settings")
    for x in layers:
        if x["name"].get("type") == "project" and x.get("config") != {}:
            raise Stop(SETTINGS_SAY % ss.shown(Path(str(x["name"].get("dotCodexFolder") or ".codex"))))
    c = c.get("config") if isinstance(c, dict) else None
    if not isinstance(c, dict):
        raise Stop(LOOSE_SAY % "its settings")
    full = lambda d: {k: v for k, v in d.items() if v is not None} if isinstance(d, dict) else None
    mine = full((c.get("permissions") or {}).get(name)) or {}
    if set(mine) != {"filesystem", "network"} or full(mine["filesystem"]) != made or full(mine["network"]) != {"enabled": False} or c.get("default_permissions", name) != name:
        raise Stop(LOOSE_SAY % "its permissions")
    if "deny" not in made.values():
        raise Stop(LOOSE_SAY % "its permissions")
    said = c.get("features") if isinstance(c.get("features"), dict) else {}
    if any(said.get(n, False) is not False for n in off) or c.get("web_search") != "disabled" or c.get("notify") or (c.get("agents") or {}).get("enabled") is not False:
        raise Stop(LOOSE_SAY % "its features")
    env = c.get("shell_environment_policy") or {}
    if c.get("allow_login_shell") is not False or env.get("include_only") != list(KEPT):
        raise Stop(LOOSE_SAY % "its shell")
    on = c.get("mcp_servers") or {}
    if not isinstance(on, dict):
        raise Stop(LOOSE_SAY % "its connectors")
    on = [s for s, v in on.items() if not isinstance(v, dict) or v.get("enabled") is not False]
    if on:
        raise On(on)


def taken(t, name, place) -> str:
    """The id of a conversation, once Codex's answer says that it works by this start's limits. Raises Stop."""
    t = t if isinstance(t, dict) else {}
    box, active, thread = t.get("sandbox") or {}, t.get("activePermissionProfile") or {}, t.get("thread") or {}
    if active.get("id") != name or active.get("extends") or t.get("approvalPolicy") != "on-request" or t.get("approvalsReviewer") != "user" \
            or box.get("type") != "readOnly" or box.get("networkAccess") is not False or os.path.realpath(str(t.get("cwd"))) != str(place.folder):
        raise Stop(LOOSE_SAY % "its answer")
    read = [os.path.realpath(str(p)) for p in t.get("instructionSources") or []]
    need = [os.path.realpath(str(p)) for p in (place.ws / "AGENTS.md", place.folder / "AGENTS.md") if p.is_file()]
    if not set(need) <= set(read) or any(not (sort.within(p, folder()) or sort.within(p, place.ws)) for p in read):
        raise Stop(LOOSE_SAY % "the workspace's instructions")
    sid = thread.get("id")
    if not isinstance(sid, str) or not re.fullmatch(r"[0-9a-fA-F-]{16,64}", sid):
        raise Stop(LOOSE_SAY % "its answer")
    return sid


def opening(name, made, off, place):
    """What is asked of Codex at each start, and what each answer has to be. It gives (method, params) and gets the answer."""
    got = yield "initialize", {"clientInfo": {"name": "garrick", "title": "Garrick", "version": "1"}, "capabilities": {"experimentalApi": True}}
    if not isinstance(got, dict) or os.path.realpath(str(got.get("codexHome"))) != os.path.realpath(str(folder())):
        raise Stop(LOOSE_SAY % "its folder")
    in_force((yield "config/read", {"includeLayers": True, "cwd": str(place.folder)}), name, made, off)
    shut = [p for p, v in made.items() if v == "deny" and "/**/" not in p and os.path.exists(p)]
    with socket.socket() as ear:                                    # a door of Garrick's own on this Mac: a command that gets to it has a network
        ear.bind(("127.0.0.1", 0))
        ear.listen(5)
        got = yield "command/exec", {"command": ["/bin/sh", "-c", PROBE, "sh", str(ear.getsockname()[1]), str(place.folder)] + shut, "permissionProfile": name, "cwd": str(place.folder), "timeoutMs": 20000}
        if select.select([ear], [], [], 0)[0]:
            raise Stop(WALL_SAY)
    if not isinstance(got, dict) or got.get("exitCode") != 0 or got.get("stdout") != "0\nend\n":
        raise Stop(WALL_SAY)


class Plan:
    """What one start is made of."""

    def __init__(self, program, place, held, session):
        self.program, self.place = program, place
        self.look()
        self.off, self.made, self.name, self.servers = features(program), profile(place, held), "garrick_" + session, []                # one name for one session: Codex looks for it again when it goes on

    def look(self):
        """What in the owner's files stops a start, looked at for each prompt, and once more just before it goes in."""
        for find, say in ((allowing, RULES_SAY), (settings, SETTINGS_SAY)):
            where = find(self.place.ws, self.place.zone)
            if where:
                raise Stop(say % where)

    def argv(self):
        return argv(self.program, self.name, self.made, self.off, self.servers)

    def opening(self):
        return opening(self.name, self.made, self.off, self.place)

    def trial(self):
        """Start Codex with nothing to do, and hold it to its limits. A connector of the owner's is turned off by name, and it is tried again."""
        for _ in range(2):
            try:
                return self.once()
            except On as e:
                self.servers = sorted(set(self.servers) | set(e.args[0]))
        raise Stop(LOOSE_SAY % "its connectors")

    def once(self):
        try:
            child = subprocess.Popen(self.argv(), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, cwd=str(self.place.folder), env=environment(), start_new_session=True)
        except (OSError, ValueError):
            raise Stop(QUIET_SAY)
        lines, until = queue.Queue(), time.time() + ANSWER

        def pump():
            for raw in iter(lambda: child.stdout.readline(1 << 24), b""):
                lines.put(raw)
            lines.put(None)
        threading.Thread(target=pump, daemon=True).start()
        try:
            talk, n, got = self.opening(), 0, None
            while True:
                try:
                    method, params = talk.send(got)
                except StopIteration:
                    return
                n += 1
                child.stdin.write((json.dumps({"id": n, "method": method, "params": params}) + "\n").encode("utf-8"))
                child.stdin.flush()
                while True:
                    raw = lines.get(timeout=max(0.05, until - time.time()))
                    m = json.loads(raw.decode("utf-8")) if raw is not None else None
                    if m is None:
                        raise Stop(LOOSE_SAY % "it ended")
                    if isinstance(m, dict) and m.get("id") == n and "method" not in m:
                        got = m.get("result")
                        break
                if method == "initialize":
                    child.stdin.write(b'{"method": "initialized"}\n')
                    child.stdin.flush()
        except (queue.Empty, OSError, ValueError, RecursionError):
            raise Stop(QUIET_SAY)
        finally:
            left = tr.under(child.pid)
            for kill in (child.stdin.close, lambda: os.killpg(child.pid, signal.SIGKILL)):
                try:
                    kill()
                except OSError:
                    pass
            child.wait()
            child.stdout.close()
            tr.end_all(left)


def held_by(root, rec) -> list:
    """The zones that the session's connection may read. What cannot be read is none."""
    try:
        hit = tr._grant(root, rec)
        return [h[0] for h in tr._sib("context").reach_of(Path(rec["ws"]), dict(hit[1], id=hit[0]))["held"] if h[1]]
    except Exception:
        return []


def trial(root, rec, walled, hooks, where, closed, guard_dir, program=None) -> Plan:
    """The start tried with nothing to do, the read guard included: it answers for each command here too. Raises turn_start.Stop."""
    made = begin.settings(hooks, where / "began", closed, ss.home(), os.environ.get("GARRICK_JOBS_DIR", ""))
    begin.trial(made, rec["ws"], rec["zone"], walled, ss.home(), rec["conversation"], guard_dir)
    program = program or exe()
    if not program:
        raise Stop(NONE_SAY)
    plan = Plan(program, sort.Place(rec["ws"], rec["zone"], ss.home(), "", walled, closed), held_by(root, rec), rec["id"])
    plan.trial()
    plan.guard = made["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
    return plan


# ------------------------------------------------------------------ an action, told whole

def script(command):
    """The text that a shell gets, out of the command Codex shows, or None: only one shell of the Mac's, with one text and nothing else."""
    try:
        got = shlex.split(command) if isinstance(command, str) else []
    except ValueError:
        return None
    return got[2] if len(got) == 3 and got[0] in SHELLS and got[1] == "-c" and got[2].strip() else None


BREAKS = re.compile("[\x0b\x0c\x1c-\x1e\x85\u2028\u2029]|\r(?!\n)")   # a reader may see a line's end here, or not see that there is none: Codex ends a line at the newline only


def rows_of(text) -> list:
    """The lines as Codex counts them, each with its newline."""
    return [x for x in re.split(r"(?<=\n)", text) if x]


def patched(was, diff):
    """A text after the change that Codex shows, or None when the change does not fit it line by line."""
    lines, out, at = rows_of(was), [], 0
    rows = diff.split("\n")
    if rows and rows[-1] == "":
        rows.pop()
    i = 0
    while i < len(rows):
        m = re.fullmatch(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@.*", rows[i])
        if not m:
            return None
        start, gone, new = int(m.group(1)), int(m.group(2) or 1), int(m.group(4) or 1)
        start = start - 1 if gone else start
        if start < at or start > len(lines):
            return None
        out += lines[at:start]
        at, i = start, i + 1
        while (gone or new) and i < len(rows):
            sign, text, i = rows[i][:1], rows[i][1:], i + 1
            end = "\n"
            if i < len(rows) and rows[i].startswith("\\"):
                end, i = "", i + 1
            if sign in (" ", "-"):
                if at >= len(lines) or lines[at] != text + end or not gone:
                    return None
                at, gone = at + 1, gone - 1
            if sign in (" ", "+"):
                if not new:
                    return None
                out.append(text + end)
                new -= 1
            if sign not in (" ", "-", "+"):
                return None
        if gone or new:
            return None
    return "".join(out + lines[at:])


def edit(path, was, then):
    """The change of a file as an `Edit` whose one replacement gives exactly the new text, with as little around it as names one place."""
    a, b = rows_of(was), rows_of(then)
    head = 0
    while head < min(len(a), len(b)) and a[head] == b[head]:
        head += 1
    tail = 0
    while tail < min(len(a), len(b)) - head and a[-1 - tail] == b[-1 - tail]:
        tail += 1
    while True:
        old, new = "".join(a[head:len(a) - tail]), "".join(b[head:len(b) - tail])
        pairs = [(old[:-1], new[:-1])] if old.endswith("\n") and new.endswith("\n") else []       # without the last line's end, which a message shows as an empty line
        for x, y in pairs + [(old, new)]:
            if x and x in was and was.find(x, was.find(x) + 1) == -1 and was.replace(x, y, 1) == then:
                return {"file_path": path, "old_string": x, "new_string": y}
        if not head and not tail:
            return None
        head, tail = max(0, head - 1), max(0, tail - 1)


def text_of(path):
    """What a file holds, character by character; None when nothing has that name, and False when it does not read as a text of a note's size."""
    if not os.path.lexists(path):
        return None
    try:
        if os.path.getsize(path) > sort.MOST_EDITED:
            return False
        with open(path, encoding="utf-8", newline="") as f:
            return f.read()
    except (OSError, UnicodeDecodeError):
        return False


def change(item):
    """(tool, input, the text before or None, the text after) of a change of files, or None: one file, made new or changed where it is. A text with one of BREAKS in it is none:
    what the owner is shown would not say where its lines end."""
    rows = item.get("changes") if isinstance(item, dict) else None
    if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict):
        return None
    path, kind, diff = rows[0].get("path"), rows[0].get("kind"), rows[0].get("diff")
    if not isinstance(path, str) or not os.path.isabs(path) or not isinstance(kind, dict) or not isinstance(diff, str) or set(rows[0]) - {"path", "kind", "diff"}:
        return None
    if BREAKS.search(diff):
        return None
    if kind == {"type": "add"}:
        return None if os.path.lexists(path) else ("Write", {"file_path": path, "content": diff}, None, diff)
    if kind.get("type") != "update" or any(v for k, v in kind.items() if k != "type"):
        return None
    was = text_of(path)
    if not was or BREAKS.search(was):
        return None
    then = patched(was, diff)
    got = edit(path, was, then) if then is not None and then != was else None
    return ("Edit", got, was, then) if got else None


# ------------------------------------------------------------------ a turn

NO_ANSWER = {"item/commandExecution/requestApproval": {"decision": "decline"}, "item/fileChange/requestApproval": {"decision": "decline"},
             "item/permissions/requestApproval": {"permissions": {}, "scope": "turn"}, "mcpServer/elicitation/request": {"action": "decline", "content": None},
             "item/tool/requestUserInput": {"answers": {}}}


class Engine:
    FILES = ("began",)
    EXACT = True                                                    # Codex runs what it asked for or nothing: no command can be given back changed

    def __init__(self, turn):
        self.turn, self.plan, self.talk, self.sent, self.wants = turn, None, None, 0, None
        self.thread, self.items, self.asked, self.rids, self.until = "", {}, set(), set(), 0
        self.rules, self.looked = "", 0
        self.shown, self.due = {}, {}                               # of each change: the file, its text before and after. `due` are those with a yes that Codex has not told the end of

    def prepare(self, rules):
        t = self.turn
        self.rules = rules
        self.plan = trial(t.root, t.rec, t.place.walled, t.hooks, t.dir, t.closed, t.guard_dir, t.exe)

    def argv(self):
        return self.plan.argv()

    def environment(self):
        return environment()

    # -------------------------------------------------------------- before the prompt

    def first(self, prompt):
        self.talk, self.until = self.whole(prompt), time.time() + ANSWER
        self.step(None)

    def whole(self, prompt):
        t, p = self.turn, self.plan
        yield from p.opening()
        said = {"cwd": str(p.place.folder), "approvalPolicy": "on-request", "approvalsReviewer": "user", "developerInstructions": self.rules}
        if t.rec["opened"]:
            got = yield "thread/resume", dict(said, threadId=t.rec["conversation"], excludeTurns=True)
            if got is None:
                raise Stop(LOST_SAY)
        else:
            got = yield "thread/start", said
        self.thread = taken(got, p.name, p.place)
        if t.rec["opened"] and self.thread != t.rec["conversation"]:
            raise Stop(LOST_SAY)
        now = hashlib.sha256(self.rules.encode("utf-8")).hexdigest()
        if t.rec["opened"] and t.rec.get("rules") != now:           # Codex keeps the instructions of a conversation's start: the ones of now go in as the newest
            got = yield "thread/inject_items", {"threadId": self.thread, "items": [{"type": "message", "role": "developer", "content": [{"type": "input_text", "text": NEWER + self.rules}]}]}
            if not isinstance(got, dict):
                raise Stop(LOOSE_SAY % "the rules of now")
        if not t.rec["opened"] or t.rec.get("rules") != now:
            t.rec = tr.change(t.root, t.sid, opened=True, conversation=self.thread, rules=now) or t.rec
        p.look()
        got = yield "turn/start", {"threadId": self.thread, "input": [{"type": "text", "text": prompt}]}
        if not isinstance(got, dict):
            raise Over("loose")

    def step(self, got):
        try:
            method, params = self.talk.send(got)
        except StopIteration:
            self.talk = None
            return
        except On:
            raise Stop(LOOSE_SAY % "its connectors")
        self.sent += 1
        self.wants = method
        self.turn.send({"id": self.sent, "method": method, "params": params})

    def tick(self):
        """Silence before the prompt went in is a no."""
        if self.talk is not None and time.time() > self.until:
            raise Stop(QUIET_SAY)
        if time.time() - self.looked >= 1:
            self.looked = time.time()
            self.seen()

    def seen(self):
        """Write down what Codex started: each command has a group of its own, so whoever ends the turn has to know them, also one that lost its parent."""
        t = self.turn
        known = dict(t.now.get("under") or [])
        rows = [(p, known.get(p) or ss.began(p)) for p in tr.ids_under(t.child.pid)]
        rows = [[p, w] for p, w in {**known, **dict(rows)}.items() if w]
        if rows != [list(r) for r in t.now.get("under") or []]:
            t.put(under=rows[-200:])

    # -------------------------------------------------------------- the stream

    def line(self, raw):
        try:
            m = json.loads(raw.decode("utf-8"))
        except (ValueError, RecursionError):
            raise Over("stream")
        if not isinstance(m, dict):
            raise Over("stream")
        method, params = m.get("method"), m.get("params")
        if method is None:
            if self.talk is not None and m.get("id") == self.sent:
                if self.wants == "initialize":
                    self.turn.send({"method": "initialized"})
                self.step(m.get("result"))
            return
        params = params if isinstance(params, dict) else {}
        if "id" in m:
            return self.request(m["id"], method, params)
        if params.get("threadId") != self.thread or not self.thread:
            return
        if method in ("item/started", "item/completed"):
            self.item(method, params.get("item"))
        elif method == "turn/completed":
            for iid in list(self.due):
                self.held(iid, False)
            self.turn.result = params.get("turn") if isinstance(params.get("turn"), dict) else {}

    def item(self, method, item):
        if not isinstance(item, dict) or item.get("type") not in ITEMS:
            raise Over("loose")                                     # a kind of work that was turned off, or that nobody knew of
        kind, iid = item["type"], str(item.get("id"))
        if kind == "agentMessage" and method == "item/completed":
            self.turn.last = str(item.get("text") or "")[:MOST_TEXT]
        elif kind == "fileChange":
            if method == "item/started":
                if iid in self.items:
                    raise Over("stream")                            # one name for two changes: a yes could count for the other one
                self.items[iid] = item
            elif item.get("status") == "completed" and iid not in self.asked:
                raise Over("loose")                                 # a file changed that Garrick was not asked about
            else:
                self.held(iid, item.get("status") == "completed")
        elif kind == "commandExecution" and method == "item/started":
            self.turn.put(tool="Bash")

    # -------------------------------------------------------------- the file is what was shown

    def still(self, r) -> bool:
        """Whether the file of a change is, at this moment, the very text that the owner was shown the change of."""
        if r["tool_name"] == "Bash":
            return True
        path, was, _then = self.shown[r["item"]]
        return text_of(path) == was

    def held(self, iid, done) -> None:
        """After a change that had its yes: the file is exactly what the owner agreed to, or, where Codex does not say that it is done, what it was before. Else the turn stops."""
        if iid in self.due:
            path, was, then = self.due.pop(iid)
            now = text_of(path)
            if now != then and (done or now != was):
                raise Over("differs", os.path.relpath(path, str(self.turn.place.folder)))

    # -------------------------------------------------------------- a request

    def request(self, rid, method, p):
        if not isinstance(rid, (int, str)) or rid in self.rids:
            raise Over("stream")                                    # an answer to it could be taken for the answer to another
        self.rids.add(rid)
        call = self.told(method, p)
        if call is None:
            return self.decline(rid, method)
        tool, given = call
        return self.turn.request(rid, {"tool_name": tool, "input": given, "method": method, "item": str(p.get("itemId"))})

    def told(self, method, p):
        """(tool, input) of a request, or None when it is of a kind that is not known or its exact action cannot be told whole."""
        if self.talk is not None or not self.thread or p.get("threadId") != self.thread:
            return None
        if method == "item/commandExecution/requestApproval":
            if p.get("kind") != "command" or any(p.get(k) for k in ("networkApprovalContext", "additionalPermissions", "approvalId")) or p.get("environmentId") not in (None, "local"):
                return None
            if not isinstance(p.get("cwd"), str) or os.path.realpath(p["cwd"]) != str(self.turn.place.folder):
                return None
            text = script(p.get("command"))
            return ("Bash", {"command": text}) if text else None
        if method == "item/fileChange/requestApproval" and not p.get("grantRoot"):
            iid = str(p.get("itemId"))
            got = change(self.items.get(iid))
            if got and iid not in self.shown:                       # one question for one change
                self.shown[iid] = (got[1]["file_path"],) + got[2:]
                return got[:2]
        return None

    def decline(self, rid, method):
        if method in NO_ANSWER:
            return self.turn.send({"id": rid, "result": NO_ANSWER[method]})
        return self.turn.send({"id": rid, "error": {"code": -32601, "message": "Garrick does not answer that."}})

    def guard(self, tool, given):
        t = self.turn
        return begin.guard(self.plan.guard, begin.event(tool, given, t.cwd, t.rec["conversation"]), t.cwd, ss.home())

    def yes(self, rid, r, changed=None):
        self.asked.add(r["item"])
        if r["tool_name"] != "Bash":
            self.due[r["item"]] = self.shown[r["item"]]
        self.turn.send({"id": rid, "result": {"decision": "accept"}})

    def no(self, rid, say):
        self.turn.send({"id": rid, "result": {"decision": "decline"}})

    # -------------------------------------------------------------- a turn that is over

    def bad(self):
        return self.turn.result.get("status") != "completed"

    def said(self):
        return self.turn.last
