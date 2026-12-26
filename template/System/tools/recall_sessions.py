#!/usr/bin/env python3
"""Recall, sessions: plain-text copies of Claude Code and Codex sessions (#341).

    python3 System/tools/recall.py extract [--claude DIR] [--codex DIR]

A harness keeps each session as a JSON-lines transcript and, for Claude Code,
deletes it after `cleanupPeriodDays` (30 by default). This module writes what
was said as one Markdown file per session, `<YYMMDD> - <session id>.md`, into
a gitignored `.sessions/` folder:

- a session opened in a project of a zone goes to `Zones/<Zone>/.sessions/`;
- one opened at the workspace root or in `System/` goes to `System/.sessions/`;
- one whose folder cannot be placed plainly goes nowhere.

The text holds what the user said, what the assistant said, and the commands
the assistant ran, each with its exit status as one short line. It holds no
tool output and nothing loaded into the session from outside it (rules,
context, the memory index). Anything shaped like a key, a token or a password
is masked before the file is written.

Standard library only, Python 3.9 or later.
"""

from __future__ import annotations

import collections
import dataclasses
import datetime
import hashlib
import json
import os
import re
import unicodedata
import sys
import tempfile
import time
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set, Tuple

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import recall  # noqa: E402

MASK = "[masked]"
MAX_TEXT = 20000
MAX_COMMAND = 1500
TITLE_CHARS = 80

# ---------------------------------------------------------------------------
# Masking
# ---------------------------------------------------------------------------

_LONG_WORDS = r"(?:api[\s_-]?key|apikey|access[_-]?key|secret[_-]?key|private[_-]?key|secret|token|passwd|password|" \
              r"passphrase|credential[s]?|auth(?:orization)?|bearer|client[_-]?secret)"
_SHORT_WORDS = r"(?:pass|pw|pwd|key|otp)"
# A name that carries a secret word: it may run on either side of a long word
# (MY_TOKEN_2), but a short one (pass, pw, key) stands as a word of its own, or
# between `_`, `.` and `-`, so `keyboard` and `compass` are left alone.
_NAME = r"(?:(?<![\w.-])[\w.-]*?" + _LONG_WORDS + r"[\w.-]{0,128}|(?<![A-Za-z0-9])(?:[A-Za-z0-9]{1,48}[_.-]){0,6}" + \
        _SHORT_WORDS + r"(?:[_.-][A-Za-z0-9]{1,48}){0,6}(?![A-Za-z0-9]))"
_PLAIN_WORDS = r"(?:api[\s_-]?key|apikey|secret|token|password|passwd|passphrase|pass|pwd|pw|key|otp)"
_QUOTED = r"(\"\"\"[\s\S]*?\"\"\"|'''[\s\S]*?'''|\"[^\"\n]*\"|'[^'\n]*')"
_COMMANDS = r"(?:mysql\w*|mariadb\w*|sshpass|psql|pg_dump\w*|redis-cli|mongo\w*|docker\s+login|podman\s+login)"
MASKERS = [
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.S), MASK),
    (re.compile(r"(?<![A-Za-z0-9+.-])[A-Za-z][A-Za-z0-9+.-]*://[^\s/@:]+:[^\s/@]+@"), lambda m: m.group(0).split("://")[0] + "://" + MASK + "@"),
    # Webhook and bot URLs carry the secret in the path.
    (re.compile(r"(?i)hooks\.slack\.com/(?:services|workflows|triggers)/[A-Za-z0-9/_-]+"), "hooks.slack.com/" + MASK),
    (re.compile(r"(?i)(discord(?:app)?\.com/api/webhooks/)[A-Za-z0-9/_-]+"), lambda m: m.group(1) + MASK),
    (re.compile(r"(?i)(api\.telegram\.org/(?:file/)?bot)[0-9]+:[A-Za-z0-9_-]+"), lambda m: m.group(1) + MASK),
    (re.compile(r"\b[0-9]{6,}:[A-Za-z0-9_-]{30,}"), MASK),
    # A block scalar: SECRET: | and the indented lines under it.
    (re.compile(r"(?im)^([ \t]*[\w.-]*?" + _LONG_WORDS + r"[\w.-]{0,128}[ \t]*:[ \t]*[|>][+-]?[ \t]*\n)((?:[ \t]+[^\n]*(?:\n|$))+)"),
     lambda m: m.group(1) + "  " + MASK + "\n"),
    # Authorization: Token x / Basic x / Bearer x / anything: the whole value.
    (re.compile(r"(?i)(\bauthorization\b[\"\']?\s*[:=]\s*[\"\']?)([^\r\n\"\']+)"), lambda m: m.group(1) + MASK),
    # Cookie: and Set-Cookie: carry a session; --cookie too.
    (re.compile(r"(?i)(\b(?:set-)?cookie\b[\"\']?\s*[:=]\s*[\"\']?)([^\r\n\"\']+)"), lambda m: m.group(1) + MASK),
    (re.compile(r"(?i)(--cookie(?:-jar)?[=\s]+)(\"[^\"]*\"|'[^']*'|\S+)"), lambda m: m.group(1) + MASK),
    # A secret piped into a command that reads it from standard input.
    (re.compile(r"(?i)(\b(?:echo|printf)\s+(?:-[a-z]+\s+)*)(\"[^\"\n]*\"|'[^'\n]*'|[^\s|]+)(\s*\|[^\n]{0,300}?--password-stdin)"),
     lambda m: m.group(1) + MASK + m.group(3)),
    (re.compile(r"(?i)(--password-stdin[^\n]{0,300}?<<<\s*)(\"[^\"\n]*\"|'[^'\n]*'|\S+)"), lambda m: m.group(1) + MASK),
    # openssl enc -k hunter2, -pass pass:hunter2, -passin pass:hunter2.
    (re.compile(r"(?i)(?<![\w-])(openssl\b[^\n|;&]{0,300}?\s-k\s+)(\"[^\"]*\"|'[^']*'|\S+)"), lambda m: m.group(1) + MASK),
    (re.compile(r"(?i)(-pass(?:in|out)?[=\s]+pass:)(\"[^\"]*\"|'[^']*'|\S+)"), lambda m: m.group(1) + MASK),
    # aws configure set aws_secret_access_key VALUE: a name that ends in one of these, then its value.
    (re.compile(r"(?i)\b(\w*(?:secret_access_key|access_key_id|session_token|_token|_secret)[ \t]+)(?!\[masked\])"
                r"(\"[^\"\n]*\"|'[^'\n]*'|[^\s,;\"')\]}]+)"), lambda m: m.group(1) + MASK),
    (re.compile(r"(?i)\b(Bearer|Basic)\s+[A-Za-z0-9._~+/=-]{8,}"), lambda m: m.group(1) + " " + MASK),
    (re.compile(r"(?i)\b(Token)\s+(?=[A-Za-z0-9._~+/=-]*[0-9])[A-Za-z0-9._~+/=-]{8,}"), lambda m: m.group(1) + " " + MASK),
    (re.compile(r"(?i)(--?[a-z-]{0,64}(?:password|passwd|pass|token|secret|api-?key|apikey)[a-z-]{0,64})([=\s]+)(\"[^\"]*\"|'[^']*'|\S+)"),
     lambda m: m.group(1) + m.group(2) + MASK),
    # Command lines that take a password: mysql -phunter2, mysql -p hunter2, sshpass -p hunter2, curl -u user:pass.
    (re.compile(r"(?<![\w-])(" + _COMMANDS + r")(\s(?:[^\n|;&]*?\s)?)-p\s*(?=\S)\S+"),
     lambda m: m.group(1) + m.group(2) + "-p " + MASK),
    (re.compile(r"(?<!\S)(-u|--user)([=\s]+)([^\s:]+):\S+"), lambda m: m.group(1) + m.group(2) + m.group(3) + ":" + MASK),
    # NAME = "quoted", NAME: "quoted", """triple quoted""".
    (re.compile(r"(?i)(" + _NAME + r"[\"\']?\s*[:=]\s*)" + _QUOTED), lambda m: m.group(1) + MASK),
    # NAME: a value that may be several words: to the end of the line.
    (re.compile(r"(?i)(" + _NAME + r"[\"\']?[ \t]*:)(?![ \t]*\[masked\])[ \t]*[^\n]+"), lambda m: m.group(1) + " " + MASK),
    # NAME=value
    (re.compile(r"(?i)(" + _NAME + r"[\"\']?\s*=)(?!\s*\[masked\])\s*[^\s,;\"')\]}]+"), lambda m: m.group(1) + MASK),
    # the password is hunter2 / the api key was ...: to the end of the line.
    (re.compile(r"(?i)(\b" + _PLAIN_WORDS + r"[ \t]+(?:is|was|are|=))(?![ \t]*:?[ \t]*\[masked\])[ \t]+:?[ \t]*[^\n]+"),
     lambda m: m.group(1) + " " + MASK),
    # PASSWORD hunter2 / pass hunter2: the next word, whatever it is.
    (re.compile(r"(?i)(\b" + _PLAIN_WORDS + r"[ \t]+)(?!\[masked\]|(?:is|was|are)\b)[^\s,;\"')\]}]+"), lambda m: m.group(1) + MASK),
    (re.compile(r"\b(?:sk|pk|rk)-[A-Za-z0-9_-]{12,}"), MASK),
    (re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}|\bgithub_pat_[A-Za-z0-9_]{20,}"), MASK),
    (re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}"), MASK),
    (re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"), MASK),
    (re.compile(r"\bAIza[0-9A-Za-z_-]{30,}"), MASK),
    (re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]*"), MASK),
]
# A long unbroken run of letters and digits is a key whatever it is called. Hex
# digests and long mixed strings alike: a git hash of 40 characters goes too, since
# some tokens are 40 hex characters.
LONG_TOKEN = re.compile(r"(?<![A-Za-z0-9_+=-])[A-Za-z0-9_+=-]{32,}(?![A-Za-z0-9_+=-])")

# A base64-looking key with slashes (an AWS secret key is 40 of these): it may
# not start at or follow a slash, so a path is not one, and it needs digits and
# both cases of letters.
SLASH_TOKEN = re.compile(r"(?<![A-Za-z0-9_+/=.-])[A-Za-z0-9+][A-Za-z0-9+/]{39,}={0,2}(?![A-Za-z0-9_+/=-])")


def mask(text: str) -> str:
    """`text` with anything shaped like a key, a token or a password replaced
    by [masked]."""
    for pattern, repl in MASKERS:
        text = pattern.sub(repl, text)

    def long_run(m: "re.Match") -> str:
        run = m.group(0)
        if len(set(run)) < 6:                      # "-----", "=======", "aaaa..."
            return run
        if re.fullmatch(r"[A-Za-z]+(?:[_-][A-Za-z]+)+", run):    # a long-kebab-case-name
            return run
        return MASK
    def slash_run(m: "re.Match") -> str:
        run = m.group(0)
        if "/" in run and re.search(r"[0-9]", run) and re.search(r"[a-z]", run) and re.search(r"[A-Z]", run):
            return MASK
        return run
    return SLASH_TOKEN.sub(slash_run, LONG_TOKEN.sub(long_run, text))


CUT_MARGIN = 4096


def mask_to(text: str, limit: int) -> str:
    """`mask(text)` cut to `limit` characters, without masking what would be
    thrown away. The text is cut a little past the limit, masked, and cut
    again; when the first cut fell inside the text, the word it may have split
    is dropped too, so that half a secret never stays."""
    if len(text) <= limit + CUT_MARGIN:
        return mask(text)[:limit]
    out = mask(text[:limit + CUT_MARGIN])
    return re.sub(r"[\w+=./~:@-]*\Z", "", out[:limit + 1])[:limit]


# ---------------------------------------------------------------------------
# What a session holds
# ---------------------------------------------------------------------------

@dataclasses.dataclass
class Session:
    id: str
    harness: str
    started: Optional[datetime.datetime] = None
    cwds: List[str] = dataclasses.field(default_factory=list)
    turns: List[Tuple[str, str, Optional[str]]] = dataclasses.field(default_factory=list)   # (kind, text, exit)
    probe: List[str] = dataclasses.field(default_factory=list)   # every other tool call's input, serialized; scanned for places, never rendered
    root_only: bool = False                                       # set by `mentioned` when the session may have reached a sibling project
    ran: List[str] = dataclasses.field(default_factory=list)      # Codex's scripts, their commands and folders, unmasked: the walls read them, nothing renders them (#1007)
    # What recover.py (#932) reads beside the rest. Recall writes none of it into a copy.
    times: List[Optional[datetime.datetime]] = dataclasses.field(default_factory=list)    # when each turn came, one for one with `turns`
    calls: List["Call"] = dataclasses.field(default_factory=list)                         # every tool call, a command included
    writes: List[Tuple[Optional[datetime.datetime], str]] = dataclasses.field(default_factory=list)   # (when, the file's path), a refused one left out


@dataclasses.dataclass
class Call:
    """One tool call: when, the tool's name, its input as the transcript holds it, and the folder it ran in."""
    when: Optional[datetime.datetime]
    name: str
    input: object
    cwd: str
    id: str = ""


REMINDER = re.compile(r"<(system-reminder|local-command-caveat|local-command-stdout|command-stdout|"
                      r"user-prompt-submit-hook|environment_context|user_instructions|permissions instructions|"
                      r"INSTRUCTIONS|collaboration_mode|recent_conversation)>.*?</\1>", re.S)
INJECTED_START = ("# AGENTS.md instructions", "<environment_context>", "<user_instructions>", "<INSTRUCTIONS>",
                  "Caveat: The messages below were generated by the user while running local commands")


def clean_user(text: str) -> str:
    text = REMINDER.sub("", text).strip()
    return "" if text.startswith(INJECTED_START) else text


def add_turn(session: Session, kind: str, text: str, when: Optional[datetime.datetime] = None) -> None:
    text = text.strip()
    if text:
        session.turns.append((kind, text, None))
        session.times.append(when)


def parse_time(value) -> Optional[datetime.datetime]:
    """An ISO time. Python 3.9 reads fractions of three or six digits only, so
    any other length is made six first."""
    text = str(value).strip().replace("Z", "+00:00")
    text = re.sub(r"\.(\d+)", lambda m: "." + (m.group(1) + "000000")[:6], text, count=1)
    try:
        return datetime.datetime.fromisoformat(text)
    except ValueError:
        return None


def records(path: Path) -> Iterable[dict]:
    try:
        with open(str(path), encoding="utf-8", errors="replace") as fh:
            for line in fh:
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                if isinstance(d, dict):
                    yield d
    except OSError:
        return


def block_text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(str(b.get("text") or "") for b in content if isinstance(b, dict))
    return ""


def exit_of(text: str, error: bool) -> str:
    m = re.search(r"(?i)\bexit(?:ed with)?(?: code)?[:=\s]+(-?\d+)", text) or re.search(r'"exit_code"\s*:\s*(-?\d+)', text) \
        or re.search(r"(?i)exited with code (-?\d+)", text)
    if m:
        return "exit " + m.group(1)
    return "exit 1" if error else "exit 0"


WRITERS = ("Write", "Edit", "MultiEdit", "NotebookEdit")
# The files a patch of Codex's names. In a script it is one JSON string, so a line may end in an escaped newline.
PATCHED = re.compile(r"\*\*\* (?:Add File|Update File|Delete File|Move to): (.+?)[ \t\r]*(?=\\r|\\n|[\r\n]|$)", re.M)


def landed(path, cwd: str) -> str:
    """A written file's path as an absolute one, from the folder the call ran in; links are left as they are."""
    return os.path.normpath(os.path.join(cwd or os.sep, os.path.expanduser(str(path))))


def parse_claude(path: Path, rows: Optional[Iterable[dict]] = None) -> Session:
    """`rows` stands in for the file's records: recover.py reads each one as it goes by."""
    s = Session(path.stem, "claude-code")
    pending: Dict[str, int] = {}
    wrote: Dict[str, Tuple[Optional[datetime.datetime], str]] = {}
    for d in (records(path) if rows is None else rows):
        if d.get("isSidechain") or d.get("isMeta"):
            continue
        if d.get("cwd") and d["cwd"] not in s.cwds:
            s.cwds.append(str(d["cwd"]))
        if d.get("sessionId"):
            s.id = str(d["sessionId"])
        if s.started is None and d.get("timestamp"):
            s.started = parse_time(d["timestamp"])
        message = d.get("message")
        if d.get("type") not in ("user", "assistant") or not isinstance(message, dict):
            continue
        content = message.get("content")
        when = parse_time(d.get("timestamp"))
        cwd = str(d.get("cwd") or (s.cwds[-1] if s.cwds else ""))
        if d["type"] == "user":
            if isinstance(content, str):
                add_turn(s, "user", clean_user(content), when)
                continue
            for b in content if isinstance(content, list) else []:
                if not isinstance(b, dict):
                    continue
                if b.get("type") == "tool_result" and b.get("is_error"):
                    wrote.pop(str(b.get("tool_use_id")), None)      # a write that was refused wrote nothing
                if b.get("type") == "text":
                    add_turn(s, "user", clean_user(str(b.get("text") or "")), when)
                elif b.get("type") == "tool_result" and b.get("tool_use_id") in pending:
                    k = pending.pop(b["tool_use_id"])
                    kind, text, _ = s.turns[k]
                    s.turns[k] = (kind, text, exit_of(block_text(b.get("content")), bool(b.get("is_error"))))
        else:
            if isinstance(content, str):
                add_turn(s, "assistant", content, when)
                continue
            for b in content if isinstance(content, list) else []:
                if not isinstance(b, dict):
                    continue
                if b.get("type") == "text":
                    add_turn(s, "assistant", str(b.get("text") or ""), when)
                elif b.get("type") == "tool_use":
                    given = b.get("input")
                    s.calls.append(Call(when, str(b.get("name")), given, cwd, str(b.get("id"))))
                    target = (given.get("file_path") or given.get("notebook_path")) if isinstance(given, dict) else None
                    if target and str(b.get("name")) in WRITERS:
                        wrote[str(b.get("id"))] = (when, landed(target, cwd))
                    command = ""
                    if str(b.get("name")) == "Bash" and isinstance(b.get("input"), dict):
                        command = str(b["input"].get("command") or "").strip()
                    if command:
                        s.turns.append(("command", command, None))
                        s.times.append(when)
                        pending[str(b.get("id"))] = len(s.turns) - 1
                    else:
                        # Read, Edit, Write, Grep, Glob and the rest: their inputs name places too
                        try:
                            s.probe.append(json.dumps(b.get("input"), ensure_ascii=False))
                        except (TypeError, ValueError):
                            s.probe.append(str(b.get("input")))
    s.writes = list(wrote.values())
    return s


def codex_event(s: Session, p: dict, when: Optional[datetime.datetime]) -> None:
    """The files an event says were written, each by its whole path: a FileChange that completed, or the older
    `patch_apply_end`."""
    item = p.get("item") if isinstance(p.get("item"), dict) else {}
    changes = None
    if p.get("type") == "item_completed" and item.get("type") == "FileChange" and item.get("status") == "completed":
        changes = item.get("changes")
    elif p.get("type") == "patch_apply_end" and p.get("success"):
        changes = p.get("changes")
    for path, change in (changes.items() if isinstance(changes, dict) else ()):
        moved = change.get("move_path") if isinstance(change, dict) else None
        s.writes += [(when, landed(w, s.cwds[-1] if s.cwds else "")) for w in (path, moved) if w]


def codex_call(s: Session, p: dict, given, when: Optional[datetime.datetime]) -> None:
    """A tool call of Codex's, and the files a patch in it names, whichever way the patch was sent: the tool, the
    shell, or a script. Codex writes its commands in scripts too (`custom_tool_call`), which `turns` never held."""
    cwd = s.cwds[-1] if s.cwds else ""
    if isinstance(given, dict) and given.get("workdir"):
        cwd = landed(given["workdir"], cwd)
    s.calls.append(Call(when, str(p.get("name")), given, cwd, str(p.get("call_id"))))
    text = given if isinstance(given, str) else "\n".join(
        "\n".join(str(c) for c in v) if isinstance(v, list) else str(v) for v in given.values()) if isinstance(given, dict) else ""
    if "*** Begin Patch" in text:
        s.writes += [(when, landed(f, cwd)) for f in PATCHED.findall(text)]


# ---------------------------------------------------------------------------
# Codex's scripts (#1007): a `custom_tool_call` named `exec` whose input is JavaScript that calls `tools.exec_command`
# ---------------------------------------------------------------------------

PATCH_TEXT = re.compile(r"\*\*\* Begin Patch.*?(?:\*\*\* End Patch|\Z)", re.S)
SCRIPT_HEAD = re.compile(r"\AScript (?:completed|failed|terminated|running with cell ID [^\n]*)\nWall time [\d.]+ seconds\nOutput:\n?")
ESCAPE = re.compile(r"\\(?:x([0-9a-fA-F]{2})|u\{([0-9a-fA-F]{1,6})\}|u([0-9a-fA-F]{4})|([nrt])|(\n)|([\\\"'`/$]))")


def unwound(text: str) -> str:
    """A text with the escapes of a script, a JSON argument and a string put together undone, so that a secret split by one
    of them is one word again. It is only tested for secrets, and never shown."""
    def one(m: "re.Match") -> str:
        code = m.group(1) or m.group(2) or m.group(3)
        if code:
            n = int(code, 16)
            return chr(n) if n <= 0x10FFFF and not 0xD800 <= n <= 0xDFFF else m.group(0)
        if m.group(4):
            return {"n": "\n", "r": "\r", "t": "\t"}[m.group(4)]
        return "" if m.group(5) else m.group(6)
    for _ in range(4):
        new = ESCAPE.sub(one, text)
        if new == text:
            break
        text = new
    text = re.sub(r"""["'`]\s*\+\s*["'`]""", "", text)          # "sk-live" + "1234"
    text = re.sub(r"""(?<=[\w-])(?:""|''|"'|'")(?=[\w-])""", "", text)    # 'sk-li''ve'
    return re.sub(r"(?<=[\w-])\\(?=[\w-])", "", text)                  # sk-li\ve


HIDDEN = "[masked: a command that holds a secret]"
UNREAD = "[a script Recall cannot read surely: not kept]"


def _words(text: str) -> "collections.Counter":
    return collections.Counter(re.findall(r"""[^\s"'`,;=:()\[\]{}<>|&]+""", text))


def masked_script(text: str) -> str:
    """A command from a script, masked whole, before any cut. It is shown as written. Where the unwound form of it holds
    a secret that the masked text would still show, nothing of the command is kept."""
    shown, plain = mask(text), unwound(text)
    if plain != text:
        left = _words(mask(plain))
        found, visible = _words(plain) - left, _words(unwound(shown))
        # Whole, or a piece of one: a quote or a backslash that stayed splits what is left of a secret.
        if any(len(w) >= 3 and w != "masked" and visible[w] > left[w] and any(w in f for f in found) for w in visible):
            return HIDDEN
    return shown


SCRIPT_TOKEN = re.compile(r"""(?P<str>"(?:[^"\\\n]|\\[\s\S])*"|'(?:[^'\\\n]|\\[\s\S])*'|`(?:[^`\\]|\\[\s\S])*`)|(?P<com>//[^\n]*|/\*[\s\S]*?\*/)""")
COMMAND_KEYS = ("cmd", "command", "workdir")


def written_in_place(script: str) -> Optional[str]:
    """A script kept whole, with every string masked but the command written in place: a literal that is the value of
    `cmd`, `command` or `workdir`, one joined to it by `+`, and an object's short key. A string held by a name, in a list,
    in a call or in `${...}` may go anywhere, so it is masked, and comments are left out. None where a quote or a `/` in
    the code leaves it unsure where a string starts."""
    out: List[str] = []
    last, gap, key, joined = 0, "", "", False
    for m in list(SCRIPT_TOKEN.finditer(script)) + [None]:
        between = script[last:m.start() if m else len(script)]
        if re.search(r"""["'`/]""", between):
            return None
        out.append(between)
        gap += between
        if m is None:
            break
        last = m.end()
        if m.group("com"):
            continue
        literal = m.group("str")
        body = literal[1:-1]
        is_key = (re.fullmatch(r"\w{1,32}", body) and re.search(r"[{,]\s*\Z", gap) and re.match(r"\s*:", script[last:]))
        is_command = bool(re.search(r"[{,]\s*(?:%s)\s*:\s*\Z" % "|".join(COMMAND_KEYS), gap)
                          or (key in COMMAND_KEYS and re.fullmatch(r"\s*:\s*", gap))
                          or (joined and re.fullmatch(r"\s*\+\s*(?:[\w.]+\s*\+\s*)*", gap)))
        if is_key:
            out.append(literal)
        elif is_command:
            if literal[0] == "`":                           # an expression in it that is more than a name is masked
                odd = re.search(r"\$\{(?!\s*[\w.]+\s*\})", literal)
                if odd:
                    literal = literal[:odd.start()] + MASK + "`"
            out.append(literal)
        else:
            out.append('"%s"' % MASK)
        key, joined, gap = body if is_key else "", is_command, ""
    return "".join(out)


def emitted(script: str) -> List[Optional[int]]:
    """For each `text(...)` of a script, in order, which `exec_command` call it prints whole (by the order of the calls), or
    None. A call's exit status is taken only from its own result printed whole, never from what a command printed."""
    import recover
    flat = re.sub(recover.JS_TEXT, '""', script)
    names: Dict[str, int] = {}
    out: List[Optional[int]] = []
    calls = 0
    for m in re.finditer(r"(?:\b(\w+)\s*=\s*await\s+)?tools\.exec_command\s*\(|(?<![\w.])text\s*\(\s*(?:await\s+(?=tools\.exec_command\b)()|"
                         r"(\w+)\s*\)|JSON\.stringify\(\s*(\w+)\s*\)\s*\))?", flat):
        if m.group(0).startswith("text"):
            if m.group(2) is not None:
                out.append(calls)                       # the call that follows
            else:
                out.append(names.get(m.group(3) or m.group(4)))
        else:
            if m.group(1):
                names[m.group(1)] = calls
            calls += 1
    return out


def exits(script: str, output) -> Dict[int, str]:
    """The exit status of each call of a script whose whole result the script printed, from `custom_tool_call_output`."""
    if isinstance(output, str):
        blocks = [SCRIPT_HEAD.sub("", output)]
    elif isinstance(output, list):
        blocks = [str(b.get("text") or "") for b in output if isinstance(b, dict)]
        if blocks and SCRIPT_HEAD.match(blocks[0]):
            blocks[0] = SCRIPT_HEAD.sub("", blocks[0])
            if not blocks[0]:
                blocks = blocks[1:]
    else:
        return {}
    if blocks and blocks[-1].startswith("Script error:"):
        blocks = blocks[:-1]
    shown = emitted(script)
    if len(shown) != len(blocks):
        return {}
    out: Dict[int, str] = {}
    for call, text in zip(shown, blocks):
        if call is None:
            continue
        try:
            d = json.loads(text)
        except (ValueError, RecursionError):
            continue
        if isinstance(d, dict) and type(d.get("exit_code")) is int and "wall_time_seconds" in d:
            out[call] = "exit %d" % d["exit_code"]
    return out


def codex_script(s: Session, p: dict, when: Optional[datetime.datetime]) -> List[Tuple[int, int]]:
    """Put what a script of Codex's ran into `turns`, and everything the walls must see into `ran`. A script whose every
    call can be read gives one command each, as the older form did; any other gives the script, its patches and every
    string but the commands written in place left out (`written_in_place`). A patch is a written file, in `writes`, and no command. Returns (turn, call) pairs."""
    script = p.get("input")
    if not isinstance(script, str):
        return []
    if str(p.get("name")) != "exec":
        s.probe.append(script)                              # `apply_patch` as a tool, and any other: names places, ran nothing
        return []
    import recover
    cwd = s.calls[-1].cwd
    commands, whole = recover.unscript(script, cwd)
    bare = PATCH_TEXT.sub("[patch]", script)
    s.probe += [m.group(0) for m in PATCH_TEXT.finditer(script)]
    s.ran += [bare, unwound(bare)] + [c for c, _ in commands]
    s.ran += [landed(f, cwd) for _, f in commands]
    s.ran += [landed(unwound(w), cwd) for w in re.findall(r"""\bworkdir["']?\s*:\s*["'`]([^"'`\n]*)["'`]""", bare)]
    if whole:
        texts = [(c, n) for n, (c, _) in enumerate(commands)]
    elif re.search(r"exec_command|shell", bare):
        texts = [(written_in_place(bare) or UNREAD, 0 if len(re.findall(r"exec_command\s*\(", bare)) == 1 else -1)]
    else:
        texts = []
    out = []
    for text, call in texts:
        text = masked_script(text).strip()
        if text:
            s.turns.append(("command", text, None))
            s.times.append(when)
            out.append((len(s.turns) - 1, call))
    return out


def parse_codex(path: Path, rows: Optional[Iterable[dict]] = None, scripts: bool = True) -> Session:
    """`scripts` False leaves a script's commands out of `turns`: recover.py reads them from `calls` itself."""
    s = Session(path.stem, "codex")
    pending: Dict[str, int] = {}
    running: Dict[str, Tuple[str, List[Tuple[int, int]]]] = {}
    for d in (records(path) if rows is None else rows):
        p = d.get("payload")
        if not isinstance(p, dict):
            continue
        when = parse_time(d.get("timestamp"))
        if s.started is None and d.get("timestamp"):
            s.started = parse_time(d["timestamp"])
        if d.get("type") == "session_meta":
            s.id = str(p.get("id") or p.get("session_id") or s.id)
        if d.get("type") in ("session_meta", "turn_context") and p.get("cwd") and str(p["cwd"]) not in s.cwds:
            s.cwds.append(str(p["cwd"]))
        if d.get("type") == "event_msg":
            codex_event(s, p, when)
        if d.get("type") != "response_item":
            continue
        kind = p.get("type")
        if kind == "message" and p.get("role") in ("user", "assistant"):
            text = block_text(p.get("content"))
            if p["role"] == "user":
                add_turn(s, "user", clean_user(text), when)
            else:
                add_turn(s, "assistant", text, when)
        elif kind == "custom_tool_call":
            codex_call(s, p, p.get("input"), when)
            if scripts:
                made = codex_script(s, p, when)
                if made:
                    running[str(p.get("call_id"))] = (str(p.get("input")), made)
        elif kind == "custom_tool_call_output" and str(p.get("call_id")) in running:
            script, made = running.pop(str(p["call_id"]))
            found = exits(script, p.get("output"))
            for k, call in made:
                if call in found:
                    s.turns[k] = (s.turns[k][0], s.turns[k][1], found[call])
        elif kind == "function_call":
            try:
                args = json.loads(p.get("arguments") or "{}")
            except ValueError:
                args = {}
            codex_call(s, p, args if args else p.get("arguments"), when)
            command = args.get("command") if isinstance(args, dict) else None
            command = command if command else (args.get("cmd") if isinstance(args, dict) else None)
            if not command and isinstance(args, dict):
                s.probe.append(json.dumps(args, ensure_ascii=False))
            if isinstance(command, list):
                command = " ".join(str(c) for c in command)
            if command:
                s.turns.append(("command", str(command).strip(), None))
                s.times.append(when)
                pending[str(p.get("call_id"))] = len(s.turns) - 1
        elif kind == "function_call_output" and str(p.get("call_id")) in pending:
            k = pending.pop(str(p["call_id"]))
            out = p.get("output")
            text = block_text(out) if not isinstance(out, str) else out
            found = re.search(r"(?i)exit code[:=\s]+(-?\d+)|exited with code (-?\d+)|\"exit_code\"\s*:\s*(-?\d+)", text)
            kind_, cmd, _ = s.turns[k]
            if found:
                s.turns[k] = (kind_, cmd, "exit " + next(g for g in found.groups() if g is not None))
    return s


# ---------------------------------------------------------------------------
# Where a session belongs
# ---------------------------------------------------------------------------

def destination(root: Path, s: Session) -> Optional[Tuple[Path, List[str]]]:
    """(the folder that holds the `.sessions/` it goes in, the project folders
    it worked in, from the workspace's top), or None. The zone is decided by
    the folders the session was opened in, resolved against the workspace; when
    one cannot be placed, or they point at two zones, the answer is None."""
    base = root.resolve()
    places = set()
    projects: List[str] = []
    zone_level = False
    if not s.cwds:
        return None
    for cwd in s.cwds:
        p = Path(cwd)
        if not p.is_absolute():
            return None
        place = recall.locate(base, p)
        if place is None:
            return None
        places.add(place.zone)
        if place.zone and not place.project:
            zone_level = True
        if place.zone and place.project:
            rel = "Zones/%s/%s" % (place.zone, place.project)
            if rel not in projects:
                projects.append(rel)
    if len(places) != 1:
        return None
    if s.ran and names_wall(base, next(iter(places)), s.ran):
        return None                                 # a script that names another walled zone is never copied into this one
    found = mentioned(base, s)
    if found is None:
        return None                                 # a workspace path that names no place: the session is dropped
    for rel in found:
        if rel not in projects:
            projects.append(rel)
    zone = places.pop()
    if zone:
        folder = base / "Zones" / zone
        if not folder.is_dir() or folder.is_symlink():
            return None
        names = [z for z in recall.zone_names(base)]
        if zone not in names:
            return None
        # A past session is never a project's (0.59.0 release review). What a session read is
        # known only from what it typed, and a command can reach another project in more ways
        # than any reading of it can name (an absolute path, `~`, a bare `cd`, `env -C`,
        # `git -C`, a folder found at run time). So every session is labelled with no project:
        # a zone with no wall inside reads it from its one index, and a zone with a wall inside
        # reads it from the root only. `projects`, `mentioned()` and `reaches_sibling()` still
        # run, so a session that names a path no place holds is still dropped.
        del zone_level, projects
        return folder, []
    folder = base / "System"
    return (folder, []) if folder.is_dir() and not folder.is_symlink() else None


PATH_TOKEN = re.compile(r"Zones/([^/\s\"'`;|&()<>{}$*\\]+)/([^/\s\"'`;|&()<>{}$*\\]+)")


def project_folders(base: Path) -> List[Tuple[str, str]]:
    out = []
    for zone in recall.zone_names(base):
        try:
            for p in sorted((base / "Zones" / zone).iterdir()):
                if p.is_dir() and not p.name.startswith(".") and not p.is_symlink() and p.name != "Inbox":
                    out.append((zone, p.name))
        except OSError:
            pass
    return out


def squash(text: str) -> str:
    """A text as one comparable spelling: escaped and URL spaces plain, NFC, case folded,
    `-`, `_` and runs of space one space."""
    text = unicodedata.normalize("NFC", str(text)).replace("\\ ", " ").replace("%20", " ")
    text = text.replace("\\", "/")
    return " ".join(re.sub(r"[-_\s]+", " ", text.casefold()).split())


UP_ONE = re.compile(r"(?:^|[/\s\"'`=:(;|&])\.\.(?=$|[/\s\"'`;|&)])")
# A command whose folder Recall cannot read plainly: a substitution, a variable, or a
# call that finds or changes the folder at run time (`cd "$(dirname "$PWD")"`,
# `os.chdir(...)`, `cd ${d}`). Such a session could have gone anywhere, so it is
# labelled with no project, whatever it names (0.59.0 release review).
OPAQUE = re.compile(r"\$|`|\bdirname\b|\brealpath\b|\breadlink\b|\bpushd\b|\bpopd\b|\beval\b"
                    r"|\bchdir\b|\bgetcwd\b|os\.path|pathlib|\bchr\s*\(|\\x2e|\\056"
                    r"|\b(?:python3?|node|perl|ruby|osascript|bash|sh|zsh)\s+-[a-z]*[ce]\b", re.I)
GLOB_WORD = re.compile(r"[^\s\"'`;|&()<>]*[*?\[][^\s\"'`;|&()<>]*")


def reaches_sibling(base: Path, s: Session, folders: List[Tuple[str, str]], named: bool) -> bool:
    """True when a command or tool input could have reached a project the session
    was not opened in without naming it: a `..` path component, or a glob that
    can match a project's folder (it has a slash, or its fixed start is the
    start of a project name). `named` is whether the session's text names a
    project outside its own folders. Such a
    session spans zones: only the root scope reads it."""
    zones = set()
    for cwd in s.cwds:
        place = recall.locate(base, Path(cwd)) if Path(cwd).is_absolute() else None
        if place is not None and place.zone:
            zones.add(place.zone)
    names = [squash(n) for z, n in folders if z in zones]
    texts = [t for k, t, _ in s.turns if k == "command"] + list(s.probe)
    texts += list(s.ran)
    for text in [t for k, t, _ in s.turns if k == "command"] + list(s.ran):
        if OPAQUE.search(text):
            return True                             # a folder found at run time: it could be any
    for text in texts:
        text = text.replace("\\ ", " ")
        if UP_ONE.search(text) and not named:
            return True                             # a way up that names no place it goes to
        for word in GLOB_WORD.findall(text):
            if "/" in word:
                return True
            head = squash(re.split(r"[*?\[]", word, 1)[0])
            if head and any(n.startswith(head) for n in names):
                return True
    return False


def spelled(folders: List[Tuple[str, str]], text: str, found: List[str]) -> None:
    flat = squash(text)
    for zone, name in folders:
        if re.search(r"(?<!\w)%s(?!\w)" % re.escape(squash(name)), flat):
            literal = "Zones/%s/%s" % (zone, name)
            if literal not in found:
                found.append(literal)


def mentioned(base: Path, s: Session) -> Optional[List[str]]:
    """Every project a session's text points at by path: `Zones/<zone>/<project>`
    in a command or a turn, or `<project>/` as a path component (a relative path
    such as `../Other/Threads/T/x.md` read without changing folder). Each is
    added to the session's projects, so a transcript that quotes another
    project's file is labelled with it as well. A `Zones/<zone>/<name>` path in a
    zone of the workspace that is neither a folder nor a file there cannot be
    placed, and the session is dropped (None)."""
    folders = project_folders(base)
    zones = {z for z, _ in folders} | set(recall.zone_names(base))
    found: List[str] = []
    for text in [t for _k, t, _s in s.turns] + list(s.ran):
        rest = text
        for zone, name in sorted(folders, key=lambda f: -len(f[1])):
            literal = "Zones/%s/%s" % (zone, name)
            if literal in rest:
                if literal not in found:
                    found.append(literal)
                rest = rest.replace(literal, " ")
            if re.search(r"(?:^|[/\s\"'`=:(])%s/" % re.escape(name), text):
                if literal not in found:
                    found.append(literal)
        # Any other spelling of a project's folder name: with or without a slash, any case,
        # an escaped space, `-`, `_` or a space alike. Prose that names a project counts too.
        spelled(folders, text, found)
        for zone, name in PATH_TOKEN.findall(rest):
            if zone not in zones or zone.startswith("<"):
                continue
            target = base / "Zones" / zone / name
            if target.is_dir():
                literal = "Zones/%s/%s" % (zone, name)
                if literal not in found:
                    found.append(literal)
            elif not target.exists():
                return None
    for text in s.probe:
        spelled(folders, text, found)
    own = set()
    for cwd in s.cwds:
        place = recall.locate(base, Path(cwd)) if Path(cwd).is_absolute() else None
        if place is not None and place.zone and place.project:
            own.add("Zones/%s/%s" % (place.zone, place.project))
    if reaches_sibling(base, s, folders, any(f not in own for f in found)):
        s.root_only = True
    return found


def names_wall(base: Path, zone: Optional[str], ran: List[str]) -> bool:
    """Does what a script ran name, as a path, another walled zone than `zone`, or a project of one? A script is one text
    that may hold folders, loops and commands Recall cannot follow, so naming one is enough to keep the session out. The
    root reads every zone."""
    if not zone:
        return False
    import garrick_lib as gl
    ctx = gl.load_context(base)
    others = [z for z in recall.zone_names(base) if z.casefold() != zone.casefold() and not gl.may_flow(ctx, z, zone)]
    shut = {z.casefold() for z in others}
    paths = [r"zones/+%s(?!\w)|\.\./+%s(?!\w)" % ((re.escape(squash(z)),) * 2) for z in others]
    # A project counts behind its zone or a way up only: a folder of this zone may well share its name.
    paths += [r"(?:^|[/\s\"'`=:(])%s/%s(?!\w)|\.\./%s(?!\w)" % (re.escape(squash(z)), re.escape(squash(n)), re.escape(squash(n)))
              for z, n in project_folders(base) if z.casefold() in shut]
    if not paths:
        return False
    found = re.compile("|".join(paths))
    return any(found.search(squash(t)) for t in ran)


def header_value(value) -> str:
    """One line, no control characters, nothing that could close or forge a
    frontmatter field: whatever a transcript supplies goes through here."""
    text = "".join(" " if (c.isspace() or ord(c) < 32 or ord(c) == 127) else c for c in str(value))
    return " ".join(text.replace("\\", "/").replace('"', "'").split())


def clean_name(value) -> str:
    """A folder name for the header: control characters out, the rest as it is
    (the header holds it as JSON, so `#`, `:` and quotes are safe)."""
    return "".join(" " if (c.isspace() or ord(c) < 32 or ord(c) == 127) else c for c in str(value)).strip()


def render(s: Session, projects: List[str], size: int, mtime: int) -> str:
    first = next((t for k, t, _ in s.turns if k == "user"), "")
    title = header_value(mask_to(first, TITLE_CHARS * 8))[:TITLE_CHARS]
    date = (s.started or datetime.datetime.now()).date().isoformat()
    head = ["---", 'title: "%s"' % title, "type: session", "harness: %s" % header_value(s.harness),
            "session: %s" % safe_id(s.id), "format: 2",
            "date: %s" % date]
    if projects:
        head.append("project: %s" % json.dumps([clean_name(p) for p in projects]))
    head += ["source_size: %d" % size, "source_mtime: %d" % mtime, "---", ""]
    out = []
    for kind, text, status in s.turns:
        text = mask_to(text, MAX_COMMAND + 1 if kind == "command" else MAX_TEXT)
        if kind == "command":
            text = text if len(text) <= MAX_COMMAND else text[:MAX_COMMAND] + " ..."
            out += ["### Command", "", "```sh", text.replace("```", "'''"), "```"]
            if status:
                out.append(status)
            out.append("")
        else:
            out += ["## " + ("User" if kind == "user" else "Assistant"), "", text, ""]
    return "\n".join(head + out)


def yymmdd(s: Session) -> str:
    return (s.started or datetime.datetime.now()).strftime("%y%m%d")


def safe_id(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "-", value)[:80] or "session"


def existing(folder: Path, sid: str) -> Optional[Path]:
    hits = sorted(folder.glob("* - %s.md" % sid))
    return hits[0] if hits else None


# The source index (#558): `.sessions/index.json` in each destination, keyed by the source's absolute path, holding the source's
# size and mtime as they were when its copy was written and the copy's file name. extract_all() asks it before it parses a
# source, so a transcript that has not changed is only stat-ed. It holds no text. A missing, unreadable or odd index says
# nothing, and every source is parsed, as before.
INDEX_NAME = "index.json"
Stamp = Tuple[int, int]


def read_index(folder: Path) -> Dict[str, dict]:
    try:
        data = json.loads((folder / INDEX_NAME).read_text(encoding="utf-8"))
        rows = data["sources"] if isinstance(data, dict) and data.get("version") == 1 else None
    except (OSError, ValueError, KeyError):
        return {}
    return rows if isinstance(rows, dict) else {}


SCRIPT_MARK = 1       # in a Codex source's row: its copy was read with the scripts' commands (#1007)


def reread(folder: Path, source: Path) -> bool:
    """Was this Codex source's copy written before the scripts were read, and so is owed one more reading?"""
    row = read_index(folder).get(os.path.abspath(str(source)))
    return not isinstance(row, dict) or row.get("scripts") != SCRIPT_MARK


def note_index(folder: Path, source: Path, st: os.stat_result, name: str, scripts: bool = False) -> None:
    """Record that `name` in `folder` is the copy of `source` as it stands now. Atomic; a failure leaves the old index, and
    the source is then parsed next time, which is the old behaviour."""
    rows = {k: v for k, v in read_index(folder).items() if isinstance(k, str) and isinstance(v, dict)}
    rows[os.path.abspath(str(source))] = {"source_size": st.st_size, "source_mtime": st.st_mtime_ns, "file": name}
    if scripts:
        rows[os.path.abspath(str(source))]["scripts"] = SCRIPT_MARK
    tmp = None
    try:
        fd, tmp = tempfile.mkstemp(dir=str(folder), prefix=".index-")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump({"version": 1, "sources": rows}, fh, sort_keys=True)
        os.chmod(tmp, 0o600)
        os.replace(tmp, str(folder / INDEX_NAME))
    except OSError:
        if tmp:
            try:
                os.unlink(tmp)
            except OSError:
                pass


def written_sources(root: Path, scripts: bool = False) -> Dict[str, Set[Stamp]]:
    """Every source the destinations' indexes say is written as it stands: its absolute path -> the (size, mtime) stamps of
    the copies still there. An entry whose copy is gone, or that is not of the shape, is missing."""
    base = root.resolve()
    tops = sorted(p for p in (base / "Zones").glob("*") if p.is_dir() and not p.is_symlink()) if (base / "Zones").is_dir() else []
    tops.append(base / "System")
    known: Dict[str, Set[Stamp]] = {}
    for top in tops:
        folder = top / recall.SESSIONS_DIR
        if folder.is_symlink() or not folder.is_dir():
            continue
        for key, e in read_index(folder).items():
            try:
                name, size, mtime = e["file"], e["source_size"], e["source_mtime"]
                if not (isinstance(key, str) and isinstance(name, str) and name and "/" not in name and name == os.path.basename(name)
                        and type(size) is int and type(mtime) is int and (folder / name).is_file()):
                    continue
            except (KeyError, TypeError):
                continue
            if scripts and e.get("scripts") != SCRIPT_MARK:
                continue
            known.setdefault(key, set()).add((size, mtime))
    return known


# The skip list (#558): sources parsed and placed nowhere, or empty, by path, size and mtime only. `System/.sessions/skipped.json`,
# beside the root's own sessions, ignored by git like them. A missing, unreadable or odd list says nothing: every source is parsed.
SKIP_NAME = "skipped.json"


def skip_folder(root: Path) -> Path:
    return root.resolve() / "System" / recall.SESSIONS_DIR


SKIP_DAYS = 7          # a list older than this says nothing: every source on it is parsed again


def skip_layout(root: Path) -> str:
    """A hash of the zone and project folders a session can be placed in. When one is added, renamed or
    taken away, a source placed nowhere before may be placed now, so the list is dropped."""
    names = []
    zones = root.resolve() / "Zones"
    try:
        for z in sorted(zones.iterdir()):
            if z.name.startswith(".") or not z.is_dir():
                continue
            names.append(z.name)
            for d in sorted(z.iterdir()):
                if not d.name.startswith(".") and d.is_dir():
                    names.append(z.name + "/" + d.name)
    except OSError:
        return ""
    return hashlib.sha256("\n".join(names).encode("utf-8", "surrogatepass")).hexdigest()[:16]


def read_skipped(root: Path) -> Dict[str, Stamp]:
    try:
        data = json.loads((skip_folder(root) / SKIP_NAME).read_text(encoding="utf-8"))
        rows = data["sources"] if isinstance(data, dict) and data.get("version") == 1 else None
        since = data.get("since")
        layout = skip_layout(root)
        if type(since) is not int or not layout or data.get("layout") != layout \
                or not 0 <= time.time() - since < SKIP_DAYS * 86400:
            return {}                               # another layout, or an old list: parse them all again
    except (OSError, ValueError, KeyError, AttributeError):
        return {}
    if not isinstance(rows, dict):
        return {}
    out: Dict[str, Stamp] = {}
    for k, v in rows.items():
        if isinstance(k, str) and isinstance(v, list) and len(v) == 2 and all(type(n) is int for n in v):
            out[k] = (v[0], v[1])
    return out


def skipped_since(root: Path) -> Optional[int]:
    try:
        since = json.loads((skip_folder(root) / SKIP_NAME).read_text(encoding="utf-8")).get("since")
    except (OSError, ValueError, AttributeError):
        return None
    return since if type(since) is int else None


def write_skipped(root: Path, rows: Dict[str, Stamp], since: Optional[int] = None) -> None:
    """Atomic; nothing is written where git would see it, or where a link or sync stands. A failure leaves the old list."""
    folder = skip_folder(root)
    if folder.is_symlink() or recall.synced(folder) or not recall.safe_to_write(folder / "session.md"):
        return
    tmp = None
    try:
        folder.mkdir(mode=0o700, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=str(folder), prefix=".skipped-")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump({"version": 1, "since": int(since if since is not None else time.time()), "layout": skip_layout(root),
                       "sources": {k: list(v) for k, v in rows.items()}}, fh, sort_keys=True)
        os.chmod(tmp, 0o600)
        os.replace(tmp, str(folder / SKIP_NAME))
    except OSError:
        if tmp:
            try:
                os.unlink(tmp)
            except OSError:
                pass


def write_session(root: Path, source: Path, s: Session) -> Optional[Path]:
    if not any(k in ("user", "assistant") for k, _, _ in s.turns):
        return None
    where = destination(root, s)
    if where is None:
        return None
    top, projects = where
    folder = top / recall.SESSIONS_DIR
    if folder.is_symlink() or recall.synced(top):
        return None                                 # sync corrupts nothing here, and copies sessions elsewhere
    if not recall.safe_to_write(folder / "session.md"):
        return None                                 # git would see it: nothing is written
    st = source.stat()
    sid = safe_id(s.id)
    old = existing(folder, sid) if folder.is_dir() else None
    codex = s.harness == "codex"
    if old is not None:
        head = old.read_text(encoding="utf-8", errors="replace")[:600]
        if "source_size: %d\n" % st.st_size in head and "source_mtime: %d\n" % st.st_mtime_ns in head \
                and "format: 2\n" in head and not (codex and reread(folder, source)):
            note_index(folder, source, st, old.name, codex)
            return None
    text = render(s, projects, st.st_size, st.st_mtime_ns)
    if old is not None and codex and old.read_bytes() == text.encode("utf-8"):
        note_index(folder, source, st, old.name, codex)
        return None                                 # read again, and nothing in it to add
    if recall.session_projects(text) != [clean_name(p) for p in projects] or \
            any(clean_name(p) != p for p in projects):
        return None                                 # what is written would not read back as the same projects
    folder.mkdir(mode=0o700, exist_ok=True)
    target = old or folder / ("%s - %s.md" % (yymmdd(s), sid))
    tmp = folder / (".tmp-%d" % os.getpid())
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(text)
    try:
        os.chmod(str(tmp), 0o600)
    except OSError:
        pass
    os.replace(str(tmp), str(target))
    note_index(folder, source, st, target.name, codex)
    return target


def claude_files(folder: Path) -> List[Path]:
    return sorted(p for p in folder.glob("*/*.jsonl") if p.is_file()) if folder.is_dir() else []


def codex_files(folder: Path) -> List[Path]:
    found = sorted(p for p in folder.rglob("*.jsonl") if p.is_file()) if folder.is_dir() else []
    archived = folder.parent / "archived_sessions"
    if archived.is_dir():
        found += sorted(p for p in archived.glob("*.jsonl") if p.is_file())
    return found


def holds_script(source: Path) -> bool:
    """Does a transcript hold a script at all? Cheap, so a large history is read again quickly."""
    with open(str(source), "rb") as fh:
        tail = b""
        while True:
            block = fh.read(1 << 20)
            if not block:
                return False
            if b"custom_tool_call" in tail + block:
                return True
            tail = block[-32:]


def mark_read(root: Path, source: Path, st: os.stat_result) -> None:
    """Mark the index row of a source with no script in it, wherever its copy is."""
    base = root.resolve()
    tops = sorted((base / "Zones").glob("*")) if (base / "Zones").is_dir() else []
    where = os.path.abspath(str(source))
    for top in tops + [base / "System"]:
        folder = top / recall.SESSIONS_DIR
        if top.is_symlink() or folder.is_symlink() or not folder.is_dir():
            continue
        row = read_index(folder).get(where)
        if isinstance(row, dict) and isinstance(row.get("file"), str):
            note_index(folder, source, st, row["file"], True)


EXIT_LIMIT = 124      # a run stopped on its limit that wrote nothing: as a step that timed out exits


def extract_run(root: Path, claude: Optional[str] = None, codex: Optional[str] = None,
                limit: Optional[float] = None) -> Tuple[str, int]:
    """(what to say, the exit code). Writes every session not yet written, or grown since. A source whose copy is
    written as it stands is only stat-ed, never parsed (#558); sources go newest first. With `limit` seconds, a run that
    reaches it stops before parsing the next source: if it wrote at least one session that is "partial, N written", exit 0,
    and the rest follow the next night; if it wrote none, exit 124. Says how many were written and how many were placed
    nowhere, and names no zone."""
    home = Path.home()
    jobs = [(parse_claude, f) for f in claude_files(Path(claude) if claude else home / ".claude" / "projects")]
    jobs += [(parse_codex, f) for f in codex_files(Path(codex) if codex else home / ".codex" / "sessions")]
    stamped = []
    for parse, source in jobs:
        try:
            st = source.stat()
        except OSError:
            continue
        stamped.append((st.st_mtime_ns, str(source), parse, source, st))
    stamped.sort(key=lambda row: (-row[0], row[1]))
    known = written_sources(root)
    current = written_sources(root, scripts=True)
    skipped = read_skipped(root)
    keep: Dict[str, Stamp] = {}
    deadline = time.monotonic() + limit if limit is not None else None
    wrote = nowhere = again = 0
    stopped = False
    for _, _, parse, source, st in stamped:
        owed = False
        if (st.st_size, st.st_mtime_ns) in known.get(os.path.abspath(str(source)), ()):
            if parse is not parse_codex or (st.st_size, st.st_mtime_ns) in current.get(os.path.abspath(str(source)), ()):
                continue                            # written as it stands: not parsed
            owed = True                             # a Codex copy from before its scripts were read: once more (#1007)
        where = os.path.abspath(str(source))
        stamp = (st.st_size, st.st_mtime_ns)
        if skipped.get(where) == stamp:
            keep[where] = stamp
            continue                                # parsed before and placed nowhere, or empty, and not changed
        if deadline is not None and time.monotonic() >= deadline:
            stopped = True
            break
        try:
            if owed and not holds_script(source):
                mark_read(root, source, st)         # no script in it: the copy says all there is
                again += 1
                continue
            s = parse(source)
            if not any(k in ("user", "assistant") for k, _, _ in s.turns) or not s.cwds:
                keep[where] = stamp
                continue
            if destination(root, s) is None:
                if any(recall.locate(root.resolve(), c) is not None for c in s.cwds if Path(c).is_absolute()):
                    nowhere += 1
                keep[where] = stamp
                continue
            if write_session(root, source, s) is not None:
                wrote += 1
            elif owed:
                again += 1
        except OSError:
            continue
    if stopped:                                     # the sources behind the stop keep their rows
        now = {os.path.abspath(str(row[3])): (row[4].st_size, row[4].st_mtime_ns) for row in stamped}
        for k, v in skipped.items():
            if now.get(k) == v:
                keep.setdefault(k, v)
    if keep != skipped:
        write_skipped(root, keep, skipped_since(root) if skipped else None)
    text = "sessions written: %d; placed nowhere: %d" % (wrote, nowhere)
    if not stopped:
        return text, 0
    if wrote or again:
        return text + "; partial, %d written, the rest next night" % wrote, 0
    return text + "; stopped at its limit with nothing written", EXIT_LIMIT


def extract_all(root: Path, claude: Optional[str] = None, codex: Optional[str] = None, limit: Optional[float] = None) -> str:
    """extract_run()'s words alone."""
    return extract_run(root, claude, codex, limit)[0]
