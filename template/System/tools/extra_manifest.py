#!/usr/bin/env python3
"""One manifest per extra (#872): what an extra needs, what it costs, how to tell that it works, and what leaves the machine.

Each extra ships `extra.json` in its own folder: `extras/<name>/extra.json` in Garrick. In a workspace it sits beside the extra's copy,
such as `System/status/extra.json`, and in the copy of Garrick that the install keeps outside the workspace. This module is the schema and
its loader, standard library only: `problems()` says what is wrong with one manifest, `problems_all()` with a set of them, `load()` reads
one, `found()` finds every one a workspace can see, `ordered()` puts them in the order to set them up, and `evaluate()` says whether an
extra is installed, switched on and healthy.

It reads; it never writes. A check that runs a command runs a script inside the extra's own folder, with this Python, no shell and a time
limit of ten seconds at most. A check that needs the network is not run unless GARRICK_EXTRAS_NETWORK=1. A manifest names a secret and
where it is kept, never its value. Where an extra already has a notice of what leaves the machine, its manifest points at the notice and
never restates it.

    python3 extra_manifest.py check FILE...        what is wrong with each manifest, or ok; exit 1 when one is wrong
    python3 extra_manifest.py list --workspace W   every extra the workspace can see, in the order to set them up, with its
                                                   needs, time, cost and state, as JSON, running no command
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

SCHEMA = 1
FILE_NAME = "extra.json"
# The seven extras Garrick ships, in the order a list shows them when nothing else decides.
KNOWN = ("status", "jobs", "cmux", "hooks", "mods", "fetch", "remote")
# Where an extra that is copied into a workspace keeps its folder there: install.py's EXTRAS, which a test holds this to.
WORKSPACE_PLACES = {"status": "System/status", "jobs": "System/jobs", "cmux": "System/cmux", "remote": "System/remote"}
# The copy of Garrick that the install keeps outside the workspace, under the home folder (install.py's KEPT_RELEASE).
KEPT_RELEASE = ("Library", "Application Support", "Garrick", "garrick")
KEYS = {"schema", "name", "title", "summary", "page", "requires", "secrets", "installed", "on", "health_checks", "setup_time",
        "cost", "leaves_machine"}
OPTIONAL = {"on"}
KINDS = ("file", "setting", "launchd", "command", "http", "any")
TIMEOUT_MAX = 10
NETWORK_ENV = "GARRICK_EXTRAS_NETWORK"
NAME_RE = re.compile(r"^[a-z][a-z0-9-]{0,30}$")
LABEL_RE = re.compile(r"^garrick\.[a-z0-9][a-z0-9.-]{0,60}$")
SCRIPT_RE = re.compile(r"^\{extra\}/[A-Za-z0-9_][A-Za-z0-9_./-]*\.py$")
LOOPBACK_RE = re.compile(r"^http://(127\.0\.0\.1|localhost)(:[0-9]{1,5})?(/[A-Za-z0-9_./-]*)?$")
POINTER_RE = re.compile(r"^(extras|docs)/[A-Za-z0-9_./-]+(#[A-Z][A-Z0-9_]*)?$")
PAGE_RE = re.compile(r"^(extras|docs)/[A-Za-z0-9_./-]+\.md(#[a-z0-9-]+)?$")
# What a secret's value looks like: a long run of letters and digits, both, with no space. A manifest holds none.
SECRET_LIKE = re.compile(r"(?<![A-Za-z0-9_/.-])(?=[A-Za-z0-9_-]*[0-9])(?=[A-Za-z0-9_-]*[A-Za-z])[A-Za-z0-9_-]{24,}(?![A-Za-z0-9_/-])")
TEXT_MAX = 300


# --------------------------------------------------------------------------- the schema

def _text(v: Any, most: int = TEXT_MAX) -> bool:
    return isinstance(v, str) and bool(v.strip()) and len(v) <= most and v == v.strip()


def _place(v: Any) -> bool:
    """A path a check may read: inside the workspace (relative) or under the home folder (`~/`), never absolute, never `..`."""
    if not isinstance(v, str) or not v or v.startswith("/") or "\\" in v or "\x00" in v:
        return False
    rest = v[2:] if v.startswith("~/") else v
    return not rest.startswith("~") and all(p not in ("", ".", "..") for p in rest.split("/"))


def _check_problems(c: Any, where: str, top: bool) -> List[str]:
    """What is wrong with one check. `top`: a check of its own in `health_checks`, which says in `what` what it looks for."""
    if not isinstance(c, dict):
        return ["%s is not an object" % where]
    kind = c.get("kind")
    if kind not in KINDS:
        return ["%s has kind %r, which is none of %s" % (where, kind, ", ".join(KINDS))]
    allowed = {"kind", "what"} | {"file": {"path"}, "setting": {"file", "key", "contains", "equals"}, "launchd": {"label"},
                                  "command": {"argv", "expect", "timeout"}, "http": {"url", "expect"}, "any": {"of"}}[kind]
    out = ["%s has a key no %s check takes: %s" % (where, kind, k) for k in sorted(set(c) - allowed)]
    if top and not _text(c.get("what"), 120):
        out.append("%s says in no `what` what it looks for" % where)
    elif "what" in c and not _text(c.get("what"), 120):
        out.append("%s has a `what` that is not plain text" % where)
    if kind == "file":
        if not _place(c.get("path")):
            out.append("%s has a path that is not inside the workspace or under ~/" % where)
    elif kind == "setting":
        if not _place(c.get("file")) or not str(c.get("file")).endswith(".json"):
            out.append("%s reads a file that is not a .json inside the workspace or under ~/" % where)
        if not isinstance(c.get("key"), str) or not re.match(r"^[A-Za-z0-9_-]+(\.[A-Za-z0-9_-]+)*$", c.get("key") or ""):
            out.append("%s has no dotted key" % where)
        if ("contains" in c) == ("equals" in c):
            out.append("%s needs one of contains and equals" % where)
        if "contains" in c and not _text(c.get("contains"), 120):
            out.append("%s has a contains that is not text" % where)
        if "equals" in c and not isinstance(c.get("equals"), (str, bool, int)):
            out.append("%s has an equals that is not a plain value" % where)
    elif kind == "launchd":
        if not isinstance(c.get("label"), str) or not LABEL_RE.match(c["label"]):
            out.append("%s names a launchd label that is not one of Garrick's (garrick.*)" % where)
    elif kind == "command":
        argv = c.get("argv")
        if not isinstance(argv, list) or len(argv) < 2 or not all(isinstance(a, str) and a for a in argv):
            out.append("%s has no argv list of words" % where)
        else:
            if argv[0] != "{python}":
                out.append("%s runs %r: a command check runs {python}, the Python that runs the check" % (where, argv[0]))
            if not SCRIPT_RE.match(argv[1]) or ".." in argv[1].split("/"):
                out.append("%s runs %r: a command check runs a script inside the extra's own folder, {extra}/<script>.py" % (where, argv[1]))
            for a in argv[2:]:
                if ("{" in a or "}" in a) and a != "{workspace}":
                    out.append("%s passes %r: the only name an argument may hold is {workspace}" % (where, a))
        t = c.get("timeout")
        if not (isinstance(t, int) and not isinstance(t, bool) and 1 <= t <= TIMEOUT_MAX):
            out.append("%s has no timeout from 1 to %d seconds" % (where, TIMEOUT_MAX))
        if "expect" in c and not _text(c.get("expect"), 120):
            out.append("%s expects output that is not text" % where)
    elif kind == "http":
        if not isinstance(c.get("url"), str) or not LOOPBACK_RE.match(c["url"]):
            out.append("%s asks an address that is not this Mac's own (http://127.0.0.1 or http://localhost)" % where)
        if "expect" in c and not (isinstance(c["expect"], int) and not isinstance(c["expect"], bool) and 100 <= c["expect"] <= 599):
            out.append("%s expects a status that is not an HTTP status" % where)
    elif kind == "any":
        of = c.get("of")
        if not isinstance(of, list) or len(of) < 2:
            out.append("%s has no list of two or more checks in `of`" % where)
        else:
            for i, sub in enumerate(of):
                out += _check_problems(sub, "%s.of[%d]" % (where, i), False)
    return out


def _pointer_target(repo: Optional[Path], pointer: str) -> Tuple[Optional[Path], str]:
    path, _, const = pointer.partition("#")
    return (repo / path if repo is not None else None), const


def notice_text(repo: Path, pointer: str) -> Optional[str]:
    """The text a notice pointer names: a whole file, or with `#NAME` the string constant NAME in a Python file. None when it is not
    there. Read, never copied into a manifest."""
    path, const = _pointer_target(repo, pointer)
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, AttributeError):
        return None
    if not const:
        return text
    import ast
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return None
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == const for t in node.targets):
            try:
                value = ast.literal_eval(node.value)
            except ValueError:
                return None
            return value if isinstance(value, str) else None
    return None


def problems(m: Any, folder: Optional[str] = None, repo: Optional[Path] = None) -> List[str]:
    """What is wrong with one manifest; [] when the schema accepts it. `folder`: the name of the folder it sits in, which its name must
    be. `repo`: a Garrick to resolve its page and its notice pointers in; without one they are checked for form only."""
    if not isinstance(m, dict):
        return ["the manifest is not a JSON object"]
    out = ["the manifest has a key the schema does not know: %s" % k for k in sorted(set(m) - KEYS)]
    out += ["the manifest has no %s" % k for k in sorted(KEYS - OPTIONAL - set(m))]
    if m.get("schema") != SCHEMA:
        out.append("the manifest's schema is %r, not %d" % (m.get("schema"), SCHEMA))
    name = m.get("name")
    if not isinstance(name, str) or name not in KNOWN:
        out.append("the manifest's name %r is none of Garrick's extras (%s)" % (name, ", ".join(KNOWN)))
    elif folder is not None and folder != name:
        out.append("the manifest's name %r is not its folder's, %r" % (name, folder))
    for k in ("title", "setup_time", "cost"):
        if k in m and not _text(m.get(k), 120):
            out.append("the manifest's %s is not plain text of 120 characters at most" % k)
    if "summary" in m and not _text(m.get("summary")):
        out.append("the manifest's summary is not plain text of %d characters at most" % TEXT_MAX)
    page = m.get("page")
    if "page" in m:
        if not isinstance(page, str) or not PAGE_RE.match(page) or ".." in page.split("/"):
            out.append("the manifest's page is not a Markdown page under docs/ or extras/")
        elif repo is not None and not (repo / page.split("#")[0]).is_file():
            out.append("the manifest's page %s is not there" % page)
    req = m.get("requires")
    if "requires" in m:
        if not isinstance(req, dict) or set(req) - {"extras", "tools"} or not isinstance(req.get("extras"), list) \
                or not isinstance(req.get("tools"), list):
            out.append("the manifest's requires is not {extras: [...], tools: [...]}")
        else:
            for e in req["extras"]:
                if e not in KNOWN or e == name:
                    out.append("the manifest requires %r, which is not another of Garrick's extras" % (e,))
            for i, t in enumerate(req["tools"]):
                if not isinstance(t, dict) or set(t) != {"name", "why"} or not _text(t.get("name"), 60) or not _text(t.get("why"), 160):
                    out.append("requires.tools[%d] is not {name, why}" % i)
    secrets = m.get("secrets")
    if "secrets" in m:
        if not isinstance(secrets, list):
            out.append("the manifest's secrets is not a list")
        else:
            for i, s in enumerate(secrets):
                # Only these two keys: a `value`, a `default` or any other key is refused, so a value has nowhere to go.
                if not isinstance(s, dict) or set(s) != {"name", "kept"} or not _text(s.get("name"), 80) or not _text(s.get("kept"), 200):
                    out.append("secrets[%d] is not {name, kept}: a secret is named, with where it is kept, never given" % i)
    for k in ("installed", "on"):
        if k in m:
            v = m.get(k)
            if not isinstance(v, list) or not v:
                out.append("the manifest's %s is not a list of checks, any one of which says so" % k)
            else:
                for i, c in enumerate(v):
                    out += _check_problems(c, "%s[%d]" % (k, i), False)
    hc = m.get("health_checks")
    if "health_checks" in m:
        if not isinstance(hc, list):
            out.append("the manifest's health_checks is not a list")
        else:
            for i, c in enumerate(hc):
                out += _check_problems(c, "health_checks[%d]" % i, True)
    if "leaves_machine" in m:
        out += _leaves_problems(m.get("leaves_machine"), repo)
    blob = json.dumps(m, ensure_ascii=False)
    for hit in SECRET_LIKE.findall(blob):
        out.append("the manifest holds %s…, which looks like a secret's value: name a secret and where it is kept, never its value"
                   % hit[:4])
    return out


def _leaves_problems(lm: Any, repo: Optional[Path]) -> List[str]:
    if not isinstance(lm, dict):
        return ["leaves_machine is not an object"]
    if set(lm) == {"nothing"}:
        return [] if lm["nothing"] is True else ["leaves_machine.nothing is not true"]
    if set(lm) != {"routes"} or not isinstance(lm.get("routes"), list) or not lm["routes"]:
        return ["leaves_machine is neither {nothing: true} nor {routes: [...]}"]
    out = []
    for i, r in enumerate(lm["routes"]):
        where = "leaves_machine.routes[%d]" % i
        if not isinstance(r, dict) or not _text(r.get("to"), 80):
            out.append("%s says in no `to` where it goes" % where)
            continue
        if ("what" in r) == ("notice" in r):
            out.append("%s needs one of what and notice: where an extra has a notice, the route points at it instead of saying it again"
                       % where)
        if set(r) - {"to", "what", "notice"}:
            out.append("%s has a key a route does not take" % where)
        if "what" in r and not _text(r.get("what"), 200):
            out.append("%s has a what that is not plain text" % where)
        if "notice" in r:
            ptrs = r.get("notice")
            if not isinstance(ptrs, list) or not ptrs:
                out.append("%s has a notice that is not a list of pointers" % where)
                continue
            for p in ptrs:
                if not isinstance(p, str) or not POINTER_RE.match(p) or ".." in p.split("/"):
                    out.append("%s points at %r, which is not a file under extras/ or docs/" % (where, p))
                elif repo is not None and notice_text(repo, p) is None:
                    out.append("%s points at %s, which is not there" % (where, p))
    return out


def problems_all(manifests: Dict[str, dict]) -> List[str]:
    """What is wrong with a set of manifests together: an extra required that has no manifest, and a cycle of requirements."""
    out = []
    for name, m in sorted(manifests.items()):
        for e in (m.get("requires") or {}).get("extras") or []:
            if e not in manifests:
                out.append("%s requires %s, which has no manifest" % (name, e))
    try:
        ordered(manifests)
    except ValueError as exc:
        out.append(str(exc))
    return out


def ordered(manifests: Dict[str, dict]) -> List[str]:
    """The extras' names in the order to set them up: each after every extra it requires, else in KNOWN's order. ValueError on a cycle."""
    rank = {n: i for i, n in enumerate(KNOWN)}
    left = sorted(manifests, key=lambda n: (rank.get(n, 99), n))
    done: List[str] = []
    while left:
        ready = [n for n in left if all(e in done or e not in manifests for e in (manifests[n].get("requires") or {}).get("extras") or [])]
        if not ready:
            raise ValueError("the extras %s require each other in a circle" % ", ".join(left))
        done.append(ready[0])
        left.remove(ready[0])
    return done


# --------------------------------------------------------------------------- reading

def load(path: Path, repo: Optional[Path] = None) -> Tuple[Optional[dict], List[str]]:
    """(manifest, []) when the file reads and the schema accepts it, else (None, what is wrong)."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return None, ["%s does not read: %s" % (path, exc)]
    wrong = problems(data, Path(path).parent.name if Path(path).parent.name in KNOWN else None, repo)
    return (data, []) if not wrong else (None, wrong)


def repo_manifests(repo: Path) -> Dict[str, Tuple[Path, Optional[dict], List[str]]]:
    """Every manifest in a Garrick: {name: (path, manifest or None, what is wrong)}, for each folder under extras/."""
    out = {}
    for folder in sorted(p for p in (Path(repo) / "extras").iterdir() if p.is_dir()):
        path = folder / FILE_NAME
        m, wrong = load(path, repo) if path.is_file() else (None, ["%s has no %s" % (folder.name, FILE_NAME)])
        out[folder.name] = (path, m, wrong)
    return out


def found(ws: Path, home: Optional[Path] = None) -> Dict[str, Tuple[Path, dict]]:
    """Every extra a workspace can see, with a manifest the schema accepts: {name: (manifest path, manifest)}. The workspace's own copy
    of an extra first (System/status/extra.json), else the copy of Garrick kept outside the workspace. Only the seven names and only
    these places are read: a manifest anywhere else is never found, and so never runs."""
    home = Path(home) if home is not None else Path(os.environ.get("HOME") or os.path.expanduser("~"))
    out: Dict[str, Tuple[Path, dict]] = {}
    kept = home.joinpath(*KEPT_RELEASE)
    for name in KNOWN:
        places = []
        if name in WORKSPACE_PLACES:
            places.append(Path(ws) / WORKSPACE_PLACES[name] / FILE_NAME)
        places.append(kept / "extras" / name / FILE_NAME)
        for path in places:
            if path.is_file() and not path.is_symlink():
                m, wrong = load(path)
                if m is not None and m.get("name") == name:
                    out[name] = (path, m)
                    break
    return out


# --------------------------------------------------------------------------- evaluating

def _resolve(ws: Path, home: Path, place: str) -> Path:
    return home / place[2:] if place.startswith("~/") else Path(ws) / place


def _value(data: Any, key: str) -> Tuple[bool, Any]:
    for part in key.split("."):
        if not isinstance(data, dict) or part not in data:
            return False, None
        data = data[part]
    return True, data


def launchd_loaded(run: Callable[[List[str], int], Optional[subprocess.CompletedProcess]]) -> Optional[set]:
    """The labels `launchctl list` names, or None when it does not answer."""
    done = run(["launchctl", "list"], 10)
    if done is None or done.returncode != 0:
        return None
    return {line.split("\t")[-1].strip() for line in done.stdout.splitlines()[1:] if line.strip()}


def default_runner(args: List[str], timeout: int) -> Optional[subprocess.CompletedProcess]:
    """Run a program with no shell, no input and a time limit; None when it does not start or runs out of time."""
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


class Context:
    """What evaluating needs: the workspace, the home folder, whether commands and launchd may be asked (`run`), whether the network
    may be (`network`), the runner, which a test replaces, and with `run` off the launchd agents folder whose plists say installed and on."""

    def __init__(self, ws: Path, home: Optional[Path] = None, run: bool = False, network: Optional[bool] = None,
                 runner: Callable[[List[str], int], Optional[subprocess.CompletedProcess]] = default_runner,
                 python: Optional[str] = None, agents: Optional[Path] = None):
        self.ws = Path(ws)
        # With `run` off, the folder of this Mac's launchd agents (~/Library/LaunchAgents): a launchd check of whether an extra is
        # installed or on is answered by the label's plist in it, the file launchd loads at login. Health is never answered by a file.
        self.agents = Path(agents) if agents is not None else None
        self.home = Path(home) if home is not None else Path(os.environ.get("HOME") or os.path.expanduser("~"))
        self.run = run
        self.network = (os.environ.get(NETWORK_ENV) == "1") if network is None else network
        self.runner = runner
        self.python = python or sys.executable
        self._labels: Any = False

    def labels(self) -> Optional[set]:
        if self._labels is False:
            self._labels = launchd_loaded(self.runner)
        return self._labels


def check_result(c: dict, extra_dir: Path, cx: Context, health: bool = False) -> Optional[bool]:
    """True, False, or None when it was not asked: a command or launchd with `run` off, the network with `network` off. With `run` off
    and an agents folder, a launchd check that is not a health check is answered by the label's plist there."""
    kind = c.get("kind")
    if kind == "file":
        p = _resolve(cx.ws, cx.home, c["path"])
        return p.exists()
    if kind == "setting":
        try:
            data = json.loads(_resolve(cx.ws, cx.home, c["file"]).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return False
        there, value = _value(data, c["key"])
        if not there:
            return False
        if "equals" in c:
            return value == c["equals"] and type(value) is type(c["equals"])
        said = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
        return c["contains"] in said
    if kind == "launchd":
        if not cx.run:
            if cx.agents is None or health:
                return None
            return (cx.agents / (c["label"] + ".plist")).is_file()
        labels = cx.labels()
        return None if labels is None else c["label"] in labels
    if kind == "command":
        if not cx.run:
            return None
        script = extra_dir / c["argv"][1][len("{extra}/"):]
        try:
            script.resolve().relative_to(extra_dir.resolve())
        except (OSError, ValueError):
            return False                       # a script that leads out of the extra's folder never runs
        if not script.is_file():
            return False
        argv = [cx.python, str(script)] + [str(cx.ws) if a == "{workspace}" else a for a in c["argv"][2:]]
        done = cx.runner(argv, min(int(c["timeout"]), TIMEOUT_MAX))
        if done is None or done.returncode != 0:
            return False
        return "expect" not in c or done.stdout.strip() == c["expect"]
    if kind == "http":
        if not cx.network:
            return None
        return _loopback_status(c["url"]) == c.get("expect", 200)
    if kind == "any":
        results = [check_result(sub, extra_dir, cx, health) for sub in c["of"]]
        if any(r is True for r in results):
            return True
        return None if any(r is None for r in results) else False
    return False


def _loopback_status(url: str) -> Optional[int]:
    """The HTTP status this Mac's own address answers `url` with, or None. Held here, not only by the schema: a URL that is not
    http://127.0.0.1 or http://localhost (resolving to loopback only) is never asked; no proxy from the environment is used, and a
    redirect is never followed, so its own status is the answer."""
    import ipaddress
    import socket
    import urllib.error
    import urllib.parse
    import urllib.request
    if not isinstance(url, str) or not LOOPBACK_RE.match(url):
        return None
    try:
        host = urllib.parse.urlsplit(url).hostname
        if host == "localhost":
            addrs = {a[4][0] for a in socket.getaddrinfo(host, None)}
            if not addrs or not all(ipaddress.ip_address(a.split("%")[0]).is_loopback for a in addrs):
                return None
        elif host != "127.0.0.1":
            return None
    except (OSError, ValueError):
        return None

    class Refuse(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None

    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), Refuse())
    try:
        with opener.open(url, timeout=5) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except (OSError, ValueError):
        return None


def _any(checks: List[dict], extra_dir: Path, cx: Context) -> Optional[bool]:
    return check_result({"kind": "any", "of": checks}, extra_dir, cx) if len(checks) > 1 else check_result(checks[0], extra_dir, cx)


def evaluate(m: dict, path: Path, cx: Context) -> dict:
    """{installed, on, healthy, failed, unasked} for one manifest. `installed` and `on` are True, False or None (not asked); an extra
    with no `on` is on once installed. Health is asked only of an extra that is installed and on: `healthy` is True when every health
    check passed, False when one failed (its `what` in `failed`), None when one was not asked and none failed."""
    extra_dir = Path(path).parent
    installed = _any(m["installed"], extra_dir, cx)
    on = (_any(m["on"], extra_dir, cx) if m.get("on") else True) if installed else (False if installed is False else None)
    failed, unasked = [], []
    if installed and on:
        for c in m["health_checks"]:
            r = check_result(c, extra_dir, cx, health=True)
            if r is False:
                failed.append(c["what"])
            elif r is None:
                unasked.append(c["what"])
    healthy = None if not (installed and on) else (False if failed else (None if unasked else True))
    return {"installed": installed, "on": on, "healthy": healthy, "failed": failed, "unasked": unasked}


def sends(m: dict) -> List[dict]:
    """What leaves the machine, per route: [{to, what}] or [{to, notice: [pointers]}]; [] when nothing does."""
    lm = m.get("leaves_machine") or {}
    return [dict(r) for r in lm.get("routes") or []]



# --------------------------------------------------------------------------- Settings' rows

PUT_RIGHT = "Ask your assistant to put it right. The page \u201cEvery extra\u201d in the Guide says where to look."
CHECK_KEPT = ("System", "generated", "status.check.json")


def kept_failures(ws: Path) -> Optional[Dict[str, List[str]]]:
    """{extra: [what failed]} from the check's kept result (System/generated/status.check.json): the extras region's findings, by their
    token "<extra>: <what>". None when there is no kept result of this workspace, or the check did not read the extras (no
    System/setup.md, or check_more.py, which holds that check, did not load): then no finding says nothing."""
    ws = Path(ws)
    if not (ws / "System" / "setup.md").is_file():
        return None
    try:
        data = json.loads(ws.joinpath(*CHECK_KEPT).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    mine = {str(ws)}
    try:
        mine.add(str(ws.resolve()))
    except OSError:
        pass
    result = data.get("result") if isinstance(data, dict) else None
    findings = result.get("findings") if isinstance(result, dict) and not result.get("failed") else None
    if data.get("workspace") not in mine or not isinstance(findings, list):
        return None
    if any(isinstance(f, dict) and f.get("path") == "System/tools/check_more.py" and f.get("severity") == "error" for f in findings):
        return None
    out: Dict[str, List[str]] = {}
    for f in findings:
        token = f.get("token") if isinstance(f, dict) and f.get("check") == "extras" else None
        if isinstance(token, str) and ": " in token:
            name, what = token.split(": ", 1)
            out.setdefault(name, []).append(what)
    return out


def sends_line(m: dict) -> str:
    """What leaves the machine, in one line for Settings: each route's destination and what goes, or that its notice says it."""
    parts = []
    for r in sends(m):
        if "notice" in r:
            parts.append("to %s: what its notice says" % r["to"])
        else:
            what = r["what"].rstrip(".")
            parts.append("to %s: %s" % (r["to"], what[0].lower() + what[1:]))
    return "Sends " + "; ".join(parts) + "." if parts else "Sends nothing off this Mac."


def sends_short(m: dict) -> str:
    """A short description of the data and destinations. The full notice stays under the help button."""
    to = list(dict.fromkeys(r["to"] for r in sends(m)))
    if not to:
        return "Sends nothing off this Mac."
    # Match the routes by name. A changed manifest must not put one route's description on another.
    assistant = "the company behind your assistant"
    summary = {
        ("status", (assistant,)): "Ask sends your question and context to %s.",
        ("jobs", (assistant, "your online backups")): "Job requests to %s. Files to %s.",
        ("fetch", ("your mail server", "Telegram", assistant)): "Sign-in: %s. Chat: %s and %s.",
        ("remote", ("a connected assistant",)): "Sends the work you allow to %s.",
    }.get((m.get("name"), tuple(to)))
    if summary:
        return summary % tuple(to)
    return "Sends to %s." % (to[0] if len(to) == 1 else ", ".join(to[:-1]) + " and " + to[-1])


def _asks_launchd(checks: List[dict]) -> bool:
    return any(c.get("kind") == "launchd" or (c.get("kind") == "any" and _asks_launchd(c.get("of") or [])) for c in checks)


def _plist_on(m: dict) -> bool:
    """Whether the extra's `on` is answered by launchd, so with no command run by a plist in the agents folder."""
    return bool(m.get("on")) and _asks_launchd(m["on"])


def settings_rows(ws: Path, home: Optional[Path] = None) -> List[dict]:
    """One row per extra the workspace can see, in the order to set them up, for Settings: {name, title, installed, on, healthy,
    state, why, sends, short, page}. Runs no command and asks no launchd: whether a launchd job is installed or on is its plist in this
    Mac's launchd agents folder, and whether it is healthy comes only from the check's kept result. `state` is the words the row
    shows: Not installed, Not seen, Off, Working, Scheduled, Not working, Not checked yet, Installed. An extra that is on because a
    launchd plist is in that folder, and whose health no check of launchd answers, says Scheduled, never Working: a plist can be there
    and not loaded (N2 of the 0.98.0 confirmation), and only launchctl, which this never runs, could say it is."""
    seen = found(ws, home)
    home = Path(home) if home is not None else Path(os.environ.get("HOME") or os.path.expanduser("~"))
    cx = Context(ws, home, run=False, network=False, agents=home / "Library" / "LaunchAgents")
    kept = kept_failures(ws)
    rows = []
    for name in ordered({n: m for n, (_, m) in seen.items()}):
        path, m = seen[name]
        r = evaluate(m, path, cx)
        failed = list(r["failed"])
        if r["installed"] and r["on"] is not False and kept is not None:
            failed += [w for w in kept.get(name, []) if w not in failed]
        healthy = r["healthy"]
        if failed:
            healthy = False
        elif healthy is None and r["installed"] and r["on"] and kept is not None:
            healthy = True                       # the check asked what this side cannot, and found nothing wrong
        if r["installed"] is False:
            state = "Not installed"
        elif r["installed"] is None:
            state = "Not seen"
        elif failed:
            state = "Not working"
        elif r["on"] is False:
            state = "Off"
        elif healthy and _plist_on(m) and not _asks_launchd(m["health_checks"]):
            state, healthy = "Scheduled", None      # on rests on a plist alone: whether launchd has loaded it is not known here
        elif healthy:
            state = "Working"
        elif r["on"] and kept is None and (Path(ws) / "System" / "setup.md").is_file():
            state = "Not checked yet"            # the check reads the extras here, and has not kept a result yet
        else:
            state = "Installed"
        rows.append({"name": name, "title": m["title"], "installed": r["installed"], "on": r["on"], "healthy": healthy, "state": state,
                     "why": ("Garrick checks that %s, and found otherwise. %s" % ("; ".join(failed), PUT_RIGHT)) if failed else "",
                     "sends": sends_line(m), "short": sends_short(m), "page": m["page"]})
    return rows

def main(argv: Optional[List[str]] = None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description="One manifest per extra: check them, or list the extras a workspace can see.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("files", nargs="+")
    c.add_argument("--repo", help="a Garrick to resolve pages and notices in")
    ls = sub.add_parser("list")
    ls.add_argument("--workspace", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "check":
        bad = 0
        for f in a.files:
            m, wrong = load(Path(f), Path(a.repo) if a.repo else None)
            print("%s: %s" % (f, "ok" if not wrong else "; ".join(wrong)))
            bad += bool(wrong)
        return 1 if bad else 0
    ws = Path(a.workspace)
    cx = Context(ws)
    out = []
    seen = found(ws)
    for name in ordered({n: m for n, (_, m) in seen.items()}):
        path, m = seen[name]
        out.append(dict(name=name, title=m["title"], summary=m["summary"], page=m["page"], requires=m["requires"],
                        setup_time=m["setup_time"], cost=m["cost"], secrets=m["secrets"], **evaluate(m, path, cx), sends=sends(m)))
    print(json.dumps(out, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
