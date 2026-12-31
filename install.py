#!/usr/bin/env python3
"""Install a Garrick workspace.

    python3 install.py                                   asks, one question at a time
    python3 install.py --config FILE.json --target PATH  no questions (guided sessions, tests, demos)
    python3 install.py --update ~/Garrick [--apply]      bring an installed workspace up to this Garrick
    python3 install.py --allowlist ~/Garrick             allow Garrick's own commands there, and nothing else

Python 3.9+, standard library only. Writes nothing outside the target folder.
GARRICK_INSTALL_NO_PAGE=1 puts the Garrick app's files in place without
their first run, for a test suite that installs many workspaces.
"""

import sys

if sys.version_info < (3, 9):
    sys.exit("Garrick needs Python 3.9 or later; this is %d.%d. "
             "Install the Command Line Tools (xcode-select --install) and run it with /usr/bin/python3."
             % sys.version_info[:2])

import argparse
import importlib.util
import json
import os
import plistlib
import posixpath
import re
import shlex
import shutil
import signal
import subprocess
import urllib.parse
from pathlib import Path

REPO = Path(__file__).resolve().parent
TEMPLATE = REPO / "template"
TOOLS = TEMPLATE / "System" / "tools"
# Git fills in this file's lines when GitHub serves a download (export-subst in
# .gitattributes); in a clone they stay as written, and git is asked instead.
VERSION_FILE = REPO / "VERSION"

DEFAULT_TARGET = "~/Garrick"
# Offered instead when the default is Garrick's own folder: a Mac ignores capitals
# in folder names, so a clone at ~/garrick is also ~/Garrick.
OTHER_TARGET = "~/Garrick-workspace"
DEFAULT_ZONES = ["Work", "Personal"]
# macOS privacy protection stops scheduled jobs from reading these folders.
PROTECTED = ["Documents", "Desktop", "Downloads", "Library"]
IGNORED_FILES = {".DS_Store"}

# What of docs/ a workspace gets, in System/garrick-docs/: every page outside
# docs/assets/ and docs/decisions/ (the notes behind the concepts, for
# contributors), and the images those pages show. A file a page only links to
# stays on GitHub, where the Guide sends that link.
DOC_IMAGE = re.compile(r"!\[[^\]]*\]\(\s*<?([^)\s>]+)")
DOC_CODE = re.compile(r"```.*?```|~~~.*?~~~|`[^`\n]*`", re.S)


def shipped_docs(names, read):
    """The files of docs/ a workspace gets, by their paths from docs/, given
    every file there (`names`) and a way to read a page's text (`read`). The
    installer, update.py's shipped() and its release_hashes() all ask this,
    so the three agree on what Garrick writes."""
    names = set(names)
    pages = sorted(n for n in names if n.endswith(".md") and not n.startswith(("assets/", "decisions/")))
    out = set(pages)
    for page in pages:
        for target in DOC_IMAGE.findall(DOC_CODE.sub("", read(page))):
            if target.startswith("/") or re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", target):
                continue                                  # a web address, or none of the docs' own
            image = posixpath.normpath(posixpath.join(posixpath.dirname(page),
                                                      urllib.parse.unquote(target.split("#", 1)[0])))
            if image in names:
                out.add(image)
    return sorted(out)


def docs_files(docs=None):
    """shipped_docs() for a docs folder on disk, by default this Garrick's."""
    docs = Path(docs) if docs is not None else REPO / "docs"
    if not docs.is_dir():
        return []
    names = [p.relative_to(docs).as_posix() for p in docs.rglob("*")
             if p.is_file() and p.name not in IGNORED_FILES and not any(part.startswith(".") for part in p.relative_to(docs).parts)]
    return shipped_docs(names, lambda n: (docs / n).read_text(encoding="utf-8"))
# The tag rule and the tag the questions offer live in the library, beside the
# naming layer: `garrick_lib.TAG_RE`, `TAG_RULE` and `tag_for`. This file is not
# shipped into a workspace, so a copy here could not be reached by the workspace's
# own tools, and `scaffold.py party` offers a tag long after the install.
# The one way to put your own address on the workspace's repositories when git had
# none. docs/commands.md gives the same command; a test keeps them alike.
OWN_ADDRESS = 'for repo in . Wikis Zones/*; do git -C "$repo" config user.email "you@example.com"; done'

# What the assistant may run without asking, when the last question is answered
# yes. Garrick's own tools, named one at a time, as the skills run them: never
# one blanket rule for everything under System/, which would also cover
# whatever the user puts there later. System/tools/release.py, the one tool that
# reaches the network, is not here, nor notifications.py, whose `hooks --install`
# writes the assistants' own settings outside the workspace.
ALLOWED_TOOLS = (
    "System/tools/check.py",
    "System/tools/probe.py",
    "System/tools/scaffold.py",
    "System/tools/wiki_lint.py",
    "System/tools/drift.py",
    "System/tools/next_up.py",
    "System/tools/briefing.py",
    "System/tools/nurture.py",
    "System/tools/fade.py",
    "System/tools/discover.py",
    "System/tools/extract.py",
    "System/skills/intake/intake.py",
    "System/skills/meetings/ingest.py",
    "System/skills/todo/todo.py",
)
# Recall is the one tool a session runs from the folder it was opened in, since
# the tool takes its scope from that folder: a zone is two levels below the
# root, a project three, a thread five. Only its two read-only words are
# allowed, at each of those depths and at the root; `build` and `extract`
# write indexes and sessions, and ask.
RECALL_TOOL = "System/tools/recall.py"
RECALL_WORDS = ("search", "stats", "read")
RECALL_DEPTHS = (0, 2, 3, 4, 5)
# The three commands a first day runs beside the tools above, one word of the
# tool where it has other words, which still ask (#1041): saving a thread's
# place, offering what nobody wrapped, and naming related notes. Spelled from
# the folder a session was opened in, as Recall is.
DAY_COMMANDS = (("System/tools/wrap.py", ""), ("System/tools/recover.py", "offer"), (RECALL_TOOL, "related"))
# git's words that only look at history, or save it on this Mac.
ALLOWED_GIT = ("status", "diff", "log", "add", "commit")
# The words no rule may carry: the first five reach the internet, the rest can
# throw work away. Nor may a rule stop at a folder, `git -C Zones/Work`, which
# would let every git command run there, push included.
REFUSED_GIT = ("push", "pull", "fetch", "clone", "remote",
               "reset", "checkout", "restore", "clean", "rm", "--force")
# Claude Code is the only host with a per-workspace setting, so it is the only
# one that gets rules; Codex's approval setting belongs to the user's account,
# and the installer says which to choose instead. The rules live here, on the
# installer's side, and not in template/, which depends on no one assistant.
CLAUDE_SETTINGS = ".claude/settings.json"
# A path a command line can carry without quotes, so both spellings are worth a rule.
PLAIN_PATH = re.compile(r"^[A-Za-z0-9/._-]+$")
# The extras that live in the workspace, where their pages say to copy them:
# (name, what it is called, [(folder in Garrick, folder in the workspace,
# folders inside it that go elsewhere)]). An extra counts as installed when one
# of its folders is in the workspace; update.py then updates its files as the
# core's, and adds any it lacks. The installer puts one in place itself: the
# status page (#208). The zone guard and
# the Garrick band run from a Garrick you keep outside the workspace, so they
# are not here.
EXTRAS = (
    ("status", "the status page", (("extras/status", "System/status", ()),)),
    ("jobs", "the scheduled jobs", (("extras/jobs", "System/jobs", ()),)),
    ("cmux", "desk, for cmux", (("extras/cmux", "System/cmux", ("desk",)),
                                ("extras/cmux/desk", "System/skills/desk", ()))),
    # Remote access: copied in, never switched on. Turning it on, fetching its runtime and starting its service are the owner's,
    # at the Mac, in Settings. Its own tests stay in the repository.
    ("remote", "remote access", (("extras/remote", "System/remote", ("tests",)),)),
)
# The Ask box's own copy of the jobs extra's agent.py and its deny list (#1042), one source each:
# beside the app's files, never in System/jobs/, which Garrick reads as "the jobs extra is installed".
BESIDE = {"status": (("extras/jobs/agent.py", "System/status/agent.py"),
                     ("extras/jobs/headless-settings.json", "System/status/headless-settings.json"))}
# How long the status extra's first run may take before the installer gives
# up on it and says how to run it by hand.
PAGE_TIMEOUT = 300
# Set to 1, the status extra is put in place but not run: a test suite
# installs hundreds of workspaces and needs the first run in a few of them.
# The Garrick app is then not built either.
NO_PAGE = "GARRICK_INSTALL_NO_PAGE"
# Where a test says the app goes (#1044). "off": it is neither built nor opened. A folder: a scratch
# build goes into it, which macOS is never told about, and nothing is opened; the path that would
# have been opened is written to <folder>/opened. Not set: ~/Applications, and it is opened.
APP_TO = "GARRICK_INSTALL_APP"
# The longest a build may take, in seconds, and the variable a test shortens it with.
BUILD_TIMEOUT = 900
BUILD_LIMIT = "GARRICK_INSTALL_APP_SECONDS"


class InstallError(Exception):
    """A refusal or failure, worded for the person installing."""


def ph(key):
    """A placeholder, spelled without writing the braces literally."""
    return "{" * 2 + key + "}" * 2


def lib():
    sys.dont_write_bytecode = True  # leave template/System/tools free of __pycache__
    if str(TOOLS) not in sys.path:
        sys.path.insert(0, str(TOOLS))
    try:
        import garrick_lib  # noqa: F401
    except ImportError as exc:
        raise InstallError(
            "The installer is missing a piece (template/System/tools/garrick_lib.py). "
            "Download Garrick again, then rerun."
        ) from exc
    return garrick_lib


def app_hash(root):
    """What System/status/app holds in `root` as this Garrick ships it, for the version stamp (#933): the app rebuilds itself only
    from a folder that matches it. "" where the workspace has no such folder. app_hash.py defines the hash."""
    if not (Path(root) / "System" / "status" / "app").is_dir():
        return ""
    lib()                                   # puts template/System/tools on the path
    import app_hash as hashes
    # The agent's files as this Garrick ships them, where the workspace has them: without remote access the app carries none.
    agent = [REPO / "extras" / "remote" / "agent" / n for n in hashes.AGENT if (Path(root) / "System" / "remote" / "agent" / n).is_file()]
    return hashes.source_hash(REPO / "extras" / "status" / "app", agent)


# --------------------------------------------------------------------------- config


OWN_PARTY = "Own affairs"       # what the owner's private party is called: what it holds, never the owner's name


def normalise(raw):
    """Turn a config dict (from JSON or the questions) into one canonical shape."""
    owner = raw.get("owner") or {}
    if isinstance(owner, str):
        owner = {"name": owner}
    zones = []
    for z in raw.get("zones") or DEFAULT_ZONES:
        if isinstance(z, str):
            z = {"name": z}
        zones.append({"name": str(z.get("name", "")).strip(), "holds": str(z.get("holds", "")).strip(),
                      "party": str(z.get("party", "")).strip().strip("`"),
                      "new": "open" if str(z.get("new-parties", "")).strip().lower() == "open" else "walled"})
    parties = []
    owner_name = str(owner.get("name", "")).strip()
    for p in raw.get("parties") or []:
        name = str(p.get("name", "")).strip()
        what = str(p.get("what", "")).strip()
        if name and name.casefold() == owner_name.casefold():
            # The party of the owner's own matters is named by what it holds: the owner's name is said in
            # every note, and a party is named by what it holds, never by the owner.
            name, what = OWN_PARTY, what or "Personal matters, no outside party"
        parties.append({
            "name": name,
            "what": what,
            "zone": str(p.get("zone", "")).strip(),
            "tag": str(p.get("tag", "")).strip().strip("`"),
            "domains": domain_list(p.get("domains")),
            "walled": p.get("walled", True) not in (False, "no", "No", "open"),      # only an explicit no opens a party
        })
    people = []
    for p in raw.get("people") or []:
        people.append({
            "name": str(p.get("name", "")).strip(),
            "party": str(p.get("party", "")).strip().strip("`"),
            "role": str(p.get("role", "")).strip(),
        })
    aliases = []
    for a in raw.get("aliases") or []:
        aliases.append({"heard": str(a.get("heard", "")).strip(), "means": str(a.get("means", "")).strip()})
    # Allowing Garrick's own commands is the last question, and its default is yes;
    # a config file left silent gets the same answer, so a --config run asks nothing.
    allow = raw.get("allow-commands")
    return {
        "owner": {"name": str(owner.get("name", "")).strip(),
                  "description": str(owner.get("description", "")).strip()},
        "zones": zones,
        "parties": parties,
        "people": people,
        "aliases": aliases,
        "allow_commands": True if allow is None else bool(allow),
    }


def domain_list(value):
    """Domains from a config value: a list, or one comma-separated string."""
    if isinstance(value, (list, tuple)):
        value = ",".join(str(v) for v in value)
    out = []
    for part in str(value or "").replace(";", ",").split(","):
        d = part.strip().strip("`").strip().lstrip("@").lower().rstrip(".")
        if d and d not in out:
            out.append(d)
    return out


def domain_problems(label, domains, taken, pl):
    """What is wrong with one party's domains; `taken` maps domain -> party already using it."""
    problems = []
    for d in domains:
        if not pl.is_domain(d):
            problems.append(f'"{d}" for {label} is not a mail domain, such as acmecorp.example.')
        elif pl.is_webmail(d):
            problems.append(f"{d} for {label} is personal webmail, which never names a party. Leave it out.")
        elif d in taken:
            problems.append(f"{d} is given for both {taken[d]} and {label}.")
    return problems


def check_zone_name(name, others, pl):
    """A zone has no note to carry a spoken form, so its name has to say how it
    is said: the strictest of the three naming questions, not just the folder's."""
    ok, reason = pl.is_sayable(name)      # which asks the other two first
    if not ok:
        return f'"{name}" will not work as a zone name: {reason}'
    for other in others:
        if other.lower() == name.lower():
            return f'There is already a zone called {other}.'
        if pl.sounds_alike(name, other):
            return f'"{name}" sounds too much like {other}; pick names that are easy to tell apart.'
    return None


def validate(cfg, pl, described=True):
    """Return a list of problems; empty means the config can be installed. `described` False is
    the questions, which no longer ask what the owner does (#1044)."""
    problems = []
    if not cfg["owner"]["name"]:
        problems.append("The owner's name is missing.")
    if described and not cfg["owner"]["description"]:
        problems.append("The one-line description of what the owner does is missing.")
    if not cfg["zones"]:
        problems.append("At least one zone is needed.")
    seen = []
    for z in cfg["zones"]:
        err = check_zone_name(z["name"], seen, pl)
        if err:
            problems.append(err)
        seen.append(z["name"])
    zone_names = {z["name"] for z in cfg["zones"]}
    tags = []
    domains = {}
    for p in cfg["parties"]:
        label = p["name"] or "a party"
        problems += domain_problems(label, p["domains"], domains, pl)
        domains.update({d: label for d in p["domains"]})
        if not p["name"]:
            problems.append("A party has no name.")
        if p["zone"] not in zone_names:
            problems.append(f'{label} is in zone "{p["zone"]}", which is not one of: {", ".join(sorted(zone_names))}.')
        if not pl.TAG_RE.match(p["tag"]):
            problems.append(f'The tag for {label} ("{p["tag"]}") must be {pl.TAG_RULE}.')
        elif p["tag"] in tags:
            problems.append(f'The tag "{p["tag"]}" is used twice.')
        tags.append(p["tag"])
    for z in cfg["zones"]:
        if z["party"] and z["party"] not in tags:
            problems.append(f'Zone {z["name"]} names "{z["party"]}" as its party, which is not a party tag.')
    for p in cfg["people"]:
        if not p["name"]:
            problems.append("A person has no name.")
        if p["party"] and p["party"] not in tags:
            problems.append(f'{p["name"] or "A person"} belongs to "{p["party"]}", which is not a party tag.')
    for a in cfg["aliases"]:
        if not a["heard"] or not a["means"]:
            problems.append("Each alias needs both what is heard and what it means.")
    return problems


# --------------------------------------------------------------------------- target


def same_folder(a, b):
    """True when two paths name one folder, however they are spelt. Compared by
    device and inode, not by name: a Mac's disk ignores capitals, so ~/garrick is
    ~/Garrick, and a symlink is the folder it points to."""
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False


def within(path, folder):
    """True when `path`, which need not exist yet, is `folder` or sits inside it."""
    p = Path(os.path.abspath(path))
    while not os.path.exists(p) and p != p.parent:
        p = p.parent
    real = p.resolve()
    return any(same_folder(q, folder) for q in (p, *p.parents, real, *real.parents))


def source_overlap(target):
    """How a target meets the folder this installer runs from: "is", "inside", "holds" or None."""
    if within(target, REPO):
        return "is" if same_folder(target, REPO) else "inside"
    if within(REPO, target):
        return "holds"
    return None


def suggestion():
    """The folder a refusal offers: the default, unless the default is Garrick's own folder."""
    return OTHER_TARGET if source_overlap(Path(DEFAULT_TARGET).expanduser()) else DEFAULT_TARGET


def check_target(target, force=False):
    """Refuse a target that would break scheduled jobs, touch home config, mix the
    workspace into Garrick's own folder, or clobber files. Returns it as an absolute path."""
    home = Path.home().resolve()
    t = Path(os.path.abspath(target.expanduser()))
    resolved = t.resolve()
    if resolved == home or resolved in home.parents or within(home, t):
        raise InstallError(f"{t} is your home folder or above it. Pick a folder of its own, such as {suggestion()}.")
    for name in PROTECTED:
        guarded = {home / name, (home / name).resolve()}
        if any(c == g or g in c.parents for c in (t, resolved) for g in guarded) or within(t, home / name):
            raise InstallError(
                    f"Not inside ~/{name}: macOS privacy protection blocks scheduled jobs there. "
                    f"Pick a folder such as {suggestion()}."
                )
    overlap = source_overlap(t)
    if overlap:
        source = "the Garrick folder this installer runs from"
        if overlap == "is" and str(t) == str(REPO):
            problem = f"{t} is {source}."
        elif overlap == "is":
            problem = f"{t} is the same folder as {REPO}, {source}."
        elif overlap == "inside":
            problem = f"{t} is inside {REPO}, {source}."
        else:
            problem = f"{t} holds {REPO}, {source}."
        instead = "of its own" if overlap == "holds" else "outside it"
        raise InstallError(f"{problem} Pick a new folder {instead}, such as {suggestion()}.")
    if t.exists() and not t.is_dir():
        raise InstallError(f"{t} is a file, not a folder.")
    if t.is_dir():
        contents = [p for p in t.iterdir() if p.name not in IGNORED_FILES]
        if contents and not force:
            raise InstallError(f"{t} is not empty. Pick an empty or new folder, or rerun with --force.")
        clashes = [p.name for p in contents if p.name in {"AGENTS.md", "System", "Zones", "Wikis", ".git", ".gitignore", ".claude", ".agents"}]
        if clashes:
            raise InstallError(f"{t} already has {', '.join(sorted(clashes))}; Garrick will not overwrite them.")
    return resolved


def check_git():
    try:
        r = subprocess.run(["git", "--version"], capture_output=True, text=True)
    except FileNotFoundError:
        r = None
    if r is None or r.returncode != 0:
        raise InstallError("git is not installed. Run `xcode-select --install`, let it finish, then rerun.")


# --------------------------------------------------------------------------- writing


class Writer:
    """Every write goes through here, and nothing lands outside the target."""

    def __init__(self, root):
        self.root = root
        self.written = []       # every file, in order, for the stamp's fingerprints

    def _wrote(self, p):
        if p not in self.written:
            self.written.append(p)

    def _inside(self, path):
        p = Path(os.path.abspath(path))
        if p != self.root and self.root not in p.parents:
            raise InstallError(f"Refusing to write outside the workspace: {p}")
        return p

    def mkdir(self, path):
        self._inside(path).mkdir(parents=True, exist_ok=True)

    def write(self, path, text):
        p = self._inside(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        self._wrote(p)

    def copy_file(self, src, dst):
        p = self._inside(dst)
        p.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, p)
        self._wrote(p)

    def copy_tree(self, src, dst, skip=(), fill=None):
        """Copy src into dst, skipping names in `skip`, filling placeholders from `fill`."""
        for item in sorted(src.iterdir()):
            if item.name in skip or item.name in IGNORED_FILES or item.name.startswith("._") or item.name == "__pycache__":
                continue
            name = fill_text(item.name, fill) if fill else item.name
            out = dst / name
            if item.is_dir():
                self.mkdir(out)
                self.copy_tree(item, out, skip=(), fill=fill)
            else:
                p = self._inside(out)
                p.parent.mkdir(parents=True, exist_ok=True)
                if fill:
                    try:
                        text = item.read_text(encoding="utf-8")
                    except UnicodeDecodeError:
                        shutil.copy2(item, p)
                        self._wrote(p)
                        continue
                    p.write_text(fill_text(text, fill), encoding="utf-8")
                    shutil.copymode(item, p)
                else:
                    shutil.copy2(item, p)
                self._wrote(p)

    def symlink(self, link, target_rel):
        p = self._inside(link)
        self._inside(p.parent / target_rel)  # the link must point inside too
        p.parent.mkdir(parents=True, exist_ok=True)
        os.symlink(target_rel, p)


def fill_text(text, values):
    for key, value in values.items():
        text = text.replace(ph(key), value)
    return text


def table(header_lines, rows):
    return header_lines + [lib().table_row(row) for row in rows]


def zone_walled(zone, parties):
    """Whether a zone of the config is walled: its default for new parties is walled, or its own party is (#485)."""
    return zone["new"] != "open" or any(p["walled"] for p in parties if zone["party"] and p["tag"] == zone["party"])


def render_context(template_text, cfg):
    """Replace the example rows of the template's context.md, or of its names.md, with the owner's own."""
    owner = cfg["owner"]
    rows = {
        "Zones": [[z["name"], z["holds"] or f"<What {z['name']} holds>", "yes" if zone_walled(z, cfg["parties"]) else "no"]
                  for z in cfg["zones"]],
        "Parties": [[p["name"], p["what"] or "<What it is>", p["zone"], f"`{p['tag']}`", ", ".join(p["domains"])]
                    for p in cfg["parties"]],
        "People": [[p["name"], f"`{p['party']}`" if p["party"] else "", p["role"]] for p in cfg["people"]],
        "Aliases": [[a["heard"], a["means"]] for a in cfg["aliases"]],
    }
    out, section, i = [], None, 0
    lines = template_text.splitlines()
    while i < len(lines):
        line = lines[i]
        if line.startswith("## "):
            section = line[3:].strip()
        if line.strip().startswith("The rows below are examples"):
            i += 1
            if i < len(lines) and not lines[i].strip() and out and not out[-1].strip():
                i += 1  # drop the blank line that followed it
            continue
        if section == "Me" and line.startswith("<"):
            desc = owner["description"]
            if desc and not desc.endswith((".", "!", "?")):
                desc += "."
            out.append(f"{owner['name']}. {desc}".rstrip())
            i += 1
            continue
        if section in rows and line.startswith("|"):
            header = []
            while i < len(lines) and lines[i].startswith("|"):
                if len(header) < 2:
                    header.append(lines[i])
                i += 1
            out.extend(table(header, rows[section]))
            continue
        out.append(line)
        i += 1
    return "\n".join(out) + "\n"


def ignore_files(zones):
    """The .gitignore of every repository the installer makes, and the zone
    template's, which a zone added later copies: {path from the top: text}.
    Garrick's lines sit between two markers, so that your own can go anywhere
    outside them; an update replaces only what is between (see update.py)."""
    lib_ = lib()
    return {path: lib_.ignore_block(lines) for path, lines in lib_.garrick_ignores(zones).items()}


def joined(words, last="and"):
    """"status, diff, log, add and commit", for a sentence."""
    words = list(words)
    return "%s %s %s" % (", ".join(words[:-1]), last, words[-1]) if len(words) > 1 else "".join(words)


def wiki_hook(root):
    """Put the wall check in the wikis' repository, the workspace written into
    it. A pre-commit hook that is not Garrick's is left as it is, and said so,
    since a wiki's hook is not worth an install that stops (#340). "" when done."""
    try:
        lib().install_wall_hook(Path(root) / "Wikis", wiki=True, root=root)
    except lib().MergeHookNotGarricks as exc:
        return str(exc)
    except FileExistsError:
        return ("Wikis already has a pre-commit hook that is not Garrick's, so it was left as it is and the "
                "wikis do not check the walls before a commit. Add this line to it: "
                f"python3 {Path(root) / 'System' / 'tools' / 'check.py'} --staged --walls-only")
    except FileNotFoundError as exc:
        return f"The wikis' wall check could not be installed: {exc}"
    return ""


def claude_allow_rules(zones):
    """The commands Garrick asks to have allowed in a workspace with these
    zones: one prefix rule per tool, and five per repository the installer
    makes, in the shape extras/jobs/headless-settings.json uses. A prefix rule
    matches the start of the command string, so each repository is spelled as
    the skills spell it: a zone's path in quotes, since a zone name may hold a
    space, and plain as well, for the names that need no quotes."""
    rules = ["Bash(python3 %s:*)" % tool for tool in ALLOWED_TOOLS]
    rules += ["Bash(python3 %s%s %s:*)" % ("../" * depth, RECALL_TOOL, word)
              for depth in RECALL_DEPTHS for word in RECALL_WORDS]
    rules += ["Bash(python3 %s%s%s:*)" % ("../" * depth, tool, " " + word if word else "")
              for tool, word in DAY_COMMANDS for depth in RECALL_DEPTHS]
    for repo in [".", "Wikis"] + ["Zones/%s" % z for z in zones]:
        spellings = ['"%s"' % repo] if repo.startswith("Zones/") else []
        if PLAIN_PATH.match(repo):
            spellings.append(repo)          # a name with a space is only ever written in quotes
        rules += ["Bash(git -C %s %s:*)" % (spelling, word)
                  for spelling in spellings for word in ALLOWED_GIT]
    return rules


def read_json_file(path, what):
    """The JSON object in `path`, or {} where there is no file. A file that
    does not read is a refusal, not something to overwrite."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}
    except OSError as exc:
        raise InstallError(f"{what} could not be read: {exc}") from None
    try:
        data = json.loads(text) if text.strip() else {}
    except ValueError as exc:
        raise InstallError(f"{what} is not JSON Garrick can add to ({exc}). It is left as it is; "
                           "allow the commands yourself, as \"The commands it asks to approve\" in Garrick's documentation describes.") from None
    if not isinstance(data, dict):
        raise InstallError(f"{what} does not hold a JSON object, so Garrick cannot add to it.")
    return data


def with_allow_rules(settings, rules):
    """`settings`, read from the assistant's own settings file, with `rules`
    added to permissions.allow. Everything already there stays, in its own
    order, and a rule already there is not added twice: nothing is overwritten.
    Returns (the settings, the rules it added)."""
    perms = settings.setdefault("permissions", {})
    if not isinstance(perms, dict):
        raise InstallError(f'{CLAUDE_SETTINGS} has a "permissions" that is not an object, '
                           "so Garrick cannot add to it.")
    allow = perms.setdefault("allow", [])
    if not isinstance(allow, list):
        raise InstallError(f'{CLAUDE_SETTINGS} has a "permissions.allow" that is not a list, '
                           "so Garrick cannot add to it.")
    added = [rule for rule in rules if rule not in allow]
    allow.extend(added)
    return settings, added


def allowlist_files(root, zones):
    """The two files to write when the commands are allowed: the assistant's
    own settings with Garrick's rules in them, and the workspace's settings
    recording which rules are Garrick's, so an update can replace its own and
    leave the user's. ({path from the top: text}, the rules, those it added)."""
    pl = lib()
    rules = claude_allow_rules(zones)
    settings, added = with_allow_rules(read_json_file(Path(root) / CLAUDE_SETTINGS, CLAUDE_SETTINGS), rules)
    recorded = "/".join(pl.SETTINGS)
    ours = read_json_file(Path(root) / recorded, recorded)
    ours[pl.ALLOWED_COMMANDS] = rules
    return ({CLAUDE_SETTINGS: json.dumps(settings, indent=2) + "\n",
             recorded: json.dumps(ours, indent=2) + "\n"}, rules, added)


def first_settings(root, new=True):
    """The workspace's settings file as a new workspace starts it: what is there (the commands allowed, with
    --force whatever was kept), with one morning summary for all zones under "notifications" when the file
    is new to this install (`new`) and nothing there says otherwise. A file that was there before the
    install, as with --force over a workspace, never gains the key: that workspace keeps one for each zone."""
    pl = lib()
    recorded = "/".join(pl.SETTINGS)
    ours = read_json_file(Path(root) / recorded, recorded)
    if new and "notifications" not in ours:
        ours["notifications"] = {"morning": "all"}
    return json.dumps(ours, indent=2) + "\n"


def allowed_lines(rules):
    """What to say about the rules just written, for either route in."""
    return [
        f"Your assistant may run Garrick's own tools, and git's {joined(ALLOWED_GIT)} inside the workspace, "
        f"without asking each time: {len(rules)} rules in {CLAUDE_SETTINGS}, for Claude Code.",
        f"No rule is for {joined(REFUSED_GIT, 'or')}, or for any other command. Garrick's own tools may also "
        "note where you stopped in Claude's memory folder for this workspace.",
        "Codex has one approval setting for your whole account rather than one per workspace, so there is "
        "nothing to write for it: choose the setting that lets Codex work inside the workspace on its own "
        "and ask before it runs commands outside the workspace or reaches the internet.",
    ]


def workspace_zones(root):
    """The zones of a workspace already installed."""
    zones = Path(root) / "Zones"
    return sorted(d.name for d in zones.iterdir()
                  if d.is_dir() and not d.name.startswith((".", "_"))) if zones.is_dir() else []


def allow_commands(root):
    """--allowlist: write the rules into a workspace already installed, for
    someone who declined the question or installed before it existed. Writes
    the same two files and nothing else, and overwrites neither."""
    root = Path(root).expanduser().resolve()
    if not (root / "AGENTS.md").is_file() or not (root / "System").is_dir():
        raise InstallError(f"{root} does not look like a Garrick workspace.")
    files, rules, added = allowlist_files(root, workspace_zones(root))
    w = Writer(root)
    for rel, text in files.items():
        w.write(root / rel, text)
    print(f"Allowed in {root}: {len(added)} of {len(rules)} rules added to {CLAUDE_SETTINGS}.")
    for line in allowed_lines(rules):
        print("  " + line)
    print("  To save it: git add -- %s %s && git commit -m \"Settings: Garrick's own commands allowed\""
          % (CLAUDE_SETTINGS, "/".join(lib().SETTINGS)))
    return 0


def count(items, one, many):
    return f"{len(items)} {one if len(items) == 1 else many}"


def git_identity_missing(cwd):
    for key in ("user.name", "user.email"):
        r = subprocess.run(["git", "config", "--get", key], cwd=cwd, capture_output=True, text=True)
        if r.returncode != 0 or not r.stdout.strip():
            return True
    return False


def init_repo(path, message, owner_name, local_identity, paths=None):
    """garrick_lib makes the repository, as it does for a zone scaffold.py adds later."""
    pl = lib()
    identity = {"user.name": owner_name, "user.email": pl.LOCAL_EMAIL} if local_identity else None
    try:
        pl.init_repo(path, message, identity, paths)
    except pl.GitError as exc:
        raise InstallError(str(exc)) from None


def source_version():
    """Which Garrick is installing: its commit and that commit's date, and
    whether it came as a download or a clone. A clone with edits not committed
    says so, since its commit no longer tells the whole story."""
    fields = {}
    try:
        for line in VERSION_FILE.read_text(encoding="utf-8").splitlines():
            key, sep, value = line.partition(":")
            if sep and not line.startswith("#"):
                fields[key.strip()] = value.strip()
    except OSError:
        pass
    if fields.get("commit") and "$" not in fields["commit"]:
        return {"commit": fields["commit"], "date": fields.get("date", ""), "from": "download"}

    def git(*args):
        try:
            return subprocess.run(["git", "-C", str(REPO), *args], capture_output=True, text=True, timeout=30)
        except (OSError, subprocess.SubprocessError):
            return None

    top = git("rev-parse", "--show-toplevel")
    if top is not None and top.returncode == 0 and same_folder(Path(top.stdout.strip()), REPO):
        head = git("log", "-1", "--format=%h %cs")
        status = git("status", "--porcelain", "--untracked-files=no")
        if head is not None and head.returncode == 0 and len(head.stdout.split()) == 2:
            commit, date = head.stdout.split()
            return {"commit": commit, "date": date, "from": "clone",
                    "modified": bool(status is not None and status.stdout.strip())}
    return {"commit": "unknown", "date": "", "from": "copy"}


def install(cfg, target, force=False, quiet=False, asked=False):
    """`asked`: the questions were put to a person, so no description of them is needed, and main()
    says what to do next once the app is made."""
    pl = lib()
    cfg = normalise(cfg)
    problems = validate(cfg, pl, described=not asked)
    if problems:
        raise InstallError("The setup has problems:\n  - " + "\n  - ".join(problems))
    check_git()
    root = check_target(Path(target), force=force)
    # Whether this is a new workspace's settings file (#686): only one that did not exist before the
    # install gets one morning summary for all zones. --force over a workspace keeps what it had.
    settings_were_there = root.joinpath(*pl.SETTINGS).exists()
    w = Writer(root)
    w.mkdir(root)

    say = (lambda *a: None) if quiet else print

    # The root: entry point and system folder.
    w.copy_file(TEMPLATE / "AGENTS.md", root / "AGENTS.md")
    w.mkdir(root / "System")
    w.copy_tree(TEMPLATE / "System", root / "System", skip=("context.md", "names.md"))
    w.write(root / "System" / "context.md",
            render_context((TEMPLATE / "System" / "context.md").read_text(encoding="utf-8"), cfg))
    w.write(root / "System" / "names.md",
            render_context((TEMPLATE / "System" / "names.md").read_text(encoding="utf-8"), cfg))
    # The release notes of this Garrick, which the status page shows without fetching anything.
    if (REPO / "CHANGELOG.md").is_file():
        w.copy_file(REPO / "CHANGELOG.md", root / "System" / "garrick-changelog.md")
    # Its docs, which the assistant answers from and the Garrick App's Guide tab shows.
    for rel in docs_files():
        w.copy_file(REPO / "docs" / rel, root.joinpath(*pl.DOCS_COPY, *rel.split("/")))

    # The wikis: one repository for both.
    w.mkdir(root / "Wikis")
    w.copy_tree(TEMPLATE / "Wikis", root / "Wikis")

    # One folder per zone, from the template that System/tools/scaffold.py uses for a zone added later.
    for z in cfg["zones"]:
        zdir = root / "Zones" / z["name"]
        w.mkdir(zdir)
        w.copy_tree(TEMPLATE.joinpath(*pl.ZONE_TEMPLATE), zdir, fill={"ZONE": z["name"]})

    # Skill discovery. Claude Code reads .claude/skills and Codex reads .agents/skills
    # from the session's folder up to its git repository root. Zones and Wikis are
    # their own repositories, so each gets its own pointer at the one skills folder.
    repos = [root, root / "Wikis"] + [root / "Zones" / z["name"] for z in cfg["zones"]]
    for repo in repos:
        for link, points_to in pl.skill_links(root, repo):
            w.symlink(link, points_to)

    for rel, text in ignore_files([z["name"] for z in cfg["zones"]]).items():
        if not rel.startswith("System/"):          # the zone template's comes after the repositories exist
            w.write(root / rel, text)

    local_identity = git_identity_missing(root)
    for repo in repos[1:]:
        init_repo(repo, f"Garrick: {repo.name} created", cfg["owner"]["name"], local_identity)
    # A zone added later is copied from the zone template, so the template keeps the
    # ignore file every zone was just given: its inbox stays out of that zone's history too.
    zone_ignore = "/".join(pl.ZONE_TEMPLATE + (".gitignore",))
    w.write(root / zone_ignore, ignore_files([])[zone_ignore])
    # The commands the assistant may run without asking, on a yes. The two files
    # are the workspace's own from the start, so neither is fingerprinted below:
    # what Garrick wrote is recorded in System/garrick-settings.json instead.
    allowed = []
    if cfg["allow_commands"]:
        files, allowed, _ = allowlist_files(root, [z["name"] for z in cfg["zones"]])
        for rel, text in files.items():
            w.write(root / rel, text)

    # A workspace made now gets one morning summary for all its zones (#686). An update never writes
    # this, so a workspace made before keeps one for each zone; a settings file that already holds
    # notification choices, as with --force over a workspace, is left as it is.
    w.write(root.joinpath(*pl.SETTINGS), first_settings(root, new=not settings_were_there))

    # A workspace made now gets the Garrick App's page itself (#208): the extra in System/status, committed
    # and fingerprinted with the rest, as an update finds one copied in by hand.
    page = put_extra(w, root, "status")

    # Which Garrick this is, and a fingerprint of every file it just wrote, so an
    # update can tell a file still as installed from one the user has changed.
    stamp = source_version()
    stamp["files"] = pl.fingerprints(root, w.written)
    if app_hash(root):
        stamp["app_hash"] = app_hash(root)
    w.write(root.joinpath(*pl.VERSION_STAMP), json.dumps(stamp, indent=2) + "\n")
    # Only what Garrick wrote: with --force the folder may hold the user's own files.
    init_repo(root, "Garrick: workspace created", cfg["owner"]["name"], local_identity,
              paths=("AGENTS.md", "System", ".gitignore", ".claude", ".agents"))

    # Each zone refuses a commit that would carry walled material into its history.
    # It also checks a merge that completes on its own, and reports after a merge or a rebase (#497).
    merge_hook_warnings = []
    for z in cfg["zones"]:
        zdir = root / "Zones" / z["name"]
        w._inside(zdir / ".git" / "hooks" / "pre-commit")
        try:
            pl.install_wall_hook(zdir)
        except pl.MergeHookNotGarricks as exc:      # left as it is, and said; the others are written
            merge_hook_warnings.append(str(exc))
        except (FileExistsError, FileNotFoundError) as exc:
            raise InstallError(f"Could not install the wall check: {exc}")
    # The wikis are read on every side of a wall, so a hand edit committed there is checked too (#340).
    wikis = root / "Wikis"
    w._inside(wikis / ".git" / "hooks" / "pre-commit")
    wiki_hook_warning = wiki_hook(root)
    hooks_path = pl.hooks_path(root)
    # Run once, now everything is committed: the status extra's duties (the check's kept
    # result among them) and Explore's page, so the app has them from its first minute.
    # No page is built (0.98.0); the Mac app is the setup skill's to offer.
    build = page and os.environ.get(NO_PAGE) != "1"
    unbuilt = build_page(root) if build else ""

    say("")
    say(f"Your workspace is ready at {root}")
    say(f"  Zones: {', '.join(z['name'] for z in cfg['zones'])}, each its own folder and history.")
    say("  Two memories, Meetings and Knowledge, under Wikis, both empty for now.")
    say("  Each zone has an Inbox folder: drop mail or any file there, and say \"process the inbox\".")
    walled = [z for z in cfg["zones"] if zone_walled(z, cfg["parties"])]
    say(f"  {count(cfg['zones'], 'zone', 'zones')} ({len(walled)} walled) and {count(cfg['parties'], 'party', 'parties')} "
        f"in System/context.md, {count(cfg['people'], 'person', 'people')} in System/names.md.")
    for warning in merge_hook_warnings:
        say(f"  {warning}")
    if wiki_hook_warning:
        say(f"  {wiki_hook_warning}")
    if hooks_path:
        say(f"  git is set to take its hooks from {hooks_path}, so the wall check will not run before commits.")
        say("  To turn it on, run in each zone: git config core.hooksPath .git/hooks")
    else:
        say("  Each zone checks the walls before every commit." + ("" if wiki_hook_warning else " So do the wikis."))
    if allowed:
        for line in allowed_lines(allowed):
            say("  " + line)
    else:
        say("  No command is allowed in advance, so your assistant asks before each one.")
    if page and not unbuilt:
        if not asked:
            say("  The Garrick app's files are in System/status, and \"Set up Garrick\" makes the app.")
    elif page:
        say(f"  The Garrick app's files are in System/status, but their first run did not finish: {unbuilt}")
        say(f"  To run it again: python3 System/status/status.py --workspace {shlex.quote(str(root))}")
    say("  More zones and parties can come later: ask your assistant.")
    if local_identity:
        say("  git had no name or email set, so commits here carry your name and the address garrick@localhost. "
            "Nothing needs changing.")
        say(f"  To use your own address instead, run this in {root}:")
        say(f"    {OWN_ADDRESS}")
    if not asked:
        say("")
        say(next_line(root))
    return root


def next_line(root):
    return f"Next: open {root} in your Claude or ChatGPT app, or start claude or codex there, and say \"set up Garrick\"."


# --------------------------------------------------------------------------- the parts outside the workspace (#860, #862)

# The band, the Finder menu and the cmux sidebar come on with every install. Each has an off: the key of
# its name in System/garrick-settings.json set to false, which Settings and the setup skill write. The file
# is read here as JSON, since garrick_lib's preferences() keeps only the choices it knows.
PARTS = ("band", "finder", "cmux-sidebar")
# Where the install keeps a copy of this Garrick, outside the workspace, for the band and the sidebar to run
# from. The update replaces it in place, so a path that names it stays right.
KEPT_RELEASE = ("Library", "Application Support", "Garrick", "garrick")
BAND_IN_RELEASE = ("extras", "mods", "garrick-band")
CLAUDE_SETTINGS_FILE = (".claude", "settings.json")
PLUGIN_DIRS = "CLAUDE_CODE_PLUGIN_DIRS"
# Where Claude Code's installers put `claude`, besides PATH.
CLAUDE_PLACES = ((".local", "bin", "claude"), (".claude", "local", "claude"))
# Set to 1, install and update write nothing outside the workspace.
NO_OUTSIDE = "GARRICK_NO_OUTSIDE"
TURN_OFF = {
    "band": 'set "band": false in System/garrick-settings.json, or ask your assistant to turn the band off',
    "finder": 'set "finder": false in System/garrick-settings.json, or ask your assistant to turn the Finder menu off',
    "cmux-sidebar": 'set "cmux-sidebar": false in System/garrick-settings.json, or ask your assistant to turn the sidebar off',
}


def part_markers(root):
    """{part: True or False} for each of PARTS that System/garrick-settings.json names; a value that is not
    true counts as off. {} when there is no file, None when it is there and does not read: an update then
    turns nothing on, and a fresh install reads it as no marker."""
    path = Path(root) / "System" / "garrick-settings.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    return {k: data[k] is True for k in PARTS if k in data}


def set_markers(root, parts):
    """Record each of `parts` as on (true) in System/garrick-settings.json, keeping every other key. Nothing is
    written when the file does not read, or is a link. Written beside the file and renamed over it. Whether it was."""
    path = Path(root) / "System" / "garrick-settings.json"
    if path.is_symlink():
        return False                     # never written through a link, which a rename would replace by a plain file (L5)
    try:
        data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    except (OSError, ValueError):
        return False
    if not isinstance(data, dict):
        return False
    data.update({k: True for k in parts})
    try:
        _replace(path, json.dumps(data, indent=1, ensure_ascii=False) + "\n", new_mode=0o644)
    except ValueError:                   # a lone surrogate reads as JSON and cannot be written back (N3): the file is left
        return False
    return True


def outside_failed(exc):
    """Why a part outside the workspace is not on, from what stopped it: a git that timed out is no OSError (L3), and a settings
    file holding a lone surrogate reads as JSON but cannot be written back, a ValueError (N3). Its file is then left as it is."""
    if isinstance(exc, ValueError):
        return "a settings file it writes holds text that cannot be written back, so the file is left as it is"
    return getattr(exc, "strerror", None) or exc


def _replace(path, text, new_mode=0o600):
    """Write `text` beside `path` and rename it over: the file keeps its mode (a settings file kept private stays
    private), and a new one gets `new_mode`. The file beside is made with that mode, so it is never wider."""
    try:
        mode = path.stat().st_mode & 0o7777
    except FileNotFoundError:
        mode = new_mode
    tmp = path.with_name(".%s.garrick-tmp" % path.name)
    if tmp.exists() or tmp.is_symlink():
        tmp.unlink()
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode & 0o700)
    try:
        os.fchmod(fd, mode)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            fd = None
            f.write(text)
    except BaseException:
        if fd is not None:
            os.close(fd)
        tmp.unlink()
        raise
    os.replace(str(tmp), str(path))


def account_home():
    """The home folder of the account this runs as, whatever HOME says."""
    import pwd
    try:
        return Path(pwd.getpwuid(os.getuid()).pw_dir).resolve()
    except (KeyError, OSError):
        return None


def fake_home():
    """Whether HOME names another folder than the account's: a test's home. There only a program the
    environment names (GARRICK_CLAUDE, GARRICK_CMUX) counts as installed, so no test reaches this Mac's."""
    try:
        return Path.home().resolve() != account_home()
    except (OSError, RuntimeError):
        return True


def _program(path):
    p = Path(path).expanduser()
    return p.is_file() and os.access(str(p), os.X_OK)


def claude_installed():
    """Whether Claude Code is on this Mac: GARRICK_CLAUDE when it is set, else `claude` on PATH or in one of
    CLAUDE_PLACES, or the ~/.claude folder Claude Code keeps. In a fake home, only GARRICK_CLAUDE."""
    named = os.environ.get("GARRICK_CLAUDE")
    if named:
        return _program(named)
    if fake_home():
        return False
    return bool(shutil.which("claude")) or any(_program(Path.home().joinpath(*p)) for p in CLAUDE_PLACES) \
        or (Path.home() / ".claude").is_dir()


def kept_release():
    return Path.home().joinpath(*KEPT_RELEASE)


def is_garrick(top):
    top = Path(top)
    return (top / "install.py").is_file() and (top / "update.py").is_file() and top.joinpath(*BAND_IN_RELEASE).is_dir()


def _copy_ignore(folder, names):
    return [n for n in names if n in (".git", "__pycache__", ".DS_Store")]


def copy_garrick(source, dest):
    """Copy the Garrick at `source` to `dest`, a folder not yet there: for a clone, only the files git tracks, so
    nothing of the clone's own (a virtual environment, build output) leaves it; for a download, the whole folder."""
    source, dest = Path(source), Path(dest)
    if (source / ".git").exists():
        r = subprocess.run(["git", "-C", str(source), "ls-files", "-z"], capture_output=True, timeout=60)
        if r.returncode != 0 or not r.stdout:
            # A clone git will not list (one it calls unsafe, for one) is not copied whole: its untracked files, a virtual
            # environment or an .env, would leave it. Nothing is kept.
            raise OSError("git cannot list the files of %s, so it is not copied" % source)
        for rel in r.stdout.decode("utf-8", "surrogateescape").split("\0"):
            src = source / rel
            if not rel or not (src.is_file() or src.is_symlink()):
                continue
            (dest / rel).parent.mkdir(parents=True, exist_ok=True)
            if src.is_symlink():
                os.symlink(os.readlink(str(src)), str(dest / rel))
            else:
                shutil.copy2(str(src), str(dest / rel))
        return
    shutil.copytree(str(source), str(dest), symlinks=True, ignore=_copy_ignore)


def put_kept_release(source=None):
    """The kept copy of Garrick, put in place from `source` (this Garrick) when there is none: (its folder,
    a sentence when it was made, or why not). A folder already there that is a Garrick is used as it is; anything
    else there is left alone, and nothing is kept."""
    source = Path(source or REPO)
    kept = kept_release()
    if kept.exists() or kept.is_symlink():
        if is_garrick(kept):
            return kept, ""
        return None, "%s is there and is not a Garrick, so it is left as it is" % kept
    if not is_garrick(source):
        return None, "this Garrick has no band to copy"
    kept.parent.mkdir(parents=True, exist_ok=True)
    tmp = kept.with_name(".%s-copying" % kept.name)
    if tmp.exists():
        shutil.rmtree(str(tmp))
    try:
        copy_garrick(source, tmp)
    except (OSError, subprocess.SubprocessError):
        shutil.rmtree(str(tmp), ignore_errors=True)       # no half copy is left
        raise
    os.rename(str(tmp), str(kept))
    return kept, "Kept a copy of this Garrick at %s, for the band and the cmux sidebar to run from" % kept


def backup(path):
    """Copy `path` beside itself as <name>.garrick-backup-<time>, never over a file; the copy's path."""
    import time
    stamp = time.strftime("%Y%m%d-%H%M%S")
    for n in range(100):
        there = path.with_name("%s.garrick-backup-%s%s" % (path.name, stamp, "" if n == 0 else "-%d" % n))
        if not there.exists():
            shutil.copy2(str(path), str(there))
            return there
    raise OSError("no free name for a backup of %s" % path)


def plugin_dirs_value(data):
    """The CLAUDE_CODE_PLUGIN_DIRS string in Claude Code's settings, "" when there is none; None when the
    settings hold something other than an object there, which is left alone."""
    if not isinstance(data, dict):
        return None
    env = data.get("env", {})
    if not isinstance(env, dict):
        return None
    value = env.get(PLUGIN_DIRS, "")
    return value if isinstance(value, str) else None


def names_a_band(value):
    return any(d.strip().rstrip("/").endswith("garrick-band") for d in re.split(r"[:,]", value or ""))


def band_line_state():
    """("on", "") when Claude Code's settings already load a Garrick band, ("missing", "") when the line can be
    added, ("left", why) when the settings file does not read as JSON or holds something unexpected."""
    path = Path.home().joinpath(*CLAUDE_SETTINGS_FILE)
    if path.is_symlink():
        return "left", "~/.claude/settings.json is a link, so it is left as it is"
    if not path.exists():
        return "missing", ""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "left", "~/.claude/settings.json does not read as JSON (it may hold a comment), so it is left as it is"
    value = plugin_dirs_value(data)
    if value is None:
        return "left", "~/.claude/settings.json holds no env object with a text %s, so it is left as it is" % PLUGIN_DIRS
    return ("on" if names_a_band(value) else "missing"), ""


def add_band_line(band):
    """Add `band` to CLAUDE_CODE_PLUGIN_DIRS in ~/.claude/settings.json, keeping every other path and key, after
    a backup beside the file. A sentence: what was done, or why nothing was."""
    path = Path.home().joinpath(*CLAUDE_SETTINGS_FILE)
    state, why = band_line_state()
    if state == "on":
        return ""
    if state == "left":
        return "%s. To load the band, add %s to %s in its env block by hand" % (why, band, PLUGIN_DIRS)
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    value = plugin_dirs_value(data)
    sep = "," if ("," in value and ":" not in value) else ":"
    data.setdefault("env", {})[PLUGIN_DIRS] = (value.rstrip(sep) + sep + str(band)) if value else str(band)
    saved = backup(path) if path.exists() else None
    path.parent.mkdir(parents=True, exist_ok=True)
    _replace(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    return "Claude Code loads the Garrick band from %s: added to %s in ~/.claude/settings.json%s" % (
        band, PLUGIN_DIRS, " (the file as it was is at %s)" % saved if saved else "")


def band_on(source=None):
    """Put the band in place: the kept copy, then the settings line. [sentence]."""
    said = []
    kept, why = put_kept_release(source)
    if kept is None:
        return ["The Garrick band is not on: %s." % why]
    if why:
        said.append(why + ".")
    line = add_band_line(kept.joinpath(*BAND_IN_RELEASE))
    if line:
        said.append(line + ".")
    return said


# The cmux sidebar (#862): a link to the kept copy's sidebar, the keys of cmux.json's "sidebar" block it is drawn for,
# added only when missing, and cmux's selection, made only when no custom sidebar is selected.
SIDEBAR_IN_RELEASE = ("extras", "cmux", "garrick-sidebar.js")
SIDEBAR_LINK = (".config", "cmux", "sidebars", "garrick.js")
CMUX_JSON = (".config", "cmux", "cmux.json")
SIDEBAR_SETTINGS = (("branchLayout", "inline"), ("pathLastSegmentOnly", True), ("notificationMessageLineLimit", 1))
CMUX_APP_BINARIES = ("/Applications/cmux.app/Contents/Resources/bin/cmux", "~/Applications/cmux.app/Contents/Resources/bin/cmux")
# Where cmux keeps which sidebar is selected: its defaults, as the id of a custom sidebar.
CMUX_DOMAIN = "com.cmuxterm.app"
CMUX_SELECTED = "cmuxExtensionSidebarProviderId"
SIDEBAR_ID = "cmux.sidebar.custom.garrick"


def cmux_cli():
    """The cmux command: GARRICK_CMUX when it is set, else PATH, else the app's. In a fake home, only GARRICK_CMUX."""
    named = os.environ.get("GARRICK_CMUX")
    if named:
        return str(Path(named).expanduser()) if _program(named) else None
    if fake_home():
        return None
    found = shutil.which("cmux")
    if found:
        return found
    for candidate in CMUX_APP_BINARIES:
        if _program(candidate):
            return str(Path(candidate).expanduser())
    return None


def _json_tokens(text):
    """(kind, index, text) of each string and each of { } [ ] : , in JSONC `text`, comments passed over."""
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c == '"':
            j = i + 1
            while j < n and text[j] != '"':
                j += 2 if text[j] == "\\" else 1
            yield "str", i, text[i:j + 1]
            i = j + 1
        elif text.startswith("//", i):
            j = text.find("\n", i)
            i = n if j < 0 else j
        elif text.startswith("/*", i):
            j = text.find("*/", i + 2)
            i = n if j < 0 else j + 2
        else:
            if c in "{}[]:,":
                yield c, i, c
            i += 1


def read_jsonc(text):
    """The object in JSONC `text`: comments taken out, outside strings. ValueError when it does not read."""
    plain = re.sub(r'"(?:[^"\\]|\\.)*"|//[^\n]*|/\*.*?\*/', lambda m: m.group(0) if m.group(0)[0] == '"' else " ", text, flags=re.S)
    return json.loads(plain)


def sidebar_missing(data):
    """The keys of SIDEBAR_SETTINGS that cmux.json's object `data` holds neither in "sidebar" nor as "sidebar.<key>"."""
    block = data.get("sidebar", {})
    return [(k, v) for k, v in SIDEBAR_SETTINGS if not (isinstance(block, dict) and k in block) and "sidebar." + k not in data]


def with_sidebar_keys(text, missing):
    """JSONC `text` with the `missing` keys put in its "sidebar" block, or a new block at the top, and every comment
    and line as it was. None when the place cannot be found."""
    tokens = list(_json_tokens(text))
    if not tokens or tokens[0][0] != "{":
        return None
    depth, at, kind = 0, None, None
    for n, (t, i, s) in enumerate(tokens):
        if t in "{[":
            depth += 1
        elif t in "}]":
            depth -= 1
        elif t == "str" and depth == 1 and s == '"sidebar"' and n + 2 < len(tokens) and tokens[n + 1][0] == ":" \
                and tokens[n + 2][0] == "{":
            at, kind = n + 2, "inside"
    if at is None:
        at, kind = 0, "top"
    brace = tokens[at][1]
    empty = at + 1 < len(tokens) and tokens[at + 1][0] == "}"
    if kind == "inside":
        lines = ['\n    %s: %s' % (json.dumps(k), json.dumps(v)) for k, v in missing]
    else:
        lines = ['\n  "sidebar": {%s\n  }' % ",".join('\n    %s: %s' % (json.dumps(k), json.dumps(v)) for k, v in missing)]
    insert = ",".join(lines) + ("" if empty else ",")
    return text[:brace + 1] + insert + text[brace + 1:]


def add_sidebar_keys():
    """Add what is missing of SIDEBAR_SETTINGS to ~/.config/cmux/cmux.json, after a backup beside it; the user's own
    values stay. A file that does not read is left alone and said. A sentence, or ""."""
    path = Path.home().joinpath(*CMUX_JSON)
    if path.is_symlink():
        return ("~/.config/cmux/cmux.json is a link, so it is left as it is. The sidebar wants, in its \"sidebar\" block: %s"
                % ", ".join("%s %s" % (k, json.dumps(v)) for k, v in SIDEBAR_SETTINGS))
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        _replace(path, json.dumps({"sidebar": dict(SIDEBAR_SETTINGS)}, indent=2) + "\n")
        return "Wrote ~/.config/cmux/cmux.json with the sidebar's settings"
    try:
        text = path.read_text(encoding="utf-8")
        data = read_jsonc(text)
    except (OSError, ValueError):
        return ("~/.config/cmux/cmux.json does not read, so it is left as it is. The sidebar wants, in its \"sidebar\" block: %s"
                % ", ".join("%s %s" % (k, json.dumps(v)) for k, v in SIDEBAR_SETTINGS))
    if not isinstance(data, dict) or not isinstance(data.get("sidebar", {}), dict):
        return "~/.config/cmux/cmux.json holds no object for \"sidebar\", so it is left as it is"
    missing = sidebar_missing(data)
    if not missing:
        return ""
    new = with_sidebar_keys(text, missing)
    try:
        after = read_jsonc(new) if new is not None else None
    except ValueError:
        after = None
    if not isinstance(after, dict) or sidebar_missing(after) or \
            {k: v for k, v in after.items() if k != "sidebar"} != {k: v for k, v in data.items() if k != "sidebar"}:
        return "~/.config/cmux/cmux.json could not take the sidebar's settings, so it is left as it is"
    saved = backup(path)
    _replace(path, new)
    return "Added %s to the sidebar block of ~/.config/cmux/cmux.json (the file as it was is at %s)" % (
        ", ".join(k for k, _ in missing), saved)


def sidebar_selected():
    """Which sidebar cmux has selected: "garrick", "other", "none" (cmux's own), or "unknown" when it cannot be read."""
    tool = shutil.which("defaults") or "/usr/bin/defaults"
    try:
        r = subprocess.run([tool, "read", CMUX_DOMAIN, CMUX_SELECTED], capture_output=True, text=True, timeout=20,
                           stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    if r.returncode == 0:
        return "garrick" if r.stdout.strip() == SIDEBAR_ID else "other"
    return "none" if "does not exist" in (r.stderr or "") else "unknown"


def link_sidebar(kept):
    """~/.config/cmux/sidebars/garrick.js as a link to the kept copy's sidebar. A sentence; a file or a link of the user's
    there is left as it is."""
    link = Path.home().joinpath(*SIDEBAR_LINK)
    target = kept.joinpath(*SIDEBAR_IN_RELEASE)
    if link.is_symlink() and os.readlink(str(link)) == str(target):
        return ""
    if link.exists() or link.is_symlink():
        return "%s is there and is not Garrick's link, so it is left as it is" % link
    link.parent.mkdir(parents=True, exist_ok=True)
    os.symlink(str(target), str(link))
    return "Linked %s to the kept copy's sidebar" % link


def sidebar_on(source=None):
    """Put the cmux sidebar in place: the kept copy, the link, the settings, then the selection. [sentence]."""
    kept, why = put_kept_release(source)
    if kept is None:
        return ["The cmux sidebar is not on: %s." % why]
    said = [why + "."] if why else []
    for line in (link_sidebar(kept), add_sidebar_keys()):
        if line:
            said.append(line + ".")
    if not Path.home().joinpath(*SIDEBAR_LINK).is_symlink():
        return said
    chosen = sidebar_selected()
    if chosen == "none":
        cli = cmux_cli()
        try:
            r = subprocess.run([cli, "sidebar", "select", "garrick"], capture_output=True, text=True, timeout=30,
                               stdin=subprocess.DEVNULL) if cli else None
        except (OSError, subprocess.SubprocessError):
            r = None
        said.append("Selected Garrick's sidebar in cmux." if r is not None and r.returncode == 0 else
                    "cmux did not select the sidebar; run: cmux sidebar select garrick.")
    elif chosen == "other":
        said.append("cmux has another sidebar selected, so it stays; to use Garrick's, run: cmux sidebar select garrick.")
    elif chosen == "unknown":
        said.append("Which sidebar cmux has selected could not be read, so none was selected; to use Garrick's, run: "
                    "cmux sidebar select garrick.")
    return said


def outside_parts(root, source=None):
    """At install: turn on what this Mac has, unless its marker is false. Only where the account's own home is
    HOME, or the environment names the program, and never with GARRICK_NO_OUTSIDE=1. [sentence]."""
    if os.environ.get(NO_OUTSIDE) == "1":
        return []
    markers = part_markers(root) or {}          # a file that does not read is no marker, at install only
    said = []
    if markers.get("band", True) and claude_installed():
        try:
            said += band_on(source)
        except (OSError, subprocess.SubprocessError, ValueError) as exc:      # a git that timed out (L3), a lone surrogate (N3)
            said.append("The Garrick band is not on: %s." % outside_failed(exc))
        if said:
            said.append("To turn the band off, %s." % TURN_OFF["band"])
    if markers.get("cmux-sidebar", True) and cmux_cli():
        try:
            mine = sidebar_on(source)
        except (OSError, subprocess.SubprocessError, ValueError) as exc:
            mine = ["The cmux sidebar is not on: %s." % outside_failed(exc)]
        if mine:
            said += mine + ["To turn the sidebar off, %s." % TURN_OFF["cmux-sidebar"]]
    return said


# --------------------------------------------------------------------------- the status page


def app_place():
    """(folder the app goes in, whether it is a test's) or None where the installer builds no app.
    Only a person at a terminal on a Mac gets one. A home that is not the account's own, or
    GARRICK_NO_OUTSIDE=1, is a test's or a tool's: nothing is built there unless APP_TO names a folder."""
    given = os.environ.get(APP_TO, "")
    if os.environ.get(NO_PAGE) == "1" or given == "off" or sys.platform != "darwin":
        return None
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        return None
    if given:
        return Path(given).expanduser().resolve(), True
    if os.environ.get(NO_OUTSIDE) == "1" or fake_home():
        return None
    return Path.home() / "Applications", False


OLD_APP = "Garrick's Status.app"     # make-app.sh's name before 0.10.0, which a build still replaces
APP_ID = "local.garrick.status"     # make-app.sh's bundle identifier
STOP_WAIT = 10                      # seconds a stopped build gets to remove its work folder


def others_app(dest, root):
    """Whether `dest` holds a Garrick app that is not this workspace's, under either name. make-app.sh
    removes an app of the old name only when it carries Garrick's identifier, so another program of
    that name is none of this one's business."""
    app = dest / "Garrick.app"
    if os.path.lexists(str(app)) and workspace_of(app) != root.resolve():
        return True
    old = dest / OLD_APP
    if not os.path.lexists(str(old)):
        return False
    try:
        with open(old / "Contents" / "Info.plist", "rb") as f:
            ours = plistlib.load(f).get("CFBundleIdentifier") == APP_ID
    except Exception:
        return False
    return ours and workspace_of(old) != root.resolve()


def finder_off(root):
    """Whether System/garrick-settings.json says no Finder menu. A file that does not read counts as
    off, as make-app.sh counts it."""
    markers = part_markers(root)
    return markers is None or markers.get("finder", True) is False


def stop_build(build):
    """End a build and everything it started: asked first, so that make-app.sh removes its work folder
    and the compiler ends what it began in groups of its own, then killed."""
    try:
        os.killpg(build.pid, signal.SIGTERM)
        build.communicate(timeout=STOP_WAIT)
    except (OSError, subprocess.TimeoutExpired):
        pass
    try:
        os.killpg(build.pid, signal.SIGKILL)
    except OSError:
        pass
    build.communicate()


def workspace_of(app):
    """The workspace an app bundle was built for, or None where it cannot be read."""
    try:
        with open(app / "Contents" / "Info.plist", "rb") as f:
            return Path(plistlib.load(f)["GarrickWorkspace"]).resolve()
    except Exception:
        return None


def make_app(root, say=print):
    """The last step of an install a person ran in a terminal (#1044): build the Garrick app for this
    workspace and open it. An app that is there for another workspace is never replaced. Nothing here
    fails the install: each way out is one sentence."""
    place = app_place()
    script = root / "System" / "status" / "app" / "make-app.sh"
    if not script.is_file():
        return
    if place is None:
        if sys.platform == "darwin" and os.environ.get(NO_PAGE) != "1" and os.environ.get(APP_TO) != "off":
            if sys.stdin.isatty() and sys.stdout.isatty():
                say("The Garrick app was not made: this run is set to change nothing outside the workspace, or its "
                    "home folder is not your account's. \"set up Garrick\" offers it.")
            else:
                say("The Garrick app is made only from a terminal: \"set up Garrick\" offers it.")
        return
    dest, test = place
    app = dest / "Garrick.app"
    if others_app(dest, root):
        say("The Garrick app in %s is for another workspace, so it was left as it is: say \"set up Garrick\" "
            "to change that." % dest)
        return
    say("Making the Garrick app; this takes a minute or two.")
    try:
        limit = float(os.environ.get(BUILD_LIMIT) or BUILD_TIMEOUT)
    except ValueError:
        limit = BUILD_TIMEOUT
    cmd = ["bash", str(script), "--workspace", str(root), "--dest", str(dest)] + (["--scratch"] if test else [])
    why = ""
    try:
        # A group of its own, so a build that hangs is ended with everything it started.
        build = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                 text=True, start_new_session=True)
        try:
            _, err = build.communicate(timeout=limit)
        except BaseException:
            stop_build(build)
            raise
        if build.returncode != 0:
            why = (err.strip().splitlines() or ["make-app.sh stopped with exit code %d" % build.returncode])[-1]
    except subprocess.TimeoutExpired:
        why = "the build took too long and was stopped"
    except OSError as exc:
        why = str(exc)
    if "no Swift compiler" in why:
        say("The Garrick app was not made: Apple's command line tools are missing. Your workspace is ready, and "
            "\"set up Garrick\" offers the app again.")
        return
    if why:
        say("The Garrick app was not made (%s). Your workspace is ready, and \"set up Garrick\" offers the app again."
            % why.replace("make-app: ", "").rstrip("."))
        return
    if test:
        (dest / "opened").write_text(str(app) + "\n", encoding="utf-8")
    elif subprocess.run(["open", str(app)], stdin=subprocess.DEVNULL, capture_output=True).returncode != 0:
        say("The Garrick app is in %s, and did not open by itself." % dest)
        return
    say("The Garrick app is in %s, open on Start here." % dest)
    if not test and not finder_off(root) and (app / "Contents" / "PlugIns" / "GarrickFinder.appex").is_dir():
        say("Garrick is in Finder's right-click menu. To turn it off, %s." % TURN_OFF["finder"])


def put_extra(w, root, name):
    """Copy one of EXTRAS into the workspace, each of its folders where the
    table says, as its page says to copy it by hand. update.py's
    extras_shipped() gives the same files, so an update finds it installed.
    Whether it was put there: a Garrick without that extra's folders, such as a
    copy of the installer and the template alone, has nothing to copy."""
    for extra, _, places in EXTRAS:
        if extra != name:
            continue
        there = [(src, dest, skip) for src, dest, skip in places if (REPO / src).is_dir()]
        for src, dest, skip in there:
            w.mkdir(root / dest)
            w.copy_tree(REPO / src, root / dest, skip=skip)
        for src, dest in BESIDE.get(name, ()):
            if there and (REPO / src).is_file():
                w.copy_file(REPO / src, root / dest)
        return bool(there)
    raise InstallError(f"Garrick has no extra called {name}.")


def build_page(root):
    """Run the status extra once: status.py, in its own process. It runs the
    duties and writes Explore's page into System/generated/, which git leaves
    out, and builds no page (0.98.0). "" when it ran, or why not. A run that
    failed leaves the workspace as it is. The name is kept for its callers."""
    tool = root / "System" / "status" / "status.py"
    try:
        r = subprocess.run([sys.executable, str(tool), "--workspace", str(root)], cwd=root,
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=PAGE_TIMEOUT)
    except (OSError, subprocess.SubprocessError) as exc:
        return str(exc)
    if r.returncode != 0:
        lines = (r.stderr or r.stdout).strip().splitlines()
        return lines[-1] if lines else f"status.py stopped with exit code {r.returncode}"
    return ""


# --------------------------------------------------------------------------- questions


def ask(prompt, default=None):
    suffix = f" [{default}]" if default else ""
    try:
        answer = input(f"{prompt}{suffix}\n> ").strip()
    except EOFError:
        # Out of answers: stop, rather than ask forever or take "y" as the answer to "Go ahead?".
        print()
        raise InstallError("The input ended before the last question, so nothing was written.") from None
    print()
    return answer or (default or "")


def home_relative(answer):
    """A folder typed at the question. A relative one goes in the home folder, not in
    the folder the installer was started from, which is usually Garrick's own."""
    p = Path(answer).expanduser()
    return p if p.is_absolute() else Path.home() / p


def permission_question():
    return ("May your assistant run Garrick's own tools, and git's %s inside the workspace, without asking each time? "
            "That includes saving where a thread stands, and looking for unwrapped work and related notes when you open "
            "one. None of them sends anything off your Mac. (y/n)" % joined(ALLOWED_GIT))


def shown(folder):
    """A folder as the questions say it: under ~ where it is in the home folder."""
    try:
        return "~/" + str(Path(folder).relative_to(Path.home().resolve()))
    except ValueError:
        return str(folder)


def ask_zones(pl, now):
    while True:
        raw = ask("Zones are the separate sides of your life, each kept apart. Type their names separated by commas.",
                  ", ".join(now))
        names = [n.strip() for n in raw.split(",") if n.strip()]
        errors, seen = [], []
        for n in names:
            err = check_zone_name(n, seen, pl)
            if err:
                errors.append(err)
            seen.append(n)
        if names and not errors:
            return names
        print("\n".join(errors or ["Name at least one zone."]), "\n")


def ask_folder(force, default):
    while True:
        folder = home_relative(ask("Where should the workspace go?", default))
        try:
            return check_target(folder, force=force)
        except InstallError as exc:
            print(exc, "\n")


def app_words(wanted, root):
    """What the go-ahead line says of the Garrick app, or "" where this install builds none."""
    place = app_place()
    if place is None:
        return ""
    if not wanted:
        return ", and the Garrick app is not built"
    if any(os.path.lexists(str(place[0] / name)) for name in ("Garrick.app", OLD_APP)):
        return ", and the Garrick app already in %s is left as it is if it is another workspace's" % shown(place[0])
    menu = "" if finder_off(root) else ", with its entry in Finder's right-click menu"
    return ", and the Garrick app is built and opened" + menu


def interview(pl, target=None, force=False):
    """Three questions: the name, the permission and the go-ahead (#1044). The go-ahead line says where
    the workspace goes, its zones and the app; an answer that is neither yes nor no changes them. What
    someone works on and for whom is asked when the first piece of work needs it."""
    check_git()  # before the first question, not after the last
    print("Garrick setup. Three questions. Press Enter to accept what is in [brackets].\n")

    root = None
    try:
        # --target keeps its usual meaning, relative to the current folder.
        root = check_target(Path(target).expanduser() if target else home_relative(suggestion()), force=force)
    except InstallError as exc:
        print(exc, "\n")
        root = ask_folder(force, suggestion())

    name = ""
    while not name:
        name = ask("What is your name?")

    allow = ask(permission_question(), "y").lower() in ("y", "yes")

    names, build = list(DEFAULT_ZONES), True
    while True:
        zones = ("one zone, %s" % names[0] if len(names) == 1
                 else "%d zones, %s" % (len(names), joined(names)))
        print("Ready: Garrick goes in %s, with %s%s." % (shown(root), zones, app_words(build, root)))
        answer = ask("Go ahead? (y to go ahead, n to stop, anything else to change these)", "y").strip().lower()
        if answer in ("y", "yes"):
            break
        if answer in ("n", "no"):
            print("Nothing was written.")
            sys.exit(1)
        root = ask_folder(force, shown(root))
        names = ask_zones(pl, names)
        if app_place() is not None:
            build = ask("Build the Garrick app and open it? (y/n)", "y" if build else "n").lower() in ("y", "yes")

    # The owner's own affairs are a party with no outside party in it, so a new workspace has a row for the
    # walls to read. Only where there is a zone called Personal to hold it: no zone is guessed.
    own = [{"name": OWN_PARTY, "what": "Personal matters, no outside party", "zone": n, "tag": "personal"}
           for n in names if n == "Personal"]
    cfg = {"owner": {"name": name, "description": ""}, "zones": [{"name": n} for n in names], "parties": own,
           "allow-commands": allow}
    return cfg, root, build


# --------------------------------------------------------------------------- the example

EXAMPLE_BUILD = REPO / "examples" / "example-work" / "build.py"


def add_example(root):
    """--example: Robin Hale's work at Quillfield Furniture, added to the
    workspace just installed, as examples/example-work/build.py --add does."""
    if not EXAMPLE_BUILD.is_file():
        raise InstallError(f"{EXAMPLE_BUILD} is missing, so the example could not be added.")
    spec = importlib.util.spec_from_file_location("garrick_example_build", EXAMPLE_BUILD)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    try:
        module.add(root)
    except module.BuildError as exc:
        raise InstallError(f"The workspace is installed, but the example could not be added: {exc}") from None


# --------------------------------------------------------------------------- main


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--update" in argv:                     # bring an installed workspace up to this Garrick
        argv.remove("--update")
        import update
        return update.main(argv)
    ap = argparse.ArgumentParser(description="Install a Garrick workspace.")
    ap.add_argument("--config", help="JSON file with the answers; skips the questions")
    ap.add_argument("--target", help=f"folder to install into (default {DEFAULT_TARGET})")
    ap.add_argument("--force", action="store_true", help="allow a folder that already has other files in it")
    ap.add_argument("--allowlist", metavar="WORKSPACE",
                    help="allow Garrick's own commands in a workspace already installed, and change nothing else")
    ap.add_argument("--example", action="store_true",
                    help="add the worked example, Robin Hale's work at Quillfield Furniture, as a zone of its own "
                         "that System/tools/example.py removes again")
    args = ap.parse_args(argv)
    try:
        if args.allowlist:
            return allow_commands(args.allowlist)
        if args.config:
            try:
                cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                raise InstallError(f"Could not read {args.config}: {exc}")
            target = args.target or cfg.get("target") or DEFAULT_TARGET
        else:
            cfg, target, build = interview(lib(), args.target, args.force)
        root = install(cfg, Path(target).expanduser(), force=args.force, asked=not args.config)
        for line in outside_parts(root):
            print("  " + line)
        if args.example:
            add_example(root)
            if (root / "System" / "status" / "status.py").is_file() and os.environ.get(NO_PAGE) != "1":
                why = build_page(root)          # Explore's page and the check's result at install had no example yet
                if why:
                    print(f"The Garrick app's first run with the example did not finish: {why}", file=sys.stderr)
        if not args.config:
            if build:
                make_app(root)                 # last, after everything is committed
            print("")
            print(next_line(root))
    except InstallError as exc:
        print(exc, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nStopped.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
